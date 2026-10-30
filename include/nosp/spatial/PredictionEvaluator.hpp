#pragma once

// Measured prediction evaluator (playground-fake-data-purge
// `measured-prediction-evaluator`; contract: plan_playground_fake_data_purge.md
// Stage 1 Items 3-6). Scores a model's OWN predictions with the real rebuild +
// ray trace, never with a formula.
//
//  * Input: predictions CSV v1 (five fingerprint comment lines, then rows);
//    ROOT mode rows `viewId,familyId,p0,p1,p2,p3` in the family's own
//    parameter layout, turned into a plane by ISplitFamily::PlaneFromParams
//    (grid identity tested for every family). TREE mode: EvaluateTreePredictions;
//    SIDE_BUDGET mode: EvaluateSideBudgetPredictions (SideBudgetEvaluator.cpp).
//  * Poses are regenerated from the labels' provenance; per view the SAH
//    baseline is rebuilt and must match the stored sahCost (relative
//    tolerance), else the run is refused naming the view.
//  * optCost comes from the label files (family 0: the .nospds record; any
//    other family: its PATH.nospfam summary), never recomputed.
//  * eta uses HeadroomEvaluator::ComputeEta (reused); the gate is nosp_eval's
//    (etaPooled >= requiredEta && costRatio < 1).

#include "nosp/Core.hpp"
#include "nosp/camera/OrbitRig.hpp"
#include "nosp/spatial/DatasetProvenance.hpp"
#include "nosp/spatial/MeshSplitter.hpp" // Triangle
#include "nosp/spatial/SplitConstrainedBuilder.hpp"

#include <array>
#include <cstdint>
#include <filesystem>
#include <span>
#include <string>
#include <vector>

