// Verification suite for the counted 3-D DDA over a uniform grid
// (plan_per_view_structure_selection.md Stage 1 Item 2 / Stage 2 Item 3).
//
// WHAT THIS FILE GATES
//
//   * grid_dda_counts_fixture — exact box/triangle counts on a 4x4x4 grid: one
//     bounds test plus one test per visited cell, and a triangle spanning three
//     cells on the ray path is tested exactly once (per-ray mailbox).
//   * early_exit — a hit inside the first cell stops the walk there.
//   * oracle_parity_bunny — the closest hit equals a brute-force closest hit over
//     every triangle (detail::TriIntersect), at DefaultGridCellSize,
//     CbrtGridCellSize and half the default, on the Stanford Bunny.
//   * cell_size_parity — DefaultGridCellSize == BackendGridCellSize, bit-equal,
//     on the bunny and on small synthetic sets (including degenerate and NaN).
//   * cell_membership — every grid cell lists exactly the triangles whose boxes
//     overlap it, ascending.
//   * mailbox_wrap — the stamp wrap clears the mailbox and gives the fresh result.
//   * trace_no_alloc — a trace after Reserve allocates nothing.
//   * count_false_same_hit — Count=false returns the same hit with zero counters.
//
// STYLE. Same as tests/spatial/test_counted_tree.cpp: a plain CHECK macro counting
// into g_failures, and main returning non-zero when anything failed.

#include "../NoAllocTestHarness.hpp"

#include "nosp/render/MeshAsset.hpp"
#include "nosp/spatial/GridDdaTraversal.hpp"
#include "nosp/spatial/SpatialIndex.hpp"
#include "nosp/spatial/TraversalKernel.hpp"

#include <algorithm>
#include <bit>
#include <chrono>
#include <cmath>
#include <cstddef>
#include <cstdint>
#include <cstdio>
#include <limits>
#include <span>
#include <vector>

using nosp::spatial::BackendGridCellSize;
using nosp::spatial::BuildCountedGrid;
using nosp::spatial::CbrtGridCellSize;
using nosp::spatial::CountedGrid;
using nosp::spatial::DefaultGridCellSize;
using nosp::spatial::ExportResult;
using nosp::spatial::GridScratch;
using nosp::spatial::RayHit;
using nosp::spatial::TraversalStats;
using nosp::spatial::TraverseCountedGrid;
using nosp::spatial::Triangle;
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

// ---------------------------------------------------------------------------
// Small deterministic helpers
// ---------------------------------------------------------------------------

/// Bitwise float equality: the parity contracts here are exact.
[[nodiscard]] bool BitEqual(float a, float b) noexcept {
    return std::bit_cast<std::uint32_t>(a) == std::bit_cast<std::uint32_t>(b);
}

[[nodiscard]] Vector3 V3(float x, float y, float z) noexcept { return Vector3{ x, y, z }; }

[[nodiscard]] Vector3 Cross(const Vector3& a, const Vector3& b) noexcept {
    return V3(a.y * b.z - a.z * b.y, a.z * b.x - a.x * b.z, a.x * b.y - a.y * b.x);
}

[[nodiscard]] Vector3 Unit(const Vector3& v) noexcept {
    const float len = std::sqrt(v.x * v.x + v.y * v.y + v.z * v.z);
    if (!(len > 1e-20f)) return V3(0.0f, 0.0f, 0.0f);
    return V3(v.x / len, v.y / len, v.z / len);
}

[[nodiscard]] Ray MakeRay(const Vector3& position, const Vector3& direction) noexcept {
    Ray ray{};
    ray.position = position;
    ray.direction = direction;
    return ray;
}

/// Per-axis access, so the box and cell arithmetic can loop over axes.
[[nodiscard]] float Comp(const Vector3& v, int axis) noexcept {
    return (axis == 0) ? v.x : ((axis == 1) ? v.y : v.z);
}

