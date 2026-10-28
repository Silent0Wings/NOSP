// Tests for nosp::math geometry primitives (plan_core_geometry_math.md, Stage 3 Item 10).
//
// Every shared primitive is compared BIT-EXACTLY (memcmp on the result bytes)
// against the implementation it mirrors (for helpers removed by the 2026-10-28
// Stage 2 migration, the verbatim pre-migration copy in `ref::`), on seeded random inputs that
// include signed zeros, integer ties, degenerate and inverted boxes, and a few
// NaN / infinity specials. Known-answer cases pin the documented semantics.
//
// How each original is reached:
//  - MeshSplitter::SurfaceArea, MeshSplitter::OverlapVolume: LINKED
//    (src/spatial/MeshSplitter.cpp).
//  - detail::SlabTestInv, detail::TriIntersect: now thin forwarders to
//    math::RaySlab / math::RayTriangle (src/spatial/TraversalKernel.cpp). The
//    originals are preserved verbatim as `ref::SlabTestInv` / `ref::TriIntersect`
//    (copied from the HEAD body), and both the shared functions and the forwarders
//    are compared against them.
//  - FrustumPlane::SignedDistance: header-inline (SpatialIndex.hpp).
//  - Everything else is file-local (anonymous namespace) in its source file, so
//    namespace `ref` below carries a VERBATIM copy of the body with the source
//    line cited. If that source changes, re-copy it here.

#include "nosp/math/Geometry.hpp"
#include "nosp/spatial/MeshSplitter.hpp"
#include "nosp/spatial/SpatialIndex.hpp"
#include "nosp/spatial/TraversalKernel.hpp"

#include <algorithm>
#include <cmath>
#include <cstdio>
#include <cstring>
#include <limits>
#include <random>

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

// --- Verbatim reference copies of file-local originals -----------------------

