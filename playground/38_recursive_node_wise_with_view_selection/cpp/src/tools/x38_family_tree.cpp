// x38_family_tree: the geometry half of playground idea 38. Python owns the models, this
// tool owns every plane, so no family's plane generator is mirrored in Python.
//
//   x38_family_tree label    --dataset P.nospds --family F --out X.hier [--max-depth 3] [--threads N]
//   x38_family_tree features --dataset P.nospds --rows R.csv --views V.txt --out N.bin [--threads N]
//   x38_family_tree parity   --dataset P.nospds --rows R.csv [--max-views 8] [--samples 1024]
//
// label     Greedy trees restricted to one non-axis family, on the dataset's own poses
//           (NOSPHIE v2, readable by nosp_pred_eval --hier and nosp_hier_schema).
// features  Walks every view in V.txt (one view id per line) through its rows in R.csv
//           (predictions CSV v1, mode=tree; a view without rows is just its root) and
//           writes one record per node. NodeRecord below is mirrored by
//           scripts/family_arms.py NODE_RECORD.
// parity    Builds each view's tree as nosp_pred_eval does and compares a ray sample's
//           closest hit with a loop over all triangles. BruteForceIndex answers frustum
//           queries over boxes and has no ray API, so the oracle here is the loop.
//
// Exit codes: 0 ok, 1 parity mismatch or write failure, 2 unreadable input, 3 usage.

#include "nosp/camera/ViewpointMetricProfiler.hpp"
#include "nosp/render/MeshAsset.hpp"
#include "nosp/spatial/DatasetProvenance.hpp"
#include "nosp/spatial/DatasetSchema.hpp"
#include "nosp/spatial/HierarchicalDatasetExporter.hpp"
#include "nosp/spatial/SplitFamily.hpp"
#include "nosp/x38/FamilyLabeler.hpp"
#include "nosp/x38/TreeWalk.hpp"

#include <algorithm>
#include <array>
#include <atomic>
#include <cstdio>
#include <cstdlib>
#include <cstring>
#include <exception>
#include <fstream>
#include <map>
#include <mutex>
#include <string>
#include <thread>
#include <vector>

