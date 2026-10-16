#include "nosp/spatial/DatasetVerifier.hpp"

#include "nosp/spatial/BatchDataCollector.hpp"
#include "nosp/spatial/DatasetProvenance.hpp"
#include "nosp/spatial/DatasetSchema.hpp"
#include "nosp/spatial/OptimalSliceEvaluator.hpp"
#include "nosp/spatial/PredictionEvaluator.hpp" // RegenerateCollectorPoses

#include <cstring>

namespace nosp::spatial {
/// First differing field of two records, or "" when byte-identical.
std::string FirstDatasetRecordDifference(const DatasetRecord& a, const DatasetRecord& b) {
    auto same = [](const void* x, const void* y, std::size_t n) { return std::memcmp(x, y, n) == 0; };
    if (!same(&a.pose, &b.pose, sizeof(a.pose))) return "pose";
    if (a.bestAxis != b.bestAxis) return "bestAxis";
    if (!same(&a.bestT, &b.bestT, 4)) return "bestT";
    if (!same(&a.bestCost, &b.bestCost, 4)) return "bestCost";
    if (!same(&a.sahCost, &b.sahCost, 4)) return "sahCost";
    if (!same(&a.headroomPct, &b.headroomPct, 4)) return "headroomPct";
    if (a.nearTie != b.nearTie) return "nearTie";
    for (std::uint32_t k = 0; k < kCandidateCount; ++k) {
        if (!same(&a.costVector[k], &b.costVector[k], 4)) return "costVector[" + std::to_string(k) + "]";
    }
    if (!same(&a.viewDepthBestT, &b.viewDepthBestT, 4)) return "viewDepthBestT";
    if (!same(&a.viewDepthBestDistance, &b.viewDepthBestDistance, 4)) return "viewDepthBestDistance";
    if (!same(&a.viewDepthHeadroomPct, &b.viewDepthHeadroomPct, 4)) return "viewDepthHeadroomPct";
    if (!same(&a, &b, sizeof(DatasetRecord))) return "reserved bytes";
    return "";
}


DatasetVerifyStatus LoadDatasetForReplay(const std::filesystem::path& dataset, std::span<const Triangle> tris,
                                         LoadedDataset& out, std::string& err) {
    out = LoadedDataset{};
    if (!DatasetFile::Read(dataset, out.header, out.records, &err)) return DatasetVerifyStatus::IoError;
    if (!ReadProvenance(ProvenancePathFor(dataset), out.provenance, &err)) return DatasetVerifyStatus::IoError;
    const DatasetProvenance& prov = out.provenance;
    if (prov.triangleCount != tris.size()) {
        err = "mesh has " + std::to_string(tris.size()) + " triangles, the dataset was collected on " +
              std::to_string(prov.triangleCount);
        return DatasetVerifyStatus::IoError;
    }
    // The collector evaluates with stepCount / rayGrid / aspect from its config
    // and every other EvaluatorConfig field at its default; refuse anything else
    // rather than reproduce a different evaluation.
    const EvaluatorConfig defaults{};
    if (prov.viewDepthSteps != defaults.viewDepthSteps || prov.minTriangleRatio != defaults.minTriangleRatio ||
        prov.ct != defaults.ct || prov.ci != defaults.ci) {
        err = "provenance records non-default evaluator settings (viewDepthSteps / minTriangleRatio / ct / ci); "
              "the collector path cannot reproduce them";
        return DatasetVerifyStatus::Unsupported;
    }
    if (!RegenerateCollectorPoses(prov, out.poses, err)) return DatasetVerifyStatus::IoError;
    if (out.poses.size() != out.records.size()) {
        err = "regenerated " + std::to_string(out.poses.size()) + " poses for " + std::to_string(out.records.size()) +
              " records";
        return DatasetVerifyStatus::IoError;
    }
    out.evalCfg.stepCount = prov.gridSteps;
    out.evalCfg.rayGridResolution = prov.rayGrid;
    out.evalCfg.aspectRatio = prov.aspectRatio;
    return DatasetVerifyStatus::Ok;
}

bool VerifyDatasetRecord(const LoadedDataset& ds, std::span<const Triangle> tris, std::uint32_t i,
                         PoseEvalScratch& scratch, std::string& diff, std::string& err) {
    if (i >= ds.records.size()) {
        err = "record " + std::to_string(i) + " out of range";
        return false;
    }
    DatasetRecord fresh{};
    float sah = 0.0f;
    if (!EvaluatePoseForDataset(tris, ds.poses[i], i, ds.provenance.sceneBounds, ds.provenance.rayGrid,
                                ds.provenance.aspectRatio, ds.evalCfg, scratch, fresh, sah, err)) {
        return false;
    }
    diff = FirstDatasetRecordDifference(ds.records[i], fresh);
    return true;
}

DatasetVerifyStatus VerifyDatasetAgainstFreshEvaluation(const std::filesystem::path& dataset,
                                                       std::span<const Triangle> tris, DatasetVerifyReport& report,
                                                       std::string& err, std::uint32_t maxRecords) {
    report = DatasetVerifyReport{};
    LoadedDataset ds;
    if (const DatasetVerifyStatus st = LoadDatasetForReplay(dataset, tris, ds, err); st != DatasetVerifyStatus::Ok) {
        return st;
    }
    PoseEvalScratch scratch;
    scratch.arena.Reserve(static_cast<std::uint32_t>(tris.size()));
    const std::uint32_t n = maxRecords == 0 ? std::uint32_t(ds.records.size())
                                            : std::min<std::uint32_t>(maxRecords, std::uint32_t(ds.records.size()));
    for (std::uint32_t i = 0; i < n; ++i) {
        std::string diff;
        if (!VerifyDatasetRecord(ds, tris, i, scratch, diff, err)) return DatasetVerifyStatus::IoError;
        ++report.records;
        if (diff.empty()) ++report.matches;
        else report.mismatches.push_back(DatasetRecordMismatch{ i, diff });
    }
    return DatasetVerifyStatus::Ok;
}

} // namespace nosp::spatial
