// Tests for nosp::neural::StructureSwitchController, LookupStructurePredictor and
// nosp::spatial::GradientSwitchIndex (backlog `partitioner-gradient`, sub-task
// switch-controller-and-index): BruteForce parity of every slot, K-frame
// hysteresis without flicker, a switch that is only an index swap, deterministic
// argmax/argmin and ties, refusal of bad inputs, allocation-free Update/Query.

#include "nosp/neural/StructureSwitchController.hpp"
#include "nosp/render/FrustumExtractor.hpp"
#include "nosp/spatial/GradientSwitchIndex.hpp"
#include "nosp/spatial/PartitionConfigSchema.hpp"

#include "../NoAllocTestHarness.hpp"

#include <algorithm>
#include <cmath>
#include <cstdint>
#include <cstdio>
#include <limits>
#include <memory>
#include <stdexcept>
#include <vector>

using namespace nosp;
using namespace nosp::neural;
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

#define CHECK_THROWS(expr)                                                           \
    do {                                                                             \
        bool threw_ = false;                                                         \
        try { (void)(expr); } catch (const std::invalid_argument&) { threw_ = true; } \
        CHECK(threw_);                                                               \
    } while (0)

struct Lcg {
    std::uint32_t state;
    float Next() { // [-1, 1)
        state = state * 1664525u + 1013904223u;
        return static_cast<float>(state >> 8) / static_cast<float>(1u << 24) * 2.0f - 1.0f;
    }
};

std::vector<Triangle> MakeMesh(std::uint32_t count) {
    Lcg rng{ 4242u };
    std::vector<Triangle> tris;
    tris.reserve(count);
    for (std::uint32_t t = 0; t < count; ++t) {
        const Vector3 c{ rng.Next(), rng.Next(), rng.Next() };
        Triangle tri{};
        tri.v0 = Vector3{ c.x + 0.10f * rng.Next(), c.y + 0.10f * rng.Next(), c.z + 0.10f * rng.Next() };
        tri.v1 = Vector3{ c.x + 0.10f * rng.Next(), c.y + 0.10f * rng.Next(), c.z + 0.10f * rng.Next() };
        tri.v2 = Vector3{ c.x + 0.10f * rng.Next(), c.y + 0.10f * rng.Next(), c.z + 0.10f * rng.Next() };
        tris.push_back(tri);
    }
    return tris;
}

Camera3D CameraAt(Vector3 p) {
    Camera3D cam{};
    cam.position = p;
    cam.target = Vector3{ 0.0f, 0.0f, 0.0f };
    cam.up = Vector3{ 0.0f, 1.0f, 0.0f };
    cam.fovy = 60.0f;
    return cam;
}

Frustum FrustumOf(const Camera3D& cam) {
    return render::MakeFrustumFromCamera(cam, 1.5f, 0.1f, 50.0f);
}

/// A predictor with scripted scores, for the tie/cost/margin/refusal cases.
class ScriptedPredictor final : public StructurePredictor {
public:
    ScriptedPredictor(std::uint32_t cells, std::uint32_t slots, ScoreKind kind)
        : scores(cells * slots, 0.0f), cells_(cells), slots_(slots), kind_(kind) {}
    std::uint32_t CellCount() const noexcept override { return cells_; }
    std::uint32_t SlotCount() const noexcept override { return slots_; }
    ScoreKind Kind() const noexcept override { return kind_; }
    bool Predict(const Camera3D&, std::uint8_t, std::span<float> out) noexcept override {
        if (!available) return false;
        std::copy(scores.begin(), scores.end(), out.begin());
        return true;
    }
    std::vector<float> scores;
    bool available = true;
private:
    std::uint32_t cells_, slots_;
    ScoreKind kind_;
};

/// Slot 0 labelled at +x, slot 1 at -x (one cell, one level).
LabelTable TwoRegionTable(std::uint32_t slots) {
    LabelTable table(1, slots, 2, Vector3{ 0.0f, 0.0f, 0.0f });
    const std::uint16_t w0[] = { 0 };
    const std::uint16_t w1[] = { 1 };
    for (std::uint8_t level = 0; level < 2; ++level) {
        table.AddPose(level, Vector3{ 3.0f, 0.0f, 0.0f }, w0);
        table.AddPose(level, Vector3{ -3.0f, 0.0f, 0.0f }, w1);
    }
    return table;
}

PartitionerBucket MakeBucket(const std::vector<Triangle>& tris) {
    return PartitionerBucket::Build(tris, PartitionerBucket::DefaultSpecs(), PartitionConfig{});
}

