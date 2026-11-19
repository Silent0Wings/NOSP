// test_prediction_evaluator.cpp -- nosp_pred_eval's library, ROOT mode
// (measured-prediction-evaluator; plan_playground_fake_data_purge.md Stage 3).
//
//  P1  family 0 with each view's own (bestAxis, bestT) -> predCost == bestCost
//      exactly, eta 1, on scatter AND great-circle datasets; family 2 with the
//      sidecar's best params -> predCost == the sidecar's best cost (the oracle
//      comes from the label file, never recomputed); family 4 (pca) likewise
//      (idea 05's labels).
//  P3  wrong geometry -> SAH parity refused, naming the view.
//  P4  no clipping: a deliberately bad plane (axis 0 at t = 0.05) measures
//      pred > SAH, eta < 0, counted in regressionCount.
//  P6  tree -> ModeUnavailable pointing at EvaluateTreePredictions; side_budget
//      -> ModeUnavailable pointing at EvaluateSideBudgetPredictions (S1-S5: side_budget mode).
//  P9  two runs -> byte-identical views CSV.
//  +   CSV v1: the five comment lines are required.
//  (P2 SAH-root reproduction, P5 fingerprints and P8 no-alloc: P5 is a CLI
//   rule checked with the real binary; P2 and P8 are recorded as open.)

#include "nosp/camera/ViewpointMetricProfiler.hpp"
#include "nosp/render/MeshAsset.hpp"
#include "nosp/spatial/BatchDataCollector.hpp"
#include "nosp/spatial/DatasetProvenance.hpp"
#include "nosp/spatial/DatasetSchema.hpp"
#include "nosp/spatial/FamilyDatasetSchema.hpp"
#include "nosp/spatial/HierarchicalDatasetExporter.hpp"
#include "nosp/spatial/HierarchicalLabeler.hpp"
#include "nosp/spatial/PredictionEvaluator.hpp"
#include "nosp/spatial/SplitConstrainedBuilder.hpp"
#include "nosp/spatial/SplitFamily.hpp"

#include <algorithm>
#include <cmath>
#include <cstdio>
#include <filesystem>
#include <fstream>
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

fs::path Tmp(const std::string& name) { return fs::temp_directory_path() / name; }

void RemoveSet(const fs::path& p) {
    std::error_code ec;
    for (const char* suf : { "", ".ckpt", ".provenance.json", ".nospfam" }) fs::remove(p.string() + suf, ec);
}

PredictionsCsv Csv(PredictionMode mode = PredictionMode::Root) {
    PredictionsCsv c;
    c.mode = mode;
    c.trainDatasetSha256 = c.evalDatasetSha256 = c.modelSha256 = "test";
    return c;
}