[[nodiscard]] float LoOf(const BoundingBox& b, int axis) noexcept {
    return std::min(Comp(b.min, axis), Comp(b.max, axis));
}

[[nodiscard]] float HiOf(const BoundingBox& b, int axis) noexcept {
    return std::max(Comp(b.min, axis), Comp(b.max, axis));
}

[[nodiscard]] BoundingBox TriBox(const Triangle& t) noexcept {
    BoundingBox b{};
    b.min = V3(std::min({ t.v0.x, t.v1.x, t.v2.x }),
               std::min({ t.v0.y, t.v1.y, t.v2.y }),
               std::min({ t.v0.z, t.v1.z, t.v2.z }));
    b.max = V3(std::max({ t.v0.x, t.v1.x, t.v2.x }),
               std::max({ t.v0.y, t.v1.y, t.v2.y }),
               std::max({ t.v0.z, t.v1.z, t.v2.z }));
    return b;
}

/// Brute-force closest hit over every triangle, with the kernel's own predicate.
[[nodiscard]] RayHit BruteClosest(std::span<const Triangle> tris, const Ray& ray) noexcept {
    RayHit best;
    for (std::size_t i = 0; i < tris.size(); ++i) {
        const float t = nosp::spatial::detail::TriIntersect(tris[i], ray);
        if (t >= 0.0f && (best.t < 0.0f || t < best.t)) {
            best.t = t;
            best.prim = static_cast<std::uint32_t>(i);
        }
    }
    return best;
}

/// Same closest hit: both miss, or the same primitive, or the same t (ties on a
/// shared edge may pick either triangle), within 1e-6 relative.
[[nodiscard]] bool SameClosest(const RayHit& grid, const RayHit& brute) noexcept {
    if (grid.t < 0.0f || brute.t < 0.0f) return (grid.t < 0.0f) == (brute.t < 0.0f);
    if (grid.prim == brute.prim) return true;
    return std::fabs(grid.t - brute.t) <= 1e-6f * std::max(1.0f, std::fabs(brute.t));
}

struct SplitMix64 {
    std::uint64_t state = 0;

    explicit SplitMix64(std::uint64_t seed) noexcept : state(seed) {}

    [[nodiscard]] std::uint64_t Next() noexcept {
        state += 0x9E3779B97F4A7C15ull;
        std::uint64_t z = state;
        z = (z ^ (z >> 30)) * 0xBF58476D1CE4E5B9ull;
        z = (z ^ (z >> 27)) * 0x94D049BB133111EBull;
        return z ^ (z >> 31);
    }

    /// Uniform in [0, 1): 24 mantissa bits, exactly representable in float.
    [[nodiscard]] float NextUnit() noexcept {
        return static_cast<float>(Next() >> 40) * (1.0f / 16777216.0f);
    }
};

// ---------------------------------------------------------------------------
// Fixtures
// ---------------------------------------------------------------------------

struct Fixture {
    std::vector<BoundingBox> boxes;
    std::vector<Triangle> tris;
};

