// Tests for the baseline static partitioner suite —
// .ignore/implementation/plan_baseline_static_partitioner.md §5 (T1-T7).
//
// Self-contained house CHECK harness (pattern: tests/camera/
// test_viewpoint_metric_profiler.cpp for the CHECK macro + process-wide
// operator new/delete allocation counter, tests/spatial/test_mesh_splitter.cpp
// for the fixed-seed mt19937 scene generators), own main(), exit 0/1.
//
// The four adapters (BruteForceIndex / UniformGridIndex / OctreeIndex /
// BVHIndex) are implemented in src/spatial/*.cpp; this file codes ONLY
// against include/nosp/spatial/SpatialIndex.hpp and never calls a raylib
// FUNCTION — only the Vector3 / BoundingBox PODs that nosp/Core.hpp pulls in
// via raylib.h (no GetCameraMatrix, no Matrix*, no raymath).
//
// T1: plan §2 declares the shared frustum extractor unbuilt, so every frustum
// is synthesized locally here (camera -> 6 planes) and ALL backends receive
// IDENTICAL Frustum objects in every test — the parity comparisons are only
// meaningful if the oracle and the backends see byte-equal inputs.

#include "nosp/math/FrustumClassify.hpp"
#include "nosp/spatial/SpatialIndex.hpp"
#include "../NoAllocTestHarness.hpp"

#include <algorithm>
#include <cmath>
#include <cstddef>
#include <cstdio>
#include <cstdlib>
#include <cstring>
#include <limits>
#include <new>
#include <random>
#include <string_view>
#include <thread>
#include <vector>

using nosp::spatial::BruteForceIndex;
using nosp::spatial::BVHIndex;
using nosp::spatial::Frustum;
using nosp::spatial::OctreeIndex;
using nosp::spatial::SpatialIndex;
using nosp::spatial::UniformGridIndex;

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

// ---- T4: process-wide heap allocation counter --------------------------------
// Provided by the shared harness (tests/NoAllocTestHarness.hpp): one counter
// definition for the whole repo instead of a per-suite copy of the global
// operator new/delete replacements.
using nosp::test::g_allocCount;

// --- test constants ----------------------------------------------------------
constexpr int   kFrusta       = 256;   // seeded frusta per scene (plan §5 T2)
constexpr int   kBackendCount = 4;     // BruteForce / UniformGrid / Octree / BVH
constexpr int   kUpdateCount  = 100;   // seeded updates per backend (plan §5 T3)
constexpr float kPi           = 3.14159265358979323846f;

// --- small local math (tests must not call raylib/raymath functions) ----------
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

// ---------------------------------------------------------------------------
// T1 — frustum-builder helper (feeds EVERY other test).
//
// Local camera (position/target/up/fovy/aspect/near/far) -> 6-plane Frustum.
// Method: plane-from-view-space (Gribb-Hartmann with an identity projection):
// build the orthonormal right-handed camera basis z = normalize(pos - target)
// (camera looks along -Z in view space, raylib/OpenGL convention), express
// each frustum side as a view-space half-space a*vx + b*vy + c*vz + k >= 0,
// then map the normal back to world via n = a*xAxis + b*yAxis + c*zAxis and
// d = (-dot(n, eye) + k) / |(a,b,c)|.
//
// Orientation contract: Frustum::Intersects picks the p-vertex ALONG the
// normal and rejects when its signed distance is < 0, so a box is "outside
// this plane" only when EVERY vertex is negative — that is correct exactly
// when the signed distance is >= 0 INSIDE the frustum, i.e. normals point
// INWARD. This builder emits inward normals for all 6 planes.
// ---------------------------------------------------------------------------
Frustum BuildViewFrustum(const Vector3& position, const Vector3& target,
                         const Vector3& up, float fovyDeg, float aspect,
                         float nearZ, float farZ) {
    const Vector3 zAxis = Norm3(Sub3(position, target)); // backward (view -Z)
    const Vector3 xAxis = Norm3(Cross3(up, zAxis));      // right
    const Vector3 yAxis = Cross3(zAxis, xAxis);          // up (right-handed)

    const float t  = static_cast<float>(std::tan(
                        static_cast<double>(fovyDeg) * 0.5 * kPi / 180.0));
    const float tx = t * aspect; // horizontal half-tangent
    const float ty = t;          // vertical half-tangent

    // View-space half-space coefficients (a, b, c) and constant k; inside of
    // the frustum is a*vx + b*vy + c*vz + k >= 0 for every row.
    struct Row { float a, b, c, k; };
    const Row rows[6] = {
        {  1.0f,  0.0f, -tx, 0.0f    }, // left  : vx >=  tx*vz (vz < 0 in front)
        { -1.0f,  0.0f, -tx, 0.0f    }, // right : vx <= -tx*vz
        {  0.0f,  1.0f, -ty, 0.0f    }, // bottom: vy >=  ty*vz
        {  0.0f, -1.0f, -ty, 0.0f    }, // top   : vy <= -ty*vz
        {  0.0f,  0.0f, -1.0f, -nearZ }, // near  : depth >= nearZ
        {  0.0f,  0.0f,  1.0f,  farZ  }, // far   : depth <= farZ
    };

    Frustum f{};
    for (int i = 0; i < 6; ++i) {
        const Row& r = rows[i];
        // World normal from the orthonormal basis; |n_raw| == |(a,b,c)|.
        Vector3 nRaw = { r.a * xAxis.x + r.b * yAxis.x + r.c * zAxis.x,
                         r.a * xAxis.y + r.b * yAxis.y + r.c * zAxis.y,
                         r.a * xAxis.z + r.b * yAxis.z + r.c * zAxis.z };
        const float len = std::sqrt(r.a * r.a + r.b * r.b + r.c * r.c);
        f.planes[i].normal = { nRaw.x / len, nRaw.y / len, nRaw.z / len };
        f.planes[i].distance = (-Dot3(nRaw, position) + r.k) / len;
    }
    return f;
}

// --- scene presets (plan §5 T2: uniform 1k, clustered 1k, grid 2k, degen 10) --
std::vector<BoundingBox> MakeUniformScene(unsigned seed, int n) {
    std::mt19937 rng(seed);
    std::uniform_real_distribution<float> pos(0.5f, 9.5f);
    std::uniform_real_distribution<float> sz(0.3f, 1.0f);
    std::vector<BoundingBox> boxes(static_cast<std::size_t>(n));
    for (BoundingBox& b : boxes) {
        const float h = 0.5f * sz(rng);
        const float cx = pos(rng), cy = pos(rng), cz = pos(rng);
        b.min = { cx - h, cy - h, cz - h };
        b.max = { cx + h, cy + h, cz + h };
    }
    return boxes;
}

std::vector<BoundingBox> MakeClusteredScene(unsigned seed, int n) {
    std::mt19937 rng(seed);
    std::uniform_real_distribution<float> cc(1.5f, 8.5f);   // cluster centers
    std::uniform_real_distribution<float> off(-1.2f, 1.2f); // in-cluster spread
    std::uniform_real_distribution<float> sz(0.4f, 0.9f);
    constexpr int kClusters = 8;
    float cx[kClusters], cy[kClusters], cz[kClusters];
    for (int k = 0; k < kClusters; ++k) { cx[k] = cc(rng); cy[k] = cc(rng); cz[k] = cc(rng); }

    std::vector<BoundingBox> boxes(static_cast<std::size_t>(n));
    for (int i = 0; i < n; ++i) {
        const int k = i % kClusters;
        const float h = 0.5f * sz(rng);
        const float px = cx[k] + off(rng);
        const float py = cy[k] + off(rng);
        const float pz = cz[k] + off(rng);
        boxes[static_cast<std::size_t>(i)].min = { px - h, py - h, pz - h };
        boxes[static_cast<std::size_t>(i)].max = { px + h, py + h, pz + h };
    }
    return boxes;
}

