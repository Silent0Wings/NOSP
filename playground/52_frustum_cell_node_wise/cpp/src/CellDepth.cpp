#include "nosp/spatial/fcn/CellDepth.hpp"

#include "nosp/spatial/SpatialIndex.hpp"
#include "nosp/spatial/StructureExporters.hpp"

#include <algorithm>
#include <cmath>
#include <stdexcept>
#include <string>

namespace nosp::spatial::fcn {

namespace {

/// A segment's closest hit shifts its origin to tMin first, so it can differ from the whole
/// ray's in the last float bits. Only the check between those two needs a tolerance.
constexpr float kSegmentHitRelTol = 1e-3f;

} // namespace

double RayCost(const CellCounts& counts, const CostWeights& weights) noexcept {
    return weights.ct * static_cast<double>(counts.rayNodeTests) + weights.ci * static_cast<double>(counts.rayTriTests);
}

double CullCost(const CellCounts& counts, const CostWeights& weights) noexcept {
    return weights.cn * static_cast<double>(counts.cullNodeTests) + weights.co * static_cast<double>(counts.cullObjectTests);
}

std::uint32_t LevelMask(std::uint32_t depth) noexcept {
    const std::uint32_t levels = std::min(depth, x39::kMaxLevels);
    const std::uint32_t nodes = (1u << levels) - 1u;
    return (1u << nodes) - 1u;
}

TreeLadder BuildTreeLadder(std::span<const Triangle> tris, const Camera3D& camera, x39::DeepSpan nodes, std::uint32_t levels,
                           float minTriangleRatio, const BuildConfig& build, BuildArena& arena) {
    const x39::ResolvedDeepTree resolved = x39::ResolveDeepTree(tris, camera, nodes, minTriangleRatio);
    TreeLadder out;
    out.trees.resize(levels + 1u);
    out.bvhNodes.resize(levels + 1u);
    for (std::uint32_t depth = 0; depth <= levels; ++depth) {
        const x39::PlaneTable table = x39::MaskedBuilder(resolved, LevelMask(depth));
        const FlatBVH bvh = SplitConstrainedBuilder::BuildWithSplitTree(tris, table, build, arena);
        const ExportResult exported = ExportFlatBvh(bvh, out.trees[depth]);
        if (!exported.ok()) {
            throw std::runtime_error("depth " + std::to_string(depth) + " cannot be exported: " + exported.reason);
        }
        out.bvhNodes[depth] = bvh.nodes.size();
    }
    for (std::uint32_t heap = 0; heap < x39::kDeepNodes; ++heap) {
        if (((LevelMask(levels) >> heap) & 1u) != 0u && resolved.builderSlot[heap] != x39::kNoSlot) ++out.forcedNodes;
    }
    out.refusedNodes = resolved.refusedNodes;
    return out;
}

void ReserveSweepScratch(SweepScratch& scratch, std::span<const CountedTree> trees, std::size_t objectCount, std::uint32_t cellCount) {
    if (trees.empty()) throw std::invalid_argument("ReserveSweepScratch: no trees");
    const CountedTree* deepest = &trees[0];
    for (const CountedTree& tree : trees) {
        if (tree.nodes.size() > deepest->nodes.size()) deepest = &tree;
    }
    scratch.trace.Reserve(*deepest);
    scratch.cull.Reserve(*deepest, objectCount);
    // A too-small buffer makes the kernels undercount silently, so this is a failure, not a hint.
    for (const CountedTree& tree : trees) {
        if (!scratch.trace.IsReservedFor(tree) || !scratch.cull.IsReservedFor(tree, objectCount)) {
            throw std::runtime_error("ReserveSweepScratch: a tree does not fit the scratch of the largest one");
        }
    }
    scratch.unionCull.stamp.assign(objectCount, 0u);
    scratch.unionCull.epoch = 0;
    scratch.segments.assign(cellCount, CellSegment{});
    scratch.frusta.assign(cellCount, CellFrustum{});
    scratch.visible.assign(objectCount, 0u);
    scratch.unionIds.assign(objectCount, 0u);
    scratch.fullVisible.assign(objectCount, 0u);
}

void SweepCellDepth(const FrustumCellLayout& layout, const LayoutFrame& frame, std::span<const CountedTree> trees,
                    std::span<const Triangle> tris, std::span<const BoundingBox> boxes, std::span<const Ray> rays,
                    SweepScratch& scratch, ViewSweep& out) {
    const std::uint32_t cells = layout.CellCount();
    const auto depths = static_cast<std::uint32_t>(trees.size());
    out = ViewSweep{};
    out.cells = cells;
    out.depths = depths;
    out.counts.assign(std::size_t(cells) * depths, CellCounts{});
    out.overhead.assign(cells, CellCounts{});
    if (depths == 0u || cells == 0u) return;

    // ---- W_ray: LabelPose's loop, with the ladder as the slots ------------------------------
    for (const Ray& ray : rays) {
        const std::uint32_t segmentCount = layout.SegmentRay(ray, frame, std::span<CellSegment>(scratch.segments));
        float bestT = -1.0f;
        std::uint32_t traversed = 0;
        for (std::uint32_t s = 0; s < segmentCount; ++s) {
            const CellSegment& segment = scratch.segments[s];
            if (segment.cell >= cells) continue;
            float tMax = segment.tMax;
            if (bestT >= 0.0f) {
                if (bestT <= segment.tMin) continue;
                if (bestT < tMax) tMax = bestT;
            }
            if (tMax < segment.tMin) continue;

            float segmentHitT = -1.0f;
            for (std::uint32_t depth = 0; depth < depths; ++depth) {
                TraversalStats stats{};
                const RayHit hit = TraverseCountedTree<true>(trees[depth], tris, ray, scratch.trace, &stats, segment.tMin, tMax);
                if (depth == 0u) {
                    segmentHitT = hit.t;
                } else if (hit.t != segmentHitT) {
                    ++out.rayHitMismatches;
                }
                CellCounts& counts = out.counts[segment.cell * depths + depth];
                counts.rayNodeTests += stats.boxTests;
                counts.rayTriTests += stats.triTests;
            }
            if (traversed > 0u) {
                for (std::uint32_t depth = 0; depth < depths; ++depth) --out.counts[segment.cell * depths + depth].rayNodeTests;
                ++out.overhead[segment.cell].rayNodeTests;
                ++out.rayRestarts;
            }
            ++traversed;
            if (segmentHitT >= 0.0f && (bestT < 0.0f || segmentHitT < bestT)) bestT = segmentHitT;
        }
    }

    // ---- W_cull ------------------------------------------------------------------------------
    layout.CellFrusta(frame, std::span<CellFrustum>(scratch.frusta));
    BeginCellUnion(scratch.unionCull);
    std::uint32_t unionCount = 0;
    std::uint32_t activeSeen = 0;
    for (std::uint32_t c = 0; c < cells; ++c) {
        const CellFrustum& cellFrustum = scratch.frusta[c];
        if (!cellFrustum.active || cellFrustum.cell >= cells) continue;
        std::uint32_t visibleCount = 0;
        for (std::uint32_t depth = 0; depth < depths; ++depth) {
            CullStats stats{};
            QueryCountedTree<true>(trees[depth], boxes, cellFrustum.frustum, scratch.cull, std::span<std::uint32_t>(scratch.visible),
                                   visibleCount, &stats);
            CellCounts& counts = out.counts[cellFrustum.cell * depths + depth];
            counts.cullNodeTests += stats.nodeTests;
            counts.cullObjectTests += stats.objectTests;
        }
        const std::uint32_t duplicates = AddToCellUnion(std::span<const std::uint32_t>(scratch.visible.data(), visibleCount),
                                                        scratch.unionCull, std::span<std::uint32_t>(scratch.unionIds), unionCount);
        out.duplicateVisible += duplicates;
        CellCounts& over = out.overhead[cellFrustum.cell];
        for (std::uint32_t depth = 0; depth < depths; ++depth) {
            CellCounts& counts = out.counts[cellFrustum.cell * depths + depth];
            if (activeSeen > 0u) --counts.cullNodeTests;
            counts.cullObjectTests -= duplicates;
        }
        if (activeSeen > 0u) {
            ++over.cullNodeTests;
            ++out.cullRestarts;
        }
        over.cullObjectTests += duplicates;
        ++activeSeen;
    }

    std::uint32_t fullCount = 0;
    QueryCountedTree<false>(trees[0], boxes, frame.full, scratch.cull, std::span<std::uint32_t>(scratch.fullVisible), fullCount, nullptr);
    std::uint32_t missing = 0;
    for (std::uint32_t i = 0; i < fullCount; ++i) {
        const std::uint32_t id = scratch.fullVisible[i];
        if (id >= scratch.unionCull.stamp.size() || scratch.unionCull.stamp[id] != scratch.unionCull.epoch) ++missing;
    }
    out.unionMissing = missing;
    out.unionExtra = unionCount - (fullCount - missing);
}

std::vector<CellDepthRow> SweepRows(std::uint32_t view, const ViewSweep& sweep, const CostWeights& weights) {
    std::vector<CellDepthRow> rows;
    rows.reserve(std::size_t(sweep.cells) * sweep.depths);
    for (std::uint32_t cell = 0; cell < sweep.cells; ++cell) {
        for (std::uint32_t depth = 0; depth < sweep.depths; ++depth) {
            const CellCounts& counts = sweep.At(cell, depth);
            rows.push_back(CellDepthRow{ view, cell, static_cast<std::uint8_t>(depth), RayCost(counts, weights), CullCost(counts, weights) });
        }
    }
    return rows;
}

CellCounts CountWholeView(const CountedTree& tree, std::span<const Triangle> tris, std::span<const BoundingBox> boxes, const Frustum& full,
                          std::span<const Ray> rays, SweepScratch& scratch) {
    CellCounts out;
    for (const Ray& ray : rays) {
        TraversalStats stats{};
        (void)TraverseCountedTree<true>(tree, tris, ray, scratch.trace, &stats);
        out.rayNodeTests += stats.boxTests;
        out.rayTriTests += stats.triTests;
    }
    CullStats stats{};
    std::uint32_t visibleCount = 0;
    QueryCountedTree<true>(tree, boxes, full, scratch.cull, std::span<std::uint32_t>(scratch.visible), visibleCount, &stats);
    out.cullNodeTests = stats.nodeTests;
    out.cullObjectTests = stats.objectTests;
    return out;
}

LadderParity CheckLadderTree(const CountedTree& tree, const FrustumCellLayout& layout, const LayoutFrame& frame, std::span<const Triangle> tris,
                             std::span<const BoundingBox> boxes, std::span<const Ray> rays, std::uint32_t stride, SweepScratch& scratch) {
    LadderParity out;
    const std::size_t step = std::max<std::size_t>(stride, 1u);
    for (std::size_t r = 0; r < rays.size(); r += step) {
        const Ray& ray = rays[r];
        float best = -1.0f;
        for (const Triangle& tri : tris) {
            const float t = detail::TriIntersect(tri, ray);
            if (t >= 0.0f && (best < 0.0f || t < best)) best = t;
        }
        const RayHit whole = TraverseCountedTree<false>(tree, tris, ray, scratch.trace, nullptr);
        ++out.rays;
        if (best >= 0.0f) ++out.hits;
        // Both paths run the same TriIntersect on the same ray, so a hit agrees to the bit.
        if (best < 0.0f ? whole.t >= 0.0f : whole.t != best) ++out.rayMismatches;

        // The ray cut into cells, front to back, stopping at its first hit.
        const std::uint32_t segmentCount = layout.SegmentRay(ray, frame, std::span<CellSegment>(scratch.segments));
        float cut = -1.0f;
        for (std::uint32_t s = 0; s < segmentCount && cut < 0.0f; ++s) {
            const CellSegment& segment = scratch.segments[s];
            cut = TraverseCountedTree<false>(tree, tris, ray, scratch.trace, nullptr, segment.tMin, segment.tMax).t;
        }
        const bool sameCut = best < 0.0f ? cut < 0.0f : cut >= 0.0f && std::abs(cut - best) <= kSegmentHitRelTol * best;
        if (!sameCut) ++out.segmentMismatches;
    }

    BruteForceIndex oracle;
    oracle.Build(boxes);
    std::uint32_t visibleCount = 0;
    QueryCountedTree<false>(tree, boxes, frame.full, scratch.cull, std::span<std::uint32_t>(scratch.visible), visibleCount, nullptr);
    std::vector<std::size_t> expected;
    oracle.Query(frame.full, expected);
    std::vector<std::size_t> got(scratch.visible.begin(), scratch.visible.begin() + visibleCount);
    std::sort(got.begin(), got.end());
    std::sort(expected.begin(), expected.end());
    ++out.cullQueries;
    if (got != expected) ++out.cullMismatches;
    return out;
}

} // namespace nosp::spatial::fcn
