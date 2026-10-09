#pragma once

// DepthPlaneLabeler — per-view depth-budget + per-node split-plane ground truth
// for Model 3 (backlog `depth-and-plane-predictor`, idea 08).
//
// Contract: `.ignore/implementation/depthplane_frozen_contract.md` (authoritative).
//
// WHAT THIS ADDS OVER HierarchicalLabeler
// ---------------------------------------
// HierarchicalLabeler answers "what is the greedy view-optimal tree at the
// depth my footprint clamp picked". Model 3 needs a *different* supervision
// signal: for EVERY depth budget D in {0..3}, what would this view cost, and
// which view-optimal plane sits at every internal node of the budget-3 tree.
// The label is therefore the budget, not the tree.
//
// THE PREFIX PROPERTY (why this is one labelling pass, not 15)
// -----------------------------------------------------------
// Node indices are preorder of a full binary tree: node i has children 2i+1
// and 2i+2. A budget-D tree forces nodes [0, 2^D - 1); budget D+1 forces
// [0, 2^(D+1) - 1). The former is a PREFIX of the latter, so ONE greedy pass
// at maxBudget produces the plane of every node of every budget.
//
// The COSTS are still K independent builds: forcing a prefix at depth 3 and
// recursing with SAH below it is not guaranteed to reproduce a build whose
// levels above D are untouched pure SAH. Recomputing C(D) with a real build at
// budget D is therefore mandatory, not an optimization -- this is exactly what
// the `budget_prefix_property` assertion pins.
//
// BUDGET COST SEMANTICS (pinned, bit-exact where stated)
// -----------------------------------------------------
//   D = 0 -> BuildDefaultSAH;                    costByBudget[0] == sahCost EXACTLY
//   D = 1 -> BuildWithSplitTree, node 0 only;    == OptimalSliceEvaluator root-only best
//   D >= 2 -> BuildWithSplitTree, nodes [0, 2^D - 1)
//
// A forced node is applied only when it is present AND its triangle set still
// admits a two-sided split (MeshSplitter::ValidateSplit). Otherwise that
// subtree recurses with standard binned SAH -- never a childless internal node,
// never a silently deleted hierarchy.
//
// Determinism contract: identical (scene, camera/rays, config) inputs yield a
// bit-identical DepthPlaneLabel. Candidate scoring, tie-breaking and iteration
// order are all inherited from OptimalSliceEvaluator / HierarchicalLabeler.

#include "nosp/Core.hpp"
#include "nosp/spatial/DatasetSchema.hpp"       // kCandidateCount (153)
#include "nosp/spatial/HierarchicalLabeler.hpp" // HierarchicalLabelerConfig
#include "nosp/spatial/MeshSplitter.hpp"        // SplitPlane, Triangle
#include "nosp/spatial/OptimalSliceEvaluator.hpp" // EvaluatorConfig
#include "nosp/spatial/SplitConstrainedBuilder.hpp" // BuildConfig
#include "nosp/spatial/TraversalKernel.hpp"     // Ray

#include <array>
#include <cstdint>
#include <limits>
#include <span>
#include <vector>

namespace nosp::spatial {

/// Budgets in the symmetric mode: D in {0, 1, 2, 3}. K = 4.
inline constexpr std::uint32_t kDepthPlaneBudgetCount = 4;
/// Internal nodes of a full depth-3 binary tree: 2^3 - 1 = 7.
inline constexpr std::uint32_t kDepthPlaneMaxNodes = 7;
/// Plan section 1.2: lambda is swept, never guessed.
inline constexpr std::uint32_t kDepthPlaneLambdaCount = 5;
inline constexpr std::array<float, kDepthPlaneLambdaCount> kDepthPlaneLambdaGrid{
    0.0f, 0.0005f, 0.001f, 0.002f, 0.005f };

/// Number of forced planes a symmetric budget uses: 0 for D = 0, else 2^D - 1.
[[nodiscard]] constexpr std::uint32_t PlaneCountForBudget(std::uint32_t budget) noexcept {
    return budget == 0u ? 0u : ((1u << budget) - 1u);
}

/// One internal node of the labelled tree, in preorder.
///
/// `axis < 0` means the node is ABSENT: either the budget never reaches it, or
/// the greedy pass found no valid two-sided split there (leaf / degenerate
/// guard). Both cases are "fall back to SAH at this node", never "force a
/// bogus plane".
struct DepthPlaneNode {
    BoundingBox bounds{};            ///< tight AABB of this node's triangles
    std::uint32_t triCount = 0;      ///< triangles owned by this node
    std::uint32_t rayCount = 0;      ///< penetrating rays used to score this node
    std::int32_t  axis = -1;         ///< -1 => absent / unlabelled; else 0/1/2
    float t = 0.5f;                  ///< normalized offset in [0.05, 0.95] within bounds
    float cost = std::numeric_limits<float>::infinity(); ///< measured cost of the chosen split
    float sahCost = 0.0f;            ///< unconstrained SAH baseline over this node's rays
    float headroomPct = 0.0f;        ///< (sahCost - cost) / sahCost * 100, 0 when unmeasured
    bool  nearTie = false;           ///< 2nd-best candidate within 1% of best
    /// 153-entry cost vector (stepCount = 50) when this node was scored,
    /// zero-filled when it was not. Rejected candidates keep +infinity, exactly
    /// matching EvaluationResult::costVector, so near-tie-aware losses work.
    std::array<float, kCandidateCount> costVector{};

