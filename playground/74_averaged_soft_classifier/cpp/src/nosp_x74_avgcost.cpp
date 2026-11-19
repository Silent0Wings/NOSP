// nosp_x74_avgcost - idea 74 (averaged soft classifier): the counted cost of every AxisFamily candidate tree on
// every view, on several jittered ray grids.
//
//   nosp_x74_avgcost --poses CSV --out PREFIX [--mesh OBJ] --rays M --jitters 5,6,7,8 --ct X --ci X
//                    [--threads N] [--parity-views N]
//
// The 153 AxisFamily candidates (3 axes x 51 offsets, EvaluatorConfig{}.stepCount) are generated once per mesh from
// the mesh's scene bounds. Each candidate tree is built ONCE with SplitConstrainedBuilder::BuildWithSplit and the
// dataset's own BuildConfig (EvaluatorConfig{}.buildConfig), then traced on every view and every jitter. The work is
// plane-outer: a worker claims one candidate, builds its tree, and counts it on all views x jitters.
// Rays for jitter j and a pose: GenerateRayGrid(pose.camera, M, 1.0f, M, j). Cost is the dataset's composite
// ViewpointMetricProfiler::ProfileViewpoint primaryCost = ct * boxTests + ci * triTests.
//
// A candidate that the mesh rejects (degenerate candidate, or a forced root with no usable two-sided split, see
// HasUsableRoot) is a rejected cell: NaN in every matrix and 1 in the rejected mask. A rejection that depends on
// the view's rays (the labeler's ScoreFixedPlane valid flag) is NOT recomputed here: the flow masks the cells the
// dataset itself marked +inf. AssignNearFirstHints is not called.
//
// Outputs (PREFIX is a path prefix):
//   PREFIX_cost_j<J>.bin   little-endian float64, row-major views x 153, NaN for a rejected candidate
//   PREFIX_rejected.csv    header "cell,rejected", one line per cell
//   PREFIX_parity.csv      header "view,cell,cost"; jitter 0, the first N parity views evenly spaced, all
//                          non-rejected cells, cost as %.17g; the flow compares float32(cost) to costVector
//   PREFIX_meta.json       views, cells, rays, ct, ci, jitters, parity view ids, mesh triangles
// Exit codes: 0 ok, 1 usage, 2 failure.

#include "nosp/camera/OrbitRig.hpp"
#include "nosp/camera/ViewpointMetricProfiler.hpp"
#include "nosp/render/MeshAsset.hpp"
#include "nosp/spatial/DatasetProvenance.hpp"
#include "nosp/spatial/OptimalSliceEvaluator.hpp"
#include "nosp/spatial/SplitConstrainedBuilder.hpp"
#include "nosp/spatial/SplitFamily.hpp"
#include "nosp/spatial/TraversalKernel.hpp"

#include <algorithm>
#include <atomic>
#include <cmath>
#include <cstddef>
#include <cstdint>
#include <cstdio>
#include <cstdlib>
#include <exception>
#include <limits>
#include <mutex>
#include <span>
#include <sstream>
#include <stdexcept>
#include <string>
#include <thread>
#include <vector>

using namespace nosp::spatial;

