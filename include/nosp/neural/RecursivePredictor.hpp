#pragma once

// RecursivePredictor — batched per-level recursive node-split predictor plus the
// composite traversal-cost kernel for arbitrary binary partition trees.
//
// Contract: playground/09_recursive_node_wise_predictor/CONTRACT.md (§1 cost
// metric, §2.2 API, §4 ONNX graph). Backlog entry `recursive-node-wise-predictor`,
// plan Stage 1 (cost kernel / data path) and Stage 3 (ORT runtime, latency).
//
// WHY THE COST KERNEL LIVES HERE. `RecursiveTreeCost` is the ONE measure every
// number in the recursive-predictor flow uses; it reproduces the shipped
// engine's `C = ct * boxTests + ci * triTests` (TraversalKernel.hpp /
// ViewpointMetrics) for a tree the engine never builds, by DIRECT SIMULATION.
// It never sums `LabelNode::cost` fields — those are per-node measurements of a
// different (greedy, ray-filtered) recursion.
//
// --- Cost accounting (CONTRACT §1), stated exactly as implemented -------------
//
// The shipped kernel charges ONE box test for every node it POPS, and only rays
// that penetrate a node's box push that node's two children. Per node:
//
//     boxTests(node) = |rays that pop node|
//     triTests(leaf) = |T_leaf| * |rays penetrating the leaf box|
//
// A ray pops a node only if it REACHED that node, so summed over a binary tree
// this is exactly
//
//     boxTests = |rays|          (the root is popped by EVERY ray it is given,
//                                 hit or miss: TraceRaySet pushes node 0 for every
//                                 ray and increments the counter before the slab
//                                 test — see TraversalKernel.hpp TraverseRay<Count>)
//              + 2 * |R_pen(n)|  for every internal node n
//     triTests = sum over leaves of |T_leaf| * |R_pen(leaf)|
//
// and the recursive formulation `cost(T,R) = ct*|R|*2 + cost(T_left, R_left) +
// cost(T_right, R_right)` (with `R` the rays penetrating that node's own tight
// AABB) describes every INTERNAL node's own contribution, while the root's own
// pop is the separate top-level term `ct * |rays|`.
//
// WHY `|rays|` AND NOT `|R_scene|` — MEASURED, not reasoned. On the parity scene
// with a 16x16 grid (256 rays, of which only 16 penetrate the scene AABB)
// `ProfileViewpoint(BuildWithSplit(...))` reports boxTests = 288 = 256 + 2*16 and
// triTests = 16, and the repository-primitive hand simulation in the suite
// (`FilterRaysToBox` + `ClassifyTriangles` + `ComputeStats`) reproduces both
// counts exactly. The 256 term can only be the root pop charged once per ray in
// the span, including the 240 rays that miss it. Charging only the penetrating
// subset instead gives 67.2 against the profiler's 307.2 — a 4.6x miss — so the
// whole span is what the shipped kernel measures. (The ray-grid origins lie on
// the near plane, which is why so few rays reach a 2.4-unit-wide scene from a
// camera 6 units away; that geometry does not change the accounting.)
//
// Leaf tri tests are counted per RAY FILTER, without the traversal kernel's
// `tMax` shrink: once a ray has hit a nearer primitive, the kernel's slab test
// can reject a later leaf entirely and test none of its triangles. That pruning
// is a property of closest-hit traversal, not of the partition, and it cannot
// change the ORDER of two candidate trees; on the parity scene (and on any scene
// where the far child's box starts before the nearest hit) it does not fire, so
// the two figures agree exactly there.
//
// Triangle classification is `MeshSplitter::ClassifyTriangles` over
// `SplitPlane::AxisAligned(axis, nodeBounds, t)` (`h >= 0` is the child[0] side),
// child boxes are `MeshSplitter::ComputeStats`' tight vertex AABBs, and ray
// penetration is the slab test `HierarchicalLabeler::FilterRaysToBox`
// documents (open forward half, `t` in [0, 1e30f], an origin inside the box
// penetrates). FilterRaysToBox itself returns a fresh `std::vector` per call —
// it is the SEMANTIC reference reused here, not the allocation path: this file
// mirrors its slab test into preallocated buffers so the kernel stays
// allocation-free after warm-up, as CONTRACT §2.2 requires.
//
// --- Feature vectors (CONTRACT §3.3) -----------------------------------------
//
// `NodeFeatures::Fill` / `CameraFeatures::Fill` fill the frozen 24/12 lanes in
// the frozen order. Three lanes need information the frozen signatures do not
// carry; they are documented on each function and are meant to be patched by the
// caller through the public `values` array (the eval CLI does exactly that from
// the `.hier` record):
//   * lane 20 (node depth / maxDepth), lane 22 (rayCount / (rays*rays)) — both
//     come from the label record, not from geometry;
//   * lane 11 of the camera vector (the view record's footprint) — likewise.
// The remaining "unknown" default is 0.0f, which is also the value §3.3
// prescribes for a degenerate/absent quantity (node volume 0 when a volume is
// non-positive).
//
// All geometry handed to `Fill` is expected in a SCENE-CENTRED frame (origin =
// scene centre), which is what "relative to the scene centre" in §3.3 means for
// a signature that carries only the scene radius. `nosp_recursive_eval`
// translates mesh, node boxes and camera by -sceneCentre before calling.

