#pragma once

// Bucket predictor path of the runtime replay (backlog `cached-partition-buckets`, sub-task
// `heldout-and-paths`).
//
// `nosp_runtime_replay --predictor buckets --buckets PATH.nospbkt` plays the scripted camera paths
// with the no-inference BucketPartitionCache (n prebuilt trees, O(1) cube-map region lookup,
// K = 3 hysteresis, flip = index swap). No model, no oracle search, no tree build during the replay.
// Per frame the camera goes through BucketPartitionCache::Update; the live tree is the active
// bucket's. cost_tree is that tree and cost_sah the SAH tree, on the same rays.
// Columns: gate = true every frame (the lookup has no refit gate), cache_hit = true (the table
// always answers), inference_ran = false and rebuild_ran = false (a flip is an index swap, not a
// build; flips are counted in the _buckets.csv / report), inference_ms = the lookup time.
//
// Refusals (exit codes follow nosp_runtime_replay):
//   2  .nospbkt missing, truncated, bad magic / version / CRC / dimensions, a degenerate bucket plane
//   4  the file was selected on a different mesh (mesh hash differs from the replay mesh)

#include "nosp/neural/RuntimeReplay.hpp"
#include "nosp/spatial/BucketPartitionCache.hpp"

#include <cstdint>
#include <filesystem>
#include <memory>
#include <span>
#include <string>
#include <vector>

namespace nosp::neural {

struct BucketReplaySetup {
    int exitCode = 0;
    std::string error;
    std::shared_ptr<nosp::spatial::BucketPartitionCache> cache; ///< runtime state is reset per run
    BoundingBox bounds{};
    std::string summary;  ///< "N buckets, tree memory ..." for the report
};

/// Loads the `.nospbkt` (CRC, version and mesh-hash checked) and builds its trees over `tris`,
/// which must outlive the setup.
[[nodiscard]] BucketReplaySetup PrepareBucketReplay(std::span<const nosp::spatial::Triangle> tris,
                                                    const std::filesystem::path& bucketsFile,
                                                    const nosp::spatial::BucketCacheConfig& config = {});

struct BucketReplayRow {
    std::uint8_t lookup = 0;     ///< the cube-map bucket under the camera
    std::uint8_t active = 0;     ///< the bucket whose tree is live after hysteresis
    bool flipped = false;        ///< the active bucket changed this frame
    bool held = false;           ///< a different candidate was held back by hysteresis
};

struct BucketReplayRun {
    std::vector<ReplayRow> rows;
    std::vector<BucketReplayRow> extra;  ///< parallel to rows
    std::uint64_t flips = 0, heldFrames = 0, marginFlips = 0;
    std::uint32_t distinctBuckets = 0;   ///< buckets that were active on at least one frame
    double flipsPerSec = 0.0;
};

[[nodiscard]] BucketReplayRun RunBucketReplay(std::span<const nosp::spatial::Triangle> tris, const ReplayConfig& cfg,
                                              const BucketReplaySetup& setup);

/// frame,lookup,active,flipped,held (deterministic).
[[nodiscard]] std::string BucketReplayCsv(const BucketReplayRun& run);
[[nodiscard]] std::string BucketReplayMarkdown(const BucketReplaySetup& setup, std::span<const ReplaySummary> summaries,
                                               std::span<const BucketReplayRun> runs, const std::string& bucketsFile);

} // namespace nosp::neural
