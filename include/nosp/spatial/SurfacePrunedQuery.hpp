#pragma once

// SurfacePrunedQuery — U2 of `svm-curved-occlusion-split` (idea 2): the
// conditional surface f(x, p) = tau prunes WHOLE SUBTREES of a static BVH over
// 64-triangle clusters, instead of being evaluated on every cluster.
// Contract owner: plan_svm_curved_occlusion_split.md §4.6, Stage 1 Item 6,
// Stage 2 Item 7, Stage 3 Items 9-10.
//
// THE FIELD, AS THIS FILE SEES IT. For a camera at `eye`, the conditional field
// emits surface coefficients theta = [a, b0, alpha(D), beta(D)] (plan §4.3), and
//
//     f(x) = a * eta(x) + b0 + sum_k cosA_k(x) * alpha_k - sum_k sinA_k(x) * beta_k
//     eta(x) = xn . omega,  xn = (x - c) / R_b,  omega = normalize(eye - c)
//
// where cosA_k / sinA_k are STATIC per point (they do not depend on the camera).
// A "row" is one point's [cosA | sinA] vector. This class owns one row per BVH
// node (the node box centre) and one per cluster (the cluster centroid), so a
// node test is ONE dot product of length 2D, not a re-evaluation of the field.
//
// THE CONSERVATIVE BOUND (plan §4.6). With L >= ||grad_xn f|| everywhere, every
// cluster centroid inside a node box lies within r = halfDiagonal / R_b of the
// box centre, so for every cluster j of node n:
//     f(c_n) - L r <= f_j <= f(c_n) + L r.
// A node with f(c_n) + L r + slack < tau holds only occluded-side clusters and is
// PRUNED; a node with f(c_n) - L r - slack >= tau holds only front-side clusters
// and is ACCEPTED (no further surface tests below it; frustum tests continue).
// `slack` absorbs the float error of a 2D-term dot product, so the bound stays
// conservative in float, not only in exact arithmetic. Leaves classify each
// cluster by f(centroid) >= tau with the SAME row function the flat reference
// uses, so the conservative query returns the IDENTICAL set as the flat one.
//
// FRUSTUM PARITY. The frustum part is the shared Frustum::Intersects on node
// boxes (pruning) and on every cluster box (exact). With tau = -infinity every
// node is accepted and the result equals BruteForceIndex over the cluster boxes.
//
// NO ALLOCATION in Query / QueryMasked / QueryFlat / EvaluateClustersFlat: all
// tables are built by the constructor; the output and f spans are caller-owned.

#include "nosp/Core.hpp"
#include "nosp/spatial/SpatialIndex.hpp"    // Frustum
#include "nosp/spatial/TraversalKernel.hpp" // FlatBVH, BvhNode

#include <cstddef>
#include <cstdint>
#include <functional>
#include <limits>
#include <span>
#include <vector>

