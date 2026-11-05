// uev_node_sweep: the exact candidate sweep at named nodes of partial trees (playground idea 54).
// A voted tree's nodes are not label-tree nodes once a vote has left the label's path, so
// nosp_hier_datagen's file has no sweep for them.
//
//   uev_node_sweep --dataset P.nospds --rows R.csv --requests Q.txt --out O.csv [--threads N]
//
// R.csv     predictions CSV v1, mode=tree: the splits above the requested nodes.
// Q.txt     one "view slot" per line, slot the label heap index (root 0, children 2s+1 on the
//           h >= 0 side, 2s+2 on the h < 0 side). Every ancestor must have a row that splits.
// O.csv     view,slot,valid,axis,t,cost,sah_cost,tri_count,ray_count,micros, in request order.
//           valid = 0 means the labeler leaves this node a leaf, and axis is -1.
//
// The sweep is the engine's HierarchicalLabeler at one level, on the node's own triangles, tight
// box and penetrating rays, so a node gets what a label tree that reached it would give it. A
// node resolves as nosp_pred_eval's tree mode and x38_family_tree's walk resolve it. The settings
// are the ones nosp_hier_datagen gives its labeler, from the dataset's provenance.
//
// Exit codes: 0 ok, 1 write failure, 2 unreadable input, 3 usage or a node the rows cannot reach.

#include "nosp/camera/ViewpointMetricProfiler.hpp"
#include "nosp/render/MeshAsset.hpp"
#include "nosp/spatial/DatasetProvenance.hpp"
#include "nosp/spatial/DatasetSchema.hpp"
#include "nosp/spatial/HierarchicalLabeler.hpp"
#include "nosp/spatial/OptimalSliceEvaluator.hpp"
#include "nosp/spatial/PredictionEvaluator.hpp"
#include "nosp/spatial/SplitFamily.hpp"

#include <algorithm>
#include <array>
#include <atomic>
#include <cerrno>
#include <chrono>
#include <cstdint>
#include <cstdio>
#include <cstdlib>
#include <exception>
#include <fstream>
#include <map>
#include <mutex>
#include <numeric>
#include <span>
#include <stdexcept>
#include <string>
#include <thread>
#include <utility>
#include <vector>

