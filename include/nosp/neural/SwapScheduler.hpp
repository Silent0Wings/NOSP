#pragma once

// Runtime swap scheduler (plan_path_segment_swap_scheduler.md Stage 1 Item 7,
// Stage 2 Item 7). One resident tree slot + one staging slot, both reserved at
// Load to the bucket's largest tree. At each segment boundary the frame thread
// decides (Network: Model 5 via the worker thread; Fixed: a given event list,
// the lookup entrant) whether to issue a load; the load fills the staging slot
// on the worker thread; the slots swap at a SEGMENT boundary once the load is
// ready and the target segment has been reached. Issue, activation, dropping of
// blocked fixed events and stall counting follow spatial::RealizedCost exactly
// (SwapScheduleOracle.hpp), so a Simulated replay equals RealizedCost and can
// never beat the oracle. Late loads keep the old tree and count stall frames.
// A pending load is cancelled when the arc wraps back (arc01 decreases by more
// than half the path), so a path restart never blocks later decisions.
//
// Timing modes:
//   Simulated  a load is "ready" exactly LoadFrames(loadMs[k], frameMs) frames
//              after issue (the bytes are loaded synchronously at issue on the
//              calling thread), so a replay is deterministic and equals
//              spatial::RealizedCost for the same events (HTP G replay_matches_offline).
//   Async      the worker thread loads; ready = the worker finished. Real timing.
// Network inference always runs off the frame thread in Async mode; in
// Simulated mode it runs on the calling thread (offline replay only).
//
// ONNX contract (Model 5): input "swap_features" [1, F_in] float32; outputs
// "delta_logits" [1, H + 1] (index H = no swap within the horizon) and
// "target_logits" [1, K]. Metadata keys (OnnxMetadata), each checked against
// the bucket / config, a mismatch refuses the load: "nosp.swap.k",
// "nosp.swap.horizon", "nosp.swap.feature_layout", "nosp.swap.mesh_sha256",
// "nosp.swap.pose_sha256", "nosp.swap.segments" (N), "nosp.swap.grid" (M),
// "nosp.swap.alpha" (9 significant digits), "nosp.swap.segmentation_fp" (hex),
// "nosp.swap.lambda" (cfg.cost.lambda, relative tolerance 1e-9).
// Network features use the boundary frame's own arc01 (the value training rows
// were encoded with), not the nominal segment's arcStart.

#include "nosp/spatial/PathSegmentation.hpp"
#include "nosp/spatial/SwapBucket.hpp"
#include "nosp/spatial/SwapScheduleOracle.hpp"

#include <atomic>
#include <cstdint>
#include <filesystem>
#include <memory>
#include <span>
#include <string>
#include <vector>

namespace nosp::neural {

enum class SwapPolicy : std::uint8_t { Network = 0, Fixed = 1 };
enum class SwapTiming : std::uint8_t { Simulated = 0, Async = 1 };

struct SwapSchedulerConfig {
    std::uint32_t horizon = 8;
    SwapPolicy policy = SwapPolicy::Fixed;
    SwapTiming timing = SwapTiming::Simulated;
    spatial::BucketStore store = spatial::BucketStore::Disk;
    std::vector<spatial::SwapEvent> fixedEvents;  ///< Fixed policy: by issueSegment, plan-feasible
    std::uint8_t initialTree = 0;
    spatial::SwapCostModel cost{};               ///< loadMs / frameMs for Simulated timing
    Vector3 meshCenter{};
    float meshRadius = 1.0f;
};

struct SwapTelemetry {
    std::uint32_t swaps = 0, lateLoads = 0, stallFrames = 0, inferences = 0, frames = 0;
    double inferP99Us = 0.0, loadP99Ms = 0.0;  ///< Filled by Telemetry() from fixed-size rings
};

class SwapScheduler {
public:
    /// Opens the bucket (expected provenance checked when non-null), reserves
    /// both slots, loads initialTree into the resident slot, and (Network) opens
    /// the ONNX session and checks its metadata. `segmentation` is copied.
    [[nodiscard]] static std::unique_ptr<SwapScheduler> Load(const std::filesystem::path& bucket,
                                                             const std::filesystem::path& onnx,
                                                             const spatial::PathSegmentation& segmentation,
                                                             const spatial::SwapProvenance* expected,
                                                             const SwapSchedulerConfig& cfg, std::string& err);

    /// One frame. `arc01` = the frame's position on the nominal path. Returns
    /// the tree to traverse this frame. Frame thread: noexcept, no allocation,
    /// never blocks on the worker (Async).
    [[nodiscard]] const spatial::FlatBVH& Update(const Camera3D& camera, float arc01) noexcept;

    [[nodiscard]] std::uint8_t ActiveTree() const noexcept;
    /// Stall frames so far (cheap counter read; Telemetry() sorts its rings).
    [[nodiscard]] std::uint32_t StallFrames() const noexcept;
    /// Fixed events dropped so far (see RealizedCost's drop rule).
    [[nodiscard]] std::uint32_t DroppedEvents() const noexcept;
    [[nodiscard]] SwapTelemetry Telemetry() const noexcept;
    [[nodiscard]] std::size_t ResidentBytes() const noexcept;  ///< Both slots' reserved bytes
    /// Events actually issued so far (issue / activation segments as realized).
    [[nodiscard]] std::span<const spatial::SwapEvent> IssuedEvents() const noexcept;

    ~SwapScheduler();  ///< Stops and joins the worker
    SwapScheduler(const SwapScheduler&) = delete;
    SwapScheduler& operator=(const SwapScheduler&) = delete;

    struct Impl;

private:
    explicit SwapScheduler(std::unique_ptr<Impl> impl) noexcept;
    std::unique_ptr<Impl> impl_;
};

} // namespace nosp::neural
