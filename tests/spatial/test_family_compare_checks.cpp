// test_family_compare_checks.cpp -- family-comparison-report: guard assertion
// and per-level hierarchical wins (FamilyCompareChecks.hpp).
//
//  I  guard on a real 8-view bunny collection (families camera_frame, pca): every
//     family's winner passes the guard (0 violations; 3 families x 8 views).
//  G  injected sliver: one pca candidate whose plane violates the guard is given
//     a finite, cheapest cost in the sidecar and made the view's winner ->
//     exactly that (view, family, candidate) is reported.
//  N  wrong mesh and a missing dataset refuse with a message.
//  L  per-level wins on real mixed-family labels (3 bunny views, depth 2,
//     axis + camera_frame + pca): wins per depth sum to the internal nodes, the
//     winner's gap is 0 by construction, every gap is >= 0; a v1 (axis-only)
//     file counts axis only. D: identical Markdown on rerun.

#include "nosp/camera/OrbitRig.hpp"
#include "nosp/camera/ViewpointMetricProfiler.hpp"
#include "nosp/render/MeshAsset.hpp"
#include "nosp/spatial/BatchDataCollector.hpp"
#include "nosp/spatial/DatasetProvenance.hpp"
#include "nosp/spatial/FamilyCompareChecks.hpp"
#include "nosp/spatial/FamilyDatasetSchema.hpp"
#include "nosp/spatial/HierarchicalDatasetExporter.hpp"
#include "nosp/spatial/HierarchicalLabeler.hpp"
#include "nosp/spatial/MeshSplitter.hpp"
#include "nosp/spatial/OptimalSliceEvaluator.hpp"
#include "nosp/spatial/PredictionEvaluator.hpp"
#include "nosp/spatial/SplitFamily.hpp"

#include <cmath>
#include <cstdio>
#include <filesystem>
#include <numeric>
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

void Remove(const fs::path& ds) {
    std::error_code ec;
    for (const char* suf : { "", ".ckpt", ".provenance.json", ".nospfam" }) fs::remove(ds.string() + suf, ec);
}

void TestGuard(const render::MeshLoadResult& mesh) {
    const std::vector<Triangle>& tris = mesh.mesh.triangles;
    const fs::path ds = fs::temp_directory_path() / "nosp_compare_guard.nospds";
    Remove(ds);
    DatasetGenConfig cfg;
    cfg.outputPath = ds;
    cfg.viewCount = 8;
    cfg.rayGrid = 16;
    cfg.meshPath = mesh.path;
    CHECK(ComputeFileSha256Hex(mesh.path, cfg.meshSha256, nullptr));
    cfg.extraFamilies = { "camera_frame", "pca" };
    CHECK(BatchDataCollector::Collect(cfg, tris).ok);

    FamilyGuardReport rep;
    std::string err;
    CHECK(CheckFamilyWinnersGuard(ds, tris, rep, err));
    CHECK(rep.views == 8);
    CHECK(rep.winnersChecked == 24);
    CHECK(rep.violations.empty());
    std::printf("I: 8-view bunny collection: %u winners (axis, camera_frame, pca) re-classified, %zu guard "
                "violations\n", rep.winnersChecked, rep.violations.size());

    // G: inject a sliver as view 3's pca winner.
    std::vector<FamilyDescriptorRecord> desc;
    std::vector<ViewFamilyRecord> views;
    CHECK(FamilyDatasetFile::Read(fs::path(ds.string() + ".nospfam"), desc, views, err));
    CHECK(desc.size() == 2 && desc[1].familyId == kFamilyIdPca);
    DatasetProvenance prov;
    CHECK(ReadProvenance(ProvenancePathFor(ds), prov, nullptr));
    std::vector<camera::OrbitPose> poses;
    CHECK(RegenerateCollectorPoses(prov, poses, err));
    const PcaFrame pca = ComputePcaFrame(tris);
    const PcaFamily fam;
    std::vector<FamilyCandidate> cand(fam.CandidateCount());
    fam.Generate(FamilyContext{ poses[3].camera, prov.sceneBounds, tris, &pca, prov.minTriangleRatio }, cand);
    std::uint32_t sliver = std::uint32_t(cand.size());
    std::vector<std::uint32_t> idx(tris.size());
    for (std::uint32_t k = 0; k < cand.size() && sliver == cand.size(); ++k) {
        std::iota(idx.begin(), idx.end(), 0u);
        std::uint32_t left = 0;
        MeshSplitter::ClassifyTriangles(cand[k].plane, tris, idx, left);
        const SplitReject r = MeshSplitter::ValidateSplit(left, std::uint32_t(tris.size()) - left, prov.minTriangleRatio);
        if (r == SplitReject::LeftTooSmall || r == SplitReject::RightTooSmall) sliver = k;
    }
    CHECK(sliver < cand.size());
    if (sliver >= cand.size()) return;
    auto& e = views[3].entries[1];
    CHECK(std::isinf(e.costs[sliver])); // the collector refused it
    e.costs[sliver] = 1.0f;
    e.summary.bestIndex = sliver;
    e.summary.bestCost = 1.0f;
    CHECK(FamilyDatasetFile::Write(fs::path(ds.string() + ".nospfam"), desc, views, err));
    FamilyGuardReport bad;
    CHECK(CheckFamilyWinnersGuard(ds, tris, bad, err));
    CHECK(bad.violations.size() == 1);
    if (bad.violations.size() == 1) {
        CHECK(bad.violations[0].view == 3);
        CHECK(bad.violations[0].family == "pca");
        CHECK(bad.violations[0].candidate == sliver);
    }
    const std::string md = FormatFamilyGuardMarkdown(bad);
    CHECK(md.find("1 violations") != std::string::npos);
    std::printf("G: injected sliver (pca candidate %u, under the %.0f %% guard) as view 3's winner -> reported "
                "(%zu violation)\n", sliver, double(prov.minTriangleRatio) * 100.0, bad.violations.size());

    // N
    const std::vector<Triangle> fewer(tris.begin(), tris.end() - 1);
    std::string e1, e2;
    CHECK(!CheckFamilyWinnersGuard(ds, fewer, bad, e1));
    CHECK(e1.find("triangles") != std::string::npos);
    CHECK(!CheckFamilyWinnersGuard(fs::temp_directory_path() / "nosp_no_such.nospds", tris, bad, e2));
    CHECK(!e2.empty());
    std::printf("N: wrong mesh and missing dataset refused\n");
    Remove(ds);
}

