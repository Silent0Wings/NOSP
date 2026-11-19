// nosp_greedy_joint_check: quantifies the greedy gap of the depth-2 label tree against
// the exact joint search over the same candidate grid (backlog `greedy-vs-joint-check`;
// see greedy_joint_core.hpp for why the search is exact).
//
//   nosp_greedy_joint_check --out-md PATH.md --out-csv PATH.csv
//                           [--mesh OBJ] [--views N=32] [--steps S=50] [--rays M=64]
//                           [--threads T=hardware]
//
// Views run in parallel; each view is single-threaded, and the outputs are written in
// view order, so the numbers do not depend on --threads. No timing enters any cost.
// Exit codes: 0 = success, 3 = usage error, 2 = mesh error, 1 = I/O or invariant failure.

#include "greedy_joint_core.hpp"

#include "nosp/camera/OrbitRig.hpp"
#include "nosp/render/MeshAsset.hpp"
#include "nosp/spatial/DatasetProvenance.hpp"

#include <algorithm>
#include <atomic>
#include <chrono>
#include <cstdio>
#include <cstdlib>
#include <mutex>
#include <string>
#include <thread>
#include <vector>

namespace {

using nosp::bench::GreedyJointView;

struct Args {
    std::string mesh;
    std::string outMd;
    std::string outCsv;
    int views = 32;
    std::uint32_t steps = 50u;
    std::uint32_t rays = 64u;
    unsigned threads = 0u;
};

void Usage() {
    std::fprintf(stderr,
                 "usage: nosp_greedy_joint_check --out-md PATH.md --out-csv PATH.csv\n"
                 "                               [--mesh OBJ] [--views N=32] [--steps S=50] [--rays M=64]\n"
                 "                               [--threads T]\n");
}

bool ParseArgs(int argc, char** argv, Args& a) {
    for (int i = 1; i < argc; ++i) {
        const std::string k = argv[i];
        if (i + 1 >= argc) return false;
        const char* v = argv[++i];
        if (k == "--mesh") a.mesh = v;
        else if (k == "--out-md") a.outMd = v;
        else if (k == "--out-csv") a.outCsv = v;
        else if (k == "--views") a.views = std::atoi(v);
        else if (k == "--steps") a.steps = static_cast<std::uint32_t>(std::atoi(v));
        else if (k == "--rays") a.rays = static_cast<std::uint32_t>(std::atoi(v));
        else if (k == "--threads") a.threads = static_cast<unsigned>(std::atoi(v));
        else return false;
    }
    return !a.outMd.empty() && !a.outCsv.empty() && a.views > 0 && a.steps > 0u && a.rays > 0u;
}

double Percentile(std::vector<double> v, double p) {
    if (v.empty()) return 0.0;
    std::sort(v.begin(), v.end());
    const std::size_t i = std::min(v.size() - 1u, static_cast<std::size_t>(p * static_cast<double>(v.size() - 1u) + 0.5));
    return v[i];
}

} // namespace

