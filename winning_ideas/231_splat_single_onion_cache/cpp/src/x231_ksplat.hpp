#pragma once

// Idea 231: byte copy of idea 230's reader (namespace x231). Idea 230 is itself a copy of idea 219's reader. Idea 219 (constant splat cutoff on real captured scenes): a reader for the `.ksplat` files of the GaussianSplats3D
// viewer. It fills the engine's nosp::render::SplatCloud (mean, scale, rotation, opacity, rgb) and calls the engine's
// ComputeCovariances. Nothing in src/ or include/ is edited.
//
// Layout (little endian), from plan_219 section 3.2:
//   file header, 4096 bytes: version major (byte 0), minor (1), max section count (u32 at 4), section count (8),
//     max splat count (12), splat count (16), compression level (u16 at 20), scene centre (3 x f32 at 24),
//     smallest and largest harmonics value (f32 at 36 and 40)
//   section headers, 1024 bytes each, `max section count` of them, from byte 4096: splat count (u32 at 0),
//     max splat count (4), bucket size (8), bucket count (12), bucket block size (f32 at 16), bucket storage bytes
//     (u16 at 20), compression scale range (u32 at 24), full bucket count (32), partly filled bucket count (36),
//     harmonics degree (u16 at 40)
//   section data, from 4096 + 1024 x max section count, one section after the other:
//     partly filled bucket lengths (u32 each), bucket centres (3 x f32 each, full buckets first), then
//     `max splat count` records of `bytes per splat`
//
// One record, levels 1 and 2: centre 3 x u16 at 0, scale 3 half floats at 6, rotation 4 half floats at 12, colour
// r, g, b, a bytes at 20. Level 0: centre 3 x f32 at 0, scale 3 x f32 at 12, rotation 4 x f32 at 24, colour at 40.
// Harmonics (after the colour) are skipped: this idea draws one colour per splat.
//
// NOT CONFIRMED by the plan, so both readings exist (RotOrder): which of the four rotation values is w.
// Offline only: allocates; never used inside a timed frame.

#include "nosp/render/SplatCloud.hpp"

#include <cstddef>
#include <cstdint>
#include <span>
#include <string>
#include <vector>

namespace x231 {

inline constexpr std::size_t kKsplatHeaderBytes = 4096;
inline constexpr std::size_t kKsplatSectionHeaderBytes = 1024;
inline constexpr std::uint32_t kKsplatDefaultScaleRange = 32767;

/// Which of the four stored rotation values is w. WXYZ: w first (the plan's best reading, the INRIA order).
enum class RotOrder : std::uint8_t { WXYZ, XYZW };

struct KsplatSection {
    std::uint32_t splatCount = 0;
    std::uint32_t maxSplatCount = 0;
    std::uint32_t bucketSize = 0;
    std::uint32_t bucketCount = 0;
    float bucketBlockSize = 0.0f;
    std::uint16_t bucketStorageBytes = 0;
    std::uint32_t compressionScaleRange = 0; ///< As stored (0 means the level's default)
    std::uint32_t fullBucketCount = 0;
    std::uint32_t partialBucketCount = 0;
    std::uint16_t shDegree = 0;
    std::uint32_t bytesPerSplat = 0;         ///< From the level and the degree
    std::uint64_t dataOffset = 0;            ///< First byte of the section's data in the file
    std::uint64_t sizeBytes = 0;             ///< bytes per splat x max splats + 12 x buckets + 4 x partly filled
    std::uint64_t partialLengthSum = 0;      ///< Sum of the partly filled bucket lengths
};

struct KsplatHeader {
    std::uint8_t versionMajor = 0;
    std::uint8_t versionMinor = 0;
    std::uint32_t maxSectionCount = 0;
    std::uint32_t sectionCount = 0;
    std::uint32_t maxSplatCount = 0;
    std::uint32_t splatCount = 0;
    std::uint16_t compressionLevel = 0;
    float sceneCentre[3] = { 0.0f, 0.0f, 0.0f };
    float shMin = 0.0f;
    float shMax = 0.0f;
    std::vector<KsplatSection> sections; ///< The first `sectionCount` sections
    std::uint64_t expectedFileBytes = 0; ///< Headers plus every section's size
};

struct KsplatLoad {
    KsplatHeader header;
    nosp::render::SplatCloud cloud;      ///< Covariances and bounds computed
    std::uint64_t fileBytes = 0;
    std::size_t nonFiniteValues = 0;     ///< Centre, scale or rotation values that are not finite
    std::size_t rotLengthInRange = 0;    ///< Splats whose rotation length before normalising is in [0.9, 1.1]
    std::size_t repairedQuats = 0;       ///< Rotations replaced by identity (not finite or too short)
    std::size_t nonPositiveScales = 0;   ///< Splats with a scale value <= 0
    std::string error;                   ///< Empty on success
    [[nodiscard]] bool Ok() const noexcept { return error.empty(); }
};

/// IEEE 754 half float (16 bits) to float.
[[nodiscard]] float HalfToFloat(std::uint16_t h) noexcept;

/// Bytes of one splat record for a compression level (0, 1, 2) and a harmonics degree (0, 1, 2); 0 when unknown.
[[nodiscard]] std::uint32_t KsplatBytesPerSplat(unsigned level, unsigned shDegree) noexcept;

/// Parse the file header and the section headers, with the round-number checks: version 0.1, known level and
/// degree, per section full buckets x bucket size + partly filled lengths = splat count, section sizes add up to
/// the file size, section splat counts add up to the header's count. False with \p err set on any failure.
[[nodiscard]] bool ParseKsplatHeader(std::span<const std::uint8_t> bytes, KsplatHeader& out, std::string& err);

/// Decode every splat of an in-memory file into a SplatCloud.
[[nodiscard]] KsplatLoad ParseKsplat(std::span<const std::uint8_t> bytes, RotOrder rot);

/// Read \p path and decode it. A missing file is an error result, never a throw.
[[nodiscard]] KsplatLoad LoadKsplat(const std::string& path, RotOrder rot);

} // namespace x231
