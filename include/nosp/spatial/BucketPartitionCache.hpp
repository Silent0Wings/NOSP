#pragma once

// Runtime bucket cache: n prebuilt trees, one per selected bucket plane, switched
// by camera region with no inference (backlog `cached-partition-buckets`,
// sub-task bucket-partition-cache; plan section 1.1, 2 principles 5-6, 4 Stage 1
// Item 3).
//
// Region lookup: the camera direction from the look centre is mapped onto a
// 6-face cube-map (64 x 64 cells per face, one byte per cell). Each cell holds
// the bucket of the labelled pose whose direction is nearest to the cell centre
// (dot product, ties to the lowest label index). Lookup is O(1), reads the table
// only, and allocates nothing. The cube map is direction-only: the camera radius
// is ignored, so the three orbit radii of the plan's pose set share one table
// (open decision, reported with the module).
//
// Hysteresis (plan principle 6): a candidate bucket becomes active after K = 3
// consecutive frames, or at once when the camera's cell is one cell inside the
// candidate region (all four in-face neighbours carry the same bucket). A
// frame that does not agree with the pending candidate resets the run. Flip =
// index swap between prebuilt trees; Lookup and Update allocate nothing.
//
// `.nospbkt` (bucket-partition-cache): Save / Load persist the bucket planes and
// the cube map so a replay reuses the exact region table the selector produced.
// Layout (host byte order, little-endian on all supported targets):
//   char[8] magic "NOSPBKT\0" . u32 version(1) . u64 meshHash . u64 provenanceHash
//   f32 center[3] . u32 faces(6) . u32 resolution(64) . u32 bucketCount
//   bucketCount x { f32 normal[3] . f32 d }
//   u8 cube[faces * resolution * resolution]
//   u32 crc32 (nosp::math::Crc32) over every preceding byte
// The trees are NOT stored: Load rebuilds them with BuildWithSplit from the planes
// (the same call Build uses), so a loaded cache equals a freshly built one.
// The cube map is direction-only (no radius bands; open decision of the module).

#include "nosp/Core.hpp"
#include "nosp/spatial/MeshSplitter.hpp"
#include "nosp/spatial/SplitConstrainedBuilder.hpp"
#include "nosp/spatial/TraversalKernel.hpp"

#include <cstddef>
#include <cstdint>
#include <filesystem>
#include <span>
#include <vector>

namespace nosp::spatial {

inline constexpr std::uint32_t kBucketCubeFaces = 6;
inline constexpr std::uint32_t kBucketCubeResolution = 64;
inline constexpr std::uint32_t kBucketMaxCount = 255; ///< cube-map bytes; 0xFF is never a bucket id

struct BucketCacheConfig {
    std::uint32_t hysteresisFrames = 3; ///< K: consecutive frames before a flip (plan: 3)
    bool cellMarginFlip = true;         ///< flip at once when the camera is one cell inside the candidate
    BuildConfig build{};                ///< same builder config the labeler used
};

struct BucketCacheTelemetry {
    std::uint64_t lookups = 0;      ///< Update calls
    std::uint64_t flips = 0;        ///< active bucket changes after initialisation
    std::uint64_t heldFrames = 0;   ///< frames where a different candidate was held back by hysteresis
    std::uint64_t marginFlips = 0;  ///< flips taken through the one-cell rule
};

class BucketPartitionCache {
public:
    /// Builds one tree per bucket plane (SplitConstrainedBuilder::BuildWithSplit)
    /// and the cube-map from the labelled poses.
    ///
    /// @param tris           triangles the trees index into; the caller keeps them alive while the
    ///                       cache is traversed (traversal reads triangles through primIndices)
    /// @param bucketPlanes   world-space bucket planes, slot order (1..255)
    /// @param labelPositions camera positions of the labelled poses
    /// @param labelBuckets   slot of each labelled pose (< bucketPlanes.size())
    /// @param center         look centre of the camera rig (cube map is centred here)
    /// @throws std::invalid_argument on an empty or mismatched label set, a slot out of range,
    ///         or a degenerate bucket plane (its builder result has no usable root; see HasUsableRoot)
    [[nodiscard]] static BucketPartitionCache Build(std::span<const Triangle> tris,
                                                    std::span<const SplitPlane> bucketPlanes,
                                                    std::span<const Vector3> labelPositions,
                                                    std::span<const std::uint8_t> labelBuckets,
                                                    Vector3 center,
                                                    const BucketCacheConfig& config = {});

