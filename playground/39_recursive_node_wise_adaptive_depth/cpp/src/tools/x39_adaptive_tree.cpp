// x39_adaptive_tree: the geometry half of playground idea 39. Python owns the models, this
// tool owns every plane and every measured cost, on trees of up to four split levels.
//
//   x39_adaptive_tree label    --dataset P.nospds --out L.csv [--levels 4] [--threads N]
//   x39_adaptive_tree features --dataset P.nospds --rows R.csv --views V.txt --out N.bin [--threads N]
//   x39_adaptive_tree collapse --dataset P.nospds --rows R.csv --masks M.txt --out C.csv [--threads N]
//   x39_adaptive_tree score    --dataset P.nospds --rows R.csv --out S.csv [--threads N]
//   x39_adaptive_tree parity   --dataset P.nospds --rows R.csv [--max-views 8] [--samples 1024]
//
// label     Greedy axis trees (predictions CSV v1, mode=tree, heap nodes 0..14) on the
//           dataset's own poses.
// features  Walks every view in V.txt through its rows and writes one record per node.
//           NodeRecord below is mirrored by scripts/tree_tool.py NODE_RECORD.
// collapse  The stop labels: per view of R.csv and per heap mask in M.txt (one per line),
//           the whole view traced with every node outside the mask left to SAH. Writes
//           view,mask,cost. Per-node costs are never summed. A refused node is an error.
// score     Builds and traces each view of R.csv as nosp_pred_eval tree mode does (the same
//           OptimalSliceEvaluator::ScoreTree). Writes view,cost,forced,refused,bvh_nodes.
// parity    Each view's built tree against a loop over all triangles, on a ray sample.
//
// Exit codes: 0 ok, 1 parity mismatch or write failure, 2 unreadable input, 3 usage.

#include "nosp/camera/ViewpointMetricProfiler.hpp"
#include "nosp/render/MeshAsset.hpp"
#include "nosp/spatial/DatasetProvenance.hpp"
#include "nosp/spatial/DatasetSchema.hpp"
#include "nosp/spatial/OptimalSliceEvaluator.hpp"
#include "nosp/spatial/SplitFamily.hpp"
#include "nosp/x39/DeepTree.hpp"

#include <algorithm>
#include <atomic>
#include <cstdio>
#include <cstdlib>
#include <exception>
#include <fstream>
#include <map>
#include <mutex>
#include <stdexcept>
#include <string>
#include <thread>
#include <vector>

namespace {

using namespace nosp;

constexpr char kMagic[8] = { 'N', 'O', 'S', 'P', 'X', '3', '9', 'N' };
constexpr std::uint32_t kVersion = 1;

/// One node on disk: little-endian, no padding. Header: magic[8], version u32, recordSize u32, count u64.
struct NodeRecord {
    std::uint32_t view;
    std::uint32_t slot;
    std::int32_t parentRow;
    std::uint32_t depth;
    std::uint32_t triCount;
    std::uint32_t rayCount;
    std::uint32_t refused;
    std::uint32_t reserved;
    float features[neural::kNodeFeatureCount];
    float camera[neural::kCameraFeatureCount];
};
static_assert(sizeof(NodeRecord) == 176, "NODE_RECORD in scripts/tree_tool.py mirrors this layout");

void Usage() {
    std::fprintf(stderr,
                 "usage: x39_adaptive_tree label    --dataset P.nospds --out L.csv [--levels 4] [--threads N]\n"
                 "       x39_adaptive_tree features --dataset P.nospds --rows R.csv --views V.txt --out N.bin [--threads N]\n"
                 "       x39_adaptive_tree collapse --dataset P.nospds --rows R.csv --masks M.txt --out C.csv [--threads N]\n"
                 "       x39_adaptive_tree score    --dataset P.nospds --rows R.csv --out S.csv [--threads N]\n"
                 "       x39_adaptive_tree parity   --dataset P.nospds --rows R.csv [--max-views 8] [--samples 1024]\n");
}

/// The dataset's poses, mesh and evaluator settings, as nosp_pred_eval loads them.
struct Dataset {
    spatial::DatasetHeader header{};
    std::vector<spatial::DatasetRecord> records;
    spatial::DatasetProvenance prov;
    std::vector<camera::OrbitPose> poses;
    render::MeshLoadResult mesh;

