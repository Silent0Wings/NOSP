#pragma once

// FlatBVH <-> bytes for the swap bucket (plan_path_segment_swap_scheduler.md
// Stage 1 Item 4). FlatBVH had no file format before this
// (TraversalKernel.hpp FlatBVH).
//
// Layout (little-endian, packed, no padding between fields):
//   offset 0   char[8]  magic "NOSPFBV\0"
//   offset 8   u32      version (kFlatBvhSerializeVersion)
//   offset 12  u32      nodeCount
//   offset 16  u32      primCount
//   offset 20  u32      crc32 (IEEE, zlib-compatible) over the payload bytes
//   offset 24  payload: nodeCount * 32 bytes of BvhNode
//                       (box.min xyz, box.max xyz as f32, leftOrFirst u32,
//                        count u16, axis u8, pad u8 = 0),
//                       then primCount * u32 primIndices.
// SerializedSize = 24 + 32 * nodeCount + 4 * primCount.

#include "nosp/spatial/TraversalKernel.hpp"

#include <cstddef>
#include <cstdint>
#include <span>

namespace nosp::spatial {

inline constexpr std::uint32_t kFlatBvhSerializeVersion = 1;
inline constexpr std::size_t kFlatBvhHeaderBytes = 24;

[[nodiscard]] std::uint64_t SerializedSize(const FlatBVH& bvh) noexcept;

/// Writes exactly SerializedSize(bvh) bytes into the front of `out`. No heap
/// allocation. Returns false (and writes nothing) when out.size() is smaller
/// than SerializedSize(bvh) or a count does not fit in u32.
[[nodiscard]] bool SerializeInto(const FlatBVH& bvh, std::span<std::byte> out) noexcept;

/// Reads one serialized tree from the front of `in` into `reserved`.
/// Returns false and leaves `reserved` unchanged on a bad magic / version,
/// truncated input, CRC mismatch, or when reserved's capacity is too small
/// for the stored counts (it never grows `reserved`, so the call is
/// allocation-free; reserve both vectors to the largest tree first).
[[nodiscard]] bool DeserializeInto(std::span<const std::byte> in, FlatBVH& reserved) noexcept;

/// CRC32 (IEEE 802.3, reflected, init/xorout 0xFFFFFFFF), same value as
/// zlib.crc32. Allocation-free.
[[nodiscard]] std::uint32_t FlatBvhCrc32(std::span<const std::byte> data) noexcept;

} // namespace nosp::spatial
