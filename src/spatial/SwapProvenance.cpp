#include "nosp/spatial/SwapProvenance.hpp"

#include <bit>
#include <cstddef>
#include <cstdint>
#include <string>

namespace nosp::spatial {

namespace {

/// Writes a 32-bit value in little-endian byte order at out[at..at+4).
void PutU32(std::span<std::byte> out, std::size_t at, std::uint32_t v) noexcept {
    for (std::size_t i = 0; i < 4; ++i) out[at + i] = static_cast<std::byte>((v >> (8 * i)) & 0xFFu);
}

/// Reads a 32-bit little-endian value at in[at..at+4).
std::uint32_t GetU32(std::span<const std::byte> in, std::size_t at) noexcept {
    std::uint32_t v = 0;
    for (std::size_t i = 0; i < 4; ++i) v |= static_cast<std::uint32_t>(in[at + i]) << (8 * i);
    return v;
}

/// Decodes one hex digit; returns 0xFF for anything else.
std::uint8_t HexNibble(char c) noexcept {
    if (c >= '0' && c <= '9') return static_cast<std::uint8_t>(c - '0');
    if (c >= 'a' && c <= 'f') return static_cast<std::uint8_t>(c - 'a' + 10);
    if (c >= 'A' && c <= 'F') return static_cast<std::uint8_t>(c - 'A' + 10);
    return 0xFFu;
}

/// Bit-pattern equality for the float field: the byte round trip is exact, so
/// the comparison must be too (NaN equals itself, -0 differs from +0).
bool SameAlpha(float a, float b) noexcept {
    return std::bit_cast<std::uint32_t>(a) == std::bit_cast<std::uint32_t>(b);
}

} // namespace

void EncodeSwapProvenance(const SwapProvenance& p, std::span<std::byte> out) noexcept {
    if (out.size() < kSwapProvenanceBytes) return; // caller contract: out holds the block

    for (std::size_t i = 0; i < 32; ++i) {
        out[0 + i] = static_cast<std::byte>(p.meshSha256[i]);
        out[32 + i] = static_cast<std::byte>(p.poseSha256[i]);
        out[64 + i] = static_cast<std::byte>(p.segmentationFp[i]);
        out[96 + i] = static_cast<std::byte>(p.rayFp[i]);
    }
    PutU32(out, 128, p.segments);
    PutU32(out, 132, p.gridResolution);
    PutU32(out, 136, std::bit_cast<std::uint32_t>(p.alpha));
    out[140] = static_cast<std::byte>(p.kMin & 0xFFu);
    out[141] = static_cast<std::byte>((p.kMin >> 8) & 0xFFu);
    out[142] = static_cast<std::byte>(p.builderKind);
    out[143] = std::byte{0}; // reserved
}

bool DecodeSwapProvenance(std::span<const std::byte> in, SwapProvenance& p) noexcept {
    if (in.size() < kSwapProvenanceBytes) return false;
    if (in[143] != std::byte{0}) return false; // reserved must be zero

    SwapProvenance r;
    for (std::size_t i = 0; i < 32; ++i) {
        r.meshSha256[i] = static_cast<std::uint8_t>(in[0 + i]);
        r.poseSha256[i] = static_cast<std::uint8_t>(in[32 + i]);
        r.segmentationFp[i] = static_cast<std::uint8_t>(in[64 + i]);
        r.rayFp[i] = static_cast<std::uint8_t>(in[96 + i]);
    }
    r.segments = GetU32(in, 128);
    r.gridResolution = GetU32(in, 132);
    r.alpha = std::bit_cast<float>(GetU32(in, 136));
    r.kMin = static_cast<std::uint16_t>(static_cast<std::uint16_t>(in[140]) |
                                        (static_cast<std::uint16_t>(in[141]) << 8));
    r.builderKind = static_cast<std::uint8_t>(in[142]);
    p = r;
    return true;
}

std::string FirstProvenanceMismatch(const SwapProvenance& expected, const SwapProvenance& got) {
    if (expected.meshSha256 != got.meshSha256) return "meshSha256";
    if (expected.poseSha256 != got.poseSha256) return "poseSha256";
    if (expected.segmentationFp != got.segmentationFp) return "segmentationFp";
    if (expected.rayFp != got.rayFp) return "rayFp";
    if (expected.segments != got.segments) return "segments";
    if (expected.gridResolution != got.gridResolution) return "gridResolution";
    if (!SameAlpha(expected.alpha, got.alpha)) return "alpha";
    if (expected.kMin != got.kMin) return "kMin";
    if (expected.builderKind != got.builderKind) return "builderKind";
    return {};
}

std::string DigestToHex(const std::array<std::uint8_t, 32>& d) {
    static constexpr char kDigits[] = "0123456789abcdef";
    std::string hex;
    hex.resize(64);
    for (std::size_t i = 0; i < 32; ++i) {
        hex[2 * i] = kDigits[d[i] >> 4];
        hex[2 * i + 1] = kDigits[d[i] & 0x0Fu];
    }
    return hex;
}

bool HexToDigest(const std::string& hex, std::array<std::uint8_t, 32>& d) noexcept {
    if (hex.size() != 64) return false;

    std::array<std::uint8_t, 32> r{};
    for (std::size_t i = 0; i < 32; ++i) {
        const std::uint8_t hi = HexNibble(hex[2 * i]);
        const std::uint8_t lo = HexNibble(hex[2 * i + 1]);
        if (hi == 0xFFu || lo == 0xFFu) return false;
        r[i] = static_cast<std::uint8_t>((hi << 4) | lo);
    }
    d = r;
    return true;
}

} // namespace nosp::spatial
