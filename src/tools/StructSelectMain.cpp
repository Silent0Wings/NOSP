// nosp_structsel — per-view structure selection (plan_per_view_structure_selection.md,
// playground/14_per_view_structure_selection).
//
//   nosp_structsel --poses CSV --out DIR [--mesh OBJ] [--rays M] [--threads N]
//                  [--bucket N] [--depth N] [--bins N] [--ct X] [--ci X]
//                  [--no-nosp-oracle] [--max-views N]
//
// For every pose of CSV (written by `nosp_datagen --dump-poses`, the ONE pose
// generator), the same M x M ray grid is traced through every entrant by the one
// counted kernel (trees) or the counted DDA (uniform grid), and the cheapest
// entrant by `Ct*nodeTests + Ci*triTests` is recorded with its margin and ties.
// The NOSP-oracle entrant is that view's best AXIS-family root plane (searched by
// the existing labeler with the SAME BuildConfig as the FlatBvhSah entrant),
// forced at the root with SAH below.
//
// Six extra uniform-grid variants are traced per view (backend cell size x
// {0.5, 0.75, 1, 1.5, 2} and the cube-root rule). They are diagnostics, never
// entrants: the report picks the best sweep point by MEAN cost over all views.
//
// Output: DIR/structures.nospstruct (StructureDatasetSchema.hpp) and
// DIR/entrants.csv. Views are written in pose order whatever the thread count,
// so the sidecar is byte-identical for 1 and N threads.
//
// Exit codes: 0 ok, 1 usage, 2 input/output failure.

#include "nosp/camera/OrbitRig.hpp"
#include "nosp/camera/ViewpointMetricProfiler.hpp"
#include "nosp/render/MeshAsset.hpp"
#include "nosp/spatial/DatasetProvenance.hpp"
#include "nosp/spatial/GridDdaTraversal.hpp"
#include "nosp/spatial/OptimalSliceEvaluator.hpp"
#include "nosp/spatial/PartitionConfigSchema.hpp"
#include "nosp/spatial/StructureDatasetSchema.hpp"
#include "nosp/spatial/StructureSelector.hpp"
#include "nosp/spatial/VendoredExporters.hpp"

#include <algorithm>
#include <array>
#include <atomic>
#include <limits>
#include <cstdint>
#include <cstdio>
#include <cstdlib>
#include <exception>
#include <filesystem>
#include <fstream>
#include <mutex>
#include <span>
#include <string>
#include <thread>
#include <vector>

namespace fs = std::filesystem;
using namespace nosp::spatial;

