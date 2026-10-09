#pragma once

// DepthPlaneDatasetFile — packed, versioned, CRC-protected binary export format
// for the per-view depth-budget labels produced by DepthPlaneLabeler
// (backlog `depth-and-plane-predictor`, idea 08, sub-task `nospdp-dataset`).
//
// Contract: `.ignore/implementation/depthplane_frozen_contract.md` section 3.
//
// File layout (all payloads fixed-size packed structs, so the expected size is
// computable from the header alone):
//
//   DepthPlaneHeader (64 bytes)
//     | recordCount x DepthPlaneRecord (4468 bytes each)
//
// => expected file size = 64 + 4468 * recordCount.
//
// This is an INDEPENDENTLY versioned contract (kDepthPlaneSchemaVersion). It
// does NOT touch kDatasetSchemaVersion (frozen at 2, the flat .nospds records)
// nor kHierDatasetVersion (frozen at 1, the NOSPHIE node records): Model 1 and
// Model 2 readers stay bit-identical.
//
// The 153-float per-node cost vector is tied to the frozen axis sweep
// (stepCount = 50 -> 3 * 51 candidates) exactly as the other two formats pin
// it, and candidateCount is stored in the header so a future sweep change is
// detectable rather than silently misaligning every record.
//
// Determinism contract: identical views (same order, same float bits) ->
// byte-identical files. Every float is copied bit-for-bit with no arithmetic,
// so the +infinity costs of absent/unmeasured nodes round-trip exactly.

#include "nosp/Core.hpp"                             // CameraPoseRecord (36 bytes)
#include "nosp/spatial/DatasetSchema.hpp"            // ComputeCRC32, kCandidateCount
#include "nosp/spatial/DepthPlaneLabeler.hpp"        // DepthPlaneLabel, budget constants

#include <cstdint>
#include <filesystem>
#include <span>
#include <string>
#include <vector>