/// Tree mode (multi-level-mixed-family-labels): label the dataset's own poses
/// with the mixed-family labeler, write a v2 .hier, then
///  T1 the label trees as predictions -> predCost == optCost on every view;
///  T2 an all-refused prediction -> predCost == the rebuilt SAH cost exactly;
///  T3 a root-only prediction (the label root) vs root mode on the same plane;
///  T4 node >= 7 / duplicate rows / a .hier with the wrong view count refused.
void TestTreeMode(const render::MeshLoadResult& mesh) {
    const fs::path ds = Tmp("nosp_predeval_tree.nospds");
    const fs::path hierPath = Tmp("nosp_predeval_tree.hier");
    RemoveSet(ds);
    std::error_code ec;
    fs::remove(hierPath, ec);
    DatasetGenConfig cfg;
    cfg.outputPath = ds;
    cfg.viewCount = 6;
    cfg.rayGrid = 16;
    cfg.meshPath = mesh.path;
    CHECK(ComputeFileSha256Hex(mesh.path, cfg.meshSha256, nullptr));
    CHECK(BatchDataCollector::Collect(cfg, mesh.mesh.triangles).ok);
    DatasetProvenance prov;
    std::string err;
    CHECK(ReadProvenance(ProvenancePathFor(ds), prov, &err));
    std::vector<camera::OrbitPose> poses;
    CHECK(RegenerateCollectorPoses(prov, poses, err));

    HierarchicalLabelerConfig lcfg{};
    lcfg.evaluator.rayGridResolution = 16;
    lcfg.maxDepth = 2;
    lcfg.families = { "axis", "view_depth", "camera_frame", "pca" };
    std::vector<HierarchicalExportView> views;
    for (const auto& pose : poses) {
        std::vector<Ray> rays;
        camera::ViewpointMetricProfiler::GenerateRayGrid(pose.camera, 16, 1.0f, rays, 0);
        HierarchicalExportView v;
        v.label = HierarchicalLabeler::LabelViewpointWithCachedRays(
            mesh.mesh.triangles, pose.camera, prov.sceneBounds, rays, lcfg);
        views.push_back(std::move(v));
    }
    CHECK(HierarchicalDatasetFile::Write(hierPath, views, 1.0f, 1.2f, &err, kHierDatasetVersionV2));

    // T1: the label trees themselves
    PredictionsCsv oracle = Csv(PredictionMode::Tree);
    int nonAxisNodes = 0;
    for (std::uint32_t v = 0; v < views.size(); ++v) {
        std::array<FamilyTreeNode, kFamilyTreeInternalNodes> nodes{};
        CHECK(LabelTreeToFamilyTree(views[v].label, nodes));
        for (std::uint32_t n = 0; n < nodes.size(); ++n) {
            if (!nodes[n].present) continue;
            if (nodes[n].familyId != kFamilyIdAxis) ++nonAxisNodes;
            oracle.treeRows.push_back(TreePrediction{ v, n, nodes[n].familyId, nodes[n].params });
        }
    }
    std::vector<ViewScore> per;
    PredEvalReport rep;
    CHECK(EvaluateTreePredictions(ds, hierPath, mesh.mesh.triangles, oracle, {}, per, rep, err) ==
          PredEvalStatus::Ok);
    int notExact = 0;
    for (const auto& s : per) if (!(s.predCost == s.optCost) || s.degenerate) ++notExact;
    CHECK(!per.empty());
    CHECK(notExact == 0);
    std::printf("T1 tree: label trees (%d non-axis nodes) as predictions on %u views -> predCost == optCost on "
                "all; oracleCostRatio %.5f, SAH parity max rel err %.3e\n",
                nonAxisNodes, rep.views, rep.oracleCostRatio, rep.sahParityMaxRelErr);

    // T2: every node refused (axis index 5 is not a plane) -> plain SAH tree
    PredictionsCsv refused = Csv(PredictionMode::Tree);
    for (std::uint32_t v = 0; v < views.size(); ++v) {
        refused.treeRows.push_back(TreePrediction{ v, 0, kFamilyIdAxis, { 5.0f, 0.5f, 0, 0 } });
    }
    CHECK(EvaluateTreePredictions(ds, hierPath, mesh.mesh.triangles, refused, {}, per, rep, err) ==
          PredEvalStatus::Ok);
    int notSah = 0;
    for (const auto& s : per) if (!(s.predCost == s.sahCostRebuilt) || !s.degenerate) ++notSah;
    CHECK(notSah == 0);

    // T3: root-only (the label root) vs root mode on the same family params
    PredictionsCsv rootOnlyTree = Csv(PredictionMode::Tree);
    PredictionsCsv rootMode = Csv(PredictionMode::Root);
    for (std::uint32_t v = 0; v < views.size(); ++v) {
        std::array<FamilyTreeNode, kFamilyTreeInternalNodes> nodes{};
        CHECK(LabelTreeToFamilyTree(views[v].label, nodes));
        if (!nodes[0].present) continue;
        rootOnlyTree.treeRows.push_back(TreePrediction{ v, 0, nodes[0].familyId, nodes[0].params });
        rootMode.rows.push_back(RootPrediction{ v, nodes[0].familyId, nodes[0].params });
    }
    std::vector<ViewScore> perRoot;
    PredEvalReport repRoot;
    const bool needsSidecar = std::any_of(rootMode.rows.begin(), rootMode.rows.end(),
                                          [](const RootPrediction& r) { return r.familyId != kFamilyIdAxis; });
    if (!needsSidecar) {
        CHECK(EvaluateTreePredictions(ds, hierPath, mesh.mesh.triangles, rootOnlyTree, {}, per, rep, err) ==
              PredEvalStatus::Ok);
        CHECK(EvaluateRootPredictions(ds, mesh.mesh.triangles, rootMode, {}, perRoot, repRoot, err) ==
              PredEvalStatus::Ok);
        int differ = 0;
        for (std::size_t i = 0; i < per.size() && i < perRoot.size(); ++i) differ += !(per[i].predCost == perRoot[i].predCost);
        std::printf("T3 tree: root-only tree vs root mode on %zu views: %d differ\n", per.size(), differ);
        CHECK(differ == 0);
    } else {
        std::printf("T3 tree: skipped (a label root is non-axis; root mode would need a .nospfam)\n");
    }

    // T4: refusals
    PredictionsCsv deep = Csv(PredictionMode::Tree);
    deep.treeRows.push_back(TreePrediction{ 0, 7, kFamilyIdAxis, { 0, 0.5f, 0, 0 } });
    CHECK(EvaluateTreePredictions(ds, hierPath, mesh.mesh.triangles, deep, {}, per, rep, err) == PredEvalStatus::IoError);
    PredictionsCsv dup = Csv(PredictionMode::Tree);
    dup.treeRows.push_back(TreePrediction{ 0, 0, kFamilyIdAxis, { 0, 0.5f, 0, 0 } });
    dup.treeRows.push_back(TreePrediction{ 0, 0, kFamilyIdAxis, { 1, 0.5f, 0, 0 } });
    CHECK(EvaluateTreePredictions(ds, hierPath, mesh.mesh.triangles, dup, {}, per, rep, err) == PredEvalStatus::IoError);
    PredictionsCsv orphan = Csv(PredictionMode::Tree);
    orphan.treeRows.push_back(TreePrediction{ 0, 2, kFamilyIdAxis, { 0, 0.5f, 0, 0 } }); // parent 0 absent
    CHECK(EvaluateTreePredictions(ds, hierPath, mesh.mesh.triangles, orphan, {}, per, rep, err) ==
          PredEvalStatus::BadPredictions);
    CHECK(err.find("node 2") != std::string::npos);
    std::vector<HierarchicalExportView> fewer(views.begin(), views.begin() + 2);
    CHECK(HierarchicalDatasetFile::Write(hierPath, fewer, 1.0f, 1.2f, &err, kHierDatasetVersionV2));
    CHECK(EvaluateTreePredictions(ds, hierPath, mesh.mesh.triangles, oracle, {}, per, rep, err) == PredEvalStatus::IoError);

    RemoveSet(ds);
    fs::remove(hierPath, ec);
}

