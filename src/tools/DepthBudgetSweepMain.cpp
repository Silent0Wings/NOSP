// nosp_depth_budget_sweep: asymmetric split-depth experiment (plan
// .ignore/implementation/plan_asymmetric_split_depth_experiment.md, sections 1.2-1.4).
//
// Per camera view (one OrbitRig pose, shells x directions):
//   * far-share diagnostic on the default symmetric SAH tree (far_share.csv);
//   * mode (A) grid: for every (dNear, dFar) in {0..3}^2 the labeller places the
//     view-optimal root plane and dNear / dFar further labelled levels per side
//     (HierarchicalLabelerConfig::nearDepth / farDepth); BuildWithSplitSided builds
//     the tree with those planes forced and binned SAH below; ViewpointMetricProfiler
//     scores it on the view's ray grid (C = Ct*boxTests + Ci*triTests, Ct = 1, Ci = 1.2).
//   * equal-budget symmetric reference per cell: the diagonal cell (c, c) with the
//     largest plane count not exceeding the cell's own (ties: largest c). budget_exact
//     records whether the counts are equal (they often are not; see the plan).
//
// Mode (B) (SAH granularity per side) is NOT implemented here; the sided builder
// already accepts per-side BuildConfig, so (B) is a driver change only.
//
// Output (--out DIR): rows.csv (one row per view x cell) and far_share.csv (one row
// per view). Single-threaded, so the CSV is deterministic apart from build_ms.

#include "nosp/camera/OrbitRig.hpp"
#include "nosp/camera/ViewpointMetricProfiler.hpp"
#include "nosp/render/MeshAsset.hpp"
#include "nosp/spatial/CollectionCampaign.hpp"
#include "nosp/spatial/DatasetProvenance.hpp"
#include "nosp/spatial/HierarchicalLabeler.hpp"
#include "nosp/spatial/OptimalSliceEvaluator.hpp"
#include "nosp/spatial/SidedSplitBuilder.hpp"
#include "nosp/spatial/SplitConstrainedBuilder.hpp"
#include "nosp/spatial/TraversalKernel.hpp"

#include <algorithm>
#include <array>
#include <chrono>
#include <cmath>
#include <cstddef>
#include <cstdint>
#include <cstdio>
#include <cstdlib>
#include <filesystem>
#include <string>
#include <vector>

