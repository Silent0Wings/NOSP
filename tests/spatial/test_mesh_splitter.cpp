// Tests for nosp::spatial::MeshSplitter — the `slicer-tests` sub-task of
// `mesh-slicing-engine` (todo.md ~line 307) and the acceptance criteria of
// .ignore/implementation/plan_mesh_slicing_engine.md: conservation
// (|L| + |R| = |P|), child boxes contained in the parent box, determinism,
// degenerate-split-guard reporting, and exact polygon clipping.
//
// ---------------------------------------------------------------------------
// NOTE ON TEST DATA — synthetic mesh substituting for the tracker's bunny:
// the tracker's done-when reads "for all 150 candidate splits on the bunny,
// the conservation and containment invariants hold", but mesh-asset-pipeline
// is unbuilt — there is NO bunny/mesh file anywhere in the repo to load.
// This suite therefore generates a deterministic SYNTHETIC mesh in-code: a
// std::mt19937 with a FIXED seed producing ~1500 triangles whose centroids
// are spread uniformly through the box (-2,-1,-2)..(2,1,2) with small random
// vertex offsets around each centroid. The suite sweeps ALL 153 candidates
// (3 axes x 51 offsets t = 0.00..1.00 step 0.02), matching the tracker's
// "150 candidate splits" spirit with the same conservation / containment /
// determinism invariants.
// ---------------------------------------------------------------------------
//
// Candidate planes are formulated on the centroid box (-2,-1,-2)..(2,1,2).
// The containment "parent box" is the tight AABB of every mesh vertex:
// child boxes are built from classified vertex sets, and the small vertex
// offsets let them poke slightly outside the centroid box, so the vertex
// AABB is the only correct parent for the subset invariant.
//
// Style follows tests/spatial/test_traversal_kernel.cpp (self-contained
// CHECK harness, own main()). No raylib FUNCTION calls — only the Vector3 /
// BoundingBox PODs that nosp/Core.hpp pulls in via raylib.h.

#include "nosp/spatial/MeshSplitter.hpp"

#include <cmath>
#include <cstdint>
#include <cstdio>
#include <cstring>
#include <random>
#include <vector>

using nosp::spatial::MeshSplitter;
using nosp::spatial::SplitPlane;
using nosp::spatial::SplitReject;
using nosp::spatial::SplitStats;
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

// --- test constants --------------------------------------------------------
constexpr int kTriCount       = 1500;   // synthetic "bunny" triangle count
constexpr unsigned kMeshSeed  = 1337u;  // fixed seed => byte-identical regeneration
constexpr int kOffsetCount    = 51;     // t = 0.00 .. 1.00 step 0.02
constexpr int kCandidateCount = 3 * kOffsetCount; // 153 candidates (3 axes x 51)

// --- small local math (tests must not call raylib/raymath functions) -------
float Dot3(const Vector3& a, const Vector3& b) {
    return a.x * b.x + a.y * b.y + a.z * b.z;
}

float TriArea(const Triangle& t) {
    const float ux = t.v1.x - t.v0.x;
    const float uy = t.v1.y - t.v0.y;
    const float uz = t.v1.z - t.v0.z;
    const float vx = t.v2.x - t.v0.x;
    const float vy = t.v2.y - t.v0.y;
    const float vz = t.v2.z - t.v0.z;
    const float cx = uy * vz - uz * vy;
    const float cy = uz * vx - ux * vz;
    const float cz = ux * vy - uy * vx;
    return 0.5f * std::sqrt(cx * cx + cy * cy + cz * cz);
}

/// The box the synthetic centroids fill: candidate planes are computed on it.
BoundingBox GeneratorBox() {
    BoundingBox b;
    b.min = { -2.0f, -1.0f, -2.0f };
    b.max = {  2.0f,  1.0f,  2.0f };
    return b;
}

/// Tight AABB over every vertex — the BVH parent box for containment checks.
BoundingBox MeshBounds(const std::vector<Triangle>& tris) {
    BoundingBox b;
    b.min = {  1e30f,  1e30f,  1e30f };
    b.max = { -1e30f, -1e30f, -1e30f };
    for (const Triangle& t : tris) {
        const Vector3 vs[3] = { t.v0, t.v1, t.v2 };
        for (const Vector3& v : vs) {
            if (v.x < b.min.x) b.min.x = v.x;
            if (v.y < b.min.y) b.min.y = v.y;
            if (v.z < b.min.z) b.min.z = v.z;
            if (v.x > b.max.x) b.max.x = v.x;
            if (v.y > b.max.y) b.max.y = v.y;
            if (v.z > b.max.z) b.max.z = v.z;
        }
    }
    return b;
}

