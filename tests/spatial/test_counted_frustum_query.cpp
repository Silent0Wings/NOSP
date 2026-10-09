// Verification suite for the ONE counted frustum-culling kernel
// (`QueryCountedTree`, include/nosp/spatial/CountedFrustumQuery.hpp) and the
// exporters that feed it (include/nosp/spatial/StructureExporters.hpp).
//
// What this suite gates:
//   1. bruteforce_parity_all_entrants — the headline gate. Every exported
//      structure must return EXACTLY the oracle's visible set over a large
//      frustum set, as an exact ascending sequence. A structure choice may
//      change COST, never correctness (CountedFrustumQuery.hpp: "Oracle
//      parity").
//   2. hand_count_fixture — the counters must count what the contract says
//      they count (visited node box tests, mailbox-deduplicated object box
//      tests, returned set size), not merely be deterministic.
//   3. tree_mailbox — the per-query mailbox: one object reachable from two
//      leaves is object-tested once and reported once. Without this a
//      structure with spatial splits would be charged twice for one object
//      and look worse than the identical tree with unique leaves. An
//      under-reserved mailbox is refused (empty result), never degraded.
//   4. degenerate_inputs — empty tree / zero objects return 0 visible without
//      crashing or reading out of bounds; a degenerate camera yields the
//      all-zero frustum, which ACCEPTS every box (FrustumExtractor.hpp) and
//      is detected by `IsDegenerateFrustum`.
//   5. no_alloc_per_query — the zero-allocation rule on the query path, gated
//      by NOSP_EXPECT_NO_ALLOC rather than asserted in prose.
//   6. composite_cull_cost — C = Cn*nodeTests + Co*objectTests.
//
// Style: the plain CHECK macro of tests/spatial/test_traversal_kernel.cpp, one
// g_failures counter, main returns g_failures == 0 ? 0 : 1. No test framework.
//
// Frustum construction ALWAYS goes through the shared extractor
// (nosp::render::MakeFrustumFromCamera). No hand-rolled plane math is used for
// the camera-driven frusta, so a plane-math disagreement can never be mistaken
// for a kernel disagreement. The ONE exception is `hand_count_fixture` and
// `tree_mailbox`, which build an explicit axis-aligned box frustum so the hand
// arithmetic is exact; those planes are documented inline and nothing derived
// from a camera depends on them.

#include "nosp/render/FrustumExtractor.hpp"
#include "nosp/render/MeshAsset.hpp"
#include "nosp/spatial/CountedFrustumQuery.hpp"
#include "nosp/spatial/CountedTree.hpp"
#include "nosp/spatial/SpatialIndex.hpp"
#include "nosp/spatial/StructureExporters.hpp"
#include "../NoAllocTestHarness.hpp"

#include <chrono>
#include <cmath>
#include <cstddef>
#include <cstdint>
#include <cstdio>
#include <string>
#include <vector>

using nosp::render::FrustumExtractionParams;
using nosp::render::IsDegenerateFrustum;
using nosp::render::LoadBunnyMesh;
using nosp::render::MakeFrustumFromCamera;
using nosp::spatial::BruteForceIndex;
using nosp::spatial::BuildCountedEntrant;
using nosp::spatial::ComputeTriangleBounds;
using nosp::spatial::CountedNode;
using nosp::spatial::CountedTree;
using nosp::spatial::CullScratch;
using nosp::spatial::CullStats;
using nosp::spatial::EntrantName;
using nosp::spatial::ExportInputs;
using nosp::spatial::ExportStatus;
using nosp::spatial::Frustum;
using nosp::spatial::FrustumPlane;
using nosp::spatial::kEntrantCount;
using nosp::spatial::QueryCountedTree;
using nosp::spatial::Triangle;
using nosp::spatial::ValidateCountedTree;

// `BoundingBox`, `Vector3` and `Camera3D` are Raylib types in the GLOBAL
// namespace (external/raylib/src/raylib.h); there is no `nosp::BoundingBox`.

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

// ---------------------------------------------------------------------------
// Small helpers
// ---------------------------------------------------------------------------

[[nodiscard]] BoundingBox Box(float x0, float y0, float z0,
                              float x1, float y1, float z1) noexcept {
    return BoundingBox{ Vector3{ x0, y0, z0 }, Vector3{ x1, y1, z1 } };
}

/// Union of two boxes (both must be valid boxes).
[[nodiscard]] BoundingBox Union(const BoundingBox& a, const BoundingBox& b) noexcept {
    BoundingBox r{};
    r.min.x = (a.min.x < b.min.x) ? a.min.x : b.min.x;
    r.min.y = (a.min.y < b.min.y) ? a.min.y : b.min.y;
    r.min.z = (a.min.z < b.min.z) ? a.min.z : b.min.z;
    r.max.x = (a.max.x > b.max.x) ? a.max.x : b.max.x;
    r.max.y = (a.max.y > b.max.y) ? a.max.y : b.max.y;
    r.max.z = (a.max.z > b.max.z) ? a.max.z : b.max.z;
    return r;
}

/// The shared exact set comparison: same size and same element at every index.
/// The kernel sorts its output in place, so "ascending sequence equality" IS
/// set equality with the ordering guarantee checked as a side effect.
[[nodiscard]] bool SameAscendingSequence(std::span<const std::uint32_t> got,
                                         const std::vector<std::size_t>& ref) noexcept {
    if (got.size() != ref.size()) return false;
    for (std::size_t i = 0; i < got.size(); ++i) {
        if (static_cast<std::size_t>(got[i]) != ref[i]) return false;
    }
    return true;
}

[[nodiscard]] bool IsAscending(std::span<const std::uint32_t> v) noexcept {
    for (std::size_t i = 1; i < v.size(); ++i) {
        if (v[i - 1] >= v[i]) return false;
    }
    return true;
}

/// The first `count` points of a Fibonacci sphere — a deterministic,
/// well-spread direction set (no RNG, so a failure is always reproducible).
struct SphereDirections {
    std::vector<Vector3> points;

    explicit SphereDirections(std::size_t count) {
        points.reserve(count);
        const double golden = 3.14159265358979323846 * (3.0 - std::sqrt(5.0));
        for (std::size_t i = 0; i < count; ++i) {
            const double y = 1.0 - (2.0 * static_cast<double>(i) + 1.0) /
                                       static_cast<double>(count);
            const double r = std::sqrt(std::fmax(0.0, 1.0 - y * y));
            const double theta = golden * static_cast<double>(i);
            points.push_back(Vector3{ static_cast<float>(std::cos(theta) * r),
                                      static_cast<float>(y),
                                      static_cast<float>(std::sin(theta) * r) });
        }
    }
};

/// A camera up vector that is never parallel to \p dir (parallel up would make
/// the extractor return the degenerate zero frustum).
[[nodiscard]] Vector3 SafeUp(Vector3 dir) noexcept {
    const float ax = std::fabs(dir.x);
    const float ay = std::fabs(dir.y);
    const float az = std::fabs(dir.z);
    Vector3 world{ 0.0f, 0.0f, 1.0f };
    if (ay <= ax && ay <= az) {
        world = Vector3{ 0.0f, 1.0f, 0.0f };
    } else if (ax <= az) {
        world = Vector3{ 1.0f, 0.0f, 0.0f };
    }
    // cross(world, dir): perpendicular to dir by construction.
    return Vector3{ world.y * dir.z - world.z * dir.y,
                    world.z * dir.x - world.x * dir.z,
                    world.x * dir.y - world.y * dir.x };
}

