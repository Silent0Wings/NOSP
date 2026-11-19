// nosp_instance_oracle_bench: NOSP-oracle, dominant-axis and the other backends on a
// bunny-instance scene (backlog `oracle-predictor-and-benchmark`). This is the caller the
// entry says was missing: it reads a .nospinst and passes MakeNOSPOracleFactory to the
// harness. It is a new tool, not an edit of BenchmarkMain, so nosp_benchmark is not relinked.
//
//   nosp_instance_oracle_bench --labels FILE.nospinst --out-md PATH.md
//       [--instances 1000] [--distribution uniform|gaussian|diagonal|tower] [--seed 20261006]
//       [--poses 300] [--repetitions 3]
//
// Scene and path flags must equal the ones nosp_instance_label was given: the same builder
// reproduces the same boxes, and the oracle's Build() refuses any other set. Query times
// need tools/bench/run_measured.py to count; costs and parity are deterministic.
// Exit codes: 0 = success, 3 = usage error, 2 = scene or label error, 1 = parity or I/O failure.

#include "instance_oracle_core.hpp"

#include "../../src/spatial/NeuralIndexDemoScene.hpp"
#include "nosp/benchmark/ComparisonHarness.hpp"

#include <algorithm>
#include <cstdio>
#include <cstdlib>
#include <exception>
#include <memory>
#include <span>
#include <string>
#include <vector>

using nosp::benchmark::SceneDistribution;

namespace {

constexpr float kExtent = 20.0f;      // nosp_instance_label's scene extent
constexpr float kPathSeconds = 10.0f; // and its path length

bool ParseDistribution(const std::string& name, SceneDistribution& out) {
    if (name == "uniform") { out = SceneDistribution::UNIFORM_BOX; return true; }
    if (name == "gaussian") { out = SceneDistribution::GAUSSIAN_CLUSTER; return true; }
    if (name == "diagonal") { out = SceneDistribution::DIAGONAL_BAND; return true; }
    if (name == "tower") { out = SceneDistribution::TOWER_STACK; return true; }
    return false;
}

} // namespace

