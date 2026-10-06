// Acceptance tests for nosp::spatial::ViewAlignedSplitter — the
// `view-aligned-depth-slicing` task: an oriented split plane whose normal is
// the camera look axis, slid along that axis by a normalized slider t in
// [kMinViewDepthT, kMaxViewDepthT].
//
// The HEADER (include/nosp/spatial/ViewAlignedSplitter.hpp) is the contract
// under test; the implementation is treated as one possible realization. All
// expected values are recomputed with LOCAL arithmetic (no raylib/raymath
// function calls — only the Vector3 / BoundingBox / Camera3D PODs), so a bug
// in the implementation's projection math cannot be mirrored here.
//
// Test groups:
//   1. Depth-interval math over 1024 seeded orbit poses (interval sanity,
//      independent 8-corner recomputation, monotonic parameterization,
//      DepthAt/NormalizedDepth round-trip, plane/classifier agreement,
//      ClampViewDepthT, BuildViewDepthSweep incl. bit-parity with
//      kViewDepthSweep).
//   2. Degenerate handling: no primitive is ever lost, reordered or dropped
//      for ANY degenerate input (pose, inverted box, non-finite box,
//      zero-thickness box).
//   3. Conservation / containment / determinism / plane agreement over a
//      fixed-seed 1500-triangle synthetic mesh, with the BruteForceIndex
//      oracle confirming the union of both child ranges is the full set.
//   4. Zero heap allocation across 1000 consecutive partition calls and 1000
//      interval+plane builds after one warm-up (process-wide operator new
//      counter, pattern from tests/spatial/test_baseline_static_partitioner.cpp).
//   5. Informational: box-test count of a forced view-depth root split vs the
//      best axis-aligned root split for one high-depth-complexity pose.
//
// GROUP 5 LINK NOTE: the plan asks for SplitConstrainedBuilder::BuildWithSplit
// + TraceRaySet, but the nosp_view_depth_tests target links only
// ViewAlignedSplitter.cpp, MeshSplitter.cpp and BruteForceIndex.cpp (see
// CMakeLists.txt, which this suite must not edit). The repo-builder variant is
// therefore compiled only when NOSP_VIEW_DEPTH_WITH_REPO_BUILDER is defined
// (which additionally requires src/spatial/SplitConstrainedBuilder.cpp and
// src/spatial/TraversalKernel.cpp on the link line); the default build runs a
// test-local forced-root builder + counted traversal that measures the same
// quantity. Both print their numbers; neither asserts the 15% dataset claim.
//
// Harness: own main(), CHECK macro, g_checks/g_failures counters, exit 0/1 —
// style copied from tests/spatial/test_mesh_splitter.cpp.

#include "nosp/spatial/ViewAlignedSplitter.hpp"
#include "nosp/spatial/SpatialIndex.hpp" // BruteForceIndex oracle
#include "../NoAllocTestHarness.hpp"     // shared zero-allocation gate

#ifdef NOSP_VIEW_DEPTH_WITH_REPO_BUILDER
#include "nosp/spatial/SplitConstrainedBuilder.hpp"
#endif

#include <algorithm>
#include <array>
#include <cmath>
#include <cstdint>
#include <cstdio>
#include <cstdlib>
#include <cstring>
#include <limits>
#include <new>
#include <random>
#include <vector>

using nosp::spatial::BruteForceIndex;
using nosp::spatial::SplitPlane;
using nosp::spatial::SplitStats;
using nosp::spatial::Triangle;
using nosp::spatial::ViewDepthInterval;
using nosp::spatial::ViewDepthPartitionResult;
using nosp::spatial::ViewDepthSide;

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
// Provided by the shared harness (tests/NoAllocTestHarness.hpp), included at the
// top of this file. It replaces the plain, array, aligned and sized delete
// forms, which matters here because the group-5 repo-builder path holds
// alignas(32) BvhNode vectors that bypass the plain operator new.

// --- test constants ----------------------------------------------------------
constexpr int    kTriCount      = 1500;  // synthetic bunny stand-in (>= 1500)
constexpr unsigned kMeshSeed    = 1337u; // fixed seed => byte-identical mesh
constexpr int    kPoseCount     = 1024;  // group-1 orbit pose count
constexpr unsigned kPoseSeed    = 4242u;
// Group-3 oracle parity runs at the plan's full orbit density (stage 5 item 3).
// Both this and kTrajectoryPoseCount are 1024 by design.
constexpr int    kFullOrbitPoseCount = 1024;
// Group-3b holdout trajectories: the plan's stage-5 item 3 names 1,024 orbit
// viewpoints, so each holdout family is sampled at the same density.
constexpr int    kTrajectoryPoseCount = 1024;
constexpr unsigned kPartPoseSeed = 777u;
constexpr float  kPi            = 3.14159265358979323846f;

// --- small local math (tests must not call raylib/raymath functions) ---------
// The projection deliberately mirrors the implementation's operation order so
// bit-level agreement is achievable, but it is written out independently here
// (no shared helper, no raymath) so a defect there cannot hide here.
float Dot3(const Vector3& a, const Vector3& b) {
    return a.x * b.x + a.y * b.y + a.z * b.z;
}

float ProjectDepthLocal(const Vector3& forward, const Vector3& origin,
                        const Vector3& p) {
    return forward.x * (p.x - origin.x)
         + forward.y * (p.y - origin.y)
         + forward.z * (p.z - origin.z);
}

float Len3(const Vector3& v) {
    return std::sqrt(v.x * v.x + v.y * v.y + v.z * v.z);
}

// Independently normalized look direction (fallback-free: poses here are
// always well-formed; degenerate-pose expectations are checked separately).
Vector3 ViewForwardLocal(const Camera3D& cam) {
    const float dx = cam.target.x - cam.position.x;
    const float dy = cam.target.y - cam.position.y;
    const float dz = cam.target.z - cam.position.z;
    const float len = std::sqrt(dx * dx + dy * dy + dz * dz);
    const float inv = 1.0f / len;
    return { dx * inv, dy * inv, dz * inv };
}

// Centroid summed in double and cast once, matching the repo's
// double-precision-then-cast style so borderline h == 0 classifications agree
// bit-for-bit with MeshSplitter::ClassifyTriangles.
Vector3 CentroidLocal(const Triangle& t) {
    const double x = (double(t.v0.x) + double(t.v1.x) + double(t.v2.x)) / 3.0;
    const double y = (double(t.v0.y) + double(t.v1.y) + double(t.v2.y)) / 3.0;
    const double z = (double(t.v0.z) + double(t.v1.z) + double(t.v2.z)) / 3.0;
    return { float(x), float(y), float(z) };
}

bool IsFiniteVec(const Vector3& v) {
    return std::isfinite(v.x) && std::isfinite(v.y) && std::isfinite(v.z);
}

// --- scene / mesh generators --------------------------------------------------

/// The fixed scene box every orbit pose surrounds (same box as the
/// mesh-splitter suite, so candidate semantics stay comparable).
BoundingBox GeneratorBox() {
    BoundingBox b;
    b.min = { -2.0f, -1.0f, -2.0f };
    b.max = {  2.0f,  1.0f,  2.0f };
    return b;
}

