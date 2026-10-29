#pragma once

// Instance culling-cost labeler (neural-index-real-predictor, sub-task
// `instance-culling-labeler`).
//
// WHAT IS LABELLED. For a fixed set of instance AABBs (the scene), a set of
// camera poses and the split candidate grid below, every (pose, candidate) pair
// gets a culling cost:
//
//     cost(pose, candidate) = aabbTests(pose, candidate) + returned(pose)
//
//   * aabbTests: every AABB-vs-frustum test the two-group query performs with
//     that candidate split. Those are the two group-box tests (one per non-empty
//     group) plus one test per instance the query scans inside a group whose box
//     passed. An instance that the left-group scan already returned is not
//     scanned again in the right group (the same generation-stamp skip
//     NOSPNeuralIndex::Query uses).
//   * returned: the number of instances the query returns. It is the visible set
//     size, so it is the same for every candidate (set-exact parity with
//     BruteForceIndex). It is stored once per pose; it is still part of the cost
//     so the number matches the analogue of Ct*box + Ci*tri.
//
// The candidate grid is the normalized split offsets of nosp/Core.hpp:
// 3 axes x kSplitOffsetCount offsets = kCandidateCount (153) candidates, index
// = axis * kSplitOffsetCount + offsetIndex.
//
// The partition rule is NOSPNeuralIndex's (src/spatial/NOSPNeuralIndex.cpp,
// RecomputeSubVolumes): an instance joins the left group when its min on the
// axis is <= the split coordinate, and the right group when its max is >= it,
// so a straddler is in both. Every instance is in at least one group.
//
// Determinism: a pure function of (instances, poses, frustum parameters). The
// labeler is single-threaded, so thread invariance holds trivially; a threaded
// variant is not written (open decision, see the report).

#include "nosp/Core.hpp"
#include "nosp/math/Frustum.hpp"
#include "nosp/neural/PoseTensorEncoder.hpp" // neural::BoundingSphere
#include "nosp/spatial/SpatialIndex.hpp"

#include <cstddef>
#include <cstdint>
#include <filesystem>
#include <span>
#include <string>
#include <vector>