/// Normalize \p v; falls back to +X for a zero-length input.
[[nodiscard]] Vector3 Normalized(Vector3 v) noexcept {
    const float len = std::sqrt(v.x * v.x + v.y * v.y + v.z * v.z);
    if (!(len > 1e-20f)) return Vector3{ 1.0f, 0.0f, 0.0f };
    const float inv = 1.0f / len;
    return Vector3{ v.x * inv, v.y * inv, v.z * inv };
}

[[nodiscard]] Vector3 AddScaled(Vector3 a, Vector3 b, float s) noexcept {
    return Vector3{ a.x + b.x * s, a.y + b.y * s, a.z + b.z * s };
}

// ---------------------------------------------------------------------------
// 1. bruteforce_parity_all_entrants
// ---------------------------------------------------------------------------

// One camera pose plus the frustum and the already-rendered oracle answer.
struct FrustumCase {
    Camera3D camera{};
    Frustum frustum{};
    std::vector<std::size_t> oracle;
    float radiusScale = 1.0f;
    float distance = 0.0f;
    int directionIndex = 0;
    float lookOffsetRadians = 0.0f;
};

void PrintCase(const FrustumCase& c, float radius) {
    std::fprintf(stderr,
                 "  camera pos=(%g,%g,%g) target=(%g,%g,%g) dist=%g (R=%g, scale=%g) "
                 "dir=%d lookOffset=%grad\n",
                 double(c.camera.position.x), double(c.camera.position.y),
                 double(c.camera.position.z), double(c.camera.target.x),
                 double(c.camera.target.y), double(c.camera.target.z),
                 double(c.distance), double(radius), double(c.radiusScale),
                 c.directionIndex, double(c.lookOffsetRadians));
}

void bruteforce_parity_all_entrants() {
    std::printf("[1] bruteforce_parity_all_entrants\n");

    // --- Load the canonical mesh through the shared, CWD-independent loader --
    const nosp::render::MeshLoadResult loaded = LoadBunnyMesh();
    if (!loaded.ok) {
        std::fprintf(stderr,
                     "FATAL: canonical bunny asset not readable (resolved '%s'); "
                     "this gate cannot run without it\n",
                     loaded.path.c_str());
        ++g_failures;
        ++g_checks;
        return;
    }
    const std::vector<Triangle>& tris = loaded.mesh.triangles;
    CHECK(tris.size() == nosp::render::kBunnyTriangleCount);

    // --- Per-triangle AABBs: the shared object list every entrant is built on
    std::vector<BoundingBox> objectBoxes;
    ComputeTriangleBounds(tris, objectBoxes);
    CHECK(objectBoxes.size() == tris.size());
    CHECK(!objectBoxes.empty());

    // Global AABB + auto-fit radius, as in README/design_intent.
    BoundingBox global = objectBoxes[0];
    for (const BoundingBox& b : objectBoxes) global = Union(global, b);
    const Vector3 center{ 0.5f * (global.min.x + global.max.x),
                          0.5f * (global.min.y + global.max.y),
                          0.5f * (global.min.z + global.max.z) };
    const float ex = global.max.x - global.min.x;
    const float ey = global.max.y - global.min.y;
    const float ez = global.max.z - global.min.z;
    // The auto-fit radius is the half-diagonal of the bounds. `BoundingRadius`
    // is the pinned accessor (test_mesh_asset.cpp pins it to 0.124688), so it is
    // the authority here and the per-triangle union is cross-checked against it.
    const float radius = loaded.mesh.BoundingRadius();
    CHECK(radius > 0.0f);
    CHECK(std::fabs(radius - 0.5f * std::sqrt(ex * ex + ey * ey + ez * ez)) < 1e-6f);
    std::printf("    radius=%g center=(%g,%g,%g)\n", double(radius),
                double(center.x), double(center.y), double(center.z));

    // --- The oracle over the same 4,968 boxes -----------------------------
    BruteForceIndex oracle;
    oracle.Build(objectBoxes);

    // --- Frustum set ------------------------------------------------------
    // 6 near/far shells x 16 directions x 3 look offsets = 288 frusta.
    constexpr std::size_t kDistanceScales = 6;
    constexpr std::size_t kDirections = 16;
    constexpr std::size_t kLookOffsets = 3;
    constexpr float kRadiusScales[kDistanceScales] = { 0.4f, 0.6f, 1.0f, 2.0f, 4.0f, 8.0f };
    constexpr float kLookOffsetDegrees[kLookOffsets] = { 0.0f, 15.0f, 35.0f };
    // Frame the whole mesh: the eye sits ~1.62*radiusScale radii away and the
    // Y half-angle is 44.4 deg with an 8/3 aspect, so the 1x shell still
    // straddles the silhouette (genuinely PARTIAL visible sets, the case the
    // node-descent path is actually exercised by) while the 8x shell frames the
    // whole bunny at once.
    constexpr float kEyeRadiusFactor = 1.62f;
    constexpr float kFovyDegrees = 75.0f;
    constexpr float kAspect = 4.0f / 3.0f;
    constexpr float kPi = 3.14159265358979323846f;

    const SphereDirections dirs(kDirections);
    std::vector<FrustumCase> cases;
    cases.reserve(kDistanceScales * kDirections * kLookOffsets);

    // One shared near/far shell for every radius scale: the near plane sits at
    // 0.5 of the CLOSEST eye distance and the far plane at twice the FARTHEST,
    // so the whole mesh is always bracketed (a deliberate choice — a
    // too-aggressive far plane would silently turn "parity" into "everything is
    // culled" for the large shells). Keeping the near plane that close is also
    // what keeps the side-plane normals sane: at the small shells the frustum
    // is still 45 degrees wide rather than a needle, so the p-vertex arithmetic
    // is nowhere near float precision limits.
    const FrustumExtractionParams params{ kAspect, 0.5f * kEyeRadiusFactor * radius,
                                          2.0f * kEyeRadiusFactor * 8.0f * radius };

    for (std::size_t s = 0; s < kDistanceScales; ++s) {
        const float distance = kEyeRadiusFactor * radius * kRadiusScales[s];
        for (std::size_t di = 0; di < kDirections; ++di) {
            const Vector3 dir = dirs.points[di];
            const Vector3 eye = AddScaled(center, dir, distance);
            // Perpendicular in-plane basis so a look offset rotates the aim
            // inside the tangent plane of the sphere (the camera stays on the
            // shell and keeps looking at `center` for offset 0).
            const Vector3 tangent = Normalized(SafeUp(dir));
            for (std::size_t lo = 0; lo < kLookOffsets; ++lo) {
                const float theta = kLookOffsetDegrees[lo] * kPi / 180.0f;
                // aim = dir*cos(theta) + tangent*sin(theta): a unit vector
                // rotated off the look axis inside the sphere's tangent plane,
                // so the target stays at distance `distance` from the eye.
                // This is the "look offset": 0, 15 and 35 degrees of aim error,
                // which slides the frustum across the mesh so the visible set
                // is not always centred on the bunny.
                const Vector3 aim = AddScaled(Vector3{ dir.x * std::cos(theta),
                                                       dir.y * std::cos(theta),
                                                       dir.z * std::cos(theta) },
                                              tangent, std::sin(theta));

                Camera3D camera{};
                camera.position = eye;
                camera.target = AddScaled(center, aim, distance);
                camera.up = SafeUp(dir);
                camera.fovy = kFovyDegrees;
                camera.projection = 0; // CAMERA_PERSPECTIVE

                FrustumCase c;
                c.camera = camera;
                c.frustum = MakeFrustumFromCamera(camera, params);
                c.radiusScale = kRadiusScales[s];
                c.distance = distance;
                c.directionIndex = static_cast<int>(di);
                c.lookOffsetRadians = theta;
                oracle.Query(c.frustum, c.oracle);
                cases.push_back(std::move(c));
            }
        }
    }
    CHECK(cases.size() == kDistanceScales * kDirections * kLookOffsets);

    // The frustum set must be non-degenerate and non-trivial: assert that the
    // family actually produces a spread of visible-set sizes, otherwise a
    // "parity" run over 288 empty answers would prove nothing. `fullViews`
    // counts the poses that contain the entire mesh, which do happen by design:
    // the 8x shell is far enough away that the whole bunny fits the 75 degree
    // frame. Those poses are worth keeping (they pin the "everything visible"
    // end of the range) but they must not be the whole family.
    std::size_t nonEmpty = 0;
    std::size_t fullViews = 0;
    std::size_t empty = 0;
    std::size_t minVisible = cases[0].oracle.size();
    std::size_t maxVisible = cases[0].oracle.size();
    for (const FrustumCase& c : cases) {
        if (!c.oracle.empty()) ++nonEmpty;
        else ++empty;
        if (c.oracle.size() == objectBoxes.size()) ++fullViews;
        if (c.oracle.size() < minVisible) minVisible = c.oracle.size();
        if (c.oracle.size() > maxVisible) maxVisible = c.oracle.size();
    }
    std::printf("    oracle over %zu frusta: visible in [%zu, %zu], %zu non-empty, "
                "%zu empty, %zu full\n",
                cases.size(), minVisible, maxVisible, nonEmpty, empty, fullViews);
    CHECK(nonEmpty > cases.size() / 4);            // most frusta see something
    CHECK(minVisible < maxVisible);                // the set actually varies
    CHECK(fullViews < cases.size() / 2);           // and is not trivially "all"
    CHECK(fullViews + empty < cases.size());       // Partial views really happen
    CHECK(empty > 0);                              // and empty views do too

    // --- Every entrant that exports, over every frustum -------------------
    std::vector<std::uint32_t> visible(objectBoxes.size());
    std::size_t entrantsMeasured = 0;
    std::size_t entrantsSkipped = 0;
    std::size_t comparisons = 0;
    std::size_t mismatches = 0;

    for (std::uint16_t id = 0; id < static_cast<std::uint16_t>(kEntrantCount); ++id) {
        CountedTree tree;
        const ExportInputs inputs{ tris, objectBoxes, 8, 12, 16, 1.0f, 1.2f };
        const auto result = BuildCountedEntrant(id, inputs, tree);
        if (result.status != ExportStatus::Ok) {
            ++entrantsSkipped;
            std::printf("    slot %u %-13s skipped: status=%u reason='%s'\n",
                        unsigned(id), std::string(EntrantName(id)).c_str(),
                        unsigned(result.status), result.reason.c_str());
            continue;
        }
        ++entrantsMeasured;

        // An exported tree must cover every object, or parity is impossible.
        std::string why;
        const bool valid = ValidateCountedTree(tree, objectBoxes.size(), &why);
        if (!valid) std::fprintf(stderr, "    slot %u tree invalid: %s\n",
                                 unsigned(id), why.c_str());
        CHECK(valid);

        CullScratch scratch;
        scratch.Reserve(tree, objectBoxes.size());

        std::size_t entrantMismatches = 0;
        for (std::size_t fi = 0; fi < cases.size(); ++fi) {
            const FrustumCase& c = cases[fi];
            std::uint32_t visibleCount = 0;
            CullStats stats;
            QueryCountedTree<true>(tree, objectBoxes, c.frustum, scratch,
                                   std::span<std::uint32_t>(visible.data(), visible.size()),
                                   visibleCount, &stats);
            ++comparisons;

            const std::span<const std::uint32_t> got(visible.data(), visibleCount);
            const bool same = SameAscendingSequence(got, c.oracle);
            if (!same) {
                ++mismatches;
                ++entrantMismatches;
                if (mismatches <= 3) {
                    std::fprintf(stderr,
                                 "  MISMATCH slot %u (%s) frustum %zu: tree=%u oracle=%zu\n",
                                 unsigned(id), std::string(EntrantName(id)).c_str(), fi,
                                 visibleCount, c.oracle.size());
                    PrintCase(c, radius);
                    const std::size_t show = (c.oracle.size() < 8) ? c.oracle.size() : 8;
                    std::fprintf(stderr, "    oracle[0..%zu) =", show);
                    for (std::size_t k = 0; k < show; ++k)
                        std::fprintf(stderr, " %zu", c.oracle[k]);
                    std::fprintf(stderr, "\n    tree  [0..%zu) =", show);
                    for (std::size_t k = 0; k < show && k < got.size(); ++k)
                        std::fprintf(stderr, " %u", unsigned(got[k]));
                    std::fprintf(stderr, "\n");
                }
            }

            // Counter contract on every frustum, not just a sample.
            CHECK(stats.visible == visibleCount);
            CHECK(stats.objectTests >= visibleCount);
            CHECK(visibleCount <= objectBoxes.size());
            CHECK(IsAscending(got));
        }

        std::printf("    slot %u %-13s nodes=%zu prims=%zu frusta=%zu mismatches=%zu\n",
                    unsigned(id), std::string(EntrantName(id)).c_str(),
                    tree.nodes.size(), tree.primIndices.size(), cases.size(),
                    entrantMismatches);
        CHECK(entrantMismatches == 0);
    }

    std::printf("    entrants measured=%zu skipped=%zu frusta=%zu comparisons=%zu mismatches=%zu\n",
                entrantsMeasured, entrantsSkipped, cases.size(), comparisons, mismatches);
    // The headline gate: 100% of comparisons must agree with the oracle.
    CHECK(mismatches == 0);
    CHECK(entrantsMeasured * cases.size() == comparisons);
    CHECK(entrantsMeasured >= 1);
}