namespace {

using nosp::spatial::BuildArena;
using nosp::spatial::BuildConfig;
using nosp::spatial::FarShareStats;
using nosp::spatial::FlatBVH;
using nosp::spatial::HasUsableRoot;
using nosp::spatial::HierarchicalLabel;
using nosp::spatial::HierarchicalLabeler;
using nosp::spatial::HierarchicalLabelerConfig;
using nosp::spatial::SideBuildConfig;
using nosp::spatial::SideInfo;
using nosp::spatial::SidedSplitBuilder;
using nosp::spatial::SplitConstrainedBuilder;
using nosp::spatial::SplitPlane;
using nosp::spatial::Triangle;

constexpr int kBudgetCount = 4;                       // dNear, dFar in {0..3}
constexpr int kExitUsage = 2;
constexpr int kExitFailure = 1;

struct Options {
    std::string mesh = "bunny";
    std::string outDir;
    std::vector<float> shells{ 0.4f, 0.6f, 1.0f, 2.0f, 4.0f, 8.0f };
    int directions = 256;
    int rays = 64;
    bool farShareOnly = false;
};

void PrintUsage() {
    std::fprintf(stderr,
                 "usage: nosp_depth_budget_sweep --out DIR [--mesh NAME]\n"
                 "                               [--shells S1,S2,...] [--directions N]\n"
                 "                               [--rays M] [--far-share-only]\n"
                 "  --mesh NAME       catalog mesh: bunny (default), elongated_diagonal,\n"
                 "                    high_depth_complexity (SHA-256 checked)\n"
                 "  --shells LIST     distance shells, multiples of the auto-fit radius\n"
                 "                    (default 0.4,0.6,1,2,4,8)\n"
                 "  --directions N    Fibonacci directions per shell (default 256)\n"
                 "  --rays M          ray grid side, 16..128 (default 64)\n"
                 "  --far-share-only  only the far-share diagnostic (pre-gate, seconds)\n");
}

bool ParseShells(const char* text, std::vector<float>& out) {
    out.clear();
    const char* p = text;
    while (*p != '\0') {
        char* end = nullptr;
        const double v = std::strtod(p, &end);
        if (end == p || !std::isfinite(v) || v <= 0.0) return false;
        out.push_back(static_cast<float>(v));
        p = end;
        if (*p == ',') {
            ++p;
            if (*p == '\0') return false;
        } else if (*p != '\0') {
            return false;
        }
    }
    if (out.empty()) return false;
    std::vector<float> sorted = out;
    std::sort(sorted.begin(), sorted.end());
    return std::adjacent_find(sorted.begin(), sorted.end()) == sorted.end();
}

bool ParseArgs(int argc, char** argv, Options& o) {
    for (int i = 1; i < argc; ++i) {
        const std::string arg = argv[i];
        const auto needValue = [&](const char* flag) -> const char* {
            if (i + 1 >= argc) {
                std::fprintf(stderr, "[depth_budget_sweep] %s needs a value\n", flag);
                return nullptr;
            }
            return argv[++i];
        };
        if (arg == "--mesh") {
            const char* v = needValue("--mesh");
            if (v == nullptr) return false;
            o.mesh = v;
        } else if (arg == "--out") {
            const char* v = needValue("--out");
            if (v == nullptr) return false;
            o.outDir = v;
        } else if (arg == "--shells") {
            const char* v = needValue("--shells");
            if (v == nullptr) return false;
            if (!ParseShells(v, o.shells)) {
                std::fprintf(stderr, "[depth_budget_sweep] invalid --shells '%s' (positive, unique)\n", v);
                return false;
            }
        } else if (arg == "--directions") {
            const char* v = needValue("--directions");
            if (v == nullptr) return false;
            o.directions = std::atoi(v);
            if (o.directions < 1) {
                std::fprintf(stderr, "[depth_budget_sweep] --directions must be >= 1\n");
                return false;
            }
        } else if (arg == "--rays") {
            const char* v = needValue("--rays");
            if (v == nullptr) return false;
            o.rays = std::atoi(v);
            if (o.rays < 16 || o.rays > 128) {
                std::fprintf(stderr, "[depth_budget_sweep] --rays must be in [16, 128]\n");
                return false;
            }
        } else if (arg == "--far-share-only") {
            o.farShareOnly = true;
        } else if (arg == "--help" || arg == "-h") {
            PrintUsage();
            std::exit(0);
        } else {
            std::fprintf(stderr, "[depth_budget_sweep] unknown argument '%s'\n", arg.c_str());
            return false;
        }
    }
    if (o.outDir.empty()) {
        std::fprintf(stderr, "[depth_budget_sweep] --out DIR is required\n");
        return false;
    }
    return true;
}

/// One (dNear, dFar) measurement of a view.
struct Cell {
    bool ok = false;
    const char* status = "no_root_plane";
    int planeCount = 0;      // labelled planes: root + both sides
    int rootAxis = -1;
    float rootT = 0.0f;
    std::uint64_t nodeCount = 0;
    std::uint64_t leafCount = 0;
    std::uint64_t boxTests = 0;
    std::uint64_t triTests = 0;
    double cost = 0.0;       // C = Ct*boxTests + Ci*triTests
    double buildMs = 0.0;
};

void WriteNumber(std::FILE* f, double v, const char* format = "%.9g") {
    if (std::isfinite(v)) std::fprintf(f, format, v); // blank field when unavailable
}

std::uint64_t CountLeaves(const FlatBVH& bvh) {
    std::uint64_t leaves = 0;
    for (const nosp::spatial::BvhNode& node : bvh.nodes) {
        if (node.count > 0) ++leaves;
    }
    return leaves;
}

} // namespace

