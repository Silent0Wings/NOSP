// nosp_instance_label -- instance culling-cost labeler CLI (neural-index-real-predictor,
// sub-task instance-culling-labeler). Library: include/nosp/spatial/InstanceCullingLabeler.hpp.
//
// Builds the canonical-bunny instance scene (the demo's scene: GenerateScene over the
// unit-sphere bunny), a fly-through camera path through it, labels every pose against
// the 153-candidate split grid and writes a .nospinst file.
//
//   nosp_instance_label --out labels.nospinst
//       [--instances 1000] [--distribution uniform|gaussian|diagonal|tower]
//       [--seed 20261006] [--poses 300]        (poses: 10..2400, the fly-through frame count)
//
// Exit codes: 0 ok, 2 canonical bunny unavailable, 3 bad CLI or write failure.
// The summary line reports the oracle headroom over the dominant-axis baseline (the
// legacy rule: largest |view-direction| component, offset 0.5).

#include "../spatial/NeuralIndexDemoScene.hpp"
#include "nosp/spatial/InstanceCullingLabeler.hpp"

#include <algorithm>
#include <cmath>
#include <cstdint>
#include <cstdio>
#include <cstdlib>
#include <span>
#include <string>

namespace {

using nosp::benchmark::SceneDistribution;
using nosp::spatial::CandidateCost;
using nosp::spatial::CandidateIndex;
using nosp::spatial::InstanceLabelSet;

constexpr std::uint32_t kDefaultSeed = 20261006u;
constexpr std::uint64_t kDefaultInstances = 1000;
constexpr std::size_t kDefaultPoses = 300;
constexpr float kExtent = 20.0f;
constexpr float kAspect = 16.0f / 9.0f;
constexpr float kPathSeconds = 10.0f;

void PrintUsage() {
    std::fprintf(stderr,
                 "usage: nosp_instance_label --out FILE [--instances N] "
                 "[--distribution uniform|gaussian|diagonal|tower] [--seed S] [--poses P]\n");
}

bool ParseDistribution(const std::string& name, SceneDistribution& out) {
    if (name == "uniform") { out = SceneDistribution::UNIFORM_BOX; return true; }
    if (name == "gaussian") { out = SceneDistribution::GAUSSIAN_CLUSTER; return true; }
    if (name == "diagonal") { out = SceneDistribution::DIAGONAL_BAND; return true; }
    if (name == "tower") { out = SceneDistribution::TOWER_STACK; return true; }
    return false;
}

// The dominant-axis baseline's rule (DominantAxisPredictor): largest |view component|,
// ties to Y then Z. Offset is the grid point 0.5.
int DominantAxisOf(const Camera3D& camera) {
    const float fx = std::fabs(camera.target.x - camera.position.x);
    const float fy = std::fabs(camera.target.y - camera.position.y);
    const float fz = std::fabs(camera.target.z - camera.position.z);
    if (fy >= fx && fy >= fz) return 1;
    if (fz >= fx && fz >= fy) return 2;
    return 0;
}

} // namespace