/// 4x4x4 grid at cellSize 1 over the union [0,4]^3 (anchors at both corners).
///   prim 0: anchor at the min corner, cell (0,0,0).
///   prim 1: anchor at the max corner, cell (3,3,3).
///   prim 2, withFront = false: spans cells x=1..3 at (y,z)=(2,2), lies in the
///           plane y = 2.2, so the ray at y = z = 2.5 misses it (parallel).
///   prim 2, withFront = true: a triangle in plane x = 0.5 inside cell (0,2,2),
///           hit by the ray at t = 1.5.
[[nodiscard]] Fixture MakeFixture(bool withFront) {
    Fixture f;
    f.boxes.push_back(BoundingBox{ V3(0.0f, 0.0f, 0.0f), V3(0.5f, 0.5f, 0.5f) });
    f.tris.push_back(Triangle{ V3(0.05f, 0.05f, 0.05f), V3(0.45f, 0.05f, 0.05f),
                               V3(0.05f, 0.45f, 0.45f) });

    f.boxes.push_back(BoundingBox{ V3(3.5f, 3.5f, 3.5f), V3(4.0f, 4.0f, 4.0f) });
    f.tris.push_back(Triangle{ V3(3.55f, 3.55f, 3.55f), V3(3.95f, 3.55f, 3.55f),
                               V3(3.55f, 3.95f, 3.95f) });

    if (withFront) {
        f.boxes.push_back(BoundingBox{ V3(0.5f, 2.2f, 2.2f), V3(0.5f, 2.8f, 2.8f) });
        f.tris.push_back(Triangle{ V3(0.5f, 2.2f, 2.2f), V3(0.5f, 2.8f, 2.2f),
                                   V3(0.5f, 2.5f, 2.8f) });
    } else {
        f.boxes.push_back(BoundingBox{ V3(1.2f, 2.2f, 2.2f), V3(3.8f, 2.2f, 2.8f) });
        f.tris.push_back(Triangle{ V3(1.2f, 2.2f, 2.2f), V3(3.8f, 2.2f, 2.2f),
                                   V3(2.5f, 2.2f, 2.8f) });
    }
    return f;
}

/// The ray along +x through the middle row, from outside the grid.
[[nodiscard]] Ray MiddleRowRay() noexcept {
    return MakeRay(V3(-1.0f, 2.5f, 2.5f), V3(1.0f, 0.0f, 0.0f));
}

/// A mixed ray set for the fixture grid: the middle-row ray first, then a fan of
/// +x rays through every (y,z) row, oblique rays with all components non-zero,
/// a ray starting inside the grid, and a reversed-x ray.
[[nodiscard]] std::vector<Ray> FixtureRays() {
    std::vector<Ray> rays;
    rays.push_back(MiddleRowRay());
    for (int j = 0; j < 8; ++j) {
        for (int k = 0; k < 8; ++k) {
            const float y = 0.25f + 0.5f * static_cast<float>(j);
            const float z = 0.25f + 0.5f * static_cast<float>(k);
            rays.push_back(MakeRay(V3(-1.0f, y, z), V3(1.0f, 0.0f, 0.0f)));
        }
    }
    rays.push_back(MakeRay(V3(-1.0f, -1.0f, -1.0f), Unit(V3(1.0f, 1.0f, 1.0f))));
    rays.push_back(MakeRay(V3(2.0f, 2.0f, 2.0f), Unit(V3(0.3f, -0.7f, 0.5f))));
    rays.push_back(MakeRay(V3(-1.0f, 3.2f, 0.7f), Unit(V3(1.0f, -0.2f, 0.1f))));
    rays.push_back(MakeRay(V3(4.5f, 0.3f, 0.9f), V3(-1.0f, 0.0f, 0.0f)));
    return rays;
}

// ---------------------------------------------------------------------------
// Stanford Bunny (shared across tests, loaded once)
// ---------------------------------------------------------------------------

struct BunnyData {
    std::vector<Triangle> tris;
    std::vector<BoundingBox> boxes;
    BoundingBox bounds{};
    bool ok = false;
};

[[nodiscard]] BunnyData LoadBunny() {
    BunnyData d;
    const nosp::render::MeshLoadResult loaded = nosp::render::LoadBunnyMesh();
    if (!loaded.ok || loaded.mesh.triangles.empty()) {
        std::fprintf(stderr,
                     "FATAL: could not load the Stanford Bunny (%s).\n"
                     "       Run scripts/setup_dependencies.ps1 to fetch it.\n",
                     nosp::render::kBunnyAssetRelativePath);
        return d;
    }
    d.tris = loaded.mesh.triangles;
    if (d.tris.size() != static_cast<std::size_t>(nosp::render::kBunnyTriangleCount)) {
        std::fprintf(stderr, "FATAL: bunny has %zu triangles, expected %u.\n",
                     d.tris.size(), nosp::render::kBunnyTriangleCount);
        return d;
    }

    d.boxes.reserve(d.tris.size());
    float lo[3] = { std::numeric_limits<float>::infinity(),
                    std::numeric_limits<float>::infinity(),
                    std::numeric_limits<float>::infinity() };
    float hi[3] = { -std::numeric_limits<float>::infinity(),
                    -std::numeric_limits<float>::infinity(),
                    -std::numeric_limits<float>::infinity() };
    for (const Triangle& t : d.tris) {
        const BoundingBox b = TriBox(t);
        d.boxes.push_back(b);
        for (int a = 0; a < 3; ++a) {
            lo[a] = std::min(lo[a], LoOf(b, a));
            hi[a] = std::max(hi[a], HiOf(b, a));
        }
    }
    d.bounds = BoundingBox{ V3(lo[0], lo[1], lo[2]), V3(hi[0], hi[1], hi[2]) };
    d.ok = true;
    return d;
}

