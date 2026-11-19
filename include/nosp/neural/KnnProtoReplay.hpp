#pragma once

// kNN prototype predictor path of the runtime replay (backlog `knn-proto-runtime-replay-predictor`,
// onion-knn-prototype-solver, playground idea 32).
//
// `nosp_runtime_replay --predictor knn-proto --prototypes P.nospknn` plays the same scripted
// camera paths as the model paths. Per frame the camera's pose key is looked up in the
// KnnPrototypeSolver (Tier 0.5 cache, the hit rule stored in the file):
//   hit   -> the looked-up plane bin is decoded (DecodePlaneBin on the scene bounds, the
//            same AxisAligned plane the labeller scored) and the tree is built with
//            SplitConstrainedBuilder::BuildWithSplit -- the builder the model path uses.
//            The tree is rebuilt only when the bin changes.
//   miss  -> the cache cannot answer; the runtime would fall through to ONNX. No ONNX runs
//            in this mode, so the frame is counted as an `inference` (needed) and the
//            tree falls back to the SAH tree (cost ratio 1.0). A degenerate forced root
//            falls back the same way.
// Columns: gate = true every frame (the lookup has no refit gate), cache_hit = hit,
// inference_ran = miss (an inference was NEEDED, none ran), rebuild_ran = a tree was built.
// The inference_ms column holds the LOOKUP time per frame.
//
// Refusals (exit codes follow nosp_runtime_replay):
//   2  .nospknn missing, truncated, bad magic / version / CRC, a label that is not its
//      cost-vector winner, a prototype whose bin is not a valid axis bin
//   4  the file was built for a different mesh (mesh hash differs from the replay mesh)
// The pose-key frame (centre and half-diagonal of the scene bounds) is not stored in the
// file; the replay uses ComputeSceneBounds of the replay mesh, which the mesh-hash check
// ties to the mesh the prototypes were labelled on.

#include "nosp/neural/KnnConfidenceGate.hpp"
#include "nosp/neural/KnnPrototypeSolver.hpp"
#include "nosp/neural/RuntimeReplay.hpp"

#include <cstdint>
#include <filesystem>
#include <memory>
#include <span>
#include <string>
#include <vector>

namespace nosp::neural {

struct KnnProtoReplaySetup {
    int exitCode = 0;
    std::string error;
    std::shared_ptr<const KnnPrototypeSolver> solver;
    Vector3 keyCenter{ 0.0f, 0.0f, 0.0f };
    float keyRadius = 1.0f;
    BoundingBox bounds{};
    std::string summary;  ///< "N prototypes, k=K, thresholds ..." for the report
};

[[nodiscard]] KnnProtoReplaySetup PrepareKnnProtoReplay(std::span<const nosp::spatial::Triangle> tris,
                                                        const std::filesystem::path& prototypesFile);

struct KnnProtoReplayRow {
    std::uint16_t bin = kNoPlane;       ///< voted bin (also on a miss)
    std::uint32_t prototype = kNoHit;   ///< nearest prototype (Voronoi owner)
    bool hit = false;
    bool binChanged = false;            ///< hit with a bin different from the live tree's
    bool degenerate = false;            ///< forced root left one side empty -> SAH fallback
    float sAgree = 0.0f, sMargin = 0.0f, sDist = 0.0f;
};

struct KnnProtoReplayRun {
    std::vector<ReplayRow> rows;
    std::vector<KnnProtoReplayRow> extra;  ///< parallel to rows
    std::uint32_t hits = 0, misses = 0, rebuilds = 0, degenerate = 0, distinctBins = 0;
};

[[nodiscard]] KnnProtoReplayRun RunKnnProtoReplay(std::span<const nosp::spatial::Triangle> tris,
                                                  const ReplayConfig& cfg, const KnnProtoReplaySetup& setup);

/// frame,hit,bin,prototype,bin_changed,degenerate,s_agree,s_margin,s_dist (deterministic).
[[nodiscard]] std::string KnnProtoReplayCsv(const KnnProtoReplayRun& run);
[[nodiscard]] std::string KnnProtoReplayMarkdown(const KnnProtoReplaySetup& setup,
                                                 std::span<const ReplaySummary> summaries,
                                                 std::span<const KnnProtoReplayRun> runs,
                                                 const std::string& prototypesFile);

} // namespace nosp::neural
