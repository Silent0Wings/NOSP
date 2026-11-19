// nosp_occ_axis_compare: S_ff and P of the exact camera-forward cut against the exact
// world-axis cuts, per mesh (backlog `view-aligned-occlusion-measurement`). Views, ID
// buffers and scores follow nosp_occ_split audit, whose defaults are kept here.
//
//   nosp_occ_axis_compare --out-md PATH.md [--mesh LIST] [--views N=2048] [--resolution R=512]
//                         [--budget B=0.0025] [--seed S=1337] [--threads T]
//
// "Best axis per view" picks the best of six directions on each view, which no fixed
// tree could do, so it is generous to the axis side. "Best fixed axis" is the single
// direction with the highest median S_ff over the mesh. Output holds no timings.
// Exit codes: 0 = success, 3 = usage error, 2 = mesh error, 1 = I/O failure.

#include "occ_axis_core.hpp"

#include "nosp/camera/OrbitRig.hpp"
#include "nosp/render/FrustumExtractor.hpp"
#include "nosp/render/MeshAsset.hpp"
#include "nosp/spatial/MeshWindingCheck.hpp"
#include "nosp/spatial/VisibilityIdBuffer.hpp"

#include "raymath.h"

#include <algorithm>
#include <array>
#include <atomic>
#include <cmath>
#include <cstdio>
#include <cstdlib>
#include <filesystem>
#include <sstream>
#include <string>
#include <thread>
#include <vector>

using namespace nosp::spatial;
using nosp::bench::kWorldDirectionNames;
using nosp::bench::kWorldDirections;

namespace {

struct ViewResult {
    bool rendered = false;
    KeyCut depth{};
    std::array<KeyCut, kWorldDirections> axes{};
};

double Percentile(std::vector<double> v, double q) {
    if (v.empty()) return 0.0;
    std::sort(v.begin(), v.end());
    const double pos = q * static_cast<double>(v.size() - 1u);
    const std::size_t lo = static_cast<std::size_t>(std::floor(pos));
    const std::size_t hi = std::min(v.size() - 1u, lo + 1u);
    return v[lo] + (v[hi] - v[lo]) * (pos - static_cast<double>(lo));
}

struct Column {
    std::vector<double> s;
    std::vector<double> p;
    std::size_t feasible = 0u;

    void Add(const KeyCut& c) {
        // An infeasible cut skips nothing and is counted as such, as the audit's feasibility column implies.
        s.push_back(c.feasible ? static_cast<double>(c.score.skipped) : 0.0);
        p.push_back(c.feasible ? static_cast<double>(c.score.pixelLoss) : 0.0);
        feasible += c.feasible ? 1u : 0u;
    }
};

void WriteRow(std::FILE* md, const std::string& name, const Column& c) {
    std::fprintf(md, "| %s | %zu of %zu | %.4f | %.4f | %.4f | %.5f | %.5f | %.5f |\n", name.c_str(), c.feasible, c.s.size(),
                 Percentile(c.s, 0.5), Percentile(c.s, 0.1), Percentile(c.s, 0.9), Percentile(c.p, 0.5), Percentile(c.p, 0.95),
                 Percentile(c.p, 0.99));
}

} // namespace

