#include "nosp/spatial/OptimalSliceEvaluator.hpp"

#include "nosp/spatial/ViewAlignedSplitter.hpp"

#include <algorithm>
#include <cassert>
#include <cmath>
#include <cstddef>
#include <limits>
#include <numeric>

namespace nosp::spatial {
namespace {

/// Sentinel for CandidateSplit::axis on a candidate that has no world axis: a
/// view-depth candidate is oriented by the camera view direction, not by X/Y/Z.
/// It never reaches EvaluationResult::bestSplit or topK (those stay the
/// axis-aligned family), so the negative value cannot be read as "axis 0".
inline constexpr int kViewDepthAxis = -1;

/// The single scorer behind every candidate family and ScoreFixedPlane:
/// classify, reject degenerate partitions, force the root split through
/// SplitConstrainedBuilder::BuildWithSplit, then trace `rays` through the
/// forced tree. Returns false (leaving `outMetrics` untouched) when the split
/// is rejected; `rejectOut` receives MeshSplitter::ValidateSplit's verdict
/// (None when scored).
bool ScorePlaneOnRays(std::span<const Triangle> tris,
                      const SplitPlane& plane,
                      std::span<const Ray> rays,
                      std::span<RayHit> scratchHits,
                      std::span<std::uint32_t> scratchIndices,
                      BuildArena& arena,
                      const EvaluatorConfig& config,
                      const camera::ViewpointProfilerConfig& profCfg,
                      camera::ViewpointMetrics& outMetrics,
                      SplitReject& rejectOut) {
    std::iota(scratchIndices.begin(), scratchIndices.end(), 0u);
    std::uint32_t leftCount = 0;
    MeshSplitter::ClassifyTriangles(plane, tris, scratchIndices, leftCount);
    const std::uint32_t rightCount = static_cast<std::uint32_t>(tris.size()) - leftCount;

    rejectOut = MeshSplitter::ValidateSplit(leftCount, rightCount, config.minTriangleRatio);
    if (rejectOut != SplitReject::None) {
        return false;
    }

    const FlatBVH candidateBvh = SplitConstrainedBuilder::BuildWithSplit(
        tris, plane, config.buildConfig, arena);
    outMetrics = camera::ViewpointMetricProfiler::ProfileViewpoint(
        candidateBvh, tris, rays, scratchHits, profCfg);
    return true;
}

/// Scores one family's generated candidates into `famRes` (costs / boxTests /
/// triTests already sized to candidates.size() and set to +inf / 0). When
/// `masked` is true only candidates k < mask.size() with mask[k] != 0 are
/// scored; the rest stay +inf and are not counted as degenerate. Shared by
/// EvaluateFamilies (unmasked) and EvaluateMasked so both run one loop.
/// Returns the number of candidates submitted (degenerate ones included).
std::uint32_t ScoreFamilyCandidates(std::span<const FamilyCandidate> candidates,
                                    bool masked,
                                    std::span<const std::uint8_t> mask,
                                    std::span<const Triangle> tris,
                                    std::span<const Ray> cachedRays,
                                    std::span<RayHit> scratchHits,
                                    std::span<std::uint32_t> scratchIndices,
                                    BuildArena& arena,
                                    const EvaluatorConfig& config,
                                    const camera::ViewpointProfilerConfig& profCfg,
                                    FamilyResult& famRes) {
    std::uint32_t submitted = 0;
    const auto count = static_cast<std::uint32_t>(candidates.size());
    for (std::uint32_t k = 0; k < count; ++k) {
        if (masked && (k >= mask.size() || mask[k] == 0)) {
            continue;
        }
        ++submitted;
        const auto& cand = candidates[k];
        if (cand.degenerate) {
            famRes.degenerateCount++;
            continue;
        }

        camera::ViewpointMetrics metrics;
        SplitReject reject = SplitReject::None;
        if (!ScorePlaneOnRays(tris, cand.plane, cachedRays, scratchHits, scratchIndices,
                              arena, config, profCfg, metrics, reject)) {
            if (reject == SplitReject::LeftEmpty || reject == SplitReject::RightEmpty) {
                famRes.degenerateCount++;
            }
            continue;
        }

        const float cost = static_cast<float>(metrics.primaryCost);
        famRes.costs[k] = cost;
        famRes.boxTests[k] = metrics.boxTests;
        famRes.triTests[k] = metrics.triTests;

        // Strict less-than: first minimum wins
        if (std::isfinite(cost) && cost < famRes.bestCost) {
            famRes.bestCost = cost;
            famRes.bestIndex = k;
            famRes.bestBoxTests = metrics.boxTests;
            famRes.bestTriTests = metrics.triTests;
            famRes.bestParams = cand.params;
            famRes.valid = true;
        }
    }
    return submitted;
}

/// Axis-family winner rules shared by EvaluateViewpointWithCachedRays and
/// EvaluateMasked: costVector, bestSplit (deterministic tie-break), headroomPct,
/// nearTie and topK, all derived from `axisFam` alone.
void FinalizeAxisResult(const FamilyResult& axisFam, const EvaluatorConfig& config,
                        EvaluationResult& result) {
    result.costVector = axisFam.costs;

    auto candidates = OptimalSliceEvaluator::GenerateCandidateGrid(config.stepCount);
    std::vector<CandidateSplit> validCandidates;
    validCandidates.reserve(candidates.size());

    for (std::size_t i = 0; i < candidates.size() && i < axisFam.costs.size(); ++i) {
        if (std::isfinite(axisFam.costs[i])) {
            auto cand = candidates[i];
            cand.cost = axisFam.costs[i];
            cand.boxTests = axisFam.boxTests[i];
            cand.triTests = axisFam.triTests[i];
            cand.valid = true;
            validCandidates.push_back(cand);
        }
    }

    // Deterministic comparator: cost ascending -> lowest axis -> lowest offset
    auto tieBreakComparator = [](const CandidateSplit& a, const CandidateSplit& b) {
        constexpr float kEps = 1e-4f;
        if (std::abs(a.cost - b.cost) > kEps) {
            return a.cost < b.cost;
        }
        if (a.axis != b.axis) {
            return a.axis < b.axis;
        }
        return a.offset < b.offset;
    };

    if (validCandidates.empty()) {
        result.bestSplit = candidates.empty() ? CandidateSplit{} : candidates[0];
        result.headroomPct = 0.0f;
        result.nearTie = false;
        return;
    }

    std::sort(validCandidates.begin(), validCandidates.end(), tieBreakComparator);

    result.bestSplit = validCandidates[0];

    // Compute headroom delta over default SAH baseline
    if (result.sahCost > 0.0f && std::isfinite(result.bestSplit.cost)) {
        result.headroomPct = ((result.sahCost - result.bestSplit.cost) / result.sahCost) * 100.0f;
    } else {
        result.headroomPct = 0.0f;
    }

    // Near-tie detection: check if 2nd best candidate cost is within 1% of best
    if (validCandidates.size() >= 2) {
        const float bestCost = validCandidates[0].cost;
        const float secondCost = validCandidates[1].cost;
        if (bestCost > 0.0f && ((secondCost - bestCost) / bestCost) <= 0.01f) {
            result.nearTie = true;
        } else {
            result.nearTie = false;
        }
    } else {
        result.nearTie = false;
    }

    // Populate top-K candidates
    const std::size_t k = std::min<std::size_t>(validCandidates.size(), config.topKCount);
    result.topK.assign(validCandidates.begin(), validCandidates.begin() + k);
}

} // namespace

std::vector<CandidateSplit> OptimalSliceEvaluator::GenerateCandidateGrid(std::uint32_t stepCount) {
    const std::uint32_t samplesPerAxis = (stepCount > 0) ? (stepCount + 1) : 1;
    std::vector<CandidateSplit> candidates;
    candidates.reserve(3 * samplesPerAxis);

    for (int axis = 0; axis < 3; ++axis) {
        for (std::uint32_t i = 0; i <= stepCount; ++i) {
            CandidateSplit c;
            c.axis = axis;
            c.offset = (stepCount > 0) ? (static_cast<float>(i) / static_cast<float>(stepCount)) : 0.5f;
            c.cost = std::numeric_limits<float>::infinity();
            c.boxTests = 0;
            c.triTests = 0;
            c.valid = false;
            candidates.push_back(c);
        }
    }
    return candidates;
}

BoundingBox OptimalSliceEvaluator::ComputeSceneBounds(std::span<const Triangle> tris) {
    if (tris.empty()) {
        return BoundingBox{ { 0.0f, 0.0f, 0.0f }, { 0.0f, 0.0f, 0.0f } };
    }

    BoundingBox box;
    box.min = { std::numeric_limits<float>::infinity(),
                std::numeric_limits<float>::infinity(),
                std::numeric_limits<float>::infinity() };
    box.max = { -std::numeric_limits<float>::infinity(),
                -std::numeric_limits<float>::infinity(),
                -std::numeric_limits<float>::infinity() };

    for (const auto& tri : tris) {
        const Vector3 pts[3] = { tri.v0, tri.v1, tri.v2 };
        for (const auto& p : pts) {
            box.min.x = std::min(box.min.x, p.x);
            box.min.y = std::min(box.min.y, p.y);
            box.min.z = std::min(box.min.z, p.z);
            box.max.x = std::max(box.max.x, p.x);
            box.max.y = std::max(box.max.y, p.y);
            box.max.z = std::max(box.max.z, p.z);
        }
    }
    return box;
}

EvaluationResult OptimalSliceEvaluator::EvaluateViewpoint(
    std::span<const Triangle> tris,
    const Camera3D& camera,
    const EvaluatorConfig& config) {

    EvaluationResult result{};
    if (tris.empty()) return result;

    const BoundingBox sceneBounds = ComputeSceneBounds(tris);

    std::vector<Ray> cachedRays;
    cachedRays.reserve(static_cast<std::size_t>(config.rayGridResolution) * config.rayGridResolution);
    camera::ViewpointMetricProfiler::GenerateRayGrid(
        camera, config.rayGridResolution, config.aspectRatio, cachedRays);

    std::vector<RayHit> scratchHits(cachedRays.size());
    std::vector<std::uint32_t> scratchIndices(tris.size());

    BuildArena arena;
    arena.Reserve(static_cast<std::uint32_t>(tris.size()));

    return EvaluateViewpointWithCachedRays(
        tris, camera, sceneBounds, cachedRays, scratchHits, scratchIndices, arena, config);
}

bool OptimalSliceEvaluator::IsCameraRayGridCoherent(
    const Camera3D& camera, std::span<const Ray> cachedRays, float aspectRatio) {
    std::vector<Ray> probe; // allocated only if the grid check actually runs
    return IsCameraRayGridCoherent(camera, cachedRays, aspectRatio, probe);
}

bool OptimalSliceEvaluator::IsCameraRayGridCoherent(
    const Camera3D& camera, std::span<const Ray> cachedRays, float aspectRatio,
    std::vector<Ray>& probe) {
    if (cachedRays.empty()) return true;
    const std::size_t n = cachedRays.size();
    const std::size_t res = static_cast<std::size_t>(std::sqrt(static_cast<double>(n)));
    // Only square grids inside GenerateRayGrid's clamp range [16, 128] can be
    // regenerated exactly; anything else cannot be verified and is accepted.
    if (res * res != n || res < 16 || res > 128) return true;

    // Regenerate the UNJITTERED grid from this camera with the same generator
    // (single source of truth for the projection) and probe the four corners
    // and the centre. Each probe may differ from its expected ray by at most
    // one pixel step (measured on the regenerated grid itself, so the bound is
    // projection- and scale-independent): sub-pixel jitter moves a ray by at
    // most half a step, while a stale camera moves every probe by far more.
    // The probe is caller-owned scratch: regenerated on every call, its capacity
    // kept by the caller (BuildArena::coherenceProbe on the evaluator paths).
    camera::ViewpointMetricProfiler::GenerateRayGrid(camera, static_cast<std::uint32_t>(res),
                                                     aspectRatio, probe, 0);
    if (probe.size() != n) return false; // camera cannot produce this grid

    const auto dist = [](const Vector3& a, const Vector3& b) {
        return Vector3Distance(a, b);
    };
    const std::size_t probes[] = { 0, res - 1, n - res, n - 1, (res / 2) * res + res / 2 };
    for (const std::size_t k : probes) {
        const std::size_t i = k % res;
        const std::size_t j = k / res;
        const std::size_t ni = (i + 1 < res) ? k + 1 : k - 1;        // x neighbour
        const std::size_t nj = (j + 1 < res) ? k + res : k - res;    // y neighbour
        const float originTol = std::max(dist(probe[k].position, probe[ni].position),
                                         dist(probe[k].position, probe[nj].position));
        const float dirTol = std::max(dist(probe[k].direction, probe[ni].direction),
                                      dist(probe[k].direction, probe[nj].direction));
        const float eps = 1e-5f * (1.0f + Vector3Length(camera.position));
        if (!(dist(cachedRays[k].position, probe[k].position) <= originTol + eps)) return false;
        if (!(dist(cachedRays[k].direction, probe[k].direction) <= dirTol + 1e-5f)) return false;
    }
    return true;
}

std::vector<FamilyResult> OptimalSliceEvaluator::EvaluateFamilies(
    std::span<const Triangle> tris,
    const Camera3D& camera,
    const BoundingBox& sceneBounds,
    std::span<const Ray> cachedRays,
    std::span<RayHit> scratchHits,
    std::span<std::uint32_t> scratchIndices,
    BuildArena& arena,
    const EvaluatorConfig& config,
    const SplitFamilyRegistry& registry,
    float sahCost) {

    std::vector<FamilyResult> results;
    results.reserve(registry.Count());

    if (tris.empty() || cachedRays.empty()) {
        for (const auto& fam : registry.Families()) {
            if (!fam) continue;
            FamilyResult famRes{};
            famRes.familyId = fam->Id();
            famRes.familyName = fam->Name();
            famRes.costs.assign(fam->CandidateCount(), std::numeric_limits<float>::infinity());
            famRes.boxTests.assign(fam->CandidateCount(), 0);
            famRes.triTests.assign(fam->CandidateCount(), 0);
            results.push_back(std::move(famRes));
        }
        return results;
    }

#ifndef NDEBUG // Only a ray set of the configured grid size can be the full grid; a filtered subset (HierarchicalLabeler children) is not verifiable.
    assert((cachedRays.size() != std::size_t(config.rayGridResolution) * config.rayGridResolution ||
            IsCameraRayGridCoherent(camera, cachedRays, config.aspectRatio, arena.coherenceProbe)) && "Camera pose and cached ray grid are not coherent!");
#endif

    camera::ViewpointProfilerConfig profCfg;
    profCfg.gridResolution = config.rayGridResolution;
    profCfg.aspectRatio = config.aspectRatio;
    profCfg.ct = config.ct;
    profCfg.ci = config.ci;

    FamilyContext ctx{
        .camera = camera,
        .sceneBounds = sceneBounds,
        .tris = tris,
        .pca = nullptr,
        .minTriangleRatio = config.minTriangleRatio,
    };

    std::unique_ptr<PcaFrame> pcaFrame;
    if (registry.FindById(kFamilyIdPca) != nullptr) {
        pcaFrame = std::make_unique<PcaFrame>(ComputePcaFrame(tris));
        ctx.pca = pcaFrame.get();
    }

    std::vector<FamilyCandidate> candidates;

    for (const auto& fam : registry.Families()) {
        if (!fam) continue;

        FamilyResult famRes{};
        famRes.familyId = fam->Id();
        famRes.familyName = fam->Name();

        const std::uint32_t count = fam->CandidateCount();
        // Sentinel for "not scoreable" (degenerate / rejected candidate): +inf,
        // chosen over NaN (cost-vector-degenerate-candidates-policy): isfinite()
        // masks it exactly, it sorts last in every argmin with a defined order,
        // and it cannot propagate through arithmetic the way NaN does. Training
        // treats it as unattainable (renormalized out of E[C]); metrics treat it
        // as penalized (capped). A future schema may carry an explicit
        // per-candidate validity mask instead of relying on the sentinel.
        famRes.costs.assign(count, std::numeric_limits<float>::infinity());
        famRes.boxTests.assign(count, 0);
        famRes.triTests.assign(count, 0);
        famRes.bestCost = std::numeric_limits<float>::infinity();

        if (count == 0) {
            results.push_back(std::move(famRes));
            continue;
        }

        candidates.resize(count);
        fam->Generate(ctx, candidates);

        ScoreFamilyCandidates(candidates, /*masked=*/false, {}, tris, cachedRays, scratchHits,
                              scratchIndices, arena, config, profCfg, famRes);

        // Headroom = percent of unconstrained SAH this family's best candidate
        // saves, from the SAME pass and the SAME sahCost for every family, so
        // the axis family's headroomPct and the view-depth family's
        // viewDepthHeadroomPct are directly comparable (positive = beats SAH).
        // The split-mode label is VIEW iff viewDepth > axis (strict; tie ->
        // axis); candidates within 1 % are near-ties, so gaps below ~1 pp are
        // noise (view-depth-mode-label-skew; tools/training/nosp_train/model1.py
        // view_depth_mode_label).
        if (famRes.valid && sahCost > 0.0f) {
            famRes.headroomPct = ((sahCost - famRes.bestCost) / sahCost) * 100.0f;
        }

        results.push_back(std::move(famRes));
    }

    return results;
}

EvaluationResult OptimalSliceEvaluator::EvaluateViewpointWithCachedRays(
    std::span<const Triangle> tris,
    const Camera3D& camera,
    const BoundingBox& sceneBounds,
    std::span<const Ray> cachedRays,
    std::span<RayHit> scratchHits,
    std::span<std::uint32_t> scratchIndices,
    BuildArena& arena,
    const EvaluatorConfig& config) {

    EvaluationResult result{};
    if (tris.empty() || cachedRays.empty()) return result;

#ifndef NDEBUG // Only a ray set of the configured grid size can be the full grid; a filtered subset (HierarchicalLabeler children) is not verifiable.
    assert((cachedRays.size() != std::size_t(config.rayGridResolution) * config.rayGridResolution ||
            IsCameraRayGridCoherent(camera, cachedRays, config.aspectRatio, arena.coherenceProbe)) && "Camera pose and cached ray grid are not coherent!");
#endif

    // 1. Measure default static SAH baseline traversal cost
    result.sahCost = ScoreDefaultSah(tris, cachedRays, scratchHits, arena, config);

    // 2. Evaluate candidate families via SplitFamilyRegistry (axis + view_depth)
    const auto registry = SplitFamilyRegistry::CreateDefault(config.stepCount, config.viewDepthSteps);
    const auto famResults = EvaluateFamilies(
        tris, camera, sceneBounds, cachedRays, scratchHits, scratchIndices, arena, config, registry, result.sahCost);

    if (famResults.empty()) return result;
    result.familyResults = famResults;

    // Family 0: Axis-aligned family
    const auto& axisFam = famResults[0];
    result.evaluatedCount = static_cast<std::uint32_t>(axisFam.costs.size());

    // Family 1: View-aligned depth family
    result.viewDepthCostVector.assign(config.viewDepthSteps, std::numeric_limits<float>::infinity());
    if (config.viewDepthSteps > 0 && famResults.size() > 1) {
        const auto& depthFam = famResults[1];
        result.viewDepthCostVector = depthFam.costs;
        result.viewDepthBestCost = depthFam.bestCost;
        result.viewDepthBestIndex = depthFam.bestIndex;
        result.viewDepthBestT = depthFam.bestParams[0];
        result.viewDepthBestDistance = depthFam.bestParams[1];
        result.viewDepthValid = depthFam.valid;
        result.viewDepthDegenerateCount = depthFam.degenerateCount;
        result.viewDepthHeadroomPct = depthFam.headroomPct;
    }

    FinalizeAxisResult(axisFam, config, result);
    return result;
}

EvaluationResult OptimalSliceEvaluator::EvaluateMasked(
    std::span<const Triangle> tris,
    const Camera3D& camera,
    const BoundingBox& sceneBounds,
    std::span<const Ray> cachedRays,
    std::span<RayHit> scratchHits,
    std::span<std::uint32_t> scratchIndices,
    BuildArena& arena,
    std::span<const std::uint8_t> mask,
    const EvaluatorConfig& config) {

    EvaluationResult result{};
    if (tris.empty() || cachedRays.empty()) return result;

#ifndef NDEBUG // Same coherence contract as EvaluateViewpointWithCachedRays.
    assert((cachedRays.size() != std::size_t(config.rayGridResolution) * config.rayGridResolution ||
            IsCameraRayGridCoherent(camera, cachedRays, config.aspectRatio, arena.coherenceProbe)) && "Camera pose and cached ray grid are not coherent!");
#endif

    result.sahCost = ScoreDefaultSah(tris, cachedRays, scratchHits, arena, config);

    // The axis family exactly as SplitFamilyRegistry::CreateDefault registers it,
    // generated and scored by the same helper EvaluateFamilies runs, so a full
    // mask reproduces its costs bit for bit.
    const AxisFamily axis(config.stepCount);
    const FamilyContext ctx{
        .camera = camera,
        .sceneBounds = sceneBounds,
        .tris = tris,
        .pca = nullptr,
        .minTriangleRatio = config.minTriangleRatio,
    };
    const std::uint32_t count = axis.CandidateCount();

    FamilyResult famRes{};
    famRes.familyId = axis.Id();
    famRes.familyName = axis.Name();
    famRes.costs.assign(count, std::numeric_limits<float>::infinity());
    famRes.boxTests.assign(count, 0);
    famRes.triTests.assign(count, 0);
    famRes.bestCost = std::numeric_limits<float>::infinity();

    camera::ViewpointProfilerConfig profCfg;
    profCfg.gridResolution = config.rayGridResolution;
    profCfg.aspectRatio = config.aspectRatio;
    profCfg.ct = config.ct;
    profCfg.ci = config.ci;

    if (count > 0) {
        std::vector<FamilyCandidate> candidates(count);
        axis.Generate(ctx, candidates);
        result.evaluatedCount = ScoreFamilyCandidates(candidates, /*masked=*/true, mask, tris, cachedRays,
                                                      scratchHits, scratchIndices, arena, config, profCfg,
                                                      famRes);
    }
    if (famRes.valid && result.sahCost > 0.0f) {
        famRes.headroomPct = ((result.sahCost - famRes.bestCost) / result.sahCost) * 100.0f;
    }

    FinalizeAxisResult(famRes, config, result);
    result.familyResults.push_back(std::move(famRes));
    return result;
}

float OptimalSliceEvaluator::ScoreDefaultSah(std::span<const Triangle> tris,
                                             std::span<const Ray> rays,
                                             std::span<RayHit> scratchHits,
                                             BuildArena& arena,
                                             const EvaluatorConfig& config) {
    camera::ViewpointProfilerConfig profCfg;
    profCfg.gridResolution = config.rayGridResolution;
    profCfg.aspectRatio = config.aspectRatio;
    profCfg.ct = config.ct;
    profCfg.ci = config.ci;
    const FlatBVH defaultBvh = SplitConstrainedBuilder::BuildDefaultSAH(tris, config.buildConfig, arena);
    const camera::ViewpointMetrics sahMetrics = camera::ViewpointMetricProfiler::ProfileViewpoint(
        defaultBvh, tris, rays, scratchHits, profCfg);
    return static_cast<float>(sahMetrics.primaryCost);
}

float OptimalSliceEvaluator::ScoreTree(std::span<const Triangle> tris,
                                       std::span<const SplitConstrainedBuilder::PlaneNode> planes,
                                       std::span<const Ray> rays,
                                       std::span<RayHit> scratchHits,
                                       BuildArena& arena,
                                       const EvaluatorConfig& config) {
    camera::ViewpointProfilerConfig profCfg;
    profCfg.gridResolution = config.rayGridResolution;
    profCfg.aspectRatio = config.aspectRatio;
    profCfg.ct = config.ct;
    profCfg.ci = config.ci;
    BuildConfig build = config.buildConfig;
    build.minTriangleRatio = config.minTriangleRatio;
    const FlatBVH bvh = SplitConstrainedBuilder::BuildWithSplitTree(tris, planes, build, arena);
    const camera::ViewpointMetrics m = camera::ViewpointMetricProfiler::ProfileViewpoint(
        bvh, tris, rays, scratchHits, profCfg);
    return static_cast<float>(m.primaryCost);
}

OptimalSliceEvaluator::FixedPlaneScore OptimalSliceEvaluator::ScoreFixedPlane(
    std::span<const Triangle> tris,
    const SplitPlane& plane,
    std::span<const Ray> rays,
    std::span<RayHit> scratchHits,
    std::span<std::uint32_t> scratchIndices,
    BuildArena& arena,
    const EvaluatorConfig& config) {

    FixedPlaneScore result{};
    if (tris.empty() || rays.empty()) {
        return result;
    }

    camera::ViewpointProfilerConfig profCfg;
    profCfg.gridResolution = config.rayGridResolution;
    profCfg.aspectRatio = config.aspectRatio;
    profCfg.ct = config.ct;
    profCfg.ci = config.ci;

    camera::ViewpointMetrics metrics;
    SplitReject reject = SplitReject::None;
    if (!ScorePlaneOnRays(tris, plane, rays, scratchHits, scratchIndices,
                          arena, config, profCfg, metrics, reject)) {
        return result;
    }

    result.valid = true;
    result.composite = metrics.primaryCost;
    result.boxTests = metrics.boxTests;
    result.triTests = metrics.triTests;
    return result;
}

} // namespace nosp::spatial