namespace {

struct Args {
    std::string posesPath;
    std::string outPrefix;
    std::string meshPath;
    std::uint32_t rays = 0;
    std::vector<std::uint32_t> jitters;
    std::uint32_t threads = 1;
    std::uint32_t parityViews = 0;
    float ct = 1.0f;
    float ci = 1.2f;
};

void Usage() {
    std::fprintf(stderr,
                 "usage: nosp_x74_avgcost --poses CSV --out PREFIX [--mesh OBJ] --rays M --jitters J[,J...]\n"
                 "                        --ct X --ci X [--threads N] [--parity-views N]\n"
                 "  --poses CSV        pose list from `nosp_datagen --dump-poses` (required)\n"
                 "  --out PREFIX       writes PREFIX_cost_j<J>.bin, PREFIX_rejected.csv, PREFIX_parity.csv, PREFIX_meta.json\n"
                 "  --mesh OBJ         mesh (default: the canonical bunny, SHA-256 verified)\n"
                 "  --jitters          ray-grid jitter seeds, e.g. 5,6,7,8\n"
                 "exit codes: 0 ok, 1 usage, 2 failure\n");
}

bool ParseU32(const std::string& s, std::uint32_t& out) {
    if (s.empty() || s[0] == '-' || s[0] == '+') return false;
    char* end = nullptr;
    const unsigned long long v = std::strtoull(s.c_str(), &end, 10);
    if (end == s.c_str() || *end != '\0' || v > std::numeric_limits<std::uint32_t>::max()) return false;
    out = static_cast<std::uint32_t>(v);
    return true;
}

bool ParseF(const std::string& s, float& out) {
    if (s.empty()) return false;
    char* end = nullptr;
    const float v = std::strtof(s.c_str(), &end);
    if (end == s.c_str() || *end != '\0' || !std::isfinite(v)) return false;
    out = v;
    return true;
}

bool ParseArgs(int argc, char** argv, Args& a) {
    bool haveRays = false, haveCt = false, haveCi = false;
    for (int i = 1; i < argc; ++i) {
        const std::string arg = argv[i];
        if (arg == "--help" || arg == "-h") return false;
        const bool known = arg == "--poses" || arg == "--out" || arg == "--mesh" || arg == "--rays" || arg == "--jitters" ||
                           arg == "--ct" || arg == "--ci" || arg == "--threads" || arg == "--parity-views";
        if (!known) {
            std::fprintf(stderr, "[x74_avgcost] unknown argument: %s\n", arg.c_str());
            return false;
        }
        if (i + 1 >= argc) {
            std::fprintf(stderr, "[x74_avgcost] %s needs a value\n", arg.c_str());
            return false;
        }
        const std::string v = argv[++i];
        std::uint32_t u = 0;
        if (arg == "--poses") a.posesPath = v;
        else if (arg == "--out") a.outPrefix = v;
        else if (arg == "--mesh") a.meshPath = v;
        else if (arg == "--ct") { if (!ParseF(v, a.ct)) return false; haveCt = true; }
        else if (arg == "--ci") { if (!ParseF(v, a.ci)) return false; haveCi = true; }
        else if (arg == "--rays") { if (!ParseU32(v, u) || u == 0 || u > 512) return false; a.rays = u; haveRays = true; }
        else if (arg == "--threads") { if (!ParseU32(v, u) || u == 0) return false; a.threads = u; }
        else if (arg == "--parity-views") { if (!ParseU32(v, u)) return false; a.parityViews = u; }
        else if (arg == "--jitters") {
            std::stringstream ss(v);
            for (std::string tok; std::getline(ss, tok, ',');) {
                if (!ParseU32(tok, u)) return false;
                if (std::find(a.jitters.begin(), a.jitters.end(), u) != a.jitters.end()) return false;
                a.jitters.push_back(u);
            }
        } else {
            std::fprintf(stderr, "[x74_avgcost] unknown argument: %s\n", arg.c_str());
            return false;
        }
    }
    if (a.posesPath.empty() || a.outPrefix.empty() || a.jitters.empty()) return false;
    if (!(haveRays && haveCt && haveCi)) {
        std::fprintf(stderr, "[x74_avgcost] --rays --ct --ci are required\n");
        return false;
    }
    return true;
}

bool WriteBinary(const std::string& path, const std::vector<double>& data) {
    std::FILE* f = std::fopen(path.c_str(), "wb");
    if (f == nullptr) return false;
    const std::size_t written = std::fwrite(data.data(), sizeof(double), data.size(), f);
    const bool closed = std::fclose(f) == 0;
    return written == data.size() && closed;
}

} // namespace