/// Regular 10x10x20 lattice = 2000 axis-aligned cells, no RNG.
std::vector<BoundingBox> MakeGridScene() {
    constexpr int kNx = 10, kNy = 10, kNz = 20;
    constexpr float kHalf = 0.35f;
    std::vector<BoundingBox> boxes;
    boxes.reserve(static_cast<std::size_t>(kNx) * kNy * kNz);
    for (int z = 0; z < kNz; ++z) {
        for (int y = 0; y < kNy; ++y) {
            for (int x = 0; x < kNx; ++x) {
                const float px = static_cast<float>(x) + 0.5f; // spacing 1.0
                const float py = static_cast<float>(y) + 0.5f;
                const float pz = static_cast<float>(z) + 0.5f;
                boxes.push_back(BoundingBox{ { px - kHalf, py - kHalf, pz - kHalf },
                                              { px + kHalf, py + kHalf, pz + kHalf } });
            }
        }
    }
    return boxes;
}

/// Degenerate 10-box preset: exact duplicate + zero-size points + a thin slab
/// + a tiny box. (Inverted min>max boxes are deliberately NOT included: the
/// plan's degenerate list says "duplicate/zero-size", and an inverted box has
/// no agreed meaning across the four backends' AABB builders.)
std::vector<BoundingBox> MakeDegenerateScene() {
    std::vector<BoundingBox> boxes;
    auto mk = [&boxes](float x0, float y0, float z0, float x1, float y1, float z1) {
        BoundingBox b;
        b.min = { x0, y0, z0 };
        b.max = { x1, y1, z1 };
        boxes.push_back(b);
    };
    mk(0.0f, 0.0f, 0.0f, 2.0f, 2.0f, 2.0f);            // 0: normal
    mk(8.0f, 0.0f, 0.0f, 10.0f, 2.0f, 2.0f);           // 1: normal
    boxes.push_back(boxes[0]);                          // 2: exact duplicate of 0
    mk(5.0f, 5.0f, 5.0f, 5.0f, 5.0f, 5.0f);            // 3: zero-size point
    mk(1.0f, 8.0f, 3.0f, 1.0f, 8.0f, 3.0f);            // 4: zero-size point
    mk(3.0f, 3.0f, 3.0f, 7.0f, 7.0f, 7.0f);            // 5: contains scene center
    mk(0.0f, 9.0f, 0.0f, 10.0f, 10.0f, 10.0f);         // 6: thin slab
    mk(4.9f, 4.9f, 4.9f, 5.1f, 5.1f, 5.1f);            // 7: tiny, straddles center
    mk(12.0f, 12.0f, 12.0f, 12.001f, 12.001f, 12.001f);// 8: epsilon box, far corner
    mk(0.0f, 0.0f, 8.0f, 4.0f, 4.0f, 10.0f);           // 9: normal
    return boxes;
}