namespace nosp::spatial {

class TriangleClusterSet;
class ConditionalSurfaceField;

/// Which query the U2 arms run (plan Stage 1 Item 6).
enum class PruneMode : std::uint8_t {
    Conservative, ///< Lipschitz-bounded subtree prune/accept against the live field
    BinnedMask    ///< U2b: a precomputed per-direction-bin front bitset, no field at runtime
};

/// Which conservative node bound the query uses. Both are exact supersets of
/// the f range over the node's cluster CENTROIDS (the only points a leaf ever
/// evaluates), so both return the identical set; they differ only in how many
/// subtrees they resolve above the leaves.
enum class BoundKind : std::uint8_t {
    /// Plan §4.6: f(c_n) +- L * r_n with the pose-independent L of the field.
    Lipschitz,
    /// Per-node feature deviation (deviation from plan §4.6, measured to be far
    /// tighter): |f_j - f(c_n)| <= |a| * d_n + sum_k |alpha_k| dCos_nk + |beta_k| dSin_nk,
    /// where d_n = max_j |xn_j - xn_n| and dCos_nk / dSin_nk = max_j |cosA_jk - cosA_nk| /
    /// |sinA_jk - sinA_nk| over the centroids j under node n (static, built once).
    /// One extra 2D dot product per node.
    NodeDeviation
};

/// Counters of one query. Deterministic: they depend only on the inputs.
struct PrunedQueryStats {
    std::uint32_t nodesVisited = 0;      ///< nodes popped (frustum test included)
    std::uint32_t surfaceEvals = 0;      ///< row dot products (nodes + leaf clusters)
    std::uint32_t subtreesPruned = 0;    ///< nodes whose whole subtree was dropped by the bound
    std::uint32_t subtreesAccepted = 0;  ///< nodes whose whole subtree skipped surface tests
    std::uint32_t clustersResolvedAbove = 0; ///< clusters decided by an INTERNAL node's bound
    std::uint32_t clustersOut = 0;       ///< clusters written to the output span
    std::uint32_t boundEvals = 0;        ///< extra node-bound dot products (NodeDeviation only)
    std::uint32_t stackOverflows = 0;    ///< must stay 0 (a dropped subtree is a parity bug)
};

/// What the query needs from the conditional field, as plain data. Built once
/// (load time) by `MakeRowSource(field)` or, in unit tests, from an explicit
/// random-Fourier-feature draw.
struct SurfaceRowSource {
    std::uint32_t D = 0;                 ///< feature count; theta has 2D + 2 entries
    Vector3 center{ 0.0f, 0.0f, 0.0f };  ///< c, the field frame centre (world)
    float radius = 1.0f;                 ///< R_b, the field frame radius (world)
    float lipschitzX = 0.0f;             ///< L >= ||grad_xn f|| for every camera (plan §4.6)
    /// Writes [cosA_0..cosA_{D-1}, sinA_0..sinA_{D-1}] of the WORLD point x.
    std::function<void(Vector3 x, std::span<float> cosSinOut)> rowFeatures;
};

/// Builds the row source from U1's conditional field (defined in the .cpp so this
/// header does not depend on the field's header). \p weightSet selects the
/// field's weight set for the Lipschitz bound (0 = the conditional field; the
/// G1c per-view fits store one set per view). Rows use the field's own
/// x~ normalisation and RFF frequencies G, in the same float formula as the
/// field's static [Cos | Sin] matrix.
[[nodiscard]] SurfaceRowSource MakeRowSource(const ConditionalSurfaceField& field,
                                             std::size_t weightSet = 0);

/// One depth level of the bound-tightness report (plan Stage 3 Item 10).
struct BoundTightnessLevel {
    std::uint32_t depth = 0;
    std::uint32_t nodes = 0;              ///< internal nodes at this depth inside the frustum
    std::uint32_t resolved = 0;           ///< of those, pruned or accepted by the bound
    double meanBoundHalfWidth = 0.0;      ///< mean bound half-width (L * r_n for Lipschitz)
    double meanActualHalfRange = 0.0;     ///< mean (max f - min f) / 2 over the node's clusters
};

class SurfacePrunedQuery {
public:
    /// Production constructor: the clusters' own BVH, boxes and centroids, and
    /// the field's rows. Allocates every table here, never in a query.
    SurfacePrunedQuery(const TriangleClusterSet& clusters, const ConditionalSurfaceField& field,
                       std::size_t weightSet = 0);

    /// Explicit form (tests, tools): \p clusterBvh's primIndices index clusters.
    SurfacePrunedQuery(const FlatBVH& clusterBvh, std::span<const BoundingBox> clusterBoxes,
                       std::span<const Vector3> clusterCentroids, const SurfaceRowSource& source);

    [[nodiscard]] std::size_t ClusterCount() const noexcept { return clusterBoxes_.size(); }
    [[nodiscard]] std::size_t NodeCount() const noexcept { return nodes_.size(); }
    [[nodiscard]] std::size_t CoeffCount() const noexcept { return 2u * D_ + 2u; }
    [[nodiscard]] float LipschitzX() const noexcept { return lipschitz_; }

