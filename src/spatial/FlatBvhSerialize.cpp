// FlatBVH serializer for the swap bucket (plan_path_segment_swap_scheduler.md
// Stage 1 Item 4). The byte layout is the contract documented in
// include/nosp/spatial/FlatBvhSerialize.hpp; this file only implements it.
//
// WHY EACH PIECE IS SHAPED THIS WAY
//
// * Every field is copied with std::memcpy into its own offset, never by
//   copying a whole BvhNode. The struct has no interior padding today, but a
//   field-by-field write keeps the bytes independent of the compiler's struct
//   layout and of the alignas(32) on BvhNode, and it makes the pad byte an
//   explicit 0 instead of whatever the in-memory node happened to hold.
//
// * The payload is written in host order, which is little-endian by the
//   static_assert below. Refusing big-endian hosts at compile time is cheaper
//   than byte-swapping on every node. The file format is still defined as
//   little-endian, so a big-endian port would add the swaps at that point.
//
// * DeserializeInto validates everything (magic, version, size, CRC, capacity)
//   before it touches the caller's vectors. A rejected file therefore leaves
//   the slot exactly as it was, and a slot is never half-overwritten on the
//   runtime swap path.
//
// * The CRC table is a constexpr array, so it costs nothing at run time and
//   cannot allocate or race on first use.

#include "nosp/spatial/FlatBvhSerialize.hpp"

#include <array>
#include <bit>
#include <cstddef>
#include <cstdint>
#include <cstring>
#include <limits>
#include <span>

static_assert(std::endian::native == std::endian::little,
              "FlatBvhSerialize writes little-endian fields; big-endian hosts need byte swaps.");

