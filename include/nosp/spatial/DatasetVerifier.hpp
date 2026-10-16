#pragma once

// Dataset verifier (collection-flow-viewer `replay-and-verify-all`): proves a
// .nospds equals a fresh evaluation. Poses are regenerated from the dataset's
// provenance (RegenerateCollectorPoses), every record is re-evaluated through the
// collector's own per-pose path (EvaluatePoseForDataset) and compared byte for
// byte, naming the first differing field of each mismatching record.

#include "nosp/camera/OrbitRig.hpp"
#include "nosp/spatial/BatchDataCollector.hpp" // PoseEvalScratch
#include "nosp/spatial/DatasetProvenance.hpp"
#include "nosp/spatial/DatasetSchema.hpp"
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

/// A dataset loaded for replay: records, provenance, the regenerated collector
/// poses and the evaluator config the collector used (collection-flow-viewer
/// `viewer-model` shares it with the verifier).
struct LoadedDataset {
    DatasetHeader header{};
    std::vector<DatasetRecord> records;
    DatasetProvenance provenance;
    std::vector<camera::OrbitPose> poses;
    EvaluatorConfig evalCfg{};
};

/// Read `dataset` + its provenance, check the triangle count against `tris`,
/// refuse evaluator settings the collector path cannot reproduce, and
/// regenerate the poses. Ok, IoError or Unsupported (with `err`).
[[nodiscard]] DatasetVerifyStatus LoadDatasetForReplay(const std::filesystem::path& dataset,
                                                       std::span<const Triangle> tris, LoadedDataset& out,
                                                       std::string& err);

/// First differing field of two records ("pose", "bestCost", "costVector[17]",
/// ..., "reserved bytes"), or "" when they are byte-identical.
[[nodiscard]] std::string FirstDatasetRecordDifference(const DatasetRecord& a, const DatasetRecord& b);

/// Re-evaluate record `i` of `ds` through the collector's per-pose path and
/// compare it byte for byte. Returns false only on an evaluation error (`err`);
/// `diff` receives FirstDatasetRecordDifference ("" = MATCH).
[[nodiscard]] bool VerifyDatasetRecord(const LoadedDataset& ds, std::span<const Triangle> tris, std::uint32_t i,
                                       PoseEvalScratch& scratch, std::string& diff, std::string& err);

/// axis-grid-t-label-ulp impact (owner decision 2026-10-16: document and measure).
/// A record's axis costs are scored at AxisFamily's planes (t = i * (1 / steps)),
/// its bestT label is the evaluator grid's t (i / steps). For every record this
/// rebuilds both planes for the labelled candidate -- the label plane
/// SplitPlane::AxisAligned(bestAxis, bounds, bestT) and the scored AxisFamily
/// plane -- and counts where they differ and where any triangle changes side.
struct LabelPlaneReport {
    std::uint32_t records = 0;
    std::uint32_t labelNotOnGrid = 0;      ///< bestT matches no grid t of bestAxis (should be 0)
    std::uint32_t planesDiffer = 0;        ///< label plane != scored plane, bit for bit
    std::uint32_t classificationDiffers = 0; ///< records where >= 1 triangle changes side
    std::uint64_t trianglesChangingSide = 0; ///< summed over those records
    std::vector<std::uint32_t> classificationDiffRecords; ///< first 50
};
[[nodiscard]] DatasetVerifyStatus CheckLabelPlaneParity(const std::filesystem::path& dataset,
                                                        std::span<const Triangle> tris, LabelPlaneReport& report,
                                                        std::string& err);

/// Verify `maxRecords` records (0 = all) of `dataset` on `tris` (the mesh the
/// provenance names; the caller checks its hash). Deterministic.
[[nodiscard]] DatasetVerifyStatus VerifyDatasetAgainstFreshEvaluation(const std::filesystem::path& dataset,
                                                                     std::span<const Triangle> tris,
                                                                     DatasetVerifyReport& report, std::string& err,
                                                                     std::uint32_t maxRecords = 0);

} // namespace nosp::spatial