namespace nosp::spatial {

struct HierarchicalLabel; // HierarchicalLabeler.hpp

/// Rebuild the exact pose list the collector used, from its provenance
/// (scatter fixed / shells / log-uniform, great_circle, helix).
[[nodiscard]] bool RegenerateCollectorPoses(const DatasetProvenance& prov,
                                            std::vector<camera::OrbitPose>& out, std::string& err);

enum class PredictionMode : std::uint8_t { Root, Tree, SideBudget };

struct RootPrediction {
    std::uint32_t viewId = 0;
    std::uint16_t familyId = 0;
    std::array<float, 4> params{};
};

/// One tree-mode row `viewId,node,familyId,p0,p1,p2,p3`. `node` is the LABEL
/// heap index: 0 = root, node i's children are 2i+1 (the h >= 0 side of its
/// plane) and 2i+2 (the h < 0 side), the order HierarchicalLabel stores them in.
struct TreePrediction {
    std::uint32_t viewId = 0;
    std::uint32_t node = 0;
    std::uint16_t familyId = 0;
    std::array<float, 4> params{};
};

/// One side_budget row `viewId,dNear,dFar` (integers 0..kSideBudgetMax): the
/// number of greedy view-optimal plane levels below the root on the camera-near
/// and the camera-far root child (HierarchicalLabelerConfig::nearDepth/farDepth).
struct SideBudgetPrediction {
    std::uint32_t viewId = 0;
    std::uint32_t dNear = 0;
    std::uint32_t dFar = 0;
};
inline constexpr std::uint32_t kSideBudgetMax = 3;

/// A parsed predictions CSV v1.
struct PredictionsCsv {
    PredictionMode mode = PredictionMode::Root;
    std::string trainDatasetSha256;
    std::string evalDatasetSha256;
    std::string modelSha256;
    std::vector<RootPrediction> rows;     ///< root mode
    std::vector<TreePrediction> treeRows; ///< tree mode
    std::vector<SideBudgetPrediction> sideRows; ///< side_budget mode
};

// --- Tree mode (multi-level-mixed-family-labels) ------------------------------

/// Internal-node slots of a depth <= 3 tree in label heap order (nodes 0..6;
/// their children 1..14 are the depth-3 leaves at most).
inline constexpr std::uint32_t kFamilyTreeInternalNodes = 7;
/// Builder table size for such a tree (BuildWithSplitTree preorder slots 0..14).
inline constexpr std::uint32_t kFamilyTreeSlots = 15;

/// One requested split in label heap order; absent = SAH from there down.
struct FamilyTreeNode {
    bool present = false;
    std::uint16_t familyId = 0;
    std::array<float, 4> params{};
};

/// A family-parameterised tree resolved against a mesh and a pose.
struct ResolvedFamilyTree {
    std::array<SplitConstrainedBuilder::PlaneNode, kFamilyTreeSlots> builder{}; ///< explicit-plane nodes, builder slot order
    std::array<std::uint32_t, kFamilyTreeInternalNodes> triCount{};  ///< label heap order; triangles at each resolved node
    std::uint32_t forcedNodes = 0;  ///< nodes that became explicit planes
    std::uint32_t refusedNodes = 0; ///< present nodes that could not split (no plane / one-sided / below the guard): SAH there and below
};

/// Resolve top-down: at each present node the plane is the family's
/// PlaneFromParams on THAT node's triangles (bounds = their tight AABB, the
/// labeler's node.bounds; PCA frame from them), its triangles are classified
/// exactly as the builder does (MeshSplitter::ClassifyTriangles + the
/// minTriangleRatio guard), and the node is placed in the builder slot the
/// builder will give that side (lower side along OrderingAxis first). A node
/// that cannot split is refused and its whole subtree left to SAH, so the
/// table the builder receives forces exactly the nodes resolved here.
[[nodiscard]] ResolvedFamilyTree ResolveFamilyTree(std::span<const Triangle> tris, const Camera3D& camera,
                                                   std::span<const FamilyTreeNode, kFamilyTreeInternalNodes> nodes,
                                                   float minTriangleRatio);

/// A labeler tree (HierarchicalLabel) as FamilyTreeNodes in label heap order:
/// every internal node with depth <= 2 becomes present with its familyId and
/// params. False when the tree is deeper than 3 or malformed.
[[nodiscard]] bool LabelTreeToFamilyTree(const HierarchicalLabel& label,
                                         std::array<FamilyTreeNode, kFamilyTreeInternalNodes>& out);

/// Parse CSV v1. The five comment lines are required (missing -> false).
[[nodiscard]] bool ReadPredictionsCsvV1(const std::filesystem::path& path, PredictionsCsv& out,
                                        std::string& err);

struct ViewScore {
    std::uint32_t viewId = 0;
    std::uint16_t familyId = 0;
    float sahCostDataset = 0.0f; ///< stored label
    float sahCostRebuilt = 0.0f; ///< recomputed here (parity guard)
    float optCost = 0.0f;        ///< the family's oracle, from the label file
    float predCost = 0.0f;       ///< MEASURED: rebuild + trace of the prediction
    float eta = 0.0f;            ///< HeadroomEvaluator::ComputeEta(sah, opt, pred)
    bool degenerate = false;     ///< no plane / rejected split: scored as the SAH fallback tree
    /// Fraction of the view's rays whose child order at the predicted (oriented)
    /// root is wrong (OrderingMismatchFraction); 0 for axis planes / no plane.
    float orderMismatchFrac = 0.0f;
};

struct PredEvalOptions {
    float requiredEta = 0.85f;
    float minHeadroomPct = 1.0f;      ///< population b: views with oracle headroom >= this
    float sahParityRelTol = 1e-5f;
};

struct PredEvalReport {
    std::string mode = "root";
    std::uint32_t views = 0;
    double meanEta = 0.0;
    double medianEta = 0.0;
    double p10Eta = 0.0;
    double etaPooled = 0.0;        ///< sum(C_SAH - C_pred) / sum(C_SAH - C_opt)
    double costRatio = 0.0;        ///< sum(C_pred) / sum(C_SAH)
    double oracleCostRatio = 0.0;  ///< sum(C_opt) / sum(C_SAH)
    std::uint32_t regressionCount = 0; ///< views with C_pred > C_SAH
    std::uint32_t degenerateCount = 0;
    double sahParityMaxRelErr = 0.0;
    std::uint32_t populationBViews = 0;
    double populationBMeanEta = 0.0;
    bool gatePassed = false;
    float requiredEta = 0.85f;
    float minHeadroomPct = 1.0f;
};

/// BadPredictions: the predictions themselves are malformed (tree mode: a node
/// present under an absent parent); nosp_pred_eval exits 2 naming the node.
enum class PredEvalStatus : std::uint8_t { Ok, IoError, ParityRefused, ModeUnavailable, BadPredictions };

/// Score root-mode predictions against `labels` (a .nospds with its
/// provenance and, for families other than 0, its PATH.nospfam).
[[nodiscard]] PredEvalStatus EvaluateRootPredictions(const std::filesystem::path& labels,
                                                     std::span<const Triangle> tris,
                                                     const PredictionsCsv& csv, const PredEvalOptions& opts,
                                                     std::vector<ViewScore>& perView, PredEvalReport& report,
                                                     std::string& err);

/// Score tree-mode predictions against `labels` (.nospds + provenance: poses,
/// rays, SAH parity) and `hier` (the .hier label trees for the SAME views, v1 or
/// v2): per view, C_pred = whole-tree cost of the predicted tree, C_opt =
/// whole-tree cost of the label tree resolved the same way (so both are traced on
/// every ray), C_SAH = the stored sahCost. Views without a prediction row are
/// skipped; a row naming a node >= 7 or a duplicate (view, node) is an error. A
/// label tree the resolver cannot reproduce (refused node or a node triangle
/// count different from the label's) refuses the run (ParityRefused), naming
/// the view.
[[nodiscard]] PredEvalStatus EvaluateTreePredictions(const std::filesystem::path& labels,
                                                     const std::filesystem::path& hier,
                                                     std::span<const Triangle> tris,
                                                     const PredictionsCsv& csv, const PredEvalOptions& opts,
                                                     std::vector<ViewScore>& perView, PredEvalReport& report,
                                                     std::string& err);

/// Score side_budget predictions against `labels` (.nospds + provenance: poses,
/// rays, SAH parity). Per view and per budget pair (dNear, dFar) the structure is
/// REBUILT, never looked up: the greedy view-optimal labeler is run with those
/// per-side budgets on the view's own rays, its root plane and labelled planes
/// force the tree through SidedSplitBuilder::BuildWithSplitSided, and the tree is
/// traced with the labels' cost (ct/ci, ray grid, ViewpointMetricProfiler).
/// C_pred = that cost for the predicted pair; C_opt = the minimum of the same
/// measured cost over all 16 pairs in {0..3}^2 (the best budget); C_SAH = the
/// stored sahCost (parity-checked). A pair with no root plane / a degenerate root
/// is scored as the SAH fallback and flagged `degenerate`. Views without a row
/// are skipped; a duplicate view, a view outside the labels or a budget above 3
/// is an error (IoError). Needs mode=side_budget.
[[nodiscard]] PredEvalStatus EvaluateSideBudgetPredictions(const std::filesystem::path& labels,
                                                           std::span<const Triangle> tris,
                                                           const PredictionsCsv& csv,
                                                           const PredEvalOptions& opts,
                                                           std::vector<ViewScore>& perView,
                                                           PredEvalReport& report, std::string& err);

[[nodiscard]] std::string PredEvalJson(const PredEvalReport& r);
[[nodiscard]] std::string PredEvalMarkdown(const PredEvalReport& r, const std::string& splitName);
[[nodiscard]] std::string PredEvalViewsCsv(const std::vector<ViewScore>& perView);

} // namespace nosp::spatial
