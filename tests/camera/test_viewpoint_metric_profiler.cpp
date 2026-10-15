// Tests for nosp::camera::ViewpointMetricProfiler — plan_viewpoint_metric_profiler.md
// section 4 (T1-T8). Self-contained CHECK harness (house pattern), own main().
//
// T2 doubles as the REGRESSION for the critical unprojection bug found during
// conformance review: the pre-fix GenerateRayGrid skipped the perspective
// w-divide (Vector3Transform has none), so every OFF-CENTER ray had origins
// ~100x displaced (e.g. corner origin (298.9, 200.0, 499.4) vs the correct
// (2.99, 2.00, 5.00)). The center ray hides that error by symmetry, which is
// why the original center-only assertion passed on garbage rays.

#include "nosp/camera/ViewpointMetricProfiler.hpp"
#include "nosp/spatial/TraversalKernel.hpp"
#include "../NoAllocTestHarness.hpp"
#include "../PerfHarness.hpp"

#include <chrono>
#include <cmath>
#include <cstdio>
#include <cstdlib>
#include <new>
#include <vector>

using nosp::camera::ViewpointMetricProfiler;
using nosp::camera::ViewpointProfilerConfig;
using nosp::camera::ViewpointMetrics;
using nosp::spatial::BvhNode;
using nosp::spatial::FlatBVH;
using nosp::spatial::RayHit;
using nosp::spatial::Triangle;