/// ~600 deterministic small triangles in three clusters (a tiny stand-in so the
/// 16-pair labeler sweeps stay fast); the dataset's provenance still names the
/// bunny file, which only the CLI re-checks.
std::vector<Triangle> TinyClusters() {
    std::vector<Triangle> tris;
    std::uint32_t s = 12345u;
    auto rnd = [&]() { s = s * 1664525u + 1013904223u; return float((s >> 8) & 0xFFFF) / 65535.0f; };
    const Vector3 centres[3] = { { -1.2f, 0.0f, 0.0f }, { 0.9f, 0.3f, 0.4f }, { 0.1f, -0.8f, 1.0f } };
    for (int c = 0; c < 3; ++c) {
        for (int i = 0; i < 200; ++i) {
            const Vector3 o{ centres[c].x + (rnd() - 0.5f) * 1.2f, centres[c].y + (rnd() - 0.5f) * 1.2f,
                             centres[c].z + (rnd() - 0.5f) * 1.2f };
            Triangle tr{};
            tr.v0 = o;
            tr.v1 = { o.x + 0.08f * rnd(), o.y + 0.08f * rnd(), o.z + 0.08f * rnd() };
            tr.v2 = { o.x + 0.08f * rnd(), o.y + 0.08f * rnd(), o.z + 0.08f * rnd() };
            tris.push_back(tr);
        }
    }
    return tris;
}

