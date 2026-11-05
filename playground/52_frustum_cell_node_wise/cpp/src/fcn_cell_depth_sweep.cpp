// fcn_cell_depth_sweep: the geometry half of playground idea 52. Python owns the models, this
// tool owns every tree and every measured cost.
//
//   fcn_cell_depth_sweep sweep  --dataset P.nospds --rows R.csv --views V.txt --levels L --configs C.txt --out-dir D [--threads N]
//   fcn_cell_depth_sweep score  --dataset P.nospds --rows R.csv --views V.txt --levels L --config NAME --picks P.csv --out S.csv [--threads N]
//   fcn_cell_depth_sweep parity --dataset P.nospds --rows R.csv --views V.txt --levels L --config NAME [--max-views 8] [--samples 1024]
//
// R.csv holds tree-mode rows (predictions CSV v1, heap nodes 0..14), labels or a model's rollout.
// A view of V.txt without rows has no forced split, so every rung of it is the SAH tree.
//
// sweep   Per view of V.txt, depths 0..L. Writes D/whole_view.csv (view,depth,ray_cost,cull_cost,
//         bvh_nodes,radius) and, per configuration NAME of C.txt (one per line), D/NAME_cells.csv
//         (view,cell,depth,ray_cost,cull_cost) and D/NAME_views.csv (view,overhead_ray,overhead_cull,
//         ray_restarts,cull_restarts,duplicate_visible,union_missing,union_extra,hit_mismatches).
// score   Traces each view of V.txt with the cells at the depths P.csv gives them (view,cell,depth,
//         one row per cell). Writes view,net_ray,gross_ray,net_cull,gross_cull,whole_ray,whole_cull,
//         sah_ray,sah_cull,pick_bvh_nodes,whole_bvh_nodes,stored_bvh_nodes,forced,refused.
// parity  Every rung of up to --max-views views against a loop over all triangles and against
//         BruteForceIndex, on a ray sample.
//
// A configuration NAME is C_T<tiles>_S<slices>_<uniform|log>_<sphere|exact>. Sphere slices are idea
// 12's range, exact slices are idea 25's.
//
// Exit codes: 0 ok, 1 hit mismatch, parity mismatch or write failure, 2 unreadable input, 3 usage.

#include "nosp/camera/ViewpointMetricProfiler.hpp"
#include "nosp/render/MeshAsset.hpp"
#include "nosp/spatial/DatasetProvenance.hpp"
#include "nosp/spatial/DatasetSchema.hpp"
#include "nosp/spatial/OptimalSliceEvaluator.hpp"
#include "nosp/spatial/SplitFamily.hpp"
#include "nosp/spatial/StructureExporters.hpp"
#include "nosp/spatial/fcn/CellDepth.hpp"

#include <algorithm>
#include <atomic>
#include <cstdio>
#include <cstdlib>
#include <exception>
#include <fstream>
#include <map>
#include <memory>
#include <mutex>
#include <set>
#include <sstream>
#include <stdexcept>
#include <string>
#include <thread>
#include <vector>

namespace {

using namespace nosp;
using namespace nosp::spatial;

constexpr const char* kTool = "fcn_cell_depth_sweep";

void Usage() {
    std::fprintf(stderr,
                 "usage: %s sweep  --dataset P.nospds --rows R.csv --views V.txt --levels L --configs C.txt --out-dir D [--threads N]\n"
                 "       %s score  --dataset P.nospds --rows R.csv --views V.txt --levels L --config NAME --picks P.csv --out S.csv [--threads N]\n"
                 "       %s parity --dataset P.nospds --rows R.csv --views V.txt --levels L --config NAME [--max-views 8] [--samples 1024]\n",
                 kTool, kTool, kTool);
}

/// The dataset's poses, mesh and evaluator settings, as nosp_pred_eval loads them.
struct Dataset {
    DatasetHeader header{};
    std::vector<DatasetRecord> records;
    DatasetProvenance prov;
    std::vector<camera::OrbitPose> poses;
    render::MeshLoadResult mesh;
    std::vector<BoundingBox> boxes;

