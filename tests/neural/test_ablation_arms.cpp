// Tests for the geometry ablation arms of `ablation-study-matrix` (neural/AblationArms): the
// ray-grid, orientation and stabilizer arms on a tiny synthetic mesh (no dataset, no model).
//
//  bootstrap          constant sample -> degenerate CI; deterministic; non-finite dropped
//  pca_plane          a diagonal point cloud -> normal along the diagonal, median split balanced
//  ray_grid           reference grid agrees with itself at zero regret; candidate index addresses the cost vector;
//                     agreement fractions in [0,1]; CSV rows = poses x grids; deterministic
//  orientation        four arms, sah ratio exactly 1, CSV rows = poses; PCA plane built
//  stabilizer         static path -> one rebuild per arm; off rebuilds == rows flagged; on <= off on a fast orbit;
//                     deterministic CSV; report mentions both arms

#include "nosp/neural/AblationArms.hpp"
#include "nosp/spatial/OptimalSliceEvaluator.hpp"

#include <cmath>
#include <cstdio>
#include <string>
#include <vector>

using namespace nosp;
using namespace nosp::neural;

namespace {

int g_failures = 0;
int g_checks = 0;

#define CHECK(cond)                                                              \
    do {                                                                         \
        ++g_checks;                                                              \
        if (!(cond)) {                                                           \
            ++g_failures;                                                        \
            std::fprintf(stderr, "FAIL %s:%d: %s\n", __FILE__, __LINE__, #cond); \
        }                                                                        \
    } while (0)

struct Lcg {
    std::uint32_t s;
    float Next() {
        s = s * 1664525u + 1013904223u;
        return float(s >> 8) / float(1u << 24);
    }
};

std::vector<spatial::Triangle> MakeMesh(std::uint32_t count, std::uint32_t seed) {
    Lcg rng{ seed };
    std::vector<spatial::Triangle> tris;
    for (std::uint32_t t = 0; t < count; ++t) {
        const Vector3 c{ rng.Next(), rng.Next(), rng.Next() };
        spatial::Triangle tri{};
        tri.v0 = Vector3{ c.x + 0.1f * rng.Next(), c.y + 0.1f * rng.Next(), c.z + 0.1f * rng.Next() };
        tri.v1 = Vector3{ c.x + 0.1f * rng.Next(), c.y + 0.1f * rng.Next(), c.z + 0.1f * rng.Next() };
        tri.v2 = Vector3{ c.x + 0.1f * rng.Next(), c.y + 0.1f * rng.Next(), c.z + 0.1f * rng.Next() };
        tris.push_back(tri);
    }
    return tris;
}

std::size_t Lines(const std::string& s) {
    std::size_t n = 0;
    for (const char c : s) n += c == '\n' ? 1u : 0u;
    return n;
}

void TestBootstrap() {
    const std::vector<double> flat(10, 0.5);
    const MeanCi c = BootstrapMeanCi(flat, 200, 1);
    CHECK(c.n == 10 && c.mean == 0.5 && c.lo == 0.5 && c.hi == 0.5);
    std::vector<double> v{ 1.0, 2.0, 3.0, 4.0, std::nan(""), 5.0 };
    const MeanCi a = BootstrapMeanCi(v, 500, 7), b = BootstrapMeanCi(v, 500, 7);
    CHECK(a.n == 5 && std::fabs(a.mean - 3.0) < 1e-12);
    CHECK(a.lo <= a.mean && a.mean <= a.hi && a.lo >= 1.0 && a.hi <= 5.0);
    CHECK(a.lo == b.lo && a.hi == b.hi);
    CHECK(BootstrapMeanCi(std::vector<double>{}, 10, 1).n == 0);
}

void TestPcaPlane() {
    std::vector<spatial::Triangle> tris;
    for (int i = 0; i < 41; ++i) {
        const float t = float(i) / 40.0f;
        spatial::Triangle tri{};
        tri.v0 = Vector3{ t, t, 0.0f };
        tri.v1 = Vector3{ t + 0.01f, t, 0.0f };
        tri.v2 = Vector3{ t, t + 0.01f, 0.01f * float(i % 2) };
        tris.push_back(tri);
    }
    spatial::SplitPlane p{};
    CHECK(PcaMedianPlane(tris, p));
    CHECK(std::fabs(p.normal.x - 0.7071f) < 0.02f && std::fabs(p.normal.y - 0.7071f) < 0.02f && std::fabs(p.normal.z) < 0.05f);
    std::vector<std::uint32_t> idx(tris.size());
    for (std::uint32_t i = 0; i < idx.size(); ++i) idx[i] = i;
    std::uint32_t left = 0;
    spatial::MeshSplitter::ClassifyTriangles(p, tris, idx, left);
    CHECK(left >= 19 && left <= 22);
    CHECK(!PcaMedianPlane(std::span<const spatial::Triangle>(tris.data(), 1), p));
}

void TestRayGrid(const std::vector<spatial::Triangle>& tris, const std::vector<Camera3D>& poses) {
    RayGridOptions o;
    o.grids = { 16, 32 };
    o.stepCount = 10;
    o.resamples = 100;
    const RayGridRun run = RunRayGridSensitivity(tris, poses, o);
    CHECK(run.rows.size() == poses.size());
    CHECK(run.stats.size() == 2);
    CHECK(run.stats[1].poses == run.stats[1].exactAgree && run.stats[1].regret.n == run.stats[1].poses);
    CHECK(run.stats[1].regretMax == 0.0 && run.stats[1].regret.mean == 0.0);
    CHECK(run.stats[0].exactAgree <= run.stats[0].poses && run.stats[0].axisAgree >= run.stats[0].exactAgree);
    CHECK(run.pairExactAgreement[0][0] == 1.0 && run.pairExactAgreement[0][1] == run.pairExactAgreement[1][0]);
    for (const RayGridPoseRow& r : run.rows) {
        for (const double g : r.regret) CHECK(std::isnan(g) || g >= -1e-9); // the reference pick is the reference argmin
    }
    // The candidate index addresses the evaluator's own cost vector.
    spatial::EvaluatorConfig cfg;
    cfg.stepCount = o.stepCount;
    cfg.viewDepthSteps = 0;
    cfg.rayGridResolution = 32;
    const spatial::EvaluationResult e = spatial::OptimalSliceEvaluator::EvaluateViewpoint(tris, poses[0], cfg);
    const RayGridLabel& l = run.rows[0].labels[1];
    CHECK(l.valid && l.candidate < e.costVector.size() && e.costVector[l.candidate] == e.bestSplit.cost);
    CHECK(Lines(RayGridCsv(run)) == 1 + poses.size() * 2);
    CHECK(RayGridCsv(run) == RayGridCsv(RunRayGridSensitivity(tris, poses, o)));
    CHECK(RayGridMarkdown(run, "synthetic").find("Ray-grid sensitivity") != std::string::npos);
}

void TestOrientation(const std::vector<spatial::Triangle>& tris, const std::vector<Camera3D>& poses) {
    spatial::ProbeConfig pc;
    pc.rayGridResolution = 16;
    const spatial::PlaneRetentionProbe probe(tris, pc);
    const OrientationRun run = RunOrientationAblation(probe, tris, poses, 100);
    CHECK(run.pcaBuilt);
    CHECK(run.arms.size() == 4 && run.arms[0].name == "sah");
    CHECK(run.arms[0].costRatio.mean == 1.0 && run.arms[0].poses == poses.size());
    CHECK(run.arms[1].poses == poses.size()); // an axis winner exists on a dense cube
    CHECK(run.rows.size() == poses.size());
    for (const OrientationRow& r : run.rows) CHECK(!std::isfinite(r.cAxis) || r.cAxis > 0.0);
    CHECK(Lines(OrientationCsv(run)) == 1 + poses.size());
    CHECK(OrientationCsv(run) == OrientationCsv(RunOrientationAblation(probe, tris, poses, 100)));
    CHECK(OrientationMarkdown(run, "synthetic", 16, poses.size()).find("depth_oracle") != std::string::npos);
}

void TestStabilizer(const std::vector<spatial::Triangle>& tris, const BoundingBox& bounds) {
    spatial::ProbeConfig pc;
    pc.rayGridResolution = 16;
    const spatial::PlaneRetentionProbe probe(tris, pc);
    StabilizerAblationOptions so;
    so.resamples = 100;

    ReplayConfig cfg;
    cfg.frames = 12;
    cfg.rayGrid = 16;
    cfg.path = ReplayPath::Static;
    const StabilizerAblationRun st = RunStabilizerAblation(probe, bounds, cfg, so);
    CHECK(st.on.rebuilds == 1 && st.off.rebuilds == 1);
    CHECK(st.rowsOn.size() == 12 && st.rowsOff.size() == 12);
    CHECK(st.rowsOn[0].rebuildRan && st.rowsOff[0].rebuildRan);
    CHECK(std::fabs(st.deltaOnMinusOff.mean) < 1e-12); // same tree on every frame

    cfg.path = ReplayPath::FastOrbit;
    const StabilizerAblationRun fo = RunStabilizerAblation(probe, bounds, cfg, so);
    std::uint32_t flagged = 0, flaggedOn = 0;
    for (const ReplayRow& r : fo.rowsOff) flagged += r.rebuildRan ? 1u : 0u;
    for (const ReplayRow& r : fo.rowsOn) flaggedOn += r.rebuildRan ? 1u : 0u;
    CHECK(flagged == fo.off.rebuilds && flaggedOn == fo.on.rebuilds);
    CHECK(fo.on.rebuilds >= 1 && fo.on.rebuilds <= fo.off.rebuilds);
    CHECK(fo.on.frames == 12 && std::isfinite(fo.on.costRatio.mean) && fo.on.costRatio.n == 12);
    CHECK(StabilizerAblationCsv(fo) == StabilizerAblationCsv(RunStabilizerAblation(probe, bounds, cfg, so)));
    CHECK(Lines(StabilizerAblationCsv(fo)) == 1 + 24);
    const std::vector<StabilizerAblationRun> runs{ st, fo };
    const std::string md = StabilizerAblationMarkdown(runs, so, "synthetic", 16);
    CHECK(md.find("| fast_orbit | on |") != std::string::npos && md.find("| fast_orbit | off |") != std::string::npos);
}

} // namespace

int main() {
    TestBootstrap();
    TestPcaPlane();
    const std::vector<spatial::Triangle> tris = MakeMesh(150, 7);
    const BoundingBox bounds = spatial::OptimalSliceEvaluator::ComputeSceneBounds(tris);
    const ReplayPath paths[] = { ReplayPath::SlowOrbit, ReplayPath::Teleport };
    const std::vector<Camera3D> poses = AblationPoses(bounds, paths, 40, 20);
    CHECK(poses.size() == 4);
    TestRayGrid(tris, poses);
    TestOrientation(tris, poses);
    TestStabilizer(tris, bounds);
    std::printf("ablation_arms: %d checks, %d failures\n", g_checks, g_failures);
    return g_failures == 0 ? 0 : 1;
}