void TestLevelWins(const render::MeshLoadResult& mesh) {
    const std::vector<Triangle>& tris = mesh.mesh.triangles;
    const BoundingBox bounds = OptimalSliceEvaluator::ComputeSceneBounds(tris);
    camera::OrbitParams op;
    op.count = 3;
    const auto poses = camera::OrbitRig::Generate(bounds, op);
    HierarchicalLabelerConfig lc{};
    lc.minDepth = lc.maxDepth = 2;
    lc.evaluator.rayGridResolution = 8;
    lc.families = { "camera_frame", "pca" };
    HierarchicalLabelerConfig axisOnly = lc;
    axisOnly.families.clear();
    std::vector<HierarchicalExportView> mixed, axis;
    for (const auto& p : poses) {
        std::vector<Ray> rays;
        camera::ViewpointMetricProfiler::GenerateRayGrid(p.camera, 8, 1.0f, rays, 0);
        mixed.push_back({ {}, HierarchicalLabeler::LabelViewpointWithCachedRays(tris, p.camera, bounds, rays, lc) });
        axis.push_back({ {}, HierarchicalLabeler::LabelViewpointWithCachedRays(tris, p.camera, bounds, rays, axisOnly) });
    }
    const fs::path h2 = fs::temp_directory_path() / "nosp_compare_levels_v2.hier";
    const fs::path h1 = fs::temp_directory_path() / "nosp_compare_levels_v1.hier";
    std::string err;
    CHECK(HierarchicalDatasetFile::Write(h2, mixed, 1.0f, 1.2f, &err, kHierDatasetVersionV2));
    CHECK(HierarchicalDatasetFile::Write(h1, axis, 1.0f, 1.2f, &err, kHierDatasetVersion));

    FamilyLevelWins w;
    CHECK(ComputeHierLevelWins(h2, w, err));
    CHECK(w.views == 3 && w.version == kHierDatasetVersionV2);
    CHECK(!w.internalNodes.empty());
    std::uint32_t internal = 0, nonAxisWins = 0;
    int sumBad = 0, gapNeg = 0, winnerGapNonZero = 0;
    for (std::size_t d = 0; d < w.internalNodes.size(); ++d) {
        std::uint32_t s = 0;
        for (std::uint32_t f = 0; f < kLevelFamilies; ++f) {
            s += w.wins[d][f];
            if (f != 0) nonAxisWins += w.wins[d][f];
            if (w.gapSumPct[d][f] < 0.0) ++gapNeg;
        }
        if (s != w.internalNodes[d]) ++sumBad;
        internal += w.internalNodes[d];
    }
    // Independent: the winner's own best equals the node cost on every internal node.
    for (const auto& v : mixed) {
        for (const LabelNode& n : v.label.nodes) {
            if (!n.isLeaf && n.perFamilyBestCost[n.familyId] != n.cost) ++winnerGapNonZero;
        }
    }
    CHECK(sumBad == 0);
    CHECK(gapNeg == 0);
    CHECK(winnerGapNonZero == 0);
    CHECK(FormatFamilyLevelMarkdown(w, "x") == FormatFamilyLevelMarkdown(w, "x"));
    FamilyLevelWins w2;
    CHECK(ComputeHierLevelWins(h2, w2, err));
    CHECK(FormatFamilyLevelMarkdown(w, "x") == FormatFamilyLevelMarkdown(w2, "x"));

    FamilyLevelWins w1;
    CHECK(ComputeHierLevelWins(h1, w1, err));
    std::uint32_t v1Other = 0;
    for (std::size_t d = 0; d < w1.internalNodes.size(); ++d) {
        for (std::uint32_t f = 1; f < kLevelFamilies; ++f) v1Other += w1.wins[d][f];
        CHECK(w1.wins[d][0] == w1.internalNodes[d]);
    }
    CHECK(v1Other == 0);
    CHECK(FormatFamilyLevelMarkdown(w1, "x").find("Version 1 carries the axis family only") != std::string::npos);
    std::string e3;
    CHECK(!ComputeHierLevelWins(fs::temp_directory_path() / "nosp_no_such.hier", w1, e3));
    std::printf("L: 3 bunny views, depth 2, axis+camera_frame+pca: %u internal nodes over %zu depths, %u non-axis "
                "wins; per-depth wins sum to the internal nodes; winner gap 0 on every node; all gaps >= 0; v1 "
                "file counts axis only; D identical; missing file refused\n",
                internal, w.internalNodes.size(), nonAxisWins);
    std::error_code ec;
    fs::remove(h1, ec);
    fs::remove(h2, ec);
}

} // namespace

int main() {
    const render::MeshLoadResult mesh = render::LoadBunnyMesh();
    CHECK(mesh.ok);
    if (!mesh.ok) return 1;
    TestGuard(mesh);
    TestLevelWins(mesh);
    std::printf("family_compare_checks: %d checks, %d failures\n", g_checks, g_failures);
    return g_failures == 0 ? 0 : 1;
}
