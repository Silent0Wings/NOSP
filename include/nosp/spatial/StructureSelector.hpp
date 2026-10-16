#pragma once

// StructureSelector — the per-view scoring oracle
// (plan_per_view_structure_selection.md Stage 2 Item 4).
//
// THE QUESTION IT ANSWERS: given one camera view's ray grid, which spatial
// partitioning structure is cheapest to trace that grid through?
//
// HOW IT ANSWERS IT. Every backend is first translated into the ONE common
// counted form (`CountedTree` via `BuildCountedEntrant`) and then walked with
// the ONE counted kernel (`TraverseCountedTree<true>`). Nothing here counts,
// orders children, or scores a backend itself: a selector that re-implemented a
// traversal would be measuring a second implementation of the thing it claims
// to compare. The only numbers this class produces are sums of the kernel's
// `boxTests` / `triTests` under the composite figure
// `Ct*nodeTests + Ci*triTests` (`CompositeTraversalCost`, `TraversalKernel.hpp`),
// which is what makes a box count alone ungameable
// (backlog `box-test-metric-is-gameable`).
//
// SEMANTICS, spelled out because the tournament publishes these numbers:
//
//   * `BuildViewIndependent` is view-INDEPENDENT: it builds every entrant once,
//     over the whole mesh, from ONE shared input set (identical triangle span,
//     identical per-triangle AABB list, identical `PartitionConfig`), so a cost
//     difference between two entrants can only come from the STRUCTURE. Splits
//     that need a view (the NOSP-oracle root plane) are deliberately not built
//     here; they are not cacheable in a bucket and never become labels.
//   * Only `ExportStatus::Ok` entrants receive a slot, in ASCENDING entrant-id
//     order. `Uncounted` and `NotApplicable` entrants are recorded verbatim in
//     `ExportResults()` with their reason and are never traced, never scored,
//     and never a winner. No look-alike structure is substituted for them:
//     a fabricated number for an unmeasured backend is worse than a blank row.
//   * A kept tree that fails `ValidateCountedTree` is DOWNGRADED to
//     `Uncounted` carrying the validator's reason, so an exporter bug shows up
//     as a missing row with a diagnosis instead of as a wrong cost.
//   * `Evaluate` traces the same rays through every slot and fills
//     `costs[entrantId]` (INDEXED BY ENTRANT ID, not by slot). Entrants with no
//     slot keep `status != Ok`; their counters are 0 and their composite is
//     MEANINGLESS and must never be read as a cost. The candidate rule is
//     explicit and status-gated, never a raw minimum over the whole array.
//   * `winner` is the `Ok` entrant with the lowest composite; a tie breaks to
//     the LOWEST entrant id, which is what makes the result reproducible across
//     runs, builds and machines. When NO entrant is `Ok` (an empty mesh, or a
//     mesh no exporter accepts) there is no verdict to publish: `winner` keeps
//     its default 0 and `costs[0].status != Ok`, so a caller must read the
//     winning row's status before treating `winner` as a decision.
//   * `tieMask` marks every `Ok` entrant within 0.1% of the winner
//     (`composite <= winnerComposite * 1.001`); the winner's own bit is always
//     set. Entrant ids 0..10 fit the 32-bit mask.
//   * `marginPct` is the winner's lead over the next-lowest DISTINCT composite,
//     `100 * (secondBest - winner) / winner`, and 0.0f when there is no such
//     second value (fewer than two distinct `Ok` composites) or the winner's
//     composite is not positive.
//   * Determinism (plan Stage 2): no unordered containers, no timing, no
//     parallelism, no floating-point reduction order that depends on input
//     order. The same rays produce a byte-identical `StructureViewResult`.
//
// ALLOCATION. `BuildViewIndependent` allocates freely — it runs once per mesh.
// `Evaluate` allocates ONLY on the pass that sizes the caller's
// `StructureScratch` for the trees it is about to trace (a `CountedScratch` is
// reserved per slot, because the stack is sized from the tree being walked, and
// an undersized stack would silently degrade child ordering). Every later
// `Evaluate` with a scratch that has already seen these trees only writes into
// reserved capacity, which is what the `no_alloc_per_pose` gate measures.
//
// OPTIONAL ENTRANTS (StructureSelectorOptions; all off by default, so every
// existing caller keeps its exact entrant set and bytes):
//   * `entrantBuilder` swaps the export dispatch, e.g. for
//     `BuildCountedEntrantWithVendored` (VendoredExporters.hpp), which adds the
//     madmann91 BVH, tinybvh and R-tree entrants.
//   * `includeUniformGrid` builds the uniform-grid entrant as a `CountedGrid`
//     at the backend's own cell size (`DefaultGridCellSize`) and traces it with
//     the counted DDA (GridDdaTraversal.hpp). It has no tree slot; it fills
//     `costs[UniformGrid]` and competes for the winner like any `Ok` row.
//   * `EvaluateWithNospRoot` adds the per-view NOSP-oracle entrant: the given
//     root plane forced by `SplitConstrainedBuilder::BuildWithSplit` with the
//     SAME BuildConfig as the `FlatBvhSah` entrant, exported by `ExportFlatBvh`
//     and traced by the same kernel. Its row is a REFERENCE: it is measured but
//     never a winner / tie / margin candidate (it is not cacheable, so it can
//     never be a label). A plane whose build has no usable root
//     (`HasUsableRoot` false) leaves that view's row `Uncounted`. That path
//     builds a tree per view and therefore allocates; the zero-allocation gate
//     covers `Evaluate` only.

