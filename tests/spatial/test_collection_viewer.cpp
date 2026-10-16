// test_collection_viewer.cpp -- collection-flow-viewer `viewer-model`
// (CollectionViewerModel) on a real 10-view bunny collection with the
// view_depth (camera_to_far, 64) and pca families.
//
//  U  the outlined heatmap cell (LabelerAxisIndex) is the labeler's choice: its
//     cost is the record's bestCost bit for bit, its evaluator-grid t is bestT,
//     and it is within the labeler's 1e-4 tie window of the strict minimum.
//     Finding printed: AxisFamily's t (i * (1 / steps), the plane the cost is
//     scored at) and the grid's t (i / steps, the bestT label) differ by one
//     ulp on some indices (todo axis-grid-t-label-ulp).
//  U  every family's best plane, rebuilt from the family's own Generate at the
//     regenerated camera, equals PlaneFromParams(the sidecar's bestParams)
//     bit for bit, and its cost is the stored best; left + right = triangles.
//  U  the slide curve is the sidecar's 64 view_depth costs, distances increasing.
//  I  parity: every record MATCHes a fresh evaluation (CheckParity, cached).
//  N  a tampered cost (file rewritten with a valid CRC) -> MISMATCH at exactly
//     that record naming costVector[k]; a wrong mesh is refused on Load.
//  D  two loads give identical family bests.

#include "nosp/render/MeshAsset.hpp"
#include "nosp/spatial/BatchDataCollector.hpp"
#include "nosp/spatial/CollectionViewer.hpp"
#include "nosp/spatial/DatasetProvenance.hpp"
#include "nosp/spatial/DatasetSchema.hpp"
#include "nosp/spatial/OptimalSliceEvaluator.hpp"

#include <cmath>
#include <cstdio>
#include <cstring>
#include <filesystem>
#include <string>
#include <vector>

using namespace nosp;
using namespace nosp::spatial;
namespace fs = std::filesystem;

