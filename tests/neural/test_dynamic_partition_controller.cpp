// Tests for nosp::neural::DynamicPartitionController —
// .ignore/implementation/plan_dynamic_partition_controller.md (stages 1-2:
// tensor decoding/clamping, Model1/Model2/baseline toggling, child AABB
// rebuilding, renderer-facing state).
//
// Self-contained house CHECK harness (pattern: tests/camera/
// test_viewpoint_metric_profiler.cpp for the CHECK macro + process-wide
// operator new allocation counter, tests/spatial/
// test_baseline_static_partitioner.cpp for the fixed-seed mt19937 scene
// generator), own main(), exit 0/1, no GoogleTest.
//
// The suite NEVER touches ONNX Runtime: every backend is a stub deriving
// nosp::neural::SplitPredictor, so it links only the controller,
// SplitConstrainedBuilder, MeshSplitter, TraversalKernel and
// PoseTensorEncoder (CMake target nosp_dynamic_partition_tests, built
// WITHOUT NOSP_ENABLE_ONNXRUNTIME — the controller must degrade to SAH in
// that configuration, which the fallback tests prove). No raylib/raymath
// FUNCTION is called: Camera3D values are plain aggregates and every piece
// of math (orbit pivots, centroids, bounds folds) is local.

#include "nosp/neural/DynamicPartitionController.hpp"
#include "nosp/neural/PredictionCache.hpp"
#include "nosp/neural/InferenceCache.hpp"
#include "../NoAllocTestHarness.hpp"
#include "nosp/spatial/MeshSplitter.hpp"
#include "nosp/spatial/SplitConstrainedBuilder.hpp"
#include "nosp/spatial/TraversalKernel.hpp"

#include <array>
#include <cmath>
#include <cstddef>
#include <cstdint>
#include <cstdio>
#include <cstdlib>
#include <cstring>
#include <iterator>
#include <new>
#include <random>
#include <stdexcept>
#include <string>
#include <vector>

using nosp::neural::DynamicPartitionController;
using nosp::neural::ModelSource;
using nosp::neural::SplitPrediction;
using nosp::neural::SplitPredictor;
using nosp::spatial::BuildArena;
using nosp::spatial::BvhNode;
using nosp::spatial::FlatBVH;
using nosp::spatial::SplitConstrainedBuilder;
using nosp::spatial::SplitPlane;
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

// ---- process-wide heap allocation counter -----------------------------------
// Provided by the shared harness (tests/NoAllocTestHarness.hpp). Its aligned
// operator new/delete overloads are load-bearing here: BvhNode is alignas(32),
// so vector<BvhNode> allocations go through operator new(size, align_val_t) —
// without them the counter would silently miss exactly the node-buffer copy the
// zero-allocation test is supposed to account for.
using nosp::test::g_allocCount;

// --- local math (headless: no raylib/raymath functions) ----------------------

Camera3D MakeCamera(float px, float py, float pz, float tx, float ty, float tz) {
    Camera3D c{};
    c.position = { px, py, pz };
    c.target = { tx, ty, tz };
    c.up = { 0.0f, 1.0f, 0.0f };
    c.fovy = 50.0f;
    c.projection = CAMERA_PERSPECTIVE;
    return c;
}

/// Triangle centroid with the SAME double fold as MeshSplitter /
/// SplitConstrainedBuilder — classification expectations below are only
/// meaningful against the builder's exact predicate.
Vector3 Centroid(const Triangle& t) {
    const double x = (double(t.v0.x) + double(t.v1.x) + double(t.v2.x)) / 3.0;
    const double y = (double(t.v0.y) + double(t.v1.y) + double(t.v2.y)) / 3.0;
    const double z = (double(t.v0.z) + double(t.v1.z) + double(t.v2.z)) / 3.0;
    return { float(x), float(y), float(z) };
}

// --- deterministic scene (fixed literal seed, mt19937 house pattern) ---------
//
// Triangles are built AROUND a uniformly distributed centroid c (vertices
// c+(h,0,0), c+(0,h,0), c+(-h,-h,0) — exact centroid c, non-zero area), so
// centroids stay uniform over [-10,10]^3. That matters: the clamp test forces
// a root at t = 0.95, and a scene whose centroids pile up in the middle would
// leave the 5% tail empty and degenerate the forced root.
std::vector<Triangle> MakeScene(unsigned seed, int count) {
    std::mt19937 rng(seed);
    std::uniform_real_distribution<float> pos(-10.0f, 10.0f);
    std::uniform_real_distribution<float> sz(0.3f, 1.0f);
    std::vector<Triangle> tris(static_cast<std::size_t>(count));
    for (Triangle& t : tris) {
        const float cx = pos(rng), cy = pos(rng), cz = pos(rng);
        const float h = 0.5f * sz(rng);
        t.v0 = { cx + h, cy, cz };
        t.v1 = { cx, cy + h, cz };
        t.v2 = { cx - h, cy - h, cz };
    }
    return tris;
}

/// Tight AABB over finite vertices with the SAME v0,v1,v2 fold order as
/// DynamicPartitionController::ComputeTriangleBounds — must stay in lockstep
/// with it, since the golden test compares plane `d` bits against it.
bool TriangleBounds(const std::vector<Triangle>& tris, BoundingBox& out) {
    out.min = { 0.0f, 0.0f, 0.0f };
    out.max = { 0.0f, 0.0f, 0.0f };
    bool seen = false;
    auto grow = [&out, &seen](const Vector3& v) {
        if (!std::isfinite(v.x) || !std::isfinite(v.y) || !std::isfinite(v.z)) return;
        if (!seen) {
            out.min = v;
            out.max = v;
            seen = true;
            return;
        }
        if (v.x < out.min.x) out.min.x = v.x;
        if (v.x > out.max.x) out.max.x = v.x;
        if (v.y < out.min.y) out.min.y = v.y;
        if (v.y > out.max.y) out.max.y = v.y;
        if (v.z < out.min.z) out.min.z = v.z;
        if (v.z > out.max.z) out.max.z = v.z;
    };
    for (const Triangle& t : tris) {
        grow(t.v0);
        grow(t.v1);
        grow(t.v2);
    }
    return seen;
}

// --- stub predictors (the whole ONNX seam exercised without ONNX) ------------

struct StubPredictor : SplitPredictor {
    int axis = 1;
    float offset = 0.5f;
    bool valid = true;
    bool throwOnPredict = false;
    int calls = 0;
    // Default margin: softmax top-1 minus top-2 of these logits = 0.2079.
    std::array<float, 3> logits{ 0.25f, 0.75f, -0.5f };

    bool Predict(std::span<const float> features, SplitPrediction& out) override {
        ++calls;
        if (throwOnPredict) throw std::runtime_error("stub predictor failure");
        out.axis = axis;
        out.offset = offset;
        out.valid = valid;
        out.axisLogits = logits;
        out.axisLogitCount = 3;
        (void)features;
        return valid;
    }

    const char* Name() const noexcept override { return "stub"; }
};

// --- shared config -----------------------------------------------------------

DynamicPartitionController::Config MakeConfig() {
    DynamicPartitionController::Config cfg;
    cfg.bounds = { { 0.0f, 0.0f, 0.0f }, 12.0f };
    // 0.5 world units at the scene radius of 12, expressed in scene radii.
    cfg.maxPositionDeltaR = 0.5f / 12.0f;
    cfg.maxDirectionAngleDeg = 5.0f;
    cfg.featureMode = DynamicPartitionController::FeatureMode::Fourier28;
    // cfg.build left at defaults (leafSize 4, binCount 16, maxDepth 48,
    // Ct 1.0, Ci 1.2) — the fallback-equality tests reuse cfg.build verbatim.
    return cfg;
}

// --- tree comparison / traversal ---------------------------------------------

bool BoxEq(const BoundingBox& a, const BoundingBox& b) {
    return a.min.x == b.min.x && a.min.y == b.min.y && a.min.z == b.min.z &&
           a.max.x == b.max.x && a.max.y == b.max.y && a.max.z == b.max.z;
}

bool SameNode(const BvhNode& a, const BvhNode& b) {
    return BoxEq(a.box, b.box) && a.leftOrFirst == b.leftOrFirst && a.count == b.count &&
           a.axis == b.axis;
}

bool SameTree(const FlatBVH& a, const FlatBVH& b) {
    if (a.nodes.size() != b.nodes.size()) return false;
    if (a.primIndices != b.primIndices) return false;
    for (std::size_t i = 0; i < a.nodes.size(); ++i) {
        if (!SameNode(a.nodes[i], b.nodes[i])) return false;
    }
    return true;
}

/// Every primitive reachable under `idx` (leaf ranges of the flattened tree).
void CollectPrims(const FlatBVH& tree, std::uint32_t idx, std::vector<std::uint32_t>& out) {
    if (idx >= tree.nodes.size()) return;
    const BvhNode& n = tree.nodes[idx];
    if (n.count > 0) {
        for (std::uint16_t k = 0; k < n.count; ++k) {
            const std::size_t pi = std::size_t(n.leftOrFirst) + k;
            if (pi < tree.primIndices.size()) out.push_back(tree.primIndices[pi]);
        }
    } else {
        CollectPrims(tree, n.leftOrFirst, out);
        CollectPrims(tree, n.leftOrFirst + 1, out);
    }
}

