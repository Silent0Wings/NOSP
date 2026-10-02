#pragma once

#include "nosp/Core.hpp"

#include <filesystem>
#include <span>
#include <string>
#include <vector>

namespace nosp::camera {

/// Serialize/deserialize camera viewpoints for ML pipeline ingestion.
///
/// Three formats, all round-tripping bit-exactly:
/// - Binary: versioned container (magic + version + count) around packed
///   36-byte `CameraPoseRecord` PODs; written with a single buffered write.
/// - CSV: `id,pos_x,...,fov` with shortest-round-trip floats (`std::to_chars`).
/// - JSON: records plus bounding-sphere metadata, via nlohmann/json.
///
/// All writers are atomic-ish: they open with `std::ios::trunc` and return
/// false on any stream failure; readers validate the container before
/// committing to `out`.
class PoseSerializer {
public:
    static constexpr char kBinaryMagic[8] = { 'N', 'O', 'S', 'P', 'P', 'O', 'S', 'E' };
    static constexpr std::uint32_t kBinaryVersion = 1;

    /// Packed on-disk header preceding the record array (16 bytes).
    struct BinaryHeader {
        char magic[8];           ///< kBinaryMagic
        std::uint32_t version;   ///< kBinaryVersion
        std::uint32_t count;     ///< Number of CameraPoseRecord that follow
    };
    static_assert(sizeof(BinaryHeader) == 16, "BinaryHeader must be 16 bytes.");

    // --- Binary ---------------------------------------------------------------

    /// Write `poses` as a versioned binary container. Single `ostream::write`
    /// for the payload (zero-copy streaming, spec stage 1 item 2).
    [[nodiscard]] static bool WriteBinary(const std::filesystem::path& path,
                                          std::span<const CameraPoseRecord> poses);

    /// Read a binary container. Validates magic, version, count against the
    /// actual file size; rejects truncated or foreign files without touching
    /// `out` on failure.
    [[nodiscard]] static bool ReadBinary(const std::filesystem::path& path,
                                         std::vector<CameraPoseRecord>& out);

    // --- CSV ------------------------------------------------------------------

    /// Write CSV with header `id,pos_x,pos_y,pos_z,rot_w,rot_x,rot_y,rot_z,fov`.
    /// Floats printed via `std::to_chars` (shortest round-trip) so reads are
    /// bit-exact.
    [[nodiscard]] static bool WriteCsv(const std::filesystem::path& path,
                                       std::span<const CameraPoseRecord> poses);

    /// Read CSV written by WriteCsv. Validates the header row; rejects
    /// malformed rows. `out` is untouched on failure.
    [[nodiscard]] static bool ReadCsv(const std::filesystem::path& path,
                                      std::vector<CameraPoseRecord>& out);

    // --- JSON -----------------------------------------------------------------

    /// Write JSON: `{ "version", "count", "boundingSphere": {center, radius},
    /// "poses": [ {id, pos:[3], rot:[4], fov}, ... ] }`.
    [[nodiscard]] static bool WriteJson(const std::filesystem::path& path,
                                        std::span<const CameraPoseRecord> poses,
                                        const BoundingBox& bounds);

    /// Read JSON written by WriteJson (bounding-sphere block is optional on
    /// read). `out` is untouched on failure.
    [[nodiscard]] static bool ReadJson(const std::filesystem::path& path,
                                       std::vector<CameraPoseRecord>& out);
};

} // namespace nosp::camera