namespace {

int g_failures = 0;
int g_checks = 0;

#define CHECK(cond)                                                                     \
    do {                                                                                \
        ++g_checks;                                                                     \
        if (!(cond)) {                                                                  \
            ++g_failures;                                                               \
            std::fprintf(stderr, "FAIL %s:%d: %s\n", __FILE__, __LINE__, #cond);        \
        }                                                                               \
    } while (0)

bool SamePlane(const SplitPlane& a, const SplitPlane& b) {
    return std::memcmp(&a.normal, &b.normal, sizeof(Vector3)) == 0 && std::memcmp(&a.d, &b.d, 4) == 0;
}

void Remove(const fs::path& ds) {
    std::error_code ec;
    for (const char* suf : { "", ".ckpt", ".provenance.json", ".nospfam" }) fs::remove(ds.string() + suf, ec);
}

} // namespace

int main() {
    const render::MeshLoadResult mesh = render::LoadBunnyMesh();
    CHECK(mesh.ok);
    if (!mesh.ok) return 1;
    const std::vector<Triangle>& tris = mesh.mesh.triangles;
    const fs::path ds = fs::temp_directory_path() / "nosp_collection_viewer.nospds";
    Remove(ds);
    DatasetGenConfig cfg;
    cfg.outputPath = ds;
    cfg.viewCount = 10;
    cfg.rayGrid = 16;
    cfg.meshPath = mesh.path;
    CHECK(ComputeFileSha256Hex(mesh.path, cfg.meshSha256, nullptr));
    cfg.extraFamilies = { "view_depth", "pca" };
    cfg.extraViewDepthRange = "camera_to_far";
    CHECK(BatchDataCollector::Collect(cfg, tris).ok);

    CollectionViewerModel m;
    std::string err;
    CHECK(m.Load(ds, tris, err) == DatasetVerifyStatus::Ok);
    CHECK(m.Count() == 10 && m.HasSidecar());
    if (m.Count() != 10) return 1;

    int argminBad = 0, tieDiffers = 0, planeBad = 0, costBad = 0, countBad = 0, curveBad = 0;
    std::vector<FamilyDescriptorRecord> desc;
    std::vector<ViewFamilyRecord> fv;
    CHECK(FamilyDatasetFile::Read(fs::path(ds.string() + ".nospfam"), desc, fv, err));
    const PcaFrame pca = ComputePcaFrame(tris);
    const AxisFamily axisFam(m.Data().provenance.gridSteps);
    const auto grid = OptimalSliceEvaluator::GenerateCandidateGrid(m.Data().provenance.gridSteps);
    // Finding (axis-grid-t-label-ulp): AxisFamily scores t = i * (1 / steps), the
    // record's bestT is the grid's i / steps; count the indices where they differ.
    int ulpIdx = 0;
    {
        std::vector<FamilyCandidate> ac0(axisFam.CandidateCount());
        axisFam.Generate(FamilyContext{ m.Pose(0).camera, m.Data().provenance.sceneBounds, tris, nullptr, 0.05f }, ac0);
        for (std::size_t k = 0; k < grid.size() && k < ac0.size(); ++k) {
            if (std::memcmp(&grid[k].offset, &ac0[k].params[1], 4) != 0) ++ulpIdx;
        }
    }
    for (std::size_t i = 0; i < m.Count(); ++i) {
        const DatasetRecord& r = m.Record(i);
        const int am = m.LabelerAxisIndex(i);
        std::vector<FamilyCandidate> ac(axisFam.CandidateCount());
        const FamilyContext ctx{ m.Pose(i).camera, m.Data().provenance.sceneBounds, tris, &pca,
                                 m.Data().provenance.minTriangleRatio };
        axisFam.Generate(ctx, ac);
        float strictMin = INFINITY;
        int strictIdx = -1;
        for (int k = 0; k < int(kCandidateCount); ++k) {
            if (std::isfinite(r.costVector[k]) && r.costVector[k] < strictMin) { strictMin = r.costVector[k]; strictIdx = k; }
        }
        if (am < 0 || std::memcmp(&r.costVector[am], &r.bestCost, 4) != 0 ||
            std::fabs(r.costVector[am] - strictMin) > 1e-4f ||
            std::memcmp(&grid[std::size_t(am)].offset, &r.bestT, 4) != 0) {
            ++argminBad;
        }
        if (am != strictIdx) ++tieDiffers;
        const auto bests = m.FamilyBests(i);
        CHECK(bests.size() == 3);
        for (std::size_t f = 0; f < bests.size(); ++f) {
            const ViewerFamilyBest& b = bests[f];
            if (!b.valid) continue;
            if (b.leftCount + b.rightCount != tris.size()) ++countBad;
            if (f == 0) {
                if (b.cost != r.bestCost) ++costBad;
                continue;
            }
            const FamilyViewSummary& s = fv[i].entries[f - 1].summary;
            if (b.cost != s.bestCost || b.index != s.bestIndex) ++costBad;
            const auto fam = MakeSplitFamilyAsCollected(b.familyId, m.Data().provenance.splitFamilies);
            SplitPlane p{};
            if (!fam || !fam->PlaneFromParams(ctx, std::span<const float, 4>(s.bestParams, 4), p) || !SamePlane(p, b.plane)) {
                ++planeBad;
            }
        }
        std::vector<float> d;
        const auto curve = m.SlideCurve(i, &d);
        if (curve.size() != 64 || d.size() != 64) ++curveBad;
        for (std::size_t k = 1; k < d.size(); ++k) if (!(d[k] > d[k - 1])) ++curveBad;
        if (curve != fv[i].entries[0].costs) ++curveBad;
    }
    CHECK(argminBad == 0);
    CHECK(planeBad == 0);
    CHECK(costBad == 0);
    CHECK(countBad == 0);
    CHECK(curveBad == 0);
    std::printf("finding: AxisFamily t != evaluator grid t (one ulp) on %d of %zu axis indices\n", ulpIdx, grid.size());
    std::printf("U: 10 poses: outlined cell == record bestAxis/bestT/bestCost (%d bad; strict first minimum differs on %d poses, within the 1e-4 tie); family planes == PlaneFromParams(best "
                "params) (%d bad); costs == stored (%d bad); slide curve 64 stations (%d bad)\n",
                argminBad, tieDiffers, planeBad, costBad, curveBad);

    int matches = 0;
    for (std::size_t i = 0; i < m.Count(); ++i) {
        CHECK(m.CheckParity(i, err));
        matches += m.Parity(i) == ViewerParity::Match;
    }
    CHECK(matches == 10);
    std::printf("I: parity %d/10 MATCH\n", matches);

    // D
    CollectionViewerModel m2;
    CHECK(m2.Load(ds, tris, err) == DatasetVerifyStatus::Ok);
    bool same = true;
    for (std::size_t i = 0; i < m.Count(); ++i) {
        const auto a = m.FamilyBests(i), b = m2.FamilyBests(i);
        for (std::size_t f = 0; f < a.size(); ++f) same = same && a[f].index == b[f].index && SamePlane(a[f].plane, b[f].plane);
    }
    CHECK(same);

    // N: tamper one cost, valid CRC.
    DatasetHeader hdr{};
    std::vector<DatasetRecord> recs;
    CHECK(DatasetFile::Read(ds, hdr, recs, &err));
    recs[4].costVector[23] += 1.0f;
    CHECK(DatasetFile::Write(ds, recs, hdr.ct, hdr.ci));
    CollectionViewerModel m3;
    CHECK(m3.Load(ds, tris, err) == DatasetVerifyStatus::Ok);
    int mism = 0;
    for (std::size_t i = 0; i < m3.Count(); ++i) {
        CHECK(m3.CheckParity(i, err));
        if (m3.Parity(i) == ViewerParity::Mismatch) {
            ++mism;
            CHECK(i == 4 && m3.ParityDiff(i) == "costVector[23]");
        }
    }
    CHECK(mism == 1);
    const std::vector<Triangle> fewer(tris.begin(), tris.end() - 1);
    CollectionViewerModel m4;
    std::string e4;
    CHECK(m4.Load(ds, fewer, e4) == DatasetVerifyStatus::IoError && e4.find("triangles") != std::string::npos);
    std::printf("N: tampered cost -> %d MISMATCH (record 4, costVector[23]); wrong mesh refused; D: identical bests\n",
                mism);
    Remove(ds);
    std::printf("collection_viewer: %d checks, %d failures\n", g_checks, g_failures);
    return g_failures == 0 ? 0 : 1;
}
