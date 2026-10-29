// Regression test for backlog `mingw-thread-exit-heap-corruption`.
//
// On MinGW g++ 14 the collector worker threads intermittently died with
// 0xc0000374 at thread exit. The suspects were non-trivially-destructible
// thread_local vectors in SplitConstrainedBuilder and OptimalSliceEvaluator,
// which were torn down as each thread exited. Those caches now live in
// caller-owned BuildArena scratch.
//
// This test reproduces the spawn / use / exit pattern: each round starts
// kThreads short-lived std::threads, every one runs the builder and the
// evaluator on a small scene with its own arena, the threads are joined, and
// the whole thing repeats kRounds times. Every worker result must be
// bit-identical to a single-thread reference computed before any worker exists.
//
// It cannot prove the crash is gone (that is a teardown race on one toolchain),
// but it exercises the exact pattern that triggered it, and any cross-thread
// state leak or output drift shows up as a mismatch.
//
// Worker threads never touch the shared check counters: each writes only its
// own Outcome slot, and all CHECKs run on the main thread after join().

#include "nosp/spatial/OptimalSliceEvaluator.hpp"
#include "nosp/spatial/SplitConstrainedBuilder.hpp"
#include "nosp/spatial/TraversalKernel.hpp"

#include <cstdint>
#include <cstdio>
#include <cstring>
#include <random>
#include <thread>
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

constexpr int kThreads = 64;
constexpr int kRounds = 20;
constexpr unsigned kSceneSeed = 2026u;

/// Everything one worker computes. Plain data: each worker owns one slot.
struct Outcome {
    FlatBVH bvh;                   ///< BuildWithSplit, first build on the arena
    FlatBVH bvhWarm;               ///< same build again on the now-warm arena
    std::vector<float> costVector; ///< EvaluateViewpoint axis family
    std::vector<float> viewDepthCostVector;
    float sahCost = 0.0f;
    float bestCost = 0.0f;
    float viewDepthBestCost = 0.0f;
};

/// Small deterministic volumetric scene (same construction as the evaluator suite).
std::vector<Triangle> MakeScene(int triangleCount) {
    std::mt19937 rng(kSceneSeed);
    std::uniform_real_distribution<float> pos(-1.0f, 1.0f);
    std::uniform_real_distribution<float> jitter(-0.03f, 0.03f);

    std::vector<Triangle> tris;
    tris.reserve(static_cast<std::size_t>(triangleCount));
    for (int i = 0; i < triangleCount; ++i) {
        const Vector3 c{ pos(rng), pos(rng), pos(rng) };
        Triangle t{};
        t.v0 = { c.x + jitter(rng), c.y + jitter(rng), c.z + jitter(rng) };
        t.v1 = { c.x + jitter(rng), c.y + jitter(rng), c.z + jitter(rng) };
        t.v2 = { c.x + jitter(rng), c.y + jitter(rng), c.z + jitter(rng) };
        tris.push_back(t);
    }
    return tris;
}

Camera3D MakeCamera() {
    Camera3D camera{};
    camera.position = { 0.0f, 0.0f, 6.0f };
    camera.target   = { 0.0f, 0.0f, 0.0f };
    camera.up       = { 0.0f, 1.0f, 0.0f };
    camera.fovy     = 45.0f;
    camera.projection = CAMERA_PERSPECTIVE;
    return camera;
}

/// The per-thread workload: one arena owned by this call, a forced build run
/// twice (cold then warm record cache), and one full viewpoint evaluation.
Outcome RunWorker(const std::vector<Triangle>& tris, const Camera3D& camera,
                  const EvaluatorConfig& cfg, const SplitPlane& plane) {
    Outcome out;
    BuildArena arena;
    out.bvh = SplitConstrainedBuilder::BuildWithSplit(tris, plane, cfg.buildConfig, arena);
    out.bvhWarm = SplitConstrainedBuilder::BuildWithSplit(tris, plane, cfg.buildConfig, arena);

    const EvaluationResult res = OptimalSliceEvaluator::EvaluateViewpoint(tris, camera, cfg);
    out.costVector = res.costVector;
    out.viewDepthCostVector = res.viewDepthCostVector;
    out.sahCost = res.sahCost;
    out.bestCost = res.bestSplit.cost;
    out.viewDepthBestCost = res.viewDepthBestCost;
    return out;
}

bool SameFloats(const std::vector<float>& a, const std::vector<float>& b) {
    return a.size() == b.size() &&
           (a.empty() || std::memcmp(a.data(), b.data(), a.size() * sizeof(float)) == 0);
}

bool SameFloat(float a, float b) {
    return std::memcmp(&a, &b, sizeof(float)) == 0;
}

// Same comparison convention as tests/spatial/test_split_constrained_builder.cpp.
bool SameBvh(const FlatBVH& a, const FlatBVH& b) {
    return a.nodes.size() == b.nodes.size() &&
           a.primIndices.size() == b.primIndices.size() &&
           (a.nodes.empty() ||
            std::memcmp(a.nodes.data(), b.nodes.data(), a.nodes.size() * sizeof(BvhNode)) == 0) &&
           (a.primIndices.empty() ||
            std::memcmp(a.primIndices.data(), b.primIndices.data(),
                        a.primIndices.size() * sizeof(std::uint32_t)) == 0);
}

bool SameOutcome(const Outcome& a, const Outcome& b) {
    return SameBvh(a.bvh, b.bvh) && SameBvh(a.bvhWarm, b.bvhWarm) &&
           SameFloats(a.costVector, b.costVector) &&
           SameFloats(a.viewDepthCostVector, b.viewDepthCostVector) &&
           SameFloat(a.sahCost, b.sahCost) && SameFloat(a.bestCost, b.bestCost) &&
           SameFloat(a.viewDepthBestCost, b.viewDepthBestCost);
}

} // namespace

int main() {
    const std::vector<Triangle> tris = MakeScene(400);
    const Camera3D camera = MakeCamera();
    EvaluatorConfig cfg{};
    cfg.rayGridResolution = 16; // profiler floor: keeps each evaluation small
    cfg.stepCount = 8;
    const BoundingBox bounds = OptimalSliceEvaluator::ComputeSceneBounds(tris);
    const SplitPlane plane = SplitPlane::AxisAligned(0, bounds, 0.5f);

    // Single-thread reference, computed on the main thread before any worker runs.
    const Outcome reference = RunWorker(tris, camera, cfg, plane);
    CHECK(HasUsableRoot(reference.bvh));
    CHECK(reference.costVector.size() == 3 * (cfg.stepCount + 1));
    CHECK(!reference.viewDepthCostVector.empty());

    for (int round = 0; round < kRounds; ++round) {
        std::vector<Outcome> outcomes(static_cast<std::size_t>(kThreads));
        std::vector<std::thread> workers;
        workers.reserve(static_cast<std::size_t>(kThreads));
        for (int t = 0; t < kThreads; ++t) {
            workers.emplace_back([&outcomes, &tris, &camera, &cfg, &plane, t] {
                outcomes[static_cast<std::size_t>(t)] = RunWorker(tris, camera, cfg, plane);
            });
        }
        for (std::thread& w : workers) w.join();

        for (const Outcome& o : outcomes) {
            CHECK(SameOutcome(o, reference));
        }
    }

    std::printf("thread-exit-scratch: %d threads x %d rounds, %d checks, %d failures\n",
                kThreads, kRounds, g_checks, g_failures);
    if (g_failures == 0) {
        std::printf("test_thread_exit_scratch: PASS\n");
    }
    return g_failures == 0 ? 0 : 1;
}
