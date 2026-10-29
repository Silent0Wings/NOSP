#pragma once

// .nosppt: one static path-weighted BVH with its provenance
// (plan_path_specialized_partition.md, Stage 1 Item 3 `path-tree-cli`).
//
// Layout (little-endian, packed, no padding):
//   0    char[8]  magic "NOSPPT\0\0"
//   8    u32      version = kPathTreeVersion
//   12   u32      nodeCount (>= 1)
//   16   u32      primCount
//   20   u32      reserved = 0
//   24   u8[32]   meshSha256        SHA-256 of the triangle bytes
//   56   u8[32]   poseSha256        SHA-256 of the pose file (ReadPosesCsv input)
//   88   u8[32]   trainRayFp        PathRaySet::Fingerprint() of the Train rays
//   120  f32      alpha
//   124  u32      kMin
//   128  u16      leafSizeCold
//   130  u16      leafSize         (PathBuildConfig::base)
//   132  u16      binCount         (base)
//   134  u16      maxDepth         (base)
//   136  f32      traversalCost    (base, Ct)
//   140  f32      intersectionCost (base, Ci)
//   144  u32      gridResolution   M of the Train ray set
//   148  u32      frameCount       frames in the Train ray set
//   152  nodeCount x 32 bytes: box.min xyz, box.max xyz (f32), leftOrFirst u32,
//        count u16, axis u8, pad u8 = 0 (the BvhNode layout, preorder)
//   ...  primCount x u32 primIndices
//   end  u32      CRC-32 (nosp::math::Crc32) over every byte before it
//
// Decoding refuses bad magic, version, reserved / pad fields, a size that does
// not match the counts, a CRC mismatch, and any node whose leaf range or child
// indices leave the file (a refused file never yields a partial tree).

#include "nosp/spatial/TraversalKernel.hpp"

#include <array>
#include <cstddef>
#include <cstdint>
#include <filesystem>
#include <span>
#include <string>
#include <vector>

namespace nosp::spatial {

inline constexpr std::uint32_t kPathTreeVersion = 1;
inline constexpr std::size_t kPathTreeHeaderBytes = 152;

struct PathTreeProvenance {
    std::array<std::uint8_t, 32> meshSha256{};
    std::array<std::uint8_t, 32> poseSha256{};
    std::array<std::uint8_t, 32> trainRayFp{};
    float alpha = 0.0f;
    std::uint32_t kMin = 1;
    std::uint16_t leafSizeCold = 64;
    std::uint16_t leafSize = 4;
    std::uint16_t binCount = 16;
    std::uint16_t maxDepth = 48;
    float traversalCost = 1.0f;
    float intersectionCost = 1.2f;
    std::uint32_t gridResolution = 0;
    std::uint32_t frameCount = 0;

    friend bool operator==(const PathTreeProvenance&, const PathTreeProvenance&) = default;
};

/// Exact byte size of EncodePathTree(prov, tree) for this tree.
[[nodiscard]] std::size_t PathTreeFileSize(const FlatBVH& tree) noexcept;

/// Encodes to bytes (deterministic: same inputs, same bytes). Empty when the
/// tree has no nodes or a count does not fit in u32.
[[nodiscard]] std::vector<std::byte> EncodePathTree(const PathTreeProvenance& prov, const FlatBVH& tree);

/// Decodes and validates. False with `err` on any refusal; `prov` and `tree`
/// are only written on success.
[[nodiscard]] bool DecodePathTree(std::span<const std::byte> bytes, PathTreeProvenance& prov, FlatBVH& tree,
                                  std::string& err);

/// Writes the file (overwrites). False with `err` on an empty tree or I/O failure.
[[nodiscard]] bool SavePathTree(const std::filesystem::path& file, const PathTreeProvenance& prov,
                                const FlatBVH& tree, std::string& err);

/// Reads and decodes the file. False with `err` on I/O failure or any refusal.
[[nodiscard]] bool LoadPathTree(const std::filesystem::path& file, PathTreeProvenance& prov, FlatBVH& tree,
                                std::string& err);

} // namespace nosp::spatial