// ---------------------------------------------------------------------------
// 1 — golden path: valid stub prediction drives the FORCED root split.
//     The root-split check is a direct argument, not a field echo: every
//     primitive in the left subtree must classify h >= 0 and every primitive
//     in the right subtree h < 0 under the requested plane (the same centroid
//     predicate MeshSplitter::ClassifyTriangles partitions with), and the
//     left-subtree size must equal the total h >= 0 count of the input.
// ---------------------------------------------------------------------------
void TestGoldenPath() {
    const std::vector<Triangle> tris = MakeScene(20260101u, 512);
    const Camera3D cam = MakeCamera(0.0f, 4.0f, 12.0f, 0.0f, 0.0f, 0.0f);

    StubPredictor stub;
    stub.axis = 1;
    stub.offset = 0.6f;

    DynamicPartitionController ctrl(MakeConfig());
    ctrl.SetPredictor(&stub);
    CHECK(ctrl.FeatureDim() == 28u); // Fourier28 mode matches kFourierFeatureDim

    const bool usedNeural = ctrl.Refit(tris, cam);
    CHECK(usedNeural == true);
    CHECK(stub.calls == 1);

    const DynamicPartitionController::ControllerStats& st = ctrl.Stats();
    CHECK(st.refitCount == 1);
    CHECK(st.neuralRefitCount == 1);
    CHECK(st.sahFallbackCount == 0);
    CHECK(st.clampCount == 0);                 // 0.6 is already in [0.05, 0.95]
    CHECK(st.rejectedPredictionCount == 0);
    CHECK(st.lastInferenceLatencyMs >= 0.0f);
    CHECK(st.refitCount == st.neuralRefitCount + st.sahFallbackCount);
    CHECK(ctrl.LastError()[0] == '\0');

    // Requested axis reaches LastSplit() as an axis-aligned +Y plane.
    const SplitPlane& plane = ctrl.LastSplit();
    CHECK(plane.normal.x == 0.0f && plane.normal.y == 1.0f && plane.normal.z == 0.0f);

    // The plane itself: d must equal AxisAligned(axis, triangleBounds, offset)
    // bit-for-bit (identical fold + identical factory on both sides).
    BoundingBox triBox{};
    CHECK(TriangleBounds(tris, triBox));
    const SplitPlane expected = SplitPlane::AxisAligned(1, triBox, 0.6f);
    CHECK(plane.d == expected.d);

    // Root actually split (internal node), and its box is the tight set box.
    const FlatBVH& tree = ctrl.CurrentTree();
    CHECK(!tree.nodes.empty());
    const BvhNode& root = tree.nodes[0];
    CHECK(root.count == 0);
    CHECK(BoxEq(root.box, triBox));

    // Direct argument: the root separates exactly the h >= 0 set from the
    // h < 0 set. Slot order follows the kernel's near-first contract
    // (forced-root-child-order, 2026-10-06): the LEFT slot holds the side that
    // is LOWER along the ordering axis -- for this +Y normal the h < 0 set --
    // so forced-root costs are measured with the same child ordering as SAH.
    std::vector<std::uint32_t> leftPrims, rightPrims;
    CollectPrims(tree, root.leftOrFirst, leftPrims);
    CollectPrims(tree, root.leftOrFirst + 1, rightPrims);

    std::size_t expectedNonNeg = 0;
    for (const Triangle& t : tris) {
        if (expected.SignedDistance(Centroid(t)) >= 0.0f) ++expectedNonNeg;
    }
    bool leftAllNeg = true;
    for (std::uint32_t idx : leftPrims) {
        if (!(expected.SignedDistance(Centroid(tris[idx])) < 0.0f)) leftAllNeg = false;
    }
    bool rightAllNonNeg = true;
    for (std::uint32_t idx : rightPrims) {
        if (!(expected.SignedDistance(Centroid(tris[idx])) >= 0.0f)) rightAllNonNeg = false;
    }
    CHECK(leftAllNeg);
    CHECK(rightAllNonNeg);
    CHECK(rightPrims.size() == expectedNonNeg);
    CHECK(leftPrims.size() + rightPrims.size() == tris.size());
    CHECK(leftPrims.size() > 0 && rightPrims.size() > 0);
    CHECK(root.axis == 1); // supplementary hint only — the separation above is the proof

    // Published child boxes are exactly RebuildChildBounds(triBox, plane).
    CHECK(ctrl.ChildBounds().size() == 2u);
    BoundingBox c0{}, c1{};
    DynamicPartitionController::RebuildChildBounds(triBox, plane, c0, c1);
    CHECK(BoxEq(ctrl.ChildBounds()[0], c0));
    CHECK(BoxEq(ctrl.ChildBounds()[1], c1));

    CHECK(ctrl.Bounds().radius == 12.0f);

    // Base12 mode reports the encoder's 12-D width and still refits.
    DynamicPartitionController::Config baseCfg = MakeConfig();
    baseCfg.featureMode = DynamicPartitionController::FeatureMode::Base12;
    StubPredictor stub12;
    DynamicPartitionController base(baseCfg);
    base.SetPredictor(&stub12);
    CHECK(base.FeatureDim() == 12u);
    CHECK(base.Refit(tris, cam) == true);
    CHECK(base.Stats().neuralRefitCount == 1);

    std::printf("golden-path: forced root splits %zu/%zu prims on the requested "
                "plane, d bit-exact (PASS)\n", leftPrims.size(), rightPrims.size());
}

// ---------------------------------------------------------------------------
// 2 — offset clamping (plan stage 1, item 1): offset 5.0 clamps to EXACTLY
//     0.95 (Config::kMaxOffset), -3 clamps to EXACTLY 0.05 (kMinOffset),
//     clampCount increments once per clamped prediction. The clamped value is
//     asserted through LastSplit().d == AxisAligned(axis, triBox, 0.95f / 0.05f)
//     — the same factory with the clamped offset, compared bit-for-bit.
// ---------------------------------------------------------------------------
void TestOffsetClamping() {
    const std::vector<Triangle> tris = MakeScene(20260102u, 512);
    const Camera3D cam = MakeCamera(0.0f, 4.0f, 12.0f, 0.0f, 0.0f, 0.0f);
    BoundingBox triBox{};
    CHECK(TriangleBounds(tris, triBox));

    // offset 5.0 -> 0.95 on axis 1.
    {
        StubPredictor stub;
        stub.axis = 1;
        stub.offset = 5.0f;
        DynamicPartitionController ctrl(MakeConfig());
        ctrl.SetPredictor(&stub);
        CHECK(ctrl.Refit(tris, cam) == true);
        CHECK(ctrl.Stats().clampCount == 1);
        CHECK(ctrl.Stats().neuralRefitCount == 1);
        const SplitPlane expected = SplitPlane::AxisAligned(1, triBox, 0.95f);
        CHECK(ctrl.LastSplit().d == expected.d);
        // The 95% tail of 512 uniform centroids is ~26 triangles: the forced
        // root must still be a real split, not the degenerate-leaf fallback.
        CHECK(ctrl.CurrentTree().nodes[0].count == 0);
    }

    // offset -3 -> 0.05 on axis 2.
    {
        StubPredictor stub;
        stub.axis = 2;
        stub.offset = -3.0f;
        DynamicPartitionController ctrl(MakeConfig());
        ctrl.SetPredictor(&stub);
        CHECK(ctrl.Refit(tris, cam) == true);
        CHECK(ctrl.Stats().clampCount == 1);
        const SplitPlane expected = SplitPlane::AxisAligned(2, triBox, 0.05f);
        CHECK(ctrl.LastSplit().d == expected.d);
        CHECK(ctrl.CurrentTree().nodes[0].count == 0);
        CHECK(ctrl.LastError()[0] == '\0'); // clamping is not an error
    }

    std::printf("offset-clamping: 5.0 -> 0.95, -3 -> 0.05 (bit-exact d), "
                "clampCount 1 each (PASS)\n");
}

// ---------------------------------------------------------------------------
// 3 — fallback matrix: valid=false, NaN offset, axis out of range, a
//     THROWING predictor, and SetPredictor(nullptr) each produce a false
//     return, +1 sahFallbackCount, no escaping exception, and a tree that is
//     element-wise identical (nodes, per-node boxes, primIndices) to a direct
//     SplitConstrainedBuilder::BuildDefaultSAH on the same input.
// ---------------------------------------------------------------------------
void TestFallbacks() {
    const std::vector<Triangle> tris = MakeScene(20260103u, 256);
    const Camera3D cam = MakeCamera(0.0f, 4.0f, 12.0f, 0.0f, 0.0f, 0.0f);
    const DynamicPartitionController::Config cfg = MakeConfig();

    BuildArena directArena;
    const FlatBVH expectedSah = SplitConstrainedBuilder::BuildDefaultSAH(tris, cfg.build,
                                                                         directArena);
    CHECK(!expectedSah.nodes.empty());

    // One full acceptance pass over a freshly constructed controller.
    auto checkSahFallback = [&](DynamicPartitionController& ctrl, const char* what,
                                bool expectRejected, bool expectError) {
        const bool usedNeural = ctrl.Refit(tris, cam);
        CHECK(usedNeural == false);
        const DynamicPartitionController::ControllerStats& st = ctrl.Stats();
        CHECK(st.sahFallbackCount == 1);
        CHECK(st.neuralRefitCount == 0);
        CHECK(st.refitCount == 1);
        CHECK(st.rejectedPredictionCount == (expectRejected ? 1ull : 0ull));
        CHECK(st.clampCount == 0);
        if (expectError) {
            CHECK(ctrl.LastError()[0] != '\0');
        } else {
            CHECK(ctrl.LastError()[0] == '\0'); // missing predictor: configuration, not error
        }
        CHECK(SameTree(ctrl.CurrentTree(), expectedSah));
        std::printf("fallback[%s]: false return, sah=1, tree == direct SAH (PASS)\n", what);
    };

    { // (a) valid == false
        StubPredictor stub;
        stub.valid = false;
        DynamicPartitionController ctrl(cfg);
        ctrl.SetPredictor(&stub);
        checkSahFallback(ctrl, "valid=false", true, true);
        CHECK(stub.calls == 1);
    }
    { // (b) NaN offset — rejected before any clamping (clampCount stays 0)
        StubPredictor stub;
        stub.offset = std::nanf("");
        DynamicPartitionController ctrl(cfg);
        ctrl.SetPredictor(&stub);
        checkSahFallback(ctrl, "NaN offset", true, true);
        CHECK(std::strstr(ctrl.LastError(), "non-finite") != nullptr);
    }
    { // (c) axis 9 with offset 5.0 — structural rejection precedes the offset
      //     clamp, so the 5.0 never gets counted as clamped.
        StubPredictor stub;
        stub.axis = 9;
        stub.offset = 5.0f;
        DynamicPartitionController ctrl(cfg);
        ctrl.SetPredictor(&stub);
        checkSahFallback(ctrl, "axis=9 (out of range)", true, true);
        CHECK(stub.calls == 1);
        CHECK(std::strstr(ctrl.LastError(), "out of [0, 2]") != nullptr);
    }
    { // (d) throwing predictor — exception must be caught inside Refit
        StubPredictor stub;
        stub.throwOnPredict = true;
        DynamicPartitionController ctrl(cfg);
        ctrl.SetPredictor(&stub);
        checkSahFallback(ctrl, "throwing predictor", true, true);
        CHECK(std::strstr(ctrl.LastError(), "threw") != nullptr);
        CHECK(stub.calls == 1);
    }
    { // (e) SetPredictor(nullptr) — Model 1 selected, slot empty -> SAH only
        DynamicPartitionController ctrl(cfg);
        ctrl.SetPredictor(nullptr);
        checkSahFallback(ctrl, "SetPredictor(nullptr)", false, false);
    }
}

