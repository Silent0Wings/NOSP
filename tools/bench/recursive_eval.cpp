// nosp_recursive_eval — measured per-view cost comparison for the recursive
// node-wise predictor (CONTRACT.md §2.2 / §3.6 / §4.1, plan Stage 3 item 3).
//
//   nosp_recursive_eval --hier PATH.hier --mesh OBJ
//                       [--onnx PATH] [--out-view I]
//                       [--levels 2] [--baseline-levels 1] [--rays 64] [--aspect 1.0]
//                       [--latency-repeats 200] [--dump-features PATH.jsonl]
//
// For every selected view of the .hier file the tool
//   1. reconstructs the pose's camera and the view's cached ray grid,
//   2. predicts the depth-`--levels` tree AUTOREGRESSIVELY: one StepLevel (one
//      ORT Run) per level, where every level's rows are the children the
//      PREVIOUS level's predicted splits actually create — their triangle
//      subsets, tight boxes and filtered rays are derived from the predicted
//      tree, never from the label record (CONTRACT §4.1, resolved),
//   3. does the same for the depth-`--baseline-levels` tree (its root split is
//      the same row-0 prediction, so the two trees differ only below the root),
//   4. measures both with RecursiveTreeCost (the repository's ct*boxTests +
//      ci*triTests measure) over that view's rays, and
//   5. prints ONE JSON object per view, one per line.
//
// JSON keys:
//   view, cost_depth1, cost_depth2, ratio, nodes_depth2, nodes_depth1,
//   axis_matches_label, nodes_compared, cost_heuristic, cost_label
// Semantics:
//   * cost_depth1 = the --baseline-levels tree's cost (default 1);
//     cost_depth2 = the --levels tree's cost (default 2);
//     ratio       = cost_depth2 / cost_depth1 (the gate ratio);
//   * nodes_depth1 / nodes_depth2 are the record counts of those two trees;
//   * axis_matches_label / nodes_compared: nodes at the SAME tree position (same
//     left/right path from the root) that are internal in both the predicted
//     and the label tree, and how many of them split along the label's axis.
//     Below the root the two nodes cover the same region only when every
//     ancestor split matched, so this is a positional agreement, not a
//     per-region one;
//   * cost_heuristic = the depth-`--levels` tree built by the same
//     autoregressive expansion with a model-free rule (longest axis of the
//     node's tight box, t = 0.5); cost_label = the label record's own tree
//     truncated to `--levels`. Both are REFERENCE numbers printed beside the
//     gate; neither takes part in it;
//   * a --levels other than 2 additionally emits "cost_levels_<L>".
//
// After the per-view lines the tool prints EXACTLY ONE latency line:
//
//   LATENCY_JSON {"level": 4, "mean_us": f, "p50_us": f, "p99_us": f, "samples": n,
//                 "runtime": "onnx"|"mock"}
//
// measured by RecursivePredictor::MeasureLatency(4, --latency-repeats): warm-up,
// then the timed unit is the four StepLevel calls (four Runs) a depth-4
// autoregressive prediction needs. It times inference only — no feature
// building, no tree assembly. `runtime` names the path actually measured.
//
// `--dump-features PATH` additionally writes, per selected view, the frozen
// 24/12 feature rows of the LABEL record's own tree (teacher-forced: the rows
// training sees), one JSON object per node. That file is the C++ side of the
// cross-language feature parity test.
//
// `--onnx` is OPTIONAL: without it the predictor's deterministic mock step is
// used. `--out-view I` evaluates only view I.
//
// The .hier format stores no ray-grid resolution, so --rays / --aspect must repeat
// the values the file was produced with (defaults 64 / 1.0, nosp_hier_datagen's).
//
// Exit codes: 0 = success, 3 = usage error, 2 = unreadable/mismatched input
// (.hier, mesh or ONNX graph), 1 = I/O failure.

#include "nosp/camera/ViewpointMetricProfiler.hpp"
#include "nosp/neural/RecursivePredictor.hpp"
#include "nosp/render/MeshAsset.hpp"
#include "nosp/spatial/DatasetProvenance.hpp"
#include "nosp/spatial/HierarchicalDatasetExporter.hpp"
#include "nosp/spatial/HierarchicalLabeler.hpp"
#include "nosp/spatial/MeshSplitter.hpp"
#include "nosp/spatial/OptimalSliceEvaluator.hpp"

#include <algorithm>
#include <cerrno>
#include <cmath>
#include <cstdio>
#include <cstdlib>
#include <exception>
#include <filesystem>
#include <functional>
#include <limits>
#include <numeric>
#include <string>
#include <vector>