/// Deterministic synthetic mesh (generator style copied from
/// test_mesh_splitter.cpp): centroids uniform through the scene box, small
/// vertex offsets so vertex AABBs poke slightly outside the centroid box.
std::vector<Triangle> MakeSyntheticMesh(unsigned seed) {
    std::mt19937 rng(seed);
    std::uniform_real_distribution<float> px(-2.0f, 2.0f);
    std::uniform_real_distribution<float> py(-1.0f, 1.0f);
    std::uniform_real_distribution<float> pz(-2.0f, 2.0f);
    std::uniform_real_distribution<float> off(-0.12f, 0.12f);

    std::vector<Triangle> tris;
    tris.reserve(static_cast<std::size_t>(kTriCount));
    for (int i = 0; i < kTriCount; ++i) {
        const Vector3 c{ px(rng), py(rng), pz(rng) };
        Triangle t;
        t.v0 = { c.x + off(rng), c.y + off(rng), c.z + off(rng) };
        t.v1 = { c.x + off(rng), c.y + off(rng), c.z + off(rng) };
        t.v2 = { c.x + off(rng), c.y + off(rng), c.z + off(rng) };
        tris.push_back(t);
    }
    return tris;
}

/// Tight AABB over every mesh vertex — the only correct parent box for the
/// containment invariant (vertex offsets poke outside the centroid box).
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

/// Per-triangle AABB (oracle input).
BoundingBox TriangleBox(const Triangle& t) {
    BoundingBox b;
    b.min = t.v0;
    b.max = t.v0;
    const Vector3 vs[2] = { t.v1, t.v2 };
    for (const Vector3& v : vs) {
        if (v.x < b.min.x) b.min.x = v.x;
        if (v.y < b.min.y) b.min.y = v.y;
        if (v.z < b.min.z) b.min.z = v.z;
        if (v.x > b.max.x) b.max.x = v.x;
        if (v.y > b.max.y) b.max.y = v.y;
        if (v.z > b.max.z) b.max.z = v.z;
    }
    return b;
}

/// Deterministic orbit pose around the scene box: azimuth/elevation/radius
/// jittered, target jittered inside the box so viewForward varies per pose.
/// Radius stays far above the box half-diagonal, so position != target always.
Camera3D MakeOrbitCamera(std::mt19937& rng) {
    const BoundingBox box = GeneratorBox();
    const Vector3 center{ 0.5f * (box.min.x + box.max.x),
                          0.5f * (box.min.y + box.max.y),
                          0.5f * (box.min.z + box.max.z) };
    std::uniform_real_distribution<float> azim(0.0f, 2.0f * kPi);
    std::uniform_real_distribution<float> elev(-1.2f, 1.2f);
    std::uniform_real_distribution<float> radius(4.5f, 11.0f);
    std::uniform_real_distribution<float> jitter(-0.3f, 0.3f);

    const float az = azim(rng);
    const float el = elev(rng);
    const float r = radius(rng);
    const float ce = std::cos(el);

    Camera3D cam{};
    cam.position = { center.x + r * ce * std::cos(az),
                     center.y + r * std::sin(el),
                     center.z + r * ce * std::sin(az) };
    cam.target = { center.x + jitter(rng), center.y + 0.5f * jitter(rng),
                   center.z + jitter(rng) };
    cam.up = { 0.0f, 1.0f, 0.0f };
    cam.fovy = 60.0f;
    cam.projection = 0; // CAMERA_PROJECTION_PERSPECTIVE
    return cam;
}

// --- holdout trajectory families (plan acceptance criterion 4) --------------
//
// The plan names three holdout trajectories that oracle parity must be proven
// on SEPARATELY, rather than on one blended sampler: the reasoning is that a
// single sampler can hide a family-specific defect behind the others' volume.
// Each family below is a deterministic function of its index only (no RNG), so
// a failure is reproducible from the family name and index alone, and each
// sweeps the viewing sphere along a genuinely different path:
//
//   Equatorial — a great circle at constant elevation, azimuth advancing.
//                The classic turntable path; viewForward stays near-horizontal,
//                so z(x) is dominated by the horizontal offset from the camera.
//   Helical    — azimuth advancing while elevation ramps monotonically upward.
//                Depth extent changes continuously, exercising the sweep at
//                every intermediate elevation rather than two extremes.
//   Polar      — elevation sweeping through both poles at near-fixed azimuth.
//                viewForward turns from +Y to -Y, so the depth ordering of the
//                mesh inverts: the one family where "near" genuinely swaps the
//                geometry it selects.
enum class TrajectoryFamily { Equatorial, Helical, Polar };

const char* FamilyName(TrajectoryFamily f) {
    switch (f) {
        case TrajectoryFamily::Equatorial: return "equatorial";
        case TrajectoryFamily::Helical:    return "helical";
        case TrajectoryFamily::Polar:      return "polar";
    }
    return "unknown";
}

/// Camera pose for \p index on \p family's trajectory. Deterministic and
/// total: every index in [0, count) yields a well-formed pose. Radius is held
/// well above the box half-diagonal so position != target (never degenerate).
Camera3D MakeTrajectoryCamera(TrajectoryFamily family, int index, int count) {
    const BoundingBox box = GeneratorBox();
    const Vector3 center{ 0.5f * (box.min.x + box.max.x),
                          0.5f * (box.min.y + box.max.y),
                          0.5f * (box.min.z + box.max.z) };
    const float u = static_cast<float>(index) /
                    static_cast<float>(count > 0 ? count : 1); // [0, 1)
    const float r = 8.0f;

    float az = 0.0f;
    float el = 0.0f;
    switch (family) {
        case TrajectoryFamily::Equatorial:
            // Full turn at constant, slightly-raised elevation.
            az = 2.0f * kPi * u;
            el = 0.25f;
            break;
        case TrajectoryFamily::Helical:
            // Several turns while climbing from below to above the equator.
            az = 2.0f * kPi * 4.0f * u;
            el = -1.1f + 2.2f * u;
            break;
        case TrajectoryFamily::Polar:
            // Near-fixed azimuth; elevation sweeps pole to pole.
            az = 0.35f;
            el = -1.5f + 3.0f * u;
            break;
    }

    const float ce = std::cos(el);
    Camera3D cam{};
    cam.position = { center.x + r * ce * std::cos(az),
                     center.y + r * std::sin(el),
                     center.z + r * ce * std::sin(az) };
    cam.target = center;
    cam.up = { 0.0f, 1.0f, 0.0f };
    cam.fovy = 60.0f;
    cam.projection = 0; // CAMERA_PROJECTION_PERSPECTIVE
    return cam;
}

/// Frustum that rejects nothing inside |coord| < 100: the oracle's visible/// set for it is exactly 0..N-1 ascending (the "complete input set" the
/// partition's near/far union must reproduce).
nosp::spatial::Frustum AllEncompassingFrustum() {
    nosp::spatial::Frustum f;
    const float m = 100.0f;
    f.planes[0] = { {  1.0f,  0.0f,  0.0f }, m };
    f.planes[1] = { { -1.0f,  0.0f,  0.0f }, m };
    f.planes[2] = { {  0.0f,  1.0f,  0.0f }, m };
    f.planes[3] = { {  0.0f, -1.0f,  0.0f }, m };
    f.planes[4] = { {  0.0f,  0.0f,  1.0f }, m };
    f.planes[5] = { {  0.0f,  0.0f, -1.0f }, m };
    return f;
}

// --- invariant helpers --------------------------------------------------------
void ResetIdentity(std::vector<std::uint32_t>& idx) {
    for (std::size_t i = 0; i < idx.size(); ++i) {
        idx[i] = static_cast<std::uint32_t>(i);
    }
}

/// True when idx is a permutation of [0, n): every index present exactly once
/// (the no-leak / no-duplicate guarantee).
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

bool IntervalFinite(const ViewDepthInterval& iv) {
    return std::isfinite(iv.zNear) && std::isfinite(iv.zFar) &&
           std::isfinite(iv.depthExtent) && IsFiniteVec(iv.viewForward) &&
           IsFiniteVec(iv.cameraPos);
}