namespace nosp::spatial {

inline constexpr std::uint16_t kDepthPlaneSchemaVersion = 1;
/// 0 = symmetric D in {0..3} (K = 4). Per-side mode is reserved, not implemented.
inline constexpr std::uint16_t kDepthPlaneBudgetModeSymmetric = 0;

#pragma pack(push, 1)

/// Binary header preceding the Model 3 depth-plane records (exactly 64 bytes).
struct DepthPlaneHeader {
    char magic[8] = { 'N', 'O', 'S', 'P', 'D', 'P', '\0', '\0' }; ///< "NOSPDP\0\0"
    std::uint16_t version = kDepthPlaneSchemaVersion;             ///< 1
    std::uint16_t budgetMode = kDepthPlaneBudgetModeSymmetric;    ///< 0 = symmetric
    std::uint32_t recordCount = 0;                                ///< DepthPlaneRecord count
    std::uint32_t candidateCount = static_cast<std::uint32_t>(kCandidateCount); ///< 153
    std::uint32_t maxNodes = static_cast<std::uint32_t>(kDepthPlaneMaxNodes);   ///< 7
    std::uint32_t recordSize = 0;                                 ///< sizeof(DepthPlaneRecord)
    float ct = 1.0f;                                              ///< traversal box-test weight
    float ci = 1.2f;                                              ///< primitive intersection weight
    std::uint32_t payloadCrc32 = 0;                               ///< over everything after this
    std::uint32_t lambdaCount = static_cast<std::uint32_t>(kDepthPlaneLambdaCount); ///< 5
    float lambdaGrid[kDepthPlaneLambdaCount] = { 0.0f, 0.0005f, 0.001f, 0.002f, 0.005f };
};                                                                // 8+2+2+4+4+4+4+4+4+4+4+20 = 64
static_assert(sizeof(DepthPlaneHeader) == 64,
              "DepthPlaneHeader must be exactly 64 bytes for binary dataset compatibility.");

/// One forced internal node of a view's labelled tree (exactly 628 bytes).
///
/// `axis` is int8 (not int32) so the record lands on exactly 628 bytes with no
/// padding: 1 + 1 + 2 + 4 + 4 + 4 + 4*153 = 628. Its range {-1, 0, 1, 2} fits
/// with room to spare. The static_assert below is the contract -- a layout
/// mistake is a compile error rather than a silently misaligned file.
struct DepthPlaneNodeRecord {
    std::int8_t   axis = -1;         ///< -1 => absent / unlabelled; else 0/1/2
    std::uint8_t  present = 0;       ///< 1 iff this node is inside the view's nodeCount prefix
    std::uint8_t  reserved8[2] = { 0, 0 };
    float t = 0.5f;                  ///< normalized offset within this node's own bounds
    float cost = 0.0f;               ///< +infinity for absent nodes is EXPECTED
    float headroomPct = 0.0f;        ///< (sahCost - cost) / sahCost * 100, 0 when unmeasured
    float costVector[kCandidateCount] = { 0.0f }; ///< valid iff axis >= 0; +inf for rejected
};
#pragma pack(pop)

static_assert(sizeof(DepthPlaneNodeRecord) == 628,
              "DepthPlaneNodeRecord must be exactly 628 bytes (contract section 3).");

#pragma pack(push, 1)
/// One viewpoint's depth-budget label record (exactly 4468 bytes).
struct DepthPlaneRecord {
    CameraPoseRecord pose{};                                    ///< 36 bytes (frozen, shared)
    float sahCost = 0.0f;                                       ///< C_SAH for this view
    float costByBudget[kDepthPlaneBudgetCount] = { 0.0f };      ///< C(D), +inf where unmeasured
    std::uint8_t planesByBudget[kDepthPlaneBudgetCount] = { 0, 1, 3, 7 };
    std::uint8_t bestBudgetByLambda[kDepthPlaneLambdaCount] = { 0, 0, 0, 0, 0 };
    std::uint8_t nodeCount = 0;                                 ///< COUNT of present slots (<= 7)
    std::uint8_t reserved8[2] = { 0, 0 };
    float footprint = 0.0f;                                     ///< root screen coverage [0,1]
    DepthPlaneNodeRecord nodes[kDepthPlaneMaxNodes]{};          ///< preorder
};                                                              // 36+4+16+4+5+1+2+4+4396 = 4468
#pragma pack(pop)

static_assert(sizeof(DepthPlaneRecord) == 4468,
              "DepthPlaneRecord must be exactly 4468 bytes (contract section 3).");
/// One view's contribution to the file: pose + the labeler's depth-plane label.
struct DepthPlaneExportView {
    CameraPoseRecord pose{};
    DepthPlaneLabel label;
};

/// Binary writer/reader for Model 3 depth-plane ground-truth records.
/// Determinism contract: identical views (same order, same float bits) ->
/// byte-identical files.
class DepthPlaneDatasetFile {
public:
    /// Returns false (and writes NOTHING -- everything is validated before the
    /// file is opened) when a record violates the format contract:
    /// `nodeCount != count of present slots`, `present != (axis >= 0)` for any
    /// slot, `axis` outside {-1, 0, 1, 2}, an ancestor-closure violation
    /// (`Present(s) => Present(parent(s))`), or a `costByBudget[0]` that is not
    /// bit-identical to `sahCost`. Storing the derived fields rather than
    /// re-deriving them at read time means a writer bug is caught here instead
    /// of surfacing as a mysteriously wrong training signal.
    /// Invalid/empty labels are allowed and contribute a zero node table.
    [[nodiscard]] static bool Write(const std::filesystem::path& path,
                                    std::span<const DepthPlaneExportView> views,
                                    float ct = 1.0f, float ci = 1.2f,
                                    std::string* outError = nullptr);

    /// Strict reader mirroring DatasetFile::Read / HierarchicalDatasetFile::Read:
    /// validates magic, version, recordSize, candidateCount, maxNodes, budgetMode,
    /// exact file size and payload CRC32, THEN the structural invariants above.
    /// On failure returns false, fills outError with one actionable sentence and
    /// leaves outRecords empty.
    [[nodiscard]] static bool Read(const std::filesystem::path& path,
                                   DepthPlaneHeader& outHeader,
                                   std::vector<DepthPlaneRecord>& outRecords,
                                   std::string* outError = nullptr);

    /// Exact payload size for \p recordCount records (header excluded).
    [[nodiscard]] static constexpr std::size_t PayloadBytes(std::size_t recordCount) noexcept {
        return recordCount * sizeof(DepthPlaneRecord);
    }
};

} // namespace nosp::spatial