std::unique_ptr<GradientSwitchIndex> MakeIndex(const std::vector<Triangle>& tris,
                                               const SwitchConfig& cfg = {}) {
    PartitionerBucket bucket = MakeBucket(tris);
    const std::uint32_t slots = bucket.Size();
    auto predictor = std::make_unique<LookupStructurePredictor>(TwoRegionTable(slots));
    return std::make_unique<GradientSwitchIndex>(std::move(bucket), std::move(predictor), cfg);
}

// ---------------------------------------------------------------------------

void TestSwitchIndexParity() {
    const auto tris = MakeMesh(160);
    auto index = MakeIndex(tris);
    const std::uint16_t slots = index->Bucket().Size();
    CHECK(slots >= 2); // flatbvh leaf 4 / 8 / 16 are always exportable

    BruteForceIndex oracle;
    oracle.Build(index->Bucket().ObjectBoxes());

    Lcg rng{ 99u };
    std::vector<std::size_t> expected, got;
    expected.reserve(tris.size());
    got.reserve(tris.size());
    std::size_t nonEmpty = 0;
    for (int f = 0; f < 128; ++f) {
        Camera3D cam = CameraAt(Vector3{ 4.0f * rng.Next(), 4.0f * rng.Next(), 4.0f * rng.Next() });
        if (std::fabs(cam.position.x) + std::fabs(cam.position.y) + std::fabs(cam.position.z) < 0.5f) continue;
        const Frustum fr = FrustumOf(cam);
        oracle.QuerySorted(fr, expected);
        if (!expected.empty()) ++nonEmpty;
        for (std::uint16_t s = 0; s < slots; ++s) {
            index->QuerySlot(s, fr, got);
            std::sort(got.begin(), got.end());
            CHECK(got == expected);
        }
        // The delegating Query follows the controller's active slot.
        (void)index->SetView(cam, 0);
        index->QuerySorted(fr, got);
        CHECK(got == expected);
    }
    CHECK(nonEmpty > 16); // the frusta actually see something
    // Out-of-range slot: empty, not a crash.
    index->QuerySlot(slots, FrustumOf(CameraAt(Vector3{ 3, 0, 0 })), got);
    CHECK(got.empty());
}

void TestHysteresisNoFlicker() {
    const auto tris = MakeMesh(64);
    auto index = MakeIndex(tris); // K = 3, margin 0
    const Camera3D plus = CameraAt(Vector3{ 3.0f, 0.0f, 0.0f });
    const Camera3D minus = CameraAt(Vector3{ -3.0f, 0.0f, 0.0f });

    index->SetView(plus, 0);
    CHECK(index->ActiveSlot() == 0);
    CHECK(index->Controller().Telemetry().switches == 0); // initialisation is not a switch

    // Winner alternates every frame for 100 frames: never reaches K -> 0 switches.
    for (int f = 0; f < 100; ++f) index->SetView((f % 2 == 0) ? minus : plus, 0);
    CHECK(index->Controller().Telemetry().switches == 0);
    CHECK(index->ActiveSlot() == 0);

    // Two frames at the new region: still held. Third frame: exactly one switch.
    index->SetView(minus, 0);
    index->SetView(minus, 0);
    CHECK(index->ActiveSlot() == 0);
    CHECK(index->Controller().Telemetry().switches == 0);
    const bool changed = index->SetView(minus, 0);
    CHECK(changed);
    CHECK(index->ActiveSlot() == 1);
    CHECK(index->Controller().Telemetry().switches == 1);
    for (int f = 0; f < 20; ++f) index->SetView(minus, 0);
    CHECK(index->Controller().Telemetry().switches == 1);

    // Jitter around the x = 0 border with a 2-frame dwell on each side: below K,
    // so the cell holds slot 1 throughout (<= 1 switch per cell overall).
    for (int f = 0; f < 60; ++f) {
        const bool onPlus = (f / 2) % 2 == 0;
        index->SetView(onPlus ? CameraAt(Vector3{ 0.01f, 0.0f, 3.0f }) : CameraAt(Vector3{ -0.01f, 0.0f, 3.0f }), 0);
    }
    CHECK(index->Controller().Telemetry().switches <= 1);
}

void TestMarginGate() {
    ScriptedPredictor pred(1, 2, ScoreKind::Logits);
    SwitchConfig cfg;
    cfg.marginThreshold = 0.5f;
    StructureSwitchController ctl(pred, 2, cfg);
    const Camera3D cam = CameraAt(Vector3{ 1, 0, 0 });

    pred.scores = { 1.0f, 0.0f };
    ctl.Update(cam, 0);
    CHECK(ctl.ActiveSlots()[0] == 0);

    pred.scores = { 0.0f, 0.2f }; // winner 1, softmax margin ~0.1 < 0.5
    for (int f = 0; f < 10; ++f) ctl.Update(cam, 0);
    CHECK(ctl.ActiveSlots()[0] == 0);
    CHECK(ctl.Telemetry().marginHolds > 0);

    pred.scores = { 0.0f, 4.0f }; // margin ~0.96
    for (int f = 0; f < 3; ++f) ctl.Update(cam, 0);
    CHECK(ctl.ActiveSlots()[0] == 1);
    CHECK(ctl.Telemetry().switches == 1);
}