#include "nosp/Core.hpp"
#include "nosp/spatial/MeshSplitter.hpp"    // SplitPlane / SplitStats
#include "nosp/spatial/TraversalKernel.hpp" // Triangle

#include <cstddef>
#include <cstdint>
#include <filesystem>
#include <memory>
#include <span>
#include <string>
#include <vector>

namespace nosp::neural {

/// One predicted split of one node.
///
/// NOTE ON TYPE SPELLINGS: CONTRACT §2.2 writes the raylib PODs as
/// `nosp::spatial::BoundingBox` / `nosp::spatial::Ray` / `nosp::spatial::Camera3D`.
/// Those qualified names do not name a type (qualified namespace lookup does not
/// extend to the global namespace, where raylib declares them), so this header
/// uses the same entities unqualified — exactly the spelling every other
/// repository header uses. The types are identical.
struct NodeSplit {
    std::int32_t axis = -1;      ///< -1 => leaf, 0..2 => X/Y/Z
    float        t    = 0.5f;    ///< normalized offset within the node's own AABB
};

/// Flat, preorder-indexed partition tree (root = 0; child indices > parent's).
///
/// `child` holds two entries per node, so `child[2*i]` / `child[2*i + 1]` are
/// node `i`'s slots (`kInvalidNode` for a node without children). A node is a
/// LEAF iff `splits[i].axis < 0`.
struct PartitionTree {
    static constexpr std::uint32_t kInvalidNode = 0xFFFFFFFFu;
    /// Maximum number of split levels. `levels = L` expands the first `L`
    /// levels: the tree holds `2^(L+1) - 1` records or fewer, of which
    /// `2^L - 1` are internal. The graph's static batch `Config::maxNodes`
    /// must therefore cover `2^L - 1` rows.
    static constexpr std::uint32_t kMaxDepth    = 4;

