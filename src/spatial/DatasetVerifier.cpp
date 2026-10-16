#include "nosp/spatial/DatasetVerifier.hpp"

#include "nosp/spatial/BatchDataCollector.hpp"
#include "nosp/spatial/DatasetProvenance.hpp"
#include "nosp/spatial/DatasetSchema.hpp"
#include "nosp/spatial/OptimalSliceEvaluator.hpp"
#include "nosp/spatial/PredictionEvaluator.hpp" // RegenerateCollectorPoses
#include "nosp/spatial/SplitFamily.hpp"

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

DatasetVerifyStatus CheckLabelPlaneParity(const std::filesystem::path& dataset, std::span<const Triangle> tris,
                                          LabelPlaneReport& report, std::string& err) {
    report = LabelPlaneReport{};
    LoadedDataset ds;
    if (const DatasetVerifyStatus st = LoadDatasetForReplay(dataset, tris, ds, err); st != DatasetVerifyStatus::Ok) {
        return st;
    }
    const std::vector<CandidateSplit> grid = OptimalSliceEvaluator::GenerateCandidateGrid(ds.provenance.gridSteps);
    const AxisFamily axis(ds.provenance.gridSteps);
    if (axis.CandidateCount() != grid.size() || ds.poses.empty()) {
        err = "axis family and evaluator grid disagree in size";
        return DatasetVerifyStatus::Unsupported;
    }
    // AxisFamily's planes depend only on the scene bounds, not on the pose.
    std::vector<FamilyCandidate> scored(axis.CandidateCount());
    axis.Generate(FamilyContext{ ds.poses[0].camera, ds.provenance.sceneBounds, tris, nullptr,
                                 ds.provenance.minTriangleRatio },
                  scored);
    const std::uint32_t per = static_cast<std::uint32_t>(grid.size() / 3);
    for (const DatasetRecord& r : ds.records) {
        ++report.records;
        int k = -1;
        for (std::uint32_t j = 0; j < per && r.bestAxis <= 2; ++j) {
            const std::uint32_t idx = r.bestAxis * per + j;
            if (std::memcmp(&grid[idx].offset, &r.bestT, sizeof(float)) == 0) { k = int(idx); break; }
        }
        if (k < 0) { ++report.labelNotOnGrid; continue; }
        const SplitPlane label = SplitPlane::AxisAligned(int(r.bestAxis), ds.provenance.sceneBounds, r.bestT);
        const SplitPlane& s = scored[std::size_t(k)].plane;
        if (std::memcmp(&label.normal, &s.normal, sizeof(Vector3)) == 0 && std::memcmp(&label.d, &s.d, 4) == 0) continue;
        ++report.planesDiffer;
        std::uint32_t changed = 0;
        for (const Triangle& t : tris) {
            const Vector3 cen{ (t.v0.x + t.v1.x + t.v2.x) / 3.0f, (t.v0.y + t.v1.y + t.v2.y) / 3.0f,
                               (t.v0.z + t.v1.z + t.v2.z) / 3.0f };
            if ((label.SignedDistance(cen) >= 0.0f) != (s.SignedDistance(cen) >= 0.0f)) ++changed;
        }
        if (changed > 0) {
            ++report.classificationDiffers;
            report.trianglesChangingSide += changed;
            if (report.classificationDiffRecords.size() < 50) report.classificationDiffRecords.push_back(report.records - 1);
        }
    }
    return DatasetVerifyStatus::Ok;
}

} // namespace nosp::spatial