/// t for offset index k in [0, 50]: k * 0.02, with the last sample pinned to
/// exactly 1.0f (0.02f is not exactly representable — pin the edge case).
float CandidateT(int k) {
    return (k == kOffsetCount - 1) ? 1.0f : static_cast<float>(k) * 0.02f;
}

void ResetIdentity(std::vector<std::uint32_t>& idx) {
    for (std::size_t i = 0; i < idx.size(); ++i) {
        idx[i] = static_cast<std::uint32_t>(i);
    }
}

/// True when idx is a permutation of [0, n): every index present exactly once.
bool IsPermutation(const std::vector<std::uint32_t>& idx, std::size_t n) {
    if (idx.size() != n) return false;
    std::vector<int> seen(n, 0);
    for (std::uint32_t v : idx) {
        if (v >= n) return false;
        ++seen[static_cast<std::size_t>(v)];
    }
    for (std::size_t i = 0; i < n; ++i) {
        if (seen[i] != 1) return false;
    }
    return true;
}

bool BoxWithin(const BoundingBox& child, const BoundingBox& parent, float tol) {
    return child.min.x >= parent.min.x - tol &&
           child.min.y >= parent.min.y - tol &&
           child.min.z >= parent.min.z - tol &&
           child.max.x <= parent.max.x + tol &&
           child.max.y <= parent.max.y + tol &&
           child.max.z <= parent.max.z + tol;
}

bool IsZeroedBox(const BoundingBox& b) {
    return b.min.x == 0.0f && b.min.y == 0.0f && b.min.z == 0.0f &&
           b.max.x == 0.0f && b.max.y == 0.0f && b.max.z == 0.0f;
}

float BoxVolume(const BoundingBox& b) {
    const float dx = b.max.x - b.min.x;
    const float dy = b.max.y - b.min.y;
    const float dz = b.max.z - b.min.z;
    if (dx < 0.0f || dy < 0.0f || dz < 0.0f) return 0.0f;
    return dx * dy * dz;
}

/// Field-by-field (exact) SplitStats equality for the determinism test.
bool StatsEqual(const SplitStats& a, const SplitStats& b) {
    return a.leftBox.min.x == b.leftBox.min.x &&
           a.leftBox.min.y == b.leftBox.min.y &&
           a.leftBox.min.z == b.leftBox.min.z &&
           a.leftBox.max.x == b.leftBox.max.x &&
           a.leftBox.max.y == b.leftBox.max.y &&
           a.leftBox.max.z == b.leftBox.max.z &&
           a.rightBox.min.x == b.rightBox.min.x &&
           a.rightBox.min.y == b.rightBox.min.y &&
           a.rightBox.min.z == b.rightBox.min.z &&
           a.rightBox.max.x == b.rightBox.max.x &&
           a.rightBox.max.y == b.rightBox.max.y &&
           a.rightBox.max.z == b.rightBox.max.z &&
           a.leftArea == b.leftArea &&
           a.rightArea == b.rightArea &&
           a.overlapVolume == b.overlapVolume &&
           a.leftCount == b.leftCount &&
           a.rightCount == b.rightCount;
}

/// A clipped piece must lie entirely on one side of the plane: all three
/// vertex signed distances >= -eps, or all <= +eps (either side is fine, but
/// it must be consistent WITHIN the piece).
bool PieceSingleSided(const Triangle& t, const SplitPlane& plane) {
    const float h0 = plane.SignedDistance(t.v0);
    const float h1 = plane.SignedDistance(t.v1);
    const float h2 = plane.SignedDistance(t.v2);
    const bool allNonNeg = h0 >= -1e-4f && h1 >= -1e-4f && h2 >= -1e-4f;
    const bool allNonPos = h0 <=  1e-4f && h1 <=  1e-4f && h2 <=  1e-4f;
    return allNonNeg || allNonPos;
}

