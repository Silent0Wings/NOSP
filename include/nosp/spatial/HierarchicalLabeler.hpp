#pragma once

// HierarchicalLabeler — greedy top-down view-optimal label trees (depth D in [1, 3]).
//
// Extends the single-root-split ground truth of batch-data-collector to a
// multi-level tree per viewpoint, per the RESOLVED spec decisions in
// .ignore/todo/ambiguity/ambiguity_hierarchical_recursion.md:
//
//   1. Clamped dynamic tree depth [D_min = 1, D_max = 3] conditioned on
//      screen-space instance size: small/distant instances clamp to D = 1
//      (one primary split, 2 leaf boxes); large/near-camera instances expand
//      to D = 3 (up to 7 internal nodes, 8 leaf boxes). Termination also
//      fires when a node's triangle count drops to <= kHierMinLeafTriangles
//      (N_Delta = 64).
//
//   2. Greedy recursive ray filtering, O(rays x candidates) per level: the
//      root is scored against the FULL frustum; each child is then scored
//      INDEPENDENTLY against only the rays whose slab test penetrates that
//      child's tight AABB. No joint optimization across levels — the
//      exponential alternative was explicitly rejected by the spec.
//
// The view-aligned depth family is deliberately DISABLED everywhere in this
// labeler (EvaluatorConfig::viewDepthSteps is forced to 0 by the
// implementation). This is a SCOPE decision, not a workaround: the flat v2
// DatasetRecord pipeline already owns the root's depth label, this tree
// exports the AXIS family only, and no consumer yet exists for a
// per-node depth slider — adding one would double the training-signal
// surface for a label nobody reads. (The evaluator computes depth
// intervals from an explicitly passed camera since its own refactor, so
// disabled is disabled by configuration, not by ray-grid shape.)
//
// Determinism contract: identical (scene, camera/rays, config) inputs yield
// a bit-identical HierarchicalLabel — candidate scoring, tie-breaking
// (cost ascending -> lowest axis -> lowest offset) and ray/iteration order
// are all fixed by the underlying evaluator and by this file's preorder
// tree construction.

#include "nosp/Core.hpp"
#include "nosp/spatial/MeshSplitter.hpp"
#include "nosp/spatial/OptimalSliceEvaluator.hpp"

#include <array>
#include <cstdint>
#include <limits>
#include <span>
#include <string>
#include <vector>

