#include "nosp/spatial/PlaneRetentionProbe.hpp"

#include <algorithm>
#include <cmath>
#include <cstring>
#include <limits>
#include <numeric>
#include <stdexcept>
#include <type_traits>

namespace nosp::spatial {
namespace {

constexpr float kNaN = std::numeric_limits<float>::quiet_NaN();
constexpr double kInf = std::numeric_limits<double>::infinity();

/// Nearest-rank percentile on a sorted, non-empty range.
float SortedPercentile(const std::vector<float>& sorted, float fraction) noexcept {
    const auto last = static_cast<double>(sorted.size() - 1);
    return sorted[static_cast<std::size_t>(std::floor(fraction * last))];
}

/// Non-flat ρ values of the given kind and shell, sorted ascending, into `work`.
void CollectRho(std::span<const RetentionSample> samples, camera::NeighborKind kind,
                std::uint8_t shell, std::vector<float>& work) {
    work.clear();
    for (const auto& s : samples) {
        if (s.kind == kind && s.shell == shell && !s.flat && !std::isnan(s.rho)) {
            work.push_back(s.rho);
        }
    }
    std::sort(work.begin(), work.end());
}

/// Profiler configuration derived from an EvaluatorConfig (ct/ci/grid/aspect),
/// the single mapping shared by every trace in this translation unit.
camera::ViewpointProfilerConfig MakeProfilerConfig(const EvaluatorConfig& config) noexcept {
    camera::ViewpointProfilerConfig profCfg;
    profCfg.gridResolution = config.rayGridResolution;
    profCfg.aspectRatio = config.aspectRatio;
    profCfg.ct = config.ct;
    profCfg.ci = config.ci;
    return profCfg;
}

/// Tie-break comparator for axis candidates: cost, then axis, then offset.
bool AxisCostLess(const CandidateSplit& a, const CandidateSplit& b) noexcept {
    constexpr float kEps = 1e-4f;
    if (std::abs(a.cost - b.cost) > kEps) {
        return a.cost < b.cost;
    }
    if (a.axis != b.axis) {
        return a.axis < b.axis;
    }
    return a.offset < b.offset;
}

} // namespace

RetentionVerdict ComputeRetentionVerdict(double cHeld, double cOptRaw, double cSah,
                                         float epsilonFlat,
                                         float retentionThreshold) noexcept {
    RetentionVerdict v{};
    const bool noOptimum = !std::isfinite(cOptRaw);
    v.cOpt = noOptimum ? cSah : cOptRaw;
    const double headroom = cSah - v.cOpt;
    v.flat = noOptimum || !(cSah > 0.0) || (headroom / cSah) < static_cast<double>(epsilonFlat);
    if (v.flat) {
        v.rho = kNaN;
        v.pass = cHeld <= v.cOpt * (1.0 + static_cast<double>(epsilonFlat));
    } else {
        v.rho = static_cast<float>((cSah - cHeld) / headroom);
        v.pass = v.rho >= retentionThreshold;
    }
    return v;
}

void PoseScoreScratch::Reserve(std::size_t trisCount, std::size_t rayCount,
                               std::uint32_t stepCount, std::uint32_t vdSteps) {
    if (indices.size() < trisCount) indices.resize(trisCount);
    if (rays.size() < rayCount) rays.resize(rayCount);
    if (hits.size() < rayCount) hits.resize(rayCount);
    arena.Reserve(static_cast<std::uint32_t>(trisCount));
    if (validCandidates.capacity() < 3 * (stepCount + 1)) validCandidates.reserve(3 * (stepCount + 1));
    if (viewDepthSweep.capacity() < vdSteps) viewDepthSweep.reserve(vdSteps);
    if (viewDepthBvh.nodes.capacity() < 2 * trisCount) viewDepthBvh.nodes.reserve(2 * trisCount);
    if (viewDepthBvh.primIndices.capacity() < trisCount) viewDepthBvh.primIndices.reserve(trisCount);
}

AnchorRetention AggregateAnchorRetention(std::uint32_t anchorId,
                                         std::span<const RetentionSample> samples,
                                         std::uint32_t outOfViewCount,
                                         const ProbeConfig& config,
                                         std::vector<float>& workspace) {
    AnchorRetention out{};
    out.anchorId = anchorId;
    out.outOfViewCount = outOfViewCount;
    out.rhoMinPerShell.fill(kNaN);
    out.rhoP10PerShell.fill(kNaN);
    out.rhoMedianPerShell.fill(kNaN);
    out.rhoMinPerLook.fill(kNaN);
    out.noiseFloorRho = kNaN;

    const auto& nc = config.neighborhood;

    // Per-shell presence and pass bookkeeping.
    std::array<bool, kProbePositionShells> posPresent{};
    std::array<bool, kProbePositionShells> posAllPass{};
    std::array<bool, kProbeLookShells> lookPresent{};
    std::array<bool, kProbeLookShells> lookAllPass{};
    posAllPass.fill(true);
    lookAllPass.fill(true);

    float noiseFloor = std::numeric_limits<float>::infinity();
    bool anyNoise = false;

    for (const auto& s : samples) {
        if (s.flat) {
            ++out.flatCount;
        }
        switch (s.kind) {
        case camera::NeighborKind::Noise:
            if (!s.flat && !std::isnan(s.rho)) {
                noiseFloor = std::min(noiseFloor, s.rho);
                anyNoise = true;
            }
            break;
        case camera::NeighborKind::Position:
            if (s.shell < kProbePositionShells) {
                posPresent[s.shell] = true;
                posAllPass[s.shell] = posAllPass[s.shell] && s.pass;
            }
            break;
        case camera::NeighborKind::Look:
            if (s.shell < kProbeLookShells) {
                lookPresent[s.shell] = true;
                lookAllPass[s.shell] = lookAllPass[s.shell] && s.pass;
            }
            break;
        }
    }

    if (anyNoise) {
        out.noiseFloorRho = noiseFloor;
    }

    // Per-shell ρ statistics over non-flat neighbors.
    for (std::size_t k = 0; k < kProbePositionShells; ++k) {
        CollectRho(samples, camera::NeighborKind::Position, static_cast<std::uint8_t>(k), workspace);
        if (workspace.empty()) {
            continue;
        }
        out.rhoMinPerShell[k] = workspace.front();
        out.rhoP10PerShell[k] = SortedPercentile(workspace, 0.10f);
        out.rhoMedianPerShell[k] = SortedPercentile(workspace, 0.50f);
    }
    for (std::size_t k = 0; k < kProbeLookShells; ++k) {
        CollectRho(samples, camera::NeighborKind::Look, static_cast<std::uint8_t>(k), workspace);
        if (!workspace.empty()) {
            out.rhoMinPerLook[k] = workspace.front();
        }
    }

    // Radius: longest prefix of shells in which every neighbor passes.
    // A shell without any written neighbor (out of view) also ends the prefix.
    for (std::size_t k = 0; k < kProbePositionShells; ++k) {
        if (!posPresent[k] || !posAllPass[k]) {
            break;
        }
        out.validRadius = nc.positionShells[k];
    }
    for (std::size_t k = 0; k < kProbeLookShells; ++k) {
        if (!lookPresent[k] || !lookAllPass[k]) {
            break;
        }
        out.lookToleranceDeg = nc.lookShellsDeg[k];
    }

    // Noise-limited: the first failing shell (position shells first, then look
    // shells) fails only by amounts within the measured noise floor. Its least
    // severe non-flat failure must reach noiseFloor − 0.01.
    bool foundFailure = false;
    camera::NeighborKind failKind = camera::NeighborKind::Position;
    std::uint8_t failShell = 0;
    for (std::size_t k = 0; k < kProbePositionShells && !foundFailure; ++k) {
        if (posPresent[k] && !posAllPass[k]) {
            foundFailure = true;
            failKind = camera::NeighborKind::Position;
            failShell = static_cast<std::uint8_t>(k);
        }
    }
    for (std::size_t k = 0; k < kProbeLookShells && !foundFailure; ++k) {
        if (lookPresent[k] && !lookAllPass[k]) {
            foundFailure = true;
            failKind = camera::NeighborKind::Look;
            failShell = static_cast<std::uint8_t>(k);
        }
    }
    if (foundFailure && anyNoise) {
        float maxFailRho = -std::numeric_limits<float>::infinity();
        for (const auto& s : samples) {
            if (s.kind == failKind && s.shell == failShell && !s.pass && !s.flat && !std::isnan(s.rho)) {
                maxFailRho = std::max(maxFailRho, s.rho);
            }
        }
        out.noiseLimited = maxFailRho >= out.noiseFloorRho - 0.01f;
    }

    return out;
}

static_assert(std::is_trivially_copyable_v<Triangle> && sizeof(Triangle) == 9 * sizeof(float),
              "RequireUnchangedGeometry compares Triangle bytes; it must have no padding");

void PlaneRetentionProbe::RequireUnchangedGeometry() const {
    if (tris_.size() != snapshot_.size() ||
        (!tris_.empty() &&
         std::memcmp(tris_.data(), snapshot_.data(), tris_.size_bytes()) != 0)) {
        throw std::logic_error("PlaneRetentionProbe: the triangles changed after construction; "
                               "the cached trees are stale. Rebuild the probe.");
    }
}

PlaneRetentionProbe::PlaneRetentionProbe(std::span<const Triangle> tris, const ProbeConfig& config)
    : tris_(tris), snapshot_(tris.begin(), tris.end()), config_(config),
      sceneBounds_(OptimalSliceEvaluator::ComputeSceneBounds(tris)) {
    if (tris_.empty()) {
        return;
    }

    BuildArena arena;
    arena.Reserve(static_cast<std::uint32_t>(tris_.size()));
    sahBvh_ = SplitConstrainedBuilder::BuildDefaultSAH(tris_, config_.buildConfig, arena);

    const auto candidates = OptimalSliceEvaluator::GenerateCandidateGrid(config_.stepCount);
    cachedAxisSplits_.resize(candidates.size());
    std::vector<std::uint32_t> scratchIndices(tris_.size());
    for (std::size_t i = 0; i < candidates.size(); ++i) {
        CachedAxisSplit& split = cachedAxisSplits_[i];
        split.candidate = candidates[i];
        const SplitPlane plane = SplitPlane::AxisAligned(split.candidate.axis, sceneBounds_, split.candidate.offset);

        std::iota(scratchIndices.begin(), scratchIndices.end(), 0u);
        std::uint32_t leftCount = 0;
        MeshSplitter::ClassifyTriangles(plane, tris_, scratchIndices, leftCount);
        const std::uint32_t rightCount = static_cast<std::uint32_t>(tris_.size()) - leftCount;

        if (MeshSplitter::ValidateSplit(leftCount, rightCount, config_.minTriangleRatio) == SplitReject::None) {
            SplitConstrainedBuilder::BuildWithSplit(tris_, plane, config_.buildConfig, arena, split.bvh);
            split.valid = true;
        } else {
            split.valid = false;
        }
    }
}

PoseScore PlaneRetentionProbe::ScorePoseCore(const Camera3D& camera, std::uint32_t jitterSeed,
                                             PoseScoreScratch& scratch) const {
    camera::ViewpointMetricProfiler::GenerateRayGrid(
        camera, config_.rayGridResolution, config_.aspectRatio, scratch.rays, jitterSeed);
    scratch.hits.resize(scratch.rays.size());

    const camera::ViewpointProfilerConfig profCfg = MakeProfilerConfig(config_);

    PoseScore out{};

    // C_SAH: trace the cached unconstrained SAH tree (built once per mesh).
    const auto sahMetrics = camera::ViewpointMetricProfiler::ProfileViewpoint(
        sahBvh_, tris_, scratch.rays, scratch.hits, profCfg);
    out.cSah = static_cast<double>(static_cast<float>(sahMetrics.primaryCost));

    // C_opt, axis family: trace the cached candidate trees (built once per mesh).
    scratch.validCandidates.clear();
    for (const auto& axisSplit : cachedAxisSplits_) {
        if (!axisSplit.valid) continue;
        const auto metrics = camera::ViewpointMetricProfiler::ProfileViewpoint(
            axisSplit.bvh, tris_, scratch.rays, scratch.hits, profCfg);
        CandidateSplit cand = axisSplit.candidate;
        cand.valid = true;
        cand.cost = static_cast<float>(metrics.primaryCost);
        cand.boxTests = metrics.boxTests;
        cand.triTests = metrics.triTests;
        scratch.validCandidates.push_back(cand);
    }
    if (!scratch.validCandidates.empty()) {
        std::sort(scratch.validCandidates.begin(), scratch.validCandidates.end(), AxisCostLess);
        out.bestAxis = scratch.validCandidates[0];
    }

    // C_opt, view-depth family (viewpoint-dependent: rebuilt per pose).
    out.viewDepthBestCost = kInf;
    out.viewDepthValid = false;
    out.viewDepthBestT = 0.5f;
    if (config_.viewDepthSteps > 0) {
        const ViewDepthInterval interval = ComputeViewDepthInterval(camera, sceneBounds_);
        if (!interval.degenerate) {
            const ViewDepthBand band = ComputeViewDepthBand(interval, tris_, config_.minTriangleRatio);
            if (!band.degenerate) {
                scratch.viewDepthSweep.resize(config_.viewDepthSteps);
                const std::uint32_t vdCount =
                    BuildViewDepthSweep(scratch.viewDepthSweep, config_.viewDepthSteps, band);
                for (std::uint32_t k = 0; k < vdCount; ++k) {
                    const float tDepth = ClampViewDepthT(scratch.viewDepthSweep[k]);
                    const SplitPlane plane = BuildViewDepthSplit(interval, tDepth);
                    if (scratch.indices.size() != tris_.size()) scratch.indices.resize(tris_.size());
                    std::iota(scratch.indices.begin(), scratch.indices.end(), 0u);
                    std::uint32_t lCount = 0;
                    MeshSplitter::ClassifyTriangles(plane, tris_, scratch.indices, lCount);
                    const std::uint32_t rCount = static_cast<std::uint32_t>(tris_.size()) - lCount;
                    if (MeshSplitter::ValidateSplit(lCount, rCount, config_.minTriangleRatio) == SplitReject::None) {
                        SplitConstrainedBuilder::BuildWithSplit(tris_, plane, config_.buildConfig,
                                                                scratch.arena, scratch.viewDepthBvh);
                        const auto metrics = camera::ViewpointMetricProfiler::ProfileViewpoint(
                            scratch.viewDepthBvh, tris_, scratch.rays, scratch.hits, profCfg);
                        const float cost = static_cast<float>(metrics.primaryCost);
                        if (std::isfinite(cost) && cost < out.viewDepthBestCost) {
                            out.viewDepthBestCost = cost;
                            out.viewDepthValid = true;
                            out.viewDepthBestT = tDepth;
                        }
                    }
                }
            }
        }
    }

    double cOpt = kInf;
    if (out.bestAxis.valid) {
        cOpt = std::min(cOpt, static_cast<double>(out.bestAxis.cost));
    }
    if (out.viewDepthValid) {
        cOpt = std::min(cOpt, out.viewDepthBestCost);
    }
    out.cOptRaw = cOpt;
    out.noOptimum = !std::isfinite(cOpt);
    return out;
}

AnchorRetention PlaneRetentionProbe::ProbeAnchor(const Camera3D& anchor,
                                                 const SplitPlane& heldPlane,
                                                 Vector3 worldCenter,
                                                 float boundingSphereRadius,
                                                 std::uint32_t anchorId,
                                                 std::span<RetentionSample> samplesOut,
                                                 ProbeScratch& scratch) const {
    RequireUnchangedGeometry();
    const auto& nc = config_.neighborhood;
    const std::uint32_t total = camera::NeighborCount(nc);
    if (samplesOut.size() < total) {
        throw std::invalid_argument("PlaneRetentionProbe::ProbeAnchor: samplesOut smaller than NeighborCount");
    }
    if (tris_.empty()) {
        throw std::invalid_argument("PlaneRetentionProbe::ProbeAnchor: empty mesh");
    }

    scratch.Reserve(tris_.size(),
                    static_cast<std::size_t>(config_.rayGridResolution) * config_.rayGridResolution,
                    config_.stepCount, config_.viewDepthSteps);

    scratch.neighbors.resize(total);
    const std::uint32_t written = camera::GenerateNeighbors(
        anchor, worldCenter, boundingSphereRadius, nc, scratch.neighbors);
    if (written == 0) {
        throw std::invalid_argument("PlaneRetentionProbe::ProbeAnchor: neighborhood config rejected");
    }

    // Build π_A's tree once for this anchor (world plane, camera-independent).
    scratch.heldValid = false;
    if (scratch.indices.size() != tris_.size()) scratch.indices.resize(tris_.size());
    std::iota(scratch.indices.begin(), scratch.indices.end(), 0u);
    std::uint32_t leftCount = 0;
    MeshSplitter::ClassifyTriangles(heldPlane, tris_, scratch.indices, leftCount);
    const std::uint32_t rightCount = static_cast<std::uint32_t>(tris_.size()) - leftCount;
    if (MeshSplitter::ValidateSplit(leftCount, rightCount, config_.minTriangleRatio) == SplitReject::None) {
        SplitConstrainedBuilder::BuildWithSplit(tris_, heldPlane, config_.buildConfig, scratch.arena, scratch.heldBvh);
        scratch.heldValid = true;
    }

    for (std::uint32_t i = 0; i < written; ++i) {
        const camera::NeighborPose& nb = scratch.neighbors[i];

        // Oracle sweep for this pose: C_SAH, C_opt and the winner info.
        const PoseScore score = ScorePoseCore(nb.camera, nb.rayJitterSeed, scratch);

        RetentionSample s{};
        s.neighborIndex = static_cast<std::uint16_t>(i);
        s.kind = nb.kind;
        s.shell = nb.shell;

        // C_held: trace the held world plane (rebuilt once per anchor, not per neighbor).
        s.cHeld = scratch.heldValid ? TraceHeld(scratch.heldBvh, scratch.rays, scratch.hits) : kInf;
        s.cSah = score.cSah;

        const RetentionVerdict verdict = ComputeRetentionVerdict(
            s.cHeld, score.cOptRaw, score.cSah, config_.epsilonFlat, config_.retentionThreshold);
        s.cOpt = verdict.cOpt;
        s.flat = verdict.flat;
        s.rho = verdict.rho;
        s.pass = verdict.pass;

        samplesOut[i] = s;
    }

    return AggregateAnchorRetention(anchorId, samplesOut.first(written), total - written,
                                    config_, scratch.rhoWork);
}

PoseScore PlaneRetentionProbe::ScorePose(const Camera3D& camera, PoseScoreScratch& scratch) const {
    RequireUnchangedGeometry();
    if (tris_.empty()) {
        throw std::invalid_argument("PlaneRetentionProbe::ScorePose: empty mesh");
    }
    scratch.Reserve(tris_.size(),
                    static_cast<std::size_t>(config_.rayGridResolution) * config_.rayGridResolution,
                    config_.stepCount, config_.viewDepthSteps);
    return ScorePoseCore(camera, /*jitterSeed=*/0, scratch);
}

double PlaneRetentionProbe::TraceHeld(const FlatBVH& heldBvh, std::span<const Ray> rays,
                                      std::span<RayHit> hits) const {
    RequireUnchangedGeometry();
    if (hits.size() < rays.size()) {
        throw std::invalid_argument("PlaneRetentionProbe::TraceHeld: hits buffer smaller than rays");
    }
    if (heldBvh.nodes.empty()) {
        return kInf; // a held plane rejected as degenerate
    }
    const camera::ViewpointProfilerConfig profCfg = MakeProfilerConfig(config_);
    const auto metrics = camera::ViewpointMetricProfiler::ProfileViewpoint(
        heldBvh, tris_, rays, hits, profCfg);
    return static_cast<double>(static_cast<float>(metrics.primaryCost));
}

bool PlaneRetentionProbe::BuildHeldTree(const SplitPlane& plane, FlatBVH& out,
                                        PoseScoreScratch& scratch) const {
    RequireUnchangedGeometry();
    if (tris_.empty()) {
        out.nodes.clear();
        out.primIndices.clear();
        return false;
    }
    if (scratch.indices.size() != tris_.size()) scratch.indices.resize(tris_.size());
    std::iota(scratch.indices.begin(), scratch.indices.end(), 0u);
    std::uint32_t leftCount = 0;
    MeshSplitter::ClassifyTriangles(plane, tris_, scratch.indices, leftCount);
    const std::uint32_t rightCount = static_cast<std::uint32_t>(tris_.size()) - leftCount;
    if (MeshSplitter::ValidateSplit(leftCount, rightCount, config_.minTriangleRatio) != SplitReject::None) {
        out.nodes.clear();
        out.primIndices.clear();
        return false;
    }
    SplitConstrainedBuilder::BuildWithSplit(tris_, plane, config_.buildConfig, scratch.arena, out);
    return true;
}

SplitPlane WinningPlaneFromScore(const PoseScore& score, const Camera3D& camera,
                                 const BoundingBox& bounds) {
    const bool depthWins = score.viewDepthValid &&
                           (!score.bestAxis.valid || score.viewDepthBestCost < score.bestAxis.cost);
    if (depthWins) {
        return BuildViewDepthSplit(ComputeViewDepthInterval(camera, bounds), score.viewDepthBestT);
    }
    if (score.bestAxis.valid) {
        return SplitPlane::AxisAligned(score.bestAxis.axis, bounds, score.bestAxis.offset);
    }
    // No valid candidate (degenerate mesh): a plane through the scene center
    // on X keeps the caller from holding an uninitialized plane.
    return SplitPlane::AxisAligned(0, bounds, 0.5f);
}

} // namespace nosp::spatial
