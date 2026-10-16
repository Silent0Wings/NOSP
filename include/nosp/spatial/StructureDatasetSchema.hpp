#pragma once

// `.nospstruct` sidecar — the per-view structure-selection labels
// (plan_per_view_structure_selection.md Stage 1 Item 5, Stage 2 Item 5).
//
// One file per mesh. Whole-file write, the same discipline as `.nospfam`
// (FamilyDatasetFile): the caller fills `views` indexed by view, so the bytes
// depend only on the view order, never on the thread count that produced them.
//
// Little-endian layout, version 1 (the Python reader
// `tools/training/nosp_struct_schema.py` mirrors it field for field):
//
//   StructFileHeader                 (fixed, 48 bytes)
//   entrantCount x entrant row       (variable: id u16, status u8, pad u8,
//                                     nameLen u16, name bytes,
//                                     configLen u16, config bytes,
//                                     reasonLen u16, reason bytes)
//   gridVariantCount x f32           (cell edge of each grid variant)
//   viewCount x StructViewRecordV1   (fixed size, see below)
//
// `payloadCrc32` is the CRC32 (IEEE, zlib polynomial) of every byte after the
// header. A reader rejects a bad magic, an unknown version, a CRC mismatch, an
// entrant id >= kEntrantCount, a truncated file, and trailing bytes.

#include "nosp/spatial/StructureExporters.hpp" // ExportStatus, kEntrantCount
#include "nosp/spatial/StructureSelector.hpp"  // EntrantCost, StructureViewResult

#include <array>
#include <cstdint>
#include <filesystem>
#include <span>
#include <string>
#include <vector>

namespace nosp::spatial {

inline constexpr std::array<char, 8> kStructMagic = { 'N', 'O', 'S', 'P', 'S', 'T', 'R', 'C' };
inline constexpr std::uint32_t kStructVersion = 1;

/// Grid variants traced per view besides the uniform-grid entrant itself
/// (plan §6, "grid cost depends heavily on cell size"): the backend cell size
/// x {0.5, 0.75, 1, 1.5, 2} and the cube-root rule. The report picks the best
/// of the five sweep points by MEAN cost over all views (never per view).
inline constexpr std::size_t kGridVariantCount = 6;

#pragma pack(push, 1)
struct StructFileHeader {
    std::array<char, 8> magic = kStructMagic;
    std::uint32_t version = kStructVersion;
    std::uint32_t entrantCount = 0;      ///< Rows in the entrant table (== kEntrantCount)
    std::uint32_t gridVariantCount = 0;  ///< == kGridVariantCount
    std::uint32_t viewCount = 0;
    std::uint32_t raysPerView = 0;       ///< M*M rays traced per view
    std::uint32_t triangleCount = 0;
    float traversalCost = 1.0f;          ///< Ct used for `composite`
    float intersectionCost = 1.2f;       ///< Ci used for `composite`
    std::uint32_t meshFingerprint = 0;   ///< CRC32 of the triangle soup bytes
    std::uint32_t payloadCrc32 = 0;
};
static_assert(sizeof(StructFileHeader) == 48, "StructFileHeader is a 48-byte on-disk record");

/// One entrant's cost as stored on disk (packed; mirrors `EntrantCost`).
struct StructCostV1 {
    std::uint64_t nodeTests = 0;
    std::uint64_t triTests = 0;
    double composite = 0.0;
    std::uint8_t status = 1;             ///< ExportStatus; 1 = Uncounted
};
static_assert(sizeof(StructCostV1) == 25, "StructCostV1 is a 25-byte on-disk record");

/// One view, fixed size.
struct StructViewRecordV1 {
    std::uint32_t viewIndex = 0;
    std::array<StructCostV1, kEntrantCount> costs{};      ///< Indexed by entrant id
    std::uint16_t winner = 0;
    float marginPct = 0.0f;
    std::uint32_t tieMask = 0;
    std::array<StructCostV1, kGridVariantCount> gridVariants{};
};
#pragma pack(pop)
static_assert(sizeof(StructViewRecordV1) == 4 + 25 * kEntrantCount + 2 + 4 + 4 + 25 * kGridVariantCount,
              "StructViewRecordV1 must stay packed; the Python reader asserts its itemsize");

/// One row of the entrant table: the export outcome of an entrant for this mesh.
struct StructEntrantRow {
    std::uint16_t id = 0;
    ExportStatus status = ExportStatus::Uncounted;
    std::string name;          ///< EntrantName(id)
    std::string configString;  ///< Effective build config, e.g. "bucket=8 depth=12 bins=16"
    std::string reason;        ///< Empty for Ok; the verbatim export reason otherwise
};

/// In-memory form of one view (what the CLI fills per view).
struct StructViewEntry {
    std::uint32_t viewIndex = 0;
    StructureViewResult result{};
    std::array<EntrantCost, kGridVariantCount> gridVariants{};
};

struct StructureDataset {
    StructFileHeader header{};                 ///< magic/version/counts/crc filled by Write
    std::vector<StructEntrantRow> entrants;    ///< Ascending id, exactly kEntrantCount rows
    std::array<float, kGridVariantCount> gridVariantCellSizes{};
    std::vector<StructViewEntry> views;        ///< Ascending viewIndex, no gaps
};

class StructureDatasetFile {
public:
    /// Write \p data to \p path. Fills the header's magic, version, counts and
    /// CRC from \p data (the caller sets raysPerView, triangleCount, Ct, Ci and
    /// meshFingerprint). Refuses (false + \p why) entrant tables that are not
    /// exactly ids 0..kEntrantCount-1 ascending, and views that are not
    /// 0..n-1 ascending. Writes to `<path>.tmp` then renames.
    static bool Write(const std::filesystem::path& path, const StructureDataset& data,
                      std::string* why = nullptr);

    /// Read and fully validate (see the file comment). False + \p why on any defect.
    static bool Read(const std::filesystem::path& path, StructureDataset& out,
                     std::string* why = nullptr);
};

/// CRC32 (IEEE) of \p bytes; exposed for the mesh fingerprint and the tests.
[[nodiscard]] std::uint32_t StructCrc32(std::span<const std::uint8_t> bytes) noexcept;

} // namespace nosp::spatial