    /// Node bound used by Query and BoundTightness (default: the plan's Lipschitz).
    void SetBoundKind(BoundKind kind) noexcept { bound_ = kind; }
    [[nodiscard]] BoundKind GetBoundKind() const noexcept { return bound_; }
    /// 64-bit words a front bitset over the clusters needs (U2b masks).
    [[nodiscard]] std::size_t MaskWords() const noexcept { return (clusterBoxes_.size() + 63u) / 64u; }

    /// Conservative pruned query (U2). Writes cluster ids (unordered) to
    /// \p clustersOut (size >= ClusterCount()) and their number to \p count.
    void Query(const Frustum& frustum, Vector3 eye, std::span<const float> theta, float tau,
               std::span<std::uint32_t> clustersOut, std::uint32_t& count,
               PrunedQueryStats& stats) const noexcept;

    /// U2b: frustum traversal with a precomputed front bitset (bit j = cluster j
    /// is on the front side). No field evaluation at runtime.
    void QueryMasked(const Frustum& frustum, std::span<const std::uint64_t> frontMask,
                     std::span<std::uint32_t> clustersOut, std::uint32_t& count,
                     PrunedQueryStats& stats) const noexcept;

    /// Flat reference: f of every cluster through the same row function.
    void EvaluateClustersFlat(Vector3 eye, std::span<const float> theta,
                              std::span<float> fOut) const noexcept;

    /// Flat reference query: BruteForce frustum test on every cluster box, then
    /// f >= tau. Ascending ids. What the pruned query must equal exactly.
    void QueryFlat(const Frustum& frustum, Vector3 eye, std::span<const float> theta, float tau,
                   std::span<std::uint32_t> clustersOut, std::uint32_t& count) const noexcept;

    /// Offline (allocation allowed): front bitset of the whole mesh for one
    /// camera, f >= tau per cluster. Used to bake the U2b per-bin masks.
    [[nodiscard]] std::vector<std::uint64_t> BakeFrontMask(Vector3 eye, std::span<const float> theta,
                                                           float tau) const;

    /// Offline report (allocation allowed): bound width against the actual f
    /// range, per depth level, for internal nodes inside the frustum.
    [[nodiscard]] std::vector<BoundTightnessLevel> BoundTightness(const Frustum& frustum, Vector3 eye,
                                                                  std::span<const float> theta,
                                                                  float tau) const;

private:
    [[nodiscard]] float RowValue(std::size_t row, Vector3 omega,
                                 std::span<const float> theta) const noexcept;
    [[nodiscard]] Vector3 Omega(Vector3 eye) const noexcept;
    [[nodiscard]] float Slack(std::span<const float> theta) const noexcept;
    /// Half-width of the node's f interval under the current bound kind (no slack).
    [[nodiscard]] float NodeHalfWidth(std::size_t node, std::span<const float> theta) const noexcept;

    BoundKind bound_ = BoundKind::Lipschitz;
    std::uint32_t D_ = 0;
    Vector3 center_{ 0.0f, 0.0f, 0.0f };
    float invRadius_ = 1.0f;
    float lipschitz_ = 0.0f;

    std::vector<BvhNode> nodes_;               ///< copy of the cluster BVH (preorder)
    std::vector<std::uint32_t> primIndices_;   ///< leaf slot -> cluster id
    std::vector<BoundingBox> clusterBoxes_;    ///< frustum test per cluster
    std::vector<float> nodeRadius_;            ///< half-diagonal / R_b, per node
    std::vector<std::uint32_t> nodeClusters_;  ///< clusters under each node
    std::vector<std::uint8_t> nodeDepth_;      ///< depth per node (report only)
    /// Rows: [0, nodes) node centres, [nodes, nodes + clusters) cluster centroids.
    std::vector<Vector3> rowPointN_;           ///< normalized point (for eta)
    std::vector<float> rowCosSin_;             ///< rows x 2D: [cosA | sinA]
    /// NodeDeviation bound tables (node rows only).
    std::vector<float> nodeCentroidDist_;      ///< d_n = max_j |xn_j - xn_n|
    std::vector<float> nodeDev_;               ///< nodes x 2D: [dCos | dSin]
};

} // namespace nosp::spatial