namespace {

using namespace nosp;
using spatial::FamilyTreeNode;
using spatial::HierarchicalLabeler;
using spatial::MeshSplitter;
using spatial::Triangle;

using TreeNodes = std::array<FamilyTreeNode, spatial::kFamilyTreeInternalNodes>;

void Usage() {
    std::fprintf(stderr, "usage: uev_node_sweep --dataset P.nospds --rows R.csv --requests Q.txt --out O.csv [--threads N]\n");
}

[[nodiscard]] bool ParseU32(const char* text, std::uint32_t& out) {
    if (text == nullptr || *text == '\0' || *text == '-') return false;
    errno = 0;
    char* end = nullptr;
    const unsigned long v = std::strtoul(text, &end, 10);
    if (end == text || *end != '\0' || errno == ERANGE || v > 0xFFFFFFFFul) return false;
    out = static_cast<std::uint32_t>(v);
    return true;
}

struct Request {
    std::uint32_t view = 0;
    std::uint32_t slot = 0;
};

struct Answer {
    bool valid = false;
    int axis = -1;
    float t = 0.0f;
    float cost = 0.0f;
    float sahCost = 0.0f;
    std::uint32_t triCount = 0;
    std::uint32_t rayCount = 0;
    long long micros = 0;
};

/// Raised for a request the rows cannot reach: exit 3, because it is the caller's mistake.
class Unreachable : public std::runtime_error {
public:
    using std::runtime_error::runtime_error;
};

[[nodiscard]] bool ReadRequests(const std::string& path, std::size_t viewCount, std::vector<Request>& out) {
    std::ifstream in(path);
    if (!in) {
        std::fprintf(stderr, "uev_node_sweep: cannot read %s\n", path.c_str());
        return false;
    }
    unsigned long view = 0;
    unsigned long slot = 0;
    while (in >> view >> slot) {
        if (view >= viewCount || slot >= spatial::kFamilyTreeInternalNodes) {
            std::fprintf(stderr, "uev_node_sweep: request view %lu slot %lu is outside the %zu views or the %u heap nodes\n", view,
                         slot, viewCount, static_cast<unsigned>(spatial::kFamilyTreeInternalNodes));
            return false;
        }
        out.push_back(Request{ static_cast<std::uint32_t>(view), static_cast<std::uint32_t>(slot) });
    }
    if (!in.eof()) {
        std::fprintf(stderr, "uev_node_sweep: %s holds a non-numeric line\n", path.c_str());
        return false;
    }
    return true;
}

[[nodiscard]] bool LoadRows(const std::string& path, std::size_t viewCount, std::map<std::uint32_t, TreeNodes>& out) {
    spatial::PredictionsCsv csv;
    std::string err;
    if (!spatial::ReadPredictionsCsvV1(path, csv, err)) {
        std::fprintf(stderr, "uev_node_sweep: %s\n", err.c_str());
        return false;
    }
    if (csv.mode != spatial::PredictionMode::Tree) {
        std::fprintf(stderr, "uev_node_sweep: %s is not a mode=tree CSV\n", path.c_str());
        return false;
    }
    for (const spatial::TreePrediction& t : csv.treeRows) {
        if (t.viewId >= viewCount || t.node >= spatial::kFamilyTreeInternalNodes || !spatial::MakeSplitFamilyById(t.familyId)) {
            std::fprintf(stderr, "uev_node_sweep: bad row: view %u node %u family %u\n", static_cast<unsigned>(t.viewId),
                         static_cast<unsigned>(t.node), static_cast<unsigned>(t.familyId));
            return false;
        }
        FamilyTreeNode& node = out[t.viewId][t.node];
        if (node.present) {
            std::fprintf(stderr, "uev_node_sweep: duplicate row: view %u node %u\n", static_cast<unsigned>(t.viewId),
                         static_cast<unsigned>(t.node));
            return false;
        }
        node = FamilyTreeNode{ true, t.familyId, t.params };
    }
    return true;
}

std::vector<Ray> FilterRays(const std::vector<Ray>& rays, const BoundingBox& box) {
    const std::vector<std::uint32_t> keep = HierarchicalLabeler::FilterRaysToBox(rays, box);
    std::vector<Ray> out;
    out.reserve(keep.size());
    for (const std::uint32_t idx : keep) out.push_back(rays[idx]);
    return out;
}

/// One node's inputs, walked down from the root.
struct NodeInputs {
    std::vector<Triangle> tris;
    std::vector<Ray> rays;
    BoundingBox box{};
};

/// Applies `node`'s plane to `at` and keeps the side holding heap node `child`, exactly as
/// x38::WalkTree does it: the same plane, the same split guard, the same child order.
void Descend(const FamilyTreeNode& node, std::uint32_t child, std::uint32_t heap, const Camera3D& camera, float minTriangleRatio,
             NodeInputs& at) {
    const auto family = spatial::MakeSplitFamilyById(node.familyId);
    const spatial::PcaFrame pca = node.familyId == spatial::kFamilyIdPca ? spatial::ComputePcaFrame(at.tris) : spatial::PcaFrame{};
    const spatial::FamilyContext ctx{ camera, at.box, at.tris, &pca, minTriangleRatio };
    spatial::SplitPlane plane{};
    std::vector<std::uint32_t> order;
    std::uint32_t left = 0;
    bool resolved = family && family->PlaneFromParams(ctx, std::span<const float, 4>(node.params.data(), 4), plane);
    if (resolved) {
        order.resize(at.tris.size());
        std::iota(order.begin(), order.end(), 0u);
        MeshSplitter::ClassifyTriangles(plane, at.tris, order, left);
        const auto right = static_cast<std::uint32_t>(at.tris.size()) - left;
        resolved = left != 0u && right != 0u && MeshSplitter::ValidateSplit(left, right, minTriangleRatio) == spatial::SplitReject::None;
    }
    if (!resolved) throw Unreachable("heap node " + std::to_string(heap) + "'s row is refused, so it has no children");

    const spatial::SplitStats stats = MeshSplitter::ComputeStats(at.tris, order, left);
    const bool nearSide = child == 2u * heap + 1u;
    std::vector<Triangle> kept;
    kept.reserve(nearSide ? left : at.tris.size() - left);
    for (std::size_t i = 0; i < order.size(); ++i) {
        if ((i < left) == nearSide) kept.push_back(at.tris[order[i]]);
    }
    at.box = nearSide ? stats.leftBox : stats.rightBox;
    at.tris = std::move(kept);
    at.rays = FilterRays(at.rays, at.box);
}

[[nodiscard]] Answer SweepNode(const Request& request, std::span<const Triangle> mesh, const BoundingBox& bounds,
                               const Camera3D& camera, std::vector<Ray> rays, const TreeNodes& nodes, float minTriangleRatio,
                               const spatial::HierarchicalLabelerConfig& oneLevel) {
    if (nodes[request.slot].present) {
        throw Unreachable("slot " + std::to_string(request.slot) + " already has a row, so it has nothing to decide");
    }
    std::vector<std::uint32_t> path; // root first; the requested slot last
    for (std::uint32_t s = request.slot;; s = (s - 1u) / 2u) {
        path.insert(path.begin(), s);
        if (s == 0u) break;
    }
    NodeInputs at;
    at.tris.assign(mesh.begin(), mesh.end());
    at.rays = std::move(rays); // the labeler hands the root every ray
    at.box = bounds;
    for (std::size_t i = 0; i + 1 < path.size(); ++i) {
        const std::uint32_t heap = path[i];
        if (!nodes[heap].present) {
            throw Unreachable("slot " + std::to_string(request.slot) + " has no row at its ancestor " + std::to_string(heap));
        }
        Descend(nodes[heap], path[i + 1], heap, camera, minTriangleRatio, at);
    }

    Answer answer;
    answer.triCount = static_cast<std::uint32_t>(at.tris.size());
    answer.rayCount = static_cast<std::uint32_t>(at.rays.size());
    const auto begin = std::chrono::steady_clock::now();
    const spatial::HierarchicalLabel label = HierarchicalLabeler::LabelViewpointWithCachedRays(at.tris, camera, at.box, at.rays, oneLevel);
    answer.micros = std::chrono::duration_cast<std::chrono::microseconds>(std::chrono::steady_clock::now() - begin).count();
    if (label.valid && !label.nodes.empty() && !label.nodes[0].isLeaf) {
        const spatial::LabelNode& split = label.nodes[0];
        answer.valid = true;
        answer.axis = static_cast<int>(split.axis);
        answer.t = split.t;
        answer.cost = split.cost;
        answer.sahCost = split.sahCost;
    }
    return answer;
}

int Run(const std::string& dataset, const std::string& rowsPath, const std::string& requestsPath, const std::string& outPath,
        std::uint32_t threads) {
    spatial::DatasetHeader header{};
    std::vector<spatial::DatasetRecord> records;
    spatial::DatasetProvenance prov;
    std::vector<camera::OrbitPose> poses;
    std::string err;
    if (!spatial::DatasetFile::Read(dataset, header, records, &err) ||
        !spatial::ReadProvenance(spatial::ProvenancePathFor(dataset), prov, &err) ||
        !spatial::RegenerateCollectorPoses(prov, poses, err)) {
        std::fprintf(stderr, "uev_node_sweep: %s: %s\n", dataset.c_str(), err.c_str());
        return 2;
    }
    if (poses.size() != records.size()) {
        std::fprintf(stderr, "uev_node_sweep: regenerated %zu poses for %zu records\n", poses.size(), records.size());
        return 2;
    }
    std::string sha;
    if (prov.meshPath.empty() || !spatial::ComputeFileSha256Hex(prov.meshPath, sha, &err) || sha != prov.meshSha256) {
        std::fprintf(stderr, "uev_node_sweep: mesh '%s' missing or not the collected bytes\n", prov.meshPath.c_str());
        return 2;
    }
    const render::MeshLoadResult loaded = render::LoadObjMesh(prov.meshPath);
    if (!loaded.ok || loaded.mesh.triangles.size() != prov.triangleCount) {
        std::fprintf(stderr, "uev_node_sweep: cannot load the %u triangles of %s\n", static_cast<unsigned>(prov.triangleCount),
                     prov.meshPath.c_str());
        return 2;
    }

    std::map<std::uint32_t, TreeNodes> rows;
    std::vector<Request> requests;
    if (!LoadRows(rowsPath, poses.size(), rows) || !ReadRequests(requestsPath, poses.size(), requests)) return 2;

    spatial::HierarchicalLabelerConfig oneLevel{};
    oneLevel.minDepth = 1u;
    oneLevel.maxDepth = 1u;
    oneLevel.evaluator.rayGridResolution = prov.rayGrid;
    oneLevel.evaluator.aspectRatio = prov.aspectRatio;
    oneLevel.evaluator.ct = prov.ct;
    oneLevel.evaluator.ci = prov.ci;

    const std::span<const Triangle> mesh(loaded.mesh.triangles);
    const BoundingBox bounds = spatial::OptimalSliceEvaluator::ComputeSceneBounds(mesh);
    const TreeNodes noRows{};
    std::vector<Answer> answers(requests.size());

    std::atomic<std::size_t> next{ 0 };
    std::exception_ptr failure;
    std::mutex failureMutex;
    const auto worker = [&]() {
        for (;;) {
            const std::size_t i = next.fetch_add(1);
            if (i >= requests.size()) return;
            try {
                const Request& request = requests[i];
                std::vector<Ray> rays;
                rays.reserve(std::size_t(prov.rayGrid) * prov.rayGrid);
                camera::ViewpointMetricProfiler::GenerateRayGrid(poses[request.view].camera, prov.rayGrid, prov.aspectRatio, rays, 0);
                const auto found = rows.find(request.view);
                answers[i] = SweepNode(request, mesh, bounds, poses[request.view].camera, std::move(rays),
                                       found != rows.end() ? found->second : noRows, prov.minTriangleRatio, oneLevel);
            } catch (...) {
                const std::lock_guard<std::mutex> lock(failureMutex);
                if (!failure) failure = std::current_exception();
                next.store(requests.size());
                return;
            }
        }
    };
    const std::size_t workers = std::clamp<std::size_t>(threads, 1u, std::max<std::size_t>(requests.size(), 1u));
    std::vector<std::thread> pool;
    pool.reserve(workers);
    for (std::size_t w = 0; w < workers; ++w) pool.emplace_back(worker);
    for (std::thread& t : pool) t.join();
    if (failure) {
        try {
            std::rethrow_exception(failure);
        } catch (const Unreachable& e) {
            std::fprintf(stderr, "uev_node_sweep: %s\n", e.what());
            return 3;
        }
    }

    std::FILE* out = std::fopen(outPath.c_str(), "w");
    if (out == nullptr) {
        std::fprintf(stderr, "uev_node_sweep: cannot write %s\n", outPath.c_str());
        return 1;
    }
    std::fprintf(out, "view,slot,valid,axis,t,cost,sah_cost,tri_count,ray_count,micros\n");
    for (std::size_t i = 0; i < requests.size(); ++i) {
        const Answer& a = answers[i];
        std::fprintf(out, "%u,%u,%d,%d,%.9g,%.9g,%.9g,%u,%u,%lld\n", static_cast<unsigned>(requests[i].view),
                     static_cast<unsigned>(requests[i].slot), a.valid ? 1 : 0, a.axis, static_cast<double>(a.t),
                     static_cast<double>(a.cost), static_cast<double>(a.sahCost), static_cast<unsigned>(a.triCount),
                     static_cast<unsigned>(a.rayCount), a.micros);
    }
    const bool written = std::ferror(out) == 0;
    if (std::fclose(out) != 0 || !written) {
        std::fprintf(stderr, "uev_node_sweep: cannot write %s\n", outPath.c_str());
        return 1;
    }
    std::printf("requests=%zu\n", requests.size());
    return 0;
}

} // namespace

int main(int argc, char** argv) {
    std::string dataset, rowsPath, requestsPath, outPath;
    std::uint32_t threads = std::max(1u, std::thread::hardware_concurrency());
    for (int i = 1; i < argc; ++i) {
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
        else if (arg == "--requests") requestsPath = value;
        else if (arg == "--out") outPath = value;
        else if (arg == "--threads") ok = ParseU32(value, threads) && threads >= 1u;
        else ok = false;
        if (!ok) {
            std::fprintf(stderr, "uev_node_sweep: bad argument %s %s\n", arg.c_str(), value);
            Usage();
            return 3;
        }
    }
    if (dataset.empty() || rowsPath.empty() || requestsPath.empty() || outPath.empty()) {
        Usage();
        return 3;
    }
    try {
        return Run(dataset, rowsPath, requestsPath, outPath, threads);
    } catch (const std::exception& e) {
        std::fprintf(stderr, "uev_node_sweep: EXCEPTION: %s\n", e.what());
        return 1;
    }
}