// ---------------------------------------------------------------------------
// 1. Depth-interval math over kPoseCount seeded orbit poses.
// ---------------------------------------------------------------------------
void TestDepthIntervalMath() {
    const BoundingBox box = GeneratorBox();
    std::mt19937 rng(kPoseSeed);

    int degeneratePoses = 0;
    int posesChecked = 0;
    for (int pose = 0; pose < kPoseCount; ++pose) {
        const Camera3D cam = MakeOrbitCamera(rng);
        const ViewDepthInterval iv =
            nosp::spatial::ComputeViewDepthInterval(cam, box);

        // Every field must be finite no matter what (header: the projection
        // stays finite even for unusable poses).
        CHECK(IntervalFinite(iv));
        if (iv.degenerate) {
            // A well-formed orbit pose around a finite box must never be
            // degenerate; tally and skip the interval-specific checks.
            ++degeneratePoses;
            continue;
        }
        ++posesChecked;

        // --- interval sanity ------------------------------------------------
        CHECK(iv.zNear <= iv.zFar);
        CHECK(iv.depthExtent == iv.zFar - iv.zNear);
        const float fwdLen = Len3(iv.viewForward);
        CHECK(std::fabs(fwdLen - 1.0f) < 1e-5f);

        // --- independent recomputation over all 8 corners -------------------
        const Vector3 myForward = ViewForwardLocal(cam);
        CHECK(std::fabs(myForward.x - iv.viewForward.x) <= 1e-5f);
        CHECK(std::fabs(myForward.y - iv.viewForward.y) <= 1e-5f);
        CHECK(std::fabs(myForward.z - iv.viewForward.z) <= 1e-5f);

        float myNear = std::numeric_limits<float>::infinity();
        float myFar = -std::numeric_limits<float>::infinity();
        for (int c = 0; c < 8; ++c) {
            const Vector3 corner{
                (c & 1) ? box.max.x : box.min.x,
                (c & 2) ? box.max.y : box.min.y,
                (c & 4) ? box.max.z : box.min.z,
            };
            const float z = ProjectDepthLocal(myForward, cam.position, corner);
            if (z < myNear) myNear = z;
            if (z > myFar) myFar = z;
        }
        CHECK(std::fabs(myNear - iv.zNear) <= 1e-4f);
        CHECK(std::fabs(myFar - iv.zFar) <= 1e-4f);
        CHECK(std::fabs((myFar - myNear) - iv.depthExtent) <= 1e-4f);

        // --- monotonic parameterization -------------------------------------
        float prev = iv.DepthAt(0.0f);
        for (int k = 1; k <= 64; ++k) {
            const float t = static_cast<float>(k) / 64.0f;
            const float d = iv.DepthAt(t);
            CHECK(d >= prev);
            prev = d;
        }
        // Band endpoints strictly inside the interval (non-degenerate extent).
        const float d05 = iv.DepthAt(nosp::spatial::kMinViewDepthT);
        const float d95 = iv.DepthAt(nosp::spatial::kMaxViewDepthT);
        CHECK(d05 > iv.zNear && d05 < iv.zFar);
        CHECK(d95 > iv.zNear && d95 < iv.zFar);

        // --- DepthAt / NormalizedDepth round-trip ---------------------------
        const float ts[5] = { 0.05f, 0.275f, 0.5f, 0.725f, 0.95f };
        for (const float t : ts) {
            CHECK(std::fabs(iv.NormalizedDepth(iv.DepthAt(t)) - t) <= 1e-5f);
        }

        // --- plane construction + classifier agreement ----------------------
        const SplitPlane sp = nosp::spatial::BuildViewDepthSplit(iv, 0.5f);
        // Normal is exactly -viewForward (a pure negation, so exact).
        CHECK(sp.normal.x == -iv.viewForward.x);
        CHECK(sp.normal.y == -iv.viewForward.y);
        CHECK(sp.normal.z == -iv.viewForward.z);

        const float dSplit = iv.DepthAt(0.5f);
        // Point on the plane: h = 0 mathematically. The float evaluation can
        // land a hair on either side, so accept NEAR outright or |h| within
        // slop — but a FAR verdict with a LARGE |h| exposes a real defect
        // (e.g. a flipped normal), which is what this check guards.
        const Vector3 pOn{ cam.position.x + iv.viewForward.x * dSplit,
                           cam.position.y + iv.viewForward.y * dSplit,
                           cam.position.z + iv.viewForward.z * dSplit };
        const float hOn = Dot3(sp.normal, pOn) - sp.d;
        const ViewDepthSide sideOn =
            nosp::spatial::ClassifyViewDepthPoint(iv, 0.5f, pOn);
        CHECK(sideOn == ViewDepthSide::Near || std::fabs(hOn) <= 1e-3f);
        CHECK(std::fabs(hOn) <= 1e-3f); // the plane really passes through DepthAt

        // One unit further along the view axis is unambiguously FAR.
        const Vector3 pFar{ cam.position.x + iv.viewForward.x * (dSplit + 1.0f),
                            cam.position.y + iv.viewForward.y * (dSplit + 1.0f),
                            cam.position.z + iv.viewForward.z * (dSplit + 1.0f) };
        CHECK(nosp::spatial::ClassifyViewDepthPoint(iv, 0.5f, pFar) ==
              ViewDepthSide::Far);
        CHECK(Dot3(sp.normal, pFar) - sp.d < 0.0f);

        // Half a unit closer is unambiguously NEAR.
        const Vector3 pNear{ cam.position.x + iv.viewForward.x * (dSplit - 0.5f),
                             cam.position.y + iv.viewForward.y * (dSplit - 0.5f),
                             cam.position.z + iv.viewForward.z * (dSplit - 0.5f) };
        CHECK(nosp::spatial::ClassifyViewDepthPoint(iv, 0.5f, pNear) ==
              ViewDepthSide::Near);
        CHECK(Dot3(sp.normal, pNear) - sp.d > 0.0f);

        // Plane offset recomputed independently:
        // d = -(dot(viewForward, cameraPos) + splitDistance).
        const float myD =
            -(ProjectDepthLocal(iv.viewForward, Vector3{ 0.0f, 0.0f, 0.0f },
                                cam.position) + dSplit);
        CHECK(std::fabs(myD - sp.d) <= 1e-4f);
    }
    CHECK(degeneratePoses == 0);
    CHECK(posesChecked == kPoseCount);

    // --- ClampViewDepthT: band clamping + NaN/inf -> band midpoint ----------
    // The midpoint is computed as 0.5f*(0.05f+0.95f), which is one ULP below
    // 0.5f; the contract is "band midpoint", so compare with tolerance.
    const float kMid = 0.5f;
    CHECK(nosp::spatial::ClampViewDepthT(0.0f) == nosp::spatial::kMinViewDepthT);
    CHECK(nosp::spatial::ClampViewDepthT(0.0499f) == nosp::spatial::kMinViewDepthT);
    CHECK(nosp::spatial::ClampViewDepthT(-3.0f) == nosp::spatial::kMinViewDepthT);
    CHECK(nosp::spatial::ClampViewDepthT(1.0f) == nosp::spatial::kMaxViewDepthT);
    CHECK(nosp::spatial::ClampViewDepthT(0.9501f) == nosp::spatial::kMaxViewDepthT);
    CHECK(nosp::spatial::ClampViewDepthT(123.0f) == nosp::spatial::kMaxViewDepthT);
    CHECK(nosp::spatial::ClampViewDepthT(0.3f) == 0.3f);
    CHECK(nosp::spatial::ClampViewDepthT(0.5f) == 0.5f);
    const float qnan = std::numeric_limits<float>::quiet_NaN();
    const float pinf = std::numeric_limits<float>::infinity();
    CHECK(std::fabs(nosp::spatial::ClampViewDepthT(qnan) - kMid) <= 1e-6f);
    CHECK(std::fabs(nosp::spatial::ClampViewDepthT(pinf) - kMid) <= 1e-6f);
    CHECK(std::fabs(nosp::spatial::ClampViewDepthT(-pinf) - kMid) <= 1e-6f);

    // --- BuildViewDepthSweep -------------------------------------------------
    std::array<float, 128> buf{};

    CHECK(nosp::spatial::BuildViewDepthSweep(buf, 0) == 0u);

    CHECK(nosp::spatial::BuildViewDepthSweep(buf, 1) == 1u);
    CHECK(buf[0] == nosp::spatial::kMinViewDepthT);

    CHECK(nosp::spatial::BuildViewDepthSweep(buf, 2) == 2u);
    CHECK(buf[0] == nosp::spatial::kMinViewDepthT);
    CHECK(buf[1] == nosp::spatial::kMaxViewDepthT);

    // numSteps == 19 must reproduce the compile-time kViewDepthSweep
    // BIT-FOR-BIT (the header pins the arithmetic order for exactly this).
    CHECK(nosp::spatial::BuildViewDepthSweep(buf, 19) == 19u);
    CHECK(nosp::spatial::kViewDepthSweep.size() ==
          static_cast<std::size_t>(nosp::spatial::kDefaultViewDepthSteps));
    CHECK(nosp::spatial::kDefaultViewDepthSteps == 19u);
    CHECK(std::memcmp(buf.data(), nosp::spatial::kViewDepthSweep.data(),
                      19 * sizeof(float)) == 0);

    CHECK(nosp::spatial::BuildViewDepthSweep(buf, 100) == 100u);
    CHECK(buf[0] == nosp::spatial::kMinViewDepthT);   // endpoints exact
    CHECK(buf[99] == nosp::spatial::kMaxViewDepthT);
    {
        bool nonDecreasing = true;
        bool uniform = true;
        const float step = (nosp::spatial::kMaxViewDepthT -
                            nosp::spatial::kMinViewDepthT) / 99.0f;
        for (int i = 0; i + 1 < 100; ++i) {
            if (buf[static_cast<std::size_t>(i + 1)] <
                buf[static_cast<std::size_t>(i)]) nonDecreasing = false;
            const float gap = buf[static_cast<std::size_t>(i + 1)] -
                              buf[static_cast<std::size_t>(i)];
            if (std::fabs(gap - step) > 1e-6f) uniform = false;
        }
        CHECK(nonDecreasing);
        CHECK(uniform);
    }

    // Output-span clamp: fewer slots than steps -> writes what fits, still
    // with pinned endpoints over the written prefix.
    std::array<float, 5> small{};
    CHECK(nosp::spatial::BuildViewDepthSweep(small, 10) == 5u);
    CHECK(small[0] == nosp::spatial::kMinViewDepthT);
    CHECK(small[4] == nosp::spatial::kMaxViewDepthT);

    std::printf("depth-interval-math: %d poses, sweep/clamp/round-trip OK\n",
                posesChecked);
}