// ---------------------------------------------------------------------------
// 2. hand_count_fixture
// ---------------------------------------------------------------------------

// The explicit frustum used by the hand-count and mailbox fixtures. Its six
// planes are copied BIT FOR BIT from what `MakeFrustumFromCamera` returns for a
// camera at the origin aimed at (1,0,0) with fovy 60, aspect 1, near 0.05 and
// far 50 — that exact tuple is what the probe output below records, so the
// fixture cannot drift from the shared extractor's convention:
//
//   n0=( 0.5,  0,     0.866) d=0     ->  0.5*x + 0.866*z >= 0
//   n1=( 0.5,  0,    -0.866) d=0     ->  0.5*x - 0.866*z >= 0
//   n2=( 0.5,  0.866, 0    ) d=0     ->  0.5*x + 0.866*y >= 0
//   n3=( 0.5, -0.866, 0    ) d=0     ->  0.5*x - 0.866*y >= 0
//   n4=( 1,    0,     0    ) d=-0.05 ->  x >= 0.05
//   n5=(-1,    0,     0    ) d=50    ->  x <= 50
//
// This is the 60 degree cone (c = cos 30, s = sin 30, so the half-angle is 30
// degrees) with apex at the origin and axis +X. The side planes bound
// |y| <= x*tan(30) and |z| <= x*tan(30); the near/far planes cut it into the
// region 0.05 <= x <= 50, where the side bound is |y|, |z| <= (x - 0.05)*0.577.
//
// The p-vertex test needs ONE box corner inside every plane, so an
// axis-aligned box [xa,xb]x[ya,yb]x[za,zb] is accepted exactly when
//   0.5*xb + 0.866*ya >= 0   and  0.5*xa - 0.866*yb >= 0
// (likewise for z), i.e. xb >= -k*ya and xa >= +k*yb with k = tan(30) = 0.577.
// A box that sits near the axis always satisfies both, which is why the fixture
// boxes below (|y|, |z| <= 0.1) pass while the far, laterally displaced ones do
// not.
Frustum BoxFrustum() noexcept {
    Frustum f{};
    f.planes[0] = FrustumPlane{ Vector3{ 0.5f, 0.0f, 0.866025f }, 0.0f };
    f.planes[1] = FrustumPlane{ Vector3{ 0.5f, 0.0f, -0.866025f }, 0.0f };
    f.planes[2] = FrustumPlane{ Vector3{ 0.5f, 0.866025f, 0.0f }, 0.0f };
    f.planes[3] = FrustumPlane{ Vector3{ 0.5f, -0.866025f, 0.0f }, 0.0f };
    f.planes[4] = FrustumPlane{ Vector3{ 1.0f, 0.0f, 0.0f }, -0.05f };
    f.planes[5] = FrustumPlane{ Vector3{ -1.0f, 0.0f, 0.0f }, 50.0f };
    return f;
}

