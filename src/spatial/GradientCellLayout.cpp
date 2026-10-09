// Variant A of the partitioner-gradient cell layout: the cell IS the whole view
// (plan_partitioner_gradient_whole_view.md Stage 1 Item 1).
//
// Everything here is deliberately trivial, and each triviality is load-bearing:
//
//   * `SegmentRay` emits exactly one segment spanning the frame's full ray
//     range, so the counted kernel runs with `tMin == 0.0f` and follows the
//     same float path as `TraverseRay<true>`. That is what makes variant A's
//     ray costs BIT-equal to `StructureSelector::Evaluate` (the
//     `equals_structure_selector` gate) instead of merely close, and it is why
//     the two entries can never disagree about which structure wins a view.
//   * `CellFrusta` hands back `frame.full` unchanged, so the culling workload is
//     one whole-frustum query and `equals_plain_query` holds by construction.
//   * Both `CountOverhead` overloads add zero. A whole-view layout has no
//     dispatch cost to charge: the "dispatch" is the call the labeler was going
//     to make anyway. Charging anything here would tax variant A for the
//     overhead of not having a decomposition.
//
// The methods are written out rather than defaulted inline so that the
// invariants above have a single, greppable home when variants B and C land.

#include "nosp/spatial/GradientCellLayout.hpp"

namespace nosp::spatial {

std::uint32_t WholeViewLayout::DomainOf(std::uint32_t cell) const noexcept {
    // One domain, so every cell maps to 0. An out-of-range cell is a caller
    // bug; returning 0 keeps the contract total (no out-of-bounds domain index
    // can be produced) and is caught by the `CellCount() == 1` assertions the
    // tests make on every call path.
    (void)cell;
    return 0;
}

std::uint32_t WholeViewLayout::SegmentRay(const Ray& ray,
                                          const LayoutFrame& frame,
                                          std::span<CellSegment> out) const noexcept {
    (void)ray; // The cell is the whole view: the ray's own geometry never splits it.
    if (out.empty()) return 0;
    out[0].cell = 0;
    out[0].tMin = frame.nearT;
    out[0].tMax = frame.farT;
    return 1;
}

void WholeViewLayout::CellFrusta(const LayoutFrame& frame,
                                 std::span<CellFrustum> out) const noexcept {
    if (out.empty()) return;
    out[0].cell = 0;
    out[0].frustum = frame.full;
    out[0].active = true;
}

void WholeViewLayout::CountOverhead(const Ray& ray,
                                    const LayoutFrame& frame,
                                    TraversalStats& stats) const noexcept {
    (void)ray;
    (void)frame;
    (void)stats; // Zero dispatch overhead: nothing to charge, by design.
}

void WholeViewLayout::CountOverhead(const LayoutFrame& frame,
                                    CullStats& stats) const noexcept {
    (void)frame;
    (void)stats; // Zero dispatch overhead: nothing to charge, by design.
}

void BeginCellUnion(CullScratch& unionScratch) noexcept {
    // Epoch 0 is reserved so a freshly zeroed stamp array means "never seen".
    std::uint32_t epoch = unionScratch.epoch + 1u;
    if (epoch == 0u) { // wrapped: clear every stamp once, then restart
        for (std::uint32_t& stamp : unionScratch.stamp) stamp = 0u;
        epoch = 1u;
    }
    unionScratch.epoch = epoch;
}

std::uint32_t AddToCellUnion(std::span<const std::uint32_t> cellVisible,
                             CullScratch& unionScratch,
                             std::span<std::uint32_t> unionOut,
                             std::uint32_t& unionCount) noexcept {
    const std::uint32_t epoch = unionScratch.epoch;
    const std::size_t stampCap = unionScratch.stamp.size();
    std::uint32_t duplicates = 0;
    for (const std::uint32_t id : cellVisible) {
        if (id >= stampCap) continue;
        if (unionScratch.stamp[id] == epoch) {
            ++duplicates;
            continue;
        }
        unionScratch.stamp[id] = epoch;
        if (unionCount < unionOut.size()) unionOut[unionCount++] = id;
    }
    return duplicates;
}

} // namespace nosp::spatial
