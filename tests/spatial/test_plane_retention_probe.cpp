// Tests for nosp::spatial::PlaneRetentionProbe and its aggregation rules (plan
// plane-validity-radius-heatmap, Stage 3 rows G/U/N). Self-contained harness.

#include "nosp/camera/ViewpointMetricProfiler.hpp"
#include "nosp/spatial/OptimalSliceEvaluator.hpp"
#include "nosp/spatial/PlaneRetentionProbe.hpp"

#include "../NoAllocTestHarness.hpp"

#include <cmath>
#include <cstdint>
#include <cstdio>
#include <cstring>
#include <limits>
#include <stdexcept>
#include <vector>

using namespace nosp;
using namespace nosp::spatial;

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

#define CHECK_NEAR(a, b, tol)                                                        \
    do {                                                                             \
        ++g_checks;                                                                  \
        const double _va = (a), _vb = (b);                                           \
        if (std::abs(_va - _vb) > (tol)) {                                           \
            ++g_failures;                                                            \
            std::fprintf(stderr, "FAIL %s:%d: %s (=%g) !~ %s (=%g)\n",               \
                         __FILE__, __LINE__, #a, _va, #b, _vb);                      \
        }                                                                            \
    } while (0)

/// Deterministic random triangle soup inside the unit cube (LCG, no <random> dependence).
std::vector<Triangle> MakeSoup(std::uint32_t count, std::uint32_t seed) {
    std::uint32_t state = seed;
    const auto next = [&state]() {
        state = state * 1664525u + 1013904223u;
        return static_cast<float>(state >> 8) / static_cast<float>(1u << 24);  // [0, 1)
    };
    std::vector<Triangle> tris;
    tris.reserve(count);
    for (std::uint32_t i = 0; i < count; ++i) {
        const Vector3 c{ next() * 2.0f - 1.0f, next() * 2.0f - 1.0f, next() * 2.0f - 1.0f };
        const auto jitter = [&]() { return (next() - 0.5f) * 0.3f; };
        Triangle t{};
        t.v0 = { c.x + jitter(), c.y + jitter(), c.z + jitter() };
        t.v1 = { c.x + jitter(), c.y + jitter(), c.z + jitter() };
        t.v2 = { c.x + jitter(), c.y + jitter(), c.z + jitter() };
        tris.push_back(t);
    }
    return tris;
}

Camera3D MakeAnchor(Vector3 position, Vector3 target) {
    Camera3D cam{};
    cam.position = position;
    cam.target = target;
    cam.up = { 0.0f, 1.0f, 0.0f };
    cam.fovy = 45.0f;
    cam.projection = CAMERA_PERSPECTIVE;
    return cam;
}

/// Small grid and few view-depth steps keep the labeler fast enough for a unit test.
ProbeConfig FastConfig() {
    ProbeConfig cfg{};
    cfg.rayGridResolution = 16;
    cfg.viewDepthSteps = 0;
    return cfg;
}

RetentionSample MakeSample(camera::NeighborKind kind, std::uint8_t shell, float rho, bool pass,
                           bool flat = false) {
    RetentionSample s{};
    s.kind = kind;
    s.shell = shell;
    s.rho = flat ? std::numeric_limits<float>::quiet_NaN() : rho;
    s.flat = flat;
    s.pass = pass;
    return s;
}

// -----------------------------------------------------------------------------
// G: the probe reuses the labeler's scorer, so its numbers match the labeler exactly.
// -----------------------------------------------------------------------------
void TestScoreFixedPlaneBitIdentical() {
    const std::vector<Triangle> tris = MakeSoup(160, 7u);
    const BoundingBox bounds = OptimalSliceEvaluator::ComputeSceneBounds(tris);
    const ProbeConfig cfg = FastConfig();

    const Camera3D anchor = MakeAnchor({ 0.0f, 0.0f, 4.0f }, { 0.0f, 0.0f, 0.0f });
    std::vector<Ray> rays;
    camera::ViewpointMetricProfiler::GenerateRayGrid(anchor, cfg.rayGridResolution, cfg.aspectRatio, rays, 0);
    std::vector<RayHit> hits(rays.size());
    std::vector<std::uint32_t> indices(tris.size());
    BuildArena arena;
    arena.Reserve(static_cast<std::uint32_t>(tris.size()));

    const EvaluationResult labeled = OptimalSliceEvaluator::EvaluateViewpointWithCachedRays(
        tris, anchor, bounds, rays, hits, indices, arena, cfg);
    CHECK(labeled.bestSplit.valid);

    // Re-score the labeler's winning axis plane through the fixed-plane path.
    const SplitPlane plane = SplitPlane::AxisAligned(labeled.bestSplit.axis, bounds, labeled.bestSplit.offset);
    const auto score = OptimalSliceEvaluator::ScoreFixedPlane(tris, plane, rays, hits, indices, arena, cfg);
    CHECK(score.valid);
    CHECK(static_cast<float>(score.composite) == labeled.bestSplit.cost);
    CHECK(score.boxTests == labeled.bestSplit.boxTests);
    CHECK(score.triTests == labeled.bestSplit.triTests);
}

// -----------------------------------------------------------------------------
// G: the held plane is never re-derived; ProbeAnchor leaves it untouched.
// -----------------------------------------------------------------------------
void TestHeldPlaneIsWorldFixed() {
    const std::vector<Triangle> tris = MakeSoup(120, 11u);
    const BoundingBox bounds = OptimalSliceEvaluator::ComputeSceneBounds(tris);
    const SplitPlane held = SplitPlane::AxisAligned(1, bounds, 0.4f);
    const SplitPlane heldBefore = held;

    const ProbeConfig cfg = FastConfig();
    PlaneRetentionProbe probe(tris, cfg);
    const Camera3D anchor = MakeAnchor({ 0.0f, 0.0f, 4.0f }, { 0.0f, 0.0f, 0.0f });
    std::vector<RetentionSample> samples(camera::NeighborCount(cfg.neighborhood));
    ProbeScratch scratch;
    (void)probe.ProbeAnchor(anchor, held, { 0.0f, 0.0f, 0.0f }, 1.0f, 0u, samples, scratch);

    CHECK(std::memcmp(&held.normal, &heldBefore.normal, sizeof(Vector3)) == 0);
    CHECK(std::memcmp(&held.d, &heldBefore.d, sizeof(float)) == 0);
}

// -----------------------------------------------------------------------------
// U: at the anchor, noise jitter 0 uses the same rays as the labeler, so the
// labeler's own best plane has ρ = 1 (or is flat).
// -----------------------------------------------------------------------------
void TestRhoAtAnchorIsOne() {
    const std::vector<Triangle> tris = MakeSoup(160, 7u);
    const BoundingBox bounds = OptimalSliceEvaluator::ComputeSceneBounds(tris);
    const ProbeConfig cfg = FastConfig();

    const Camera3D anchor = MakeAnchor({ 0.0f, 0.0f, 4.0f }, { 0.0f, 0.0f, 0.0f });
    std::vector<Ray> rays;
    camera::ViewpointMetricProfiler::GenerateRayGrid(anchor, cfg.rayGridResolution, cfg.aspectRatio, rays, 0);
    std::vector<RayHit> hits(rays.size());
    std::vector<std::uint32_t> indices(tris.size());
    BuildArena arena;
    arena.Reserve(static_cast<std::uint32_t>(tris.size()));
    const EvaluationResult labeled = OptimalSliceEvaluator::EvaluateViewpointWithCachedRays(
        tris, anchor, bounds, rays, hits, indices, arena, cfg);
    const SplitPlane held = SplitPlane::AxisAligned(labeled.bestSplit.axis, bounds, labeled.bestSplit.offset);

    PlaneRetentionProbe probe(tris, cfg);
    std::vector<RetentionSample> samples(camera::NeighborCount(cfg.neighborhood));
    ProbeScratch scratch;
    const AnchorRetention ret = probe.ProbeAnchor(anchor, held, { 0.0f, 0.0f, 0.0f }, 1.0f, 3u, samples, scratch);

    CHECK(ret.anchorId == 3u);
    const RetentionSample& s0 = samples[0];  // noise jitter 0 at the anchor pose
    CHECK(s0.kind == camera::NeighborKind::Noise);
    CHECK(static_cast<float>(s0.cHeld) == static_cast<float>(s0.cOpt));
    if (!s0.flat) {
        CHECK_NEAR(s0.rho, 1.0, 1e-5);
    }
    CHECK(s0.pass);
    CHECK(std::isfinite(ret.noiseFloorRho));
}

// -----------------------------------------------------------------------------
// U: the probe fills one sample per written neighbor, and its aggregates are ordered.
// -----------------------------------------------------------------------------
void TestProbeRunProducesConsistentAggregates() {
    const std::vector<Triangle> tris = MakeSoup(120, 23u);
    const BoundingBox bounds = OptimalSliceEvaluator::ComputeSceneBounds(tris);
    const SplitPlane held = SplitPlane::AxisAligned(0, bounds, 0.5f);

    const ProbeConfig cfg = FastConfig();
    PlaneRetentionProbe probe(tris, cfg);
    const Camera3D anchor = MakeAnchor({ 0.0f, 0.0f, 4.0f }, { 0.0f, 0.0f, 0.0f });
    std::vector<RetentionSample> samples(camera::NeighborCount(cfg.neighborhood));
    ProbeScratch scratch;
    const AnchorRetention ret = probe.ProbeAnchor(anchor, held, { 0.0f, 0.0f, 0.0f }, 1.0f, 0u, samples, scratch);

    CHECK(ret.outOfViewCount == 0u);
    for (std::size_t k = 0; k < kProbePositionShells; ++k) {
        const float mn = ret.rhoMinPerShell[k];
        const float p10 = ret.rhoP10PerShell[k];
        const float med = ret.rhoMedianPerShell[k];
        if (std::isfinite(mn)) {
            CHECK(mn <= p10 + 1e-6f);
            CHECK(p10 <= med + 1e-6f);
        }
    }
    CHECK(ret.validRadius >= 0.0f);
    CHECK(ret.validRadius <= cfg.neighborhood.positionShells.back());
}

// -----------------------------------------------------------------------------
// Input validation: too-small sample span is refused.
// -----------------------------------------------------------------------------
void TestTooSmallSampleSpanThrows() {
    const std::vector<Triangle> tris = MakeSoup(40, 5u);
    const ProbeConfig cfg = FastConfig();
    PlaneRetentionProbe probe(tris, cfg);
    const Camera3D anchor = MakeAnchor({ 0.0f, 0.0f, 4.0f }, { 0.0f, 0.0f, 0.0f });
    std::vector<RetentionSample> tiny(3);
    ProbeScratch scratch;
    bool threw = false;
    try {
        (void)probe.ProbeAnchor(anchor, SplitPlane{}, { 0.0f, 0.0f, 0.0f }, 1.0f, 0u, tiny, scratch);
    } catch (const std::invalid_argument&) {
        threw = true;
    }
    CHECK(threw);
}

// -----------------------------------------------------------------------------
// heuristic-cache-validity-audit, adversarial: the probe holds a non-owning
// span and caches SAH + axis-candidate trees built over it. An in-place edit of
// the caller's triangles must make every entry REFUSE (throw), never measure
// stale trees against live geometry. Control: unchanged geometry scores fine.
// Red-proved 2026-10-14 against the pre-fix code: ScorePose returned a score
// after the mutation (see plan_heuristic_cache_validity_audit.md).
// -----------------------------------------------------------------------------
void TestMutatedGeometryIsRefused() {
    std::vector<Triangle> tris = MakeSoup(60, 31u);
    const ProbeConfig cfg = FastConfig();
    PlaneRetentionProbe probe(tris, cfg);
    const Camera3D anchor = MakeAnchor({ 0.0f, 0.0f, 4.0f }, { 0.0f, 0.0f, 0.0f });

    PoseScoreScratch poseScratch;
    bool controlThrew = false;
    try {
        (void)probe.ScorePose(anchor, poseScratch);
    } catch (const std::exception&) {
        controlThrew = true;
    }
    CHECK(!controlThrew);

    tris[7].v1.x += 0.25f;  // in-place edit through the caller's own storage

    auto refuses = [&](auto&& call) {
        try {
            call();
        } catch (const std::logic_error&) {
            return true;
        }
        return false;
    };
    CHECK(refuses([&] { (void)probe.ScorePose(anchor, poseScratch); }));
    std::vector<RetentionSample> samples(camera::NeighborCount(cfg.neighborhood));
    ProbeScratch scratch;
    const BoundingBox bounds = OptimalSliceEvaluator::ComputeSceneBounds(tris);
    const SplitPlane held = SplitPlane::AxisAligned(1, bounds, 0.4f);
    CHECK(refuses([&] {
        (void)probe.ProbeAnchor(anchor, held, { 0.0f, 0.0f, 0.0f }, 1.0f, 0u, samples, scratch);
    }));
    FlatBVH heldTree;
    CHECK(refuses([&] { (void)probe.BuildHeldTree(held, heldTree, poseScratch); }));

    tris[7].v1.x -= 0.25f;  // restoring the exact bytes makes the probe usable again
    CHECK(!refuses([&] { (void)probe.ScorePose(anchor, poseScratch); }));
}

// -----------------------------------------------------------------------------
// U: radius is the longest passing prefix. A later pass does not extend it.
// -----------------------------------------------------------------------------
void TestRadiusIsMonotonePrefix() {
    const ProbeConfig cfg = FastConfig();
    // Shells 0..7 with one neighbor each. Shell 4 fails, shell 5 passes again.
    std::vector<RetentionSample> samples;
    for (std::uint8_t k = 0; k < 8; ++k) {
        samples.push_back(MakeSample(camera::NeighborKind::Position, k, 0.99f, k != 4));
    }
    std::vector<float> ws;
    const AnchorRetention ret = AggregateAnchorRetention(0u, samples, 0u, cfg, ws);
    CHECK(ret.validRadius == cfg.neighborhood.positionShells[3]);  // 0.02
    CHECK(ret.validRadius != cfg.neighborhood.positionShells[5]);
}

void TestNegativeRhoReported() {
    const ProbeConfig cfg = FastConfig();
    std::vector<RetentionSample> samples{ MakeSample(camera::NeighborKind::Position, 0, -0.5f, false) };
    std::vector<float> ws;
    const AnchorRetention ret = AggregateAnchorRetention(0u, samples, 0u, cfg, ws);
    CHECK_NEAR(ret.rhoMinPerShell[0], -0.5, 1e-6);
    CHECK(ret.validRadius == 0.0f);
}

void TestFlatHandling() {
    const ProbeConfig cfg = FastConfig();
    std::vector<RetentionSample> samples{
        MakeSample(camera::NeighborKind::Position, 0, 0.0f, true, /*flat=*/true),
        MakeSample(camera::NeighborKind::Position, 0, 0.0f, true, /*flat=*/true),
    };
    std::vector<float> ws;
    const AnchorRetention ret = AggregateAnchorRetention(0u, samples, 0u, cfg, ws);
    CHECK(ret.flatCount == 2u);
    CHECK(std::isnan(ret.rhoMinPerShell[0]));
    CHECK(std::isnan(ret.rhoMedianPerShell[0]));
    // Flat neighbors that pass keep the shell passing.
    CHECK(ret.validRadius == cfg.neighborhood.positionShells[0]);
}

void TestNoiseLimitedFlag() {
    const ProbeConfig cfg = FastConfig();
    std::vector<float> ws;

    // Noise floor 0.99. First failure at shell 0 has ρ 0.985 (within floor − 0.01): noise-limited.
    std::vector<RetentionSample> near{
        MakeSample(camera::NeighborKind::Noise, 0, 0.99f, true),
        MakeSample(camera::NeighborKind::Noise, 0, 0.995f, true),
        MakeSample(camera::NeighborKind::Position, 0, 0.985f, false),
    };
    CHECK(AggregateAnchorRetention(0u, near, 0u, cfg, ws).noiseLimited);

    // Same floor, but the first failure is far below it: a real sensitivity.
    std::vector<RetentionSample> far{
        MakeSample(camera::NeighborKind::Noise, 0, 0.99f, true),
        MakeSample(camera::NeighborKind::Noise, 0, 0.995f, true),
        MakeSample(camera::NeighborKind::Position, 0, 0.5f, false),
    };
    CHECK(!AggregateAnchorRetention(0u, far, 0u, cfg, ws).noiseLimited);
}

// -----------------------------------------------------------------------------
// G: tree cache is bit-identical to the uncached labeler at 32 neighbors.
// -----------------------------------------------------------------------------
void TestTreeCacheBitIdentical() {
    const std::vector<Triangle> tris = MakeSoup(120, 19u);
    const BoundingBox bounds = OptimalSliceEvaluator::ComputeSceneBounds(tris);
    ProbeConfig cfg = FastConfig();
    cfg.neighborhood.directionsPerShell = 4; // 4 noise + 8*4 position = 36 neighbors >= 32
    PlaneRetentionProbe probe(tris, cfg);

    const Camera3D anchor = MakeAnchor({ 0.0f, 0.0f, 4.0f }, { 0.0f, 0.0f, 0.0f });
    const SplitPlane held = SplitPlane::AxisAligned(0, bounds, 0.5f);

    std::vector<RetentionSample> samples(camera::NeighborCount(cfg.neighborhood));
    ProbeScratch scratch;
    (void)probe.ProbeAnchor(anchor, held, { 0.0f, 0.0f, 0.0f }, 1.0f, 0u, samples, scratch);

    BuildArena arena;
    arena.Reserve(static_cast<std::uint32_t>(tris.size()));
    std::vector<Ray> rays;
    std::vector<RayHit> hits;
    std::vector<std::uint32_t> indices(tris.size());

    const std::uint32_t countToTest = std::min<std::uint32_t>(32u, static_cast<std::uint32_t>(scratch.neighbors.size()));
    CHECK(countToTest >= 32u);

    for (std::uint32_t i = 0; i < countToTest; ++i) {
        const auto& nb = scratch.neighbors[i];
        camera::ViewpointMetricProfiler::GenerateRayGrid(
            nb.camera, cfg.rayGridResolution, cfg.aspectRatio, rays, nb.rayJitterSeed);
        hits.resize(rays.size());

        const EvaluationResult uncached = OptimalSliceEvaluator::EvaluateViewpointWithCachedRays(
            tris, nb.camera, bounds, rays, hits, indices, arena, cfg);

        const auto& s = samples[i];
        CHECK(static_cast<float>(s.cSah) == uncached.sahCost);
        const float expectedOpt = uncached.bestSplit.valid ? uncached.bestSplit.cost : uncached.sahCost;
        CHECK(static_cast<float>(s.cOpt) == expectedOpt);
    }
}

// -----------------------------------------------------------------------------
// U (allocation guard): ProbeAnchor does not allocate heap memory on a warm scratch.
// -----------------------------------------------------------------------------
void TestProbeNoAlloc() {
    const std::vector<Triangle> tris = MakeSoup(80, 29u);
    const BoundingBox bounds = OptimalSliceEvaluator::ComputeSceneBounds(tris);
    ProbeConfig cfg = FastConfig();
    cfg.neighborhood.directionsPerShell = 4;
    PlaneRetentionProbe probe(tris, cfg);

    const Camera3D anchor1 = MakeAnchor({ 0.0f, 0.0f, 4.0f }, { 0.0f, 0.0f, 0.0f });
    const Camera3D anchor2 = MakeAnchor({ 0.0f, 4.0f, 0.0f }, { 0.0f, 0.0f, 0.0f });
    const SplitPlane held = SplitPlane::AxisAligned(0, bounds, 0.5f);

    std::vector<RetentionSample> samples(camera::NeighborCount(cfg.neighborhood));
    ProbeScratch scratch;
    (void)probe.ProbeAnchor(anchor1, held, { 0.0f, 0.0f, 0.0f }, 1.0f, 0u, samples, scratch);

    NOSP_EXPECT_NO_ALLOC({
        (void)probe.ProbeAnchor(anchor2, held, { 0.0f, 0.0f, 0.0f }, 1.0f, 1u, samples, scratch);
    });
}

// -----------------------------------------------------------------------------
// U: through ProbeAnchor, a huge epsilon makes every neighbor flat: flatCount equals
// the written neighbors, rho is NaN, and the flat pass rule applies.
// -----------------------------------------------------------------------------
void TestProbeFlatDecisionThroughProbeAnchor() {
    const std::vector<Triangle> tris = MakeSoup(120, 23u);
    const BoundingBox bounds = OptimalSliceEvaluator::ComputeSceneBounds(tris);
    const SplitPlane held = SplitPlane::AxisAligned(0, bounds, 0.5f);

    ProbeConfig cfg = FastConfig();
    cfg.epsilonFlat = 1.0f;  // headroom / SAH cost is always below 1, so every neighbor is flat
    PlaneRetentionProbe probe(tris, cfg);
    const Camera3D anchor = MakeAnchor({ 0.0f, 0.0f, 4.0f }, { 0.0f, 0.0f, 0.0f });
    std::vector<RetentionSample> samples(camera::NeighborCount(cfg.neighborhood));
    ProbeScratch scratch;
    const AnchorRetention ret = probe.ProbeAnchor(anchor, held, { 0.0f, 0.0f, 0.0f }, 1.0f, 0u, samples, scratch);

    const std::uint32_t written = camera::NeighborCount(cfg.neighborhood) - ret.outOfViewCount;
    CHECK(ret.flatCount == written);
    for (std::uint32_t i = 0; i < written; ++i) {
        CHECK(samples[i].flat);
        CHECK(std::isnan(samples[i].rho));
        // Flat pass rule: cHeld ≤ cOpt·(1+ε). With ε = 1 this allows up to 2× the optimum.
        CHECK(samples[i].pass == (samples[i].cHeld <= samples[i].cOpt * 2.0));
    }
}

// -----------------------------------------------------------------------------
// U: a held plane that every neighbor rejects (all triangles on one side) gives
// cHeld = +inf, rho = -inf, pass = false, and a zero validity radius.
// -----------------------------------------------------------------------------
void TestRejectedHeldPlaneFailsEverywhere() {
    const std::vector<Triangle> tris = MakeSoup(120, 23u);
    const BoundingBox bounds = OptimalSliceEvaluator::ComputeSceneBounds(tris);
    // Plane at x = max + 10: every triangle lies on the near side, so ValidateSplit rejects it.
    SplitPlane held;
    held.normal = { 1.0f, 0.0f, 0.0f };
    held.d = bounds.max.x + 10.0f;

    const ProbeConfig cfg = FastConfig();
    PlaneRetentionProbe probe(tris, cfg);
    const Camera3D anchor = MakeAnchor({ 0.0f, 0.0f, 4.0f }, { 0.0f, 0.0f, 0.0f });
    std::vector<RetentionSample> samples(camera::NeighborCount(cfg.neighborhood));
    ProbeScratch scratch;
    const AnchorRetention ret = probe.ProbeAnchor(anchor, held, { 0.0f, 0.0f, 0.0f }, 1.0f, 0u, samples, scratch);

    const std::uint32_t written = camera::NeighborCount(cfg.neighborhood) - ret.outOfViewCount;
    for (std::uint32_t i = 0; i < written; ++i) {
        CHECK(!samples[i].pass);
        CHECK(std::isinf(samples[i].cHeld) && samples[i].cHeld > 0.0);
    }
    CHECK(ret.validRadius == 0.0f);
}

// -----------------------------------------------------------------------------
// Phase 0 (plan onion-operational-inference-layer): ComputeRetentionVerdict is
// the one definition of flat / rho / pass shared by ProbeAnchor and ScorePose.
// -----------------------------------------------------------------------------
void TestRetentionVerdictRules() {
    constexpr double inf = std::numeric_limits<double>::infinity();
    const float eps = 0.005f;
    const float thr = 0.97f;

    // Non-flat: rho = (cSah - cHeld) / (cSah - cOpt).
    RetentionVerdict v = ComputeRetentionVerdict(80.0, 50.0, 100.0, eps, thr);
    CHECK(!v.flat);
    CHECK(v.cOpt == 50.0);
    CHECK_NEAR(v.rho, 0.4, 1e-6);
    CHECK(!v.pass);

    v = ComputeRetentionVerdict(50.0, 50.0, 100.0, eps, thr);
    CHECK_NEAR(v.rho, 1.0, 1e-6);
    CHECK(v.pass);

    // A rejected held plane (+inf) is -inf and fails.
    v = ComputeRetentionVerdict(inf, 50.0, 100.0, eps, thr);
    CHECK(std::isinf(v.rho) && v.rho < 0.0f);
    CHECK(!v.pass);

    // No optimum: cOpt collapses to cSah and the pose is flat.
    v = ComputeRetentionVerdict(100.0, inf, 100.0, eps, thr);
    CHECK(v.flat);
    CHECK(v.cOpt == 100.0);
    CHECK(std::isnan(v.rho));
    CHECK(v.pass);

    // Headroom below epsilon: flat, pass iff cHeld <= cOpt * (1 + eps).
    v = ComputeRetentionVerdict(99.9, 99.8, 100.0, eps, thr);
    CHECK(v.flat);
    CHECK(v.pass);
    v = ComputeRetentionVerdict(101.0, 99.8, 100.0, eps, thr);
    CHECK(v.flat);
    CHECK(!v.pass);
}

// -----------------------------------------------------------------------------
// Phase 0: ScorePose (unjittered grid) reproduces the uncached labeler exactly.
// -----------------------------------------------------------------------------
void TestScorePoseMatchesLabeler() {
    const std::vector<Triangle> tris = MakeSoup(160, 7u);
    const BoundingBox bounds = OptimalSliceEvaluator::ComputeSceneBounds(tris);
    for (const std::uint32_t vdSteps : { 0u, 4u }) {
        ProbeConfig cfg = FastConfig();
        cfg.viewDepthSteps = vdSteps;
        PlaneRetentionProbe probe(tris, cfg);
        PoseScoreScratch scratch;

        for (const Camera3D& cam : { MakeAnchor({ 0.0f, 0.0f, 4.0f }, { 0.0f, 0.0f, 0.0f }),
                                     MakeAnchor({ 2.5f, 1.5f, 2.0f }, { 0.1f, 0.0f, -0.1f }) }) {
            const PoseScore score = probe.ScorePose(cam, scratch);

            std::vector<Ray> rays;
            camera::ViewpointMetricProfiler::GenerateRayGrid(cam, cfg.rayGridResolution, cfg.aspectRatio, rays, 0);
            std::vector<RayHit> hits(rays.size());
            std::vector<std::uint32_t> indices(tris.size());
            BuildArena arena;
            arena.Reserve(static_cast<std::uint32_t>(tris.size()));
            const EvaluationResult labeled = OptimalSliceEvaluator::EvaluateViewpointWithCachedRays(
                tris, cam, bounds, rays, hits, indices, arena, cfg);

            CHECK(static_cast<float>(score.cSah) == labeled.sahCost);
            CHECK(score.noOptimum == !labeled.bestSplit.valid);
            if (labeled.bestSplit.valid) {
                CHECK(static_cast<float>(score.cOptRaw) == labeled.bestSplit.cost);
            }
            CHECK(scratch.rays.size() == rays.size());
        }
    }
}

// -----------------------------------------------------------------------------
// Phase 0: holding the oracle winner at its own pose gives rho = 1 (or flat) and
// passes. This is the "every-frame" gate's contract in the benchmark.
// -----------------------------------------------------------------------------
void TestScorePoseWinnerRetainsItself() {
    const std::vector<Triangle> tris = MakeSoup(160, 7u);
    const BoundingBox bounds = OptimalSliceEvaluator::ComputeSceneBounds(tris);
    for (const std::uint32_t vdSteps : { 0u, 4u }) {
        ProbeConfig cfg = FastConfig();
        cfg.viewDepthSteps = vdSteps;
        PlaneRetentionProbe probe(tris, cfg);
        PoseScoreScratch scratch;
        FlatBVH held;

        const Camera3D cam = MakeAnchor({ 2.5f, 1.5f, 2.0f }, { 0.0f, 0.0f, 0.0f });
        const PoseScore score = probe.ScorePose(cam, scratch);
        const SplitPlane plane = WinningPlaneFromScore(score, cam, bounds);
        CHECK(probe.BuildHeldTree(plane, held, scratch));
        const double cHeld = probe.TraceHeld(held, scratch.rays, scratch.hits);
        const RetentionVerdict v = ComputeRetentionVerdict(cHeld, score.cOptRaw, score.cSah,
                                                           cfg.epsilonFlat, cfg.retentionThreshold);
        CHECK(static_cast<float>(cHeld) == static_cast<float>(v.cOpt));
        if (!v.flat) {
            CHECK_NEAR(v.rho, 1.0, 1e-5);
        }
        CHECK(v.pass);
    }
}

// -----------------------------------------------------------------------------
// Phase 0: a degenerate held plane builds an empty tree that traces as +inf.
// -----------------------------------------------------------------------------
void TestBuildHeldTreeRejectsDegenerate() {
    const std::vector<Triangle> tris = MakeSoup(120, 23u);
    const BoundingBox bounds = OptimalSliceEvaluator::ComputeSceneBounds(tris);
    SplitPlane plane;
    plane.normal = { 1.0f, 0.0f, 0.0f };
    plane.d = bounds.max.x + 10.0f;

    const ProbeConfig cfg = FastConfig();
    PlaneRetentionProbe probe(tris, cfg);
    PoseScoreScratch scratch;
    (void)probe.ScorePose(MakeAnchor({ 0.0f, 0.0f, 4.0f }, { 0.0f, 0.0f, 0.0f }), scratch);
    FlatBVH held;
    CHECK(!probe.BuildHeldTree(plane, held, scratch));
    CHECK(held.nodes.empty());
    const double cHeld = probe.TraceHeld(held, scratch.rays, scratch.hits);
    CHECK(std::isinf(cHeld) && cHeld > 0.0);
}

// -----------------------------------------------------------------------------
// Phase 0 (allocation guard): a warm ScorePose + TraceHeld + BuildHeldTree
// replay step does not allocate.
// -----------------------------------------------------------------------------
void TestScorePoseNoAlloc() {
    const std::vector<Triangle> tris = MakeSoup(80, 29u);
    const BoundingBox bounds = OptimalSliceEvaluator::ComputeSceneBounds(tris);
    ProbeConfig cfg = FastConfig();
    cfg.viewDepthSteps = 4;
    PlaneRetentionProbe probe(tris, cfg);

    const Camera3D cam1 = MakeAnchor({ 0.0f, 0.0f, 4.0f }, { 0.0f, 0.0f, 0.0f });
    const Camera3D cam2 = MakeAnchor({ 0.0f, 4.0f, 0.5f }, { 0.0f, 0.0f, 0.0f });
    const SplitPlane plane = SplitPlane::AxisAligned(0, bounds, 0.5f);

    PoseScoreScratch scratch;
    FlatBVH held;
    (void)probe.ScorePose(cam1, scratch);
    (void)probe.BuildHeldTree(plane, held, scratch);
    (void)probe.TraceHeld(held, scratch.rays, scratch.hits);

    NOSP_EXPECT_NO_ALLOC({
        (void)probe.ScorePose(cam2, scratch);
        (void)probe.BuildHeldTree(plane, held, scratch);
        (void)probe.TraceHeld(held, scratch.rays, scratch.hits);
    });
}

} // namespace

int main() {
    nosp::test::WarmUpAllocator();
    nosp::test::ResetAllocCounters();

    TestScoreFixedPlaneBitIdentical();
    TestHeldPlaneIsWorldFixed();
    TestRhoAtAnchorIsOne();
    TestProbeRunProducesConsistentAggregates();
    TestTooSmallSampleSpanThrows();
    TestMutatedGeometryIsRefused();
    TestRadiusIsMonotonePrefix();
    TestNegativeRhoReported();
    TestFlatHandling();
    TestNoiseLimitedFlag();
    TestProbeFlatDecisionThroughProbeAnchor();
    TestRejectedHeldPlaneFailsEverywhere();
    TestTreeCacheBitIdentical();
    TestProbeNoAlloc();
    TestRetentionVerdictRules();
    TestScorePoseMatchesLabeler();
    TestScorePoseWinnerRetainsItself();
    TestBuildHeldTreeRejectsDegenerate();
    TestScorePoseNoAlloc();

    std::printf("%d/%d checks passed\n", g_checks - g_failures, g_checks);
    const int allocFailures = nosp::test::GetFailureCount();
    return (g_failures == 0 && allocFailures == 0) ? 0 : 1;
}
