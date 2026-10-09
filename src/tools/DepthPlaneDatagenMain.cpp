// nosp_depthplane_datagen - Model 3 depth-plane dataset generator
// (backlog `depth-and-plane-predictor`, idea 08, plan Stage 2 Item 2).
//
// Contract: .ignore/implementation/depthplane_frozen_contract.md section 5.1.
//
// Produces a `.nospdp` v1 file: one record per camera viewpoint carrying the
// measured C(D) for every depth budget D in {0..3} plus the greedy view-optimal
// plane at every internal node of the depth-3 tree.
//
//   --out <path.nospdp>            required
//   [--views N]                    default 48
//   [--rays R]                     default 64
//   [--seed S]                     default 1337
//   [--radius-scales a,b,c]        default "0.4,0.6,1,2,4,8"
//   [--max-budget D]               default 3, clamped [0, 3]
//   [--threads T]                  default 0 = hardware_concurrency
//   [--mesh <path>]                default the canonical Stanford Bunny
//
// Exit 0 ok, 1 error, 2 environment (mesh missing/unloadable).
//
// Determinism: workers compute labels for claimed views concurrently, but the
// writer emits strictly in VIEW ORDER, so the output file is byte-identical
// regardless of thread count -- the same contract BatchDataCollector holds.

#include "nosp/Core.hpp"
#include "nosp/camera/OrbitRig.hpp"
#include "nosp/render/MeshAsset.hpp"
#include "nosp/spatial/DepthPlaneDatasetFile.hpp"
#include "nosp/spatial/DepthPlaneLabeler.hpp"
#include "nosp/spatial/DatasetProvenance.hpp"
#include "nosp/spatial/HierarchicalLabeler.hpp"

#include <algorithm>
#include <atomic>
#include <cmath>
#include <cstdio>
#include <cstdlib>
#include <cstring>
#include <exception>
#include <filesystem>
#include <fstream>
#include <mutex>
#include <string>
#include <thread>
#include <vector>

namespace {

constexpr int kExitOk = 0;
constexpr int kExitError = 1;
constexpr int kExitEnv = 2;
constexpr int kExitUsage = 3;

void PrintUsage() {
    std::printf(
        "nosp_depthplane_datagen - Model 3 depth-plane dataset ('.nospdp' v1)\n\n"
        "usage: nosp_depthplane_datagen --out <path.nospdp> [options]\n\n"
        "  --out PATH             output .nospdp path (required)\n"
        "  --views N              orbit directions per shell (default 48)\n"
        "  --rays R               R x R ray grid per view (default 64)\n"
        "  --seed S               orbit/scene determinism seed (default 1337)\n"
        "  --radius-scales LIST   comma-separated distance shells in units of the\n"
        "                         auto-fit radius (default 0.4,0.6,1,2,4,8)\n"
        "  --max-budget D         deepest budget to label, clamped [0,3] (default 3)\n"
        "  --threads T            0 = hardware_concurrency (default 0)\n"
        "  --mesh PATH            mesh to score (default the canonical Stanford Bunny)\n"
        "  --help                 this text\n\n"
        "Writes PATH and PATH.provenance.json ('complete': true last).\n"
        "Exit codes: 0 ok, 1 error, 2 environment, 3 usage.\n");
}

[[nodiscard]] bool ParseU32(const char* s, std::uint32_t& out) {
    char* end = nullptr;
    const unsigned long v = std::strtoul(s, &end, 10);
    if (end == s || *end != '\0') return false;
    out = static_cast<std::uint32_t>(v);
    return true;
}

[[nodiscard]] bool ParseU64(const char* s, std::uint64_t& out) {
    char* end = nullptr;
    const unsigned long long v = std::strtoull(s, &end, 10);
    if (end == s || *end != '\0') return false;
    out = static_cast<std::uint64_t>(v);
    return true;
}

[[nodiscard]] bool ParseFloatList(const char* s, std::vector<float>& out) {
    out.clear();
    const std::string text(s);
    std::size_t start = 0;
    while (start <= text.size()) {
        const std::size_t comma = text.find(',', start);
        const std::string token =
            text.substr(start, comma == std::string::npos ? std::string::npos : comma - start);
        if (!token.empty()) {
            char* end = nullptr;
            const float v = std::strtof(token.c_str(), &end);
            if (end == token.c_str() || *end != '\0' || !std::isfinite(v) || v <= 0.0f) return false;
            out.push_back(v);
        }
        if (comma == std::string::npos) break;
        start = comma + 1;
    }
    return !out.empty();
}

/// Byte-for-byte mirror of BatchDataCollector.cpp's MakePoseRecord (the same
/// mirror CollectionLoopModel.cpp keeps, and for the same reason: the collector's
/// copy is internal to its anonymous namespace). dir = normalize(target -
/// position), yaw = atan2(dir.z, dir.x), pitch = asin(dir.y),
/// q = Ry(yaw) * Rx(pitch), canonicalized to qw >= 0. Pure double math, so the
/// records this tool writes are bit-identical to the flat collector's for the
/// same camera.
[[nodiscard]] nosp::CameraPoseRecord MakePoseRecord(const Camera3D& cam, std::uint32_t id) {
    nosp::CameraPoseRecord rec{};
    rec.posX = cam.position.x;
    rec.posY = cam.position.y;
    rec.posZ = cam.position.z;
    rec.fov = cam.fovy;
    rec.viewpointId = id;

    const double dx = double(cam.target.x) - double(cam.position.x);
    const double dy = double(cam.target.y) - double(cam.position.y);
    const double dz = double(cam.target.z) - double(cam.position.z);
    const double len = std::sqrt(dx * dx + dy * dy + dz * dz);
    double ux = 0.0, uy = 0.0, uz = -1.0;
    if (len > 1e-12) {
        ux = dx / len;
        uy = dy / len;
        uz = dz / len;
    }

    const double yaw = std::atan2(uz, ux);
    const double sy = std::max(-1.0, std::min(1.0, uy));
    const double pitch = std::asin(sy);

    const double cy = std::cos(yaw * 0.5);
    const double wy = std::sin(yaw * 0.5);
    const double cp = std::cos(pitch * 0.5);
    const double sp = std::sin(pitch * 0.5);

    double w = cy * cp;
    double x = cy * sp;
    double y = wy * cp;
    double z = -wy * sp;
    if (w < 0.0) {
        w = -w; x = -x; y = -y; z = -z;
    }

    rec.rotW = float(w);
    rec.rotX = float(x);
    rec.rotY = float(y);
    rec.rotZ = float(z);
    return rec;
}

/// SHA-256 of a file as lowercase hex, or "" when it cannot be read.
[[nodiscard]] std::string HashFile(const std::filesystem::path& p) {
    std::string sha;
    if (!nosp::spatial::ComputeFileSha256Hex(p, sha, nullptr)) return std::string{};
    return sha;
}

} // namespace

