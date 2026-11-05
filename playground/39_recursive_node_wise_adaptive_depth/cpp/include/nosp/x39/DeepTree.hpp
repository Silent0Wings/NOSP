#pragma once

// Trees of up to four split levels (playground idea 39). The engine's tree mode stops at
// heap nodes 0..6 (kFamilyTreeInternalNodes), while its builder takes any heap-ordered
// table, so everything here does what ResolveFamilyTree and x38::WalkTree do on a table of
// 15 split nodes: the same plane, the same split guard, the same child order.

#include "nosp/spatial/HierarchicalLabeler.hpp"
#include "nosp/spatial/PredictionEvaluator.hpp"
#include "nosp/spatial/SplitConstrainedBuilder.hpp"
#include "nosp/x38/TreeWalk.hpp"

#include <array>
#include <cstdint>
#include <span>
#include <vector>

namespace nosp::x39 {

/// Split levels a tree can hold, and the heap nodes 0..14 they make.
inline constexpr std::uint32_t kMaxLevels = 4;
inline constexpr std::uint32_t kDeepNodes = 15;
inline constexpr std::uint32_t kNoSlot = 0xFFFFFFFFu;

using DeepNodes = std::array<spatial::FamilyTreeNode, kDeepNodes>;
using DeepSpan = std::span<const spatial::FamilyTreeNode, kDeepNodes>;
using PlaneTable = std::array<spatial::SplitConstrainedBuilder::PlaneNode, kDeepNodes>;

/// A tree resolved against a mesh and a pose.
struct ResolvedDeepTree {
    PlaneTable builder{};                                 ///< builder slot order
    std::array<std::uint32_t, kDeepNodes> builderSlot{};  ///< heap node -> builder slot, or kNoSlot
    std::uint32_t forcedNodes = 0;                        ///< nodes that became explicit planes
    std::uint32_t refusedNodes = 0;                       ///< present nodes that could not split: SAH there and below
};

/// ResolveFamilyTree on the deeper table.
[[nodiscard]] ResolvedDeepTree ResolveDeepTree(std::span<const spatial::Triangle> tris, const Camera3D& camera, DeepSpan nodes,
                                               float minTriangleRatio);

/// The builder table with only the heap nodes in `heapMask` left forced: every other subtree
/// is SAH. The kept planes do not change, because a node's triangles depend on its ancestors
/// only. `heapMask` must be rooted: a kept node keeps its parent.
[[nodiscard]] PlaneTable MaskedBuilder(const ResolvedDeepTree& tree, std::uint32_t heapMask);

/// Heap nodes of `nodes` that are present and reached through present parents, as a mask.
[[nodiscard]] std::uint32_t PresentMask(DeepSpan nodes) noexcept;

/// A greedy axis label tree of `levels` split levels: at every node, the labeler's own
/// one-level answer on that node's triangles, box and rays. The first three levels are what
/// nosp_hier_datagen writes (the flow checks this); the labeler itself cannot go deeper.
[[nodiscard]] DeepNodes LabelDeepAxisTree(std::span<const spatial::Triangle> scene, const Camera3D& camera,
                                          const BoundingBox& sceneBounds, std::span<const Ray> rays, std::uint32_t levels,
                                          const spatial::HierarchicalLabelerConfig& config);

/// x38::WalkTree on the deeper table: one record per node, breadth first, the frozen feature
/// lanes included. A node's depth can reach 4; depth 4 nodes are never decided.
[[nodiscard]] std::vector<x38::WalkNode> WalkDeepTree(const x38::SceneFrame& scene, const Camera3D& camera,
                                                      std::span<const Ray> rays, DeepSpan nodes, float minTriangleRatio);

} // namespace nosp::x39