    /// Writes the `.nospbkt` file (see the layout above). `meshHash` is
    /// neural::ComputeMeshHash of the mesh the planes were selected on; `provenanceHash` is any
    /// caller-chosen id of the selection input (0 = none).
    /// @throws std::runtime_error when the file cannot be written.
    void Save(const std::filesystem::path& path, std::uint64_t meshHash, std::uint64_t provenanceHash = 0) const;

    /// Reads and verifies a `.nospbkt`, then builds the n trees over `tris`.
    /// @throws std::runtime_error on a missing / short file, bad magic, CRC mismatch, unsupported
    ///         version, bad dimensions or size; and, when `expectedMeshHash` is non-zero and
    ///         differs from the file's, with a message containing "mesh mismatch".
    /// @throws std::invalid_argument when a stored plane is degenerate on `tris` (see Build).
    [[nodiscard]] static BucketPartitionCache Load(const std::filesystem::path& path, std::span<const Triangle> tris,
                                                   std::uint64_t expectedMeshHash = 0,
                                                   const BucketCacheConfig& config = {});

    /// Mesh / provenance hashes read by Load (0 for a cache made by Build).
    [[nodiscard]] std::uint64_t FileMeshHash() const noexcept { return fileMeshHash_; }
    [[nodiscard]] std::uint64_t FileProvenanceHash() const noexcept { return fileProvenanceHash_; }

    /// Forget the hysteresis state and the telemetry (the next Update initialises again).
    /// Trees and the cube map are untouched. Lets one loaded cache serve several paths.
    void ResetRuntimeState() noexcept;

    /// Stored bucket planes (slot order), the look centre and the raw cube map.
    [[nodiscard]] std::span<const SplitPlane> Planes() const noexcept { return planes_; }
    [[nodiscard]] Vector3 Center() const noexcept { return center_; }
    [[nodiscard]] std::span<const std::uint8_t> CubeMap() const noexcept { return cube_; }

    /// Region of a camera: the bucket of its cube-map cell. O(1), no allocation.
    [[nodiscard]] std::uint8_t Lookup(const Camera3D& camera) const noexcept;

    /// Applies hysteresis for this frame and returns the active tree. Flip =
    /// index swap; the returned reference stays valid for the cache's lifetime.
    [[nodiscard]] const FlatBVH& Update(const Camera3D& camera) noexcept;

    [[nodiscard]] std::uint8_t ActiveBucket() const noexcept { return activeSlot_; }
    [[nodiscard]] const FlatBVH& Tree(std::uint8_t slot) const noexcept { return trees_[slot]; }
    [[nodiscard]] std::size_t BucketCount() const noexcept { return trees_.size(); }
    [[nodiscard]] const BucketCacheTelemetry& Telemetry() const noexcept { return telemetry_; }
    [[nodiscard]] const BucketCacheConfig& Config() const noexcept { return config_; }

    /// Bytes held by the n trees plus the cube map (reported per n in the suggestion).
    [[nodiscard]] std::size_t TreeMemoryBytes() const noexcept;

    /// Cube-map cell helpers (also used by tests to address cells directly).
    [[nodiscard]] static Vector3 CellDirection(std::uint32_t face, std::uint32_t i, std::uint32_t j) noexcept;
    [[nodiscard]] std::uint8_t LookupCell(std::uint32_t face, std::uint32_t i, std::uint32_t j) const noexcept;

private:
    /// Flat cube-map index of the cell that contains direction (dx, dy, dz).
    [[nodiscard]] static std::uint32_t CellIndexOf(float dx, float dy, float dz) noexcept;
    [[nodiscard]] bool CellInterior(std::uint32_t cellIndex, std::uint8_t slot) const noexcept;

    Vector3 center_{ 0.0f, 0.0f, 0.0f };
    BucketCacheConfig config_{};
    std::vector<SplitPlane> planes_;        ///< bucket planes, slot order (what Save writes)
    std::vector<FlatBVH> trees_;
    std::vector<std::uint8_t> cube_;        ///< [6 x 64 x 64] bucket per cell, index (face * R + j) * R + i
    std::uint8_t activeSlot_ = 0;
    std::uint8_t pendingSlot_ = 0;
    std::uint32_t pendingRun_ = 0;
    bool initialised_ = false;
    BucketCacheTelemetry telemetry_{};
    std::uint64_t fileMeshHash_ = 0;
    std::uint64_t fileProvenanceHash_ = 0;
};

} // namespace nosp::spatial