int main(int argc, char** argv) {
    std::filesystem::path outPath;
    std::uint32_t views = 48;
    std::uint32_t rays = 64;
    std::uint64_t seed = 1337;
    std::uint32_t maxBudget = 3;
    std::uint32_t threads = 0;
    std::string meshArg;
    std::vector<float> radiusScales{ 0.4f, 0.6f, 1.0f, 2.0f, 4.0f, 8.0f };

    for (int i = 1; i < argc; ++i) {
        const std::string arg = argv[i];
        auto needValue = [&](const char* flag) -> const char* {
            if (i + 1 >= argc) {
                std::fprintf(stderr, "[depthplane-datagen] missing value for %s\n", flag);
                return nullptr;
            }
            return argv[++i];
        };

        if (arg == "--out") {
            const char* v = needValue("--out");
            if (!v) return kExitUsage;
            outPath = v;
        } else if (arg == "--views") {
            const char* v = needValue("--views");
            if (!v || !ParseU32(v, views) || views == 0u) {
                std::fprintf(stderr, "[depthplane-datagen] invalid --views\n");
                return kExitUsage;
            }
        } else if (arg == "--rays") {
            const char* v = needValue("--rays");
            if (!v || !ParseU32(v, rays) || rays == 0u) {
                std::fprintf(stderr, "[depthplane-datagen] invalid --rays\n");
                return kExitUsage;
            }
        } else if (arg == "--seed") {
            const char* v = needValue("--seed");
            if (!v || !ParseU64(v, seed)) {
                std::fprintf(stderr, "[depthplane-datagen] invalid --seed\n");
                return kExitUsage;
            }
        } else if (arg == "--max-budget") {
            const char* v = needValue("--max-budget");
            if (!v || !ParseU32(v, maxBudget)) {
                std::fprintf(stderr, "[depthplane-datagen] invalid --max-budget\n");
                return kExitUsage;
            }
        } else if (arg == "--threads") {
            const char* v = needValue("--threads");
            if (!v || !ParseU32(v, threads)) {
                std::fprintf(stderr, "[depthplane-datagen] invalid --threads\n");
                return kExitUsage;
            }
        } else if (arg == "--radius-scales") {
            const char* v = needValue("--radius-scales");
            if (!v || !ParseFloatList(v, radiusScales)) {
                std::fprintf(stderr, "[depthplane-datagen] invalid --radius-scales\n");
                return kExitUsage;
            }
        } else if (arg == "--mesh") {
            const char* v = needValue("--mesh");
            if (!v) return kExitUsage;
            meshArg = v;
        } else if (arg == "--help" || arg == "-h") {
            PrintUsage();
            return kExitOk;
        } else {
            std::fprintf(stderr, "[depthplane-datagen] unknown argument: %s\n", arg.c_str());
            PrintUsage();
            return kExitUsage;
        }
    }

    if (outPath.empty()) {
        std::fprintf(stderr, "[depthplane-datagen] --out is required\n");
        PrintUsage();
        return kExitUsage;
    }
    maxBudget = std::min<std::uint32_t>(maxBudget, nosp::spatial::kHierMaxDepth);

    // --- Scene -------------------------------------------------------------
    // Loaded through the shared asset pipeline and NOT normalized, exactly as
    // nosp_datagen does: the orbit radius is auto-fit from these bounds, so
    // rescaling here would move every pose relative to the flat pipeline's for
    // the same shell list and make the two datasets non-comparable.
    std::string meshPath;
    if (meshArg.empty()) {
        meshPath = nosp::render::ResolveBunnyAssetPath();
        if (meshPath.empty()) {
            std::fprintf(stderr,
                         "[depthplane-datagen] environment: the canonical Stanford Bunny is "
                         "unavailable (%s); run scripts/setup_dependencies.ps1\n",
                         nosp::render::kBunnyAssetRelativePath);
            return kExitEnv;
        }
    } else {
        meshPath = meshArg;
    }

    const nosp::render::MeshLoadResult loaded = nosp::render::LoadObjMesh(meshPath);
    if (!loaded.ok) {
        std::fprintf(stderr, "[depthplane-datagen] environment: cannot read mesh '%s'\n",
                     meshPath.c_str());
        return kExitEnv;
    }
    if (loaded.mesh.Empty()) {
        std::fprintf(stderr, "[depthplane-datagen] mesh has no triangles: %s\n", meshPath.c_str());
        return kExitEnv;
    }

    const std::vector<nosp::spatial::Triangle>& scene = loaded.mesh.triangles;
    const BoundingBox sceneBounds = loaded.mesh.bounds;

    // --- Poses -------------------------------------------------------------
    nosp::camera::OrbitParams orbit{};
    orbit.count = static_cast<int>(views);
    orbit.radiusMode = nosp::camera::RadiusMode::Shells;
    orbit.radiusScales = radiusScales;
    orbit.relaxSeed = seed;

    const std::vector<nosp::camera::OrbitPose> poses =
        nosp::camera::OrbitRig::Generate(sceneBounds, orbit);
    if (poses.empty()) {
        std::fprintf(stderr, "[depthplane-datagen] orbit generation produced no poses\n");
        return kExitError;
    }

    nosp::spatial::DepthPlaneConfig cfg{};
    cfg.maxBudget = maxBudget;
    cfg.evaluator.rayGridResolution = rays;
    cfg.evaluator.stepCount = 50u; // schema-pinned: 153 axis candidates

    const std::uint32_t total = static_cast<std::uint32_t>(poses.size());

    // --- Parallel labelling, ordered emission ------------------------------
    std::vector<nosp::spatial::DepthPlaneExportView> computed(total);
    std::atomic<std::uint32_t> next{ 0 };
    std::atomic<std::uint32_t> failed{ 0 };

    unsigned hw = threads;
    if (hw == 0u) {
        hw = std::max(1u, std::thread::hardware_concurrency());
    }
    const std::uint32_t workerCount = std::min<std::uint32_t>(hw, std::max(1u, total));

    const auto wallStart = std::chrono::steady_clock::now();
    {
        std::vector<std::thread> pool;
        pool.reserve(workerCount);
        for (std::uint32_t w = 0; w < workerCount; ++w) {
            pool.emplace_back([&]() {
                // Each worker owns its labeler state; nothing is shared but the
                // atomic claim and the pre-sized output slot it alone writes.
                for (;;) {
                    const std::uint32_t idx = next.fetch_add(1, std::memory_order_relaxed);
                    if (idx >= total) break;
                    try {
                        const nosp::camera::OrbitPose& pose = poses[idx];
                        nosp::spatial::DepthPlaneExportView& slot = computed[idx];
                        slot.pose = MakePoseRecord(pose.camera, idx);
                        slot.label = nosp::spatial::DepthPlaneLabeler::LabelViewpoint(
                            scene, pose.camera, cfg);
                        slot.label.pose = slot.pose;
                        if (!slot.label.valid) failed.fetch_add(1, std::memory_order_relaxed);
                    } catch (const std::exception& e) {
                        std::fprintf(stderr, "[depthplane-datagen] view %u threw: %s\n", idx,
                                     e.what());
                        failed.fetch_add(1, std::memory_order_relaxed);
                    }
                }
            });
        }
        for (std::thread& t : pool) t.join();
    }
    const double elapsedSec =
        std::chrono::duration<double>(std::chrono::steady_clock::now() - wallStart).count();

    // --- Write -------------------------------------------------------------
    std::error_code ec;
    std::filesystem::create_directories(outPath.parent_path(), ec);

    std::string writeError;
    if (!nosp::spatial::DepthPlaneDatasetFile::Write(outPath, computed, cfg.build.traversalCost,
                                                     cfg.build.intersectionCost, &writeError)) {
        std::fprintf(stderr, "[depthplane-datagen] dataset write refused: %s\n",
                     writeError.c_str());
        return kExitError;
    }

    // --- Provenance sidecar ('complete': true LAST) ------------------------
    const std::string datasetSha = HashFile(outPath);
    const std::string meshSha = HashFile(meshPath);

    std::string lambdaJson = "[";
    for (std::uint32_t i = 0; i < nosp::spatial::kDepthPlaneLambdaCount; ++i) {
        if (i) lambdaJson += ",";
        lambdaJson += std::to_string(cfg.lambdas[i]);
    }
    lambdaJson += "]";
    std::string scalesJson = "[";
    for (std::size_t i = 0; i < radiusScales.size(); ++i) {
        if (i) scalesJson += ",";
        scalesJson += std::to_string(radiusScales[i]);
    }
    scalesJson += "]";

    const std::filesystem::path provPath = std::filesystem::path(outPath.string() + ".provenance.json");
    {
        std::ofstream prov(provPath, std::ios::trunc);
        if (!prov.is_open()) {
            std::fprintf(stderr, "[depthplane-datagen] cannot write provenance '%s'\n",
                         provPath.string().c_str());
            return kExitError;
        }
        prov << "{\n"
             << "  \"tool\": \"nosp_depthplane_datagen\",\n"
             << "  \"schema\": \"nospdp\",\n"
             << "  \"schemaVersion\": " << nosp::spatial::kDepthPlaneSchemaVersion << ",\n"
             << "  \"budgetMode\": \"symmetric\",\n"
             << "  \"maxBudget\": " << maxBudget << ",\n"
             << "  \"views\": " << total << ",\n"
             << "  \"rays\": " << rays << ",\n"
             << "  \"seed\": " << seed << ",\n"
             << "  \"threads\": " << workerCount << ",\n"
             << "  \"radiusScales\": " << scalesJson << ",\n"
             << "  \"lambdaGrid\": " << lambdaJson << ",\n"
             << "  \"candidateCount\": " << nosp::spatial::kCandidateCount << ",\n"
             << "  \"ct\": " << cfg.build.traversalCost << ",\n"
             << "  \"ci\": " << cfg.build.intersectionCost << ",\n"
             << "  \"meshPath\": \"" << meshPath << "\",\n"
             << "  \"meshSha256\": \"" << meshSha << "\",\n"
             << "  \"datasetSha256\": \"" << datasetSha << "\",\n"
             << "  \"elapsedSeconds\": " << elapsedSec << ",\n"
             << "  \"complete\": true\n"
             << "}\n";
    }

    std::printf("nosp_depthplane_datagen\n"
                "  out           %s\n"
                "  views         %u (invalid %u)\n"
                "  rays          %ux%u\n"
                "  budgets       D in {0..%u}\n"
                "  shells        %zu\n"
                "  threads       %u\n"
                "  elapsed       %.1f s\n"
                "  dataset sha   %s\n",
                outPath.string().c_str(), total, failed.load(), rays, rays, maxBudget,
                radiusScales.size(), workerCount, elapsedSec, datasetSha.c_str());
    return kExitOk;
}
