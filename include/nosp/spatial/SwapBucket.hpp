#pragma once

// K = 5 cached path-weighted trees for the path segment swap scheduler
// (plan_path_segment_swap_scheduler.md Stage 1 Item 3, Stage 2 Items 2-3).
//
// Selection: K-medoids (PAM: BUILD + SWAP) on d(i, s) = c[i, s] / c[s, s] - 1
// (how much worse candidate tree U_i is on segment s than that segment's own
// tree), fixed order, lowest index on ties. Group G_k = segments assigned to
// medoid k (need not be contiguous). T_k = the better (lower summed cost over
// G_k) of the pooled tree PathWeightedBuilder(rays of G_k) and the medoid's own
// U_medoid; ties keep the pooled tree; the choice is recorded in the flags.
// Entry K (one past the schedulable trees) is the section M whole-path tree
// PathWeightedBuilder(all Train rays), the static "no swap" baseline; it is
// never scheduled.
//
// .nospswb layout (little-endian):
//   0    char[8]  magic "NOSPSWB\0"
//   8    u32      version = 1
//   12   u32      K
//   16   u32      N
//   20   u32      reserved = 0
//   24   u8[144]  SwapProvenance
//   168  (K+1) x 32-byte entries: u32 medoidSegment (0xFFFFFFFF for the
//        whole-path entry), u32 flags (bit0 = pooled tree kept, bit1 = whole-path
//        reference), u64 byteOffset (from file start), u64 byteSize, u32 crc32
//        (FlatBvhCrc32 of the serialized tree), u32 reserved = 0
//   ...  u32[N]       group of each segment (0..K-1)
//   ...  f64[(K+1)*N] cost C[k, s] on the nominal Train rays, row K = whole path
//   ...  u32          CRC32 over every byte above (header CRC)
//   ...  the K + 1 serialized trees (FlatBvhSerialize), at their byteOffsets

#include "nosp/spatial/FlatBvhSerialize.hpp"
#include "nosp/spatial/SegmentCostMatrix.hpp"
#include "nosp/spatial/SwapProvenance.hpp"

#include <cstddef>
#include <cstdint>
#include <cstdio>
#include <filesystem>
#include <span>
#include <string>
#include <vector>

namespace nosp::spatial {

inline constexpr std::uint32_t kSwapBucketK = 5;  ///< The user's contract (Q1)

struct PamResult {
    std::vector<std::uint32_t> medoids;     ///< K candidate indices, ascending
    std::vector<std::uint32_t> assignment;  ///< Per segment: index into medoids
    double totalCost = 0.0;                 ///< sum_s d(medoid(s), s)
};

/// PAM on an N x N dissimilarity d[i * N + s] (candidate i serving segment s).
/// Deterministic. 1 <= K <= N, else an empty result.
[[nodiscard]] PamResult KMedoids(std::span<const double> d, std::uint32_t n, std::uint32_t k);

struct SwapBucketEntry {
    std::uint32_t medoidSegment = 0;
    std::uint32_t flags = 0;
    std::uint64_t byteOffset = 0;
    std::uint64_t byteSize = 0;
    std::uint32_t crc32 = 0;
};

struct SwapBucket {
    SwapProvenance prov{};
    std::uint32_t k = 0;                    ///< Schedulable trees
    std::uint32_t n = 0;                    ///< Segments
    std::vector<SwapBucketEntry> entries;   ///< k + 1 (last = whole path)
    std::vector<std::uint32_t> group;       ///< n
    std::vector<double> cost;               ///< (k + 1) x n row-major

    [[nodiscard]] std::uint64_t MaxTreeBytes() const noexcept;
};

/// Selects and builds the bucket. `trees` receives k + 1 trees (index k = whole
/// path). `rays` are the nominal Train rays; `matrix` the cross-cost matrix
/// for the same rays and segmentation. Offline: may allocate.
[[nodiscard]] bool BuildSwapBucket(std::span<const Triangle> tris, const PathRaySet& rays,
                                   const PathSegmentation& seg, const SegmentCostMatrix& matrix,
                                   const SegmentCostConfig& cfg, std::uint32_t k, SwapBucket& out,
                                   std::vector<FlatBVH>& trees, std::string& err);

/// Writes the file; fills each entry's byteOffset / byteSize / crc32 in `bucket`.
[[nodiscard]] bool SaveSwapBucket(const std::filesystem::path& file, SwapBucket& bucket,
                                  std::span<const FlatBVH> trees, std::string& err);

enum class BucketStore : std::uint8_t { Disk = 0, Ram = 1 };  ///< D3

/// RAII reader. Disk: the FILE* stays open (unbuffered) and each load is a
/// seek + read into caller scratch. Ram: the whole file is read once at Open.
/// LoadTree is noexcept and allocation-free when `slot` is reserved to
/// MaxTreeBytes()-sized counts and `scratch.size() >= MaxTreeBytes()`.
class SwapBucketFile {
public:
    SwapBucketFile() = default;
    ~SwapBucketFile();
    SwapBucketFile(const SwapBucketFile&) = delete;
    SwapBucketFile& operator=(const SwapBucketFile&) = delete;
    SwapBucketFile(SwapBucketFile&&) noexcept;
    SwapBucketFile& operator=(SwapBucketFile&&) noexcept;

    /// False on bad magic / version / header CRC, or a provenance mismatch with
    /// `expected` when non-null (err names the field).
    [[nodiscard]] bool Open(const std::filesystem::path& file, BucketStore store, const SwapProvenance* expected,
                            std::string& err);
    [[nodiscard]] const SwapBucket& Header() const noexcept { return header_; }
    [[nodiscard]] bool LoadTree(std::uint32_t index, std::span<std::byte> scratch, FlatBVH& slot) const noexcept;
    /// Reserves `slot` so any tree of this bucket deserializes without growth.
    void ReserveSlot(FlatBVH& slot) const;

private:
    void Close() noexcept;
    SwapBucket header_{};
    std::FILE* file_ = nullptr;
    std::vector<std::byte> ram_;
    BucketStore store_ = BucketStore::Disk;
    std::uint32_t maxNodes_ = 0, maxPrims_ = 0;
};

} // namespace nosp::spatial