namespace nosp::spatial {
namespace {

inline constexpr char kFlatBvhMagic[8] = {'N', 'O', 'S', 'P', 'F', 'B', 'V', '\0'};

inline constexpr std::size_t kNodeBytes = 32;
inline constexpr std::size_t kPrimBytes = 4;

inline constexpr std::size_t kOffMagic = 0;
inline constexpr std::size_t kOffVersion = 8;
inline constexpr std::size_t kOffNodeCount = 12;
inline constexpr std::size_t kOffPrimCount = 16;
inline constexpr std::size_t kOffCrc = 20;

/// Table for the reflected IEEE polynomial 0xEDB88320 (zlib crc32).
[[nodiscard]] constexpr std::array<std::uint32_t, 256> MakeCrcTable() noexcept {
    std::array<std::uint32_t, 256> table{};
    for (std::uint32_t i = 0; i < 256; ++i) {
        std::uint32_t c = i;
        for (int bit = 0; bit < 8; ++bit) {
            c = (c & 1u) ? (0xEDB88320u ^ (c >> 1)) : (c >> 1);
        }
        table[i] = c;
    }
    return table;
}

inline constexpr std::array<std::uint32_t, 256> kCrcTable = MakeCrcTable();

void PutU16(std::byte* dst, std::uint16_t value) noexcept {
    std::memcpy(dst, &value, sizeof(value));
}

void PutU32(std::byte* dst, std::uint32_t value) noexcept {
    std::memcpy(dst, &value, sizeof(value));
}

void PutF32(std::byte* dst, float value) noexcept {
    PutU32(dst, std::bit_cast<std::uint32_t>(value));
}

[[nodiscard]] std::uint32_t GetU32(const std::byte* src) noexcept {
    std::uint32_t value = 0;
    std::memcpy(&value, src, sizeof(value));
    return value;
}

[[nodiscard]] float GetF32(const std::byte* src) noexcept {
    return std::bit_cast<float>(GetU32(src));
}

void EncodeNode(std::byte* dst, const BvhNode& node) noexcept {
    PutF32(dst + 0, node.box.min.x);
    PutF32(dst + 4, node.box.min.y);
    PutF32(dst + 8, node.box.min.z);
    PutF32(dst + 12, node.box.max.x);
    PutF32(dst + 16, node.box.max.y);
    PutF32(dst + 20, node.box.max.z);
    PutU32(dst + 24, node.leftOrFirst);
    PutU16(dst + 28, node.count);
    dst[30] = std::byte{node.axis};
    dst[31] = std::byte{0};
}

void DecodeNode(const std::byte* src, BvhNode& node) noexcept {
    node.box.min.x = GetF32(src + 0);
    node.box.min.y = GetF32(src + 4);
    node.box.min.z = GetF32(src + 8);
    node.box.max.x = GetF32(src + 12);
    node.box.max.y = GetF32(src + 16);
    node.box.max.z = GetF32(src + 20);
    node.leftOrFirst = GetU32(src + 24);
    std::uint16_t count = 0;
    std::memcpy(&count, src + 28, sizeof(count));
    node.count = count;
    node.axis = std::to_integer<std::uint8_t>(src[30]);
    node.pad = 0;
}

} // namespace

std::uint64_t SerializedSize(const FlatBVH& bvh) noexcept {
    return static_cast<std::uint64_t>(kFlatBvhHeaderBytes) +
           static_cast<std::uint64_t>(bvh.nodes.size()) * kNodeBytes +
           static_cast<std::uint64_t>(bvh.primIndices.size()) * kPrimBytes;
}

bool SerializeInto(const FlatBVH& bvh, std::span<std::byte> out) noexcept {
    const std::size_t nodeCount = bvh.nodes.size();
    const std::size_t primCount = bvh.primIndices.size();
    constexpr std::size_t kMaxCount = std::numeric_limits<std::uint32_t>::max();
    if (nodeCount > kMaxCount || primCount > kMaxCount) return false;

    const std::uint64_t total = SerializedSize(bvh);
    if (static_cast<std::uint64_t>(out.size()) < total) return false;

    std::byte* base = out.data();
    std::memcpy(base + kOffMagic, kFlatBvhMagic, sizeof(kFlatBvhMagic));
    PutU32(base + kOffVersion, kFlatBvhSerializeVersion);
    PutU32(base + kOffNodeCount, static_cast<std::uint32_t>(nodeCount));
    PutU32(base + kOffPrimCount, static_cast<std::uint32_t>(primCount));

    std::byte* payload = base + kFlatBvhHeaderBytes;
    for (std::size_t i = 0; i < nodeCount; ++i) {
        EncodeNode(payload + i * kNodeBytes, bvh.nodes[i]);
    }

    std::byte* prims = payload + nodeCount * kNodeBytes;
    for (std::size_t j = 0; j < primCount; ++j) {
        PutU32(prims + j * kPrimBytes, bvh.primIndices[j]);
    }

    const std::size_t payloadBytes = nodeCount * kNodeBytes + primCount * kPrimBytes;
    PutU32(base + kOffCrc, FlatBvhCrc32(std::span<const std::byte>(payload, payloadBytes)));
    return true;
}

bool DeserializeInto(std::span<const std::byte> in, FlatBVH& reserved) noexcept {
    if (in.size() < kFlatBvhHeaderBytes) return false;

    const std::byte* base = in.data();
    if (std::memcmp(base + kOffMagic, kFlatBvhMagic, sizeof(kFlatBvhMagic)) != 0) return false;
    if (GetU32(base + kOffVersion) != kFlatBvhSerializeVersion) return false;

    const std::uint32_t nodeCount = GetU32(base + kOffNodeCount);
    const std::uint32_t primCount = GetU32(base + kOffPrimCount);
    const std::uint32_t storedCrc = GetU32(base + kOffCrc);

    // 64-bit math: 32 * 2^32 + 4 * 2^32 cannot overflow uint64, and the check
    // below compares against the real input size before any cast to size_t.
    const std::uint64_t payloadBytes =
        static_cast<std::uint64_t>(nodeCount) * kNodeBytes +
        static_cast<std::uint64_t>(primCount) * kPrimBytes;
    if (static_cast<std::uint64_t>(in.size()) < kFlatBvhHeaderBytes + payloadBytes) return false;

    const auto payloadSize = static_cast<std::size_t>(payloadBytes);
    const std::span<const std::byte> payload(base + kFlatBvhHeaderBytes, payloadSize);
    if (FlatBvhCrc32(payload) != storedCrc) return false;

    if (reserved.nodes.capacity() < nodeCount || reserved.primIndices.capacity() < primCount) {
        return false;
    }

    // All checks passed. resize() stays within the reserved capacity, so it
    // cannot allocate.
    reserved.nodes.resize(nodeCount);
    reserved.primIndices.resize(primCount);

    for (std::size_t i = 0; i < nodeCount; ++i) {
        DecodeNode(payload.data() + i * kNodeBytes, reserved.nodes[i]);
    }

    const std::byte* prims = payload.data() + static_cast<std::size_t>(nodeCount) * kNodeBytes;
    for (std::size_t j = 0; j < primCount; ++j) {
        reserved.primIndices[j] = GetU32(prims + j * kPrimBytes);
    }
    return true;
}

std::uint32_t FlatBvhCrc32(std::span<const std::byte> data) noexcept {
    std::uint32_t crc = 0xFFFFFFFFu;
    for (const std::byte b : data) {
        const auto index = (crc ^ std::to_integer<std::uint32_t>(b)) & 0xFFu;
        crc = kCrcTable[index] ^ (crc >> 8);
    }
    return crc ^ 0xFFFFFFFFu;
}

} // namespace nosp::spatial