void TestSwitchIsIndexSwap() {
    const auto tris = MakeMesh(96);
    auto index = MakeIndex(tris);
    const auto trees = index->Bucket().Trees();
    std::vector<const void*> nodeAddr, primAddr;
    std::vector<std::size_t> nodeCount;
    for (const CountedTree& t : trees) {
        nodeAddr.push_back(t.nodes.data());
        primAddr.push_back(t.primIndices.data());
        nodeCount.push_back(t.nodes.size());
    }
    const std::size_t memBefore = index->MemoryUsage();
    const auto* slotsBefore = index->Controller().ActiveSlots().data();

    index->SetView(CameraAt(Vector3{ 3, 0, 0 }), 0);
    const std::uint16_t a = index->ActiveSlot();
    for (int f = 0; f < 3; ++f) index->SetView(CameraAt(Vector3{ -3, 0, 0 }), 0);
    const std::uint16_t b = index->ActiveSlot();
    CHECK(a != b);
    CHECK(index->Controller().ActiveSlots().data() == slotsBefore); // same array, one element written

    const auto after = index->Bucket().Trees();
    CHECK(after.size() == trees.size());
    for (std::size_t i = 0; i < after.size(); ++i) {
        CHECK(static_cast<const void*>(after[i].nodes.data()) == nodeAddr[i]);
        CHECK(static_cast<const void*>(after[i].primIndices.data()) == primAddr[i]);
        CHECK(after[i].nodes.size() == nodeCount[i]);
    }
    CHECK(index->MemoryUsage() == memBefore);
}

void TestArgBestAndTies() {
    const float logits[] = { 1.0f, 3.0f, 3.0f, 2.0f };
    CHECK(StructureSwitchController::ArgBest(logits, ScoreKind::Logits) == 1); // tie -> lowest slot
    const float costs[] = { 2.0f, 1.0f, 1.0f, 3.0f };
    CHECK(StructureSwitchController::ArgBest(costs, ScoreKind::Costs) == 1);
    const float nan = std::numeric_limits<float>::quiet_NaN();
    const float inf = std::numeric_limits<float>::infinity();
    const float masked[] = { -inf, nan, 0.5f, -inf };
    CHECK(StructureSwitchController::ArgBest(masked, ScoreKind::Logits) == 2);
    const float none[] = { nan, -inf, nan };
    CHECK(StructureSwitchController::ArgBest(none, ScoreKind::Logits) == -1);

    // A costs predictor with tied minima picks the lowest slot, every run.
    ScriptedPredictor pred(1, 4, ScoreKind::Costs);
    pred.scores = { 5.0f, 2.0f, 2.0f, 9.0f };
    for (int run = 0; run < 3; ++run) {
        StructureSwitchController ctl(pred, 4);
        ctl.Update(CameraAt(Vector3{ 1, 0, 0 }), 0);
        CHECK(ctl.ActiveSlots()[0] == 1);
    }

    // No prediction: hold, count it, never crash.
    StructureSwitchController ctl(pred, 4);
    pred.available = false;
    CHECK(ctl.Update(CameraAt(Vector3{ 1, 0, 0 }), 0) == 0);
    CHECK(ctl.Telemetry().noPrediction == 1);
    CHECK(!ctl.Initialised());

    // Lookup nearest: same camera, same level -> same answer; ties to earliest pose.
    LabelTable table(1, 2, 1, Vector3{ 0, 0, 0 });
    const std::uint16_t w0[] = { 0 };
    const std::uint16_t w1[] = { 1 };
    table.AddPose(0, Vector3{ 1, 0, 0 }, w0);
    table.AddPose(0, Vector3{ 2, 0, 0 }, w1); // same direction as pose 0
    LookupStructurePredictor lookup(table);
    CHECK(lookup.NearestPose(CameraAt(Vector3{ 5, 0, 0 }), 0) == 0);
    CHECK(lookup.NearestPose(CameraAt(Vector3{ 5, 0, 0 }), 3) == -1); // level without poses

    bool oob = false;
    const float shells[] = { 1.0f, 2.0f, 4.0f };
    CHECK(DepthLevelForDistance(2.2f, shells, &oob) == 1 && !oob);
    CHECK(DepthLevelForDistance(100.0f, shells, &oob) == 2 && oob);
    CHECK(DepthLevelForDistance(0.1f, shells, &oob) == 0 && oob);
}

