#include "nosp/neural/KnnProtoReplay.hpp"

#include "nosp/camera/ViewpointMetricProfiler.hpp"
#include "nosp/neural/ValidityRadiusMap.hpp" // ComputeMeshHash
#include "nosp/spatial/OptimalSliceEvaluator.hpp"
#include "nosp/spatial/PlaneBinCodec.hpp"
#include "nosp/spatial/SplitConstrainedBuilder.hpp"
#include "nosp/spatial/TraversalKernel.hpp"

#include <algorithm>
#include <chrono>
#include <cmath>
#include <cstdio>
#include <exception>
#include <sstream>
#include <utility>

namespace nosp::neural {
namespace {

KnnProtoReplaySetup Refuse(KnnProtoReplaySetup s, int code, std::string msg) {
    s.exitCode = code;
    s.error = std::move(msg);
    return s;
}

} // namespace

KnnProtoReplaySetup PrepareKnnProtoReplay(std::span<const nosp::spatial::Triangle> tris,
                                          const std::filesystem::path& prototypesFile) {
    KnnProtoReplaySetup s;
    if (tris.empty()) return Refuse(std::move(s), 3, "the replay mesh has no triangles");
    if (!std::filesystem::is_regular_file(prototypesFile)) {
        return Refuse(std::move(s), 2,
                      "prototypes \"" + prototypesFile.string() + "\" not found (no fallback predictor)");
    }
    const std::uint64_t meshHash = ComputeMeshHash(tris);
    try {
        s.solver = std::make_shared<const KnnPrototypeSolver>(KnnPrototypeSolver::Load(prototypesFile, meshHash));
    } catch (const std::exception& e) {
        const std::string what = e.what();
        // KnnPrototypeSolver::Load words the mesh-hash refusal "mesh mismatch: ..."; every
        // other failure is a missing / corrupt / unsupported file.
        const bool stale = what.find("mesh mismatch") != std::string::npos;
        return Refuse(std::move(s), stale ? 4 : 2,
                      std::string(stale ? "prototypes are STALE for this mesh: " : "prototypes not loadable: ") + what);
    }
    const KnnPrototypeSolver& solver = *s.solver;
    if (solver.Size() == 0) return Refuse(std::move(s), 2, "prototype file holds no prototypes");
    for (std::uint32_t i = 0; i < solver.Size(); ++i) {
        if (!spatial::IsValidPlaneBin(spatial::PlaneBin{ solver.Prototype(i).planeBin })) {
            return Refuse(std::move(s), 2,
                          "prototype " + std::to_string(i) + " carries a bin that is not an axis plane bin (< 153)");
        }
    }
    s.bounds = spatial::OptimalSliceEvaluator::ComputeSceneBounds(tris);
    s.keyCenter = { 0.5f * (s.bounds.min.x + s.bounds.max.x), 0.5f * (s.bounds.min.y + s.bounds.max.y),
                    0.5f * (s.bounds.min.z + s.bounds.max.z) };
    const float dx = s.bounds.max.x - s.bounds.min.x, dy = s.bounds.max.y - s.bounds.min.y,
                dz = s.bounds.max.z - s.bounds.min.z;
    s.keyRadius = 0.5f * std::sqrt(dx * dx + dy * dy + dz * dz);
    const KnnGateThresholds& t = solver.Thresholds();
    char buf[200];
    std::snprintf(buf, sizeof(buf), "%zu prototypes, k=%u, hit if agree >= %.4g, margin >= %.4g, dist <= %.4g",
                  solver.Size(), unsigned(t.k), double(t.agreeMin), double(t.marginMin), double(t.distMax));
    s.summary = buf;
    return s;
}

KnnProtoReplayRun RunKnnProtoReplay(std::span<const nosp::spatial::Triangle> tris, const ReplayConfig& cfg,
                                    const KnnProtoReplaySetup& setup) {
    KnnProtoReplayRun run;
    run.rows.reserve(cfg.frames);
    run.extra.reserve(cfg.frames);
    const KnnPrototypeSolver& solver = *setup.solver;
    std::vector<KnnHit> scratch(std::max<std::size_t>(1, solver.Thresholds().k));

    nosp::spatial::BuildArena arena;
    const nosp::spatial::BuildConfig buildCfg{};
    const nosp::spatial::FlatBVH sah = nosp::spatial::SplitConstrainedBuilder::BuildDefaultSAH(tris, buildCfg, arena);
    nosp::spatial::FlatBVH knnTree;
    std::uint16_t liveBin = kNoPlane;  // bin of the tree in knnTree; kNoPlane = none (SAH is live)
    bool liveIsSah = true;
    std::vector<char> seenBin(spatial::kPlaneBinCount, 0);

    camera::ViewpointProfilerConfig prof;
    prof.gridResolution = cfg.rayGrid;
    std::vector<Ray> rays;
    std::vector<nosp::spatial::RayHit> hits;

    for (std::uint32_t i = 0; i < cfg.frames; ++i) {
        ReplayRow row;
        row.frame = i;
        KnnProtoReplayRow ex;
        const Camera3D cam = ReplayCamera(setup.bounds, cfg, i, &row.azimuthDeg, &row.elevationDeg);
        const PoseKey key = MakePoseKey(cam.position, setup.keyCenter, setup.keyRadius);
        KnnGateDecision dec;
        const auto t0 = std::chrono::steady_clock::now();
        const KnnLookup look = solver.LookupWithSignals(key, scratch, dec);
        const auto t1 = std::chrono::steady_clock::now();
        row.inferenceMs = float(std::chrono::duration<double, std::milli>(t1 - t0).count());
        ex.hit = look.hit;
        ex.bin = look.planeBin;
        ex.prototype = look.prototype;
        ex.sAgree = dec.sAgree;
        ex.sMargin = dec.sMargin;
        ex.sDist = dec.sDist;
        row.gate = true;
        row.cacheHit = look.hit;
        row.inferenceRan = !look.hit;  // an inference was NEEDED; none runs in this mode
        if (look.hit) {
            ++run.hits;
            if (look.planeBin != liveBin) {
                ex.binChanged = true;
                const auto b0 = std::chrono::steady_clock::now();
                const spatial::PlaneBin bin{ look.planeBin };
                const spatial::SplitPlane plane = spatial::DecodePlaneBin(bin, setup.bounds);
                nosp::spatial::SplitConstrainedBuilder::BuildWithSplit(tris, plane, buildCfg, arena, knnTree);
                row.rebuildMs = float(
                    std::chrono::duration<double, std::milli>(std::chrono::steady_clock::now() - b0).count());
                row.rebuildRan = true;
                ++run.rebuilds;
                liveBin = look.planeBin;
                if (!nosp::spatial::HasUsableRoot(knnTree)) {
                    ex.degenerate = true;
                    ++run.degenerate;
                    liveIsSah = true;
                } else {
                    liveIsSah = false;
                    if (look.planeBin < seenBin.size()) seenBin[look.planeBin] = 1;
                }
                row.axis = int(spatial::PlaneBinAxis(bin));
                row.offset = float(spatial::PlaneBinOffsetIndex(bin)) / float(spatial::kPlaneBinAxisSteps);
            }
        } else {
            ++run.misses;
            liveBin = kNoPlane;  // fall through to the (absent) ONNX: SAH tree, rebuilt on the next hit
            liveIsSah = true;
        }

        rays.clear();
        camera::ViewpointMetricProfiler::GenerateRayGrid(cam, cfg.rayGrid, 1.0f, rays, 0);
        const nosp::spatial::FlatBVH& live = liveIsSah ? sah : knnTree;
        hits.assign(rays.size(), nosp::spatial::RayHit{});
        row.costTree = float(camera::ViewpointMetricProfiler::ProfileViewpoint(live, tris, rays, hits, prof).primaryCost);
        hits.assign(rays.size(), nosp::spatial::RayHit{});
        row.costSah = float(camera::ViewpointMetricProfiler::ProfileViewpoint(sah, tris, rays, hits, prof).primaryCost);
        run.rows.push_back(row);
        run.extra.push_back(ex);
    }
    for (const char s : seenBin) run.distinctBins += s ? 1u : 0u;
    return run;
}

std::string KnnProtoReplayCsv(const KnnProtoReplayRun& run) {
    std::ostringstream os;
    os << "frame,hit,bin,prototype,bin_changed,degenerate,s_agree,s_margin,s_dist\n";
    char buf[160];
    for (std::size_t i = 0; i < run.extra.size(); ++i) {
        const KnnProtoReplayRow& e = run.extra[i];
        std::snprintf(buf, sizeof(buf), "%u,%d,%d,%lld,%d,%d,%.9g,%.9g,%.9g\n", run.rows[i].frame, int(e.hit),
                      e.bin == kNoPlane ? -1 : int(e.bin),
                      e.prototype == kNoHit ? -1LL : static_cast<long long>(e.prototype), int(e.binChanged),
                      int(e.degenerate), double(e.sAgree), double(e.sMargin), double(e.sDist));
        os << buf;
    }
    return os.str();
}

std::string KnnProtoReplayMarkdown(const KnnProtoReplaySetup& setup, std::span<const ReplaySummary> summaries,
                                   std::span<const KnnProtoReplayRun> runs, const std::string& prototypesFile) {
    std::ostringstream os;
    os << "\n## kNN prototype predictor\n\nprototypes: `" << prototypesFile << "`  \n" << setup.summary << "  \n"
       << "hit = the voted bin builds the tree (rebuilt only when the bin changes); miss = an ONNX inference would "
          "be needed (counted as `inferences` above, none runs) and the tree falls back to SAH. The inference ms "
          "column is the lookup time.\n\n"
       << "| path | frames | hits | misses (inferences needed) | hit rate | tree builds | distinct bins | "
          "degenerate roots | mean C/C_SAH |\n"
       << "|---|---:|---:|---:|---:|---:|---:|---:|---:|\n";
    char buf[256];
    for (std::size_t i = 0; i < runs.size() && i < summaries.size(); ++i) {
        const KnnProtoReplayRun& r = runs[i];
        const double frames = double(summaries[i].frames);
        std::snprintf(buf, sizeof(buf), "| %s | %u | %u | %u | %.4f | %u | %u | %u | %.5f |\n",
                      summaries[i].path.c_str(), summaries[i].frames, r.hits, r.misses,
                      frames > 0.0 ? double(r.hits) / frames : 0.0, r.rebuilds, r.distinctBins, r.degenerate,
                      summaries[i].meanCostRatio);
        os << buf;
    }
    return os.str();
}

} // namespace nosp::neural
