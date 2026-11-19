#pragma once

#include "nosp/Core.hpp"
#include "nosp/camera/ViewpointMetricProfiler.hpp"
#include "nosp/spatial/MeshSplitter.hpp"
#include "nosp/spatial/SplitConstrainedBuilder.hpp"
#include "nosp/spatial/SplitFamily.hpp"
#include "nosp/spatial/ViewAlignedSplitter.hpp" // depth sweep contract (kViewDepthSweep et al.)

#include <cstdint>
#include <limits>
#include <span>
#include <vector>

namespace nosp::spatial {

/// Evaluated candidate split configuration.
struct CandidateSplit {
    int axis = 0;           ///< 0: X, 1: Y, 2: Z
    float offset = 0.5f;    ///< Normalized offset t in [0.0, 1.0]
    float cost = std::numeric_limits<float>::infinity(); ///< Traversal cost (infinity if degenerate)
    std::uint64_t boxTests = 0;
    std::uint64_t triTests = 0;
    bool valid = false;
};

/// Ground truth evaluation result across all candidate split planes for a viewpoint.
///
/// Two candidate FAMILIES are reported side by side: the axis-aligned sweep
/// (bestSplit / costVector / topK) and the view-aligned depth sweep
/// (viewDepth*). Their fields stay separate rather than being merged into one
/// ranking because the two families are consumed by different things -- the
/// axis family is the frozen 153-entry training cost vector, the depth family
/// is a camera-relative slider label -- and merging them would silently change
/// what `bestAxis` means for every existing reader. Both families are scored by
/// the same code path with the same Ct*boxTests + Ci*triTests measure, so the
/// two are directly comparable.
struct EvaluationResult {
    CandidateSplit bestSplit;         ///< Optimal split minimizing viewpoint traversal cost
    float sahCost = 0.0f;             ///< Viewpoint traversal cost of standard unconstrained SAH BVH
    float headroomPct = 0.0f;         ///< Headroom delta: (sahCost - bestSplit.cost) / sahCost * 100.0f
    bool nearTie = false;             ///< True if 2nd best candidate cost is within 1% of bestSplit.cost
    std::vector<float> costVector;    ///< Full cost vector for all candidates (size = 3 * (stepCount + 1)); +inf = rejected (degenerate) candidate, never a cost (training masks it, metrics cap it: nosp_train/losses.py)
    std::vector<CandidateSplit> topK; ///< Top-K valid candidates sorted ascending by cost

    /// @name View-aligned depth family
    /// Costs of the candidates produced by sweeping the oriented root plane
    /// along the camera's view axis. Entry k is the cost of
    /// BuildViewDepthSplit(interval, sweep[k]) -- where `sweep` is generated
    /// inside the pose's geometry-derived ViewDepthBand (ComputeViewDepthBand),
    /// so candidate k of the DEFAULT count is bit-identical to kViewDepthSweep[k]
    /// only when that band equals the outer clamp -- and is +infinity where
    /// that candidate was rejected as degenerate, which is the SAME convention
    /// `costVector` uses for rejected axis candidates. Size is
    /// EvaluatorConfig::viewDepthSteps; it is empty only when no candidate
    /// sweep ran at all (an empty triangle or ray set, or the family disabled
    /// with viewDepthSteps == 0), and all +infinity when the viewpoint has no
    /// usable depth interval or no usable geometry band.
    /// @{
    std::vector<float> viewDepthCostVector;

    /// Normalized depth slider of the cheapest depth candidate, i.e. the value
    /// in [kMinViewDepthT, kMaxViewDepthT] that a runtime controller would
    /// drive. Ties resolve to the LOWEST slider value, so this field is stable
    /// across builds rather than dependent on comparison order.
    float viewDepthBestT = 0.5f;

    /// Camera-to-plane distance of that candidate in world units, i.e.
    /// ViewDepthInterval::DepthAt(viewDepthBestT): the absolute quantity to
    /// reproduce once the network has predicted the slider.
    float viewDepthBestDistance = 0.0f;

