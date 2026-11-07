#pragma once

// Structure exporters — the ONE place a partitioning backend is translated into
// the common counted form (plan_per_view_structure_selection.md Stage 1 Item 3).
//
// An exporter TRANSLATES; it never scores and never counts. Every measured
// number in the structure/gradient work comes from the single counted kernel
// reading the exported tree, so an exporter that quietly re-implemented a
// backend would corrupt every downstream comparison.
//
// Honesty rule (plan_per_view_structure_selection.md §1.4, §6): a backend whose
// internals cannot be reached is reported `Uncounted` WITH A REASON. It is never
// substituted by a look-alike structure, and it never receives a bucket slot.
// This is why `BuildCountedEntrant` returns a status instead of a bool.

#include "nosp/Core.hpp"
#include "nosp/spatial/CountedTree.hpp"
#include "nosp/spatial/PCAOrientedIndex.hpp"
#include "nosp/spatial/TraversalKernel.hpp" // Triangle, FlatBVH

#include <cmath>
#include <cstdint>
#include <span>
#include <string>
#include <string_view>
#include <utility>
#include <vector>

namespace nosp::spatial {

/// Why an entrant did or did not enter the counted form.
enum class ExportStatus : std::uint8_t {
    Ok = 0,           ///< Exportable; the structure may be labeled and predicted
    Uncounted = 1,    ///< Not exportable (or not yet): never scored, never predicted
    NotApplicable = 2 ///< The backend cannot express this workload at all
};

struct ExportResult {
    ExportStatus status = ExportStatus::Uncounted;
    std::string reason; ///< Empty iff `status == Ok`

    [[nodiscard]] bool ok() const noexcept { return status == ExportStatus::Ok; }
};

/// Frozen entrant ids (plan_per_view_structure_selection.md §1.3, §4 Stage 1
/// Item 5). These numbers are persisted in `.nospgrad` headers and in ONNX
/// metadata, so they are FROZEN: append only, never renumber.
enum class EntrantId : std::uint16_t {
    BruteForce = 0,   ///< Linear scan; the oracle and the cost ceiling
    BvhIndex = 1,     ///< madmann91/bvh v2 binned SAH
    TinyBvh = 2,      ///< tinybvh
    FlatBvhSah = 3,   ///< SplitConstrainedBuilder::BuildDefaultSAH (the label baseline)
    Octree = 4,       ///< attcs/OrthoTree
    UniformGrid = 5,  ///< queelius/sparse_spatial_hash
    KdTree = 6,       ///< indexicon kd
    RTree = 7,        ///< indexicon R-tree (MBR)
    PcaOriented = 8,  ///< PCA-oriented tree (own code)
    NospOracle = 9,   ///< view-dependent root plane: built per pose, NEVER cached in a bucket
    Quadtree = 10     ///< 2-D; NotApplicable for both 3-D workloads
};

inline constexpr std::size_t kEntrantCount = 11;

/// Stable display name of \p id; `"unknown"` for an id outside the table.
[[nodiscard]] std::string_view EntrantName(std::uint16_t id) noexcept;

/// Everything an exporter may read. All entrants are built from the SAME
/// per-triangle AABB list in the SAME order (Golden Rule 4, "equal build
/// inputs"), so a cost difference can only come from the structure.
struct ExportInputs {
    std::span<const Triangle> triangles;
    std::span<const BoundingBox> objectBoxes; ///< Per-triangle AABB, mesh order

    /// Binned-SAH parameters. `bucketSize` is swept by the caller to create
    /// separately labeled leaf-size entrants; it is never silently varied
    /// inside one entrant.
    std::size_t bucketSize = 8;
    std::size_t maxDepth = 12;
    std::size_t binCount = 16;