namespace ref {

// src/spatial/BinnedSAHSplitter.cpp:64 (anonymous namespace), double result.
double BinnedSahSurfaceArea(const BoundingBox& box) {
    const double dx = double(box.max.x) - double(box.min.x);
    const double dy = double(box.max.y) - double(box.min.y);
    const double dz = double(box.max.z) - double(box.min.z);
    if (dx <= 0.0 || dy <= 0.0 || dz <= 0.0) return 0.0;
    return 2.0 * (dx * dy + dy * dz + dx * dz);
}

// src/camera/ViewpointMetricProfiler.cpp:178 (anonymous namespace).
double BoxSurfaceArea(const BoundingBox& box) {
    const double dx = std::max(0.0, double(box.max.x) - double(box.min.x));
    const double dy = std::max(0.0, double(box.max.y) - double(box.min.y));
    const double dz = std::max(0.0, double(box.max.z) - double(box.min.z));
    return 2.0 * (dx * dy + dy * dz + dz * dx);
}

// src/benchmark/Scenario.cpp:14 (anonymous namespace).
BoundingBox ScenarioTransformAABB(const BoundingBox& localBox, const Matrix& m) {
    Vector3 minAABB = { m.m12, m.m13, m.m14 };
    Vector3 maxAABB = { m.m12, m.m13, m.m14 };

    const float a[3] = { localBox.min.x, localBox.min.y, localBox.min.z };
    const float b[3] = { localBox.max.x, localBox.max.y, localBox.max.z };

    const float mat[3][3] = {
        { m.m0, m.m4, m.m8 },
        { m.m1, m.m5, m.m9 },
        { m.m2, m.m6, m.m10 }
    };

    for (int i = 0; i < 3; ++i) {
        for (int j = 0; j < 3; ++j) {
            float e = mat[i][j] * a[j];
            float f = mat[i][j] * b[j];
            if (e < f) {
                if (i == 0) { minAABB.x += e; maxAABB.x += f; }
                else if (i == 1) { minAABB.y += e; maxAABB.y += f; }
                else { minAABB.z += e; maxAABB.z += f; }
            } else {
                if (i == 0) { minAABB.x += f; maxAABB.x += e; }
                else if (i == 1) { minAABB.y += f; maxAABB.y += e; }
                else { minAABB.z += f; maxAABB.z += e; }
            }
        }
    }

    return BoundingBox{ minAABB, maxAABB };
}

// src/benchmark/SceneGenerator.cpp:54 (anonymous namespace).
BoundingBox SceneGenTransformAABB(const BoundingBox& local, const Matrix& m) noexcept {
    Vector3 lo{ m.m12, m.m13, m.m14 };
    Vector3 hi{ m.m12, m.m13, m.m14 };

    const float a[3] = { local.min.x, local.min.y, local.min.z };
    const float b[3] = { local.max.x, local.max.y, local.max.z };

    const float mat[3][3] = {
        { m.m0, m.m4, m.m8 },
        { m.m1, m.m5, m.m9 },
        { m.m2, m.m6, m.m10 }
    };

    for (int i = 0; i < 3; ++i) {
        for (int j = 0; j < 3; ++j) {
            const float e = mat[i][j] * a[j];
            const float f = mat[i][j] * b[j];
            float loTerm = 0.0f;
            float hiTerm = 0.0f;
            if (e < f) { loTerm = e; hiTerm = f; } else { loTerm = f; hiTerm = e; }
            if (i == 0) { lo.x += loTerm; hi.x += hiTerm; }
            else if (i == 1) { lo.y += loTerm; hi.y += hiTerm; }
            else { lo.z += loTerm; hi.z += hiTerm; }
        }
    }
    return BoundingBox{ lo, hi };
}

// src/spatial/NOSPNeuralIndex.cpp:14 and :21 (anonymous namespace).
BoundingBox MakeEmptyBox() noexcept {
    constexpr float kInfinity = std::numeric_limits<float>::infinity();
    return BoundingBox{
        Vector3{ kInfinity, kInfinity, kInfinity },
        Vector3{ -kInfinity, -kInfinity, -kInfinity }
    };
}

void ExpandBox(BoundingBox& box, const BoundingBox& other) noexcept {
    box.min.x = std::min(box.min.x, other.min.x);
    box.min.y = std::min(box.min.y, other.min.y);
    box.min.z = std::min(box.min.z, other.min.z);

    box.max.x = std::max(box.max.x, other.max.x);
    box.max.y = std::max(box.max.y, other.max.y);
    box.max.z = std::max(box.max.z, other.max.z);
}

// src/spatial/PCAOrientedIndex.cpp:73.
Vector3 PcaCentroid(const BoundingBox& box) noexcept {
    return { (box.min.x + box.max.x) * 0.5f,
             (box.min.y + box.max.y) * 0.5f,
             (box.min.z + box.max.z) * 0.5f };
}

// src/neural/ViewParameterPredictor.cpp:28.
Vector3 BoxCentroid(const BoundingBox& b) noexcept {
    return {
        (b.min.x + b.max.x) * 0.5f,
        (b.min.y + b.max.y) * 0.5f,
        (b.min.z + b.max.z) * 0.5f
    };
}

// src/spatial/TraversalKernel.cpp:7 at HEAD (pre-forwarding), verbatim.
float SlabTestInv(const BoundingBox& box, const Ray& ray, const Vector3& invDir,
                  float tMax) {
    // IEEE-safe slab test using the precomputed reciprocal: a parallel axis
    // gives +-inf on both bounds, and the sign-based ordering below still
    // classifies correctly (no 0 * inf: only invDir multiplications occur).
    // The slab order is chosen by the sign of invDir, not of direction: a
    // direction component of -0.0f compares >= 0 but its reciprocal is -inf,
    // and ordering by direction then made every such ray miss any box it does
    // not straddle on that axis (found by the counted grid DDA oracle test,
    // 2026-10-16). For every non-zero component the two signs agree, so results
    // are bit-identical to before; only the signed-zero case changes.
    float enter, exit;

    const float bx0 = (box.min.x - ray.position.x) * invDir.x;
    const float bx1 = (box.max.x - ray.position.x) * invDir.x;
    enter = (invDir.x >= 0.0f) ? bx0 : bx1;
    exit  = (invDir.x >= 0.0f) ? bx1 : bx0;

    const float by0 = (box.min.y - ray.position.y) * invDir.y;
    const float by1 = (box.max.y - ray.position.y) * invDir.y;
    const float ey = (invDir.y >= 0.0f) ? by0 : by1;
    const float xy = (invDir.y >= 0.0f) ? by1 : by0;
    if (ey > enter) enter = ey;
    if (xy < exit) exit = xy;

    const float bz0 = (box.min.z - ray.position.z) * invDir.z;
    const float bz1 = (box.max.z - ray.position.z) * invDir.z;
    const float ez = (invDir.z >= 0.0f) ? bz0 : bz1;
    const float xz = (invDir.z >= 0.0f) ? bz1 : bz0;
    if (ez > enter) enter = ez;
    if (xz < exit) exit = xz;

    // Miss: separated slabs, box entirely behind the origin (exit < 0), or entry beyond tMax.
    if (exit < 0.0f || enter > exit || enter > tMax) return -1.0f;
    // Origin inside box (enter < 0): entry distance is 0.0f.
    return (enter < 0.0f) ? 0.0f : enter;
}

// src/spatial/TraversalKernel.cpp:45 at HEAD (pre-forwarding), verbatim.
float TriIntersect(const nosp::spatial::Triangle& tri, const Ray& ray) {
    // Möller-Trumbore, double-sided.
    // Epsilon policy: kTiny (1e-8f) on the determinant rejects degenerate
    // (zero-area) triangles; t >= 0 uses no epsilon so a hit exactly at the
    // ray origin counts — brute-force parity uses the identical predicate.
    constexpr float kTiny = 1e-8f;

    const Vector3 e1 = { tri.v1.x - tri.v0.x, tri.v1.y - tri.v0.y, tri.v1.z - tri.v0.z };
    const Vector3 e2 = { tri.v2.x - tri.v0.x, tri.v2.y - tri.v0.y, tri.v2.z - tri.v0.z };

    // p = dir x e2
    const float px = ray.direction.y * e2.z - ray.direction.z * e2.y;
    const float py = ray.direction.z * e2.x - ray.direction.x * e2.z;
    const float pz = ray.direction.x * e2.y - ray.direction.y * e2.x;

    const float det = e1.x * px + e1.y * py + e1.z * pz;
    if (det > -kTiny && det < kTiny) return -1.0f; // double-sided: |det|
    const float invDet = 1.0f / det;

    const float tx = ray.position.x - tri.v0.x;
    const float ty = ray.position.y - tri.v0.y;
    const float tz = ray.position.z - tri.v0.z;

    const float u = (tx * px + ty * py + tz * pz) * invDet;
    if (u < 0.0f || u > 1.0f) return -1.0f;

    // q = t x e1
    const float qx = ty * e1.z - tz * e1.y;
    const float qy = tz * e1.x - tx * e1.z;
    const float qz = tx * e1.y - ty * e1.x;

    const float v = (ray.direction.x * qx + ray.direction.y * qy + ray.direction.z * qz) * invDet;
    if (v < 0.0f || u + v > 1.0f) return -1.0f;

    const float t = (e2.x * qx + e2.y * qy + e2.z * qz) * invDet;
    return (t >= 0.0f) ? t : -1.0f;
}

} // namespace ref