namespace nosp::spatial {

/// Spec clamps: D_min = 1 (root split only), D_max = 3 (7 internal nodes).
inline constexpr std::uint32_t kHierMinDepth         = 1;
inline constexpr std::uint32_t kHierMaxDepth         = 3;
/// Spec termination: stop subdividing once a node holds <= 64 triangles.
inline constexpr std::uint32_t kHierMinLeafTriangles = 64;
/// 2^(D_max + 1) - 1: a full depth-3 tree is 15 nodes (7 internal + 8 leaves).
inline constexpr std::uint32_t kHierMaxTreeNodes     = 15;
/// Sentinel for absent parent/child links (LabelNode / serialization).
inline constexpr std::uint32_t kInvalidLabelNode     = 0xFFFFFFFFu;
/// Sentinel for HierarchicalLabelerConfig::{nearDepth, farDepth}: use the
/// footprint-derived single budget (today's behaviour).
inline constexpr std::uint32_t kHierUseFootprint     = 0xFFFFFFFFu;

/// Per-viewpoint configuration for the hierarchical labeler.
///
/// The footprint thresholds are CONFIG FIELDS, not spec constants: the
/// ambiguity decision fixes only the [1, 3] structure and the qualitative
/// "small -> 1, large -> 3" mapping, while the ideal cut-offs in coverage
/// space depend on fovy and orbit radius. Defaults below are calibrated
/// against the canonical Stanford Bunny 48-pose orbit rig (r = 0.30,
/// rayGrid = 64, fovy = 45 deg; min = 0.540039, median = 0.579834,
/// max = 0.610352). Under these defaults, 100% of the inspection orbit
/// views land in D = 3 (footprint >= 0.30), properly treating the near-camera
/// mesh as large instances, while reserving D = 1 (< 0.06) and D = 2 (< 0.30)
/// for distant/small instances in scenes with variable camera distances.
/// TestClampDepth asserts exact boundaries: 0.05 -> 1, 0.10 -> 2, 0.29 -> 2,
/// 0.30 -> 3. ClampDepth guarantees monotonicity and range-clamping
/// regardless of their values.
struct HierarchicalLabelerConfig {
    std::uint32_t minDepth = kHierMinDepth;          ///< lower clamp (>= 1)
    std::uint32_t maxDepth = kHierMaxDepth;          ///< upper clamp (<= 3)
    std::uint32_t minLeafTriangles = kHierMinLeafTriangles; ///< N_Delta termination
    /// Root screen coverage (fraction of frustum rays penetrating the root
    /// AABB) below which the tree clamps to D = minDepth. TestClampDepth
    /// asserts boundary: fp < 0.06 -> D=1, fp >= 0.06 -> D=2.
    float footprintSmallMax  = 0.06f;
    /// Coverage below which the tree uses minDepth + 1; at/above it expands
    /// to maxDepth. Small/distant instances land in the first band, large
    /// near-camera instances in the last, per the spec decision. TestClampDepth
    /// asserts boundary: fp < 0.30 -> D=2, fp >= 0.30 -> D=3.
    float footprintMediumMax = 0.30f;
    /// Degenerate-split-guard ratio, checked at EVERY level (a child that
    /// would starve its sibling becomes a leaf instead of a forced split).
    float minTriangleRatio = MeshSplitter::kDefaultMinTriangleRatio;
    /// Candidate sweep config. stepCount = 50 -> 153 axis candidates, the
    /// same frozen grid DatasetRecord::costVector trains on. The labeler
    /// forces viewDepthSteps = 0 (see file header) — callers cannot opt the
    /// depth family back in through this struct.
    EvaluatorConfig evaluator{};
    /// Mixed-family labels (multi-level-mixed-family-labels): extra split
    /// families tried at EVERY node besides the axis family, by registry name
    /// ("view_depth", "camera_frame", "free_oriented", "pca"; see
    /// MakeSplitFamilyByName). Each is scored node-locally (the node's own
    /// triangles, bounds and penetrating rays; pca recomputes its frame from the
    /// node's triangles, view_depth its interval from the node's bounds) by the
    /// shared scorer, and the cheapest candidate across families wins (strict
    /// less-than; ties keep the axis family, then registry order). EMPTY (the
    /// default) = the axis-only labeler, bit-identical to the pre-change output.
    /// Names must pass ValidateLabelerFamilies.
    std::vector<std::string> families;
    /// Per-side depth budgets (asymmetric-split-depth-experiment, plan section 1.2 (A)).
    /// Number of greedy view-optimal levels BELOW the root on the near side and on
    /// the far side, each in [0, kHierMaxDepth]. The root split is always labelled
    /// (it is the view-optimal root every mode shares); a node on a side at depth d
    /// (root = 0) is split iff d <= that side's budget. Both fields must be set
    /// together (kHierUseFootprint on both = today's single footprint budget, the
    /// bit-identical default). Near child = the root child whose box is nearer the
    /// camera (NearIsFirst in nosp/spatial/SidedSplitBuilder.hpp). Set fields are
    /// checked by ValidateSideBudgets; an invalid pair yields valid == false.
    std::uint32_t nearDepth = kHierUseFootprint;
    std::uint32_t farDepth = kHierUseFootprint;
};

/// One node of the greedy top-down label tree.
///
/// Stored in preorder in HierarchicalLabel::nodes: node 0 is the root and
/// every child index is greater than its parent, so the structure is
/// deterministic, trivially serializable, and comparable field-by-field in
/// tests without a tree walk.
struct LabelNode {
    BoundingBox bounds{};              ///< tight AABB of this node's triangles (classified vertex sets)
    std::uint32_t depth = 0;           ///< 0 = root
    std::uint32_t parent = kInvalidLabelNode;         ///< index into HierarchicalLabel::nodes
    std::uint32_t child[2] = { kInvalidLabelNode, kInvalidLabelNode }; ///< child[0] = h >= 0 side
    std::int32_t  axis = -1;           ///< -1 => leaf / no valid split (unlabelled)
    float t = 0.5f;                    ///< normalized offset in [0, 1] within THIS node's bounds
    float cost = std::numeric_limits<float>::infinity(); ///< measured cost of the chosen split
    float sahCost = 0.0f;              ///< unconstrained SAH baseline over this node's rays
    float headroomPct = 0.0f;          ///< (sahCost - cost) / sahCost * 100, 0 when unmeasured
    bool  nearTie = false;             ///< 2nd-best candidate within 1% of best
    std::uint32_t triCount = 0;        ///< triangles owned by this node
    std::uint32_t rayCount = 0;        ///< penetrating rays used to score this node
    bool isLeaf = true;                ///< false only for successfully split nodes
    /// 153-entry cost vector (stepCount = 50) when a split was scored
    /// here, empty otherwise; rejected candidates keep +infinity, matching
    /// EvaluationResult::costVector exactly.
    std::vector<float> costVector;
    /// Winning family (mixed-family labels; kFamilyIdAxis when families is
    /// empty) and its params in the family's own layout (axis: {axis, t, 0, 0}).
    /// A non-axis winner has axis == 3 (SplitConstrainedBuilder::kOrientedAxis):
    /// its plane is that family's PlaneFromParams on this node's triangles.
    std::uint16_t familyId = 0;
    std::array<float, 4> params{};
    /// Best cost per registry id 0..4 at this node; +inf for a family that was
    /// not run or had no valid candidate.
    std::array<float, 5> perFamilyBestCost{
        std::numeric_limits<float>::infinity(), std::numeric_limits<float>::infinity(),
        std::numeric_limits<float>::infinity(), std::numeric_limits<float>::infinity(),
        std::numeric_limits<float>::infinity() };
};

/// Ground-truth label tree for ONE viewpoint.
struct HierarchicalLabel {
    std::vector<LabelNode> nodes;      ///< preorder; nodes[0] = root; empty only if scene empty
    std::uint32_t appliedDepth = 0;    ///< depth actually expanded (<= clamped D)
    float footprint = 0.0f;            ///< root screen coverage in [0, 1]
    bool valid = false;                ///< false ONLY when the scene was empty
};

/// Greedy hierarchical labeler (todo: hierarchical-split-recursion).
class HierarchicalLabeler {
public:
    /// True when every name in \p families is a known extra family; else
    /// false with \p err naming the first unknown or repeated one.
    [[nodiscard]] static bool ValidateLabelerFamilies(const std::vector<std::string>& families,
                                                      std::string& err);