// ---------------------------------------------------------------------------
// 4 — ShouldRefit thresholds: fresh -> true; identical camera right after a
//     refit -> false; move below maxPositionDeltaR (0.5 world units) -> false; above ->
//     true; pure in-place pivot above maxDirectionAngleDeg (5 deg) -> true.
// ---------------------------------------------------------------------------
void TestRefitThresholds() {
    const std::vector<Triangle> tris = MakeScene(20260104u, 128);
    DynamicPartitionController ctrl(MakeConfig());
    StubPredictor stub;
    ctrl.SetPredictor(&stub);

    const Camera3D camA = MakeCamera(0.0f, 0.0f, 10.0f, 0.0f, 0.0f, 0.0f);
    CHECK(ctrl.ShouldRefit(camA) == true); // nothing built yet

    CHECK(ctrl.Refit(tris, camA) == true);
    CHECK(ctrl.ShouldRefit(camA) == false); // identical camera, no rebuild needed

    Camera3D camB = camA;
    camB.position.x += 0.1f; // 0.1 < 0.5, direction pivot ~0.57 deg < 5 deg
    CHECK(ctrl.ShouldRefit(camB) == false);

    Camera3D camC = camA;
    camC.position.x += 2.0f; // 2.0 > 0.5
    CHECK(ctrl.ShouldRefit(camC) == true);

    // Pure rotation: position unchanged, direction pivoted 30 deg > 5 deg.
    // view direction (0,0,-1) rotated around +Y by 30 deg = (sin30, 0, -cos30);
    // target = position + 10 * direction.
    Camera3D camD = camA;
    const double rad = 30.0 * 3.14159265358979323846 / 180.0;
    const Vector3 dirD = { float(std::sin(rad)), 0.0f, float(-std::cos(rad)) };
    camD.target = { camA.position.x + 10.0f * dirD.x, camA.position.y,
                    camA.position.z + 10.0f * dirD.z };
    CHECK(camD.position.x == camA.position.x && camD.position.y == camA.position.y &&
          camD.position.z == camA.position.z); // position really is unchanged
    CHECK(ctrl.ShouldRefit(camD) == true);

    // Degenerate direction (target == position) cannot be compared -> refit.
    Camera3D camE = camA;
    camE.target = camE.position;
    CHECK(ctrl.ShouldRefit(camE) == true);

    std::printf("refit-thresholds: fresh/idle/small/big/pivot/degenerate gate (PASS)\n");
}

// heuristic-cache-validity-audit: the refit gate is camera-only, so a geometry
// change under a stationary camera needs the explicit InvalidateRefit() hook.
// Control first: with no hook call the gate stays closed (the documented
// camera-only contract); after the hook it opens exactly once, and the next
// Refit closes it again.
void TestGeometryChangeInvalidatesGate() {
    const std::vector<Triangle> sceneA = MakeScene(20260104u, 128);
    const std::vector<Triangle> sceneB = MakeScene(20261014u, 128);
    DynamicPartitionController ctrl(MakeConfig());
    StubPredictor stub;
    ctrl.SetPredictor(&stub);

    const Camera3D cam = MakeCamera(0.0f, 0.0f, 10.0f, 0.0f, 0.0f, 0.0f);
    CHECK(ctrl.Refit(sceneA, cam) == true);
    CHECK(ctrl.ShouldRefit(cam) == false);   // control: camera-only gate is closed

    ctrl.InvalidateRefit();                   // geometry changed: sceneA -> sceneB
    CHECK(ctrl.ShouldRefit(cam) == true);
    CHECK(ctrl.Refit(sceneB, cam) == true);
    CHECK(ctrl.ShouldRefit(cam) == false);

    // Geometry pin (geometry-pins-for-staleness-blind-spot): the published
    // child boxes must be derived from sceneB, not left over from sceneA. The
    // gate checks above are structural and would pass on a stale tree.
    // Non-vacuity, 2026-10-14: deriving c0/c1 from boxA (the stale scene)
    // instead failed both BoxEq checks below (Checks: 222, Failures: 2).
    BoundingBox boxA{}, boxB{};
    CHECK(TriangleBounds(sceneA, boxA));
    CHECK(TriangleBounds(sceneB, boxB));
    CHECK(!BoxEq(boxA, boxB));                // control: the two scenes really differ
    BoundingBox c0{}, c1{};
    DynamicPartitionController::RebuildChildBounds(boxB, ctrl.LastSplit(), c0, c1);
    CHECK(BoxEq(ctrl.ChildBounds()[0], c0));
    CHECK(BoxEq(ctrl.ChildBounds()[1], c1));
    std::printf("geometry-invalidation: InvalidateRefit opens the gate once (PASS)\n");
}

// ---------------------------------------------------------------------------
// 5 — runtime switching (plan stage 1, item 2): baseline selected ignores an
//     installed predictor entirely (its call count does not move), Model 1
//     and Model 2 run their own installed predictors, and the counters
//     prove which path each Refit took. Invariant refit == neural + sah holds.
// ---------------------------------------------------------------------------
void TestRuntimeSwitching() {
    const std::vector<Triangle> tris = MakeScene(20260105u, 256);
    const Camera3D cam = MakeCamera(0.0f, 4.0f, 12.0f, 0.0f, 0.0f, 0.0f);

    StubPredictor stub1;
    stub1.axis = 1;
    stub1.offset = 0.55f;
    StubPredictor stub2;
    stub2.axis = 0;
    stub2.offset = 0.30f;

    DynamicPartitionController ctrl(MakeConfig());
    CHECK(ctrl.ModelSource() == ModelSource::Model1); // default
    ctrl.SetPredictor(&stub1); // default source -> Model 1 slot

    CHECK(ctrl.Refit(tris, cam) == true); // neural via Model 1
    CHECK(stub1.calls == 1);

    ctrl.SetModelSource(ModelSource::BaselineSAH);
    CHECK(ctrl.Refit(tris, cam) == false); // SAH despite the installed predictor
    CHECK(stub1.calls == 1);               // baseline never consulted it

    ctrl.SetModelSource(ModelSource::Model1);
    CHECK(ctrl.Refit(tris, cam) == true); // back to Model 1
    CHECK(stub1.calls == 2);

    // Model 2 gets its own slot (install while Model 2 is selected) and stays
    // independent of Model 1 across further toggles.
    ctrl.SetModelSource(ModelSource::Model2);
    ctrl.SetPredictor(&stub2);
    CHECK(ctrl.Refit(tris, cam) == true);
    CHECK(stub2.calls == 1);
    CHECK(stub1.calls == 2);

    ctrl.SetModelSource(ModelSource::Model1);
    CHECK(ctrl.Refit(tris, cam) == true);
    CHECK(stub1.calls == 3);
    CHECK(stub2.calls == 1);

    ctrl.SetModelSource(ModelSource::BaselineSAH);
    CHECK(ctrl.Refit(tris, cam) == false);

    const DynamicPartitionController::ControllerStats& st = ctrl.Stats();
    CHECK(st.refitCount == 6);
    CHECK(st.neuralRefitCount == 4);
    CHECK(st.sahFallbackCount == 2);
    CHECK(st.refitCount == st.neuralRefitCount + st.sahFallbackCount);

    std::printf("runtime-switching: Model1/baseline/Model2 toggles, counts "
                "prove each path (refit=4+2) (PASS)\n");
}

// ---------------------------------------------------------------------------
// 6 — RebuildChildBounds: for a known parent box and known axis-aligned
//     splits the two children PARTITION the parent — cut sits at d, both
//     children inherit the parent extents on the non-split axes, union
//     covers the parent exactly, neither child leaves it. Oriented normals
//     and out-of-range d degrade to the documented conservative answers.
// ---------------------------------------------------------------------------
void TestChildBounds() {
    BoundingBox parent;
    parent.min = { 0.0f, 0.0f, 0.0f };
    parent.max = { 8.0f, 6.0f, 4.0f };

    // axis 0, t = 0.25 -> d = 2.
    {
        const SplitPlane plane = SplitPlane::AxisAligned(0, parent, 0.25f);
        CHECK(plane.d == 2.0f);
        BoundingBox c0{}, c1{};
        DynamicPartitionController::RebuildChildBounds(parent, plane, c0, c1);
        CHECK(c0.min.x == 2.0f && c0.min.y == 0.0f && c0.min.z == 0.0f);
        CHECK(c0.max.x == 8.0f && c0.max.y == 6.0f && c0.max.z == 4.0f);
        CHECK(c1.min.x == 0.0f && c1.min.y == 0.0f && c1.min.z == 0.0f);
        CHECK(c1.max.x == 2.0f && c1.max.y == 6.0f && c1.max.z == 4.0f);
    }
    // axis 1, t = 0.5 -> d = 3.
    {
        const SplitPlane plane = SplitPlane::AxisAligned(1, parent, 0.5f);
        CHECK(plane.d == 3.0f);
        BoundingBox c0{}, c1{};
        DynamicPartitionController::RebuildChildBounds(parent, plane, c0, c1);
        CHECK(c0.min.x == 0.0f && c0.min.y == 3.0f && c0.min.z == 0.0f);
        CHECK(c0.max.x == 8.0f && c0.max.y == 6.0f && c0.max.z == 4.0f);
        CHECK(c1.min.x == 0.0f && c1.min.y == 0.0f && c1.min.z == 0.0f);
        CHECK(c1.max.x == 8.0f && c1.max.y == 3.0f && c1.max.z == 4.0f);
    }
    // axis 2, t = 0.75 -> d = 3.
    {
        const SplitPlane plane = SplitPlane::AxisAligned(2, parent, 0.75f);
        CHECK(plane.d == 3.0f);
        BoundingBox c0{}, c1{};
        DynamicPartitionController::RebuildChildBounds(parent, plane, c0, c1);
        CHECK(c0.min.x == 0.0f && c0.min.y == 0.0f && c0.min.z == 3.0f);
        CHECK(c0.max.x == 8.0f && c0.max.y == 6.0f && c0.max.z == 4.0f);
        CHECK(c1.min.x == 0.0f && c1.min.y == 0.0f && c1.min.z == 0.0f);
        CHECK(c1.max.x == 8.0f && c1.max.y == 6.0f && c1.max.z == 3.0f);
    }

    // Partition invariants in one sweep: union == parent, children subsets,
    // overlap exactly at the shared cut plane (measure-zero slab).
    {
        const SplitPlane plane = SplitPlane::AxisAligned(1, parent, 0.4f);
        BoundingBox c0{}, c1{};
        DynamicPartitionController::RebuildChildBounds(parent, plane, c0, c1);
        CHECK(c0.min.y == plane.d && c1.max.y == plane.d); // cut == d on both sides
        CHECK(c0.min.x == parent.min.x && c1.min.x == parent.min.x);
        CHECK(c0.max.x == parent.max.x && c1.max.x == parent.max.x);
        CHECK(c0.min.z == parent.min.z && c1.min.z == parent.min.z);
        CHECK(c0.max.z == parent.max.z && c1.max.z == parent.max.z);
        CHECK(c0.min.y >= parent.min.y && c0.max.y <= parent.max.y);
        CHECK(c1.min.y >= parent.min.y && c1.max.y <= parent.max.y);
        CHECK(c0.min.x >= parent.min.x && c0.max.x <= parent.max.x);
        CHECK(c1.min.x >= parent.min.x && c1.max.x <= parent.max.x);
    }

    // Oriented (non-axis-aligned) normal: conservative parent/parent answer.
    {
        const SplitPlane oriented = SplitPlane::Oriented({ 0.7071f, 0.7071f, 0.0f }, 1.0f);
        BoundingBox c0{}, c1{};
        DynamicPartitionController::RebuildChildBounds(parent, oriented, c0, c1);
        CHECK(BoxEq(c0, parent) && BoxEq(c1, parent));
    }

    // Out-of-range d (t = 1.3 -> d = 10.4 beyond the box): the cut clamps
    // into the parent extent so no child ever escapes the parent.
    {
        const SplitPlane plane = SplitPlane::AxisAligned(0, parent, 1.3f);
        BoundingBox c0{}, c1{};
        DynamicPartitionController::RebuildChildBounds(parent, plane, c0, c1);
        CHECK(c0.min.x == 8.0f && c0.max.x == 8.0f); // empty upper slab at the wall
        CHECK(c1.min.x == 0.0f && c1.max.x == 8.0f); // lower slab == parent
        CHECK(BoxEq(c0, c0) && c0.max.y == 6.0f && c1.max.z == 4.0f);
    }

    std::printf("child-bounds: 3 axes exact + union/subset invariants + "
                "oriented & out-of-range guards (PASS)\n");
}

