// x41_memory_tree: the geometry half of playground idea 41. Python owns the models, this tool
// owns every plane, every label on a predicted node and every measured node cost.
//
//   x41_memory_tree walk --dataset P.nospds --rows R.csv --views V.txt --out N.bin
//                        [--label-depth D] [--measure-depth D] [--threads N]
//
// walk  Walks every view in V.txt (one view id per line) through its rows in R.csv (predictions
//       CSV v1, mode=tree; a view without rows is just its root) and writes one record per node:
//       x38::WalkTree's record, so the frozen 24 + 12 lanes, plus the annotations below.
//       NodeRecord is mirrored by scripts/memory_tool.py NODE_RECORD.
//         --label-depth D    the labeler's one-level answer on each rowless node at depth D
//         --measure-depth D  the applied split's cost and the labeler's split's cost, each
//                            traced on the node's own rays, for each node at depth D
//       Neither is deployable. Labels are training targets; only the upper-bound arm reads costs.
//
// Exit codes: 0 ok, 1 write failure or a walk disagreement, 2 unreadable input, 3 usage.

#include "nosp/camera/ViewpointMetricProfiler.hpp"
#include "nosp/render/MeshAsset.hpp"
#include "nosp/spatial/DatasetProvenance.hpp"
#include "nosp/spatial/DatasetSchema.hpp"
#include "nosp/spatial/SplitFamily.hpp"
#include "nosp/x38/TreeWalk.hpp"
#include "nosp/x41/NodeMemory.hpp"

#include <algorithm>
#include <array>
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

constexpr char kMagic[8] = { 'N', 'O', 'S', 'P', 'X', '4', '1', 'N' };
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
    std::int32_t labelAxis; ///< x41::kLabelNotAsked, x41::kLabelNoSplit, or the axis
    float labelT;
    float appliedCost;      ///< -1 when not measured
    float referenceCost;    ///< -1 when not measured
};
static_assert(sizeof(NodeRecord) == 192, "NODE_RECORD in scripts/memory_tool.py mirrors this layout");

using TreeNodes = std::array<spatial::FamilyTreeNode, spatial::kFamilyTreeInternalNodes>;
using TreeSpan = std::span<const spatial::FamilyTreeNode, spatial::kFamilyTreeInternalNodes>;
using TreeRows = std::map<std::uint32_t, TreeNodes>;

void Usage() {
    std::fprintf(stderr,
                 "usage: x41_memory_tree walk --dataset P.nospds --rows R.csv --views V.txt --out N.bin\n"
                 "                            [--label-depth D] [--measure-depth D] [--threads N]\n");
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

    /// The settings nosp_hier_datagen gives its labeler, read from the dataset's provenance.
    [[nodiscard]] spatial::HierarchicalLabelerConfig Labeler() const {
        spatial::HierarchicalLabelerConfig cfg{};
        cfg.evaluator.rayGridResolution = prov.rayGrid;
        cfg.evaluator.aspectRatio = prov.aspectRatio;
        cfg.evaluator.ct = prov.ct;
        cfg.evaluator.ci = prov.ci;
        return cfg;
    }
};

