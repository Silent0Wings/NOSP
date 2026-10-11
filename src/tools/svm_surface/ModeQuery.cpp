// `nosp_svm_surface query` — U2 of svm-curved-occlusion-split (gate G-Q evidence)
// and `nosp_svm_surface bench` — the U2 render bench (gate G3c), whose body
// lives in src/benchmark/SurfaceCullRenderBench.cpp.
// Contract owner: plan_svm_curved_occlusion_split.md Stage 2 Items 7-8.
//
//   nosp_svm_surface query --meshes bunny,dragon_res4,dragon_res1
//                          (--field FILE | --field-dir DIR)   [DIR/<mesh>.nospfield]
//                          [--views 256] [--seed 0] [--taus frozen,q25,q75]
//                          [--reps 15] [--weight-set 0] --out DIR [--smoke]
//
// Per mesh, over `views` Fibonacci + repulsion orbit poses (OrbitRig, relaxSeed
// = seed) and every requested tau (`frozen` = the field file's tau, `qNN` = the
// NN-th percentile of that view's flat cluster f, or a plain number):
//   * parity: the conservative pruned set against U1's flat evaluation
//     (ConditionalSurfaceField::EvaluateUnits + the shared frustum test).
//     Clusters within the float tie band |f - tau| <= 1e-5 * sum|theta| are
//     counted separately (`tie_band_clusters`), never as mismatches;
//     the pruned set against SurfacePrunedQuery::QueryFlat (same rows) must be
//     IDENTICAL (`pruned_vs_flat_exact_mismatches`);
//   * time: flat = Coefficients + EvaluateUnits + frustum loop; pruned =
//     Coefficients + Query; masked = U2b QueryMasked with the nearest bin mask;
//     median over views of the per-view median of `reps` repetitions;
//   * U2b: masks for 162 direction bins (IcosphereNormals(2) and their
//     antipodes) at the median orbit radius, written to u2b_masks_<mesh>.bin,
//     and the median per-view disagreement of the nearest-bin mask against the
//     live pruned set (symmetric difference / frustum clusters);
//   * bound tightness per depth (bound_tightness.csv) at the first tau.
// Writes <out>/query_report.json. Exit 0 when the measurement ran (the stage
// decides G-Q), 2 on bad usage / missing input, 1 on an internal error.
//
// The field must be the TRAINED field (rule 9); this mode has no synthetic path.

#include "Modes.hpp"
#include "../PowerStatus.hpp"

#include "nosp/camera/OrbitRig.hpp"
#include "nosp/render/FrustumExtractor.hpp"
#include "nosp/render/MeshAsset.hpp"
#include "nosp/spatial/ConditionalSurfaceField.hpp"
#include "nosp/spatial/SplitFamily.hpp"
#include "nosp/spatial/SurfacePrunedQuery.hpp"
#include "nosp/spatial/TriangleClusterSet.hpp"

#include <algorithm>
#include <chrono>
#include <cmath>
#include <cstdint>
#include <cstdio>
#include <cstdlib>
#include <cstring>
#include <filesystem>
#include <fstream>
#include <string>
#include <vector>

namespace nosp::benchmark {
/// Defined in src/benchmark/SurfaceCullRenderBench.cpp (no main() there: the
/// file is part of the core glob, so it is dispatched as a mode of this tool).
int RunSurfaceCullBench(int argc, char** argv, int acLineStatus);
} // namespace nosp::benchmark