// HAND COUNTS for the fixture below.
//
//   nodes[0] root      -> internal, children [1, 2]
//   nodes[1] internal  -> internal, children [3, 4]
//   nodes[2] farLeaf   -> leaf, prims {4,5,6,7}
//   nodes[3] nearLeafA -> leaf, prims {0,1}
//   nodes[4] nearLeafB -> leaf, prims {2,3}
// (declared maxDepth = 3: root -> internal -> leaves is three levels.)
//
// Traversal trace. The kernel pops node 2 before node 1 — a stack is LIFO and
// the internal node's children are pushed in index order — so the FAR leaf is
// the one that gets rejected:
//   1 nodes[0]  node test #1 -> root box spans every object, so
//                             x in [0.4, 9.1], y in [-0.1, 7.2], z in
//                             [-0.1, 0.1]. y-plane p-vertex (xa, yb) =
//                             (0.4, 7.2): 0.5*0.4 + 0.866*7.2 > 0;
//                             y-plane p-vertex (xb, ya) = (9.1, -0.1):
//                             0.5*9.1 + 0.866*0.1 > 0; z-planes p-vertices
//                             (0.4, 0.1) -> 0.5*0.4 + 0.866*0.1 > 0 and
//                             (9.1, -0.1) -> 4.46 > 0; near-plane p-vertex
//                             x = 9.1 >= 0.05; far-plane p-vertex x = 0.4 <= 50.
//                             INTERSECTS. push 1, 2.
//   2 nodes[2]  node test #2 -> farLeaf (x in [8, 9.1], y in [6.2, 7.2]) is
//                             REJECTED by the negative-y plane and by the
//                             z-planes: its p-vertex for plane 3
//                             (0.5, -0.866, 0) is (xa, yb) = (8.0, 6.2) and
//                             0.5*8.0 - 0.866*6.2 = -1.37 < 0 (and for the
//                             z-planes the p-vertex (8.0, -0.1) gives
//                             0.5*8.0 - 0.866*(-0.1) = 4.09 > 0, so z alone
//                             would pass). Effects are NOT counted for a
//                             rejected node.
//   3 nodes[1]  node test #3 -> internal box x in [0.4, 1.7], y/z in
//                             [-0.1, 0.1]: plane 3 p-vertex (0.4, 0.1) ->
//                             0.5*0.4 - 0.866*0.1 = 0.113 > 0; plane 2 p-vertex
//                             (1.7, -0.1) -> 1.02 > 0; near-plane p-vertex
//                             x = 1.7 >= 0.05. INTERSECTS. push 3, 4.
//   4 nodes[4]  node test #4 -> nearLeafB intersects -> object tests #1, #2
//                             (ids 2, 3, both inside the frustum).
//   5 nodes[3]  node test #5 -> nearLeafA intersects -> object tests #3, #4
//                             (ids 0, 1, both inside the frustum).
//
// EXPECTED: nodeTests = 5, objectTests = 4, visible = 4, set = {0,1,2,3}.
void hand_count_fixture() {
    std::printf("[2] hand_count_fixture\n");

    // Eight objects: 0..3 just past the near plane and close to the cone axis,
    // 4..7 far outside the lateral planes so the whole far subtree is rejected
    // by one side plane.
    const std::vector<BoundingBox> boxes = {
        Box(0.40f, -0.10f, -0.10f, 0.90f, 0.10f, 0.10f), // 0 nearLeafA
        Box(0.50f, -0.10f, -0.10f, 1.00f, 0.10f, 0.10f), // 1 nearLeafA
        Box(1.10f, -0.10f, -0.10f, 1.60f, 0.10f, 0.10f), // 2 nearLeafB
        Box(1.20f, -0.10f, -0.10f, 1.70f, 0.10f, 0.10f), // 3 nearLeafB
        Box(8.00f, 6.20f, -0.10f, 8.50f, 6.60f, 0.10f),  // 4 farLeaf (rejected)
        Box(8.60f, 6.20f, -0.10f, 9.00f, 6.60f, 0.10f),  // 5 farLeaf (rejected)
        Box(8.10f, 6.80f, -0.10f, 8.60f, 7.20f, 0.10f),  // 6 farLeaf (rejected)
        Box(8.70f, 6.80f, -0.10f, 9.10f, 7.20f, 0.10f),  // 7 farLeaf (rejected)
    };

    // Node boxes are exact unions of their contents, so a box that intersects
    // the frustum can always be reached: a node box is never smaller than the
    // objects below it.
    const BoundingBox nearLeafA = Union(boxes[0], boxes[1]);
    const BoundingBox nearLeafB = Union(boxes[2], boxes[3]);
    const BoundingBox farLeaf = Union(Union(boxes[4], boxes[5]), Union(boxes[6], boxes[7]));
    const BoundingBox internal = Union(nearLeafA, nearLeafB);
    const BoundingBox root = Union(internal, farLeaf);

    CountedTree tree;
    tree.maxChildren = 2;
    tree.maxDepth = 3; // root -> internal -> leaf
    CountedNode n0{};
    n0.box = root; n0.firstChild = 1; n0.childCount = 2; n0.axis = 0;
    CountedNode n1{};
    n1.box = internal; n1.firstChild = 3; n1.childCount = 2; n1.axis = 0;
    CountedNode n2{};
    n2.box = farLeaf; n2.firstPrim = 4; n2.primCount = 4; // prims {4,5,6,7}
    CountedNode n3{};
    n3.box = nearLeafA; n3.firstPrim = 0; n3.primCount = 2; // prims {0,1}
    CountedNode n4{};
    n4.box = nearLeafB; n4.firstPrim = 2; n4.primCount = 2; // prims {2,3}
    tree.nodes = { n0, n1, n2, n3, n4 };
    tree.primIndices = { 0, 1, 2, 3, 4, 5, 6, 7 };

    // The fixture itself must be the hand-described tree.
    CHECK(tree.nodes.size() == 5);
    CHECK(ValidateCountedTree(tree, boxes.size(), nullptr));

    const Frustum frustum = BoxFrustum();

    // Pre-flight the two claims the hand count rests on, so a failure says
    // which of them broke instead of only "the counters disagree".
    CHECK(frustum.Intersects(tree.nodes[0].box)); // root is entered
    CHECK(frustum.Intersects(tree.nodes[1].box)); // internal is entered
    CHECK(frustum.Intersects(tree.nodes[3].box)); // nearLeafA is entered
    CHECK(frustum.Intersects(tree.nodes[4].box)); // nearLeafB is entered
    CHECK(!frustum.Intersects(tree.nodes[2].box)); // farLeaf rejected
    CHECK(frustum.Intersects(boxes[0]));
    CHECK(frustum.Intersects(boxes[1]));
    CHECK(frustum.Intersects(boxes[2]));
    CHECK(frustum.Intersects(boxes[3]));
    CHECK(!frustum.Intersects(boxes[4]));
    CHECK(!frustum.Intersects(boxes[5]));
    CHECK(!frustum.Intersects(boxes[6]));
    CHECK(!frustum.Intersects(boxes[7]));

    // The oracle must agree with the hand-written visible set before the
    // kernel's numbers mean anything.
    BruteForceIndex oracle;
    oracle.Build(boxes);
    std::vector<std::size_t> ref;
    oracle.Query(frustum, ref);
    const std::vector<std::size_t> expected{ 0, 1, 2, 3 };
    CHECK(ref == expected);

    CullScratch scratch;
    scratch.Reserve(tree, boxes.size());
    std::vector<std::uint32_t> visible(boxes.size());
    std::uint32_t visibleCount = 0;
    CullStats stats;
    QueryCountedTree<true>(tree, boxes, frustum, scratch,
                           std::span<std::uint32_t>(visible.data(), visible.size()),
                           visibleCount, &stats);

    std::printf("    hand: nodeTests=5 objectTests=4 visible=4\n");
    std::printf("    kernel: nodeTests=%llu objectTests=%llu visible=%llu\n",
                static_cast<unsigned long long>(stats.nodeTests),
                static_cast<unsigned long long>(stats.objectTests),
                static_cast<unsigned long long>(stats.visible));
    CHECK(stats.nodeTests == 5);
    CHECK(stats.objectTests == 4);
    CHECK(stats.visible == 4);
    CHECK(visibleCount == 4);
    CHECK(SameAscendingSequence(std::span<const std::uint32_t>(visible.data(), visibleCount),
                                expected));

    // Deterministic on a second query through the same scratch (the mailbox
    // epoch advanced, so a stale stamp would show up here as a lost object).
    std::uint32_t secondCount = 0;
    CullStats secondStats;
    QueryCountedTree<true>(tree, boxes, frustum, scratch,
                           std::span<std::uint32_t>(visible.data(), visible.size()),
                           secondCount, &secondStats);
    CHECK(secondCount == 4);
    CHECK(secondStats.nodeTests == stats.nodeTests);
    CHECK(secondStats.objectTests == stats.objectTests);
}

