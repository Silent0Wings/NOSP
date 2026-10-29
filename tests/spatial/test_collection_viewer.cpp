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

#include "nosp/camera/ViewpointMetricProfiler.hpp"
#include "nosp/render/MeshAsset.hpp"
#include "nosp/spatial/BatchDataCollector.hpp"
#include "nosp/spatial/CollectionViewer.hpp"
#include "nosp/spatial/DatasetProvenance.hpp"
#include "nosp/spatial/DatasetSchema.hpp"
#include "nosp/spatial/HierarchicalDatasetExporter.hpp"
#include "nosp/spatial/HierarchicalLabeler.hpp"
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

// viewer-shells known answer: 3 constructed poses at radii 0.8 / 0.2 / 0.4, scale
// list {2, 0.5, 1} of the auto-fit radius (recovered as 0.2 / 0.5 = 0.4) ->
// shells 0, 1, 2; absolute scales {0.2, 0.4, 0.8} -> 2, 0, 1; no scales -> all 0.
void TestShellAssignment() {
    const float radii[3] = { 0.8f, 0.2f, 0.4f };
    const float scales[3] = { 2.0f, 0.5f, 1.0f };
    std::vector<std::uint16_t> out;
    AssignShells(radii, scales, false, out);
    CHECK(out.size() == 3 && out[0] == 0 && out[1] == 1 && out[2] == 2);
    const float absScales[3] = { 0.2f, 0.4f, 0.8f };
    AssignShells(radii, absScales, true, out);
    CHECK(out.size() == 3 && out[0] == 2 && out[1] == 0 && out[2] == 1);
    AssignShells(radii, std::span<const float>{}, false, out);
    CHECK(out.size() == 3 && out[0] == 0 && out[1] == 0 && out[2] == 0);
}

