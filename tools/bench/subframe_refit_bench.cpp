// nosp_subframe_refit_bench -- sub-frame-refit-criterion measurement harness.
//
// Times SubFrameRefit::StageAndSwap (predicted-plane partition + child-box
// recompute + frame-boundary swap) over N frames on the bunny-instances scene
// and prints p50/p95/p99/max in microseconds, plus the kernel work counters.
// Criterion: p99 <= 50 us at N >= 1000 frames.
//
//   nosp_subframe_refit_bench [--frames N] [--instances M] [--seed S]
//                             [--csv PATH] [--budget-us B] [--smoke]
// --smoke runs 32 frames on 256 instances (wiring check, not a measurement).
// Exit: 0 ok, 1 usage/IO, 2 scene build failed.

#include "../../src/spatial/NeuralIndexDemoScene.hpp"
#include "nosp/neural/SubFrameRefit.hpp"

#include <algorithm>
#include <chrono>
#include <cstdint>
#include <cstdio>
#include <cstdlib>
#include <cstring>
#include <filesystem>
#include <string>
#include <system_error>
#include <vector>

namespace {

std::string RepoRootFromSource() {
    std::error_code ec;
    std::filesystem::path p = std::filesystem::absolute(std::filesystem::path(__FILE__), ec);
    if (ec) return {};
    p = p.parent_path().parent_path().parent_path();
    if (!std::filesystem::is_regular_file(p / "external" / "3d" / "bunny.obj.txt", ec)) return {};
    return p.string();
}

double Percentile(const std::vector<double>& sorted, double q) {
    if (sorted.empty()) return 0.0;
    const std::size_t i = static_cast<std::size_t>(q * static_cast<double>(sorted.size() - 1) + 0.5);
    return sorted[std::min(i, sorted.size() - 1)];
}

} // namespace

int main(int argc, char** argv) {
    std::size_t frames = 1000, instances = 1000;
    std::uint64_t seed = 1337;
    double budgetUs = 50.0;
    std::string csvPath;
    bool smoke = false;
    for (int i = 1; i < argc; ++i) {
        const std::string a = argv[i];
        const char* v = (i + 1 < argc) ? argv[i + 1] : nullptr;
        if (a == "--smoke") smoke = true;
        else if (a == "--frames" && v) { frames = std::strtoull(v, nullptr, 10); ++i; }
        else if (a == "--instances" && v) { instances = std::strtoull(v, nullptr, 10); ++i; }
        else if (a == "--seed" && v) { seed = std::strtoull(v, nullptr, 10); ++i; }
        else if (a == "--budget-us" && v) { budgetUs = std::atof(v); ++i; }
        else if (a == "--csv" && v) { csvPath = v; ++i; }
        else {
            std::fprintf(stderr, "usage: nosp_subframe_refit_bench [--frames N] [--instances M] "
                                 "[--seed S] [--csv PATH] [--budget-us B] [--smoke]\n");
            return 1;
        }
    }
    if (smoke) { frames = 32; instances = 256; }
    if (frames == 0 || instances == 0) return 1;

    std::string error;
    const std::string repoRoot = RepoRootFromSource();
    nosp::spatial::demo::BunnyInstanceMesh mesh = nosp::spatial::demo::LoadBunnyInstanceMesh(error);
    if (!mesh.ok && !repoRoot.empty()) mesh = nosp::spatial::demo::LoadBunnyInstanceMesh(error, repoRoot);
    if (!mesh.ok) {
        std::fprintf(stderr, "nosp_subframe_refit_bench: bunny load failed: %s\n", error.c_str());
        return 2;
    }
    const nosp::benchmark::SceneSpec spec{ nosp::benchmark::SceneDistribution::GAUSSIAN_CLUSTER,
                                           instances, seed, 20.0f, mesh.localBounds };
    nosp::spatial::demo::DemoScene scene = nosp::spatial::demo::BuildBunnyInstanceScene(spec, error);
    if (scene.instances.empty() && !repoRoot.empty())
        scene = nosp::spatial::demo::BuildBunnyInstanceScene(spec, error, repoRoot);
    if (scene.instances.empty()) {
        std::fprintf(stderr, "nosp_subframe_refit_bench: scene failed: %s\n", error.c_str());
        return 2;
    }

    nosp::neural::SubFrameRefit kernel;
    kernel.Setup(scene.worldBounds);

    // Deterministic predicted planes: axis cycles, offset from an LCG in the
    // controller's [0.05, 0.95] band, resolved against the scene bounds.
    std::vector<nosp::neural::RefitPlane> planes(frames);
    std::uint64_t s = seed ^ 0x9E3779B97F4A7C15ull;
    for (std::size_t f = 0; f < frames; ++f) {
        s = s * 6364136223846793005ull + 1442695040888963407ull;
        nosp::neural::SplitPrediction p;
        p.axis = static_cast<int>(f % 3);
        p.offset = 0.05f + 0.9f * static_cast<float>((s >> 40) & 0xFFFFFF) / 16777215.0f;
        planes[f] = nosp::neural::PlaneFromPrediction(p, scene.sceneBounds);
    }

    for (std::size_t w = 0; w < std::min<std::size_t>(frames, 16); ++w) kernel.StageAndSwap(planes[w]);

    std::vector<double> us(frames);
    for (std::size_t f = 0; f < frames; ++f) {
        const auto t0 = std::chrono::steady_clock::now();
        kernel.StageAndSwap(planes[f]);
        const auto t1 = std::chrono::steady_clock::now();
        us[f] = std::chrono::duration<double, std::micro>(t1 - t0).count();
    }

    std::vector<double> sorted = us;
    std::sort(sorted.begin(), sorted.end());
    const double p50 = Percentile(sorted, 0.50), p95 = Percentile(sorted, 0.95),
                 p99 = Percentile(sorted, 0.99), mx = sorted.back();
    const auto& c = kernel.Counters();
    std::printf("subframe_refit instances=%zu frames=%zu%s\n", instances, frames, smoke ? " (smoke)" : "");
    std::printf("us p50=%.3f p95=%.3f p99=%.3f max=%.3f budget_p99=%.1f\n", p50, p95, p99, mx, budgetUs);
    std::printf("counters stages=%llu swaps=%llu visited=%llu exchanges=%llu unions=%llu\n",
                static_cast<unsigned long long>(c.stages), static_cast<unsigned long long>(c.swaps),
                static_cast<unsigned long long>(c.instancesVisited),
                static_cast<unsigned long long>(c.elementExchanges),
                static_cast<unsigned long long>(c.boxUnions));
    const char* verdict = smoke ? "SMOKE (not a measurement)"
                          : frames < 1000 ? "INCONCLUSIVE (frames < 1000)"
                          : (p99 <= budgetUs ? "PASS" : "FAIL");
    std::printf("verdict %s\n", verdict);

    if (!csvPath.empty()) {
        std::FILE* fp = std::fopen(csvPath.c_str(), "w");
        if (!fp) { std::fprintf(stderr, "cannot open %s\n", csvPath.c_str()); return 1; }
        std::fprintf(fp, "# instances=%zu frames=%zu seed=%llu p50=%.3f p95=%.3f p99=%.3f max=%.3f\n", instances,
                     frames, static_cast<unsigned long long>(seed), p50, p95, p99, mx);
        std::fprintf(fp, "frame,axis,position,microseconds\n");
        for (std::size_t f = 0; f < frames; ++f)
            std::fprintf(fp, "%zu,%d,%.6f,%.4f\n", f, planes[f].axis, static_cast<double>(planes[f].position), us[f]);
        std::fclose(fp);
    }
    return 0;
}