// ---------------------------------------------------------------------------
// 7 — zero-allocation refit: after one warm-up Refit (arena, tree buffers,
//     logits, builder thread-local records all sized for THIS triangle
//     count), a second Refit over the same input must stay inside the
//     controller's documented allocation budget.
//
//     Budget: ZERO (runtime-latency-zero-alloc-bridge `double-buffered-bvh-
//     refit`, 2026-10-15). The controller's own work (encode, predict,
//     sanitize, child bounds, stats, error buffer) never allocated; the two
//     per-build allocations the builder's value-returning CopyOut used to make
//     are gone: the controller builds IN PLACE into a back buffer reserved to
//     the 2N-1 node bound and copies into tree_, whose capacity is reserved
//     the same way. The counter replaces the aligned operator new too (BvhNode
//     is alignas(32)), so an aligned node allocation cannot slip past it.
// ---------------------------------------------------------------------------
void TestZeroAllocRefit() {
    const std::vector<Triangle> tris = MakeScene(20260106u, 512);
    const Camera3D cam = MakeCamera(3.0f, 5.0f, 14.0f, 0.0f, 0.0f, 0.0f);

    StubPredictor stub;
    stub.axis = 1;
    stub.offset = 0.55f;
    DynamicPartitionController ctrl(MakeConfig());
    ctrl.SetPredictor(&stub);

    // Warm-up: grows arena_/tree_ for 512 triangles, warms the logits buffer
    // and the builder's thread_local record buffer.
    CHECK(ctrl.Refit(tris, cam) == true);
    std::fflush(nullptr); // warm lazily-allocated stdio state before measuring

    const std::size_t before = g_allocCount;
    const bool usedNeural = ctrl.Refit(tris, cam);
    const std::size_t delta = g_allocCount - before;

    CHECK(usedNeural == true);
    CHECK(delta == 0); // in-place build into reserved buffers
    CHECK(ctrl.Stats().neuralRefitCount == 2);
    CHECK(ctrl.Stats().refitCount == 2);

    std::printf("zero-alloc-refit: warm refit #2 -> %zu heap allocations "
                "(budget 0)\n", delta);
}

// ---------------------------------------------------------------------------
// 8 — degenerate input: empty span, single triangle — no crash, deterministic
//     trees, and defined LastError() behavior (cleared on clean refits, set
//     on rejection, empty when nothing was ever attempted).
// ---------------------------------------------------------------------------
void TestDegenerate() {
    const Camera3D cam = MakeCamera(0.0f, 4.0f, 12.0f, 0.0f, 0.0f, 0.0f);
    const std::span<const Triangle> empty{};

    // (a) empty triangle span, neural path: predict runs, the builder yields
    // an empty tree, no error is recorded, and a fresh instance agrees.
    {
        StubPredictor stub;
        DynamicPartitionController ctrl(MakeConfig());
        ctrl.SetPredictor(&stub);
        CHECK(ctrl.Refit(empty, cam) == true);
        CHECK(stub.calls == 1);
        CHECK(ctrl.CurrentTree().nodes.empty());
        CHECK(ctrl.ChildBounds().size() == 2u); // halves of the sphere fallback box
        CHECK(ctrl.LastError()[0] == '\0');
        CHECK(ctrl.Stats().neuralRefitCount == 1 && ctrl.Stats().refitCount == 1);

        StubPredictor stub2;
        DynamicPartitionController ctrl2(MakeConfig());
        ctrl2.SetPredictor(&stub2);
        CHECK(ctrl2.Refit(empty, cam) == true);
        CHECK(SameTree(ctrl.CurrentTree(), ctrl2.CurrentTree()));
    }

    // (b) empty span, SAH (no predictor): false return, empty tree, no error.
    {
        DynamicPartitionController ctrl(MakeConfig());
        CHECK(ctrl.Refit(empty, cam) == false);
        CHECK(ctrl.CurrentTree().nodes.empty());
        CHECK(ctrl.Stats().sahFallbackCount == 1);
        CHECK(ctrl.LastError()[0] == '\0');
    }

    // (c) single triangle: the forced root always leaves one side empty, so
    // the builder returns a single leaf. That is a degenerate forced root:
    // rejected to SAH (counted in degenerateRootCount), and every fresh
    // instance produces the same SAH tree.
    {
        const std::vector<Triangle> one = MakeScene(777u, 1);
        StubPredictor stub;
        DynamicPartitionController ctrl(MakeConfig());
        ctrl.SetPredictor(&stub);
        CHECK(ctrl.Refit(one, cam) == false);
        const FlatBVH& tree = ctrl.CurrentTree();
        CHECK(tree.nodes.size() == 1u);
        CHECK(tree.nodes[0].count == 1);
        CHECK(tree.primIndices.size() == 1u && tree.primIndices[0] == 0u);
        CHECK(ctrl.LastError()[0] != '\0');
        CHECK(ctrl.Stats().degenerateRootCount == 1);
        CHECK(ctrl.Stats().neuralRefitCount == 0 && ctrl.Stats().sahFallbackCount == 1);

        StubPredictor stub2;
        DynamicPartitionController ctrl2(MakeConfig());
        ctrl2.SetPredictor(&stub2);
        CHECK(ctrl2.Refit(one, cam) == false);
        CHECK(SameTree(tree, ctrl2.CurrentTree()));

        DynamicPartitionController ctrl3(MakeConfig()); // no predictor -> SAH
        CHECK(ctrl3.Refit(one, cam) == false);
        CHECK(ctrl3.CurrentTree().nodes.size() == 1u);
        CHECK(ctrl3.CurrentTree().primIndices == tree.primIndices);
    }

    // (d) LastError lifecycle: a rejected prediction writes the fixed buffer,
    //     the next clean Refit clears it.
    {
        const std::vector<Triangle> scene = MakeScene(888u, 64);
        StubPredictor bad;
        bad.offset = std::nanf("");
        DynamicPartitionController ctrl(MakeConfig());
        ctrl.SetPredictor(&bad);
        CHECK(ctrl.Refit(scene, cam) == false);
        CHECK(ctrl.LastError()[0] != '\0');

        StubPredictor good;
        ctrl.SetPredictor(&good); // source is Model1 -> Model 1 slot
        CHECK(ctrl.Refit(scene, cam) == true);
        CHECK(ctrl.LastError()[0] == '\0');
    }

    std::printf("degenerate: empty & 1-triangle inputs deterministic, "
                "LastError lifecycle defined (PASS)\n");
}

// ---------------------------------------------------------------------------
// 9 — determinism: identical inputs produce element-wise identical trees
//     (boxes, node fields, primIndices) across two FRESH controller
//     instances, on both the neural and the SAH path.
// ---------------------------------------------------------------------------
void TestDeterminism() {
    const std::vector<Triangle> tris = MakeScene(20260109u, 384);
    const Camera3D cam = MakeCamera(-6.0f, 3.0f, 9.0f, 0.0f, 0.0f, 0.0f);

    StubPredictor stubA;
    stubA.axis = 0;
    stubA.offset = 0.35f;
    StubPredictor stubB = stubA;
    DynamicPartitionController ctrlA(MakeConfig());
    DynamicPartitionController ctrlB(MakeConfig());
    ctrlA.SetPredictor(&stubA);
    ctrlB.SetPredictor(&stubB);
    CHECK(ctrlA.Refit(tris, cam) == true);
    CHECK(ctrlB.Refit(tris, cam) == true);
    CHECK(SameTree(ctrlA.CurrentTree(), ctrlB.CurrentTree()));
    CHECK(ctrlA.LastSplit().d == ctrlB.LastSplit().d);
    CHECK(BoxEq(ctrlA.ChildBounds()[0], ctrlB.ChildBounds()[0]));
    CHECK(BoxEq(ctrlA.ChildBounds()[1], ctrlB.ChildBounds()[1]));

    // SAH path, two more fresh instances (no predictor installed).
    DynamicPartitionController ctrlC(MakeConfig());
    DynamicPartitionController ctrlD(MakeConfig());
    CHECK(ctrlC.Refit(tris, cam) == false);
    CHECK(ctrlD.Refit(tris, cam) == false);
    CHECK(SameTree(ctrlC.CurrentTree(), ctrlD.CurrentTree()));

    std::printf("determinism: neural + SAH trees element-identical across "
                "fresh instances (%zu nodes) (PASS)\n",
                ctrlA.CurrentTree().nodes.size());
}

// --- ONNX contract pinning (backlog model2-onnx-contract-update) -------------
//
// This suite runs WITHOUT ONNX Runtime (every backend is a stub), but the
// frozen expected-output lists in OnnxRuntimeBridge.hpp ARE the signature the
// compiled-out ONNX predictors validate against — both predictors pass those
// exact lists to ValidateModelSignature — so pinning the lists here pins the
// Model 1 / Model 2 output sets end to end.

// Runtime comparison helper: keeps constant-valued contract checks out of
// MSVC's C4127 (constant condition), which /WX treats as an error.
template <class A, class B>
bool Same(A a, B b) noexcept { return a == b; }