int main() {
    TestShellAssignment();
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
    CHECK(m.ShellCount() == 1 && m.ShellPoseCount(0) == 10 && m.Shell(3) == 0); // fixed-radius dataset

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

    // G split-gallery-viewer: the scrubber's candidate list holds each tile's best
    // (same plane bit for bit, same stored cost) and covers the whole family.
    int scrubBad = 0;
    for (std::size_t i = 0; i < m.Count(); ++i) {
        const auto bests = m.FamilyBests(i);
        CHECK(m.FamilySlots() == bests.size());
        for (std::size_t s = 0; s < bests.size(); ++s) {
            const auto cand = m.CandidatesOf(i, s);
            if (cand.planes.size() != cand.costs.size() || cand.name != bests[s].name) ++scrubBad;
            if (!bests[s].valid) continue;
            if (bests[s].index >= cand.planes.size() || !SamePlane(cand.planes[bests[s].index], bests[s].plane) ||
                cand.costs[bests[s].index] != bests[s].cost) {
                ++scrubBad;
            }
        }
    }
    CHECK(scrubBad == 0);
    // view-depth-camera-to-object-slide viewers: every view_depth station's label is
    // the scorer's own verdict -- finite cost <=> scoreable, and on the camera side
    // of the nearest triangle the label is "camera side empty".
    int reasonBad = 0, camSide = 0, farSide = 0, guard = 0;
    for (std::size_t i = 0; i < m.Count(); ++i) {
        const auto vd = m.CandidatesOf(i, 1);
        CHECK(vd.name == "view_depth" && vd.reasons.size() == vd.costs.size());
        for (std::size_t k = 0; k < vd.costs.size(); ++k) {
            const bool scoreable = vd.reasons[k] == SplitReject::None;
            if (scoreable != std::isfinite(vd.costs[k])) ++reasonBad;
            if (vd.reasons[k] == SplitReject::LeftEmpty) ++camSide;
            if (vd.reasons[k] == SplitReject::RightEmpty) ++farSide;
            if (vd.reasons[k] == SplitReject::LeftTooSmall || vd.reasons[k] == SplitReject::RightTooSmall) ++guard;
        }
        // Stations are ordered by distance: the camera-side zone is a prefix.
        bool seenOther = false;
        for (std::size_t k = 0; k < vd.reasons.size(); ++k) {
            if (vd.reasons[k] != SplitReject::LeftEmpty) seenOther = true;
            else if (seenOther) ++reasonBad;
        }
    }
    CHECK(reasonBad == 0);
    CHECK(camSide > 0);
    CHECK(std::string(CandidateReasonLabel(SplitReject::LeftEmpty, true)) == "camera side empty");
    std::printf("S: view_depth slide labels == scorer verdicts on 10 x 64 stations (%d bad): camera side empty %d "
                "(always a prefix), far side empty %d, under the guard %d\n", reasonBad, camSide, farSide, guard);
    CHECK(m.CandidatesOf(0, m.FamilySlots()).planes.empty());
    // Ranking: ascending cost, ties keep slot order, unavailable last.
    std::vector<ViewerFamilyBest> fake(5);
    const float costs[5] = { 3.0f, 1.0f, 1.0f, 0.5f, 2.0f };
    for (std::size_t s = 0; s < 5; ++s) { fake[s].cost = costs[s]; fake[s].valid = s != 3; }
    const auto order = RankFamilyBests(fake);
    CHECK((order == std::vector<std::size_t>{ 1, 2, 4, 0, 3 }));
    std::printf("G: scrubber lists hold every tile's best (%d bad); ranking (3,1,1,unavail,2) -> 1,2,4,0,3\n", scrubBad);

    // SAH-root tile: the baseline tree's root subtrees partition the mesh exactly,
    // and the tree is the one the stored SAH costs come from (ScoreDefaultSah on
    // the collector's rays equals the record's sahCost bit for bit).
    {
        const auto& sr = m.SahRootSplit();
        CHECK(sr.valid);
        CHECK(sr.inLeft.size() == tris.size() && sr.leftCount + sr.rightCount == tris.size());
        CHECK(sr.leftCount > 0 && sr.rightCount > 0);
        int sahBad = 0;
        BuildArena arena;
        for (std::size_t i = 0; i < 3; ++i) {
            std::vector<Ray> rays;
            camera::ViewpointMetricProfiler::GenerateRayGrid(m.Pose(i).camera, m.Data().provenance.rayGrid,
                                                             m.Data().provenance.aspectRatio, rays, 0);
            std::vector<RayHit> hits(rays.size());
            const float sah = OptimalSliceEvaluator::ScoreDefaultSah(tris, rays, hits, arena, m.Data().evalCfg);
            if (std::memcmp(&sah, &m.Record(i).sahCost, 4) != 0) ++sahBad;
        }
        CHECK(sahBad == 0);
        std::printf("R: SAH-root tile: axis %u, left %u / right %u triangles (partition exact); ScoreDefaultSah == "
                    "stored sahCost on 3/3 poses (%d bad)\n", unsigned(sr.axis), sr.leftCount, sr.rightCount, sahBad);
    }

    // Hierarchical depth-3 tile: real labels (axis + pca, v2) for this dataset's own
    // poses; regions partition the mesh, the root's subtrees hold exactly the
    // triangle counts ResolveFamilyTree reports, the cost is reproducible, and a
    // .hier for other views is refused.
    {
        HierarchicalLabelerConfig lc{};
        lc.minDepth = lc.maxDepth = 3;
        lc.evaluator.rayGridResolution = m.Data().provenance.rayGrid;
        lc.evaluator.aspectRatio = m.Data().provenance.aspectRatio;
        lc.families = { "pca" };
        std::vector<HierarchicalExportView> hv;
        for (std::size_t i = 0; i < m.Count(); ++i) {
            std::vector<Ray> rays;
            camera::ViewpointMetricProfiler::GenerateRayGrid(m.Pose(i).camera, m.Data().provenance.rayGrid,
                                                             m.Data().provenance.aspectRatio, rays, 0);
            hv.push_back({ m.Record(i).pose,
                           HierarchicalLabeler::LabelViewpointWithCachedRays(tris, m.Pose(i).camera,
                                                                             m.Data().provenance.sceneBounds, rays, lc) });
        }
        const fs::path hp = fs::temp_directory_path() / "nosp_collection_viewer.hier";
        CHECK(HierarchicalDatasetFile::Write(hp, hv, 1.0f, 1.2f, &err, kHierDatasetVersionV2));
        CHECK(m.LoadHier(hp, err));
        int partitionBad = 0, rootBad = 0, detBad = 0, valid = 0;
        std::uint32_t regionsMin = 99, regionsMax = 0;
        for (std::size_t i = 0; i < m.Count(); ++i) {
            const auto tt = m.TreeAt(i);
            if (!tt.valid) continue;
            ++valid;
            regionsMin = std::min(regionsMin, tt.regions);
            regionsMax = std::max(regionsMax, tt.regions);
            if (tt.region.size() != tris.size()) ++partitionBad;
            std::uint32_t leftSub = 0, rightSub = 0;
            for (std::uint8_t r : tt.region) {
                if (r >= 1 && r <= 7) ++leftSub;
                else if (r >= 8 && r <= 14) ++rightSub;
                else if (r != 0) ++partitionBad;
            }
            // Root forced and split: the two subtrees are the label's two root children.
            if (tt.familyId[0] >= 0 && leftSub + rightSub == tris.size()) {
                const bool same = (leftSub == tt.triCount[1] && rightSub == tt.triCount[2]) ||
                                  (leftSub == tt.triCount[2] && rightSub == tt.triCount[1]);
                if (!same) ++rootBad;
            }
            const auto again = m.TreeAt(i);
            if (again.region != tt.region || std::memcmp(&again.cost, &tt.cost, 4) != 0) ++detBad;
        }
        CHECK(valid == int(m.Count()));
        CHECK(partitionBad == 0);
        CHECK(rootBad == 0);
        CHECK(detBad == 0);
        CHECK(regionsMax >= 2);
        // A .hier of other views is refused.
        hv.pop_back();
        const fs::path hp2 = fs::temp_directory_path() / "nosp_collection_viewer_short.hier";
        CHECK(HierarchicalDatasetFile::Write(hp2, hv, 1.0f, 1.2f, &err, kHierDatasetVersionV2));
        CollectionViewerModel mh;
        std::string eh;
        CHECK(mh.Load(ds, tris, eh) == DatasetVerifyStatus::Ok);
        CHECK(!mh.LoadHier(hp2, eh) && eh.find("views") != std::string::npos);
        std::printf("T: depth-3 tree tile on %d/%zu poses: regions %u..%u, partition exact (%d bad), root subtrees == "
                    "ResolveFamilyTree counts (%d bad), deterministic (%d bad); wrong-views .hier refused\n",
                    valid, m.Count(), regionsMin, regionsMax, partitionBad, rootBad, detBad);
        std::error_code ec;
        fs::remove(hp, ec);
        fs::remove(hp2, ec);
    }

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