    /// Minimum of viewDepthCostVector (+infinity when nothing was valid).
    float viewDepthBestCost = std::numeric_limits<float>::infinity();

    /// How much cheaper the best depth split is than the unconstrained SAH
    /// baseline: (sahCost - viewDepthBestCost) / sahCost * 100. Zero when
    /// sahCost <= 0 or when the sweep produced no valid candidate, matching the
    /// guard `headroomPct` uses so the two are read the same way.
    float viewDepthHeadroomPct = 0.0f;

    /// Index into viewDepthCostVector holding viewDepthBestCost.
    std::uint32_t viewDepthBestIndex = 0;

    /// True iff the depth sweep scored at least one finite candidate. False
    /// means "no depth label exists for this viewpoint": empty input, the
    /// family disabled (viewDepthSteps == 0), a degenerate camera-derived
    /// depth interval, a degenerate geometry band (no two-sided plane exists
    /// inside the outer clamp), or every candidate rejected. The depth fields
    /// above then keep their defaults and a dataset writer must leave the
    /// record's depth fields at their defaults too, rather than encode a
    /// zero-cost split as if it had been measured.
    bool viewDepthValid = false;

    /// How many view-depth candidates were (or would have been) one-sided:
    /// rejected by MeshSplitter::ValidateSplit as LeftEmpty/RightEmpty while
    /// scoring, or counted before scoring when the depth interval or the
    /// geometry-derived band cannot host a two-sided plane at all (in which
    /// case every candidate of this sweep would have been one-sided).
    ///
    /// WHY IT IS SURFACED (backlog `view-depth-degenerate-split-guard`): a
    /// one-sided forced root makes SplitConstrainedBuilder::BuildWithSplit
    /// fall back to a SINGLE-LEAF tree -- the minimum possible box-test count,
    /// bought by deleting the hierarchy -- so a sweep that mostly degenerates
    /// measures missing candidates, not a good partition. Zero means every
    /// candidate was (or could have been) two-sided; the field stays 0 when
    /// the family never ran (empty input, viewDepthSteps == 0).
    std::uint32_t viewDepthDegenerateCount = 0;
    /// @}

    /// Full evaluation results per registered split family
    std::vector<FamilyResult> familyResults;

    /// Axis candidates submitted to the scorer (knn-warm-start-split-search):
    /// 3 * (stepCount + 1) for the full sweep, the mask's set-entry count for
    /// EvaluateMasked. Degenerate rejections still count as evaluated.
    std::uint32_t evaluatedCount = 0;
};

/// Configuration for optimal slice evaluation sweeps.
struct EvaluatorConfig {
    std::uint32_t stepCount = 50;     ///< Offsets = stepCount + 1 (50 -> 51 samples, dt = 0.02)
    /// View-aligned depth candidates to sweep: 19 is kDefaultViewDepthSteps.
    /// The default is taken from the frozen ViewAlignedSplitter table rather
    /// than spelled out again; the candidates themselves are generated inside
    /// the pose's geometry-derived ViewDepthBand (a sub-band of
    /// [kMinViewDepthT, kMaxViewDepthT]), so candidate k is kViewDepthSweep[k]
    /// exactly when that band is the full outer clamp. 0 disables the depth
    /// family (viewDepthCostVector stays empty).
    std::uint32_t viewDepthSteps = kDefaultViewDepthSteps;
    float minTriangleRatio = MeshSplitter::kDefaultMinTriangleRatio; ///< Degenerate threshold (0.05)
    std::uint32_t rayGridResolution = 64; ///< Ray grid resolution (64x64 = 4096 rays)
    float aspectRatio = 1.0f;         ///< Viewport aspect ratio
    float ct = 1.0f;                  ///< Node box test cost weight
    float ci = 1.2f;                  ///< Primitive intersection cost weight
    std::uint32_t topKCount = 5;      ///< Number of top-k split candidates to record
    BuildConfig buildConfig{};        ///< Underlying BVH build configuration
};

/// Ground-truth optimal spatial partition evaluator.
///
/// Sweeps 153 candidate split planes (3 axes x 51 offsets t in [0.0, 1.0]) per camera pose
/// using ViewpointMetricProfiler to find the empirical optimal split slice* and compute
/// SAH headroom, and additionally sweeps EvaluatorConfig::viewDepthSteps oriented
/// depth planes (default 19, sampled inside the pose's geometry-derived band
/// within t in [0.05, 0.95]) to label the view-aligned family.
class OptimalSliceEvaluator {
public:
    /// Generate deterministic grid of candidates: 3 axes * (stepCount + 1) offsets.
    /// Integer-driven generation guarantees exactly 3 * (stepCount + 1) candidates without float drift.
    [[nodiscard]] static std::vector<CandidateSplit> GenerateCandidateGrid(std::uint32_t stepCount = 50);