void TestOnnxContractConstants() {
    // Model 1: axis_logits[3] + split_offset[1] + view_depth_distance[1] +
    // mode_logits[4] — the four outputs train_model1.py actually exports (the
    // split-mode head of `view-depth-mode-classification-head`). A follow-up
    // output appends ONE line to kModel1OutputNames; this test then documents
    // the widened set.
    CHECK(Same(std::size(nosp::neural::kModel1OutputNames), std::size_t{4}));
    CHECK(std::string(nosp::neural::kModel1OutputNames[0]) == "axis_logits");
    CHECK(std::string(nosp::neural::kModel1OutputNames[1]) == "split_offset");
    CHECK(std::string(nosp::neural::kModel1OutputNames[2]) == "view_depth_distance");
    CHECK(std::string(nosp::neural::kModel1OutputNames[3]) == "mode_logits");
    CHECK(nosp::neural::Model1ExpectedOutputs().size() == 4);

    // Model 2: axis_offset[4] + view_depth_distance[1] — the two outputs of
    // the regenerated learned-LUT artifact. A single-output Model 2 graph must
    // NOT satisfy this set.
    CHECK(Same(std::size(nosp::neural::kModel2OutputNames), std::size_t{2}));
    CHECK(std::string(nosp::neural::kModel2OutputNames[0]) == "axis_offset");
    CHECK(std::string(nosp::neural::kModel2OutputNames[1]) == "view_depth_distance");
    CHECK(nosp::neural::Model2ExpectedOutputs().size() == 2);

    // A producer that does not emit view_depth_distance leaves the documented
    // fallback (slider-band midpoint) on the prediction seam; the ONNX
    // predictors overwrite it with the decoded output.
    SplitPrediction pred;
    CHECK(pred.viewDepthDistance == nosp::neural::kViewDepthFallback);
    CHECK(Same(nosp::neural::kViewDepthFallback, 0.5f));

    // The same convention for the split-mode class: a producer that does not
    // emit mode_logits leaves kModeClassUnknown on the seam, and a decoded
    // class is an argmax over the 4 mode_logits values in [0, 3].
    CHECK(pred.modeClass == nosp::neural::kModeClassUnknown);
    CHECK(Same(nosp::neural::kModeClassUnknown, -1));
    CHECK(pred.modeLogitCount == 0);

    std::printf("onnx_contract_constants: Model1/Model2 expected-output sets and "
                "the view-depth / mode-class fallbacks pinned (PASS)\n");
}

} // namespace

// ---------------------------------------------------------------------------
// 11 — Fallback order and position units.
//   * A rejected Model 2 prediction is retried with Model 1 before SAH, and the
//     retry is counted in model1FallbackCount.
//   * A rejected Model 1 prediction goes straight to SAH (no Model 2 retry).
//   * The position gate is measured in scene radii (bounds.radius = 12 here):
//     0.25 R = 3 world units.
// ---------------------------------------------------------------------------
void TestModel1FallbackAndPositionUnits() {
    const std::vector<Triangle> tris = MakeScene(20260111u, 128);

    // Model 2 rejects, Model 1 accepts: the Model 1 split is used.
    {
        StubPredictor stub1;
        StubPredictor stub2;
        stub2.valid = false;
        DynamicPartitionController ctrl(MakeConfig());
        ctrl.SetModelSource(ModelSource::Model1);
        ctrl.SetPredictor(&stub1);
        ctrl.SetModelSource(ModelSource::Model2);
        ctrl.SetPredictor(&stub2);

        Camera3D cam{};
        cam.position = { 0.0f, 0.0f, 30.0f };
        cam.target = { 0.0f, 0.0f, 0.0f };
        CHECK(ctrl.Refit(tris, cam) == true);
        CHECK(stub2.calls == 1);
        CHECK(stub1.calls == 1);
        const auto& st = ctrl.Stats();
        CHECK(st.model1FallbackCount == 1u);
        CHECK(st.neuralRefitCount == 1u);
        CHECK(st.sahFallbackCount == 0u);
    }

    // Model 1 rejects: no Model 2 retry, straight to SAH.
    {
        StubPredictor stub1;
        stub1.valid = false;
        StubPredictor stub2;
        DynamicPartitionController ctrl(MakeConfig());
        ctrl.SetModelSource(ModelSource::Model1);
        ctrl.SetPredictor(&stub1);
        ctrl.SetModelSource(ModelSource::Model2);
        ctrl.SetPredictor(&stub2);
        ctrl.SetModelSource(ModelSource::Model1);

        Camera3D cam{};
        cam.position = { 0.0f, 0.0f, 30.0f };
        cam.target = { 0.0f, 0.0f, 0.0f };
        CHECK(ctrl.Refit(tris, cam) == false);
        CHECK(stub1.calls == 1);
        CHECK(stub2.calls == 0);
        CHECK(ctrl.Stats().sahFallbackCount == 1u);
        CHECK(ctrl.Stats().model1FallbackCount == 0u);
    }

    // Position gate in scene radii: 0.25 * 12 = 3 world units.
    {
        StubPredictor stub1;
        DynamicPartitionController::Config cfg = MakeConfig();
        cfg.maxPositionDeltaR = 0.25f;
        DynamicPartitionController ctrl(cfg);
        ctrl.SetModelSource(ModelSource::Model1);
        ctrl.SetPredictor(&stub1);

        Camera3D cam{};
        cam.position = { 0.0f, 0.0f, 30.0f };
        cam.target = { 0.0f, 0.0f, 0.0f };
        CHECK(ctrl.Refit(tris, cam) == true);

        Camera3D nearby = cam;
        nearby.position.x += 2.99f;   // below 3 world units, same direction-ish
        nearby.target.x += 2.99f;
        CHECK(!ctrl.ShouldRefit(nearby));

        Camera3D far = cam;
        far.position.x += 3.01f;
        far.target.x += 3.01f;
        CHECK(ctrl.ShouldRefit(far));
    }
}

// ---------------------------------------------------------------------------
// 12 — logits payload does not outlive its call (fixed-prediction-arrays).
//      Call 1 emits both payloads; call 2 emits neither. The controller must
//      reset both counts before call 2, so the predictor sees 0 on entry and
//      the seam cannot carry call 1's logits as if call 2 had produced them.
// ---------------------------------------------------------------------------
struct PayloadOncePredictor : SplitPredictor {
    int calls = 0;
    int entryAxisCount[2] = { -1, -1 };
    int entryModeCount[2] = { -1, -1 };

    bool Predict(std::span<const float>, SplitPrediction& out) override {
        if (calls < 2) {
            entryAxisCount[calls] = out.axisLogitCount;
            entryModeCount[calls] = out.modeLogitCount;
        }
        out.axis = 0;
        out.offset = 0.5f;
        out.valid = true;
        if (calls == 0) {
            out.axisLogits = { 1.0f, 0.0f, 0.0f };
            out.axisLogitCount = 3;
            out.modeLogits = { 1.0f, 0.0f, 0.0f, 0.0f };
            out.modeLogitCount = 4;
        }
        ++calls;
        return true;
    }
    const char* Name() const noexcept override { return "payload-once"; }
};

void TestLogitsPayloadReset() {
    const std::vector<Triangle> tris = MakeScene(20261015u, 64);
    const Camera3D cam = MakeCamera(3.0f, 5.0f, 14.0f, 0.0f, 0.0f, 0.0f);
    PayloadOncePredictor pred;
    DynamicPartitionController ctrl(MakeConfig());
    ctrl.SetPredictor(&pred);
    CHECK(ctrl.Refit(tris, cam));
    CHECK(ctrl.Refit(tris, cam));
    CHECK(pred.calls == 2);
    CHECK(pred.entryAxisCount[0] == 0 && pred.entryModeCount[0] == 0);
    CHECK(pred.entryAxisCount[1] == 0); // reset after call 1 wrote 3
    CHECK(pred.entryModeCount[1] == 0); // reset after call 1 wrote 4
    std::printf("logits_payload_reset: entry counts call1 %d/%d, call2 %d/%d (PASS when all 0)\n",
                pred.entryAxisCount[0], pred.entryModeCount[0], pred.entryAxisCount[1],
                pred.entryModeCount[1]);
}

// ---------------------------------------------------------------------------
// 13 — refit cooldown + amortization telemetry (refit-amortization-and-cooldown).
// ---------------------------------------------------------------------------
void TestRefitCooldown() {
    const std::vector<Triangle> tris = MakeScene(20261015u, 256);
    const Camera3D a = MakeCamera(3.0f, 5.0f, 14.0f, 0.0f, 0.0f, 0.0f);
    const Camera3D far = MakeCamera(-9.0f, 5.0f, 14.0f, 0.0f, 0.0f, 0.0f); // far past the gate

    // Default (0): behaviour unchanged -- a moved camera refits immediately.
    {
        DynamicPartitionController ctrl(MakeConfig());
        CHECK(ctrl.ShouldRefit(a)); // nothing built yet
        (void)ctrl.Refit(tris, a);
        CHECK(ctrl.ShouldRefit(far));
        CHECK(ctrl.CooldownSuppressedCount() == 0);
    }

    // Cooldown 3: suppressed for frames 0..2 after a refit, allowed at 3.
    DynamicPartitionController::Config cfg = MakeConfig();
    cfg.minFramesBetweenRefits = 3;
    DynamicPartitionController ctrl(cfg);
    CHECK(ctrl.ShouldRefit(a)); // the FIRST build is never delayed
    (void)ctrl.Refit(tris, a);
    CHECK(std::isfinite(ctrl.Stats().lastBuildLatencyMs));
    CHECK(ctrl.Stats().lastBuildLatencyMs >= 0.0f);

    CHECK(!ctrl.ShouldRefit(far)); // frame 0
    ctrl.AdvanceFrame();
    CHECK(!ctrl.ShouldRefit(far)); // frame 1
    ctrl.AdvanceFrame();
    CHECK(!ctrl.ShouldRefit(far)); // frame 2
    CHECK(ctrl.CooldownSuppressedCount() == 3);
    CHECK(!ctrl.ShouldRefit(a));   // camera unchanged: false, NOT a suppression
    CHECK(ctrl.CooldownSuppressedCount() == 3);
    ctrl.AdvanceFrame();
    CHECK(ctrl.ShouldRefit(far));  // frame 3: allowed
    (void)ctrl.Refit(tris, far);
    CHECK(!ctrl.ShouldRefit(a));   // the cooldown restarts at the new refit

    // Geometry invalidation is correctness, not amortization: it bypasses it.
    ctrl.InvalidateRefit();
    CHECK(ctrl.ShouldRefit(far));

    // Break-even arithmetic: ceil((T_infer + T_build) / gain).
    CHECK(DynamicPartitionController::BreakEvenQueries(1.0f, 2.0f, 10.0) == 300u);
    CHECK(DynamicPartitionController::BreakEvenQueries(1.0f, 0.0f, 3.0) == 334u);
    CHECK(DynamicPartitionController::BreakEvenQueries(1.0f, 2.0f, 0.0) == UINT64_MAX);
    CHECK(DynamicPartitionController::BreakEvenQueries(1.0f, 2.0f, -5.0) == UINT64_MAX);
    CHECK(DynamicPartitionController::BreakEvenQueries(NAN, 2.0f, 10.0) == UINT64_MAX);
    std::printf("refit_cooldown: 3 suppressions over 3 frames, allowed at frame 3, "
                "invalidate bypasses; break-even 300 / 334 (PASS when no FAIL above)\n");
}

