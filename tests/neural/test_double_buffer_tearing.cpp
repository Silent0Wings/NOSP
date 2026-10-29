// test_double_buffer_tearing.cpp -- runtime-latency-zero-alloc-bridge
// `double-buffer-tearing-test`.
//
// 300 scripted frames drive DynamicPartitionController with a SplitStabilizer
// attached, a refit cooldown, a moving orbit camera and a scene that is edited
// every 12 frames (InvalidateRefit). Each frame:
//   * the active tree is CurrentTree() and its generation is Stats().refitCount
//     (the number of trees published; no new accessor was needed);
//   * the frame's visible set, traversed through THAT tree over the geometry
//     the tree was built from, must equal the BruteForceIndex oracle on the
//     same geometry;
//   * the tree content may change only on a frame whose generation advanced
//     (no torn / half-published tree between refits).
// Mutation checks prove the test can see a wrong buffer: pairing the active
// tree with the previous generation's geometry (a stale/back buffer) must
// mismatch on some frame, and a tree snapshot from an older generation queried
// against the current geometry must mismatch too.

#include "nosp/neural/DynamicPartitionController.hpp"
#include "nosp/neural/SplitStabilizer.hpp"
#include "nosp/render/FrustumExtractor.hpp"
#include "nosp/spatial/SpatialIndex.hpp"
#include "nosp/spatial/TraversalKernel.hpp"

#include <algorithm>
#include <cmath>
#include <cstdint>
#include <cstdio>
#include <random>
#include <span>
#include <vector>

using nosp::neural::DynamicPartitionController;
using nosp::neural::SplitPrediction;
using nosp::neural::SplitPredictor;
using nosp::neural::SplitStabilizer;
using nosp::neural::SplitStabilizerConfig;
using nosp::spatial::BruteForceIndex;
using nosp::spatial::FlatBVH;
using nosp::spatial::Frustum;
using nosp::spatial::Triangle;