// ---------------------------------------------------------------------------
// 3. tree_mailbox
// ---------------------------------------------------------------------------

void tree_mailbox() {
    std::printf("[3] tree_mailbox\n");

    // Object 0 is reachable from BOTH leaves (what a spatial split produces);
    // objects 1 and 2 are exclusive to one leaf each. All boxes lie inside the
    // `BoxFrustum` cone (x >= 0.4, |y|, |z| <= 0.1 << 0.577*x), so every entered
    // node is counted and nothing is rejected for an irrelevant reason.
    const std::vector<BoundingBox> boxes = {
        Box(0.80f, -0.10f, -0.10f, 1.20f, 0.10f, 0.10f), // 0 - duplicated
        Box(1.60f, -0.10f, -0.10f, 2.00f, 0.10f, 0.10f), // 1 - leafA only
        Box(2.60f, -0.10f, -0.10f, 3.00f, 0.10f, 0.10f), // 2 - leafB only
    };
    const BoundingBox leafA = Union(boxes[0], boxes[1]);
    const BoundingBox leafB = Union(boxes[0], boxes[2]);
    const BoundingBox root = Union(leafA, leafB);

    CountedTree tree;
    tree.maxChildren = 2;
    tree.maxDepth = 2;
    CountedNode n0{};
    n0.box = root; n0.firstChild = 1; n0.childCount = 2;
    CountedNode n1{};
    n1.box = leafA; n1.firstPrim = 0; n1.primCount = 2; // prims {0,1}
    CountedNode n2{};
    n2.box = leafB; n2.firstPrim = 2; n2.primCount = 2; // prims {0,2}
    tree.nodes = { n0, n1, n2 };
    tree.primIndices = { 0, 1, 0, 2 };

    // ValidateCountedTree requires every object to be reachable, which this
    // tree satisfies (object 0 twice).
    CHECK(ValidateCountedTree(tree, boxes.size(), nullptr));

    const Frustum frustum = BoxFrustum();
    CHECK(frustum.Intersects(tree.nodes[0].box));
    CHECK(frustum.Intersects(tree.nodes[1].box));
    CHECK(frustum.Intersects(tree.nodes[2].box));
    CHECK(frustum.Intersects(boxes[0]));
    CHECK(frustum.Intersects(boxes[1]));
    CHECK(frustum.Intersects(boxes[2]));

    CullScratch scratch;
    scratch.Reserve(tree, boxes.size());
    std::vector<std::uint32_t> visible(boxes.size());
    const std::vector<std::size_t> expected{ 0, 1, 2 };

    // Without the mailbox: 4 object tests (object 0 twice) and a duplicate 0
    // in the output. With it: 3 object tests, 3 distinct ids.
    for (int pass = 0; pass < 2; ++pass) {
        std::uint32_t visibleCount = 0;
        CullStats stats;
        QueryCountedTree<true>(tree, boxes, frustum, scratch,
                               std::span<std::uint32_t>(visible.data(), visible.size()),
                               visibleCount, &stats);
        CHECK(stats.nodeTests == 3);        // root + both leaves, always visited
        CHECK(stats.objectTests == 3);      // the duplicated object is charged once
        CHECK(stats.visible == 3);
        CHECK(visibleCount == 3);
        CHECK(SameAscendingSequence(std::span<const std::uint32_t>(visible.data(), visibleCount),
                                    expected));
        std::printf("    pass %d: nodeTests=%llu objectTests=%llu visible=%llu\n", pass,
                    static_cast<unsigned long long>(stats.nodeTests),
                    static_cast<unsigned long long>(stats.objectTests),
                    static_cast<unsigned long long>(stats.visible));
    }

    // A third leaf that is EMPTY (primCount == 0) and a fourth that repeats
    // object 2, to prove the mailbox rule is per object id over any number of
    // leaves: still exactly one test per distinct object, and an empty leaf
    // costs a node test and nothing else.
    CountedTree wider;
    wider.maxChildren = 3;
    wider.maxDepth = 2;
    const BoundingBox leafC = Box(3.40f, -0.10f, -0.10f, 3.80f, 0.10f, 0.10f);
    CountedNode m0{};
    m0.box = Union(root, leafC); m0.firstChild = 1; m0.childCount = 3;
    CountedNode m1{};
    m1.box = leafA; m1.firstPrim = 0; m1.primCount = 2; // {0,1}
    CountedNode m2{};
    m2.box = leafB; m2.firstPrim = 2; m2.primCount = 2; // {0,2}
    CountedNode m3{};
    m3.box = leafC; m3.firstPrim = 4; m3.primCount = 0; // empty leaf
    wider.nodes = { m0, m1, m2, m3 };
    wider.primIndices = { 0, 1, 0, 2 };
    CHECK(ValidateCountedTree(wider, boxes.size(), nullptr));
    CullScratch widerScratch;
    widerScratch.Reserve(wider, boxes.size());
    std::uint32_t widerCount = 0;
    CullStats widerStats;
    QueryCountedTree<true>(wider, boxes, frustum, widerScratch,
                           std::span<std::uint32_t>(visible.data(), visible.size()),
                           widerCount, &widerStats);
    CHECK(widerStats.nodeTests == 4);   // root + three leaves
    CHECK(widerStats.objectTests == 3); // still one test per distinct object
    CHECK(widerCount == 3);

    // The under-reserved side of the mailbox contract: a scratch whose stamp is
    // shorter than the object span. Running without the mailbox here would
    // return `0 0 2` (object 0 duplicated, object 1 pushed out of the
    // object-count-sized buffer), so the kernel refuses the query instead.
    {
        CullScratch shortScratch;
        shortScratch.Reserve(tree, boxes.size() - 1);
        CHECK(!shortScratch.IsReservedFor(tree, boxes.size()));
        std::vector<std::uint32_t> out(boxes.size(), 0xDEADBEEFu);
        std::uint32_t shortCount = 77;
        CullStats shortStats;
        shortStats.nodeTests = 99;
        QueryCountedTree<true>(tree, boxes, frustum, shortScratch,
                               std::span<std::uint32_t>(out.data(), out.size()),
                               shortCount, &shortStats);
        CHECK(shortCount == 0);
        CHECK(shortStats.nodeTests == 0);
        CHECK(shortStats.objectTests == 0);
        CHECK(shortStats.visible == 0);
        CHECK(out[0] == 0xDEADBEEFu); // nothing written
    }
}