[[nodiscard]] bool LoadDataset(const std::string& path, Dataset& out) {
    std::string err;
    if (!spatial::DatasetFile::Read(path, out.header, out.records, &err) ||
        !spatial::ReadProvenance(spatial::ProvenancePathFor(path), out.prov, &err) ||
        !spatial::RegenerateCollectorPoses(out.prov, out.poses, err)) {
        std::fprintf(stderr, "x41_memory_tree: %s: %s\n", path.c_str(), err.c_str());
        return false;
    }
    if (out.poses.size() != out.records.size()) {
        std::fprintf(stderr, "x41_memory_tree: regenerated %zu poses for %zu records\n", out.poses.size(), out.records.size());
        return false;
    }
    std::string sha;
    if (out.prov.meshPath.empty() || !spatial::ComputeFileSha256Hex(out.prov.meshPath, sha, &err) || sha != out.prov.meshSha256) {
        std::fprintf(stderr, "x41_memory_tree: mesh '%s' missing or not the collected bytes\n", out.prov.meshPath.c_str());
        return false;
    }
    out.mesh = render::LoadObjMesh(out.prov.meshPath);
    if (!out.mesh.ok || out.mesh.mesh.triangles.size() != out.prov.triangleCount) {
        std::fprintf(stderr, "x41_memory_tree: cannot load the %u triangles of %s\n", static_cast<unsigned>(out.prov.triangleCount),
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

/// Rows by view, with the structural refusals of EvaluateTreePredictions.
[[nodiscard]] bool LoadRows(const std::string& path, std::size_t viewCount, TreeRows& out) {
    spatial::PredictionsCsv csv;
    std::string err;
    if (!spatial::ReadPredictionsCsvV1(path, csv, err)) {
        std::fprintf(stderr, "x41_memory_tree: %s\n", err.c_str());
        return false;
    }
    if (csv.mode != spatial::PredictionMode::Tree) {
        std::fprintf(stderr, "x41_memory_tree: %s is not a mode=tree CSV\n", path.c_str());
        return false;
    }
    for (const spatial::TreePrediction& t : csv.treeRows) {
        if (t.viewId >= viewCount || t.node >= spatial::kFamilyTreeInternalNodes || !spatial::MakeSplitFamilyById(t.familyId)) {
            std::fprintf(stderr, "x41_memory_tree: bad row: view %u node %u family %u\n", static_cast<unsigned>(t.viewId),
                         static_cast<unsigned>(t.node), static_cast<unsigned>(t.familyId));
            return false;
        }
        spatial::FamilyTreeNode& node = out[t.viewId][t.node];
        if (node.present) {
            std::fprintf(stderr, "x41_memory_tree: duplicate row: view %u node %u\n", static_cast<unsigned>(t.viewId),
                         static_cast<unsigned>(t.node));
            return false;
        }
        node = spatial::FamilyTreeNode{ true, t.familyId, t.params };
    }
    for (const auto& [view, nodes] : out) {
        for (std::uint32_t n = 1; n < spatial::kFamilyTreeInternalNodes; ++n) {
            if (nodes[n].present && !nodes[(n - 1u) / 2u].present) {
                std::fprintf(stderr, "x41_memory_tree: view %u node %u has no parent row\n", static_cast<unsigned>(view),
                             static_cast<unsigned>(n));
                return false;
            }
        }
    }
    return true;
}

/// One unsigned number per line, each below `limit`.
[[nodiscard]] bool ReadViews(const std::string& path, std::size_t limit, std::vector<std::uint32_t>& out) {
    std::ifstream in(path);
    if (!in) {
        std::fprintf(stderr, "x41_memory_tree: cannot read %s\n", path.c_str());
        return false;
    }
    unsigned long v = 0;
    while (in >> v) {
        if (v >= limit) {
            std::fprintf(stderr, "x41_memory_tree: %s holds %lu, which is not below %zu\n", path.c_str(), v, limit);
            return false;
        }
        out.push_back(static_cast<std::uint32_t>(v));
    }
    if (!in.eof()) {
        std::fprintf(stderr, "x41_memory_tree: %s holds a non-numeric line\n", path.c_str());
        return false;
    }
    return true;
}

int RunWalk(const Dataset& data, const std::string& rowsPath, const std::string& viewsPath, const std::string& outPath,
            const x41::AnnotateRequest& request, std::uint32_t threads) {
    TreeRows rows;
    std::vector<std::uint32_t> viewIds;
    if (!LoadRows(rowsPath, data.poses.size(), rows) || !ReadViews(viewsPath, data.poses.size(), viewIds)) return 2;
    for (const auto& [view, nodes] : rows) {
        (void)nodes;
        if (std::find(viewIds.begin(), viewIds.end(), view) == viewIds.end()) {
            std::fprintf(stderr, "x41_memory_tree: rows for view %u, which is not in %s\n", static_cast<unsigned>(view), viewsPath.c_str());
            return 2;
        }
    }

    const x38::SceneFrame frame(data.Tris());
    const spatial::EvaluatorConfig evaluator = data.Evaluator();
    const spatial::HierarchicalLabelerConfig labeler = data.Labeler();
    const TreeNodes noRows{};
    std::vector<std::vector<NodeRecord>> perView(viewIds.size());
    ForEachView(viewIds.size(), threads, [&](std::size_t i) {
        const std::uint32_t view = viewIds[i];
        const auto found = rows.find(view);
        const TreeSpan nodes(found != rows.end() ? found->second : noRows);
        const Camera3D& camera = data.poses[view].camera;
        std::vector<Ray> rays;
        rays.reserve(std::size_t(data.prov.rayGrid) * data.prov.rayGrid);
        camera::ViewpointMetricProfiler::GenerateRayGrid(camera, data.prov.rayGrid, data.prov.aspectRatio, rays, 0);
        const std::vector<x38::WalkNode> walk = x38::WalkTree(frame, camera, rays, nodes, data.prov.minTriangleRatio);
        const x41::Annotations notes =
            x41::AnnotateTree(data.Tris(), camera, rays, nodes, data.prov.minTriangleRatio, labeler, evaluator, request);
        perView[i].reserve(walk.size());
        for (const x38::WalkNode& n : walk) {
            const x41::NodeAnnotation& note = notes.at(n.slot);
            if (!note.reached || note.triCount != n.triCount || note.rayCount != n.rayCount || note.refused != n.refused) {
                throw std::runtime_error("view " + std::to_string(view) + " node " + std::to_string(n.slot) +
                                         ": the annotation walk and x38::WalkTree disagree");
            }
            NodeRecord rec{};
            rec.view = view;
            rec.slot = n.slot;
            rec.parentRow = n.parentRow;
            rec.depth = n.depth;
            rec.triCount = n.triCount;
            rec.rayCount = n.rayCount;
            rec.refused = n.refused ? 1u : 0u;
            std::copy(n.features.begin(), n.features.end(), rec.features);
            std::copy(n.camera.begin(), n.camera.end(), rec.camera);
            rec.labelAxis = note.labelAxis;
            rec.labelT = note.labelT;
            rec.appliedCost = note.appliedCost;
            rec.referenceCost = note.referenceCost;
            perView[i].push_back(rec);
        }
    });

    std::uint64_t count = 0;
    for (const std::vector<NodeRecord>& view : perView) count += view.size();
    std::ofstream out(outPath, std::ios::binary);
    const std::uint32_t recordSize = sizeof(NodeRecord);
    out.write(kMagic, sizeof(kMagic));
    out.write(reinterpret_cast<const char*>(&kVersion), sizeof(kVersion));
    out.write(reinterpret_cast<const char*>(&recordSize), sizeof(recordSize));
    out.write(reinterpret_cast<const char*>(&count), sizeof(count));
    for (const std::vector<NodeRecord>& view : perView) {
        if (!view.empty()) out.write(reinterpret_cast<const char*>(view.data()), static_cast<std::streamsize>(view.size() * sizeof(NodeRecord)));
    }
    if (!out) {
        std::fprintf(stderr, "x41_memory_tree: cannot write %s\n", outPath.c_str());
        return 1;
    }
    std::printf("views=%zu nodes=%llu\n", viewIds.size(), static_cast<unsigned long long>(count));
    return 0;
}

[[nodiscard]] bool ParseU32(const char* text, std::uint32_t& out) {
    if (text == nullptr || *text == '\0' || *text == '-') return false;
    char* end = nullptr;
    const unsigned long v = std::strtoul(text, &end, 10);
    if (end == text || *end != '\0' || v > 0xFFFFFFFFul) return false;
    out = static_cast<std::uint32_t>(v);
    return true;
}

[[nodiscard]] bool ParseDepth(const char* text, std::int32_t& out) {
    std::uint32_t v = 0;
    if (!ParseU32(text, v) || v > 3u) return false;
    out = static_cast<std::int32_t>(v);
    return true;
}

} // namespace

int main(int argc, char** argv) {
    if (argc < 2 || std::string(argv[1]) != "walk") {
        Usage();
        return 3;
    }
    std::string dataset, outPath, rowsPath, viewsPath;
    x41::AnnotateRequest request;
    std::uint32_t threads = std::max(1u, std::thread::hardware_concurrency());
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
        else if (arg == "--label-depth") ok = ParseDepth(value, request.labelDepth);
        else if (arg == "--measure-depth") ok = ParseDepth(value, request.measureDepth);
        else if (arg == "--threads") ok = ParseU32(value, threads) && threads >= 1u;
        else ok = false;
        if (!ok) {
            std::fprintf(stderr, "x41_memory_tree: bad argument %s %s\n", arg.c_str(), value);
            Usage();
            return 3;
        }
    }
    if (dataset.empty() || rowsPath.empty() || viewsPath.empty() || outPath.empty()) {
        Usage();
        return 3;
    }

    try {
        Dataset data;
        if (!LoadDataset(dataset, data)) return 2;
        return RunWalk(data, rowsPath, viewsPath, outPath, request, threads);
    } catch (const std::exception& e) {
        std::fprintf(stderr, "x41_memory_tree: EXCEPTION: %s\n", e.what());
        return 1;
    }
}