/// Deterministic synthetic mesh — the bunny stand-in described at the top of
/// this file. Same seed => byte-identical regeneration, so two builds of this
/// function are independent-but-equal inputs for the determinism test.
std::vector<Triangle> MakeSyntheticMesh(unsigned seed) {
    std::mt19937 rng(seed);
    std::uniform_real_distribution<float> px(-2.0f, 2.0f);
    std::uniform_real_distribution<float> py(-1.0f, 1.0f);
    std::uniform_real_distribution<float> pz(-2.0f, 2.0f);
    std::uniform_real_distribution<float> off(-0.12f, 0.12f);

    std::vector<Triangle> tris;
    tris.reserve(static_cast<std::size_t>(kTriCount));
    for (int i = 0; i < kTriCount; ++i) {
        const Vector3 c{ px(rng), py(rng), pz(rng) }; // centroid in the box
        Triangle t;
        t.v0 = { c.x + off(rng), c.y + off(rng), c.z + off(rng) };
        t.v1 = { c.x + off(rng), c.y + off(rng), c.z + off(rng) };
        t.v2 = { c.x + off(rng), c.y + off(rng), c.z + off(rng) };
        tris.push_back(t);
    }
    return tris;
}

// ---------------------------------------------------------------------------
// 1. Plane equation: d = b_min + t*(b_max - b_min) per axis, sign flips,
//    and the Oriented overload's dot-based distance.
// ---------------------------------------------------------------------------
void TestPlaneEquation() {
    const BoundingBox box = GeneratorBox();
    const float ts[5] = { 0.0f, 0.25f, 0.5f, 0.75f, 1.0f };

    for (int axis = 0; axis < 3; ++axis) {
        const float bmin = (axis == 0) ? box.min.x : (axis == 1) ? box.min.y : box.min.z;
        const float bmax = (axis == 0) ? box.max.x : (axis == 1) ? box.max.y : box.max.z;

        for (const float t : ts) {
            const SplitPlane p = SplitPlane::AxisAligned(axis, box, t);

            // d = b_min,axis + t * (b_max,axis - b_min,axis)
            const float expected = bmin + t * (bmax - bmin);
            CHECK(std::fabs(p.d - expected) <= 1e-6f);

            // Normal is the canonical basis vector for the axis.
            CHECK(std::fabs(p.normal.x - ((axis == 0) ? 1.0f : 0.0f)) <= 1e-6f);
            CHECK(std::fabs(p.normal.y - ((axis == 1) ? 1.0f : 0.0f)) <= 1e-6f);
            CHECK(std::fabs(p.normal.z - ((axis == 2) ? 1.0f : 0.0f)) <= 1e-6f);

            // On-plane point -> zero distance; either side -> sign flip.
            Vector3 onPlane{ 0.0f, 0.0f, 0.0f };
            if (axis == 0)      onPlane.x = p.d;
            else if (axis == 1) onPlane.y = p.d;
            else                onPlane.z = p.d;
            CHECK(std::fabs(p.SignedDistance(onPlane)) <= 1e-6f);

            Vector3 above = onPlane;
            Vector3 below = onPlane;
            if (axis == 0) {
                above.x += 0.25f; below.x -= 0.25f;
            } else if (axis == 1) {
                above.y += 0.25f; below.y -= 0.25f;
            } else {
                above.z += 0.25f; below.z -= 0.25f;
            }
            CHECK(p.SignedDistance(above) > 0.0f);
            CHECK(p.SignedDistance(below) < 0.0f);
        }
    }

    // Oriented overload: stores n and d, distance = n.x - d (dot based).
    const float len = std::sqrt(29.0f); // |(2,3,4)|
    const Vector3 n{ 2.0f / len, 3.0f / len, 4.0f / len };
    const float d = 0.75f;
    const SplitPlane o = SplitPlane::Oriented(n, d);
    CHECK(std::fabs(o.normal.x - n.x) <= 1e-6f);
    CHECK(std::fabs(o.normal.y - n.y) <= 1e-6f);
    CHECK(std::fabs(o.normal.z - n.z) <= 1e-6f);
    CHECK(std::fabs(o.d - d) <= 1e-6f);

    const Vector3 probes[4] = {
        { 1.0f, 0.0f, 0.0f },
        { 0.0f, -2.0f, 0.0f },
        { 1.5f, 1.5f, 1.5f },
        { -0.4f, 0.9f, 2.0f },
    };
    for (const Vector3& pt : probes) {
        CHECK(std::fabs(o.SignedDistance(pt) - (Dot3(n, pt) - d)) <= 1e-6f);
    }
    // Sign flip across the oriented plane too.
    CHECK(o.SignedDistance({ 3.0f, 3.0f, 3.0f }) > 0.0f);
    CHECK(o.SignedDistance({ -3.0f, -3.0f, -3.0f }) < 0.0f);

    std::printf("plane-equation: 3 axes x 5 offsets + oriented overload OK\n");
}

