#pragma once

// HierarchicalDatasetExporter — packed, versioned, CRC-protected binary
// export format for multi-level tree ground-truth records produced by the
// HierarchicalLabeler (sub-task `hierarchical-dataset-exporter` of backlog
// entry `hierarchical-split-recursion`, plan stage 5).
//
// File layout (all payloads fixed-size packed structs, so the expected size
// is computable from the header alone):
//
//   HierarchicalDatasetHeader (64 bytes)
//     | viewCount x HierarchicalViewRecord  (52 bytes each)
//     | nodeCount x HierarchicalNodeRecord  (684 bytes each)
//
// => expected file size = 64 + 52 * viewCount + 684 * nodeCount.
//
// This format is an INDEPENDENTLY versioned contract (kHierDatasetVersion),
// NOT kDatasetSchemaVersion: the flat v2 DatasetRecord layout and its Python
// reader are frozen and must not be disturbed (plan §2 non-goals). The
// 153-float cost vector per node is tied to the frozen axis sweep
// (stepCount = 50 -> 3 * 51 candidates) exactly as DatasetGenConfig's
// "schema v2: MUST be 50" rule pins stepCount, and candidateCount is stored
// in the header so a future sweep change is detectable rather than silently
// misaligned.
//
// Determinism contract: identical views (same order, same float bits) ->
// byte-identical files. Float fields are copied bit-for-bit (trivially
// copyable record assignment, no arithmetic), so +infinity costs — the
// EXPECTED value for unmeasured leaf costs — round-trip exactly.

#include "nosp/Core.hpp"                        // CameraPoseRecord (36 bytes)
#include "nosp/spatial/DatasetSchema.hpp"       // ComputeCRC32
#include "nosp/spatial/HierarchicalLabeler.hpp" // HierarchicalLabel (read-only dependency)
#include <cstdint>
#include <filesystem>
#include <span>
#include <string>
#include <vector>

