// Structure exporters — see StructureExporters.hpp for the contract.
//
// The only job of this file is TRANSLATION into `CountedTree`. It does not
// score, does not count, and does not choose a winner; the single counted kernel
// does all three downstream. Two consequences are deliberate:
//
//   * `ExportFlatBvh` copies `axis` per node. That one byte is what lets the
//     counted kernel reproduce `TraverseRay`'s sign-based near-child ordering,
//     and therefore what makes the gradient work's whole-view ray costs
//     BIT-equal to the existing per-view labels instead of merely close.
//   * Every entrant this file cannot faithfully export is reported `Uncounted`
//     with a reason that names the missing piece. No look-alike substitution is
//     made anywhere: a substituted structure would produce a real number for a
//     structure that was never measured, which is worse than a blank row.

#include "nosp/spatial/StructureExporters.hpp"

#include "nosp/spatial/BinnedSAHSplitter.hpp"
#include "nosp/spatial/SplitConstrainedBuilder.hpp"

#include <algorithm>
#include <cmath>
#include <cstddef>
#include <utility>
#include <vector>

namespace nosp::spatial {
namespace {

[[nodiscard]] ExportResult Ok() {
    return ExportResult{ ExportStatus::Ok, {} };
}

[[nodiscard]] ExportResult Uncounted(std::string reason) {
    return ExportResult{ ExportStatus::Uncounted, std::move(reason) };
}

[[nodiscard]] ExportResult NotApplicable(std::string reason) {
    return ExportResult{ ExportStatus::NotApplicable, std::move(reason) };
}

/// Longest root-to-leaf path, counted in nodes. Used for `CountedTree::maxDepth`
/// so the scratch sizing and the memory report do not have to guess.
[[nodiscard]] std::uint32_t MeasureDepth(const std::vector<CountedNode>& nodes,
                                         std::uint32_t index,
                                         std::uint32_t depth) noexcept {
    if (index >= nodes.size()) return depth;
    const CountedNode& node = nodes[index];
    if (node.childCount == 0) return depth;
    std::uint32_t deepest = depth;
    for (std::uint32_t k = 0; k < node.childCount; ++k) {
        const std::uint32_t child = node.firstChild + k;
        if (child >= nodes.size()) break;
        deepest = std::max(deepest, MeasureDepth(nodes, child, depth + 1));
    }
    return deepest;
}

/// The reason shared by the vendored backends whose node set is simply not
/// reachable. Named once so the bucket table cannot accumulate six paraphrases
/// of the same gap and make it look like six different problems.
constexpr std::string_view kNoAccessorReason =
    "vendored node set has no read-only accessor yet (plan_per_view_structure_selection.md "
    "Stage 1 Item 3); not substituted, not scored";

/// OrthoTree parks "stucked" boxes on INTERNAL nodes. `CountedTree` is a leaf
/// iff `childCount == 0` and its kernels never test primitives on an internal
/// node, so this is a shape the counted form cannot represent — exporting it
/// would mean inventing leaf children the library does not have.
constexpr std::string_view kStuckOnInternalReason =
    "attcs/OrthoTree parks stucked boxes on INTERNAL nodes; CountedTree has no way to carry "
    "primitives on an internal node, so an export would have to invent children the library "
    "does not have";

/// The sparse hash stores no cell box (it is derived, and the adapter pads it at
/// query time) and has no root node to start from.
constexpr std::string_view kNoCellBoxReason =
    "the sparse hash stores no per-cell box (it is derived, and the adapter pads it at query "
    "time) and exposes no root, so there is nothing to count cells against";

/// PCA-oriented and kd are NOT blocked by a missing accessor, and saying so
/// would send the next reader after the wrong fix. Each has its own reason.
/// PCA-oriented is NOT blocked at all any more: its `Nodes()` / `PrimIndices()`
/// are public and its node boxes are world-space, so it exports faithfully
/// (`ExportPcaOriented`). Its former reason string is deliberately deleted rather
/// than left unused, so no reader can conclude from a stale table that the
/// "rotated frame" premise of the parent plan was ever true — it was not.
constexpr std::string_view kKdUnsoundReason =
    "indexicon kd builds node regions from the full-float-range default narrowed only by cuts at "
    "primitive CENTRES, so node regions are not primitive bounds and an exported tree could not "
    "answer rays correctly; unsound to export, not merely unreachable";

} // namespace

std::string_view EntrantName(std::uint16_t id) noexcept {
    switch (static_cast<EntrantId>(id)) {
        case EntrantId::BruteForce:  return "bruteforce";
        case EntrantId::BvhIndex:    return "bvh-index";
        case EntrantId::TinyBvh:     return "tinybvh";
        case EntrantId::FlatBvhSah:  return "flatbvh-sah";
        case EntrantId::Octree:      return "octree";
        case EntrantId::UniformGrid: return "uniform-grid";
        case EntrantId::KdTree:      return "kdtree";
        case EntrantId::RTree:       return "rtree";
        case EntrantId::PcaOriented: return "pca-oriented";
        case EntrantId::NospOracle:  return "nosp-oracle";
        case EntrantId::Quadtree:    return "quadtree";
    }
    return "unknown";
}

void ComputeTriangleBounds(std::span<const Triangle> triangles,
                           std::vector<BoundingBox>& out) {
    out.clear();
    out.reserve(triangles.size());
    for (const Triangle& tri : triangles) {
        BoundingBox box{};
        box.min = { std::min({ tri.v0.x, tri.v1.x, tri.v2.x }),
                    std::min({ tri.v0.y, tri.v1.y, tri.v2.y }),
                    std::min({ tri.v0.z, tri.v1.z, tri.v2.z }) };
        box.max = { std::max({ tri.v0.x, tri.v1.x, tri.v2.x }),
                    std::max({ tri.v0.y, tri.v1.y, tri.v2.y }),
                    std::max({ tri.v0.z, tri.v1.z, tri.v2.z }) };
        out.push_back(box);
    }
}

ExportResult ExportFlatBvh(const FlatBVH& bvh, CountedTree& out) {
    out.nodes.clear();
    out.primIndices.clear();
    out.maxChildren = 0;
    out.maxDepth = 0;

    if (bvh.nodes.empty()) {
        return Uncounted("builder produced an empty FlatBVH; nothing to traverse");
    }

    out.nodes.resize(bvh.nodes.size());
    for (std::size_t i = 0; i < bvh.nodes.size(); ++i) {
        const BvhNode& src = bvh.nodes[i];
        CountedNode& dst = out.nodes[i];
        dst.box = src.box;
        dst.axis = static_cast<std::uint8_t>(src.axis & 3u);
        if (src.count > 0) {
            dst.childCount = 0;
            dst.firstChild = 0;
            dst.firstPrim = src.leftOrFirst;
            dst.primCount = src.count;
        } else {
            dst.childCount = 2;
            dst.firstChild = src.leftOrFirst;
            dst.firstPrim = 0;
            dst.primCount = 0;
            out.maxChildren = 2;
        }
    }

    out.primIndices = bvh.primIndices;
    out.maxDepth = MeasureDepth(out.nodes, 0, 1);
    return Ok();
}

void AssignNearFirstHints(CountedTree& tree) noexcept {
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

ExportResult BuildCountedSahTree(const ExportInputs& in, CountedTree& out) {
    if (in.triangles.empty()) {
        return Uncounted("empty triangle span; no structure to build");
    }

    BuildConfig cfg{};
    // BuildConfig clamps leafSize to [1, 64]; clamp here too so the recorded
    // entrant label matches what the builder actually did.
    const std::size_t leaf = std::clamp<std::size_t>(in.bucketSize, 1, 64);
    cfg.leafSize = static_cast<std::uint16_t>(leaf);
    cfg.binCount = static_cast<std::uint16_t>(std::clamp<std::size_t>(in.binCount, 2, 64));
    cfg.maxDepth = static_cast<std::uint16_t>(std::clamp<std::size_t>(in.maxDepth, 1, kMaxStackDepth - 1));
    cfg.traversalCost = in.traversalCost;
    cfg.intersectionCost = in.intersectionCost;

    BuildArena arena;
    arena.Reserve(static_cast<std::uint32_t>(in.triangles.size()));
    const FlatBVH bvh = SplitConstrainedBuilder::BuildDefaultSAH(in.triangles, cfg, arena);
    return ExportFlatBvh(bvh, out);
}

ExportResult BuildCountedBruteForce(std::span<const BoundingBox> objectBoxes, CountedTree& out) {
    out.nodes.clear();
    out.primIndices.clear();
    out.maxChildren = 0;
    out.maxDepth = 1;

    if (objectBoxes.empty()) {
        return Uncounted("no objects; the oracle has nothing to scan");
    }

    // One leaf holding every object: the cost ceiling. It is a real structure
    // (the oracle's own), not a stand-in for a hierarchy, and it is why "no
    // partitioning at all" appears as a measurable row instead of an assumption.
    BoundingBox box{};
    box.min = objectBoxes[0].min;
    box.max = objectBoxes[0].max;
    for (const BoundingBox& b : objectBoxes) {
        box.min = { std::min(box.min.x, b.min.x), std::min(box.min.y, b.min.y), std::min(box.min.z, b.min.z) };
        box.max = { std::max(box.max.x, b.max.x), std::max(box.max.y, b.max.y), std::max(box.max.z, b.max.z) };
    }

    CountedNode root{};
    root.box = box;
    root.childCount = 0;
    root.firstChild = 0;
    root.axis = 0;
    root.firstPrim = 0;
    root.primCount = static_cast<std::uint32_t>(objectBoxes.size());
    out.nodes.push_back(root);

    out.primIndices.resize(objectBoxes.size());
    for (std::size_t i = 0; i < objectBoxes.size(); ++i) {
        out.primIndices[i] = static_cast<std::uint32_t>(i);
    }
    return Ok();
}

ExportResult ExportPcaOriented(const PCAOrientedIndex& index, CountedTree& out) {
    out.nodes.clear();
    out.primIndices.clear();
    out.maxChildren = 0;
    out.maxDepth = 0;

    const std::span<const PCAOrientedIndex::Node> src = index.Nodes();
    if (src.empty()) {
        return Uncounted("PCA-oriented index has no nodes; build it before exporting");
    }

    // The layout is the TraversalKernel BvhNode convention (count == 0 means
    // internal, children at childOrFirst and childOrFirst + 1), so the node
    // mapping is direct and the binary near-first rule transfers unchanged.
    out.nodes.resize(src.size());
    for (std::size_t i = 0; i < src.size(); ++i) {
        const PCAOrientedIndex::Node& s = src[i];
        CountedNode& d = out.nodes[i];
        d.box = s.box; // already a world-space conservative AABB
        d.axis = static_cast<std::uint8_t>(s.axis & 3u);
        if (s.count > 0) {
            d.childCount = 0;
            d.firstChild = 0;
            d.firstPrim = s.childOrFirst;
            d.primCount = s.count;
        } else {
            d.childCount = 2;
            d.firstChild = s.childOrFirst;
            d.firstPrim = 0;
            d.primCount = 0;
            out.maxChildren = 2;
        }
    }

    const std::span<const std::uint32_t> prims = index.PrimIndices();
    out.primIndices.assign(prims.begin(), prims.end());
    out.maxDepth = MeasureDepth(out.nodes, 0, 1);
    return Ok();
}

ExportResult BuildCountedPcaOriented(const ExportInputs& in, CountedTree& out) {
    if (in.objectBoxes.empty()) {
        return Uncounted("no objects; nothing for the PCA-oriented builder to partition");
    }
    PartitionConfig cfg{};
    cfg.bucketSize = in.bucketSize;
    cfg.maxDepth = in.maxDepth;
    PCAOrientedIndex index(cfg);
    index.Build(in.objectBoxes);
    return ExportPcaOriented(index, out);
}

ExportResult BuildCountedEntrant(std::uint16_t entrantId,
                                 const ExportInputs& in,
                                 CountedTree& out) {
    switch (static_cast<EntrantId>(entrantId)) {
        case EntrantId::BruteForce:
            return BuildCountedBruteForce(in.objectBoxes, out);

        case EntrantId::FlatBvhSah:
            return BuildCountedSahTree(in, out);

        case EntrantId::PcaOriented:
            return BuildCountedPcaOriented(in, out);

        case EntrantId::Quadtree:
            // A 2-D structure cannot express either 3-D workload. Reporting it
            // NotApplicable keeps it out of the table without pretending it lost.
            return NotApplicable("2-D structure; neither W_ray nor W_cull is 2-D");

        case EntrantId::NospOracle:
            // Present as a REFERENCE ROW only: it is built per pose, so it can
            // never be cached in a bucket and never be a label. Saying so here
            // prevents a later change from quietly putting it in the bucket.
            return Uncounted("view-dependent: built per pose, never cacheable, so never a label");

        case EntrantId::BvhIndex:
        case EntrantId::TinyBvh:
        case EntrantId::RTree:
            return Uncounted(std::string(kNoAccessorReason));

        case EntrantId::Octree:
            return Uncounted(std::string(kStuckOnInternalReason));

        case EntrantId::UniformGrid:
            return Uncounted(std::string(kNoCellBoxReason));

        case EntrantId::KdTree:
            return Uncounted(std::string(kKdUnsoundReason));
    }
    return Uncounted("unknown entrant id");
}

bool ValidateCountedTree(const CountedTree& tree,
                         std::size_t objectCount,
                         std::string* why) {
    const auto fail = [why](std::string message) {
        if (why) *why = std::move(message);
        return false;
    };

    if (tree.nodes.empty()) return fail("tree has no nodes");

    std::vector<std::uint32_t> seen(objectCount, 0u);
    std::size_t leaves = 0;
    for (std::size_t i = 0; i < tree.nodes.size(); ++i) {
        const CountedNode& node = tree.nodes[i];
        if (node.childCount == 0) {
            ++leaves;
            const std::size_t end = static_cast<std::size_t>(node.firstPrim) + node.primCount;
            if (end > tree.primIndices.size()) {
                return fail("node " + std::to_string(i) + ": primitive range past primIndices");
            }
            for (std::uint32_t k = 0; k < node.primCount; ++k) {
                const std::uint32_t prim = tree.primIndices[node.firstPrim + k];
                if (prim >= objectCount) {
                    return fail("node " + std::to_string(i) + ": primitive id out of range");
                }
                seen[prim] = 1u;
            }
        } else {
            const std::size_t end = static_cast<std::size_t>(node.firstChild) + node.childCount;
            if (end > tree.nodes.size()) {
                return fail("node " + std::to_string(i) + ": child range past nodes");
            }
            if (node.firstChild <= i) {
                return fail("node " + std::to_string(i) + ": child points backwards (not preorder)");
            }
        }
    }
    if (leaves == 0) return fail("tree has no leaves");

    // Coverage: a culling query can only reach objects that some leaf lists, so
    // an uncovered object would silently shrink every visible set.
    for (std::size_t i = 0; i < seen.size(); ++i) {
        if (seen[i] == 0u) {
            return fail("object " + std::to_string(i) + " appears in no leaf");
        }
    }

    const std::uint32_t depth = MeasureDepth(tree.nodes, 0, 1);
    if (depth != tree.maxDepth) {
        return fail("declared maxDepth " + std::to_string(tree.maxDepth) +
                    " but measured " + std::to_string(depth));
    }
    const std::uint32_t widest = [&tree] {
        std::uint32_t w = 0;
        for (const CountedNode& n : tree.nodes) w = std::max(w, static_cast<std::uint32_t>(n.childCount));
        return w;
    }();
    if (widest > tree.maxChildren) {
        return fail("declared maxChildren " + std::to_string(tree.maxChildren) +
                    " but a node has " + std::to_string(widest));
    }
    return true;
}

} // namespace nosp::spatial