// ---------------------------------------------------------------------------
// 2. Conservation for ALL 153 candidates: |L| + |R| = |P| and the partitioned
//    array is a permutation of [0..N-1] (every index exactly once). Interior
//    offsets must leave both sides non-empty.
// ---------------------------------------------------------------------------
void TestClassificationConservation() {
    const std::vector<Triangle> tris = MakeSyntheticMesh(kMeshSeed);
    const std::size_t n = tris.size();
    CHECK(n == static_cast<std::size_t>(kTriCount)); // ~1500-triangle bunny stand-in

    const BoundingBox box = GeneratorBox();
    std::vector<std::uint32_t> idx(n);

    int interiorChecked = 0;
    int candidates = 0;
    for (int axis = 0; axis < 3; ++axis) {
        for (int k = 0; k < kOffsetCount; ++k) {
            const float t = CandidateT(k);
            const SplitPlane plane = SplitPlane::AxisAligned(axis, box, t);

            ResetIdentity(idx);
            std::uint32_t leftCount = 0;
            MeshSplitter::ClassifyTriangles(plane, tris, idx, leftCount);

            // Conservation: the partition tail is the right side.
            const std::uint32_t rightCount =
                static_cast<std::uint32_t>(n) - leftCount;
            CHECK(leftCount + rightCount == static_cast<std::uint32_t>(n));
            CHECK(leftCount <= static_cast<std::uint32_t>(n));
            // No index lost or duplicated: idx is a permutation of [0..N-1].
            CHECK(IsPermutation(idx, n));

            // Interior candidate: BOTH sides must be non-empty.
            if (t >= 0.05f && t <= 0.95f) {
                ++interiorChecked;
                CHECK(leftCount > 0);
                CHECK(rightCount > 0);
            }
            ++candidates;
        }
    }
    CHECK(candidates == kCandidateCount); // 3 axes x 51 offsets = 153
    CHECK(interiorChecked == 135);        // 3 axes x 45 interior offsets

    std::printf("conservation: %d candidates, %d interior with both sides non-empty\n",
                candidates, interiorChecked);
}

