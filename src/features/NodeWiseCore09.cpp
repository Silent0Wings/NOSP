// Winners 09 (+59) and 47 (+61) as runnable features; see NodeWiseCore09.hpp.
//
// The decisions are the winners' own (winning_ideas/09_*/cpp via tools/bench/recursive_eval.cpp, and idea 47's H1 arm):
//   Inputs (read only, repo-relative, resolved with render::ResolveAssetPath; a missing input is an error):
//     winning_ideas/_output/09_recursive_node_wise_predictor/full/02_hier-datagen/trees.hier   the 240 views (poses, labels)
//     external/3d/bunny.obj.txt                                                                  the Stanford Bunny
//     winning_ideas/_output/09_*/full/04_train/seed1337/model.onnx                              09's network
//     winning_ideas/_output/59_*/full/04_train/seed1337/model.onnx                              59's network (1024 views)
//     winning_ideas/_output/47_*/full/06_train_below_root/seed1337/model.onnx                   47's H1 network
//     winning_ideas/_output/61_*/full/06_train_below_root/seed1337/model.onnx                   61's H1 network
//     winning_ideas/_output/09_*/full/05_eval/rows.json                                         09's per-view costs (check)
//   Decision (per view, the camera of the frame): the ray grid (64 x 64, aspect 1), the scene in a centred frame,
//   the autoregressive expansion to depth 2: each level's rows are the children the previous level's predicted splits
//   create (their triangles, tight boxes and filtered rays), one ONNX Run per level on the CPU.
//   Counted cost: RecursiveTreeCost (ct and ci from the .hier header) over the same rays.
//
// Port notes (where this differs from the winner's tool, and why):
//   * The live camera has no view record, so lane 11 (the record's footprint) is computed from the ray grid as the
//     labeler does: the share of rays that reach the scene box (HierarchicalLabeler::FilterRaysToBox).
//   * 47's baseline is a binned SAH split (16 bins, centroid bins, the SAH of the two child boxes), depth 2. The
//     winner's gate measures SAH BELOW its predicted levels (nosp_pred_eval), so the live 47 ratio is a depth-2
//     counted ratio and does not reproduce the recorded 1.010-1.011 number, which the Limit line says.
//   * The 47 arm's per-view child splits are not recorded by the winner, so its check compares the fixed root only.
#include "nosp/features/NodeWiseCore09.hpp"

#include "nosp/camera/ViewpointMetricProfiler.hpp"
#include "nosp/features/DataRoot.hpp"
#include "nosp/features/PlainPipeline.hpp"
#include "nosp/neural/RecursivePredictor.hpp"
#include "nosp/render/MeshAsset.hpp"
#include "nosp/render/gl/GlApi.hpp"
#include "nosp/spatial/HierarchicalDatasetExporter.hpp"
#include "nosp/spatial/HierarchicalLabeler.hpp"
#include "nosp/spatial/MeshSplitter.hpp"
#include "nosp/spatial/OptimalSliceEvaluator.hpp"
#include "nosp/spatial/SplitConstrainedBuilder.hpp"
#include "raymath.h"
#include "rlgl.h"

#include <algorithm>
#include <chrono>
#include <cmath>
#include <cstdio>
#include <cstdlib>
#include <filesystem>
#include <fstream>
#include <functional>
#include <limits>
#include <numeric>
#include <sstream>
#include <vector>

namespace nosp::features {

bool CheckHybrid47AgainstWinner(std::string& report); // defined below, after the anonymous namespace

namespace {

using neural::NodeSplit;
using neural::PartitionTree;
using spatial::Triangle;

constexpr double kMiB = 1024.0 * 1024.0;
constexpr std::uint32_t kLevels = 2;   ///< predicted depth of both trees (the gates' depth 2)
constexpr std::uint32_t kRays = 64;    ///< M x M ray grid per view (the .hier producer's value)
constexpr float kAspect = 1.0f;
constexpr float kFixedRootT47 = 0.44f; ///< 47's fixed root: axis 1 (y), t = 0.44 (its 180 training views)
constexpr int kFixedRootAxis47 = 1;
// 47's fixed root of the loaded feature: the recorded one, or the active session's (its 04_choose_root/root.json).
int g_rootAxis47 = kFixedRootAxis47;
float g_rootT47 = kFixedRootT47;

constexpr const char* kHier09 = "winning_ideas/_output/09_recursive_node_wise_predictor/full/02_hier-datagen/trees.hier";
constexpr const char* kRows09 = "winning_ideas/_output/09_recursive_node_wise_predictor/full/05_eval/rows.json";
constexpr const char* kMesh = "external/3d/bunny.obj.txt";
constexpr const char* kModel09 = "winning_ideas/_output/09_recursive_node_wise_predictor/full/04_train/seed1337/model.onnx";
constexpr const char* kModel59 = "winning_ideas/_output/59_recursive_node_wise_confirm/full/04_train/seed1337/model.onnx";
constexpr const char* kModel47 = "winning_ideas/_output/47_hybrid_global_local_split/full/06_train_below_root/seed1337/model.onnx";
constexpr const char* kModel61 = "winning_ideas/_output/61_hybrid_root_confirm/full/06_train_below_root/seed1337/model.onnx";

struct ModelChoice {
    const char* setting;
    const char* path;
    const char* name;
};
constexpr ModelChoice kChoices09[] = {
    { "09", kModel09, "09 network (idea 09, 240 views)" },
    { "59", kModel59, "59 network (idea 59, 1024 views)" },
};
constexpr ModelChoice kChoices47[] = {
    { "47", kModel47, "47 H1 network (idea 47, 240 views)" },
    { "61", kModel61, "61 H1 network (idea 61, 1024 views)" },
};

// Box colours by tree level (root, depth-1 nodes, depth-2 leaves).
constexpr unsigned char kLevelColour[3][3] = { { 255, 140, 60 }, { 90, 190, 255 }, { 130, 255, 130 } };

constexpr const char* kVertexShader = R"(#version 430
layout(location = 0) in vec3 aPos;
uniform mat4 uVp;
out vec3 vWorld;
void main() {
    vWorld = aPos;
    gl_Position = uVp * vec4(aPos, 1.0);
}
)";

constexpr const char* kFragmentShader = R"(#version 430
in vec3 vWorld;
uniform vec3 uEye;
out vec4 fragColor;
void main() {
    vec3 n = normalize(cross(dFdx(vWorld), dFdy(vWorld)));
    if (dot(n, uEye - vWorld) < 0.0) n = -n;
    const vec3 light = normalize(vec3(0.45, 0.8, 0.35));
    float d = max(dot(n, light), 0.0);
    fragColor = vec4(vec3(0.90, 0.62, 0.40) * (0.22 + 0.78 * d), 1.0);
}
)";

// ---- the scene: the .hier views, the bunny, centred as the winner centres it -------------------------------------------