// --- Seeded random inputs ----------------------------------------------------

constexpr int kIters = 20000;

std::mt19937 g_rng(0x5EEDu);

// Signed zeros, integer ties (exact degeneracies), and general magnitudes.
float RandCoord() {
    switch (g_rng() % 8u) {
        case 0:  return 0.0f;
        case 1:  return -0.0f;
        case 2:  return float(int(g_rng() % 5u) - 2);
        default: {
            std::uniform_real_distribution<float> d(-100.0f, 100.0f);
            return d(g_rng);
        }
    }
}

Vector3 RandVec() {
    return Vector3{ RandCoord(), RandCoord(), RandCoord() };
}

// Deliberately unconstrained: inverted and degenerate boxes are inputs too.
BoundingBox RandBox() {
    return BoundingBox{ RandVec(), RandVec() };
}

const float kInf = std::numeric_limits<float>::infinity();
const float kNaN = std::numeric_limits<float>::quiet_NaN();

// Fixed specials mixed into every box-valued parity loop.
BoundingBox SpecialBox(int k) {
    switch (k) {
        case 0:  return BoundingBox{ Vector3{ kInf, kInf, kInf }, Vector3{ -kInf, -kInf, -kInf } };
        case 1:  return BoundingBox{ Vector3{ kNaN, 0.0f, 0.0f }, Vector3{ 1.0f, 1.0f, 1.0f } };
        case 2:  return BoundingBox{ Vector3{ -kInf, -kInf, -kInf }, Vector3{ kInf, kInf, kInf } };
        default: return BoundingBox{ Vector3{ 0.0f, 0.0f, 0.0f }, Vector3{ 1.0f, 1.0f, 0.0f } };
    }
}

