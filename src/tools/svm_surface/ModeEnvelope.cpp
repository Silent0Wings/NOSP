// `nosp_svm_surface envelope` — U4 of svm-curved-occlusion-split (gate G-U4 evidence).
// Contract owner: plan_svm_curved_occlusion_split.md Stage 2 Items 11-12, §4.8.
//
//   nosp_svm_surface envelope --meshes bunny,dragon_res4,dragon_res1
//                             (--field FILE | --field-dir DIR)   [DIR/<mesh>.nospfield]
//                             [--field-onnx FILE] [--views 256] [--seed 0]
//                             [--resolution 256] [--reps 15] [--weight-set 0]
//                             [--bake-level 4] [--held-out-level 5] --out DIR [--smoke]
//
// Per mesh:
//   * bake: one SH envelope per cluster and per cluster-BVH node from the TRAINED
//     field (rule 9: no synthetic path), at 1 distance band when every orbit pose
//     has the same radius, else 3 bands (radius quantiles 1/6, 1/2, 5/6); writes
//     <out>/<mesh>.nospenv keyed to the CRC32 of --field-onnx (or, when absent,
//     of the field file; recorded as `field_key_source`);
//   * fidelity, over `views` Fibonacci + repulsion orbit poses at the field's
//     frozen tau: P and S of the envelope's cluster set against the field's own
//     cluster set (frustum AND f >= tau), both scored on the SAME full-mesh ID
//     buffer. S here is S_all (frustum-surviving triangles skipped): the S_ff
//     variant needs the winding-repaired mesh and is left to the U1 scorer;
//   * hierarchy: share of pruned clusters pruned at INTERNAL nodes;
//   * normal cone: clusters the classic lossless cone test culls per view, its
//     measured P (must be 0) and S, against the envelope's;
//   * time: envelope Query vs U2's SurfacePrunedQuery (coefficients + Query),
//     median over views of the per-view median of `reps` repetitions.
// Writes <out>/envelope_report.json. Exit 0 when the measurement ran (the stage
// decides G-U4), 2 on bad usage / missing input, 1 on an internal error.

#include "Common.hpp"
#include "Modes.hpp"
#include "../PowerStatus.hpp"

#include "nosp/camera/OrbitRig.hpp"
#include "nosp/render/FrustumExtractor.hpp"
#include "nosp/render/MeshAsset.hpp"
#include "nosp/spatial/ConditionalSurfaceField.hpp"
#include "nosp/spatial/DatasetProvenance.hpp" // ComputeFileSha256Hex
#include "nosp/spatial/DirectionalVisibilityEnvelope.hpp"
#include "nosp/spatial/SurfacePrunedQuery.hpp"
#include "nosp/spatial/TriangleClusterSet.hpp"
#include "nosp/spatial/VisibilityIdBuffer.hpp"

#include <algorithm>
#include <chrono>
#include <cmath>
#include <cstdint>
#include <cstdio>
#include <filesystem>
#include <fstream>
#include <iterator>
#include <limits>
#include <sstream>
#include <string>
#include <vector>