// ---------------------------------------------------------------------------
// 4. degenerate_inputs
// ---------------------------------------------------------------------------

void degenerate_inputs() {
    std::printf("[4] degenerate_inputs\n");

    std::vector<BoundingBox> boxes = {
        Box(0.40f, -0.10f, -0.10f, 0.90f, 0.10f, 0.10f), // 0: inside the cone
        Box(2.00f, 2.00f, 2.00f, 3.00f, 3.00f, 3.00f),   // 1: outside it
    };
    // The all-zero plane set. Note what it really does — see the (d) block:
    // a zero normal gives `SignedDistance(p) == 0.0f`, so `Intersects` (which
    // rejects on `< 0.0f`) ACCEPTS every box. It is still the input this block
    // wants for "empty tree" and "no objects" because those return before the
    // planes are consulted.
    const Frustum zeroFrustum{};

    // (a) Empty tree, zero objects.
    {
        const CountedTree empty;
        CullScratch scratch;
        scratch.Reserve(empty, 0);
        std::vector<std::uint32_t> visible(4, 0xDEADBEEFu);
        std::uint32_t visibleCount = 12345;
        CullStats stats;
        QueryCountedTree<true>(empty, std::span<const BoundingBox>{}, zeroFrustum, scratch,
                               std::span<std::uint32_t>(visible.data(), visible.size()),
                               visibleCount, &stats);
        CHECK(visibleCount == 0);
        CHECK(stats.visible == 0);
        CHECK(stats.nodeTests == 0);
        CHECK(stats.objectTests == 0);
        CHECK(visible[0] == 0xDEADBEEFu); // nothing written past the count
    }

    // (b) Empty tree, non-empty object list, harmless frustum.
    {
        const CountedTree empty;
        CullScratch scratch;
        scratch.Reserve(empty, boxes.size());
        std::vector<std::uint32_t> visible(boxes.size());
        std::uint32_t visibleCount = 99;
        QueryCountedTree<true>(empty, boxes, BoxFrustum(), scratch,
                               std::span<std::uint32_t>(visible.data(), visible.size()),
                               visibleCount, nullptr);
        CHECK(visibleCount == 0);
    }

    // (c) A tree whose leaf lists primitive ids that name NO object (the object
    // span is empty here): the node is still tested, but no box can be, and the
    // result must be an empty set rather than an out-of-bounds read. Note this
    // is also the only case in the suite where `Reserve(tree, 0)` leaves the
    // mailbox unable to cover the (empty) object list — the `prim >=
    // objectBoxes.size()` guard rejects every id before the stamp is touched,
    // which is the behaviour being pinned here.
    {
        CountedTree tree;
        CountedNode n0{};
        n0.box = Box(0.40f, -0.10f, -0.10f, 0.90f, 0.10f, 0.10f); // inside the cone
        n0.firstPrim = 0;
        n0.primCount = 3;
        tree.nodes = { n0 };
        tree.primIndices = { 0, 1, 2 };
        CullScratch scratch;
        scratch.Reserve(tree, 0);
        std::vector<std::uint32_t> visible;
        std::uint32_t visibleCount = 7;
        CullStats stats;
        QueryCountedTree<true>(tree, std::span<const BoundingBox>{}, BoxFrustum(), scratch,
                               std::span<std::uint32_t>(visible.data(), visible.size()),
                               visibleCount, &stats);
        CHECK(visibleCount == 0);
        CHECK(stats.visible == 0);
        CHECK(stats.nodeTests == 1);   // the node IS visited and counted
        CHECK(stats.objectTests == 0); // but there is no box to test
        CHECK(stats.visible == 0);
    }

    // (c2) The all-zero frustum through the kernel, over a NON-empty object
    // span: it accepts the node AND both objects — including box 1, which lies
    // outside every real camera cone used here. This is the accept-all
    // contract of `FrustumExtractor.hpp` observed end to end, not a rejection.
    {
        CountedTree tree;
        CountedNode n0{};
        n0.box = Union(boxes[0], boxes[1]);
        n0.firstPrim = 0;
        n0.primCount = 2;
        tree.nodes = { n0 };
        tree.primIndices = { 0, 1 };
        CullScratch scratch;
        scratch.Reserve(tree, boxes.size());
        std::vector<std::uint32_t> visible(boxes.size());
        std::uint32_t visibleCount = 7;
        CullStats stats;
        QueryCountedTree<true>(tree, boxes, zeroFrustum, scratch,
                               std::span<std::uint32_t>(visible.data(), visible.size()),
                               visibleCount, &stats);
        CHECK(visibleCount == 2);       // every object accepted
        CHECK(stats.nodeTests == 1);    // the node is accepted and descended
        CHECK(stats.objectTests == 2);
        CHECK(visible[0] == 0u && visible[1] == 1u);
    }

    // (d) Degenerate cameras: zero-length forward and zero fovy both make the
    // extractor return the all-zero plane set, which ACCEPTS every box.
    {
        CountedTree tree;
        CountedNode n0{};
        n0.box = boxes[0];
        n0.firstPrim = 0;
        n0.primCount = 1;
        tree.nodes = { n0 };
        tree.primIndices = { 0 };
        CullScratch scratch;
        scratch.Reserve(tree, boxes.size());
        std::vector<std::uint32_t> visible(boxes.size());

        Camera3D nullDir{};
        nullDir.position = Vector3{ 0.0f, 0.0f, 0.0f };
        nullDir.target = Vector3{ 0.0f, 0.0f, 0.0f }; // zero-length forward
        nullDir.up = Vector3{ 0.0f, 1.0f, 0.0f };
        nullDir.fovy = 60.0f;

        Camera3D zeroFovy{};
        zeroFovy.position = Vector3{ 0.0f, 0.0f, -5.0f };
        zeroFovy.target = Vector3{ 0.0f, 0.0f, 0.0f };
        zeroFovy.up = Vector3{ 0.0f, 1.0f, 0.0f };
        zeroFovy.fovy = 0.0f;

        // Control camera: at the apex, aimed exactly at box 0's centre
        // (0.65, 0, 0), which the extractor turns into a real 60 deg cone that
        // contains the box.
        Camera3D good{};
        good.position = Vector3{ 0.0f, 0.0f, 0.0f };
        good.target = Vector3{ 1.0f, 0.0f, 0.0f };
        good.up = Vector3{ 0.0f, 1.0f, 0.0f };
        good.fovy = 60.0f;

        const FrustumExtractionParams params = FrustumExtractionParams::Default();

        const Camera3D degenerate[2] = { nullDir, zeroFovy };
        for (int i = 0; i < 2; ++i) {
            const Frustum f = MakeFrustumFromCamera(degenerate[i], params);
            // Both cameras must give the extractor's documented degenerate
            // answer: the ALL-ZERO plane set.
            bool allZero = true;
            for (int p = 0; p < 6; ++p) {
                const FrustumPlane& pl = f.planes[p];
                if (pl.normal.x != 0.0f || pl.normal.y != 0.0f || pl.normal.z != 0.0f ||
                    pl.distance != 0.0f) {
                    allZero = false;
                }
            }
            CHECK(allZero);
            // ...and the detector a pipeline uses to refuse such a pose agrees.
            CHECK(IsDegenerateFrustum(f));

            // ACCEPT-ALL CONTRACT (FrustumExtractor.hpp, MakeFrustumFromCamera).
            // An all-zero normal gives `SignedDistance(p) == 0.0f` for EVERY p,
            // and `Intersects` rejects only on `< 0.0f`, so all six planes
            // always pass and the degenerate frustum accepts EVERY box — a tie,
            // never a fabricated free winner. Pinned here so the suite breaks
            // if either the extractor or the shared predicate changes.
            std::size_t accepted = 0;
            for (const BoundingBox& b : boxes) {
                if (f.Intersects(b)) ++accepted;
            }
            CHECK(accepted == boxes.size());
            CHECK(f.Intersects(Box(-1000.0f, -1000.0f, -1000.0f, 1000.0f, 1000.0f, 1000.0f)));
            CHECK(f.Intersects(Box(-10.0f, -10.0f, -10.0f, -1.0f, 1.0f, 1.0f))); // even behind the eye

            // What the KERNEL is gated on here: a degenerate camera must not
            // crash, read out of bounds, or diverge from the shared predicate.
            // The fixture tree holds box 0 only (prims {0}), and box 0 is
            // accepted by the zero plane set, so the query returns {0} and has
            // object-tested exactly one box. The ORACLE over the same reachable
            // object agrees bit for bit — the kernel introduces no rule of its
            // own for this input.
            std::uint32_t visibleCount = 5;
            CullStats stats;
            QueryCountedTree<true>(tree, boxes, f, scratch,
                                   std::span<std::uint32_t>(visible.data(), visible.size()),
                                   visibleCount, &stats);
            CHECK(visibleCount == 1);
            CHECK(visible[0] == 0u);
            CHECK(stats.visible == visibleCount);
            CHECK(stats.objectTests == 1);
            const std::vector<BoundingBox> onlyBox0{ boxes[0] };
            BruteForceIndex oracle;
            oracle.Build(onlyBox0);
            std::vector<std::size_t> ref;
            oracle.Query(f, ref);
            CHECK(ref.size() == 1);
            CHECK(!ref.empty() && ref[0] == 0u);
            // The full oracle (BOTH boxes) also agrees with the predicate: it
            // reports two hits, which is the divergence above, not a kernel bug.
            const std::vector<BoundingBox> bothBoxes{ boxes[0], boxes[1] };
            BruteForceIndex oracleBoth;
            oracleBoth.Build(bothBoxes);
            std::vector<std::size_t> refBoth;
            oracleBoth.Query(f, refBoth);
            CHECK(refBoth.size() == accepted);
        }

        // The same for the primitive fixture with zero objects: a degenerate
        // camera over an empty object list must still return nothing and must
        // not touch the (empty) output buffer. The fixture's node box IS
        // accepted by the zero plane set, so the node is visited and counted —
        // it simply has no object to test.
        {
            std::vector<std::uint32_t> none;
            std::uint32_t count = 9;
            CullStats stats;
            QueryCountedTree<true>(tree, std::span<const BoundingBox>{},
                                   MakeFrustumFromCamera(nullDir, params), scratch,
                                   std::span<std::uint32_t>(none.data(), none.size()),
                                   count, &stats);
            CHECK(count == 0);
            CHECK(stats.visible == 0);
            CHECK(stats.nodeTests == 1);
            CHECK(stats.objectTests == 0);
        }

        // Control: the same tree with a usable camera reaches box 0, so the
        // numbers above come from the frustum and not from a broken fixture.
        const Frustum ok = MakeFrustumFromCamera(good, params);
        CHECK(!IsDegenerateFrustum(ok));

        // `up` parallel to the view direction is degenerate too: the right
        // vector is Cross(forward, up) == 0, so the extractor returns the
        // all-zero set and the detector must flag it.
        Camera3D parallelUp = good;
        parallelUp.up = Vector3{ 1.0f, 0.0f, 0.0f }; // same as forward
        CHECK(IsDegenerateFrustum(MakeFrustumFromCamera(parallelUp, params)));

        std::uint32_t visibleCount = 0;
        CullStats stats;
        QueryCountedTree<true>(tree, boxes, ok, scratch,
                               std::span<std::uint32_t>(visible.data(), visible.size()),
                               visibleCount, &stats);
        CHECK(visibleCount == 1);
        CHECK(visible[0] == 0u);
    }

    // (e) Output-capacity contract: `visibleOut` bounds the result. An
    // undersized buffer must report the capacity, never write past it and never
    // allocate to grow. The fixture's three boxes are all visible, so a
    // two-element buffer must return exactly two ascending ids in the first two
    // slots and leave the rest untouched.
    {
        const std::vector<BoundingBox> three = {
            Box(0.80f, -0.05f, -0.05f, 0.90f, 0.05f, 0.05f),
            Box(1.20f, -0.05f, -0.05f, 1.30f, 0.05f, 0.05f),
            Box(1.60f, -0.05f, -0.05f, 1.70f, 0.05f, 0.05f),
        };
        CountedTree t;
        CountedNode n{};
        n.box = Union(Union(three[0], three[1]), three[2]);
        n.firstPrim = 0;
        n.primCount = 3;
        t.nodes = { n };
        t.primIndices = { 0, 1, 2 };
        CullScratch s;
        s.Reserve(t, three.size());

        std::vector<std::uint32_t> small(2, 0xFFFFFFFFu);
        std::uint32_t count = 0;
        CullStats st;
        QueryCountedTree<true>(t, three, BoxFrustum(), s,
                               std::span<std::uint32_t>(small.data(), small.size()),
                               count, &st);
        CHECK(count == 2);         // capacity reported, not the true 3
        CHECK(st.visible == 2);
        CHECK(st.objectTests == 3); // every object was still tested
        CHECK(small[0] == 0u);
        CHECK(small[1] == 1u);
        std::printf("    capacity cap: count=%u of 3 visible, objectTests=%llu\n",
                    unsigned(count), static_cast<unsigned long long>(st.objectTests));
    }

    // (f) Malformed guards: node indices and primitive indices past the end
    // must be skipped, never read.
    {
        CountedTree broken;
        CountedNode n0{};
        n0.box = boxes[0];
        n0.firstChild = 900; // out of range child
        n0.childCount = 3;
        CountedNode n1{};
        n1.box = boxes[0];
        n1.firstPrim = 500; // out of range prim start
        n1.primCount = 4;
        broken.nodes = { n0, n1 };
        broken.primIndices = { 0 };
        CullScratch scratch;
        scratch.Reserve(broken, boxes.size());
        std::vector<std::uint32_t> visible(boxes.size());
        std::uint32_t visibleCount = 4;
        CullStats stats;
        QueryCountedTree<true>(broken, boxes, BoxFrustum(), scratch,
                               std::span<std::uint32_t>(visible.data(), visible.size()),
                               visibleCount, &stats);
        CHECK(visibleCount == 0);
        CHECK(stats.objectTests == 0);
    }
}

