// test_cost_basis_audit.cpp -- nosp_cost_basis_audit's library
// (headroom-cost-basis-audit `wall-clock-correlation`). No full-size run: small ray
// grids and a few repeats on the bunny, so the timing columns are only shape-checked.
//
//  U  correlation and fit arithmetic on hand-made data with known answers.
//  U  headroom bands use the eta-conditioning edges.
//  G  real traversal: every family yields pairs with positive counts and times, the tree
//     counts equal the labeler's scorer, and the report states each basis.
//  D  the counters and the sampled pairs repeat exactly; only the clock may differ.
//  G  a report below the entry's minimums says NOT REPORTABLE and why.
//  G  re-pricing at the labeler's own Ci reproduces the labeler's scorer; another Ci
//     moves the costs by exactly the recounted triangle tests.
//  N  refusals: a mesh or grid that disagrees with the stored validity.
// `proxy_recomputed_equals_stored` on the real dataset is a column of the tool's report,
// checked by the run: no dataset is read here.

#include "CostBasisAudit.hpp"

#include "nosp/camera/OrbitRig.hpp"
#include "nosp/camera/ViewpointMetricProfiler.hpp"
#include "nosp/render/MeshAsset.hpp"
#include "nosp/spatial/SplitFamily.hpp"

#include <array>
#include <cmath>
#include <cstdint>
#include <cstdio>
#include <limits>
#include <span>
#include <string>
#include <vector>

using namespace nosp::tools;

