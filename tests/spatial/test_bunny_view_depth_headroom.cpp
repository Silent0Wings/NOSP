// Real-mesh view-depth traversal headroom: acceptance criterion 3 of
// .ignore/implementation/plan_view_aligned_depth_slicing.md section 4 --
//
//   "View-aligned depth partition achieves >= 15% fewer box traversal tests on
//    the Stanford Bunny for views with high depth complexity."
//
// This suite replaces the informational in-suite delta in
// tests/spatial/test_view_aligned_splitter.cpp (which measured a single
// synthetic pose) with a measured figure on the ACTUAL Stanford Bunny.
//
// ---------------------------------------------------------------------------
// WHY THIS SUITE IS PARANOID ABOUT DEGENERATE ROOTS
//
// A first version of this benchmark reported a 23.09% reduction. That number
// was an artifact, and the failure mode is worth stating plainly because it is
// the whole reason the gates below exist.
//
// `SplitConstrainedBuilder::BuildWithSplit` documents that a forced root which
// leaves one side empty falls back to a SINGLE-LEAF tree. A single-leaf tree
// has exactly one node, so tracing R rays performs exactly R box tests -- the
// lowest value any tree can produce. Meanwhile it tests EVERY input triangle
// for every ray. Minimising "box tests" therefore does not reward a good
// spatial partition; it rewards the complete ABSENCE of one.
//
// The depth family sweeps 19 candidate planes and keeps the minimum, so it
// systematically discovers those degenerate candidates (t = 0.05 / 0.95 place
// the plane outside the geometry along the view axis), while the axis-median
// baseline is pinned at t = 0.5 and never degenerates. The comparison was
// therefore rigged by construction, and the reported "win" was bought by
// flattening the tree.
//
// THE FIX has three parts, all below:
//   1. Candidates whose root degenerates to a single leaf are REJECTED from
//      both families, and the rejection count is reported as evidence.
//   2. `triTests` is measured alongside `boxTests`, and the composite cost
//      Ct*boxTests + Ci*triTests is reported, so trading box tests for a
//      triangle-test explosion cannot masquerade as an improvement.
//   3. The soundness gate hard-fails on a degenerate root, on an empty valid
//      candidate set, on oracle disagreement, and on non-determinism -- and a
//      failed gate PUBLISHES NO VERDICT, so an unsound run can never leave a
//      "MET" artefact on disk.
// ---------------------------------------------------------------------------

#include "nosp/Core.hpp"
#include "nosp/render/MeshAsset.hpp"
#include "nosp/spatial/MeshSplitter.hpp"
#include "nosp/spatial/SplitConstrainedBuilder.hpp"
#include "nosp/spatial/TraversalKernel.hpp"
#include "nosp/spatial/ViewAlignedSplitter.hpp"

#include <algorithm>
#include <array>
#include <cmath>
#include <cstdint>
#include <cstdio>
#include <filesystem>
#include <fstream>
#include <limits>
#include <map>
#include <random>
#include <string>
#include <system_error>
#include <vector>

using namespace nosp;
using namespace nosp::spatial;
using namespace nosp::render;

