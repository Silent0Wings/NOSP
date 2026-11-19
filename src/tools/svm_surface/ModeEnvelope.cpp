// `nosp_svm_surface envelope` — U4 of svm-curved-occlusion-split (gate G-U4 evidence).
// Contract owner: plan_svm_curved_occlusion_split.md Stage 2 Items 11-12, §4.8.
//
//   nosp_svm_surface envelope --meshes bunny,dragon_res4,dragon_res1
//                             (--field FILE | --field-dir DIR)   [DIR/<mesh>.nospfield]
//                             [--field-onnx FILE] [--views 256] [--seed 0]
//                             [--resolution 256] [--reps 15] [--weight-set 0]
//                             [--bake-level 4] [--held-out-level 5]
//                             [--expected-units N] [--cluster 64] --out DIR [--smoke]
//
// Per mesh:
//   * bake: one SH envelope per cluster and per cluster-BVH node from the TRAINED
//     field (rule 9: no synthetic path), at 1 distance band when every orbit pose
//     has the same radius, else 3 bands (radius quantiles 1/6, 1/2, 5/6); writes
//     <out>/<mesh>.nospenv keyed to the CRC32 of --field-onnx (or, when absent,
//     of the field file; recorded as `field_key_source`);
//   * fidelity, over `views` Fibonacci + repulsion orbit poses at the field's
//     frozen tau: P and S of the envelope's cluster set against the field's own
//     cluster set (f >= tau), scored in CLUSTER units exactly as ModeLabels builds
//     them and ModeEval scores them (NearFarSplitScore), on the winding-repaired
//     mesh, with the ModeLabels per-view near/far frame. S is S_ff (front-facing
//     frustum survivors skipped, plan §4.1; the fidelity criterion). S_all (all
//     frustum survivors skipped) is kept as context only. Views with no covered
//     pixel or no front-facing unit are skipped and counted (`degenerate_views`);
//   * hierarchy: share of pruned clusters pruned at INTERNAL nodes;
//   * normal cone: clusters the classic lossless cone test culls per view, its
//     measured P (must be 0) and S, against the envelope's;
//   * time: envelope Query vs U2's SurfacePrunedQuery (coefficients + Query),
//     median over views of the per-view median of `reps` repetitions.
// Writes <out>/envelope_report.json. Exit 0 when the measurement ran (the stage
// decides G-U4), 2 on bad usage / missing input / unit-count mismatch, 1 on an
// internal error.

#include "Common.hpp"
#include "Modes.hpp"
#include "../PowerStatus.hpp"

#include "nosp/camera/OrbitRig.hpp"
#include "nosp/render/FrustumExtractor.hpp"
#include "nosp/render/MeshAsset.hpp"
#include "nosp/spatial/ConditionalSurfaceField.hpp"
#include "nosp/spatial/DatasetProvenance.hpp" // ComputeFileSha256Hex
#include "nosp/spatial/DirectionalVisibilityEnvelope.hpp"
#include "nosp/spatial/MeshWindingCheck.hpp"
#include "nosp/spatial/NearFarSplitScore.hpp"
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
    std::size_t expectedUnits = 0; ///< cluster-unit count the field was trained on; 0 = not checked
    std::uint32_t clusterSize = 64; ///< triangles per cluster (ModeLabels --cluster)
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

struct MeshReport {
    std::string name, keySource;
    std::size_t triangles = 0, clusters = 0, nodes = 0;
    std::uint32_t views = 0, degenerateViews = 0, bands = 0;
    std::uint32_t windingFlipped = 0;
    bool windingOutward = false;
    double bakeSeconds = 0.0;
    std::vector<EnvelopeBandReport> bake;
    double dPpp = 0.0, dSffpp = 0.0, dSallpp = 0.0;
    double fieldP = 0.0, fieldSff = 0.0, fieldSall = 0.0;
    double envP = 0.0, envSff = 0.0, envSall = 0.0;
    double coneP = 0.0, coneSff = 0.0, coneSall = 0.0;
    double envCulledMedian = 0.0, coneCulledMedian = 0.0;
    double envMs = 0.0, u2Ms = 0.0;
    std::uint64_t truncated = 0;
    CullQueryTotals env;            ///< U4 counters summed over the views (one query per view)
    std::uint64_t frustumUnits = 0; ///< frustum-passing units summed over the views
};