BoundingBox NextBox(int i) {
    return (i % 97 == 0) ? SpecialBox((i / 97) % 4) : RandBox();
}

Matrix RandMatrix() {
    Matrix m{};
    float* const fields[16] = { &m.m0, &m.m1, &m.m2, &m.m3, &m.m4, &m.m5, &m.m6, &m.m7,
                                &m.m8, &m.m9, &m.m10, &m.m11, &m.m12, &m.m13, &m.m14, &m.m15 };
    for (float* f : fields) *f = RandCoord();
    return m;
}

template <class T>
bool BitEq(const T& a, const T& b) noexcept {
    return std::memcmp(&a, &b, sizeof(T)) == 0;
}

// --- Box helpers -------------------------------------------------------------

void TestSurfaceAreaParity() {
    // Bit-exact against MeshSplitter::SurfaceArea (linked).
    for (int i = 0; i < kIters; ++i) {
        const BoundingBox b = NextBox(i);
        const float want = nosp::spatial::MeshSplitter::SurfaceArea(b);
        CHECK(BitEq(nosp::math::SurfaceArea(b), want));
    }
    // Bit-exact against BinnedSAHSplitter's double rule (file-local copy).
    for (int i = 0; i < kIters; ++i) {
        const BoundingBox b = NextBox(i);
        CHECK(BitEq(nosp::math::SurfaceAreaDouble(b), ref::BinnedSahSurfaceArea(b)));
    }
    // Bit-exact against ViewpointMetricProfiler's clamped rule (file-local copy).
    for (int i = 0; i < kIters; ++i) {
        const BoundingBox b = NextBox(i);
        CHECK(BitEq(nosp::math::ClampedSurfaceArea(b), ref::BoxSurfaceArea(b)));
    }
}

void TestSurfaceAreaKnownAnswers() {
    const BoundingBox unit{ Vector3{ 0, 0, 0 }, Vector3{ 1, 1, 1 } };
    CHECK(nosp::math::SurfaceArea(unit) == 6.0f);
    CHECK(nosp::math::SurfaceAreaDouble(unit) == 6.0);

    const BoundingBox rect{ Vector3{ 0, 0, 0 }, Vector3{ 1, 2, 3 } };
    CHECK(nosp::math::SurfaceAreaDouble(rect) == 22.0); // 2 * (2 + 6 + 3)

    // Empty / inverted / flat boxes: the SAH rule gives 0 for all of them.
    CHECK(BitEq(nosp::math::SurfaceArea(nosp::math::EmptyBox()), 0.0f));
    const BoundingBox inverted{ Vector3{ 1, 1, 1 }, Vector3{ 0, 0, 0 } };
    CHECK(nosp::math::SurfaceArea(inverted) == 0.0f);
    const BoundingBox flat{ Vector3{ 0, 0, 0 }, Vector3{ 1, 1, 0 } };
    CHECK(nosp::math::SurfaceArea(flat) == 0.0f);
    CHECK(nosp::math::SurfaceAreaDouble(flat) == 0.0);

    // DOCUMENTED DIVERGENCE (plan Q1/Q2): the metric profiler's rule keeps the
    // area of a flat box, the SAH rule does not. Both must stay as they are.
    CHECK(nosp::math::ClampedSurfaceArea(flat) == 2.0);
    CHECK(nosp::math::ClampedSurfaceArea(inverted) == 0.0);
}