// ---------------------------------------------------------------------------
// 2. Degenerate handling: no primitive may ever be lost, reordered or dropped.
// ---------------------------------------------------------------------------
void TestDegenerateHandling() {
    const std::vector<Triangle> tris = MakeSyntheticMesh(kMeshSeed);
    const std::size_t n = tris.size();
    const BoundingBox box = GeneratorBox();

    std::vector<std::uint32_t> idx(n);
    std::vector<std::uint32_t> identity(n);
    ResetIdentity(identity);

    // Every degenerate interval produced below is fed through this checker:
    // the full input must survive on the NEAR side, byte-identical order.
    const auto checkAllNear = [&](const ViewDepthInterval& iv, float tDepth,
                                  const char* what) {
        ResetIdentity(idx);
        const ViewDepthPartitionResult res =
            nosp::spatial::PartitionTrianglesViewDepth(tris, idx, iv, tDepth);
        CHECK(res.degenerate);
        CHECK(res.stats.leftCount == static_cast<std::uint32_t>(n));  // nearCount == N
        CHECK(res.stats.rightCount == 0u);                            // farCount == 0
        CHECK(std::memcmp(idx.data(), identity.data(),
                          n * sizeof(std::uint32_t)) == 0);           // no reorder
        CHECK(IsPermutation(idx, n));                                 // nothing dropped
        CHECK(IsZeroedBox(res.stats.rightBox));                       // empty FAR side
        CHECK(res.stats.rightArea == 0.0f);
        CHECK(IsFiniteVec(res.plane.normal) && std::isfinite(res.plane.d));
        (void)what;
    };

    // --- camera.position == camera.target ------------------------------------
    Camera3D camDeg{};
    camDeg.position = { 3.0f, 2.0f, 1.0f };
    camDeg.target = { 3.0f, 2.0f, 1.0f }; // identical: no look direction
    camDeg.up = { 0.0f, 1.0f, 0.0f };
    camDeg.fovy = 60.0f;
    camDeg.projection = 0;

    const ViewDepthInterval ivPose =
        nosp::spatial::ComputeViewDepthInterval(camDeg, box);
    CHECK(ivPose.degenerate);
    CHECK(IntervalFinite(ivPose)); // no NaN anywhere
    // Fallback direction: raylib's -Z convention (header contract).
    CHECK(ivPose.viewForward.x == 0.0f && ivPose.viewForward.y == 0.0f &&
          ivPose.viewForward.z == -1.0f);
    const Vector3 fwdDeg = nosp::spatial::ComputeViewForward(camDeg);
    CHECK(fwdDeg.x == 0.0f && fwdDeg.y == 0.0f && fwdDeg.z == -1.0f);
    checkAllNear(ivPose, 0.5f, "position==target");

    // --- camera deeply INSIDE the bounding box: NOT degenerate ---------------
    Camera3D camIn{};
    camIn.position = { 0.0f, 0.0f, 0.0f };       // box center
    camIn.target = { 0.7f, 0.2f, -0.5f };        // also inside the box
    camIn.up = { 0.0f, 1.0f, 0.0f };
    camIn.fovy = 60.0f;
    camIn.projection = 0;

    const ViewDepthInterval ivIn =
        nosp::spatial::ComputeViewDepthInterval(camIn, box);
    CHECK(!ivIn.degenerate);        // inside is usable: zNear simply goes negative
    CHECK(ivIn.zNear < 0.0f);
    CHECK(ivIn.zFar > 0.0f);
    {
        ResetIdentity(idx);
        const ViewDepthPartitionResult res =
            nosp::spatial::PartitionTrianglesViewDepth(tris, idx, ivIn, 0.5f);
        CHECK(!res.degenerate);
        CHECK(res.stats.leftCount > 0u);   // mid-band split reaches both sides
        CHECK(res.stats.rightCount > 0u);
        CHECK(res.stats.leftCount + res.stats.rightCount ==
              static_cast<std::uint32_t>(n));
        CHECK(IsPermutation(idx, n));
    }

    // --- inverted box (min > max on some axis) --------------------------------
    Camera3D camOut{};
    camOut.position = { 6.0f, 4.0f, 8.0f };
    camOut.target = { 0.0f, 0.0f, 0.0f };
    camOut.up = { 0.0f, 1.0f, 0.0f };
    camOut.fovy = 60.0f;
    camOut.projection = 0;

    BoundingBox invBox;
    invBox.min = { 1.0f, -1.0f, -2.0f }; // x inverted
    invBox.max = { -1.0f, 1.0f, 2.0f };
    const ViewDepthInterval ivInv =
        nosp::spatial::ComputeViewDepthInterval(camOut, invBox);
    CHECK(ivInv.degenerate);
    CHECK(ivInv.zNear == 0.0f && ivInv.zFar == 0.0f &&
          ivInv.depthExtent == 0.0f); // zeroed interval (header contract)
    checkAllNear(ivInv, 0.5f, "inverted box");

    // --- box with a non-finite coordinate --------------------------------------
    BoundingBox nanBox = GeneratorBox();
    nanBox.min.x = std::numeric_limits<float>::quiet_NaN();
    const ViewDepthInterval ivNan =
        nosp::spatial::ComputeViewDepthInterval(camOut, nanBox);
    CHECK(ivNan.degenerate);
    CHECK(ivNan.zNear == 0.0f && ivNan.zFar == 0.0f &&
          ivNan.depthExtent == 0.0f);
    checkAllNear(ivNan, 0.5f, "non-finite box");

    // --- zero-thickness box (min == max) ----------------------------------------
    // The extent collapses to zero, so the interval carries no usable
    // direction: degenerate with zero extent. The header promises a zeroed
    // interval for "empty or non-finite" boxes; a zero-thickness box projects
    // to a single depth, so zNear == zFar (finite) is the observable contract
    // — the safety property (everything NEAR) is what must hold regardless.
    BoundingBox thinBox;
    thinBox.min = { 0.5f, -0.25f, 1.0f };
    thinBox.max = { 0.5f, -0.25f, 1.0f };
    const ViewDepthInterval ivThin =
        nosp::spatial::ComputeViewDepthInterval(camOut, thinBox);
    CHECK(ivThin.degenerate);
    CHECK(ivThin.depthExtent == 0.0f);
    CHECK(IntervalFinite(ivThin));
    CHECK(ivThin.zNear == ivThin.zFar);
    checkAllNear(ivThin, 0.5f, "zero-thickness box");

    // --- NaN slider on a degenerate interval: still all NEAR, tDepth reported --
    checkAllNear(ivPose, std::numeric_limits<float>::quiet_NaN(), "NaN slider");

    // --- NaN slider on a HEALTHY interval: clamped, reported, conserved --------
    {
        const ViewDepthInterval ivOk =
            nosp::spatial::ComputeViewDepthInterval(camOut, box);
        CHECK(!ivOk.degenerate);
        ResetIdentity(idx);
        const ViewDepthPartitionResult res =
            nosp::spatial::PartitionTrianglesViewDepth(
                tris, idx, ivOk, std::numeric_limits<float>::quiet_NaN());
        CHECK(!res.degenerate);
        CHECK(std::fabs(res.tDepth - 0.5f) <= 1e-6f); // clamped, not swallowed
        CHECK(res.splitDistance == ivOk.DepthAt(res.tDepth));
        CHECK(res.stats.leftCount + res.stats.rightCount ==
              static_cast<std::uint32_t>(n));
        CHECK(IsPermutation(idx, n));
    }

    std::printf("degenerate-handling: pose/inverted/non-finite/zero-thickness "
                "all keep N=%d on the near side\n", static_cast<int>(n));
}