    [[nodiscard]] std::span<const Triangle> Tris() const noexcept { return mesh.mesh.triangles; }
    [[nodiscard]] fcn::CostWeights Weights() const noexcept {
        fcn::CostWeights w;
        w.ct = prov.ct;
        w.ci = prov.ci;
        return w;
    }
    [[nodiscard]] BuildConfig Build() const {
        BuildConfig build = EvaluatorConfig{}.buildConfig; // what ScoreTree builds with
        build.minTriangleRatio = prov.minTriangleRatio;
        return build;
    }
};

[[nodiscard]] bool LoadDataset(const std::string& path, Dataset& out) {
    std::string err;
    if (!DatasetFile::Read(path, out.header, out.records, &err) || !ReadProvenance(ProvenancePathFor(path), out.prov, &err) ||
        !RegenerateCollectorPoses(out.prov, out.poses, err)) {
        std::fprintf(stderr, "%s: %s: %s\n", kTool, path.c_str(), err.c_str());
        return false;
    }
    if (out.poses.size() != out.records.size()) {
        std::fprintf(stderr, "%s: regenerated %zu poses for %zu records\n", kTool, out.poses.size(), out.records.size());
        return false;
    }
    std::string sha;
    if (out.prov.meshPath.empty() || !ComputeFileSha256Hex(out.prov.meshPath, sha, &err) || sha != out.prov.meshSha256) {
        std::fprintf(stderr, "%s: mesh '%s' missing or not the collected bytes\n", kTool, out.prov.meshPath.c_str());
        return false;
    }
    out.mesh = render::LoadObjMesh(out.prov.meshPath);
    if (!out.mesh.ok || out.mesh.mesh.triangles.size() != out.prov.triangleCount) {
        std::fprintf(stderr, "%s: cannot load the %u triangles of %s\n", kTool, static_cast<unsigned>(out.prov.triangleCount),
                     out.prov.meshPath.c_str());
        return false;
    }
    ComputeTriangleBounds(out.Tris(), out.boxes);
    return true;
}

/// One configuration: its layout and the frame maker. The labeler holds one SAH slot only for
/// MakeFrame, so a frame here is exactly the one ideas 12 and 25 slice.
struct CellConfig {
    std::string name;
    std::unique_ptr<FrustumCellLayout> layout;
    std::unique_ptr<PartitionerGradientLabeler> framer;
};

[[nodiscard]] CellConfig MakeConfig(const std::string& name, const Dataset& data) {
    unsigned tiles = 0;
    unsigned slices = 0;
    char spacing[16] = {};
    char range[16] = {};
#if defined(_MSC_VER)
    const int got = sscanf_s(name.c_str(), "C_T%u_S%u_%15[a-z]_%15[a-z]", &tiles, &slices, spacing, 16u, range, 16u);
#else
    const int got = std::sscanf(name.c_str(), "C_T%u_S%u_%15[a-z]_%15[a-z]", &tiles, &slices, spacing, range);
#endif
    const std::string spacingText(spacing);
    const std::string rangeText(range);
    if (got != 4 || tiles < 1u || tiles > kFrustumCellMaxTiles || slices < 1u || slices > kFrustumCellMaxSlices ||
        (spacingText != "uniform" && spacingText != "log") || (rangeText != "sphere" && rangeText != "exact")) {
        throw std::invalid_argument("bad configuration name '" + name + "'");
    }
    CellConfig out;
    out.name = name;
    out.layout = std::make_unique<FrustumCellLayout>(
        FrustumCellConfig{ tiles, slices, spacingText == "log" ? SliceSpacing::Log : SliceSpacing::Uniform });
    GradientConfig gradient;
    gradient.aspect = data.prov.aspectRatio;
    gradient.rays = data.prov.rayGrid;
    gradient.ct = data.prov.ct;
    gradient.ci = data.prov.ci;
    gradient.sliceRange = rangeText == "exact" ? GradientConfig::SliceRange::Exact : GradientConfig::SliceRange::Sphere;
    const BucketSlotSpec slot{ static_cast<std::uint16_t>(EntrantId::FlatBvhSah), 8, "frame-only" };
    out.framer = std::make_unique<PartitionerGradientLabeler>(data.Tris(), *out.layout, PartitionConfig{},
                                                              std::span<const BucketSlotSpec>(&slot, 1), gradient);
    return out;
}

using TreeRows = std::map<std::uint32_t, x39::DeepNodes>;

[[nodiscard]] bool LoadRows(const std::string& path, std::size_t viewCount, TreeRows& out) {
    PredictionsCsv csv;
    std::string err;
    if (!ReadPredictionsCsvV1(path, csv, err)) {
        std::fprintf(stderr, "%s: %s\n", kTool, err.c_str());
        return false;
    }
    if (csv.mode != PredictionMode::Tree) {
        std::fprintf(stderr, "%s: %s is not a mode=tree CSV\n", kTool, path.c_str());
        return false;
    }
    for (const TreePrediction& t : csv.treeRows) {
        if (t.viewId >= viewCount || t.node >= x39::kDeepNodes || !MakeSplitFamilyById(t.familyId)) {
            std::fprintf(stderr, "%s: bad row: view %u node %u\n", kTool, static_cast<unsigned>(t.viewId), static_cast<unsigned>(t.node));
            return false;
        }
        FamilyTreeNode& node = out[t.viewId][t.node];
        if (node.present) {
            std::fprintf(stderr, "%s: duplicate row: view %u node %u\n", kTool, static_cast<unsigned>(t.viewId), static_cast<unsigned>(t.node));
            return false;
        }
        node = FamilyTreeNode{ true, t.familyId, t.params };
    }
    return true;
}

[[nodiscard]] bool ReadViews(const std::string& path, std::size_t limit, std::vector<std::uint32_t>& out) {
    std::ifstream in(path);
    unsigned long v = 0;
    while (in >> v) {
        if (v >= limit) {
            std::fprintf(stderr, "%s: %s holds view %lu, which is not below %zu\n", kTool, path.c_str(), v, limit);
            return false;
        }
        out.push_back(static_cast<std::uint32_t>(v));
    }
    if (!in.eof() || out.empty()) {
        std::fprintf(stderr, "%s: %s is unreadable, non-numeric or empty\n", kTool, path.c_str());
        return false;
    }
    return true;
}

[[nodiscard]] bool ReadLines(const std::string& path, std::vector<std::string>& out) {
    std::ifstream in(path);
    std::string line;
    while (std::getline(in, line)) {
        if (!line.empty()) out.push_back(line);
    }
    if (out.empty()) {
        std::fprintf(stderr, "%s: %s is unreadable or empty\n", kTool, path.c_str());
        return false;
    }
    return true;
}

template <typename Fn>
void ForEachView(std::size_t count, std::uint32_t threads, const Fn& fn) {
    std::atomic<std::size_t> next{ 0 };
    std::exception_ptr failure;
    std::mutex failureMutex;
    const auto worker = [&]() {
        for (;;) {
            const std::size_t i = next.fetch_add(1);
            if (i >= count) return;
            try {
                fn(i);
            } catch (...) {
                const std::lock_guard<std::mutex> lock(failureMutex);
                if (!failure) failure = std::current_exception();
                next.store(count);
                return;
            }
        }
    };
    const std::size_t workers = std::clamp<std::size_t>(threads, 1u, std::max<std::size_t>(count, 1u));
    std::vector<std::thread> pool;
    pool.reserve(workers);
    for (std::size_t w = 0; w < workers; ++w) pool.emplace_back(worker);
    for (std::thread& t : pool) t.join();
    if (failure) std::rethrow_exception(failure);
}

template <typename Fn>
[[nodiscard]] int WriteText(const std::string& path, const Fn& body) {
    std::FILE* f = std::fopen(path.c_str(), "w");
    if (f == nullptr) {
        std::fprintf(stderr, "%s: cannot write %s\n", kTool, path.c_str());
        return 1;
    }
    body(f);
    const bool ok = std::ferror(f) == 0;
    if (std::fclose(f) != 0 || !ok) {
        std::fprintf(stderr, "%s: write failed: %s\n", kTool, path.c_str());
        return 1;
    }
    return 0;
}

[[nodiscard]] std::vector<Ray> RayGrid(const Camera3D& camera, const DatasetProvenance& prov) {
    std::vector<Ray> rays;
    rays.reserve(std::size_t(prov.rayGrid) * prov.rayGrid);
    camera::ViewpointMetricProfiler::GenerateRayGrid(camera, prov.rayGrid, prov.aspectRatio, rays, 0);
    return rays;
}

[[nodiscard]] fcn::TreeLadder LadderOf(const Dataset& data, const TreeRows& rows, std::uint32_t view, std::uint32_t levels, BuildArena& arena) {
    static const x39::DeepNodes noRows{};
    const auto found = rows.find(view);
    return fcn::BuildTreeLadder(data.Tris(), data.poses[view].camera, x39::DeepSpan(found != rows.end() ? found->second : noRows), levels,
                                data.prov.minTriangleRatio, data.Build(), arena);
}

struct WholeRow {
    double ray = 0.0;
    double cull = 0.0;
    std::size_t nodes = 0;
};

int RunSweep(const Dataset& data, const std::string& rowsPath, const std::string& viewsPath, const std::string& configsPath,
             const std::string& outDir, std::uint32_t levels, std::uint32_t threads) {
    TreeRows rows;
    std::vector<std::uint32_t> views;
    std::vector<std::string> names;
    if (!LoadRows(rowsPath, data.poses.size(), rows) || !ReadViews(viewsPath, data.poses.size(), views) || !ReadLines(configsPath, names)) return 2;
    std::vector<CellConfig> configs;
    configs.reserve(names.size());
    for (const std::string& name : names) configs.push_back(MakeConfig(name, data));

    const fcn::CostWeights weights = data.Weights();
    const std::size_t depths = levels + 1u;
    std::vector<std::vector<WholeRow>> whole(views.size(), std::vector<WholeRow>(depths));
    // [config][view]
    std::vector<std::vector<fcn::ViewSweep>> sweeps(configs.size(), std::vector<fcn::ViewSweep>(views.size()));
    ForEachView(views.size(), threads, [&](std::size_t i) {
        const Camera3D& camera = data.poses[views[i]].camera;
        BuildArena arena;
        arena.Reserve(static_cast<std::uint32_t>(data.Tris().size()));
        const fcn::TreeLadder ladder = LadderOf(data, rows, views[i], levels, arena);
        const std::vector<Ray> rays = RayGrid(camera, data.prov);
        fcn::SweepScratch scratch;
        LayoutFrame frame;
        for (std::size_t c = 0; c < configs.size(); ++c) {
            configs[c].framer->MakeFrame(camera, frame);
            fcn::ReserveSweepScratch(scratch, ladder.trees, data.boxes.size(), configs[c].layout->CellCount());
            fcn::SweepCellDepth(*configs[c].layout, frame, ladder.trees, data.Tris(), data.boxes, rays, scratch, sweeps[c][i]);
        }
        for (std::size_t d = 0; d < depths; ++d) {
            const CellCounts counts = fcn::CountWholeView(ladder.trees[d], data.Tris(), data.boxes, frame.full, rays, scratch);
            whole[i][d] = WholeRow{ fcn::RayCost(counts, weights), fcn::CullCost(counts, weights), ladder.bvhNodes[d] };
        }
    });

    std::uint64_t mismatches = 0;
    int rc = WriteText(outDir + "/whole_view.csv", [&](std::FILE* f) {
        std::fprintf(f, "view,depth,ray_cost,cull_cost,bvh_nodes,radius\n");
        for (std::size_t i = 0; i < views.size(); ++i) {
            for (std::size_t d = 0; d < depths; ++d) {
                std::fprintf(f, "%u,%zu,%.3f,%.3f,%zu,%.6g\n", static_cast<unsigned>(views[i]), d, whole[i][d].ray, whole[i][d].cull, whole[i][d].nodes,
                             double(data.poses[views[i]].radius));
            }
        }
    });
    for (std::size_t c = 0; c < configs.size() && rc == 0; ++c) {
        rc = WriteText(outDir + "/" + configs[c].name + "_cells.csv", [&](std::FILE* f) {
            std::fprintf(f, "view,cell,depth,ray_cost,cull_cost\n");
            for (std::size_t i = 0; i < views.size(); ++i) {
                for (const fcn::CellDepthRow& row : fcn::SweepRows(views[i], sweeps[c][i], weights)) {
                    std::fprintf(f, "%u,%u,%u,%.3f,%.3f\n", static_cast<unsigned>(row.view), static_cast<unsigned>(row.cell),
                                 static_cast<unsigned>(row.depth), row.composite, row.cullComposite);
                }
            }
        });
        if (rc != 0) break;
        rc = WriteText(outDir + "/" + configs[c].name + "_views.csv", [&](std::FILE* f) {
            std::fprintf(f, "view,overhead_ray,overhead_cull,ray_restarts,cull_restarts,duplicate_visible,union_missing,union_extra,hit_mismatches\n");
            for (std::size_t i = 0; i < views.size(); ++i) {
                const fcn::ViewSweep& s = sweeps[c][i];
                CellCounts over;
                for (const CellCounts& o : s.overhead) {
                    over.rayNodeTests += o.rayNodeTests;
                    over.rayTriTests += o.rayTriTests;
                    over.cullNodeTests += o.cullNodeTests;
                    over.cullObjectTests += o.cullObjectTests;
                }
                std::fprintf(f, "%u,%.3f,%.3f,%llu,%llu,%llu,%u,%u,%u\n", static_cast<unsigned>(views[i]), fcn::RayCost(over, weights),
                             fcn::CullCost(over, weights), static_cast<unsigned long long>(s.rayRestarts),
                             static_cast<unsigned long long>(s.cullRestarts), static_cast<unsigned long long>(s.duplicateVisible),
                             static_cast<unsigned>(s.unionMissing), static_cast<unsigned>(s.unionExtra), static_cast<unsigned>(s.rayHitMismatches));
                mismatches += s.rayHitMismatches;
            }
        });
    }
    if (rc != 0) return rc;
    std::printf("views=%zu configs=%zu depths=%zu hit_mismatches=%llu\n", views.size(), configs.size(), depths,
                static_cast<unsigned long long>(mismatches));
    if (mismatches != 0u) {
        std::fprintf(stderr, "%s: two rungs of one view found different closest hits\n", kTool);
        return 1;
    }
    return 0;
}

/// view -> cell -> depth, every value checked against the ladder and the layout.
[[nodiscard]] bool ReadPicks(const std::string& path, std::uint32_t cells, std::uint32_t levels, std::map<std::uint32_t, std::vector<std::int32_t>>& out) {
    std::ifstream in(path);
    if (!in) {
        std::fprintf(stderr, "%s: cannot read %s\n", kTool, path.c_str());
        return false;
    }
    std::string line;
    while (std::getline(in, line)) {
        if (line.empty() || line[0] == '#') continue;
        std::istringstream fields(line);
        unsigned view = 0, cell = 0, depth = 0;
        char a = 0, b = 0;
        if (!(fields >> view >> a >> cell >> b >> depth) || a != ',' || b != ',' || cell >= cells || depth > levels) {
            std::fprintf(stderr, "%s: bad pick '%s'\n", kTool, line.c_str());
            return false;
        }
        auto& picks = out.try_emplace(view, std::vector<std::int32_t>(cells, -1)).first->second;
        if (picks[cell] != -1) {
            std::fprintf(stderr, "%s: duplicate pick: view %u cell %u\n", kTool, view, cell);
            return false;
        }
        picks[cell] = static_cast<std::int32_t>(depth);
    }
    return true;
}

struct ScoreRow {
    double netRay = 0.0, grossRay = 0.0, netCull = 0.0, grossCull = 0.0;
    double wholeRay = 0.0, wholeCull = 0.0, sahRay = 0.0, sahCull = 0.0;
    double pickNodes = 0.0;
    std::size_t wholeNodes = 0, storedNodes = 0;
    std::uint32_t forced = 0, refused = 0, mismatches = 0;
};

int RunScore(const Dataset& data, const std::string& rowsPath, const std::string& viewsPath, const std::string& configName, const std::string& picksPath,
             const std::string& outPath, std::uint32_t levels, std::uint32_t threads) {
    TreeRows rows;
    std::vector<std::uint32_t> views;
    if (!LoadRows(rowsPath, data.poses.size(), rows) || !ReadViews(viewsPath, data.poses.size(), views)) return 2;
    const CellConfig config = MakeConfig(configName, data);
    const std::uint32_t cells = config.layout->CellCount();
    std::map<std::uint32_t, std::vector<std::int32_t>> picks;
    if (!ReadPicks(picksPath, cells, levels, picks)) return 2;
    for (const std::uint32_t view : views) {
        const auto found = picks.find(view);
        if (found == picks.end() || std::find(found->second.begin(), found->second.end(), -1) != found->second.end()) {
            std::fprintf(stderr, "%s: view %u does not have a pick for every cell\n", kTool, static_cast<unsigned>(view));
            return 2;
        }
    }

    const fcn::CostWeights weights = data.Weights();
    std::vector<ScoreRow> out(views.size());
    ForEachView(views.size(), threads, [&](std::size_t i) {
        const std::uint32_t view = views[i];
        const Camera3D& camera = data.poses[view].camera;
        BuildArena arena;
        arena.Reserve(static_cast<std::uint32_t>(data.Tris().size()));
        const fcn::TreeLadder ladder = LadderOf(data, rows, view, levels, arena);
        const std::vector<Ray> rays = RayGrid(camera, data.prov);
        fcn::SweepScratch scratch;
        fcn::ReserveSweepScratch(scratch, ladder.trees, data.boxes.size(), cells);
        LayoutFrame frame;
        config.framer->MakeFrame(camera, frame);
        fcn::ViewSweep sweep;
        fcn::SweepCellDepth(*config.layout, frame, ladder.trees, data.Tris(), data.boxes, rays, scratch, sweep);

        ScoreRow& row = out[i];
        const std::vector<std::int32_t>& pick = picks.at(view);
        std::set<std::int32_t> used;
        double pickNodes = 0.0;
        for (std::uint32_t c = 0; c < cells; ++c) {
            const auto depth = static_cast<std::uint32_t>(pick[c]);
            used.insert(pick[c]);
            pickNodes += static_cast<double>(ladder.bvhNodes[depth]);
            const CellCounts& counts = sweep.At(c, depth);
            row.grossRay += fcn::RayCost(counts, weights);
            row.grossCull += fcn::CullCost(counts, weights);
            row.netRay += fcn::RayCost(sweep.overhead[c], weights);
            row.netCull += fcn::CullCost(sweep.overhead[c], weights);
        }
        row.netRay += row.grossRay;
        row.netCull += row.grossCull;
        row.pickNodes = pickNodes / static_cast<double>(cells);
        for (const std::int32_t depth : used) row.storedNodes += ladder.bvhNodes[static_cast<std::size_t>(depth)];
        row.wholeNodes = ladder.bvhNodes[levels];
        row.forced = ladder.forcedNodes;
        row.refused = ladder.refusedNodes;
        row.mismatches = sweep.rayHitMismatches;
        const CellCounts whole = fcn::CountWholeView(ladder.trees[levels], data.Tris(), data.boxes, frame.full, rays, scratch);
        row.wholeRay = fcn::RayCost(whole, weights);
        row.wholeCull = fcn::CullCost(whole, weights);
        const CellCounts sah = fcn::CountWholeView(ladder.trees[0], data.Tris(), data.boxes, frame.full, rays, scratch);
        row.sahRay = fcn::RayCost(sah, weights);
        row.sahCull = fcn::CullCost(sah, weights);
    });

    std::uint64_t mismatches = 0;
    const int rc = WriteText(outPath, [&](std::FILE* f) {
        std::fprintf(f, "view,net_ray,gross_ray,net_cull,gross_cull,whole_ray,whole_cull,sah_ray,sah_cull,pick_bvh_nodes,whole_bvh_nodes,stored_bvh_nodes,forced,refused\n");
        for (std::size_t i = 0; i < views.size(); ++i) {
            const ScoreRow& r = out[i];
            mismatches += r.mismatches;
            std::fprintf(f, "%u,%.3f,%.3f,%.3f,%.3f,%.3f,%.3f,%.3f,%.3f,%.3f,%zu,%zu,%u,%u\n", static_cast<unsigned>(views[i]), r.netRay, r.grossRay, r.netCull,
                         r.grossCull, r.wholeRay, r.wholeCull, r.sahRay, r.sahCull, r.pickNodes, r.wholeNodes, r.storedNodes,
                         static_cast<unsigned>(r.forced), static_cast<unsigned>(r.refused));
        }
    });
    if (rc != 0) return rc;
    std::printf("views=%zu hit_mismatches=%llu\n", views.size(), static_cast<unsigned long long>(mismatches));
    return mismatches == 0u ? 0 : 1;
}

int RunParity(const Dataset& data, const std::string& rowsPath, const std::string& viewsPath, const std::string& configName, std::uint32_t levels,
              std::uint32_t maxViews, std::uint32_t samples) {
    TreeRows rows;
    std::vector<std::uint32_t> views;
    if (!LoadRows(rowsPath, data.poses.size(), rows) || !ReadViews(viewsPath, data.poses.size(), views)) return 2;
    const CellConfig config = MakeConfig(configName, data);
    fcn::LadderParity total;
    std::uint32_t done = 0;
    for (const std::uint32_t view : views) {
        if (done >= maxViews) break;
        ++done;
        const Camera3D& camera = data.poses[view].camera;
        BuildArena arena;
        arena.Reserve(static_cast<std::uint32_t>(data.Tris().size()));
        const fcn::TreeLadder ladder = LadderOf(data, rows, view, levels, arena);
        const std::vector<Ray> rays = RayGrid(camera, data.prov);
        fcn::SweepScratch scratch;
        fcn::ReserveSweepScratch(scratch, ladder.trees, data.boxes.size(), config.layout->CellCount());
        LayoutFrame frame;
        config.framer->MakeFrame(camera, frame);
        const auto stride = static_cast<std::uint32_t>(std::max<std::size_t>(rays.size() / std::max<std::uint32_t>(samples, 1u), 1u));
        for (const CountedTree& tree : ladder.trees) {
            const fcn::LadderParity one = fcn::CheckLadderTree(tree, *config.layout, frame, data.Tris(), data.boxes, rays, stride, scratch);
            total.rays += one.rays;
            total.hits += one.hits;
            total.rayMismatches += one.rayMismatches;
            total.segmentMismatches += one.segmentMismatches;
            total.cullQueries += one.cullQueries;
            total.cullMismatches += one.cullMismatches;
        }
    }
    std::printf("parity views=%u rays=%llu hits=%llu ray_mismatches=%llu segment_mismatches=%llu cull_queries=%llu cull_mismatches=%llu\n",
                static_cast<unsigned>(done), static_cast<unsigned long long>(total.rays), static_cast<unsigned long long>(total.hits),
                static_cast<unsigned long long>(total.rayMismatches), static_cast<unsigned long long>(total.segmentMismatches),
                static_cast<unsigned long long>(total.cullQueries), static_cast<unsigned long long>(total.cullMismatches));
    return total.rayMismatches + total.segmentMismatches + total.cullMismatches == 0u ? 0 : 1;
}

[[nodiscard]] bool ParseU32(const char* text, std::uint32_t& out) {
    if (text == nullptr || *text == '\0' || *text == '-') return false;
    char* end = nullptr;
    const unsigned long v = std::strtoul(text, &end, 10);
    if (end == text || *end != '\0' || v > 0xFFFFFFFFul) return false;
    out = static_cast<std::uint32_t>(v);
    return true;
}

} // namespace