void TestRefusals() {
    // Table validation.
    CHECK_THROWS(LabelTable(0, 2, 1, Vector3{ 0, 0, 0 }));
    CHECK_THROWS(LabelTable(1, 0, 1, Vector3{ 0, 0, 0 }));
    LabelTable table(2, 3, 2, Vector3{ 0, 0, 0 });
    const std::uint16_t okWin[] = { 0, 2 };
    const std::uint16_t unknown[] = { 0, 3 };   // slot 3 does not exist
    const std::uint16_t shortWin[] = { 0 };
    CHECK_THROWS(table.AddPose(0, Vector3{ 1, 0, 0 }, unknown));
    CHECK_THROWS(table.AddPose(0, Vector3{ 1, 0, 0 }, shortWin));
    CHECK_THROWS(table.AddPose(2, Vector3{ 1, 0, 0 }, okWin));          // level out of range
    CHECK_THROWS(table.AddPose(0, Vector3{ 0, 0, 0 }, okWin));          // at the centre
    CHECK(table.PoseCount() == 0);

    // Empty table -> predictor refused.
    CHECK_THROWS(LookupStructurePredictor(table));

    // Controller: slot-count mismatch / zero.
    LabelTable one(1, 2, 1, Vector3{ 0, 0, 0 });
    const std::uint16_t w[] = { 1 };
    one.AddPose(0, Vector3{ 1, 0, 0 }, w);
    LookupStructurePredictor lookup(one);
    CHECK_THROWS(StructureSwitchController(lookup, 3));
    CHECK_THROWS(StructureSwitchController(lookup, 0));
    ScriptedPredictor noCells(0, 2, ScoreKind::Logits);
    CHECK_THROWS(StructureSwitchController(noCells, 2));

    // Index: null predictor, multi-cell predictor, slot-count mismatch, empty bucket.
    const auto tris = MakeMesh(32);
    CHECK_THROWS(GradientSwitchIndex(MakeBucket(tris), nullptr));
    CHECK_THROWS(GradientSwitchIndex(MakeBucket(tris),
                                     std::make_unique<ScriptedPredictor>(2, MakeBucket(tris).Size(), ScoreKind::Logits)));
    CHECK_THROWS(GradientSwitchIndex(MakeBucket(tris),
                                     std::make_unique<ScriptedPredictor>(1, MakeBucket(tris).Size() + 1, ScoreKind::Logits)));
    CHECK_THROWS(GradientSwitchIndex(PartitionerBucket::Build(tris, std::span<const BucketSlotSpec>{}, PartitionConfig{}),
                                     std::make_unique<ScriptedPredictor>(1, 1, ScoreKind::Logits)));

    // Loader: missing file -> false + message, table untouched.
    LabelTable loaded(1, 1, 1, Vector3{ 0, 0, 0 });
    std::string error;
    CHECK(!LoadLabelTableFromRecords("does/not/exist/records.bin", GradientWorkload::RayTraversal, loaded, error));
    CHECK(!error.empty());
}

void TestNoAllocSteadyState() {
    const auto tris = MakeMesh(128);
    auto index = MakeIndex(tris);
    std::vector<std::size_t> out;
    out.reserve(tris.size());

    const Camera3D cams[] = { CameraAt(Vector3{ 3, 0.5f, 0 }), CameraAt(Vector3{ -3, 0.5f, 0 }),
                              CameraAt(Vector3{ 0, 3, 1 }) };
    std::vector<Frustum> frusta;
    for (const Camera3D& c : cams) frusta.push_back(FrustumOf(c));

    // Warm-up (also initialises the controller and the mailbox epochs).
    for (int i = 0; i < 6; ++i) {
        index->SetView(cams[i % 3], 0);
        index->Query(frusta[i % 3], out);
    }

    NOSP_EXPECT_NO_ALLOC({
        for (int i = 0; i < 3000; ++i) {
            // Dwell 4 frames per camera so real switches happen inside the loop.
            const int k = (i / 4) % 3;
            (void)index->SetView(cams[k], static_cast<std::uint8_t>(i & 1));
            index->Query(frusta[k], out);
        }
    });
    CHECK(index->Controller().Telemetry().switches > 0); // the loop did switch
}

} // namespace

int main() {
    TestSwitchIndexParity();
    TestHysteresisNoFlicker();
    TestMarginGate();
    TestSwitchIsIndexSwap();
    TestArgBestAndTies();
    TestRefusals();
    TestNoAllocSteadyState();

    std::printf("structure_switch_controller: %d checks, %d failures\n", g_checks, g_failures);
    return (g_failures == 0 && nosp::test::GetFailureCount() == 0) ? 0 : 1;
}