    [[nodiscard]] std::span<const spatial::Triangle> Tris() const noexcept { return mesh.mesh.triangles; }

    /// LoadLabelContext's settings, so a cost here is nosp_pred_eval's cost.
    [[nodiscard]] spatial::EvaluatorConfig Evaluator() const {
        spatial::EvaluatorConfig cfg;
        cfg.stepCount = prov.gridSteps;
        cfg.rayGridResolution = prov.rayGrid;
        cfg.aspectRatio = prov.aspectRatio;
        cfg.minTriangleRatio = prov.minTriangleRatio;
        cfg.ct = prov.ct;
        cfg.ci = prov.ci;
        return cfg;
    }
};

[[nodiscard]] bool LoadDataset(const std::string& path, Dataset& out) {
    std::string err;
    if (!spatial::DatasetFile::Read(path, out.header, out.records, &err) ||
        !spatial::ReadProvenance(spatial::ProvenancePathFor(path), out.prov, &err) ||
        !spatial::RegenerateCollectorPoses(out.prov, out.poses, err)) {
        std::fprintf(stderr, "x39_adaptive_tree: %s: %s\n", path.c_str(), err.c_str());
        return false;
    }
    if (out.poses.size() != out.records.size()) {
        std::fprintf(stderr, "x39_adaptive_tree: regenerated %zu poses for %zu records\n", out.poses.size(), out.records.size());
        return false;
    }
    std::string sha;
    if (out.prov.meshPath.empty() || !spatial::ComputeFileSha256Hex(out.prov.meshPath, sha, &err) || sha != out.prov.meshSha256) {
        std::fprintf(stderr, "x39_adaptive_tree: mesh '%s' missing or not the collected bytes\n", out.prov.meshPath.c_str());
        return false;
    }
    out.mesh = render::LoadObjMesh(out.prov.meshPath);
    if (!out.mesh.ok || out.mesh.mesh.triangles.size() != out.prov.triangleCount) {
        std::fprintf(stderr, "x39_adaptive_tree: cannot load the %u triangles of %s\n", static_cast<unsigned>(out.prov.triangleCount),
                     out.prov.meshPath.c_str());
        return false;
    }
    return true;
}

/// Runs fn(i) for i in [0, count) on `threads` workers. Each result goes in its own slot,
/// so the output never depends on the thread count. Rethrows the first failure.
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

using TreeRows = std::map<std::uint32_t, x39::DeepNodes>;

/// Rows by view, with the structural refusals of EvaluateTreePredictions on the deeper table.
[[nodiscard]] bool LoadRows(const std::string& path, std::size_t viewCount, TreeRows& out) {
    spatial::PredictionsCsv csv;
    std::string err;
    if (!spatial::ReadPredictionsCsvV1(path, csv, err)) {
        std::fprintf(stderr, "x39_adaptive_tree: %s\n", err.c_str());
        return false;
    }
    if (csv.mode != spatial::PredictionMode::Tree) {
        std::fprintf(stderr, "x39_adaptive_tree: %s is not a mode=tree CSV\n", path.c_str());
        return false;
    }
    for (const spatial::TreePrediction& t : csv.treeRows) {
        if (t.viewId >= viewCount || t.node >= x39::kDeepNodes || !spatial::MakeSplitFamilyById(t.familyId)) {
            std::fprintf(stderr, "x39_adaptive_tree: bad row: view %u node %u family %u\n", static_cast<unsigned>(t.viewId),
                         static_cast<unsigned>(t.node), static_cast<unsigned>(t.familyId));
            return false;
        }
        spatial::FamilyTreeNode& node = out[t.viewId][t.node];
        if (node.present) {
            std::fprintf(stderr, "x39_adaptive_tree: duplicate row: view %u node %u\n", static_cast<unsigned>(t.viewId),
                         static_cast<unsigned>(t.node));
            return false;
        }
        node = spatial::FamilyTreeNode{ true, t.familyId, t.params };
    }
    for (const auto& [view, nodes] : out) {
        for (std::uint32_t n = 1; n < x39::kDeepNodes; ++n) {
            if (nodes[n].present && !nodes[(n - 1u) / 2u].present) {
                std::fprintf(stderr, "x39_adaptive_tree: view %u node %u has no parent row\n", static_cast<unsigned>(view),
                             static_cast<unsigned>(n));
                return false;
            }
        }
    }
    return true;
}

/// One unsigned number per line, each below `limit`.
[[nodiscard]] bool ReadNumbers(const std::string& path, std::size_t limit, std::vector<std::uint32_t>& out) {
    std::ifstream in(path);
    if (!in) {
        std::fprintf(stderr, "x39_adaptive_tree: cannot read %s\n", path.c_str());
        return false;
    }
    unsigned long v = 0;
    while (in >> v) {
        if (v >= limit) {
            std::fprintf(stderr, "x39_adaptive_tree: %s holds %lu, which is not below %zu\n", path.c_str(), v, limit);
            return false;
        }
        out.push_back(static_cast<std::uint32_t>(v));
    }
    if (!in.eof()) {
        std::fprintf(stderr, "x39_adaptive_tree: %s holds a non-numeric line\n", path.c_str());
        return false;
    }
    return true;
}

[[nodiscard]] std::vector<Ray> RayGrid(const Camera3D& camera, const spatial::DatasetProvenance& prov) {
    std::vector<Ray> rays;
    rays.reserve(std::size_t(prov.rayGrid) * prov.rayGrid);
    camera::ViewpointMetricProfiler::GenerateRayGrid(camera, prov.rayGrid, prov.aspectRatio, rays, 0);
    return rays;
}

[[nodiscard]] std::vector<std::uint32_t> ViewsOf(const TreeRows& rows) {
    std::vector<std::uint32_t> views;
    views.reserve(rows.size());
    for (const auto& [view, nodes] : rows) {
        (void)nodes;
        views.push_back(view);
    }
    return views;
}

/// Writes through `body(FILE*)`, closing the file and reporting any write failure.
template <typename Fn>
[[nodiscard]] int WriteText(const std::string& path, const Fn& body) {
    std::FILE* f = std::fopen(path.c_str(), "w");
    if (f == nullptr) {
        std::fprintf(stderr, "x39_adaptive_tree: cannot write %s\n", path.c_str());
        return 1;
    }
    body(f);
    const bool ok = std::ferror(f) == 0;
    if (std::fclose(f) != 0 || !ok) {
        std::fprintf(stderr, "x39_adaptive_tree: write failed: %s\n", path.c_str());
        return 1;
    }
    return 0;
}

int RunLabel(const Dataset& data, const std::string& outPath, std::uint32_t levels, std::uint32_t threads) {
    // The settings nosp_hier_datagen gives its labeler, read from the dataset's provenance.
    spatial::HierarchicalLabelerConfig cfg{};
    cfg.evaluator.rayGridResolution = data.prov.rayGrid;
    cfg.evaluator.aspectRatio = data.prov.aspectRatio;
    cfg.evaluator.ct = data.prov.ct;
    cfg.evaluator.ci = data.prov.ci;

    const BoundingBox bounds = spatial::OptimalSliceEvaluator::ComputeSceneBounds(data.Tris());
    std::vector<x39::DeepNodes> trees(data.poses.size());
    ForEachView(trees.size(), threads, [&](std::size_t v) {
        const std::vector<Ray> rays = RayGrid(data.poses[v].camera, data.prov);
        trees[v] = x39::LabelDeepAxisTree(data.Tris(), data.poses[v].camera, bounds, rays, levels, cfg);
    });

    std::uint64_t splits = 0;
    const int rc = WriteText(outPath, [&](std::FILE* f) {
        // CSV v1's header. The fingerprints are for nosp_pred_eval, which never reads this file.
        std::fprintf(f, "# nosp_predictions v1\n# mode=tree\n# train_dataset_sha256=label\n# eval_dataset_sha256=label\n# model_sha256=label\n");
        for (std::size_t v = 0; v < trees.size(); ++v) {
            for (std::uint32_t n = 0; n < x39::kDeepNodes; ++n) {
                const spatial::FamilyTreeNode& node = trees[v][n];
                if (!node.present) continue;
                ++splits;
                std::fprintf(f, "%zu,%u,%u,%.9g,%.9g,0,0\n", v, static_cast<unsigned>(n), static_cast<unsigned>(node.familyId),
                             double(node.params[0]), double(node.params[1]));
            }
        }
    });
    if (rc == 0) {
        std::printf("views=%zu splits=%llu levels=%u\n", trees.size(), static_cast<unsigned long long>(splits),
                    static_cast<unsigned>(levels));
    }
    return rc;
}

int RunFeatures(const Dataset& data, const std::string& rowsPath, const std::string& viewsPath, const std::string& outPath,
                std::uint32_t threads) {
    TreeRows rows;
    std::vector<std::uint32_t> viewIds;
    if (!LoadRows(rowsPath, data.poses.size(), rows) || !ReadNumbers(viewsPath, data.poses.size(), viewIds)) return 2;
    for (const std::uint32_t view : ViewsOf(rows)) {
        if (std::find(viewIds.begin(), viewIds.end(), view) == viewIds.end()) {
            std::fprintf(stderr, "x39_adaptive_tree: rows for view %u, which is not in %s\n", static_cast<unsigned>(view),
                         viewsPath.c_str());
            return 2;
        }
    }

    const x38::SceneFrame frame(data.Tris());
    const x39::DeepNodes noRows{};
    std::vector<std::vector<x38::WalkNode>> walks(viewIds.size());
    ForEachView(viewIds.size(), threads, [&](std::size_t i) {
        const std::uint32_t view = viewIds[i];
        const auto found = rows.find(view);
        const std::vector<Ray> rays = RayGrid(data.poses[view].camera, data.prov);
        walks[i] = x39::WalkDeepTree(frame, data.poses[view].camera, rays, x39::DeepSpan(found != rows.end() ? found->second : noRows),
                                     data.prov.minTriangleRatio);
    });

    std::vector<NodeRecord> records;
    for (std::size_t i = 0; i < walks.size(); ++i) {
        for (const x38::WalkNode& n : walks[i]) {
            NodeRecord rec{};
            rec.view = viewIds[i];
            rec.slot = n.slot;
            rec.parentRow = n.parentRow;
            rec.depth = n.depth;
            rec.triCount = n.triCount;
            rec.rayCount = n.rayCount;
            rec.refused = n.refused ? 1u : 0u;
            std::copy(n.features.begin(), n.features.end(), rec.features);
            std::copy(n.camera.begin(), n.camera.end(), rec.camera);
            records.push_back(rec);
        }
    }

    std::ofstream out(outPath, std::ios::binary);
    const std::uint32_t recordSize = sizeof(NodeRecord);
    const std::uint64_t count = records.size();
    out.write(kMagic, sizeof(kMagic));
    out.write(reinterpret_cast<const char*>(&kVersion), sizeof(kVersion));
    out.write(reinterpret_cast<const char*>(&recordSize), sizeof(recordSize));
    out.write(reinterpret_cast<const char*>(&count), sizeof(count));
    if (!records.empty()) {
        out.write(reinterpret_cast<const char*>(records.data()), static_cast<std::streamsize>(records.size() * sizeof(NodeRecord)));
    }
    if (!out) {
        std::fprintf(stderr, "x39_adaptive_tree: cannot write %s\n", outPath.c_str());
        return 1;
    }
    std::printf("views=%zu nodes=%llu\n", viewIds.size(), static_cast<unsigned long long>(count));
    return 0;
}

int RunCollapse(const Dataset& data, const std::string& rowsPath, const std::string& masksPath, const std::string& outPath,
                std::uint32_t threads) {
    TreeRows rows;
    std::vector<std::uint32_t> masks;
    if (!LoadRows(rowsPath, data.poses.size(), rows) || !ReadNumbers(masksPath, std::size_t(1) << x39::kDeepNodes, masks)) return 2;
    if (masks.empty()) {
        std::fprintf(stderr, "x39_adaptive_tree: %s holds no mask\n", masksPath.c_str());
        return 2;
    }
    const std::vector<std::uint32_t> views = ViewsOf(rows);
    const spatial::EvaluatorConfig cfg = data.Evaluator();
    std::vector<std::vector<float>> costs(views.size());
    ForEachView(views.size(), threads, [&](std::size_t i) {
        const std::uint32_t view = views[i];
        const Camera3D& camera = data.poses[view].camera;
        const x39::DeepNodes& nodes = rows.at(view);
        const x39::ResolvedDeepTree tree = x39::ResolveDeepTree(data.Tris(), camera, x39::DeepSpan(nodes), data.prov.minTriangleRatio);
        if (tree.refusedNodes != 0u) {
            throw std::runtime_error("view " + std::to_string(view) + ": the label tree has a refused split");
        }
        const std::uint32_t present = x39::PresentMask(x39::DeepSpan(nodes));
        const std::vector<Ray> rays = RayGrid(camera, data.prov);
        std::vector<spatial::RayHit> hits(rays.size());
        spatial::BuildArena arena;
        arena.Reserve(static_cast<std::uint32_t>(data.Tris().size()));
        // Masks that only differ on nodes this view's tree does not have are one tree.
        std::map<std::uint32_t, float> traced;
        costs[i].reserve(masks.size());
        for (const std::uint32_t mask : masks) {
            const std::uint32_t kept = mask & present;
            auto found = traced.find(kept);
            if (found == traced.end()) {
                const x39::PlaneTable builder = x39::MaskedBuilder(tree, kept);
                hits.assign(rays.size(), spatial::RayHit{});
                found = traced.emplace(kept, spatial::OptimalSliceEvaluator::ScoreTree(data.Tris(), builder, rays, hits, arena, cfg)).first;
            }
            costs[i].push_back(found->second);
        }
    });

    const int rc = WriteText(outPath, [&](std::FILE* f) {
        std::fprintf(f, "view,mask,cost\n");
        for (std::size_t i = 0; i < views.size(); ++i) {
            for (std::size_t m = 0; m < masks.size(); ++m) {
                std::fprintf(f, "%u,%u,%.9g\n", static_cast<unsigned>(views[i]), static_cast<unsigned>(masks[m]), double(costs[i][m]));
            }
        }
    });
    if (rc == 0) std::printf("views=%zu masks=%zu\n", views.size(), masks.size());
    return rc;
}

struct ViewCost {
    float cost = 0.0f;
    std::uint32_t forced = 0;
    std::uint32_t refused = 0;
    std::size_t bvhNodes = 0;
};

int RunScore(const Dataset& data, const std::string& rowsPath, const std::string& outPath, std::uint32_t threads) {
    TreeRows rows;
    if (!LoadRows(rowsPath, data.poses.size(), rows)) return 2;
    const std::vector<std::uint32_t> views = ViewsOf(rows);
    const spatial::EvaluatorConfig cfg = data.Evaluator();
    std::vector<ViewCost> out(views.size());
    ForEachView(views.size(), threads, [&](std::size_t i) {
        const std::uint32_t view = views[i];
        const Camera3D& camera = data.poses[view].camera;
        const x39::ResolvedDeepTree tree = x39::ResolveDeepTree(data.Tris(), camera, x39::DeepSpan(rows.at(view)), data.prov.minTriangleRatio);
        const std::vector<Ray> rays = RayGrid(camera, data.prov);
        std::vector<spatial::RayHit> hits(rays.size());
        spatial::BuildArena arena;
        arena.Reserve(static_cast<std::uint32_t>(data.Tris().size()));
        out[i].cost = spatial::OptimalSliceEvaluator::ScoreTree(data.Tris(), tree.builder, rays, hits, arena, cfg);
        out[i].forced = tree.forcedNodes;
        out[i].refused = tree.refusedNodes;
        // Built again for its size alone: ScoreTree keeps the BVH to itself.
        spatial::BuildConfig build = cfg.buildConfig;
        build.minTriangleRatio = cfg.minTriangleRatio;
        out[i].bvhNodes = spatial::SplitConstrainedBuilder::BuildWithSplitTree(data.Tris(), tree.builder, build, arena).nodes.size();
    });

    const int rc = WriteText(outPath, [&](std::FILE* f) {
        std::fprintf(f, "view,cost,forced,refused,bvh_nodes\n");
        for (std::size_t i = 0; i < views.size(); ++i) {
            std::fprintf(f, "%u,%.9g,%u,%u,%zu\n", static_cast<unsigned>(views[i]), double(out[i].cost),
                         static_cast<unsigned>(out[i].forced), static_cast<unsigned>(out[i].refused), out[i].bvhNodes);
        }
    });
    if (rc == 0) std::printf("views=%zu\n", views.size());
    return rc;
}

int RunParity(const Dataset& data, const std::string& rowsPath, std::uint32_t maxViews, std::uint32_t samples) {
    TreeRows rows;
    if (!LoadRows(rowsPath, data.poses.size(), rows)) return 2;
    if (rows.empty()) {
        std::fprintf(stderr, "x39_adaptive_tree: %s holds no rows, so there is no tree to check\n", rowsPath.c_str());
        return 2;
    }
    spatial::BuildConfig build{};
    build.minTriangleRatio = data.prov.minTriangleRatio;
    spatial::BuildArena arena;
    arena.Reserve(static_cast<std::uint32_t>(data.Tris().size()));

    x38::TraceParity total;
    std::uint32_t views = 0;
    std::uint32_t forced = 0;
    for (const auto& [view, nodes] : rows) {
        if (views >= maxViews) break;
        ++views;
        const std::vector<Ray> rays = RayGrid(data.poses[view].camera, data.prov);
        const x39::ResolvedDeepTree tree = x39::ResolveDeepTree(data.Tris(), data.poses[view].camera, x39::DeepSpan(nodes), data.prov.minTriangleRatio);
        forced += tree.forcedNodes;
        const auto stride = static_cast<std::uint32_t>(std::max<std::size_t>(rays.size() / std::max<std::uint32_t>(samples, 1u), 1u));
        const x38::TraceParity one = x38::CheckTraceParity(data.Tris(), tree.builder, rays, stride, build, arena);
        total.rays += one.rays;
        total.hits += one.hits;
        total.mismatches += one.mismatches;
    }
    std::printf("parity views=%u forcedNodes=%u rays=%llu hits=%llu mismatches=%llu\n", static_cast<unsigned>(views),
                static_cast<unsigned>(forced), static_cast<unsigned long long>(total.rays),
                static_cast<unsigned long long>(total.hits), static_cast<unsigned long long>(total.mismatches));
    return total.mismatches == 0u ? 0 : 1;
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
    std::string dataset, outPath, rowsPath, viewsPath, masksPath;
    std::uint32_t levels = x39::kMaxLevels;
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
        else if (arg == "--out") outPath = value;
        else if (arg == "--rows") rowsPath = value;
        else if (arg == "--views") viewsPath = value;
        else if (arg == "--masks") masksPath = value;
        else if (arg == "--levels") ok = ParseU32(value, levels) && levels >= 1u && levels <= x39::kMaxLevels;
        else if (arg == "--threads") ok = ParseU32(value, threads) && threads >= 1u;
        else if (arg == "--max-views") ok = ParseU32(value, maxViews) && maxViews >= 1u;
        else if (arg == "--samples") ok = ParseU32(value, samples) && samples >= 1u;
        else ok = false;
        if (!ok) {
            std::fprintf(stderr, "x39_adaptive_tree: bad argument %s %s\n", arg.c_str(), value);
            Usage();
            return 3;
        }
    }

    const bool usageOk = !dataset.empty() &&
                         ((mode == "label" && !outPath.empty()) ||
                          (mode == "features" && !rowsPath.empty() && !viewsPath.empty() && !outPath.empty()) ||
                          (mode == "collapse" && !rowsPath.empty() && !masksPath.empty() && !outPath.empty()) ||
                          (mode == "score" && !rowsPath.empty() && !outPath.empty()) ||
                          (mode == "parity" && !rowsPath.empty()));
    if (!usageOk) {
        Usage();
        return 3;
    }

    try {
        Dataset data;
        if (!LoadDataset(dataset, data)) return 2;
        if (mode == "label") return RunLabel(data, outPath, levels, threads);
        if (mode == "features") return RunFeatures(data, rowsPath, viewsPath, outPath, threads);
        if (mode == "collapse") return RunCollapse(data, rowsPath, masksPath, outPath, threads);
        if (mode == "score") return RunScore(data, rowsPath, outPath, threads);
        return RunParity(data, rowsPath, maxViews, samples);
    } catch (const std::exception& e) {
        std::fprintf(stderr, "x39_adaptive_tree: EXCEPTION: %s\n", e.what());
        return 1;
    }
}