namespace {

using nosp::neural::NodeSplit;
using nosp::neural::PartitionTree;
using nosp::spatial::Triangle;

void PrintUsage() {
    std::fprintf(stderr,
                 "usage: nosp_recursive_eval --hier PATH.hier --mesh OBJ\n"
                 "                           [--onnx PATH] [--out-view I]\n"
                 "                           [--levels 2] [--baseline-levels 1]\n"
                 "                           [--rays 64] [--aspect 1.0]\n"
                 "                           [--latency-repeats 200] [--dump-features PATH]\n"
                 "\n"
                 "  --hier PATH      NOSPHIE v1 label trees (nosp_hier_datagen --out)\n"
                 "  --mesh OBJ       the mesh the trees were labelled on\n"
                 "  --onnx PATH      exported step graph (CONTRACT §4). OPTIONAL: without it\n"
                 "                   the deterministic mock step is used (the LATENCY_JSON\n"
                 "                   line then says \"runtime\": \"mock\")\n"
                 "  --out-view I     evaluate only view I (0-based); default: every labelled view\n"
                 "  --levels L       predicted tree depth, 1..4 (2)\n"
                 "  --baseline-levels B  baseline tree depth (1)\n"
                 "  --rays M         M x M ray grid per view; must match the .hier producer (64)\n"
                 "  --aspect A       viewport aspect ratio used for the grid (1.0)\n"
                 "  --latency-repeats N  timed depth-4 predictions for LATENCY_JSON (200)\n"
                 "  --dump-features PATH  write the label tree's feature rows (JSON lines)\n");
}

[[nodiscard]] bool ParseU32(const char* text, std::uint32_t& out) {
    if (text == nullptr || *text == '\0') return false;
    if (*text == '-') return false;
    errno = 0;
    char* end = nullptr;
    const unsigned long v = std::strtoul(text, &end, 10);
    if (end == text || *end != '\0') return false;
    if (errno == ERANGE || v > 0xFFFFFFFFul) return false;
    out = static_cast<std::uint32_t>(v);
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

/// Inverse of the pose encoding BatchDataCollector writes (q = Ry(yaw) * Rx(pitch),
/// canonicalized to qw >= 0): yaw = 2*atan2(rotY, rotW), pitch = 2*atan2(rotX, rotW),
/// and the recorded direction is (cos p cos y, sin p, cos p sin y). The up vector
/// is the world up with OrbitRig's near-pole fallback, since the record stores no up.
/// nosp_hier_features.camera_from_pose_record mirrors this exactly.
[[nodiscard]] Camera3D CameraFromPoseRecord(const nosp::CameraPoseRecord& pose) {
    const double yaw = 2.0 * std::atan2(double(pose.rotY), double(pose.rotW));
    const double pitch = 2.0 * std::atan2(double(pose.rotX), double(pose.rotW));
    const double cp = std::cos(pitch);
    const Vector3 dir = { float(cp * std::cos(yaw)), float(std::sin(pitch)),
                          float(cp * std::sin(yaw)) };

    Camera3D camera{};
    camera.position = { pose.posX, pose.posY, pose.posZ };
    camera.target = { pose.posX + dir.x, pose.posY + dir.y, pose.posZ + dir.z };
    const double dot = double(dir.y); // world up is +Y
    camera.up = (std::fabs(dot) > 0.9995) ? Vector3{ 0.0f, 0.0f, -1.0f } : Vector3{ 0.0f, 1.0f, 0.0f };
    camera.fovy = pose.fov;
    camera.projection = CAMERA_PERSPECTIVE;
    return camera;
}

[[nodiscard]] float BoxVolume(const BoundingBox& box) {
    const double dx = double(box.max.x) - double(box.min.x);
    const double dy = double(box.max.y) - double(box.min.y);
    const double dz = double(box.max.z) - double(box.min.z);
    if (!(dx > 0.0) || !(dy > 0.0) || !(dz > 0.0)) return 0.0f;
    return float(dx * dy * dz);
}

[[nodiscard]] BoundingBox TranslateBox(const BoundingBox& box, const Vector3& offset) {
    BoundingBox out{};
    out.min = { box.min.x + offset.x, box.min.y + offset.y, box.min.z + offset.z };
    out.max = { box.max.x + offset.x, box.max.y + offset.y, box.max.z + offset.z };
    return out;
}

/// Everything a feature row and a further expansion need about one node of a
/// tree being built (scene-centred frame).
struct BuiltNode {
    BoundingBox                bounds{};
    std::vector<std::uint32_t> tris;   ///< indices into the centred scene
    std::vector<std::uint32_t> rays;   ///< indices into the view's ray grid
    std::uint32_t              depth = 0;
    std::uint32_t              parentRow = PartitionTree::kInvalidNode;
    std::uint32_t              slot = 0; ///< level-major position (root 0, children 2s+1 / 2s+2)
};

/// Shared per-view state for feature filling and expansion.
struct ViewContext {
    std::span<const Triangle> scene;      ///< scene-centred triangles
    std::span<const Ray>      rays;       ///< the view's ray grid (centred frame)
    Camera3D                  camera{};   ///< centred frame
    float                     sceneRadius = 1.0f;
    float                     sceneVolume = 0.0f;
    BoundingBox               sceneBounds{};
};

/// The frozen 24 lanes for one node: geometry from NodeFeatures::Fill, plus the
/// three caller-patched lanes with exactly nosp_hier_features.py's formulas
/// (depth / kMaxDepth, rayCount / rootRayCount, volume / scene volume).
void FillNodeRow(const ViewContext& view, const BuiltNode& node, float* out) {
    std::vector<Triangle> subset;
    subset.reserve(node.tris.size());
    for (const std::uint32_t idx : node.tris) subset.push_back(view.scene[idx]);
    nosp::neural::NodeFeatures features;
    features.Fill(subset, node.bounds, view.camera, view.sceneRadius);
    features.values[20] = static_cast<float>(node.depth) / static_cast<float>(PartitionTree::kMaxDepth);
    features.values[22] = view.rays.empty() ? 0.0f
                                            : static_cast<float>(node.rays.size()) /
                                                  static_cast<float>(view.rays.size());
    features.values[23] = (view.sceneVolume > 0.0f) ? BoxVolume(node.bounds) / view.sceneVolume : 0.0f;
    std::copy(std::begin(features.values), std::end(features.values), out);
}

/// Split `node` by (axis, t) within its own bounds into its two children, the
/// way RecursiveTreeCost will measure them: ClassifyTriangles (h >= 0 first),
/// ComputeStats' tight boxes, and the parent's rays filtered to each child box
/// (HierarchicalLabeler::FilterRaysToBox, as the labeler filters). Returns false
/// for a one-sided split, which the cost kernel measures as a leaf.
[[nodiscard]] bool SplitNode(const ViewContext& view, const BuiltNode& node, const NodeSplit& split,
                             BuiltNode& left, BuiltNode& right) {
    if (split.axis < 0 || split.axis > 2 || node.tris.empty()) return false;
    std::vector<std::uint32_t> order = node.tris;
    const nosp::spatial::SplitPlane plane =
        nosp::spatial::SplitPlane::AxisAligned(split.axis, node.bounds, split.t);
    std::uint32_t leftCount = 0;
    nosp::spatial::MeshSplitter::ClassifyTriangles(plane, view.scene, order, leftCount);
    if (leftCount == 0 || static_cast<std::size_t>(leftCount) >= order.size()) return false;
    const nosp::spatial::SplitStats stats =
        nosp::spatial::MeshSplitter::ComputeStats(view.scene, order, leftCount);

    std::vector<Ray> parentRays;
    parentRays.reserve(node.rays.size());
    for (const std::uint32_t idx : node.rays) parentRays.push_back(view.rays[idx]);
    auto filter = [&](const BoundingBox& box) {
        std::vector<std::uint32_t> kept;
        for (const std::uint32_t local :
             nosp::spatial::HierarchicalLabeler::FilterRaysToBox(parentRays, box)) {
            kept.push_back(node.rays[local]);
        }
        return kept;
    };

    left = BuiltNode{};
    left.bounds = stats.leftBox;
    left.tris.assign(order.begin(), order.begin() + leftCount);
    left.rays = filter(stats.leftBox);
    left.depth = node.depth + 1u;
    left.slot = 2u * node.slot + 1u;

    right = BuiltNode{};
    right.bounds = stats.rightBox;
    right.tris.assign(order.begin() + leftCount, order.end());
    right.rays = filter(stats.rightBox);
    right.depth = node.depth + 1u;
    right.slot = 2u * node.slot + 2u;
    return true;
}

/// Decides the splits of one level's rows. `rows` is the whole batch built so
/// far; `frontier` the row indices of the level being decided; `out[r]` must be
/// written for every frontier row. Returns false on an inference failure.
using LevelStep = std::function<bool(const std::vector<BuiltNode>& rows,
                                     const std::vector<std::uint32_t>& frontier,
                                     std::vector<NodeSplit>& out)>;

/// Autoregressive expansion to `levels` split levels: the root is decided, its
/// predicted split creates the real children, those are decided, and so on.
/// Returns the level-major splits (2^levels - 1 entries, leaves where nothing
/// split) for BuildPredictedTree.
[[nodiscard]] bool ExpandTree(const ViewContext& view, std::uint32_t levels, const LevelStep& step,
                              std::vector<NodeSplit>& levelMajor) {
    const std::uint32_t internalSlots = (1u << levels) - 1u;
    levelMajor.assign(internalSlots, NodeSplit{});

    std::vector<BuiltNode> rows;
    BuiltNode root{};
    root.bounds = view.sceneBounds;
    root.tris.resize(view.scene.size());
    std::iota(root.tris.begin(), root.tris.end(), 0u);
    root.rays.resize(view.rays.size());
    std::iota(root.rays.begin(), root.rays.end(), 0u); // the labeler hands the root every ray
    rows.push_back(std::move(root));

    std::vector<std::uint32_t> frontier = { 0u };
    std::vector<NodeSplit> decided;
    for (std::uint32_t level = 0; level < levels && !frontier.empty(); ++level) {
        decided.assign(rows.size(), NodeSplit{});
        if (!step(rows, frontier, decided)) return false;

        std::vector<std::uint32_t> next;
        for (const std::uint32_t r : frontier) {
            const NodeSplit split = decided[r];
            if (split.axis < 0 || split.axis > 2) continue; // predicted leaf
            BuiltNode left;
            BuiltNode right;
            // A one-sided split is a leaf for the cost kernel too; record it as one.
            if (!SplitNode(view, rows[r], split, left, right)) continue;
            levelMajor[rows[r].slot] = split;
            if (level + 1u < levels) {
                left.parentRow = r;
                right.parentRow = r;
                next.push_back(static_cast<std::uint32_t>(rows.size()));
                rows.push_back(std::move(left));
                next.push_back(static_cast<std::uint32_t>(rows.size()));
                rows.push_back(std::move(right));
            }
        }
        frontier = std::move(next);
    }
    return true;
}

/// Level-major splits of the LABEL record's own tree, truncated to `levels`
/// (first child under a parent = child[0], HierarchicalDatasetFile::Read's rule).
[[nodiscard]] std::vector<NodeSplit> LabelLevelMajor(const nosp::spatial::HierarchicalLabel& label,
                                                     std::uint32_t levels) {
    const std::uint32_t internalSlots = (1u << levels) - 1u;
    std::vector<NodeSplit> out(internalSlots, NodeSplit{});
    std::vector<std::uint32_t> slot(label.nodes.size(), PartitionTree::kInvalidNode);
    std::vector<std::uint32_t> seen(label.nodes.size(), 0u);
    for (std::size_t n = 0; n < label.nodes.size(); ++n) {
        if (n == 0) {
            slot[n] = 0u;
        } else {
            const std::uint32_t p = label.nodes[n].parent;
            if (p >= n || slot[p] == PartitionTree::kInvalidNode || seen[p] >= 2u) continue;
            slot[n] = 2u * slot[p] + 1u + seen[p]++;
        }
        const nosp::spatial::LabelNode& node = label.nodes[n];
        if (slot[n] < internalSlots && !node.isLeaf && node.axis >= 0 && node.axis <= 2) {
            out[slot[n]] = NodeSplit{ node.axis, node.t };
        }
    }
    return out;
}

} // namespace

int main(int argc, char** argv) {
    std::string hierArg;
    std::string meshArg;
    std::string onnxArg;         // empty = the deterministic mock path
    std::string dumpArg;
    std::uint32_t levels = 2;
    std::uint32_t baselineLevels = 1;
    std::uint32_t rays = 64;
    std::uint32_t latencyRepeats = 200;
    float aspect = 1.0f;
    bool outViewGiven = false;
    std::uint32_t outView = 0;

    for (int i = 1; i < argc; ++i) {
        const std::string arg = argv[i];
        auto needValue = [&](const char* flag) -> const char* {
            if (i + 1 >= argc) {
                std::fprintf(stderr, "[recursive_eval] missing value for %s\n", flag);
                return nullptr;
            }
            return argv[++i];
        };

        if (arg == "--hier") {
            const char* v = needValue("--hier");
            if (!v) return 3;
            hierArg = v;
        } else if (arg == "--mesh") {
            const char* v = needValue("--mesh");
            if (!v) return 3;
            meshArg = v;
        } else if (arg == "--onnx") {
            const char* v = needValue("--onnx");
            if (!v) return 3;
            onnxArg = v;
        } else if (arg == "--dump-features") {
            const char* v = needValue("--dump-features");
            if (!v) return 3;
            dumpArg = v;
        } else if (arg == "--levels") {
            const char* v = needValue("--levels");
            if (!v || !ParseU32(v, levels) || levels == 0u) {
                std::fprintf(stderr, "[recursive_eval] invalid --levels value\n");
                return 3;
            }
        } else if (arg == "--baseline-levels") {
            const char* v = needValue("--baseline-levels");
            if (!v || !ParseU32(v, baselineLevels) || baselineLevels == 0u) {
                std::fprintf(stderr, "[recursive_eval] invalid --baseline-levels value\n");
                return 3;
            }
        } else if (arg == "--rays") {
            const char* v = needValue("--rays");
            if (!v || !ParseU32(v, rays) || rays == 0u) {
                std::fprintf(stderr, "[recursive_eval] invalid --rays value\n");
                return 3;
            }
        } else if (arg == "--latency-repeats") {
            const char* v = needValue("--latency-repeats");
            if (!v || !ParseU32(v, latencyRepeats) || latencyRepeats == 0u) {
                std::fprintf(stderr, "[recursive_eval] invalid --latency-repeats value\n");
                return 3;
            }
        } else if (arg == "--out-view") {
            const char* v = needValue("--out-view");
            if (!v || !ParseU32(v, outView)) {
                std::fprintf(stderr, "[recursive_eval] invalid --out-view value\n");
                return 3;
            }
            outViewGiven = true;
        } else if (arg == "--aspect") {
            const char* v = needValue("--aspect");
            if (!v || !ParseFloat(v, aspect) || !(aspect > 0.0f)) {
                std::fprintf(stderr, "[recursive_eval] invalid --aspect value\n");
                return 3;
            }
        } else if (arg == "--help" || arg == "-h") {
            PrintUsage();
            return 0;
        } else {
            std::fprintf(stderr, "[recursive_eval] unknown flag: %s\n", arg.c_str());
            PrintUsage();
            return 3;
        }
    }

    if (hierArg.empty() || meshArg.empty()) {
        std::fprintf(stderr,
                     "[recursive_eval] --hier and --mesh are required (--onnx is optional: without "
                     "it the deterministic mock step is measured and LATENCY_JSON says so)\n");
        PrintUsage();
        return 3;
    }
    if (levels > PartitionTree::kMaxDepth || baselineLevels > PartitionTree::kMaxDepth) {
        std::fprintf(stderr, "[recursive_eval] levels must be within [1, %u]\n",
                     static_cast<unsigned>(PartitionTree::kMaxDepth));
        return 3;
    }

    // --- Inputs ---------------------------------------------------------------
    nosp::spatial::HierarchicalDatasetHeader header{};
    std::vector<nosp::spatial::HierarchicalExportView> views;
    std::string error;
    if (!nosp::spatial::HierarchicalDatasetFile::Read(hierArg, header, views, &error)) {
        std::fprintf(stderr, "[recursive_eval] cannot read %s: %s\n", hierArg.c_str(),
                     error.c_str());
        return 2;
    }

    const nosp::render::MeshLoadResult mesh = nosp::render::LoadObjMesh(meshArg);
    if (!mesh.ok || mesh.mesh.Empty()) {
        std::fprintf(stderr, "[recursive_eval] cannot read mesh: %s\n", meshArg.c_str());
        return 2;
    }

    // --- Predictor ------------------------------------------------------------
    nosp::neural::RecursivePredictor predictor;
    if (!predictor.Load(onnxArg, &error)) {
        std::fprintf(stderr, "[recursive_eval] %s\n", error.c_str());
        return 2;
    }
    const std::uint32_t batch = predictor.GetConfig().maxNodes;
    // An autoregressive depth-L prediction holds at most 2^L - 1 decided rows.
    const std::uint32_t needRows = (1u << std::max({ levels, baselineLevels, 4u })) - 1u;
    if (needRows > batch) {
        std::fprintf(stderr,
                     "[recursive_eval] a depth-%u prediction needs %u rows but the graph's static "
                     "batch is %u (lower --levels, or export a graph with a larger batch)\n",
                     static_cast<unsigned>(std::max({ levels, baselineLevels, 4u })),
                     static_cast<unsigned>(needRows), static_cast<unsigned>(batch));
        return 3;
    }

    std::FILE* dump = nullptr;
    if (!dumpArg.empty()) {
        dump = std::fopen(dumpArg.c_str(), "wb");
        if (dump == nullptr) {
            std::fprintf(stderr, "[recursive_eval] cannot write %s\n", dumpArg.c_str());
            return 1;
        }
    }

    // --- Scene in a scene-centred frame (what NodeFeatures::Fill expects) -----
    const std::span<const Triangle> worldScene(mesh.mesh.triangles);
    const BoundingBox worldBounds = nosp::spatial::OptimalSliceEvaluator::ComputeSceneBounds(worldScene);
    const Vector3 sceneCentre = { (worldBounds.min.x + worldBounds.max.x) * 0.5f,
                                  (worldBounds.min.y + worldBounds.max.y) * 0.5f,
                                  (worldBounds.min.z + worldBounds.max.z) * 0.5f };
    const Vector3 toOrigin = { -sceneCentre.x, -sceneCentre.y, -sceneCentre.z };
    const BoundingBox sceneBounds = TranslateBox(worldBounds, toOrigin);
    const float sceneRadius = [&]() {
        const double dx = double(sceneBounds.max.x) - double(sceneBounds.min.x);
        const double dy = double(sceneBounds.max.y) - double(sceneBounds.min.y);
        const double dz = double(sceneBounds.max.z) - double(sceneBounds.min.z);
        return float(0.5 * std::sqrt(dx * dx + dy * dy + dz * dz));
    }();

    std::vector<Triangle> scene(worldScene.begin(), worldScene.end());
    for (Triangle& tri : scene) {
        tri.v0 = { tri.v0.x + toOrigin.x, tri.v0.y + toOrigin.y, tri.v0.z + toOrigin.z };
        tri.v1 = { tri.v1.x + toOrigin.x, tri.v1.y + toOrigin.y, tri.v1.z + toOrigin.z };
        tri.v2 = { tri.v2.x + toOrigin.x, tri.v2.y + toOrigin.y, tri.v2.z + toOrigin.z };
    }
    const std::span<const Triangle> centredScene(scene);

    std::vector<float> nodeFeatures(static_cast<std::size_t>(batch) * nosp::neural::kNodeFeatureCount, 0.0f);
    std::vector<float> cameraFeatures(static_cast<std::size_t>(batch) * nosp::neural::kCameraFeatureCount, 0.0f);
    std::vector<std::uint32_t> parents(batch, PartitionTree::kInvalidNode);
    std::vector<float> hidden(static_cast<std::size_t>(batch) * nosp::neural::kHiddenSize, 0.0f);
    std::vector<NodeSplit> stepOut(batch, NodeSplit{});
    std::vector<Ray> rayGrid;
    rayGrid.reserve(static_cast<std::size_t>(rays) * rays);

    std::vector<std::size_t> selectedViews;
    for (std::size_t v = 0; v < views.size(); ++v) {
        if (views[v].label.nodes.empty()) continue;
        if (outViewGiven && v != static_cast<std::size_t>(outView)) continue;
        selectedViews.push_back(v);
    }
    if (selectedViews.empty()) {
        std::fprintf(stderr, "[recursive_eval] %s selects no labelled view\n", hierArg.c_str());
        if (dump) std::fclose(dump);
        return outViewGiven ? 3 : 2;
    }

    for (const std::size_t v : selectedViews) {
        const nosp::spatial::HierarchicalExportView& view = views[v];

        // 1. Camera + the view's cached ray grid, scene-centred.
        Camera3D camera = CameraFromPoseRecord(view.pose);
        camera.position = { camera.position.x + toOrigin.x, camera.position.y + toOrigin.y,
                            camera.position.z + toOrigin.z };
        camera.target = { camera.target.x + toOrigin.x, camera.target.y + toOrigin.y,
                          camera.target.z + toOrigin.z };
        nosp::camera::ViewpointMetricProfiler::GenerateRayGrid(camera, rays, aspect, rayGrid, 0);
        if (rayGrid.empty()) {
            std::fprintf(stderr, "[recursive_eval] view %zu produced an empty ray grid\n", v);
            if (dump) std::fclose(dump);
            return 2;
        }

        ViewContext ctx{};
        ctx.scene = centredScene;
        ctx.rays = rayGrid;
        ctx.camera = camera;
        ctx.sceneRadius = sceneRadius;
        ctx.sceneVolume = BoxVolume(sceneBounds);
        ctx.sceneBounds = sceneBounds;

        nosp::neural::CameraFeatures camFeatures;
        camFeatures.Fill(camera, sceneBounds);
        camFeatures.values[11] = view.label.footprint; // §3.3 lane 11: the record's footprint

        // Model step: lay out every row built so far (row order = creation
        // order, parents always earlier), ONE StepLevel (one Run), read back
        // the frontier rows. Rows past the tree are inert padding roots.
        const LevelStep modelStep = [&](const std::vector<BuiltNode>& rows,
                                        const std::vector<std::uint32_t>& frontier,
                                        std::vector<NodeSplit>& out) {
            if (rows.size() > batch) return false;
            std::fill(nodeFeatures.begin(), nodeFeatures.end(), 0.0f);
            std::fill(parents.begin(), parents.end(), PartitionTree::kInvalidNode);
            for (std::size_t r = 0; r < batch; ++r) {
                std::copy(std::begin(camFeatures.values), std::end(camFeatures.values),
                          cameraFeatures.data() + r * nosp::neural::kCameraFeatureCount);
            }
            for (std::size_t r = 0; r < rows.size(); ++r) {
                FillNodeRow(ctx, rows[r], nodeFeatures.data() + r * nosp::neural::kNodeFeatureCount);
                parents[r] = rows[r].parentRow;
            }
            if (!predictor.StepLevel(nodeFeatures, cameraFeatures, parents, hidden, stepOut)) {
                return false;
            }
            for (const std::uint32_t r : frontier) out[r] = stepOut[r];
            return true;
        };
        // Model-free reference: longest axis of the node's tight box, t = 0.5.
        const LevelStep heuristicStep = [](const std::vector<BuiltNode>& rows,
                                           const std::vector<std::uint32_t>& frontier,
                                           std::vector<NodeSplit>& out) {
            for (const std::uint32_t r : frontier) {
                const BoundingBox& b = rows[r].bounds;
                const float ext[3] = { b.max.x - b.min.x, b.max.y - b.min.y, b.max.z - b.min.z };
                int axis = 0;
                for (int a = 1; a < 3; ++a) {
                    if (ext[a] > ext[axis]) axis = a;
                }
                out[r] = NodeSplit{ axis, 0.5f };
            }
            return true;
        };

        // 2./3. Predict both trees autoregressively, plus the two references.
        std::vector<NodeSplit> lmLevels;
        std::vector<NodeSplit> lmBaseline;
        std::vector<NodeSplit> lmHeuristic;
        if (!ExpandTree(ctx, levels, modelStep, lmLevels) ||
            !ExpandTree(ctx, baselineLevels, modelStep, lmBaseline)) {
            std::fprintf(stderr, "[recursive_eval] view %zu: StepLevel failed\n", v);
            if (dump) std::fclose(dump);
            return 2;
        }
        (void)ExpandTree(ctx, levels, heuristicStep, lmHeuristic);
        const std::vector<NodeSplit> lmLabel = LabelLevelMajor(view.label, levels);

        const PartitionTree predicted = nosp::neural::BuildPredictedTree(lmLevels, levels);
        const PartitionTree baseline = nosp::neural::BuildPredictedTree(lmBaseline, baselineLevels);
        const PartitionTree heuristic = nosp::neural::BuildPredictedTree(lmHeuristic, levels);
        const PartitionTree labelTree = nosp::neural::BuildPredictedTree(lmLabel, levels);

        // 4. Measure over this view's rays.
        const auto cost = [&](const PartitionTree& tree) {
            return nosp::neural::RecursiveTreeCost(centredScene, sceneBounds, tree, rayGrid,
                                                   header.ct, header.ci);
        };
        const float costLevels = cost(predicted);
        const float costBaseline = cost(baseline);
        const float ratio = (costBaseline > 0.0f) ? costLevels / costBaseline : 0.0f;

        // Positional axis agreement: same level-major slot, internal in both.
        std::uint32_t compared = 0;
        std::uint32_t matches = 0;
        for (std::size_t s = 0; s < lmLevels.size(); ++s) {
            if (lmLevels[s].axis < 0 || lmLabel[s].axis < 0) continue;
            ++compared;
            if (lmLevels[s].axis == lmLabel[s].axis) ++matches;
        }

        std::printf("{\"view\": %zu, \"cost_depth1\": %.6f, \"cost_depth2\": %.6f, \"ratio\": %.6f, "
                    "\"nodes_depth2\": %zu, \"nodes_depth1\": %zu, \"axis_matches_label\": %u, "
                    "\"nodes_compared\": %u, \"cost_heuristic\": %.6f, \"cost_label\": %.6f",
                    v, static_cast<double>(costBaseline), static_cast<double>(costLevels),
                    static_cast<double>(ratio), predicted.splits.size(), baseline.splits.size(),
                    static_cast<unsigned>(matches), static_cast<unsigned>(compared),
                    static_cast<double>(cost(heuristic)), static_cast<double>(cost(labelTree)));
        if (levels != 2u) {
            std::printf(", \"cost_levels_%u\": %.6f", static_cast<unsigned>(levels),
                        static_cast<double>(costLevels));
        }
        std::printf("}\n");

        // 5. Optional: the label tree's own feature rows (teacher-forced), for
        // the cross-language parity test. Subsets are re-derived exactly as the
        // labeler made them — WORLD-frame plane over WORLD triangles — and the
        // features are then filled in the centred frame.
        if (dump != nullptr) {
            const auto& nodes = view.label.nodes;
            std::vector<std::vector<std::uint32_t>> subsets(nodes.size());
            subsets[0].resize(worldScene.size());
            std::iota(subsets[0].begin(), subsets[0].end(), 0u);
            for (std::size_t n = 1; n < nodes.size(); ++n) {
                const std::uint32_t p = nodes[n].parent;
                if (p >= n || nodes[p].axis < 0) {
                    std::fprintf(stderr, "[recursive_eval] view %zu node %zu: broken label tree\n", v, n);
                    std::fclose(dump);
                    return 2;
                }
                std::vector<std::uint32_t> order = subsets[p];
                std::uint32_t leftCount = 0;
                nosp::spatial::MeshSplitter::ClassifyTriangles(
                    nosp::spatial::SplitPlane::AxisAligned(nodes[p].axis, nodes[p].bounds, nodes[p].t),
                    worldScene, order, leftCount);
                const bool isLeft = (nodes[p].child[0] == static_cast<std::uint32_t>(n));
                subsets[n] = isLeft ? std::vector<std::uint32_t>(order.begin(), order.begin() + leftCount)
                                    : std::vector<std::uint32_t>(order.begin() + leftCount, order.end());
            }
            const float rootRays = static_cast<float>(nodes[0].rayCount);
            for (std::size_t n = 0; n < nodes.size(); ++n) {
                BuiltNode node{};
                node.bounds = TranslateBox(nodes[n].bounds, toOrigin);
                node.tris = subsets[n];
                node.depth = nodes[n].depth;
                float row[nosp::neural::kNodeFeatureCount];
                FillNodeRow(ctx, node, row);
                // Lane 22 from the RECORD, as training reads it.
                row[22] = rootRays > 0.0f ? static_cast<float>(nodes[n].rayCount) / rootRays : 0.0f;
                std::fprintf(dump, "{\"view\": %zu, \"node\": %zu, \"features\": [", v, n);
                for (std::size_t k = 0; k < nosp::neural::kNodeFeatureCount; ++k) {
                    std::fprintf(dump, "%s%.9g", k ? ", " : "", static_cast<double>(row[k]));
                }
                std::fprintf(dump, "], \"camera\": [");
                for (std::size_t k = 0; k < nosp::neural::kCameraFeatureCount; ++k) {
                    std::fprintf(dump, "%s%.9g", k ? ", " : "", static_cast<double>(camFeatures.values[k]));
                }
                std::fprintf(dump, "]}\n");
            }
        }
    }
    if (dump != nullptr) std::fclose(dump);

    // Latency: the inference path alone, through the predictor's own timer —
    // four StepLevel calls (four Runs) per depth-4 autoregressive prediction.
    nosp::neural::RecursivePredictor::LatencyStats latency{};
    if (!predictor.MeasureLatency(4u, latencyRepeats, latency)) {
        std::fprintf(stderr, "[recursive_eval] MeasureLatency(4, %u) failed\n",
                     static_cast<unsigned>(latencyRepeats));
        return 2;
    }
    const char* runtime = predictor.UsingMockStep() ? "mock" : "onnx";
    std::printf("LATENCY_JSON {\"level\": 4, \"mean_us\": %.3f, \"p50_us\": %.3f, \"p99_us\": %.3f, "
                "\"samples\": %u, \"runtime\": \"%s\"}\n",
                latency.meanUs, latency.p50Us, latency.p99Us,
                static_cast<unsigned>(latencyRepeats), runtime);

    std::fprintf(stderr,
                 "[recursive_eval] views=%zu levels=%u baseline=%u rays=%u "
                 "latency_p99_us_D4=%.3f runtime=%s samples=%u\n",
                 selectedViews.size(), static_cast<unsigned>(levels),
                 static_cast<unsigned>(baselineLevels), static_cast<unsigned>(rays),
                 latency.p99Us, runtime, static_cast<unsigned>(latencyRepeats));
    return 0;
}