    /// Per-side budgets: both nearDepth and farDepth unset (kHierUseFootprint) or
    /// both set to a value in [0, kHierMaxDepth]; a single set field is refused.
    /// False with \p err naming the violation.
    [[nodiscard]] static bool ValidateSideBudgets(const HierarchicalLabelerConfig& cfg,
                                                  std::string& err);

    /// Screen-space footprint -> clamped depth in [minDepth, maxDepth]:
    ///   footprint < footprintSmallMax  -> minDepth
    ///   footprint < footprintMediumMax -> minDepth + 1
    ///   otherwise                      -> maxDepth
    /// Result is additionally clamped into [minDepth, maxDepth] and [1, 3],
    /// and is monotone non-decreasing in footprint.
    [[nodiscard]] static std::uint32_t ClampDepth(float footprint,
                                                  const HierarchicalLabelerConfig& cfg);

    /// Sub-task `recursive-ray-filter`: indices (into `rays`) of every ray
    /// that penetrates `box`, in input order. Uses the SAME convention as
    /// nosp::spatial::detail::SlabTestInv (IEEE-safe reciprocal direction,
    /// tMax = 1e30f) so filtering and traversal can never disagree about
    /// what "penetrates" means; a ray whose ORIGIN lies inside the box
    /// counts as penetrating regardless of the slab entry distance. Fully
    /// deterministic: same (rays, box) -> identical index sequence.
    [[nodiscard]] static std::vector<std::uint32_t> FilterRaysToBox(
        std::span<const Ray> rays, const BoundingBox& box);

    /// Full label for one viewpoint: generates the frustum ray grid
    /// internally (ViewpointMetricProfiler::GenerateRayGrid, jitterSeed 0)
    /// and delegates to the cached-ray entry point.
    [[nodiscard]] static HierarchicalLabel LabelViewpoint(
        std::span<const Triangle> scene, const Camera3D& camera,
        const HierarchicalLabelerConfig& cfg = {});

    /// Same over a pre-generated ray grid — the BatchDataCollector reuse
    /// path (one grid per pose, shared with the flat pipeline). `rays` is
    /// the sole source of truth for what gets MEASURED here, exactly as in
    /// OptimalSliceEvaluator::EvaluateViewpointWithCachedRays; `camera`
    /// must be the pose that framed those rays (same contract the
    /// evaluator's own cached entry point imposes — it is forwarded to
    /// every per-node evaluation). Empty scene or empty ray set ->
    /// valid == false, no nodes, no crash.
    [[nodiscard]] static HierarchicalLabel LabelViewpointWithCachedRays(
        std::span<const Triangle> scene, const Camera3D& camera,
        const BoundingBox& sceneBounds,
        std::span<const Ray> rays, const HierarchicalLabelerConfig& cfg = {});
};

} // namespace nosp::spatial