/// Tight AABB over every box — the scene box the orbit frusta are derived from.
BoundingBox SceneBox(const std::vector<BoundingBox>& boxes) {
    BoundingBox r;
    r.min = {  1e30f,  1e30f,  1e30f };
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

// --- seeded orbit frusta (plan §5 T2: camera on a sphere of radius 3x the
// scene extent, target = scene center, varied fovy) ----------------------------
// FrustumShape::kMixed   -> T2/T3/T7: wide fovy table, and every 4th frustum
//   gets its NEAR plane beyond every scene point (depth <= 3.5*extent <
//   near = 4*extent), so the oracle provably returns empty for those — the
//   "some empty" half of the T2 requirement. Frusta with i%5 in {3,4} get
//   fovy 60/80 deg, whose cone contains the scene's whole bounding sphere
//   (tan(30 deg)*2.5*extent = 1.44*extent > half-diagonal 0.5*extent), so the
//   oracle provably returns non-empty for those — the "some non-empty" half.
// FrustumShape::kNarrow  -> T4: fovy in {1,1.5,2} deg through the scene. At
//   the widest narrow setting the frustum chunk inside the scene has volume
//   <= max cross-section (2.1 x 3.8) x max chord (17.3) ~ 140 unit^3, plus an
//   ~0.9-unit fringe shell for straddling boxes -> well under the kFrusta =
//   256 reserve (the precondition is asserted in T4 itself).
enum class FrustumShape { kMixed, kNarrow };

std::vector<Frustum> MakeOrbitFrusta(const BoundingBox& scene, unsigned seed,
                                     int count, FrustumShape shape) {
    static constexpr float kMixedFovy[]  = { 12.0f, 25.0f, 40.0f, 60.0f, 80.0f };
    static constexpr float kNarrowFovy[] = { 1.0f, 1.5f, 2.0f };
    static constexpr float kAspect[]     = { 1.0f, 4.0f / 3.0f, 16.0f / 9.0f };

    const Vector3 center = SceneCenter(scene);
    const float extent = Len3(Sub3(scene.max, scene.min)); // scene diagonal
    const float radius = 3.0f * extent;                    // 3x scene extent

    std::mt19937 rng(seed);
    std::uniform_real_distribution<float> u01(0.0f, 1.0f);

    std::vector<Frustum> out;
    out.reserve(static_cast<std::size_t>(count));
    for (int i = 0; i < count; ++i) {
        const float azim = u01(rng) * 2.0f * kPi;
        const float elev = (2.0f * u01(rng) - 1.0f) * (kPi / 3.0f); // +-60 deg
        const float ce = std::cos(elev);
        const Vector3 pos = { center.x + radius * ce * std::cos(azim),
                              center.y + radius * std::sin(elev),
                              center.z + radius * ce * std::sin(azim) };

        float fovy, nearZ, farZ;
        if (shape == FrustumShape::kMixed) {
            fovy = kMixedFovy[i % 5];
            if (i % 4 == 3) {
                nearZ = radius + extent;      // beyond every scene point
                farZ  = nearZ + 4.0f * extent;
            } else {
                nearZ = 0.02f * extent;
                farZ  = 4.0f * radius;
            }
        } else {
            fovy  = kNarrowFovy[i % 3];
            nearZ = 0.02f * extent;
            farZ  = 4.0f * radius;
        }
        out.push_back(BuildViewFrustum(pos, center, { 0.0f, 1.0f, 0.0f },
                                       fovy, kAspect[i % 3], nearZ, farZ));
    }
    return out;
}

/// T7: camera aimed straight AWAY from the scene (+Z), so every scene point
/// lies behind the near plane — the frustum misses everything by construction.
Frustum MakeAwayFrustum(const BoundingBox& scene) {
    const Vector3 center = SceneCenter(scene);
    const float extent = Len3(Sub3(scene.max, scene.min));
    const float radius = 3.0f * extent;
    const Vector3 pos    = { center.x, center.y, center.z + radius };
    const Vector3 target = { center.x, center.y, center.z + 2.0f * radius };
    return BuildViewFrustum(pos, target, { 0.0f, 1.0f, 0.0f },
                            60.0f, 1.0f, 0.02f * extent, 4.0f * radius);
}

// --- the four backends in one bundle (stack objects: no heap, so T4 windows
// see only what Query itself does) --------------------------------------------
struct Bundle {
    BruteForceIndex brute;
    UniformGridIndex grid;
    OctreeIndex octree;
    BVHIndex bvh;
    SpatialIndex* backends[kBackendCount];

    Bundle() : backends{ &brute, &grid, &octree, &bvh } {}
};

void BuildAll(Bundle& b, const std::vector<BoundingBox>& boxes) {
    const std::span<const BoundingBox> span(boxes.data(), boxes.size());
    for (int i = 0; i < kBackendCount; ++i) b.backends[i]->Build(span);
}

void BuildEmpty(Bundle& b) {
    for (int i = 0; i < kBackendCount; ++i) b.backends[i]->Build({});
}

// --- parity sweep helpers -----------------------------------------------------
bool IsAscending(const std::vector<std::size_t>& v) {
    for (std::size_t i = 1; i < v.size(); ++i) {
        if (v[i - 1] > v[i]) return false;
    }
    return true;
}

struct SweepResult {
    int oracleNonempty = 0;
    int oracleEmpty = 0;
    int oracleAscendingViolations = 0;
    int ascendingViolations[kBackendCount] = { 0, 0, 0, 0 };
    int mismatches[kBackendCount] = { 0, 0, 0, 0 };
};

/// Query every frustum on the BruteForce oracle (stored sorted), then on all
/// four backends; each backend's sorted output must be vector-identical to the
/// oracle's (the contract: the SET; order is unspecified since
/// `unordered-query-production`). `ascendingViolations` is still counted and
/// printed so the report shows which backends emit unordered, but it is not a
/// failure.
SweepResult RunSweep(Bundle& b, const std::vector<Frustum>& frusta) {
    SweepResult res;

    std::vector<std::vector<std::size_t>> oracleSets;
    oracleSets.reserve(frusta.size());
    std::vector<std::size_t> out;
    for (const Frustum& fr : frusta) {
        b.brute.Query(fr, out);
        if (!IsAscending(out)) ++res.oracleAscendingViolations;
        std::sort(out.begin(), out.end());
        if (out.empty()) ++res.oracleEmpty; else ++res.oracleNonempty;
        oracleSets.push_back(out);
    }

    for (int bi = 0; bi < kBackendCount; ++bi) {
        for (std::size_t f = 0; f < frusta.size(); ++f) {
            b.backends[bi]->Query(frusta[f], out);
            if (!IsAscending(out)) ++res.ascendingViolations[bi]; // informational
            std::sort(out.begin(), out.end());
            if (out != oracleSets[f]) {
                if (++res.mismatches[bi] <= 2) {
                    std::size_t pos = 0;
                    const std::size_t n = std::min(out.size(), oracleSets[f].size());
                    while (pos < n && out[pos] == oracleSets[f][pos]) ++pos;
                    std::fprintf(stderr,
                        "  parity mismatch: backend=%s frustum=%zu oracle=%zu ids "
                        "got=%zu ids first-diff=%zu\n",
                        b.backends[bi]->Name(), f, oracleSets[f].size(), out.size(), pos);
                }
            }
        }
    }
    return res;
}

struct Scene {
    const char* name;
    std::vector<BoundingBox> boxes;
};

std::vector<Scene> MakeScenes() {
    std::vector<Scene> scenes;
    scenes.push_back(Scene{ "uniform-1k",    MakeUniformScene(1001u, 1000) });
    scenes.push_back(Scene{ "clustered-1k",  MakeClusteredScene(1002u, 1000) });
    scenes.push_back(Scene{ "grid-2k",       MakeGridScene() });
    scenes.push_back(Scene{ "degenerate-10", MakeDegenerateScene() });
    // scale-aware-epsilons-unwired: all-point scenes (every box zero-extent) are
    // the only input where UniformGridIndex's cell-size floor is the cell size;
    // one at the origin and one 1000 units away (float cell coordinates).
    for (const float offset : { 0.0f, 1000.0f }) {
        std::mt19937 rng(4242u);
        std::uniform_real_distribution<float> u(0.0f, 10.0f);
        std::vector<BoundingBox> pts(200);
        for (BoundingBox& b : pts) {
            b.min = { offset + u(rng), offset + u(rng), offset + u(rng) };
            b.max = b.min;
        }
        scenes.push_back(Scene{ offset == 0.0f ? "points-origin-200" : "points-far-200", std::move(pts) });
    }
    // Zero scene radius (every box the same point, 1000 units out): the floor
    // takes the factory's unit-scale fallback, the smallest cell it can produce.
    {
        BoundingBox p;
        p.min = { 1000.0f, 1000.0f, 1000.0f };
        p.max = p.min;
        scenes.push_back(Scene{ "points-coincident-far-50", std::vector<BoundingBox>(50, p) });
    }
    return scenes;
}

/// Seeded update stream: identical sequence applied to EVERY backend incl. the
/// oracle, so final visible sets must still match (plan §5 T3).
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
        const float cx = px(rng), cy = py(rng), cz = pz(rng);
        op.box.min = { cx - h, cy - h, cz - h };
        op.box.max = { cx + h, cy + h, cz + h };
        ops.push_back(op);
    }
    return ops;
}

