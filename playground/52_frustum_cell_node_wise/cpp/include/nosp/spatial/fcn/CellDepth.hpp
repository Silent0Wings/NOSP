#pragma once

// Per-cell split depth over frustum cells (playground idea 52, namespace nosp::spatial::fcn).
//
// A view's depth ladder is one whole-mesh tree per depth: depth d forces the top d levels of a
// node-wise axis tree (idea 09's recursion, labels or a model's rollout) and leaves the rest to
// SAH, so depth 0 is plain SAH. A cell picks one rung. Every rung is a correct tree, so the
// closest hit does not depend on the pick, and a cell's cost per rung can be counted on its own.
//
// SweepCellDepth is PartitionerGradientLabeler::LabelPose on these per-view trees, because the
// labeler only reads its own view-independent bucket. The charging is the same line for line
// (ideas 12 and 25), and a test pins it to the labeler bit for bit on a fixture:
//   * a ray segment after the ray's first traversed one restarts at the root: that one root
//     test moves from every rung of the cell to the cell's overhead;
//   * a cell query after the pose's first re-tests the root, and an object already in the union
//     was object-tested again: those move the same way.
// Net cost = rung counts + overhead. The overhead is the same for every rung, so it cannot
// change a cell's pick, only the comparison with the whole-view tree.

#include "nosp/spatial/CountedFrustumQuery.hpp"
#include "nosp/spatial/CountedTree.hpp"
#include "nosp/spatial/FrustumCellLayout.hpp"
#include "nosp/spatial/PartitionerGradientLabeler.hpp"
#include "nosp/spatial/SplitConstrainedBuilder.hpp"
#include "nosp/x39/DeepTree.hpp"

#include <cstddef>
#include <cstdint>
#include <span>
#include <vector>

namespace nosp::spatial::fcn {

/// One (view, cell, depth): the weighted cost of that cell at that depth, overhead excluded.
/// `composite` is W_ray (Ct, Ci), `cullComposite` is W_cull (Cn, Co).
struct CellDepthRow {
    std::uint32_t view = 0;
    std::uint32_t cell = 0;
    std::uint8_t depth = 0;
    double composite = 0.0;
    double cullComposite = 0.0;
};

/// The repository's frozen weights by default. The tool reads Ct and Ci from the dataset.
struct CostWeights {
    double ct = 1.0;
    double ci = 1.2;
    double cn = 1.0;
    double co = 1.0;
};

[[nodiscard]] double RayCost(const CellCounts& counts, const CostWeights& weights) noexcept;
[[nodiscard]] double CullCost(const CellCounts& counts, const CostWeights& weights) noexcept;

/// One view's whole-mesh trees, index = depth, and each one's node count.
struct TreeLadder {
    std::vector<CountedTree> trees;
    std::vector<std::size_t> bvhNodes;
    std::uint32_t forcedNodes = 0;  ///< nodes of the deepest rung that became explicit planes
    std::uint32_t refusedNodes = 0; ///< present nodes that could not split: SAH there and below
};

/// Heap nodes of the top `depth` levels, as an x39 mask: 0 for depth 0, 7 for depth 2.
[[nodiscard]] std::uint32_t LevelMask(std::uint32_t depth) noexcept;

/// Depths 0..levels of one view's node table. @throws std::runtime_error if a rung cannot be exported.
[[nodiscard]] TreeLadder BuildTreeLadder(std::span<const Triangle> tris, const Camera3D& camera, x39::DeepSpan nodes,
                                         std::uint32_t levels, float minTriangleRatio, const BuildConfig& build,
                                         BuildArena& arena);

/// Per-worker buffers. A view's trees differ, so size them per view with ReserveSweepScratch.
struct SweepScratch {
    CountedScratch trace;
    CullScratch cull;
    CullScratch unionCull; ///< union mailbox only, never queried with
    std::vector<CellSegment> segments;
    std::vector<CellFrustum> frusta;
    std::vector<std::uint32_t> visible;
    std::vector<std::uint32_t> unionIds;
    std::vector<std::uint32_t> fullVisible;
};

/// Sized for the deepest tree of `trees`. @throws std::invalid_argument when `trees` is empty.
void ReserveSweepScratch(SweepScratch& scratch, std::span<const CountedTree> trees, std::size_t objectCount,
                         std::uint32_t cellCount);

/// One view, every cell, every depth.
struct ViewSweep {
    std::uint32_t cells = 0;
    std::uint32_t depths = 0;
    std::vector<CellCounts> counts;   ///< cells * depths, `cell * depths + depth`
    std::vector<CellCounts> overhead; ///< per cell
    std::uint64_t rayRestarts = 0;
    std::uint64_t cullRestarts = 0;
    std::uint64_t duplicateVisible = 0;
    std::uint32_t unionMissing = 0;   ///< in the full-frustum set, absent from the union of the cells
    std::uint32_t unionExtra = 0;
    std::uint32_t rayHitMismatches = 0; ///< segments on which two rungs found different closest hits

    [[nodiscard]] const CellCounts& At(std::uint32_t cell, std::uint32_t depth) const { return counts[cell * depths + depth]; }
};

/// Both workloads over the layout's cells. The scratch must be reserved for `trees`.
void SweepCellDepth(const FrustumCellLayout& layout, const LayoutFrame& frame, std::span<const CountedTree> trees,
                    std::span<const Triangle> tris, std::span<const BoundingBox> boxes, std::span<const Ray> rays,
                    SweepScratch& scratch, ViewSweep& out);

/// The rows of one swept view, ordered by cell then depth.
[[nodiscard]] std::vector<CellDepthRow> SweepRows(std::uint32_t view, const ViewSweep& sweep, const CostWeights& weights);

/// The whole view on one tree, no cells and no overhead: the baseline's counts.
[[nodiscard]] CellCounts CountWholeView(const CountedTree& tree, std::span<const Triangle> tris, std::span<const BoundingBox> boxes,
                                        const Frustum& full, std::span<const Ray> rays, SweepScratch& scratch);

/// A built tree checked against what cannot be wrong.
struct LadderParity {
    std::uint64_t rays = 0;
    std::uint64_t hits = 0;
    std::uint64_t rayMismatches = 0;     ///< tree vs a loop over all triangles, to the bit
    std::uint64_t segmentMismatches = 0; ///< the ray cut into cells vs the whole ray
    std::uint64_t cullQueries = 0;
    std::uint64_t cullMismatches = 0;    ///< visible set vs BruteForceIndex, on the full frustum
};

/// Every `stride`-th ray and the full frustum, on one tree. `stride` 0 counts as 1.
[[nodiscard]] LadderParity CheckLadderTree(const CountedTree& tree, const FrustumCellLayout& layout, const LayoutFrame& frame,
                                           std::span<const Triangle> tris, std::span<const BoundingBox> boxes,
                                           std::span<const Ray> rays, std::uint32_t stride, SweepScratch& scratch);

} // namespace nosp::spatial::fcn