void TestOverlapVolumeParity() {
    for (int i = 0; i < kIters; ++i) {
        const BoundingBox a = NextBox(i);
        const BoundingBox b = NextBox(i + 1);
        CHECK(BitEq(nosp::math::OverlapVolume(a, b),
                    nosp::spatial::MeshSplitter::OverlapVolume(a, b)));
    }
}

void TestOverlapVolumeKnownAnswers() {
    const BoundingBox a{ Vector3{ 0, 0, 0 }, Vector3{ 2, 2, 2 } };
    const BoundingBox b{ Vector3{ 1, 1, 1 }, Vector3{ 3, 3, 3 } };
    CHECK(nosp::math::OverlapVolume(a, b) == 1.0f);
    CHECK(nosp::math::OverlapVolume(b, a) == 1.0f);
    const BoundingBox farBox{ Vector3{ 5, 5, 5 }, Vector3{ 6, 6, 6 } };
    CHECK(nosp::math::OverlapVolume(a, farBox) == 0.0f);
    // Touching faces (zero-extent intersection) contribute nothing.
    const BoundingBox touching{ Vector3{ 2, 0, 0 }, Vector3{ 3, 2, 2 } };
    CHECK(nosp::math::OverlapVolume(a, touching) == 0.0f);
}

void TestUnionBoxParity() {
    for (int i = 0; i < kIters; ++i) {
        const BoundingBox a = NextBox(i);
        const BoundingBox b = NextBox(i + 2);
        BoundingBox expanded = a;
        ref::ExpandBox(expanded, b);
        CHECK(BitEq(nosp::math::UnionBox(a, b), expanded));
    }
}

void TestUnionBoxKnownAnswers() {
    const BoundingBox a{ Vector3{ 0, 0, 0 }, Vector3{ 1, 1, 1 } };
    const BoundingBox b{ Vector3{ -1, 0.5f, 0 }, Vector3{ 0.5f, 2, 3 } };
    const BoundingBox u = nosp::math::UnionBox(a, b);
    CHECK(u.min.x == -1.0f && u.min.y == 0.0f && u.min.z == 0.0f);
    CHECK(u.max.x == 1.0f && u.max.y == 2.0f && u.max.z == 3.0f);

    // The empty box is the identity of UnionBox for finite boxes.
    CHECK(BitEq(nosp::math::UnionBox(nosp::math::EmptyBox(), a), a));
    CHECK(BitEq(nosp::math::UnionBox(a, nosp::math::EmptyBox()), a));
    CHECK(BitEq(nosp::math::EmptyBox(), ref::MakeEmptyBox()));
}

void TestCentroidParity() {
    for (int i = 0; i < kIters; ++i) {
        const BoundingBox b = NextBox(i);
        const Vector3 c = nosp::math::Centroid(b);
        CHECK(BitEq(c, ref::PcaCentroid(b)));
        CHECK(BitEq(c, ref::BoxCentroid(b)));
    }
    const BoundingBox b{ Vector3{ 0, 0, 0 }, Vector3{ 2, 4, -6 } };
    const Vector3 c = nosp::math::Centroid(b);
    CHECK(c.x == 1.0f && c.y == 2.0f && c.z == -3.0f);
}

void TestTransformAABBParity() {
    for (int i = 0; i < kIters; ++i) {
        const Matrix m = RandMatrix();
        const BoundingBox local = NextBox(i);
        const BoundingBox got = nosp::math::TransformAABB(local, m);
        CHECK(BitEq(got, ref::ScenarioTransformAABB(local, m)));
        CHECK(BitEq(got, ref::SceneGenTransformAABB(local, m)));
    }
}