// ---------------------------------------------------------------------------
// 3. Child boxes contained in the parent box for ALL 153 candidates; areas
//    non-negative; overlap bounded by the smaller child volume; empty sides
//    (only at the t=0/t=1 edges) get a zeroed box and zero area.
// ---------------------------------------------------------------------------
void TestChildBoxContainment() {
    // Convenience helpers (header contract): unit-cube surface area = 6,
    // overlap of two unit cubes shifted 0.5 along X = 0.5, disjoint = 0.
    BoundingBox unit;
    unit.min = { 0.0f, 0.0f, 0.0f };
    unit.max = { 1.0f, 1.0f, 1.0f };
    BoundingBox shifted;
    shifted.min = { 0.5f, 0.0f, 0.0f };
    shifted.max = { 1.5f, 1.0f, 1.0f };
    BoundingBox disjoint;
    disjoint.min = { 2.0f, 2.0f, 2.0f };
    disjoint.max = { 3.0f, 3.0f, 3.0f };
    CHECK(std::fabs(MeshSplitter::SurfaceArea(unit) - 6.0f) <= 1e-6f);
    CHECK(std::fabs(MeshSplitter::OverlapVolume(unit, shifted) - 0.5f) <= 1e-6f);
    CHECK(MeshSplitter::OverlapVolume(unit, disjoint) == 0.0f);

    const std::vector<Triangle> tris = MakeSyntheticMesh(kMeshSeed);
    const std::size_t n = tris.size();
    const BoundingBox parent = MeshBounds(tris); // tight AABB of all vertices
    const BoundingBox box = GeneratorBox();      // plane candidates computed here
    std::vector<std::uint32_t> idx(n);

    int emptyAtInterior = 0;
    int candidates = 0;
    for (int axis = 0; axis < 3; ++axis) {
        for (int k = 0; k < kOffsetCount; ++k) {
            const SplitPlane plane = SplitPlane::AxisAligned(axis, box, CandidateT(k));
            ResetIdentity(idx);
            std::uint32_t leftCount = 0;
            MeshSplitter::ClassifyTriangles(plane, tris, idx, leftCount);

            const SplitStats st = MeshSplitter::ComputeStats(tris, idx, leftCount);
            CHECK(st.leftCount == leftCount);
            CHECK(st.rightCount == static_cast<std::uint32_t>(n) - leftCount);

            // Child boxes each contained in the parent box (per axis).
            CHECK(BoxWithin(st.leftBox, parent, 1e-5f));
            CHECK(BoxWithin(st.rightBox, parent, 1e-5f));

            // Child surface areas non-negative.
            CHECK(st.leftArea >= 0.0f);
            CHECK(st.rightArea >= 0.0f);

            // Overlap: non-negative and no larger than the smaller child box.
            const float leftVol = BoxVolume(st.leftBox);
            const float rightVol = BoxVolume(st.rightBox);
            const float minVol = (leftVol < rightVol) ? leftVol : rightVol;
            CHECK(st.overlapVolume >= 0.0f);
            CHECK(st.overlapVolume <= minVol + 1e-5f);

            // Empty sides -> zeroed box and zero area. An empty side may only
            // happen at the t=0 / t=1 edge samples.
            if (st.leftCount == 0) {
                CHECK(IsZeroedBox(st.leftBox));
                CHECK(st.leftArea == 0.0f);
                if (k != 0 && k != kOffsetCount - 1) ++emptyAtInterior;
            }
            if (st.rightCount == 0) {
                CHECK(IsZeroedBox(st.rightBox));
                CHECK(st.rightArea == 0.0f);
                if (k != 0 && k != kOffsetCount - 1) ++emptyAtInterior;
            }
            ++candidates;
        }
    }
    CHECK(candidates == kCandidateCount);
    CHECK(emptyAtInterior == 0); // empties only at the t=0/t=1 edges

    std::printf("containment: %d candidates within parent box (empty-at-interior=%d)\n",
                candidates, emptyAtInterior);
}

// ---------------------------------------------------------------------------
// 4. Determinism: two independently regenerated identical meshes (same fixed
//    seed), classified from fresh identity arrays -> identical partitions
//    (memcmp) and field-by-field identical SplitStats.
// ---------------------------------------------------------------------------
void TestDeterminism() {
    const std::vector<Triangle> meshA = MakeSyntheticMesh(kMeshSeed);
    const std::vector<Triangle> meshB = MakeSyntheticMesh(kMeshSeed); // regeneration

    CHECK(meshA.size() == meshB.size());
    CHECK(std::memcmp(meshA.data(), meshB.data(),
                      meshA.size() * sizeof(Triangle)) == 0); // same seed -> same mesh

    const BoundingBox box = GeneratorBox();
    std::vector<std::uint32_t> idxA(meshA.size());
    std::vector<std::uint32_t> idxB(meshB.size());

    int identical = 0;
    int candidates = 0;
    for (int axis = 0; axis < 3; ++axis) {
        for (int k = 0; k < kOffsetCount; ++k) {
            const SplitPlane plane = SplitPlane::AxisAligned(axis, box, CandidateT(k));

            ResetIdentity(idxA);
            std::uint32_t leftA = 0;
            MeshSplitter::ClassifyTriangles(plane, meshA, idxA, leftA);

            ResetIdentity(idxB);
            std::uint32_t leftB = 0;
            MeshSplitter::ClassifyTriangles(plane, meshB, idxB, leftB);

            const bool samePartition =
                std::memcmp(idxA.data(), idxB.data(),
                            idxA.size() * sizeof(std::uint32_t)) == 0;
            CHECK(samePartition);
            CHECK(leftA == leftB);
            if (samePartition && leftA == leftB) ++identical;

            const SplitStats sa = MeshSplitter::ComputeStats(meshA, idxA, leftA);
            const SplitStats sb = MeshSplitter::ComputeStats(meshB, idxB, leftB);
            CHECK(StatsEqual(sa, sb)); // field by field
            ++candidates;
        }
    }
    CHECK(candidates == kCandidateCount);
    CHECK(identical == kCandidateCount);

    std::printf("determinism: %d/%d candidate partitions bit-identical\n",
                identical, candidates);
}