    /// Compute tight bounding box over input triangles.
    [[nodiscard]] static BoundingBox ComputeSceneBounds(std::span<const Triangle> tris);

    /// Evaluate candidate splits against a viewpoint with full automatic caching.
    [[nodiscard]] static EvaluationResult EvaluateViewpoint(
        std::span<const Triangle> tris,
        const Camera3D& camera,
        const EvaluatorConfig& config = {});

    /// Overload with pre-cached ray grid and reusable arenas to achieve zero runtime heap allocations.
    ///
    /// `camera` MUST be the pose that framed `cachedRays`: the same Camera3D
    /// that was passed to ViewpointMetricProfiler::GenerateRayGrid. The two
    /// inputs have strictly separated authority -- the rays are the sole source
    /// of truth for traversal measurement (every candidate is scored by tracing
    /// exactly these rays), while the camera is the sole source of truth for the
    /// view-depth interval, which is ComputeViewDepthInterval(camera,
    /// sceneBounds). Because the interval is derived from the camera instead of
    /// being recovered from the ray grid, it is exact for EVERY jitterSeed; the
    /// former corner-ray-intersection / central-pixel-sum recovery was exact
    /// only for jitterSeed == 0 and silently shifted the interval by up to a
    /// pixel under sub-pixel jitter.
    ///
    /// Deliberate behavior change: the ray span's shape no longer gates the
    /// depth label. The old "non-square span => no depth label" rule existed
    /// only because pose recovery needed the central pixels of a square M x M
    /// grid. With the camera passed explicitly, the depth family runs whenever
    /// viewDepthSteps > 0 and the camera-derived interval is non-degenerate,
    /// regardless of the ray span's shape.
    /// Coherence check: regenerates the unjittered grid from \p camera with
    /// GenerateRayGrid and requires the four corner rays and the centre ray of
    /// \p cachedRays to lie within one pixel step of it (origin and direction),
    /// so any sub-pixel jitter seed passes and a moved or pivoted camera fails.
    /// Non-square grids and grids outside [16, 128] cannot be regenerated and
    /// are accepted. This overload allocates its own probe buffer per call.
    /// Release policy: Coherence is asserted in debug builds (#ifndef NDEBUG). In release builds,
    /// verification is omitted for zero-allocation performance.
    [[nodiscard]] static bool IsCameraRayGridCoherent(
        const Camera3D& camera,
        std::span<const Ray> cachedRays,
        float aspectRatio = 1.0f);

    /// Same check with a caller-owned probe buffer, grown once and then reused.
    /// The evaluator's own debug asserts pass BuildArena::coherenceProbe, so a
    /// warm arena stays allocation-free and no thread_local state is needed.
    [[nodiscard]] static bool IsCameraRayGridCoherent(
        const Camera3D& camera,
        std::span<const Ray> cachedRays,
        float aspectRatio,
        std::vector<Ray>& probe);

    [[nodiscard]] static EvaluationResult EvaluateViewpointWithCachedRays(
        std::span<const Triangle> tris,
        const Camera3D& camera,
        const BoundingBox& sceneBounds,
        std::span<const Ray> cachedRays,
        std::span<RayHit> scratchHits,
        std::span<std::uint32_t> scratchIndices,
        BuildArena& arena,
        const EvaluatorConfig& config = {});