namespace {

struct Args {
    std::string posesPath;
    std::string outDir;
    std::string meshPath;
    std::uint32_t rays = 64;
    std::uint32_t threads = 1;
    std::size_t bucket = 8;
    std::size_t depth = 12;
    std::size_t bins = 16;
    float ct = 1.0f;
    float ci = 1.2f;
    bool nospOracle = true;
    std::uint32_t maxViews = 0; ///< 0 = every pose in the CSV
};

void Usage() {
    std::fprintf(stderr,
                 "usage: nosp_structsel --poses CSV --out DIR [--mesh OBJ] [--rays M] [--threads N]\n"
                 "                      [--bucket N] [--depth N] [--bins N] [--ct X] [--ci X]\n"
                 "                      [--no-nosp-oracle] [--max-views N]\n"
                 "  --poses CSV   pose list from `nosp_datagen --dump-poses` (required)\n"
                 "  --out DIR     output directory (required)\n"
                 "  --mesh OBJ    mesh (default: the canonical bunny, SHA-256 verified)\n"
                 "  --rays M      M x M rays per view, clamped [16,128] (default 64)\n"
                 "  --threads N   worker threads (default 1; output is thread-invariant)\n"
                 "  --bucket/--depth/--bins  shared PartitionConfig (default 8/12/16)\n"
                 "  --ct/--ci     composite weights (default 1.0/1.2)\n");
}

bool ParseU32(const char* s, std::uint32_t& out) {
    if (s == nullptr || *s == '-' || *s == '+') return false; // strtoull would wrap "-1"
    char* end = nullptr;
    const unsigned long long v = std::strtoull(s, &end, 10);
    if (end == s || *end != '\0' || v > std::numeric_limits<std::uint32_t>::max()) return false;
    out = static_cast<std::uint32_t>(v);
    return true;
}

bool ParseF(const char* s, float& out) {
    char* end = nullptr;
    const float v = std::strtof(s, &end);
    if (end == s || *end != '\0' || !(v > 0.0f)) return false;
    out = v;
    return true;
}

bool ParseArgs(int argc, char** argv, Args& a) {
    for (int i = 1; i < argc; ++i) {
        const std::string arg = argv[i];
        auto next = [&](const char* name) -> const char* {
            if (i + 1 >= argc) {
                std::fprintf(stderr, "[structsel] %s needs a value\n", name);
                return nullptr;
            }
            return argv[++i];
        };
        std::uint32_t u = 0;
        if (arg == "--no-nosp-oracle") { a.nospOracle = false; continue; }
        if (arg == "--help" || arg == "-h") return false;
        const bool known = arg == "--poses" || arg == "--out" || arg == "--mesh" || arg == "--rays" ||
                           arg == "--threads" || arg == "--bucket" || arg == "--depth" || arg == "--bins" ||
                           arg == "--ct" || arg == "--ci" || arg == "--max-views";
        if (!known) {
            std::fprintf(stderr, "[structsel] unknown argument: %s\n", arg.c_str());
            return false;
        }
        const char* v = next(arg.c_str());
        if (v == nullptr) return false;
        if (arg == "--poses") a.posesPath = v;
        else if (arg == "--out") a.outDir = v;
        else if (arg == "--mesh") a.meshPath = v;
        else if (arg == "--ct") { if (!ParseF(v, a.ct)) return false; }
        else if (arg == "--ci") { if (!ParseF(v, a.ci)) return false; }
        else {
            if (!ParseU32(v, u)) return false;
            // Same bounds as ViewpointMetricProfiler::GenerateRayGrid, so the sidecar
            // header's raysPerView is the count actually traced.
            if (arg == "--rays") a.rays = std::clamp<std::uint32_t>(u, 16, 128);
            else if (arg == "--threads") { if (u == 0) return false; a.threads = u; }
            else if (arg == "--bucket") { if (u == 0) return false; a.bucket = u; }
            else if (arg == "--depth") { if (u == 0) return false; a.depth = u; }
            else if (arg == "--bins") { if (u < 2) return false; a.bins = u; }
            else a.maxViews = u; // --max-views
        }
    }
    return !a.posesPath.empty() && !a.outDir.empty();
}

/// Trace every ray of one view through \p grid; fills \p cost as an Ok row.
void TraceGrid(const CountedGrid& grid, std::span<const Triangle> tris, std::span<const Ray> rays,
               GridScratch& scratch, double ct, double ci, EntrantCost& cost) {
    if (!scratch.IsReservedFor(grid)) scratch.Reserve(grid);
    TraversalStats stats{};
    for (const Ray& ray : rays) (void)TraverseCountedGrid<true>(grid, tris, ray, scratch, &stats);
    cost.nodeTests = stats.boxTests;
    cost.triTests = stats.triTests;
    cost.composite = CompositeTraversalCost(stats.boxTests, stats.triTests, ct, ci);
    cost.status = ExportStatus::Ok;
}

std::string EntrantConfig(std::uint16_t id, const Args& a, float gridCell) {
    char buf[256];
    std::snprintf(buf, sizeof(buf), "bucket=%zu depth=%zu bins=%zu ct=%g ci=%g", a.bucket, a.depth, a.bins,
                  static_cast<double>(a.ct), static_cast<double>(a.ci));
    std::string s = buf;
    switch (static_cast<EntrantId>(id)) {
        case EntrantId::UniformGrid:
            std::snprintf(buf, sizeof(buf),
                          " cell=%.9g (backend cell-size formula; multi-cell ray-tracing grid + counted DDA,"
                          " not the sparse-hash centre layout)",
                          static_cast<double>(gridCell));
            s += buf;
            break;
        case EntrantId::BvhIndex:
            s += " (madmann91: leaf clamped 1..15; common counted kernel, not native traversal)";
            break;
        case EntrantId::RTree:
            s += " (indexicon R-tree: compile-time fanout, PartitionConfig ignored;"
                 " common counted kernel, not native traversal)";
            break;
        case EntrantId::TinyBvh:
            s += " (tinybvh: compile-time BVHBINS=8, own leaf policy, PartitionConfig ignored;"
                 " common counted kernel, not native traversal)";
            break;
        case EntrantId::NospOracle: s += " (per-view best axis-family root, FlatBvhSah config below)"; break;
        default: break;
    }
    return s;
}

} // namespace