// ---------------------------------------------------------------------------
// 3. Conservation, containment, determinism, plane agreement (oracle parity).
// ---------------------------------------------------------------------------
void TestConservationContainmentDeterminism() {
    const std::vector<Triangle> tris = MakeSyntheticMesh(kMeshSeed);
    const std::size_t n = tris.size();
    CHECK(n == static_cast<std::size_t>(kTriCount));
    const BoundingBox parent = MeshBounds(tris); // tight vertex AABB

    // Oracle: the complete visible set under an all-encompassing frustum is
    // exactly 0..N-1 ascending — the partition's near|far union must match.
    std::vector<BoundingBox> triBoxes(n);
    for (std::size_t i = 0; i < n; ++i) triBoxes[i] = TriangleBox(tris[i]);
    BruteForceIndex oracle;
    oracle.Build(triBoxes);
    std::vector<std::size_t> visibleAll;
    visibleAll.reserve(n);
    oracle.Query(AllEncompassingFrustum(), visibleAll);
    CHECK(visibleAll.size() == n);
    {
        bool ascending = true;
        for (std::size_t i = 0; i < n; ++i) {
            if (visibleAll[i] != i) ascending = false;
        }
        CHECK(ascending); // oracle sanity: the full set, in order
    }

    std::vector<std::uint32_t> idx(n);
    std::vector<std::uint32_t> idxB(n);
    std::vector<std::uint32_t> sortedUnion(n);

    // Full-density orbit sweep: the plan's stage-5 item 3 asks for oracle parity
    // over all 1,024 seeded orbit viewpoints, so this loop runs at kPoseCount
    // rather than the smaller group-3 pose count. The RNG is re-seeded from
    // kPartPoseSeed, so the first 32 poses are byte-identical to the historical
    // group-3 run and the change is purely additive coverage.
    std::mt19937 rng(kPartPoseSeed);
    const BoundingBox box = GeneratorBox();

    int degeneratePoses = 0;
    int candidates = 0;
    int bothSidesExercised = 0;
    for (int pose = 0; pose < kFullOrbitPoseCount; ++pose) {
        const Camera3D cam = MakeOrbitCamera(rng);
        const ViewDepthInterval iv =
            nosp::spatial::ComputeViewDepthInterval(cam, box);
        if (iv.degenerate) { ++degeneratePoses; continue; }

        // Empirical centroid depth range for THIS pose. It is the reference
        // that decides whether a candidate plane provably cuts the mesh in two:
        // the band [zNear, zFar] comes from the generator box's CORNERS, which
        // no centroid need reach, so a plane near either end of the sweep can
        // legitimately land outside the centroid range entirely.
        float cMin = std::numeric_limits<float>::infinity();
        float cMax = -std::numeric_limits<float>::infinity();
        for (std::size_t i = 0; i < n; ++i) {
            const float z = iv.DepthOf(CentroidLocal(tris[i]));
            cMin = std::min(cMin, z);
            cMax = std::max(cMax, z);
        }
        CHECK(cMin < cMax);

        for (const float t : nosp::spatial::kViewDepthSweep) {
            ResetIdentity(idx);
            const ViewDepthPartitionResult res =
                nosp::spatial::PartitionTrianglesViewDepth(tris, idx, iv, t);
            CHECK(!res.degenerate);

            const std::uint32_t nearCount = res.stats.leftCount;
            const std::uint32_t farCount = res.stats.rightCount;

            // Conservation: nearCount + farCount == N exactly.
            CHECK(nearCount + farCount == static_cast<std::uint32_t>(n));
            // No leak, no duplicate: a permutation of [0, N).
            CHECK(IsPermutation(idx, n));

            // Oracle parity: sorted(near | far) == the complete visible set.
            sortedUnion = idx;
            std::sort(sortedUnion.begin(), sortedUnion.end());
            bool oracleParity = sortedUnion.size() == visibleAll.size();
            if (oracleParity) {
                for (std::size_t i = 0; i < n; ++i) {
                    if (static_cast<std::size_t>(sortedUnion[i]) != visibleAll[i]) {
                        oracleParity = false;
                        break;
                    }
                }
            }
            CHECK(oracleParity);

            // Containment in the tight vertex AABB for non-empty children,
            // and the box/count agreement in both directions.
            if (nearCount > 0u) {
                CHECK(BoxWithin(res.stats.leftBox, parent, 1e-5f));
            }
            if (farCount > 0u) {
                CHECK(BoxWithin(res.stats.rightBox, parent, 1e-5f));
            }
            CHECK((nearCount == 0u) == IsZeroedBox(res.stats.leftBox));
            CHECK((farCount == 0u) == IsZeroedBox(res.stats.rightBox));
            // Both sides non-empty is NOT a property of every candidate: at the
            // ends of the sweep the plane can fall outside the centroid depth
            // range and produce a one-sided split, which is a legitimate outcome
            // that MeshSplitter::ValidateSplit reports as LeftEmpty/RightEmpty
            // rather than preventing. It IS a hard invariant whenever the plane
            // cuts strictly through the centroid range: the centroid attaining
            // cMin is then strictly nearer than the plane, and the one attaining
            // cMax strictly beyond it, so neither child may be empty.
            if (res.splitDistance > cMin && res.splitDistance < cMax) {
                CHECK(nearCount > 0u);
                CHECK(farCount > 0u);
                ++bothSidesExercised;
            }

            // Determinism: same input, freshly reset buffer -> byte-identical
            // index array and identical stats.
            ResetIdentity(idxB);
            const ViewDepthPartitionResult resB =
                nosp::spatial::PartitionTrianglesViewDepth(tris, idxB, iv, t);
            CHECK(std::memcmp(idx.data(), idxB.data(),
                              n * sizeof(std::uint32_t)) == 0);
            CHECK(StatsEqual(res.stats, resB.stats));
            CHECK(res.tDepth == resB.tDepth &&
                  res.splitDistance == resB.splitDistance);

            // Plane agreement: h recomputed locally from the returned plane.
            // [0, nearCount) must have h >= 0, [nearCount, N) h < 0.
            bool planeAgrees = true;
            for (std::size_t i = 0; i < n; ++i) {
                const Vector3 c = CentroidLocal(tris[idx[i]]);
                const float h = Dot3(res.plane.normal, c) - res.plane.d;
                if (i < static_cast<std::size_t>(nearCount)) {
                    if (!(h >= 0.0f)) { planeAgrees = false; break; }
                } else {
                    if (!(h < 0.0f)) { planeAgrees = false; break; }
                }
            }
            CHECK(planeAgrees);

            // Reported slider value is the clamped input (0.05..0.95 here, so
            // unchanged) and splitDistance is consistent with DepthAt.
            CHECK(res.tDepth == t);
            CHECK(res.splitDistance == iv.DepthAt(t));

            ++candidates;
        }
    }
    CHECK(degeneratePoses == 0);
    CHECK(candidates ==
          kFullOrbitPoseCount *
              static_cast<int>(nosp::spatial::kDefaultViewDepthSteps));
    // The both-sides invariant must actually be exercised, or the conditional
    // above would pass by never running.
    CHECK(bothSidesExercised > 0);

    std::printf("conservation/containment/determinism: %d candidates over %d "
                "poses (%d cut strictly through the centroid range), oracle "
                "parity holds\n", candidates, kFullOrbitPoseCount,
                bothSidesExercised);
}