namespace nosp::spatial {

inline constexpr std::uint16_t kHierDatasetVersion = 1;

#pragma pack(push, 1)
struct HierarchicalDatasetHeader {          // exactly 64 bytes
    char magic[8] = { 'N','O','S','P','H','I','E','\0' };  // "NOSPHIE\0"
    std::uint16_t version = kHierDatasetVersion;
    std::uint16_t reserved16 = 0;
    std::uint32_t viewCount = 0;
    std::uint32_t nodeCount = 0;            // total node records in the payload
    std::uint32_t candidateCount = 153;     // frozen axis sweep (stepCount = 50)
    std::uint32_t nodeRecordSize = 0;       // sizeof(HierarchicalNodeRecord)
    float ct = 1.0f;
    float ci = 1.2f;
    std::uint32_t payloadCrc32 = 0;         // ComputeCRC32 over everything after the header
    std::uint8_t reserved[24] = { 0 };
};                                          // 8+2+2+4+4+4+4+4+4+4+24 = 64
static_assert(sizeof(HierarchicalDatasetHeader) == 64,
              "HierarchicalDatasetHeader must be exactly 64 bytes for binary dataset compatibility.");

struct HierarchicalViewRecord {             // exactly 52 bytes
    CameraPoseRecord pose{};                // 36 bytes (frozen, shared with DatasetRecord)
    std::uint32_t nodeCount = 0;            // nodes belonging to this view
    std::uint32_t firstNodeIndex = 0;       // index of this view's first node record
    std::uint32_t appliedDepth = 0;         // clamped D used for this viewpoint
    float footprint = 0.0f;                 // root screen coverage in [0,1]
};
static_assert(sizeof(HierarchicalViewRecord) == 52,
              "HierarchicalViewRecord must be exactly 52 bytes for binary dataset compatibility.");

struct HierarchicalNodeRecord {             // exactly 684 bytes
    float boxMin[3] = { 0,0,0 };
    float boxMax[3] = { 0,0,0 };
    std::uint32_t viewIndex = 0;            // which view this node belongs to
    std::uint32_t nodeIndex = 0;            // preorder index within that view
    std::uint32_t depth = 0;
    std::uint32_t parent = kInvalidLabelNode;
    std::int32_t  axis = -1;                // -1 => leaf / unlabelled
    float t = 0.5f;
    float cost = 0.0f;                      // +infinity for unmeasured (leaf) costs is EXPECTED
    float sahCost = 0.0f;
    float headroomPct = 0.0f;
    std::uint8_t nearTie = 0;
    std::uint8_t isLeaf = 1;
    std::uint8_t reserved8[2] = { 0, 0 };
    std::uint32_t triCount = 0;
    std::uint32_t rayCount = 0;
    float costVector[153] = { 0.0f };       // valid iff axis >= 0; +inf for rejected candidates
};                                          // 24+4*5+4+4*4+4+1+1+2+4+4+612 = 684
static_assert(sizeof(HierarchicalNodeRecord) == 684,
              "HierarchicalNodeRecord must be exactly 684 bytes for binary dataset compatibility.");

/// Version 2 (multi-level-mixed-family-labels): the v1 record followed by the
/// node's winning family, its params and the per-family bests. In v2 an
/// internal node has axis 0..2 with familyId 0, or axis 3
/// (SplitConstrainedBuilder::kOrientedAxis) with familyId 1..4; leaves keep
/// axis -1 and familyId 0.
inline constexpr std::uint16_t kHierDatasetVersionV2 = 2;

struct HierarchicalNodeRecordV2 {           // exactly 724 bytes
    HierarchicalNodeRecord base{};          // 684: the v1 fields, unchanged
    std::uint16_t familyId = 0;
    std::uint16_t reserved16 = 0;
    float params[4] = { 0, 0, 0, 0 };
    float perFamilyBestCost[5] = { 0, 0, 0, 0, 0 }; // +inf: family not run / no valid candidate
};                                          // 684+2+2+16+20 = 724
static_assert(sizeof(HierarchicalNodeRecordV2) == 724,
              "HierarchicalNodeRecordV2 must be exactly 724 bytes for binary dataset compatibility.");

#pragma pack(pop)

/// One view's contribution to the file: pose + the labeler's tree.
struct HierarchicalExportView {
    CameraPoseRecord pose{};
    HierarchicalLabel label;
};

/// Binary writer/reader for hierarchical ground-truth records.
/// Determinism contract: identical views (same order, same float bits) ->
/// byte-identical files.
class HierarchicalDatasetFile {
public:
    /// Returns false (and writes NOTHING — validate fully before opening the
    /// file) when any scored node's costVector.size() != 153: the record
    /// layout is pinned to the frozen 153-candidate sweep, exactly as
    /// DatasetGenConfig's "schema v2: MUST be 50" rule pins stepCount.
    /// Invalid/empty labels are allowed and contribute nodeCount 0.
    /// \p version 1 (default, byte-identical to the original format) or 2
    /// (kHierDatasetVersionV2: mixed-family fields). Version 1 refuses a label
    /// carrying a non-axis family (it cannot represent it).
    [[nodiscard]] static bool Write(const std::filesystem::path& path,
                                    std::span<const HierarchicalExportView> views,
                                    float ct = 1.0f, float ci = 1.2f,
                                    std::string* outError = nullptr,
                                    std::uint16_t version = kHierDatasetVersion);

    /// Strict reader mirroring DatasetFile::Read: validates magic, version,
    /// nodeRecordSize, candidateCount, exact file size, payload CRC32, THEN
    /// structural invariants (view node counts sum to header.nodeCount;
    /// firstNodeIndex arithmetic; node records grouped in view order with
    /// nodeIndex 0..count-1; parent is kInvalidLabelNode iff nodeIndex == 0,
    /// else a valid index BELOW nodeIndex in the same view; depth <= that
    /// view's appliedDepth; isLeaf == (axis < 0)). On failure returns false,
    /// fills outError with one actionable sentence, and leaves outViews
    /// empty.
    [[nodiscard]] static bool Read(const std::filesystem::path& path,
                                   HierarchicalDatasetHeader& outHeader,
                                   std::vector<HierarchicalExportView>& outViews,
                                   std::string* outError = nullptr);
};

} // namespace nosp::spatial
