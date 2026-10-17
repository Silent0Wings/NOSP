#pragma once
// online-retraining-trigger `drift-metric`: brute-force re-scoring of sampled
// live views, off the frame thread. For one live camera and the model's
// predicted axis split (axis, t), the worker computes
//   optCost  = the collector's oracle, EvaluateViewpointWithCachedRays(...).bestSplit.cost
//   predCost = OptimalSliceEvaluator::ScoreFixedPlane(AxisAligned(axis, bounds, t))
//   sahCost  = the unconstrained SAH tree on the same rays
// on the same 64^2 ray grid -- exactly the scoring nosp_pred_eval uses in root
// mode -- and hands (predCost, optCost) to DriftMonitor / RetrainCoordinator.
//
// Submit() never allocates (fixed-capacity ring, reserved at construction) and
// drops (and counts) requests when the worker is behind: sampling, not a queue.

#include "nosp/spatial/OptimalSliceEvaluator.hpp"
#include "nosp/spatial/SplitConstrainedBuilder.hpp"
#include "nosp/spatial/TraversalKernel.hpp"

#include <condition_variable>
#include <cstdint>
#include <mutex>
#include <span>
#include <thread>
#include <vector>

namespace nosp::spatial {

struct RescoreRequest {
    Camera3D camera{};
    int axis = 0;          ///< predicted split axis (0..2)
    float t = 0.5f;        ///< predicted normalized offset
    std::uint64_t tag = 0; ///< caller's id (frame number), echoed in the result
};

struct RescoreResult {
    std::uint64_t tag = 0;
    double predCost = 0.0; ///< cost of the predicted split (SAH cost when the plane is rejected)
    double optCost = 0.0;  ///< oracle best axis split
    double sahCost = 0.0;  ///< unconstrained SAH tree
    int optAxis = -1;
    float optT = 0.0f;
    bool predDegenerate = false; ///< the predicted plane was rejected (predCost = sahCost)
    bool valid = false;          ///< false when the oracle found no valid split
};

/// Reusable buffers for RescoreView (grow once, then reused).
struct RescoreScratch {
    std::vector<Ray> rays;
    std::vector<RayHit> hits;
    std::vector<std::uint32_t> idx;
    BuildArena arena;
};

/// Synchronous brute-force score of one request (the worker's body).
[[nodiscard]] RescoreResult RescoreView(std::span<const Triangle> tris, const BoundingBox& sceneBounds,
                                        const RescoreRequest& req, const EvaluatorConfig& cfg, RescoreScratch& s);

class LiveViewRescorer {
public:
    /// \p tris must outlive the rescorer.
    LiveViewRescorer(std::span<const Triangle> tris, const BoundingBox& sceneBounds, EvaluatorConfig cfg,
                     std::size_t capacity);
    ~LiveViewRescorer();

    LiveViewRescorer(const LiveViewRescorer&) = delete;
    LiveViewRescorer& operator=(const LiveViewRescorer&) = delete;

    /// Queue one request; false (counted in Dropped()) when the ring is full.
    bool Submit(const RescoreRequest& req) noexcept;

    /// Append every finished result to \p out (caller's thread); returns how many.
    std::size_t Drain(std::vector<RescoreResult>& out);

    [[nodiscard]] std::uint64_t Dropped() const noexcept;
    [[nodiscard]] std::uint64_t Completed() const noexcept;

private:
    void Worker();

    std::span<const Triangle> tris_;
    BoundingBox bounds_{};
    EvaluatorConfig cfg_{};
    std::vector<RescoreRequest> requests_; ///< ring, fixed capacity
    std::vector<RescoreResult> results_;   ///< ring, fixed capacity
    std::size_t reqHead_ = 0, reqCount_ = 0, resHead_ = 0, resCount_ = 0;
    std::uint64_t dropped_ = 0, completed_ = 0;
    bool stop_ = false;
    mutable std::mutex m_;
    std::condition_variable cv_;
    std::thread worker_;
};

} // namespace nosp::spatial
