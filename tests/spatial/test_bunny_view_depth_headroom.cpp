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
#include "nosp/spatial/FlatBvhValidate.hpp"
#include "nosp/spatial/MeshSplitter.hpp"
#include "nosp/spatial/SplitConstrainedBuilder.hpp"
#include "nosp/spatial/TraversalKernel.hpp"
#include "nosp/spatial/ViewAlignedSplitter.hpp"

#include <algorithm>
#include <array>
#include <cmath>
#include <cstdint>
#include <cstdio>
#include <cstdlib>
#include <filesystem>
#include <fstream>
#include <limits>
#include <map>
#include <random>
#include <string>
#include <system_error>
#include <vector>

#ifdef _WIN32
#ifndef NOMINMAX
#define NOMINMAX
#endif
#ifndef WIN32_LEAN_AND_MEAN
#define WIN32_LEAN_AND_MEAN
#endif
// raylib (via nosp/Core.hpp) declares Rectangle / CloseWindow / ShowCursor;
// only GetModuleFileNameW is needed here, so GDI and USER are excluded.
#ifndef NOGDI
#define NOGDI
#endif
#ifndef NOUSER
#define NOUSER
#endif
#include <windows.h>
#endif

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

/// One family's winner and its measurements.
///
/// SELECTION RULE (backlog `winner-selection-convention-diverges-from-labeler`,
/// plan_winner_selection_convention_diverges_from_labeler.md): the PRIMARY winner
/// -- `valid`, `boxTests`, `triTests`, `cost`, `t`, `axis` -- is the candidate
/// with the minimum composite cost Ct*boxTests + Ci*triTests. That is the rule
/// OptimalSliceEvaluator's ScoreFamilyCandidates uses for dataset labels
/// (strict less-than, first minimum wins). The former box-test minimum is kept
/// only as the labeled diagnostic `diag*` fields and feeds no headline.
///
/// `guarded*` is the winner under the PRODUCTION PRE-SCORING GUARD
/// (backlog `benchmark-gate-weaker-than-production-guard`): candidates that
/// MeshSplitter::ValidateSplit refuses at the 5% min-ratio are excluded before
/// the cost comparison, exactly as OptimalSliceEvaluator refuses them before
/// scoring. It is reported side by side with the two-sided primary winner.
struct FamilyScore {
    bool valid = false;
    std::uint64_t boxTests = 0;
    std::uint64_t triTests = 0;
    double cost = 0.0;   ///< Ct*boxTests + Ci*triTests of the primary winner
    float t = 0.0f;
    int axis = -1;
    int degenerateRejected = 0; ///< Candidates dropped as single-leaf fallbacks
    int candidates = 0;         ///< Candidates evaluated

    // --- spread and cost-winner bookkeeping (view-depth-root-plane diagnosis) --
    std::vector<double> candidateCosts; ///< Composite cost of every VALID candidate
    bool costValid = false;             ///< At least one candidate produced a usable tree
    double bestCost = 0.0;              ///< Minimum composite cost over valid candidates
    std::uint64_t costBoxTests = 0;     ///< boxTests of that min-cost candidate
    std::uint64_t costTriTests = 0;     ///< triTests of that min-cost candidate
    float costT = 0.0f;                 ///< t of that min-cost candidate
    int costAxis = -1;                  ///< axis of that candidate (-1 = view-aligned)

    // --- diagnostic: box-test minimum (the pre-convention rule; NOT a headline) --
    bool diagValid = false;
    std::uint64_t diagBoxTests = 0;
    std::uint64_t diagTriTests = 0;
    double diagCost = 0.0;
    float diagT = 0.0f;
    int diagAxis = -1;

    // --- production 5% guard: candidates refused before scoring are excluded ----
    int guardRejected = 0;              ///< Two-sided-or-built candidates refused by ValidateSplit
    bool guardedValid = false;          ///< Some guard-clean candidate produced a usable tree
    double guardedCost = 0.0;           ///< Min composite cost over guard-clean candidates
    std::uint64_t guardedBoxTests = 0;
    std::uint64_t guardedTriTests = 0;
    float guardedT = 0.0f;
    int guardedAxis = -1;

    /// True when this family has a primary (cost-selected) winner.
    [[nodiscard]] bool Usable() const noexcept { return valid && costValid; }
};

/// One (ok, box-test, composite-cost) triple picked from a PoseResult for a
/// report series. `ok == false` leaves the pose out of that series.
struct Pick {
    bool ok = false;
    double box = 0.0;
    double cost = 0.0;
};

/// Production pre-scoring guard on ONE plane: MeshSplitter::ValidateSplit at
/// its default 5% min-triangle ratio -- the guard OptimalSliceEvaluator
/// consults BEFORE a candidate may be scored -- plus the plane's worst-side
/// share. Build-free (classification only, no tree).
///
/// WHY THIS EXISTS: this suite's own degenerate gate accepts any TWO-SIDED
/// root, but ComputeViewDepthBand's window is the stricter 5% window, so a
/// uniform-sweep candidate can be valid HERE and still be rejected by the
/// production guard. Measuring the winners' verdicts lets the report say
/// whether a headline win rests on planes the evaluator would refuse, instead
/// of guessing from the band endpoints.
struct GuardOutcome {
    int rejected = 0;              ///< 1 when ValidateSplit != None (fails the guard)
    float worstSideRatio = 1.0f;   ///< min(left, right) / n of THIS plane
};

GuardOutcome GuardPlane(const SplitPlane& plane, std::span<const Triangle> tris,
                        std::vector<std::uint32_t>& scratch) {
    GuardOutcome g;
    for (std::size_t i = 0; i < scratch.size(); ++i) {
        scratch[i] = static_cast<std::uint32_t>(i);
    }
    std::uint32_t left = 0;
    MeshSplitter::ClassifyTriangles(plane, tris, scratch, left);
    const auto right = static_cast<std::uint32_t>(tris.size()) - left;
    const float n = static_cast<float>(tris.size());
    g.worstSideRatio =
        (n > 0.0f) ? std::min(static_cast<float>(left), static_cast<float>(right)) / n : 0.0f;
    g.rejected = (MeshSplitter::ValidateSplit(left, right) != SplitReject::None) ? 1 : 0;
    return g;
}

struct PoseResult {
    Pose pose;
    FamilyScore depth;  ///< View-aligned family (criterion subject)
    FamilyScore median; ///< Median world-axis baseline (criterion baseline)
    FamilyScore tuned;  ///< Best-tuned world-axis baseline (conservative)
    // --- view-depth-root-plane additions -------------------------------------
    FamilyScore depthlog;      ///< Same 19 view candidates, log-spaced in the band
    FamilyScore depthBand;     ///< PRODUCTION config: 19 uniform candidates INSIDE the band
    FamilyScore unconstrained; ///< UNCONSTRAINED default-SAH tree (root is free)
    float bandTMin = kMinViewDepthT; ///< Geometry band of this pose (diagnosis)
    float bandTMax = kMaxViewDepthT;
    bool bandDegenerate = true; ///< ComputeViewDepthBand found no usable band
    // Production 5% ValidateSplit verdicts of the winners quoted in the report
    // (measurements only -- see GuardPlane).
    GuardOutcome guardDepthBox, guardDepthCost, guardDepthLogBox;
    GuardOutcome guardMedianBox, guardTunedBox, guardTunedCost;
    GuardOutcome guardDepthBand;
};

/// Per-pose guard verdicts of every family winner quoted in the report
/// (box winner and cost winner where they differ). Fails no gate itself:
/// these are measurements for the report's "sweep/scoring artifact?" question.
void MeasureWinnerGuards(PoseResult& r, const ViewDepthInterval& interval,
                         const BoundingBox& box, std::span<const Triangle> tris) {
    std::vector<std::uint32_t> scratch(tris.size());
    if (r.depth.Usable()) {
        r.guardDepthBox = GuardPlane(BuildViewDepthSplit(interval, r.depth.t), tris, scratch);
        r.guardDepthCost = GuardPlane(BuildViewDepthSplit(interval, r.depth.costT), tris, scratch);
    }
    if (r.depthlog.Usable()) {
        r.guardDepthLogBox = GuardPlane(BuildViewDepthSplit(interval, r.depthlog.t), tris, scratch);
    }
    if (r.depthBand.Usable()) {
        r.guardDepthBand = GuardPlane(BuildViewDepthSplit(interval, r.depthBand.t), tris, scratch);
    }
    if (r.median.Usable()) {
        r.guardMedianBox =
            GuardPlane(SplitPlane::AxisAligned(r.median.axis, box, 0.5f), tris, scratch);
    }
    if (r.tuned.Usable()) {
        r.guardTunedBox =
            GuardPlane(SplitPlane::AxisAligned(r.tuned.axis, box, r.tuned.t), tris, scratch);
        r.guardTunedCost =
            GuardPlane(SplitPlane::AxisAligned(r.tuned.costAxis, box, r.tuned.costT),
                       tris, scratch);
    }
}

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

/// Same ray construction as GenerateRays, with a caller-supplied view size so
/// a mesh whose scale differs from the bunny's can be covered by the grid.
/// The bunny path above is DELIBERATELY untouched (backlog: "keep the bunny's
/// existing pose/ray generation BYTE-UNCHANGED so its published numbers stay
/// comparable"); this copy only swaps the fixed kViewSize for \p viewSize, in
/// the identical arithmetic position, and is used solely by the contrast-mesh
/// pass.
std::vector<Ray> GenerateRaysScaled(const Vector3& camPos, const BoundingBox& box,
                                    float viewSize) {
    const Vector3 c = BoxCenter(box);
    const Vector3 forward = Normalize3(Sub3(c, camPos));

    Vector3 upHint = (std::fabs(forward.y) > 0.9f) ? Vector3{ 1.0f, 0.0f, 0.0f }
                                                   : Vector3{ 0.0f, 1.0f, 0.0f };
    const Vector3 right = Normalize3(Cross3(forward, upHint));
    const Vector3 up = Cross3(right, forward);

    std::mt19937 rng(42u);
    std::uniform_real_distribution<float> jitter(-1.0e-4f, 1.0e-4f);

    std::vector<Ray> rays;
    rays.reserve(static_cast<std::size_t>(kRayGrid * kRayGrid));
    for (int y = 0; y < kRayGrid; ++y) {
        for (int x = 0; x < kRayGrid; ++x) {
            const float u = -1.0f + 2.0f * (static_cast<float>(x) + 0.5f) / static_cast<float>(kRayGrid);
            const float v = -1.0f + 2.0f * (static_cast<float>(y) + 0.5f) / static_cast<float>(kRayGrid);
            const Vector3 dir = Normalize3(Vector3{
                forward.x + u * viewSize * right.x + v * viewSize * up.x + jitter(rng),
                forward.y + u * viewSize * right.y + v * viewSize * up.y + jitter(rng),
                forward.z + u * viewSize * right.z + v * viewSize * up.z + jitter(rng)
            });
            rays.push_back(Ray{ camPos, dir });
        }
    }
    return rays;
}