#include "nosp/Core.hpp"
#include "nosp/spatial/CountedTree.hpp"
#include "nosp/spatial/GridDdaTraversal.hpp"
#include "nosp/spatial/MeshSplitter.hpp"            // SplitPlane
#include "nosp/spatial/PartitionConfigSchema.hpp"
#include "nosp/spatial/SplitConstrainedBuilder.hpp" // BuildArena, BuildConfig
#include "nosp/spatial/StructureExporters.hpp" // ExportStatus, ExportResult, kEntrantCount
#include "nosp/spatial/TraversalKernel.hpp"    // Triangle, Ray

#include <array>
#include <cstddef>
#include <cstdint>
#include <span>
#include <vector>

namespace nosp::spatial {

/// One entrant's measured cost for one view.
///
/// `status != ExportStatus::Ok` means this row is NOT a candidate: it was never
/// traced, so `nodeTests`, `triTests` and `composite` carry no information and
/// must not be compared against a real cost.
struct EntrantCost {
    std::uint64_t nodeTests = 0;   ///< Summed box tests (one per popped node, root included)
    std::uint64_t triTests = 0;    ///< Summed triangle tests
    double composite = 0.0;        ///< Ct*nodeTests + Ci*triTests; meaningless unless status == Ok
    ExportStatus status = ExportStatus::Uncounted;
};

/// The selector's verdict for one view's ray grid. Plain, trivially copyable
/// data — the determinism gate compares two of these BYTE for byte, and
/// `Evaluate` zero-fills the object so that padding is defined as well (the
/// `.nospstruct` sidecar hashes this struct with a CRC32, and undefined padding
/// would make two identical verdicts hash differently).
struct StructureViewResult {
    std::array<EntrantCost, kEntrantCount> costs{}; ///< INDEXED BY ENTRANT ID (0..kEntrantCount-1)
    std::uint16_t winner = 0;                       ///< Entrant id of the cheapest `Ok` entrant
    float marginPct = 0.0f;                         ///< Winner's lead over the next distinct cost, %
    std::uint32_t tieMask = 0;                      ///< Bit per entrant id: within 0.1% of the winner
};

/// Caller-owned, reusable traversal buffers. Reserve-by-first-use: size it once
/// (`Evaluate` does it for you on the first call) and every later call is
/// allocation-free.
struct StructureScratch {
    CountedScratch trace;
    GridScratch grid;          ///< Uniform-grid mailbox (only with includeUniformGrid)
    CountedTree nospTree;      ///< Per-view NOSP-oracle tree (EvaluateWithNospRoot)
    BuildArena nospArena;      ///< Builder scratch for the NOSP-oracle tree
};

/// Signature of an entrant export dispatch (`BuildCountedEntrant` and
/// `BuildCountedEntrantWithVendored` both match it).
using EntrantBuilderFn = ExportResult (*)(std::uint16_t, const ExportInputs&, CountedTree&);

struct StructureSelectorOptions {
    EntrantBuilderFn entrantBuilder = nullptr; ///< nullptr = BuildCountedEntrant
    bool includeUniformGrid = false;           ///< Counted-DDA uniform-grid entrant
};

/// The scoring oracle: build the view-independent entrants once, then evaluate
/// any number of camera views against them.
class StructureSelector {
public:
    /// Build EVERY entrant id in `0..kEntrantCount-1` once over \p triangles.
    ///
    /// \p triangles and its per-triangle AABB list are the single shared build
    /// input for every entrant. Results are recorded per entrant id in
    /// `ExportResults()`; the `Ok` ones additionally become slots in ascending
    /// entrant-id order. Any tree that fails `ValidateCountedTree` is
    /// downgraded to `Uncounted` with the validator's reason.
    ///
    /// The triangle soup is COPIED so that `Evaluate` needs no mesh argument and
    /// can stay `const`. `cfg.bucketSize`, `cfg.maxDepth`, `cfg.binCount`,
    /// `cfg.traversalCost` and `cfg.intersectionCost` are passed to every
    /// exporter; the two cost weights are also retained as the measurement
    /// weights (Ct, Ci) used by `Evaluate`.
    void BuildViewIndependent(std::span<const Triangle> triangles,
                              const PartitionConfig& cfg);