// ---------------------------------------------------------------------------
// 3b. Oracle parity on the three holdout trajectory families, at the full
//     1,024-viewpoint density the plan's stage-5 item 3 names.
//
// Each family is checked on its own so a failure is attributable to a family
// rather than to a blended sampler, and each family reports its own parity,
// leak and duplicate counts.
// ---------------------------------------------------------------------------
void TestTrajectoryFamilyParity() {
    const std::vector<Triangle> tris = MakeSyntheticMesh(kMeshSeed);
    const std::size_t n = tris.size();
    std::vector<std::uint32_t> idx(n);
    std::vector<std::uint32_t> sortedUnion(n);

    std::vector<BoundingBox> triBoxes(n);
    for (std::size_t i = 0; i < n; ++i) triBoxes[i] = TriangleBox(tris[i]);
    BruteForceIndex oracle;
    oracle.Build(triBoxes);
    std::vector<std::size_t> visibleAll;
    oracle.Query(AllEncompassingFrustum(), visibleAll);
    CHECK(visibleAll.size() == n); // oracle sanity: the complete input set

    const BoundingBox box = GeneratorBox();

    const TrajectoryFamily families[3] = { TrajectoryFamily::Equatorial,
                                           TrajectoryFamily::Helical,
                                           TrajectoryFamily::Polar };

    for (const TrajectoryFamily family : families) {
        int poses = 0;
        int candidates = 0;
        long long leaks = 0;       // primitives missing from the union
        long long duplicates = 0;  // primitives appearing more than once
        long long parityFails = 0;

        for (int p = 0; p < kTrajectoryPoseCount; ++p) {
            const Camera3D cam =
                MakeTrajectoryCamera(family, p, kTrajectoryPoseCount);
            const ViewDepthInterval iv =
                nosp::spatial::ComputeViewDepthInterval(cam, box);
            // Every family pose is deliberately non-degenerate; a degenerate one
            // would make the parity claim vacuous.
            CHECK(!iv.degenerate);
            if (iv.degenerate) continue;
            ++poses;

            for (const float t : nosp::spatial::kViewDepthSweep) {
                ResetIdentity(idx);
                const ViewDepthPartitionResult res =
                    nosp::spatial::PartitionTrianglesViewDepth(tris, idx, iv, t);
                CHECK(!res.degenerate);
                ++candidates;

                // Conservation: the two child counts cover N exactly.
                CHECK(res.stats.leftCount + res.stats.rightCount ==
                      static_cast<std::uint32_t>(n));

                // Leak / duplicate accounting, counted rather than merely
                // asserted so the per-family report carries real numbers.
                sortedUnion = idx;
                std::sort(sortedUnion.begin(), sortedUnion.end());
                for (std::size_t i = 0; i < n; ++i) {
                    const std::size_t v = sortedUnion[i];
                    if (v != i) { ++leaks; break; }
                }
                for (std::size_t i = 1; i < n; ++i) {
                    if (sortedUnion[i] == sortedUnion[i - 1]) {
                        ++duplicates;
                        break;
                    }
                }

                // Oracle parity: the sorted union is exactly the visible set.
                bool parity = sortedUnion.size() == visibleAll.size();
                if (parity) {
                    for (std::size_t i = 0; i < n; ++i) {
                        if (static_cast<std::size_t>(sortedUnion[i]) !=
                            visibleAll[i]) {
                            parity = false;
                            break;
                        }
                    }
                }
                if (!parity) ++parityFails;
            }
        }

        CHECK(poses == kTrajectoryPoseCount);
        CHECK(leaks == 0);
        CHECK(duplicates == 0);
        CHECK(parityFails == 0);

        std::printf("trajectory[%-10s]: %d poses x %d candidates, parity %s "
                    "(leaks=%lld duplicates=%lld, %d/%d candidates matched)\n",
                    FamilyName(family), poses,
                    static_cast<int>(nosp::spatial::kDefaultViewDepthSteps),
                    parityFails == 0 ? "100%" : "FAILED",
                    leaks, duplicates,
                    candidates - static_cast<int>(parityFails), candidates);
    }
}

// ---------------------------------------------------------------------------
// 4. Zero allocation: 1000 consecutive partition calls and 1000 interval+plane
//    builds after one warm-up, on pre-reserved buffers.
// ---------------------------------------------------------------------------
void TestZeroAllocation() {
    const std::vector<Triangle> tris = MakeSyntheticMesh(kMeshSeed);
    const std::size_t n = tris.size();
    std::vector<std::uint32_t> idx(n); // pre-reserved; reset by writes only

    std::mt19937 rng(kPartPoseSeed + 5u);
    const Camera3D cam = MakeOrbitCamera(rng);
    const BoundingBox box = GeneratorBox();
    const ViewDepthInterval iv =
        nosp::spatial::ComputeViewDepthInterval(cam, box);
    CHECK(!iv.degenerate);

    nosp::test::WarmUpAllocator();

    // Warm-up pass (also warms any lazy one-time state in the callee).
    ResetIdentity(idx);
    std::uint64_t checksum = 0;
    {
        const ViewDepthPartitionResult warm =
            nosp::spatial::PartitionTrianglesViewDepth(tris, idx, iv, 0.5f);
        checksum += warm.stats.leftCount;
    }

    std::fflush(nullptr); // warm lazily-allocated stdio state before measuring

    NOSP_EXPECT_NO_ALLOC(
        for (int iter = 0; iter < 1000; ++iter) {
            ResetIdentity(idx); // plain writes: no allocation
            const ViewDepthPartitionResult res =
                nosp::spatial::PartitionTrianglesViewDepth(
                    tris, idx, iv, nosp::spatial::kViewDepthSweep[iter % 19]);
            checksum += res.stats.leftCount + res.stats.rightCount;
        }
    );
    CHECK(nosp::test::GetFailureCount() == 0);

    // Interval + plane construction path.
    std::fflush(nullptr);
    NOSP_EXPECT_NO_ALLOC(
        for (int iter = 0; iter < 1000; ++iter) {
            const ViewDepthInterval iv2 =
                nosp::spatial::ComputeViewDepthInterval(cam, box);
            const SplitPlane sp = nosp::spatial::BuildViewDepthSplit(
                iv2, nosp::spatial::kViewDepthSweep[iter % 19]);
            checksum += static_cast<std::uint64_t>(sp.SignedDistance(tris[0].v0) *
                                                   1000.0f + 2000000.0f);
        }
    );
    CHECK(nosp::test::GetFailureCount() == 0);

    std::printf("zero-allocation: 1000 partitions + 1000 interval/plane builds, "
                "0 allocations (checksum=%llu)\n",
                static_cast<unsigned long long>(checksum));
}

