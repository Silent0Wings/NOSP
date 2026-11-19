#pragma once

// Vendored-backend exporters (plan_per_view_structure_selection.md Stage 1
// Item 3, Stage 2 Item 2): madmann91/bvh, tinybvh and the indexicon R-tree,
// each translated read-only into the common counted form.
//
// Each `ExportX` is a friend of its adapter and is DEFINED IN THAT ADAPTER'S
// .cpp, the only translation unit that sees the vendored state type. That keeps
// vendored includes out of every header and needs no new public accessor.
//
// What these exports are, and what they are not (StructureExporters.hpp,
// "The caveat that must travel with any vendored export"): the node boxes and
// leaf primitive sets are exactly the library's own. None of these libraries
// stores a split axis; the two binary exports derive it from the child boxes
// (`AssignNearFirstHints`), and the kernel's near-first rule is the common one,
// not the library's native order. A cost measured here
// is "that structure, traversed by the one common kernel". It must never be
// reported as the library's native traversal cost.

#include "nosp/spatial/CountedTree.hpp"
#include "nosp/spatial/IndexiconAdapters.hpp"
#include "nosp/spatial/SpatialIndex.hpp"
#include "nosp/spatial/StructureExporters.hpp"
#include "nosp/spatial/TinyBVHIndex.hpp"

namespace nosp::spatial {

/// madmann91/bvh v2 node set of a built `BVHIndex` -> counted form.
/// `Uncounted` (with a reason) before the first Build() or for an empty build.
[[nodiscard]] ExportResult ExportBvhIndex(const BVHIndex& index, CountedTree& out);

/// tinybvh node set of a built `TinyBVHIndex` -> counted form.
[[nodiscard]] ExportResult ExportTinyBvh(const TinyBVHIndex& index, CountedTree& out);

/// indexicon R-tree (MBR) node set of a built `IndexiconRTreeMBRIndex` -> counted form.
[[nodiscard]] ExportResult ExportRTree(const IndexiconRTreeMBRIndex& index, CountedTree& out);

/// Build the backend over `in.objectBoxes` with a `PartitionConfig` carrying
/// `in.bucketSize`, `in.maxDepth`, `in.binCount`, `in.traversalCost` and
/// `in.intersectionCost`, then export it. Empty input -> `Uncounted`.
/// What each backend actually honours: madmann91 maps bucketSize (clamped to
/// 1..15) and binCount; tinybvh ignores the config (compile-time BVHBINS = 8, own
/// leaf policy); the indexicon R-tree ignores it (compile-time fanout). A config
/// sweep must not label repeated builds of the last two as separate entrants.
[[nodiscard]] ExportResult BuildCountedBvhIndex(const ExportInputs& in, CountedTree& out);
[[nodiscard]] ExportResult BuildCountedTinyBvh(const ExportInputs& in, CountedTree& out);
[[nodiscard]] ExportResult BuildCountedRTree(const ExportInputs& in, CountedTree& out);

/// `BuildCountedEntrant` plus the three vendored exports above (defined in
/// VendoredExporters.cpp). It is a separate entry point, not a change to
/// `BuildCountedEntrant`, so the targets that link only the counted kernel do
/// not pick up the vendored libraries' sources and include paths. Pass it as
/// `StructureSelectorOptions::entrantBuilder` to score the vendored entrants.
[[nodiscard]] ExportResult BuildCountedEntrantWithVendored(std::uint16_t entrantId,
                                                           const ExportInputs& in,
                                                           CountedTree& out);

} // namespace nosp::spatial