[[nodiscard]] const BunnyData& GetBunny() {
    static const BunnyData bunny = LoadBunny();
    return bunny;
}

/// Deterministic view rays over the object: \p views golden-angle directions on
/// the sphere, each an orthographic \p side x \p side pixel grid on a plane just
/// outside the bounds, firing along -dir.
[[nodiscard]] std::vector<Ray> BuildViewRays(const BoundingBox& bounds, int views, int side) {
    const Vector3 c = V3(0.5f * (bounds.min.x + bounds.max.x),
                         0.5f * (bounds.min.y + bounds.max.y),
                         0.5f * (bounds.min.z + bounds.max.z));
    const float ex = bounds.max.x - bounds.min.x;
    const float ey = bounds.max.y - bounds.min.y;
    const float ez = bounds.max.z - bounds.min.z;
    const float radius = 0.5f * std::sqrt(ex * ex + ey * ey + ez * ez);
    const float reach = radius * 1.05f;

    constexpr float kGoldenAngle = 2.39996323f;
    std::vector<Ray> rays;
    rays.reserve(static_cast<std::size_t>(views) * static_cast<std::size_t>(side) *
                 static_cast<std::size_t>(side));
    for (int v = 0; v < views; ++v) {
        const float y = 1.0f - 2.0f * (static_cast<float>(v) + 0.5f) / static_cast<float>(views);
        const float r = std::sqrt(std::max(0.0f, 1.0f - y * y));
        const float theta = kGoldenAngle * static_cast<float>(v);
        const Vector3 dir = Unit(V3(r * std::cos(theta), y, r * std::sin(theta)));
        const Vector3 worldUp = (std::fabs(dir.y) > 0.99f) ? V3(0.0f, 0.0f, 1.0f)
                                                           : V3(0.0f, 1.0f, 0.0f);
        const Vector3 right = Unit(Cross(dir, worldUp));
        const Vector3 up = Cross(right, dir);
        const Vector3 base = V3(c.x + dir.x * 2.0f * reach,
                                c.y + dir.y * 2.0f * reach,
                                c.z + dir.z * 2.0f * reach);
        for (int j = 0; j < side; ++j) {
            const float w = (2.0f * (static_cast<float>(j) + 0.5f) / static_cast<float>(side) - 1.0f) * reach;
            for (int i = 0; i < side; ++i) {
                const float u = (2.0f * (static_cast<float>(i) + 0.5f) / static_cast<float>(side) - 1.0f) * reach;
                const Vector3 origin = V3(base.x + right.x * u + up.x * w,
                                          base.y + right.y * u + up.y * w,
                                          base.z + right.z * u + up.z * w);
                rays.push_back(MakeRay(origin, V3(-dir.x, -dir.y, -dir.z)));
            }
        }
    }
    return rays;
}

// ---------------------------------------------------------------------------
// Tests
// ---------------------------------------------------------------------------