// ---------------------------------------------------------------------------
// 5. Depth family vs world-axis family (informational — no hard gate).
//
// Default build: test-local forced-root BVH + counted slab traversal (the
// repo builder/traversal TUs are not linked into this target — see the header
// comment). With NOSP_VIEW_DEPTH_WITH_REPO_BUILDER defined and the two extra
// sources linked, the SplitConstrainedBuilder::BuildWithSplit + TraceRaySet
// variant runs instead. Both print measured box-test counts; neither asserts
// the 15% improvement (a dataset-level claim, not a per-pose invariant).
// ---------------------------------------------------------------------------
#ifndef NOSP_VIEW_DEPTH_WITH_REPO_BUILDER
namespace local_bvh {

// Minimal deterministic BVH for the informational comparison: forced root
// plane, then recursive centroid-median splits on the longest axis.
struct Node {
    BoundingBox box;
    std::uint32_t leftOrFirst;
    std::uint16_t count;
    std::uint8_t axis;
};

constexpr std::uint32_t kLeafSize = 8;

void ExpandBox(BoundingBox& b, bool& seen, const Vector3& v) {
    if (!seen) { b.min = v; b.max = v; seen = true; return; }
    if (v.x < b.min.x) b.min.x = v.x;
    if (v.y < b.min.y) b.min.y = v.y;
    if (v.z < b.min.z) b.min.z = v.z;
    if (v.x > b.max.x) b.max.x = v.x;
    if (v.y > b.max.y) b.max.y = v.y;
    if (v.z > b.max.z) b.max.z = v.z;
}

float ComponentOf(const Vector3& v, int axis) {
    return axis == 0 ? v.x : (axis == 1 ? v.y : v.z);
}

void BuildRecursive(std::span<const Triangle> tris,
                    std::span<std::uint32_t> indices,
                    std::vector<Node>& nodes, int depth) {
    const std::uint32_t nodeIdx = static_cast<std::uint32_t>(nodes.size());
    nodes.push_back(Node{});

    BoundingBox box{};
    bool seen = false;
    for (const std::uint32_t i : indices) {
        const Triangle& t = tris[i];
        ExpandBox(box, seen, t.v0);
        ExpandBox(box, seen, t.v1);
        ExpandBox(box, seen, t.v2);
    }
    nodes[nodeIdx].box = box;

    if (indices.size() <= kLeafSize || depth >= 40) {
        nodes[nodeIdx].count = static_cast<std::uint16_t>(indices.size());
        nodes[nodeIdx].leftOrFirst = 0; // unused by the local traversal
        return;
    }

    const float ex = box.max.x - box.min.x;
    const float ey = box.max.y - box.min.y;
    const float ez = box.max.z - box.min.z;
    const int axis = (ex >= ey && ex >= ez) ? 0 : (ey >= ez ? 1 : 2);
    nodes[nodeIdx].axis = static_cast<std::uint8_t>(axis);

    const std::size_t mid = indices.size() / 2;
    std::nth_element(indices.begin(), indices.begin() + static_cast<std::ptrdiff_t>(mid),
                     indices.end(), [&](std::uint32_t a, std::uint32_t b) {
        return ComponentOf(CentroidLocal(tris[a]), axis) <
               ComponentOf(CentroidLocal(tris[b]), axis);
    });

    nodes[nodeIdx].count = 0;
    nodes[nodeIdx].leftOrFirst = static_cast<std::uint32_t>(nodes.size());
    BuildRecursive(tris, indices.subspan(0, mid), nodes, depth + 1);
    BuildRecursive(tris, indices.subspan(mid), nodes, depth + 1);
}

/// Forced-root tree: root split by \p rootPlane (local centroid classify),
/// children built with the same recursive policy for both families.
std::vector<Node> BuildForcedRoot(std::span<const Triangle> tris,
                                  const SplitPlane& rootPlane,
                                  std::vector<std::uint32_t>& scratch) {
    std::vector<Node> nodes;
    nodes.reserve(2 * tris.size() / kLeafSize + 2);

    BoundingBox rootBox{};
    bool seen = false;
    for (const Triangle& t : tris) {
        ExpandBox(rootBox, seen, t.v0);
        ExpandBox(rootBox, seen, t.v1);
        ExpandBox(rootBox, seen, t.v2);
    }

    nodes.push_back(Node{});
    nodes[0].box = rootBox;
    nodes[0].count = 0;
    nodes[0].axis = 0;

    const auto midIt = std::partition(scratch.begin(), scratch.end(),
                                      [&](std::uint32_t i) {
        const Vector3 c = CentroidLocal(tris[i]);
        return Dot3(rootPlane.normal, c) - rootPlane.d >= 0.0f;
    });
    const std::size_t nearCount =
        static_cast<std::size_t>(midIt - scratch.begin());

    nodes[0].leftOrFirst = static_cast<std::uint32_t>(nodes.size());
    BuildRecursive(tris, std::span<std::uint32_t>(scratch.data(), nearCount),
                   nodes, 1);
    BuildRecursive(tris, std::span<std::uint32_t>(scratch.data() + nearCount,
                                                  scratch.size() - nearCount),
                   nodes, 1);
    return nodes;
}

/// Slab test with precomputed reciprocal direction (inf-safe; the ray set is
/// jittered so no direction component is exactly zero).
bool SlabHit(const BoundingBox& b, const Vector3& ro, const Vector3& invDir) {
    float tnear = -1e30f;
    float tfar = 1e30f;
    const float bmin[3] = { b.min.x, b.min.y, b.min.z };
    const float bmax[3] = { b.max.x, b.max.y, b.max.z };
    const float o[3] = { ro.x, ro.y, ro.z };
    const float id[3] = { invDir.x, invDir.y, invDir.z };
    for (int a = 0; a < 3; ++a) {
        float t0 = (bmin[a] - o[a]) * id[a];
        float t1 = (bmax[a] - o[a]) * id[a];
        if (t0 > t1) { const float tmp = t0; t0 = t1; t1 = tmp; }
        if (t0 > tnear) tnear = t0;
        if (t1 < tfar) tfar = t1;
    }
    return tnear <= tfar && tfar >= 0.0f;
}

/// Counted traversal: one box test per visited node (the kernel's convention).
std::uint64_t CountBoxTests(const std::vector<Node>& nodes,
                            std::span<const Ray> rays) {
    std::uint64_t boxTests = 0;
    std::array<std::uint32_t, 64> stack{};
    for (const Ray& ray : rays) {
        const Vector3 invDir{ 1.0f / ray.direction.x,
                              1.0f / ray.direction.y,
                              1.0f / ray.direction.z };
        std::uint32_t sp = 0;
        stack[sp++] = 0;
        while (sp > 0) {
            const Node& node = nodes[stack[--sp]];
            ++boxTests;
            if (!SlabHit(node.box, ray.position, invDir)) continue;
            if (node.count == 0 && sp + 2 <= stack.size()) {
                stack[sp++] = node.leftOrFirst;
                stack[sp++] = node.leftOrFirst + 1;
            }
        }
    }
    return boxTests;
}

} // namespace local_bvh
#endif // !NOSP_VIEW_DEPTH_WITH_REPO_BUILDER