// ---------------------------------------------------------------------------
// T1 — frustum-builder sanity: normalized planes, box fully inside the view
// intersects, box fully behind the camera does not (plus a beyond-far probe).
// ---------------------------------------------------------------------------
void TestFrustumBuilder() {
    const Frustum f = BuildViewFrustum({ 0.0f, 0.0f, 10.0f },  // position
                                       { 0.0f, 0.0f, 0.0f },   // target
                                       { 0.0f, 1.0f, 0.0f },   // up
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
    CHECK(allFinite);            // finite plane coefficients
    CHECK(worstLenErr < 1e-5f);  // all 6 normals normalized

    auto box = [](float x0, float y0, float z0, float x1, float y1, float z1) {
        BoundingBox b;
        b.min = { x0, y0, z0 };
        b.max = { x1, y1, z1 };
        return b;
    };

    CHECK(f.Intersects(box(-1.0f, -1.0f, -1.0f, 1.0f, 1.0f, 1.0f)));      // inside view
    CHECK(!f.Intersects(box(0.0f, 0.0f, 12.0f, 2.0f, 2.0f, 14.0f)));     // behind camera
    CHECK(!f.Intersects(box(0.0f, 0.0f, -200.0f, 2.0f, 2.0f, -198.0f))); // beyond far plane

    std::printf("frustum-builder: 6 planes, worst |len-1| = %.2e, "
                "inside/behind/far probes (PASS)\n", double(worstLenErr));
}

// ---------------------------------------------------------------------------
// T2 — parity: 4 scene presets x 256 seeded orbit frusta x 4 backends.
// Sorted output must equal the BruteForceIndex oracle exactly; raw output must
// not be ascending (order unspecified, see RunSweep). Coverage: the frustum set is derived
// from the scene box so the oracle returns non-empty AND empty results.
// ---------------------------------------------------------------------------
void TestParityRandomScenes() {
    std::vector<Scene> scenes = MakeScenes();
    for (std::size_t si = 0; si < scenes.size(); ++si) {
        Scene& sc = scenes[si];
        // A scene that is a single point has a zero-size box the orbit frusta
        // cannot frame; frame it with a unit box (other scenes unchanged).
        BoundingBox frame = SceneBox(sc.boxes);
        if (frame.max.x == frame.min.x && frame.max.y == frame.min.y && frame.max.z == frame.min.z) {
            frame.min = { frame.min.x - 1.0f, frame.min.y - 1.0f, frame.min.z - 1.0f };
            frame.max = { frame.max.x + 1.0f, frame.max.y + 1.0f, frame.max.z + 1.0f };
        }
        const std::vector<Frustum> frusta = MakeOrbitFrusta(
            frame, 31337u + static_cast<unsigned>(si),
            kFrusta, FrustumShape::kMixed);

        Bundle b;
        BuildAll(b, sc.boxes);
        const SweepResult res = RunSweep(b, frusta);

        CHECK(res.oracleNonempty > 0);               // some queries see boxes
        CHECK(res.oracleEmpty > 0);                  // some queries see none
        CHECK(res.oracleAscendingViolations == 0);   // oracle itself ascending
        for (int bi = 0; bi < kBackendCount; ++bi) {
            CHECK(res.mismatches[bi] == 0);
        }
        std::printf("parity[%s]: oracle nonempty=%d empty=%d, 4 backends x %d "
                    "frusta exact-match (PASS); unordered outputs (informational) "
                    "brute %d grid %d octree %d bvh %d\n",
                    sc.name, res.oracleNonempty, res.oracleEmpty, kFrusta,
                    res.ascendingViolations[0], res.ascendingViolations[1],
                    res.ascendingViolations[2], res.ascendingViolations[3]);
    }
}

// ---------------------------------------------------------------------------
// T3 — update-parity: 100 seeded Update(id, movedBox) applied to every backend
// (oracle included), then all 256 frusta re-queried — still oracle-equal
// under each backend's documented update semantics.
// ---------------------------------------------------------------------------
void TestUpdateParity() {
    std::vector<Scene> scenes = MakeScenes();
    for (std::size_t si = 0; si < scenes.size(); ++si) {
        Scene& sc = scenes[si];
        const BoundingBox sb = SceneBox(sc.boxes);

        Bundle b;
        BuildAll(b, sc.boxes);

        const std::vector<UpdateOp> ops =
            MakeUpdates(sc.boxes, 90901u + static_cast<unsigned>(si), kUpdateCount);
        for (const UpdateOp& op : ops) {
            for (int bi = 0; bi < kBackendCount; ++bi) b.backends[bi]->Update(op.id, op.box);
        }

        // Same seed as T2 -> byte-identical frusta, so this is a true re-run.
        const std::vector<Frustum> frusta = MakeOrbitFrusta(
            sb, 31337u + static_cast<unsigned>(si), kFrusta, FrustumShape::kMixed);
        const SweepResult res = RunSweep(b, frusta);

        CHECK(res.oracleAscendingViolations == 0);
        for (int bi = 0; bi < kBackendCount; ++bi) {
            CHECK(res.mismatches[bi] == 0);
        }
        std::printf("update-parity[%s]: %d updates -> 4 backends x %d frusta "
                    "still oracle-equal (PASS)\n",
                    sc.name, kUpdateCount, kFrusta);
    }
}

// ---------------------------------------------------------------------------
// T4 — zero-alloc Query (profiler-suite counter pattern): ONE warm-up Query
// per backend with the output vector already reserved (kFrusta covers the
// worst-case visible set of the narrow frusta, asserted below), then 256
// measured queries -> operator-new delta == 0.
// ---------------------------------------------------------------------------
void TestZeroAllocQuery() {
    const std::vector<BoundingBox> boxes = MakeUniformScene(1001u, 1000);
    Bundle b;
    BuildAll(b, boxes);

    // Narrow frusta through the scene: worst-case visible count must fit the
    // reserve(kFrusta) so no measured query can grow the output vector.
    const std::vector<Frustum> frusta = MakeOrbitFrusta(
        SceneBox(boxes), 51501u, kFrusta, FrustumShape::kNarrow);

    std::size_t maxVisible = 0;
    int firstNonempty = -1;
    std::vector<std::size_t> out;
    for (int f = 0; f < kFrusta; ++f) {
        b.brute.Query(frusta[static_cast<std::size_t>(f)], out);
        maxVisible = std::max(maxVisible, out.size());
        if (firstNonempty < 0 && !out.empty()) firstNonempty = f;
    }
    CHECK(maxVisible <= static_cast<std::size_t>(kFrusta)); // reserve(256) covers worst case
    CHECK(firstNonempty >= 0);                              // warm-up fills the output path

    out.clear();
    out.reserve(static_cast<std::size_t>(kFrusta));
    std::fflush(nullptr); // warm lazily-allocated stdio state before measuring

    for (int bi = 0; bi < kBackendCount; ++bi) {
        out.clear();
        b.backends[bi]->Query(frusta[static_cast<std::size_t>(firstNonempty)], out); // warm-up

        std::fflush(nullptr);
        const std::size_t before = g_allocCount;
        std::size_t acc = 0;
        for (int f = 0; f < kFrusta; ++f) {
            b.backends[bi]->Query(frusta[static_cast<std::size_t>(f)], out);
            acc += out.size();
        }
        const std::size_t delta = g_allocCount - before;
        CHECK(delta == 0);
        std::printf("zero-alloc-query: %s warm-up + %d queries -> %zu heap "
                    "allocations, %zu visible total (PASS)\n",
                    b.backends[bi]->Name(), kFrusta, delta, acc);
    }
}

// ---------------------------------------------------------------------------
// T5 — memory accounting: MemoryUsage() > 0 for a non-empty index, == 0 after
// Build({}), and unchanged across queries (all scratch reserved at Build).
// ---------------------------------------------------------------------------
void TestMemoryAccounting() {
    const std::vector<BoundingBox> boxes = MakeUniformScene(1001u, 1000);
    const std::vector<Frustum> frusta = MakeOrbitFrusta(
        SceneBox(boxes), 61601u, 32, FrustumShape::kMixed);

    Bundle emptyB;
    BuildEmpty(emptyB);
    for (int bi = 0; bi < kBackendCount; ++bi) {
        CHECK(emptyB.backends[bi]->MemoryUsage() == 0);
    }

    Bundle b;
    BuildAll(b, boxes);
    std::vector<std::size_t> out;
    for (int bi = 0; bi < kBackendCount; ++bi) {
        const std::size_t m0 = b.backends[bi]->MemoryUsage();
        CHECK(m0 > 0);
        for (const Frustum& fr : frusta) b.backends[bi]->Query(fr, out);
        CHECK(b.backends[bi]->MemoryUsage() == m0);
        std::printf("memory-accounting: %s empty=0 nonempty=%zu queries "
                    "unchanged (PASS)\n", b.backends[bi]->Name(), m0);
    }
}

// ---------------------------------------------------------------------------
// T6 — name metadata: Name() non-empty, contains '(' and carries one of the
// documented update-semantics tags {direct, refit, rebuild, reinsert} (§3).
// Exact wording is per-adapter, so the assertion is tag-set based.
// ---------------------------------------------------------------------------
char LowerAscii(char c) {
    return (c >= 'A' && c <= 'Z') ? static_cast<char>(c - 'A' + 'a') : c;
}

bool ContainsTagInsensitive(const char* haystack, const char* needle) {
    for (const char* h = haystack; *h; ++h) {
        const char* a = h;
        const char* bn = needle;
        while (*a && *bn && LowerAscii(*a) == LowerAscii(*bn)) { ++a; ++bn; }
        if (!*bn) return true;
    }
    return false;
}

void TestNameMetadata() {
    static constexpr const char* kKnownTags[] = { "direct", "refit", "rebuild", "reinsert" };

    Bundle b;
    for (int bi = 0; bi < kBackendCount; ++bi) {
        const char* raw = b.backends[bi]->Name();
        CHECK(raw != nullptr);
        const char* n = raw ? raw : "";
        CHECK(n[0] != '\0');
        CHECK(std::strchr(n, '(') != nullptr); // update tag sits in parens
        bool hasTag = false;
        for (const char* tag : kKnownTags) {
            hasTag = hasTag || ContainsTagInsensitive(n, tag);
        }
        CHECK(hasTag);
        std::printf("name-metadata: \"%s\" (PASS)\n", n);
    }
}

// ---------------------------------------------------------------------------
// T7 — degenerate inputs: (a) Build({}) -> every query empty on every backend;
// (b) a frustum aimed away from the scene -> empty everywhere; (c) Update with
// id >= N ignored (no crash) and parity preserved afterwards.
// ---------------------------------------------------------------------------
int CountNonempty(SpatialIndex& idx, const std::vector<Frustum>& frusta) {
    int n = 0;
    std::vector<std::size_t> out;
    for (const Frustum& fr : frusta) {
        idx.Query(fr, out);
        if (!out.empty()) ++n;
    }
    return n;
}

void TestDegenerate() {
    // (a) empty Build.
    const std::vector<Frustum> frusta = MakeOrbitFrusta(
        SceneBox(MakeUniformScene(1001u, 1000)), 7777u, kFrusta, FrustumShape::kMixed);
    Bundle emptyB;
    BuildEmpty(emptyB);
    CHECK(CountNonempty(emptyB.brute, frusta) == 0);
    for (int bi = 0; bi < kBackendCount; ++bi) {
        CHECK(CountNonempty(*emptyB.backends[bi], frusta) == 0);
    }
    std::printf("degenerate[empty-build]: oracle + 4 backends empty on %d "
                "frusta (PASS)\n", kFrusta);

    // (b) frustum missing everything + (c) unknown-id updates, on the
    // degenerate 10-box scene.
    const std::vector<BoundingBox> deg = MakeDegenerateScene();
    const BoundingBox sb = SceneBox(deg);
    Bundle b;
    BuildAll(b, deg);

    const Frustum away = MakeAwayFrustum(sb);
    std::vector<std::size_t> out;
    b.brute.Query(away, out);
    CHECK(out.empty()); // precondition: the oracle sees nothing
    for (int bi = 0; bi < kBackendCount; ++bi) {
        b.backends[bi]->Query(away, out);
        CHECK(out.empty());
    }
    std::printf("degenerate[away-frustum]: oracle + 4 backends empty (PASS)\n");

    const BoundingBox idk = sb; // any box; the UPDATE must be ignored
    for (int bi = 0; bi < kBackendCount; ++bi) {
        b.backends[bi]->Update(deg.size(), idk);          // id == N
        b.backends[bi]->Update(deg.size() + 99000u, idk); // id >> N
    }
    const std::vector<Frustum> degFrusta = MakeOrbitFrusta(
        sb, 31337u + 3u, kFrusta, FrustumShape::kMixed); // same seed as T2 degenerate
    const SweepResult res = RunSweep(b, degFrusta);
    for (int bi = 0; bi < kBackendCount; ++bi) {
        CHECK(res.mismatches[bi] == 0);
    }
    std::printf("degenerate[unknown-id]: Update(id >= N) ignored, parity "
                "preserved on %d frusta (PASS)\n", kFrusta);
}

// ---------------------------------------------------------------------------
// T8 — generation-stamp wrap (runtime-latency-zero-alloc-bridge `stamp-wrap-test`).
// BVHIndex and UniformGridIndex dedupe on a per-id stamp equal to the current
// query generation, and emit an id at its first exact test of the query
// (unordered-query-production). When `++gen` wraps to 0 the stamps must be
// cleared, or ids stamped by an OLD query whose generation equals the
// post-wrap one would read as "already tested" and be SKIPPED -- visible ids
// silently missing. Setup: one real query at gen 1 (a wide frustum, so many
// ids get stamp 1), then the counter is forced to UINT32_MAX-2 and 5 more
// queries run: gens UINT32_MAX-1, UINT32_MAX, wrap -> 1, 2, 3. The two
// pre-wrap queries use the away frustum, which reaches no id, so the gen-1
// stamps survive to the wrap query; the wrap query is the WIDE frustum, so a
// missing reset drops every one of them. Every query is oracle-checked.
// (Before unordered-query-production the failure mode was the opposite --
// stale ids EMITTED by the ascending sweep -- and the wrap query was the away
// frustum; the sequence changed with the emit rule, and both versions were
// mutation-proven.)
// ---------------------------------------------------------------------------
void TestStampWrap() {
    const std::vector<BoundingBox> boxes = MakeUniformScene(4242u, 2000);
    const BoundingBox sb = SceneBox(boxes);
    const std::vector<Frustum> frusta =
        MakeOrbitFrusta(sb, 5150u, kFrusta, FrustumShape::kMixed);

    Bundle b;
    BuildAll(b, boxes);

    // The frustum the oracle sees the most boxes through.
    std::vector<std::size_t> out;
    std::size_t wideIdx = 0;
    std::size_t wideCount = 0;
    for (std::size_t i = 0; i < frusta.size(); ++i) {
        b.brute.Query(frusta[i], out);
        if (out.size() > wideCount) {
            wideCount = out.size();
            wideIdx = i;
        }
    }
    CHECK(wideCount > 0); // precondition: gen 1 stamps real visible ids
    const Frustum away = MakeAwayFrustum(sb);
    b.brute.Query(away, out);
    CHECK(out.empty()); // precondition: the wrap query's oracle is empty

    // Queries after the forced counter: two before the wrap (away: they must
    // not re-stamp the gen-1 ids -- a first draft that used other frusta here
    // stayed green under mutation), the wrap itself (wide), and two after it.
    const Frustum* sequence[5] = { &away, &away, &frusta[wideIdx], &away, &frusta[wideIdx] };

    SpatialIndex* stamped[2] = { &b.grid, &b.bvh };
    for (SpatialIndex* index : stamped) {
        index->Query(frusta[wideIdx], out); // gen 1: stamps wideCount ids
        CHECK(out.size() == wideCount);
        if (index == &b.grid) b.grid.SetQueryGenerationForTest(0xFFFFFFFFu - 2u);
        if (index == &b.bvh) b.bvh.SetQueryGenerationForTest(0xFFFFFFFFu - 2u);

        std::vector<std::size_t> oracle;
        int mismatches = 0;
        for (int q = 0; q < 5; ++q) {
            b.brute.Query(*sequence[q], oracle);
            index->Query(*sequence[q], out);
            std::sort(out.begin(), out.end());
            if (out != oracle) {
                ++mismatches;
                std::fprintf(stderr,
                             "FAIL stamp-wrap[%s] query %d: %zu ids vs oracle %zu\n",
                             index->Name(), q, out.size(), oracle.size());
            }
        }
        CHECK(mismatches == 0);
        std::printf("stamp-wrap[%s]: gen forced to UINT32_MAX-2, %d/5 queries across the "
                    "wrap oracle-equal, %zu gen-1 stamps at risk (%s)\n",
                    index->Name(), 5 - mismatches, wideCount,
                    mismatches == 0 ? "PASS" : "FAIL");
    }
}

// ---------------------------------------------------------------------------
// T9 — concurrent queries with per-thread QueryScratch
// (runtime-latency-zero-alloc-bridge `thread-safe-scratch-and-wrap`).
// 4 threads query ONE grid and ONE BVH at the same time, each through its own
// prepared scratch, 8 passes over 256 frusta; every result is compared (as a
// sorted set) to the oracle computed beforehand. Each scratch's generation
// starts near UINT32_MAX, so every thread also crosses its own wrap
// mid-run. Also checked: an unprepared scratch, or one prepared for an older
// build, returns an empty result instead of reading stale stamps.
// Harness check (2026-10-15, not asserted): the same harness calling the
// SHARED Query() instead produced 6092 / 6108 / 6095 BVH and 2 / 8 / 9 grid
// mismatches out of 8192 queries in 3 runs, so the threads do overlap and the
// zero here is evidence for the scratch path, not an artefact of serial luck.
// ---------------------------------------------------------------------------
template <class Index>
int RunConcurrentScratch(const Index& index, const std::vector<Frustum>& frusta,
                         const std::vector<std::vector<std::size_t>>& oracle, int threads,
                         int passes, bool useScratch) {
    std::vector<int> mismatches(static_cast<std::size_t>(threads), 0);
    std::vector<std::thread> pool;
    for (int t = 0; t < threads; ++t) {
        pool.emplace_back([&, t]() {
            nosp::spatial::QueryScratch scratch;
            index.PrepareScratch(scratch);
            scratch.gen = 0xFFFFFFFFu - 300u * static_cast<std::uint32_t>(t + 1);
            std::vector<std::size_t> out;
            out.reserve(4096);
            for (int p = 0; p < passes; ++p) {
                for (std::size_t f = 0; f < frusta.size(); ++f) {
                    if (useScratch) {
                        index.Query(frusta[f], out, scratch);
                    } else {
                        index.Query(frusta[f], out);
                    }
                    std::sort(out.begin(), out.end());
                    if (out != oracle[f]) ++mismatches[static_cast<std::size_t>(t)];
                }
            }
        });
    }
    for (std::thread& th : pool) th.join();
    int total = 0;
    for (const int m : mismatches) total += m;
    return total;
}

void TestConcurrentScratch() {
    const std::vector<BoundingBox> boxes = MakeUniformScene(9090u, 2000);
    const std::vector<Frustum> frusta =
        MakeOrbitFrusta(SceneBox(boxes), 31337u, kFrusta, FrustumShape::kMixed);
    Bundle b;
    BuildAll(b, boxes);

    std::vector<std::vector<std::size_t>> oracle(frusta.size());
    for (std::size_t f = 0; f < frusta.size(); ++f) {
        b.brute.Query(frusta[f], oracle[f]);
        std::sort(oracle[f].begin(), oracle[f].end());
    }

    const int gridMismatch = RunConcurrentScratch(b.grid, frusta, oracle, 4, 8, true);
    const int bvhMismatch = RunConcurrentScratch(b.bvh, frusta, oracle, 4, 8, true);
    const int octMismatch = RunConcurrentScratch(b.octree, frusta, oracle, 4, 8, true);
    CHECK(gridMismatch == 0);
    CHECK(bvhMismatch == 0);
    CHECK(octMismatch == 0);

    // Octree Update() keeps the build but changes the tree: a scratch
    // prepared before it must be refused, and a re-prepared one is correct.
    {
        nosp::spatial::QueryScratch before;
        b.octree.PrepareScratch(before);
        b.octree.Update(0, boxes[0]); // same box: a refit that still bumps the serial
        std::vector<std::size_t> o;
        b.octree.Query(frusta[0], o, before);
        CHECK(o.empty());
        b.octree.PrepareScratch(before);
        b.octree.Query(frusta[0], o, before);
        std::sort(o.begin(), o.end());
        CHECK(o == oracle[0]);
    }

    // Guard: a scratch that was never prepared, or prepared for an older
    // build, yields nothing (no stale stamps, no out-of-range read).
    nosp::spatial::QueryScratch blank;
    std::vector<std::size_t> out;
    b.bvh.Query(frusta[0], out, blank);
    CHECK(out.empty());
    nosp::spatial::QueryScratch old;
    b.grid.PrepareScratch(old);
    b.grid.Build(std::span<const BoundingBox>(boxes.data(), boxes.size())); // new build
    b.grid.Query(frusta[0], out, old);
    CHECK(out.empty());
    b.grid.PrepareScratch(old);
    b.grid.Query(frusta[0], out, old);
    std::sort(out.begin(), out.end());
    CHECK(out == oracle[0]);

    std::printf("concurrent-scratch: 4 threads x 8 passes x %d frusta (each thread crossing "
                "its own gen wrap): grid %d, BVH %d, octree %d mismatches; stale/unprepared "
                "scratch -> empty (%s)\n",
                kFrusta, gridMismatch, bvhMismatch, octMismatch,
                (gridMismatch == 0 && bvhMismatch == 0 && octMismatch == 0) ? "PASS" : "FAIL");
}

// ---------------------------------------------------------------------------
// T10 — hostile boxes and an infinite far plane (robust-frustum-coherency,
// degenerate half). Probe phase: reports per backend whether Build survives and
// whether Query stays oracle-equal when the scene contains NaN, inverted
// (min > max) and infinite boxes, and when the far plane distance is +inf.
// ---------------------------------------------------------------------------
void TestHostileBoxes() {
    const float qnan = std::numeric_limits<float>::quiet_NaN();
    const float inf = std::numeric_limits<float>::infinity();
    const std::vector<BoundingBox> clean = MakeUniformScene(7171u, 500);
    const BoundingBox sb = SceneBox(clean);
    std::vector<Frustum> frusta = MakeOrbitFrusta(sb, 4545u, 64, FrustumShape::kMixed);
    const std::size_t finiteCount = frusta.size();
    for (std::size_t i = 0; i < finiteCount; ++i) {
        Frustum f = frusta[i];
        f.planes[5].distance = inf; // infinite far plane
        frusta.push_back(f);
    }

    struct Kind {
        const char* name;
        void (*apply)(std::vector<BoundingBox>&, float, float);
    };
    const Kind kinds[] = {
        { "none", [](std::vector<BoundingBox>&, float, float) {} },
        { "one-nan-coord", [](std::vector<BoundingBox>& v, float n, float) { v[10].min.x = n; } },
        { "all-nan", [](std::vector<BoundingBox>& v, float n, float) {
              v[20].min = { n, n, n };
              v[20].max = { n, n, n };
          } },
        { "inverted", [](std::vector<BoundingBox>& v, float, float) { std::swap(v[30].min, v[30].max); } },
        { "inf-extent", [](std::vector<BoundingBox>& v, float, float i) { v[40].max.x = i; } },
    };

    for (const Kind& kind : kinds) {
        std::vector<BoundingBox> boxes = clean;
        kind.apply(boxes, qnan, inf);
        BruteForceIndex brute;
        brute.Build(std::span<const BoundingBox>(boxes.data(), boxes.size()));
        UniformGridIndex grid;
        OctreeIndex octree;
        BVHIndex bvh;
        SpatialIndex* backends[3] = { &grid, &octree, &bvh };
        std::printf("hostile[%s]:", kind.name);
        for (SpatialIndex* index : backends) {
            int mismatches = 0;
            const char* outcome = "ok";
            try {
                index->Build(std::span<const BoundingBox>(boxes.data(), boxes.size()));
                std::vector<std::size_t> oracle;
                std::vector<std::size_t> out;
                for (const Frustum& fr : frusta) {
                    brute.Query(fr, oracle);
                    std::sort(oracle.begin(), oracle.end());
                    index->Query(fr, out);
                    std::sort(out.begin(), out.end());
                    if (out != oracle) ++mismatches;
                }
            } catch (const std::exception& e) {
                outcome = "THREW";
                std::printf(" [%.20s threw: %.60s]", index->Name(), e.what());
            }
            std::printf(" %.12s=%s/%d", index->Name(), outcome, mismatches);
            CHECK(std::string_view(outcome) == "ok"); // degenerate inputs never throw
            CHECK(mismatches == 0);
        }
        std::printf("  (of %zu frusta, half far=+inf)\n", frusta.size());
    }

    // Semantics pinned on the oracle: a NaN box is never visible (it has no
    // position); an infinite box is visible from some view.
    std::vector<BoundingBox> boxes = clean;
    boxes[20].min = { qnan, qnan, qnan };
    boxes[20].max = { qnan, qnan, qnan };
    boxes[40].max.x = inf;
    BruteForceIndex brute;
    brute.Build(std::span<const BoundingBox>(boxes.data(), boxes.size()));
    int nanSeen = 0;
    int infSeen = 0;
    std::vector<std::size_t> out;
    for (const Frustum& fr : frusta) {
        brute.Query(fr, out);
        for (const std::size_t id : out) {
            if (id == 20) ++nanSeen;
            if (id == 40) ++infSeen;
        }
    }
    CHECK(nanSeen == 0);
    CHECK(infSeen > 0);

    // Update into and out of a hostile box goes through the rebuild path and
    // keeps parity on every backend.
    UniformGridIndex grid;
    OctreeIndex octree;
    BVHIndex bvh;
    SpatialIndex* backends[3] = { &grid, &octree, &bvh };
    for (SpatialIndex* index : backends) {
        index->Build(std::span<const BoundingBox>(clean.data(), clean.size()));
        std::vector<BoundingBox> cur = clean;
        const BoundingBox hostile[3] = { boxes[20], boxes[40], clean[5] };
        int mism = 0;
        for (const BoundingBox& h : hostile) {
            cur[5] = h;
            index->Update(5, h);
            brute.Build(std::span<const BoundingBox>(cur.data(), cur.size()));
            std::vector<std::size_t> o1;
            std::vector<std::size_t> o2;
            for (const Frustum& fr : frusta) {
                brute.Query(fr, o1);
                index->Query(fr, o2);
                std::sort(o1.begin(), o1.end());
                std::sort(o2.begin(), o2.end());
                if (o1 != o2) ++mism;
            }
        }
        CHECK(mism == 0);
        std::printf("hostile-update[%.12s]: NaN -> inf -> finite on id 5, %d mismatches\n",
                    index->Name(), mism);
    }
    std::printf("hostile-semantics: NaN box visible on %d views (must be 0), inf box on %d\n",
                nanSeen, infSeen);
}

// ---------------------------------------------------------------------------
// T11 — plane coherency + fully-inside shortcut (robust-frustum-coherency,
// speed half). The default Query path tests the last rejecting plane first and
// emits a fully-inside node / cell without per-box tests; the legacy path
// (QueryScratch::legacyFrustumTest) is the old per-box Frustum::Intersects.
// Asserts, with COUNTERS (never wall-clock): (a) set parity vs the oracle on
// 4 scenes x kFrusta frusta for both paths and the plain Query, (b) strictly
// fewer exact box tests on a wide frustum, never more overall, (c) parity on
// hostile scenes (NaN / infinite / inverted boxes, infinite far plane).
// ---------------------------------------------------------------------------
struct ShortcutBackend {
    const char* name;
    const nosp::spatial::SpatialIndex* index;
    void (*prepare)(const nosp::spatial::SpatialIndex&, nosp::spatial::QueryScratch&);
    void (*query)(const nosp::spatial::SpatialIndex&, const Frustum&,
                  std::vector<std::size_t>&, nosp::spatial::QueryScratch&);
};

template <class Index>
ShortcutBackend MakeShortcutBackend(const char* name, const Index& index) {
    return ShortcutBackend{
        name, &index,
        [](const nosp::spatial::SpatialIndex& i, nosp::spatial::QueryScratch& s) {
            static_cast<const Index&>(i).PrepareScratch(s);
        },
        [](const nosp::spatial::SpatialIndex& i, const Frustum& f,
           std::vector<std::size_t>& o, nosp::spatial::QueryScratch& s) {
            static_cast<const Index&>(i).Query(f, o, s);
        } };
}

struct ShortcutTotals {
    nosp::math::FrustumQueryStats coherent;
    nosp::math::FrustumQueryStats legacy;
    int mismatches = 0;
};

ShortcutTotals RunShortcutSweep(const ShortcutBackend& be, BruteForceIndex& brute,
                                const std::vector<Frustum>& frusta) {
    ShortcutTotals t;
    nosp::spatial::QueryScratch fresh;
    nosp::spatial::QueryScratch old;
    be.prepare(*be.index, fresh);
    be.prepare(*be.index, old);
    fresh.countTests = true;
    old.countTests = true;
    old.legacyFrustumTest = true;
    std::vector<std::size_t> oracle;
    std::vector<std::size_t> a;
    std::vector<std::size_t> b;
    std::vector<std::size_t> plain;
    for (const Frustum& fr : frusta) {
        brute.Query(fr, oracle);
        std::sort(oracle.begin(), oracle.end());
        be.query(*be.index, fr, a, fresh);
        be.query(*be.index, fr, b, old);
        be.index->Query(fr, plain);
        std::sort(a.begin(), a.end());
        std::sort(b.begin(), b.end());
        std::sort(plain.begin(), plain.end());
        if (a != oracle || b != oracle || plain != oracle) ++t.mismatches;
        // no id may be emitted twice (the stamp dedupe covers the shortcut too)
        if (std::adjacent_find(a.begin(), a.end()) != a.end()) ++t.mismatches;
    }
    t.coherent = fresh.stats;
    t.legacy = old.stats;
    return t;
}

unsigned long long U64(std::uint64_t v) { return static_cast<unsigned long long>(v); }

// T11b: OrthoTree returns a node box as min + size, which can round 1 ulp below the
// true max (audit 2026-10-30). Box B sits exactly on that max, just outside a plane
// placed between the rounded and the true max: BruteForce rejects B, so an Inside
// verdict on the unwidened root would emit it untested.
void TestOctreeNodeBoxUlp() {
    std::vector<BoundingBox> boxes = {
        BoundingBox{ Vector3{ -0.93122256f, -1.0f, -1.0f }, Vector3{ -0.5f, 1.0f, 1.0f } },
        BoundingBox{ Vector3{ 255.58395f, 0.0f, 0.0f }, Vector3{ 255.58395f, 0.0f, 0.0f } },
    };
    Frustum f{};
    f.planes[0].normal = { -1.0f, 0.0f, 0.0f };
    f.planes[0].distance = 255.58394f;
    const Vector3 others[5] = { { 1, 0, 0 }, { 0, 1, 0 }, { 0, -1, 0 }, { 0, 0, 1 }, { 0, 0, -1 } };
    for (int i = 0; i < 5; ++i) {
        f.planes[i + 1].normal = others[i];
        f.planes[i + 1].distance = 1.0e6f;
    }
    CHECK(!f.Intersects(boxes[1]));
    Bundle b;
    BuildAll(b, boxes);
    const ShortcutBackend octree = MakeShortcutBackend("octree", b.octree);
    const std::vector<Frustum> frusta = { f };
    const ShortcutTotals t = RunShortcutSweep(octree, b.brute, frusta);
    CHECK(t.mismatches == 0);
}

void TestFrustumShortcut() {
    std::vector<Scene> scenes = MakeScenes();
    scenes.resize(4); // uniform-1k, clustered-1k, grid-2k, degenerate-10
    for (std::size_t si = 0; si < scenes.size(); ++si) {
        Scene& sc = scenes[si];
        const std::vector<Frustum> frusta = MakeOrbitFrusta(
            SceneBox(sc.boxes), 31337u + static_cast<unsigned>(si), kFrusta, FrustumShape::kMixed);
        Bundle b;
        BuildAll(b, sc.boxes);
        const ShortcutBackend backends[3] = { MakeShortcutBackend("grid", b.grid),
                                              MakeShortcutBackend("octree", b.octree),
                                              MakeShortcutBackend("bvh", b.bvh) };
        for (const ShortcutBackend& be : backends) {
            const ShortcutTotals t = RunShortcutSweep(be, b.brute, frusta);
            CHECK(t.mismatches == 0);
            CHECK(t.coherent.boxTests <= t.legacy.boxTests);
            std::printf("shortcut[%s/%s]: %d frusta, %d mismatches | box tests %llu (legacy %llu), "
                        "node tests %llu (legacy %llu), plane evals %llu (legacy %llu), "
                        "inside subtrees %llu, ids without a test %llu\n",
                        sc.name, be.name, kFrusta, t.mismatches,
                        U64(t.coherent.boxTests), U64(t.legacy.boxTests),
                        U64(t.coherent.nodeTests), U64(t.legacy.nodeTests),
                        U64(t.coherent.planeTests), U64(t.legacy.planeTests),
                        U64(t.coherent.insideSubtrees), U64(t.coherent.idsWithoutTest));
        }
    }

    // Wide frustum on a 4000-box scene: it contains the whole scene (fovy 80
    // from 3x the scene extent), so the shortcut must remove exact tests.
    {
        const std::vector<BoundingBox> boxes = MakeUniformScene(5150u, 4000);
        const std::vector<Frustum> all =
            MakeOrbitFrusta(SceneBox(boxes), 777u, 8, FrustumShape::kMixed);
        const std::vector<Frustum> wide = { all[4] }; // i%5==4 -> 80 deg, i%4==0 -> near/far wrap the scene
        Bundle b;
        BuildAll(b, boxes);
        const ShortcutBackend backends[3] = { MakeShortcutBackend("grid", b.grid),
                                              MakeShortcutBackend("octree", b.octree),
                                              MakeShortcutBackend("bvh", b.bvh) };
        for (const ShortcutBackend& be : backends) {
            const ShortcutTotals t = RunShortcutSweep(be, b.brute, wide);
            CHECK(t.mismatches == 0);
            CHECK(t.coherent.boxTests < t.legacy.boxTests);
            CHECK(t.coherent.idsWithoutTest > 0);
            CHECK(t.coherent.insideSubtrees > 0);
            CHECK(t.legacy.insideSubtrees == 0);
            std::printf("shortcut-wide[%s]: box tests %llu vs legacy %llu (node tests %llu vs %llu), "
                        "ids emitted without a test %llu of %zu\n",
                        be.name, U64(t.coherent.boxTests), U64(t.legacy.boxTests),
                        U64(t.coherent.nodeTests), U64(t.legacy.nodeTests),
                        U64(t.coherent.idsWithoutTest), boxes.size());
        }
    }

    // Hostile scenes through the new path: NaN, infinite and inverted boxes,
    // half the frusta with an infinite far plane (T10 covers the plain Query).
    {
        const float qnan = std::numeric_limits<float>::quiet_NaN();
        const float inf = std::numeric_limits<float>::infinity();
        const std::vector<BoundingBox> clean = MakeUniformScene(7171u, 800);
        std::vector<Frustum> frusta =
            MakeOrbitFrusta(SceneBox(clean), 4545u, 64, FrustumShape::kMixed);
        const std::size_t finiteCount = frusta.size();
        for (std::size_t i = 0; i < finiteCount; ++i) {
            Frustum f = frusta[i];
            f.planes[5].distance = inf;
            frusta.push_back(f);
        }
        for (int kind = 0; kind < 4; ++kind) {
            std::vector<BoundingBox> boxes = clean;
            if (kind == 0) {
                boxes[20].min = { qnan, qnan, qnan };
                boxes[20].max = { qnan, qnan, qnan };
            }
            if (kind == 1) boxes[40].max.x = inf;
            if (kind == 2) std::swap(boxes[30].min, boxes[30].max);
            if (kind == 3) boxes[10].min.x = qnan;
            Bundle b;
            BuildAll(b, boxes);
            const ShortcutBackend backends[3] = { MakeShortcutBackend("grid", b.grid),
                                                  MakeShortcutBackend("octree", b.octree),
                                                  MakeShortcutBackend("bvh", b.bvh) };
            for (const ShortcutBackend& be : backends) {
                const ShortcutTotals t = RunShortcutSweep(be, b.brute, frusta);
                CHECK(t.mismatches == 0);
                std::printf("shortcut-hostile[kind %d/%s]: %d mismatches over %zu frusta "
                            "(inside subtrees %llu)\n",
                            kind, be.name, t.mismatches, frusta.size(),
                            U64(t.coherent.insideSubtrees));
            }
        }
    }

    // An Update that makes a box inverted switches the shortcut off for that
    // build; parity must hold across it on every backend.
    {
        const std::vector<BoundingBox> clean = MakeUniformScene(8181u, 600);
        const std::vector<Frustum> frusta =
            MakeOrbitFrusta(SceneBox(clean), 99u, 64, FrustumShape::kMixed);
        Bundle b;
        BuildAll(b, clean);
        BoundingBox flipped = clean[7];
        std::swap(flipped.min, flipped.max);
        for (int i = 0; i < kBackendCount; ++i) b.backends[i]->Update(7, flipped);
        const ShortcutBackend backends[3] = { MakeShortcutBackend("grid", b.grid),
                                              MakeShortcutBackend("octree", b.octree),
                                              MakeShortcutBackend("bvh", b.bvh) };
        int mism = 0;
        for (const ShortcutBackend& be : backends) {
            mism += RunShortcutSweep(be, b.brute, frusta).mismatches;
        }
        CHECK(mism == 0);
        std::printf("shortcut-update-inverted: %d mismatches on grid/octree/bvh after Update(7, inverted)\n",
                    mism);
    }
}

} // namespace

int main() {
    std::printf("Running baseline-static-partitioner tests...\n");
    std::fflush(nullptr); // warm stdio before any allocation-counting test

    TestFrustumBuilder();     // T1
    TestParityRandomScenes(); // T2
    TestUpdateParity();       // T3
    TestZeroAllocQuery();     // T4
    TestMemoryAccounting();   // T5
    TestNameMetadata();       // T6
    TestDegenerate();         // T7
    TestStampWrap();          // T8
    TestConcurrentScratch();  // T9
    TestHostileBoxes();       // T10
    TestFrustumShortcut();    // T11
    TestOctreeNodeBoxUlp();   // T11b

    std::printf("Checks: %d, Failures: %d\n", g_checks, g_failures);
    return g_failures == 0 ? 0 : 1;
}