int main(int argc, char** argv) {
    Options o;
    if (!ParseArgs(argc, argv, o)) {
        PrintUsage();
        return kExitUsage;
    }

    const nosp::spatial::CatalogMesh* entry = nosp::spatial::FindCatalogMesh(o.mesh);
    if (entry == nullptr) {
        std::fprintf(stderr, "[depth_budget_sweep] unknown mesh '%s' (bunny, elongated_diagonal, high_depth_complexity)\n",
                     o.mesh.c_str());
        return kExitUsage;
    }
    const std::string meshPath = nosp::render::ResolveAssetPath(std::string(entry->relPath));
    if (meshPath.empty()) {
        std::fprintf(stderr, "[depth_budget_sweep] mesh asset not found: %s\n", std::string(entry->relPath).c_str());
        return kExitFailure;
    }
    std::string sha;
    std::string shaErr;
    if (!nosp::spatial::ComputeFileSha256Hex(meshPath, sha, &shaErr) ||
        sha != std::string(entry->sha256)) {
        std::fprintf(stderr, "[depth_budget_sweep] mesh '%s' fails its pinned SHA-256 (%s)\n",
                     o.mesh.c_str(), shaErr.c_str());
        return kExitFailure;
    }
    nosp::render::MeshLoadResult loaded = nosp::render::LoadObjMesh(meshPath);
    if (!loaded.ok || loaded.mesh.Empty()) {
        std::fprintf(stderr, "[depth_budget_sweep] mesh has no usable triangles: %s\n", meshPath.c_str());
        return kExitFailure;
    }
    const std::vector<Triangle>& tris = loaded.mesh.triangles;

    const BoundingBox bounds = nosp::spatial::OptimalSliceEvaluator::ComputeSceneBounds(tris);
    nosp::camera::OrbitParams params;
    params.count = o.directions;
    params.radiusMode = nosp::camera::RadiusMode::Shells;
    params.radiusScales = o.shells;
    // Shells mode: pose index = shell * directions + direction (same set of directions per shell).
    const std::vector<nosp::camera::OrbitPose> poses = nosp::camera::OrbitRig::Generate(bounds, params);
    const std::size_t dirs = static_cast<std::size_t>(o.directions);
    if (poses.size() != dirs * o.shells.size()) {
        std::fprintf(stderr, "[depth_budget_sweep] orbit generation returned %zu poses, expected %zu\n",
                     poses.size(), dirs * o.shells.size());
        return kExitFailure;
    }

    const std::filesystem::path outDir(o.outDir);
    std::error_code ec;
    std::filesystem::create_directories(outDir, ec);
    const std::string rowsPath = (outDir / "rows.csv").string();
    const std::string farPath = (outDir / "far_share.csv").string();
    std::FILE* rows = o.farShareOnly ? nullptr : std::fopen(rowsPath.c_str(), "w");
    std::FILE* farCsv = std::fopen(farPath.c_str(), "w");
    if (farCsv == nullptr || (!o.farShareOnly && rows == nullptr)) {
        std::fprintf(stderr, "[depth_budget_sweep] cannot open output under %s\n", o.outDir.c_str());
        if (rows != nullptr) std::fclose(rows);
        if (farCsv != nullptr) std::fclose(farCsv);
        return kExitFailure;
    }
    if (rows != nullptr) {
        std::fprintf(rows,
                     "mesh,pose_index,shell,shell_scale,direction,d_near,d_far,status,root_axis,root_t,"
                     "plane_count,node_count,leaf_count,box_tests,tri_tests,cost_c,sah_cost,root_only_cost,"
                     "ratio_to_sah,sym_ref_c,sym_ref_planes,sym_ref_cost,ratio_to_sym_ref,budget_exact,"
                     "plane_gap,build_ms\n");
    }
    std::fprintf(farCsv,
                 "mesh,pose_index,shell,shell_scale,direction,near_is_left,box_root,box_near,box_far,"
                 "tri_near,tri_far,cost_root,cost_near,cost_far,cost_total,far_share\n");

    const BuildConfig base{}; // datagen defaults: leafSize 4, binCount 16, maxDepth 48
    nosp::camera::ViewpointProfilerConfig prof;
    prof.ct = 1.0f;
    prof.ci = 1.2f;

    std::vector<float> farShares;
    farShares.reserve(poses.size());
    std::size_t viewsDone = 0;
    for (std::size_t pi = 0; pi < poses.size(); ++pi) {
        const std::size_t shell = pi / dirs;
        const std::size_t direction = pi % dirs;
        const nosp::camera::OrbitPose& pose = poses[pi];
        const float scale = o.shells[shell];

        std::vector<Ray> rays;
        nosp::camera::ViewpointMetricProfiler::GenerateRayGrid(
            pose.camera, static_cast<std::uint32_t>(o.rays), 1.0f, rays, 0u);
        if (rays.empty()) continue;
        std::vector<nosp::spatial::RayHit> hits(rays.size());

        // Symmetric SAH tree: the far-share diagnostic runs on it.
        BuildArena arena;
        const FlatBVH sah = SplitConstrainedBuilder::BuildDefaultSAH(tris, base, arena);
        const double sahCost =
            nosp::camera::ViewpointMetricProfiler::ProfileViewpoint(sah, tris, rays, hits, prof).primaryCost;
        const FarShareStats fs = SidedSplitBuilder::MeasureFarShare(sah, tris, rays, pose.camera);
        farShares.push_back(static_cast<float>(fs.farShare));
        std::fprintf(farCsv, "%s,%zu,%zu,%.6g,%zu,%d,", o.mesh.c_str(), pi, shell,
                     static_cast<double>(scale), direction, fs.nearIsLeft ? 1 : 0);
        std::fprintf(farCsv, "%llu,%llu,%llu,%llu,%llu,",
                     static_cast<unsigned long long>(fs.boxRoot),
                     static_cast<unsigned long long>(fs.boxNear),
                     static_cast<unsigned long long>(fs.boxFar),
                     static_cast<unsigned long long>(fs.triNear),
                     static_cast<unsigned long long>(fs.triFar));
        WriteNumber(farCsv, fs.rootCost); std::fputc(',', farCsv);
        WriteNumber(farCsv, fs.nearCost); std::fputc(',', farCsv);
        WriteNumber(farCsv, fs.farCost);  std::fputc(',', farCsv);
        WriteNumber(farCsv, fs.totalCost); std::fputc(',', farCsv);
        WriteNumber(farCsv, fs.farShare, "%.6f");
        std::fputc('\n', farCsv);

        if (rows == nullptr) {
            ++viewsDone;
            continue;
        }

        // Mode (A): labelled levels per side, all sixteen cells.
        std::array<std::array<Cell, kBudgetCount>, kBudgetCount> cells{};
        for (int dn = 0; dn < kBudgetCount; ++dn) {
            for (int df = 0; df < kBudgetCount; ++df) {
                Cell& c = cells[dn][df];
                HierarchicalLabelerConfig lcfg;
                lcfg.nearDepth = static_cast<std::uint32_t>(dn);
                lcfg.farDepth = static_cast<std::uint32_t>(df);
                const HierarchicalLabel label =
                    HierarchicalLabeler::LabelViewpointWithCachedRays(tris, pose.camera, bounds, rays, lcfg);
                if (!label.valid || label.nodes.empty() || label.nodes[0].isLeaf ||
                    label.nodes[0].axis < 0 || label.nodes[0].axis > 2) {
                    c.status = "no_root_plane";
                    continue;
                }
                for (const auto& node : label.nodes) {
                    if (!node.isLeaf) ++c.planeCount;
                }
                c.rootAxis = label.nodes[0].axis;
                c.rootT = label.nodes[0].t;

                const SplitPlane rootPlane = SplitPlane::AxisAligned(c.rootAxis, bounds, c.rootT);
                const std::vector<SplitConstrainedBuilder::PlaneNode> table =
                    SidedSplitBuilder::PlaneTableFromLabel(label);
                SideBuildConfig sideCfg{ base, base };
                SideInfo info{};
                const auto t0 = std::chrono::steady_clock::now();
                const FlatBVH bvh = SidedSplitBuilder::BuildWithSplitSided(
                    tris, rootPlane, pose.camera, sideCfg, table, arena, &info);
                const auto t1 = std::chrono::steady_clock::now();
                c.buildMs = std::chrono::duration<double, std::milli>(t1 - t0).count();
                if (info.degenerateRoot || !HasUsableRoot(bvh)) {
                    c.status = "degenerate_root";
                    continue;
                }
                const nosp::camera::ViewpointMetrics m =
                    nosp::camera::ViewpointMetricProfiler::ProfileViewpoint(bvh, tris, rays, hits, prof);
                c.ok = true;
                c.status = "ok";
                c.cost = m.primaryCost;
                c.boxTests = m.boxTests;
                c.triTests = m.triTests;
                c.nodeCount = bvh.nodes.size();
                c.leafCount = CountLeaves(bvh);
            }
        }

        // Equal-budget symmetric reference: the largest c whose diagonal cell has
        // no more planes than this cell.
        for (int dn = 0; dn < kBudgetCount; ++dn) {
            for (int df = 0; df < kBudgetCount; ++df) {
                const Cell& c = cells[dn][df];
                int refC = -1;
                if (c.ok) {
                    for (int k = 0; k < kBudgetCount; ++k) {
                        const Cell& d = cells[k][k];
                        if (d.ok && d.planeCount <= c.planeCount) refC = k;
                    }
                }
                const bool haveRef = refC >= 0;
                const Cell* ref = haveRef ? &cells[refC][refC] : nullptr;
                const double rootOnly = cells[0][0].ok ? cells[0][0].cost : std::nan("");
                const double sahRatio = (c.ok && sahCost > 0.0) ? c.cost / sahCost : std::nan("");
                const double refRatio = (c.ok && ref != nullptr && ref->cost > 0.0) ? c.cost / ref->cost : std::nan("");

                std::fprintf(rows, "%s,%zu,%zu,%.6g,%zu,%d,%d,%s,", o.mesh.c_str(), pi, shell,
                             static_cast<double>(scale), direction, dn, df, c.status);
                if (c.ok) std::fprintf(rows, "%d,%.9g,", c.rootAxis, static_cast<double>(c.rootT));
                else std::fputs(",,", rows);
                if (c.ok) std::fprintf(rows, "%d,", c.planeCount); else std::fputc(',', rows);
                if (c.ok) {
                    std::fprintf(rows, "%llu,%llu,%llu,%llu,",
                                 static_cast<unsigned long long>(c.nodeCount),
                                 static_cast<unsigned long long>(c.leafCount),
                                 static_cast<unsigned long long>(c.boxTests),
                                 static_cast<unsigned long long>(c.triTests));
                    WriteNumber(rows, c.cost); std::fputc(',', rows);
                } else {
                    std::fputs(",,,,,", rows);
                }
                WriteNumber(rows, sahCost); std::fputc(',', rows);
                WriteNumber(rows, rootOnly); std::fputc(',', rows);
                WriteNumber(rows, sahRatio); std::fputc(',', rows);
                if (haveRef) std::fprintf(rows, "%d,%d,", refC, ref->planeCount); else std::fputs(",,", rows);
                if (haveRef) WriteNumber(rows, ref->cost);
                std::fputc(',', rows);
                WriteNumber(rows, refRatio); std::fputc(',', rows);
                if (haveRef) {
                    std::fprintf(rows, "%d,%d,", ref->planeCount == c.planeCount ? 1 : 0,
                                 c.planeCount - ref->planeCount);
                } else {
                    std::fputs(",,", rows);
                }
                WriteNumber(rows, c.ok ? c.buildMs : std::nan(""), "%.6g");
                std::fputc('\n', rows);
            }
        }
        ++viewsDone;
    }

    if (rows != nullptr) std::fclose(rows);
    std::fclose(farCsv);

    std::sort(farShares.begin(), farShares.end());
    double median = std::nan("");
    if (!farShares.empty()) {
        const std::size_t mid = farShares.size() / 2;
        median = (farShares.size() % 2 == 1)
                     ? static_cast<double>(farShares[mid])
                     : 0.5 * (static_cast<double>(farShares[mid - 1]) + static_cast<double>(farShares[mid]));
    }
    std::printf("[depth_budget_sweep] mesh=%s views=%zu far_share_median=%.6f csv=%s%s\n",
                o.mesh.c_str(), viewsDone, median, farPath.c_str(),
                o.farShareOnly ? "" : (" rows=" + rowsPath).c_str());
    return 0;
}
