// nosp_datagen — headless ground-truth dataset generator CLI.
// plan_batch_data_collector.md §3. Own main(): excluded from nosp_app via
// the CMake `.*DatagenMain\.cpp$` glob filter.
//
//   nosp_datagen --out PATH [--views N] [--threads N] [--rays M] [--steps K]
//                [--radius R] [--seed S] [--checkpoint K] [--resume]
//   nosp_datagen --check-mesh
//                headless mesh-report mode: loads the canonical Stanford Bunny
//                and prints its triangle count and bounds, then exits. Creates
//                no window and collects no dataset (mesh-asset-pipeline).
//
// Exit codes: 0 = success, 2 = collection/validation failure, 3 = usage error.

#include "nosp/spatial/BatchDataCollector.hpp"
#include "nosp/render/MeshAsset.hpp"

#include <cerrno>
#include <cmath>
#include <cstdio>
#include <cstdlib>
#include <cstring>
#include <exception>
#include <string>

namespace {

void PrintUsage() {
    std::fprintf(stderr,
                 "usage: nosp_datagen --out PATH [--views N] [--threads N] [--rays M]\n"
                 "                    [--steps K] [--radius R] [--seed S]\n"
                 "                    [--checkpoint K] [--resume]\n"
                 "\n"
                 "  --out PATH       output .nospds file (required)\n"
                 "  --views N        orbit pose count (default 64)\n"
                 "  --threads N      worker threads, 0 = hardware (default 0)\n"
                 "  --rays M         M x M ray grid per view, clamped [16,128] (default 64)\n"
                 "  --steps K        candidate offset steps; schema v2 requires 50 (default 50)\n"
                 "  --radius R       orbit radius, 0 = auto-fit (default 0)\n"
                 "  --seed S         scene/orbit determinism seed (default 1337)\n"
                 "  --checkpoint K   records per checkpoint flush (default 16)\n"
                 "  --check-mesh     load the canonical Stanford Bunny, print its vertex and\n"
                 "                   triangle counts and its bounds, then exit 0. Creates no\n"
                 "                   window and collects no dataset; ignores --out.\n"
                 "  --resume         continue from an existing checkpoint\n");
}

[[nodiscard]] bool ParseU32(const char* text, std::uint32_t& out) {
    if (text == nullptr || *text == '\0') return false;
    // strtoul wraps "-1" to 0xFFFFFFFF WITHOUT setting ERANGE, and on
    // Windows (32-bit unsigned long) the range check below can never fire —
    // so reject sign-prefixed input outright: a negative value must be a
    // usage error, not a 4-billion-view config.
    if (*text == '-') return false;
    errno = 0;
    char* end = nullptr;
    const unsigned long v = std::strtoul(text, &end, 10);
    if (end == text || *end != '\0') return false;
    if (errno == ERANGE || v > 0xFFFFFFFFul) return false;
    out = static_cast<std::uint32_t>(v);
    return true;
}

[[nodiscard]] bool ParseU64(const char* text, std::uint64_t& out) {
    if (text == nullptr || *text == '\0') return false;
    if (*text == '-') return false; // same wrap hazard as ParseU32
    errno = 0;
    char* end = nullptr;
    const unsigned long long v = std::strtoull(text, &end, 10);
    if (end == text || *end != '\0') return false;
    if (errno == ERANGE) return false;
    out = static_cast<std::uint64_t>(v);
    return true;
}

[[nodiscard]] bool ParseFloat(const char* text, float& out) {
    if (text == nullptr || *text == '\0') return false;
    char* end = nullptr;
    const float v = std::strtof(text, &end);
    if (end == text || *end != '\0') return false;
    out = v;
    return true;
}

} // namespace