namespace {

int g_failures = 0, g_checks = 0;
#define CHECK(c) do { ++g_checks; if (!(c)) { ++g_failures; std::fprintf(stderr, "FAIL %s:%d: %s\n", __FILE__, __LINE__, #c); } } while (0)

constexpr int kFrames = 300;

BoundingBox TriBox(const Triangle& t) {
    BoundingBox b{ t.v0, t.v0 };
    for (const Vector3& v : { t.v1, t.v2 }) {
        b.min = { std::min(b.min.x, v.x), std::min(b.min.y, v.y), std::min(b.min.z, v.z) };
        b.max = { std::max(b.max.x, v.x), std::max(b.max.y, v.y), std::max(b.max.z, v.z) };
    }
    return b;
}

std::vector<BoundingBox> Boxes(const std::vector<Triangle>& tris) {
    std::vector<BoundingBox> out;
    out.reserve(tris.size());
    for (const Triangle& t : tris) out.push_back(TriBox(t));
    return out;
}

/// Frustum visibility through a FlatBVH: subtree pruned by node box, leaf
/// primitives exact-tested on their triangle AABB. Returns the sorted id set.
std::vector<std::size_t> QueryTree(const FlatBVH& bvh, const std::vector<BoundingBox>& boxes,
                                   const Frustum& fr) {
    std::vector<std::size_t> out;
    if (bvh.nodes.empty()) return out;
    std::vector<std::uint32_t> stack{ 0 };
    while (!stack.empty()) {
        const nosp::spatial::BvhNode& n = bvh.nodes[stack.back()];
        stack.pop_back();
        if (!fr.Intersects(n.box)) continue;
        if (n.count > 0) {
            for (std::uint32_t i = 0; i < n.count; ++i) {
                const std::uint32_t id = bvh.primIndices[n.leftOrFirst + i];
                if (id < boxes.size() && fr.Intersects(boxes[id])) out.push_back(id);
            }
        } else {
            stack.push_back(n.leftOrFirst);
            stack.push_back(n.leftOrFirst + 1);
        }
    }
    std::sort(out.begin(), out.end());
    return out;
}

std::vector<std::size_t> Oracle(const std::vector<BoundingBox>& boxes, const Frustum& fr) {
    BruteForceIndex bf;
    bf.Build(boxes);
    std::vector<std::size_t> out;
    bf.QuerySorted(fr, out);
    return out;
}

std::uint64_t Hash(const FlatBVH& t) {
    std::uint64_t h = 1469598103934665603ull;
    auto mix = [&](const void* p, std::size_t n) {
        const unsigned char* c = static_cast<const unsigned char*>(p);
        for (std::size_t i = 0; i < n; ++i) { h ^= c[i]; h *= 1099511628211ull; }
    };
    for (const auto& n : t.nodes) { mix(&n.box, sizeof(n.box)); mix(&n.leftOrFirst, 4); mix(&n.count, 2); }
    mix(t.primIndices.data(), t.primIndices.size() * 4);
    return h;
}

/// Wobbling predictor: the proposal drifts every call so the stabilizer both
/// accepts and suppresses rebuilds over the run.
struct WobblePredictor : SplitPredictor {
    int calls = 0;
    bool Predict(std::span<const float>, SplitPrediction& out) override {
        out.axis = (calls / 7) % 3;
        out.offset = 0.3f + 0.4f * (0.5f + 0.5f * std::sin(0.9f * static_cast<float>(calls)));
        out.axisLogits = { 0.1f, 0.1f, 0.1f };
        out.axisLogits[static_cast<std::size_t>(out.axis)] = 2.0f;
        out.axisLogitCount = 3;
        out.valid = true;
        ++calls;
        return true;
    }
    const char* Name() const noexcept override { return "wobble"; }
};

Camera3D CameraAt(int frame) {
    const float a = 0.045f * static_cast<float>(frame);
    Camera3D c{};
    c.position = { 14.0f * std::cos(a), 4.0f + 3.0f * std::sin(0.5f * a), 14.0f * std::sin(a) };
    c.target = { 0.0f, 0.0f, 0.0f };
    c.up = { 0.0f, 1.0f, 0.0f };
    c.fovy = 35.0f; // narrow: partial culling from every pose
    c.projection = CAMERA_PERSPECTIVE;
    return c;
}

void Edit(std::vector<Triangle>& tris, std::mt19937& rng) {
    std::uniform_real_distribution<float> d(-4.0f, 4.0f);
    for (std::size_t i = 0; i < tris.size(); i += 3) {
        const float dx = d(rng), dy = d(rng), dz = d(rng);
        for (Vector3* v : { &tris[i].v0, &tris[i].v1, &tris[i].v2 }) { v->x += dx; v->y += dy; v->z += dz; }
    }
}

void TestTearing() {
    std::mt19937 rng(20261028u);
    std::uniform_real_distribution<float> pos(-9.0f, 9.0f);
    std::vector<Triangle> tris(400);
    for (Triangle& t : tris) {
        const float cx = pos(rng), cy = pos(rng), cz = pos(rng);
        t.v0 = { cx + 0.4f, cy, cz }; t.v1 = { cx, cy + 0.4f, cz }; t.v2 = { cx - 0.4f, cy - 0.4f, cz };
    }

    DynamicPartitionController::Config cfg;
    cfg.bounds = { { 0.0f, 0.0f, 0.0f }, 12.0f };
    cfg.minFramesBetweenRefits = 2;
    cfg.maxPositionDeltaR = 0.05f;
    DynamicPartitionController ctrl(cfg);
    WobblePredictor pred;
    ctrl.SetPredictor(&pred);
    SplitStabilizerConfig sc;
    sc.maxRebuildsPerSec = 10;
    SplitStabilizer stab(sc);
    ctrl.SetStabilizer(&stab);

    // Per-generation records: the geometry the tree was built from + a tree copy.
    struct Gen { std::vector<BoundingBox> boxes; FlatBVH tree; };
    std::vector<Gen> gens; // index = generation - 1
    std::uint64_t lastGen = 0;
    std::uint64_t lastHash = 0;
    int mismatches = 0, tornFrames = 0, refitFrames = 0, holdFrames = 0;
    int staleBufferDetected = 0, staleGeomDetected = 0;

    for (int f = 0; f < kFrames; ++f) {
        if (f > 0 && f % 12 == 0) { Edit(tris, rng); ctrl.InvalidateRefit(); }
        const Camera3D cam = CameraAt(f);
        ctrl.AdvanceFrame();
        ctrl.SetFrameTimeSec(static_cast<double>(f) / 60.0);
        if (ctrl.ShouldRefit(cam)) (void)ctrl.Refit(tris, cam);

        const std::uint64_t gen = ctrl.Stats().refitCount;
        const std::uint64_t h = Hash(ctrl.CurrentTree());
        if (gen != lastGen) {
            CHECK(gen == lastGen + 1); // one tree per refit
            gens.push_back({ Boxes(tris), ctrl.CurrentTree() }); // refit read `tris` as it is now
            ++refitFrames;
        } else {
            ++holdFrames;
            if (h != lastHash) ++tornFrames; // content moved without a published generation
        }
        lastGen = gen; lastHash = h;
        if (gen == 0) continue;

        const Gen& active = gens[gen - 1];
        const Frustum fr = nosp::render::MakeFrustumFromCamera(cam, 16.0f / 9.0f, 0.1f, 60.0f);
        const auto expect = Oracle(active.boxes, fr);
        const auto got = QueryTree(ctrl.CurrentTree(), active.boxes, fr);
        if (got != expect) ++mismatches;

        // Mutation 1: the previous generation's geometry paired with the active tree.
        if (gen >= 2) {
            const Gen& prev = gens[gen - 2];
            if (QueryTree(ctrl.CurrentTree(), prev.boxes, fr) != Oracle(prev.boxes, fr)) ++staleBufferDetected;
            // Mutation 2: an older tree snapshot queried over the active geometry.
            if (QueryTree(prev.tree, active.boxes, fr) != expect) ++staleGeomDetected;
        }
    }

    std::printf("tearing: %d frames, generations %llu (refit frames %d, hold frames %d), "
                "stabilizer suppressed %llu, oracle mismatches %d, torn frames %d, "
                "mutation detections: stale-buffer %d, stale-tree %d\n",
                kFrames, static_cast<unsigned long long>(lastGen), refitFrames, holdFrames,
                static_cast<unsigned long long>(stab.GetTelemetry().suppressedRebuildCount),
                mismatches, tornFrames, staleBufferDetected, staleGeomDetected);

    CHECK(mismatches == 0);
    CHECK(tornFrames == 0);
    CHECK(refitFrames >= 8);          // the script really refit several times
    CHECK(holdFrames >= 100);         // and really held a tree across frames
    CHECK(stab.GetTelemetry().suppressedRebuildCount > 0); // the stabilizer was exercised
    CHECK(staleBufferDetected > 0);   // the oracle comparison can see a wrong buffer
    CHECK(staleGeomDetected > 0);
}

} // namespace

int main() {
    TestTearing();
    std::printf("double_buffer_tearing: %d checks, %d failures\n", g_checks, g_failures);
    return g_failures == 0 ? 0 : 1;
}