// ---------------------------------------------------------------------------
// 14 — degenerate predicted plane (neural-degenerate-root-silent-noop).
//      One outlier triangle with vertex y = -10, 10, 10 fixes the box's y
//      extent to [-10, 10]; the other 64 triangles cluster in y in [-1, 1].
//      At offset 0.95 the plane sits at y = 9, above every centroid (max
//      ~3.33), so the h >= 0 side is empty and the forced build returns a
//      single leaf. That must NOT count as a neural refit: it is rejected to
//      SAH, counted in degenerateRootCount, and the published child boxes are
//      the SAH root's real children (not the root box twice). A non-degenerate
//      plane on the same controller then neural-refits and clears the error.
// ---------------------------------------------------------------------------
/// The degenerate-root scene: one outlier spanning y in [-10, 10] plus 64
/// triangles whose centroids sit in y in [-0.5, 0.5]. A predicted plane at
/// t = 0.95 on y leaves the h >= 0 side empty.
std::vector<Triangle> MakeDegenerateScene() {
    std::vector<Triangle> tris;
    {
        Triangle outlier{};
        outlier.v0 = { 0.0f, -10.0f, 0.0f };
        outlier.v1 = { 1.0f, 10.0f, 0.0f };
        outlier.v2 = { -1.0f, 10.0f, 0.0f };
        tris.push_back(outlier);
    }
    std::mt19937 rng(20261028u);
    std::uniform_real_distribution<float> pos(-10.0f, 10.0f);
    std::uniform_real_distribution<float> cyDist(-0.5f, 0.5f);
    std::uniform_real_distribution<float> sz(0.3f, 1.0f);
    for (int i = 0; i < 64; ++i) {
        const float cx = pos(rng), cy = cyDist(rng), cz = pos(rng);
        const float h = 0.5f * sz(rng);
        Triangle t{};
        t.v0 = { cx + h, cy, cz };
        t.v1 = { cx, cy + h, cz };
        t.v2 = { cx - h, cy - h, cz };
        tris.push_back(t);
    }
    return tris;
}

void TestDegenerateForcedRoot() {
    std::vector<Triangle> tris = MakeDegenerateScene();
    const Camera3D cam = MakeCamera(0.0f, 4.0f, 12.0f, 0.0f, 0.0f, 0.0f);

    // Control: the scene really produces a degenerate forced root at t = 0.95.
    BoundingBox box{};
    CHECK(TriangleBounds(tris, box));
    CHECK(box.min.y == -10.0f && box.max.y == 10.0f);
    const SplitPlane degenerate = SplitPlane::AxisAligned(1, box, 0.95f);
    std::size_t nonNeg = 0;
    for (const Triangle& t : tris) {
        if (degenerate.SignedDistance(Centroid(t)) >= 0.0f) ++nonNeg;
    }
    CHECK(nonNeg == 0);
    {
        BuildArena arena;
        const FlatBVH forced = SplitConstrainedBuilder::BuildWithSplit(
            tris, degenerate, MakeConfig().build, arena);
        CHECK(!nosp::spatial::HasUsableRoot(forced));
    }

    // Controller: the degenerate prediction is rejected to SAH and counted.
    const DynamicPartitionController::Config cfg = MakeConfig();
    BuildArena directArena;
    const FlatBVH expectedSah = SplitConstrainedBuilder::BuildDefaultSAH(tris, cfg.build,
                                                                         directArena);
    CHECK(nosp::spatial::HasUsableRoot(expectedSah));

    StubPredictor stub;
    stub.axis = 1;
    stub.offset = 0.95f; // exactly kMaxOffset: not clamped, so clampCount stays 0
    DynamicPartitionController ctrl(cfg);
    ctrl.SetPredictor(&stub);
    CHECK(ctrl.Refit(tris, cam) == false);
    CHECK(stub.calls == 1);

    const DynamicPartitionController::ControllerStats& st = ctrl.Stats();
    CHECK(st.degenerateRootCount == 1);
    CHECK(st.neuralRefitCount == 0);
    CHECK(st.sahFallbackCount == 1);
    CHECK(st.refitCount == 1);
    CHECK(st.rejectedPredictionCount == 0);
    CHECK(st.clampCount == 0);
    CHECK(st.refitCount == st.neuralRefitCount + st.sahFallbackCount);
    CHECK(std::strstr(ctrl.LastError(), "degenerate") != nullptr);
    CHECK(SameTree(ctrl.CurrentTree(), expectedSah));
    CHECK(ctrl.LastFrameTelemetry().neural == false);
    CHECK(ctrl.LastFrameTelemetry().rebuildRan == true);

    // Published child boxes are the SAH root's real children, not the root twice.
    const std::size_t leftIdx = static_cast<std::size_t>(expectedSah.nodes[0].leftOrFirst);
    CHECK(ctrl.ChildBounds().size() == 2u);
    CHECK(BoxEq(ctrl.ChildBounds()[0], expectedSah.nodes[leftIdx].box));
    CHECK(BoxEq(ctrl.ChildBounds()[1], expectedSah.nodes[leftIdx + 1].box));
    CHECK(!BoxEq(ctrl.ChildBounds()[0], ctrl.ChildBounds()[1]));

    // Recovery: a non-degenerate plane neural-refits and clears the error; the
    // degenerate counter keeps its history.
    stub.offset = 0.5f;
    CHECK(ctrl.Refit(tris, cam) == true);
    CHECK(ctrl.LastError()[0] == '\0');
    CHECK(ctrl.Stats().neuralRefitCount == 1);
    CHECK(ctrl.Stats().degenerateRootCount == 1);
    CHECK(nosp::spatial::HasUsableRoot(ctrl.CurrentTree()));

    std::printf("degenerate-forced-root: plane at t=0.95 leaves h>=0 empty -> SAH "
                "fallback, degenerateRootCount 1, SAH children published (PASS)\n");
}

// ---------------------------------------------------------------------------
// 15 — prediction-cache through the controller (backlog prediction-cache,
//      Done-when "static camera -> 0 inferences / frame", wired via
//      SetPredictionCache). Refit runs EVERY frame here, so the cache lookup in
//      the gating order (DynamicPartitionController.cpp:266-276) is exercised
//      each time: frame 1 misses and infers once; N static frames hit and infer
//      zero times; a move beyond the refit threshold (and the cache cell) misses
//      and infers exactly once; the moved pose then hits again.
// ---------------------------------------------------------------------------
void TestPredictionCacheStaticCamera() {
    const std::vector<Triangle> tris = MakeScene(20261029u, 256);
    const Camera3D camStatic = MakeCamera(0.0f, 4.0f, 12.0f, 0.0f, 0.0f, 0.0f);

    StubPredictor stub; // counts every Predict() call
    stub.axis = 1;
    stub.offset = 0.6f;

    nosp::neural::PredictionCache cache; // default quantization (0.05 world-unit cells)
    DynamicPartitionController ctrl(MakeConfig());
    ctrl.SetPredictor(&stub);
    ctrl.SetPredictionCache(&cache);

    // Frame 1: cold cache -> one inference, one insertion.
    CHECK(ctrl.Refit(tris, camStatic) == true);
    CHECK(stub.calls == 1);
    CHECK(ctrl.LastFrameTelemetry().cacheHit == false);
    CHECK(ctrl.LastFrameTelemetry().inferenceRan == true);
    CHECK(cache.GetTelemetry().insertions == 1);
    CHECK(cache.GetTelemetry().misses == 1);

    // N static frames: every one is a cache hit and the predictor never runs.
    constexpr int kStaticFrames = 30;
    for (int f = 0; f < kStaticFrames; ++f) {
        ctrl.AdvanceFrame();
        CHECK(ctrl.Refit(tris, camStatic) == true);
        CHECK(ctrl.LastFrameTelemetry().cacheHit == true);
        CHECK(ctrl.LastFrameTelemetry().inferenceRan == false);
    }
    CHECK(stub.calls == 1); // 0 inferences across the N static frames
    CHECK(cache.GetTelemetry().hits == static_cast<std::uint64_t>(kStaticFrames));
    CHECK(cache.GetTelemetry().misses == 1);
    CHECK(cache.GetTelemetry().insertions == 1);

    // Control: the static camera is inside the refit gate, the move below is not.
    CHECK(ctrl.ShouldRefit(camStatic) == false);

    // Move 2.0 world units along +X (threshold is 0.5 wu = maxPositionDeltaR * 12),
    // shifting the target by the same amount so the view direction is unchanged.
    Camera3D camMoved = camStatic;
    camMoved.position.x += 2.0f;
    camMoved.target.x += 2.0f;
    CHECK(ctrl.ShouldRefit(camMoved) == true); // beyond the dirty threshold

    ctrl.AdvanceFrame();
    CHECK(ctrl.Refit(tris, camMoved) == true);
    CHECK(ctrl.LastFrameTelemetry().cacheHit == false);
    CHECK(ctrl.LastFrameTelemetry().inferenceRan == true);
    CHECK(stub.calls == 2); // exactly one new inference for the move
    CHECK(cache.GetTelemetry().insertions == 2);

    // The moved pose is now cached: the next frame at that pose infers nothing.
    ctrl.AdvanceFrame();
    CHECK(ctrl.Refit(tris, camMoved) == true);
    CHECK(ctrl.LastFrameTelemetry().cacheHit == true);
    CHECK(stub.calls == 2);

    std::printf("prediction-cache-controller: %d static frames -> 0 inferences, "
                "one move -> exactly 1 inference (PASS when no FAIL above)\n",
                kStaticFrames);
}