struct SceneData {
    std::vector<Triangle> centred;          ///< the bunny, centred on the origin (what NodeFeatures::Fill expects)
    BoundingBox bounds{};                   ///< the centred scene box
    float radius = 1.0f;                    ///< the scene radius R (half the box diagonal)
    float volume = 0.0f;                    ///< the scene box volume
    Vector3 toOrigin{};                     ///< the shift from the world frame to the centred frame
    spatial::HierarchicalDatasetHeader header{};
    std::vector<spatial::HierarchicalExportView> views;
};

[[nodiscard]] float BoxVolume(const BoundingBox& box) {
    const double dx = double(box.max.x) - double(box.min.x);
    const double dy = double(box.max.y) - double(box.min.y);
    const double dz = double(box.max.z) - double(box.min.z);
    if (!(dx > 0.0) || !(dy > 0.0) || !(dz > 0.0)) return 0.0f;
    return float(dx * dy * dz);
}

[[nodiscard]] float BoxArea(const BoundingBox& box) {
    const double dx = double(box.max.x) - double(box.min.x);
    const double dy = double(box.max.y) - double(box.min.y);
    const double dz = double(box.max.z) - double(box.min.z);
    if (!(dx >= 0.0) || !(dy >= 0.0) || !(dz >= 0.0)) return 0.0f;
    return float(2.0 * (dx * dy + dy * dz + dz * dx));
}

[[nodiscard]] BoundingBox TranslateBox(const BoundingBox& box, const Vector3& offset) {
    BoundingBox out{};
    out.min = { box.min.x + offset.x, box.min.y + offset.y, box.min.z + offset.z };
    out.max = { box.max.x + offset.x, box.max.y + offset.y, box.max.z + offset.z };
    return out;
}

[[nodiscard]] Camera3D CameraFromPoseRecord(const nosp::CameraPoseRecord& pose) {
    const double yaw = 2.0 * std::atan2(double(pose.rotY), double(pose.rotW));
    const double pitch = 2.0 * std::atan2(double(pose.rotX), double(pose.rotW));
    const double cp = std::cos(pitch);
    const Vector3 dir = { float(cp * std::cos(yaw)), float(std::sin(pitch)), float(cp * std::sin(yaw)) };

    Camera3D camera{};
    camera.position = { pose.posX, pose.posY, pose.posZ };
    camera.target = { pose.posX + dir.x, pose.posY + dir.y, pose.posZ + dir.z };
    const double dot = double(dir.y);
    camera.up = (std::fabs(dot) > 0.9995) ? Vector3{ 0.0f, 0.0f, -1.0f } : Vector3{ 0.0f, 1.0f, 0.0f };
    camera.fovy = pose.fov;
    camera.projection = CAMERA_PERSPECTIVE;
    return camera;
}

[[nodiscard]] Camera3D ShiftCamera(const Camera3D& camera, const Vector3& offset) {
    Camera3D out = camera;
    out.position = { camera.position.x + offset.x, camera.position.y + offset.y, camera.position.z + offset.z };
    out.target = { camera.target.x + offset.x, camera.target.y + offset.y, camera.target.z + offset.z };
    return out;
}

[[nodiscard]] bool LoadScene(const std::string& hierRelative, SceneData& out, std::string& error,
                             const std::string& meshRelative = kMesh) {
    const std::string hierPath = render::ResolveAssetPath(hierRelative);
    if (hierPath.empty()) {
        error = "missing input: " + hierRelative + " (the winner's view file; run the winner's flow first)";
        return false;
    }
    std::string readError;
    if (!spatial::HierarchicalDatasetFile::Read(hierPath, out.header, out.views, &readError)) {
        error = "cannot read " + hierRelative + ": " + readError;
        return false;
    }
    const render::MeshLoadResult mesh = render::LoadObjMesh(render::ResolveAssetPath(meshRelative));
    if (!mesh.ok || mesh.mesh.Empty()) {
        error = std::string("missing or unreadable mesh: ") + meshRelative;
        return false;
    }

    const std::span<const Triangle> world(mesh.mesh.triangles);
    const BoundingBox worldBounds = spatial::OptimalSliceEvaluator::ComputeSceneBounds(world);
    const Vector3 centre = { (worldBounds.min.x + worldBounds.max.x) * 0.5f, (worldBounds.min.y + worldBounds.max.y) * 0.5f,
                             (worldBounds.min.z + worldBounds.max.z) * 0.5f };
    out.toOrigin = { -centre.x, -centre.y, -centre.z };
    out.bounds = TranslateBox(worldBounds, out.toOrigin);
    const double dx = double(out.bounds.max.x) - double(out.bounds.min.x);
    const double dy = double(out.bounds.max.y) - double(out.bounds.min.y);
    const double dz = double(out.bounds.max.z) - double(out.bounds.min.z);
    out.radius = float(0.5 * std::sqrt(dx * dx + dy * dy + dz * dz));
    out.volume = BoxVolume(out.bounds);

    out.centred.assign(world.begin(), world.end());
    for (Triangle& tri : out.centred) {
        tri.v0 = { tri.v0.x + out.toOrigin.x, tri.v0.y + out.toOrigin.y, tri.v0.z + out.toOrigin.z };
        tri.v1 = { tri.v1.x + out.toOrigin.x, tri.v1.y + out.toOrigin.y, tri.v1.z + out.toOrigin.z };
        tri.v2 = { tri.v2.x + out.toOrigin.x, tri.v2.y + out.toOrigin.y, tri.v2.z + out.toOrigin.z };
    }
    return true;
}

// ---- nodes of one tree being built (the recursive_eval rules) ----------------------------------------------------------

struct BuiltNode {
    BoundingBox bounds{};
    std::vector<std::uint32_t> tris; ///< indices into the centred scene
    std::vector<std::uint32_t> rays; ///< indices into the view's ray grid
    std::uint32_t depth = 0;
    std::uint32_t parentRow = PartitionTree::kInvalidNode;
    std::uint32_t slot = 0;          ///< level-major position (root 0, children 2s+1 / 2s+2)
};

struct ViewContext {
    std::span<const Triangle> scene;
    std::span<const Ray> rays;
    Camera3D camera{};
    float sceneRadius = 1.0f;
    float sceneVolume = 0.0f;
    BoundingBox sceneBounds{};
};

/// The 24 lanes of one node (NodeFeatures::Fill, then the three caller-patched lanes as nosp_hier_features.py has them).
void FillNodeRow(const ViewContext& view, const BuiltNode& node, float* out) {
    std::vector<Triangle> subset;
    subset.reserve(node.tris.size());
    for (const std::uint32_t idx : node.tris) subset.push_back(view.scene[idx]);
    neural::NodeFeatures features;
    features.Fill(subset, node.bounds, view.camera, view.sceneRadius);
    features.values[20] = static_cast<float>(node.depth) / static_cast<float>(PartitionTree::kMaxDepth);
    features.values[22] = view.rays.empty() ? 0.0f
                                            : static_cast<float>(node.rays.size()) / static_cast<float>(view.rays.size());
    features.values[23] = (view.sceneVolume > 0.0f) ? BoxVolume(node.bounds) / view.sceneVolume : 0.0f;
    std::copy(std::begin(features.values), std::end(features.values), out);
}