/// Log-spaced candidates inside the geometry band: t_k = tMin * (tMax/tMin)^(k/(n-1)),
/// endpoints pinned EXACTLY to band.tMin / band.tMax (the uniform
/// BuildViewDepthSweep pins its endpoints the same way).
///
/// WHY: a linear t over the outer clamp [kMinViewDepthT, kMaxViewDepthT]
/// spends most of its 19 candidates on empty AABB volume -- the AABB-projected
/// interval is routinely much wider than the geometry along the view axis, so
/// equal steps in t are NOT equal steps in occupied depth. Log spacing
/// front-loads candidates toward the near end of the band.
///
/// Returns false (writing nothing usable) when the band is degenerate or
/// tMin <= 0: the geometric mean ratio is undefined at or below zero. The
/// guard is real, not theoretical -- kMinViewDepthT = 0.05 > 0 and
/// ComputeViewDepthBand never returns tMin below it, so it holds today, but
/// this function must not emit NaN/Inf planes if that invariant ever changes.
bool BuildLogBandSweep(std::span<float> out, const ViewDepthBand& band) {
    if (out.empty()) return false;
    if (band.degenerate) return false;
    if (!(band.tMin > 0.0f)) return false; // log spacing undefined at/below 0
    if (!(band.tMin < band.tMax)) return false;
    if (out.size() == 1) {
        out[0] = band.tMin;
        return true;
    }
    const double ratio = static_cast<double>(band.tMax) / static_cast<double>(band.tMin);
    const double inv = 1.0 / static_cast<double>(out.size() - 1);
    for (std::size_t k = 0; k < out.size(); ++k) {
        out[k] = static_cast<float>(static_cast<double>(band.tMin) *
                                    std::pow(ratio, inv * static_cast<double>(k)));
    }
    out.front() = band.tMin;
    out.back() = band.tMax;
    return true;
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

// --- the degenerate-root gate (hoisted to nosp::spatial::HasUsableRoot) ------

// --- the geometry-derived band audit (view-depth-degenerate-split-guard) -----

/// Per-pose outcome of building EVERY candidate of both candidate sets and
/// checking the root. Counts, not just booleans, so a run can publish the
/// before/after degenerate-candidate counts the backlog entry asks for.
struct PoseAudit {
    int rawCandidates = 0;   ///< Candidates from the frozen kViewDepthSweep table
    int rawSingleLeaf = 0;   ///< ... whose tree collapsed to a single leaf (pre-fix)
    int bandCandidates = 0;  ///< Candidates from ComputeViewDepthBand's sweep
    int bandSingleLeaf = 0;  ///< ... whose tree collapsed to a single leaf (post-fix)
    int bandGuardRejects = 0;///< ValidateSplit verdicts != None on band candidates
    bool bandMissing = false;///< ComputeViewDepthBand reported no usable band
};

/// Build one tree per candidate of BOTH sets for a pose and count single-leaf
/// roots, plus the partition-level guard verdict (MeshSplitter::ValidateSplit
/// on the classified counts -- the exact check OptimalSliceEvaluator consults
/// BEFORE scoring) for the band candidates. Build-only: no ray tracing, so the
/// audit stays cheap next to the benchmark passes around it.
///
/// The raw set is the pre-fix behaviour kept as the measurable "before": t
/// from kViewDepthSweep applied to the AABB-projected interval, which is what
/// put 133 of 912 bunny candidates outside the geometry. The band set is the
/// fix: ComputeViewDepthBand narrows the usable window to the triangle
/// CENTROID depth range (the quantity the classifier partitions on), so every
/// candidate must be two-sided BY CONSTRUCTION -- asserted, not assumed.
PoseAudit AuditPose(const std::span<const Triangle> tris,
                    const ViewDepthInterval& interval,
                    const BuildConfig& cfg, BuildArena& arena) {
    PoseAudit audit;
    const auto n = static_cast<int>(tris.size());

    for (const float t : kViewDepthSweep) {
        const SplitPlane plane = BuildViewDepthSplit(interval, t);
        const FlatBVH bvh = SplitConstrainedBuilder::BuildWithSplit(tris, plane, cfg, arena);
        ++audit.rawCandidates;
        if (!HasUsableRoot(bvh)) ++audit.rawSingleLeaf;
    }

    const ViewDepthBand band = ComputeViewDepthBand(interval, tris);
    if (band.degenerate) {
        audit.bandMissing = true; // a real mesh must always have a usable band
        return audit;
    }
    CHECK(band.tMin >= kMinViewDepthT);
    CHECK(band.tMax <= kMaxViewDepthT);
    CHECK(band.tMin < band.tMax);

    std::vector<float> sweep(kViewDepthSweep.size());
    const std::uint32_t written =
        BuildViewDepthSweep(sweep, static_cast<std::uint32_t>(sweep.size()), band);
    CHECK(written == static_cast<std::uint32_t>(sweep.size()));

    std::vector<std::uint32_t> idx(tris.size());
    for (std::uint32_t k = 0; k < written; ++k) {
        const SplitPlane plane = BuildViewDepthSplit(interval, sweep[k]);
        const FlatBVH bvh = SplitConstrainedBuilder::BuildWithSplit(tris, plane, cfg, arena);
        ++audit.bandCandidates;
        if (!HasUsableRoot(bvh)) ++audit.bandSingleLeaf;

        // Partition-level guard, evaluated exactly as the evaluator evaluates
        // it before a candidate may be scored.
        for (std::size_t i = 0; i < idx.size(); ++i) idx[i] = static_cast<std::uint32_t>(i);
        std::uint32_t leftCount = 0;
        MeshSplitter::ClassifyTriangles(plane, tris, idx, leftCount);
        const auto rightCount = static_cast<std::uint32_t>(n) - leftCount;
        if (MeshSplitter::ValidateSplit(leftCount, rightCount) != SplitReject::None) {
            ++audit.bandGuardRejects;
        }
    }
    return audit;
}

/// Deterministic orbit cameras looking at the AABB centre from 1.5x the bounds'
/// half-diagonal: the benchmark's fixed kOrbitRadius is tuned to the bunny's
/// scale, so the contrast meshes need their own radius to sit outside their
/// geometry.
std::vector<Camera3D> MakeAuditCameras(const BoundingBox& box, int count) {
    const Vector3 c{ (box.min.x + box.max.x) * 0.5f,
                     (box.min.y + box.max.y) * 0.5f,
                     (box.min.z + box.max.z) * 0.5f };
    const float hx = (box.max.x - box.min.x) * 0.5f;
    const float hy = (box.max.y - box.min.y) * 0.5f;
    const float hz = (box.max.z - box.min.z) * 0.5f;
    const float halfDiag = std::sqrt(hx * hx + hy * hy + hz * hz);
    const float radius = 1.5f * halfDiag;

    const float twoPi = 6.28318530717958647692f;
    const float pi = 3.14159265358979323846f;
    std::vector<Camera3D> cameras;
    cameras.reserve(static_cast<std::size_t>(count));
    for (int i = 0; i < count; ++i) {
        const float az = twoPi * static_cast<float>(i) / static_cast<float>(count);
        const float el = -pi / 4.0f + (pi / 2.0f) * (static_cast<float>(i % 4) / 3.0f);
        Camera3D cam{};
        cam.position = Vector3{ c.x + radius * std::cos(el) * std::cos(az),
                                c.y + radius * std::sin(el),
                                c.z + radius * std::cos(el) * std::sin(az) };
        cam.target = c;
        cam.up = Vector3{ 0.0f, 1.0f, 0.0f };
        cam.fovy = 45.0f;
        cam.projection = 0;
        cameras.push_back(cam);
    }
    return cameras;
}

/// Audit one mesh file over a deterministic pose ring: single-leaf counts for
/// the raw (pre-fix) and band (post-fix) candidate sets. Returns the totals;
/// CHECKs inside make any band degeneracy a hard failure at the pose it
/// happened on.
struct MeshAuditTotals {
    int poses = 0;
    int rawCandidates = 0;
    int rawSingleLeaf = 0;
    int bandCandidates = 0;
    int bandSingleLeaf = 0;
    int bandGuardRejects = 0;
    bool bandMissing = false;
};

MeshAuditTotals AuditMeshFile(const std::string& relativePath,
                              const BuildConfig& cfg, BuildArena& arena) {
    MeshAuditTotals totals;
    const std::string resolved = ResolveAssetPath(relativePath);
    CHECK(!resolved.empty());
    if (resolved.empty()) return totals;

    const MeshLoadResult loaded = LoadObjMesh(resolved);
    CHECK(loaded.ok);
    CHECK(!loaded.mesh.Empty());
    if (!loaded.ok || loaded.mesh.Empty()) return totals;

    const std::span<const Triangle> tris(loaded.mesh.triangles);
    for (const Camera3D& cam : MakeAuditCameras(loaded.mesh.bounds, 16)) {
        const ViewDepthInterval interval = ComputeViewDepthInterval(cam, loaded.mesh.bounds);
        CHECK(!interval.degenerate);
        if (interval.degenerate) continue;

        const PoseAudit a = AuditPose(tris, interval, cfg, arena);
        ++totals.poses;
        totals.rawCandidates += a.rawCandidates;
        totals.rawSingleLeaf += a.rawSingleLeaf;
        totals.bandCandidates += a.bandCandidates;
        totals.bandSingleLeaf += a.bandSingleLeaf;
        totals.bandGuardRejects += a.bandGuardRejects;
        totals.bandMissing = totals.bandMissing || a.bandMissing;
    }

    CHECK(!totals.bandMissing);
    CHECK(totals.bandCandidates == totals.poses * static_cast<int>(kViewDepthSweep.size()));
    CHECK(totals.bandSingleLeaf == 0);  // Done-when: no single-leaf root in the band
    CHECK(totals.bandGuardRejects == 0); // ... and none excluded by the guard either

    std::printf("band audit [%s]: %d poses x %zu candidates -- raw AABB sweep "
                "single-leaf: %d of %d (pre-fix), geometry-band sweep "
                "single-leaf: %d of %d, guard rejects: %d\n",
                relativePath.c_str(), totals.poses, kViewDepthSweep.size(),
                totals.rawSingleLeaf, totals.rawCandidates,
                totals.bandSingleLeaf, totals.bandCandidates,
                totals.bandGuardRejects);
    return totals;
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

// --- layout-contract gate (flatbvh-layout-contract-validator) ---------------

/// Hard gate run on every tree BEFORE it is traced: the shared validator
/// (node reachability, sibling-adjacent children, leaf ranges partitioning
/// [0, N)). A layout violation would make TraceRaySet silently undercount, so
/// a failure is a CHECK failure (which suppresses the verdict) and the caller
/// must not score the tree. Allocates: never call inside a no-alloc region.
bool GateLayout(const FlatBVH& bvh, std::size_t triCount, const char* label) {
    const FlatBvhLayoutError err =
        CheckFlatBVHLayout(bvh, static_cast<std::uint32_t>(triCount));
    CHECK(err == FlatBvhLayoutError::None);
    if (err != FlatBvhLayoutError::None) {
        std::fprintf(stderr, "  (layout contract failed for %s tree: %s)\n", label,
                     FlatBvhLayoutErrorName(err));
        return false;
    }
    return true;
}

// --- family sweep -------------------------------------------------------------

/// Sweep candidate planes, discarding any whose root degenerates to a single
/// leaf, and select the winner by MINIMUM COMPOSITE COST Ct*boxTests + Ci*triTests
/// -- the labeler's rule (OptimalSliceEvaluator::ScoreFamilyCandidates, strict
/// less-than, first minimum wins). \p makePlane returns the candidate plane for
/// index \p k.
///
/// Also records (without changing the primary winner):
///   * the box-test minimum, as the labeled diagnostic `diag*`;
///   * the production 5% guard verdict of every built candidate, and the
///     composite-cost winner over guard-clean candidates only (`guarded*`).
template <typename MakePlane>
FamilyScore SweepFamily(std::span<const Triangle> tris, std::span<const Ray> rays,
                        const BuildConfig& cfg, BuildArena& arena, int candidates,
                        MakePlane&& makePlane, float& tOut, int& axisOut,
                        bool verifyDeterminism) {
    FamilyScore score;
    score.candidates = candidates;
    score.valid = false;
    std::vector<std::uint32_t> guardScratch(tris.size());

    for (int k = 0; k < candidates; ++k) {
        float t = 0.0f;
        int axis = -1;
        const SplitPlane plane = makePlane(k, t, axis);

        FlatBVH bvh = SplitConstrainedBuilder::BuildWithSplit(tris, plane, cfg, arena);
        if (!GateLayout(bvh, tris.size(), "sweep candidate")) continue; // never scored

        // Production pre-scoring guard, evaluated on this candidate's plane.
        const bool guardOk = GuardPlane(plane, tris, guardScratch).rejected == 0;
        if (!guardOk) ++score.guardRejected;

        if (!HasUsableRoot(bvh)) {
            ++score.degenerateRejected;
            continue; // single-leaf fallback: excluded from EVERY selection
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

        // Spread sample: EVERY valid candidate's composite cost, so the
        // diagnosis can ask how much the root choice mattered at all.
        score.candidateCosts.push_back(cost);

        // Diagnostic: the box-test minimum (the pre-convention rule). Not a headline.
        if (!score.diagValid || stats.boxTests < score.diagBoxTests) {
            score.diagValid = true;
            score.diagBoxTests = stats.boxTests;
            score.diagTriTests = stats.triTests;
            score.diagCost = cost;
            score.diagT = t;
            score.diagAxis = axis;
        }

        // PRIMARY: composite-cost minimum, the labeler's rule.
        if (!score.costValid || cost < score.bestCost) {
            score.costValid = true;
            score.valid = true;
            score.bestCost = cost;
            score.costBoxTests = stats.boxTests;
            score.costTriTests = stats.triTests;
            score.costT = t;
            score.costAxis = axis;
            score.boxTests = stats.boxTests;
            score.triTests = stats.triTests;
            score.cost = cost;
            score.t = t;
            score.axis = axis;
        }

        // GUARDED: composite-cost minimum over guard-clean candidates only.
        if (guardOk && (!score.guardedValid || cost < score.guardedCost)) {
            score.guardedValid = true;
            score.guardedCost = cost;
            score.guardedBoxTests = stats.boxTests;
            score.guardedTriTests = stats.triTests;
            score.guardedT = t;
            score.guardedAxis = axis;
        }
    }

    if (score.valid) {
        tOut = score.t;
        axisOut = score.axis;
    }
    return score;
}

// --- contrast-mesh traversal comparison (view-depth-root-plane) ---------------

/// Poses on the mesh-scaled orbit ring used for the contrast meshes. 16 is the
/// same count AuditMeshFile already uses for these two files, so the traversal
/// comparison and the band audit cover identical viewpoints.
constexpr int kContrastPoses = 16;

/// One contrast mesh's full run: pose ring, ray sets, the four families plus
/// the unconstrained tree, all under the same soundness gates as the bunny.
struct ContrastRun {
    std::string name;     ///< Short label (file stem) for tables/CSV
    std::string path;     ///< Relative asset path as requested
    std::string resolved; ///< Absolute path actually loaded
    std::size_t triangles = 0;
    float viewSize = 0.0f;            ///< Ray-grid footprint (halfDiag / radius)
    float complexityThreshold = 0.0f; ///< Top-quartile cut, brute force, pre-tree
    std::size_t highCount = 0;        ///< Poses at/above that cut
    bool loaded = false;
    std::vector<PoseResult> results;
};

/// Full three-family (+ log band + unconstrained) traversal comparison on one
/// mesh, over MakeAuditCameras' mesh-scaled orbit ring.
///
/// METHODOLOGY NOTES (deliberate differences from the bunny pass):
///  * camera radius = 1.5 x half-diagonal (MakeAuditCameras), so the ray grid
///    is scaled to the mesh: viewSize = halfDiagonal / radius = 1/1.5 ~ 0.667.
///    The bunny's fixed kViewSize = 0.25 is tuned to ITS scale and would cover
///    only the centre of these meshes.
///  * depth complexity is computed BRUTE FORCE over every pose BEFORE any tree
///    is built (pass 1), then the top-quartile threshold is derived from it --
///    the same ordering the bunny methodology uses.
ContrastRun RunContrastMesh(const std::string& relativePath, const std::string& name,
                            const BuildConfig& cfg, BuildArena& arena,
                            int poses = kContrastPoses) {
    ContrastRun run;
    run.name = name;
    run.path = relativePath;

    const std::string resolved = ResolveAssetPath(relativePath);
    CHECK(!resolved.empty());
    if (resolved.empty()) return run;

    const MeshLoadResult loaded = LoadObjMesh(resolved);
    CHECK(loaded.ok);
    CHECK(!loaded.mesh.Empty());
    if (!loaded.ok || loaded.mesh.Empty()) return run;

    run.loaded = true;
    run.resolved = resolved;
    run.triangles = loaded.mesh.triangles.size();
    const std::span<const Triangle> tris(loaded.mesh.triangles);
    const BoundingBox& box = loaded.mesh.bounds;

    const float hx = (box.max.x - box.min.x) * 0.5f;
    const float hy = (box.max.y - box.min.y) * 0.5f;
    const float hz = (box.max.z - box.min.z) * 0.5f;
    const float halfDiag = std::sqrt(hx * hx + hy * hy + hz * hz);
    const float radius = 1.5f * halfDiag;       // MakeAuditCameras' radius
    const float viewSize = halfDiag / radius;   // grid covers the mesh, ~1/1.5
    run.viewSize = viewSize;

    const std::vector<Camera3D> cameras = MakeAuditCameras(box, poses);
    CHECK(cameras.size() == static_cast<std::size_t>(poses));

    // --- pass 1: depth complexity, brute force, NO tree exists yet -----------
    std::vector<std::vector<Ray>> raysPerPose;
    raysPerPose.reserve(cameras.size());
    std::vector<float> complexities;
    complexities.reserve(cameras.size());
    for (const Camera3D& cam : cameras) {
        std::vector<Ray> rays = GenerateRaysScaled(cam.position, box, viewSize);
        complexities.push_back(ComputeDepthComplexity(tris, rays));
        raysPerPose.push_back(std::move(rays));
    }
    std::vector<float> sorted = complexities;
    std::sort(sorted.begin(), sorted.end());
    run.complexityThreshold = sorted[sorted.size() * 3u / 4u]; // top quartile

    arena.Reserve(static_cast<std::uint32_t>(tris.size()));

    // --- pass 2: the families -------------------------------------------------
    for (std::size_t pi = 0; pi < cameras.size(); ++pi) {
        const Camera3D& cam = cameras[pi];
        const std::span<const Ray> rays(raysPerPose[pi]);

        Pose pose;
        pose.family = "orbit";
        pose.index = static_cast<int>(pi);
        pose.camPos = cam.position;
        pose.depthComplexity = complexities[pi];

        const ViewDepthInterval interval = ComputeViewDepthInterval(cam, box);
        CHECK(!interval.degenerate);
        if (interval.degenerate) continue;

        PoseResult result;
        result.pose = pose;

        // Depth family: the SAME 19 uniform candidates as the bunny pass
        // (kViewDepthSweep over the outer clamp), determinism-checked exactly
        // as the bunny's is.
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

        // Median world-axis baseline (t = 0.5 on each axis).
        {
            float t = 0.0f;
            int axis = -1;
            result.median = SweepFamily(
                tris, rays, cfg, arena, 3,
                [&](int k, float& tOut, int& axisOut) {
                    tOut = 0.5f;
                    axisOut = k;
                    return SplitPlane::AxisAligned(k, box, 0.5f);
                },
                t, axis, /*verifyDeterminism=*/false);
        }

        // Best-tuned world-axis baseline: 3 axes x 19 offsets.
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
                    return SplitPlane::AxisAligned(a, box, tOut);
                },
                t, axis, /*verifyDeterminism=*/false);
        }

        // Geometry band + the log-spaced fourth depth variant.
        {
            const ViewDepthBand band = ComputeViewDepthBand(interval, tris);
            CHECK(!band.degenerate);
            if (!band.degenerate) {
                CHECK(band.tMin >= kMinViewDepthT);
                CHECK(band.tMax <= kMaxViewDepthT);
                CHECK(band.tMin < band.tMax);
                result.bandTMin = band.tMin;
                result.bandTMax = band.tMax;
            }
            result.bandDegenerate = band.degenerate;

            if (!band.degenerate) {
                std::array<float, kDefaultViewDepthSteps> logT{};
                const bool logOk = BuildLogBandSweep(logT, band);
                CHECK(logOk);
                if (logOk) {
                    float t = 0.0f;
                    int axis = -1;
                    result.depthlog = SweepFamily(
                        tris, rays, cfg, arena, static_cast<int>(logT.size()),
                        [&](int k, float& tOut, int& axisOut) {
                            tOut = logT[static_cast<std::size_t>(k)];
                            axisOut = -1;
                            return BuildViewDepthSplit(interval, tOut);
                        },
                        t, axis, /*verifyDeterminism=*/false);
                    CHECK(result.depthlog.valid);
                    CHECK(result.depthlog.degenerateRejected == 0);
                }
            }
        }

        // Unconstrained default-SAH tree (root free).
        {
            const FlatBVH bvhUncon = SplitConstrainedBuilder::BuildDefaultSAH(tris, cfg, arena);
            const bool unconLayoutOk = GateLayout(bvhUncon, tris.size(), "unconstrained");
            const TraversalStats statsUncon = TraceRaySet(bvhUncon, tris, rays);
            result.unconstrained.valid = unconLayoutOk && HasUsableRoot(bvhUncon);
            CHECK(result.unconstrained.valid);
            result.unconstrained.candidates = 1;
            result.unconstrained.boxTests = statsUncon.boxTests;
            result.unconstrained.triTests = statsUncon.triTests;
            result.unconstrained.cost =
                CompositeTraversalCost(statsUncon, cfg.traversalCost, cfg.intersectionCost);
            result.unconstrained.costValid = result.unconstrained.valid;
            result.unconstrained.bestCost = result.unconstrained.cost;
            result.unconstrained.costBoxTests = statsUncon.boxTests;
            result.unconstrained.costTriTests = statsUncon.triTests;
            if (result.unconstrained.valid) {
                result.unconstrained.candidateCosts.push_back(result.unconstrained.cost);
            }
        }

        // Production 5% guard verdicts of this pose's winners (reported, not gated).
        MeasureWinnerGuards(result, interval, box, tris);

        // --- soundness gates (hard), mirroring the bunny pass ----------------
        CHECK(result.depth.valid);
        CHECK(result.median.valid);
        CHECK(result.tuned.valid);
        CHECK(result.depthlog.valid);
        // Degenerate-rejection counts are REPORTED (methodology section of the
        // root-plane report), never gated, for the uniform depth family: only
        // the band-derived variants are asserted two-sided above.

        if (result.depth.Usable() && result.median.Usable() && result.tuned.Usable() &&
            result.depthlog.Usable() && result.unconstrained.valid) {
            // Oracle: brute-force closest hit once per ray, then every family's
            // winning tree must reproduce it exactly (misses included).
            std::vector<OracleHit> oracle(rays.size());
            for (std::size_t r = 0; r < rays.size(); ++r) {
                oracle[r] = BruteForceClosest(tris, rays[r]);
            }

            const auto checkAgainstOracle = [&](const FlatBVH& bvh, bool forcedRoot,
                                                const char* label) {
                (void)GateLayout(bvh, tris.size(), label);
                if (forcedRoot) CHECK(HasUsableRoot(bvh));
                std::vector<RayHit> hits(rays.size());
                (void)TraceRaySet(bvh, tris, rays, hits);
                for (std::size_t r = 0; r < rays.size(); ++r) {
                    ++g_checks;
                    if ((hits[r].t >= 0.0f) != (oracle[r].t >= 0.0f)) {
                        ++g_failures;
                        std::fprintf(stderr, "FAIL oracle miss/hit mismatch [%s] pose %d ray %zu\n",
                                     label, pose.index, r);
                    } else if (oracle[r].t >= 0.0f &&
                               std::fabs(hits[r].t - oracle[r].t) >= 1.0e-4f) {
                        ++g_failures;
                        std::fprintf(stderr,
                                     "FAIL oracle t mismatch [%s] pose %d ray %zu: %.6f vs %.6f\n",
                                     label, pose.index, r,
                                     static_cast<double>(hits[r].t),
                                     static_cast<double>(oracle[r].t));
                    }
                }
            };

            // Box-test winners of every family.
            checkAgainstOracle(
                SplitConstrainedBuilder::BuildWithSplit(
                    tris, BuildViewDepthSplit(interval, result.depth.t), cfg, arena),
                true, "depth");
            checkAgainstOracle(
                SplitConstrainedBuilder::BuildWithSplit(
                    tris, BuildViewDepthSplit(interval, result.depthlog.t), cfg, arena),
                true, "depthlog");
            checkAgainstOracle(
                SplitConstrainedBuilder::BuildWithSplit(
                    tris, SplitPlane::AxisAligned(result.median.axis, box, 0.5f), cfg, arena),
                true, "median");
            checkAgainstOracle(
                SplitConstrainedBuilder::BuildWithSplit(
                    tris, SplitPlane::AxisAligned(result.tuned.axis, box, result.tuned.t),
                    cfg, arena),
                true, "tuned");
            // Cost winners, when they differ from the box-test winner -- the
            // report quotes their numbers, so they carry the same guarantee.
            checkAgainstOracle(
                SplitConstrainedBuilder::BuildWithSplit(
                    tris, BuildViewDepthSplit(interval, result.depth.costT), cfg, arena),
                true, "depth(cost)");
            checkAgainstOracle(
                SplitConstrainedBuilder::BuildWithSplit(
                    tris, BuildViewDepthSplit(interval, result.depthlog.costT), cfg, arena),
                true, "depthlog(cost)");
            checkAgainstOracle(
                SplitConstrainedBuilder::BuildWithSplit(
                    tris, SplitPlane::AxisAligned(result.median.costAxis, box, 0.5f),
                    cfg, arena),
                true, "median(cost)");
            checkAgainstOracle(
                SplitConstrainedBuilder::BuildWithSplit(
                    tris, SplitPlane::AxisAligned(result.tuned.costAxis, box, result.tuned.costT),
                    cfg, arena),
                true, "tuned(cost)");
            // The unconstrained reference.
            checkAgainstOracle(SplitConstrainedBuilder::BuildDefaultSAH(tris, cfg, arena),
                               false, "unconstrained");

            CHECK(result.depth.triTests > 0u);
        }

        run.results.push_back(result);
    }

    for (const PoseResult& r : run.results) {
        if (r.pose.depthComplexity >= run.complexityThreshold) ++run.highCount;
    }
    CHECK(run.results.size() == cameras.size());
    return run;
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

/// Where the report files go (ctest-rewrites-tracked-benchmark-artifacts). A routine
/// CTest run must not rewrite published evidence, so the default is `bench_out/` next to
/// the build tree (`<test exe dir>/../bench_out`), independent of the working directory.
/// Only an explicit NOSP_PUBLISH_EVIDENCE=1 writes into `.ignore/benchmark_results/`.
bool PublishEvidence() {
    const char* v = std::getenv("NOSP_PUBLISH_EVIDENCE");
    return v != nullptr && v[0] != '\0' && v[0] != '0';
}

/// Directory containing the running test executable, or empty when it cannot be read.
std::filesystem::path ExeDir() {
#ifdef _WIN32
    std::wstring buf(MAX_PATH, L'\0');
    for (;;) {
        const DWORD n = GetModuleFileNameW(nullptr, buf.data(), static_cast<DWORD>(buf.size()));
        if (n == 0) return {};
        if (n < buf.size()) {
            buf.resize(n);
            break;
        }
        buf.resize(buf.size() * 2);
    }
    return std::filesystem::path(buf).parent_path();
#else
    std::error_code ec;
    const std::filesystem::path exe = std::filesystem::read_symlink("/proc/self/exe", ec);
    if (ec) return {};
    return exe.parent_path();
#endif
}

std::filesystem::path EvidenceDir(const std::filesystem::path& root) {
    if (PublishEvidence()) return root / ".ignore" / "benchmark_results";
    const std::filesystem::path exeDir = ExeDir();
    if (exeDir.empty()) return root / "build" / "bench_out";
    return (exeDir / ".." / "bench_out").lexically_normal();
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

// --- per-mesh comparison summary (view-depth-root-plane report) ---------------

/// Every number the root-plane report needs for ONE mesh, derived from its
/// pose results. Metric convention (stated in the report too):
///   * BOX columns use each family's box-test winner (the suite's original
///     selection rule);
///   * COST columns use each family's composite-cost winner, so a cost
///     comparison is min-vs-min under that metric rather than one metric's
///     winner borrowed for the other.
/// Reductions are (baseline - view-aligned) / baseline in percent: POSITIVE
/// means the view-aligned family is better.
struct MeshSummary {
    std::string key;   ///< machine key (CSV column)
    std::string label; ///< display name
    std::string path;
    std::string resolved;
    std::size_t triangles = 0;
    std::size_t poses = 0;      ///< poses with a complete, valid family set
    std::size_t highCount = 0;  ///< ... at/above the top-quartile complexity cut
    float threshold = 0.0f;
    float viewSize = 0.0f;
    double bandTMinMean = 0.0; ///< mean geometry-band window (uniform depth)
    double bandTMaxMean = 0.0;

    // Mean absolute metrics over all valid poses.
    double boxDepth = 0.0, boxDepthLog = 0.0, boxMedian = 0.0, boxTuned = 0.0, boxUncon = 0.0;
    double triDepth = 0.0, triDepthLog = 0.0, triMedian = 0.0, triTuned = 0.0, triUncon = 0.0;
    double costDepth = 0.0, costDepthLog = 0.0, costMedian = 0.0, costTuned = 0.0, costUncon = 0.0;

    // Diagnosis (a): spread of the depth family's VALID candidates' costs,
    // mean over poses of the per-pose min/median/max and of max/min.
    double spreadMin = 0.0, spreadMed = 0.0, spreadMax = 0.0, spreadRatio = 0.0;
    double spreadLogMin = 0.0, spreadLogMed = 0.0, spreadLogMax = 0.0, spreadLogRatio = 0.0;

    // Reductions: all poses.
    ReductionStats boxVsMedian, boxVsTuned, boxVsUncon;
    ReductionStats costVsMedian, costVsTuned, costVsUncon;
    ReductionStats boxLogVsTuned, costLogVsTuned;
    ReductionStats boxLogVsUniform, costLogVsUniform;
    // Reductions: top-quartile (high depth complexity) subset.
    ReductionStats highBoxVsMedian, highBoxVsTuned, highBoxVsUncon;
    ReductionStats highCostVsMedian, highCostVsTuned, highCostVsUncon;
    ReductionStats highBoxLogVsTuned, highCostLogVsTuned;
    ReductionStats highBoxLogVsUniform, highCostLogVsUniform;

    // Poses where the view-aligned candidate strictly beats the best world axis.
    int winsBoxDepthTuned = 0, winsCostDepthTuned = 0;
    int winsBoxLogTuned = 0, winsCostLogTuned = 0;

    // Degenerate single-leaf candidates rejected per family (methodology).
    int degDepth = 0, degDepthLog = 0, degMedian = 0, degTuned = 0;

    // Production 5% ValidateSplit guard on the quoted winners: how many of the
    // `poses` winners would be refused by OptimalSliceEvaluator's pre-scoring
    // guard (reported to answer "artifact of the current sweep and scoring?").
    int guardFailDepthBox = 0, guardFailDepthCost = 0, guardFailDepthLogBox = 0;
    int guardFailMedianBox = 0, guardFailTunedBox = 0, guardFailTunedCost = 0;
    double worstSideDepthMean = 0.0; ///< mean min(left,right)/n of depth box winners
    double worstSideTunedMean = 0.0; ///< ... same, for tuned box winners
};

MeshSummary SummarizeMesh(const std::string& key, const std::string& label,
                          const std::string& path, const std::string& resolved,
                          std::size_t triangles, float viewSize,
                          const std::vector<PoseResult>& results, float threshold) {
    MeshSummary s;
    s.key = key;
    s.label = label;
    s.path = path;
    s.resolved = resolved;
    s.triangles = triangles;
    s.viewSize = viewSize;
    s.threshold = threshold;

    const auto complete = [](const PoseResult& r) {
        return r.depth.Usable() && r.median.Usable() && r.tuned.Usable() &&
               r.depthlog.Usable() && r.unconstrained.valid;
    };

    // Reduction selector: (baseline, viewAligned) -> percent, positive = view-aligned better.
    const auto collect = [&](bool highOnly, auto&& sel) {
        std::vector<double> v;
        for (const PoseResult& r : results) {
            if (!complete(r)) continue;
            if (highOnly && r.pose.depthComplexity < threshold) continue;
            v.push_back(sel(r));
        }
        return v;
    };
    const auto pct = [](double base, double viewAligned) {
        return 100.0 * (base - viewAligned) / base;
    };

    double sumBox[5] = { 0.0, 0.0, 0.0, 0.0, 0.0 };
    double sumTri[5] = { 0.0, 0.0, 0.0, 0.0, 0.0 };
    double sumCost[5] = { 0.0, 0.0, 0.0, 0.0, 0.0 };
    double sumBandMin = 0.0, sumBandMax = 0.0;
    int bandPoses = 0;

    for (const PoseResult& r : results) {
        if (!complete(r)) continue;
        ++s.poses;

        sumBox[0] += static_cast<double>(r.depth.boxTests);
        sumBox[1] += static_cast<double>(r.depthlog.boxTests);
        sumBox[2] += static_cast<double>(r.median.boxTests);
        sumBox[3] += static_cast<double>(r.tuned.boxTests);
        sumBox[4] += static_cast<double>(r.unconstrained.boxTests);
        sumTri[0] += static_cast<double>(r.depth.triTests);
        sumTri[1] += static_cast<double>(r.depthlog.triTests);
        sumTri[2] += static_cast<double>(r.median.triTests);
        sumTri[3] += static_cast<double>(r.tuned.triTests);
        sumTri[4] += static_cast<double>(r.unconstrained.triTests);
        sumCost[0] += r.depth.bestCost;
        sumCost[1] += r.depthlog.bestCost;
        sumCost[2] += r.median.bestCost;
        sumCost[3] += r.tuned.bestCost;
        sumCost[4] += r.unconstrained.bestCost;

        if (!r.bandDegenerate) {
            sumBandMin += static_cast<double>(r.bandTMin);
            sumBandMax += static_cast<double>(r.bandTMax);
            ++bandPoses;
        }

        // Candidate-cost spread of the two view-aligned families.
        const auto spreadOf = [](const FamilyScore& f, double& mn, double& md, double& mx,
                                 double& ratio) {
            if (f.candidateCosts.empty()) return;
            mn += MinOf(f.candidateCosts);
            md += Median(f.candidateCosts);
            mx += MaxOf(f.candidateCosts);
            const double lo = MinOf(f.candidateCosts);
            ratio += (lo > 0.0) ? MaxOf(f.candidateCosts) / lo : 1.0;
        };
        spreadOf(r.depth, s.spreadMin, s.spreadMed, s.spreadMax, s.spreadRatio);
        spreadOf(r.depthlog, s.spreadLogMin, s.spreadLogMed, s.spreadLogMax, s.spreadLogRatio);

        if (r.pose.depthComplexity >= threshold) ++s.highCount;

        if (r.depth.boxTests < r.tuned.boxTests) ++s.winsBoxDepthTuned;
        if (r.depth.bestCost < r.tuned.bestCost) ++s.winsCostDepthTuned;
        if (r.depthlog.boxTests < r.tuned.boxTests) ++s.winsBoxLogTuned;
        if (r.depthlog.bestCost < r.tuned.bestCost) ++s.winsCostLogTuned;

        s.degDepth += r.depth.degenerateRejected;
        s.degDepthLog += r.depthlog.degenerateRejected;
        s.degMedian += r.median.degenerateRejected;
        s.degTuned += r.tuned.degenerateRejected;

        s.guardFailDepthBox += r.guardDepthBox.rejected;
        s.guardFailDepthCost += r.guardDepthCost.rejected;
        s.guardFailDepthLogBox += r.guardDepthLogBox.rejected;
        s.guardFailMedianBox += r.guardMedianBox.rejected;
        s.guardFailTunedBox += r.guardTunedBox.rejected;
        s.guardFailTunedCost += r.guardTunedCost.rejected;
        s.worstSideDepthMean += static_cast<double>(r.guardDepthBox.worstSideRatio);
        s.worstSideTunedMean += static_cast<double>(r.guardTunedBox.worstSideRatio);
    }

    if (s.poses > 0) {
        for (double& x : sumBox) x /= static_cast<double>(s.poses);
        for (double& x : sumTri) x /= static_cast<double>(s.poses);
        for (double& x : sumCost) x /= static_cast<double>(s.poses);
        s.boxDepth = sumBox[0]; s.boxDepthLog = sumBox[1]; s.boxMedian = sumBox[2];
        s.boxTuned = sumBox[3]; s.boxUncon = sumBox[4];
        s.triDepth = sumTri[0]; s.triDepthLog = sumTri[1]; s.triMedian = sumTri[2];
        s.triTuned = sumTri[3]; s.triUncon = sumTri[4];
        s.costDepth = sumCost[0]; s.costDepthLog = sumCost[1]; s.costMedian = sumCost[2];
        s.costTuned = sumCost[3]; s.costUncon = sumCost[4];
        s.spreadMin /= s.poses; s.spreadMed /= s.poses; s.spreadMax /= s.poses;
        s.spreadRatio /= s.poses;
        s.spreadLogMin /= s.poses; s.spreadLogMed /= s.poses; s.spreadLogMax /= s.poses;
        s.spreadLogRatio /= s.poses;
        s.worstSideDepthMean /= s.poses;
        s.worstSideTunedMean /= s.poses;
    }
    if (bandPoses > 0) {
        s.bandTMinMean = sumBandMin / bandPoses;
        s.bandTMaxMean = sumBandMax / bandPoses;
    }

    // --- reductions ----------------------------------------------------------
    s.boxVsMedian = Summarize(collect(false, [&](const PoseResult& r) {
        return pct(static_cast<double>(r.median.boxTests), static_cast<double>(r.depth.boxTests)); }));
    s.boxVsTuned = Summarize(collect(false, [&](const PoseResult& r) {
        return pct(static_cast<double>(r.tuned.boxTests), static_cast<double>(r.depth.boxTests)); }));
    s.boxVsUncon = Summarize(collect(false, [&](const PoseResult& r) {
        return pct(static_cast<double>(r.unconstrained.boxTests), static_cast<double>(r.depth.boxTests)); }));
    s.costVsMedian = Summarize(collect(false, [&](const PoseResult& r) {
        return pct(r.median.bestCost, r.depth.bestCost); }));
    s.costVsTuned = Summarize(collect(false, [&](const PoseResult& r) {
        return pct(r.tuned.bestCost, r.depth.bestCost); }));
    s.costVsUncon = Summarize(collect(false, [&](const PoseResult& r) {
        return pct(r.unconstrained.bestCost, r.depth.bestCost); }));
    s.boxLogVsTuned = Summarize(collect(false, [&](const PoseResult& r) {
        return pct(static_cast<double>(r.tuned.boxTests), static_cast<double>(r.depthlog.boxTests)); }));
    s.costLogVsTuned = Summarize(collect(false, [&](const PoseResult& r) {
        return pct(r.tuned.bestCost, r.depthlog.bestCost); }));
    s.boxLogVsUniform = Summarize(collect(false, [&](const PoseResult& r) {
        return pct(static_cast<double>(r.depth.boxTests), static_cast<double>(r.depthlog.boxTests)); }));
    s.costLogVsUniform = Summarize(collect(false, [&](const PoseResult& r) {
        return pct(r.depth.bestCost, r.depthlog.bestCost); }));

    s.highBoxVsMedian = Summarize(collect(true, [&](const PoseResult& r) {
        return pct(static_cast<double>(r.median.boxTests), static_cast<double>(r.depth.boxTests)); }));
    s.highBoxVsTuned = Summarize(collect(true, [&](const PoseResult& r) {
        return pct(static_cast<double>(r.tuned.boxTests), static_cast<double>(r.depth.boxTests)); }));
    s.highBoxVsUncon = Summarize(collect(true, [&](const PoseResult& r) {
        return pct(static_cast<double>(r.unconstrained.boxTests), static_cast<double>(r.depth.boxTests)); }));
    s.highCostVsMedian = Summarize(collect(true, [&](const PoseResult& r) {
        return pct(r.median.bestCost, r.depth.bestCost); }));
    s.highCostVsTuned = Summarize(collect(true, [&](const PoseResult& r) {
        return pct(r.tuned.bestCost, r.depth.bestCost); }));
    s.highCostVsUncon = Summarize(collect(true, [&](const PoseResult& r) {
        return pct(r.unconstrained.bestCost, r.depth.bestCost); }));
    s.highBoxLogVsTuned = Summarize(collect(true, [&](const PoseResult& r) {
        return pct(static_cast<double>(r.tuned.boxTests), static_cast<double>(r.depthlog.boxTests)); }));
    s.highCostLogVsTuned = Summarize(collect(true, [&](const PoseResult& r) {
        return pct(r.tuned.bestCost, r.depthlog.bestCost); }));
    s.highBoxLogVsUniform = Summarize(collect(true, [&](const PoseResult& r) {
        return pct(static_cast<double>(r.depth.boxTests), static_cast<double>(r.depthlog.boxTests)); }));
    s.highCostLogVsUniform = Summarize(collect(true, [&](const PoseResult& r) {
        return pct(r.depth.bestCost, r.depthlog.bestCost); }));

    return s;
}

/// One mesh's block on stdout: everything the report transcribes, in one place.
void PrintMeshSummary(const MeshSummary& s) {
    std::printf("\n=== root-plane comparison: %s (%zu tris, %zu valid poses, %d rays/pose, "
                "viewSize=%.4f) ===\n",
                s.label.c_str(), s.triangles, s.poses, kRayGrid * kRayGrid,
                static_cast<double>(s.viewSize));
    std::printf("depth-complexity threshold: %.4f (top quartile, %zu poses qualified); "
                "mean geometry band t=[%.4f, %.4f]\n",
                static_cast<double>(s.threshold), s.highCount, s.bandTMinMean, s.bandTMaxMean);
    std::printf("mean boxTests (box winner)      : depth=%.1f depthlog=%.1f median=%.1f "
                "tuned=%.1f unconstrained=%.1f\n",
                s.boxDepth, s.boxDepthLog, s.boxMedian, s.boxTuned, s.boxUncon);
    std::printf("mean triTests (box winner)      : depth=%.1f depthlog=%.1f median=%.1f "
                "tuned=%.1f unconstrained=%.1f\n",
                s.triDepth, s.triDepthLog, s.triMedian, s.triTuned, s.triUncon);
    std::printf("mean composite cost (cost winner): depth=%.1f depthlog=%.1f median=%.1f "
                "tuned=%.1f unconstrained=%.1f\n",
                s.costDepth, s.costDepthLog, s.costMedian, s.costTuned, s.costUncon);
    std::printf("depth candidate cost spread (mean of per-pose min/median/max): "
                "uniform %.1f / %.1f / %.1f (max/min=%.3f); log %.1f / %.1f / %.1f (max/min=%.3f)\n",
                s.spreadMin, s.spreadMed, s.spreadMax, s.spreadRatio,
                s.spreadLogMin, s.spreadLogMed, s.spreadLogMax, s.spreadLogRatio);

    const auto line = [](const char* what, const ReductionStats& st) {
        std::printf("  %-28s n=%zu mean %+.3f%%  median %+.3f%%  [%.3f%%, %.3f%%]\n",
                    what, st.n, st.mean, st.median, st.min, st.max);
    };
    std::printf("BOX TESTS, all poses -- reduction of depth vs baseline (positive = depth better):\n");
    line("depth vs median axis", s.boxVsMedian);
    line("depth vs tuned axis", s.boxVsTuned);
    line("depth vs unconstrained SAH", s.boxVsUncon);
    line("depthlog vs tuned axis", s.boxLogVsTuned);
    line("depthlog vs uniform depth", s.boxLogVsUniform);
    std::printf("COMPOSITE COST, all poses -- reduction of depth vs baseline:\n");
    line("depth vs median axis", s.costVsMedian);
    line("depth vs tuned axis", s.costVsTuned);
    line("depth vs unconstrained SAH", s.costVsUncon);
    line("depthlog vs tuned axis", s.costLogVsTuned);
    line("depthlog vs uniform depth", s.costLogVsUniform);
    std::printf("BOX TESTS, top-quartile depth complexity (n=%zu):\n", s.highBoxVsTuned.n);
    line("depth vs median axis", s.highBoxVsMedian);
    line("depth vs tuned axis", s.highBoxVsTuned);
    line("depth vs unconstrained SAH", s.highBoxVsUncon);
    line("depthlog vs tuned axis", s.highBoxLogVsTuned);
    line("depthlog vs uniform depth", s.highBoxLogVsUniform);
    std::printf("COMPOSITE COST, top-quartile depth complexity (n=%zu):\n", s.highCostVsTuned.n);
    line("depth vs median axis", s.highCostVsMedian);
    line("depth vs tuned axis", s.highCostVsTuned);
    line("depth vs unconstrained SAH", s.highCostVsUncon);
    line("depthlog vs tuned axis", s.highCostLogVsTuned);
    line("depthlog vs uniform depth", s.highCostLogVsUniform);
    std::printf("pose wins vs best world-axis (tuned): box depth %d/%zu, depthlog %d/%zu; "
                "cost depth %d/%zu, depthlog %d/%zu\n",
                s.winsBoxDepthTuned, s.poses, s.winsBoxLogTuned, s.poses,
                s.winsCostDepthTuned, s.poses, s.winsCostLogTuned, s.poses);
    std::printf("degenerate single-leaf candidates rejected: depth=%d depthlog=%d "
                "median=%d tuned=%d\n",
                s.degDepth, s.degDepthLog, s.degMedian, s.degTuned);
    std::printf("production 5%% ValidateSplit guard on winners (would be refused / %zu): "
                "depth box %d, depth cost %d, depthlog box %d, median box %d, "
                "tuned box %d, tuned cost %d; mean worst-side share depth %.1f%%, "
                "tuned %.1f%%\n",
                s.poses, s.guardFailDepthBox, s.guardFailDepthCost, s.guardFailDepthLogBox,
                s.guardFailMedianBox, s.guardFailTunedBox, s.guardFailTunedCost,
                100.0 * s.worstSideDepthMean, 100.0 * s.worstSideTunedMean);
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

    // Accumulated two-sided-root audit over every pose of the benchmark ring
    // (both candidate sets), merged across poses by AuditPose below.
    PoseAudit bunnyAudit{};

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

        {
            const PoseAudit audit = AuditPose(tris, interval, cfg, arena);
            bunnyAudit.rawCandidates += audit.rawCandidates;
            bunnyAudit.rawSingleLeaf += audit.rawSingleLeaf;
            bunnyAudit.bandCandidates += audit.bandCandidates;
            bunnyAudit.bandSingleLeaf += audit.bandSingleLeaf;
            bunnyAudit.bandGuardRejects += audit.bandGuardRejects;
            bunnyAudit.bandMissing = bunnyAudit.bandMissing || audit.bandMissing;
        }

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

        // --- view-depth-root-plane additions (measurement only) ---------------
        // Geometry band of this pose: the window in which every t is two-sided
        // by construction (view-depth-degenerate-split-guard), and the domain of
        // the log-spaced variant below.
        {
            const ViewDepthBand band = ComputeViewDepthBand(interval, tris);
            CHECK(!band.degenerate);
            if (!band.degenerate) {
                CHECK(band.tMin >= kMinViewDepthT);
                CHECK(band.tMax <= kMaxViewDepthT);
                CHECK(band.tMin < band.tMax);
                result.bandTMin = band.tMin;
                result.bandTMax = band.tMax;
            }
            result.bandDegenerate = band.degenerate;

            // Fourth depth variant: the SAME 19 candidates, log-spaced inside
            // the geometry band instead of linear over the outer clamp.
            if (!band.degenerate) {
                std::array<float, kDefaultViewDepthSteps> logT{};
                const bool logOk = BuildLogBandSweep(logT, band);
                CHECK(logOk);
                if (logOk) {
                    float t = 0.0f;
                    int axis = -1;
                    result.depthlog = SweepFamily(
                        tris, rays, cfg, arena, static_cast<int>(logT.size()),
                        [&](int k, float& tOut, int& axisOut) {
                            tOut = logT[static_cast<std::size_t>(k)];
                            axisOut = -1;
                            return BuildViewDepthSplit(interval, tOut);
                        },
                        t, axis, /*verifyDeterminism=*/false);
                    CHECK(result.depthlog.valid);
                    // The band guarantees two-sidedness for EVERY t inside it,
                    // so no log candidate may collapse to a single leaf.
                    CHECK(result.depthlog.degenerateRejected == 0);
                }

                // PRODUCTION-CONFIG family (backlog criterion-measures-non-production-
                // depth-sweep): the 19 candidates OptimalSliceEvaluator actually scores
                // for a label, i.e. BuildViewDepthSweep(steps, band) with the band from
                // ComputeViewDepthBand (5% guard ratio). Same planes, same selection.
                std::array<float, kDefaultViewDepthSteps> bandT{};
                const std::uint32_t bandWritten =
                    BuildViewDepthSweep(bandT, kDefaultViewDepthSteps, band);
                CHECK(bandWritten == kDefaultViewDepthSteps);
                if (bandWritten == kDefaultViewDepthSteps) {
                    float t = 0.0f;
                    int axis = -1;
                    result.depthBand = SweepFamily(
                        tris, rays, cfg, arena, static_cast<int>(bandWritten),
                        [&](int k, float& tOut, int& axisOut) {
                            tOut = bandT[static_cast<std::size_t>(k)];
                            axisOut = -1;
                            return BuildViewDepthSplit(interval, tOut);
                        },
                        t, axis, /*verifyDeterminism=*/true);
                    CHECK(result.depthBand.valid);
                    CHECK(result.depthBand.degenerateRejected == 0);
                    // The production guard is a HARD gate on this family: every band
                    // candidate must pass ValidateSplit at 5%, or the band no longer
                    // matches what the evaluator scores.
                    CHECK(result.depthBand.guardRejected == 0);
                }
            }
        }

        // Unconstrained default-SAH tree: the root plane is NOT forced, so the
        // SAH recursion picks it. This is the reference that tells whether the
        // root choice matters at all after recursion.
        {
            const FlatBVH bvhUncon = SplitConstrainedBuilder::BuildDefaultSAH(tris, cfg, arena);
            const bool unconLayoutOk = GateLayout(bvhUncon, tris.size(), "unconstrained");
            const TraversalStats statsUncon = TraceRaySet(bvhUncon, tris, rays);
            result.unconstrained.valid = unconLayoutOk && HasUsableRoot(bvhUncon);
            CHECK(result.unconstrained.valid); // a real mesh must get a real root
            result.unconstrained.candidates = 1;
            result.unconstrained.boxTests = statsUncon.boxTests;
            result.unconstrained.triTests = statsUncon.triTests;
            result.unconstrained.cost =
                CompositeTraversalCost(statsUncon, cfg.traversalCost, cfg.intersectionCost);
            result.unconstrained.costValid = result.unconstrained.valid;
            result.unconstrained.bestCost = result.unconstrained.cost;
            result.unconstrained.costBoxTests = statsUncon.boxTests;
            result.unconstrained.costTriTests = statsUncon.triTests;
            if (result.unconstrained.valid) {
                result.unconstrained.candidateCosts.push_back(result.unconstrained.cost);
            }
        }

        // Production 5% guard verdicts of this pose's winners (reported, not gated).
        MeasureWinnerGuards(result, interval, meshResult.mesh.bounds, tris);

        // --- soundness gates (hard) ------------------------------------------
        CHECK(result.depth.valid);   // some non-degenerate depth candidate exists
        CHECK(result.median.valid);  // some non-degenerate axis candidate exists
        CHECK(result.tuned.valid);

        if (result.depth.valid && result.median.valid) {
            // Rebuild the two winners and check oracle parity for EVERY ray,
            // misses included, plus cross-family agreement.
            const SplitPlane pDepth = BuildViewDepthSplit(interval, result.depth.t);
            FlatBVH bvhDepth = SplitConstrainedBuilder::BuildWithSplit(tris, pDepth, cfg, arena);
            (void)GateLayout(bvhDepth, tris.size(), "depth winner");
            CHECK(HasUsableRoot(bvhDepth));

            const SplitPlane pMedian =
                SplitPlane::AxisAligned(result.median.axis, meshResult.mesh.bounds, 0.5f);
            FlatBVH bvhMedian = SplitConstrainedBuilder::BuildWithSplit(tris, pMedian, cfg, arena);
            (void)GateLayout(bvhMedian, tris.size(), "median winner");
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

        // Oracle parity for the production-config winner (same guarantee as the
        // other winners: every ray, misses included).
        if (result.depthBand.valid) {
            const FlatBVH bvhBand = SplitConstrainedBuilder::BuildWithSplit(
                tris, BuildViewDepthSplit(interval, result.depthBand.t), cfg, arena);
            (void)GateLayout(bvhBand, tris.size(), "depth-band winner");
            CHECK(HasUsableRoot(bvhBand));
            std::vector<RayHit> hitsBand(rays.size());
            (void)TraceRaySet(bvhBand, tris, rays, hitsBand);
            for (std::size_t r = 0; r < rays.size(); ++r) {
                const OracleHit oracle = BruteForceClosest(tris, rays[r]);
                CHECK((hitsBand[r].t >= 0.0f) == (oracle.t >= 0.0f));
                if (oracle.t >= 0.0f) {
                    CHECK(std::fabs(hitsBand[r].t - oracle.t) < 1.0e-4f);
                }
            }
        }

        results.push_back(result);
    }

    // --- band audit gates (Done-when: view-depth-degenerate-split-guard) -----
    // Every geometry-band candidate on the REAL bunny must have built a real
    // two-sided root, and the partition-level guard must not have excluded any
    // either -- "no BuildViewDepthSplit candidate within the documented t band
    // produces a single-leaf root ... or such candidates are provably excluded
    // before scoring". The raw AABB sweep's single-leaf count is the pre-fix
    // "before" number, kept and printed for the record (the evidence file
    // reports 133 of 912 for this ring).
    CHECK(!bunnyAudit.bandMissing);
    CHECK(bunnyAudit.rawCandidates ==
          static_cast<int>(poses.size()) * static_cast<int>(kViewDepthSweep.size()));
    CHECK(bunnyAudit.bandCandidates == bunnyAudit.rawCandidates);
    CHECK(bunnyAudit.bandSingleLeaf == 0);
    CHECK(bunnyAudit.bandGuardRejects == 0);
    std::printf("band audit [bunny]: %d poses x %zu candidates -- raw AABB sweep "
                "single-leaf: %d of %d (pre-fix), geometry-band sweep "
                "single-leaf: %d of %d, guard rejects: %d\n",
                static_cast<int>(poses.size()), kViewDepthSweep.size(),
                bunnyAudit.rawSingleLeaf, bunnyAudit.rawCandidates,
                bunnyAudit.bandSingleLeaf, bunnyAudit.bandCandidates,
                bunnyAudit.bandGuardRejects);

    // The two generated contrast meshes carry the same gate. Their raw counts
    // are the "before" on geometry shaped to break the AABB assumption (an
    // elongated diagonal, and one with high depth complexity); their band
    // counts must be zero exactly as the bunny's are.
    (void)AuditMeshFile("assets/models/elongated_diagonal.obj.txt", cfg, arena);
    (void)AuditMeshFile("assets/models/high_depth_complexity.obj.txt", cfg, arena);

    // --- verdict ---------------------------------------------------------------
    // The literal criterion: box tests, on the high-depth-complexity subset,
    // against the median world-axis baseline, measured on the PRODUCTION-CONFIG
    // depth family (uniform inside the geometry band = what OptimalSliceEvaluator
    // scores; backlog criterion-measures-non-production-depth-sweep). The
    // uniform-over-outer-clamp series is kept as the HISTORICAL figure, and the
    // outer family re-selected under the production 5% guard is reported beside
    // them (backlog benchmark-gate-weaker-than-production-guard).
    struct RedSeries {
        std::vector<double> boxMedian;
        std::vector<double> boxTuned;
        std::vector<double> costMedian;
    };
    const auto pctOf = [](double base, double x) { return 100.0 * (base - x) / base; };
    // A pose enters every series only when ALL families are usable, so the
    // subsets are identical across series and the comparison is paired.
    const auto gather = [&](const auto& pick, bool highOnly) {
        RedSeries out;
        for (const PoseResult& r : results) {
            if (!r.depth.valid || !r.depthBand.valid || !r.median.valid || !r.tuned.valid) continue;
            if (highOnly && r.pose.depthComplexity < complexityThreshold) continue;
            const Pick p = pick(r);
            if (!p.ok) continue;
            out.boxMedian.push_back(pctOf(static_cast<double>(r.median.boxTests), p.box));
            out.boxTuned.push_back(pctOf(static_cast<double>(r.tuned.boxTests), p.box));
            out.costMedian.push_back(pctOf(r.median.cost, p.cost));
        }
        return out;
    };
    const auto pickBand = [](const PoseResult& r) {
        return Pick{ r.depthBand.valid, static_cast<double>(r.depthBand.boxTests), r.depthBand.cost };
    };
    const auto pickHist = [](const PoseResult& r) {
        return Pick{ r.depth.valid, static_cast<double>(r.depth.boxTests), r.depth.cost };
    };
    const auto pickGuard = [](const PoseResult& r) {
        return Pick{ r.depth.guardedValid, static_cast<double>(r.depth.guardedBoxTests),
                     r.depth.guardedCost };
    };

    const RedSeries bandAll = gather(pickBand, false);
    const RedSeries bandHigh = gather(pickBand, true);
    const RedSeries histHigh = gather(pickHist, true);
    const RedSeries guardHigh = gather(pickGuard, true);

    const ReductionStats highMedian = Summarize(bandHigh.boxMedian);
    const ReductionStats highTuned = Summarize(bandHigh.boxTuned);
    const ReductionStats highCost = Summarize(bandHigh.costMedian);
    const ReductionStats allMedian = Summarize(bandAll.boxMedian);
    const ReductionStats allCost = Summarize(bandAll.costMedian);
    const ReductionStats histHighMedian = Summarize(histHigh.boxMedian);
    const ReductionStats histHighTuned = Summarize(histHigh.boxTuned);
    const ReductionStats histHighCost = Summarize(histHigh.costMedian);
    const ReductionStats guardHighMedian = Summarize(guardHigh.boxMedian);
    const ReductionStats guardHighTuned = Summarize(guardHigh.boxTuned);
    const ReductionStats guardHighCost = Summarize(guardHigh.costMedian);

    // Diagnostic only: the box-test-minimum winner of the production-config
    // family (the pre-convention rule), so the artifact can show what the
    // selection change moved. Never a headline.
    std::vector<double> diagBandBoxMedian;
    for (const PoseResult& r : results) {
        if (!r.depthBand.valid || !r.median.valid || !r.depthBand.diagValid) continue;
        diagBandBoxMedian.push_back(
            pctOf(static_cast<double>(r.median.boxTests),
                  static_cast<double>(r.depthBand.diagBoxTests)));
    }
    const ReductionStats diagBandMedian = Summarize(diagBandBoxMedian);

    int degenerateDepthRejected = 0;
    int degenerateAxisRejected = 0;
    int guardRefusedDepth = 0;   // outer (two-sided) winners the production guard refuses
    int guardRefusedBand = 0;    // production-config winners the guard refuses (must be 0)
    std::size_t highCount = 0;
    for (const PoseResult& r : results) {
        if (!r.depth.valid || !r.median.valid || !r.tuned.valid) continue;
        degenerateDepthRejected += r.depth.degenerateRejected;
        degenerateAxisRejected += r.median.degenerateRejected + r.tuned.degenerateRejected;
        guardRefusedDepth += r.guardDepthBox.rejected;
        guardRefusedBand += r.guardDepthBand.rejected;
        if (r.pose.depthComplexity >= complexityThreshold) ++highCount;
    }
    CHECK(guardRefusedBand == 0);

    const bool criterionMet = highMedian.mean >= 15.0;

    // --- publish (only from a sound run) -------------------------------------
    std::printf("Stanford Bunny: %zu triangles, %zu poses (%d per family), %d rays/pose\n",
                tris.size(), results.size(), kPosesPerFamily, kRayGrid * kRayGrid);
    std::printf("Depth complexity threshold: %.4f (top quartile, %zu poses qualified)\n",
                static_cast<double>(complexityThreshold), highCount);
    std::printf("Degenerate single-leaf candidates rejected: depth=%d, axis=%d\n",
                degenerateDepthRejected, degenerateAxisRejected);
    std::printf("Production 5%% guard refusals of winners: outer two-sided depth=%d, "
                "production-config band depth=%d (must be 0)\n",
                guardRefusedDepth, guardRefusedBand);
    std::printf("High-depth-complexity subset (n=%zu) -- PRODUCTION config (uniform in geometry band):\n",
                highMedian.n);
    std::printf("  box tests vs median axis : mean %+.2f%%  median %+.2f%%  [%.2f%%, %.2f%%]\n",
                highMedian.mean, highMedian.median, highMedian.min, highMedian.max);
    std::printf("  box tests vs tuned axis  : mean %+.2f%%  median %+.2f%%  [%.2f%%, %.2f%%]\n",
                highTuned.mean, highTuned.median, highTuned.min, highTuned.max);
    std::printf("  composite cost vs median : mean %+.2f%%  median %+.2f%%\n",
                highCost.mean, highCost.median);
    std::printf("High-depth subset, HISTORICAL uniform over outer clamp (n=%zu):\n", histHighMedian.n);
    std::printf("  box tests vs median axis : mean %+.2f%%  median %+.2f%%\n",
                histHighMedian.mean, histHighMedian.median);
    std::printf("  box tests vs tuned axis  : mean %+.2f%%  median %+.2f%%\n",
                histHighTuned.mean, histHighTuned.median);
    std::printf("  composite cost vs median : mean %+.2f%%  median %+.2f%%\n",
                histHighCost.mean, histHighCost.median);
    std::printf("High-depth subset, outer clamp re-selected under the production 5%% guard (n=%zu):\n",
                guardHighMedian.n);
    std::printf("  box tests vs median axis : mean %+.2f%%  median %+.2f%%\n",
                guardHighMedian.mean, guardHighMedian.median);
    std::printf("  box tests vs tuned axis  : mean %+.2f%%  median %+.2f%%\n",
                guardHighTuned.mean, guardHighTuned.median);
    std::printf("  composite cost vs median : mean %+.2f%%  median %+.2f%%\n",
                guardHighCost.mean, guardHighCost.median);
    std::printf("All poses, PRODUCTION config (n=%zu):\n", allMedian.n);
    std::printf("  box tests vs median axis : mean %+.2f%%  median %+.2f%%\n",
                allMedian.mean, allMedian.median);
    std::printf("  composite cost vs median : mean %+.2f%%  median %+.2f%%\n",
                allCost.mean, allCost.median);
    std::printf("Diagnostic only, production config box-test-minimum winner (all poses): "
                "box tests vs median axis mean %+.2f%%\n", diagBandMedian.mean);

    const std::filesystem::path root = FindRepoRoot();
    if (root.empty()) {
        std::printf("[warn] repository root not found; benchmark artefact not written\n");
    } else {
        const std::filesystem::path dir = EvidenceDir(root);
        std::error_code ec;
        std::filesystem::create_directories(dir, ec);

        std::ofstream csv(dir / "bunny_view_depth_headroom.csv");
        csv << "family,pose_index,cam_x,cam_y,cam_z,depth_complexity,"
               "depth_boxTests,depth_t,depth_triTests,depth_cost,"
               "median_boxTests,median_triTests,median_cost,"
               "tuned_boxTests,tuned_triTests,tuned_cost,"
               "red_box_median,red_box_tuned,red_cost_median,"
               "band_boxTests,band_triTests,band_t,band_cost,"
               "red_box_band_median,red_box_band_tuned,red_cost_band_median,"
               "guard_refused_depth_box,guard_refused_band,"
               "guarded_outer_valid,guarded_outer_boxTests,guarded_outer_t,guarded_outer_cost\n";
        for (const PoseResult& r : results) {
            if (!r.depth.valid || !r.depthBand.valid || !r.median.valid || !r.tuned.valid) continue;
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
                << rb << ',' << rt << ',' << rc << ','
                << r.depthBand.boxTests << ',' << r.depthBand.triTests << ','
                << r.depthBand.t << ',' << r.depthBand.cost << ','
                << pctOf(static_cast<double>(r.median.boxTests),
                         static_cast<double>(r.depthBand.boxTests)) << ','
                << pctOf(static_cast<double>(r.tuned.boxTests),
                         static_cast<double>(r.depthBand.boxTests)) << ','
                << pctOf(r.median.cost, r.depthBand.cost) << ','
                << r.guardDepthBox.rejected << ',' << r.guardDepthBand.rejected << ','
                << (r.depth.guardedValid ? 1 : 0) << ',' << r.depth.guardedBoxTests << ','
                << r.depth.guardedT << ',' << r.depth.guardedCost << '\n';
        }
        csv.close();

        std::ofstream md(dir / "bunny_view_depth_headroom.md");
        md << "# Benchmark: View-Aligned Depth Traversal Headroom\n\n";
        if (PublishEvidence()) {
            md << "> Published with `NOSP_PUBLISH_EVIDENCE=1 build/tests/nosp_bunny_headroom_tests.exe`"
                  " (a plain CTest run writes to <test exe dir>/../bench_out/ instead).\n\n";
        }
        md << "> Criterion (plan_view_aligned_depth_slicing.md section 4.3): view-aligned depth\n";
        md << "> partition achieves >= 15% fewer box traversal tests on the Stanford Bunny for\n";
        md << "> views with high depth complexity.\n\n";

        md << "## Run soundness\n\n";
        if (g_failures == 0) {
            md << "Soundness gate PASSED: every candidate's root is a real two-sided split, every\n";
            md << "production-config candidate passes the 5% `ValidateSplit` guard the evaluator applies\n";
            md << "before scoring, every build is deterministic, and every family's winner agrees with a\n";
            md << "brute-force oracle for every ray in the set (misses included).\n\n";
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
        md << "- Depth family, PRODUCTION config (the headline): " << kDefaultViewDepthSteps
           << " candidates uniform INSIDE the geometry band, `BuildViewDepthSweep(steps, band)`\n";
        md << "  with `band = ComputeViewDepthBand(interval, tris)` (5% guard ratio). These are the\n";
        md << "  planes `OptimalSliceEvaluator` scores for a dataset label.\n";
        md << "- Depth family, HISTORICAL: all " << kViewDepthSweep.size()
           << " candidates of `kViewDepthSweep` (t in [0.05, 0.95], uniform over the outer clamp).\n";
        md << "  Kept only so the published -4.13% / -6.55% series stays comparable.\n";
        md << "- Depth family, GUARDED: the historical outer candidates re-selected after refusing\n";
        md << "  every candidate that `MeshSplitter::ValidateSplit` (5%) would refuse before scoring.\n";
        md << "- Median baseline: `SplitPlane::AxisAligned(axis, box, 0.5f)` for each axis\n";
        md << "- Tuned baseline: 3 axes x " << kViewDepthSweep.size()
           << " offsets (a HARDER baseline than the criterion asks for)\n";
        md << "- Depth complexity: mean triangle intersections per ray, brute force\n";
        md << "- High-depth-complexity threshold: " << complexityThreshold
           << " (top quartile, " << highCount << " poses) -- computed before any tree exists\n";
        md << "- Composite cost: Ct*boxTests + Ci*triTests, with Ct=" << cfg.traversalCost
           << ", Ci=" << cfg.intersectionCost << "\n";
        md << "- **Winner selection: minimum composite cost Ct*boxTests + Ci*triTests**, the same rule\n";
        md << "  `OptimalSliceEvaluator` uses for dataset labels (strict less-than, first minimum wins).\n";
        md << "  Every reduction below is computed from the cost-selected winner of each family. The\n";
        md << "  former box-test-minimum winner is reported only as a labeled diagnostic.\n\n";

        md << "## Degenerate candidates excluded\n\n";
        md << "A forced root that leaves one side empty makes `BuildWithSplit` fall back to a\n";
        md << "single-leaf tree, whose box-test count is exactly the ray count -- the minimum\n";
        md << "possible value, bought by removing the hierarchy entirely. Such candidates are\n";
        md << "rejected from BOTH families:\n\n";
        md << "| Family | Rejected candidates |\n| --- | --- |\n";
        md << "| View-depth | " << degenerateDepthRejected << " |\n";
        md << "| World-axis | " << degenerateAxisRejected << " |\n\n";
        md << "Geometry-derived band (view-depth-degenerate-split-guard): the depth\n";
        md << "candidates are now sampled from ComputeViewDepthBand's centroid-depth\n";
        md << "window instead of the raw AABB sweep, so single-leaf roots fall from "
           << bunnyAudit.rawSingleLeaf << " of " << bunnyAudit.rawCandidates
           << " candidates (pre-fix, raw sweep on this ring) to "
           << bunnyAudit.bandSingleLeaf << " of " << bunnyAudit.bandCandidates << ".\n\n";

        // Production 5% guard: how many quoted winners the evaluator would refuse.
        int guardRefusedTuned = 0;
        int guardPoses = 0;
        double worstSideBand = 0.0;
        double worstSideOuter = 0.0;
        for (const PoseResult& r : results) {
            if (!r.depth.valid || !r.depthBand.valid || !r.median.valid || !r.tuned.valid) continue;
            ++guardPoses;
            guardRefusedTuned += r.guardTunedBox.rejected;
            worstSideBand += static_cast<double>(r.guardDepthBand.worstSideRatio);
            worstSideOuter += static_cast<double>(r.guardDepthBox.worstSideRatio);
        }
        if (guardPoses > 0) {
            worstSideBand /= guardPoses;
            worstSideOuter /= guardPoses;
        }
        md << "## Production 5% guard (refusal counts of the quoted winners)\n\n";
        md << "`OptimalSliceEvaluator` refuses a split whose side holds under 5% of the triangles\n";
        md << "BEFORE scoring it. The two-sided gate above is weaker, so the refusals are counted here\n";
        md << "for every winner the report quotes (`MeshSplitter::ValidateSplit`, default 5% ratio).\n\n";
        md << "| Winner | Refused by the 5% guard | Mean worst-side share |\n| --- | --- | --- |\n";
        md << "| Outer clamp, two-sided winner (historical) | " << guardRefusedDepth << " / "
           << guardPoses << " | " << 100.0 * worstSideOuter << "% |\n";
        md << "| Production config (geometry band) winner | " << guardRefusedBand << " / "
           << guardPoses << " | " << 100.0 * worstSideBand << "% |\n";
        md << "| Tuned world-axis box winner | " << guardRefusedTuned << " / "
           << guardPoses << " | -- |\n\n";
        md << "The outer family re-selected under the guard (its cost winner among guard-clean\n";
        md << "candidates) is reported in the results below, side by side with the two-sided winner.\n\n";

        md << "## Results -- high-depth-complexity subset (n=" << highMedian.n << ")\n\n";
        md << "**Production config (geometry-band uniform family) -- the headline series.**\n\n";
        md << "| Reduction in | Mean | Median | Min | Max |\n| --- | --- | --- | --- | --- |\n";
        md << "| box tests vs median axis | " << highMedian.mean << "% | " << highMedian.median
           << "% | " << highMedian.min << "% | " << highMedian.max << "% |\n";
        md << "| box tests vs tuned axis | " << highTuned.mean << "% | " << highTuned.median
           << "% | " << highTuned.min << "% | " << highTuned.max << "% |\n";
        md << "| composite cost vs median axis | " << highCost.mean << "% | " << highCost.median
           << "% | " << highCost.min << "% | " << highCost.max << "% |\n\n";
        md << "**Historical: uniform over the outer clamp (two-sided winner, n="
           << histHighMedian.n << ").** Not the production configuration; kept for comparability.\n\n";
        md << "| Reduction in | Mean | Median |\n| --- | --- | --- |\n";
        md << "| box tests vs median axis | " << histHighMedian.mean << "% | " << histHighMedian.median << "% |\n";
        md << "| box tests vs tuned axis | " << histHighTuned.mean << "% | " << histHighTuned.median << "% |\n";
        md << "| composite cost vs median axis | " << histHighCost.mean << "% | " << histHighCost.median << "% |\n\n";
        md << "**Outer clamp re-selected under the production 5% guard (n="
           << guardHighMedian.n << ").**\n\n";
        md << "| Reduction in | Mean | Median |\n| --- | --- | --- |\n";
        md << "| box tests vs median axis | " << guardHighMedian.mean << "% | " << guardHighMedian.median << "% |\n";
        md << "| box tests vs tuned axis | " << guardHighTuned.mean << "% | " << guardHighTuned.median << "% |\n";
        md << "| composite cost vs median axis | " << guardHighCost.mean << "% | " << guardHighCost.median << "% |\n\n";
        md << "Diagnostic only (not a headline): the box-test-minimum winner of the production-config\n";
        md << "family, box tests vs median axis over all poses: mean " << diagBandMedian.mean
           << "%, median " << diagBandMedian.median << "%.\n\n";

        md << "## Results -- all poses (n=" << allMedian.n << ")\n\n";
        md << "| Family | n | Mean box red. vs median (production config) | Mean composite-cost red. (production config) | Mean box red. vs median (historical outer clamp) |\n";
        md << "| --- | --- | --- | --- | --- |\n";
        std::map<std::string, std::vector<double>> famBox;
        std::map<std::string, std::vector<double>> famCost;
        std::map<std::string, std::vector<double>> famHist;
        std::vector<double> overallHist;
        for (const PoseResult& r : results) {
            if (!r.depth.valid || !r.depthBand.valid || !r.median.valid || !r.tuned.valid) continue;
            const double hist = pctOf(static_cast<double>(r.median.boxTests),
                                      static_cast<double>(r.depth.boxTests));
            famBox[r.pose.family].push_back(pctOf(static_cast<double>(r.median.boxTests),
                                                  static_cast<double>(r.depthBand.boxTests)));
            famCost[r.pose.family].push_back(pctOf(r.median.cost, r.depthBand.cost));
            famHist[r.pose.family].push_back(hist);
            overallHist.push_back(hist);
        }
        for (const auto& entry : famBox) {
            const std::string& name = entry.first;
            md << "| " << name << " | " << entry.second.size() << " | "
               << Mean(entry.second) << "% | " << Mean(famCost[name]) << "% | "
               << Mean(famHist[name]) << "% |\n";
        }
        md << "| **Overall** | " << allMedian.n << " | **" << allMedian.mean
           << "%** | **" << allCost.mean << "%** | **" << Mean(overallHist) << "%** |\n\n";
        md << "Median reduction across all poses: box tests " << allMedian.median
           << "%, composite cost " << allCost.median << "%.\n\n";

        md << "## Verdict\n\n";
        if (g_failures != 0) {
            md << "**NO VERDICT** -- the soundness gate failed, so this run is not evidence.\n";
        } else {
            md << "**VERDICT: " << (criterionMet ? "MET" : "UNMET")
               << "** -- " << highMedian.mean
               << "% mean reduction in box traversal tests on the high-depth-complexity subset,\n";
            md << "measured against the median world-axis baseline (threshold 15%), using the\n";
            md << "PRODUCTION-CONFIG depth family (uniform inside the geometry band, the planes the\n";
            md << "evaluator scores for a label), with winners selected by minimum composite cost.\n\n";
            md << "Caveat to read alongside it: against the HARDER best-tuned world-axis baseline\n";
            md << "the figure is " << highTuned.mean << "% (median " << highTuned.median
               << "%), and on the composite cost metric it is " << highCost.mean
               << "% (median " << highCost.median << "%).\n\n";
            md << "Historical figures, NOT the criterion: the uniform-over-outer-clamp family gives "
               << histHighMedian.mean << "% (box vs median, high subset), and the same family under the\n";
            md << "production 5% guard gives " << guardHighMedian.mean
               << "%. The historical series is kept for comparability with earlier reports.\n";
        }
        md.close();

        std::printf("Report written to %s\n",
                    (dir / "bunny_view_depth_headroom.md").string().c_str());
    }

    // =========================================================================
    // view-depth-root-plane report (backlog: view-depth-traversal-optimization)
    //
    // Sub-task 2: the FULL three-family traversal comparison on both contrast
    //   meshes (mesh-scaled poses and ray footprint, brute-force depth
    //   complexity before any tree, top-quartile subset, oracle gates).
    // Sub-task 1: per-pose unconstrained default-SAH tree + the depth family's
    //   candidate-cost spread, so the diagnosis can separate "the view-aligned
    //   PLANE is bad" from "the root choice barely matters after recursion".
    // Sub-task 3: the log-spaced 19-candidate t band inside the geometry band.
    //
    // Everything below is REPORTED, never asserted to be >= some percentage:
    // the only hard assertions are the soundness gates above.
    // =========================================================================
    ContrastRun elongRun = RunContrastMesh("assets/models/elongated_diagonal.obj.txt",
                                           "elongated_diagonal", cfg, arena);
    ContrastRun highRun = RunContrastMesh("assets/models/high_depth_complexity.obj.txt",
                                          "high_depth_complexity", cfg, arena);

    // 0.25f = the bunny pass' fixed kViewSize (tuned to the bunny's scale).
    const MeshSummary sumBunny = SummarizeMesh(
        "bunny", "Stanford Bunny", std::string(kBunnyAssetRelativePath), meshResult.path,
        tris.size(), 0.25f, results, complexityThreshold);
    const MeshSummary sumElong = SummarizeMesh(
        "elongated_diagonal", "Elongated diagonal beam", elongRun.path, elongRun.resolved,
        elongRun.triangles, elongRun.viewSize, elongRun.results, elongRun.complexityThreshold);
    const MeshSummary sumHigh = SummarizeMesh(
        "high_depth_complexity", "Stacked plates (high depth complexity)", highRun.path,
        highRun.resolved, highRun.triangles, highRun.viewSize, highRun.results,
        highRun.complexityThreshold);

    PrintMeshSummary(sumBunny);
    PrintMeshSummary(sumElong);
    PrintMeshSummary(sumHigh);

    // Opt-in extra mesh through the same contrast methodology, e.g. the Stanford
    // Dragon (external/3d/DRAGON.md): NOSP_EXTRA_CONTRAST_MESH=<repo-relative OBJ>,
    // NOSP_EXTRA_CONTRAST_POSES=<n> (default 48, the bunny's pose count).
    // Printed only; the default run and its published reports are unchanged.
    if (const char* extra = std::getenv("NOSP_EXTRA_CONTRAST_MESH"); extra != nullptr && *extra != '\0') {
        int extraPoses = 48;
        if (const char* n = std::getenv("NOSP_EXTRA_CONTRAST_POSES"); n != nullptr && std::atoi(n) > 0) {
            extraPoses = std::atoi(n);
        }
        const ContrastRun extraRun = RunContrastMesh(extra, "extra", cfg, arena, extraPoses);
        if (extraRun.loaded) {
            PrintMeshSummary(SummarizeMesh("extra", extra, extraRun.path, extraRun.resolved,
                                           extraRun.triangles, extraRun.viewSize, extraRun.results,
                                           extraRun.complexityThreshold));
        }
    }

    // Compact Done-when data block: view-aligned vs the BEST world-axis root
    // (tuned), per mesh, on BOTH metrics. Positive = view-aligned better.
    std::printf("\n--- root-plane verdict data: view-aligned vs best world-axis (tuned) ---\n");
    for (const MeshSummary* s : { &sumBunny, &sumElong, &sumHigh }) {
        std::printf("%-22s BOX  tests: uniform depth mean %+.3f%% median %+.3f%% | "
                    "log depth mean %+.3f%% median %+.3f%% | pose wins %d/%zu and %d/%zu\n",
                    s->key.c_str(),
                    s->boxVsTuned.mean, s->boxVsTuned.median,
                    s->boxLogVsTuned.mean, s->boxLogVsTuned.median,
                    s->winsBoxDepthTuned, s->poses, s->winsBoxLogTuned, s->poses);
        std::printf("%-22s COST      : uniform depth mean %+.3f%% median %+.3f%% | "
                    "log depth mean %+.3f%% median %+.3f%% | pose wins %d/%zu and %d/%zu\n",
                    s->key.c_str(),
                    s->costVsTuned.mean, s->costVsTuned.median,
                    s->costLogVsTuned.mean, s->costLogVsTuned.median,
                    s->winsCostDepthTuned, s->poses, s->winsCostLogTuned, s->poses);
    }

    // --- machine-readable per-pose rows for the report -----------------------
    if (root.empty()) {
        std::printf("[warn] repository root not found; root-plane CSV not written\n");
    } else {
        const std::filesystem::path dir = EvidenceDir(root);
        std::error_code ec;
        std::filesystem::create_directories(dir, ec);

        std::ofstream csv(dir / "view_depth_root_plane_report.csv");
        csv << "mesh,pose_index,cam_x,cam_y,cam_z,depth_complexity,band_tmin,band_tmax,"
               "depth_box,depth_tri,depth_t,depth_bestcost,"
               "depthlog_box,depthlog_tri,depthlog_t,depthlog_bestcost,"
               "median_box,median_tri,median_axis,median_bestcost,"
               "tuned_box,tuned_tri,tuned_t,tuned_axis,tuned_bestcost,"
               "unconstrained_box,unconstrained_tri,unconstrained_bestcost,"
               "depth_cost_min,depth_cost_median,depth_cost_max,"
               "depthlog_cost_min,depthlog_cost_median,depthlog_cost_max,"
               "red_box_vs_median,red_box_vs_tuned,red_box_vs_uncon,"
               "red_cost_vs_median,red_cost_vs_tuned,red_cost_vs_uncon,"
               "red_box_log_vs_uniform,red_cost_log_vs_uniform,"
               "red_box_log_vs_tuned,red_cost_log_vs_tuned,"
               "degenerate_depth,degenerate_depthlog,degenerate_median,degenerate_tuned,"
               "guard_depth_box,guard_depth_cost,guard_depthlog_box,"
               "guard_median_box,guard_tuned_box,guard_tuned_cost,"
               "worst_side_depth_box,worst_side_tuned_box\n";

        const auto pct = [](double base, double viewAligned) {
            return 100.0 * (base - viewAligned) / base;
        };
        const auto writeRows = [&](const std::string& meshKey,
                                   const std::vector<PoseResult>& rows) {
            for (const PoseResult& r : rows) {
                if (!r.depth.Usable() || !r.median.Usable() || !r.tuned.Usable() ||
                    !r.depthlog.Usable() || !r.unconstrained.valid) {
                    continue;
                }
                const double dMin = r.depth.candidateCosts.empty()
                                        ? 0.0 : MinOf(r.depth.candidateCosts);
                const double dMed = r.depth.candidateCosts.empty()
                                        ? 0.0 : Median(r.depth.candidateCosts);
                const double dMax = r.depth.candidateCosts.empty()
                                        ? 0.0 : MaxOf(r.depth.candidateCosts);
                const double lMin = r.depthlog.candidateCosts.empty()
                                        ? 0.0 : MinOf(r.depthlog.candidateCosts);
                const double lMed = r.depthlog.candidateCosts.empty()
                                        ? 0.0 : Median(r.depthlog.candidateCosts);
                const double lMax = r.depthlog.candidateCosts.empty()
                                        ? 0.0 : MaxOf(r.depthlog.candidateCosts);
                csv << meshKey << ',' << r.pose.index << ','
                    << r.pose.camPos.x << ',' << r.pose.camPos.y << ',' << r.pose.camPos.z << ','
                    << r.pose.depthComplexity << ','
                    << r.bandTMin << ',' << r.bandTMax << ','
                    << r.depth.boxTests << ',' << r.depth.triTests << ',' << r.depth.t << ','
                    << r.depth.bestCost << ','
                    << r.depthlog.boxTests << ',' << r.depthlog.triTests << ',' << r.depthlog.t << ','
                    << r.depthlog.bestCost << ','
                    << r.median.boxTests << ',' << r.median.triTests << ',' << r.median.axis << ','
                    << r.median.bestCost << ','
                    << r.tuned.boxTests << ',' << r.tuned.triTests << ',' << r.tuned.t << ','
                    << r.tuned.axis << ',' << r.tuned.bestCost << ','
                    << r.unconstrained.boxTests << ',' << r.unconstrained.triTests << ','
                    << r.unconstrained.bestCost << ','
                    << dMin << ',' << dMed << ',' << dMax << ','
                    << lMin << ',' << lMed << ',' << lMax << ','
                    << pct(static_cast<double>(r.median.boxTests),
                           static_cast<double>(r.depth.boxTests)) << ','
                    << pct(static_cast<double>(r.tuned.boxTests),
                           static_cast<double>(r.depth.boxTests)) << ','
                    << pct(static_cast<double>(r.unconstrained.boxTests),
                           static_cast<double>(r.depth.boxTests)) << ','
                    << pct(r.median.bestCost, r.depth.bestCost) << ','
                    << pct(r.tuned.bestCost, r.depth.bestCost) << ','
                    << pct(r.unconstrained.bestCost, r.depth.bestCost) << ','
                    << pct(static_cast<double>(r.depth.boxTests),
                           static_cast<double>(r.depthlog.boxTests)) << ','
                    << pct(r.depth.bestCost, r.depthlog.bestCost) << ','
                    << pct(static_cast<double>(r.tuned.boxTests),
                           static_cast<double>(r.depthlog.boxTests)) << ','
                    << pct(r.tuned.bestCost, r.depthlog.bestCost) << ','
                    << r.depth.degenerateRejected << ',' << r.depthlog.degenerateRejected << ','
                    << r.median.degenerateRejected << ',' << r.tuned.degenerateRejected << ','
                    << r.guardDepthBox.rejected << ',' << r.guardDepthCost.rejected << ','
                    << r.guardDepthLogBox.rejected << ',' << r.guardMedianBox.rejected << ','
                    << r.guardTunedBox.rejected << ',' << r.guardTunedCost.rejected << ','
                    << r.guardDepthBox.worstSideRatio << ',' << r.guardTunedBox.worstSideRatio
                    << '\n';
            }
        };
        writeRows("bunny", results);
        writeRows("elongated_diagonal", elongRun.results);
        writeRows("high_depth_complexity", highRun.results);
        csv.close();
        std::printf("Root-plane CSV written to %s\n",
                    (dir / "view_depth_root_plane_report.csv").string().c_str());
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