int main(int argc, char** argv) {
    nosp::spatial::DatasetGenConfig cfg;
    bool outGiven = false;
    bool checkMeshOnly = false;

    for (int i = 1; i < argc; ++i) {
        const std::string arg = argv[i];
        auto needValue = [&](const char* flag) -> const char* {
            if (i + 1 >= argc) {
                std::fprintf(stderr, "[datagen] missing value for %s\n", flag);
                return nullptr;
            }
            return argv[++i];
        };

        if (arg == "--out") {
            const char* v = needValue("--out");
            if (!v) return 3;
            cfg.outputPath = v;
            outGiven = true;
        } else if (arg == "--views") {
            const char* v = needValue("--views");
            if (!v) return 3;
            if (!ParseU32(v, cfg.viewCount)) {
                std::fprintf(stderr, "[datagen] invalid --views value: %s\n", v);
                return 3;
            }
        } else if (arg == "--threads") {
            const char* v = needValue("--threads");
            if (!v) return 3;
            if (!ParseU32(v, cfg.threadCount)) {
                std::fprintf(stderr, "[datagen] invalid --threads value: %s\n", v);
                return 3;
            }
        } else if (arg == "--rays") {
            const char* v = needValue("--rays");
            if (!v) return 3;
            if (!ParseU32(v, cfg.rayGrid)) {
                std::fprintf(stderr, "[datagen] invalid --rays value: %s\n", v);
                return 3;
            }
        } else if (arg == "--steps") {
            const char* v = needValue("--steps");
            if (!v) return 3;
            if (!ParseU32(v, cfg.gridSteps)) {
                std::fprintf(stderr, "[datagen] invalid --steps value: %s\n", v);
                return 3;
            }
        } else if (arg == "--radius") {
            const char* v = needValue("--radius");
            if (!v) return 3;
            if (!ParseFloat(v, cfg.orbitRadius)) {
                std::fprintf(stderr, "[datagen] invalid --radius value: %s\n", v);
                return 3;
            }
        } else if (arg == "--seed") {
            const char* v = needValue("--seed");
            if (!v) return 3;
            if (!ParseU64(v, cfg.seed)) {
                std::fprintf(stderr, "[datagen] invalid --seed value: %s\n", v);
                return 3;
            }
        } else if (arg == "--checkpoint") {
            const char* v = needValue("--checkpoint");
            if (!v) return 3;
            if (!ParseU32(v, cfg.checkpointEvery)) {
                std::fprintf(stderr, "[datagen] invalid --checkpoint value: %s\n", v);
                return 3;
            }
        } else if (arg == "--check-mesh") {
            checkMeshOnly = true;
        } else if (arg == "--resume") {
            cfg.resume = true;
        } else if (arg == "--help" || arg == "-h") {
            PrintUsage();
            return 0;
        } else {
            std::fprintf(stderr, "[datagen] unknown flag: %s\n", arg.c_str());
            PrintUsage();
            return 3;
        }
    }

    // mesh-asset-pipeline Done-when: "nosp_datagen loads the bunny and reports
    // the triangle count and bounds with no window created." This exits BEFORE
    // the --out requirement, before any OrbitRig or collection work, and before
    // any window could be created, so the claim is checkable by running it.
    if (checkMeshOnly) {
        const std::string resolved = nosp::render::ResolveBunnyAssetPath();
        if (resolved.empty()) {
            std::fprintf(stderr,
                         "[datagen] mesh asset not found: %s\n"
                         "          run scripts/setup_dependencies.ps1 to fetch it\n",
                         nosp::render::kBunnyAssetRelativePath);
            return 2;
        }
        const nosp::render::MeshLoadResult mesh = nosp::render::LoadObjMesh(resolved);
        if (!mesh.ok) {
            std::fprintf(stderr, "[datagen] could not read mesh: %s\n", resolved.c_str());
            return 2;
        }
        if (mesh.mesh.Empty()) {
            std::fprintf(stderr, "[datagen] mesh has no triangles: %s\n", resolved.c_str());
            return 2;
        }

        const BoundingBox& b = mesh.mesh.bounds;
        const Vector3 c = mesh.mesh.Center();
        std::printf("mesh          %s\n", mesh.path.c_str());
        std::printf("vertices      %zu\n", mesh.mesh.VertexCount());
        std::printf("triangles     %zu\n", mesh.mesh.TriangleCount());
        std::printf("rejectedFaces %zu\n", mesh.mesh.stats.rejectedFaces);
        std::printf("aabb min      (%.6f, %.6f, %.6f)\n", double(b.min.x), double(b.min.y), double(b.min.z));
        std::printf("aabb max      (%.6f, %.6f, %.6f)\n", double(b.max.x), double(b.max.y), double(b.max.z));
        std::printf("aabb center   (%.6f, %.6f, %.6f)\n", double(c.x), double(c.y), double(c.z));
        std::printf("radius        %.6f\n", double(mesh.mesh.BoundingRadius()));
        std::printf("window        none (headless)\n");
        return 0;
    }

    // Plan §3 synopsis: --out is the only mandatory flag.
    if (!outGiven) {
        std::fprintf(stderr, "[datagen] missing required --out PATH\n");
        PrintUsage();
        return 3;
    }
    // OrbitRig would silently auto-fit a negative radius; reject it here so
    // an impossible config is a usage error, never a silent coercion.
    if (!std::isfinite(cfg.orbitRadius) || cfg.orbitRadius < 0.0f) {
        std::fprintf(stderr, "[datagen] invalid --radius value: %g (must be >= 0)\n",
                     double(cfg.orbitRadius));
        return 3;
    }

    try {
        // ~600-triangle two-cluster scene per the datagen brief (the header
        // default of 64 is for quick library callers).
        const auto scene =
            nosp::spatial::BatchDataCollector::GenerateSyntheticScene(cfg.seed, 600);
        const nosp::spatial::CollectStats stats =
            nosp::spatial::BatchDataCollector::Collect(cfg, scene, nullptr);

        if (!stats.ok) {
            std::fprintf(stderr, "[datagen] FAILED: %s\n", stats.errorMessage.c_str());
            return 2;
        }

        std::fprintf(stderr,
                     "[datagen] ok: file=%s views=%u skipped=%u records=%llu "
                     "crc32=0x%08X elapsed=%.1f ms\n",
                     cfg.outputPath.string().c_str(), stats.viewsCompleted,
                     stats.viewsSkipped,
                     static_cast<unsigned long long>(stats.recordsWritten),
                     stats.crc32, stats.elapsedMs);
        return 0;
    } catch (const std::exception& e) {
        std::fprintf(stderr, "[datagen] EXCEPTION: %s\n", e.what());
        return 2;
    }
}