    std::vector<NodeSplit>     splits;   ///< splits[i]; axis < 0 => node i is a leaf
    std::vector<std::uint32_t> parent;   ///< parent[i]; kInvalidNode for the root
    std::vector<std::uint32_t> child;    ///< 2 entries per node, kInvalidNode for leaves
    std::uint32_t              depth = 0;///< number of split levels actually present
};

/// FROZEN cost measure (CONTRACT §1), by direct simulation of the shipped
/// kernel's box/triangle test counts. Allocation-free after warm-up: the scratch
/// buffers are thread-local and only ever GROW, so repeated calls with the same
/// (or smaller) scene/ray sizes perform no heap traffic at all.
///
/// Degenerate handling: a node whose split would leave one side empty (or which
/// carries an out-of-range axis / a missing child link) is measured as a LEAF,
/// matching `SplitConstrainedBuilder::BuildWithSplit`'s single-leaf fallback for
/// an empty forced root and the labeler's degenerate-split guard.
[[nodiscard]] float RecursiveTreeCost(
    std::span<const nosp::spatial::Triangle> scene,
    const BoundingBox&                       sceneBounds,
    const PartitionTree&                     tree,
    std::span<const Ray>                     rays,
    float ct = 1.0f, float ci = 1.2f);

/// Build the depth-`levels` tree implied by per-node (axis, t) predictions.
///
/// `levelMajorSplits` is LEVEL-MAJOR (heap order: node k's children are
/// 2k+1 / 2k+2), which is NOT preorder once a tree has a depth-2 level: entry 0
/// is the root, entries [1, 3) the depth-1 nodes (left, right), entries [3, 7)
/// the depth-2 nodes, and so on. Entries past the span, or with
/// `axis` outside [-1, 2], are read as leaves, which collapses that subtree and
/// is why the result may hold fewer than `2^(levels+1) - 1` records.
///
/// Only the first `min(levels, kMaxDepth)` levels are expanded; offsets are
/// clamped into [0, 1] (a non-finite offset becomes 0). `depth` is the number of
/// split levels actually present, so an all-leaf prediction yields a single-node
/// tree with `depth == 0`.
[[nodiscard]] PartitionTree BuildPredictedTree(
    std::span<const NodeSplit> levelMajorSplits, std::uint32_t levels);

/// ADDITIVE (not in CONTRACT §2.2). Level-major slot of every batch row, from
/// the parent links alone: row 0 is the root (slot 0); a row's first child in
/// row order takes slot 2s+1 (child[0]), its second 2s+2 (child[1]) — the
/// first-free-slot rule HierarchicalDatasetFile::Read wires. Rows whose parent
/// is kInvalidNode (other than row 0), not an earlier row, unmapped, or already
/// has two children get kInvalidNode. Allocation-free; this is how `Predict`
/// turns a preorder (or any parent-before-child) batch into BuildPredictedTree's
/// level-major input.
void AssignTreeSlots(std::span<const std::uint32_t> parentIndex,
                     std::span<std::uint32_t>       outSlots) noexcept;

/// Node features of one node (mirrors nosp_hier_features.py exactly, §3.3).
inline constexpr std::size_t kNodeFeatureCount   = 24;
inline constexpr std::size_t kCameraFeatureCount = 12;
inline constexpr std::size_t kHiddenSize         = 64;

/// `features[24]`, frozen order (CONTRACT §3.3):
///
///     0-2   local AABB centre / R
///     3-5   local AABB extents (max - min) / R
///     6     primitive count / 1000
///     7-9   centroid of the node's triangle vertices / R
///     10-15 upper triangle of the 3x3 covariance of those vertices
///           (xx, yy, zz, xy, xz, yz) / R^2
///     16-18 dominant PCA eigenvector (unit, sign-canonicalized: first
///           non-zero component positive; ties -> lowest index wins)
///     19    sqrt(largest eigenvalue) / R
///     20    node depth / maxDepth  [CALLER-PATCHED: see below]
///     21    projected screen size (AABB diagonal through the camera's vertical
///           FOV at the node centre distance), clipped to [0, 1]
///     22    rayCount / (rays * rays)  [CALLER-PATCHED]
///     23    node volume / scene volume, 0 when either volume <= 0
///                                                              [CALLER-PATCHED]
struct NodeFeatures {
    float values[kNodeFeatureCount]{};