// ---------------------------------------------------------------------------
// 5. Degenerate-split-guard: edge splits rejected, balanced accepted, the
//    exact 5% boundary accepted, total-0 reported as EmptyParent.
// ---------------------------------------------------------------------------
void TestDegenerateGuard() {
    CHECK(MeshSplitter::kDefaultMinTriangleRatio == 0.05f); // 5% default

    // t = 0 and t = 1 classify everything onto one side -> must be rejected.
    const std::vector<Triangle> tris = MakeSyntheticMesh(kMeshSeed);
    const BoundingBox box = GeneratorBox();
    std::vector<std::uint32_t> idx(tris.size());
    const int edges[2] = { 0, kOffsetCount - 1 };
    for (const int k : edges) {
        const SplitPlane plane = SplitPlane::AxisAligned(0, box, CandidateT(k));
        ResetIdentity(idx);
        std::uint32_t left = 0;
        MeshSplitter::ClassifyTriangles(plane, tris, idx, left);
        const std::uint32_t right =
            static_cast<std::uint32_t>(tris.size()) - left;
        const SplitReject r = MeshSplitter::ValidateSplit(left, right);
        CHECK(r != SplitReject::None); // one side empty or far below 5%
    }

    // Explicit enum reporting for the degenerate cases (header contract).
    CHECK(MeshSplitter::ValidateSplit(0, 0) == SplitReject::EmptyParent);
    CHECK(MeshSplitter::ValidateSplit(0, 100) == SplitReject::LeftEmpty);
    CHECK(MeshSplitter::ValidateSplit(100, 0) == SplitReject::RightEmpty);

    // Balanced split accepted.
    CHECK(MeshSplitter::ValidateSplit(50, 50) == SplitReject::None);
    CHECK(MeshSplitter::ValidateSplit(750, 750) == SplitReject::None);

    // 96% / 4% with minRatio 0.05: the small side is below 5% -> rejected as
    // a too-small child (the exact Left/Right enum depends on orientation).
    const SplitReject r96 = MeshSplitter::ValidateSplit(96, 4, 0.05f);
    CHECK(r96 == SplitReject::LeftTooSmall || r96 == SplitReject::RightTooSmall);
    const SplitReject r4 = MeshSplitter::ValidateSplit(4, 96, 0.05f);
    CHECK(r4 == SplitReject::LeftTooSmall || r4 == SplitReject::RightTooSmall);

    // Exact 5% boundary PASSES: 5/100 = 0.05, and 0.05 < 0.05 is false.
    CHECK(MeshSplitter::ValidateSplit(5, 95) == SplitReject::None);
    CHECK(MeshSplitter::ValidateSplit(95, 5) == SplitReject::None);

    std::printf("degenerate-guard: edge/balanced/boundary/empty cases OK\n");
}