/// Splits \p node by (axis, t) as the cost kernel will measure it. False for a one-sided split (a leaf for the kernel).
[[nodiscard]] bool SplitNode(const ViewContext& view, const BuiltNode& node, const NodeSplit& split, BuiltNode& left,
                             BuiltNode& right) {
    if (split.axis < 0 || split.axis > 2 || node.tris.empty()) return false;
    std::vector<std::uint32_t> order = node.tris;
    const spatial::SplitPlane plane = spatial::SplitPlane::AxisAligned(split.axis, node.bounds, split.t);
    std::uint32_t leftCount = 0;
    spatial::MeshSplitter::ClassifyTriangles(plane, view.scene, order, leftCount);
    if (leftCount == 0 || static_cast<std::size_t>(leftCount) >= order.size()) return false;
    const spatial::SplitStats stats = spatial::MeshSplitter::ComputeStats(view.scene, order, leftCount);

    std::vector<Ray> parentRays;
    parentRays.reserve(node.rays.size());
    for (const std::uint32_t idx : node.rays) parentRays.push_back(view.rays[idx]);
    auto filter = [&](const BoundingBox& box) {
        std::vector<std::uint32_t> kept;
        for (const std::uint32_t local : spatial::HierarchicalLabeler::FilterRaysToBox(parentRays, box)) {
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

/// Decides the splits of one level's rows; `out[r]` must be written for every frontier row.
using LevelStep = std::function<bool(const std::vector<BuiltNode>& rows, const std::vector<std::uint32_t>& frontier,
                                     std::vector<NodeSplit>& out)>;

struct Expansion {
    std::vector<NodeSplit> levelMajor; ///< 2^levels - 1 entries for BuildPredictedTree
    std::vector<BuiltNode> rows;       ///< every built node (root first; the children of every applied split)
};

/// Autoregressive expansion to \p levels split levels: the root is decided, its predicted split creates the real
/// children, those are decided, and so on. The last level's children are built too, as leaves, so they can be drawn.
[[nodiscard]] bool Expand(const ViewContext& view, std::uint32_t levels, const LevelStep& step, Expansion& out) {
    out.levelMajor.assign((1u << levels) - 1u, NodeSplit{});
    out.rows.clear();

    BuiltNode root{};
    root.bounds = view.sceneBounds;
    root.tris.resize(view.scene.size());
    std::iota(root.tris.begin(), root.tris.end(), 0u);
    root.rays.resize(view.rays.size());
    std::iota(root.rays.begin(), root.rays.end(), 0u);
    out.rows.push_back(std::move(root));

    std::vector<std::uint32_t> frontier = { 0u };
    std::vector<NodeSplit> decided;
    for (std::uint32_t level = 0; level < levels && !frontier.empty(); ++level) {
        decided.assign(out.rows.size(), NodeSplit{});
        if (!step(out.rows, frontier, decided)) return false;

        std::vector<std::uint32_t> next;
        for (const std::uint32_t r : frontier) {
            const NodeSplit split = decided[r];
            if (split.axis < 0 || split.axis > 2) continue; // predicted leaf
            BuiltNode left;
            BuiltNode right;
            if (!SplitNode(view, out.rows[r], split, left, right)) continue;
            out.levelMajor[out.rows[r].slot] = split;
            left.parentRow = r;
            right.parentRow = r;
            next.push_back(static_cast<std::uint32_t>(out.rows.size()));
            out.rows.push_back(std::move(left));
            next.push_back(static_cast<std::uint32_t>(out.rows.size()));
            out.rows.push_back(std::move(right));
        }
        frontier = std::move(next);
    }
    return true;
}

// ---- the networks ---------------------------------------------------------------------------------------------------

/// One loaded network and its persistent buffers (the batch is the graph's static size).
class ModelRuntime {
public:
    [[nodiscard]] bool Load(const std::string& resolvedPath, std::string& error) {
        predictor_ = std::make_unique<neural::RecursivePredictor>();
        if (!predictor_->Load(resolvedPath, &error)) return false;
        if (predictor_->UsingMockStep()) {
            error = "the network did not load: " + resolvedPath + " (the deterministic mock would be used)";
            return false;
        }
        batch_ = predictor_->GetConfig().maxNodes;
        if (batch_ < (1u << kLevels) - 1u) {
            error = "the network's batch is smaller than a depth-2 tree";
            return false;
        }
        nodeFeatures_.assign(std::size_t(batch_) * neural::kNodeFeatureCount, 0.0f);
        cameraFeatures_.assign(std::size_t(batch_) * neural::kCameraFeatureCount, 0.0f);
        parents_.assign(batch_, PartitionTree::kInvalidNode);
        hidden_.assign(std::size_t(batch_) * neural::kHiddenSize, 0.0f);
        stepOut_.assign(batch_, NodeSplit{});
        return true;
    }

    /// One StepLevel (one ONNX Run) over every built row; the frontier's rows are read back.
    [[nodiscard]] bool Step(const ViewContext& view, const neural::CameraFeatures& camera,
                            const std::vector<BuiltNode>& rows, const std::vector<std::uint32_t>& frontier,
                            std::vector<NodeSplit>& out) {
        if (!predictor_ || rows.size() > batch_) return false;
        std::fill(nodeFeatures_.begin(), nodeFeatures_.end(), 0.0f);
        std::fill(parents_.begin(), parents_.end(), PartitionTree::kInvalidNode);
        for (std::size_t r = 0; r < batch_; ++r) {
            std::copy(std::begin(camera.values), std::end(camera.values),
                      cameraFeatures_.data() + r * neural::kCameraFeatureCount);
        }
        for (std::size_t r = 0; r < rows.size(); ++r) {
            FillNodeRow(view, rows[r], nodeFeatures_.data() + r * neural::kNodeFeatureCount);
            parents_[r] = rows[r].parentRow;
        }
        if (!predictor_->StepLevel(nodeFeatures_, cameraFeatures_, parents_, hidden_, stepOut_)) return false;
        for (const std::uint32_t r : frontier) out[r] = stepOut_[r];
        return true;
    }

    [[nodiscard]] std::size_t Bytes() const noexcept {
        return (nodeFeatures_.capacity() + cameraFeatures_.capacity() + hidden_.capacity()) * sizeof(float) +
               parents_.capacity() * sizeof(std::uint32_t) + stepOut_.capacity() * sizeof(NodeSplit);
    }

private:
    std::unique_ptr<neural::RecursivePredictor> predictor_;
    std::uint32_t batch_ = 0;
    std::vector<float> nodeFeatures_, cameraFeatures_, hidden_;
    std::vector<std::uint32_t> parents_;
    std::vector<NodeSplit> stepOut_;
};

/// Longest axis of the node's box, t = 0.5 (the winners' depth-2 heuristic).
[[nodiscard]] bool HeuristicStep(const std::vector<BuiltNode>& rows, const std::vector<std::uint32_t>& frontier,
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
}

[[nodiscard]] float CoordOf(const Vector3& v, int axis) { return axis == 0 ? v.x : (axis == 1 ? v.y : v.z); }

[[nodiscard]] BoundingBox TriangleBox(const Triangle& t) {
    BoundingBox b{};
    b.min = { std::min({ t.v0.x, t.v1.x, t.v2.x }), std::min({ t.v0.y, t.v1.y, t.v2.y }), std::min({ t.v0.z, t.v1.z, t.v2.z }) };
    b.max = { std::max({ t.v0.x, t.v1.x, t.v2.x }), std::max({ t.v0.y, t.v1.y, t.v2.y }), std::max({ t.v0.z, t.v1.z, t.v2.z }) };
    return b;
}

void ExpandBox(BoundingBox& into, const BoundingBox& b) {
    into.min = { std::min(into.min.x, b.min.x), std::min(into.min.y, b.min.y), std::min(into.min.z, b.min.z) };
    into.max = { std::max(into.max.x, b.max.x), std::max(into.max.y, b.max.y), std::max(into.max.z, b.max.z) };
}

/// Binned surface-area heuristic over the node's triangles: 16 centroid bins per axis, the cheapest split by
/// area(left) * count(left) + area(right) * count(right). Returns axis -1 when no split exists.
[[nodiscard]] NodeSplit SahSplit(const ViewContext& view, const BuiltNode& node) {
    constexpr int kBins = 16;
    constexpr float kEmpty = std::numeric_limits<float>::max();
    NodeSplit best{ -1, 0.5f };
    if (node.tris.size() < 2) return best;
    float bestCost = std::numeric_limits<float>::infinity();
    for (int axis = 0; axis < 3; ++axis) {
        const float lo = CoordOf(node.bounds.min, axis);
        const float hi = CoordOf(node.bounds.max, axis);
        if (!(hi > lo)) continue;
        std::uint32_t count[kBins] = {};
        BoundingBox binBox[kBins];
        for (BoundingBox& b : binBox) {
            b.min = { kEmpty, kEmpty, kEmpty };
            b.max = { -kEmpty, -kEmpty, -kEmpty };
        }
        for (const std::uint32_t idx : node.tris) {
            const Triangle& tri = view.scene[idx];
            const float c = (CoordOf(tri.v0, axis) + CoordOf(tri.v1, axis) + CoordOf(tri.v2, axis)) / 3.0f;
            const int k = std::clamp(static_cast<int>((c - lo) / (hi - lo) * kBins), 0, kBins - 1);
            ++count[k];
            ExpandBox(binBox[k], TriangleBox(tri));
        }
        for (int s = 1; s < kBins; ++s) {
            BoundingBox leftBox{ { kEmpty, kEmpty, kEmpty }, { -kEmpty, -kEmpty, -kEmpty } };
            BoundingBox rightBox = leftBox;
            std::uint32_t nLeft = 0, nRight = 0;
            for (int k = 0; k < kBins; ++k) {
                if (k < s) {
                    nLeft += count[k];
                    if (count[k] > 0) ExpandBox(leftBox, binBox[k]);
                } else {
                    nRight += count[k];
                    if (count[k] > 0) ExpandBox(rightBox, binBox[k]);
                }
            }
            if (nLeft == 0 || nRight == 0) continue;
            const float cost = BoxArea(leftBox) * static_cast<float>(nLeft) + BoxArea(rightBox) * static_cast<float>(nRight);
            if (cost < bestCost) {
                bestCost = cost;
                best = NodeSplit{ axis, static_cast<float>(s) / static_cast<float>(kBins) };
            }
        }
    }
    return best;
}

[[nodiscard]] float FootprintOf(std::span<const Ray> rays, const BoundingBox& sceneBounds) {
    if (rays.empty()) return 0.0f;
    return static_cast<float>(spatial::HierarchicalLabeler::FilterRaysToBox(rays, sceneBounds).size()) /
           static_cast<float>(rays.size());
}

// ---- the recorded measure of idea 47 (nosp_pred_eval tree mode) ------------------------------------------------------------

using PlaneTable = std::array<spatial::SplitConstrainedBuilder::PlaneNode, 15>; ///< preorder slots of a depth-3 table

[[nodiscard]] double TraceTree(const spatial::FlatBVH& bvh, std::span<const Triangle> tris, std::span<const Ray> rays,
                               const SceneData& scene) {
    camera::ViewpointProfilerConfig cfg;
    cfg.ct = scene.header.ct;
    cfg.ci = scene.header.ci;
    return camera::ViewpointMetricProfiler::ProfileViewpoint(bvh, tris, rays, cfg).primaryCost;
}

/// The recorded 47 measure: the chosen tree is the fixed root, the network's two depth-1 splits forced in the builder's
/// preorder table (the lower child of the root in slot 1, the upper one in slot 8; a forced node's children are left to
/// SAH), and SAH below every node. The baseline is the SAH tree. Both are traced on the same rays with the frozen cost.
void MeasureRecorded47(const SceneData& scene, const Expansion& model, std::span<const Ray> rays, double& chosen,
                       double& baseline) {
    const std::span<const Triangle> tris(scene.centred);
    spatial::BuildConfig cfg{};
    spatial::BuildArena arena;
    arena.Reserve(static_cast<std::uint32_t>(tris.size()));

    PlaneTable planes{};
    if (!model.levelMajor.empty() && model.levelMajor[0].axis >= 0) {
        planes[0].axis = model.levelMajor[0].axis;
        planes[0].t = model.levelMajor[0].t;
        planes[0].present = true;
    }
    if (model.rows.size() >= 3 && planes[0].present) {
        const int axis = planes[0].axis;
        for (std::size_t c = 1; c <= 2; ++c) {
            const BuiltNode& child = model.rows[c];
            if (child.slot >= model.levelMajor.size()) continue;
            const NodeSplit split = model.levelMajor[child.slot];
            if (split.axis < 0 || split.axis > 2) continue;
            const float centre = (CoordOf(child.bounds.min, axis) + CoordOf(child.bounds.max, axis)) * 0.5f;
            const float sibling = (CoordOf(model.rows[3 - c].bounds.min, axis) + CoordOf(model.rows[3 - c].bounds.max, axis)) * 0.5f;
            const bool lower = centre < sibling;
            PlaneTable::value_type& slot = planes[lower ? 1 : 8];
            slot.axis = split.axis;
            slot.t = split.t;
            slot.present = true;
        }
    }
    const spatial::FlatBVH chosenBvh = spatial::SplitConstrainedBuilder::BuildWithSplitTree(tris, planes, cfg, arena);
    chosen = TraceTree(chosenBvh, tris, rays, scene);
    const spatial::FlatBVH sahBvh = spatial::SplitConstrainedBuilder::BuildDefaultSAH(tris, cfg, arena);
    baseline = TraceTree(sahBvh, tris, rays, scene);
}

// ---- the decision of one view -------------------------------------------------------------------------------------------

/// The trees of one camera: the model's (09 or 47) and the baseline's (heuristic or SAH), both depth 2.
struct ViewTrees {
    Expansion model;
    Expansion baseline;
    PartitionTree modelTree;
    PartitionTree baselineTree;
};

/// The model's expansion for the camera, and the baseline's. \p footprint is lane 11 (the record's, or computed).
[[nodiscard]] bool BuildViewTrees(const SceneData& scene, ModelRuntime& model, NodeWiseMode mode, const Camera3D& centred,
                                  std::span<const Ray> rays, float footprint, ViewTrees& out) {
    ViewContext ctx{};
    ctx.scene = scene.centred;
    ctx.rays = rays;
    ctx.camera = centred;
    ctx.sceneRadius = scene.radius;
    ctx.sceneVolume = scene.volume;
    ctx.sceneBounds = scene.bounds;

    neural::CameraFeatures camera;
    camera.Fill(centred, scene.bounds);
    camera.values[11] = footprint;

    const LevelStep modelStep = [&](const std::vector<BuiltNode>& rows, const std::vector<std::uint32_t>& frontier,
                                    std::vector<NodeSplit>& outSplits) {
        return model.Step(ctx, camera, rows, frontier, outSplits);
    };
    LevelStep modelLevel = modelStep;
    if (mode == NodeWiseMode::Hybrid47) {
        // 47: the root is the fixed plane for every view; the network decides the level below it.
        int call = 0;
        modelLevel = [&, call](const std::vector<BuiltNode>& rows, const std::vector<std::uint32_t>& frontier,
                               std::vector<NodeSplit>& outSplits) mutable {
            if (call++ == 0) {
                for (const std::uint32_t r : frontier) outSplits[r] = NodeSplit{ g_rootAxis47, g_rootT47 };
                return true;
            }
            return model.Step(ctx, camera, rows, frontier, outSplits);
        };
    }
    if (!Expand(ctx, kLevels, modelLevel, out.model)) return false;

    if (mode == NodeWiseMode::Node09) {
        if (!Expand(ctx, kLevels, HeuristicStep, out.baseline)) return false;
    } else {
        const LevelStep sahLevel = [&](const std::vector<BuiltNode>& rows, const std::vector<std::uint32_t>& frontier,
                                       std::vector<NodeSplit>& outSplits) {
            for (const std::uint32_t r : frontier) outSplits[r] = SahSplit(ctx, rows[r]);
            return true;
        };
        if (!Expand(ctx, kLevels, sahLevel, out.baseline)) return false;
    }
    out.modelTree = neural::BuildPredictedTree(out.model.levelMajor, kLevels);
    out.baselineTree = neural::BuildPredictedTree(out.baseline.levelMajor, kLevels);
    return true;
}

// ---- the feature ------------------------------------------------------------------------------------------------------

class NodeWiseFeature final : public SceneFeature {
public:
    explicit NodeWiseFeature(NodeWiseMode mode) : mode_(mode) {}

    const char* Id() const noexcept override { return mode_ == NodeWiseMode::Node09 ? "09" : "47"; }
    const char* Title() const noexcept override {
        return mode_ == NodeWiseMode::Node09 ? "09 + 59 recursive node-wise split predictor"
                                             : "47 + 61 hybrid global-local split";
    }
    const char* Summary() const noexcept override {
        return mode_ == NodeWiseMode::Node09
                   ? "One shared network predicts every node's split, level by level, and the predicted tree is drawn as boxes."
                   : "One fixed root split is used for every view, and the shared network chooses the splits below it.";
    }
    const char* Limit() const noexcept override {
        return mode_ == NodeWiseMode::Node09
                   ? "Counted cost, not time: 6.5 % cheaper than the longest-axis tree (ratio 0.932 to 0.939 over three seeds, idea 59), and its inference missed the 200 us budget."
                   : "Counted cost, not time: it costs about 1 % more than the binned SAH tree (ratio 1.010 to 1.011, idea 61), so SAH is shown as its baseline.";
    }

    bool Load(const scene::WinnerScene& /*scene*/, std::string& error, const ProgressFn& progress) override {
        Unload();
        if (!render::gl::api.loaded) {
            error = "the OpenGL 4.3 helpers are not loaded (gl::Load)";
            return false;
        }
        const ModelChoice* choice = ChooseModel(error);
        if (choice == nullptr) return false;
        // A session (interactive mode) replaces the recorded files by its own, same relative names, and the bunny by its mesh.
        const char* idea = mode_ == NodeWiseMode::Node09 ? "09" : "47";
        // 47's session labels its views in 02_labels; 09's in 02_hier-datagen (the recorded 47 reads 09's views).
        const std::string hierFile = dataroot::ResolveIdeaPath(
            idea, mode_ == NodeWiseMode::Node09 ? "02_hier-datagen/trees.hier" : "02_labels/trees.hier", kHier09);
        g_rootAxis47 = kFixedRootAxis47;
        g_rootT47 = kFixedRootT47;
        if (mode_ == NodeWiseMode::Hybrid47 && dataroot::ActiveFor(idea)) {
            std::ifstream rootIn(render::ResolveAssetPath(dataroot::ResolveIdeaPath(idea, "04_choose_root/root.json")));
            const std::string text((std::istreambuf_iterator<char>(rootIn)), std::istreambuf_iterator<char>());
            // {"axis": 1, "t": 0.4412, ...}: the two numbers the session's runner wrote
            const auto number = [&](const char* key, double& value) {
                const std::size_t at = text.find(std::string("\"") + key + "\"");
                if (at == std::string::npos) return false;
                const std::size_t colon = text.find(':', at);
                if (colon == std::string::npos) return false;
                value = std::atof(text.c_str() + colon + 1);
                return true;
            };
            double axis = 0.0, t = 0.0;
            if (!number("axis", axis) || !number("t", t)) {
                error = "your session's root.json has no axis and t";
                return false;
            }
            g_rootAxis47 = static_cast<int>(axis);
            g_rootT47 = static_cast<float>(t);
        }
        const std::string meshFile = dataroot::ResolveMeshPath(idea, kMesh);
        const std::string modelFile = dataroot::ResolveIdeaPath(
            idea, mode_ == NodeWiseMode::Node09 ? "04_train/seed1337/model.onnx" : "06_train_below_root/seed1337/model.onnx",
            choice->path);
        if (progress) progress(dataroot::ActiveFor(idea) ? "node-wise: reading your session's views and mesh"
                                                         : "node-wise: reading the 240 views and the bunny", 0.0f);
        if (!LoadScene(hierFile, scene_, error, meshFile)) return false;
        if (progress) progress("node-wise: loading the network", 0.5f);
        const std::string modelPath = render::ResolveAssetPath(modelFile);
        if (modelPath.empty()) {
            error = std::string("missing input: ") + modelFile;
            return false;
        }
        model_ = std::make_unique<ModelRuntime>();
        if (!model_->Load(modelPath, error)) return false;
        modelName_ = choice->name;

        if (progress) progress("node-wise: GPU buffers", 0.8f);
        std::vector<float> positions;
        positions.reserve(scene_.centred.size() * 9);
        for (const Triangle& t : scene_.centred) {
            for (const Vector3* v : { &t.v0, &t.v1, &t.v2 }) {
                positions.push_back(v->x);
                positions.push_back(v->y);
                positions.push_back(v->z);
            }
        }
        vertexCount_ = static_cast<int>(scene_.centred.size() * 3);
        program_ = rlLoadShaderProgram(kVertexShader, kFragmentShader);
        if (program_ == 0 || program_ == rlGetShaderIdDefault()) {
            program_ = 0;
            error = "the bunny shader failed to build (see the log above)";
            Unload();
            return false;
        }
        vpLoc_ = rlGetLocationUniform(program_, "uVp");
        eyeLoc_ = rlGetLocationUniform(program_, "uEye");
        vao_ = rlLoadVertexArray();
        rlEnableVertexArray(vao_);
        vbo_ = rlLoadVertexBuffer(positions.data(), static_cast<int>(positions.size() * sizeof(float)), false);
        rlSetVertexAttribute(0, 3, RL_FLOAT, false, 12, 0);
        rlEnableVertexAttribute(0);
        rlDisableVertexArray();
        if (vao_ == 0 || vbo_ == 0) {
            error = "GPU buffer creation failed";
            Unload();
            return false;
        }
        baselineName_ = mode_ == NodeWiseMode::Node09 ? "longest-axis tree, depth 2 (counted)"
                                                      : "SAH tree, all levels (counted, recorded measure)";
        stats_ = FrameStats{};
        stats_.objectsTotal = 1;
        stats_.trianglesDrawn = scene_.centred.size();
        baseline_ = FrameStats{};
        trace_ = std::getenv("NOSP_NODEWISE_TRACE") != nullptr;
        loaded_ = true;

        if (const char* check = std::getenv("NOSP_NODEWISE_CHECK"); check != nullptr && mode_ == NodeWiseMode::Node09) {
            std::string report;
            const bool ok = CheckNodeWise09AgainstWinner(report);
            std::printf("%s", report.c_str());
            if (!ok) {
                error = "the same-answers check failed (see the report above)";
                Unload();
                return false;
            }
        }
        if (const char* check = std::getenv("NOSP_NODEWISE_CHECK"); check != nullptr && mode_ == NodeWiseMode::Hybrid47) {
            std::string report;
            const bool ok = CheckHybrid47AgainstWinner(report);
            std::printf("%s", report.c_str());
            if (!ok) {
                error = "the same-answers check failed (see the report above)";
                Unload();
                return false;
            }
        }
        if (progress) progress("node-wise: ready", 1.0f);
        std::printf("[NOSP] %s extra memory: %.1f MB\n", Id(), static_cast<double>(ExtraMemoryBytes()) / kMiB);
        return true;
    }

    void Unload() override {
        if (vao_ != 0) rlUnloadVertexArray(vao_);
        if (vbo_ != 0) rlUnloadVertexBuffer(vbo_);
        if (program_ != 0) rlUnloadShaderProgram(program_);
        vao_ = vbo_ = program_ = 0;
        model_.reset();
        scene_ = SceneData{};
        rays_.clear();
        boxes_.clear();
        loaded_ = false;
    }

    std::size_t ExtraMemoryBytes() const noexcept override {
        std::size_t bytes = scene_.centred.capacity() * sizeof(Triangle) + scene_.views.capacity() * sizeof(spatial::HierarchicalExportView);
        for (const auto& v : scene_.views) bytes += v.label.nodes.capacity() * sizeof(spatial::LabelNode);
        bytes += rays_.capacity() * sizeof(Ray);
        bytes += boxes_.capacity() * sizeof(BoxDraw);
        bytes += static_cast<std::size_t>(vertexCount_) * 3 * sizeof(float);
        if (model_) bytes += model_->Bytes();
        return bytes;
    }

    void SetSun(Vector3) override {}

    void Decide(const Camera3D& camera, float aspect) override {
        if (!loaded_) return;
        const auto t0 = std::chrono::steady_clock::now();
        const Camera3D centred = ShiftCamera(camera, scene_.toOrigin);
        viewProj_ = PlainPipeline::ViewProjection(centred, aspect);
        eye_ = centred.position;
        nosp::camera::ViewpointMetricProfiler::GenerateRayGrid(centred, kRays, kAspect, rays_, 0);
        if (rays_.empty()) return;
        const float footprint = FootprintOf(rays_, scene_.bounds);
        ViewTrees trees;
        const bool ok = BuildViewTrees(scene_, *model_, mode_, centred, rays_, footprint, trees);
        stats_.decideUs = std::chrono::duration<double, std::micro>(std::chrono::steady_clock::now() - t0).count();
        if (!ok) return;

        // The counted costs: the same kernel and rays as the winners' measure. Not part of the decision time.
        const float ct = scene_.header.ct;
        const float ci = scene_.header.ci;
        double modelCost = 0.0;
        double baseCost = 0.0;
        if (mode_ == NodeWiseMode::Hybrid47) {
            MeasureRecorded47(scene_, trees.model, rays_, modelCost, baseCost);
            stats_.countedCostName = "traversal cost (counted, recorded measure: fixed root + net, SAH below, 64 x 64 rays)";
        } else {
            modelCost = neural::RecursiveTreeCost(scene_.centred, scene_.bounds, trees.modelTree, rays_, ct, ci);
            baseCost = neural::RecursiveTreeCost(scene_.centred, scene_.bounds, trees.baselineTree, rays_, ct, ci);
            stats_.countedCostName = "traversal cost (counted, depth 2, 64 x 64 rays)";
        }
        stats_.countedCost = modelCost;
        baseline_.countedCost = baseCost;
        baseline_.countedCostName = baselineName_;

        boxes_.clear();
        std::vector<bool> parent(trees.model.rows.size(), false);
        for (std::size_t r = 1; r < trees.model.rows.size(); ++r) parent[trees.model.rows[r].parentRow] = true;
        std::size_t leaves = 0;
        for (std::size_t r = 0; r < trees.model.rows.size(); ++r) {
            const BuiltNode& node = trees.model.rows[r];
            boxes_.push_back(BoxDraw{ node.bounds, node.depth });
            if (!parent[r]) ++leaves;
        }
        if (trace_) std::printf("[NOSP] %s counted: model %.0f, baseline %.0f, ratio %.4f, leaves %zu\n", Id(), static_cast<double>(modelCost), static_cast<double>(baseCost), baseCost > 0.0f ? static_cast<double>(modelCost / baseCost) : 0.0, leaves);
        stats_.objectsKept = 1;
        stats_.objectsTotal = 1;
        stats_.groupsDrawn = leaves;
        stats_.trianglesDrawn = scene_.centred.size();
    }

    void Submit() override {
        if (!loaded_) return;
        rlDrawRenderBatchActive();
        timer_.Begin();
        rlEnableDepthTest();
        rlEnableBackfaceCulling();
        rlEnableShader(program_);
        rlSetUniformMatrix(vpLoc_, viewProj_);
        const float eye[3] = { eye_.x, eye_.y, eye_.z };
        rlSetUniform(eyeLoc_, eye, RL_SHADER_UNIFORM_VEC3, 1);
        rlEnableVertexArray(vao_);
        rlDrawVertexArray(0, vertexCount_);
        rlDisableVertexArray();
        rlDisableShader();
        DrawBoxes();
        timer_.End();
        stats_.gpuUs = timer_.LastMicroseconds();
    }

    const FrameStats& Stats() const noexcept override { return stats_; }
    const FrameStats* OwnBaselineStats() const noexcept override { return &baseline_; }
    const char* OwnBaselineName() const noexcept override { return baselineName_; }

    bool OwnScene() const noexcept override { return true; }
    std::size_t OwnPathLength() const noexcept override { return scene_.views.size(); }
    bool CameraAt(std::size_t frame, Camera3D& out) const noexcept override {
        if (frame >= scene_.views.size()) return false;
        out = CameraFromPoseRecord(scene_.views[frame].pose);
        return true;
    }

private:
    struct BoxDraw {
        BoundingBox bounds{};
        std::uint32_t depth = 0;
    };

    /// The predicted tree's boxes, one colour per level, as lines through the same view-projection.
    void DrawBoxes() {
        if (boxes_.empty()) return;
        const Matrix savedProjection = rlGetMatrixProjection();
        const Matrix savedModelview = rlGetMatrixModelview();
        rlDrawRenderBatchActive();
        rlSetMatrixProjection(viewProj_);
        rlSetMatrixModelview(MatrixIdentity());
        rlBegin(RL_LINES);
        for (const BoxDraw& box : boxes_) {
            const BoundingBox& b = box.bounds;
            const Vector3 c[8] = { { b.min.x, b.min.y, b.min.z }, { b.max.x, b.min.y, b.min.z }, { b.max.x, b.max.y, b.min.z },
                                   { b.min.x, b.max.y, b.min.z }, { b.min.x, b.min.y, b.max.z }, { b.max.x, b.min.y, b.max.z },
                                   { b.max.x, b.max.y, b.max.z }, { b.min.x, b.max.y, b.max.z } };
            const int edges[12][2] = { { 0, 1 }, { 1, 2 }, { 2, 3 }, { 3, 0 }, { 4, 5 }, { 5, 6 },
                                       { 6, 7 }, { 7, 4 }, { 0, 4 }, { 1, 5 }, { 2, 6 }, { 3, 7 } };
            const unsigned char* col = kLevelColour[std::min<std::uint32_t>(box.depth, 2u)];
            for (const auto& e : edges) {
                rlColor4ub(col[0], col[1], col[2], 255);
                rlVertex3f(c[e[0]].x, c[e[0]].y, c[e[0]].z);
                rlVertex3f(c[e[1]].x, c[e[1]].y, c[e[1]].z);
            }
        }
        rlEnd();
        rlDrawRenderBatchActive();
        rlSetMatrixProjection(savedProjection);
        rlSetMatrixModelview(savedModelview);
    }

    [[nodiscard]] const ModelChoice* ChooseModel(std::string& error) const {
        const char* env = std::getenv("NOSP_NODEWISE_MODEL");
        const ModelChoice* table = mode_ == NodeWiseMode::Node09 ? kChoices09 : kChoices47;
        const std::size_t n = 2;
        if (dataroot::HasActiveSession() && dataroot::ActiveFor(table[0].setting)) {
            // A session: its idea picks the entry (09 or 59, 47 or 61); the environment variable does not apply.
            return dataroot::ActiveSession().idea == table[1].setting ? &table[1] : &table[0];
        }
        if (env == nullptr || *env == '\0') return &table[0];
        for (std::size_t i = 0; i < n; ++i) {
            if (std::string(env) == table[i].setting) return &table[i];
        }
        error = std::string("NOSP_NODEWISE_MODEL must be ") + table[0].setting + " or " + table[1].setting + " (got \"" + env + "\")";
        return nullptr;
    }

    NodeWiseMode mode_;
    SceneData scene_;
    std::unique_ptr<ModelRuntime> model_;
    std::vector<Ray> rays_;
    std::vector<BoxDraw> boxes_;
    Matrix viewProj_{};
    Vector3 eye_{};
    FrameStats stats_{};
    FrameStats baseline_{};
    const char* modelName_ = "";
    const char* baselineName_ = "";
    render::gl::GpuTimer timer_;
    unsigned int program_ = 0, vao_ = 0, vbo_ = 0;
    int vertexCount_ = 0;
    int vpLoc_ = -1, eyeLoc_ = -1;
    bool loaded_ = false;
    bool trace_ = false; ///< NOSP_NODEWISE_TRACE: print each frame's counted costs (not a result)
};

// ---- the same-answers check against winner 09's recorded per-view costs ---------------------------------------------

[[nodiscard]] bool ReadText(const std::string& path, std::string& out) {
    std::ifstream in(path, std::ios::binary);
    if (!in) return false;
    std::ostringstream ss;
    ss << in.rdbuf();
    out = ss.str();
    return true;
}

[[nodiscard]] bool NumberAfter(const std::string& text, const char* key, std::size_t from, std::size_t to, double& out) {
    const std::string k = std::string("\"") + key + "\":";
    const std::size_t at = text.find(k, from);
    if (at == std::string::npos || at >= to) return false;
    out = std::strtod(text.c_str() + at + k.size(), nullptr);
    return true;
}

} // namespace

bool CheckNodeWise09AgainstWinner(std::string& report) {
    std::ostringstream out;
    SceneData scene;
    std::string error;
    if (!LoadScene(kHier09, scene, error)) {
        report = "same-answers check: " + error + "\n";
        return false;
    }
    const std::string modelPath = render::ResolveAssetPath(kModel09);
    const std::string rowsPath = render::ResolveAssetPath(kRows09);
    std::string rowsText;
    if (modelPath.empty() || rowsPath.empty() || !ReadText(rowsPath, rowsText)) {
        report = "same-answers check: missing input (the 09 network or its rows.json)\n";
        return false;
    }
    ModelRuntime model;
    if (!model.Load(modelPath, error)) {
        report = "same-answers check: " + error + "\n";
        return false;
    }

    std::size_t checked = 0, mismatches = 0, footprintDiff = 0;
    double worst = 0.0;
    const auto close = [&](double a, double b) {
        const double diff = std::fabs(a - b);
        worst = std::max(worst, diff / std::max(1.0, std::fabs(b)));
        return diff <= 1e-5 * std::max(1.0, std::fabs(b));
    };

    std::size_t pos = rowsText.find("\"view\":");
    while (pos != std::string::npos) {
        const std::size_t next = rowsText.find("\"view\":", pos + 7);
        const std::size_t end = (next == std::string::npos) ? rowsText.size() : next;
        const bool seed1337 = rowsText.find("seed1337", pos) < end;
        double viewD = 0, levelsD = 0, baselineD = 0, heurD = 0;
        if (seed1337 && NumberAfter(rowsText, "view", pos, end, viewD) && NumberAfter(rowsText, "cost_levels", pos, end, levelsD) &&
            NumberAfter(rowsText, "cost_baseline", pos, end, baselineD) && NumberAfter(rowsText, "cost_heuristic", pos, end, heurD)) {
            const std::size_t v = static_cast<std::size_t>(viewD);
            if (v < scene.views.size()) {
                const Camera3D centred = ShiftCamera(CameraFromPoseRecord(scene.views[v].pose), scene.toOrigin);
                std::vector<Ray> rays;
                nosp::camera::ViewpointMetricProfiler::GenerateRayGrid(centred, kRays, kAspect, rays, 0);
                const float computed = FootprintOf(rays, scene.bounds);
                if (std::fabs(computed - scene.views[v].label.footprint) > 1e-6f) ++footprintDiff;
                ViewTrees trees;
                // The check mirrors the winner's tool: lane 11 is the record's footprint.
                const bool ok = BuildViewTrees(scene, model, NodeWiseMode::Node09, centred, rays, scene.views[v].label.footprint, trees);
                if (ok) {
                    const float ct = scene.header.ct, ci = scene.header.ci;
                    const double levels = neural::RecursiveTreeCost(scene.centred, scene.bounds, trees.modelTree, rays, ct, ci);
                    const double heur = [&] {
                        Expansion h;
                        ViewContext ctx{};
                        ctx.scene = scene.centred;
                        ctx.rays = rays;
                        ctx.camera = centred;
                        ctx.sceneRadius = scene.radius;
                        ctx.sceneVolume = scene.volume;
                        ctx.sceneBounds = scene.bounds;
                        if (!Expand(ctx, kLevels, HeuristicStep, h)) return -1.0;
                        return static_cast<double>(neural::RecursiveTreeCost(
                            scene.centred, scene.bounds, neural::BuildPredictedTree(h.levelMajor, kLevels), rays, ct, ci));
                    }();
                    // The depth-1 tree: the model's own root split alone (the winner's baseline).
                    const double depth1 = [&] {
                        Expansion d1;
                        ViewContext ctx{};
                        ctx.scene = scene.centred;
                        ctx.rays = rays;
                        ctx.camera = centred;
                        ctx.sceneRadius = scene.radius;
                        ctx.sceneVolume = scene.volume;
                        ctx.sceneBounds = scene.bounds;
                        neural::CameraFeatures cam;
                        cam.Fill(centred, scene.bounds);
                        cam.values[11] = scene.views[v].label.footprint;
                        const LevelStep step = [&](const std::vector<BuiltNode>& rows, const std::vector<std::uint32_t>& frontier,
                                                   std::vector<NodeSplit>& outSplits) {
                            return model.Step(ctx, cam, rows, frontier, outSplits);
                        };
                        if (!Expand(ctx, 1u, step, d1)) return -1.0;
                        return static_cast<double>(neural::RecursiveTreeCost(
                            scene.centred, scene.bounds, neural::BuildPredictedTree(d1.levelMajor, 1u), rays, ct, ci));
                    }();
                    const bool same = close(levels, levelsD) && close(depth1, baselineD) && close(heur, heurD);
                    ++checked;
                    if (!same) ++mismatches;
                    out << "view " << v << ": depth2 " << levels << " (winner " << levelsD << "), depth1 " << depth1 << " (winner "
                        << baselineD << "), heuristic " << heur << " (winner " << heurD << ")" << (same ? "" : "  DIFFERENT") << "\n";
                } else {
                    ++mismatches;
                    out << "view " << v << ": the model step failed\n";
                }
            }
        }
        pos = next;
    }
    out << "same-answers 09 (seed 1337): views checked " << checked << ", cost differences " << mismatches
        << ", worst relative difference " << worst << ", footprint lane computed vs record differs on " << footprintDiff
        << " views\n";
    report = out.str();
    return checked > 0 && mismatches == 0;
}

bool CheckHybrid47AgainstWinner(std::string& report) {
    // The winner's own per-view costs for the held-out views of seed 1337 (09_parity/seed1337_H1.csv): the SAH tree's
    // rebuilt cost (sah_cost_rebuilt) and the H1 tree's measured cost (pred_cost), both nosp_pred_eval's measure.
    constexpr const char* kCsv47 = "winning_ideas/_output/47_hybrid_global_local_split/full/08_score_arms/seed1337_H1_views.csv";
    std::ostringstream out;
    SceneData scene;
    std::string error;
    if (!LoadScene(kHier09, scene, error)) {
        report = "same-answers check 47: " + error + "\n";
        return false;
    }
    const std::string modelPath = render::ResolveAssetPath(kModel47);
    const std::string csvPath = render::ResolveAssetPath(kCsv47);
    std::string csvText;
    if (modelPath.empty() || csvPath.empty() || !ReadText(csvPath, csvText)) {
        report = "same-answers check 47: missing input (the 47 network or its parity csv)\n";
        return false;
    }
    ModelRuntime model;
    if (!model.Load(modelPath, error)) {
        report = "same-answers check 47: " + error + "\n";
        return false;
    }
    std::size_t checked = 0, mismatches = 0;
    double worst = 0.0;
    std::istringstream lines(csvText);
    std::string line;
    while (std::getline(lines, line)) {
        if (!line.empty() && line.back() == '') line.pop_back();
        if (line.empty() || line[0] == '#' || line.rfind("view_id", 0) == 0) continue;
        std::vector<std::string> f;
        std::istringstream cells(line);
        for (std::string cell; std::getline(cells, cell, ',');) f.push_back(cell);
        if (f.size() < 6) continue;
        const std::size_t v = static_cast<std::size_t>(std::strtoul(f[0].c_str(), nullptr, 10));
        const double sahRecorded = std::strtod(f[3].c_str(), nullptr);
        const double predRecorded = std::strtod(f[5].c_str(), nullptr);
        if (v >= scene.views.size()) continue;
        const Camera3D centred = ShiftCamera(CameraFromPoseRecord(scene.views[v].pose), scene.toOrigin);
        std::vector<Ray> rays;
        nosp::camera::ViewpointMetricProfiler::GenerateRayGrid(centred, kRays, kAspect, rays, 0);
        ViewTrees trees;
        if (!BuildViewTrees(scene, model, NodeWiseMode::Hybrid47, centred, rays, scene.views[v].label.footprint, trees)) {
            ++mismatches;
            out << "view " << v << ": the model step failed\n";
            continue;
        }
        double chosen = 0.0, baseline = 0.0;
        MeasureRecorded47(scene, trees.model, rays, chosen, baseline);
        const auto close = [&](double a, double b) {
            const double diff = std::fabs(a - b);
            worst = std::max(worst, diff / std::max(1.0, std::fabs(b)));
            return diff <= 1e-5 * std::max(1.0, std::fabs(b));
        };
        const bool same = close(chosen, predRecorded) && close(baseline, sahRecorded);
        ++checked;
        if (!same) ++mismatches;
        out << "view " << v << ": H1 " << chosen << " (winner " << predRecorded << "), SAH " << baseline << " (winner "
            << sahRecorded << ")" << (same ? "" : "  DIFFERENT") << "\n";
    }
    out << "same-answers 47 (seed 1337 H1 csv): views checked " << checked << ", cost differences " << mismatches
        << ", worst relative difference " << worst << "\n";
    report = out.str();
    return checked > 0 && mismatches == 0;
}

std::unique_ptr<SceneFeature> MakeNodeWiseCore(NodeWiseMode mode) { return std::make_unique<NodeWiseFeature>(mode); }

} // namespace nosp::features