// ---------------------------------------------------------------------------
// 16 — inference cache through the controller (backlog inference-cache-
//      interface, controller integration). A PopulatedInferenceCache filled
//      offline over a small pose set answers a populated pose with ZERO live
//      predictor calls (inferenceCacheHit, same split as the live path). A pose
//      outside the populated radius band falls back to live inference (the
//      predictor runs once, inferenceCacheOutOfBand). With SetInferenceCache
//      (nullptr) the controller is byte-for-byte the pre-integration path.
//      refitCount == neuralRefitCount + sahFallbackCount holds throughout.
// ---------------------------------------------------------------------------
void TestInferenceCacheIntegration() {
    const std::vector<Triangle> tris = MakeScene(20261028u, 256);
    const DynamicPartitionController::Config cfg = MakeConfig();

    StubPredictor stub; // counts every Predict() call, Populate's included
    stub.axis = 1;
    stub.offset = 0.6f;

    // Small pose set around the static camera: radii from bounds.center stay in
    // a narrow band, so the populated band is [min, max] of these poses.
    const Camera3D camStatic = MakeCamera(0.0f, 4.0f, 12.0f, 0.0f, 0.0f, 0.0f);
    std::vector<Camera3D> poses;
    for (int i = 0; i < 5; ++i) {
        Camera3D p = camStatic;
        p.position.x += 0.4f * static_cast<float>(i);
        p.target.x += 0.4f * static_cast<float>(i);
        poses.push_back(p);
    }

    const nosp::neural::PoseFeatureEncoder encode =
        [&cfg](const Camera3D& pose, std::span<float> out) {
            nosp::neural::PoseTensorEncoder::Encode(pose, cfg.bounds, out, true);
            return true;
        };

    nosp::neural::PopulatedInferenceCache cache(nosp::neural::QuantizationConfig{}, cfg.bounds);
    const nosp::neural::PopulateReport rep =
        cache.Populate(stub, 1u, std::span<const Camera3D>(poses),
                       nosp::neural::PoseTensorEncoder::kFourierFeatureDim, encode);
    CHECK(rep.accepted);
    CHECK(rep.stored == poses.size());
    CHECK(cache.Bound());
    stub.calls = 0; // Populate predicted once per pose; count live calls from zero

    // Reference: the same controller with no cache, same predictor settings.
    StubPredictor plainStub;
    plainStub.axis = 1;
    plainStub.offset = 0.6f;
    DynamicPartitionController plain(cfg);
    plain.SetPredictor(&plainStub);
    CHECK(plain.Refit(tris, poses[2]) == true);
    const FlatBVH plainTree = plain.CurrentTree();

    DynamicPartitionController ctrl(cfg);
    ctrl.SetPredictor(&stub);
    ctrl.SetInferenceCache(&cache);

    // (a) Populated pose: Hit, zero live predictor calls, same tree as live.
    CHECK(ctrl.Refit(tris, poses[2]) == true);
    CHECK(stub.calls == 0);
    CHECK(ctrl.LastFrameTelemetry().inferenceCacheHit == true);
    CHECK(ctrl.LastFrameTelemetry().inferenceCacheOutOfBand == false);
    CHECK(ctrl.LastFrameTelemetry().inferenceRan == false);
    CHECK(ctrl.LastFrameTelemetry().cacheHit == false);
    CHECK(ctrl.LastFrameTelemetry().neural == true);
    CHECK(ctrl.LastFrameTelemetry().proposedAxis == 1);
    CHECK(ctrl.LastFrameTelemetry().proposedOffset == 0.6f);
    CHECK(SameTree(ctrl.CurrentTree(), plainTree));
    CHECK(ctrl.Stats().neuralRefitCount == 1);
    CHECK(cache.GetTelemetry().hits == 1);
    CHECK(cache.GetTelemetry().outOfBand == 0);

    // (b) Pose outside the populated radius band: OutOfBand, live inference once.
    const Camera3D farPose = MakeCamera(0.0f, 4.0f, 60.0f, 0.0f, 0.0f, 0.0f);
    CHECK(ctrl.Refit(tris, farPose) == true);
    CHECK(stub.calls == 1);
    CHECK(ctrl.LastFrameTelemetry().inferenceCacheOutOfBand == true);
    CHECK(ctrl.LastFrameTelemetry().inferenceCacheHit == false);
    CHECK(ctrl.LastFrameTelemetry().inferenceRan == true);
    CHECK(ctrl.LastFrameTelemetry().neural == true);
    CHECK(cache.GetTelemetry().outOfBand == 1);
    CHECK(cache.GetTelemetry().lookups ==
          cache.GetTelemetry().hits + cache.GetTelemetry().misses +
              cache.GetTelemetry().outOfBand + cache.GetTelemetry().notApplicable);

    // (c) SetInferenceCache(nullptr): the populated pose runs live again and the
    //     telemetry flags stay clear; the detached cache sees no further lookups.
    ctrl.SetInferenceCache(nullptr);
    stub.calls = 0;
    const std::uint64_t lookupsBefore = cache.GetTelemetry().lookups;
    CHECK(ctrl.Refit(tris, poses[2]) == true);
    CHECK(stub.calls == 1);
    CHECK(ctrl.LastFrameTelemetry().inferenceCacheHit == false);
    CHECK(ctrl.LastFrameTelemetry().inferenceCacheOutOfBand == false);
    CHECK(ctrl.LastFrameTelemetry().inferenceRan == true);
    CHECK(SameTree(ctrl.CurrentTree(), plainTree));
    CHECK(cache.GetTelemetry().lookups == lookupsBefore);

    // Invariant across the whole sequence (3 hit/out-of-band/live refits).
    const DynamicPartitionController::ControllerStats& st = ctrl.Stats();
    CHECK(st.refitCount == 3);
    CHECK(st.neuralRefitCount == 3);
    CHECK(st.sahFallbackCount == 0);
    CHECK(st.refitCount == st.neuralRefitCount + st.sahFallbackCount);

    std::printf("inference-cache-controller: populated pose -> 0 live inferences (hit), "
                "out-of-band -> 1 live inference, nullptr -> unchanged (PASS when no FAIL above)\n");
}

// ---------------------------------------------------------------------------
// 17 — low-confidence gate (backlog dynamic-partition-controller
//      `low-confidence-fallback`, `split-parameter-decoder` confidence).
//      The default logits {0.25, 0.75, -0.5} give a softmax margin of 0.2079.
//      Gate off -> accepted and reported; SAH action -> SAH tree; KeepPrevious
//      -> the live tree stands; KeepPrevious with no tree -> SAH.
// ---------------------------------------------------------------------------
void TestSoftmaxMarginGate() {
    const std::vector<Triangle> tris = MakeScene(20261030u, 256);
    const Camera3D cam = MakeCamera(0.0f, 4.0f, 12.0f, 0.0f, 0.0f, 0.0f);
    constexpr float kDefaultMargin = 0.2079f;

    // (a) Gate off (default): accepted, and the margin is reported.
    {
        StubPredictor stub;
        stub.axis = 1;
        stub.offset = 0.6f;
        DynamicPartitionController ctrl(MakeConfig());
        ctrl.SetPredictor(&stub);
        CHECK(ctrl.Refit(tris, cam) == true);
        CHECK(ctrl.LastFrameTelemetry().lowConfidence == false);
        CHECK(std::fabs(ctrl.LastFrameTelemetry().confidenceMargin - kDefaultMargin) <= 1e-3f);
        CHECK(ctrl.Stats().lowConfidenceCount == 0);
    }

    // (a2) A probability vector (Model 2 emits softmax output) is used as is:
    // {0.1, 0.8, 0.1} has margin 0.7, which passes a 0.5 gate; softmaxing it
    // again would give ~0.24 and wrongly reject it.
    {
        DynamicPartitionController::Config cfg = MakeConfig();
        cfg.minSoftmaxMargin = 0.5f;
        StubPredictor stub;
        stub.axis = 1;
        stub.offset = 0.6f;
        stub.logits = { 0.1f, 0.8f, 0.1f };
        DynamicPartitionController ctrl(cfg);
        ctrl.SetPredictor(&stub);
        CHECK(ctrl.Refit(tris, cam) == true);
        CHECK(std::fabs(ctrl.LastFrameTelemetry().confidenceMargin - 0.7f) <= 1e-4f);
        CHECK(ctrl.LastFrameTelemetry().lowConfidence == false);
    }

    // (b) Threshold 0.5, SAH action: rejected to the SAH tree.
    BuildArena arena;
    const FlatBVH expectedSah = SplitConstrainedBuilder::BuildDefaultSAH(tris, MakeConfig().build, arena);
    {
        DynamicPartitionController::Config cfg = MakeConfig();
        cfg.minSoftmaxMargin = 0.5f;
        StubPredictor stub;
        stub.axis = 1;
        stub.offset = 0.6f;
        DynamicPartitionController ctrl(cfg);
        ctrl.SetPredictor(&stub);
        CHECK(ctrl.Refit(tris, cam) == false);
        CHECK(stub.calls == 1);
        CHECK(ctrl.LastFrameTelemetry().lowConfidence == true);
        CHECK(ctrl.LastFrameTelemetry().neural == false);
        CHECK(ctrl.Stats().lowConfidenceCount == 1);
        CHECK(ctrl.Stats().sahFallbackCount == 1);
        CHECK(ctrl.Stats().neuralRefitCount == 0);
        CHECK(ctrl.Stats().refitCount == ctrl.Stats().neuralRefitCount + ctrl.Stats().sahFallbackCount);
        CHECK(SameTree(ctrl.CurrentTree(), expectedSah));
    }

    // (c) Threshold below the margin: accepted.
    {
        DynamicPartitionController::Config cfg = MakeConfig();
        cfg.minSoftmaxMargin = 0.1f;
        StubPredictor stub;
        stub.axis = 1;
        stub.offset = 0.6f;
        DynamicPartitionController ctrl(cfg);
        ctrl.SetPredictor(&stub);
        CHECK(ctrl.Refit(tris, cam) == true);
        CHECK(ctrl.LastFrameTelemetry().lowConfidence == false);
        CHECK(ctrl.Stats().lowConfidenceCount == 0);
    }

    // (d) KeepPrevious: a confident refit builds the tree; a low-margin proposal
    //     from a moved camera keeps that tree and advances the refit camera.
    {
        DynamicPartitionController::Config cfg = MakeConfig();
        cfg.minSoftmaxMargin = 0.5f;
        cfg.lowConfidenceAction = nosp::neural::LowConfidenceAction::KeepPrevious;
        StubPredictor stub;
        stub.axis = 1;
        stub.offset = 0.6f;
        stub.logits = { 5.0f, 0.0f, 0.0f }; // margin ~0.98
        DynamicPartitionController ctrl(cfg);
        ctrl.SetPredictor(&stub);
        CHECK(ctrl.Refit(tris, cam) == true);
        const FlatBVH kept = ctrl.CurrentTree();
        CHECK(ctrl.Stats().neuralRefitCount == 1);

        stub.logits = { 0.25f, 0.75f, -0.5f }; // margin 0.2079 < 0.5
        Camera3D moved = cam;
        moved.position.x += 2.0f;
        moved.target.x += 2.0f;
        CHECK(ctrl.Refit(tris, moved) == true);
        CHECK(SameTree(ctrl.CurrentTree(), kept));
        CHECK(ctrl.Stats().keptPreviousCount == 1);
        CHECK(ctrl.Stats().lowConfidenceCount == 1);
        CHECK(ctrl.Stats().refitCount == 1);
        CHECK(ctrl.Stats().neuralRefitCount == 1);
        CHECK(ctrl.LastFrameTelemetry().neural == false);
        CHECK(ctrl.LastFrameTelemetry().lowConfidence == true);
        CHECK(ctrl.ShouldRefit(moved) == false); // the refit camera advanced
    }

    // (e) KeepPrevious with no tree yet: SAH, nothing kept.
    {
        DynamicPartitionController::Config cfg = MakeConfig();
        cfg.minSoftmaxMargin = 0.5f;
        cfg.lowConfidenceAction = nosp::neural::LowConfidenceAction::KeepPrevious;
        StubPredictor stub;
        stub.axis = 1;
        stub.offset = 0.6f;
        DynamicPartitionController ctrl(cfg);
        ctrl.SetPredictor(&stub);
        CHECK(ctrl.Refit(tris, cam) == false);
        CHECK(ctrl.Stats().keptPreviousCount == 0);
        CHECK(ctrl.Stats().sahFallbackCount == 1);
        CHECK(SameTree(ctrl.CurrentTree(), expectedSah));
    }

    std::printf("low-confidence-gate: default margin 0.208 reported, SAH and KeepPrevious "
                "actions pinned, counters consistent (PASS when no FAIL above)\n");
}