    /// Fill every lane computable from geometry. `tris` is the node's own
    /// triangle subset, `nodeBounds` its tight AABB, `sceneRadius` the scene
    /// bounding radius R (half the scene AABB diagonal, the radius
    /// `nosp::render::MeshData::BoundingRadius` reports). Geometry is expected
    /// in a scene-centred frame (see the file comment).
    ///
    /// Lanes 20, 22 and 23 have no input here: they are left at 0.0f — the
    /// documented value for an absent quantity, and `rayCount == 0` / `depth ==
    /// 0` are real values for an unmeasured node — and the caller patches them
    /// from the label record through the public `values` array. A sceneVolume of
    /// 0 keeps lane 23 at 0 by the §3.3 rule.
    void Fill(std::span<const nosp::spatial::Triangle> tris,
              const BoundingBox&                      nodeBounds,
              const Camera3D&                         camera,
              float                                   sceneRadius) noexcept;
};

/// `values[12]` camera descriptor (CONTRACT §3.3):
///
///     0-2   camera position relative to the scene centre / R
///     3-5   normalized look direction
///     6-8   normalized up
///     9     distance to the scene centre / R
///     10    fovy in radians
///     11    footprint of the view record  [CALLER-PATCHED]
struct CameraFeatures {
    float values[kCameraFeatureCount]{};

    /// R is the scene bounding radius (half the scene AABB diagonal). Lane 11
    /// (the record's footprint) is a per-view label, not a function of the
    /// camera: it is left at 0.0f and patched by the caller.
    void Fill(const Camera3D& camera, const BoundingBox& sceneBounds) noexcept;
};

/// Batched, per-level recursive inference (sub-task `batched-node-inference`).
///
/// Contract: the ONNX graph is UNROLLED over a STATIC shape ([maxNodes, ...])
/// and is invoked ONCE PER LEVEL, never once per node. One `StepLevel` call is
/// exactly one `Ort::Session::Run` over the whole batch and performs ZERO heap
/// allocations after warm-up (persistent input/output buffers, pre-created
/// `Ort::Value`s, the `Value* / size` Run overload).
///
/// Batch layout (frozen by the API): `nodeFeatures`, `cameraFeatures` and
/// `parentIndex` describe ONE tree, row 0 = the root, every other row's parent
/// at a lower row (preorder for a label tree). The graph is order-agnostic — it
/// gathers each row's parent by index — and `Predict` recovers each row's tree
/// slot from the parent links (first child = child[0]), so a caller never
/// re-lays-out a batch between levels.
///
/// `hiddenInOut` is the caller-owned hidden state buffer (h_parent -> h_child).
/// CONTRACT §4's exported graph declares exactly three inputs — `node_features`,
/// `camera_features`, `parent_index` — and exactly three outputs, with no hidden
/// tensor, so a conforming graph cannot consume or produce this buffer: the
/// recurrence is internal to the graph's unrolled body. The predictor therefore
/// validates the buffer's size and leaves its contents untouched; a graph that
/// declared a hidden tensor would be rejected by `Load` as a §4 contract
/// violation (extra input/output).
class RecursivePredictor {
public:
    struct Config {
        std::uint32_t maxNodes   = 15;   ///< static batch N of the exported graph (D = 4)
        std::uint32_t levels     = 4;    ///< unrolled levels in the graph
        std::uint32_t maxDepth   = 4;
        std::uint32_t warmupRuns = 8;
    };

    RecursivePredictor();
    /// ADDITIVE (not in CONTRACT §2.2, which freezes only the default
    /// constructor): the same construction with an explicit Config, so the
    /// frozen defaults are not the only reachable configuration.
    explicit RecursivePredictor(const Config& config);
    ~RecursivePredictor();
    RecursivePredictor(RecursivePredictor&&) noexcept;
    RecursivePredictor& operator=(RecursivePredictor&&) noexcept;
    RecursivePredictor(const RecursivePredictor&)            = delete;
    RecursivePredictor& operator=(const RecursivePredictor&) = delete;

    /// The configuration this instance was built with.
    [[nodiscard]] const Config& GetConfig() const noexcept;