namespace {

int g_failures = 0;
int g_checks = 0;

#define CHECK(cond)                                                                  \
    do {                                                                             \
        ++g_checks;                                                                  \
        if (!(cond)) {                                                               \
            ++g_failures;                                                            \
            std::fprintf(stderr, "FAIL %s:%d: %s\n", __FILE__, __LINE__, #cond);     \
        }                                                                            \
    } while (0)

// ---- T4/T8: process-wide heap allocation counter ---------------------------
// Provided by the shared harness (tests/NoAllocTestHarness.hpp): one counter for
// the whole repo instead of a per-suite copy of the operator new/delete set.
using nosp::test::g_allocCount;

Camera3D MakeCamera(float px, float py, float pz, float fovy) {
    Camera3D c{};
    c.position = { px, py, pz };
    c.target = { 0.0f, 0.0f, 0.0f };
    c.up = { 0.0f, 1.0f, 0.0f };
    c.fovy = fovy;
    c.projection = CAMERA_PERSPECTIVE;
    return c;
}

// ---------------------------------------------------------------------------
// T1 — single-leaf anchor (frozen plan B2 precondition).
//
// Exact counts hold iff EVERY ray enters the leaf box: the box spans
// z in [-10, 4] so the camera (z=5) and the near-plane origins (z~4.99) stay
// OUTSIDE (every slab test enters front-to-back), while laterally it covers
// the full frustum crossing at z=0 (|x|,|y| < 3 for fovy=45, aspect=1, dist 5).
// The 100 triangles span +-10 at z=0 so every entering ray also HITS
// (hitCount precondition, asserted FIRST).
// NOTE: origins staying outside the box was required when this suite was
// written (the kernel then pruned origin-inside boxes as misses); the kernel
// has since been fixed to return entry 0.0 for origin-inside (audit
// audit_20261002-140940_Traversal_Kernel_Origin_Inside_Box.md), so this
// layout is now a preference, not a constraint. The exact-count design
// (enter front-to-back) is kept because it pins the simplest reasoning.
// ---------------------------------------------------------------------------
void TestSingleLeafAnchor() {
    const int kTriCount = 100;
    std::vector<Triangle> tris(kTriCount);
    for (int i = 0; i < kTriCount; ++i) {
        tris[i].v0 = { -10.0f, -10.0f, 0.0f };
        tris[i].v1 = {  10.0f, -10.0f, 0.0f };
        tris[i].v2 = {   0.0f,  10.0f, 0.0f };
    }

    FlatBVH bvh;
    BvhNode leaf{};
    leaf.box.min = { -12.0f, -12.0f, -10.0f };
    leaf.box.max = {  12.0f,  12.0f,   4.0f };
    leaf.leftOrFirst = 0;
    leaf.count = static_cast<std::uint16_t>(kTriCount);
    leaf.axis = 0;
    bvh.nodes.push_back(leaf);
    bvh.primIndices.resize(kTriCount);
    for (int i = 0; i < kTriCount; ++i) bvh.primIndices[i] = i;

    const Camera3D camera = MakeCamera(0.0f, 0.0f, 5.0f, 45.0f);
    std::vector<Ray> rays;
    ViewpointMetricProfiler::GenerateRayGrid(camera, 64, 1.0f, rays, 0);
    CHECK(rays.size() == 4096);

    std::vector<RayHit> hits(rays.size());
    ViewpointProfilerConfig cfg;
    cfg.ct = 1.0f;
    cfg.ci = 1.2f;

    // hitCount precondition FIRST (frozen plan B2): all rays enter AND hit.
    ViewpointMetrics probe = ViewpointMetricProfiler::ProfileViewpoint(bvh, tris, rays, hits, cfg);
    CHECK(probe.hitCount == 4096);

    ViewpointMetrics metrics = ViewpointMetricProfiler::ProfileViewpoint(bvh, tris, rays, hits, cfg);
    CHECK(metrics.boxTests == 4096);      // root popped once per ray
    CHECK(metrics.triTests == 409600);    // 4096 rays x 100 prims (full leaf)
    const double expectedCost = double(cfg.ct) * 4096.0 + double(cfg.ci) * 409600.0;
    CHECK(std::abs(metrics.primaryCost - expectedCost) < 1e-2);
    std::printf("single-leaf-anchor: boxTests=%llu triTests=%llu cost=%.2f (PASS)\n",
                (unsigned long long)metrics.boxTests,
                (unsigned long long)metrics.triTests, metrics.primaryCost);
}

// ---------------------------------------------------------------------------
// T2 — headless unproject accuracy: center ray AND the analytic all-pixel
// oracle (the w-divide regression). Expected directions come from pure
// trigonometry (frustum half-angle + camera basis) — no matrix inversion —
// so they are independent of the implementation's unprojection path.
// ---------------------------------------------------------------------------
void TestHeadlessUnprojectAccuracy() {
    const Camera3D camera = MakeCamera(0.0f, 0.0f, 5.0f, 45.0f);
    const float aspect = 1.0f;

    std::vector<Ray> rays;
    ViewpointMetricProfiler::GenerateRayGrid(camera, 65, aspect, rays, 0); // odd N: exact center
    CHECK(rays.size() == 65 * 65);

    // Center ray: straight from position toward target.
    const Ray centerRay = rays[32 * 65 + 32];
    CHECK(std::abs(centerRay.direction.x) < 1e-3f);
    CHECK(std::abs(centerRay.direction.y) < 1e-3f);
    CHECK(std::abs(centerRay.direction.z - (-1.0f)) < 1e-3f);

    // Analytic oracle for EVERY pixel of the grid.
    const double tanHalf = std::tan(double(camera.fovy) * 0.5 * 3.14159265358979323846 / 180.0);
    double worstDir = 0.0;
    double worstOriginErr = 0.0;
    const int M = 65;
    for (int j = 0; j < M; ++j) {
        for (int i = 0; i < M; ++i) {
            const double u = (double(i) + 0.5) / double(M) * 2.0 - 1.0;
            const double v = 1.0 - (double(j) + 0.5) / double(M) * 2.0;
            const double a = u * double(aspect) * tanHalf;
            const double b = v * tanHalf;
            const double len = std::sqrt(a * a + b * b + 1.0);
            // View space (a, b, -1) -> world for this camera: x->right (1,0,0),
            // y->up (0,1,0), -z->fwd (0,0,-1): expected = normalize(a, b, 1)
            // mapped with sign of fwd on z.
            const Vector3 expect = { float(a / len), float(b / len), float(-1.0 / len) };
            const Ray& got = rays[std::size_t(j) * M + i];
            const double dx = double(expect.x) - double(got.direction.x);
            const double dy = double(expect.y) - double(got.direction.y);
            const double dz = double(expect.z) - double(got.direction.z);
            worstDir = std::max(worstDir, std::sqrt(dx * dx + dy * dy + dz * dz));

            // Every origin sits on the near plane: dot(O - C, fwd) == -0.01
            // (fwd = -z here): position.z == camera.z - 0.01.
            const double along = double(got.position.z - camera.position.z);
            worstOriginErr = std::max(worstOriginErr, std::abs(along + 0.01));
        }
    }
    CHECK(worstDir < 2e-3);       // agrees with pure trig
    CHECK(worstOriginErr < 1e-3); // origins on the near plane
    std::printf("headless-unproject: 4225 rays vs analytic oracle (worst dir %.2e, "
                "worst origin err %.2e) (PASS)\n", worstDir, worstOriginErr);
}

// ---------------------------------------------------------------------------
// T3 — jitter determinism + config validation (M clamp [16,128], plan 2.2).
// ---------------------------------------------------------------------------
void TestJitterDeterminism() {
    const Camera3D camera = MakeCamera(2.0f, 3.0f, 4.0f, 60.0f);

    std::vector<Ray> rays1, rays2;
    ViewpointMetricProfiler::GenerateRayGrid(camera, 32, 1.33f, rays1, 1337);
    ViewpointMetricProfiler::GenerateRayGrid(camera, 32, 1.33f, rays2, 1337);

    CHECK(rays1.size() == rays2.size());
    bool identical = true;
    for (std::size_t i = 0; i < rays1.size(); ++i) {
        if (rays1[i].position.x != rays2[i].position.x ||
            rays1[i].position.y != rays2[i].position.y ||
            rays1[i].position.z != rays2[i].position.z ||
            rays1[i].direction.x != rays2[i].direction.x ||
            rays1[i].direction.y != rays2[i].direction.y ||
            rays1[i].direction.z != rays2[i].direction.z) {
            identical = false;
            break;
        }
    }
    CHECK(identical);

    // Config validation: gridResolution clamps into [16, 128].
    std::vector<Ray> small, big;
    ViewpointMetricProfiler::GenerateRayGrid(camera, 5, 1.0f, small, 0);
    CHECK(small.size() == 16u * 16u);
    ViewpointMetricProfiler::GenerateRayGrid(camera, 500, 1.0f, big, 0);
    CHECK(big.size() == 128u * 128u);

    // Non-finite camera -> empty grid (logged once).
    Camera3D bad = camera;
    bad.position.x = std::nanf("");
    std::vector<Ray> empty;
    ViewpointMetricProfiler::GenerateRayGrid(bad, 32, 1.0f, empty, 0);
    CHECK(empty.empty());

    std::printf("jitter-determinism: bit-identical + M clamp + invalid-cam guard (PASS)\n");
}

// ---------------------------------------------------------------------------
// Shared fixture: deterministic 3-node BVH (root + 2 leaf children) + 20 prims.
// ---------------------------------------------------------------------------
struct Fixture {
    FlatBVH bvh;
    std::vector<Triangle> tris;
    Camera3D camera;
};

Fixture MakeThreeNodeFixture() {
    Fixture f;
    BvhNode root{};
    root.box.min = { -2.0f, -2.0f, -2.0f };
    root.box.max = {  2.0f,  2.0f,  2.0f };
    root.leftOrFirst = 1;
    root.count = 0;
    root.axis = 0;
    f.bvh.nodes.push_back(root);

    BvhNode left{};
    left.box.min = { -2.0f, -2.0f, -2.0f };
    left.box.max = {  0.0f,  2.0f,  2.0f };
    left.leftOrFirst = 0;
    left.count = 10;
    left.axis = 0;
    f.bvh.nodes.push_back(left);

    BvhNode right{};
    right.box.min = {  0.0f, -2.0f, -2.0f };
    right.box.max = {  2.0f,  2.0f,  2.0f };
    right.leftOrFirst = 10;
    right.count = 10;
    right.axis = 0;
    f.bvh.nodes.push_back(right);

    f.tris.resize(20);
    for (int i = 0; i < 20; ++i) {
        f.tris[i].v0 = { -0.5f, -0.5f, 0.0f };
        f.tris[i].v1 = {  0.5f, -0.5f, 0.0f };
        f.tris[i].v2 = {  0.0f,  0.5f, 0.0f };
    }
    f.bvh.primIndices.resize(20);
    for (int i = 0; i < 20; ++i) f.bvh.primIndices[i] = i;

    f.camera = MakeCamera(0.0f, 0.0f, 5.0f, 45.0f);
    return f;
}

// ---------------------------------------------------------------------------
// T4 — zero-allocation guarantee: ZERO operator new inside a profiling loop
// once caller buffers exist (plan section 2.2 L4).
// ---------------------------------------------------------------------------
void TestZeroAllocation() {
    Fixture f = MakeThreeNodeFixture();
    std::vector<Ray> rays;
    ViewpointMetricProfiler::GenerateRayGrid(f.camera, 64, 1.0f, rays, 0);
    std::vector<RayHit> hits(rays.size());
    ViewpointProfilerConfig cfg;

    std::fflush(nullptr); // warm lazily-allocated stdio state before measuring

    const std::size_t before = g_allocCount;
    for (int i = 0; i < 20; ++i) {
        ViewpointMetrics m = ViewpointMetricProfiler::ProfileViewpoint(
            f.bvh, f.tris, rays, hits, cfg);
        (void)m;
    }
    const std::size_t delta = g_allocCount - before;
    CHECK(delta == 0);
    std::printf("zero-allocation: %zu heap allocations across 20 profiling calls (PASS)\n",
                delta);
}

// ---------------------------------------------------------------------------
// T6 — metric determinism (tracker done-when: identical inputs -> identical
// costs). Field-by-field: ViewpointMetrics has tail padding, so memcmp would
// read indeterminate bytes.
// ---------------------------------------------------------------------------
bool SameMetrics(const ViewpointMetrics& a, const ViewpointMetrics& b) {
    return a.primaryCost == b.primaryCost &&
           a.boxTests == b.boxTests &&
           a.triTests == b.triTests &&
           a.maxDepth == b.maxDepth &&
           a.hitCount == b.hitCount &&
           a.hitCoverage == b.hitCoverage &&
           a.childOverlapRays == b.childOverlapRays &&
           a.childAreaRatio == b.childAreaRatio;
}

void TestMetricDeterminism() {
    Fixture f = MakeThreeNodeFixture();
    std::vector<Ray> rays;
    ViewpointMetricProfiler::GenerateRayGrid(f.camera, 64, 1.0f, rays, 0);
    std::vector<RayHit> hits(rays.size());
    ViewpointProfilerConfig cfg;

    const ViewpointMetrics a = ViewpointMetricProfiler::ProfileViewpoint(
        f.bvh, f.tris, rays, hits, cfg);
    const ViewpointMetrics b = ViewpointMetricProfiler::ProfileViewpoint(
        f.bvh, f.tris, rays, hits, cfg);
    CHECK(SameMetrics(a, b));

    // Also across a freshly regenerated identical grid (ray-cache rebuild).
    std::vector<Ray> rays2;
    ViewpointMetricProfiler::GenerateRayGrid(f.camera, 64, 1.0f, rays2, 0);
    const ViewpointMetrics c = ViewpointMetricProfiler::ProfileViewpoint(
        f.bvh, f.tris, rays2, hits, cfg);
    CHECK(SameMetrics(a, c));
    std::printf("metric-determinism: identical metrics across runs + regenerated grid (PASS)\n");
}

// ---------------------------------------------------------------------------
// T7 — auxiliary metrics vs hand oracles (plan section 3.1 definitions):
//   childAreaRatio = SA(L) / (SA(L) + SA(R))  -> 0.5 for the symmetric fixture
//   childOverlapRays = manual double-slab count over the same ray set
//   single-node trees report 0 / 0.
// ---------------------------------------------------------------------------
void TestAuxiliaryMetrics() {
    Fixture f = MakeThreeNodeFixture();
    std::vector<Ray> rays;
    ViewpointMetricProfiler::GenerateRayGrid(f.camera, 64, 1.0f, rays, 0);
    std::vector<RayHit> hits(rays.size());
    ViewpointProfilerConfig cfg;

    const ViewpointMetrics m = ViewpointMetricProfiler::ProfileViewpoint(
        f.bvh, f.tris, rays, hits, cfg);

    // Equal-volume symmetric children -> ratio exactly 0.5.
    CHECK(std::abs(m.childAreaRatio - 0.5f) < 1e-6f);

    // Manual double-slab oracle (same kernel primitive, recomputed here).
    const auto& lc = f.bvh.nodes[1];
    const auto& rc = f.bvh.nodes[2];
    std::uint32_t expectedOverlap = 0;
    for (const Ray& ray : rays) {
        const Vector3 invDir = {
            1.0f / ray.direction.x, 1.0f / ray.direction.y, 1.0f / ray.direction.z
        };
        const float tL = nosp::spatial::detail::SlabTestInv(lc.box, ray, invDir, 1e30f);
        const float tR = nosp::spatial::detail::SlabTestInv(rc.box, ray, invDir, 1e30f);
        if (tL >= 0.0f && tR >= 0.0f) ++expectedOverlap;
    }
    CHECK(m.childOverlapRays == expectedOverlap);

    // Hit coverage = hitCount / rays.
    CHECK(std::abs(m.hitCoverage - float(m.hitCount) / float(rays.size())) < 1e-6f);

    // Single-node tree: both auxiliaries stay 0.
    FlatBVH single;
    BvhNode leaf{};
    leaf.box.min = { -2.0f, -2.0f, -2.0f };
    leaf.box.max = {  2.0f,  2.0f,  2.0f };
    leaf.leftOrFirst = 0;
    leaf.count = 20;
    leaf.axis = 0;
    single.nodes.push_back(leaf);
    const ViewpointMetrics ms = ViewpointMetricProfiler::ProfileViewpoint(
        single, f.tris, rays, hits, cfg);
    CHECK(ms.childOverlapRays == 0);
    CHECK(ms.childAreaRatio == 0.0f);

    std::printf("auxiliary-metrics: ratio=%.4f overlap=%u (manual=%u) coverage=%.4f (PASS)\n",
                double(m.childAreaRatio), m.childOverlapRays, expectedOverlap,
                double(m.hitCoverage));
}

// ---------------------------------------------------------------------------
// T8 — ray-cache contract: ONE GenerateRayGrid feeding many profiling calls;
// capacity pinned after generation (caller reserved); allocation counter flat
// across 150 evaluations (the candidate-sweep shape).
// ---------------------------------------------------------------------------
void TestRayCacheContract() {
    Fixture f = MakeThreeNodeFixture();
    std::vector<Ray> rays;
    rays.reserve(64u * 64u); // L1: caller reserves once per view
    const std::size_t capAfterReserve = rays.capacity();

    ViewpointMetricProfiler::GenerateRayGrid(f.camera, 64, 1.0f, rays, 0);
    CHECK(rays.size() == 64u * 64u);
    CHECK(rays.capacity() == capAfterReserve); // generation allocated nothing

    std::vector<RayHit> hits(rays.size());
    ViewpointProfilerConfig cfg;
    std::fflush(nullptr);

    const std::size_t before = g_allocCount;
    for (int i = 0; i < 150; ++i) { // one view, 150 candidate evaluations
        ViewpointMetrics m = ViewpointMetricProfiler::ProfileViewpoint(
            f.bvh, f.tris, rays, hits, cfg);
        (void)m;
    }
    const std::size_t delta = g_allocCount - before;
    CHECK(delta == 0);
    CHECK(rays.capacity() == capAfterReserve); // still pinned after the sweep
    std::printf("ray-cache-contract: 1 grid -> 150 evaluations, %zu allocations, "
                "capacity pinned (PASS)\n", delta);
}

// ---------------------------------------------------------------------------
// T5 — performance budget: 150 candidate BVHs vs a 64x64 grid.
// ---------------------------------------------------------------------------
bool g_perf = false;
// Formula budget (tests/PerfHarness.hpp), 20 serial --perf runs on 2026-10-15, AC power:
// best-of-5 min/median/max 49.3 / 51.2 / 53.6 ms -> 3 x 53.6 -> 170 ms.
constexpr double kProfile150BudgetMs = 170.0;

void TestPerformanceBudget() {
    Fixture f = MakeThreeNodeFixture();
    std::vector<Ray> rays;
    ViewpointMetricProfiler::GenerateRayGrid(f.camera, 64, 1.0f, rays, 0);
    std::vector<RayHit> hits(rays.size());
    ViewpointProfilerConfig cfg;

    const int kIterations = 150;
    const double elapsedMs = nosp::test::BestOfMs(g_perf ? nosp::test::kPerfRuns : 1, [&] {
        for (int i = 0; i < kIterations; ++i) {
            ViewpointMetrics m = ViewpointMetricProfiler::ProfileViewpoint(
                f.bvh, f.tris, rays, hits, cfg);
            (void)m;
        }
    });

    // perf-budget-tests-serial: asserted only under --perf (viewpoint_metric_profiler_perf).
    std::printf("performance-budget%s: 150 evaluations = %.2f ms (budget %.0f ms, asserted only under --perf)\n",
                g_perf ? " [best of 5]" : " [informational]", elapsedMs, kProfile150BudgetMs);
    if (g_perf) CHECK(elapsedMs < kProfile150BudgetMs);
}

} // namespace

int main(int argc, char** argv) {
    g_perf = nosp::test::HasPerfFlag(argc, argv);
    if (g_perf) {
        // viewpoint_metric_profiler_perf: timed section only (serial, LABELS perf).
        TestPerformanceBudget();
        std::printf("Checks: %d, Failures: %d (perf mode)\n", g_checks, g_failures);
        return g_failures == 0 ? 0 : 1;
    }
    std::printf("Running viewpoint-metric-profiler tests...\n");
    std::fflush(nullptr); // warm stdio before any allocation-counting test

    TestSingleLeafAnchor();
    TestHeadlessUnprojectAccuracy();
    TestJitterDeterminism();
    TestZeroAllocation();
    TestMetricDeterminism();
    TestAuxiliaryMetrics();
    TestRayCacheContract();
    TestPerformanceBudget();

    std::printf("Checks: %d, Failures: %d\n", g_checks, g_failures);
    return g_failures == 0 ? 0 : 1;
}
