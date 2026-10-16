#pragma once

// Shared fingerprint block for the path segment swap scheduler's files
// (.nospscm cost matrix, .nospswb bucket, .nospsws dataset; plan rule 9).
// A file whose block differs from the caller's expectation is refused (exit 2).
//
// Encoded layout, exactly kSwapProvenanceBytes = 144 little-endian bytes:
//   0   u8[32] meshSha256        SHA-256 of the scored triangle bytes
//   32  u8[32] poseSha256        SHA-256 of the nominal pose file (zeros if in-memory)
//   64  u8[32] segmentationFp    PathSegmentation::Fingerprint()
//   96  u8[32] rayFp             PathRaySet::Fingerprint() of the nominal Train rays
//   128 u32    segments          N
//   132 u32    gridResolution    M
//   136 f32    alpha
//   140 u16    kMin (saturated)
//   142 u8     builderKind       0 = PathWeightedBuilder, 1 = SAH stand-in
//   143 u8     reserved = 0

#include <array>
#include <cstddef>
#include <cstdint>
#include <span>
#include <string>

namespace nosp::spatial {

inline constexpr std::size_t kSwapProvenanceBytes = 144;

struct SwapProvenance {
    std::array<std::uint8_t, 32> meshSha256{};
    std::array<std::uint8_t, 32> poseSha256{};
    std::array<std::uint8_t, 32> segmentationFp{};
    std::array<std::uint8_t, 32> rayFp{};
    std::uint32_t segments = 0;
    std::uint32_t gridResolution = 0;
    float alpha = 0.0f;
    std::uint16_t kMin = 0;
    std::uint8_t builderKind = 0;

    friend bool operator==(const SwapProvenance&, const SwapProvenance&) = default;
};

/// Writes the 144-byte block; out must hold >= kSwapProvenanceBytes. No allocation.
void EncodeSwapProvenance(const SwapProvenance& p, std::span<std::byte> out) noexcept;

/// Reads the 144-byte block; false when `in` is too short or reserved != 0.
[[nodiscard]] bool DecodeSwapProvenance(std::span<const std::byte> in, SwapProvenance& p) noexcept;

/// Name of the first differing field ("" when equal), for exit-2 messages.
[[nodiscard]] std::string FirstProvenanceMismatch(const SwapProvenance& expected, const SwapProvenance& got);

/// Hex text (64 chars) <-> 32 bytes. HexToDigest returns false on bad input.
[[nodiscard]] std::string DigestToHex(const std::array<std::uint8_t, 32>& d);
[[nodiscard]] bool HexToDigest(const std::string& hex, std::array<std::uint8_t, 32>& d) noexcept;

} // namespace nosp::spatial