    /// True when the step function is the deterministic MOCK baseline, false when
    /// a real ONNX Runtime session is installed.
    ///
    /// ADDITIVE (CONTRACT §2.2 freezes no runtime query). It exists so a consumer
    /// can LABEL a measured number instead of presenting it as something it is
    /// not: the `depth-latency-budget` sub-task is met only by a measured ONNX
    /// number, and CONTRACT §3.6 requires the CLI's `LATENCY_JSON.runtime` field
    /// to name the path actually measured. `true` before any successful `Load`.
    [[nodiscard]] bool UsingMockStep() const noexcept;

    /// Load an exported step-graph ONNX (§4). Returns false + message on any
    /// contract violation (wrong input/output names, shapes, dtypes, or any
    /// extra tensor).
    ///
    /// An EMPTY path requests the deterministic mock step explicitly (see
    /// `Ready`). When the build has no ONNX Runtime, the path is not read at all
    /// and the mock step is installed for any path, so the evaluation CLI and
    /// the suite run end to end in a mock build.
    [[nodiscard]] bool Load(const std::filesystem::path& onnxPath, std::string* outError = nullptr);

    /// True once a step function is available: a loaded §4 graph, or the
    /// deterministic mock step (no ONNX Runtime in the build, or `Load("")`).
    ///
    /// The mock step is the CONTRACT §2.2 PCA baseline: a node whose
    /// `parentIndex` is `kInvalidNode` splits along its dominant PCA axis
    /// (argmax |features[16..18]|, ties to the lowest axis) at `t = 0.5`; every
    /// non-root row is a LEAF. It consumes no hidden state and is a pure
    /// function of the batch, so it is bit-deterministic.
    [[nodiscard]] bool Ready() const noexcept;

    /// One level of the recursion, batched. `parentIndex[i] == kInvalidNode`
    /// marks a root. Buffers are caller-owned and pre-sized
    /// (`[maxNodes, 24]`, `[maxNodes, 12]`, `[maxNodes]`, `[maxNodes, 64]`,
    /// `[maxNodes]`); a span of the wrong size is rejected with `false`, never
    /// read out of bounds. This call makes ZERO heap allocations after warm-up.
    [[nodiscard]] bool StepLevel(std::span<const float> nodeFeatures,   ///< [N, 24]
                                 std::span<const float> cameraFeatures, ///< [N, 12]
                                 std::span<const std::uint32_t> parentIndex, ///< [N]
                                 std::span<float> hiddenInOut,          ///< [N, 64]
                                 std::span<NodeSplit> outSplits) noexcept;

    /// Full D-level prediction: exactly `levels` StepLevel calls, one per level,
    /// each over the caller's full `[maxNodes, ...]` batch. Returns false (and
    /// leaves `outTree` empty) when the predictor is not ready, when
    /// `levels == 0` / `levels > kMaxDepth`, or when the batch cannot hold the
    /// tree (`2^levels - 1 > maxNodes`).
    [[nodiscard]] bool Predict(std::span<const float> nodeFeatures,     ///< [maxNodes, 24]
                               std::span<const float> cameraFeatures,   ///< [maxNodes, 12]
                               std::span<std::uint32_t> parentIndex,    ///< [maxNodes]
                               std::uint32_t levels,
                               PartitionTree& outTree) noexcept;

    struct LatencyStats { double meanUs = 0.0; double p50Us = 0.0; double p99Us = 0.0; };
    /// Total CPU time of `levels` StepLevel calls (sub-task
    /// `depth-latency-budget`): `Config::warmupRuns` warm-up rounds first, then
    /// `iterations` measured rounds over the persistent batch buffers, reporting
    /// the per-round mean/p50/p99 in microseconds. The batch itself is neutral
    /// (zero features, root parent index); this measures the inference path, not
    /// the model's accuracy.
    [[nodiscard]] bool MeasureLatency(std::uint32_t levels, std::uint32_t iterations,
                                      LatencyStats& out) noexcept;

private:
    struct Impl;
    std::unique_ptr<Impl> impl_;
};

} // namespace nosp::neural
