#pragma once

// CRC-32 (IEEE 802.3, reflected polynomial 0xEDB88320, the zlib / Python
// zlib.crc32 variant). The single shared implementation for on-disk checksums.
//
// Two layers:
//  - Crc32Update: the raw running register. NO initial and NO final XOR is
//    applied, so `Crc32Update(s, a)` followed by `Crc32Update(_, b)` equals
//    `Crc32Update(s, a || b)` for any split point.
//  - Crc32: the complete checksum, `Crc32Update(0xFFFFFFFF, ...) ^ 0xFFFFFFFF`.
//    Crc32("123456789", 9) == 0xCBF43926 and Crc32 of an empty range is 0.
//
// The 256-entry table is built at compile time. Pointer overloads are inline
// (a constexpr function cannot reinterpret a `void*`); span overloads are
// constexpr.

#include <array>
#include <cstddef>
#include <cstdint>
#include <span>

namespace nosp::math {

namespace detail {

/// Reflected CRC-32 table for polynomial 0xEDB88320.
[[nodiscard]] constexpr std::array<std::uint32_t, 256> MakeCrc32Table() noexcept {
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

inline constexpr std::array<std::uint32_t, 256> kCrc32Table = MakeCrc32Table();

} // namespace detail

/// Raw running-state update over `bytes`. `state` is the un-finalized register:
/// start with 0xFFFFFFFF and finalize with `^ 0xFFFFFFFF`, or use Crc32.
[[nodiscard]] constexpr std::uint32_t Crc32Update(std::uint32_t state,
                                                  std::span<const std::uint8_t> bytes) noexcept {
    for (const std::uint8_t b : bytes) {
        state = detail::kCrc32Table[(state ^ b) & 0xFFu] ^ (state >> 8);
    }
    return state;
}

/// Raw running-state update over a `std::byte` range (same semantics as above).
[[nodiscard]] constexpr std::uint32_t Crc32Update(std::uint32_t state,
                                                  std::span<const std::byte> bytes) noexcept {
    for (const std::byte b : bytes) {
        state = detail::kCrc32Table[(state ^ std::to_integer<std::uint32_t>(b)) & 0xFFu] ^ (state >> 8);
    }
    return state;
}

/// Raw running-state update over `size` bytes at `data` (`data` may be null when `size` is 0).
[[nodiscard]] inline std::uint32_t Crc32Update(std::uint32_t state, const void* data,
                                               std::size_t size) noexcept {
    return Crc32Update(state, std::span<const std::byte>(static_cast<const std::byte*>(data), size));
}

/// Complete CRC-32 of `bytes` (init 0xFFFFFFFF, final complement).
[[nodiscard]] constexpr std::uint32_t Crc32(std::span<const std::uint8_t> bytes) noexcept {
    return Crc32Update(0xFFFFFFFFu, bytes) ^ 0xFFFFFFFFu;
}

/// Complete CRC-32 of a `std::byte` range (init 0xFFFFFFFF, final complement).
[[nodiscard]] constexpr std::uint32_t Crc32(std::span<const std::byte> bytes) noexcept {
    return Crc32Update(0xFFFFFFFFu, bytes) ^ 0xFFFFFFFFu;
}

/// Complete CRC-32 of `size` bytes at `data` (init 0xFFFFFFFF, final complement).
[[nodiscard]] inline std::uint32_t Crc32(const void* data, std::size_t size) noexcept {
    return Crc32Update(0xFFFFFFFFu, data, size) ^ 0xFFFFFFFFu;
}

} // namespace nosp::math