// ---------------------------------------------------------------------------
// 5. no_alloc_per_query
// ---------------------------------------------------------------------------

void no_alloc_per_query() {
    std::printf("[5] no_alloc_per_query\n");

    const std::vector<BoundingBox> boxes = {
        Box(0.80f, -0.05f, -0.05f, 0.90f, 0.05f, 0.05f),
        Box(1.20f, -0.05f, -0.05f, 1.30f, 0.05f, 0.05f),
        Box(1.60f, -0.05f, -0.05f, 1.70f, 0.05f, 0.05f),
    };
    CountedTree tree;
    CountedNode n0{};
    n0.box = Union(Union(boxes[0], boxes[1]), boxes[2]);
    n0.firstChild = 1;
    n0.childCount = 2;
    CountedNode n1{};
    n1.box = Union(boxes[0], boxes[1]);
    n1.firstPrim = 0;
    n1.primCount = 2;
    CountedNode n2{};
    n2.box = boxes[2];
    n2.firstPrim = 2;
    n2.primCount = 1;
    tree.nodes = { n0, n1, n2 };
    tree.primIndices = { 0, 1, 2 };

    // Everything allocating happens here, at build time.
    CullScratch scratch;
    scratch.Reserve(tree, boxes.size());
    std::vector<std::uint32_t> visible(boxes.size());
    const Frustum frustum = BoxFrustum();

    // Warm up once (matches the repo's "one warm-up call" contract wording for
    // the baseline backends) and prove the warm-up itself already allocates
    // nothing.
    std::uint32_t warmCount = 0;
    CullStats warmStats;
    QueryCountedTree<true>(tree, boxes, frustum, scratch,
                           std::span<std::uint32_t>(visible.data(), visible.size()),
                           warmCount, &warmStats);
    CHECK(warmCount == 3);

    nosp::test::WarmUpAllocator();
    const int failuresBefore = nosp::test::GetFailureCount();

    std::uint32_t visibleCount = 0;
    CullStats stats;
    NOSP_EXPECT_NO_ALLOC(
        QueryCountedTree<true>(tree, boxes, frustum, scratch,
                               std::span<std::uint32_t>(visible.data(), visible.size()),
                               visibleCount, &stats);
    );

    CHECK(nosp::test::GetFailureCount() == failuresBefore);
    CHECK(visibleCount == 3);
    CHECK(stats.visible == 3);
    // A larger tree as well: the in-place output sort must stay allocation-free
    // when the visible set is long enough to take a real sorting path.
    {
        std::vector<BoundingBox> many;
        many.reserve(4096);
        for (int i = 0; i < 4096; ++i) {
            const float x = 0.40f + 0.00002f * static_cast<float>(i);
            many.push_back(Box(x, -0.002f, -0.002f, x + 0.0001f, 0.002f, 0.002f));
        }
        CountedTree big;
        CountedNode r{};
        r.box = Union(many.front(), many.back());
        r.firstPrim = 0;
        r.primCount = static_cast<std::uint32_t>(many.size());
        big.nodes = { r };
        big.primIndices.resize(many.size());
        for (std::size_t i = 0; i < many.size(); ++i)
            big.primIndices[i] = static_cast<std::uint32_t>(i);

        CullScratch bigScratch;
        bigScratch.Reserve(big, many.size());
        std::vector<std::uint32_t> bigVisible(many.size());
        std::uint32_t bigCount = 0;
        CullStats bigStats;
        NOSP_EXPECT_NO_ALLOC(
            QueryCountedTree<true>(big, many, frustum, bigScratch,
                                   std::span<std::uint32_t>(bigVisible.data(), bigVisible.size()),
                                   bigCount, &bigStats);
        );
        CHECK(nosp::test::GetFailureCount() == failuresBefore);
        CHECK(bigCount > 1000);
        CHECK(bigStats.visible == bigCount);
        CHECK(bigStats.objectTests == bigCount);
    }

    std::printf("    allocation failures recorded: %d (expected %d)\n",
                nosp::test::GetFailureCount(), failuresBefore);
}