namespace {

int g_failures = 0;
int g_checks = 0;

#define CHECK(cond)                                                                 \
    do {                                                                            \
        ++g_checks;                                                                 \
        if (!(cond)) {                                                              \
            ++g_failures;                                                           \
            std::fprintf(stderr, "FAIL %s:%d: %s\n", __FILE__, __LINE__, #cond);    \
        }                                                                           \
    } while (0)

bool Near(double a, double b, double eps) { return std::fabs(a - b) <= eps; }

void TestArithmetic() {
    const std::vector<double> x{ 1.0, 2.0, 3.0, 4.0, 5.0 };
    const std::vector<double> rising{ 2.0, 4.0, 6.0, 8.0, 10.0 };
    const std::vector<double> falling{ 5.0, 4.0, 3.0, 2.0, 1.0 };
    const std::vector<double> curved{ 1.0, 8.0, 27.0, 64.0, 125.0 };
    CHECK(Near(PearsonCorrelation(x, rising), 1.0, 1e-12));
    CHECK(Near(PearsonCorrelation(x, falling), -1.0, 1e-12));
    CHECK(Near(SpearmanCorrelation(x, curved), 1.0, 1e-12)); // monotonic, not linear
    CHECK(PearsonCorrelation(x, curved) < 1.0 - 1e-3);
    const std::vector<double> flat(5, 3.0);
    CHECK(std::isnan(PearsonCorrelation(x, flat)));
    // Ties share their average rank: known value of Spearman for {1,2,2,4} vs {1,2,3,4}.
    const std::vector<double> tied{ 1.0, 2.0, 2.0, 4.0 };
    const std::vector<double> plain{ 1.0, 2.0, 3.0, 4.0 };
    CHECK(Near(SpearmanCorrelation(tied, plain), std::sqrt(0.9), 1e-12));

    // ns = 3*box + 12*tri is recovered exactly, so Ci/Ct = 4.
    std::vector<AuditSample> samples;
    for (const auto& [box, tri] : std::vector<std::array<std::uint64_t, 2>>{ { 100, 7 }, { 50, 90 }, { 400, 20 }, { 10, 200 } }) {
        AuditSample s;
        s.boxTests = box;
        s.triTests = tri;
        s.medianNs = 3.0 * double(box) + 12.0 * double(tri);
        samples.push_back(s);
    }
    const LinearFit fit = FitWeights(samples);
    CHECK(fit.ok);
    CHECK(Near(fit.nsPerBoxTest, 3.0, 1e-9));
    CHECK(Near(fit.nsPerTriTest, 12.0, 1e-9));
    CHECK(Near(fit.ciOverCt, 4.0, 1e-9));
    CHECK(Near(fit.r2, 1.0, 1e-9));
    CHECK(!FitWeights(std::span<const AuditSample>{}).ok);

    CHECK(HeadroomBand(-1.0f) == 0);
    CHECK(HeadroomBand(0.0f) == 0);
    CHECK(HeadroomBand(0.5f) == 1);
    CHECK(HeadroomBand(0.75f) == 2);
    CHECK(HeadroomBand(1.0f) == 2);
    CHECK(HeadroomBand(5.0f) == 3);
    CHECK(HeadroomBand(5.5f) == 4);
    CHECK(HeadroomBand(std::numeric_limits<float>::quiet_NaN()) == kUnlabelledBand);
}

std::vector<AuditView> SmokeViews(const nosp::render::MeshLoadResult& mesh, int count) {
    nosp::camera::OrbitParams orbit;
    orbit.count = count;
    std::vector<AuditView> views;
    const std::array<float, 3> headroom{ 0.25f, 0.75f, 2.0f }; // three bands in play
    for (const nosp::camera::OrbitPose& pose : nosp::camera::OrbitRig::Generate(mesh.mesh.bounds, orbit)) {
        AuditView view;
        view.camera = pose.camera;
        view.headroomPct = headroom[views.size() % headroom.size()];
        view.band = HeadroomBand(view.headroomPct);
        views.push_back(view);
    }
    return views;
}

void TestRealTraversal(const nosp::render::MeshLoadResult& mesh) {
    const std::vector<AuditView> views = SmokeViews(mesh, 6);
    AuditOptions opts;
    opts.pairsPerFamily = 6;
    opts.repeats = 3;
    opts.warmup = 1;
    opts.rayGrid = 16;

    const AuditRun run = RunCostBasisAudit(mesh.mesh.triangles, views, opts);
    CHECK(run.scorerMismatches == 0);
    CHECK(run.samples.size() == opts.families.size() * opts.pairsPerFamily);
    for (const AuditSample& s : run.samples) {
        CHECK(s.boxTests > 0);
        CHECK(s.medianNs > 0.0 && s.p10Ns <= s.medianNs && s.medianNs <= s.p90Ns);
        CHECK(Near(s.proxy, double(s.boxTests) + 1.2 * double(s.triTests), 1e-3 * s.proxy));
    }

    // Stratified: with 6 pairs a family over 3 bands, each band gets exactly 2.
    const std::vector<FamilyRow> rows = SummarizeByFamily(run.samples);
    CHECK(rows.size() == opts.families.size() + 1);
    CHECK(rows.back().family == "all families");
    CHECK(rows.back().pairs == run.samples.size());
    for (std::size_t i = 0; i + 1 < rows.size(); ++i) {
        CHECK(rows[i].pairsPerBand[1] == 2 && rows[i].pairsPerBand[2] == 2 && rows[i].pairsPerBand[3] == 2);
    }

    // Deterministic: same pairs and counters on a second run; the clock is excluded.
    const AuditRun again = RunCostBasisAudit(mesh.mesh.triangles, views, opts);
    CHECK(again.samples.size() == run.samples.size());
    bool same = again.samples.size() == run.samples.size();
    for (std::size_t i = 0; same && i < run.samples.size(); ++i) {
        const AuditSample& a = run.samples[i];
        const AuditSample& b = again.samples[i];
        same = a.family == b.family && a.view == b.view && a.candidate == b.candidate && a.boxTests == b.boxTests &&
               a.triTests == b.triTests && a.proxy == b.proxy;
    }
    CHECK(same);

    // A report under the minimums names every reason, and carries a basis on each number.
    ReportContext ctx;
    ctx.source = "test";
    ctx.powerAtStart = 1;
    ctx.powerAtEnd = 0;
    const std::vector<std::string> reasons = NotReportableReasons(run, opts, ctx);
    const auto hasReason = [&reasons](const std::string& text) {
        for (const std::string& r : reasons) {
            if (r.find(text) != std::string::npos) return true;
        }
        return false;
    };
    CHECK(hasReason("no dataset"));
    CHECK(hasReason("fewer than 50 repeats"));
    CHECK(hasReason("AC power"));
    CHECK(hasReason("axis has fewer than 200 pairs"));
    const std::string md = AuditMarkdown(run, opts, ctx);
    CHECK(md.find("**NOT REPORTABLE:**") != std::string::npos);
    CHECK(md.find("proxy basis:") != std::string::npos);
    CHECK(md.find("wall-clock basis:") != std::string::npos);
    CHECK(md.find("Pearson (proxy vs wall-clock)") != std::string::npos);
    CHECK(md.find("fitted Ci/Ct (wall-clock)") != std::string::npos);
    const std::string csv = AuditCsv(run);
    CHECK(csv.rfind("family,view,candidate,band,box_tests,tri_tests,proxy,median_ns", 0) == 0);

    // Meeting every minimum clears the reasons (a synthetic run, nothing is timed).
    AuditRun enough;
    for (const char* family : { "axis", "pca" }) {
        for (int i = 0; i < 200; ++i) {
            AuditSample s;
            s.family = family;
            enough.samples.push_back(s);
        }
    }
    AuditOptions full;
    ReportContext onAc;
    onAc.fromDataset = true;
    onAc.powerAtStart = onAc.powerAtEnd = 1;
    CHECK(NotReportableReasons(enough, full, onAc).empty());
    // A stored-cost mismatch is a reason of its own.
    enough.samples[0].storedChecked = true;
    CHECK(!NotReportableReasons(enough, full, onAc).empty());
}

void TestReprice(const nosp::render::MeshLoadResult& mesh) {
    using nosp::spatial::DatasetRecord;
    using nosp::spatial::OptimalSliceEvaluator;
    const std::vector<nosp::spatial::Triangle>& tris = mesh.mesh.triangles;
    std::vector<AuditView> views = SmokeViews(mesh, 2);

    AuditOptions opts;
    opts.rayGrid = 16;
    nosp::spatial::EvaluatorConfig evalCfg;
    evalCfg.rayGridResolution = opts.rayGrid;

    // Records as the labeler's scorer prices them, so the validity check holds.
    const BoundingBox bounds = OptimalSliceEvaluator::ComputeSceneBounds(tris);
    const nosp::spatial::PcaFrame pca = nosp::spatial::ComputePcaFrame(tris);
    const nosp::spatial::AxisFamily axis;
    std::vector<nosp::spatial::FamilyCandidate> candidates(axis.CandidateCount());
    std::vector<DatasetRecord> records(views.size());
    std::vector<std::vector<std::array<std::uint64_t, 2>>> counts(views.size());
    nosp::spatial::BuildArena arena;
    std::vector<nosp::spatial::RayHit> hits;
    std::vector<std::uint32_t> indices(tris.size());
    for (std::size_t v = 0; v < views.size(); ++v) {
        std::vector<Ray> rays;
        nosp::camera::ViewpointMetricProfiler::GenerateRayGrid(views[v].camera, opts.rayGrid, 1.0f, rays, 0);
        hits.assign(rays.size(), nosp::spatial::RayHit{});
        const nosp::spatial::FamilyContext ctx{ views[v].camera, bounds, tris, &pca, evalCfg.minTriangleRatio };
        axis.Generate(ctx, candidates);
        for (std::uint32_t k = 0; k < axis.CandidateCount(); ++k) {
            const OptimalSliceEvaluator::FixedPlaneScore score = OptimalSliceEvaluator::ScoreFixedPlane(
                tris, candidates[k].plane, rays, hits, indices, arena, evalCfg);
            records[v].costVector[k] = score.valid ? float(score.composite) : std::numeric_limits<float>::infinity();
            counts[v].push_back({ score.boxTests, score.triTests });
        }
    }

    // At the labeler's own weight the costs come back unchanged, and the SAH and best
    // fields are filled the way the record defines them.
    std::vector<DatasetRecord> same;
    std::string err;
    CHECK(RepriceRecords(tris, views, records, opts, 1.2f, same, err));
    CHECK(same.size() == records.size());
    for (std::size_t v = 0; v < same.size(); ++v) {
        for (std::uint32_t k = 0; k < axis.CandidateCount(); ++k) {
            CHECK(same[v].costVector[k] == records[v].costVector[k]);
        }
        CHECK(same[v].sahCost > 0.0f);
        const std::uint32_t k = same[v].bestAxis * 51u + std::uint32_t(std::lround(same[v].bestT * 50.0f));
        CHECK(same[v].costVector[k] == same[v].bestCost);
        CHECK(Near(same[v].headroomPct, (same[v].sahCost - same[v].bestCost) / same[v].sahCost * 100.0f, 1e-3));
    }

    // Another Ci: each cost is box + Ci * tri of the recounted tests.
    std::vector<DatasetRecord> repriced;
    CHECK(RepriceRecords(tris, views, records, opts, 3.0f, repriced, err));
    for (std::size_t v = 0; v < repriced.size(); ++v) {
        for (std::uint32_t k = 0; k < axis.CandidateCount(); ++k) {
            if (std::isinf(records[v].costVector[k])) {
                CHECK(std::isinf(repriced[v].costVector[k]));
            } else {
                CHECK(repriced[v].costVector[k] ==
                      float(double(counts[v][k][0]) + 3.0 * double(counts[v][k][1])));
            }
        }
    }

    // N: refused inputs, not a silently wrong file.
    CHECK(!RepriceRecords(tris, views, records, opts, 0.0f, repriced, err));
    CHECK(!RepriceRecords(tris, std::span<const AuditView>(views).first(1), records, opts, 3.0f, repriced, err));
    std::vector<DatasetRecord> corrupted = records;
    std::uint32_t scoreable = 0;
    while (scoreable < axis.CandidateCount() && std::isinf(corrupted[0].costVector[scoreable])) ++scoreable;
    CHECK(scoreable < axis.CandidateCount());
    if (scoreable < axis.CandidateCount()) {
        corrupted[0].costVector[scoreable] = std::numeric_limits<float>::infinity();
        CHECK(!RepriceRecords(tris, views, corrupted, opts, 3.0f, repriced, err));
        CHECK(err.find("validity") != std::string::npos);
    }
}

} // namespace

int main() {
    const nosp::render::MeshLoadResult mesh = nosp::render::LoadBunnyMesh();
    CHECK(mesh.ok);
    if (!mesh.ok) return 1;
    TestArithmetic();
    TestRealTraversal(mesh);
    TestReprice(mesh);
    std::printf("cost_basis_audit: %d checks, %d failures\n", g_checks, g_failures);
    return g_failures == 0 ? 0 : 1;
}