namespace nosp::spatial {

/// Number of split axes in the candidate grid (X, Y, Z).
inline constexpr std::size_t kCandidateAxisCount = 3;
/// Candidates per pose: every axis with every normalized offset in the grid.
inline constexpr std::size_t kCandidateCount = kCandidateAxisCount * kSplitOffsetCount;

/// Candidate index of (axis, offsetIndex): axis-major, then offset ascending.
[[nodiscard]] constexpr std::size_t CandidateIndex(int axis, std::uint32_t offsetIndex) noexcept {
    return static_cast<std::size_t>(axis) * kSplitOffsetCount + offsetIndex;
}
/// Axis (0..2) of a candidate index.
[[nodiscard]] constexpr int CandidateAxis(std::size_t candidate) noexcept {
    return static_cast<int>(candidate / kSplitOffsetCount);
}
/// Offset index (0..kSplitOffsetSteps) of a candidate index.
[[nodiscard]] constexpr std::uint32_t CandidateOffsetIndex(std::size_t candidate) noexcept {
    return static_cast<std::uint32_t>(candidate % kSplitOffsetCount);
}
/// Normalized split offset of an offset index: kSplitOffsetMin + i * step.
[[nodiscard]] inline float CandidateOffset(std::uint32_t offsetIndex) noexcept {
    return kSplitOffsetMin + static_cast<float>(offsetIndex) * (kSplitOffsetMax - kSplitOffsetMin) /
                                 static_cast<float>(kSplitOffsetSteps);
}

/// Frustum parameters the poses were labelled with (MakeFrustumFromCamera).
struct LabelFrustum {
    float aspect = 16.0f / 9.0f;
    float nearDist = 0.1f;
    float farDist = 100.0f;
};

/// Query work of one candidate split against one frustum.
struct CandidateCount {
    std::uint32_t aabbTests = 0; ///< group-box tests + instance tests inside passing groups
    std::uint32_t returned = 0;  ///< visible instances
};

/// One labelled pose: the camera, the visible count and the AABB-test count of
/// each candidate (aabbTests[candidate], kCandidateCount entries).
struct PoseLabel {
    Camera3D pose{};
    std::uint32_t visibleCount = 0;
    std::vector<std::uint32_t> aabbTests;
};

/// The labels of one scene: what a `.nospinst` file holds.
struct InstanceLabelSet {
    std::uint64_t sceneFingerprint = 0;  ///< SceneFingerprint of the labelled instance boxes
    std::uint32_t instanceCount = 0;
    neural::BoundingSphere sphere{};     ///< scene sphere the pose features are normalised by
    LabelFrustum frustum{};
    std::vector<PoseLabel> poses;
};

/// FNV-1a (64-bit) over the bit patterns of every box component, in order.
/// Identifies the instance set a label file belongs to.
[[nodiscard]] std::uint64_t SceneFingerprint(std::span<const BoundingBox> boxes) noexcept;

/// Union of the boxes; the zero box for an empty span (NOSPNeuralIndex::Build's rule).
[[nodiscard]] BoundingBox SceneBoundsOf(std::span<const BoundingBox> boxes) noexcept;

/// Bounding sphere of an AABB: centre and half diagonal (NOSPNeuralIndex's SphereOf rule).
[[nodiscard]] neural::BoundingSphere SphereOfBounds(const BoundingBox& bounds) noexcept;

/// Counts one candidate split with the NOSPNeuralIndex two-group query, against
/// \p frustum. \p sceneBounds is the union of \p boxes (see SceneBoundsOf).
/// Allocates one flag array of boxes.size() bytes.
[[nodiscard]] CandidateCount CountCandidate(std::span<const BoundingBox> boxes,
                                            const BoundingBox& sceneBounds,
                                            const SpatialSplit& split,
                                            const nosp::math::Frustum& frustum);

/// Labels every pose against every candidate. The frustum of each pose is
/// nosp::render::MakeFrustumFromCamera(pose, frustum.aspect, nearDist, farDist).
[[nodiscard]] InstanceLabelSet LabelInstanceCulling(std::span<const BoundingBox> instances,
                                                    std::span<const Camera3D> poses,
                                                    const LabelFrustum& frustum);

/// Culling cost of one candidate for one labelled pose: aabbTests + visibleCount.
[[nodiscard]] std::uint64_t CandidateCost(const PoseLabel& label, std::size_t candidate) noexcept;

/// The cheapest candidate of a labelled pose. Ties go to the lowest candidate
/// index, so the answer is a deterministic function of the labels.
[[nodiscard]] std::size_t ArgminCandidate(const PoseLabel& label) noexcept;

// --- `.nospinst` binary format (version 1) -----------------------------------
//
// All multi-byte fields are little-endian regardless of host order.
//
//   header, 80 bytes:
//     char[8]  magic "NOSPINST"
//     u32      version (1)
//     u32      axis count (3)
//     u32      offset count (kSplitOffsetCount)
//     u32      offset steps (kSplitOffsetSteps)
//     f32      offset min, f32 offset max
//     u32      instance count
//     u32      pose count
//     u64      scene fingerprint
//     f32[4]   sphere: centre x y z, radius
//     f32[3]   frustum: aspect, near, far
//     u32      reserved (0)
//   pose records, pose count x 660 bytes:
//     f32[3] position, f32[3] target, f32[3] up, f32 fovy, i32 projection (44 bytes)
//     u32    visible count
//     u32[kCandidateCount] aabb tests, candidate order
//   trailer: u32 CRC-32 (nosp::math::Crc32) of every byte before it.
//
// A file is refused (Parse/Read return false with a message) on a short size,
// bad magic, CRC mismatch, version or grid mismatch, or a pose count that does
// not match the size.

inline constexpr char kInstanceLabelMagic[8] = { 'N', 'O', 'S', 'P', 'I', 'N', 'S', 'T' };
inline constexpr std::uint32_t kInstanceLabelVersion = 1;
inline constexpr std::size_t kInstanceLabelHeaderBytes = 80;
inline constexpr std::size_t kInstanceLabelPoseBytes = 44 + 4 + 4 * kCandidateCount;
inline constexpr std::size_t kInstanceLabelTrailerBytes = 4;

/// Serialises \p labels. Every pose must hold kCandidateCount aabbTests
/// (throws std::invalid_argument otherwise).
[[nodiscard]] std::vector<std::uint8_t> SerializeInstanceLabels(const InstanceLabelSet& labels);

/// Parses a `.nospinst` image. On failure returns false, leaves \p out untouched
/// and sets \p error.
[[nodiscard]] bool ParseInstanceLabels(std::span<const std::uint8_t> bytes, InstanceLabelSet& out,
                                       std::string& error);

/// Writes the serialised labels. Returns false (with \p error) when the file cannot be written.
[[nodiscard]] bool WriteInstanceLabels(const std::filesystem::path& path, const InstanceLabelSet& labels,
                                       std::string& error);

/// Reads and parses a `.nospinst` file. Returns false (with \p error) on any read or parse failure.
[[nodiscard]] bool ReadInstanceLabels(const std::filesystem::path& path, InstanceLabelSet& out,
                                      std::string& error);

} // namespace nosp::spatial
