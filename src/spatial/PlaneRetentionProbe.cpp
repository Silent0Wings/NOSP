#include "nosp/spatial/PlaneRetentionProbe.hpp"

#include <algorithm>
#include <cmath>
#include <limits>
#include <numeric>
#include <stdexcept>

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

} // namespace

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

PlaneRetentionProbe::PlaneRetentionProbe(std::span<const Triangle> tris, const ProbeConfig& config)
    : tris_(tris), config_(config), sceneBounds_(OptimalSliceEvaluator::ComputeSceneBounds(tris)) {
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

AnchorRetention PlaneRetentionProbe::ProbeAnchor(const Camera3D& anchor,
                                                 const SplitPlane& heldPlane,
                                                 Vector3 worldCenter,
                                                 float boundingSphereRadius,
                                                 std::uint32_t anchorId,
                                                 std::span<RetentionSample> samplesOut,
                                                 ProbeScratch& scratch) const {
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
    std::iota(scratch.scratchIndices.begin(), scratch.scratchIndices.end(), 0u);
    std::uint32_t leftCount = 0;
    MeshSplitter::ClassifyTriangles(heldPlane, tris_, scratch.scratchIndices, leftCount);
    const std::uint32_t rightCount = static_cast<std::uint32_t>(tris_.size()) - leftCount;
    if (MeshSplitter::ValidateSplit(leftCount, rightCount, config_.minTriangleRatio) == SplitReject::None) {
        SplitConstrainedBuilder::BuildWithSplit(tris_, heldPlane, config_.buildConfig, scratch.arena, scratch.heldBvh);
        scratch.heldValid = true;
    }

    camera::ViewpointProfilerConfig profCfg;
    profCfg.gridResolution = config_.rayGridResolution;
    profCfg.aspectRatio = config_.aspectRatio;
    profCfg.ct = config_.ct;
    profCfg.ci = config_.ci;

    for (std::uint32_t i = 0; i < written; ++i) {
        const camera::NeighborPose& nb = scratch.neighbors[i];

        camera::ViewpointMetricProfiler::GenerateRayGrid(
            nb.camera, config_.rayGridResolution, config_.aspectRatio, scratch.rays, nb.rayJitterSeed);
        scratch.scratchHits.resize(scratch.rays.size());

        RetentionSample s{};
        s.neighborIndex = static_cast<std::uint16_t>(i);
        s.kind = nb.kind;
        s.shell = nb.shell;

        // C_held: trace the held world plane (rebuilt once per anchor, not per neighbor).
        if (scratch.heldValid) {
            const auto heldMetrics = camera::ViewpointMetricProfiler::ProfileViewpoint(
                scratch.heldBvh, tris_, scratch.rays, scratch.scratchHits, profCfg);
            s.cHeld = static_cast<double>(static_cast<float>(heldMetrics.primaryCost));
        } else {
            s.cHeld = kInf;
        }

        // C_SAH: trace the cached unconstrained SAH tree (built once per mesh).
        const auto sahMetrics = camera::ViewpointMetricProfiler::ProfileViewpoint(
            sahBvh_, tris_, scratch.rays, scratch.scratchHits, profCfg);
        s.cSah = static_cast<double>(static_cast<float>(sahMetrics.primaryCost));

        // C_opt:
        // 1. Trace cached axis candidate trees
        scratch.validCandidates.clear();
        for (const auto& axisSplit : cachedAxisSplits_) {
            if (!axisSplit.valid) continue;
            const auto metrics = camera::ViewpointMetricProfiler::ProfileViewpoint(
                axisSplit.bvh, tris_, scratch.rays, scratch.scratchHits, profCfg);
            CandidateSplit cand = axisSplit.candidate;
            cand.valid = true;
            cand.cost = static_cast<float>(metrics.primaryCost);
            cand.boxTests = metrics.boxTests;
            cand.triTests = metrics.triTests;
            scratch.validCandidates.push_back(cand);
        }

        CandidateSplit bestAxisSplit{};
        if (!scratch.validCandidates.empty()) {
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
            std::sort(scratch.validCandidates.begin(), scratch.validCandidates.end(), tieBreakComparator);
            bestAxisSplit = scratch.validCandidates[0];
        }

        // 2. View-depth candidates (viewpoint-dependent)
        float viewDepthBestCost = std::numeric_limits<float>::infinity();
        bool viewDepthValid = false;
        if (config_.viewDepthSteps > 0) {
            const ViewDepthInterval interval = ComputeViewDepthInterval(nb.camera, sceneBounds_);
            if (!interval.degenerate) {
                const ViewDepthBand band = ComputeViewDepthBand(interval, tris_, config_.minTriangleRatio);
                if (!band.degenerate) {
                    scratch.viewDepthSweep.resize(config_.viewDepthSteps);
                    const std::uint32_t vdCount =
                        BuildViewDepthSweep(scratch.viewDepthSweep, config_.viewDepthSteps, band);
                    for (std::uint32_t k = 0; k < vdCount; ++k) {
                        const float tDepth = ClampViewDepthT(scratch.viewDepthSweep[k]);
                        const SplitPlane plane = BuildViewDepthSplit(interval, tDepth);
                        std::iota(scratch.scratchIndices.begin(), scratch.scratchIndices.end(), 0u);
                        std::uint32_t lCount = 0;
                        MeshSplitter::ClassifyTriangles(plane, tris_, scratch.scratchIndices, lCount);
                        const std::uint32_t rCount = static_cast<std::uint32_t>(tris_.size()) - lCount;
                        if (MeshSplitter::ValidateSplit(lCount, rCount, config_.minTriangleRatio) == SplitReject::None) {
                            SplitConstrainedBuilder::BuildWithSplit(tris_, plane, config_.buildConfig, scratch.arena, scratch.viewDepthBvh);
                            const auto metrics = camera::ViewpointMetricProfiler::ProfileViewpoint(
                                scratch.viewDepthBvh, tris_, scratch.rays, scratch.scratchHits, profCfg);
                            const float cost = static_cast<float>(metrics.primaryCost);
                            if (std::isfinite(cost) && cost < viewDepthBestCost) {
                                viewDepthBestCost = cost;
                                viewDepthValid = true;
                            }
                        }
                    }
                }
            }
        }

        double cOpt = kInf;
        if (bestAxisSplit.valid) {
            cOpt = std::min(cOpt, static_cast<double>(bestAxisSplit.cost));
        }
        if (viewDepthValid) {
            cOpt = std::min(cOpt, static_cast<double>(viewDepthBestCost));
        }
        const bool noOptimum = !std::isfinite(cOpt);
        s.cOpt = noOptimum ? s.cSah : cOpt;

        const double headroom = s.cSah - s.cOpt;
        s.flat = noOptimum || !(s.cSah > 0.0) || (headroom / s.cSah) < static_cast<double>(config_.epsilonFlat);

        if (s.flat) {
            s.rho = kNaN;
            s.pass = s.cHeld <= s.cOpt * (1.0 + static_cast<double>(config_.epsilonFlat));
        } else {
            // A rejected held plane gives cHeld = +inf, so ρ = −inf and the sample fails.
            s.rho = static_cast<float>((s.cSah - s.cHeld) / headroom);
            s.pass = s.rho >= config_.retentionThreshold;
        }

        samplesOut[i] = s;
    }

    return AggregateAnchorRetention(anchorId, samplesOut.first(written), total - written,
                                    config_, scratch.rhoWork);
}

} // namespace nosp::spatial