double Median(std::vector<double> v) {
    if (v.empty()) return std::numeric_limits<double>::quiet_NaN();
    std::sort(v.begin(), v.end());
    const std::size_t m = v.size() / 2;
    return (v.size() % 2) ? v[m] : 0.5 * (v[m - 1] + v[m]);
}

/// Median reordering `v` in place (no copy): for the per-view timing buffers. NaN when empty.
double MedianInPlace(std::vector<double>& v) {
    if (v.empty()) return std::numeric_limits<double>::quiet_NaN();
    const std::size_t m = v.size() / 2;
    std::nth_element(v.begin(), v.begin() + std::ptrdiff_t(m), v.end());
    if (v.size() % 2) return v[m];
    return 0.5 * (*std::max_element(v.begin(), v.begin() + std::ptrdiff_t(m)) + v[m]);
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

    // Winding-repaired copy, the same set ModeLabels renders and scores (load time only).
    std::vector<Triangle> tris;
    const WindingReport wind = MeshWindingCheck::CheckAndRepair(mesh.mesh.triangles, tris);
    const TriangleClusterSet cs = TriangleClusterSet::Build(tris, { a.clusterSize });
    const std::vector<Vector3> centroids = cs.Centroids();
    const ConditionalSurfaceField field(params, centroids);
    const SurfacePrunedQuery u2(cs, field, a.weightSet);
    const std::span<const float> weights = params.WeightSet(a.weightSet);
    const std::size_t nc = cs.Clusters().size();
    if (a.expectedUnits != 0 && nc != a.expectedUnits) {
        std::fprintf(stderr, "envelope: '%s' builds %zu cluster units, --expected-units is %zu "
                             "(wrong mesh or wrong field for this unit set)\n",
                     name.c_str(), nc, a.expectedUnits);
        return kExitUsage;
    }
    std::vector<BoundingBox> boxes;
    boxes.reserve(nc);
    for (const Cluster& c : cs.Clusters()) boxes.push_back(c.box);

    camera::OrbitParams op;
    op.count = static_cast<int>(a.views);
    op.relaxSeed = a.seed;
    const auto poses = camera::OrbitRig::Generate(mesh.mesh.bounds, op);
    if (poses.empty()) return kExitError;
    const std::size_t V = poses.size();
    const Vector3 center = mesh.mesh.Center();
    const float radius = mesh.mesh.BoundingRadius();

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
    std::vector<std::uint8_t> drawnEnv(nc), drawnCone(nc);

    // Per-triangle stats from Gather, and per-cluster stats built as ModeLabels builds them
    // (pixels summed, frustum / front-facing flags OR-ed). All sized once, outside the view loop.
    std::vector<TriangleViewStats> triStats(tris.size());
    std::vector<TriangleViewStats> clusterStats(nc);
    for (std::size_t t = 0; t < tris.size(); ++t) {
        const Triangle& tr = tris[t];
        clusterStats[clusterOf[t]].area += 0.5f * Vector3Length(Vector3CrossProduct(Vector3Subtract(tr.v1, tr.v0),
                                                                                    Vector3Subtract(tr.v2, tr.v0)));
    }

    std::vector<double> dP, dSff, dSall, pF, sFf, saF, pE, sEf, saE, pC, sCf, saC;
    std::vector<double> envCulled, coneCulled, envTimes, u2Times, rTimes;
    for (std::vector<double>* v : { &dP, &dSff, &dSall, &pF, &sFf, &saF, &pE, &sEf, &saE, &pC, &sCf, &saC,
                                    &envCulled, &coneCulled, &envTimes, &u2Times }) {
        v->reserve(V);
    }
    rTimes.reserve(a.reps);
    std::uint32_t degenerateViews = 0;

    for (const auto& pose : poses) {
        const Camera3D& cam = pose.camera;
        const Vector3 eye = cam.position;
        // Same per-view near/far and frame as ModeLabels, so the labels and this scoring agree.
        const float dist = Vector3Distance(pose.position, center);
        const float nearDist = std::max(1e-3f * dist, 0.5f * (dist - radius));
        const float farDist = dist + 2.0f * radius;
        const Frustum fr = render::MakeFrustumFromCamera(cam, 1.0f, nearDist, farDist);
        const ViewFrame frame = VisibilityIdBuffer::MakeFrame(eye, pose.target, pose.up, cam.fovy, nearDist, farDist);
        const IdBufferView buf{ ids, depth, idc.resolution };
        if (!VisibilityIdBuffer::Render(tris, frame, idc, buf)) {
            ++degenerateViews;
            continue;
        }
        NearFarSplitScore::Gather(tris, buf, fr, frame, triStats);
        for (std::size_t c = 0; c < nc; ++c) {
            clusterStats[c].pixels = 0;
            clusterStats[c].frustumSurvivor = false;
            clusterStats[c].frontFacing = false;
        }
        for (std::size_t t = 0; t < tris.size(); ++t) {
            TriangleViewStats& cl = clusterStats[clusterOf[t]];
            cl.pixels += triStats[t].pixels;
            cl.frustumSurvivor = cl.frustumSurvivor || triStats[t].frustumSurvivor;
            cl.frontFacing = cl.frontFacing || triStats[t].frontFacing;
        }

        // Field score: the same entry point and key rule as ModeEval (near iff f >= tau).
        field.CoefficientsFor(weights, eye, theta);
        field.EvaluateUnits(theta, eye, f);
        const NearFarScore fieldScore = NearFarSplitScore::EvaluateKey(clusterStats, f, params.tau);
        if (fieldScore.degenerate) {
            ++degenerateViews;
            continue;
        }

        std::uint32_t frustumClusters = 0, coneCount = 0;
        for (std::size_t c = 0; c < nc; ++c) {
            const bool inF = fr.Intersects(boxes[c]);
            frustumClusters += inF ? 1u : 0u;
            const bool coneCull = NormalConeBackfacing(cones[c], eye);
            drawnCone[c] = (inF && !coneCull) ? 1u : 0u;
            coneCount += (inF && coneCull) ? 1u : 0u;
        }
        std::uint32_t n = 0;
        CullQueryStats st;
        env.Query(fr, eye, params.tau, out, n, st);
        rep.truncated += st.truncated ? 1u : 0u;
        rep.env.Add(st);
        rep.frustumUnits += frustumClusters;
        std::fill(drawnEnv.begin(), drawnEnv.end(), std::uint8_t{ 0 });
        for (std::uint32_t k = 0; k < n; ++k) drawnEnv[out[k]] = 1u;

        const NearFarScore envScore = NearFarSplitScore::EvaluateMask(clusterStats, drawnEnv);
        const NearFarScore coneScore = NearFarSplitScore::EvaluateMask(clusterStats, drawnCone);
        pF.push_back(fieldScore.pixelLoss); sFf.push_back(fieldScore.skipped); saF.push_back(fieldScore.skippedAll);
        pE.push_back(envScore.pixelLoss); sEf.push_back(envScore.skipped); saE.push_back(envScore.skippedAll);
        pC.push_back(coneScore.pixelLoss); sCf.push_back(coneScore.skipped); saC.push_back(coneScore.skippedAll);
        dP.push_back(double(envScore.pixelLoss) - double(fieldScore.pixelLoss));
        dSff.push_back(double(fieldScore.skipped) - double(envScore.skipped));
        dSall.push_back(double(fieldScore.skippedAll) - double(envScore.skippedAll));
        envCulled.push_back(double(frustumClusters - n));
        coneCulled.push_back(double(coneCount));

        // Timing: envelope query vs U2 (coefficients + pruned query).
        rTimes.clear();
        for (std::uint32_t r = 0; r < a.reps; ++r) {
            const auto s = Clock::now();
            env.Query(fr, eye, params.tau, out, n, st);
            rTimes.push_back(Ms(Clock::now() - s));
        }
        envTimes.push_back(MedianInPlace(rTimes));
        rTimes.clear();
        for (std::uint32_t r = 0; r < a.reps; ++r) {
            std::uint32_t n2 = 0;
            CullQueryStats ps;
            const auto s = Clock::now();
            field.CoefficientsFor(weights, eye, theta);
            u2.Query(fr, eye, theta, params.tau, outU2, n2, ps);
            rTimes.push_back(Ms(Clock::now() - s));
        }
        u2Times.push_back(MedianInPlace(rTimes));
    }

    rep.name = name;
    rep.triangles = tris.size();
    rep.clusters = nc;
    rep.nodes = cs.ClusterBvh().nodes.size();
    rep.views = static_cast<std::uint32_t>(pF.size());
    rep.degenerateViews = degenerateViews;
    rep.bands = static_cast<std::uint32_t>(cfg.bandRho.size());
    rep.windingFlipped = wind.flippedCount;
    rep.windingOutward = wind.outward;
    rep.dPpp = 100.0 * Median(dP);
    rep.dSffpp = 100.0 * Median(dSff);
    rep.dSallpp = 100.0 * Median(dSall);
    rep.fieldP = Median(pF); rep.fieldSff = Median(sFf); rep.fieldSall = Median(saF);
    rep.envP = Median(pE); rep.envSff = Median(sEf); rep.envSall = Median(saE);
    rep.coneP = Median(pC); rep.coneSff = Median(sCf); rep.coneSall = Median(saC);
    rep.envCulledMedian = Median(envCulled);
    rep.coneCulledMedian = Median(coneCulled);
    rep.envMs = Median(envTimes);
    rep.u2Ms = Median(u2Times);
    return kExitOk;
}