int main(int argc, char** argv) {
    std::string outMd;
    std::string meshArg = "bunny,dragon_res4";
    int views = 2048;
    std::uint32_t resolution = 512u;
    float budget = 0.0025f;
    std::uint64_t seed = 1337u;
    unsigned threads = 0u;
    for (int i = 1; i + 1 < argc; i += 2) {
        const std::string k = argv[i];
        const char* v = argv[i + 1];
        if (k == "--out-md") outMd = v;
        else if (k == "--mesh") meshArg = v;
        else if (k == "--views") views = std::atoi(v);
        else if (k == "--resolution") resolution = static_cast<std::uint32_t>(std::atoi(v));
        else if (k == "--budget") budget = static_cast<float>(std::atof(v));
        else if (k == "--seed") seed = static_cast<std::uint64_t>(std::atoll(v));
        else if (k == "--threads") threads = static_cast<unsigned>(std::atoi(v));
        else {
            std::fprintf(stderr, "unknown argument %s\n", k.c_str());
            return 3;
        }
    }
    if (outMd.empty() || (argc % 2) == 0 || views <= 0 || resolution == 0u || !(budget > 0.0f)) {
        std::fprintf(stderr, "usage: nosp_occ_axis_compare --out-md PATH.md [--mesh LIST] [--views N] [--resolution R]\n"
                             "                             [--budget B] [--seed S] [--threads T]\n");
        return 3;
    }
    constexpr float kFovy = 45.0f;

    std::FILE* md = std::fopen(outMd.c_str(), "wb");
    if (md == nullptr) {
        std::fprintf(stderr, "[occ_axis] cannot write %s\n", outMd.c_str());
        return 1;
    }
    std::fprintf(md, "# View-aligned cut against world-axis cuts\n\nWritten by `nosp_occ_axis_compare`.\n\n");
    std::fprintf(md, "%d seeded orbit views per mesh (seed %llu), ID buffer %u x %u, pixel budget B = %g. "
                     "S_ff: share of front-facing frustum survivors skipped. P: share of covered pixels lost.\n\n",
                 views, static_cast<unsigned long long>(seed), resolution, resolution, static_cast<double>(budget));

    std::stringstream meshes(meshArg);
    std::string spec;
    while (std::getline(meshes, spec, ',')) {
        const std::string rel = spec == "bunny" ? "external/3d/bunny.obj.txt"
                              : spec == "dragon_res4" ? "external/3d/dragon_res4.obj.txt" : spec;
        const std::string path = nosp::render::ResolveAssetPath(rel);
        if (path.empty()) {
            std::fprintf(stderr, "[occ_axis] mesh not found: %s\n", rel.c_str());
            std::fclose(md);
            return 2;
        }
        const nosp::render::MeshLoadResult load = nosp::render::LoadObjMesh(path);
        if (!load.ok || load.mesh.Empty()) {
            std::fprintf(stderr, "[occ_axis] cannot load mesh: %s\n", path.c_str());
            std::fclose(md);
            return 2;
        }
        std::vector<Triangle> tris;
        (void)MeshWindingCheck::CheckAndRepair(load.mesh.triangles, tris);
        const Vector3 center = load.mesh.Center();
        const float radius = load.mesh.BoundingRadius();

        nosp::camera::OrbitParams op;
        op.count = views;
        op.fovyDeg = kFovy;
        op.relaxSeed = seed;
        const std::vector<nosp::camera::OrbitPose> poses = nosp::camera::OrbitRig::Generate(load.mesh.bounds, op);

        std::vector<ViewResult> results(poses.size());
        std::atomic<std::size_t> next{ 0u };
        const auto worker = [&]() {
            const std::size_t pixels = static_cast<std::size_t>(resolution) * resolution;
            std::vector<std::uint32_t> ids(pixels);
            std::vector<float> depth(pixels);
            std::vector<TriangleViewStats> stats(tris.size());
            std::vector<float> keys(tris.size());
            std::vector<std::uint32_t> scratch(tris.size());
            for (std::size_t i = next.fetch_add(1u); i < poses.size(); i = next.fetch_add(1u)) {
                const nosp::camera::OrbitPose& p = poses[i];
                const float dist = Vector3Distance(p.position, center);
                const float nearD = std::max(1e-3f * dist, 0.5f * (dist - radius));
                const float farD = dist + 2.0f * radius;
                const ViewFrame frame = VisibilityIdBuffer::MakeFrame(p.position, p.target, p.up, kFovy, nearD, farD);
                Camera3D cam = p.camera;
                cam.fovy = kFovy;
                const Frustum frustum = nosp::render::MakeFrustumFromCamera(cam, 1.0f, nearD, farD);
                IdBufferView buf{ ids, depth, resolution };
                if (!VisibilityIdBuffer::Render(tris, frame, { resolution }, buf)) continue;
                NearFarSplitScore::Gather(tris, buf, frustum, frame, stats);
                results[i].rendered = true;
                results[i].depth = OcclusionSplitOracle::ExactDepthCut(stats, budget, keys, scratch);
                results[i].axes = nosp::bench::WorldAxisCuts(tris, stats, budget, keys, scratch);
            }
        };
        const unsigned workers = threads > 0u ? threads : std::max(1u, std::thread::hardware_concurrency());
        std::vector<std::thread> pool;
        for (unsigned t = 0u; t < workers; ++t) pool.emplace_back(worker);
        for (std::thread& t : pool) t.join();

        Column depthCol;
        Column bestPerView;
        std::array<Column, kWorldDirections> perAxis;
        std::vector<double> depthMinusBest;
        std::size_t depthWins = 0u;
        std::size_t rendered = 0u;
        for (const ViewResult& r : results) {
            if (!r.rendered) continue;
            ++rendered;
            depthCol.Add(r.depth);
            const std::size_t best = nosp::bench::BestWorldAxis(r.axes);
            const KeyCut bestCut = best < kWorldDirections ? r.axes[best] : KeyCut{};
            bestPerView.Add(bestCut);
            for (std::size_t d = 0; d < kWorldDirections; ++d) perAxis[d].Add(r.axes[d]);
            const double ds = r.depth.feasible ? static_cast<double>(r.depth.score.skipped) : 0.0;
            const double bs = bestCut.feasible ? static_cast<double>(bestCut.score.skipped) : 0.0;
            depthMinusBest.push_back(ds - bs);
            depthWins += ds > bs ? 1u : 0u;
        }
        std::size_t fixedBest = 0u;
        for (std::size_t d = 1; d < kWorldDirections; ++d) {
            if (Percentile(perAxis[d].s, 0.5) > Percentile(perAxis[fixedBest].s, 0.5)) fixedBest = d;
        }

        std::fprintf(md, "## %s (%zu triangles, %zu views rendered)\n\n", spec.c_str(), tris.size(), rendered);
        std::fprintf(md, "| Cut | Feasible | Median S_ff | P10 S_ff | P90 S_ff | Median P | P95 P | P99 P |\n|---|---|---|---|---|---|---|---|\n");
        WriteRow(md, "view-aligned (camera forward)", depthCol);
        WriteRow(md, "best axis per view", bestPerView);
        WriteRow(md, std::string("best fixed axis (") + kWorldDirectionNames[fixedBest] + ")", perAxis[fixedBest]);
        std::fprintf(md, "\nView-aligned minus best axis per view, S_ff: median %.4f, P10 %.4f, P90 %.4f; view-aligned higher on %zu of %zu views.\n\n",
                     Percentile(depthMinusBest, 0.5), Percentile(depthMinusBest, 0.1), Percentile(depthMinusBest, 0.9), depthWins, rendered);
        std::printf("[occ_axis] %s: view-aligned median S_ff %.4f, best axis per view %.4f\n", spec.c_str(),
                    Percentile(depthCol.s, 0.5), Percentile(bestPerView.s, 0.5));
    }
    std::fclose(md);
    return 0;
}
