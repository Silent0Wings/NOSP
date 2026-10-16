// StructureSelector — the per-view scoring oracle (see the header for the
// contract). This file contains no traversal and no counting of its own: it
// builds entrants through the entrant dispatch (`BuildCountedEntrant` or the
// caller's `entrantBuilder`) and measures them through `TraverseCountedTree`
// (trees) or `TraverseCountedGrid` (the uniform grid), so a cost it reports is a
// cost one of the two counted kernels produced.

#include "nosp/spatial/StructureSelector.hpp"

#include <algorithm>
#include <cstddef>
#include <string>
#include <type_traits>
#include <utility>

namespace nosp::spatial {

void StructureSelector::BuildViewIndependent(std::span<const Triangle> triangles,
                                             const PartitionConfig& cfg) {
    BuildViewIndependent(triangles, cfg, StructureSelectorOptions{});
}

void StructureSelector::BuildViewIndependent(std::span<const Triangle> triangles,
                                             const PartitionConfig& cfg,
                                             const StructureSelectorOptions& options) {
    // Rebuilding must not be able to leave a stale slot, tree or reason behind:
    // every output of the previous build is cleared first.
    slotEntrantIds_.clear();
    trees_.clear();
    grid_ = CountedGrid{};
    for (ExportResult& result : exportResults_) result = ExportResult{};

    // Owned copy: `Evaluate` has no mesh argument and stays `const`, so the
    // soup it walks has to live here.
    triangles_.assign(triangles.begin(), triangles.end());

    // One per-triangle AABB list, computed once, handed to EVERY entrant. Equal
    // build inputs are what make a cost difference attributable to structure.
    std::vector<BoundingBox> objectBoxes;
    ComputeTriangleBounds(triangles, objectBoxes);

    ExportInputs in{};
    in.triangles = triangles;
    in.objectBoxes = objectBoxes;
    in.bucketSize = cfg.bucketSize;
    in.maxDepth = cfg.maxDepth;
    in.binCount = cfg.binCount;
    in.traversalCost = cfg.traversalCost;
    in.intersectionCost = cfg.intersectionCost;

    // Retained measurement weights, so `Evaluate` needs no configuration.
    traversalCost_ = static_cast<double>(cfg.traversalCost);
    intersectionCost_ = static_cast<double>(cfg.intersectionCost);

    // The FlatBvhSah entrant's BuildConfig, clamped exactly as
    // BuildCountedSahTree clamps it; the NOSP-oracle tree reuses it so the only
    // difference between the two is the forced root plane.
    sahBuildConfig_ = BuildConfig{};
    sahBuildConfig_.leafSize = static_cast<std::uint16_t>(std::clamp<std::size_t>(cfg.bucketSize, 1, 64));
    sahBuildConfig_.binCount = static_cast<std::uint16_t>(std::clamp<std::size_t>(cfg.binCount, 2, 64));
    sahBuildConfig_.maxDepth =
        static_cast<std::uint16_t>(std::clamp<std::size_t>(cfg.maxDepth, 1, kMaxStackDepth - 1));
    sahBuildConfig_.traversalCost = cfg.traversalCost;
    sahBuildConfig_.intersectionCost = cfg.intersectionCost;

    const EntrantBuilderFn build =
        (options.entrantBuilder != nullptr) ? options.entrantBuilder : &BuildCountedEntrant;

    trees_.resize(kEntrantCount); // worst case: every entrant exports
    for (std::uint16_t id = 0; id < static_cast<std::uint16_t>(kEntrantCount); ++id) {
        CountedTree tree{};
        ExportResult result = build(id, in, tree);

        if (result.status == ExportStatus::Ok) {
            std::string why;
            if (!ValidateCountedTree(tree, triangles.size(), &why)) {
                // Downgrade rather than use: an unvalidated tree would produce a
                // real-looking cost for a structure that cannot reach every
                // primitive. The reason travels with the row.
                result.status = ExportStatus::Uncounted;
                result.reason = "failed ValidateCountedTree: " + why;
            }
        }

        if (result.status == ExportStatus::Ok) {
            // Ascending entrant-id order: slot index grows only with the id, so
            // the tie-break in `Evaluate` (lowest id wins) is the iteration order.
            slotEntrantIds_.push_back(id);
            trees_[slotEntrantIds_.size() - 1] = std::move(tree);
        }
        exportResults_[id] = std::move(result);
    }
    trees_.resize(slotEntrantIds_.size());

    // The grid is not a tree, so it never takes a slot: it replaces the
    // dispatch's verdict for its row only when it was asked for.
    if (options.includeUniformGrid) {
        const auto gridId = static_cast<std::size_t>(EntrantId::UniformGrid);
        ExportResult gridResult = BuildCountedGrid(objectBoxes, DefaultGridCellSize(objectBoxes), grid_);
        if (!gridResult.ok()) grid_ = CountedGrid{};
        exportResults_[gridId] = std::move(gridResult);
    }
}

void StructureSelector::TraceViewIndependent(std::span<const Ray> rays,
                                             StructureScratch& scratch,
                                             StructureViewResult& result) const noexcept {
    // Writing ALL kEntrantCount statuses is load-bearing: the zero fill leaves a
    // status byte at 0, which IS `ExportStatus::Ok`. A row skipped here would
    // masquerade as an exportable entrant with a cost of zero. Non-Ok rows must
    // carry status != Ok AND zero counters, because that status is the flag a
    // consumer filters on before reading a composite.
    for (std::uint16_t id = 0; id < static_cast<std::uint16_t>(kEntrantCount); ++id) {
        result.costs[id].status = exportResults_[id].status;
    }

    const std::size_t slots = slotEntrantIds_.size();
    const std::span<const Triangle> tris{ triangles_ };

    for (std::size_t slot = 0; slot < slots; ++slot) {
        const std::uint16_t id = slotEntrantIds_[slot];
        const CountedTree& tree = trees_[slot];

        // Size the scratch for THIS tree before walking it: the kernel's stack
        // is sized from the tree it is given, and an undersized stack silently
        // degrades child ordering (i.e. would understate the cost of a wide
        // tree). `Reserve` only grows when this tree needs more than every tree
        // seen so far, so a warm scratch allocates nothing here — that is what
        // the `no_alloc_per_pose` gate measures.
        scratch.trace.Reserve(tree);

        TraversalStats stats{};
        for (const Ray& ray : rays) {
            (void)TraverseCountedTree<true>(tree, tris, ray, scratch.trace, &stats);
        }

        EntrantCost& cost = result.costs[id];
        cost.nodeTests = stats.boxTests;
        cost.triTests = stats.triTests;
        cost.composite = CompositeTraversalCost(stats.boxTests, stats.triTests,
                                                traversalCost_, intersectionCost_);
        cost.status = ExportStatus::Ok;
    }

    const auto gridId = static_cast<std::size_t>(EntrantId::UniformGrid);
    if (exportResults_[gridId].ok()) {
        if (!scratch.grid.IsReservedFor(grid_)) scratch.grid.Reserve(grid_);
        TraversalStats stats{};
        for (const Ray& ray : rays) {
            (void)TraverseCountedGrid<true>(grid_, tris, ray, scratch.grid, &stats);
        }
        EntrantCost& cost = result.costs[gridId];
        cost.nodeTests = stats.boxTests;
        cost.triTests = stats.triTests;
        cost.composite = CompositeTraversalCost(stats.boxTests, stats.triTests,
                                                traversalCost_, intersectionCost_);
        cost.status = ExportStatus::Ok;
    }
}

namespace {

/// BYTE-deterministic from the first byte, padding included. A verdict is
/// written into a `.nospstruct` sidecar and hashed there (CRC32), and two
/// identical verdicts that differed in a padding byte would hash differently —
/// i.e. a checksum mismatch with no data change. GCC does not zero the padding
/// of a value-initialized aggregate, so it is filled explicitly here. Written
/// byte-wise rather than with `std::memset`: the members' default member
/// initializers make the aggregate non-trivial to GCC's `-Wclass-memaccess`,
/// while writing the object representation of a trivially copyable object
/// through `unsigned char*` is always well defined.
void ZeroFill(StructureViewResult& result) noexcept {
    static_assert(std::is_trivially_copyable_v<StructureViewResult>,
                  "StructureViewResult is zero-filled as raw bytes and must stay trivially copyable.");
    unsigned char* bytes = reinterpret_cast<unsigned char*>(&result);
    for (std::size_t i = 0; i < sizeof(result); ++i) bytes[i] = 0;
}

/// Winner, tieMask and marginPct over every `Ok` row, in ascending entrant id
/// (so a tie keeps the lowest id). With only tree slots `Ok` this is the same
/// iteration order the old slot loop had, so existing verdicts are unchanged.
///
/// The NOSP-oracle row is a REFERENCE, never a candidate: its root plane was
/// chosen on the very rays it is scored on and it cannot be built ahead of the
/// view (StructureExporters.cpp: "never cacheable, so never a label"). Letting it
/// win would name an undeployable structure and inflate view dependence.
[[nodiscard]] bool IsCandidate(const StructureViewResult& result, std::uint16_t id) noexcept {
    return result.costs[id].status == ExportStatus::Ok &&
           id != static_cast<std::uint16_t>(EntrantId::NospOracle);
}

void PickWinner(StructureViewResult& result) noexcept {
    constexpr auto kCount = static_cast<std::uint16_t>(kEntrantCount);

    // --- winner: status-gated argmin, strict `<` so ties keep the lowest id ---
    std::uint16_t winnerId = kCount;
    for (std::uint16_t id = 0; id < kCount; ++id) {
        const EntrantCost& cost = result.costs[id];
        if (!IsCandidate(result, id)) continue; // explicit: only Ok, cacheable rows are candidates
        if (winnerId == kCount || cost.composite < result.costs[winnerId].composite) {
            winnerId = id;
        }
    }

    if (winnerId == kCount) {
        // Nothing exportable: there is no verdict to publish. Returning an empty
        // result is honest; naming a winner would invent a comparison.
        return;
    }

    const double winnerComposite = result.costs[winnerId].composite;
    result.winner = winnerId;

    // tieMask: every Ok entrant within 0.1% of the winner. The winner's own bit
    // is always set (`c <= c * 1.001` holds for every non-negative c), and ids
    // 0..10 always fit the 32-bit mask; the bound check is a guard, not a case.
    for (std::uint16_t id = 0; id < kCount; ++id) {
        if (!IsCandidate(result, id)) continue;
        if (result.costs[id].composite <= winnerComposite * 1.001) {
            if (id < 32u) result.tieMask |= (1u << id);
        }
    }

    // marginPct: the winner's lead over the next-lowest DISTINCT composite, so
    // an exact tie pair reports 0.0 (no lead) rather than a phantom runner-up.
    if (winnerComposite > 0.0) {
        bool haveSecond = false;
        double secondBest = 0.0;
        for (std::uint16_t id = 0; id < kCount; ++id) {
            const EntrantCost& cost = result.costs[id];
            if (!IsCandidate(result, id)) continue;
            if (cost.composite <= winnerComposite) continue; // the winner or an exact tie
            if (!haveSecond || cost.composite < secondBest) {
                secondBest = cost.composite;
                haveSecond = true;
            }
        }
        if (haveSecond) {
            result.marginPct =
                static_cast<float>(100.0 * (secondBest - winnerComposite) / winnerComposite);
        }
    }
}

} // namespace

StructureViewResult StructureSelector::Evaluate(std::span<const Ray> rays,
                                                StructureScratch& scratch) const noexcept {
    StructureViewResult result;
    ZeroFill(result);
    TraceViewIndependent(rays, scratch, result);
    PickWinner(result);
    return result;
}

StructureViewResult StructureSelector::EvaluateWithNospRoot(std::span<const Ray> rays,
                                                            const SplitPlane& nospRoot,
                                                            StructureScratch& scratch) const noexcept {
    StructureViewResult result;
    ZeroFill(result);
    TraceViewIndependent(rays, scratch, result);

    // The per-view row starts Uncounted and becomes Ok only when the forced
    // root produced a usable tree that exports and validates.
    EntrantCost& cost = result.costs[static_cast<std::size_t>(EntrantId::NospOracle)];
    cost = EntrantCost{};
    cost.status = ExportStatus::Uncounted;

    try {
        const std::span<const Triangle> tris{ triangles_ };
        scratch.nospArena.Reserve(static_cast<std::uint32_t>(tris.size()));
        const FlatBVH bvh =
            SplitConstrainedBuilder::BuildWithSplit(tris, nospRoot, sahBuildConfig_, scratch.nospArena);
        if (HasUsableRoot(bvh) && ExportFlatBvh(bvh, scratch.nospTree).ok() &&
            ValidateCountedTree(scratch.nospTree, tris.size())) {
            scratch.trace.Reserve(scratch.nospTree);
            TraversalStats stats{};
            for (const Ray& ray : rays) {
                (void)TraverseCountedTree<true>(scratch.nospTree, tris, ray, scratch.trace, &stats);
            }
            cost.nodeTests = stats.boxTests;
            cost.triTests = stats.triTests;
            cost.composite = CompositeTraversalCost(stats.boxTests, stats.triTests,
                                                    traversalCost_, intersectionCost_);
            cost.status = ExportStatus::Ok;
        }
    } catch (...) {
        // Allocation failure in the per-view build: the row stays Uncounted.
        cost = EntrantCost{};
        cost.status = ExportStatus::Uncounted;
    }

    PickWinner(result);
    return result;
}

std::uint16_t StructureSelector::Size() const noexcept {
    return static_cast<std::uint16_t>(slotEntrantIds_.size());
}

const CountedTree* StructureSelector::Tree(std::uint16_t slot) const noexcept {
    if (static_cast<std::size_t>(slot) >= trees_.size()) return nullptr;
    return &trees_[slot];
}

std::span<const std::uint16_t> StructureSelector::EntrantIds() const noexcept {
    return std::span<const std::uint16_t>(slotEntrantIds_);
}

std::span<const ExportResult> StructureSelector::ExportResults() const noexcept {
    return std::span<const ExportResult>(exportResults_);
}

std::size_t StructureSelector::MemoryUsage() const noexcept {
    std::size_t bytes = 0;
    for (const CountedTree& tree : trees_) {
        bytes += tree.nodes.size() * sizeof(CountedNode);
        bytes += tree.primIndices.size() * sizeof(std::uint32_t);
    }
    return bytes;
}

} // namespace nosp::spatial