void TestTransformAABBKnownAnswers() {
    const BoundingBox local{ Vector3{ -1, -1, -1 }, Vector3{ 1, 1, 1 } };

    // Pure translation (raylib keeps translation in m12, m13, m14).
    Matrix t{};
    t.m0 = t.m5 = t.m10 = t.m15 = 1.0f;
    t.m12 = 5.0f; t.m13 = -1.0f; t.m14 = 2.0f;
    const BoundingBox moved = nosp::math::TransformAABB(local, t);
    CHECK(moved.min.x == 4.0f && moved.min.y == -2.0f && moved.min.z == 1.0f);
    CHECK(moved.max.x == 6.0f && moved.max.y == 0.0f && moved.max.z == 3.0f);

    // 90 degrees about Z in column-major storage: x' = -y, y' = x.
    Matrix rot{};
    rot.m4 = -1.0f; // row 0 = (0, -1, 0)
    rot.m1 = 1.0f;  // row 1 = (1, 0, 0)
    rot.m10 = 1.0f; // row 2 = (0, 0, 1)
    rot.m15 = 1.0f;
    const BoundingBox box{ Vector3{ 0, 0, 0 }, Vector3{ 2, 1, 0 } };
    const BoundingBox r = nosp::math::TransformAABB(box, rot);
    CHECK(r.min.x == -1.0f && r.min.y == 0.0f && r.min.z == 0.0f);
    CHECK(r.max.x == 0.0f && r.max.y == 2.0f && r.max.z == 0.0f);
}

// --- Ray / box ---------------------------------------------------------------

// Reciprocal direction exactly as TraverseRay computes it (TraversalKernel.hpp).
// Division by +/-0 is intended here (it yields the +/-inf the slab test orders on).
#if defined(_MSC_VER)
#pragma warning(push)
#pragma warning(disable : 4723) // potential divide by 0
#endif
Vector3 Reciprocal(Vector3 d) {
    return Vector3{ 1.0f / d.x, 1.0f / d.y, 1.0f / d.z };
}
#if defined(_MSC_VER)
#pragma warning(pop)
#endif

Ray MakeRay(Vector3 origin, Vector3 dir) {
    Ray r{};
    r.position = origin;
    r.direction = dir;
    return r;
}

void TestRaySlabParity() {
    // Bit-exact against ref::SlabTestInv (verbatim HEAD body of detail::SlabTestInv).
    // detail::SlabTestInv is now a forwarder and must stay bit-identical too.
    // Directions carry exact zeros and -0.0f components on purpose.
    const float tMaxChoices[3] = { 1e30f, 0.0f, 50.0f };
    int hits = 0;
    int misses = 0;
    for (int i = 0; i < kIters; ++i) {
        const Ray ray = MakeRay(RandVec(), RandVec());
        const Vector3 inv = Reciprocal(ray.direction);
        const BoundingBox box = NextBox(i);
        const float tMax = tMaxChoices[g_rng() % 3u];
        const float want = ref::SlabTestInv(box, ray, inv, tMax);
        const float got = nosp::math::RaySlab(ray.position, inv, box, tMax);
        CHECK(BitEq(got, want));
        CHECK(BitEq(nosp::spatial::detail::SlabTestInv(box, ray, inv, tMax), want));
        if (want >= 0.0f) ++hits; else ++misses;
    }
    // Sanity: the random stream exercises both outcomes. std::uniform_real_distribution
    // is implementation-defined, so the hit RATE differs between MSVC and libstdc++;
    // only require that both outcomes occur.
    CHECK(hits > 0);
    CHECK(misses > 0);
}