    [[nodiscard]] bool Present() const noexcept { return axis >= 0; }
};

/// Ground-truth depth-budget label for ONE viewpoint.
struct DepthPlaneLabel {
    CameraPoseRecord pose{};         ///< the pose these rays were framed by
    float sahCost = 0.0f;            ///< C_SAH for this view
    /// C(D) for every budget; +infinity where the build/eval produced nothing
    /// finite. costByBudget[0] equals sahCost bit-exactly.
    std::array<float, kDepthPlaneBudgetCount> costByBudget{};
    /// Forced plane count at each budget -- PlaneCountForBudget(D) by
    /// construction, stored so a reader never has to re-derive it.
    std::array<std::uint8_t, kDepthPlaneBudgetCount> planesByBudget{};
    /// argmin_D [ C(D)/C_SAH + lambda_D * planes(D) ] for each lambda in the
    /// grid, ties resolving to the LOWEST budget. Zero-filled when C_SAH is not
    /// positive (unmeasurable view).
    std::array<std::uint8_t, kDepthPlaneLambdaCount> bestBudgetByLambda{};
    /// Preorder node table. Slot `s` has children 2s+1 and 2s+2 -- PREORDER OF A
    /// FULL BINARY TREE, which is what makes budget D's forced set exactly the
    /// prefix {0 .. 2^D-2}. Slot 2s+1 is the LOWER side of slot s's plane along
    /// its axis and 2s+2 the UPPER side -- the order BuildWithSplitTree emits.
    /// `Present()` is the per-slot truth.
    std::array<DepthPlaneNode, kDepthPlaneMaxNodes> nodes{};
    /// NUMBER of labelled slots (not a prefix length): a slot may legitimately
    /// be absent while its SIBLING is present, because the greedy pass demotes
    /// one side to a leaf independently. Ancestor closure still holds --
    /// `Present(s) => Present(parent(s))` -- so a forced plane is always
    /// resolved under the same forced ancestors the labeler saw.
    std::uint8_t nodeCount = 0;
    std::uint32_t appliedDepth = 0;  ///< depth the greedy pass actually expanded
    float footprint = 0.0f;          ///< root screen coverage in [0, 1]
    bool valid = false;              ///< false ONLY when scene or rays were empty
};

/// Knobs for one labelling pass. Defaults reproduce the frozen ground-truth
/// measurement (Ct = 1.0, Ci = 1.2, 153-candidate axis sweep).
struct DepthPlaneConfig {
    HierarchicalLabelerConfig labeler{};  ///< greedy pass config; maxDepth clamped to [1,3]
    std::uint32_t maxBudget = 3;          ///< clamped to [0, 3]
    EvaluatorConfig evaluator{};          ///< stepCount MUST stay 50 (153 candidates)
    BuildConfig build{};                  ///< ct/ci/leafSize/binCount for every build
    std::array<float, kDepthPlaneLambdaCount> lambdas = kDepthPlaneLambdaGrid;
};

/// Per-view depth-budget + per-node plane labeler (sub-task `depthplane-labeler`).
class DepthPlaneLabeler {
public:
    /// Full label for one viewpoint, generating the frustum ray grid internally
    /// (ViewpointMetricProfiler::GenerateRayGrid, jitterSeed 0) exactly as
    /// HierarchicalLabeler::LabelViewpoint does.
    [[nodiscard]] static DepthPlaneLabel LabelViewpoint(
        std::span<const Triangle> scene, const Camera3D& camera,
        const DepthPlaneConfig& cfg = {});

    /// Same over a pre-generated ray grid -- the collector reuse path (one grid
    /// per pose). `camera` must be the pose that framed those rays; `rays` is
    /// the sole source of truth for what gets MEASURED here.
    /// Empty scene or empty ray set -> valid == false, no nodes, no crash.
    [[nodiscard]] static DepthPlaneLabel LabelViewpointWithCachedRays(
        std::span<const Triangle> scene, const Camera3D& camera,
        const BoundingBox& sceneBounds, std::span<const Ray> rays,
        const DepthPlaneConfig& cfg = {});

    /// D* = argmin_D [ C(D)/C_SAH + lambda * Planes(D) ], ties -> lowest D.
    /// Non-finite C(D) entries are skipped; returns 0 when nothing is finite or
    /// C_SAH is not positive (the caller must then treat the view as unlabelled).
    [[nodiscard]] static std::uint32_t BestBudget(const DepthPlaneLabel& label,
                                                  float lambda) noexcept;

    /// Recompute the lambda grid in-place from costByBudget/sahCost. Exposed so
    /// the audit and the tests can re-derive bestBudgetByLambda from the stored
    /// costs rather than trusting the writer (HTP `label_argmin_with_lambda`).
    static void RecomputeBestBudgets(DepthPlaneLabel& label,
                                     std::span<const float> lambdas) noexcept;

    /// The forced-node plane for \p budget taken from \p label, or a default
    /// (absent) PlaneNode when the node is not part of that budget.
    /// `outPlanes` must hold at least Planes(budget) entries; returns that count.
    [[nodiscard]] static std::uint32_t PlanesForBudget(const DepthPlaneLabel& label,
                                                       std::uint32_t budget,
                                                       std::span<SplitPlane> outPlanes) noexcept;
};

} // namespace nosp::spatial