void grid_dda_counts_fixture() {
    const Fixture f = MakeFixture(false);
    CountedGrid grid;
    const ExportResult built = BuildCountedGrid(f.boxes, 1.0f, grid);
    CHECK(built.ok());
    CHECK(grid.dims[0] == 4u && grid.dims[1] == 4u && grid.dims[2] == 4u);
    CHECK(grid.primCount == 3u);
    CHECK(grid.bounds.max.x == 4.0f && grid.bounds.max.y == 4.0f && grid.bounds.max.z == 4.0f);

    const std::span<const Triangle> tris(f.tris);
    GridScratch scratch;
    scratch.Reserve(grid);
    CHECK(scratch.IsReservedFor(grid));

    TraversalStats stats;
    const RayHit hit = TraverseCountedGrid<true>(grid, tris, MiddleRowRay(), scratch, &stats);

    CHECK(hit.t < 0.0f);          // the middle-row ray hits nothing
    CHECK(hit.boxTests == 5u);    // grid bounds (1) + four visited cells
    CHECK(hit.triTests == 1u);    // the spanning triangle, once (mailbox)
    CHECK(stats.boxTests == 5u);
    CHECK(stats.triTests == 1u);

    std::printf("  grid_dda_counts_fixture: boxTests=%u triTests=%u\n",
                static_cast<unsigned>(hit.boxTests), static_cast<unsigned>(hit.triTests));
}

void early_exit() {
    const Fixture f = MakeFixture(true);
    CountedGrid grid;
    CHECK(BuildCountedGrid(f.boxes, 1.0f, grid).ok());

    const std::span<const Triangle> tris(f.tris);
    GridScratch scratch;
    scratch.Reserve(grid);

    // The front triangle sits in cell (0,2,2) and is hit at t = 1.5, before that
    // cell's exit at t = 2: the walk must stop after the first cell.
    const RayHit hit = TraverseCountedGrid<true>(grid, tris, MiddleRowRay(), scratch, nullptr);
    CHECK(hit.t >= 0.0f);
    CHECK(hit.prim == 2u);
    CHECK(std::fabs(hit.t - 1.5f) < 1e-5f);
    CHECK(hit.boxTests == 2u); // grid bounds + the first cell only
    CHECK(hit.triTests == 1u);
}

void oracle_parity_bunny() {
    const BunnyData& bunny = GetBunny();
    CHECK(bunny.ok);
    if (!bunny.ok) return;

    const std::span<const BoundingBox> boxes(bunny.boxes);
    const std::span<const Triangle> tris(bunny.tris);

    const float defaultCell = DefaultGridCellSize(boxes);
    const float cbrtCell = CbrtGridCellSize(boxes);
    const float cellSizes[3] = { defaultCell, cbrtCell, 0.5f * defaultCell };

    const std::vector<Ray> rays = BuildViewRays(bunny.bounds, 16, 32);
    std::vector<RayHit> oracle(rays.size());
    std::size_t oracleHits = 0;
    for (std::size_t i = 0; i < rays.size(); ++i) {
        oracle[i] = BruteClosest(tris, rays[i]);
        if (oracle[i].t >= 0.0f) ++oracleHits;
    }
    CHECK(oracleHits > 0u);

    for (const float cell : cellSizes) {
        CountedGrid grid;
        const ExportResult built = BuildCountedGrid(boxes, cell, grid);
        CHECK(built.ok());
        if (!built.ok()) continue;

        GridScratch scratch;
        scratch.Reserve(grid);
        std::size_t mismatches = 0;
        std::size_t gridHits = 0;
        for (std::size_t i = 0; i < rays.size(); ++i) {
            const RayHit got = TraverseCountedGrid<true>(grid, tris, rays[i], scratch, nullptr);
            if (got.t >= 0.0f) ++gridHits;
            if (!SameClosest(got, oracle[i])) ++mismatches;
        }
        CHECK(mismatches == 0u);
        CHECK(gridHits == oracleHits);

        std::printf("  oracle_parity_bunny: cell=%.6f dims=%ux%ux%u rays=%zu hits=%zu mismatches=%zu\n",
                    static_cast<double>(cell), static_cast<unsigned>(grid.dims[0]),
                    static_cast<unsigned>(grid.dims[1]), static_cast<unsigned>(grid.dims[2]),
                    rays.size(), gridHits, mismatches);
    }
}