int main(int argc, char** argv) {
    Args args;
    if (!ParseArgs(argc, argv, args)) {
        Usage();
        return 1;
    }

    // --- mesh: the canonical bunny is SHA-256 verified, like nosp_datagen ---
    std::string meshPath = args.meshPath;
    if (meshPath.empty()) {
        meshPath = nosp::render::ResolveBunnyAssetPath();
        if (meshPath.empty()) {
            std::fprintf(stderr, "[structsel] canonical mesh not found: %s\n", nosp::render::kBunnyAssetRelativePath);
            return 2;
        }
        std::string sha;
        std::string shaErr;
        if (!ComputeFileSha256Hex(meshPath, sha, &shaErr) || sha != nosp::render::kBunnyAssetSha256) {
            std::fprintf(stderr, "[structsel] refusing an unverified canonical bunny at %s\n", meshPath.c_str());
            return 2;
        }
    }
    const nosp::render::MeshLoadResult mesh = nosp::render::LoadObjMesh(meshPath);
    if (!mesh.ok || mesh.mesh.Empty()) {
        std::fprintf(stderr, "[structsel] mesh has no usable triangles: %s\n", meshPath.c_str());
        return 2;
    }
    const std::span<const Triangle> tris{ mesh.mesh.triangles };

    std::vector<nosp::camera::OrbitPose> poses;
    std::string poseErr;
    if (!ReadPosesCsv(args.posesPath, poses, poseErr) || poses.empty()) {
        std::fprintf(stderr, "[structsel] cannot read poses %s: %s\n", args.posesPath.c_str(), poseErr.c_str());
        return 2;
    }
    if (args.maxViews > 0 && poses.size() > args.maxViews) poses.resize(args.maxViews);

    // --- view-independent entrants, built once ---
    PartitionConfig cfg{};
    cfg.bucketSize = args.bucket;
    cfg.maxDepth = args.depth;
    cfg.binCount = args.bins;
    cfg.traversalCost = args.ct;
    cfg.intersectionCost = args.ci;

    StructureSelectorOptions options{};
    options.entrantBuilder = &BuildCountedEntrantWithVendored;
    options.includeUniformGrid = true;

    StructureSelector selector;
    selector.BuildViewIndependent(tris, cfg, options);

    std::vector<BoundingBox> objectBoxes;
    ComputeTriangleBounds(tris, objectBoxes);
    const float backendCell = DefaultGridCellSize(objectBoxes);

    // Grid variants: backend cell x {0.5, 0.75, 1, 1.5, 2}, then the cube-root rule.
    std::array<float, kGridVariantCount> variantCells = {
        0.5f * backendCell, 0.75f * backendCell, backendCell, 1.5f * backendCell, 2.0f * backendCell,
        CbrtGridCellSize(objectBoxes)
    };
    std::array<CountedGrid, kGridVariantCount> variantGrids{};
    std::array<bool, kGridVariantCount> variantOk{};
    for (std::size_t g = 0; g < kGridVariantCount; ++g) {
        variantOk[g] = BuildCountedGrid(objectBoxes, variantCells[g], variantGrids[g]).ok();
        if (variantOk[g]) variantCells[g] = variantGrids[g].cell.x; // the edge actually used
    }

    const BoundingBox bounds = OptimalSliceEvaluator::ComputeSceneBounds(tris);
    EvaluatorConfig evalCfg{};
    evalCfg.rayGridResolution = args.rays;
    evalCfg.ct = args.ct;
    evalCfg.ci = args.ci;
    evalCfg.buildConfig = selector.SahBuildConfig();

    std::fprintf(stderr, "[structsel] mesh %s: %zu triangles, %zu views, %ux%u rays, %u threads\n",
                 meshPath.c_str(), tris.size(), poses.size(), args.rays, args.rays, args.threads);
    for (std::uint16_t id = 0; id < static_cast<std::uint16_t>(kEntrantCount); ++id) {
        const ExportResult& r = selector.ExportResults()[id];
        std::fprintf(stderr, "[structsel]   %-14s %s%s%s\n", std::string(EntrantName(id)).c_str(),
                     r.ok() ? "Ok" : (r.status == ExportStatus::NotApplicable ? "NotApplicable" : "Uncounted"),
                     r.reason.empty() ? "" : ": ", r.reason.c_str());
    }

    // --- per-view work, claimed atomically, written by index ---
    std::vector<StructViewEntry> views(poses.size());
    std::atomic<std::uint32_t> claim{ 0 };
    std::atomic<bool> failed{ false };
    std::mutex errMutex;
    std::string workerError;

    auto worker = [&]() {
        try {
            StructureScratch scratch;
            GridScratch gridScratch;
            std::vector<Ray> rays;
            std::vector<RayHit> hits;
            std::vector<std::uint32_t> indices(tris.size());
            BuildArena arena;
            arena.Reserve(static_cast<std::uint32_t>(tris.size()));
            while (!failed.load(std::memory_order_relaxed)) {
                const std::uint32_t idx = claim.fetch_add(1, std::memory_order_relaxed);
                if (idx >= poses.size()) break;
                const nosp::camera::OrbitPose& pose = poses[idx];

                rays.clear();
                nosp::camera::ViewpointMetricProfiler::GenerateRayGrid(pose.camera, args.rays, 1.0f, rays, 0);

                StructViewEntry& entry = views[idx];
                entry.viewIndex = idx;
                bool haveRoot = false;
                SplitPlane root{};
                if (args.nospOracle) {
                    hits.assign(rays.size(), RayHit{});
                    const EvaluationResult eval = OptimalSliceEvaluator::EvaluateViewpointWithCachedRays(
                        tris, pose.camera, bounds, rays, hits, indices, arena, evalCfg);
                    if (eval.bestSplit.valid) {
                        root = SplitPlane::AxisAligned(eval.bestSplit.axis, bounds, eval.bestSplit.offset);
                        haveRoot = true;
                    }
                }
                entry.result = haveRoot ? selector.EvaluateWithNospRoot(rays, root, scratch)
                                        : selector.Evaluate(rays, scratch);

                for (std::size_t g = 0; g < kGridVariantCount; ++g) {
                    entry.gridVariants[g] = EntrantCost{};
                    if (variantOk[g]) {
                        TraceGrid(variantGrids[g], tris, rays, gridScratch, args.ct, args.ci, entry.gridVariants[g]);
                    }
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
        const std::uint32_t n = std::min<std::uint32_t>(args.threads, static_cast<std::uint32_t>(poses.size()));
        for (std::uint32_t t = 0; t < n; ++t) pool.emplace_back(worker);
    }
    if (failed.load()) {
        std::fprintf(stderr, "[structsel] FAILED: %s\n", workerError.c_str());
        return 2;
    }

    // --- sidecar ---
    StructureDataset ds;
    ds.header.raysPerView = args.rays * args.rays;
    ds.header.triangleCount = static_cast<std::uint32_t>(tris.size());
    ds.header.traversalCost = args.ct;
    ds.header.intersectionCost = args.ci;
    ds.header.meshFingerprint = StructCrc32(std::span<const std::uint8_t>(
        reinterpret_cast<const std::uint8_t*>(tris.data()), tris.size_bytes()));
    for (std::uint16_t id = 0; id < static_cast<std::uint16_t>(kEntrantCount); ++id) {
        const ExportResult& r = selector.ExportResults()[id];
        StructEntrantRow row;
        row.id = id;
        row.name = std::string(EntrantName(id));
        row.configString = EntrantConfig(id, args, backendCell);
        if (static_cast<EntrantId>(id) == EntrantId::NospOracle && args.nospOracle) {
            // Per-view entrant: its status lives in each view row, so the row is
            // Ok only when every view row is. It is measured, but as a reference
            // only (never a winner / label).
            const std::size_t notOk = static_cast<std::size_t>(std::count_if(
                views.begin(), views.end(), [id](const StructViewEntry& v) {
                    return v.result.costs[id].status != ExportStatus::Ok;
                }));
            row.status = notOk == 0 ? ExportStatus::Ok : ExportStatus::Uncounted;
            row.reason = notOk == 0
                ? "measured per view; reference only, never a winner or label (not cacheable)"
                : std::to_string(notOk) + " view row(s) not Ok; reference only, never a winner or label";
        } else {
            row.status = r.status;
            row.reason = r.reason;
        }
        ds.entrants.push_back(std::move(row));
    }
    ds.gridVariantCellSizes = variantCells;
    ds.views = std::move(views);

    std::error_code ec;
    fs::create_directories(args.outDir, ec);
    const fs::path sidecar = fs::path(args.outDir) / "structures.nospstruct";
    std::string why;
    if (!StructureDatasetFile::Write(sidecar, ds, &why)) {
        std::fprintf(stderr, "[structsel] cannot write %s: %s\n", sidecar.string().c_str(), why.c_str());
        return 2;
    }

    std::ofstream csv(fs::path(args.outDir) / "entrants.csv", std::ios::binary);
    csv << "id,name,status,config,reason\n";
    for (const StructEntrantRow& row : ds.entrants) {
        std::string reason = row.reason;
        std::replace(reason.begin(), reason.end(), '"', '\'');
        csv << row.id << ',' << row.name << ',' << static_cast<int>(row.status) << ",\"" << row.configString
            << "\",\"" << reason << "\"\n";
    }
    csv.close();
    if (!csv) {
        std::fprintf(stderr, "[structsel] cannot write entrants.csv\n");
        return 2;
    }
    std::fprintf(stderr, "[structsel] wrote %s (%zu views)\n", sidecar.string().c_str(), ds.views.size());
    return 0;
}