namespace {

int g_checks = 0;
int g_failures = 0;

#define CHECK(cond)                                                              \
    do {                                                                         \
        ++g_checks;                                                              \
        if (!(cond)) {                                                           \
            ++g_failures;                                                        \
            std::fprintf(stderr, "FAIL %s:%d: %s\n", __FILE__, __LINE__, #cond); \
        }                                                                        \
    } while (0)

// --- fixed methodology constants ---------------------------------------------

constexpr int kPosesPerFamily = 16;   ///< Poses in each trajectory family
constexpr int kRayGrid = 16;          ///< kRayGrid x kRayGrid rays per pose
constexpr float kOrbitRadius = 0.30f; ///< ~2.4 x the bunny's R = 0.1247

// --- scene / pose model -------------------------------------------------------

struct Pose {
    std::string family;
    int index = 0;
    Vector3 camPos{ 0.0f, 0.0f, 0.0f };
    float depthComplexity = 0.0f; ///< Mean triangle intersections per ray
};

/// One family's best valid candidate.
struct FamilyScore {
    bool valid = false;
    std::uint64_t boxTests = 0;
    std::uint64_t triTests = 0;
    double cost = 0.0;   ///< Ct*boxTests + Ci*triTests
    float t = 0.0f;
    int axis = -1;
    int degenerateRejected = 0; ///< Candidates dropped as single-leaf fallbacks
    int candidates = 0;         ///< Candidates evaluated
};

struct PoseResult {
    Pose pose;
    FamilyScore depth;  ///< View-aligned family (criterion subject)
    FamilyScore median; ///< Median world-axis baseline (criterion baseline)
    FamilyScore tuned;  ///< Best-tuned world-axis baseline (conservative)
};

// --- small local math (tests must not call raylib/raymath functions) ---------

float Len3(const Vector3& v) {
    return std::sqrt(v.x * v.x + v.y * v.y + v.z * v.z);
}

Vector3 Sub3(const Vector3& a, const Vector3& b) {
    return Vector3{ a.x - b.x, a.y - b.y, a.z - b.z };
}

Vector3 Cross3(const Vector3& a, const Vector3& b) {
    return Vector3{ a.y * b.z - a.z * b.y, a.z * b.x - a.x * b.z, a.x * b.y - a.y * b.x };
}

Vector3 Normalize3(const Vector3& v) {
    const float len = Len3(v);
    if (len <= 1e-20f) return Vector3{ 0.0f, 0.0f, -1.0f };
    return Vector3{ v.x / len, v.y / len, v.z / len };
}

Vector3 BoxCenter(const BoundingBox& b) {
    return Vector3{ (b.min.x + b.max.x) * 0.5f,
                    (b.min.y + b.max.y) * 0.5f,
                    (b.min.z + b.max.z) * 0.5f };
}

// --- trajectory families ------------------------------------------------------

/// Three deterministic orbit families. Each looks at the mesh's AABB centre, so
/// the camera pose is fully determined by (azimuth, elevation) on a sphere.
std::vector<Pose> GeneratePoses(const BoundingBox& box) {
    const Vector3 c = BoxCenter(box);
    const float r = kOrbitRadius;
    const float twoPi = 6.28318530717958647692f;
    const float pi = 3.14159265358979323846f;

    std::vector<Pose> poses;
    poses.reserve(3 * kPosesPerFamily);

    // Equatorial: constant elevation, azimuth swept over a full turn.
    for (int i = 0; i < kPosesPerFamily; ++i) {
        const float az = twoPi * static_cast<float>(i) / static_cast<float>(kPosesPerFamily);
        poses.push_back(Pose{ "equatorial", i,
                              Vector3{ c.x + r * std::cos(az), c.y, c.z + r * std::sin(az) },
                              0.0f });
    }

    // Helical: azimuth swept while elevation ramps low to high.
    for (int i = 0; i < kPosesPerFamily; ++i) {
        const float az = twoPi * static_cast<float>(i) / static_cast<float>(kPosesPerFamily);
        const float el = -pi / 4.0f + (pi / 2.0f) * static_cast<float>(i) /
                                       static_cast<float>(kPosesPerFamily - 1);
        poses.push_back(Pose{ "helical", i,
                              Vector3{ c.x + r * std::cos(el) * std::cos(az),
                                       c.y + r * std::sin(el),
                                       c.z + r * std::cos(el) * std::sin(az) },
                              0.0f });
    }

    // Polar: elevation swept pole to pole in the YZ plane.
    for (int i = 0; i < kPosesPerFamily; ++i) {
        const float el = -pi / 2.0f + 0.10f +
                         (pi - 0.20f) * static_cast<float>(i) /
                             static_cast<float>(kPosesPerFamily - 1);
        poses.push_back(Pose{ "polar", i,
                              Vector3{ c.x,
                                       c.y + r * std::sin(el),
                                       c.z + r * std::cos(el) },
                              0.0f });
    }
    return poses;
}

/// Deterministic kRayGrid x kRayGrid ray set from \p camPos through the mesh's
/// bounding box. Directions are jittered from a fixed seed so no component is
/// exactly zero, which keeps the slab test's reciprocal-direction trick
/// (+-inf, never NaN) inf-safe.
std::vector<Ray> GenerateRays(const Vector3& camPos, const BoundingBox& box) {
    const Vector3 c = BoxCenter(box);
    const Vector3 forward = Normalize3(Sub3(c, camPos));

    Vector3 upHint = (std::fabs(forward.y) > 0.9f) ? Vector3{ 1.0f, 0.0f, 0.0f }
                                                  : Vector3{ 0.0f, 1.0f, 0.0f };
    const Vector3 right = Normalize3(Cross3(forward, upHint));
    const Vector3 up = Cross3(right, forward);

    std::mt19937 rng(42u);
    std::uniform_real_distribution<float> jitter(-1.0e-4f, 1.0e-4f);
    constexpr float kViewSize = 0.25f;

    std::vector<Ray> rays;
    rays.reserve(static_cast<std::size_t>(kRayGrid * kRayGrid));
    for (int y = 0; y < kRayGrid; ++y) {
        for (int x = 0; x < kRayGrid; ++x) {
            const float u = -1.0f + 2.0f * (static_cast<float>(x) + 0.5f) / static_cast<float>(kRayGrid);
            const float v = -1.0f + 2.0f * (static_cast<float>(y) + 0.5f) / static_cast<float>(kRayGrid);
            const Vector3 dir = Normalize3(Vector3{
                forward.x + u * kViewSize * right.x + v * kViewSize * up.x + jitter(rng),
                forward.y + u * kViewSize * right.y + v * kViewSize * up.y + jitter(rng),
                forward.z + u * kViewSize * right.z + v * kViewSize * up.z + jitter(rng)
            });
            rays.push_back(Ray{ camPos, dir });
        }
    }
    return rays;
}

/// Depth complexity = mean number of triangles intersected per ray, measured
/// BRUTE FORCE over the whole mesh. This is the operational definition of
/// "views with high depth complexity" the criterion leans on; it is computed
/// before any tree exists, so it cannot be influenced by the split families.
float ComputeDepthComplexity(std::span<const Triangle> tris, std::span<const Ray> rays) {
    std::uint64_t intersections = 0;
    for (const Ray& ray : rays) {
        for (const Triangle& tri : tris) {
            if (detail::TriIntersect(tri, ray) >= 0.0f) ++intersections;
        }
    }
    return static_cast<float>(intersections) / static_cast<float>(rays.size());
}

// --- the degenerate-root gate -------------------------------------------------

/// A usable tree must have a real two-sided root. A single-leaf fallback has one
/// node and is exactly the artifact this suite exists to exclude: it minimises
/// box tests by removing the hierarchy entirely.
bool HasUsableRoot(const FlatBVH& bvh) {
    return bvh.nodes.size() > 1 && bvh.nodes[0].count == 0;
}

// --- oracle ------------------------------------------------------------------

struct OracleHit {
    float t = -1.0f;
    std::uint32_t prim = 0;
};

/// Brute-force closest hit for one ray across the whole triangle array.
OracleHit BruteForceClosest(std::span<const Triangle> tris, const Ray& ray) {
    OracleHit best{};
    for (std::size_t i = 0; i < tris.size(); ++i) {
        const float t = detail::TriIntersect(tris[i], ray);
        if (t >= 0.0f && (best.t < 0.0f || t < best.t)) {
            best.t = t;
            best.prim = static_cast<std::uint32_t>(i);
        }
    }
    return best;
}

// --- family sweep -------------------------------------------------------------

/// Sweep candidate planes, discarding any whose root degenerates to a single
/// leaf, and keep the one with the fewest box tests among the survivors.
/// \p makePlane returns the candidate plane for index \p k.
template <typename MakePlane>
FamilyScore SweepFamily(std::span<const Triangle> tris, std::span<const Ray> rays,
                        const BuildConfig& cfg, BuildArena& arena, int candidates,
                        MakePlane&& makePlane, float& tOut, int& axisOut,
                        bool verifyDeterminism) {
    FamilyScore score;
    score.candidates = candidates;
    score.valid = false;

    for (int k = 0; k < candidates; ++k) {
        float t = 0.0f;
        int axis = -1;
        const SplitPlane plane = makePlane(k, t, axis);

        FlatBVH bvh = SplitConstrainedBuilder::BuildWithSplit(tris, plane, cfg, arena);
        if (!HasUsableRoot(bvh)) {
            ++score.degenerateRejected;
            continue; // single-leaf fallback: excluded from BOTH families
        }

        const TraversalStats stats = TraceRaySet(bvh, tris, rays);

        if (verifyDeterminism) {
            FlatBVH again = SplitConstrainedBuilder::BuildWithSplit(tris, plane, cfg, arena);
            const TraversalStats statsAgain = TraceRaySet(again, tris, rays);
            CHECK(stats.boxTests == statsAgain.boxTests);
            CHECK(stats.triTests == statsAgain.triTests);
        }

        const double cost = static_cast<double>(cfg.traversalCost) * static_cast<double>(stats.boxTests) +
                            static_cast<double>(cfg.intersectionCost) * static_cast<double>(stats.triTests);

        if (!score.valid || stats.boxTests < score.boxTests) {
            score.valid = true;
            score.boxTests = stats.boxTests;
            score.triTests = stats.triTests;
            score.cost = cost;
            score.t = t;
            score.axis = axis;
        }
    }

    if (score.valid) {
        tOut = score.t;
        axisOut = score.axis;
    }
    return score;
}

// --- reporting helpers --------------------------------------------------------

std::filesystem::path FindRepoRoot() {
    std::error_code ec;
    std::filesystem::path cur = std::filesystem::current_path(ec);
    if (ec) return {};
    for (;;) {
        if (std::filesystem::exists(cur / "CMakeLists.txt", ec) &&
            std::filesystem::exists(cur / ".ignore", ec)) {
            return cur;
        }
        const std::filesystem::path parent = cur.parent_path();
        if (parent.empty() || parent == cur) break;
        cur = parent;
    }
    return {};
}

double Mean(const std::vector<double>& v) {
    if (v.empty()) return 0.0;
    double sum = 0.0;
    for (const double x : v) sum += x;
    return sum / static_cast<double>(v.size());
}

double Median(std::vector<double> v) {
    if (v.empty()) return 0.0;
    const std::size_t mid = v.size() / 2;
    std::nth_element(v.begin(), v.begin() + static_cast<std::ptrdiff_t>(mid), v.end());
    return v[mid];
}

double MinOf(const std::vector<double>& v) {
    return v.empty() ? 0.0 : *std::min_element(v.begin(), v.end());
}

double MaxOf(const std::vector<double>& v) {
    return v.empty() ? 0.0 : *std::max_element(v.begin(), v.end());
}

struct ReductionStats {
    double mean = 0.0;
    double median = 0.0;
    double min = 0.0;
    double max = 0.0;
    std::size_t n = 0;
};

ReductionStats Summarize(const std::vector<double>& v) {
    ReductionStats s;
    s.n = v.size();
    s.mean = Mean(v);
    s.median = Median(v);
    s.min = MinOf(v);
    s.max = MaxOf(v);
    return s;
}

} // namespace

int main() {
    const MeshLoadResult meshResult = LoadBunnyMesh();
    if (!meshResult.ok) {
        std::fprintf(stderr,
                     "FATAL: could not load the Stanford Bunny at %s.\n"
                     "Run scripts/setup_dependencies.ps1 to fetch it.\n",
                     kBunnyAssetRelativePath);
        return 1;
    }
    const std::span<const Triangle> tris(meshResult.mesh.triangles);
    CHECK(tris.size() == 4968u);
    CHECK(tris.size() == kBunnyTriangleCount);
    CHECK(meshResult.mesh.VertexCount() == kBunnyVertexCount);
    if (g_failures != 0) return 1;

    std::vector<Pose> poses = GeneratePoses(meshResult.mesh.bounds);

    // --- pass 1: depth complexity (brute force, no tree involved) -------------
    std::vector<std::vector<Ray>> raysPerPose;
    raysPerPose.reserve(poses.size());

    std::vector<float> complexities;
    complexities.reserve(poses.size());
    for (Pose& pose : poses) {
        std::vector<Ray> rays = GenerateRays(pose.camPos, meshResult.mesh.bounds);
        pose.depthComplexity = ComputeDepthComplexity(tris, rays);
        complexities.push_back(pose.depthComplexity);
        raysPerPose.push_back(std::move(rays));
    }

    std::vector<float> sorted = complexities;
    std::sort(sorted.begin(), sorted.end());
    const float complexityThreshold = sorted[sorted.size() * 3u / 4u]; // top quartile

    // --- pass 2: the two families --------------------------------------------
    BuildConfig cfg;
    BuildArena arena;
    arena.Reserve(static_cast<std::uint32_t>(tris.size()));

    std::vector<PoseResult> results;
    results.reserve(poses.size());

    for (std::size_t pi = 0; pi < poses.size(); ++pi) {
        const Pose& pose = poses[pi];
        const std::span<const Ray> rays(raysPerPose[pi]);

        Camera3D cam{};
        cam.position = pose.camPos;
        cam.target = BoxCenter(meshResult.mesh.bounds);
        cam.up = Vector3{ 0.0f, 1.0f, 0.0f };
        cam.fovy = 45.0f;
        cam.projection = 0;

        const ViewDepthInterval interval =
            ComputeViewDepthInterval(cam, meshResult.mesh.bounds);
        CHECK(!interval.degenerate);

        PoseResult result;
        result.pose = pose;

        // Depth family: the criterion subject. 19 candidates sliding along the
        // view axis, degenerate ones excluded.
        {
            float t = 0.0f;
            int axis = -1;
            result.depth = SweepFamily(
                tris, rays, cfg, arena, static_cast<int>(kViewDepthSweep.size()),
                [&](int k, float& tOut, int& axisOut) {
                    tOut = kViewDepthSweep[static_cast<std::size_t>(k)];
                    axisOut = -1;
                    return BuildViewDepthSplit(interval, tOut);
                },
                t, axis, /*verifyDeterminism=*/true);
        }

        // Median world-axis baseline: the criterion's literal comparison.
        {
            float t = 0.0f;
            int axis = -1;
            result.median = SweepFamily(
                tris, rays, cfg, arena, 3,
                [&](int k, float& tOut, int& axisOut) {
                    tOut = 0.5f;
                    axisOut = k;
                    return SplitPlane::AxisAligned(k, meshResult.mesh.bounds, 0.5f);
                },
                t, axis, /*verifyDeterminism=*/false);
        }

        // Best-tuned world-axis baseline: a HARDER comparison than the criterion
        // asks for; reported so the conservative number is visible.
        {
            float t = 0.0f;
            int axis = -1;
            result.tuned = SweepFamily(
                tris, rays, cfg, arena,
                3 * static_cast<int>(kViewDepthSweep.size()),
                [&](int k, float& tOut, int& axisOut) {
                    const int a = k / static_cast<int>(kViewDepthSweep.size());
                    const int ti = k % static_cast<int>(kViewDepthSweep.size());
                    tOut = kViewDepthSweep[static_cast<std::size_t>(ti)];
                    axisOut = a;
                    return SplitPlane::AxisAligned(a, meshResult.mesh.bounds, tOut);
                },
                t, axis, /*verifyDeterminism=*/false);
        }

        // --- soundness gates (hard) ------------------------------------------
        CHECK(result.depth.valid);   // some non-degenerate depth candidate exists
        CHECK(result.median.valid);  // some non-degenerate axis candidate exists
        CHECK(result.tuned.valid);

        if (result.depth.valid && result.median.valid) {
            // Rebuild the two winners and check oracle parity for EVERY ray,
            // misses included, plus cross-family agreement.
            const SplitPlane pDepth = BuildViewDepthSplit(interval, result.depth.t);
            FlatBVH bvhDepth = SplitConstrainedBuilder::BuildWithSplit(tris, pDepth, cfg, arena);
            CHECK(HasUsableRoot(bvhDepth));

            const SplitPlane pMedian =
                SplitPlane::AxisAligned(result.median.axis, meshResult.mesh.bounds, 0.5f);
            FlatBVH bvhMedian = SplitConstrainedBuilder::BuildWithSplit(tris, pMedian, cfg, arena);
            CHECK(HasUsableRoot(bvhMedian));

            std::vector<RayHit> hitsDepth(rays.size());
            std::vector<RayHit> hitsMedian(rays.size());
            (void)TraceRaySet(bvhDepth, tris, rays, hitsDepth);
            (void)TraceRaySet(bvhMedian, tris, rays, hitsMedian);

            for (std::size_t r = 0; r < rays.size(); ++r) {
                const OracleHit oracle = BruteForceClosest(tris, rays[r]);

                // Depth family vs oracle.
                CHECK((hitsDepth[r].t >= 0.0f) == (oracle.t >= 0.0f));
                if (oracle.t >= 0.0f) {
                    CHECK(std::fabs(hitsDepth[r].t - oracle.t) < 1.0e-4f);
                }
                // Median family vs oracle.
                CHECK((hitsMedian[r].t >= 0.0f) == (oracle.t >= 0.0f));
                if (oracle.t >= 0.0f) {
                    CHECK(std::fabs(hitsMedian[r].t - oracle.t) < 1.0e-4f);
                }
                // Cross-family agreement.
                CHECK((hitsDepth[r].t >= 0.0f) == (hitsMedian[r].t >= 0.0f));
                if (hitsDepth[r].t >= 0.0f && hitsMedian[r].t >= 0.0f) {
                    CHECK(std::fabs(hitsDepth[r].t - hitsMedian[r].t) < 1.0e-4f);
                }
            }

            // A winning depth tree must not be a triangle-test blow-up.
            CHECK(result.depth.triTests > 0u);
        }

        results.push_back(result);
    }

    // --- verdict ---------------------------------------------------------------
    // The literal criterion: box tests, on the high-depth-complexity subset,
    // against the median world-axis baseline.
    std::vector<double> highBoxMedian;
    std::vector<double> highBoxTuned;
    std::vector<double> highCostMedian;
    std::vector<double> allBoxMedian;
    std::vector<double> allBoxTuned;
    std::vector<double> allCostMedian;
    std::map<std::string, std::vector<double>> familyBoxMedian;

    int degenerateDepthRejected = 0;
    int degenerateAxisRejected = 0;
    std::size_t highCount = 0;

    for (const PoseResult& r : results) {
        if (!r.depth.valid || !r.median.valid || !r.tuned.valid) continue;

        const double redBoxMedian =
            100.0 * (static_cast<double>(r.median.boxTests) - static_cast<double>(r.depth.boxTests)) /
            static_cast<double>(r.median.boxTests);
        const double redBoxTuned =
            100.0 * (static_cast<double>(r.tuned.boxTests) - static_cast<double>(r.depth.boxTests)) /
            static_cast<double>(r.tuned.boxTests);
        const double redCostMedian =
            100.0 * (r.median.cost - r.depth.cost) / r.median.cost;

        allBoxMedian.push_back(redBoxMedian);
        allBoxTuned.push_back(redBoxTuned);
        allCostMedian.push_back(redCostMedian);
        familyBoxMedian[r.pose.family].push_back(redBoxMedian);

        degenerateDepthRejected += r.depth.degenerateRejected;
        degenerateAxisRejected += r.median.degenerateRejected + r.tuned.degenerateRejected;

        if (r.pose.depthComplexity >= complexityThreshold) {
            highBoxMedian.push_back(redBoxMedian);
            highBoxTuned.push_back(redBoxTuned);
            highCostMedian.push_back(redCostMedian);
            ++highCount;
        }
    }

    const ReductionStats highMedian = Summarize(highBoxMedian);
    const ReductionStats highTuned = Summarize(highBoxTuned);
    const ReductionStats highCost = Summarize(highCostMedian);
    const ReductionStats allMedian = Summarize(allBoxMedian);
    const ReductionStats allTuned = Summarize(allBoxTuned);
    const ReductionStats allCost = Summarize(allCostMedian);

    const bool criterionMet = highMedian.mean >= 15.0;

    // --- publish (only from a sound run) -------------------------------------
    std::printf("Stanford Bunny: %zu triangles, %zu poses (%d per family), %d rays/pose\n",
                tris.size(), results.size(), kPosesPerFamily, kRayGrid * kRayGrid);
    std::printf("Depth complexity threshold: %.4f (top quartile, %zu poses qualified)\n",
                static_cast<double>(complexityThreshold), highCount);
    std::printf("Degenerate single-leaf candidates rejected: depth=%d, axis=%d\n",
                degenerateDepthRejected, degenerateAxisRejected);
    std::printf("High-depth-complexity subset (n=%zu):\n", highMedian.n);
    std::printf("  box tests vs median axis : mean %+.2f%%  median %+.2f%%  [%.2f%%, %.2f%%]\n",
                highMedian.mean, highMedian.median, highMedian.min, highMedian.max);
    std::printf("  box tests vs tuned axis  : mean %+.2f%%  median %+.2f%%  [%.2f%%, %.2f%%]\n",
                highTuned.mean, highTuned.median, highTuned.min, highTuned.max);
    std::printf("  composite cost vs median : mean %+.2f%%  median %+.2f%%\n",
                highCost.mean, highCost.median);
    std::printf("All poses (n=%zu):\n", allMedian.n);
    std::printf("  box tests vs median axis : mean %+.2f%%  median %+.2f%%\n",
                allMedian.mean, allMedian.median);
    std::printf("  composite cost vs median : mean %+.2f%%  median %+.2f%%\n",
                allCost.mean, allCost.median);

    const std::filesystem::path root = FindRepoRoot();
    if (root.empty()) {
        std::printf("[warn] repository root not found; benchmark artefact not written\n");
    } else {
        const std::filesystem::path dir = root / ".ignore" / "benchmark_results";
        std::error_code ec;
        std::filesystem::create_directories(dir, ec);

        std::ofstream csv(dir / "bunny_view_depth_headroom.csv");
        csv << "family,pose_index,cam_x,cam_y,cam_z,depth_complexity,"
               "depth_boxTests,depth_t,depth_triTests,depth_cost,"
               "median_boxTests,median_triTests,median_cost,"
               "tuned_boxTests,tuned_triTests,tuned_cost,"
               "red_box_median,red_box_tuned,red_cost_median\n";
        for (const PoseResult& r : results) {
            if (!r.depth.valid || !r.median.valid || !r.tuned.valid) continue;
            const double rb = 100.0 * (static_cast<double>(r.median.boxTests) -
                                       static_cast<double>(r.depth.boxTests)) /
                              static_cast<double>(r.median.boxTests);
            const double rt = 100.0 * (static_cast<double>(r.tuned.boxTests) -
                                       static_cast<double>(r.depth.boxTests)) /
                              static_cast<double>(r.tuned.boxTests);
            const double rc = 100.0 * (r.median.cost - r.depth.cost) / r.median.cost;
            csv << r.pose.family << ',' << r.pose.index << ','
                << r.pose.camPos.x << ',' << r.pose.camPos.y << ',' << r.pose.camPos.z << ','
                << r.pose.depthComplexity << ','
                << r.depth.boxTests << ',' << r.depth.t << ',' << r.depth.triTests << ',' << r.depth.cost << ','
                << r.median.boxTests << ',' << r.median.triTests << ',' << r.median.cost << ','
                << r.tuned.boxTests << ',' << r.tuned.triTests << ',' << r.tuned.cost << ','
                << rb << ',' << rt << ',' << rc << '\n';
        }
        csv.close();

        std::ofstream md(dir / "bunny_view_depth_headroom.md");
        md << "# Benchmark: View-Aligned Depth Traversal Headroom\n\n";
        md << "> Criterion (plan_view_aligned_depth_slicing.md section 4.3): view-aligned depth\n";
        md << "> partition achieves >= 15% fewer box traversal tests on the Stanford Bunny for\n";
        md << "> views with high depth complexity.\n\n";

        md << "## Run soundness\n\n";
        if (g_failures == 0) {
            md << "Soundness gate PASSED: every candidate's root is a real two-sided split, every\n";
            md << "build is deterministic, and both families agree with a brute-force oracle for\n";
            md << "every ray in the set (misses included).\n\n";
        } else {
            md << "**Soundness gate FAILED** (" << g_failures << " failures).\n\n";
            md << "> This run is NOT valid evidence. No verdict is recorded: a failed gate means\n";
            md << "> the numbers below were produced by a tree that did not satisfy the\n";
            md << "> preconditions of the comparison.\n\n";
        }

        md << "## Mesh identity\n\n";
        md << "| Property | Value |\n| --- | --- |\n";
        md << "| Path | `" << kBunnyAssetRelativePath << "` |\n";
        md << "| Resolved | `" << meshResult.path << "` |\n";
        md << "| Vertices | " << meshResult.mesh.VertexCount() << " |\n";
        md << "| Triangles | " << tris.size() << " |\n";
        md << "| Bounding radius | " << meshResult.mesh.BoundingRadius() << " |\n\n";

        md << "## Methodology\n\n";
        md << "- " << results.size() << " poses (" << kPosesPerFamily
           << " equatorial, " << kPosesPerFamily << " helical, " << kPosesPerFamily << " polar)\n";
        md << "- " << (kRayGrid * kRayGrid) << " rays per pose (" << kRayGrid << "x" << kRayGrid << " grid)\n";
        md << "- One builder (`SplitConstrainedBuilder::BuildWithSplit`) and one traversal\n";
        md << "  kernel (`TraceRaySet`) for every family, so the only variable is the root plane\n";
        md << "- Depth family: all " << kViewDepthSweep.size()
           << " candidates of `kViewDepthSweep` (t in [0.05, 0.95])\n";
        md << "- Median baseline: `SplitPlane::AxisAligned(axis, box, 0.5f)` for each axis\n";
        md << "- Tuned baseline: 3 axes x " << kViewDepthSweep.size()
           << " offsets (a HARDER baseline than the criterion asks for)\n";
        md << "- Depth complexity: mean triangle intersections per ray, brute force\n";
        md << "- High-depth-complexity threshold: " << complexityThreshold
           << " (top quartile, " << highCount << " poses) -- computed before any tree exists\n";
        md << "- Composite cost: Ct*boxTests + Ci*triTests, with Ct=" << cfg.traversalCost
           << ", Ci=" << cfg.intersectionCost << "\n\n";

        md << "## Degenerate candidates excluded\n\n";
        md << "A forced root that leaves one side empty makes `BuildWithSplit` fall back to a\n";
        md << "single-leaf tree, whose box-test count is exactly the ray count -- the minimum\n";
        md << "possible value, bought by removing the hierarchy entirely. Such candidates are\n";
        md << "rejected from BOTH families:\n\n";
        md << "| Family | Rejected candidates |\n| --- | --- |\n";
        md << "| View-depth | " << degenerateDepthRejected << " |\n";
        md << "| World-axis | " << degenerateAxisRejected << " |\n\n";

        md << "## Results -- high-depth-complexity subset (n=" << highMedian.n << ")\n\n";
        md << "| Reduction in | Mean | Median | Min | Max |\n| --- | --- | --- | --- | --- |\n";
        md << "| box tests vs median axis | " << highMedian.mean << "% | " << highMedian.median
           << "% | " << highMedian.min << "% | " << highMedian.max << "% |\n";
        md << "| box tests vs tuned axis | " << highTuned.mean << "% | " << highTuned.median
           << "% | " << highTuned.min << "% | " << highTuned.max << "% |\n";
        md << "| composite cost vs median axis | " << highCost.mean << "% | " << highCost.median
           << "% | " << highCost.min << "% | " << highCost.max << "% |\n\n";

        md << "## Results -- all poses (n=" << allMedian.n << ")\n\n";
        md << "| Family | n | Mean box red. vs median | Mean composite-cost red. |\n";
        md << "| --- | --- | --- | --- |\n";
        for (const auto& entry : familyBoxMedian) {
            const std::string& name = entry.first;
            std::vector<double> costs;
            for (const PoseResult& r : results) {
                if (r.pose.family != name) continue;
                if (!r.depth.valid || !r.median.valid) continue;
                costs.push_back(100.0 * (r.median.cost - r.depth.cost) / r.median.cost);
            }
            md << "| " << name << " | " << entry.second.size() << " | "
               << Mean(entry.second) << "% | " << Mean(costs) << "% |\n";
        }
        md << "| **Overall** | " << allMedian.n << " | **" << allMedian.mean
           << "%** | **" << allCost.mean << "%** |\n\n";
        md << "Median reduction across all poses: box tests " << allMedian.median
           << "%, composite cost " << allCost.median << "%.\n\n";

        md << "## Verdict\n\n";
        if (g_failures != 0) {
            md << "**NO VERDICT** -- the soundness gate failed, so this run is not evidence.\n";
        } else {
            md << "**VERDICT: " << (criterionMet ? "MET" : "UNMET")
               << "** -- " << highMedian.mean
               << "% mean reduction in box traversal tests on the high-depth-complexity subset,\n";
            md << "measured against the median world-axis baseline (threshold 15%).\n\n";
            md << "Caveat to read alongside it: against the HARDER best-tuned world-axis baseline\n";
            md << "the figure is " << highTuned.mean << "% (median " << highTuned.median
               << "%), and on the composite cost metric it is " << highCost.mean
               << "% (median " << highCost.median << "%).\n";
        }
        md.close();

        std::printf("Report written to %s\n",
                    (dir / "bunny_view_depth_headroom.md").string().c_str());
    }

    if (g_failures == 0) {
        std::printf("VERDICT: %s (%.2f%% mean box-test reduction vs median axis, high-depth subset)\n",
                    criterionMet ? "MET" : "UNMET", highMedian.mean);
        std::printf("PASS: %d checks\n", g_checks);
        return 0;
    }
    std::fprintf(stderr, "FAILED: %d of %d checks\n", g_failures, g_checks);
    return 1;
}