namespace {

using namespace nosp;

constexpr char kMagic[8] = { 'N', 'O', 'S', 'P', 'X', '3', '8', 'N' };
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
static_assert(sizeof(NodeRecord) == 176, "NODE_RECORD in scripts/family_arms.py mirrors this layout");

void Usage() {
    std::fprintf(stderr,
                 "usage: x38_family_tree label    --dataset P.nospds --family F --out X.hier [--max-depth 3] [--threads N]\n"
                 "       x38_family_tree features --dataset P.nospds --rows R.csv --views V.txt --out N.bin [--threads N]\n"
                 "       x38_family_tree parity   --dataset P.nospds --rows R.csv [--max-views 8] [--samples 1024]\n");
}

/// The dataset's poses, mesh and evaluator settings, as nosp_pred_eval loads them.
struct Dataset {
    spatial::DatasetHeader header{};
    std::vector<spatial::DatasetRecord> records;
    spatial::DatasetProvenance prov;
    std::vector<camera::OrbitPose> poses;
    render::MeshLoadResult mesh;
};

[[nodiscard]] bool LoadDataset(const std::string& path, Dataset& out) {
    std::string err;
    if (!spatial::DatasetFile::Read(path, out.header, out.records, &err) ||
        !spatial::ReadProvenance(spatial::ProvenancePathFor(path), out.prov, &err) ||
        !spatial::RegenerateCollectorPoses(out.prov, out.poses, err)) {
        std::fprintf(stderr, "x38_family_tree: %s: %s\n", path.c_str(), err.c_str());
        return false;
    }
    if (out.poses.size() != out.records.size()) {
        std::fprintf(stderr, "x38_family_tree: regenerated %zu poses for %zu records\n", out.poses.size(),
                     out.records.size());
        return false;
    }
    std::string sha;
    if (out.prov.meshPath.empty() || !spatial::ComputeFileSha256Hex(out.prov.meshPath, sha, &err) ||
        sha != out.prov.meshSha256) {
        std::fprintf(stderr, "x38_family_tree: mesh '%s' missing or not the collected bytes\n", out.prov.meshPath.c_str());
        return false;
    }
    out.mesh = render::LoadObjMesh(out.prov.meshPath);
    if (!out.mesh.ok || out.mesh.mesh.triangles.size() != out.prov.triangleCount) {
        std::fprintf(stderr, "x38_family_tree: cannot load the %u triangles of %s\n",
                     static_cast<unsigned>(out.prov.triangleCount), out.prov.meshPath.c_str());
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

using TreeNodes = std::array<spatial::FamilyTreeNode, spatial::kFamilyTreeInternalNodes>;
using TreeRows = std::map<std::uint32_t, TreeNodes>;

/// Rows by view, with the structural refusals of EvaluateTreePredictions. Fingerprints
/// are not checked here: this tool scores nothing; nosp_pred_eval does.
[[nodiscard]] bool LoadRows(const std::string& path, std::size_t viewCount, TreeRows& out) {
    spatial::PredictionsCsv csv;
    std::string err;
    if (!spatial::ReadPredictionsCsvV1(path, csv, err)) {
        std::fprintf(stderr, "x38_family_tree: %s\n", err.c_str());
        return false;
    }
    if (csv.mode != spatial::PredictionMode::Tree) {
        std::fprintf(stderr, "x38_family_tree: %s is not a mode=tree CSV\n", path.c_str());
        return false;
    }
    for (const spatial::TreePrediction& t : csv.treeRows) {
        if (t.viewId >= viewCount || t.node >= spatial::kFamilyTreeInternalNodes || !spatial::MakeSplitFamilyById(t.familyId)) {
            std::fprintf(stderr, "x38_family_tree: bad row: view %u node %u family %u\n", static_cast<unsigned>(t.viewId),
                         static_cast<unsigned>(t.node), static_cast<unsigned>(t.familyId));
            return false;
        }
        spatial::FamilyTreeNode& node = out[t.viewId][t.node];
        if (node.present) {
            std::fprintf(stderr, "x38_family_tree: duplicate row: view %u node %u\n", static_cast<unsigned>(t.viewId),
                         static_cast<unsigned>(t.node));
            return false;
        }
        node = spatial::FamilyTreeNode{ true, t.familyId, t.params };
    }
    for (const auto& [view, nodes] : out) {
        for (std::uint32_t n = 1; n < spatial::kFamilyTreeInternalNodes; ++n) {
            if (nodes[n].present && !nodes[(n - 1u) / 2u].present) {
                std::fprintf(stderr, "x38_family_tree: view %u node %u has no parent row\n", static_cast<unsigned>(view),
                             static_cast<unsigned>(n));
                return false;
            }
        }
    }
    return true;
}

[[nodiscard]] bool ReadViewList(const std::string& path, std::size_t viewCount, std::vector<std::uint32_t>& out) {
    std::ifstream in(path);
    if (!in) {
        std::fprintf(stderr, "x38_family_tree: cannot read %s\n", path.c_str());
        return false;
    }
    unsigned long v = 0;
    while (in >> v) {
        if (v >= viewCount) {
            std::fprintf(stderr, "x38_family_tree: view %lu is outside the dataset's %zu views\n", v, viewCount);
            return false;
        }
        out.push_back(static_cast<std::uint32_t>(v));
    }
    if (!in.eof()) {
        std::fprintf(stderr, "x38_family_tree: %s holds a non-numeric line\n", path.c_str());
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

int RunLabel(const Dataset& data, const std::string& family, const std::string& outPath, std::uint32_t maxDepth,
             std::uint32_t threads) {
    // The settings nosp_hier_datagen gives its labeler, read from the dataset's provenance.
    spatial::HierarchicalLabelerConfig cfg{};
    cfg.minDepth = maxDepth;
    cfg.maxDepth = maxDepth;
    cfg.evaluator.rayGridResolution = data.prov.rayGrid;
    cfg.evaluator.aspectRatio = data.prov.aspectRatio;
    cfg.evaluator.ct = data.prov.ct;
    cfg.evaluator.ci = data.prov.ci;

    const std::span<const spatial::Triangle> scene(data.mesh.mesh.triangles);
    const BoundingBox bounds = spatial::OptimalSliceEvaluator::ComputeSceneBounds(scene);
    std::vector<spatial::HierarchicalExportView> views(data.poses.size());
    ForEachView(views.size(), threads, [&](std::size_t v) {
        const std::vector<Ray> rays = RayGrid(data.poses[v].camera, data.prov);
        views[v].label = x38::LabelSingleFamily(scene, data.poses[v].camera, bounds, rays, family, cfg);
        views[v].pose = data.records[v].pose; // the dataset's own record: the pose parity is exact
    });
    std::uint64_t nodes = 0;
    for (const spatial::HierarchicalExportView& view : views) {
        if (!view.label.valid) {
            std::fprintf(stderr, "x38_family_tree: family '%s' produced an invalid label (is it a non-axis family?)\n",
                         family.c_str());
            return 3;
        }
        nodes += view.label.nodes.size();
    }
    std::string err;
    if (!spatial::HierarchicalDatasetFile::Write(outPath, views, data.prov.ct, data.prov.ci, &err,
                                                 spatial::kHierDatasetVersionV2)) {
        std::fprintf(stderr, "x38_family_tree: write failed: %s: %s\n", outPath.c_str(), err.c_str());
        return 1;
    }
    std::printf("family=%s views=%zu nodes=%llu maxDepth=%u\n", family.c_str(), views.size(),
                static_cast<unsigned long long>(nodes), static_cast<unsigned>(maxDepth));
    return 0;
}

int RunFeatures(const Dataset& data, const std::string& rowsPath, const std::string& viewsPath, const std::string& outPath,
                std::uint32_t threads) {
    TreeRows rows;
    std::vector<std::uint32_t> viewIds;
    if (!LoadRows(rowsPath, data.poses.size(), rows) || !ReadViewList(viewsPath, data.poses.size(), viewIds)) return 2;
    for (const auto& [view, nodes] : rows) {
        (void)nodes;
        if (std::find(viewIds.begin(), viewIds.end(), view) == viewIds.end()) {
            std::fprintf(stderr, "x38_family_tree: rows for view %u, which is not in %s\n", static_cast<unsigned>(view),
                         viewsPath.c_str());
            return 2;
        }
    }

    const x38::SceneFrame frame(std::span<const spatial::Triangle>(data.mesh.mesh.triangles));
    const TreeNodes noRows{};
    std::vector<std::vector<x38::WalkNode>> walks(viewIds.size());
    ForEachView(viewIds.size(), threads, [&](std::size_t i) {
        const std::uint32_t view = viewIds[i];
        const auto found = rows.find(view);
        const std::vector<Ray> rays = RayGrid(data.poses[view].camera, data.prov);
        walks[i] = x38::WalkTree(frame, data.poses[view].camera, rays,
                                 std::span<const spatial::FamilyTreeNode, spatial::kFamilyTreeInternalNodes>(
                                     found != rows.end() ? found->second : noRows),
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
        out.write(reinterpret_cast<const char*>(records.data()),
                  static_cast<std::streamsize>(records.size() * sizeof(NodeRecord)));
    }
    if (!out) {
        std::fprintf(stderr, "x38_family_tree: cannot write %s\n", outPath.c_str());
        return 1;
    }
    std::printf("views=%zu nodes=%llu\n", viewIds.size(), static_cast<unsigned long long>(count));
    return 0;
}

int RunParity(const Dataset& data, const std::string& rowsPath, std::uint32_t maxViews, std::uint32_t samples) {
    TreeRows rows;
    if (!LoadRows(rowsPath, data.poses.size(), rows)) return 2;
    if (rows.empty()) {
        std::fprintf(stderr, "x38_family_tree: %s holds no rows, so there is no tree to check\n", rowsPath.c_str());
        return 2;
    }
    spatial::BuildConfig build{};
    build.minTriangleRatio = data.prov.minTriangleRatio;
    spatial::BuildArena arena;
    const std::span<const spatial::Triangle> tris(data.mesh.mesh.triangles);
    arena.Reserve(static_cast<std::uint32_t>(tris.size()));

    x38::TraceParity total;
    std::uint32_t views = 0;
    std::uint32_t forced = 0;
    for (const auto& [view, nodes] : rows) {
        if (views >= maxViews) break;
        ++views;
        const std::vector<Ray> rays = RayGrid(data.poses[view].camera, data.prov);
        const spatial::ResolvedFamilyTree tree = spatial::ResolveFamilyTree(
            tris, data.poses[view].camera, std::span<const spatial::FamilyTreeNode, spatial::kFamilyTreeInternalNodes>(nodes),
            data.prov.minTriangleRatio);
        forced += tree.forcedNodes;
        const auto stride = static_cast<std::uint32_t>(std::max<std::size_t>(rays.size() / std::max<std::uint32_t>(samples, 1u), 1u));
        const x38::TraceParity one = x38::CheckTraceParity(tris, tree.builder, rays, stride, build, arena);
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
    std::string dataset, family, outPath, rowsPath, viewsPath;
    std::uint32_t maxDepth = 3;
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
        else if (arg == "--family") family = value;
        else if (arg == "--out") outPath = value;
        else if (arg == "--rows") rowsPath = value;
        else if (arg == "--views") viewsPath = value;
        else if (arg == "--max-depth") ok = ParseU32(value, maxDepth) && maxDepth >= 1u && maxDepth <= 3u;
        else if (arg == "--threads") ok = ParseU32(value, threads) && threads >= 1u;
        else if (arg == "--max-views") ok = ParseU32(value, maxViews) && maxViews >= 1u;
        else if (arg == "--samples") ok = ParseU32(value, samples) && samples >= 1u;
        else ok = false;
        if (!ok) {
            std::fprintf(stderr, "x38_family_tree: bad argument %s %s\n", arg.c_str(), value);
            Usage();
            return 3;
        }
    }

    const bool usageOk = !dataset.empty() &&
                         ((mode == "label" && !family.empty() && !outPath.empty()) ||
                          (mode == "features" && !rowsPath.empty() && !viewsPath.empty() && !outPath.empty()) ||
                          (mode == "parity" && !rowsPath.empty()));
    if (!usageOk) {
        Usage();
        return 3;
    }
    if (mode == "label") {
        // Refused before any work: the axis family's labels are nosp_hier_datagen's.
        const auto split = spatial::MakeSplitFamilyByName(family);
        if (!split || split->Id() == spatial::kFamilyIdAxis) {
            std::fprintf(stderr, "x38_family_tree: --family must be a non-axis split family, got '%s'\n", family.c_str());
            return 3;
        }
    }

    try {
        Dataset data;
        if (!LoadDataset(dataset, data)) return 2;
        if (mode == "label") return RunLabel(data, family, outPath, maxDepth, threads);
        if (mode == "features") return RunFeatures(data, rowsPath, viewsPath, outPath, threads);
        return RunParity(data, rowsPath, maxViews, samples);
    } catch (const std::exception& e) {
        std::fprintf(stderr, "x38_family_tree: EXCEPTION: %s\n", e.what());
        return 1;
    }
}