/// Side-budget mode (asymmetric-split-depth-experiment builders):
///  S1 every (dNear, dFar) pair is scored by a rebuild: predCost >= optCost on
///     every view, and predicting each view's own best pair gives predCost ==
///     optCost exactly (eta 1) -- the oracle is the min of the same measured cost;
///  S2 budget (0,0) = root-only tree = root mode scoring the labeler's root plane
///     (cross-check of the two scoring routes, 1e-5 relative);
///  S3 determinism; S4 wrong geometry -> parity refused, wrong mode, duplicate /
///     out-of-range view, budget > 3 refused; S5 CSV v1 parsing of the rows.
void TestSideBudgetMode(const render::MeshLoadResult& mesh) {
    const std::vector<Triangle> tris = TinyClusters();
    const fs::path ds = Tmp("nosp_predeval_side.nospds");
    RemoveSet(ds);
    DatasetGenConfig cfg;
    cfg.outputPath = ds;
    cfg.viewCount = 3;
    cfg.rayGrid = 16;
    cfg.meshPath = mesh.path;
    CHECK(ComputeFileSha256Hex(mesh.path, cfg.meshSha256, nullptr));
    CHECK(BatchDataCollector::Collect(cfg, tris).ok);
    DatasetProvenance prov;
    std::string err;
    CHECK(ReadProvenance(ProvenancePathFor(ds), prov, &err));
    const std::uint32_t views = 3;

    auto allPairs = [&](std::uint32_t dn, std::uint32_t df) {
        PredictionsCsv c = Csv(PredictionMode::SideBudget);
        for (std::uint32_t v = 0; v < views; ++v) c.sideRows.push_back(SideBudgetPrediction{ v, dn, df });
        return c;
    };

    // S1
    std::vector<std::vector<ViewScore>> byPair;
    std::vector<ViewScore> per;
    PredEvalReport rep;
    for (std::uint32_t dn = 0; dn <= kSideBudgetMax; ++dn) {
        for (std::uint32_t df = 0; df <= kSideBudgetMax; ++df) {
            CHECK(EvaluateSideBudgetPredictions(ds, tris, allPairs(dn, df), {}, per, rep, err) ==
                  PredEvalStatus::Ok);
            CHECK(per.size() == views && rep.mode == "side_budget");
            byPair.push_back(per);
        }
    }
    int below = 0, degenerate = 0;
    std::vector<std::uint32_t> bestPair(views, 0);
    for (std::uint32_t v = 0; v < views; ++v) {
        for (std::size_t k = 0; k < byPair.size(); ++k) {
            const ViewScore& s = byPair[k][v];
            if (s.degenerate) { ++degenerate; continue; }
            if (s.predCost < s.optCost) ++below;
            if (s.predCost == s.optCost) bestPair[v] = std::uint32_t(k);
            CHECK(s.optCost == byPair[0][v].optCost); // the oracle does not depend on the prediction
        }
    }
    CHECK(below == 0);
    // Without this, an all-degenerate view would make the checks below pass trivially.
    CHECK(degenerate == 0);
    PredictionsCsv bestCsv = Csv(PredictionMode::SideBudget);
    for (std::uint32_t v = 0; v < views; ++v)
        bestCsv.sideRows.push_back(SideBudgetPrediction{ v, bestPair[v] / 4u, bestPair[v] % 4u });
    CHECK(EvaluateSideBudgetPredictions(ds, tris, bestCsv, {}, per, rep, err) == PredEvalStatus::Ok);
    int notExact = 0;
    for (const auto& s : per) if (!(s.predCost == s.optCost)) ++notExact;
    CHECK(notExact == 0);
    CHECK((rep.etaPooled > 0.999 && rep.etaPooled < 1.001) || rep.oracleCostRatio == rep.costRatio);
    std::printf("S1 side_budget: 16 pairs x %u views rebuilt (%d degenerate), none below the oracle; each view's "
                "best pair -> predCost == optCost, etaPooled %.6f, oracleCostRatio %.5f, SAH parity max rel err %.3e\n",
                views, degenerate, rep.etaPooled, rep.oracleCostRatio, rep.sahParityMaxRelErr);

    // S2: (0,0) == root mode on the labeler's own root plane
    {
        DatasetProvenance pv;
        std::vector<camera::OrbitPose> poses;
        CHECK(ReadProvenance(ProvenancePathFor(ds), pv, &err));
        CHECK(RegenerateCollectorPoses(pv, poses, err));
        PredictionsCsv rootCsv = Csv(PredictionMode::Root);
        std::vector<std::uint32_t> kept;
        for (std::uint32_t v = 0; v < views; ++v) {
            std::vector<Ray> rays;
            camera::ViewpointMetricProfiler::GenerateRayGrid(poses[v].camera, pv.rayGrid, pv.aspectRatio, rays, 0);
            HierarchicalLabelerConfig lcfg;
            lcfg.nearDepth = 0;
            lcfg.farDepth = 0;
            const HierarchicalLabel l = HierarchicalLabeler::LabelViewpointWithCachedRays(
                tris, poses[v].camera, pv.sceneBounds, rays, lcfg);
            if (!l.valid || l.nodes.empty() || l.nodes[0].isLeaf || l.nodes[0].axis < 0 || l.nodes[0].axis > 2) continue;
            rootCsv.rows.push_back(RootPrediction{ v, kFamilyIdAxis, { float(l.nodes[0].axis), l.nodes[0].t, 0, 0 } });
            kept.push_back(v);
        }
        std::vector<ViewScore> perRoot;
        PredEvalReport repRoot;
        CHECK(EvaluateRootPredictions(ds, tris, rootCsv, {}, perRoot, repRoot, err) ==
              PredEvalStatus::Ok);
        CHECK(!kept.empty() && perRoot.size() == kept.size());
        int mismatches = 0;
        double worst = 0.0;
        for (std::size_t i = 0; i < kept.size() && i < perRoot.size(); ++i) {
            const double a = byPair[0][kept[i]].predCost, b = perRoot[i].predCost;
            const double rel = std::fabs(a - b) / std::max(1e-30, std::fabs(b));
            worst = std::max(worst, rel);
            if (!(rel <= 1e-5)) ++mismatches;
        }
        CHECK(mismatches == 0);
        std::printf("S2 side_budget (0,0) vs root mode on the labeler's root plane: %zu views, worst rel diff %.3e\n",
                    kept.size(), worst);
    }

    // S3 determinism
    {
        PredEvalReport r1, r2;
        std::vector<ViewScore> p1, p2;
        CHECK(EvaluateSideBudgetPredictions(ds, tris, bestCsv, {}, p1, r1, err) == PredEvalStatus::Ok);
        CHECK(EvaluateSideBudgetPredictions(ds, tris, bestCsv, {}, p2, r2, err) == PredEvalStatus::Ok);
        CHECK(PredEvalViewsCsv(p1) == PredEvalViewsCsv(p2));
        CHECK(PredEvalJson(r1) == PredEvalJson(r2));
    }

    // S4 refusals
    {
        std::vector<Triangle> moved = tris;
        for (Triangle& tr : moved) { tr.v0.x += 0.001f; tr.v1.x += 0.001f; tr.v2.x += 0.001f; }
        CHECK(EvaluateSideBudgetPredictions(ds, moved, allPairs(1, 2), {}, per, rep, err) == PredEvalStatus::ParityRefused);
        CHECK(err.find("view") != std::string::npos);
        CHECK(EvaluateSideBudgetPredictions(ds, tris, Csv(PredictionMode::Root), {}, per, rep, err) ==
              PredEvalStatus::ModeUnavailable);
        PredictionsCsv dup = allPairs(1, 1);
        dup.sideRows.push_back(SideBudgetPrediction{ 0, 2, 2 });
        CHECK(EvaluateSideBudgetPredictions(ds, tris, dup, {}, per, rep, err) == PredEvalStatus::IoError);
        CHECK(err.find("duplicate") != std::string::npos);
        PredictionsCsv oob = Csv(PredictionMode::SideBudget);
        oob.sideRows.push_back(SideBudgetPrediction{ 999, 1, 1 });
        CHECK(EvaluateSideBudgetPredictions(ds, tris, oob, {}, per, rep, err) == PredEvalStatus::IoError);
        PredictionsCsv big = Csv(PredictionMode::SideBudget);
        big.sideRows.push_back(SideBudgetPrediction{ 0, 4, 0 });
        CHECK(EvaluateSideBudgetPredictions(ds, tris, big, {}, per, rep, err) == PredEvalStatus::IoError);
        // root evaluator still refuses side_budget (the CLI dispatches by mode)
        CHECK(EvaluateRootPredictions(ds, tris, allPairs(0, 0), {}, per, rep, err) ==
              PredEvalStatus::ModeUnavailable);
    }

    // S5 CSV rows
    {
        const fs::path csv = Tmp("nosp_predeval_side.csv");
        {
            std::ofstream o(csv);
            o << "# nosp_predictions v1\n# mode=side_budget\n# train_dataset_sha256=a\n# eval_dataset_sha256=a\n"
                 "# model_sha256=b\n3,1,2\n5,0,3\n";
        }
        PredictionsCsv parsed;
        CHECK(ReadPredictionsCsvV1(csv, parsed, err));
        CHECK(parsed.mode == PredictionMode::SideBudget && parsed.sideRows.size() == 2);
        CHECK(parsed.sideRows[0].viewId == 3 && parsed.sideRows[0].dNear == 1 && parsed.sideRows[0].dFar == 2);
        CHECK(parsed.sideRows[1].viewId == 5 && parsed.sideRows[1].dFar == 3);
        {
            std::ofstream o(csv);
            o << "# nosp_predictions v1\n# mode=side_budget\n# train_dataset_sha256=a\n# eval_dataset_sha256=a\n"
                 "# model_sha256=b\n3,4,2\n";
        }
        CHECK(!ReadPredictionsCsvV1(csv, parsed, err)); // budget 4
        std::error_code ec;
        fs::remove(csv, ec);
    }
    RemoveSet(ds);
}

} // namespace