void ExpectCellSizeParity(std::span<const BoundingBox> boxes) {
    UniformGridIndex index;
    index.Build(boxes);
    const float backend = BackendGridCellSize(index);
    const float expected = DefaultGridCellSize(boxes);
    CHECK(BitEqual(backend, expected));
    CHECK(backend > 0.0f);
}

void cell_size_parity() {
    // Before any Build() the backend reports 0.
    const UniformGridIndex unbuilt;
    CHECK(BitEqual(BackendGridCellSize(unbuilt), 0.0f));

    const BunnyData& bunny = GetBunny();
    CHECK(bunny.ok);
    if (bunny.ok) ExpectCellSizeParity(bunny.boxes);

    const Fixture f = MakeFixture(false);
    ExpectCellSizeParity(f.boxes);

    // Degenerate: every box is a point, so the scene-radius minimum decides.
    const std::vector<BoundingBox> points = {
        BoundingBox{ V3(1.0f, 2.0f, 3.0f), V3(1.0f, 2.0f, 3.0f) },
        BoundingBox{ V3(4.0f, 5.0f, 6.0f), V3(4.0f, 5.0f, 6.0f) },
        BoundingBox{ V3(1.0f, 1.0f, 1.0f), V3(1.0f, 1.0f, 1.0f) },
    };
    ExpectCellSizeParity(points);

    // Unplaceable box (NaN coordinate): the sanitize replay must agree too.
    const float quietNan = std::numeric_limits<float>::quiet_NaN();
    std::vector<BoundingBox> withNan = f.boxes;
    withNan.push_back(BoundingBox{ V3(quietNan, 0.0f, 0.0f), V3(1.0f, 1.0f, 1.0f) });
    ExpectCellSizeParity(withNan);

    // Cube-root rule: eight unit cubes filling [0,2]^3 give volume 8, n = 8.
    std::vector<BoundingBox> cube;
    for (int k = 0; k < 2; ++k) {
        for (int j = 0; j < 2; ++j) {
            for (int i = 0; i < 2; ++i) {
                const float x = static_cast<float>(i);
                const float y = static_cast<float>(j);
                const float z = static_cast<float>(k);
                cube.push_back(BoundingBox{ V3(x, y, z), V3(x + 1.0f, y + 1.0f, z + 1.0f) });
            }
        }
    }
    CHECK(std::fabs(CbrtGridCellSize(cube) - 1.0f) < 1e-6f);
    CHECK(BitEqual(CbrtGridCellSize(std::span<const BoundingBox>{}), 0.0f));
    CHECK(BitEqual(DefaultGridCellSize(std::span<const BoundingBox>{}), 0.0f));
}

/// Every cell's CSR list is ascending, contains every box that overlaps it
/// (closed overlap, per axis), and contains nothing else beyond the documented
/// membership pad (1e-4 of a cell edge; checked with 2e-4 slack).
[[nodiscard]] std::size_t CountMembershipMismatches(const CountedGrid& grid,
                                                    std::span<const BoundingBox> boxes) {
    const std::size_t dx = grid.dims[0];
    const std::size_t dy = grid.dims[1];
    const std::size_t dz = grid.dims[2];
    std::size_t mismatches = 0;
    for (std::size_t c = 0; c < dx * dy * dz; ++c) {
        const std::size_t idx[3] = { c % dx, (c / dx) % dy, c / (dx * dy) };

        float cellLo[3];
        float cellHi[3];
        for (int a = 0; a < 3; ++a) {
            const std::size_t ax = static_cast<std::size_t>(a);
            cellLo[ax] = Comp(grid.bounds.min, a) + static_cast<float>(idx[ax]) * Comp(grid.cell, a);
            cellHi[ax] = cellLo[ax] + Comp(grid.cell, a);
        }

        auto overlapsCell = [&](const BoundingBox& box, float slackFraction) {
            for (int a = 0; a < 3; ++a) {
                const std::size_t ax = static_cast<std::size_t>(a);
                const float slack = slackFraction * Comp(grid.cell, a);
                if (LoOf(box, a) > cellHi[ax] + slack || HiOf(box, a) < cellLo[ax] - slack) return false;
            }
            return true;
        };

        const std::vector<std::uint32_t> actual(grid.cellPrims.begin() + grid.cellStart[c],
                                                grid.cellPrims.begin() + grid.cellStart[c + 1]);
        bool ok = std::is_sorted(actual.begin(), actual.end());
        for (std::size_t i = 0; i < boxes.size(); ++i) {
            const bool listed = std::binary_search(actual.begin(), actual.end(), static_cast<std::uint32_t>(i));
            if (overlapsCell(boxes[i], 0.0f) && !listed) ok = false;   // a real overlap is missing
            if (listed && !overlapsCell(boxes[i], 2.0e-4f)) ok = false; // listed far outside the pad
        }
        if (!ok) ++mismatches;
    }
    return mismatches;
}

