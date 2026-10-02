// Tests for pca-oriented-partitioner —
// .ignore/implementation/plan_pca_oriented_partitioner.md (stages 1-2).
//
// Self-contained house CHECK harness copied from the reference implementation
// tests/spatial/test_baseline_static_partitioner.cpp: local CHECK macro over
// g_checks/g_failures, process-wide operator new counter, fixed-seed
// mt19937 scene generators, own main(), exit 0/1. No framework, no timing.
//
// This file codes against include/nosp/spatial/PCAOrientedIndex.hpp and
// SpatialIndex.hpp only, and NEVER calls a raylib/raymath FUNCTION — only the
// Vector3 / BoundingBox PODs that nosp/Core.hpp pulls in through raylib.h.
// Every frustum is synthesized locally (camera -> 6 planes, Gribb-Hartmann
// with identity projection, same builder as the baseline suite) and the SAME
// Frustum objects are handed to the oracle and to the index: set parity is
// only meaningful under byte-identical inputs.

#include "nosp/spatial/PCAOrientedIndex.hpp"
#include "nosp/spatial/SpatialIndex.hpp"

#include <algorithm>
#include <cmath>
#include <cstddef>
#include <cstdint>
#include <cstdio>
#include <cstdlib>
#include <cstring>
#include <new>
#include <random>
#include <span>
#include <string>
#include <utility>
#include <vector>

using nosp::spatial::BruteForceIndex;
using nosp::spatial::Frustum;
using nosp::spatial::IConfigurable;
using nosp::spatial::PartitionConfig;
using nosp::spatial::PCAOrientedIndex;
using nosp::spatial::SpatialIndex;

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

// ---- process-wide heap allocation counter (profiler-suite pattern) ----------
// Constant-initialized so it is valid before any dynamic initialization.
static std::size_t g_allocCount = 0;

} // namespace

void* operator new(std::size_t n) {
    ++g_allocCount;
    if (void* p = std::malloc(n ? n : 1)) return p;
    throw std::bad_alloc();
}
void* operator new[](std::size_t n) {
    ++g_allocCount;
    if (void* p = std::malloc(n ? n : 1)) return p;
    throw std::bad_alloc();
}
void operator delete(void* p) noexcept { std::free(p); }
void operator delete(void* p, std::size_t) noexcept { std::free(p); }
void operator delete[](void* p) noexcept { std::free(p); }
void operator delete[](void* p, std::size_t) noexcept { std::free(p); }