    /// Same, with the optional entrants of \p options (see the file comment).
    void BuildViewIndependent(std::span<const Triangle> triangles,
                              const PartitionConfig& cfg,
                              const StructureSelectorOptions& options);

    /// Trace \p rays through every slot and pick the winner.
    ///
    /// May reserve \p scratch storage on the first call for a given tree set —
    /// after one warm-up view, the per-pose path performs no heap allocation.
    /// Never throws: malformed input degrades to misses and empty rows.
    [[nodiscard]] StructureViewResult Evaluate(std::span<const Ray> rays,
                                               StructureScratch& scratch) const noexcept;

    /// `Evaluate` plus the per-view NOSP-oracle entrant built with \p nospRoot
    /// forced at the root. Allocates (it builds a tree); never throws.
    [[nodiscard]] StructureViewResult EvaluateWithNospRoot(std::span<const Ray> rays,
                                                           const SplitPlane& nospRoot,
                                                           StructureScratch& scratch) const noexcept;

    /// The counted uniform grid (empty unless built with includeUniformGrid).
    [[nodiscard]] const CountedGrid& Grid() const noexcept { return grid_; }

    /// The retained triangle copy every entrant is traced against.
    [[nodiscard]] std::span<const Triangle> Triangles() const noexcept { return triangles_; }

    /// The BuildConfig of the `FlatBvhSah` entrant (and of the NOSP-oracle tree).
    [[nodiscard]] const BuildConfig& SahBuildConfig() const noexcept { return sahBuildConfig_; }

    /// Number of `Ok` slots (i.e. entrants that can be scored).
    [[nodiscard]] std::uint16_t Size() const noexcept;

    /// Exported tree of slot \p slot in `[0, Size())`; `nullptr` when out of range.
    [[nodiscard]] const CountedTree* Tree(std::uint16_t slot) const noexcept;

    /// Slot -> entrant id, ascending. `Size()` entries; empty before a build.
    [[nodiscard]] std::span<const std::uint16_t> EntrantIds() const noexcept;

    /// Entrant id -> export outcome (every id, `Ok` or not), with the verbatim
    /// reason for every non-`Ok` row. This is the bucket table.
    [[nodiscard]] std::span<const ExportResult> ExportResults() const noexcept;

    /// Summed bytes of the exported trees this selector owns:
    /// `nodes * sizeof(CountedNode) + primIndices * sizeof(uint32_t)` over the
    /// kept slots. The retained triangle copy is not an exported tree and is
    /// deliberately not counted here.
    [[nodiscard]] std::size_t MemoryUsage() const noexcept;

private:
    std::vector<Triangle> triangles_;                    ///< Owned mesh copy for Evaluate
    std::vector<std::uint16_t> slotEntrantIds_;          ///< Slot -> entrant id, ascending
    std::vector<CountedTree> trees_;                     ///< Slot -> tree (`Size()` entries)
    std::array<ExportResult, kEntrantCount> exportResults_{}; ///< Entrant id -> result
    double traversalCost_ = 1.0;                         ///< Ct, retained from the build
    double intersectionCost_ = 1.2;                      ///< Ci, retained from the build
    CountedGrid grid_;                                   ///< Uniform-grid entrant (optional)
    BuildConfig sahBuildConfig_{};                       ///< FlatBvhSah / NOSP-oracle build config

    /// Trace the view-independent entrants (+ grid) into \p result (zero-filled
    /// by the caller); the winner is NOT picked here.
    void TraceViewIndependent(std::span<const Ray> rays, StructureScratch& scratch,
                              StructureViewResult& result) const noexcept;
};

} // namespace nosp::spatial