namespace nosp::tools::svm_surface {
namespace {

namespace fs = std::filesystem;
using namespace nosp::spatial;
using Clock = std::chrono::steady_clock;

struct QueryArgs {
    std::vector<std::string> meshes;
    std::string field;
    std::string fieldDir;
    std::string out;
    std::vector<std::string> taus{ "frozen", "q25", "q75" };
    std::uint32_t views = 256;
    std::uint64_t seed = 0;
    std::uint32_t reps = 15;
    std::size_t weightSet = 0;
    bool smoke = false;
};

std::vector<std::string> SplitCsv(const std::string& s) {
    std::vector<std::string> parts;
    std::size_t start = 0;
    while (start <= s.size()) {
        const std::size_t comma = s.find(',', start);
        const std::string item = s.substr(start, comma == std::string::npos ? std::string::npos : comma - start);
        if (!item.empty()) parts.push_back(item);
        if (comma == std::string::npos) break;
        start = comma + 1;
    }
    return parts;
}

int Usage(const char* why) {
    std::fprintf(stderr,
                 "nosp_svm_surface query: %s\n"
                 "usage: nosp_svm_surface query --meshes a,b (--field FILE | --field-dir DIR) --out DIR\n"
                 "       [--views N] [--seed S] [--taus frozen,q25,q75] [--reps R] [--weight-set K] [--smoke]\n",
                 why);
    return kExitUsage;
}

bool ParseArgs(int argc, char** argv, QueryArgs& a, std::string& err) {
    for (int i = 1; i < argc; ++i) {
        const std::string k = argv[i];
        auto next = [&](std::string& v) {
            if (i + 1 >= argc) { err = "missing value for " + k; return false; }
            v = argv[++i];
            return true;
        };
        std::string v;
        if (k == "--smoke") { a.smoke = true; continue; }
        if (!next(v)) return false;
        if (k == "--meshes") a.meshes = SplitCsv(v);
        else if (k == "--field") a.field = v;
        else if (k == "--field-dir") a.fieldDir = v;
        else if (k == "--out") a.out = v;
        else if (k == "--taus") a.taus = SplitCsv(v);
        else if (k == "--views") a.views = static_cast<std::uint32_t>(std::strtoul(v.c_str(), nullptr, 10));
        else if (k == "--seed") a.seed = std::strtoull(v.c_str(), nullptr, 10);
        else if (k == "--reps") a.reps = static_cast<std::uint32_t>(std::strtoul(v.c_str(), nullptr, 10));
        else if (k == "--weight-set") a.weightSet = static_cast<std::size_t>(std::strtoul(v.c_str(), nullptr, 10));
        else { err = "unknown argument " + k; return false; }
    }
    if (a.meshes.empty()) { err = "--meshes is required"; return false; }
    if (a.out.empty()) { err = "--out is required"; return false; }
    if (a.field.empty() == a.fieldDir.empty()) { err = "give exactly one of --field / --field-dir"; return false; }
    if (!a.field.empty() && a.meshes.size() != 1) { err = "--field takes one mesh; use --field-dir for several"; return false; }
    if (a.taus.empty()) { err = "--taus is empty"; return false; }
    if (a.smoke) {
        a.views = std::min<std::uint32_t>(a.views, 16);
        a.reps = std::min<std::uint32_t>(a.reps, 3);
    }
    a.views = std::max<std::uint32_t>(a.views, 1);
    a.reps = std::max<std::uint32_t>(a.reps, 1);
    return true;
}

/// "bunny", "dragon_resN", or a path to an OBJ file.
render::MeshLoadResult LoadNamedMesh(const std::string& name) {
    if (name == "bunny") return render::LoadBunnyMesh();
    if (name.rfind("dragon_res", 0) == 0) {
        const std::string path = render::ResolveAssetPath("external/3d/" + name + ".obj.txt");
        if (path.empty()) return {};
        return render::LoadObjMesh(path);
    }
    return render::LoadObjMesh(name);
}

double Median(std::vector<double> v) {
    if (v.empty()) return 0.0;
    std::sort(v.begin(), v.end());
    const std::size_t m = v.size() / 2;
    return (v.size() % 2) ? v[m] : 0.5 * (v[m - 1] + v[m]);
}

double Ms(Clock::duration d) { return std::chrono::duration<double, std::milli>(d).count(); }

/// The 162 U2b direction bins: IcosphereNormals(2) (81, antipode-deduplicated)
/// and their negations.
std::vector<Vector3> BinDirections() {
    std::vector<Vector3> dirs = IcosphereNormals(2);
    const std::size_t n = dirs.size();
    for (std::size_t i = 0; i < n; ++i) dirs.push_back({ -dirs[i].x, -dirs[i].y, -dirs[i].z });
    return dirs;
}

std::size_t NearestBin(const std::vector<Vector3>& bins, Vector3 dir) {
    std::size_t best = 0;
    float bestDot = -2.0f;
    for (std::size_t b = 0; b < bins.size(); ++b) {
        const float d = bins[b].x * dir.x + bins[b].y * dir.y + bins[b].z * dir.z;
        if (d > bestDot) { bestDot = d; best = b; }
    }
    return best;
}

struct MeshReport {
    std::string name;
    std::size_t triangles = 0, clusters = 0, nodes = 0;
    std::uint32_t D = 0, views = 0;
    float lipschitz = 0.0f;
    std::uint64_t queries = 0, setMismatches = 0, exactMismatches = 0, tieBand = 0, overflows = 0;
    double flatMs = 0.0, prunedMs = 0.0, maskedMs = 0.0;
    double internalResolveFraction = 0.0, evalsPruned = 0.0, evalsFlat = 0.0;
    double binnedDisagreement = 0.0;
    std::vector<BoundTightnessLevel> tightness;
};

bool WriteMasks(const fs::path& path, const std::vector<Vector3>& bins, float radius,
                const std::vector<std::vector<std::uint64_t>>& masks, std::size_t clusters) {
    std::ofstream f(path, std::ios::binary);
    if (!f) return false;
    const char magic[8] = { 'N', 'O', 'S', 'P', 'M', 'S', 'K', '1' };
    f.write(magic, 8);
    const std::uint32_t header[3] = { static_cast<std::uint32_t>(bins.size()),
                                      static_cast<std::uint32_t>(clusters),
                                      static_cast<std::uint32_t>(masks.empty() ? 0 : masks[0].size()) };
    f.write(reinterpret_cast<const char*>(header), sizeof(header));
    f.write(reinterpret_cast<const char*>(&radius), sizeof(radius));
    for (const Vector3& d : bins) f.write(reinterpret_cast<const char*>(&d), sizeof(float) * 3);
    for (const auto& m : masks) f.write(reinterpret_cast<const char*>(m.data()), std::streamsize(m.size() * 8));
    return bool(f);
}

int MeasureMesh(const QueryArgs& a, const std::string& name, const fs::path& outDir, MeshReport& rep) {
    const render::MeshLoadResult mesh = LoadNamedMesh(name);
    if (!mesh.ok || mesh.mesh.triangles.empty()) {
        std::fprintf(stderr, "query: cannot load mesh '%s'\n", name.c_str());
        return kExitUsage;
    }
    const fs::path fieldPath = a.field.empty() ? fs::path(a.fieldDir) / (name + ".nospfield") : fs::path(a.field);
    FieldParams params;
    std::string err;
    if (!LoadFieldFile(fieldPath, params, &err)) {
        std::fprintf(stderr, "query: cannot load field '%s': %s\n", fieldPath.string().c_str(), err.c_str());
        return kExitUsage;
    }
    if (a.weightSet >= params.WeightSetCount()) {
        std::fprintf(stderr, "query: weight set %zu out of range (%zu sets)\n", a.weightSet, params.WeightSetCount());
        return kExitUsage;
    }

    const std::vector<spatial::Triangle>& tris = mesh.mesh.triangles;
    const TriangleClusterSet cs = TriangleClusterSet::Build(tris);
    const std::vector<Vector3> centroids = cs.Centroids();
    const ConditionalSurfaceField field(params, centroids);
    const SurfacePrunedQuery q(cs, field, a.weightSet);
    const std::span<const float> weights = params.WeightSet(a.weightSet);

    std::vector<BoundingBox> boxes;
    boxes.reserve(cs.Clusters().size());
    for (const Cluster& c : cs.Clusters()) boxes.push_back(c.box);

    camera::OrbitParams op;
    op.count = static_cast<int>(a.views);
    op.relaxSeed = a.seed;
    const auto poses = camera::OrbitRig::Generate(mesh.mesh.bounds, op);
    if (poses.empty()) return kExitError;

    const std::size_t nc = q.ClusterCount();
    rep.name = name;
    rep.triangles = tris.size();
    rep.clusters = nc;
    rep.nodes = q.NodeCount();
    rep.D = params.D;
    rep.views = static_cast<std::uint32_t>(poses.size());
    rep.lipschitz = q.LipschitzX();

    std::vector<float> theta(q.CoeffCount()), fU1(nc), sortedF(nc);
    std::vector<std::uint32_t> out(nc), flatMine(nc), flatU1(nc), masked(nc);
    std::vector<double> flatTimes, prunedTimes, maskedTimes, perViewFlat, perViewPruned, perViewMasked, disagreements;
    std::vector<std::uint8_t> inLive(nc);
    std::uint64_t frustumClusters = 0, resolvedAbove = 0, evalsPruned = 0, evalsFlat = 0;

    // U2b masks at the median orbit radius.
    const std::vector<Vector3> bins = BinDirections();
    std::vector<double> radii;
    for (const auto& p : poses) radii.push_back(p.radius);
    const float binRadius = static_cast<float>(Median(radii));
    const Vector3 c = params.frame.center;
    std::vector<std::vector<std::uint64_t>> masks;
    masks.reserve(bins.size());
    for (const Vector3& d : bins) {
        const Vector3 eye{ c.x + binRadius * d.x, c.y + binRadius * d.y, c.z + binRadius * d.z };
        field.CoefficientsFor(weights, eye, theta);
        masks.push_back(q.BakeFrontMask(eye, theta, params.tau));
    }
    WriteMasks(outDir / ("u2b_masks_" + name + ".bin"), bins, binRadius, masks, nc);

    for (std::size_t pi = 0; pi < poses.size(); ++pi) {
        const Camera3D& cam = poses[pi].camera;
        const Frustum fr = render::MakeFrustumFromCamera(cam, 1.0f, 1e-3f, 1e4f);
        const Vector3 eye = cam.position;
        field.CoefficientsFor(weights, eye, theta);
        field.EvaluateUnits(theta, eye, fU1);
        double sAbs = 0.0;
        for (float v : theta) sAbs += std::fabs(v);
        const float tieBand = static_cast<float>(1e-5 * sAbs);
        sortedF = fU1;
        std::sort(sortedF.begin(), sortedF.end());

        perViewFlat.clear();
        perViewPruned.clear();
        perViewMasked.clear();
        for (std::size_t ti = 0; ti < a.taus.size(); ++ti) {
            const std::string& spec = a.taus[ti];
            float tau = params.tau;
            if (spec == "frozen") {
                tau = params.tau;
            } else if (spec.size() > 1 && spec[0] == 'q') {
                const double pct = std::clamp(std::atof(spec.c_str() + 1), 0.0, 100.0);
                tau = sortedF[std::min(nc - 1, static_cast<std::size_t>(pct / 100.0 * double(nc - 1) + 0.5))];
            } else {
                tau = static_cast<float>(std::atof(spec.c_str()));
            }
            ++rep.queries;

            std::uint32_t n = 0, nMine = 0, nU1 = 0;
            PrunedQueryStats st;
            q.Query(fr, eye, theta, tau, out, n, st);
            q.QueryFlat(fr, eye, theta, tau, flatMine, nMine);
            rep.overflows += st.stackOverflows;
            resolvedAbove += st.clustersResolvedAbove;
            evalsPruned += st.surfaceEvals;

            std::vector<std::uint32_t> a1(out.begin(), out.begin() + n), a2(flatMine.begin(), flatMine.begin() + nMine);
            std::sort(a1.begin(), a1.end());
            std::sort(a2.begin(), a2.end());
            if (a1 != a2) ++rep.exactMismatches;

            std::fill(inLive.begin(), inLive.end(), 0);
            for (std::uint32_t j : a1) inLive[j] = 1;
            std::uint32_t frustumCount = 0;
            for (std::size_t j = 0; j < nc; ++j) {
                if (!fr.Intersects(boxes[j])) continue;
                ++frustumCount;
                const bool u1 = fU1[j] >= tau;
                if (u1 != (inLive[j] != 0)) {
                    if (std::fabs(fU1[j] - tau) <= tieBand) ++rep.tieBand;
                    else ++rep.setMismatches;
                }
            }
            frustumClusters += frustumCount;
            evalsFlat += nc; // the flat GEMV evaluates every cluster

            if (ti == 0) {
                // U2b disagreement: nearest-bin mask (baked at the frozen tau) vs live set.
                const Vector3 dir{ eye.x - c.x, eye.y - c.y, eye.z - c.z };
                const auto& mask = masks[NearestBin(bins, dir)];
                std::uint32_t nm = 0;
                PrunedQueryStats stm;
                q.QueryMasked(fr, mask, masked, nm, stm);
                std::uint32_t diff = 0;
                for (std::uint32_t k = 0; k < nm; ++k) diff += inLive[masked[k]] ? 0u : 1u;
                diff += n - (nm - diff);
                disagreements.push_back(frustumCount ? double(diff) / frustumCount : 0.0);
                if (spec != "frozen") disagreements.back() = -1.0; // only meaningful at the baked tau
            }

            // Timing (repetitions; the first query above already warmed the caches).
            std::vector<double> tf, tp, tm;
            for (std::uint32_t r = 0; r < a.reps; ++r) {
                nU1 = 0;
                auto t0 = Clock::now();
                field.CoefficientsFor(weights, eye, theta);
                field.EvaluateUnits(theta, eye, fU1);
                for (std::size_t j = 0; j < nc; ++j)
                    if (fr.Intersects(boxes[j]) && fU1[j] >= tau) flatU1[nU1++] = static_cast<std::uint32_t>(j);
                auto t1 = Clock::now();
                field.CoefficientsFor(weights, eye, theta);
                q.Query(fr, eye, theta, tau, out, n, st);
                auto t2 = Clock::now();
                const auto& mask = masks[NearestBin(bins, { eye.x - c.x, eye.y - c.y, eye.z - c.z })];
                std::uint32_t nm = 0;
                PrunedQueryStats stm;
                q.QueryMasked(fr, mask, masked, nm, stm);
                auto t3 = Clock::now();
                tf.push_back(Ms(t1 - t0));
                tp.push_back(Ms(t2 - t1));
                tm.push_back(Ms(t3 - t2));
            }
            perViewFlat.push_back(Median(tf));
            perViewPruned.push_back(Median(tp));
            perViewMasked.push_back(Median(tm));
        }
        flatTimes.push_back(Median(perViewFlat));
        prunedTimes.push_back(Median(perViewPruned));
        maskedTimes.push_back(Median(perViewMasked));

        const auto levels = q.BoundTightness(fr, eye, theta, params.tau);
        if (rep.tightness.size() < levels.size()) rep.tightness.resize(levels.size());
        for (const auto& lv : levels) {
            auto& s = rep.tightness[lv.depth];
            s.depth = lv.depth;
            s.nodes += lv.nodes;
            s.resolved += lv.resolved;
            s.meanBoundHalfWidth += lv.meanBoundHalfWidth * lv.nodes;
            s.meanActualHalfRange += lv.meanActualHalfRange * lv.nodes;
        }
    }
    for (auto& s : rep.tightness) {
        if (s.nodes == 0) continue;
        s.meanBoundHalfWidth /= s.nodes;
        s.meanActualHalfRange /= s.nodes;
    }
    std::vector<double> validDis;
    for (double d : disagreements) if (d >= 0.0) validDis.push_back(d);

    rep.flatMs = Median(flatTimes);
    rep.prunedMs = Median(prunedTimes);
    rep.maskedMs = Median(maskedTimes);
    rep.internalResolveFraction = frustumClusters ? double(resolvedAbove) / double(frustumClusters) : 0.0;
    rep.evalsPruned = rep.queries ? double(evalsPruned) / double(rep.queries) : 0.0;
    rep.evalsFlat = rep.queries ? double(evalsFlat) / double(rep.queries) : 0.0;
    rep.binnedDisagreement = Median(validDis);
    return kExitOk;
}

int RunQuery(int argc, char** argv) {
    QueryArgs a;
    std::string err;
    if (!ParseArgs(argc, argv, a, err)) return Usage(err.c_str());
    const fs::path outDir(a.out);
    std::error_code ec;
    fs::create_directories(outDir, ec);
    const auto t0 = Clock::now();

    std::vector<MeshReport> reports;
    for (const std::string& m : a.meshes) {
        MeshReport rep;
        const int rc = MeasureMesh(a, m, outDir, rep);
        if (rc != kExitOk) return rc;
        std::printf("query %-12s clusters %zu nodes %zu D %u L %.3f: queries %llu, set mismatches %llu "
                    "(tie band %llu, pruned!=flat-rows %llu), flat %.4f ms, pruned %.4f ms, masked %.4f ms, "
                    "resolved above leaves %.1f%%, U2b disagreement %.4f\n",
                    rep.name.c_str(), rep.clusters, rep.nodes, rep.D, double(rep.lipschitz),
                    (unsigned long long)rep.queries, (unsigned long long)rep.setMismatches,
                    (unsigned long long)rep.tieBand, (unsigned long long)rep.exactMismatches, rep.flatMs,
                    rep.prunedMs, rep.maskedMs, 100.0 * rep.internalResolveFraction, rep.binnedDisagreement);
        reports.push_back(std::move(rep));
    }
    const double elapsed = std::chrono::duration<double>(Clock::now() - t0).count();
    const int ac = AcLineStatus();

    FILE* csv = std::fopen((outDir / "bound_tightness.csv").string().c_str(), "w");
    if (csv) {
        std::fprintf(csv, "mesh,depth,nodes,resolved_pct,mean_L_r,mean_actual_half_range\n");
        for (const auto& r : reports)
            for (const auto& s : r.tightness)
                if (s.nodes)
                    std::fprintf(csv, "%s,%u,%u,%.4f,%.6g,%.6g\n", r.name.c_str(), s.depth, s.nodes,
                                 100.0 * s.resolved / s.nodes, s.meanBoundHalfWidth, s.meanActualHalfRange);
        std::fclose(csv);
    }

    FILE* js = std::fopen((outDir / "query_report.json").string().c_str(), "w");
    if (!js) return kExitError;
    std::fprintf(js, "{\n  \"tool\": \"nosp_svm_surface query\",\n  \"smoke\": %s,\n  \"seed\": %llu,\n"
                     "  \"ac_power\": %d,\n  \"elapsed_s\": %.3f,\n  \"timing_note\": \"steady_clock, median over views of "
                     "per-view median of %u reps; flat = Coefficients + EvaluateUnits + frustum loop, pruned = "
                     "Coefficients + Query\",\n  \"meshes\": [\n",
                 a.smoke ? "true" : "false", (unsigned long long)a.seed, ac, elapsed, a.reps);
    for (std::size_t i = 0; i < reports.size(); ++i) {
        const auto& r = reports[i];
        std::fprintf(js, "    {\"name\": \"%s\", \"triangles\": %zu, \"clusters\": %zu, \"nodes\": %zu, \"D\": %u, "
                         "\"lipschitz\": %.6g, \"views\": %u, \"queries\": %llu, \"set_mismatches\": %llu, "
                         "\"pruned_vs_flat_exact_mismatches\": %llu, \"tie_band_clusters\": %llu, \"stack_overflows\": %llu, "
                         "\"flat_ms_median\": %.6g, \"pruned_ms_median\": %.6g, \"masked_ms_median\": %.6g, "
                         "\"internal_resolve_fraction\": %.6g, \"evals_per_query_pruned\": %.6g, "
                         "\"evals_per_query_flat\": %.6g, \"binned_disagreement_median\": %.6g}%s\n",
                     r.name.c_str(), r.triangles, r.clusters, r.nodes, r.D, double(r.lipschitz), r.views,
                     (unsigned long long)r.queries, (unsigned long long)(r.setMismatches + r.exactMismatches),
                     (unsigned long long)r.exactMismatches, (unsigned long long)r.tieBand,
                     (unsigned long long)r.overflows, r.flatMs, r.prunedMs, r.maskedMs, r.internalResolveFraction,
                     r.evalsPruned, r.evalsFlat, r.binnedDisagreement, i + 1 < reports.size() ? "," : "");
    }
    std::fprintf(js, "  ]\n}\n");
    std::fclose(js);
    std::printf("query: wrote %s (%.1f s, AC %d)\n", (outDir / "query_report.json").string().c_str(), elapsed, ac);
    return kExitOk;
}

int RunBench(int argc, char** argv) {
    return nosp::benchmark::RunSurfaceCullBench(argc, argv, AcLineStatus());
}

} // namespace

NOSP_SVM_SURFACE_MODE(query, "U2 surface-pruned query parity + timing (G-Q)", RunQuery);
NOSP_SVM_SURFACE_MODE(bench, "U2 render bench: full / sorted / pruned arms (G3c)", RunBench);

} // namespace nosp::tools::svm_surface