// ---------------------------------------------------------------------------
// 6. Sutherland-Hodgman clipping: ~300 random straddlers across x = 0 keep
//    area (relative 1e-5) and come out single-sided; non-straddlers return 1
//    with out[0] identical to input; a NaN triangle returns 0.
// ---------------------------------------------------------------------------
void TestClipping() {
    // Known plane: x = 0 (axis 0, midpoint of the unit box).
    BoundingBox pb;
    pb.min = { -1.0f, -1.0f, -1.0f };
    pb.max = {  1.0f,  1.0f,  1.0f };
    const SplitPlane plane = SplitPlane::AxisAligned(0, pb, 0.5f);
    CHECK(std::fabs(plane.d) <= 1e-6f); // sanity: the plane really is x = 0

    std::mt19937 rng(99u);
    std::uniform_real_distribution<float> u01(0.0f, 1.0f);
    std::uniform_real_distribution<float> pyz(-0.9f, 0.9f);

    Triangle out[3];
    int straddle2 = 0, straddle3 = 0, retryGaveUp = 0;

    // --- straddlers: two vertices one side, one the other ------------------
    for (int i = 0; i < 300; ++i) {
        const bool posMajor = (i % 2 == 0);
        Triangle t{};
        float area = 0.0f;
        bool built = false;
        for (int attempt = 0; attempt < 64; ++attempt) {
            const float xmaj = 0.05f + 0.95f * u01(rng); // majority |x| (> plane margin)
            const float xmin = 0.05f + 0.95f * u01(rng); // minority |x|
            const float sMaj = posMajor ?  xmaj : -xmaj;
            const float sMin = posMajor ? -xmin :  xmin;
            t.v0 = { sMaj, pyz(rng), pyz(rng) };
            t.v1 = { sMaj, pyz(rng), pyz(rng) };
            t.v2 = { sMin, pyz(rng), pyz(rng) };
            area = TriArea(t);
            if (area >= 1e-4f) { built = true; break; } // keep area check meaningful
        }
        if (!built) ++retryGaveUp;

        const int n = MeshSplitter::ClipTriangle(t, plane, out);
        CHECK(n == 2 || n == 3); // straddler split into pieces
        if (n >= 1 && n <= 3) {
            if (n == 2) ++straddle2; else ++straddle3;

            // Area conservation within 1e-5 relative.
            float sum = 0.0f;
            for (int j = 0; j < n; ++j) sum += TriArea(out[j]);
            CHECK(std::fabs(sum - area) <= 1e-5f * area);

            // Every piece single-sided (consistent sign band within the piece).
            bool piecesOk = true;
            for (int j = 0; j < n; ++j) {
                piecesOk = piecesOk && PieceSingleSided(out[j], plane);
            }
            CHECK(piecesOk);
        }
    }
    CHECK(retryGaveUp == 0); // the generator kept triangles well away from degenerate

    // --- non-straddlers: untouched, out[0] identical to the input ----------
    int untouched = 0;
    for (int i = 0; i < 80; ++i) {
        const bool positive = (i % 2 == 0);
        Triangle t{};
        float area = 0.0f;
        bool built = false;
        for (int attempt = 0; attempt < 64; ++attempt) {
            const float x0 = positive ? (0.15f + 0.85f * u01(rng))
                                      : -(0.15f + 0.85f * u01(rng));
            const float x1 = positive ? (0.15f + 0.85f * u01(rng))
                                      : -(0.15f + 0.85f * u01(rng));
            const float x2 = positive ? (0.15f + 0.85f * u01(rng))
                                      : -(0.15f + 0.85f * u01(rng));
            t.v0 = { x0, pyz(rng), pyz(rng) };
            t.v1 = { x1, pyz(rng), pyz(rng) };
            t.v2 = { x2, pyz(rng), pyz(rng) };
            area = TriArea(t);
            if (area >= 1e-4f) { built = true; break; }
        }
        (void)built;

        const int n = MeshSplitter::ClipTriangle(t, plane, out);
        CHECK(n == 1); // one side only -> returned as a single piece
        if (n == 1) {
            CHECK(std::memcmp(&out[0], &t, sizeof(Triangle)) == 0);
            ++untouched;
        }
    }

    // --- degenerate input: NaN triangle -> 0 pieces ------------------------
    Triangle nanTri{ { NAN, NAN, NAN }, { NAN, NAN, NAN }, { NAN, NAN, NAN } };
    CHECK(MeshSplitter::ClipTriangle(nanTri, plane, out) == 0);

    std::printf("clipping: 300 straddlers (%d x2, %d x3), %d untouched, NaN -> 0\n",
                straddle2, straddle3, untouched);
}