namespace {

// --- test constants ----------------------------------------------------------
constexpr int kFrusta = 256;          // seeded orbit frusta per scene
constexpr int kDegenerateFrusta = 64; // smaller sweep for the degenerate scenes
constexpr int kUpdateCount = 100;     // seeded updates (matches baseline T3)
constexpr float kPi = 3.14159265358979323846f;

// --- small local math (tests must not call raylib/raymath functions) ---------
float Dot3(const Vector3& a, const Vector3& b) {
    return a.x * b.x + a.y * b.y + a.z * b.z;
}

Vector3 Sub3(const Vector3& a, const Vector3& b) {
    return { a.x - b.x, a.y - b.y, a.z - b.z };
}

Vector3 Cross3(const Vector3& a, const Vector3& b) {
    return { a.y * b.z - a.z * b.y,
             a.z * b.x - a.x * b.z,
             a.x * b.y - a.y * b.x };
}

float Len3(const Vector3& v) {
    return std::sqrt(v.x * v.x + v.y * v.y + v.z * v.z);
}

Vector3 Norm3(const Vector3& v) {
    const float len = Len3(v);
    return { v.x / len, v.y / len, v.z / len };
}

Vector3 Centroid3(const BoundingBox& b) {
    return { (b.min.x + b.max.x) * 0.5f,
             (b.min.y + b.max.y) * 0.5f,
             (b.min.z + b.max.z) * 0.5f };
}

// ---------------------------------------------------------------------------
// Frustum-builder helper (feeds EVERY other test) — copied approach from the
// baseline suite: local camera (position/target/up/fovy/aspect/near/far) ->
// 6 planes via Gribb-Hartmann with an identity projection. The shared
// Frustum::Intersects rejects a box only when EVERY vertex is negative along
// a plane normal, i.e. normals must point INWARD; this builder does that.
// ---------------------------------------------------------------------------
Frustum BuildViewFrustum(const Vector3& position, const Vector3& target,
                         const Vector3& up, float fovyDeg, float aspect,
                         float nearZ, float farZ) {
    const Vector3 zAxis = Norm3(Sub3(position, target)); // backward (view -Z)
    const Vector3 xAxis = Norm3(Cross3(up, zAxis));      // right
    const Vector3 yAxis = Cross3(zAxis, xAxis);          // up (right-handed)

    const float t = static_cast<float>(
        std::tan(static_cast<double>(fovyDeg) * 0.5 * kPi / 180.0));
    const float tx = t * aspect;
    const float ty = t;

    // View-space half-space rows: inside the frustum is a*vx+b*vy+c*vz+k >= 0.
    struct Row { float a, b, c, k; };
    const Row rows[6] = {
        {  1.0f,  0.0f, -tx,     0.0f    }, // left
        { -1.0f,  0.0f, -tx,     0.0f    }, // right
        {  0.0f,  1.0f, -ty,     0.0f    }, // bottom
        {  0.0f, -1.0f, -ty,     0.0f    }, // top
        {  0.0f,  0.0f, -1.0f,  -nearZ   }, // near
        {  0.0f,  0.0f,  1.0f,   farZ    }, // far
    };

    Frustum f{};
    for (int i = 0; i < 6; ++i) {
        const Row& r = rows[i];
        Vector3 nRaw = { r.a * xAxis.x + r.b * yAxis.x + r.c * zAxis.x,
                         r.a * xAxis.y + r.b * yAxis.y + r.c * zAxis.y,
                         r.a * xAxis.z + r.b * yAxis.z + r.c * zAxis.z };
        const float len = std::sqrt(r.a * r.a + r.b * r.b + r.c * r.c);
        f.planes[i].normal = { nRaw.x / len, nRaw.y / len, nRaw.z / len };
        f.planes[i].distance = (-Dot3(nRaw, position) + r.k) / len;
    }
    return f;
}

// --- scene presets (>= 3 required by the task: uniform / diagonal band / clustered)
BoundingBox BoxAt(float cx, float cy, float cz, float half) {
    BoundingBox b;
    b.min = { cx - half, cy - half, cz - half };
    b.max = { cx + half, cy + half, cz + half };
    return b;
}

std::vector<BoundingBox> MakeUniformScene(unsigned seed, int n) {
    std::mt19937 rng(seed);
    std::uniform_real_distribution<float> pos(0.5f, 9.5f);
    std::uniform_real_distribution<float> sz(0.3f, 1.0f);
    std::vector<BoundingBox> boxes(static_cast<std::size_t>(n));
    for (BoundingBox& b : boxes) {
        const float h = 0.5f * sz(rng);
        b = BoxAt(pos(rng), pos(rng), pos(rng), h);
    }
    return boxes;
}

/// Thin diagonal band from ~(1,1,1) to ~(9,9,9): the scene PCA is built for.
/// Centroids cluster around a line of direction (1,1,1)/sqrt(3) with small
/// perpendicular jitter, so the principal axis is genuinely off-grid while
/// every axis-aligned extent is nearly identical.
std::vector<BoundingBox> MakeDiagonalBandScene(unsigned seed, int n) {
    std::mt19937 rng(seed);
    std::uniform_real_distribution<float> u01(0.0f, 1.0f);
    std::uniform_real_distribution<float> jitter(-0.35f, 0.35f);
    std::uniform_real_distribution<float> sz(0.25f, 0.6f);
    std::vector<BoundingBox> boxes(static_cast<std::size_t>(n));
    for (BoundingBox& b : boxes) {
        const float base = 1.0f + 8.0f * u01(rng);
        b = BoxAt(base + jitter(rng), base + jitter(rng), base + jitter(rng),
                  0.5f * sz(rng));
    }
    return boxes;
}

std::vector<BoundingBox> MakeClusteredScene(unsigned seed, int n) {
    std::mt19937 rng(seed);
    std::uniform_real_distribution<float> cc(1.5f, 8.5f);
    std::uniform_real_distribution<float> off(-1.2f, 1.2f);
    std::uniform_real_distribution<float> sz(0.4f, 0.9f);
    constexpr int kClusters = 8;
    float cx[kClusters], cy[kClusters], cz[kClusters];
    for (int k = 0; k < kClusters; ++k) {
        cx[k] = cc(rng); cy[k] = cc(rng); cz[k] = cc(rng);
    }
    std::vector<BoundingBox> boxes(static_cast<std::size_t>(n));
    for (int i = 0; i < n; ++i) {
        const int k = i % kClusters;
        boxes[static_cast<std::size_t>(i)] =
            BoxAt(cx[k] + off(rng), cy[k] + off(rng), cz[k] + off(rng),
                  0.5f * sz(rng));
    }
    return boxes;
}

// --- degenerate scenes (task item 2) -----------------------------------------

/// 16 boxes with EXACTLY coincident centers (varying sizes): the covariance
/// collapses to the zero matrix, lambda1 == lambda2 == 0, so the ambiguity
/// fallback path MUST fire at the root split (16 > bucketSize 8).
std::vector<BoundingBox> MakeIdenticalCentersScene() {
    std::vector<BoundingBox> boxes;
    for (int i = 0; i < 16; ++i) {
        boxes.push_back(BoxAt(5.0f, 5.0f, 5.0f, 0.2f + 0.05f * (i % 5)));
    }
    return boxes;
}

/// 48 boxes whose centers lie EXACTLY on the diagonal line y = x, z = x
/// (identical floats per component): rank-1 covariance, so lambda2 = 0 and
/// the principal axis is well-defined — the ambiguity fallback must NOT
/// fire anywhere (it would mean the relative-gap test swallowed lambda2 ~ 0).
std::vector<BoundingBox> MakeCollinearScene() {
    constexpr int kCount = 48;
    std::vector<BoundingBox> boxes;
    for (int i = 0; i < kCount; ++i) {
        const float t = static_cast<float>(i) / static_cast<float>(kCount - 1);
        const float base = 1.0f + 8.0f * t;
        boxes.push_back(BoxAt(base, base, base, 0.15f));
    }
    return boxes;
}

/// 40 boxes with centers on a circle (radius 3, plane z = 5): the in-plane
/// covariance is isotropic, lambda1 == lambda2 up to float noise (~1e-6
/// relative), far below the 1e-3 ambiguity threshold — the fallback path
/// must fire here too.
std::vector<BoundingBox> MakeCircleScene() {
    constexpr int kCount = 40;
    std::vector<BoundingBox> boxes;
    for (int i = 0; i < kCount; ++i) {
        const float theta = 2.0f * kPi * static_cast<float>(i) /
                            static_cast<float>(kCount);
        boxes.push_back(BoxAt(5.0f + 3.0f * std::cos(theta),
                              5.0f + 3.0f * std::sin(theta), 5.0f, 0.15f));
    }
    return boxes;
}

BoundingBox SceneBox(const std::vector<BoundingBox>& boxes) {
    BoundingBox r;
    r.min = { 1e30f, 1e30f, 1e30f };
    r.max = { -1e30f, -1e30f, -1e30f };
    for (const BoundingBox& b : boxes) {
        r.min.x = std::min(r.min.x, b.min.x); r.max.x = std::max(r.max.x, b.max.x);
        r.min.y = std::min(r.min.y, b.min.y); r.max.y = std::max(r.max.y, b.max.y);
        r.min.z = std::min(r.min.z, b.min.z); r.max.z = std::max(r.max.z, b.max.z);
    }
    return r;
}

Vector3 SceneCenter(const BoundingBox& b) {
    return { (b.min.x + b.max.x) * 0.5f,
             (b.min.y + b.max.y) * 0.5f,
             (b.min.z + b.max.z) * 0.5f };
}

// --- seeded orbit frusta (baseline-suite approach: camera on a sphere of
// radius 3x the scene extent, target = scene center, varied fovy/aspect).
// kMixed: every 4th frustum has its near plane beyond every scene point ->
// provably empty results; i%5 in {3,4} uses a 60/80 deg cone that contains
// the scene's bounding sphere -> provably non-empty. kNarrow: 1-2 deg cones
// through the scene center — a thin chord where node-level pruning (and
// therefore tree shape) actually discriminates. Deterministic in the seed,
// never timing-dependent. -----------------------------------------------
enum class FrustumShape { kMixed, kNarrow };

std::vector<Frustum> MakeOrbitFrusta(const BoundingBox& scene, unsigned seed,
                                     int count, FrustumShape shape) {
    static constexpr float kMixedFovy[] = { 12.0f, 25.0f, 40.0f, 60.0f, 80.0f };
    static constexpr float kNarrowFovy[] = { 1.0f, 1.5f, 2.0f };
    static constexpr float kAspect[] = { 1.0f, 4.0f / 3.0f, 16.0f / 9.0f };

    const Vector3 center = SceneCenter(scene);
    const float extent = Len3(Sub3(scene.max, scene.min));
    const float radius = 3.0f * extent;

    std::mt19937 rng(seed);
    std::uniform_real_distribution<float> u01(0.0f, 1.0f);

    std::vector<Frustum> out;
    out.reserve(static_cast<std::size_t>(count));
    for (int i = 0; i < count; ++i) {
        const float azim = u01(rng) * 2.0f * kPi;
        const float elev = (2.0f * u01(rng) - 1.0f) * (kPi / 3.0f);
        const float ce = std::cos(elev);
        const Vector3 pos = { center.x + radius * ce * std::cos(azim),
                              center.y + radius * std::sin(elev),
                              center.z + radius * ce * std::sin(azim) };

        float fovy;
        float nearZ;
        float farZ;
        if (shape == FrustumShape::kMixed) {
            fovy = kMixedFovy[i % 5];
            if (i % 4 == 3) {
                nearZ = radius + extent; // beyond every scene point
                farZ = nearZ + 4.0f * extent;
            } else {
                nearZ = 0.02f * extent;
                farZ = 4.0f * radius;
            }
        } else {
            fovy = kNarrowFovy[i % 3];
            nearZ = 0.02f * extent;
            farZ = 4.0f * radius;
        }
        out.push_back(BuildViewFrustum(pos, center, { 0.0f, 1.0f, 0.0f },
                                       fovy, kAspect[i % 3], nearZ, farZ));
    }
    return out;
}

// --- parity sweep helpers ------------------------------------------------------
bool IsAscending(const std::vector<std::size_t>& v) {
    for (std::size_t i = 1; i < v.size(); ++i) {
        if (v[i - 1] > v[i]) return false;
    }
    return true;
}

struct SweepResult {
    int nonempty = 0;
    int empty = 0;
    int oracleAscendingViolations = 0;
    int ascendingViolations = 0;
    int mismatches = 0;
};

/// Query every frustum on the BruteForce oracle and on the index under test,
/// feeding BOTH the identical Frustum objects. Each backend's raw output must
/// already be ascending (suite contract) and its sorted output must be
/// vector-identical to the oracle's — element-wise, 100% set parity.
SweepResult RunParitySweep(SpatialIndex& backend, BruteForceIndex& oracle,
                           const std::vector<Frustum>& frusta) {
    SweepResult res;
    std::vector<std::size_t> oracleOut;
    std::vector<std::size_t> backendOut;
    for (const Frustum& fr : frusta) {
        oracle.Query(fr, oracleOut);
        if (!IsAscending(oracleOut)) ++res.oracleAscendingViolations;
        std::sort(oracleOut.begin(), oracleOut.end());
        if (oracleOut.empty()) ++res.empty; else ++res.nonempty;

        backend.Query(fr, backendOut);
        if (!IsAscending(backendOut)) ++res.ascendingViolations;
        std::sort(backendOut.begin(), backendOut.end());
        if (backendOut != oracleOut) {
            if (++res.mismatches <= 2) {
                std::size_t pos = 0;
                const std::size_t n = std::min(backendOut.size(), oracleOut.size());
                while (pos < n && backendOut[pos] == oracleOut[pos]) ++pos;
                std::fprintf(stderr,
                    "  parity mismatch: %s frustum oracle=%zu ids got=%zu ids "
                    "first-diff=%zu\n",
                    backend.Name(), oracleOut.size(), backendOut.size(), pos);
            }
        }
    }
    return res;
}

void BuildBoth(PCAOrientedIndex& idx, BruteForceIndex& oracle,
               const std::vector<BoundingBox>& boxes) {
    const std::span<const BoundingBox> span(boxes.data(), boxes.size());
    idx.Build(span);
    oracle.Build(span);
}

struct Scene {
    const char* name;
    std::vector<BoundingBox> boxes;
};

std::vector<Scene> MakeMainScenes() {
    std::vector<Scene> scenes;
    scenes.push_back(Scene{ "uniform-1k",   MakeUniformScene(1001u, 1000) });
    scenes.push_back(Scene{ "diagonal-band-1k", MakeDiagonalBandScene(2002u, 1000) });
    scenes.push_back(Scene{ "clustered-1k", MakeClusteredScene(1002u, 1000) });
    return scenes;
}

// ---------------------------------------------------------------------------
// T1 — frustum-builder sanity: normalized planes, box inside the view passes,
// box behind the camera and box beyond the far plane fail.
// ---------------------------------------------------------------------------
void TestFrustumBuilder() {
    const Frustum f = BuildViewFrustum({ 0.0f, 0.0f, 10.0f },
                                       { 0.0f, 0.0f, 0.0f },
                                       { 0.0f, 1.0f, 0.0f },
                                       45.0f, 1.0f, 0.1f, 100.0f);

    float worstLenErr = 0.0f;
    bool allFinite = true;
    for (const auto& pl : f.planes) {
        const float len = std::sqrt(pl.normal.x * pl.normal.x +
                                    pl.normal.y * pl.normal.y +
                                    pl.normal.z * pl.normal.z);
        worstLenErr = std::max(worstLenErr, std::fabs(len - 1.0f));
        allFinite = allFinite && std::isfinite(pl.distance) && std::isfinite(len);
    }
    CHECK(allFinite);
    CHECK(worstLenErr < 1e-5f);

    CHECK(f.Intersects(BoxAt(0.0f, 0.0f, 0.0f, 1.0f)));            // inside view
    CHECK(!f.Intersects(BoxAt(1.0f, 1.0f, 13.0f, 1.0f)));          // behind camera
    CHECK(!f.Intersects(BoxAt(0.0f, 0.0f, -199.0f, 1.0f)));        // beyond far

    std::printf("frustum-builder: 6 planes, worst |len-1| = %.2e (PASS)\n",
                double(worstLenErr));
}

// ---------------------------------------------------------------------------
// T2 — set parity: 3 scene presets x 256 seeded orbit frusta, element-wise
// vector equality against BruteForceIndex, raw output already ascending.
// Also sanity-checks the telemetry a fresh build reports.
// ---------------------------------------------------------------------------
void TestParityScenes() {
    std::vector<Scene> scenes = MakeMainScenes();
    for (std::size_t si = 0; si < scenes.size(); ++si) {
        Scene& sc = scenes[si];
        const std::vector<Frustum> frusta = MakeOrbitFrusta(
            SceneBox(sc.boxes), 31337u + static_cast<unsigned>(si), kFrusta,
            FrustumShape::kMixed);

        PCAOrientedIndex idx;
        BruteForceIndex oracle;
        BuildBoth(idx, oracle, sc.boxes);
        const SweepResult res = RunParitySweep(idx, oracle, frusta);

        CHECK(res.nonempty > 0);
        CHECK(res.empty > 0);
        CHECK(res.oracleAscendingViolations == 0);
        CHECK(res.ascendingViolations == 0);
        CHECK(res.mismatches == 0);

        // Telemetry must describe the tree the sweep just ran against.
        CHECK(idx.Stats().nodeCount == idx.Nodes().size());
        CHECK(idx.Stats().leafCount > 0);
        CHECK(idx.Stats().maxDepthReached >= 1);
        CHECK(idx.Stats().maxDepthReached <= idx.GetConfig().maxDepth);
        CHECK(idx.MemoryUsage() > 0);

        std::printf("parity[%s]: oracle nonempty=%d empty=%d, %d frusta "
                    "exact-match, stats nodes=%zu leaves=%zu depth=%zu "
                    "fallbacks=%zu maxLeaf=%zu (PASS)\n",
                    sc.name, res.nonempty, res.empty, kFrusta,
                    idx.Stats().nodeCount, idx.Stats().leafCount,
                    idx.Stats().maxDepthReached,
                    idx.Stats().degenerateAxisFallbacks,
                    idx.Stats().objectsPerLeafMax);
    }
}

// ---------------------------------------------------------------------------
// T3 — degenerate scenes: 0 / 1 / 2 objects, all centers identical, all
// centers collinear, all centers coplanar-on-a-circle. Parity must hold
// everywhere and the ambiguity-fallback counter must actually increment on
// the ambiguous cases (asserted, not just compiled).
// ---------------------------------------------------------------------------
void CheckDegenerateCase(const char* label, const std::vector<BoundingBox>& boxes,
                         unsigned seed, int minFallbacks, int maxFallbacks) {
    const std::vector<Frustum> frusta =
        MakeOrbitFrusta(SceneBox(boxes), seed, kDegenerateFrusta,
                        FrustumShape::kMixed);

    PCAOrientedIndex idx;
    BruteForceIndex oracle;
    BuildBoth(idx, oracle, boxes);
    const SweepResult res = RunParitySweep(idx, oracle, frusta);

    CHECK(res.nonempty > 0);
    CHECK(res.empty > 0);
    CHECK(res.oracleAscendingViolations == 0);
    CHECK(res.ascendingViolations == 0);
    CHECK(res.mismatches == 0);

    const int fb = static_cast<int>(idx.Stats().degenerateAxisFallbacks);
    CHECK(fb >= minFallbacks);
    CHECK(fb <= maxFallbacks);
    std::printf("degenerate[%s]: %zu objects, %d frusta parity, "
                "fallbacks=%d in [%d,%d] (PASS)\n",
                label, boxes.size(), kDegenerateFrusta, fb, minFallbacks,
                maxFallbacks);
}

void TestDegenerateScenes() {
    // (a) Empty input: no throw, every query empty, and MemoryUsage()==0 on
    // a fresh index — then AGAIN after a real build is emptied, which is
    // what exercises the release-on-empty path in RebuildTree.
    const std::vector<Frustum> emptyFrusta = MakeOrbitFrusta(
        SceneBox(MakeUniformScene(1001u, 1000)), 9901u, kDegenerateFrusta,
        FrustumShape::kMixed);

    PCAOrientedIndex idx;
    BruteForceIndex oracle;
    idx.Build({});
    oracle.Build({});
    CHECK(idx.MemoryUsage() == 0);
    CHECK(idx.Stats().nodeCount == 0);
    CHECK(idx.Stats().leafCount == 0);
    CHECK(idx.Stats().maxDepthReached == 0);
    {
        const SweepResult res = RunParitySweep(idx, oracle, emptyFrusta);
        CHECK(res.mismatches == 0);
        CHECK(res.nonempty == 0);
    }

    const std::vector<BoundingBox> hundred = MakeUniformScene(777u, 100);
    idx.Build(std::span<const BoundingBox>(hundred.data(), hundred.size()));
    CHECK(idx.MemoryUsage() > 0);
    idx.Build({});
    CHECK(idx.MemoryUsage() == 0); // emptied index reports 0, not a stale reserve
    std::printf("degenerate[empty]: Build({}) -> 0 bytes, all %d queries empty; "
                "re-empty releases memory (PASS)\n", kDegenerateFrusta);

    // (b) Single object: the root is a leaf (depth 1), no eigen solve runs.
    {
        std::vector<BoundingBox> one;
        one.push_back(BoxAt(2.0f, 2.0f, 2.0f, 0.5f));
        CheckDegenerateCase("one-object", one, 4242u, 0, 0);
        PCAOrientedIndex fresh;
        fresh.Build(std::span<const BoundingBox>(one.data(), one.size()));
        CHECK(fresh.Stats().leafCount == 1);
        CHECK(fresh.Stats().maxDepthReached == 1);
    }

    // (c) Two objects: the eigen solve must cope with a rank-1 pair.
    {
        std::vector<BoundingBox> two;
        two.push_back(BoxAt(1.0f, 1.0f, 1.0f, 0.4f));
        two.push_back(BoxAt(8.0f, 8.0f, 8.0f, 0.4f));
        CheckDegenerateCase("two-objects", two, 4243u, 0, 0);
    }

    // (d) Identical centers -> zero covariance -> lambda1 = lambda2 = 0 ->
    // ambiguity fallback MUST fire (root has 16 > bucketSize 8 objects).
    CheckDegenerateCase("identical-centers", MakeIdenticalCentersScene(),
                        4244u, 1, 100);

    // (e) Collinear -> rank-1 spectrum, principal axis well defined ->
    // fallback must NOT fire (would mean the gap test misfires on lambda2=0).
    CheckDegenerateCase("collinear", MakeCollinearScene(), 4245u, 0, 0);

    // (f) Coplanar circle -> isotropic in-plane covariance ->
    // lambda1 ~= lambda2 -> fallback MUST fire at every internal node.
    CheckDegenerateCase("coplanar-circle", MakeCircleScene(), 4246u, 1, 100);
}

// ---------------------------------------------------------------------------
// T4 — structural invariants, walked from outside through Nodes()/PrimIndices():
//   * every object appears in >= 1 leaf (and object-split trees reference it
//     exactly once: sum of leaf sizes == object count);
//   * leaf size <= bucketSize UNLESS the leaf sits at the depth ceiling —
//     that disjunction is the termination rule documented in RebuildTree,
//     because maxDepth (not bucketSize) is what caps depth-first growth when
//     N > bucketSize * 2^(maxDepth-1);
//   * depth <= maxDepth (root counted as depth 1);
//   * child boxes contain their primitives: leaf box ⊇ each primitive box,
//     internal box ⊇ both child boxes (so root ⊇ everything, transitively);
//   * BuildStats matches the walked tree.
// ---------------------------------------------------------------------------
bool ContainsBox(const BoundingBox& outer, const BoundingBox& inner) {
    return outer.min.x <= inner.min.x && outer.min.y <= inner.min.y &&
           outer.min.z <= inner.min.z && outer.max.x >= inner.max.x &&
           outer.max.y >= inner.max.y && outer.max.z >= inner.max.z;
}

void CheckTreeStructure(const PCAOrientedIndex& idx,
                        const std::vector<BoundingBox>& boxes,
                        const PartitionConfig& cfg, const char* label) {
    const std::span<const PCAOrientedIndex::Node> nodes = idx.Nodes();
    const std::span<const std::uint32_t> prims = idx.PrimIndices();
    const PCAOrientedIndex::BuildStats& st = idx.Stats();

    CHECK(st.nodeCount == nodes.size());
    if (boxes.empty()) {
        CHECK(nodes.empty());
        CHECK(st.leafCount == 0 && st.maxDepthReached == 0);
        return;
    }
    CHECK(!nodes.empty());

    std::vector<std::uint32_t> seen(boxes.size(), 0);
    std::vector<std::pair<std::uint32_t, std::uint32_t>> stack;
    stack.reserve(128);
    stack.push_back({ 0u, 1u }); // {nodeId, depth}; root depth is 1

    std::size_t leafCount = 0;
    std::size_t maxDepth = 0;
    std::size_t maxLeaf = 0;
    std::size_t primTotal = 0;
    std::size_t violations = 0;

    while (!stack.empty()) {
        const std::uint32_t id = stack.back().first;
        const std::uint32_t depth = stack.back().second;
        stack.pop_back();
        if (id >= nodes.size()) { ++violations; continue; }

        const PCAOrientedIndex::Node& n = nodes[id];
        maxDepth = std::max(maxDepth, static_cast<std::size_t>(depth));
        if (depth > cfg.maxDepth) ++violations; // depth <= maxDepth

        if (n.count == 0) {
            const std::uint32_t left = n.childOrFirst;
            const std::uint32_t right = left + 1;
            if (right >= nodes.size()) { ++violations; continue; }
            // child boxes ⊆ this box (which inductively holds for the whole
            // subtree: leaf ⊇ prims, internal ⊇ children -> root ⊇ scene)
            if (!ContainsBox(n.box, nodes[left].box) ||
                !ContainsBox(n.box, nodes[right].box)) {
                ++violations;
            }
            stack.push_back({ right, depth + 1 });
            stack.push_back({ left, depth + 1 });
        } else {
            ++leafCount;
            maxLeaf = std::max(maxLeaf, static_cast<std::size_t>(n.count));
            // THE termination rule: oversized leaf is legal only at maxDepth.
            if (!(n.count <= cfg.bucketSize || depth == cfg.maxDepth)) {
                ++violations;
            }
            if (static_cast<std::size_t>(n.childOrFirst) + n.count >
                prims.size()) {
                ++violations;
                continue;
            }
            for (std::uint32_t k = 0; k < n.count; ++k) {
                const std::uint32_t pid = prims[n.childOrFirst + k];
                if (pid >= boxes.size()) { ++violations; continue; }
                ++seen[pid];
                ++primTotal;
                if (!ContainsBox(n.box, boxes[pid])) ++violations; // leaf ⊇ prim
            }
        }
    }

    if (violations > 0) {
        std::fprintf(stderr, "  structure[%s]: %zu violations\n", label, violations);
    }
    CHECK(violations == 0);

    std::size_t unseen = 0;
    for (std::size_t i = 0; i < seen.size(); ++i) {
        if (seen[i] == 0) ++unseen;              // every object in >= 1 leaf
    }
    CHECK(unseen == 0);
    CHECK(primTotal == boxes.size()); // exactly once: object splits, no dup refs

    CHECK(st.leafCount == leafCount);
    CHECK(st.maxDepthReached == maxDepth);
    CHECK(st.objectsPerLeafMax == maxLeaf);
    CHECK(st.maxDepthReached <= cfg.maxDepth);
}

void TestStructure() {
    std::vector<Scene> scenes = MakeMainScenes();

    struct TestCase {
        const char* cfgName;
        PartitionConfig cfg;
    };
    std::vector<TestCase> configs;
    configs.push_back(TestCase{ "default(8,12)", PartitionConfig{} });
    PartitionConfig tight;
    tight.bucketSize = 4;
    tight.maxDepth = 6;
    configs.push_back(TestCase{ "tight(4,6)", tight });
    PartitionConfig loose;
    loose.bucketSize = 64;
    loose.maxDepth = 3; // depth cap forces leaves > bucketSize (1000/8 > 64)
    configs.push_back(TestCase{ "depth-capped(64,3)", loose });

    for (const Scene& sc : scenes) {
        for (const TestCase& tc : configs) {
            PCAOrientedIndex idx(tc.cfg);
            idx.Build(std::span<const BoundingBox>(sc.boxes.data(), sc.boxes.size()));
            const std::string label =
                std::string(sc.name) + "/" + tc.cfgName;
            CheckTreeStructure(idx, sc.boxes, tc.cfg, label.c_str());
        }
    }
    std::printf("structure: %zu scenes x %zu configs satisfy leaf/depth/containment "
                "invariants (PASS)\n", scenes.size(), configs.size());
}

// ---------------------------------------------------------------------------
// T5 — Update correctness: 100 seeded box moves applied through Update() on
// the index (rebuild-on-update), unknown-id updates ignored, then parity
// against a FRESHLY BUILT oracle over the updated box set. The oracle also
// receives the same stream via its own Update so both histories match.
// ---------------------------------------------------------------------------
struct UpdateOp {
    std::size_t id;
    BoundingBox box;
};

std::vector<UpdateOp> MakeUpdates(const std::vector<BoundingBox>& boxes,
                                  unsigned seed, int count) {
    std::mt19937 rng(seed);
    const BoundingBox sb = SceneBox(boxes);
    std::uniform_int_distribution<int> uid(0, static_cast<int>(boxes.size()) - 1);
    std::uniform_real_distribution<float> px(sb.min.x, sb.max.x);
    std::uniform_real_distribution<float> py(sb.min.y, sb.max.y);
    std::uniform_real_distribution<float> pz(sb.min.z, sb.max.z);
    std::uniform_real_distribution<float> ph(0.1f, 0.6f);

    std::vector<UpdateOp> ops;
    ops.reserve(static_cast<std::size_t>(count));
    for (int i = 0; i < count; ++i) {
        UpdateOp op;
        op.id = static_cast<std::size_t>(uid(rng));
        const float h = ph(rng);
        op.box = BoxAt(px(rng), py(rng), pz(rng), h);
        ops.push_back(op);
    }
    return ops;
}

void TestUpdateParity() {
    std::vector<Scene> scenes = MakeMainScenes();
    for (std::size_t si = 0; si < scenes.size(); ++si) {
        Scene& sc = scenes[si];
        const BoundingBox sb = SceneBox(sc.boxes);

        PCAOrientedIndex idx;
        idx.Build(std::span<const BoundingBox>(sc.boxes.data(), sc.boxes.size()));

        const std::vector<UpdateOp> ops = MakeUpdates(
            sc.boxes, 90901u + static_cast<unsigned>(si), kUpdateCount);
        for (const UpdateOp& op : ops) {
            sc.boxes[op.id] = op.box;
            idx.Update(op.id, op.box);
        }

        // Unknown ids must be ignored (suite contract) — parity afterwards
        // proves neither side grew or shrank the object set.
        idx.Update(sc.boxes.size(), BoxAt(0.0f, 0.0f, 0.0f, 1.0f));
        idx.Update(sc.boxes.size() + 99000u, BoxAt(0.0f, 0.0f, 0.0f, 1.0f));

        // Freshly built oracle over the UPDATED box set.
        BruteForceIndex freshOracle;
        freshOracle.Build(
            std::span<const BoundingBox>(sc.boxes.data(), sc.boxes.size()));

        // Same seed as T2 -> byte-identical frusta; a true re-run.
        const std::vector<Frustum> frusta =
            MakeOrbitFrusta(sb, 31337u + static_cast<unsigned>(si), kFrusta,
                            FrustumShape::kMixed);
        const SweepResult res = RunParitySweep(idx, freshOracle, frusta);

        CHECK(res.oracleAscendingViolations == 0);
        CHECK(res.ascendingViolations == 0);
        CHECK(res.mismatches == 0);
        CHECK(res.nonempty > 0);
        CHECK(idx.Stats().nodeCount > 0); // rebuild actually happened
        std::printf("update-parity[%s]: %d updates + 2 unknown-id updates -> "
                    "%d frusta still oracle-equal (PASS)\n",
                    sc.name, kUpdateCount, kFrusta);
    }
}

// ---------------------------------------------------------------------------
// T6 — zero-alloc Query: ONE warm-up call (suite contract), then 256 measured
// queries; the process-wide operator-new delta must be 0. The output vector is
// reserved to the object count, which trivially covers any visible set — the
// reserve is the CALLER's warm-up duty, the index's own scratch is reserved
// in Build() (memory-accounting also asserts it never grows across queries).
// ---------------------------------------------------------------------------
void TestZeroAllocQuery() {
    const std::vector<BoundingBox> boxes = MakeUniformScene(1001u, 1000);
    PCAOrientedIndex idx;
    BruteForceIndex oracle;
    BuildBoth(idx, oracle, boxes);

    const std::vector<Frustum> frusta = MakeOrbitFrusta(
        SceneBox(boxes), 51501u, kFrusta, FrustumShape::kMixed);

    std::size_t maxVisible = 0;
    int firstNonempty = -1;
    int oracleEmpty = 0;
    std::vector<std::size_t> out;
    for (int f = 0; f < kFrusta; ++f) {
        oracle.Query(frusta[static_cast<std::size_t>(f)], out);
        maxVisible = std::max(maxVisible, out.size());
        if (out.empty()) ++oracleEmpty;
        if (firstNonempty < 0 && !out.empty()) firstNonempty = f;
    }
    CHECK(maxVisible <= boxes.size()); // reserve(N) covers the worst case
    CHECK(firstNonempty >= 0);
    CHECK(oracleEmpty > 0);

    out.clear();
    out.reserve(boxes.size());
    std::fflush(nullptr); // warm lazily-allocated stdio before measuring

    idx.Query(frusta[static_cast<std::size_t>(firstNonempty)], out); // warm-up
    const std::size_t warmSize = out.size();
    CHECK(warmSize > 0);

    const std::size_t before = g_allocCount;
    std::size_t acc = 0;
    for (int f = 0; f < kFrusta; ++f) {
        idx.Query(frusta[static_cast<std::size_t>(f)], out);
        acc += out.size();
    }
    const std::size_t delta = g_allocCount - before;
    CHECK(delta == 0);
    std::printf("zero-alloc-query: warm-up (%zu visible) + %d queries -> %zu "
                "heap allocations, %zu visible total (PASS)\n",
                warmSize, kFrusta, delta, acc);
}

// ---------------------------------------------------------------------------
// T7 — axis-aligned median-split reference (log-only work comparison).
// Mirrors the index's own build rules with ONE difference: the split
// direction is the longest centroid-extent axis instead of the PCA axis.
// The mirror traversal counts nodeTests/objectTests for BOTH trees, so a
// future split change that loses the oriented benefit shows up in this log
// line without flaking the suite — assertions here are parity only.
// ---------------------------------------------------------------------------
struct RefTree {
    std::vector<PCAOrientedIndex::Node> nodes;
    std::vector<std::uint32_t> prims;
};

BoundingBox UnionPrimRange(const std::vector<BoundingBox>& boxes,
                           const std::vector<std::uint32_t>& prims,
                           std::uint32_t begin, std::uint32_t end) {
    BoundingBox box = boxes[prims[begin]];
    for (std::uint32_t i = begin + 1; i < end; ++i) {
        const BoundingBox& b = boxes[prims[i]];
        box.min.x = std::min(box.min.x, b.min.x);
        box.min.y = std::min(box.min.y, b.min.y);
        box.min.z = std::min(box.min.z, b.min.z);
        box.max.x = std::max(box.max.x, b.max.x);
        box.max.y = std::max(box.max.y, b.max.y);
        box.max.z = std::max(box.max.z, b.max.z);
    }
    return box;
}

RefTree BuildAxisMedianTree(const std::vector<BoundingBox>& boxes,
                            std::size_t bucketSize, std::size_t maxDepth) {
    RefTree tree;
    const std::size_t objectCount = boxes.size();
    if (objectCount == 0) return tree;

    tree.nodes.reserve(objectCount * 2);
    tree.prims.resize(objectCount);
    for (std::size_t i = 0; i < objectCount; ++i) {
        tree.prims[i] = static_cast<std::uint32_t>(i);
    }
    tree.nodes.push_back(PCAOrientedIndex::Node{
        UnionPrimRange(boxes, tree.prims, 0,
                       static_cast<std::uint32_t>(objectCount)),
        0, 0, 0 });

    std::vector<float> projection(objectCount);

    struct Frame { std::uint32_t node, begin, end, depth; };
    std::vector<Frame> stack;
    stack.reserve(70);
    stack.push_back(Frame{ 0, 0, static_cast<std::uint32_t>(objectCount), 1 });

    while (!stack.empty()) {
        const Frame f = stack.back();
        stack.pop_back();
        const std::size_t count = static_cast<std::size_t>(f.end - f.begin);
        if (count <= bucketSize || f.depth >= maxDepth) {
            PCAOrientedIndex::Node& leaf = tree.nodes[f.node];
            leaf.childOrFirst = f.begin;
            leaf.count = static_cast<std::uint32_t>(count);
            continue;
        }

        double sum[3] = { 0.0, 0.0, 0.0 };
        float extMin[3];
        float extMax[3];
        {
            const Vector3 first = Centroid3(boxes[tree.prims[f.begin]]);
            extMin[0] = extMax[0] = first.x;
            extMin[1] = extMax[1] = first.y;
            extMin[2] = extMax[2] = first.z;
        }
        for (std::uint32_t i = f.begin; i < f.end; ++i) {
            const Vector3 c = Centroid3(boxes[tree.prims[i]]);
            const float cx[3] = { c.x, c.y, c.z };
            for (int k = 0; k < 3; ++k) {
                sum[k] += static_cast<double>(cx[k]);
                extMin[k] = std::min(extMin[k], cx[k]);
                extMax[k] = std::max(extMax[k], cx[k]);
            }
        }

        int axis = 0;
        if (extMax[1] - extMin[1] > extMax[axis] - extMin[axis]) axis = 1;
        if (extMax[2] - extMin[2] > extMax[axis] - extMin[axis]) axis = 2;

        for (std::uint32_t i = f.begin; i < f.end; ++i) {
            const std::uint32_t prim = tree.prims[i];
            const Vector3 c = Centroid3(boxes[prim]);
            projection[prim] = (axis == 0) ? c.x : ((axis == 1) ? c.y : c.z);
        }
        const std::uint32_t mid =
            f.begin + static_cast<std::uint32_t>(count / 2);
        std::nth_element(tree.prims.begin() + f.begin,
                         tree.prims.begin() + mid,
                         tree.prims.begin() + f.end,
                         [&projection](std::uint32_t a, std::uint32_t b) {
                             return projection[a] < projection[b];
                         });

        const std::uint32_t leftId =
            static_cast<std::uint32_t>(tree.nodes.size());
        tree.nodes.push_back(PCAOrientedIndex::Node{
            UnionPrimRange(boxes, tree.prims, f.begin, mid), 0, 0, 0 });
        tree.nodes.push_back(PCAOrientedIndex::Node{
            UnionPrimRange(boxes, tree.prims, mid, f.end), 0, 0, 0 });
        tree.nodes[f.node].childOrFirst = leftId;
        tree.nodes[f.node].axis = static_cast<std::uint8_t>(axis);

        stack.push_back(Frame{ leftId + 1, mid, f.end, f.depth + 1 });
        stack.push_back(Frame{ leftId, f.begin, mid, f.depth + 1 });
    }
    return tree;
}

struct MirrorResult {
    std::vector<std::size_t> visible;
    std::uint64_t nodeTests = 0;
    std::uint64_t objectTests = 0;
};

/// Independent re-implementation of the index's traversal for measurement:
/// node-level Frustum::Intersects prune, exact per-object test at leaves —
/// the same accounting the suite's other backends report as nodeTests /
/// primitiveTests. Written against Nodes()/PrimIndices() so it keeps
/// measuring the TREE (what the split rule controls) even if Query changes.
MirrorResult MirrorQuery(const std::span<const PCAOrientedIndex::Node> nodes,
                         const std::span<const std::uint32_t> prims,
                         const std::vector<BoundingBox>& boxes,
                         const Frustum& frustum) {
    MirrorResult r;
    if (nodes.empty()) return r;

    std::vector<std::uint32_t> stack;
    stack.reserve(70);
    stack.push_back(0);
    while (!stack.empty()) {
        const std::uint32_t id = stack.back();
        stack.pop_back();
        if (id >= nodes.size()) break;
        const PCAOrientedIndex::Node& n = nodes[id];
        ++r.nodeTests;
        if (!frustum.Intersects(n.box)) continue;
        if (n.count == 0) {
            stack.push_back(n.childOrFirst + 1);
            stack.push_back(n.childOrFirst);
        } else {
            for (std::uint32_t k = 0; k < n.count; ++k) {
                const std::uint32_t pid = prims[n.childOrFirst + k];
                if (pid >= boxes.size()) continue;
                ++r.objectTests;
                if (frustum.Intersects(boxes[pid])) r.visible.push_back(pid);
            }
        }
    }
    std::sort(r.visible.begin(), r.visible.end());
    return r;
}

void TestWorkComparison() {
    const std::vector<BoundingBox> boxes = MakeDiagonalBandScene(2002u, 1000);

    PCAOrientedIndex idx;
    BruteForceIndex oracle;
    BuildBoth(idx, oracle, boxes);
    const RefTree axisTree = BuildAxisMedianTree(boxes, 8, 12);

    struct WorkCounts {
        std::uint64_t pcaNodes = 0;
        std::uint64_t pcaObjs = 0;
        std::uint64_t axisNodes = 0;
        std::uint64_t axisObjs = 0;
        int parityFailures = 0;
    };

    // Both frusta shapes are measured: mixed (wide + empty) is what the
    // parity tests use, while the narrow 1-2 deg chords are where node
    // pruning discriminates between tree shapes at all.
    auto compare = [&](const char* label, const std::vector<Frustum>& frusta) {
        WorkCounts w;
        std::vector<std::size_t> expected;
        std::vector<std::size_t> out;
        for (const Frustum& fr : frusta) {
            oracle.Query(fr, expected);
            if (!IsAscending(expected)) ++w.parityFailures;

            // (1) the index's real Query path against the oracle;
            idx.Query(fr, out);
            if (out != expected) ++w.parityFailures;

            // (2) mirror traversal over the index's tree == oracle (this
            //     independently cross-checks the Query implementation);
            const MirrorResult pca =
                MirrorQuery(idx.Nodes(), idx.PrimIndices(), boxes, fr);
            if (pca.visible != expected) ++w.parityFailures;

            // (3) mirror traversal over the axis-aligned reference tree.
            const MirrorResult axis =
                MirrorQuery(axisTree.nodes, axisTree.prims, boxes, fr);
            if (axis.visible != expected) ++w.parityFailures;

            w.pcaNodes += pca.nodeTests;
            w.pcaObjs += pca.objectTests;
            w.axisNodes += axis.nodeTests;
            w.axisObjs += axis.objectTests;
        }
        CHECK(w.parityFailures == 0);

        const double ratio = (w.pcaObjs == 0)
            ? 0.0
            : static_cast<double>(w.axisObjs) / static_cast<double>(w.pcaObjs);
        // Log-only by design (task: assert parity, REPORT the counts): a
        // future change that loses the oriented-split benefit changes these
        // numbers visibly without turning the suite red.
        std::printf("work-compare[diagonal-band/%s]: objectTests pca=%llu "
                    "axisMedian=%llu (axis/pca=%.3f), nodeTests pca=%llu "
                    "axisMedian=%llu over %zu frusta; parity asserted, "
                    "counts informational\n",
                    label,
                    static_cast<unsigned long long>(w.pcaObjs),
                    static_cast<unsigned long long>(w.axisObjs), ratio,
                    static_cast<unsigned long long>(w.pcaNodes),
                    static_cast<unsigned long long>(w.axisNodes),
                    frusta.size());
        return w;
    };

    compare("mixed", MakeOrbitFrusta(SceneBox(boxes), 77701u, kFrusta,
                                      FrustumShape::kMixed));
    compare("narrow", MakeOrbitFrusta(SceneBox(boxes), 77702u, kFrusta,
                                       FrustumShape::kNarrow));
}

// ---------------------------------------------------------------------------
// T8 — adapter metadata: Name() static string carrying the rebuild tag,
// config roundtrip through the config ctor and Configure(), and
// MemoryUsage() stability across queries (scratch reserved at Build).
// ---------------------------------------------------------------------------
void TestNameAndConfig() {
    PCAOrientedIndex fresh;
    const char* name = fresh.Name();
    CHECK(name != nullptr);
    const char* n = (name != nullptr) ? name : "";
    CHECK(n[0] != '\0');
    CHECK(std::strchr(n, '(') != nullptr);
    CHECK(std::strstr(n, "rebuild-on-update") != nullptr);

    const PartitionConfig defaults = fresh.GetConfig();
    CHECK(defaults.bucketSize == 8);
    CHECK(defaults.maxDepth == 12);
    CHECK(defaults.binCount == 16);

    PartitionConfig custom;
    custom.bucketSize = 4;
    custom.maxDepth = 6;
    custom.splitAngleRadians = 0.75f;
    PCAOrientedIndex configured(custom);
    const PartitionConfig readback = configured.GetConfig();
    CHECK(readback.bucketSize == 4);
    CHECK(readback.maxDepth == 6);
    CHECK(std::fabs(readback.splitAngleRadians - 0.75f) < 1e-6f);

    // Configure() on a LIVE index rebuilds eagerly, so parity must survive it.
    const std::vector<BoundingBox> boxes = MakeUniformScene(555u, 500);
    PCAOrientedIndex idx;
    BruteForceIndex oracle;
    BuildBoth(idx, oracle, boxes);
    PartitionConfig reconfigure;
    reconfigure.bucketSize = 4;
    reconfigure.maxDepth = 6;
    idx.Configure(reconfigure);
    CHECK(idx.GetConfig().bucketSize == 4);
    CHECK(idx.GetConfig().maxDepth == 6);
    const std::vector<Frustum> frusta =
        MakeOrbitFrusta(SceneBox(boxes), 88801u, kFrusta, FrustumShape::kMixed);
    const SweepResult res = RunParitySweep(idx, oracle, frusta);
    CHECK(res.mismatches == 0);
    CHECK(res.ascendingViolations == 0);
    CHECK(res.nonempty > 0);

    // Memory accounting is query-stable: everything Query touches was
    // reserved during Build/Configure.
    const std::size_t m0 = idx.MemoryUsage();
    CHECK(m0 > 0);
    std::vector<std::size_t> out;
    for (const Frustum& fr : frusta) idx.Query(fr, out);
    CHECK(idx.MemoryUsage() == m0);

    std::printf("name-config: \"%s\", configure-rebuild parity + memory stable "
                "at %zu bytes (PASS)\n", n, m0);
}

} // namespace

int main() {
    std::printf("Running pca-oriented-partitioner tests...\n");
    std::fflush(nullptr); // warm stdio before any allocation-counting test

    TestFrustumBuilder();   // T1
    TestParityScenes();     // T2
    TestDegenerateScenes(); // T3
    TestStructure();        // T4
    TestUpdateParity();     // T5
    TestZeroAllocQuery();   // T6
    TestWorkComparison();   // T7
    TestNameAndConfig();    // T8

    std::printf("Checks: %d, Failures: %d\n", g_checks, g_failures);
    return g_failures == 0 ? 0 : 1;
}