void TestDepthFamilyVsAxisFamily() {
    const std::vector<Triangle> tris = MakeSyntheticMesh(kMeshSeed);
    const std::size_t n = tris.size();
    const BoundingBox box = GeneratorBox();

    // One high-depth-complexity pose: looking straight down the long diagonal
    // of the scene, so depth layering is maximal.
    Camera3D cam{};
    cam.position = { 7.0f, 5.5f, 9.0f };
    cam.target = { 0.0f, 0.0f, 0.0f };
    cam.up = { 0.0f, 1.0f, 0.0f };
    cam.fovy = 60.0f;
    cam.projection = 0;

    const ViewDepthInterval iv =
        nosp::spatial::ComputeViewDepthInterval(cam, box);
    CHECK(!iv.degenerate);

    // Deterministic ray set from the camera through a jittered grid on the
    // box's far hemisphere; jitter keeps every direction component non-zero
    // so the reciprocal-direction slab test stays inf-safe.
    constexpr int kRayGrid = 16; // 256 rays
    std::vector<Ray> rays;
    rays.reserve(static_cast<std::size_t>(kRayGrid * kRayGrid));
    {
        std::mt19937 rrng(9001u);
        std::uniform_real_distribution<float> jx(-1.7f, 1.7f);
        std::uniform_real_distribution<float> jy(-0.8f, 0.8f);
        std::uniform_real_distribution<float> jz(-1.7f, 1.7f);
        for (int gy = 0; gy < kRayGrid; ++gy) {
            for (int gx = 0; gx < kRayGrid; ++gx) {
                const Vector3 target{ jx(rrng), jy(rrng), jz(rrng) };
                Vector3 dir{ target.x - cam.position.x,
                             target.y - cam.position.y,
                             target.z - cam.position.z };
                const float len = Len3(dir);
                dir.x /= len;
                dir.y /= len;
                dir.z /= len;
                Ray r{};
                r.position = cam.position;
                r.direction = dir;
                rays.push_back(r);
            }
        }
    }

#ifdef NOSP_VIEW_DEPTH_WITH_REPO_BUILDER
    // Repo-builder variant (requires SplitConstrainedBuilder.cpp and
    // TraversalKernel.cpp on the target's link line).
    nosp::spatial::BuildConfig cfg;
    nosp::spatial::BuildArena arena;
    arena.Reserve(static_cast<std::uint32_t>(n));

    std::uint64_t bestView = ~0ull;
    float bestViewT = 0.5f;
    for (const float t : nosp::spatial::kViewDepthSweep) {
        const SplitPlane plane = nosp::spatial::BuildViewDepthSplit(iv, t);
        const nosp::spatial::FlatBVH bvh =
            nosp::spatial::SplitConstrainedBuilder::BuildWithSplit(tris, plane, cfg, arena);
        const nosp::spatial::TraversalStats st =
            nosp::spatial::TraceRaySet(bvh, tris, rays);
        if (st.boxTests < bestView) { bestView = st.boxTests; bestViewT = t; }
    }

    std::uint64_t bestAxis = ~0ull;
    int bestAxisIdx = 0;
    float bestAxisT = 0.5f;
    for (int axis = 0; axis < 3; ++axis) {
        for (const float t : nosp::spatial::kViewDepthSweep) {
            const SplitPlane plane = SplitPlane::AxisAligned(axis, box, t);
            const nosp::spatial::FlatBVH bvh =
                nosp::spatial::SplitConstrainedBuilder::BuildWithSplit(tris, plane, cfg, arena);
            const nosp::spatial::TraversalStats st =
                nosp::spatial::TraceRaySet(bvh, tris, rays);
            if (st.boxTests < bestAxis) {
                bestAxis = st.boxTests;
                bestAxisIdx = axis;
                bestAxisT = t;
            }
        }
    }

    CHECK(bestView != ~0ull && bestView > 0u);
    CHECK(bestAxis != ~0ull && bestAxis > 0u);
    const double delta = 100.0 *
        (static_cast<double>(bestAxis) - static_cast<double>(bestView)) /
        static_cast<double>(bestAxis);
    std::printf("depth-vs-axis (BuildWithSplit+TraceRaySet): view-depth root "
                "%llu box tests (t=%.2f) vs axis root %llu (axis=%d t=%.2f), "
                "delta=%.1f%% [informational]\n",
                static_cast<unsigned long long>(bestView), bestViewT,
                static_cast<unsigned long long>(bestAxis), bestAxisIdx,
                bestAxisT, delta);
#else
    // Test-local variant: same quantity, measured on a local forced-root BVH.
    std::vector<std::uint32_t> scratch(n);

    std::uint64_t bestView = ~0ull;
    float bestViewT = 0.5f;
    for (const float t : nosp::spatial::kViewDepthSweep) {
        const SplitPlane plane = nosp::spatial::BuildViewDepthSplit(iv, t);
        ResetIdentity(scratch);
        const std::vector<local_bvh::Node> nodes =
            local_bvh::BuildForcedRoot(tris, plane, scratch);
        const std::uint64_t bt = local_bvh::CountBoxTests(nodes, rays);
        if (bt < bestView) { bestView = bt; bestViewT = t; }
    }

    std::uint64_t bestAxis = ~0ull;
    int bestAxisIdx = 0;
    float bestAxisT = 0.5f;
    for (int axis = 0; axis < 3; ++axis) {
        for (const float t : nosp::spatial::kViewDepthSweep) {
            const SplitPlane plane = SplitPlane::AxisAligned(axis, box, t);
            ResetIdentity(scratch);
            const std::vector<local_bvh::Node> nodes =
                local_bvh::BuildForcedRoot(tris, plane, scratch);
            const std::uint64_t bt = local_bvh::CountBoxTests(nodes, rays);
            if (bt < bestAxis) {
                bestAxis = bt;
                bestAxisIdx = axis;
                bestAxisT = t;
            }
        }
    }

    CHECK(bestView != ~0ull && bestView > 0u);
    CHECK(bestAxis != ~0ull && bestAxis > 0u);
    const double delta = 100.0 *
        (static_cast<double>(bestAxis) - static_cast<double>(bestView)) /
        static_cast<double>(bestAxis);
    std::printf("depth-vs-axis (test-local forced root): view-depth root %llu "
                "box tests (t=%.2f) vs axis root %llu (axis=%d t=%.2f), "
                "delta=%.1f%% [informational]\n",
                static_cast<unsigned long long>(bestView), bestViewT,
                static_cast<unsigned long long>(bestAxis), bestAxisIdx,
                bestAxisT, delta);
#endif
}

} // namespace

int main() {
    TestDepthIntervalMath();
    TestDegenerateHandling();
    TestConservationContainmentDeterminism();
    TestTrajectoryFamilyParity();
    TestZeroAllocation();
    TestDepthFamilyVsAxisFamily();

    if (g_failures == 0) {
        std::printf("PASS: %d checks\n", g_checks);
        return 0;
    }
    std::fprintf(stderr, "FAILED: %d of %d checks\n", g_failures, g_checks);
    return 1;
}