int main(int argc, char** argv) {
    Args args;
    if (!ParseArgs(argc, argv, args)) {
        Usage();
        return 1;
    }
    try {
        std::string meshPath = args.meshPath;
        if (meshPath.empty()) {
            meshPath = nosp::render::ResolveBunnyAssetPath();
            if (meshPath.empty()) {
                std::fprintf(stderr, "[x74_avgcost] canonical mesh not found: %s\n", nosp::render::kBunnyAssetRelativePath);
                return 2;
            }
            std::string sha;
            std::string shaErr;
            if (!ComputeFileSha256Hex(meshPath, sha, &shaErr) || sha != nosp::render::kBunnyAssetSha256) {
                std::fprintf(stderr, "[x74_avgcost] refusing an unverified canonical bunny at %s\n", meshPath.c_str());
                return 2;
            }
        }
        const nosp::render::MeshLoadResult mesh = nosp::render::LoadObjMesh(meshPath);
        if (!mesh.ok || mesh.mesh.Empty()) {
            std::fprintf(stderr, "[x74_avgcost] mesh has no usable triangles: %s\n", meshPath.c_str());
            return 2;
        }
        const std::span<const Triangle> tris{ mesh.mesh.triangles };

        std::vector<nosp::camera::OrbitPose> poses;
        std::string poseErr;
        if (!ReadPosesCsv(args.posesPath, poses, poseErr) || poses.empty()) {
            std::fprintf(stderr, "[x74_avgcost] cannot read poses %s: %s\n", args.posesPath.c_str(), poseErr.c_str());
            return 2;
        }
        const std::size_t views = poses.size();

        const EvaluatorConfig cfg{};  // the dataset's own configuration (stepCount, buildConfig, minTriangleRatio)
        const AxisFamily axis(cfg.stepCount);
        const std::size_t cells = axis.CandidateCount();
        const BoundingBox bounds = OptimalSliceEvaluator::ComputeSceneBounds(tris);
        std::vector<FamilyCandidate> candidates(cells);
        {
            const FamilyContext ctx{ poses.front().camera, bounds, tris, nullptr, cfg.minTriangleRatio };
            axis.Generate(ctx, candidates);
        }

        // jitter slots: the requested ones, plus jitter 0 for the parity views (kept out of the matrices).
        const std::size_t nJit = args.jitters.size();
        const std::size_t parityCount = std::min<std::size_t>(args.parityViews, views);
        std::vector<std::size_t> parityIds;
        for (std::size_t i = 0; i < parityCount; ++i) parityIds.push_back(i * views / parityCount);
        std::vector<std::vector<double>> matrices(nJit, std::vector<double>(views * cells, std::numeric_limits<double>::quiet_NaN()));
        std::vector<double> parityCost(parityCount * cells, std::numeric_limits<double>::quiet_NaN());
        std::vector<char> rejected(cells, 0);

        nosp::camera::ViewpointProfilerConfig prof;
        prof.gridResolution = args.rays;
        prof.aspectRatio = 1.0f;
        prof.ct = args.ct;
        prof.ci = args.ci;

        std::fprintf(stderr, "[x74_avgcost] mesh %s: %zu triangles, %zu views, %zu cells, %zu jitters, %ux%u rays, %u threads\n",
                     meshPath.c_str(), tris.size(), views, cells, nJit, args.rays, args.rays, args.threads);

        std::atomic<std::size_t> claim{ 0 };
        std::atomic<bool> failed{ false };
        std::mutex errMutex;
        std::string workerError;

        auto worker = [&]() {
            try {
                BuildArena arena;
                arena.Reserve(static_cast<std::uint32_t>(tris.size()));
                FlatBVH tree;
                std::vector<Ray> rays;
                std::vector<RayHit> hits;
                while (!failed.load(std::memory_order_relaxed)) {
                    const std::size_t c = claim.fetch_add(1, std::memory_order_relaxed);
                    if (c >= cells) break;
                    const FamilyCandidate& cand = candidates[c];
                    bool usable = false;
                    if (!cand.degenerate) {
                        SplitConstrainedBuilder::BuildWithSplit(tris, cand.plane, cfg.buildConfig, arena, tree);
                        usable = HasUsableRoot(tree);
                    }
                    if (!usable) {
                        rejected[c] = 1;  // each worker writes only its own cell
                        continue;
                    }
                    for (std::size_t v = 0; v < views; ++v) {
                        for (std::size_t j = 0; j < nJit; ++j) {
                            rays.clear();
                            nosp::camera::ViewpointMetricProfiler::GenerateRayGrid(poses[v].camera, args.rays, 1.0f, rays,
                                                                                   args.jitters[j]);
                            if (rays.empty()) throw std::runtime_error("the ray generator returned no rays");
                            hits.assign(rays.size(), RayHit{});
                            matrices[j][v * cells + c] =
                                nosp::camera::ViewpointMetricProfiler::ProfileViewpoint(tree, tris, rays, hits, prof).primaryCost;
                        }
                    }
                    for (std::size_t p = 0; p < parityCount; ++p) {
                        rays.clear();
                        nosp::camera::ViewpointMetricProfiler::GenerateRayGrid(poses[parityIds[p]].camera, args.rays, 1.0f,
                                                                               rays, 0);
                        if (rays.empty()) throw std::runtime_error("the ray generator returned no rays");
                        hits.assign(rays.size(), RayHit{});
                        parityCost[p * cells + c] =
                            nosp::camera::ViewpointMetricProfiler::ProfileViewpoint(tree, tris, rays, hits, prof).primaryCost;
                    }
                }
            } catch (const std::exception& e) {
                std::lock_guard<std::mutex> lock(errMutex);
                if (workerError.empty()) workerError = e.what();
                failed.store(true);
            }
        };
        {
            std::vector<std::jthread> pool;
            const std::size_t n = std::min<std::size_t>(args.threads, cells);
            for (std::size_t t = 0; t < n; ++t) pool.emplace_back(worker);
        }
        if (failed.load()) {
            std::fprintf(stderr, "[x74_avgcost] FAILED: %s\n", workerError.c_str());
            return 2;
        }

        for (std::size_t j = 0; j < nJit; ++j) {
            const std::string path = args.outPrefix + "_cost_j" + std::to_string(args.jitters[j]) + ".bin";
            if (!WriteBinary(path, matrices[j])) {
                std::fprintf(stderr, "[x74_avgcost] cannot write %s\n", path.c_str());
                return 2;
            }
        }
        {
            std::FILE* f = std::fopen((args.outPrefix + "_rejected.csv").c_str(), "wb");
            if (f == nullptr) {
                std::fprintf(stderr, "[x74_avgcost] cannot write the rejected mask\n");
                return 2;
            }
            std::fprintf(f, "cell,rejected\n");
            for (std::size_t c = 0; c < cells; ++c) std::fprintf(f, "%zu,%d\n", c, rejected[c] ? 1 : 0);
            if (std::fclose(f) != 0) return 2;
        }
        {
            std::FILE* f = std::fopen((args.outPrefix + "_parity.csv").c_str(), "wb");
            if (f == nullptr) {
                std::fprintf(stderr, "[x74_avgcost] cannot write the parity file\n");
                return 2;
            }
            std::fprintf(f, "view,cell,cost\n");
            for (std::size_t p = 0; p < parityCount; ++p) {
                for (std::size_t c = 0; c < cells; ++c) {
                    if (rejected[c]) continue;
                    std::fprintf(f, "%zu,%zu,%.17g\n", parityIds[p], c, parityCost[p * cells + c]);
                }
            }
            if (std::fclose(f) != 0) return 2;
        }
        {
            std::FILE* f = std::fopen((args.outPrefix + "_meta.json").c_str(), "wb");
            if (f == nullptr) {
                std::fprintf(stderr, "[x74_avgcost] cannot write the meta file\n");
                return 2;
            }
            std::fprintf(f, "{\"views\": %zu, \"cells\": %zu, \"rays\": %u, \"ct\": %.9g, \"ci\": %.9g, \"triangles\": %zu, \"jitters\": [",
                         views, cells, args.rays, double(args.ct), double(args.ci), tris.size());
            for (std::size_t j = 0; j < nJit; ++j) std::fprintf(f, "%s%u", j ? ", " : "", args.jitters[j]);
            std::fprintf(f, "], \"parity_views\": [");
            for (std::size_t p = 0; p < parityCount; ++p) std::fprintf(f, "%s%zu", p ? ", " : "", parityIds[p]);
            std::fprintf(f, "]}\n");
            if (std::fclose(f) != 0) return 2;
        }
        std::size_t rejectedCount = 0;
        for (const char r : rejected) rejectedCount += r ? 1u : 0u;
        std::printf("x74_avgcost: %zu views x %zu cells x %zu jitters, %zu rejected cells -> %s_*\n", views, cells, nJit,
                    rejectedCount, args.outPrefix.c_str());
        return 0;
    } catch (const std::exception& e) {
        std::fprintf(stderr, "[x74_avgcost] %s\n", e.what());
        return 2;
    }
}