void cell_membership() {
    // Fixed set: anchors and the spanning triangle, boxes off the cell faces.
    const Fixture f = MakeFixture(false);
    CountedGrid grid;
    CHECK(BuildCountedGrid(f.boxes, 1.0f, grid).ok());
    const std::size_t fixed = CountMembershipMismatches(grid, f.boxes);
    CHECK(fixed == 0u);

    // Random set in [0,10]^3 on a non-integer cell size.
    SplitMix64 rng(0xC0FFEEull);
    std::vector<BoundingBox> random;
    for (int i = 0; i < 40; ++i) {
        const Vector3 lo = V3(9.0f * rng.NextUnit(), 9.0f * rng.NextUnit(), 9.0f * rng.NextUnit());
        const Vector3 ext = V3(2.5f * rng.NextUnit(), 2.5f * rng.NextUnit(), 2.5f * rng.NextUnit());
        random.push_back(BoundingBox{ lo, V3(lo.x + ext.x, lo.y + ext.y, lo.z + ext.z) });
    }
    CountedGrid randomGrid;
    CHECK(BuildCountedGrid(random, 1.3f, randomGrid).ok());
    const std::size_t randomMismatch = CountMembershipMismatches(randomGrid, random);
    CHECK(randomMismatch == 0u);

    std::printf("  cell_membership: fixed-cells=%u random-cells=%u mismatches=%zu\n",
                static_cast<unsigned>(grid.dims[0] * grid.dims[1] * grid.dims[2]),
                static_cast<unsigned>(randomGrid.dims[0] * randomGrid.dims[1] * randomGrid.dims[2]),
                fixed + randomMismatch);
}

void mailbox_wrap() {
    const Fixture f = MakeFixture(true);
    CountedGrid grid;
    CHECK(BuildCountedGrid(f.boxes, 1.0f, grid).ok());
    const std::span<const Triangle> tris(f.tris);
    const Ray ray = MiddleRowRay();

    GridScratch fresh;
    fresh.Reserve(grid);
    const RayHit reference = TraverseCountedGrid<true>(grid, tris, ray, fresh, nullptr);
    CHECK(reference.t >= 0.0f);

    // Poison the mailbox with the value the wrapped stamp would also take: without
    // the wrap clear, every triangle would look already tested and be skipped.
    GridScratch wrapped;
    wrapped.Reserve(grid);
    std::fill(wrapped.mailbox.begin(), wrapped.mailbox.end(), 1u);
    wrapped.rayStamp = 0xFFFFFFFFu;

    const RayHit got = TraverseCountedGrid<true>(grid, tris, ray, wrapped, nullptr);
    CHECK(BitEqual(got.t, reference.t));
    CHECK(got.prim == reference.prim);
    CHECK(got.boxTests == reference.boxTests);
    CHECK(got.triTests == reference.triTests);
    CHECK(wrapped.rayStamp == 1u);

    // Stamps keep working after the wrap: a later ray matches a fresh scratch.
    const std::vector<Ray> rays = FixtureRays();
    const Ray& later = rays[5];
    GridScratch freshLater;
    freshLater.Reserve(grid);
    const RayHit laterRef = TraverseCountedGrid<true>(grid, tris, later, freshLater, nullptr);
    const RayHit laterGot = TraverseCountedGrid<true>(grid, tris, later, wrapped, nullptr);
    CHECK(BitEqual(laterGot.t, laterRef.t));
    CHECK(laterGot.prim == laterRef.prim);
    CHECK(laterGot.triTests == laterRef.triTests);
    CHECK(laterGot.boxTests == laterRef.boxTests);
}

