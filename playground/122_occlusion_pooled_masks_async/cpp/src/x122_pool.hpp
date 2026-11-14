#pragma once

// Idea 122 (pooled region masks, then the exact mask): the CPU-only pieces. The tree file of idea 101's layout, idea 100's
// walk over it, the pooled region masks with their centres, the per-frame mask id and cell counts, the distance rule (an
// ablation), and the single-slot handoff that carries an exact mask from the async thread to the render thread. Nothing here
// touches GL or ONNX.
// Plan: .ignore/implementation/plan_occlusion_pooled_masks_async.md, sections 3 and 4.
//
// Masks are one byte per group, 1 = draw the group (idea 121's convention). Groups are idea 79's groups (x79_contract.hpp).
// Every function that runs per frame allocates nothing: the caller owns the spans and the stack.

#include "nosp/Core.hpp"

#include <atomic>
#include <cstddef>
#include <cstdint>
#include <span>
#include <string>
#include <string_view>
#include <vector>

namespace nosp::x122 {

/// The binary tree of idea 101 (query_core.tree_bytes): N nodes, child indices (left < 0 marks a leaf), the group of each
/// leaf (-1 on an inner node) and the node boxes (3 floats per node). Read once at start; never resized afterwards.
struct NetTree {
    std::vector<std::int32_t> left;
    std::vector<std::int32_t> right;
    std::vector<std::int32_t> group;
    std::vector<float> boxMin; ///< N x 3
    std::vector<float> boxMax; ///< N x 3

    [[nodiscard]] std::size_t Nodes() const noexcept { return left.size(); }
};

/// Parses a tree file image: N as int32, then left, right and group (int32, N each), then box_min and box_max (float32,
/// N x 3 each), little endian, no header. Checks that every child index is in [0, N), that leaves have a group in
/// [0, groupCount) and that inner nodes have no group. False with \p err on a bad image.
[[nodiscard]] bool ParseTreeBytes(std::string_view bytes, std::size_t groupCount, NetTree& out, std::string& err);

/// Bytes of a tree image: 4 + 36 N (the CPU-side size reported in the header).
[[nodiscard]] std::uint64_t TreeBytes(const NetTree& tree) noexcept;

/// The walk of idea 100 for one camera: a node is tested from its parent. A tested node with keep_prob below tau drops its
/// whole subtree (a NaN keep_prob drops it too, as idea 101's reached_groups). A tested node at or above tau tests its
/// children. A tested leaf at or above tau keeps its group. keep (G bytes) is zeroed and set to 1 on each kept group;
/// stack must hold at least N indices. Returns the number of nodes tested. Allocates nothing.
std::size_t WalkKeep(const NetTree& tree, std::span<const float> keepProb, float tau, std::span<std::uint8_t> keep,
                     std::span<std::int32_t> stack) noexcept;

/// Sets keep[g] = 1 for every group with removable[g] == 0: a group that may not be removed is always drawn.
void ForceNonRemovable(std::span<const std::uint8_t> removable, std::span<std::uint8_t> keep) noexcept;

/// Mask id: FNV-1a 64-bit hash of the mask's bytes with the top bit cleared (63 bits, so the flow reads it as a signed int64).
[[nodiscard]] std::uint64_t MaskId(std::span<const std::uint8_t> mask) noexcept;

/// Number of groups with value 1 in \p mask.
[[nodiscard]] std::size_t CountKept(std::span<const std::uint8_t> mask) noexcept;

/// Number of groups where \p a and \p b differ (the shorter span is used).
[[nodiscard]] std::size_t CountDiffering(std::span<const std::uint8_t> a, std::span<const std::uint8_t> b) noexcept;

/// The distance rule (an ablation, reported only, no network), budget-matched (owner round 51, coordinator item 2): every
/// non-removable group is kept; of the removable groups, the \p budget nearest to \p camera (squared distance to the group's
/// centroid, centroids xyz float32 G x 3) are kept, the others dropped. \p budget is the number of removable groups the exact
/// mask of the same frame keeps. keep (G) is written in full; scratch (G indices) and dist2 (G floats) are the caller's.
/// Allocates nothing.
void DistanceBudgetKeep(std::span<const float> centroids, std::span<const std::uint8_t> removable, Vector3 camera,
                        std::size_t budget, std::span<std::uint32_t> scratch, std::span<float> dist2,
                        std::span<std::uint8_t> keep) noexcept;

/// The pooled region masks: P rows of G bytes (1 = draw the group) and P centres with a region radius each.
struct RegionPool {
    std::size_t centres = 0;
    std::size_t groups = 0;
    std::vector<std::uint8_t> masks;  ///< P x G, row-major
    std::vector<float> centre;        ///< P x 4: x, y, z, radius
};

/// Parses the pool files: \p maskBytes (P x G bytes, each 0 or 1) and \p centreBytes (P x 4 float32, little endian). P is
/// the centre count; the mask image must hold exactly P x G bytes. False with \p err on a mismatch or a bad value.
[[nodiscard]] bool ParsePool(std::string_view maskBytes, std::string_view centreBytes, std::size_t groupCount,
                             RegionPool& out, std::string& err);

/// Bytes of the pool held on the CPU: masks plus centres.
[[nodiscard]] std::uint64_t PoolBytes(const RegionPool& pool) noexcept;

/// The pooled mask for a camera (one rule, plan section 3): the centre whose region ball contains the camera (squared distance
/// <= radius squared) with the nearest centre; otherwise the single nearest centre of all (lowest index on a tie). \p contains
/// is set to whether a region contained the camera. Returns the centre index.
[[nodiscard]] std::int32_t PoolLookup(const RegionPool& pool, Vector3 camera, bool& contains) noexcept;

/// Single-slot handoff from the async thread (writer) to the render thread (reader). The slot holds one exact mask and the
/// frame of the camera it was computed for. Publish and TryTake never allocate: the mask buffer is sized at construction.
/// The reader never waits: TryTake returns false when nothing is ready. The writer waits only while the reader is copying
/// (a few bytes), by yielding. States: empty, writing, ready, reading; every transition is a compare-exchange.
class HandoffSlot {
public:
    explicit HandoffSlot(std::size_t groups);

    /// Writer only. Stores \p mask (G bytes) with the source frame and the busy time of its computation, replacing any
    /// ready mask that was not taken (latest wins).
    void Publish(std::uint32_t frame, std::uint64_t busyNs, std::span<const std::uint8_t> mask) noexcept;

    /// Reader only. When a mask is ready, copies it into \p out (G bytes), sets its frame and busy time and empties the slot,
    /// then returns true. Returns false at once when none is ready.
    [[nodiscard]] bool TryTake(std::span<std::uint8_t> out, std::uint32_t& frame, std::uint64_t& busyNs) noexcept;

    [[nodiscard]] std::size_t Groups() const noexcept { return mask_.size(); }

private:
    enum : std::uint32_t { kEmpty = 0, kWriting = 1, kReady = 2, kReading = 3 };

    std::atomic<std::uint32_t> state_{ kEmpty };
    std::vector<std::uint8_t> mask_;
    std::uint32_t frame_ = 0;
    std::uint64_t busy_ = 0;
};

/// Hand-computed checks of the walk, the pool lookup, the merge and the slot, single-threaded. Returns 0 when all hold, else
/// the number of failures; each failure is printed to stderr with \p tag.
[[nodiscard]] int PoolSelfCheck(const char* tag);

} // namespace nosp::x122