    /// Triangle ray-traversal cost weights (Ct, Ci) used by the builder's own
    /// SAH objective. Measurement weights are stored separately by the labeler
    /// and may differ; that separation is deliberate, so costs can be swept
    /// without rebuilding.
    float traversalCost = 1.0f;
    float intersectionCost = 1.2f;
};

/// Translate an already-built `FlatBVH` into the counted form.
///
/// Bit-parity contract: for any tree this produces, `TraverseCountedTree<true>`
/// must return the same `t`, `prim`, `boxTests` and `triTests` as
/// `TraverseRay<true>` on the same `FlatBVH`, for every ray. Child order and
/// the per-node split-axis hint are copied so the near-first rule is identical;
/// this is the ONE exporter whose parity is exact rather than merely
/// oracle-correct, because it ties the gradient work to the existing labels.
[[nodiscard]] ExportResult ExportFlatBvh(const FlatBVH& bvh, CountedTree& out);

/// Give every binary node of an exported tree that stores no split axis the hint
/// the kernel's sign-based near-child rule needs: `axis` becomes the axis along
/// which the two children's box centres separate most, and the pair is swapped so
/// the first child is the low side on it (the rule `BuildTinyFlatBVH` applies).
/// Without it a vendored binary node keeps `axis` 0 and the library's own child
/// order, so which child is visited first depends on the sign of the ray's x and
/// the counted cost of the same structure swings with the view's octant
/// (passing-ideas-review, 2026-11-07). Boxes and leaf sets are untouched.
/// Defined here, not in StructureExporters.cpp: targets that compile BVHIndex.cpp or
/// TinyBVHIndex.cpp on their own source lists do not link the exporters.
inline void AssignNearFirstHints(CountedTree& tree) noexcept {
    const auto centre = [](const BoundingBox& b, std::uint8_t axis) {
        return axis == 0 ? b.min.x + b.max.x : axis == 1 ? b.min.y + b.max.y : b.min.z + b.max.z;
    };
    for (CountedNode& node : tree.nodes) {
        if (node.childCount != 2) continue;
        CountedNode& a = tree.nodes[node.firstChild];
        CountedNode& b = tree.nodes[node.firstChild + 1];
        const float d[3] = { std::fabs(centre(a.box, 0) - centre(b.box, 0)),
                             std::fabs(centre(a.box, 1) - centre(b.box, 1)),
                             std::fabs(centre(a.box, 2) - centre(b.box, 2)) };
        node.axis = (d[0] >= d[1] && d[0] >= d[2]) ? 0 : (d[1] >= d[2] ? 1 : 2);
        // Siblings are allocated together, so both sit before any of their own
        // children and swapping the two records keeps every index valid.
        if (centre(a.box, node.axis) > centre(b.box, node.axis)) std::swap(a, b);
    }
}

/// Build a binned-SAH `FlatBVH` over `in.objectBoxes` (via
/// `SplitConstrainedBuilder::BuildDefaultSAH`) and export it.
[[nodiscard]] ExportResult BuildCountedSahTree(const ExportInputs& in, CountedTree& out);

/// The oracle in counted form: a single leaf holding every object. Counts
/// `primCount` triangle tests and one node test per ray — the cost ceiling that
/// makes "no structure at all" comparable rather than unmeasurable.
[[nodiscard]] ExportResult BuildCountedBruteForce(std::span<const BoundingBox> objectBoxes,
                                                  CountedTree& out);

/// Translate the PCA-oriented tree into the counted form.
///
/// This one is FAITHFUL, and it is worth saying why, because the parent plan's
/// Stage 1 Item 4 assumed the opposite: it describes `PCAOrientedIndex` as
/// storing "boxes in a rotated frame" whose export would have to carry that
/// frame. The implementation does not. Its `Node::box` is a world-space
/// conservative `BoundingBox` ("union of every primitive in this subtree") and
/// its own `Query` tests that box with the shared `Frustum::Intersects`
/// (`PCAOrientedIndex.cpp`). The principal-axis orientation decides only WHICH
/// direction each split is made along, never how a box is represented. So the
/// exported tree contains exactly the boxes the backend itself tests, and no
/// frame transform is needed or wanted.
///
/// Reading `Nodes()` / `PrimIndices()` needs no new accessor: both are public.
[[nodiscard]] ExportResult ExportPcaOriented(const PCAOrientedIndex& index, CountedTree& out);

/// Build a PCA-oriented tree over `in.objectBoxes` and export it.
[[nodiscard]] ExportResult BuildCountedPcaOriented(const ExportInputs& in, CountedTree& out);

/// Entrant-table dispatch: build entrant \p entrantId from \p in.
///
/// Entrants that cannot be exported in the current implementation return
/// `Uncounted` with a reason naming what is missing. The caller records that
/// reason verbatim in the bucket table and never labels the slot. A future
/// exporter replaces the returned status; it does not change any caller.
///
/// ## Adding a vendored backend later: read this first
///
/// Three findings from auditing the vendored node sets, each of which decides
/// whether an export is worth writing:
///
/// 1. **`kdtree` must stay `Uncounted` — permanently, not pending.** indexicon's
///    `buildRecursive` assigns each node a region that starts at the full float
///    range and is narrowed only by half-space cuts placed at primitive
///    CENTRES; it is never tightened to the bounding box of the subtree's
///    primitives. A node region therefore does not bound what is inside it, so a
///    tree built from those regions prunes real hits and would report a
///    real-looking cost for a structure that answers rays incorrectly. No sound
///    per-node AABB exists in the library or in the adapter state, and computing
///    one would be a re-implementation rather than an export. Do not wire it in.
///
/// 2. **`octree` and `uniform-grid` are blocked structurally, not by accessors.**
///    OrthoTree keeps "stucked" boxes on INTERNAL nodes, which `CountedTree`
///    cannot express: a `CountedNode` is a leaf iff `childCount == 0`, and the
///    kernels never test primitives on an internal node. Representing it would
///    mean inventing leaf children the library does not have. The sparse grid
///    stores no cell box at all (it is derived, and the adapter pads it at query
///    time) and has no root. Both stay `Uncounted` on those grounds.
///
/// 3. **`tinybvh` is the cheapest genuinely vendored candidate** — its
///    `BVHNode` exposes `aabbMin` / `aabbMax` / `leftFirst` / `count` with
///    `is_leaf() == count > 0`, which maps 1:1 onto `CountedNode` — but it needs
///    ONE new accessor, because its state struct is private to
///    `TinyBVHIndex.cpp`. Forward-declare the vendored type in the header so the
///    header stays free of vendored includes.
///
/// **The caveat that must travel with any vendored export.** None of the
/// vendored BVH / kd / R-tree stores the split axis in the built node. For the
/// binary ones, `AssignNearFirstHints` derives the hint from the child boxes, so
/// the kernel's sign-based near-child rule is near-first, but it still CANNOT
/// reproduce that library's own traversal order. The
/// structure and its boxes are the library's; the resulting box-test count is
/// legitimately "that structure, traversed by the one common kernel" — which is
/// exactly the fairness property this design exists to guarantee — but a report
/// must never describe such a number as reproducing the library's native
/// traversal cost. `FlatBvhSah` and `PcaOriented` do carry the axis and are
/// therefore the two entrants whose counted cost tracks their own traversal.
[[nodiscard]] ExportResult BuildCountedEntrant(std::uint16_t entrantId,
                                               const ExportInputs& in,
                                               CountedTree& out);

/// Structural validation of an exported tree: every node's child / primitive
/// ranges are in bounds, `maxDepth` matches the real depth, and every object id
/// in `[0, objectCount)` appears in at least one leaf (so a culling query can
/// reach it). Returns false and fills \p why when not.
[[nodiscard]] bool ValidateCountedTree(const CountedTree& tree,
                                       std::size_t objectCount,
                                       std::string* why = nullptr);

/// Fill `out` with the per-triangle AABBs of \p triangles, in mesh order. The
/// shared build input for every entrant and the shared object list for the
/// culling workload.
void ComputeTriangleBounds(std::span<const Triangle> triangles,
                           std::vector<BoundingBox>& out);

} // namespace nosp::spatial