int main(int argc, char** argv) {
    if (argc < 2) {
        Usage();
        return 3;
    }
    const std::string mode = argv[1];
    std::string dataset, rowsPath, viewsPath, configsPath, configName, outDir, picksPath, outPath;
    std::uint32_t levels = 0;
    std::uint32_t threads = std::max(1u, std::thread::hardware_concurrency());
    std::uint32_t maxViews = 8;
    std::uint32_t samples = 1024;
    for (int i = 2; i < argc; ++i) {
        const std::string arg = argv[i];
        const char* value = (i + 1 < argc) ? argv[i + 1] : nullptr;
        if (value == nullptr) {
            Usage();
            return 3;
        }
        ++i;
        bool ok = true;
        if (arg == "--dataset") dataset = value;
        else if (arg == "--rows") rowsPath = value;
        else if (arg == "--views") viewsPath = value;
        else if (arg == "--configs") configsPath = value;
        else if (arg == "--config") configName = value;
        else if (arg == "--out-dir") outDir = value;
        else if (arg == "--picks") picksPath = value;
        else if (arg == "--out") outPath = value;
        else if (arg == "--levels") ok = ParseU32(value, levels) && levels >= 1u && levels <= x39::kMaxLevels;
        else if (arg == "--threads") ok = ParseU32(value, threads) && threads >= 1u;
        else if (arg == "--max-views") ok = ParseU32(value, maxViews) && maxViews >= 1u;
        else if (arg == "--samples") ok = ParseU32(value, samples) && samples >= 1u;
        else ok = false;
        if (!ok) {
            std::fprintf(stderr, "%s: bad argument %s %s\n", kTool, arg.c_str(), value);
            Usage();
            return 3;
        }
    }
    const bool common = !dataset.empty() && !rowsPath.empty() && !viewsPath.empty() && levels >= 1u;
    const bool usageOk = common && ((mode == "sweep" && !configsPath.empty() && !outDir.empty()) ||
                                    (mode == "score" && !configName.empty() && !picksPath.empty() && !outPath.empty()) ||
                                    (mode == "parity" && !configName.empty()));
    if (!usageOk) {
        Usage();
        return 3;
    }

    try {
        Dataset data;
        if (!LoadDataset(dataset, data)) return 2;
        if (mode == "sweep") return RunSweep(data, rowsPath, viewsPath, configsPath, outDir, levels, threads);
        if (mode == "score") return RunScore(data, rowsPath, viewsPath, configName, picksPath, outPath, levels, threads);
        return RunParity(data, rowsPath, viewsPath, configName, levels, maxViews, samples);
    } catch (const std::exception& e) {
        std::fprintf(stderr, "%s: EXCEPTION: %s\n", kTool, e.what());
        return 1;
    }
}