void TraceAll(const CountedGrid& grid, std::span<const Triangle> tris,
              std::span<const Ray> rays, GridScratch& scratch,
              std::span<RayHit> hits, TraversalStats& stats) noexcept {
    for (std::size_t i = 0; i < rays.size(); ++i) {
        hits[i] = TraverseCountedGrid<true>(grid, tris, rays[i], scratch, &stats);
    }
}

void trace_no_alloc() {
    const Fixture f = MakeFixture(true);
    CountedGrid grid;
    CHECK(BuildCountedGrid(f.boxes, 1.0f, grid).ok());
    const std::span<const Triangle> tris(f.tris);

    GridScratch scratch;
    scratch.Reserve(grid);

    const std::vector<Ray> rays = FixtureRays();
    std::vector<RayHit> hits(rays.size());
    TraversalStats stats;

    nosp::test::WarmUpAllocator();
    nosp::test::ResetAllocCounters();

    NOSP_EXPECT_NO_ALLOC(TraceAll(grid, tris, rays, scratch, hits, stats));

    CHECK(nosp::test::GetFailureCount() == 0);

    // A vacuous trace would be allocation-free too, so the gate only means
    // something if the trace did real work.
    CHECK(hits[0].t >= 0.0f);
    CHECK(stats.boxTests > 0u);
    CHECK(stats.triTests > 0u);
}

void count_false_same_hit() {
    const Fixture f = MakeFixture(true);
    CountedGrid grid;
    CHECK(BuildCountedGrid(f.boxes, 1.0f, grid).ok());
    const std::span<const Triangle> tris(f.tris);

    GridScratch scratch;
    scratch.Reserve(grid);

    std::size_t hitCount = 0;
    for (const Ray& ray : FixtureRays()) {
        const RayHit counted = TraverseCountedGrid<true>(grid, tris, ray, scratch, nullptr);
        TraversalStats stats;
        const RayHit plain = TraverseCountedGrid<false>(grid, tris, ray, scratch, &stats);

        CHECK(BitEqual(plain.t, counted.t));
        CHECK(plain.prim == counted.prim);
        CHECK(plain.boxTests == 0u);
        CHECK(plain.triTests == 0u);
        CHECK(stats.boxTests == 0u);
        CHECK(stats.triTests == 0u);
        CHECK(stats.maxDepth == 0u);
        if (plain.t >= 0.0f) ++hitCount;
    }
    CHECK(hitCount > 0u);
}

} // namespace

int main() {
    std::printf("nosp counted grid DDA verification suite\n");

    const auto start = std::chrono::steady_clock::now();

    grid_dda_counts_fixture();
    early_exit();
    oracle_parity_bunny();
    cell_size_parity();
    cell_membership();
    mailbox_wrap();
    trace_no_alloc();
    count_false_same_hit();

    const double elapsedMs =
        std::chrono::duration<double, std::milli>(std::chrono::steady_clock::now() - start).count();
    const int allocFailures = nosp::test::GetFailureCount();

    std::printf("checks=%d failures=%d alloc-failures=%d total=%.1f ms\n",
                g_checks, g_failures, allocFailures, elapsedMs);

    return (g_failures == 0 && allocFailures == 0) ? 0 : 1;
}