namespace nosp::tools::svm_surface {

namespace {

namespace fs = std::filesystem;
using namespace nosp::spatial;
using Clock = std::chrono::steady_clock;

struct EnvelopeArgs {
    std::vector<std::string> meshes;
    std::string field, fieldDir, fieldOnnx, out;
    std::uint32_t views = 256, resolution = 256, reps = 15, bakeLevel = 4, heldOutLevel = 5;
    std::uint64_t seed = 0;
    std::size_t weightSet = 0;
    bool smoke = false;
};

std::vector<std::string> SplitCsv(const std::string& s) {
    std::vector<std::string> out;
    std::stringstream ss(s);
    for (std::string item; std::getline(ss, item, ',');) {
        if (!item.empty()) out.push_back(item);
    }
    return out;
}

render::MeshLoadResult LoadNamedMesh(const std::string& name) {
    if (name == "bunny") return render::LoadBunnyMesh();
    if (name.rfind("dragon_res", 0) == 0) {
        const std::string path = render::ResolveAssetPath("external/3d/" + name + ".obj.txt");
        if (path.empty()) return {};
        return render::LoadObjMesh(path);
    }
    return render::LoadObjMesh(name);
}

bool FileCrc32(const fs::path& path, std::uint32_t& crc) {
    std::ifstream f(path, std::ios::binary);
    if (!f) return false;
    const std::vector<std::uint8_t> bytes((std::istreambuf_iterator<char>(f)), std::istreambuf_iterator<char>());
    crc = EnvelopeCrc32(bytes);
    return true;
}

double Ms(Clock::duration d) { return std::chrono::duration<double, std::milli>(d).count(); }

/// Pixel loss and skipped fraction of one drawn-cluster mask on a full-mesh ID buffer.
struct PS { double P = 0.0, S = 0.0; };

PS ScoreMask(const std::vector<std::uint8_t>& drawn, std::span<const std::uint32_t> ids,
             std::span<const std::uint32_t> clusterOf, const std::vector<std::uint8_t>& triSurvivor) {
    std::uint64_t covered = 0, lost = 0, survivors = 0, skipped = 0;
    for (const std::uint32_t id : ids) {
        if (id == kNoTriangle) continue;
        ++covered;
        if (!drawn[clusterOf[id]]) ++lost;
    }
    for (std::size_t t = 0; t < triSurvivor.size(); ++t) {
        if (!triSurvivor[t]) continue;
        ++survivors;
        if (!drawn[clusterOf[t]]) ++skipped;
    }
    PS r;
    r.P = covered ? double(lost) / double(covered) : 0.0;
    r.S = survivors ? double(skipped) / double(survivors) : 0.0;
    return r;
}

struct MeshReport {
    std::string name, keySource;
    std::size_t triangles = 0, clusters = 0, nodes = 0;
    std::uint32_t views = 0, bands = 0;
    double bakeSeconds = 0.0;
    std::vector<EnvelopeBandReport> bake;
    double dPpp = 0.0, dSpp = 0.0, fieldP = 0.0, fieldS = 0.0, envP = 0.0, envS = 0.0;
    double coneP = 0.0, coneS = 0.0;
    double envCulledMedian = 0.0, coneCulledMedian = 0.0;
    double internalShare = 0.0, envMs = 0.0, u2Ms = 0.0;
    std::uint64_t truncated = 0;
};

double Median(std::vector<double> v) {
    if (v.empty()) return std::numeric_limits<double>::quiet_NaN();
    std::sort(v.begin(), v.end());
    const std::size_t m = v.size() / 2;
    return (v.size() % 2) ? v[m] : 0.5 * (v[m - 1] + v[m]);
}

int MeasureMesh(const EnvelopeArgs& a, const std::string& name, const fs::path& outDir, MeshReport& rep) {
    const render::MeshLoadResult mesh = LoadNamedMesh(name);
    if (!mesh.ok || mesh.mesh.triangles.empty()) {
        std::fprintf(stderr, "envelope: cannot load mesh '%s'\n", name.c_str());
        return kExitUsage;
    }
    const fs::path fieldPath = a.field.empty() ? fs::path(a.fieldDir) / (name + ".nospfield") : fs::path(a.field);
    FieldParams params;
    std::string err;
    if (!LoadFieldFile(fieldPath, params, &err)) {
        std::fprintf(stderr, "envelope: cannot load field '%s': %s\n", fieldPath.string().c_str(), err.c_str());
        return kExitUsage;
    }
    if (a.weightSet >= params.WeightSetCount()) {
        std::fprintf(stderr, "envelope: weight set %zu out of range\n", a.weightSet);
        return kExitUsage;
    }
    std::uint32_t fieldKey = 0;
    rep.keySource = a.fieldOnnx.empty() ? "field_file" : "field_onnx";
    if (!FileCrc32(a.fieldOnnx.empty() ? fieldPath : fs::path(a.fieldOnnx), fieldKey)) {
        std::fprintf(stderr, "envelope: cannot read field key file\n");
        return kExitUsage;
    }

    const std::vector<Triangle>& tris = mesh.mesh.triangles;
    const TriangleClusterSet cs = TriangleClusterSet::Build(tris);
    const std::vector<Vector3> centroids = cs.Centroids();
    const ConditionalSurfaceField field(params, centroids);
    const SurfacePrunedQuery u2(cs, field, a.weightSet);
    const std::span<const float> weights = params.WeightSet(a.weightSet);
    const std::size_t nc = cs.Clusters().size();
    std::vector<BoundingBox> boxes;
    boxes.reserve(nc);
    for (const Cluster& c : cs.Clusters()) boxes.push_back(c.box);

    camera::OrbitParams op;
    op.count = static_cast<int>(a.views);
    op.relaxSeed = a.seed;
    const auto poses = camera::OrbitRig::Generate(mesh.mesh.bounds, op);
    if (poses.empty()) return kExitError;

    // Distance bands from the orbit radii.
    const FieldFrame& fr0 = params.frame;
    std::vector<double> rhos;
    for (const auto& p : poses) rhos.push_back(std::log(double(p.radius) / double(fr0.radius)));
    std::sort(rhos.begin(), rhos.end());
    EnvelopeBakeConfig cfg;
    cfg.bakeLevel = a.bakeLevel;
    cfg.heldOutLevel = a.heldOutLevel;
    if (rhos.back() - rhos.front() < 1e-6) {
        cfg.bandRho = { static_cast<float>(rhos.front()) };
    } else {
        cfg.bandRho.clear();
        for (const double q : { 1.0 / 6.0, 0.5, 5.0 / 6.0 }) {
            cfg.bandRho.push_back(static_cast<float>(rhos[static_cast<std::size_t>(q * double(rhos.size() - 1))]));
        }
    }

    std::vector<float> theta(field.CoeffCount());
    const UnitFieldFn fn = [&](Vector3 om, float rho, std::span<float> outF) {
        const float d = fr0.radius * std::exp(rho);
        const Vector3 eye{ fr0.center.x + d * om.x, fr0.center.y + d * om.y, fr0.center.z + d * om.z };
        field.CoefficientsFor(weights, eye, theta);
        field.EvaluateUnits(theta, eye, outF);
    };
    const auto t0 = Clock::now();
    EnvelopeSet set = BakeEnvelopes(cs.ClusterBvh(), static_cast<std::uint32_t>(nc), fn, cfg, &rep.bake);
    rep.bakeSeconds = std::chrono::duration<double>(Clock::now() - t0).count();
    set.provenance.fieldOnnxCrc32 = fieldKey;
    if (!mesh.path.empty() && !ComputeFileSha256Hex(mesh.path, set.provenance.meshSha256)) {
        set.provenance.meshSha256.clear();
    }
    if (WriteEnvelopeFile(outDir / (name + ".nospenv"), set) != EnvelopeFileError::None) {
        std::fprintf(stderr, "envelope: cannot write %s.nospenv\n", name.c_str());
        return kExitError;
    }
    const DirectionalVisibilityEnvelope env(cs.ClusterBvh(), boxes, std::move(set),
                                            EnvelopeFrame{ fr0.center, fr0.radius });

    // Normal cones per cluster (original triangles via the permutation).
    std::vector<NormalCone> cones(nc);
    {
        const auto perm = cs.TrianglePermutation();
        std::vector<Triangle> buf;
        for (std::size_t c = 0; c < nc; ++c) {
            const Cluster& cl = cs.Clusters()[c];
            buf.clear();
            for (std::uint32_t k = cl.firstTri; k < cl.firstTri + cl.triCount; ++k) buf.push_back(tris[perm[k]]);
            cones[c] = ComputeNormalCone(buf);
        }
    }

    IdBufferConfig idc;
    idc.resolution = a.resolution;
    std::vector<std::uint32_t> ids(VisibilityIdBuffer::RequiredPixels(idc));
    std::vector<float> depth(ids.size());
    const auto clusterOf = cs.ClusterOfTriangle();
    std::vector<float> f(nc);
    std::vector<std::uint32_t> out(nc), outU2(nc);
    std::vector<std::uint8_t> drawnField(nc), drawnEnv(nc), drawnCone(nc), triSurvivor(tris.size());
    std::vector<double> dP, dS, pF, sF, pE, sE, pC, sC, envCulled, coneCulled, envTimes, u2Times, rTimes;
    std::uint64_t prunedInternal = 0, prunedTotal = 0;

    for (const auto& pose : poses) {
        const Camera3D& cam = pose.camera;
        const Frustum fr = render::MakeFrustumFromCamera(cam, 1.0f, 1e-3f, 1e4f);
        const Vector3 eye = cam.position;
        if (!VisibilityIdBuffer::Render(tris, fr, idc, IdBufferView{ ids, depth, idc.resolution })) continue;
        for (std::size_t t = 0; t < tris.size(); ++t) {
            const Triangle& tr = tris[t];
            const BoundingBox tb{ { std::min({ tr.v0.x, tr.v1.x, tr.v2.x }), std::min({ tr.v0.y, tr.v1.y, tr.v2.y }),
                                    std::min({ tr.v0.z, tr.v1.z, tr.v2.z }) },
                                  { std::max({ tr.v0.x, tr.v1.x, tr.v2.x }), std::max({ tr.v0.y, tr.v1.y, tr.v2.y }),
                                    std::max({ tr.v0.z, tr.v1.z, tr.v2.z }) } };
            triSurvivor[t] = fr.Intersects(tb) ? 1u : 0u;
        }
        field.CoefficientsFor(weights, eye, theta);
        field.EvaluateUnits(theta, eye, f);
        std::uint32_t frustumClusters = 0, coneCount = 0;
        for (std::size_t c = 0; c < nc; ++c) {
            const bool inF = fr.Intersects(boxes[c]);
            frustumClusters += inF ? 1u : 0u;
            drawnField[c] = (inF && f[c] >= params.tau) ? 1u : 0u;
            const bool coneCull = NormalConeBackfacing(cones[c], eye);
            drawnCone[c] = (inF && !coneCull) ? 1u : 0u;
            coneCount += (inF && coneCull) ? 1u : 0u;
        }
        std::uint32_t n = 0;
        EnvelopeQueryStats st;
        env.Query(fr, eye, params.tau, out, n, st);
        rep.truncated += st.truncated ? 1u : 0u;
        prunedInternal += st.unitsPrunedInternal;
        prunedTotal += st.unitsPrunedInternal + st.unitsPrunedLeafNode + st.unitsPrunedAtUnit;
        std::fill(drawnEnv.begin(), drawnEnv.end(), std::uint8_t{ 0 });
        for (std::uint32_t k = 0; k < n; ++k) drawnEnv[out[k]] = 1u;

        const PS a1 = ScoreMask(drawnField, ids, clusterOf, triSurvivor);
        const PS b1 = ScoreMask(drawnEnv, ids, clusterOf, triSurvivor);
        const PS c1 = ScoreMask(drawnCone, ids, clusterOf, triSurvivor);
        pF.push_back(a1.P); sF.push_back(a1.S);
        pE.push_back(b1.P); sE.push_back(b1.S);
        pC.push_back(c1.P); sC.push_back(c1.S);
        dP.push_back(b1.P - a1.P);
        dS.push_back(a1.S - b1.S);
        envCulled.push_back(double(frustumClusters - n));
        coneCulled.push_back(double(coneCount));

        // Timing: envelope query vs U2 (coefficients + pruned query).
        rTimes.clear();
        for (std::uint32_t r = 0; r < a.reps; ++r) {
            const auto s = Clock::now();
            env.Query(fr, eye, params.tau, out, n, st);
            rTimes.push_back(Ms(Clock::now() - s));
        }
        envTimes.push_back(Median(rTimes));
        rTimes.clear();
        for (std::uint32_t r = 0; r < a.reps; ++r) {
            std::uint32_t n2 = 0;
            PrunedQueryStats ps;
            const auto s = Clock::now();
            field.CoefficientsFor(weights, eye, theta);
            u2.Query(fr, eye, theta, params.tau, outU2, n2, ps);
            rTimes.push_back(Ms(Clock::now() - s));
        }
        u2Times.push_back(Median(rTimes));
    }

    rep.name = name;
    rep.triangles = tris.size();
    rep.clusters = nc;
    rep.nodes = cs.ClusterBvh().nodes.size();
    rep.views = static_cast<std::uint32_t>(pF.size());
    rep.bands = static_cast<std::uint32_t>(cfg.bandRho.size());
    rep.dPpp = 100.0 * Median(dP);
    rep.dSpp = 100.0 * Median(dS);
    rep.fieldP = Median(pF); rep.fieldS = Median(sF);
    rep.envP = Median(pE); rep.envS = Median(sE);
    rep.coneP = Median(pC); rep.coneS = Median(sC);
    rep.envCulledMedian = Median(envCulled);
    rep.coneCulledMedian = Median(coneCulled);
    rep.internalShare = prunedTotal ? double(prunedInternal) / double(prunedTotal) : 0.0;
    rep.envMs = Median(envTimes);
    rep.u2Ms = Median(u2Times);
    return kExitOk;
}

std::string MeshJson(const MeshReport& r) {
    std::uint64_t heldPairs = 0, heldViol = 0, bakeViol = 0;
    for (const auto& b : r.bake) {
        heldPairs += b.heldOutPairs;
        heldViol += b.heldOutViolations;
        bakeViol += b.bakeViolations;
    }
    JsonObject o;
    o.Str("name", r.name).Int("triangles", static_cast<long long>(r.triangles))
        .Int("clusters", static_cast<long long>(r.clusters)).Int("nodes", static_cast<long long>(r.nodes))
        .Int("views", r.views).Int("bands", r.bands).Str("field_key_source", r.keySource)
        .Num("bake_seconds", r.bakeSeconds).Int("bake_violations", static_cast<long long>(bakeViol))
        .Num("held_out_violation_pct", heldPairs ? 100.0 * double(heldViol) / double(heldPairs) : 0.0)
        .Num("fidelity_dP_pp", std::fabs(r.dPpp)).Num("fidelity_dS_pp", std::fabs(r.dSpp))
        .Num("fidelity_dP_pp_signed", r.dPpp).Num("fidelity_dS_pp_signed", r.dSpp)
        .Str("s_definition", "S_all (frustum-surviving triangles skipped); S_ff left to the U1 scorer")
        .Num("field_P_median", r.fieldP).Num("field_S_median", r.fieldS)
        .Num("envelope_P_median", r.envP).Num("envelope_S_median", r.envS)
        .Num("cone_P_median", r.coneP).Num("cone_S_median", r.coneS)
        .Num("envelope_culled_clusters_median", r.envCulledMedian)
        .Num("cone_culled_clusters_median", r.coneCulledMedian)
        .Int("culls_more_than_cone", r.envCulledMedian > r.coneCulledMedian ? 1 : 0)
        .Num("internal_prune_share", r.internalShare)
        .Num("envelope_query_ms_median", r.envMs).Num("u2_query_ms_median", r.u2Ms)
        .Num("query_time_ratio_vs_u2", r.u2Ms > 0.0 ? r.envMs / r.u2Ms : std::numeric_limits<double>::quiet_NaN())
        .Int("truncated_queries", static_cast<long long>(r.truncated));
    return o.Dump(4);
}

int RunEnvelope(int argc, char** argv) {
    const Args args(argc, argv);
    EnvelopeArgs a;
    a.meshes = SplitCsv(args.Str("meshes", "bunny,dragon_res4,dragon_res1"));
    a.field = args.Str("field");
    a.fieldDir = args.Str("field-dir");
    a.fieldOnnx = args.Str("field-onnx");
    a.out = args.Str("out");
    a.smoke = args.Has("smoke");
    a.views = static_cast<std::uint32_t>(std::max(1LL, args.Int("views", a.smoke ? 16 : 256)));
    a.resolution = static_cast<std::uint32_t>(std::max(16LL, args.Int("resolution", a.smoke ? 128 : 256)));
    a.reps = static_cast<std::uint32_t>(std::max(1LL, args.Int("reps", a.smoke ? 3 : 15)));
    a.bakeLevel = static_cast<std::uint32_t>(std::clamp(args.Int("bake-level", a.smoke ? 3 : 4), 0LL, 6LL));
    a.heldOutLevel = static_cast<std::uint32_t>(std::clamp(args.Int("held-out-level", a.smoke ? 4 : 5), 0LL, 7LL));
    a.seed = static_cast<std::uint64_t>(std::max(0LL, args.Int("seed", 0)));
    a.weightSet = static_cast<std::size_t>(std::max(0LL, args.Int("weight-set", 0)));
    for (const std::string& k : args.Unused()) std::fprintf(stderr, "envelope: unknown argument --%s\n", k.c_str());
    if (a.out.empty() || (a.field.empty() && a.fieldDir.empty()) || a.meshes.empty() || !args.Unused().empty()) {
        std::fprintf(stderr, "usage: nosp_svm_surface envelope --meshes LIST (--field F | --field-dir D) "
                             "[--field-onnx F] [--views N] [--seed S] [--resolution R] [--reps K] "
                             "[--bake-level L] [--held-out-level L] --out DIR [--smoke]\n");
        return kExitUsage;
    }
    const fs::path outDir(a.out);
    std::error_code ec;
    fs::create_directories(outDir, ec);

    const auto start = Clock::now();
    std::string meshes;
    for (const std::string& name : a.meshes) {
        MeshReport rep;
        const int rc = MeasureMesh(a, name, outDir, rep);
        if (rc != kExitOk) return rc;
        meshes += (meshes.empty() ? "" : ",\n") + MeshJson(rep);
        std::printf("envelope %s: %zu clusters, held-out viol %.4f %%, dP %.3f pp, dS %.3f pp, internal %.1f %%, "
                    "env %.4f ms vs U2 %.4f ms\n",
                    rep.name.c_str(), rep.clusters,
                    rep.bake.empty() || rep.bake[0].heldOutPairs == 0
                        ? 0.0 : 100.0 * double(rep.bake[0].heldOutViolations) / double(rep.bake[0].heldOutPairs),
                    rep.dPpp, rep.dSpp, 100.0 * rep.internalShare, rep.envMs, rep.u2Ms);
    }
    JsonObject root;
    root.Str("mode", "envelope").Bool("smoke", a.smoke).Int("ac_power", AcLineStatus() == 1 ? 1 : 0)
        .Str("power", PowerStatusLine()).Int("views_requested", a.views).Int("resolution", a.resolution)
        .Int("bake_level", a.bakeLevel).Int("held_out_level", a.heldOutLevel)
        .Num("elapsed_s", std::chrono::duration<double>(Clock::now() - start).count())
        .Raw("meshes", "[\n" + meshes + "\n]");
    if (!WriteText(outDir / "envelope_report.json", root.Dump())) return kExitError;
    return kExitOk;
}

} // namespace

NOSP_SVM_SURFACE_MODE(envelope, "U4 baked SH visibility envelopes (G-U4)", RunEnvelope);

} // namespace nosp::tools::svm_surface