// ---------------------------------------------------------------------------
// 7. Oriented (non-axis) diagonal plane on a hand-built 4-triangle set:
//    counts conserve, stable partition order, and signed distances agree.
// ---------------------------------------------------------------------------
void TestOrientedPlane() {
    const float inv = 1.0f / std::sqrt(3.0f);
    const Vector3 n{ inv, inv, inv }; // unit diagonal normal (1,1,1)/sqrt(3)
    const float d = 0.5f;
    const SplitPlane plane = SplitPlane::Oriented(n, d);

    // Stores n and d verbatim.
    CHECK(std::fabs(plane.normal.x - n.x) <= 1e-6f);
    CHECK(std::fabs(plane.normal.y - n.y) <= 1e-6f);
    CHECK(std::fabs(plane.normal.z - n.z) <= 1e-6f);
    CHECK(std::fabs(plane.d - d) <= 1e-6f);

    // Dot-based distance on probe points (incl. one exactly on the plane).
    const Vector3 probes[4] = {
        { 1.0f, 1.0f, 1.0f },
        { 2.0f, 0.0f, 0.0f },
        { -1.0f, -1.0f, -1.0f },
        { 0.5f * std::sqrt(3.0f), 0.0f, 0.0f }, // n.x = d  =>  h = 0
    };
    for (const Vector3& pt : probes) {
        CHECK(std::fabs(plane.SignedDistance(pt) - (Dot3(n, pt) - d)) <= 1e-6f);
    }
    CHECK(std::fabs(plane.SignedDistance(probes[3])) <= 1e-6f);
    CHECK(plane.SignedDistance({ 2.0f, 0.0f, 0.0f }) > 0.0f);
    CHECK(plane.SignedDistance({ -2.0f, 0.0f, 0.0f }) < 0.0f);

    // Hand-built 4-triangle set: triangles 0,1 entirely on h >= 0 (left),
    // triangles 2,3 entirely on h < 0 (right) — every VERTEX is firmly on its
    // side, so the expected classification holds for any representative point.
    auto makeTri = [](const Vector3& c) {
        Triangle t;
        t.v0 = { c.x + 0.05f, c.y, c.z };
        t.v1 = { c.x, c.y + 0.05f, c.z };
        t.v2 = { c.x, c.y, c.z + 0.05f };
        return t;
    };
    std::vector<Triangle> tris;
    tris.push_back(makeTri({  2.0f,  0.0f,  0.0f })); // h > 0
    tris.push_back(makeTri({  0.0f,  1.5f,  0.0f })); // h > 0
    tris.push_back(makeTri({ -1.0f, -1.0f, -1.0f })); // h < 0
    tris.push_back(makeTri({  0.0f, -1.0f,  0.0f })); // h < 0

    std::vector<std::uint32_t> idx{ 0u, 1u, 2u, 3u };
    std::uint32_t leftCount = 0;
    MeshSplitter::ClassifyTriangles(plane, tris, idx, leftCount);

    const std::uint32_t rightCount = 4u - leftCount;
    CHECK(leftCount + rightCount == 4u);                 // conservation
    CHECK(IsPermutation(idx, tris.size()));              // permutation of [0..4)
    CHECK(leftCount == 2u);                              // 2 left, 2 right

    // Stable input order within each partition: [0, 1 | 2, 3].
    CHECK(idx[0] == 0u && idx[1] == 1u && idx[2] == 2u && idx[3] == 3u);

    // Signed distances behave: left-side triangles have all vertices h >= 0,
    // right-side triangles have all vertices h < 0 (tolerance for rounding).
    for (std::uint32_t i = 0; i < 4u; ++i) {
        const Triangle& t = tris[idx[i]];
        const float h0 = plane.SignedDistance(t.v0);
        const float h1 = plane.SignedDistance(t.v1);
        const float h2 = plane.SignedDistance(t.v2);
        if (i < leftCount) {
            CHECK(h0 >= -1e-5f && h1 >= -1e-5f && h2 >= -1e-5f);
        } else {
            CHECK(h0 <= 1e-5f && h1 <= 1e-5f && h2 <= 1e-5f);
        }
    }

    const SplitStats st = MeshSplitter::ComputeStats(tris, idx, leftCount);
    CHECK(st.leftCount == 2u);
    CHECK(st.rightCount == 2u);
    CHECK(st.leftArea > 0.0f);
    CHECK(st.rightArea > 0.0f);
    CHECK(MeshSplitter::ValidateSplit(st.leftCount, st.rightCount) == SplitReject::None);

    std::printf("oriented-plane: diagonal n=(1,1,1)/sqrt(3), 4 triangles conserved\n");
}

} // namespace

int main() {
    TestPlaneEquation();
    TestClassificationConservation();
    TestChildBoxContainment();
    TestDeterminism();
    TestDegenerateGuard();
    TestClipping();
    TestOrientedPlane();

    if (g_failures == 0) {
        std::printf("PASS: %d checks\n", g_checks);
        return 0;
    }
    std::fprintf(stderr, "FAILED: %d of %d checks\n", g_failures, g_checks);
    return 1;
}