// ---------------------------------------------------------------------------
// 18 — degenerate proposals never enter the PredictionCache (backlog
//      count-or-reject-degenerate-roots, known gap closed). The degenerate plane
//      is rejected to SAH; the cache must not store it, so the next frame at the
//      same pose re-infers and the rejection is counted again. With
//      cameraDirtySkip, a rejected anchor is dropped and never reused.
// ---------------------------------------------------------------------------
void TestDegenerateProposalNotCached() {
    const std::vector<Triangle> tris = MakeDegenerateScene();
    const Camera3D cam = MakeCamera(0.0f, 4.0f, 12.0f, 0.0f, 0.0f, 0.0f);

    // (a) Cache attached: rejected, nothing stored, next frame re-infers.
    {
        StubPredictor stub;
        stub.axis = 1;
        stub.offset = 0.95f;
        nosp::neural::PredictionCache cache;
        DynamicPartitionController ctrl(MakeConfig());
        ctrl.SetPredictor(&stub);
        ctrl.SetPredictionCache(&cache);

        CHECK(ctrl.Refit(tris, cam) == false);
        CHECK(cache.GetTelemetry().insertions == 0);
        CHECK(ctrl.Refit(tris, cam) == false);
        CHECK(stub.calls == 2);                   // no cache hit repeated the degenerate split
        CHECK(cache.GetTelemetry().hits == 0);
        CHECK(ctrl.Stats().degenerateRootCount == 2);
        CHECK(ctrl.Stats().refitCount == ctrl.Stats().neuralRefitCount + ctrl.Stats().sahFallbackCount);

        // A non-degenerate plane is accepted and cached; the next frame hits.
        stub.offset = 0.5f;
        CHECK(ctrl.Refit(tris, cam) == true);
        CHECK(cache.GetTelemetry().insertions == 1);
        CHECK(ctrl.Refit(tris, cam) == true);
        CHECK(ctrl.LastFrameTelemetry().cacheHit == true);
        CHECK(stub.calls == 3);
    }

    // (b) cameraDirtySkip: the rejected anchor is dropped, so an unmoved camera
    //     re-infers instead of reusing the degenerate plane.
    {
        DynamicPartitionController::Config cfg = MakeConfig();
        cfg.cameraDirtySkip = true;
        StubPredictor stub;
        stub.axis = 1;
        stub.offset = 0.95f;
        nosp::neural::PredictionCache cache;
        DynamicPartitionController ctrl(cfg);
        ctrl.SetPredictor(&stub);
        ctrl.SetPredictionCache(&cache);

        CHECK(ctrl.Refit(tris, cam) == false);
        CHECK(ctrl.Refit(tris, cam) == false);
        CHECK(stub.calls == 2);
        CHECK(ctrl.LastFrameTelemetry().cameraDirtySkip == false);
        CHECK(ctrl.Stats().dirtySkipCount == 0);
        CHECK(ctrl.Stats().degenerateRootCount == 2);
    }

    std::printf("degenerate-not-cached: rejected planes are never stored, re-inferred and "
                "counted each time (PASS when no FAIL above)\n");
}

// ---------------------------------------------------------------------------
// 19 — camera-dirty check on the controller path (backlog prediction-cache
//      `camera-dirty-check`, Done-when "static camera -> 0 inferences/frame").
//      A static camera reuses the anchor (no lookup, no inference). Slow drift
//      accumulates against the anchor, not the last frame: 6 steps of 0.008 wu
//      (0.048) stay reused, the 7th (0.056 > 0.05) re-infers. The hit rate is
//      exposed through PredictionCacheHitRate().
// ---------------------------------------------------------------------------
void TestCameraDirtySkip() {
    const std::vector<Triangle> tris = MakeScene(20261031u, 256);
    const Camera3D camStatic = MakeCamera(0.0f, 4.0f, 12.0f, 0.0f, 0.0f, 0.0f);

    StubPredictor stub; // default logits: margin 0.2079
    stub.axis = 1;
    stub.offset = 0.6f;

    nosp::neural::PredictionCache cache;
    DynamicPartitionController::Config cfg = MakeConfig();
    cfg.cameraDirtySkip = true;
    DynamicPartitionController ctrl(cfg);
    ctrl.SetPredictor(&stub);
    ctrl.SetPredictionCache(&cache);

    // Frame 1: cold -> one lookup, one inference; the anchor is set.
    CHECK(ctrl.Refit(tris, camStatic) == true);
    CHECK(stub.calls == 1);
    CHECK(cache.GetTelemetry().lookups == 1);

    // 30 static frames: reused, no lookup, no inference.
    for (int f = 0; f < 30; ++f) {
        ctrl.AdvanceFrame();
        CHECK(ctrl.Refit(tris, camStatic) == true);
        CHECK(ctrl.LastFrameTelemetry().cameraDirtySkip == true);
        CHECK(ctrl.LastFrameTelemetry().inferenceRan == false);
        CHECK(ctrl.LastFrameTelemetry().neural == true);
    }
    CHECK(stub.calls == 1);
    CHECK(cache.GetTelemetry().lookups == 1);
    CHECK(ctrl.Stats().dirtySkipCount == 30);
    CHECK(std::fabs(ctrl.LastFrameTelemetry().confidenceMargin - 0.2079f) <= 1e-3f);

    // Slow drift measured against the anchor (the frame-1 camera).
    for (int k = 1; k <= 6; ++k) {
        Camera3D cam = camStatic;
        cam.position.x += 0.008f * static_cast<float>(k);
        cam.target.x += 0.008f * static_cast<float>(k);
        CHECK(ctrl.Refit(tris, cam) == true);
        CHECK(ctrl.LastFrameTelemetry().cameraDirtySkip == true);
    }
    CHECK(stub.calls == 1);

    // Step 7: 0.056 > 0.05 from the anchor -> dirty -> one lookup (a miss) and one inference.
    Camera3D cam7 = camStatic;
    cam7.position.x += 0.056f;
    cam7.target.x += 0.056f;
    CHECK(ctrl.Refit(tris, cam7) == true);
    CHECK(ctrl.LastFrameTelemetry().cameraDirtySkip == false);
    CHECK(ctrl.LastFrameTelemetry().inferenceRan == true);
    CHECK(stub.calls == 2);

    // The new anchor is cam7: the same pose is reused again.
    CHECK(ctrl.Refit(tris, cam7) == true);
    CHECK(ctrl.LastFrameTelemetry().cameraDirtySkip == true);
    CHECK(stub.calls == 2);

    CHECK(std::fabs(ctrl.PredictionCacheHitRate() - cache.GetTelemetry().GetHitRate()) <= 1e-12);

    std::printf("camera-dirty-skip: static camera -> 0 inferences over 30 frames, slow drift "
                "re-infers exactly at the anchor threshold (PASS when no FAIL above)\n");
}

// ---------------------------------------------------------------------------
// 20 — ModelSource::Oracle (backlog model-switch-handler, oracle source). The
//      oracle slot is separate from Model 1: selecting Oracle consults only the
//      injected oracle predictor, and with no oracle installed the refit is SAH.
// ---------------------------------------------------------------------------
void TestOracleSource() {
    const std::vector<Triangle> tris = MakeScene(20261032u, 256);
    const Camera3D cam = MakeCamera(0.0f, 4.0f, 12.0f, 0.0f, 0.0f, 0.0f);

    StubPredictor model1;
    model1.axis = 1;
    model1.offset = 0.55f;
    StubPredictor oracle;
    oracle.axis = 0;
    oracle.offset = 0.30f;

    DynamicPartitionController ctrl(MakeConfig());
    ctrl.SetPredictor(&model1);                 // Model 1 slot (default source)
    ctrl.SetModelSource(ModelSource::Oracle);
    ctrl.SetPredictor(&oracle);                 // oracle slot
    CHECK(ctrl.ModelSource() == ModelSource::Oracle);
    CHECK(ctrl.Refit(tris, cam) == true);
    CHECK(oracle.calls == 1);
    CHECK(model1.calls == 0);                   // Oracle never touches Model 1
    CHECK(ctrl.LastFrameTelemetry().proposedAxis == 0);
    CHECK(ctrl.LastFrameTelemetry().proposedOffset == 0.30f);

    ctrl.SetModelSource(ModelSource::Model1);
    CHECK(ctrl.Refit(tris, cam) == true);
    CHECK(model1.calls == 1);
    CHECK(oracle.calls == 1);

    // Oracle selected with no oracle installed: SAH, Model 1 not consulted.
    DynamicPartitionController empty(MakeConfig());
    empty.SetPredictor(&model1);
    empty.SetModelSource(ModelSource::Oracle);
    const int model1Before = model1.calls;
    CHECK(empty.Refit(tris, cam) == false);
    CHECK(model1.calls == model1Before);
    CHECK(empty.Stats().sahFallbackCount == 1);

    std::printf("oracle-source: Oracle slot isolated from Model 1, SAH when empty "
                "(PASS when no FAIL above)\n");
}

int main() {
    std::printf("Running dynamic-partition-controller tests...\n");
    std::fflush(nullptr); // warm stdio before any allocation-counting test

    TestGoldenPath();      // 1
    TestOffsetClamping();  // 2
    TestFallbacks();       // 3
    TestRefitThresholds(); // 4
    TestGeometryChangeInvalidatesGate();
    TestRuntimeSwitching();// 5
    TestChildBounds();     // 6
    TestZeroAllocRefit();  // 7
    TestDegenerate();      // 8
    TestDeterminism();     // 9
    TestOnnxContractConstants(); // 10
    TestModel1FallbackAndPositionUnits(); // 11
    TestLogitsPayloadReset(); // 12
    TestRefitCooldown();      // 13
    TestDegenerateForcedRoot(); // 14
    TestPredictionCacheStaticCamera(); // 15
    TestInferenceCacheIntegration();   // 16
    TestSoftmaxMarginGate();           // 17
    TestDegenerateProposalNotCached(); // 18
    TestCameraDirtySkip();             // 19
    TestOracleSource();                // 20

    std::printf("Checks: %d, Failures: %d\n", g_checks, g_failures);
    return g_failures == 0 ? 0 : 1;
}
