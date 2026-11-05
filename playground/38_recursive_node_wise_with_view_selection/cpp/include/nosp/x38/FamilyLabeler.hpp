#pragma once

// Greedy depth <= 3 label trees restricted to ONE split family (playground idea 38).
//
// HierarchicalLabeler always scores the axis family and lets the listed families
// compete with it, so it cannot produce a tree whose every node belongs to one
// non-axis family. This is the same greedy recursion (node-local triangles, tight
// bounds and penetrating rays; same termination rules and degenerate guard), with
// only that family allowed to win. A node with no valid candidate is an unlabelled
// leaf: it never falls back to another family.
//
// The axis family's own labels stay nosp_hier_datagen's; this function refuses it.

#include "nosp/spatial/HierarchicalLabeler.hpp"

#include <span>
#include <string_view>

namespace nosp::x38 {

/// `family` is a registry name other than "axis" (MakeSplitFamilyByName). Returns an
/// invalid label (valid == false, no nodes) for an unknown name, for "axis", and for an
/// empty scene or ray set. config.families is ignored: the family is the argument.
/// config.evaluator.viewDepthSteps is forced to 0, as in the labeler.
[[nodiscard]] spatial::HierarchicalLabel LabelSingleFamily(std::span<const spatial::Triangle> scene,
                                                           const Camera3D& camera,
                                                           const BoundingBox& sceneBounds,
                                                           std::span<const Ray> rays,
                                                           std::string_view family,
                                                           const spatial::HierarchicalLabelerConfig& config);

} // namespace nosp::x38