int main(int argc, char** argv) {
    std::string outPath;
    std::uint64_t instanceCount = kDefaultInstances;
    std::uint32_t seed = kDefaultSeed;
    std::size_t poseCount = kDefaultPoses;
    SceneDistribution distribution = SceneDistribution::UNIFORM_BOX;

    for (int i = 1; i < argc; ++i) {
        const std::string flag = argv[i];
        if (i + 1 >= argc) {
            std::fprintf(stderr, "nosp_instance_label: %s needs a value\n", flag.c_str());
            PrintUsage();
            return 3;
        }
        const std::string value = argv[++i];
        if (flag == "--out") {
            outPath = value;
        } else if (flag == "--instances") {
            const long long parsed = std::strtoll(value.c_str(), nullptr, 10);
            if (parsed <= 0) {
                std::fprintf(stderr, "nosp_instance_label: --instances must be positive\n");
                return 3;
            }
            instanceCount = static_cast<std::uint64_t>(parsed);
        } else if (flag == "--seed") {
            seed = static_cast<std::uint32_t>(std::strtoul(value.c_str(), nullptr, 10));
        } else if (flag == "--poses") {
            const long long parsed = std::strtoll(value.c_str(), nullptr, 10);
            if (parsed < 10 || parsed > 2400) {
                std::fprintf(stderr, "nosp_instance_label: --poses must be in [10, 2400]\n");
                return 3;
            }
            poseCount = static_cast<std::size_t>(parsed);
        } else if (flag == "--distribution") {
            if (!ParseDistribution(value, distribution)) {
                std::fprintf(stderr, "nosp_instance_label: unknown distribution '%s'\n", value.c_str());
                return 3;
            }
        } else {
            std::fprintf(stderr, "nosp_instance_label: unknown flag '%s'\n", flag.c_str());
            PrintUsage();
            return 3;
        }
    }

    if (outPath.empty()) {
        PrintUsage();
        return 3;
    }

    std::string error;
    const nosp::benchmark::SceneSpec spec{ distribution, instanceCount, seed, kExtent, BoundingBox{} };
    const nosp::spatial::demo::DemoScene scene = nosp::spatial::demo::BuildBunnyInstanceScene(spec, error);
    if (scene.instances.empty()) {
        std::fprintf(stderr, "nosp_instance_label: %s\n", error.c_str());
        return 2;
    }

    // Fly-through through the densest instance cells: 10 s at a frame rate that gives
    // poseCount frames; the path function clamps the rate, so trim to what it returns.
    const float fps = static_cast<float>(poseCount) / kPathSeconds;
    const nosp::spatial::demo::CameraPath path =
        nosp::spatial::demo::BuildFlythroughPath(scene, seed, kPathSeconds, fps);
    const std::size_t usedPoses = std::min(poseCount, path.cameras.size());

    const nosp::spatial::LabelFrustum frustum{ kAspect, path.nearPlane, path.farPlane };
    const InstanceLabelSet labels = nosp::spatial::LabelInstanceCulling(
        scene.worldBounds, std::span<const Camera3D>(path.cameras.data(), usedPoses), frustum);

    if (!nosp::spatial::WriteInstanceLabels(outPath, labels, error)) {
        std::fprintf(stderr, "nosp_instance_label: %s\n", error.c_str());
        return 3;
    }

    // Headroom summary: oracle (per-pose argmin) vs the dominant-axis baseline.
    std::uint64_t oracleTotal = 0;
    std::uint64_t dominantTotal = 0;
    std::size_t axisDisagreements = 0;
    for (const auto& pose : labels.poses) {
        const std::size_t best = nosp::spatial::ArgminCandidate(pose);
        const int dominantAxis = DominantAxisOf(pose.pose);
        const std::size_t dominant = CandidateIndex(dominantAxis, nosp::kSplitOffsetSteps / 2);
        oracleTotal += CandidateCost(pose, best);
        dominantTotal += CandidateCost(pose, dominant);
        if (nosp::spatial::CandidateAxis(best) != dominantAxis) {
            ++axisDisagreements;
        }
    }
    const double n = labels.poses.empty() ? 1.0 : static_cast<double>(labels.poses.size());
    const double meanOracle = static_cast<double>(oracleTotal) / n;
    const double meanDominant = static_cast<double>(dominantTotal) / n;
    const double headroomPct = meanDominant > 0.0 ? 100.0 * (meanDominant - meanOracle) / meanDominant : 0.0;

    std::printf("instances %zu, poses %zu, candidates %zu, distribution %s, seed %u\n",
                scene.instances.size(), labels.poses.size(), nosp::spatial::kCandidateCount,
                nosp::benchmark::SceneDistributionName(distribution), static_cast<unsigned>(seed));
    std::printf("mean cost: oracle %.1f, dominant-axis %.1f, headroom %.2f%%, "
                "axis disagreements %zu/%zu\n",
                meanOracle, meanDominant, headroomPct, axisDisagreements, labels.poses.size());
    std::printf("wrote %s\n", outPath.c_str());
    return 0;
}