void TestRaySlabSignedZero() {
    // Box x in [-2,-1], y in [-1,1], z in [-1,1]. Origin (0, 0.5, 0.5) looks down -X.
    // The y direction is -0.0f (reciprocal -inf) or +0.0f (reciprocal +inf):
    // both must hit at t = 1 (entry on the x = -1 face). Ordering by the
    // direction's sign instead of invDir's would miss the -0.0f case.
    const BoundingBox box{ Vector3{ -2, -1, -1 }, Vector3{ -1, 1, 1 } };
    const Vector3 origin{ 0.0f, 0.5f, 0.5f };

    const Ray negZero = MakeRay(origin, Vector3{ -1.0f, -0.0f, 0.0f });
    const Vector3 invNegZero = Reciprocal(negZero.direction);
    CHECK(invNegZero.y == -kInf);
    const float tNeg = nosp::math::RaySlab(origin, invNegZero, box, 1e30f);
    CHECK(tNeg == 1.0f);
    CHECK(BitEq(tNeg, ref::SlabTestInv(box, negZero, invNegZero, 1e30f)));
    CHECK(BitEq(tNeg, nosp::spatial::detail::SlabTestInv(box, negZero, invNegZero, 1e30f)));

    const Ray posZero = MakeRay(origin, Vector3{ -1.0f, 0.0f, 0.0f });
    const Vector3 invPosZero = Reciprocal(posZero.direction);
    CHECK(invPosZero.y == kInf);
    CHECK(nosp::math::RaySlab(origin, invPosZero, box, 1e30f) == 1.0f);
}

void TestRaySlabKnownAnswers() {
    const BoundingBox box{ Vector3{ 1, -1, -1 }, Vector3{ 2, 1, 1 } };
    const Vector3 dirX{ 1, 0, 0 };
    const Vector3 inv = Reciprocal(dirX);

    CHECK(nosp::math::RaySlab(Vector3{ 0, 0, 0 }, inv, box, 1e30f) == 1.0f);   // hit
    CHECK(nosp::math::RaySlab(Vector3{ 1.5f, 0, 0 }, inv, box, 1e30f) == 0.0f); // origin inside
    CHECK(nosp::math::RaySlab(Vector3{ 0, 0, 0 }, inv, box, 0.5f) == -1.0f);   // beyond tMax
    CHECK(nosp::math::RaySlab(Vector3{ 3, 0, 0 }, inv, box, 1e30f) == -1.0f);  // box behind origin
    CHECK(nosp::math::RaySlab(Vector3{ 0, 5, 0 }, inv, box, 1e30f) == -1.0f);  // parallel, outside slab
}

// --- Ray / triangle ----------------------------------------------------------

void TestRayTriangleParity() {
    // Bit-exact against ref::TriIntersect (verbatim HEAD body of detail::TriIntersect).
    // detail::TriIntersect is now a forwarder and must stay bit-identical too.
    int hits = 0;
    int misses = 0;
    for (int i = 0; i < kIters; ++i) {
        const nosp::spatial::Triangle tri{ RandVec(), RandVec(), RandVec() };
        const Ray ray = MakeRay(RandVec(), RandVec());
        const float want = ref::TriIntersect(tri, ray);
        const float got = nosp::math::RayTriangle(ray.position, ray.direction,
                                                  tri.v0, tri.v1, tri.v2);
        CHECK(BitEq(got, want));
        CHECK(BitEq(nosp::spatial::detail::TriIntersect(tri, ray), want));
        if (want >= 0.0f) ++hits; else ++misses;
    }
    CHECK(hits > kIters / 50);
    CHECK(misses > kIters / 50);
}

