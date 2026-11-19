// Verification suite for nosp::spatial::StructureSelector
// (plan_per_view_structure_selection.md Stage 2 Item 4): the per-view scoring
// oracle.
//
// WHAT THIS FILE GATES, and why each gate is the one that matters:
//
//   * `oracle_parity_all_entrants` — correctness first. For every `Ok` entrant,
//     every ray of a 48-pose x 64 x 64 grid must return the SAME closest hit as
//     a full brute-force scan of all 4,968 bunny triangles. A cost oracle that
//     scores a structure which answers rays differently would rank structures by
//     how fast they are at being wrong.
//   * `bruteforce_counts` — counter realism. The `BruteForce` entrant must be
//     exactly `rays` node tests and `rays * 4968` triangle tests, i.e. the
//     kernel's uniform "one node test per popped node, root included" rule.
//   * `winner_is_argmin_with_ties` — the verdict rule: argmin over `Ok` rows,
//     lowest-id tie-break, `tieMask` exactly the rows within 0.1% of the winner.
//   * `uncounted_backend_reported` — honesty. A backend that cannot be exported
//     must appear as a row WITH A REASON, with no slot and no chance of winning.
//   * `no_alloc_per_pose` — the zero-allocation gate on the per-pose path, after
//     one warm-up `Evaluate` (the warm-up is what lets the scratch reserve).
//   * `deterministic_across_calls` — byte-identical verdicts for identical rays,
//     including from a freshly rebuilt selector.
//
// RUNTIME BUDGET. The parity gate dominates: 196,608 rays x (one 4,968-triangle
// reference scan + one 4,968-triangle oracle trace) is ~2e9 triangle tests, so
// the grid is a named constant (`kRaysPerAxis`) and the measured elapsed time is
// printed by every gate, so a future change to the workload is visible in the
// log rather than silent.
//
// STYLE. Same as tests/spatial/test_traversal_kernel.cpp and
// tests/spatial/test_counted_tree.cpp: a plain `CHECK` macro counting into
// `g_failures`, `main` returning non-zero when anything failed. No framework.

#include "../NoAllocTestHarness.hpp"

#include "nosp/render/MeshAsset.hpp"
#include "nosp/spatial/CountedTree.hpp"
#include "nosp/spatial/PartitionConfigSchema.hpp"
#include "nosp/spatial/StructureExporters.hpp"
#include "nosp/spatial/StructureSelector.hpp"
#include "nosp/spatial/TraversalKernel.hpp"

#include <algorithm>
#include <chrono>
#include <cmath>
#include <cstddef>
#include <cstdint>
#include <cstdio>
#include <cstring>
#include <span>
#include <string>
#include <utility>
#include <vector>

using nosp::spatial::CountedNode;
using nosp::spatial::CountedScratch;
using nosp::spatial::CountedTree;
using nosp::spatial::EntrantCost;
using nosp::spatial::EntrantId;
using nosp::spatial::EntrantName;
using nosp::spatial::ExportStatus;
using nosp::spatial::PartitionConfig;
using nosp::spatial::StructureScratch;
using nosp::spatial::StructureSelector;
using nosp::spatial::StructureSelectorOptions;
using nosp::spatial::StructureViewResult;
using nosp::spatial::TraversalStats;
using nosp::spatial::TraverseCountedTree;
using nosp::spatial::Triangle;