/// Share of pruned units that were pruned at INTERNAL nodes (same formula as the query report).
double InternalPruneShare(const CullQueryTotals& s) {
    const std::uint64_t pruned = s.unitsPrunedInternal + s.unitsPrunedLeaf + s.unitsPrunedAtUnit;
    return pruned ? double(s.unitsPrunedInternal) / double(pruned) : 0.0;
}

/// Shared cull counters with the same keys as the query report (ModeQuery.cpp): per-query
/// means over \p queries, plus the two ratios. Same formulas in both modes.
void AddSharedCullKeys(JsonObject& o, const CullQueryTotals& s, std::uint64_t queries, std::uint64_t frustumUnits,
                       std::uint64_t truncatedQueries, std::uint64_t stackOverflows) {
    const double q = queries ? double(queries) : 0.0;
    const auto perQuery = [q](std::uint64_t v) { return q > 0.0 ? double(v) / q : 0.0; };
    o.Num("nodes_visited_per_query", perQuery(s.nodesVisited))
        .Num("node_evals_per_query", perQuery(s.nodeEvals))
        .Num("unit_evals_per_query", perQuery(s.unitEvals))
        .Num("bound_evals_per_query", perQuery(s.boundEvals))
        .Num("subtrees_pruned_per_query", perQuery(s.subtreesPruned))
        .Num("subtrees_accepted_per_query", perQuery(s.subtreesAccepted))
        .Num("units_pruned_internal_per_query", perQuery(s.unitsPrunedInternal))
        .Num("units_accepted_internal_per_query", perQuery(s.unitsAcceptedInternal))
        .Num("units_pruned_leaf_per_query", perQuery(s.unitsPrunedLeaf))
        .Num("units_pruned_at_unit_per_query", perQuery(s.unitsPrunedAtUnit))
        .Num("units_out_per_query", perQuery(s.unitsOut))
        .Int("stack_overflows", static_cast<long long>(stackOverflows))
        .Int("truncated_queries", static_cast<long long>(truncatedQueries))
        .Num("internal_prune_share", InternalPruneShare(s))
        .Num("internal_resolve_fraction",
             frustumUnits ? double(s.UnitsResolvedAbove()) / double(frustumUnits) : 0.0);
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
        .Int("views", r.views).Int("degenerate_views", r.degenerateViews).Int("bands", r.bands)
        .Str("field_key_source", r.keySource)
        .Int("winding_flipped_faces", r.windingFlipped).Bool("winding_outward", r.windingOutward)
        .Num("bake_seconds", r.bakeSeconds).Int("bake_violations", static_cast<long long>(bakeViol))
        .Num("held_out_violation_pct", heldPairs ? 100.0 * double(heldViol) / double(heldPairs) : 0.0)
        .Num("fidelity_dP_pp", std::fabs(r.dPpp)).Num("fidelity_dS_pp", std::fabs(r.dSffpp))
        .Num("fidelity_dP_pp_signed", r.dPpp).Num("fidelity_dS_pp_signed", r.dSffpp)
        .Num("fidelity_dS_all_pp", std::fabs(r.dSallpp)).Num("fidelity_dS_all_pp_signed", r.dSallpp)
        .Str("s_definition", "cluster units (ModeLabels cluster stats, NearFarSplitScore::EvaluateKey/EvaluateMask as "
                             "ModeEval); s_ff = S_ff (front-facing frustum survivors skipped, winding-repaired); "
                             "s_all = S_all (all frustum survivors skipped), context only")
        .Num("field_P_median", r.fieldP).Num("field_s_ff_median", r.fieldSff).Num("field_s_all_median", r.fieldSall)
        .Num("envelope_P_median", r.envP).Num("envelope_s_ff_median", r.envSff)
        .Num("envelope_s_all_median", r.envSall)
        .Num("cone_P_median", r.coneP).Num("cone_s_ff_median", r.coneSff).Num("cone_s_all_median", r.coneSall)
        .Num("envelope_culled_clusters_median", r.envCulledMedian)
        .Num("cone_culled_clusters_median", r.coneCulledMedian)
        .Int("culls_more_than_cone", r.envCulledMedian > r.coneCulledMedian ? 1 : 0)
        .Num("envelope_query_ms_median", r.envMs).Num("u2_query_ms_median", r.u2Ms)
        .Num("query_time_ratio_vs_u2", r.u2Ms > 0.0 ? r.envMs / r.u2Ms : std::numeric_limits<double>::quiet_NaN());
    AddSharedCullKeys(o, r.env, r.views, r.frustumUnits, r.truncated, r.env.stackOverflows);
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
    a.expectedUnits = static_cast<std::size_t>(std::max(0LL, args.Int("expected-units", 0)));
    a.clusterSize = static_cast<std::uint32_t>(std::max(1LL, args.Int("cluster", 64)));
    for (const std::string& k : args.Unused()) std::fprintf(stderr, "envelope: unknown argument --%s\n", k.c_str());
    if (a.out.empty() || (a.field.empty() && a.fieldDir.empty()) || a.meshes.empty() || !args.Unused().empty()) {
        std::fprintf(stderr, "usage: nosp_svm_surface envelope --meshes LIST (--field F | --field-dir D) "
                             "[--field-onnx F] [--views N] [--seed S] [--resolution R] [--reps K] "
                             "[--bake-level L] [--held-out-level L] [--expected-units N] [--cluster N] "
                             "--out DIR [--smoke]\n");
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
        std::printf("envelope %s: %zu clusters, held-out viol %.4f %%, dP %.3f pp, dS_ff %.3f pp, internal %.1f %%, "
                    "env %.4f ms vs U2 %.4f ms\n",
                    rep.name.c_str(), rep.clusters,
                    rep.bake.empty() || rep.bake[0].heldOutPairs == 0
                        ? 0.0 : 100.0 * double(rep.bake[0].heldOutViolations) / double(rep.bake[0].heldOutPairs),
                    rep.dPpp, rep.dSffpp, 100.0 * InternalPruneShare(rep.env), rep.envMs, rep.u2Ms);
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