    /// Masked axis sweep (knn-warm-start-split-search, plan section 4.3): scores
    /// only the axis candidates c with mask[c] != 0 through the same scorer and
    /// the same winner / tie / topK rules as EvaluateViewpointWithCachedRays.
    /// Unscored entries of costVector stay +inf; evaluatedCount is the number of
    /// set entries. Entries beyond mask.size() are unscored, so an empty mask
    /// scores nothing (evaluatedCount 0, all +inf, bestSplit invalid).
    /// With every entry set, sahCost, costVector, bestSplit, headroomPct,
    /// nearTie, topK and evaluatedCount are bit-identical to
    /// EvaluateViewpointWithCachedRays. The view-depth family is NOT swept:
    /// its fields keep their defaults and familyResults holds the axis family only.
    [[nodiscard]] static EvaluationResult EvaluateMasked(
        std::span<const Triangle> tris,
        const Camera3D& camera,
        const BoundingBox& sceneBounds,
        std::span<const Ray> cachedRays,
        std::span<RayHit> scratchHits,
        std::span<std::uint32_t> scratchIndices,
        BuildArena& arena,
        std::span<const std::uint8_t> mask,
        const EvaluatorConfig& config = {});

    /// Evaluate candidate split families using the single shared scorer.
    [[nodiscard]] static std::vector<FamilyResult> EvaluateFamilies(
        std::span<const Triangle> tris,
        const Camera3D& camera,
        const BoundingBox& sceneBounds,
        std::span<const Ray> cachedRays,
        std::span<RayHit> scratchHits,
        std::span<std::uint32_t> scratchIndices,
        BuildArena& arena,
        const EvaluatorConfig& config,
        const SplitFamilyRegistry& registry,
        float sahCost);

    /// The SAH baseline cost of a view: BuildDefaultSAH + trace of `rays`. The
    /// exact computation EvaluateViewpointWithCachedRays records as `sahCost`
    /// (it calls this), so a re-measured SAH cost can be compared bit-exactly.
    [[nodiscard]] static float ScoreDefaultSah(std::span<const Triangle> tris,
                                               std::span<const Ray> rays,
                                               std::span<RayHit> scratchHits,
                                               BuildArena& arena,
                                               const EvaluatorConfig& config = {});

    /// The cost of a multi-level forced tree: BuildWithSplitTree(planes, with
    /// config.buildConfig but its minTriangleRatio set to config.minTriangleRatio,
    /// the guard every forced node is validated with) + trace of `rays`. An
    /// all-inactive table equals ScoreDefaultSah by the builder contract.
    [[nodiscard]] static float ScoreTree(std::span<const Triangle> tris,
                                         std::span<const SplitConstrainedBuilder::PlaneNode> planes,
                                         std::span<const Ray> rays,
                                         std::span<RayHit> scratchHits,
                                         BuildArena& arena,
                                         const EvaluatorConfig& config = {});

    /// Result of scoring one world-space plane against a ray grid.
    struct FixedPlaneScore {
        std::uint64_t boxTests = 0;
        std::uint64_t triTests = 0;
        double composite = 0.0;   ///< Ct * boxTests + Ci * triTests (same measure as candidate costs)
        bool valid = false;       ///< False when the plane is rejected as degenerate
    };

    /// Score a single world-space plane against cached rays. Runs the same scorer
    /// as EvaluateViewpointWithCachedRays (no second implementation), so
    /// `float(composite)` equals the cost that sweep would record for the same plane.
    /// `scratchHits` needs rays.size() entries; `scratchIndices` needs tris.size().
    /// Used by PlaneRetentionProbe to measure a held plane at neighbor poses.
    [[nodiscard]] static FixedPlaneScore ScoreFixedPlane(
        std::span<const Triangle> tris,
        const SplitPlane& plane,
        std::span<const Ray> rays,
        std::span<RayHit> scratchHits,
        std::span<std::uint32_t> scratchIndices,
        BuildArena& arena,
        const EvaluatorConfig& config = {});
};

} // namespace nosp::spatial