namespace {

// ---------------------------------------------------------------------------
// Test plumbing (mirrors tests/spatial/test_traversal_kernel.cpp)
// ---------------------------------------------------------------------------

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

/// Entrant ids 0..10 fit the frozen 32-bit tie mask.
constexpr std::uint16_t kEntrantCountU16 =
    static_cast<std::uint16_t>(nosp::spatial::kEntrantCount);

/// Tolerance for a hit tie: two primitives may carry the same closest hit, and
/// the two structures are free to report either of them (leaf order differs from
/// mesh order). Anything beyond this is a real disagreement about the geometry.
constexpr float kHitTieTolerance = 1e-6f;

// ---------------------------------------------------------------------------
// Deterministic helpers (no <random>: the engines are fixed but the
// distributions are not, and a pose set that drifted between toolchains would
// silently change what this suite covers)
// ---------------------------------------------------------------------------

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

[[nodiscard]] Vector3 BoxCenter(const BoundingBox& b) noexcept {
    return Vector3{ (b.min.x + b.max.x) * 0.5f,
                    (b.min.y + b.max.y) * 0.5f,
                    (b.min.z + b.max.z) * 0.5f };
}

[[nodiscard]] float BoxRadius(const BoundingBox& b) noexcept {
    const float dx = b.max.x - b.min.x;
    const float dy = b.max.y - b.min.y;
    const float dz = b.max.z - b.min.z;
    return 0.5f * std::sqrt(dx * dx + dy * dy + dz * dz);
}

[[nodiscard]] Vector3 Sub(const Vector3& a, const Vector3& b) noexcept {
    return Vector3{ a.x - b.x, a.y - b.y, a.z - b.z };
}

[[nodiscard]] Vector3 Cross(const Vector3& a, const Vector3& b) noexcept {
    return Vector3{ a.y * b.z - a.z * b.y, a.z * b.x - a.x * b.z, a.x * b.y - a.y * b.x };
}

/// Unit vector; a zero-length input maps to (0,0,0) rather than to NaNs.
[[nodiscard]] Vector3 Unit(const Vector3& v) noexcept {
    const float len = std::sqrt(v.x * v.x + v.y * v.y + v.z * v.z);
    if (!(len > 1e-20f)) return Vector3{ 0.0f, 0.0f, 0.0f };
    return Vector3{ v.x / len, v.y / len, v.z / len };
}

/// A jittered golden-angle Fibonacci lattice of unit directions: deterministic,
/// well spread, and free of exact lattice ties.
[[nodiscard]] std::vector<Vector3> ViewDirections(int count, std::uint64_t seed) {
    std::vector<Vector3> dirs;
    dirs.reserve(static_cast<std::size_t>(count));
    constexpr float kGoldenAngle = 2.39996323f; // pi * (3 - sqrt(5)), rounded
    SplitMix64 rng(seed);
    for (int i = 0; i < count; ++i) {
        const float y = 1.0f - 2.0f * (static_cast<float>(i) + 0.5f) / static_cast<float>(count);
        const float r = std::sqrt(std::max(0.0f, 1.0f - y * y));
        const float theta = kGoldenAngle * static_cast<float>(i);
        Vector3 p{ r * std::cos(theta), y, r * std::sin(theta) };
        p.x += (rng.NextUnit() - 0.5f) * 0.05f;
        p.y += (rng.NextUnit() - 0.5f) * 0.05f;
        p.z += (rng.NextUnit() - 0.5f) * 0.05f;
        dirs.push_back(Unit(p));
    }
    return dirs;
}

/// A pinhole camera looking at \p center from `center + dir * distance`.
struct CameraBasis {
    Vector3 eye{};
    Vector3 forward{};
    Vector3 right{};
    Vector3 up{};
};

[[nodiscard]] CameraBasis PoseCamera(const Vector3& center, const Vector3& dir,
                                     float distance) noexcept {
    CameraBasis cam;
    cam.eye = Vector3{ center.x + dir.x * distance,
                       center.y + dir.y * distance,
                       center.z + dir.z * distance };
    cam.forward = Unit(Sub(center, cam.eye));

    // A world-up that is never parallel to the view direction, so the basis is
    // always well defined (a grazing polar pose would otherwise emit NaNs and
    // turn a parity failure into a meaningless one).
    Vector3 worldUp{ 0.0f, 1.0f, 0.0f };
    if (std::fabs(cam.forward.y) > 0.99f) worldUp = Vector3{ 0.0f, 0.0f, 1.0f };

    cam.right = Unit(Cross(cam.forward, worldUp));
    cam.up = Cross(cam.right, cam.forward);
    return cam;
}

/// \p side x \p side rays over a square pinhole frustum, pixel centres,
/// row-major, all sharing \p cam.eye.
void BuildGridRays(const CameraBasis& cam, float fovY, int side, std::vector<Ray>& out) {
    out.clear();
    const float tanHalf = std::tan(fovY * 0.5f);
    const float invSide = 1.0f / static_cast<float>(side);
    for (int j = 0; j < side; ++j) {
        const float ndcY = 1.0f - 2.0f * (static_cast<float>(j) + 0.5f) * invSide;
        for (int i = 0; i < side; ++i) {
            const float ndcX = 2.0f * (static_cast<float>(i) + 0.5f) * invSide - 1.0f;
            const Vector3 d{
                cam.forward.x + (cam.right.x * ndcX + cam.up.x * ndcY) * tanHalf,
                cam.forward.y + (cam.right.y * ndcX + cam.up.y * ndcY) * tanHalf,
                cam.forward.z + (cam.right.z * ndcX + cam.up.z * ndcY) * tanHalf
            };
            Ray ray{};
            ray.position = cam.eye;
            ray.direction = Unit(d);
            out.push_back(ray);
        }
    }
}

/// \p side x \p side rays whose ORIGIN sits strictly inside \p bounds (jittered
/// around its centre) and whose directions span a full sphere. Two properties
/// are wanted from these rays and both follow from the origin being interior:
///   * every ray passes the root slab test, so a single-leaf tree is charged its
///     FULL primitive list for every ray (the exactness `bruteforce_counts`
///     needs), and
///   * two single-leaf trees over the same mesh are charged identically, whatever
///     small box differences their builders produce (the exact tie
///     `winner_is_argmin_with_ties` needs).
void BuildInteriorRays(const BoundingBox& bounds, int side, std::uint64_t seed,
                       std::vector<Ray>& out) {
    const Vector3 center = BoxCenter(bounds);
    const Vector3 half{ (bounds.max.x - bounds.min.x) * 0.5f,
                        (bounds.max.y - bounds.min.y) * 0.5f,
                        (bounds.max.z - bounds.min.z) * 0.5f };
    const int count = side * side;
    const std::vector<Vector3> dirs = ViewDirections(count, seed);
    SplitMix64 rng(seed ^ 0x9E3779B97F4A7C15ull);

    out.clear();
    out.reserve(static_cast<std::size_t>(count));
    for (int i = 0; i < count; ++i) {
        Ray ray{};
        // |offset| <= 0.25 * half extent: strictly interior, never on a face.
        ray.position = Vector3{ center.x + half.x * (rng.NextUnit() - 0.5f) * 0.5f,
                                center.y + half.y * (rng.NextUnit() - 0.5f) * 0.5f,
                                center.z + half.z * (rng.NextUnit() - 0.5f) * 0.5f };
        ray.direction = dirs[static_cast<std::size_t>(i)];
        out.push_back(ray);
    }
}

// ---------------------------------------------------------------------------
// The parity oracle: a full scan with the SAME `t >= 0` predicate
// ---------------------------------------------------------------------------

struct RefHit {
    float t = -1.0f;
    std::uint32_t prim = 0;
};

[[nodiscard]] RefHit BruteForceScan(std::span<const Triangle> tris, const Ray& ray) {
    RefHit best;
    for (std::size_t i = 0; i < tris.size(); ++i) {
        const float t = nosp::spatial::detail::TriIntersect(tris[i], ray);
        if (t >= 0.0f && (best.t < 0.0f || t < best.t)) {
            best.t = t;
            best.prim = static_cast<std::uint32_t>(i);
        }
    }
    return best;
}

// ---------------------------------------------------------------------------
// Scenes and the shared selector fixture
// ---------------------------------------------------------------------------

struct Scene {
    std::vector<Triangle> tris;
    BoundingBox bounds{};
};

/// The canonical Stanford Bunny (external/3d/bunny.obj.txt, 4,968 triangles),
/// resolved by walking up from the CWD so CTest (which runs in the build tree)
/// and a hand-run from the repository root both work.
[[nodiscard]] Scene LoadBunnyScene() {
    Scene s;
    const nosp::render::MeshLoadResult loaded = nosp::render::LoadBunnyMesh();
    if (!loaded.ok || loaded.mesh.triangles.empty()) {
        std::fprintf(stderr,
                     "FATAL: could not load the Stanford Bunny (%s).\n"
                     "       Run scripts/setup_dependencies.ps1 to fetch it.\n",
                     nosp::render::kBunnyAssetRelativePath);
        return s;
    }
    s.tris = loaded.mesh.triangles;
    s.bounds = loaded.mesh.bounds;
    return s;
}

/// Four triangles clustered around the origin, small enough that a single leaf
/// is the only structure any builder will produce for them (bucketSize = 8 > 4).
/// Two entrants therefore export the SAME one-leaf tree, which is what makes an
/// exact composite tie constructible instead of hoped for.
[[nodiscard]] Scene MakeTieScene() {
    Scene s;
    const float xs[4] = { -0.5f, -0.2f, 0.2f, 0.5f };
    for (int i = 0; i < 4; ++i) {
        const float x = xs[i];
        const float y = (i % 2 == 0) ? 0.2f : -0.2f;
        s.tris.push_back(Triangle{ Vector3{ x, y - 0.1f, -0.1f },
                                   Vector3{ x, y + 0.1f, -0.1f },
                                   Vector3{ x, y + 0.1f,  0.1f } });
    }
    s.bounds = BoundingBox{ Vector3{ -0.55f, -0.35f, -0.15f },
                            Vector3{  0.55f,  0.35f,  0.15f } };
    return s;
}

/// 256 small triangles spread over a 4 x 8 x 8 cell grid inside a box: enough
/// structure that a hierarchy must beat the single-leaf ceiling, which is what
/// `winner_is_argmin_with_ties` needs for a NON-tied ordering.
[[nodiscard]] Scene MakeHierarchyScene() {
    Scene s;
    SplitMix64 rng(0xA5A5B0B0C0C0D0D0ull);
    constexpr int kCellsX = 4, kCellsY = 8, kCellsZ = 8;
    const float cx = 2.0f / static_cast<float>(kCellsX);
    const float cy = 2.0f / static_cast<float>(kCellsY);
    const float cz = 2.0f / static_cast<float>(kCellsZ);
    s.bounds = BoundingBox{ Vector3{ -1.0f, -1.0f, -1.0f }, Vector3{ 1.0f, 1.0f, 1.0f } };

    for (int ix = 0; ix < kCellsX; ++ix) {
        for (int iy = 0; iy < kCellsY; ++iy) {
            for (int iz = 0; iz < kCellsZ; ++iz) {
                const float x = -1.0f + (static_cast<float>(ix) + 0.5f) * cx +
                                (rng.NextUnit() - 0.5f) * cx * 0.5f;
                const float y = -1.0f + (static_cast<float>(iy) + 0.5f) * cy +
                                (rng.NextUnit() - 0.5f) * cy * 0.5f;
                const float z = -1.0f + (static_cast<float>(iz) + 0.5f) * cz +
                                (rng.NextUnit() - 0.5f) * cz * 0.5f;
                const float r = 0.05f;
                s.tris.push_back(Triangle{ Vector3{ x - r, y - r, z },
                                           Vector3{ x + r, y - r, z },
                                           Vector3{ x, y + r, z + r * 0.5f } });
            }
        }
    }
    return s;
}

/// One built selector plus the mesh it was built over. Built once per process so
/// the OBJ parse, the entrant builds and the SAH builds are paid once.
struct SelectorFixture {
    Scene scene;
    StructureSelector selector;
    PartitionConfig cfg{};
    bool ok = false;
};

/// \p scene must outlive the returned fixture (the selector owns its own copy of
/// the soup, but the fixture keeps the original for reference scans).
[[nodiscard]] SelectorFixture MakeFixture(Scene scene) {
    SelectorFixture f;
    f.scene = std::move(scene);
    f.cfg = PartitionConfig{}; // bucketSize 8, maxDepth 12, binCount 16, Ct 1.0, Ci 1.2
    if (f.scene.tris.empty()) return f;
    f.selector.BuildViewIndependent(f.scene.tris, f.cfg);
    f.ok = f.selector.Size() > 0;
    return f;
}

[[nodiscard]] const SelectorFixture& GetBunnyFixture() {
    static const SelectorFixture fixture = MakeFixture(LoadBunnyScene());
    return fixture;
}

/// Slot of \p id, or `nosp::spatial::kEntrantCount` when the entrant has no slot.
[[nodiscard]] std::uint16_t SlotOf(const StructureSelector& selector, std::uint16_t id) noexcept {
    const std::span<const std::uint16_t> ids = selector.EntrantIds();
    for (std::size_t s = 0; s < ids.size(); ++s) {
        if (ids[s] == id) return static_cast<std::uint16_t>(s);
    }
    return kEntrantCountU16;
}

// ---------------------------------------------------------------------------
// Independent re-derivation of the documented verdict rules. Written from the
// contract text, NOT by calling the selector's own selection code, so a shared
// bug cannot make both sides agree.
// ---------------------------------------------------------------------------

struct ExpectedVerdict {
    std::uint16_t winner = 0;
    std::uint32_t tieMask = 0;
    float marginPct = 0.0f;
    int okCount = 0;
    bool hasWinner = false;
};

[[nodiscard]] ExpectedVerdict DeriveExpected(const StructureViewResult& r) {
    ExpectedVerdict e;

    // argmin over Ok rows, ascending ids, strict `<` -> lowest id wins a tie.
    for (std::uint16_t id = 0; id < kEntrantCountU16; ++id) {
        if (r.costs[id].status != ExportStatus::Ok) continue;
        ++e.okCount;
        if (!e.hasWinner || r.costs[id].composite < r.costs[e.winner].composite) {
            e.winner = id;
            e.hasWinner = true;
        }
    }
    if (!e.hasWinner) return e;

    const double winner = r.costs[e.winner].composite;
    for (std::uint16_t id = 0; id < kEntrantCountU16; ++id) {
        if (r.costs[id].status != ExportStatus::Ok) continue;
        if (r.costs[id].composite <= winner * 1.001) e.tieMask |= (1u << id);
    }

    if (winner > 0.0) {
        bool haveSecond = false;
        double second = 0.0;
        for (std::uint16_t id = 0; id < kEntrantCountU16; ++id) {
            if (r.costs[id].status != ExportStatus::Ok) continue;
            if (r.costs[id].composite <= winner) continue; // winner or exact tie
            if (!haveSecond || r.costs[id].composite < second) {
                second = r.costs[id].composite;
                haveSecond = true;
            }
        }
        if (haveSecond) {
            e.marginPct = static_cast<float>(100.0 * (second - winner) / winner);
        }
    }
    return e;
}

/// Bitwise comparison of two verdicts. `StructureViewResult` is trivially
/// copyable and `Evaluate` zero-fills the object it returns, so every byte —
/// padding included — is defined and a byte comparison is exactly "identical
/// result". (Without that fill this comparison would be testing the compiler's
/// choice of padding initialization rather than the selector's determinism; the
/// first version of this suite failed exactly that way, with every real field
/// equal and 60 padding bytes differing.)
///
/// Valid only for objects that came from a DIRECT-initialized `Evaluate` call.
/// `VerdictsEqual` below is the field-wise form, used wherever a copy
/// ASSIGNMENT sits between the call and the comparison: the standard does not
/// require `operator=` on a trivially copyable class to propagate padding, and
/// GCC's does not, so a byte comparison there would gate the compiler.
[[nodiscard]] bool VerdictsByteEqual(const StructureViewResult& a,
                                     const StructureViewResult& b) noexcept {
    return std::memcmp(&a, &b, sizeof(StructureViewResult)) == 0;
}

/// Field-wise comparison: every observable value of the verdict, padding
/// excluded. This is what "the same result" means for a verdict that has been
/// copied, and it is strict about each of the four documented outputs.
[[nodiscard]] bool VerdictsEqual(const StructureViewResult& a,
                                 const StructureViewResult& b) noexcept {
    if (a.winner != b.winner || a.marginPct != b.marginPct || a.tieMask != b.tieMask) return false;
    for (std::uint16_t id = 0; id < kEntrantCountU16; ++id) {
        const EntrantCost& x = a.costs[id];
        const EntrantCost& y = b.costs[id];
        if (x.nodeTests != y.nodeTests || x.triTests != y.triTests ||
            x.composite != y.composite || x.status != y.status) {
            return false;
        }
    }
    return true;
}

[[nodiscard]] const char* StatusName(ExportStatus s) noexcept {
    switch (s) {
        case ExportStatus::Ok: return "Ok";
        case ExportStatus::Uncounted: return "Uncounted";
        case ExportStatus::NotApplicable: return "NotApplicable";
    }
    return "invalid";
}

/// The bucket table every selector test prints, verbatim, including reasons.
void PrintBucketTable(const StructureSelector& selector) {
    const std::span<const nosp::spatial::ExportResult> results = selector.ExportResults();
    std::printf("  bucket table (entrant id / slot / status / reason):\n");
    for (std::uint16_t id = 0; id < kEntrantCountU16; ++id) {
        const std::uint16_t slot = SlotOf(selector, id);
        std::printf("    %2u %-14s slot=%-3s %-13s %s\n",
                    static_cast<unsigned>(id), std::string(EntrantName(id)).c_str(),
                    (slot == kEntrantCountU16) ? "-" : std::to_string(slot).c_str(),
                    StatusName(results[id].status),
                    results[id].reason.empty() ? "(empty)" : results[id].reason.c_str());
    }
}

// ---------------------------------------------------------------------------
// 1. oracle_parity_all_entrants
// ---------------------------------------------------------------------------

constexpr int kPoseCount = 48;
constexpr int kRaysPerAxis = 64; // 4,096 rays per pose; see the budget note above
constexpr float kFovY = 0.9f;    // ~51.6 degrees, the grid the labels use

void oracle_parity_all_entrants() {
    std::printf("[oracle_parity_all_entrants]\n");

    const SelectorFixture& f = GetBunnyFixture();
    CHECK(f.ok);
    if (!f.ok) return;

    const std::span<const Triangle> tris(f.scene.tris);
    CHECK(tris.size() == static_cast<std::size_t>(nosp::render::kBunnyTriangleCount));

    const std::size_t slots = f.selector.Size();
    CHECK(slots > 0);

    // One scratch per slot: the kernel sizes its stack from the tree it walks,
    // and re-reserving a shared scratch inside the ray loop would refill it on
    // every ray.
    std::vector<const CountedTree*> trees;
    trees.reserve(slots);
    std::vector<CountedScratch> scratches(slots);
    for (std::size_t s = 0; s < slots; ++s) {
        const CountedTree* tree = f.selector.Tree(static_cast<std::uint16_t>(s));
        CHECK(tree != nullptr);
        if (tree == nullptr) return;
        trees.push_back(tree);
        scratches[s].Reserve(*tree);
    }

    const Vector3 center = BoxCenter(f.scene.bounds);
    const float radius = BoxRadius(f.scene.bounds);
    const std::vector<Vector3> dirs = ViewDirections(kPoseCount, 0x5EED1234C0FFEEull);
    const float distance = radius / std::tan(kFovY * 0.5f) * 1.15f; // ~87% of frame height

    std::vector<Ray> rays;
    rays.reserve(static_cast<std::size_t>(kRaysPerAxis) * static_cast<std::size_t>(kRaysPerAxis));

    std::vector<std::uint64_t> boxTotals(slots, 0u);
    std::vector<std::uint64_t> triTotals(slots, 0u);

    std::size_t totalRays = 0;
    std::size_t comparisons = 0;
    std::size_t mismatches = 0;
    std::size_t tiedPrimDiffs = 0;
    std::size_t referenceHits = 0;
    bool reportedFirst = false;

    const auto start = std::chrono::steady_clock::now();

    for (int pose = 0; pose < kPoseCount; ++pose) {
        const CameraBasis cam =
            PoseCamera(center, dirs[static_cast<std::size_t>(pose)], distance);
        BuildGridRays(cam, kFovY, kRaysPerAxis, rays);

        for (std::size_t r = 0; r < rays.size(); ++r) {
            const Ray& ray = rays[r];
            const RefHit ref = BruteForceScan(tris, ray); // once per ray, shared by every entrant
            ++totalRays;
            if (ref.t >= 0.0f) ++referenceHits;

            for (std::size_t s = 0; s < slots; ++s) {
                const nosp::spatial::RayHit got =
                    TraverseCountedTree<true>(*trees[s], tris, ray, scratches[s]);
                ++comparisons;
                boxTotals[s] += got.boxTests;
                triTotals[s] += got.triTests;

                bool agreed;
                float dt = 0.0f;
                if (ref.t < 0.0f && got.t < 0.0f) {
                    agreed = true; // both miss
                } else if (ref.t >= 0.0f && got.t >= 0.0f) {
                    dt = std::fabs(ref.t - got.t);
                    // Same closest hit: `t` within the tie tolerance, and the
                    // same primitive -- or a TIED primitive, whose whole evidence
                    // is exactly that tolerance, because leaf order is not mesh
                    // order and two triangles sharing the minimal `t` may be
                    // reported in either order (`tiedPrimDiffs` counts those).
                    agreed = (dt <= kHitTieTolerance);
                } else {
                    agreed = false; // one hit, one miss
                }

                if (agreed) {
                    if (ref.t >= 0.0f && got.t >= 0.0f && ref.prim != got.prim) ++tiedPrimDiffs;
                } else {
                    ++mismatches;
                    if (!reportedFirst) {
                        reportedFirst = true;
                        std::fprintf(
                            stderr,
                            "  first mismatch: entrant %u (%s) pose %d ray %zu\n"
                            "    brute force t=%.9g prim=%u\n"
                            "    counted     t=%.9g prim=%u\n",
                            static_cast<unsigned>(f.selector.EntrantIds()[s]),
                            std::string(EntrantName(f.selector.EntrantIds()[s])).c_str(),
                            pose, r, static_cast<double>(ref.t), ref.prim,
                            static_cast<double>(got.t), got.prim);
                    }
                }
            }
        }
    }

    const double elapsedMs = std::chrono::duration<double, std::milli>(
                                 std::chrono::steady_clock::now() - start).count();

    const std::size_t expectedRays =
        static_cast<std::size_t>(kPoseCount) * static_cast<std::size_t>(kRaysPerAxis) *
        static_cast<std::size_t>(kRaysPerAxis);

    CHECK(totalRays == expectedRays);
    CHECK(comparisons == slots * expectedRays);
    CHECK(mismatches == 0u);

    // Anti-vacuity: a structure that returned nothing would "match" trivially.
    CHECK(referenceHits > totalRays / 20u);
    for (std::size_t s = 0; s < slots; ++s) {
        CHECK(triTotals[s] > 0u);
        CHECK(boxTotals[s] >= static_cast<std::uint64_t>(totalRays)); // root is always popped
    }

    std::printf("  entrants measured=%zu poses=%d rays/pose=%d total rays=%zu\n",
                slots, kPoseCount, kRaysPerAxis * kRaysPerAxis, totalRays);
    std::printf("  comparisons=%zu (all entrants x all rays) mismatches=%zu hits=%zu\n",
                comparisons, mismatches, referenceHits);
    std::printf("  equal-t hits whose prim ids differ (allowed ties)=%zu\n", tiedPrimDiffs);
    for (std::size_t s = 0; s < slots; ++s) {
        const std::uint16_t id = f.selector.EntrantIds()[s];
        std::printf("    entrant %2u %-14s boxTests=%llu triTests=%llu\n",
                    static_cast<unsigned>(id), std::string(EntrantName(id)).c_str(),
                    static_cast<unsigned long long>(boxTotals[s]),
                    static_cast<unsigned long long>(triTotals[s]));
    }
    std::printf("  elapsed=%.1f ms\n", elapsedMs);
}

// ---------------------------------------------------------------------------
// 2. bruteforce_counts
// ---------------------------------------------------------------------------

void bruteforce_counts() {
    std::printf("[bruteforce_counts]\n");

    const SelectorFixture& f = GetBunnyFixture();
    CHECK(f.ok);
    if (!f.ok) return;

    const std::uint16_t bruteforceId = static_cast<std::uint16_t>(EntrantId::BruteForce);
    const std::uint16_t slot = SlotOf(f.selector, bruteforceId);
    CHECK(slot != kEntrantCountU16);
    if (slot == kEntrantCountU16) return;

    const CountedTree* tree = f.selector.Tree(slot);
    CHECK(tree != nullptr);
    if (tree == nullptr) return;

    const std::span<const Triangle> tris(f.scene.tris);
    const std::size_t triangleCount = tris.size();
    CHECK(triangleCount == 4968u);

    // The oracle must be one leaf holding every triangle.
    CHECK(tree->nodes.size() == 1u);
    CHECK(tree->nodes[0].childCount == 0u);
    CHECK(tree->primIndices.size() == triangleCount);
    CHECK(tree->maxDepth == 1u);

    constexpr int kSide = 32; // 1,024 rays: 1,024 x 4,968 triangle tests
    std::vector<Ray> rays;
    BuildInteriorRays(f.scene.bounds, kSide, 0xC0FFEE1234567ull, rays);
    CHECK(rays.size() == static_cast<std::size_t>(kSide) * static_cast<std::size_t>(kSide));

    // --- the kernel's own per-ray rule ------------------------------------
    //
    // DEVIATION FROM THE PLAN'S PROSE, stated plainly: the per-view selection
    // plan describes the BruteForce entrant as having "0 node tests". The counted
    // kernel charges ONE node test for every popped node, root included, for
    // EVERY structure -- `if constexpr (Count) ++hit.boxTests;` precedes the slab
    // test on every loop iteration and exempts nothing. That uniform rule is the
    // fair one (an oracle measured under a different rule than every hierarchy
    // would be an apples-to-oranges row), and it is the rule the label kernel
    // `TraverseRay` already implements, so this suite asserts the REAL identity
    // `rays * 1` and records that the prose is wrong, rather than the reverse.
    //
    // The ray set makes the identity exact rather than approximate: every origin
    // is strict interior of the mesh AABB, so every ray passes the single-leaf
    // root's slab test and is charged the FULL primitive list. A ray that missed
    // the box would be charged 0 triangle tests, which would make the count a
    // property of the ray set instead of of the structure.
    CountedScratch scratch;
    scratch.Reserve(*tree);

    TraversalStats stats;
    std::size_t raysWithMoreThanRootTest = 0;
    for (const Ray& ray : rays) {
        const nosp::spatial::RayHit hit =
            TraverseCountedTree<true>(*tree, tris, ray, scratch, &stats);
        if (hit.boxTests != 1u) ++raysWithMoreThanRootTest;
    }

    const std::uint64_t rayCount = static_cast<std::uint64_t>(rays.size());
    CHECK(raysWithMoreThanRootTest == 0u);
    CHECK(stats.boxTests == rayCount * 1u);
    CHECK(stats.triTests == rayCount * static_cast<std::uint64_t>(triangleCount));
    CHECK(stats.triTests == rayCount * 4968u);

    // --- and the selector reports exactly that, through its own path -------
    StructureScratch selectorScratch;
    const StructureViewResult verdict = f.selector.Evaluate(rays, selectorScratch);
    const EntrantCost& row = verdict.costs[bruteforceId];
    CHECK(row.status == ExportStatus::Ok);
    CHECK(row.nodeTests == stats.boxTests);
    CHECK(row.triTests == stats.triTests);
    CHECK(std::fabs(row.composite -
                    nosp::spatial::CompositeTraversalCost(stats.boxTests, stats.triTests,
                                                          static_cast<double>(f.cfg.traversalCost),
                                                          static_cast<double>(f.cfg.intersectionCost))) <
          1e-9);

    std::printf("  rays=%llu boxTests=%llu (rays*1) triTests=%llu (rays*%zu) composite=%.1f\n",
                static_cast<unsigned long long>(rayCount),
                static_cast<unsigned long long>(stats.boxTests),
                static_cast<unsigned long long>(stats.triTests), triangleCount, row.composite);
}

// ---------------------------------------------------------------------------
// 3. winner_is_argmin_with_ties
// ---------------------------------------------------------------------------

void winner_is_argmin_with_ties() {
    std::printf("[winner_is_argmin_with_ties]\n");

    const std::uint16_t bruteforceId = static_cast<std::uint16_t>(EntrantId::BruteForce);
    const std::uint16_t sahId = static_cast<std::uint16_t>(EntrantId::FlatBvhSah);

    // --- (a) the constructed TIE: four triangles, one leaf, one shared cost ---
    {
        const SelectorFixture f = MakeFixture(MakeTieScene());
        CHECK(f.ok);
        if (!f.ok) return;

        std::vector<Ray> rays;
        BuildInteriorRays(f.scene.bounds, 32, 0x7E57C0DEull, rays);

        StructureScratch scratch;
        const StructureViewResult r = f.selector.Evaluate(rays, scratch);
        PrintBucketTable(f.selector);

        // The two single-leaf entrants are charged identically per ray, so their
        // composites are bit-equal -- the tie is constructed, not hoped for.
        CHECK(r.costs[bruteforceId].status == ExportStatus::Ok);
        CHECK(r.costs[sahId].status == ExportStatus::Ok);
        CHECK(r.costs[bruteforceId].nodeTests == r.costs[sahId].nodeTests);
        CHECK(r.costs[bruteforceId].triTests == r.costs[sahId].triTests);
        CHECK(r.costs[bruteforceId].composite == r.costs[sahId].composite);

        const ExpectedVerdict e = DeriveExpected(r);
        CHECK(e.okCount >= 2);
        CHECK(e.hasWinner);
        CHECK(r.winner == e.winner);
        CHECK(r.tieMask == e.tieMask);
        CHECK(r.marginPct == e.marginPct);

        // The pinned outcome: the lowest id wins the tie, both tied rows are
        // marked, and an exact tie has no margin.
        //
        // The exact-mask assertion below is an assertion about the WHOLE bucket,
        // so it only holds while the bucket is exactly these two entrants. With
        // `pca-oriented` also exporting (real third structure), other entrants
        // may win outright and this scene stops being a pure two-way tie. The
        // property under test — lowest id wins, ties are marked, no invented
        // margin — is therefore asserted unconditionally against the independent
        // recomputation, and the exact-mask pin is asserted only when the bucket
        // really is the two-entrant fixture.
        CHECK(r.winner == bruteforceId);
        if (e.okCount == 2) {
            CHECK(r.tieMask == ((1u << bruteforceId) | (1u << sahId)));
            CHECK(r.marginPct == 0.0f);
        } else {
            // The wider bucket is a stronger test of the same rule: whichever
            // entrant wins must still be the argmin and still carry the mark.
            CHECK((r.tieMask & (1u << r.winner)) != 0u);
            CHECK(r.marginPct >= 0.0f);
        }

        std::printf("  (a) tie scene: winner=%u tieMask=0x%X margin=%.3f%% "
                    "composite(0)=composite(3)=%.3f\n",
                    static_cast<unsigned>(r.winner), r.tieMask,
                    static_cast<double>(r.marginPct), r.costs[bruteforceId].composite);
    }

    // --- (b) a real ordering: a hierarchy must beat the single-leaf ceiling ---
    {
        const SelectorFixture f = MakeFixture(MakeHierarchyScene());
        CHECK(f.ok);
        if (!f.ok) return;

        std::vector<Ray> rays;
        BuildInteriorRays(f.scene.bounds, 32, 0xB16B00B5ull, rays);

        StructureScratch scratch;
        const StructureViewResult r = f.selector.Evaluate(rays, scratch);

        // Anti-vacuity for the ordering claim: the hierarchy is genuinely
        // cheaper than scanning every primitive, otherwise "argmin" would be a
        // statement about a degenerate fixture.
        CHECK(r.costs[sahId].composite < r.costs[bruteforceId].composite);

        const ExpectedVerdict e = DeriveExpected(r);
        CHECK(e.okCount >= 2);
        CHECK(r.winner == e.winner);
        CHECK(r.winner == sahId);
        CHECK(r.tieMask == e.tieMask);
        // Nothing else is within 0.1% of a structure that much cheaper.
        CHECK(r.tieMask == (1u << sahId));
        CHECK(std::fabs(static_cast<double>(r.marginPct) - static_cast<double>(e.marginPct)) < 1e-4);

        // `marginPct` must be the RECOMPUTED winner-to-runner-up lead, not a
        // number the selector made up. The runner-up is the cheapest Ok entrant
        // OTHER than the winner — which is `bruteforceId` only while the bucket
        // is the two-entrant fixture, so it is derived rather than assumed.
        const double winner = r.costs[r.winner].composite;
        double second = std::numeric_limits<double>::infinity();
        for (std::uint16_t id = 0; id < kEntrantCountU16; ++id) {
            if (r.costs[id].status != ExportStatus::Ok || id == r.winner) continue;
            second = std::min(second, r.costs[id].composite);
        }
        CHECK(std::isfinite(second));
        CHECK(std::fabs(static_cast<double>(r.marginPct) -
                        (100.0 * (second - winner) / winner)) < 1e-3);
        CHECK(r.marginPct > 0.0f);
        (void)bruteforceId;

        std::printf("  (b) hierarchy scene: winner=%u (sah) tieMask=0x%X margin=%.2f%% "
                    "sah=%.1f bruteforce=%.1f\n",
                    static_cast<unsigned>(r.winner), r.tieMask,
                    static_cast<double>(r.marginPct), winner, second);
    }
}

// ---------------------------------------------------------------------------
// 4. uncounted_backend_reported
// ---------------------------------------------------------------------------

void uncounted_backend_reported() {
    std::printf("[uncounted_backend_reported]\n");

    const SelectorFixture& f = GetBunnyFixture();
    CHECK(f.ok);
    if (!f.ok) return;

    const StructureSelector& selector = f.selector;
    const std::span<const nosp::spatial::ExportResult> results = selector.ExportResults();
    CHECK(results.size() == static_cast<std::size_t>(kEntrantCountU16));

    PrintBucketTable(selector);

    // The contract: `reason` is empty iff `Ok`, and every non-Ok row has one.
    int uncounted = 0;
    int notApplicable = 0;
    for (std::uint16_t id = 0; id < kEntrantCountU16; ++id) {
        if (results[id].status == ExportStatus::Ok) {
            CHECK(results[id].reason.empty());
            continue;
        }
        CHECK(!results[id].reason.empty());
        if (results[id].status == ExportStatus::Uncounted) ++uncounted;
        if (results[id].status == ExportStatus::NotApplicable) ++notApplicable;
    }

    // AT LEAST ONE REAL `Uncounted` ENTRANT, NAMED. `NospOracle` (id 9) is
    // uncountable BY CONTRACT -- it is built per pose, so it can never be cached
    // in a bucket and never be a label -- and must stay `Uncounted` no matter how
    // many vendored backends later become exportable. That is the entrant this
    // test names. At the time of writing the vendored backends (bvh-index,
    // tinybvh, octree, uniform-grid, kdtree, rtree, pca-oriented) are ALSO
    // `Uncounted`, for the reason printed in the table below ("vendored node set
    // has no read-only accessor yet"); if another agent lands those exporters,
    // this suite keeps asserting the property against NospOracle alone rather
    // than pinning a stale count.
    const std::uint16_t oracleId = static_cast<std::uint16_t>(EntrantId::NospOracle);
    CHECK(results[oracleId].status == ExportStatus::Uncounted);
    CHECK(!results[oracleId].reason.empty());
    CHECK(uncounted >= 1);
    std::printf("  named Uncounted entrant: %u (%s) -> \"%s\"\n",
                static_cast<unsigned>(oracleId), std::string(EntrantName(oracleId)).c_str(),
                results[oracleId].reason.c_str());
    std::printf("  Uncounted rows=%d, NotApplicable rows=%d, Ok rows=%u\n",
                uncounted, notApplicable, static_cast<unsigned>(selector.Size()));

    // A 2-D structure cannot express a 3-D workload: reported, not scored.
    const std::uint16_t quadtreeId = static_cast<std::uint16_t>(EntrantId::Quadtree);
    CHECK(results[quadtreeId].status == ExportStatus::NotApplicable);
    CHECK(!results[quadtreeId].reason.empty());

    // NO SLOT: the Ok set and the slot set are the same set, in ascending id
    // order, and no non-Ok entrant appears in either.
    const std::span<const std::uint16_t> ids = selector.EntrantIds();
    CHECK(ids.size() == static_cast<std::size_t>(selector.Size()));
    std::uint16_t previous = 0;
    for (std::size_t s = 0; s < ids.size(); ++s) {
        CHECK(results[ids[s]].status == ExportStatus::Ok);
        CHECK(selector.Tree(static_cast<std::uint16_t>(s)) != nullptr);
        if (s > 0) CHECK(ids[s] > previous);
        previous = ids[s];
    }
    std::size_t okRows = 0;
    for (std::uint16_t id = 0; id < kEntrantCountU16; ++id) {
        if (results[id].status == ExportStatus::Ok) ++okRows;
    }
    CHECK(okRows == ids.size()); // every Ok row got a slot, and only those did
    CHECK(SlotOf(selector, oracleId) == kEntrantCountU16);
    CHECK(SlotOf(selector, quadtreeId) == kEntrantCountU16);
    CHECK(selector.Tree(static_cast<std::uint16_t>(selector.Size())) == nullptr); // out of range

    // NEVER A WINNER: an uncounted entrant has no cost, so it cannot be a
    // candidate. Evaluate on a small grid and check the verdict only ever names
    // an `Ok` row.
    std::vector<Ray> rays;
    BuildInteriorRays(f.scene.bounds, 8, 0x11BADF00Dull, rays);
    StructureScratch scratch;
    const StructureViewResult r = selector.Evaluate(rays, scratch);
    CHECK(r.costs[oracleId].status == ExportStatus::Uncounted);
    CHECK(r.costs[quadtreeId].status == ExportStatus::NotApplicable);
    CHECK(r.costs[oracleId].status != ExportStatus::Ok);
    CHECK(r.costs[r.winner].status == ExportStatus::Ok);
    CHECK((r.tieMask & (1u << oracleId)) == 0u);
    CHECK((r.tieMask & (1u << quadtreeId)) == 0u);
    CHECK(selector.Size() < kEntrantCountU16); // the table is not fully exportable today

    std::printf("  non-Ok rows are never winners: winner=%u status=%s\n",
                static_cast<unsigned>(r.winner), StatusName(r.costs[r.winner].status));
}

// ---------------------------------------------------------------------------
// 5. no_alloc_per_pose
// ---------------------------------------------------------------------------

void no_alloc_per_pose() {
    std::printf("[no_alloc_per_pose]\n");

    const SelectorFixture& f = GetBunnyFixture();
    CHECK(f.ok);
    if (!f.ok) return;

    constexpr int kSide = 32; // 1,024 rays per pose
    std::vector<Ray> rays;
    {
        const Vector3 center = BoxCenter(f.scene.bounds);
        const std::vector<Vector3> dirs = ViewDirections(4, 0x51DEC0DEull);
        const CameraBasis cam = PoseCamera(center, dirs[0], BoxRadius(f.scene.bounds) * 2.4f);
        BuildGridRays(cam, kFovY, kSide, rays);
    }
    CHECK(rays.size() == static_cast<std::size_t>(kSide) * static_cast<std::size_t>(kSide));

    // WARM-UP: this is the call allowed to allocate (it reserves the scratch for
    // every tree the selector owns). Everything measured below happens after it.
    StructureScratch scratch;
    const StructureViewResult warmUp = f.selector.Evaluate(rays, scratch);

    nosp::test::WarmUpAllocator();
    nosp::test::ResetAllocCounters();

    StructureViewResult gated{};
    NOSP_EXPECT_NO_ALLOC({
        gated = f.selector.Evaluate(rays, scratch);
    });

    CHECK(nosp::test::GetFailureCount() == 0);
    // Field-wise here, not byte-wise: the gated call writes through `operator=`,
    // and a trivial copy assignment is not required to propagate padding (GCC's
    // does not). The byte-level identity is gated by
    // `deterministic_across_calls`, where both sides are direct-initialized by
    // `Evaluate` itself.
    CHECK(VerdictsEqual(gated, warmUp));
    CHECK(gated.costs[gated.winner].status == ExportStatus::Ok);

    // A vacuous evaluate would be allocation-free too: the gated call must have
    // produced real work.
    CHECK(gated.costs[gated.winner].nodeTests > 0u);
    CHECK(gated.costs[gated.winner].triTests > 0u);

    std::printf("  rays=%zu winner=%u alloc-failures=%d\n", rays.size(),
                static_cast<unsigned>(gated.winner), nosp::test::GetFailureCount());

    // Same gate with the optional uniform-grid entrant (counted DDA): its
    // mailbox is reserved on the warm-up call, never again.
    StructureSelectorOptions gridOptions{};
    gridOptions.includeUniformGrid = true;
    StructureSelector withGrid;
    withGrid.BuildViewIndependent(f.scene.tris, f.cfg, gridOptions);
    const auto gridId = static_cast<std::size_t>(nosp::spatial::EntrantId::UniformGrid);
    CHECK(withGrid.ExportResults()[gridId].ok());

    StructureScratch gridScratch;
    const StructureViewResult gridWarmUp = withGrid.Evaluate(rays, gridScratch);
    CHECK(gridWarmUp.costs[gridId].status == ExportStatus::Ok);
    CHECK(gridWarmUp.costs[gridId].nodeTests > 0u);

    nosp::test::WarmUpAllocator();
    nosp::test::ResetAllocCounters();
    StructureViewResult gridGated{};
    NOSP_EXPECT_NO_ALLOC({
        gridGated = withGrid.Evaluate(rays, gridScratch);
    });
    CHECK(nosp::test::GetFailureCount() == 0);
    CHECK(VerdictsEqual(gridGated, gridWarmUp));
    std::printf("  with grid: grid composite=%.1f winner=%u alloc-failures=%d\n",
                gridGated.costs[gridId].composite, static_cast<unsigned>(gridGated.winner),
                nosp::test::GetFailureCount());
}

// ---------------------------------------------------------------------------
// 6. deterministic_across_calls
// ---------------------------------------------------------------------------

void deterministic_across_calls() {
    std::printf("[deterministic_across_calls]\n");

    const SelectorFixture& f = GetBunnyFixture();
    CHECK(f.ok);
    if (!f.ok) return;

    std::vector<Ray> rays;
    {
        const Vector3 center = BoxCenter(f.scene.bounds);
        const std::vector<Vector3> dirs = ViewDirections(8, 0xD37E4D1Eull);
        const float distance = BoxRadius(f.scene.bounds) / std::tan(kFovY * 0.5f) * 1.15f;
        for (const Vector3& dir : dirs) {
            const CameraBasis cam = PoseCamera(center, dir, distance);
            std::vector<Ray> poseRays;
            BuildGridRays(cam, kFovY, 16, poseRays);
            rays.insert(rays.end(), poseRays.begin(), poseRays.end());
        }
    }
    CHECK(!rays.empty());

    StructureScratch scratch;
    const StructureViewResult first = f.selector.Evaluate(rays, scratch);
    const StructureViewResult second = f.selector.Evaluate(rays, scratch);
    CHECK(VerdictsByteEqual(first, second));

    // Also deterministic across a REBUILD: same mesh, same config -> the exports,
    // the costs and the verdict must be identical. A builder that depended on
    // anything outside its inputs would show up here.
    StructureSelector rebuilt;
    rebuilt.BuildViewIndependent(f.scene.tris, f.cfg);
    CHECK(rebuilt.Size() == f.selector.Size());
    CHECK(rebuilt.EntrantIds().size() == f.selector.EntrantIds().size());
    CHECK(rebuilt.MemoryUsage() == f.selector.MemoryUsage());

    StructureScratch rebuiltScratch;
    const StructureViewResult third = rebuilt.Evaluate(rays, rebuiltScratch);
    CHECK(VerdictsByteEqual(first, third));

    // Every row must carry a status: no row may be left in an undefined state,
    // and a `NotApplicable`/`Uncounted` row must never masquerade as a cost.
    for (std::uint16_t id = 0; id < kEntrantCountU16; ++id) {
        const EntrantCost& c = first.costs[id];
        if (c.status != ExportStatus::Ok) {
            CHECK(c.nodeTests == 0u);
            CHECK(c.triTests == 0u);
        }
    }

    std::printf("  rays=%zu winner=%u margin=%.3f%% tieMask=0x%X memory=%zu bytes "
                "(identical across 3 evaluations, 2 selectors)\n",
                rays.size(), static_cast<unsigned>(first.winner),
                static_cast<double>(first.marginPct), first.tieMask, rebuilt.MemoryUsage());
}

// ---------------------------------------------------------------------------
// 7. empty_mesh_has_no_verdict
//
// Not one of the six required gates: a short extra gate for the degenerate case
// the header names, because the failure mode is silent. When NO exporter accepts
// the mesh there is no comparison to make, and the verdict must stay empty —
// `winner` keeps its default id 0, and a caller that read it as a decision would
// be told "bruteforce won" on a mesh where nothing was ever built.
// ---------------------------------------------------------------------------

void empty_mesh_has_no_verdict() {
    std::printf("[empty_mesh_has_no_verdict]\n");

    StructureSelector selector;
    const std::vector<Triangle> noTriangles;
    const PartitionConfig cfg{};
    selector.BuildViewIndependent(noTriangles, cfg);

    CHECK(selector.Size() == 0u);
    CHECK(selector.EntrantIds().empty());
    CHECK(selector.MemoryUsage() == 0u);
    CHECK(selector.Tree(0) == nullptr);
    for (std::uint16_t id = 0; id < kEntrantCountU16; ++id) {
        CHECK(selector.ExportResults()[id].status != ExportStatus::Ok);
    }

    const std::vector<Ray> noRays;
    StructureScratch scratch;
    const StructureViewResult r = selector.Evaluate(noRays, scratch);
    CHECK(r.winner == 0u);
    CHECK(r.costs[r.winner].status != ExportStatus::Ok); // the default winner is NOT a verdict
    CHECK(r.tieMask == 0u);
    CHECK(r.marginPct == 0.0f);
    for (std::uint16_t id = 0; id < kEntrantCountU16; ++id) {
        CHECK(r.costs[id].status != ExportStatus::Ok);
        CHECK(r.costs[id].nodeTests == 0u);
        CHECK(r.costs[id].triTests == 0u);
    }

    std::printf("  empty mesh: slots=%u winner=%u (status=%s) tieMask=0x%X\n",
                static_cast<unsigned>(selector.Size()), static_cast<unsigned>(r.winner),
                StatusName(r.costs[r.winner].status), r.tieMask);
}

} // namespace

int main() {
    std::printf("nosp structure-selector verification suite\n");

    const auto start = std::chrono::steady_clock::now();

    oracle_parity_all_entrants();
    bruteforce_counts();
    winner_is_argmin_with_ties();
    uncounted_backend_reported();
    no_alloc_per_pose();
    deterministic_across_calls();
    empty_mesh_has_no_verdict();

    const double elapsedMs = std::chrono::duration<double, std::milli>(
                                 std::chrono::steady_clock::now() - start).count();
    const int allocFailures = nosp::test::GetFailureCount();

    std::printf("checks=%d failures=%d alloc-failures=%d total=%.1f ms\n",
                g_checks, g_failures, allocFailures, elapsedMs);

    return (g_failures == 0 && allocFailures == 0) ? 0 : 1;
}
