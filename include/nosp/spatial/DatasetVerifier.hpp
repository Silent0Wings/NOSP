#pragma once

// Dataset verifier (collection-flow-viewer `replay-and-verify-all`): proves a
// .nospds equals a fresh evaluation. Poses are regenerated from the dataset's
// provenance (RegenerateCollectorPoses), every record is re-evaluated through the
// collector's own per-pose path (EvaluatePoseForDataset) and compared byte for
// byte, naming the first differing field of each mismatching record.

#include "nosp/spatial/MeshSplitter.hpp" // Triangle

#include <cstdint>
#include <filesystem>
#include <span>
#include <string>
#include <vector>

namespace nosp::spatial {

struct DatasetRecordMismatch {
    std::uint32_t record = 0;
    std::string field; ///< first differing field ("pose", "bestCost", "costVector[17]", ...)
};

struct DatasetVerifyReport {
    std::uint32_t records = 0;   ///< records checked
    std::uint32_t matches = 0;
    std::vector<DatasetRecordMismatch> mismatches;
};

enum class DatasetVerifyStatus : std::uint8_t {
    Ok,          ///< every checked record was compared (mismatches are in the report)
    IoError,     ///< unreadable dataset / provenance, triangle count or pose count mismatch
    Unsupported, ///< provenance records evaluator settings the collector path cannot reproduce
};

/// Verify `maxRecords` records (0 = all) of `dataset` on `tris` (the mesh the
/// provenance names; the caller checks its hash). Deterministic.
[[nodiscard]] DatasetVerifyStatus VerifyDatasetAgainstFreshEvaluation(const std::filesystem::path& dataset,
                                                                     std::span<const Triangle> tris,
                                                                     DatasetVerifyReport& report, std::string& err,
                                                                     std::uint32_t maxRecords = 0);

} // namespace nosp::spatial