int main(int argc, char** argv) {
    std::string labelsPath;
    std::string outMd;
    std::string distName = "uniform";
    std::uint64_t instanceCount = 1000u;
    std::uint32_t seed = 20261006u;
    std::size_t poseCount = 300u;
    std::size_t repetitions = 3u;
    for (int i = 1; i + 1 < argc; i += 2) {
        const std::string k = argv[i];
        const char* v = argv[i + 1];
        if (k == "--labels") labelsPath = v;
        else if (k == "--out-md") outMd = v;
        else if (k == "--distribution") distName = v;
        else if (k == "--instances") instanceCount = static_cast<std::uint64_t>(std::atoll(v));
        else if (k == "--seed") seed = static_cast<std::uint32_t>(std::strtoul(v, nullptr, 10));
        else if (k == "--poses") poseCount = static_cast<std::size_t>(std::atoll(v));
        else if (k == "--repetitions") repetitions = static_cast<std::size_t>(std::atoll(v));
        else {
            std::fprintf(stderr, "unknown argument %s\n", k.c_str());
            return 3;
        }
    }
    SceneDistribution distribution = SceneDistribution::UNIFORM_BOX;
    if (labelsPath.empty() || outMd.empty() || (argc % 2) == 0 || instanceCount == 0u || poseCount == 0u ||
        !ParseDistribution(distName, distribution)) {
        std::fprintf(stderr, "usage: nosp_instance_oracle_bench --labels FILE --out-md PATH [--instances N]\n"
                             "       [--distribution uniform|gaussian|diagonal|tower] [--seed S] [--poses P] [--repetitions R]\n");
        return 3;
    }

    auto labels = std::make_shared<nosp::spatial::InstanceLabelSet>();
    std::string error;
    if (!nosp::spatial::ReadInstanceLabels(labelsPath, *labels, error)) {
        std::fprintf(stderr, "[instance_oracle] %s\n", error.c_str());
        return 2;
    }

    const nosp::benchmark::SceneSpec spec{ distribution, instanceCount, seed, kExtent, BoundingBox{} };
    const nosp::spatial::demo::DemoScene scene = nosp::spatial::demo::BuildBunnyInstanceScene(spec, error);
    if (scene.instances.empty()) {
        std::fprintf(stderr, "[instance_oracle] %s\n", error.c_str());
        return 2;
    }
    if (nosp::spatial::SceneFingerprint(scene.worldBounds) != labels->sceneFingerprint) {
        std::fprintf(stderr, "[instance_oracle] these labels were made from another scene: check --instances, --distribution, --seed\n");
        return 2;
    }

    const float fps = static_cast<float>(poseCount) / kPathSeconds;
    const nosp::spatial::demo::CameraPath path = nosp::spatial::demo::BuildFlythroughPath(scene, seed, kPathSeconds, fps);
    const std::span<const Camera3D> views(path.cameras.data(), std::min(poseCount, path.cameras.size()));
    if (views.size() != labels->poses.size()) {
        std::fprintf(stderr, "[instance_oracle] %zu path views but %zu labelled poses: check --poses\n", views.size(), labels->poses.size());
        return 2;
    }

    const nosp::bench::HeadroomRow head = nosp::bench::ComputeHeadroom(*labels);

    nosp::benchmark::HarnessConfig cfg;
    cfg.aspect = labels->frustum.aspect;
    cfg.nearDist = labels->frustum.nearDist;
    cfg.farDist = labels->frustum.farDist;
    cfg.repetitions = repetitions;
    std::vector<nosp::benchmark::BackendFactory> backends = nosp::benchmark::RegisterDefaultBackends();
    backends.push_back(nosp::benchmark::MakeNOSPOracleFactory(labels));
    nosp::benchmark::HarnessReport report;
    try {
        report = nosp::benchmark::RunComparison(cfg, backends, scene.worldBounds, views);
    } catch (const std::exception& e) {
        std::fprintf(stderr, "[instance_oracle] harness refused: %s\n", e.what());
        return 1;
    }

    std::FILE* md = std::fopen(outMd.c_str(), "wb");
    if (md == nullptr) {
        std::fprintf(stderr, "[instance_oracle] cannot write %s\n", outMd.c_str());
        return 1;
    }
    std::fprintf(md, "# Instance-culling headroom on bunny instances\n\nWritten by `nosp_instance_oracle_bench`.\n\n");
    std::fprintf(md, "- Scene: %zu bunny instances, %s, seed %u, mesh sha256 %s\n", scene.instances.size(), distName.c_str(),
                 static_cast<unsigned>(seed), scene.meshSha256.c_str());
    std::fprintf(md, "- Views: %zu fly-through poses; repetitions %zu; labels %s\n\n", views.size(), report.repetitions, labelsPath.c_str());
    std::fprintf(md, "## Headroom over dominant-axis (AABB tests + returned instances)\n\n");
    std::fprintf(md, "| Row | Poses | Mean oracle cost | Mean dominant-axis cost | Headroom |\n|---|---|---|---|---|\n");
    std::fprintf(md, "| Own argmin (ceiling) | %zu | %.1f | %.1f | %.2f %% |\n", head.poses, head.oracleSelf, head.dominant, head.SelfHeadroomPct());
    std::fprintf(md, "| Held out: odd poses from the even poses' labels | %zu | %.1f | %.1f | %.2f %% |\n\n", head.oddPoses, head.oracleHeldOut, head.dominantOnOdd, head.HeldOutHeadroomPct());
    std::fprintf(md, "Axis differs from dominant-axis on %zu of %zu poses.\n\n", head.axisDisagreements, head.poses);
    std::fprintf(md, "## Backends on the same views\n\n");
    std::fprintf(md, "| Backend | Parity | Mismatching frames | Visible, summed | Build us | Mean query us | Median | P95 | Memory bytes |\n|---|---|---|---|---|---|---|---|---|\n");
    for (const nosp::benchmark::BackendBenchmark& b : report.backends) {
        std::fprintf(md, "| %s | %s | %zu | %zu | %.1f | %.2f | %.2f | %.2f | %zu |\n", b.name.c_str(), b.parityPassed ? "pass" : "FAIL",
                     b.parityMismatches, b.totalVisible, b.buildTimeUs, b.meanQueryUs, b.medianQueryUs, b.p95QueryUs, b.memoryUsageBytes);
    }
    std::fclose(md);

    std::printf("[instance_oracle] %zu instances: headroom own argmin %.2f %%, held out %.2f %%; parity %s\n", scene.instances.size(),
                head.SelfHeadroomPct(), head.HeldOutHeadroomPct(), report.parityPassed ? "passed" : "FAILED");
    return report.parityPassed ? 0 : 1;
}
