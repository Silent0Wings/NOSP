#pragma once

// SubFrameRefit -- runtime-latency-zero-alloc-bridge / sub-frame-refit-criterion.
//
// The named counted kernel behind the "predicted-plane partition + child-box
// recompute + frame-boundary swap <= 50 us p99" criterion. Given the instance
// AABBs and a predicted axis-aligned split plane it
//   1. partitions the instance index list IN PLACE in the back buffer
//      (centre < position goes left, ties go right),
//   2. recomputes the two child boxes as exact unions of the member boxes,
//   3. publishes the result only when SwapAtFrameBoundary() is called.
// Readers see Published() and never a half-written partition.
//
// Zero allocation after Setup(): both index buffers are sized once. The kernel
// never touches SplitConstrainedBuilder (a datagen source); it reuses only the
// SplitPrediction seam of DynamicPartitionController to turn a normalized
// prediction into a world-space plane.

#include "nosp/Core.hpp"
#include "nosp/neural/DynamicPartitionController.hpp"

#include <cstddef>
#include <cstdint>
#include <span>
#include <vector>

namespace nosp::neural {

/// Axis-aligned world-space split plane.
struct RefitPlane {
    int axis = 0;         ///< 0=X, 1=Y, 2=Z
    float position = 0.f; ///< World coordinate of the plane on `axis`
};

/// Work counters of the kernel (the "counted" part). Cumulative since Setup().
struct SubFrameRefitCounters {
    std::uint64_t stages = 0;            ///< Stage() calls
    std::uint64_t swaps = 0;             ///< SwapAtFrameBoundary() calls that published
    std::uint64_t instancesVisited = 0;  ///< Centre tests in the partition pass
    std::uint64_t elementExchanges = 0;      ///< Index exchanges performed by the partition
    std::uint64_t boxUnions = 0;         ///< Child-box union steps
};

/// One partition: indices [0, leftCount) are left, [leftCount, count) right.
/// An empty child has min = +FLT_MAX, max = -FLT_MAX.
struct RefitPartition {
    std::uint32_t leftCount = 0;
    std::uint32_t rightCount = 0;
    BoundingBox leftBox{};
    BoundingBox rightBox{};
    RefitPlane plane{};
    std::uint64_t generation = 0; ///< 0 = nothing published yet
};

/// Convert a normalized prediction (axis, offset within `parent`) to a plane.
/// The offset is pulled into [0.05, 0.95] like the controller does; an invalid
/// axis is clamped into [0, 2].
[[nodiscard]] RefitPlane PlaneFromPrediction(const SplitPrediction& prediction,
                                             const BoundingBox& parent) noexcept;

class SubFrameRefit {
public:
    /// Setup (may allocate). Keeps a non-owning view: the caller
    /// keeps them alive and the same size for every Stage() call.
    void Setup(std::span<const BoundingBox> boxes);

    /// Hot path, no allocation: partitions the back buffer for `plane` and
    /// recomputes the child boxes. Not visible to readers until the swap.
    void Stage(const RefitPlane& plane) noexcept;

    /// Frame boundary: publishes the staged partition (flips the buffers).
    /// Returns false (and changes nothing) when nothing is staged.
    bool SwapAtFrameBoundary() noexcept;

    /// Stage + swap; the unit measured by the 50 us criterion.
    void StageAndSwap(const RefitPlane& plane) noexcept {
        Stage(plane);
        (void)SwapAtFrameBoundary();
    }

    /// Last published partition (generation 0 until the first swap).
    [[nodiscard]] const RefitPartition& Published() const noexcept { return published_; }
    /// Published index order; first leftCount entries are the left child.
    [[nodiscard]] std::span<const std::uint32_t> PublishedIndices() const noexcept;
    [[nodiscard]] bool HasStaged() const noexcept { return staged_; }
    [[nodiscard]] std::size_t Count() const noexcept { return boxes_.size(); }
    [[nodiscard]] const SubFrameRefitCounters& Counters() const noexcept { return counters_; }

private:
    std::span<const BoundingBox> boxes_{};
    std::vector<std::uint32_t> buffers_[2];
    int front_ = 0; ///< buffer readers see
    bool staged_ = false;
    RefitPartition stagedPart_{};
    RefitPartition published_{};
    std::uint64_t nextGeneration_ = 1;
    SubFrameRefitCounters counters_{};
};

} // namespace nosp::neural
