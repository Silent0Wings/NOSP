#include "nosp/neural/BucketReplay.hpp"

#include "nosp/camera/ViewpointMetricProfiler.hpp"
#include "nosp/neural/ValidityRadiusMap.hpp" // ComputeMeshHash
#include "nosp/spatial/OptimalSliceEvaluator.hpp"
#include "nosp/spatial/SplitConstrainedBuilder.hpp"
#include "nosp/spatial/TraversalKernel.hpp"

#include <chrono>
#include <cstdio>
#include <exception>
#include <sstream>
#include <utility>

namespace nosp::neural {
namespace {

BucketReplaySetup Refuse(BucketReplaySetup s, int code, std::string msg) {
    s.exitCode = code;
    s.error = std::move(msg);
    return s;
}

} // namespace

BucketReplaySetup PrepareBucketReplay(std::span<const nosp::spatial::Triangle> tris,
                                      const std::filesystem::path& bucketsFile,
                                      const nosp::spatial::BucketCacheConfig& config) {
    BucketReplaySetup s;
    if (tris.empty()) return Refuse(std::move(s), 3, "the replay mesh has no triangles");
    if (!std::filesystem::is_regular_file(bucketsFile)) {
        return Refuse(std::move(s), 2, "buckets \"" + bucketsFile.string() + "\" not found (no fallback predictor)");
    }
    try {
        s.cache = std::make_shared<nosp::spatial::BucketPartitionCache>(
            nosp::spatial::BucketPartitionCache::Load(bucketsFile, tris, ComputeMeshHash(tris), config));
    } catch (const std::exception& e) {
        const std::string what = e.what();
        const bool stale = what.find("mesh mismatch") != std::string::npos;
        return Refuse(std::move(s), stale ? 4 : 2,
                      std::string(stale ? "buckets are STALE for this mesh: " : "buckets not loadable: ") + what);
    }
    s.bounds = nosp::spatial::OptimalSliceEvaluator::ComputeSceneBounds(tris);
    char buf[160];
    std::snprintf(buf, sizeof buf, "%zu buckets, %zu bytes of trees + cube map, hysteresis K=%u%s", s.cache->BucketCount(),
                  s.cache->TreeMemoryBytes(), unsigned(config.hysteresisFrames), config.cellMarginFlip ? " + one-cell margin" : "");
    s.summary = buf;
    return s;
}

BucketReplayRun RunBucketReplay(std::span<const nosp::spatial::Triangle> tris, const ReplayConfig& cfg,
                                const BucketReplaySetup& setup) {
    BucketReplayRun run;
    run.rows.reserve(cfg.frames);
    run.extra.reserve(cfg.frames);
    nosp::spatial::BucketPartitionCache& cache = *setup.cache;
    cache.ResetRuntimeState();

    nosp::spatial::BuildArena arena;
    const nosp::spatial::BuildConfig buildCfg{};
    const nosp::spatial::FlatBVH sah = nosp::spatial::SplitConstrainedBuilder::BuildDefaultSAH(tris, buildCfg, arena);

    camera::ViewpointProfilerConfig prof;
    prof.gridResolution = cfg.rayGrid;
    std::vector<Ray> rays;
    std::vector<nosp::spatial::RayHit> hits;
    std::vector<char> used(cache.BucketCount(), 0);

    std::uint64_t prevFlips = 0, prevHeld = 0;
    for (std::uint32_t i = 0; i < cfg.frames; ++i) {
        ReplayRow row;
        row.frame = i;
        BucketReplayRow ex;
        const Camera3D cam = ReplayCamera(setup.bounds, cfg, i, &row.azimuthDeg, &row.elevationDeg);
        const auto t0 = std::chrono::steady_clock::now();
        ex.lookup = cache.Lookup(cam);
        const nosp::spatial::FlatBVH& live = cache.Update(cam);
        row.inferenceMs = float(std::chrono::duration<double, std::milli>(std::chrono::steady_clock::now() - t0).count());
        ex.active = cache.ActiveBucket();
        const auto& tel = cache.Telemetry();
        ex.flipped = tel.flips != prevFlips;
        ex.held = tel.heldFrames != prevHeld;
        prevFlips = tel.flips;
        prevHeld = tel.heldFrames;
        if (ex.active < used.size()) used[ex.active] = 1;
        row.gate = true;
        row.cacheHit = true;
        row.inferenceRan = false;
        row.rebuildRan = false;

        rays.clear();
        camera::ViewpointMetricProfiler::GenerateRayGrid(cam, cfg.rayGrid, 1.0f, rays, 0);
        hits.assign(rays.size(), nosp::spatial::RayHit{});
        row.costTree = float(camera::ViewpointMetricProfiler::ProfileViewpoint(live, tris, rays, hits, prof).primaryCost);
        hits.assign(rays.size(), nosp::spatial::RayHit{});
        row.costSah = float(camera::ViewpointMetricProfiler::ProfileViewpoint(sah, tris, rays, hits, prof).primaryCost);
        run.rows.push_back(row);
        run.extra.push_back(ex);
    }
    run.flips = cache.Telemetry().flips;
    run.heldFrames = cache.Telemetry().heldFrames;
    run.marginFlips = cache.Telemetry().marginFlips;
    for (const char u : used) run.distinctBuckets += u ? 1u : 0u;
    const double seconds = cfg.hz > 0.0f ? double(cfg.frames) / double(cfg.hz) : 0.0;
    run.flipsPerSec = seconds > 0.0 ? double(run.flips) / seconds : 0.0;
    return run;
}

std::string BucketReplayCsv(const BucketReplayRun& run) {
    std::ostringstream os;
    os << "frame,lookup,active,flipped,held\n";
    for (std::size_t i = 0; i < run.extra.size(); ++i) {
        const BucketReplayRow& e = run.extra[i];
        os << run.rows[i].frame << ',' << int(e.lookup) << ',' << int(e.active) << ',' << int(e.flipped) << ','
           << int(e.held) << '\n';
    }
    return os.str();
}

std::string BucketReplayMarkdown(const BucketReplaySetup& setup, std::span<const ReplaySummary> summaries,
                                 std::span<const BucketReplayRun> runs, const std::string& bucketsFile) {
    std::ostringstream os;
    os << "\n## Cached partition buckets\n\nbuckets: `" << bucketsFile << "`  \n" << setup.summary << "  \n"
       << "Each frame's camera direction picks a bucket from the cube map; the active tree flips after K consecutive "
          "frames (or at once one cell inside the new region). No inference and no tree build run, so the "
          "`inferences` and `rebuilds` columns above are 0 by construction; a flip is an index swap. The inference "
          "ms column is the lookup + hysteresis time.\n\n"
       << "| path | frames | flips | flips/s | held frames | margin flips | buckets used | mean C/C_SAH |\n"
       << "|---|---:|---:|---:|---:|---:|---:|---:|\n";
    char buf[256];
    for (std::size_t i = 0; i < runs.size() && i < summaries.size(); ++i) {
        const BucketReplayRun& r = runs[i];
        std::snprintf(buf, sizeof buf, "| %s | %u | %llu | %.3f | %llu | %llu | %u | %.5f |\n", summaries[i].path.c_str(),
                      summaries[i].frames, static_cast<unsigned long long>(r.flips), r.flipsPerSec,
                      static_cast<unsigned long long>(r.heldFrames), static_cast<unsigned long long>(r.marginFlips),
                      r.distinctBuckets, summaries[i].meanCostRatio);
        os << buf;
    }
    return os.str();
}

} // namespace nosp::neural
