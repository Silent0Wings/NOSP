#pragma once

#include "nosp/Core.hpp"

#include <cstddef>
#include <cstdint>
#include <filesystem>
#include <span>
#include <string>
#include <vector>

namespace nosp::camera {

/// Serialize/deserialize camera viewpoints for ML pipeline ingestion and
/// trajectory playback.
///
/// Two on-disk formats, both round-tripping bit-exactly:
/// - Binary: a versioned container (magic + version + count + CRC32) around
///   packed 36-byte `CameraPoseRecord` PODs. Every multi-byte scalar is
///   emitted in explicit little-endian order so files are byte-identical
///   regardless of host endianness, and a CRC-32 checksum guards the record
///   array against truncation and in-flight corruption.
/// - JSON: human-readable records plus bounding-sphere metadata via
///   nlohmann/json.
///
/// CSV is also provided for offline-tooling interoperability.
///
/// Writers open with `std::ios::trunc` and return false on any stream
/// failure; readers validate the container (magic, version, size, CRC32)
/// before committing to `out`, so a failed read leaves `out` untouched.
class PoseSerializer {
public:
    static constexpr char kBinaryMagic[8] = { 'N', 'O', 'S', 'P', 'P', 'O', 'S', 'E' };
    static constexpr std::uint32_t kBinaryVersion = 1;

    /// Byte size of one packed record on disk (8x float32 LE + 1x u32 LE).
    static constexpr std::size_t kRecordSize = sizeof(CameraPoseRecord);

    /// On-disk header size: magic[8] | version(u32 LE) | count(u32 LE) |
    /// crc32(u32 LE). The CRC covers only the record array that follows.
    static constexpr std::size_t kHeaderSize = 20;

    static_assert(kRecordSize == 36, "CameraPoseRecord must be exactly 36 bytes.");

    // --- Primitives: explicit little-endian + CRC32 --------------------------

    /// CRC-32 (IEEE 802.3: reflected polynomial 0xEDB88320, init 0xFFFFFFFF,
    /// complement on output) over an arbitrary zero-copy byte view. Matches
    /// zlib's crc32() and Python's zlib.crc32().
    [[nodiscard]] static std::uint32_t Crc32(std::span<const std::uint8_t> data);

    /// Encode one record into exactly `kRecordSize` little-endian bytes.
    static void EncodeRecordLe(const CameraPoseRecord& src,
                               std::span<std::uint8_t, kRecordSize> dst);

    /// Decode `kRecordSize` little-endian bytes into one record.
    static void DecodeRecordLe(std::span<const std::uint8_t, kRecordSize> src,
                               CameraPoseRecord& dst);

    // --- Binary --------------------------------------------------------------

    /// Write `poses` as a little-endian, CRC32-protected binary container.
    /// The record array is streamed directly from a zero-copy byte view of the
    /// caller's buffer (no intermediate copy on little-endian hosts).
    [[nodiscard]] static bool WriteBinary(const std::filesystem::path& path,
                                          std::span<const CameraPoseRecord> poses);

    /// Read a binary container. Validates magic, version, size, and CRC32;
    /// `out` is untouched on any failure.
    [[nodiscard]] static bool ReadBinary(const std::filesystem::path& path,
                                         std::vector<CameraPoseRecord>& out);

    // --- CSV -----------------------------------------------------------------

    /// Write CSV with header `id,pos_x,pos_y,pos_z,rot_w,rot_x,rot_y,rot_z,fov`.
    /// Floats are printed with `std::to_chars` (shortest round-trip), so reads
    /// are bit-exact.
    [[nodiscard]] static bool WriteCsv(const std::filesystem::path& path,
                                       std::span<const CameraPoseRecord> poses);

    /// Read CSV written by WriteCsv; validates the header row and rejects
    /// malformed rows. `out` untouched on failure.
    [[nodiscard]] static bool ReadCsv(const std::filesystem::path& path,
                                      std::vector<CameraPoseRecord>& out);

    // --- JSON -----------------------------------------------------------------

    /// Write JSON: `{ "version", "count", "boundingSphere": {center, radius},
    /// "poses": [ {id, pos:[3], rot:[4], fov}, ... ] }`.
    [[nodiscard]] static bool WriteJson(const std::filesystem::path& path,
                                        std::span<const CameraPoseRecord> poses,
                                        const BoundingBox& bounds);

    /// Read JSON written by WriteJson (the bounding-sphere block is optional on
    /// read). `out` untouched on failure.
    [[nodiscard]] static bool ReadJson(const std::filesystem::path& path,
                                       std::vector<CameraPoseRecord>& out);
};

} // namespace nosp::camera