int main(int argc, char** argv) {
    Args args;
    if (!ParseArgs(argc, argv, args)) {
        Usage();
        return 3;
    }

    std::string meshPath = args.mesh;
    if (meshPath.empty()) {
        meshPath = nosp::render::ResolveBunnyAssetPath();
        std::string sha;
        std::string err;
        if (meshPath.empty() || !nosp::spatial::ComputeFileSha256Hex(meshPath, sha, &err) ||
            sha != nosp::render::kBunnyAssetSha256) {
            std::fprintf(stderr, "[greedy_joint] canonical bunny missing or hash mismatch\n");
            return 2;
        }
    }
    const nosp::render::MeshLoadResult mesh = nosp::render::LoadObjMesh(meshPath);
    if (!mesh.ok || mesh.mesh.Empty()) {
        std::fprintf(stderr, "[greedy_joint] mesh has no usable triangles: %s\n", meshPath.c_str());
        return 2;
    }
    const std::span<const nosp::spatial::Triangle> tris{ mesh.mesh.triangles };
    const BoundingBox bounds = nosp::spatial::OptimalSliceEvaluator::ComputeSceneBounds(tris);

    nosp::camera::OrbitParams orbit{};
    orbit.count = args.views;
    const std::vector<nosp::camera::OrbitPose> poses = nosp::camera::OrbitRig::Generate(bounds, orbit);

    nosp::spatial::EvaluatorConfig eval{};
    eval.stepCount = args.steps;
    eval.rayGridResolution = args.rays;
    eval.viewDepthSteps = 0u;

    const unsigned threads = args.threads > 0u ? args.threads : std::max(1u, std::thread::hardware_concurrency());
    std::vector<GreedyJointView> results(poses.size());
    std::atomic<std::size_t> next{ 0u };
    std::atomic<std::size_t> done{ 0u };
    std::mutex logMutex;
    const auto start = std::chrono::steady_clock::now();
    const auto worker = [&]() {
        std::vector<Ray> rays;
        for (std::size_t i = next.fetch_add(1u); i < poses.size(); i = next.fetch_add(1u)) {
            nosp::camera::ViewpointMetricProfiler::GenerateRayGrid(poses[i].camera, eval.rayGridResolution,
                                                                   eval.aspectRatio, rays, 0u);
            results[i] = nosp::bench::EvaluateView(tris, poses[i].camera, bounds, rays, eval);
            const std::size_t d = done.fetch_add(1u) + 1u;
            const std::chrono::duration<double> el = std::chrono::steady_clock::now() - start;
            const std::lock_guard<std::mutex> lock(logMutex);
            std::printf("[greedy_joint] %zu/%zu views, elapsed %.1f s\n", d, poses.size(), el.count());
            std::fflush(stdout);
        }
    };
    std::vector<std::thread> pool;
    for (unsigned t = 0u; t < threads; ++t) pool.emplace_back(worker);
    for (std::thread& t : pool) t.join();

    std::FILE* csv = std::fopen(args.outCsv.c_str(), "wb");
    if (csv == nullptr) {
        std::fprintf(stderr, "[greedy_joint] cannot write %s\n", args.outCsv.c_str());
        return 1;
    }
    std::fprintf(csv, "view,valid,sah,greedy,joint,gap_pct,same_root,decomposition_error,roots,trees,"
                      "greedy_axes,greedy_ts,joint_axes,joint_ts\n");
    std::vector<double> gaps;
    std::vector<double> greedyOverSah;
    std::vector<double> jointOverSah;
    std::size_t invalid = 0u;
    std::size_t sameRoot = 0u;
    std::size_t zeroGap = 0u;
    double maxDecomp = 0.0;
    std::uint64_t trees = 0u;
    bool orderViolated = false;
    for (std::size_t i = 0; i < results.size(); ++i) {
        const GreedyJointView& r = results[i];
        std::fprintf(csv, "%zu,%d,%.6f,%.6f,%.6f,%.6f,%d,%.9f,%u,%llu,%d|%d|%d,%.4f|%.4f|%.4f,%d|%d|%d,%.4f|%.4f|%.4f\n",
                     i, r.valid ? 1 : 0, r.sahCost, r.greedyCost, r.jointCost, r.GapPct(), r.SameRoot() ? 1 : 0,
                     r.decompositionError, r.rootsSearched, static_cast<unsigned long long>(r.treesBuilt),
                     r.greedyAxis[0], r.greedyAxis[1], r.greedyAxis[2],
                     static_cast<double>(r.greedyT[0]), static_cast<double>(r.greedyT[1]), static_cast<double>(r.greedyT[2]),
                     r.jointAxis[0], r.jointAxis[1], r.jointAxis[2],
                     static_cast<double>(r.jointT[0]), static_cast<double>(r.jointT[1]), static_cast<double>(r.jointT[2]));
        if (!r.valid) {
            ++invalid;
            continue;
        }
        gaps.push_back(r.GapPct());
        greedyOverSah.push_back(r.greedyCost / r.sahCost);
        jointOverSah.push_back(r.jointCost / r.sahCost);
        sameRoot += r.SameRoot() ? 1u : 0u;
        zeroGap += r.GapPct() <= 0.0 ? 1u : 0u;
        maxDecomp = std::max(maxDecomp, r.decompositionError);
        trees += r.treesBuilt;
        if (r.jointCost > r.greedyCost + 1e-6) orderViolated = true;
    }
    std::fclose(csv);

    const auto mean = [](const std::vector<double>& v) {
        double s = 0.0;
        for (const double x : v) s += x;
        return v.empty() ? 0.0 : s / static_cast<double>(v.size());
    };
    std::FILE* md = std::fopen(args.outMd.c_str(), "wb");
    if (md == nullptr) {
        std::fprintf(stderr, "[greedy_joint] cannot write %s\n", args.outMd.c_str());
        return 1;
    }
    const std::chrono::duration<double> total = std::chrono::steady_clock::now() - start;
    std::fprintf(md, "# Greedy versus joint depth-2 search\n\n");
    std::fprintf(md, "Written by `nosp_greedy_joint_check`. Costs are the frozen metric on full traced trees.\n\n");
    std::fprintf(md, "- Mesh: %s (%zu triangles)\n", meshPath.c_str(), tris.size());
    std::fprintf(md, "- Views: %zu (OrbitRig defaults), %zu valid; rays %u x %u\n", poses.size(), gaps.size(), args.rays, args.rays);
    std::fprintf(md, "- Grid: %zu candidates per plane (steps %u)\n", nosp::spatial::OptimalSliceEvaluator::GenerateCandidateGrid(args.steps).size(), args.steps);
    std::fprintf(md, "- Trees built: %llu; elapsed %.1f s on %u threads\n\n", static_cast<unsigned long long>(trees), total.count(), threads);
    std::fprintf(md, "| Measure | Mean | Median | P90 | Max |\n|---|---|---|---|---|\n");
    std::fprintf(md, "| Greedy gap, %% of greedy cost | %.4f | %.4f | %.4f | %.4f |\n", mean(gaps), Percentile(gaps, 0.5), Percentile(gaps, 0.9), gaps.empty() ? 0.0 : *std::max_element(gaps.begin(), gaps.end()));
    std::fprintf(md, "| Greedy / SAH | %.4f | %.4f | %.4f | %.4f |\n", mean(greedyOverSah), Percentile(greedyOverSah, 0.5), Percentile(greedyOverSah, 0.9), greedyOverSah.empty() ? 0.0 : *std::max_element(greedyOverSah.begin(), greedyOverSah.end()));
    std::fprintf(md, "| Joint / SAH | %.4f | %.4f | %.4f | %.4f |\n\n", mean(jointOverSah), Percentile(jointOverSah, 0.5), Percentile(jointOverSah, 0.9), jointOverSah.empty() ? 0.0 : *std::max_element(jointOverSah.begin(), jointOverSah.end()));
    std::fprintf(md, "- Views where greedy already equals the joint optimum: %zu of %zu\n", zeroGap, gaps.size());
    std::fprintf(md, "- Views where the joint root equals the greedy root: %zu of %zu\n", sameRoot, gaps.size());
    std::fprintf(md, "- Largest decomposition error on a winner: %.9f\n", maxDecomp);
    std::fclose(md);

    std::printf("[greedy_joint] mean gap %.4f %%, max %.4f %%, %zu invalid, max decomposition error %.9f\n",
                mean(gaps), gaps.empty() ? 0.0 : *std::max_element(gaps.begin(), gaps.end()), invalid, maxDecomp);
    if (orderViolated) {
        std::fprintf(stderr, "[greedy_joint] a joint cost exceeded its greedy cost: the decomposition is broken\n");
        return 1;
    }
    return gaps.empty() ? 1 : 0;
}