int main() {
    const render::MeshLoadResult mesh = render::LoadBunnyMesh();
    CHECK(mesh.ok);
    if (!mesh.ok) return 1;

    for (const char* path : { "scatter", "great_circle" }) {
        const fs::path ds = Tmp(std::string("nosp_predeval_") + path + ".nospds");
        RemoveSet(ds);
        DatasetGenConfig cfg;
        cfg.outputPath = ds;
        cfg.viewCount = 8;
        cfg.rayGrid = 16;
        cfg.meshPath = mesh.path;
        CHECK(ComputeFileSha256Hex(mesh.path, cfg.meshSha256, nullptr));
        cfg.orbitPath = path;
        cfg.pathInclinationDeg = 30.0f;
        cfg.extraFamilies = { "camera_frame", "pca" };
        CHECK(BatchDataCollector::Collect(cfg, mesh.mesh.triangles).ok);

        DatasetHeader hdr{};
        std::vector<DatasetRecord> recs;
        CHECK(DatasetFile::Read(ds, hdr, recs, nullptr));
        std::vector<FamilyDescriptorRecord> desc;
        std::vector<ViewFamilyRecord> fv;
        std::string err;
        CHECK(FamilyDatasetFile::Read(fs::path(ds.string() + ".nospfam"), desc, fv, err));

        // P1, family 0
        PredictionsCsv axis = Csv();
        for (std::uint32_t v = 0; v < recs.size(); ++v) {
            axis.rows.push_back(RootPrediction{ v, kFamilyIdAxis, { float(recs[v].bestAxis), recs[v].bestT, 0, 0 } });
        }
        std::vector<ViewScore> per;
        PredEvalReport rep;
        CHECK(EvaluateRootPredictions(ds, mesh.mesh.triangles, axis, {}, per, rep, err) == PredEvalStatus::Ok);
        int notExact = 0;
        int axisMismatch = 0;
        for (const auto& s : per) {
            if (!(s.predCost == s.optCost) || s.degenerate) ++notExact;
            if (s.orderMismatchFrac != 0.0f) ++axisMismatch;
        }
        CHECK(notExact == 0);
        CHECK(axisMismatch == 0); // axis planes order their children exactly
        CHECK(rep.sahParityMaxRelErr == 0.0);
        CHECK(std::fabs(rep.etaPooled - 1.0) < 1e-12);
        std::printf("P1 %s: family 0 oracle params on %u views -> predCost == bestCost on all, SAH parity "
                    "max rel err %.3e, etaPooled %.6f\n", path, rep.views, rep.sahParityMaxRelErr, rep.etaPooled);

        // P1, family 2 from the sidecar
        PredictionsCsv cf = Csv();
        for (std::uint32_t v = 0; v < recs.size(); ++v) {
            const auto& s = fv[v].entries[0].summary;
            cf.rows.push_back(RootPrediction{ v, kFamilyIdCameraFrame,
                                              { s.bestParams[0], s.bestParams[1], s.bestParams[2], s.bestParams[3] } });
        }
        CHECK(EvaluateRootPredictions(ds, mesh.mesh.triangles, cf, {}, per, rep, err) == PredEvalStatus::Ok);
        int cfNotExact = 0;
        for (std::uint32_t v = 0; v < per.size(); ++v) {
            if (!(per[v].predCost == fv[v].entries[0].summary.bestCost) || per[v].optCost != per[v].predCost) ++cfNotExact;
        }
        CHECK(cfNotExact == 0);
        std::printf("P1 %s: camera_frame sidecar best params -> measured == sidecar oracle on all %u views\n",
                    path, rep.views);

        // P1, family 4 (pca) from the sidecar
        PredictionsCsv pc = Csv();
        for (std::uint32_t v = 0; v < recs.size(); ++v) {
            const auto& s = fv[v].entries[1].summary;
            CHECK(fv[v].entries[1].familyId == kFamilyIdPca);
            pc.rows.push_back(RootPrediction{ v, kFamilyIdPca,
                                              { s.bestParams[0], s.bestParams[1], s.bestParams[2], s.bestParams[3] } });
        }
        CHECK(EvaluateRootPredictions(ds, mesh.mesh.triangles, pc, {}, per, rep, err) == PredEvalStatus::Ok);
        int pcaNotExact = 0;
        for (std::uint32_t v = 0; v < per.size(); ++v) {
            if (!(per[v].predCost == fv[v].entries[1].summary.bestCost) || per[v].degenerate) ++pcaNotExact;
        }
        CHECK(pcaNotExact == 0);
        std::printf("P1 %s: pca sidecar best params -> measured == sidecar oracle on all %u views\n",
                    path, rep.views);

        // Degenerate path: the plan's P4 example (axis 0, t = 0.05) is rejected
        // by the 5 % balance guard, so it is scored as the SAH fallback tree
        // (eta exactly 0) and flagged, never silently dropped.
        PredictionsCsv sliver = Csv();
        for (std::uint32_t v = 0; v < recs.size(); ++v) sliver.rows.push_back(RootPrediction{ v, kFamilyIdAxis, { 0.0f, 0.05f, 0, 0 } });
        CHECK(EvaluateRootPredictions(ds, mesh.mesh.triangles, sliver, {}, per, rep, err) == PredEvalStatus::Ok);
        const std::uint32_t sliverDegenerate = rep.degenerateCount;
        CHECK(sliverDegenerate == rep.views);

        // P4 no clipping: each view's WORST finite axis candidate (from the
        // label file) is a real, measurable bad plane.
        PredictionsCsv bad = Csv();
        for (std::uint32_t v = 0; v < recs.size(); ++v) {
            std::uint32_t worst = 0;
            float worstCost = -1.0f;
            for (std::uint32_t c = 0; c < kCandidateCount; ++c) {
                const float x = recs[v].costVector[c];
                if (std::isfinite(x) && x > worstCost) { worstCost = x; worst = c; }
            }
            bad.rows.push_back(RootPrediction{ v, kFamilyIdAxis, { float(worst / 51), float(worst % 51) / 50.0f, 0, 0 } });
        }
        CHECK(EvaluateRootPredictions(ds, mesh.mesh.triangles, bad, {}, per, rep, err) == PredEvalStatus::Ok);
        CHECK(rep.degenerateCount == 0);
        CHECK(rep.regressionCount > 0);
        CHECK(rep.meanEta < 0.0);
        CHECK(!rep.gatePassed);
        std::printf("P4 %s: worst axis candidate per view -> %u/%u regressions, meanEta %.3f, etaPooled %.3f "
                    "(not clipped); t=0.05 sliver -> %u/%u degenerate, scored as the SAH fallback\n",
                    path, rep.regressionCount, rep.views, rep.meanEta, rep.etaPooled, sliverDegenerate, rep.views);

        // P9 determinism
        PredEvalReport r1, r2;
        std::vector<ViewScore> p1, p2;
        CHECK(EvaluateRootPredictions(ds, mesh.mesh.triangles, cf, {}, p1, r1, err) == PredEvalStatus::Ok);
        CHECK(EvaluateRootPredictions(ds, mesh.mesh.triangles, cf, {}, p2, r2, err) == PredEvalStatus::Ok);
        CHECK(PredEvalViewsCsv(p1) == PredEvalViewsCsv(p2));
        CHECK(PredEvalJson(r1) == PredEvalJson(r2));

        // P3 parity refusal on wrong geometry
        std::vector<Triangle> moved = mesh.mesh.triangles;
        for (Triangle& t : moved) { t.v0.x += 0.001f; t.v1.x += 0.001f; t.v2.x += 0.001f; }
        CHECK(EvaluateRootPredictions(ds, moved, axis, {}, per, rep, err) == PredEvalStatus::ParityRefused);
        CHECK(err.find("view") != std::string::npos);

        // P6 modes
        CHECK(EvaluateRootPredictions(ds, mesh.mesh.triangles, Csv(PredictionMode::Tree), {}, per, rep, err) ==
              PredEvalStatus::ModeUnavailable);
        CHECK(err.find("EvaluateTreePredictions") != std::string::npos);
        CHECK(EvaluateRootPredictions(ds, mesh.mesh.triangles, Csv(PredictionMode::SideBudget), {}, per, rep, err) ==
              PredEvalStatus::ModeUnavailable);
        CHECK(err.find("EvaluateSideBudgetPredictions") != std::string::npos);
        RemoveSet(ds);
    }

    // Ordering residual by hand: n = (0.8, 0.6, 0) orders on x. dir (1, -2, 0)
    // has +x but dot(dir, n) = -0.4 (far child first); dir (1, 0, 0) agrees;
    // dir (0, 1, 0) has dir.x == 0 (counts as agreeing) -> 1/3.
    {
        SplitPlane pl = SplitPlane::Oriented({ 0.8f, 0.6f, 0.0f }, 0.0f);
        const Ray rs[3] = { Ray{ { 0, 0, 0 }, { 1, -2, 0 } }, Ray{ { 0, 0, 0 }, { 1, 0, 0 } },
                            Ray{ { 0, 0, 0 }, { 0, 1, 0 } } };
        CHECK(OrderingAxis(pl) == 0);
        CHECK(std::fabs(OrderingMismatchFraction(pl, rs) - 1.0 / 3.0) < 1e-12);
        CHECK(OrderingMismatchFraction(SplitPlane::AxisAligned(0, BoundingBox{ { -1, -1, -1 }, { 1, 1, 1 } }, 0.5f),
                                       rs) == 0.0);
    }

    TestTreeMode(mesh);
    TestSideBudgetMode(mesh);

    // CSV v1 parsing
    const fs::path csv = Tmp("nosp_predeval.csv");
    {
        std::ofstream o(csv);
        o << "# nosp_predictions v1\n# mode=root\n# train_dataset_sha256=a\n# eval_dataset_sha256=a\n"
             "# model_sha256=b\n3,2,1,0.5,0,0\n";
    }
    PredictionsCsv parsed;
    std::string err;
    CHECK(ReadPredictionsCsvV1(csv, parsed, err));
    CHECK(parsed.rows.size() == 1 && parsed.rows[0].viewId == 3 && parsed.rows[0].familyId == 2);
    { std::ofstream o(csv); o << "3,2,1,0.5,0,0\n"; }
    CHECK(!ReadPredictionsCsvV1(csv, parsed, err)); // no fingerprint header
    std::error_code ec;
    fs::remove(csv, ec);

    std::printf("prediction_evaluator: %d checks, %d failures\n", g_checks, g_failures);
    return g_failures == 0 ? 0 : 1;
}