void TestRayTriangleKnownAnswers() {
    // Unit right triangle in the z = 0 plane.
    const Vector3 v0{ 0, 0, 0 }, v1{ 1, 0, 0 }, v2{ 0, 1, 0 };

    // Hit from above, t = 1.
    CHECK(std::fabs(nosp::math::RayTriangle(Vector3{ 0.25f, 0.25f, 1 }, Vector3{ 0, 0, -1 },
                                            v0, v1, v2) - 1.0f) < 1e-6f);
    // Back-face hit from below (double-sided), t = 1.
    CHECK(std::fabs(nosp::math::RayTriangle(Vector3{ 0.25f, 0.25f, -1 }, Vector3{ 0, 0, 1 },
                                            v0, v1, v2) - 1.0f) < 1e-6f);
    // Miss: outside the barycentric range.
    CHECK(nosp::math::RayTriangle(Vector3{ 2, 2, 1 }, Vector3{ 0, 0, -1 }, v0, v1, v2) == -1.0f);
    // Parallel to the plane: |det| is zero, rejected.
    CHECK(nosp::math::RayTriangle(Vector3{ 0.25f, 0.25f, 1 }, Vector3{ 1, 0, 0 }, v0, v1, v2) == -1.0f);
    // Origin exactly on the triangle: t == 0 counts (no epsilon on t >= 0).
    CHECK(nosp::math::RayTriangle(Vector3{ 0.25f, 0.25f, 0 }, Vector3{ 0, 0, -1 }, v0, v1, v2) == 0.0f);
    // Collinear (zero-area) triangle is degenerate: miss.
    CHECK(nosp::math::RayTriangle(Vector3{ 0.5f, 0, 1 }, Vector3{ 0, 0, -1 },
                                  Vector3{ 0, 0, 0 }, Vector3{ 1, 0, 0 }, Vector3{ 2, 0, 0 }) == -1.0f);

    // Near-epsilon: det = s^2 for legs s, rejected when below 1e-8.
    const float sBig = 1e-3f;   // det = 1e-6 > 1e-8: hit at t = 1
    CHECK(std::fabs(nosp::math::RayTriangle(Vector3{ 0.25f * sBig, 0.25f * sBig, 1 },
                                            Vector3{ 0, 0, -1 },
                                            v0, Vector3{ sBig, 0, 0 }, Vector3{ 0, sBig, 0 }) - 1.0f) < 1e-4f);
    const float sSmall = 5e-5f; // det = 2.5e-9 < 1e-8: rejected
    CHECK(nosp::math::RayTriangle(Vector3{ 0.25f * sSmall, 0.25f * sSmall, 1 },
                                  Vector3{ 0, 0, -1 },
                                  v0, Vector3{ sSmall, 0, 0 }, Vector3{ 0, sSmall, 0 }) == -1.0f);
    CHECK(nosp::math::kTriangleDetEpsilon == 1e-8f);
}

// --- Plane -------------------------------------------------------------------

void TestPlaneParity() {
    // Bit-exact against FrustumPlane::SignedDistance (header-inline).
    for (int i = 0; i < kIters; ++i) {
        const Vector3 n = RandVec();
        const float d = RandCoord();
        const Vector3 p = RandVec();
        const nosp::spatial::FrustumPlane fp{ n, d };
        const nosp::math::Plane mp{ n, d };
        CHECK(BitEq(mp.SignedDistance(p), fp.SignedDistance(p)));
    }
}

void TestPlaneKnownAnswers() {
    const nosp::math::Plane plane{ Vector3{ 0, 1, 0 }, -2.0f };
    CHECK(plane.SignedDistance(Vector3{ 0, 5, 0 }) == 3.0f);
    CHECK(plane.SignedDistance(Vector3{ 0, 0, 0 }) == -2.0f);
    CHECK(plane.SignedDistance(Vector3{ 7, 2, -9 }) == 0.0f);
}

} // namespace

int main() {
    TestSurfaceAreaParity();
    TestSurfaceAreaKnownAnswers();
    TestOverlapVolumeParity();
    TestOverlapVolumeKnownAnswers();
    TestUnionBoxParity();
    TestUnionBoxKnownAnswers();
    TestCentroidParity();
    TestTransformAABBParity();
    TestTransformAABBKnownAnswers();
    TestRaySlabParity();
    TestRaySlabSignedZero();
    TestRaySlabKnownAnswers();
    TestRayTriangleParity();
    TestRayTriangleKnownAnswers();
    TestPlaneParity();
    TestPlaneKnownAnswers();

    if (g_failures == 0) {
        std::printf("PASS: %d checks\n", g_checks);
        return 0;
    }
    std::fprintf(stderr, "FAILED: %d of %d checks\n", g_failures, g_checks);
    return 1;
}