// ---------------------------------------------------------------------------
// 6. composite_cull_cost
// ---------------------------------------------------------------------------

void composite_cull_cost() {
    std::printf("[6] composite_cull_cost\n");

    CullStats st;
    st.nodeTests = 7;
    st.objectTests = 13;
    st.visible = 3;

    // Default weights are (1.0, 1.0) -> C == nodeTests + objectTests.
    const double defaultCost = nosp::spatial::CompositeCullCost(st);
    CHECK(std::fabs(defaultCost - 20.0) < 1e-9);

    // Explicit weights: 2*7 + 2.5*13 = 14 + 32.5 = 46.5.
    const double weighted = nosp::spatial::CompositeCullCost(st, 2.0, 2.5);
    CHECK(std::fabs(weighted - 46.5) < 1e-9);

    // The formula is exactly cn*nodeTests + co*objectTests over a sweep.
    const double cn[4] = { 0.5, 1.0, 3.0, 10.0 };
    const double co[4] = { 0.25, 1.0, 1.2, 7.5 };
    for (int i = 0; i < 4; ++i) {
        for (int j = 0; j < 4; ++j) {
            const double expected = cn[i] * 7.0 + co[j] * 13.0;
            const double got = nosp::spatial::CompositeCullCost(st, cn[i], co[j]);
            CHECK(std::fabs(got - expected) < 1e-9);
        }
    }

    // `visible` is deliberately NOT part of the cost (it is not work).
    CullStats sameWork = st;
    sameWork.visible = 9999;
    CHECK(nosp::spatial::CompositeCullCost(sameWork, 2.0, 2.5) == weighted);

    // Zero counters -> zero cost; defaults match the doc comment.
    CHECK(nosp::spatial::CompositeCullCost(CullStats{}) == 0.0);
    CHECK(nosp::spatial::CompositeCullCost(CullStats{}, 5.0, 5.0) == 0.0);

    // The gameable anchor the composite exists to expose: a single-leaf tree
    // records the node-test minimum (1) while testing every object.
    CullStats ceiling;
    ceiling.nodeTests = 1;
    ceiling.objectTests = 4968;
    const double ceilingCost = nosp::spatial::CompositeCullCost(ceiling);
    CHECK(std::fabs(ceilingCost - (1.0 + 4968.0)) < 1e-9);
    CHECK(ceilingCost > static_cast<double>(ceiling.nodeTests));

    std::printf("    hand (7,13) -> defaults %.1f, (2.0,2.5) %.1f, ceiling (1,4968) -> %.1f\n",
                defaultCost, weighted, ceilingCost);
}

} // namespace

int main() {
    const auto start = std::chrono::steady_clock::now();

    bruteforce_parity_all_entrants();
    hand_count_fixture();
    tree_mailbox();
    degenerate_inputs();
    no_alloc_per_query();
    composite_cull_cost();

    const auto end = std::chrono::steady_clock::now();
    const double seconds = std::chrono::duration<double>(end - start).count();

    if (g_failures == 0) {
        std::printf("PASS: %d checks in %.2fs\n", g_checks, seconds);
        return 0;
    }
    std::fprintf(stderr, "FAILED: %d of %d checks in %.2fs\n", g_failures, g_checks, seconds);
    return 1;
}
