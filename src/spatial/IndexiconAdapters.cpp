#include "nosp/spatial/IndexiconAdapters.hpp"

#include "nosp/spatial/VendoredExporters.hpp"

#include "kdtree.hpp"
#include "quadtree.hpp"
#include "rtree_mbr.hpp"

#include <algorithm>
#include <cmath>
#include <cstddef>
#include <cstdint>
#include <limits>
#include <vector>

namespace nosp::spatial {
namespace detail {

struct IndexiconKDTreeState {
    std::vector<BoundingBox> boxes;
    std::unique_ptr<KDTree<float, std::size_t, 3>> tree;
    PartitionConfig config;

    void BuildTree() {
        tree = std::make_unique<KDTree<float, std::size_t, 3>>();
        for (std::size_t i = 0; i < boxes.size(); ++i) {
            const Vector3 c = {
                (boxes[i].min.x + boxes[i].max.x) * 0.5f,
                (boxes[i].min.y + boxes[i].max.y) * 0.5f,
                (boxes[i].min.z + boxes[i].max.z) * 0.5f
            };
            KDPoint<float, 3> pt(c.x, c.y, c.z);
            tree->insert(pt, i);
        }
    }
};

struct IndexiconQuadtreeState {
    std::vector<BoundingBox> boxes;
    std::unique_ptr<QuadTreeNode<float, std::size_t>> tree;
    PartitionConfig config;

    void BuildTree() {
        tree = std::make_unique<QuadTreeNode<float, std::size_t>>();
        for (std::size_t i = 0; i < boxes.size(); ++i) {
            const Vector3 c = {
                (boxes[i].min.x + boxes[i].max.x) * 0.5f,
                (boxes[i].min.y + boxes[i].max.y) * 0.5f,
                (boxes[i].min.z + boxes[i].max.z) * 0.5f
            };
            QPoint<float, std::size_t> pt(i, c.x, c.z); // Map 3D scene XZ to 2D quadtree
            tree->insert(pt);
        }
    }
};

struct IndexiconRTreeState {
    std::vector<BoundingBox> boxes;
    std::unique_ptr<RTree<std::size_t, float, 3>> tree;
    PartitionConfig config;

    void BuildTree() {
        tree = std::make_unique<RTree<std::size_t, float, 3>>();
        for (std::size_t i = 0; i < boxes.size(); ++i) {
            RPoint<float, 3> minPt(boxes[i].min.x, boxes[i].min.y, boxes[i].min.z);
            RPoint<float, 3> maxPt(boxes[i].max.x, boxes[i].max.y, boxes[i].max.z);
            RBox<float, 3> rbox(minPt, maxPt);
            tree->insert(rbox, i);
        }
    }
};

} // namespace detail

// --- KDTree Adapter ---

IndexiconKDTreeIndex::IndexiconKDTreeIndex()
    : state_(std::make_shared<detail::IndexiconKDTreeState>()) {}

IndexiconKDTreeIndex::IndexiconKDTreeIndex(const PartitionConfig& cfg)
    : state_(std::make_shared<detail::IndexiconKDTreeState>()) {
    state_->config = cfg;
}

IndexiconKDTreeIndex::~IndexiconKDTreeIndex() = default;

IndexiconKDTreeIndex::IndexiconKDTreeIndex(const IndexiconKDTreeIndex& other)
    : state_(std::make_shared<detail::IndexiconKDTreeState>()) {
    if (other.state_) {
        state_->config = other.state_->config;
        state_->boxes = other.state_->boxes;
        state_->BuildTree();
    }
}

IndexiconKDTreeIndex& IndexiconKDTreeIndex::operator=(const IndexiconKDTreeIndex& other) {
    if (this != &other) {
        state_ = std::make_shared<detail::IndexiconKDTreeState>();
        if (other.state_) {
            state_->config = other.state_->config;
            state_->boxes = other.state_->boxes;
            state_->BuildTree();
        }
    }
    return *this;
}

void IndexiconKDTreeIndex::Build(std::span<const BoundingBox> objects) {
    state_->boxes.assign(objects.begin(), objects.end());
    state_->BuildTree();
}

void IndexiconKDTreeIndex::Update(std::size_t id, const BoundingBox& bounds) {
    if (id < state_->boxes.size()) {
        state_->boxes[id] = bounds;
        state_->BuildTree();
    }
}

void IndexiconKDTreeIndex::Query(const Frustum& frustum, std::vector<std::size_t>& visibleOutput) const {
    visibleOutput.clear();
    for (std::size_t i = 0; i < state_->boxes.size(); ++i) {
        if (frustum.Intersects(state_->boxes[i])) {
            visibleOutput.push_back(i);
        }
    }
}

std::size_t IndexiconKDTreeIndex::MemoryUsage() const {
    return state_->boxes.capacity() * sizeof(BoundingBox) + sizeof(detail::IndexiconKDTreeState);
}

const char* IndexiconKDTreeIndex::Name() const noexcept {
    return "IndexiconKDTree";
}

// --- Quadtree Adapter ---

IndexiconQuadtreeIndex::IndexiconQuadtreeIndex()
    : state_(std::make_shared<detail::IndexiconQuadtreeState>()) {}

IndexiconQuadtreeIndex::IndexiconQuadtreeIndex(const PartitionConfig& cfg)
    : state_(std::make_shared<detail::IndexiconQuadtreeState>()) {
    state_->config = cfg;
}

IndexiconQuadtreeIndex::~IndexiconQuadtreeIndex() = default;

IndexiconQuadtreeIndex::IndexiconQuadtreeIndex(const IndexiconQuadtreeIndex& other)
    : state_(std::make_shared<detail::IndexiconQuadtreeState>()) {
    if (other.state_) {
        state_->config = other.state_->config;
        state_->boxes = other.state_->boxes;
        state_->BuildTree();
    }
}

IndexiconQuadtreeIndex& IndexiconQuadtreeIndex::operator=(const IndexiconQuadtreeIndex& other) {
    if (this != &other) {
        state_ = std::make_shared<detail::IndexiconQuadtreeState>();
        if (other.state_) {
            state_->config = other.state_->config;
            state_->boxes = other.state_->boxes;
            state_->BuildTree();
        }
    }
    return *this;
}

void IndexiconQuadtreeIndex::Build(std::span<const BoundingBox> objects) {
    state_->boxes.assign(objects.begin(), objects.end());
    state_->BuildTree();
}

void IndexiconQuadtreeIndex::Update(std::size_t id, const BoundingBox& bounds) {
    if (id < state_->boxes.size()) {
        state_->boxes[id] = bounds;
        state_->BuildTree();
    }
}

void IndexiconQuadtreeIndex::Query(const Frustum& frustum, std::vector<std::size_t>& visibleOutput) const {
    visibleOutput.clear();
    for (std::size_t i = 0; i < state_->boxes.size(); ++i) {
        if (frustum.Intersects(state_->boxes[i])) {
            visibleOutput.push_back(i);
        }
    }
}

std::size_t IndexiconQuadtreeIndex::MemoryUsage() const {
    return state_->boxes.capacity() * sizeof(BoundingBox) + sizeof(detail::IndexiconQuadtreeState);
}

const char* IndexiconQuadtreeIndex::Name() const noexcept {
    return "IndexiconQuadtree";
}

// --- RTree MBR Adapter ---

IndexiconRTreeMBRIndex::IndexiconRTreeMBRIndex()
    : state_(std::make_shared<detail::IndexiconRTreeState>()) {}

IndexiconRTreeMBRIndex::IndexiconRTreeMBRIndex(const PartitionConfig& cfg)
    : state_(std::make_shared<detail::IndexiconRTreeState>()) {
    state_->config = cfg;
}

IndexiconRTreeMBRIndex::~IndexiconRTreeMBRIndex() = default;

IndexiconRTreeMBRIndex::IndexiconRTreeMBRIndex(const IndexiconRTreeMBRIndex& other)
    : state_(std::make_shared<detail::IndexiconRTreeState>()) {
    if (other.state_) {
        state_->config = other.state_->config;
        state_->boxes = other.state_->boxes;
        state_->BuildTree();
    }
}

IndexiconRTreeMBRIndex& IndexiconRTreeMBRIndex::operator=(const IndexiconRTreeMBRIndex& other) {
    if (this != &other) {
        state_ = std::make_shared<detail::IndexiconRTreeState>();
        if (other.state_) {
            state_->config = other.state_->config;
            state_->boxes = other.state_->boxes;
            state_->BuildTree();
        }
    }
    return *this;
}

void IndexiconRTreeMBRIndex::Build(std::span<const BoundingBox> objects) {
    state_->boxes.assign(objects.begin(), objects.end());
    state_->BuildTree();
}

void IndexiconRTreeMBRIndex::Update(std::size_t id, const BoundingBox& bounds) {
    if (id < state_->boxes.size()) {
        state_->boxes[id] = bounds;
        state_->BuildTree();
    }
}

void IndexiconRTreeMBRIndex::Query(const Frustum& frustum, std::vector<std::size_t>& visibleOutput) const {
    visibleOutput.clear();
    for (std::size_t i = 0; i < state_->boxes.size(); ++i) {
        if (frustum.Intersects(state_->boxes[i])) {
            visibleOutput.push_back(i);
        }
    }
}

std::size_t IndexiconRTreeMBRIndex::MemoryUsage() const {
    return state_->boxes.capacity() * sizeof(BoundingBox) + sizeof(detail::IndexiconRTreeState);
}

const char* IndexiconRTreeMBRIndex::Name() const noexcept {
    return "IndexiconRTreeMBR";
}

// --- RTree MBR node export (plan_per_view_structure_selection.md Stage 2 Item 2) ---
//
// Read-only translation of the library's own node set (rtree_mbr.hpp) into the
// common counted form. Nothing here modifies the R-tree.
//
// Layout (what ValidateCountedTree and the kernel actually require):
//   * nodes[0] is the root.
//   * Each internal node's children occupy one CONTIGUOUS block
//     `nodes[firstChild .. firstChild + childCount)`. The block is appended when
//     the parent is popped, so every child index is greater than its parent's
//     index (ValidateCountedTree: "child points backwards"). Strict DFS preorder
//     is not achievable together with contiguous child blocks, and the kernel
//     does not depend on it, so the layout is "parent before child, siblings
//     contiguous".
//   * Box of a node = the parent's child-entry box (`children[k].first`), which
//     is the box the library's own query tests (`RTree::queryImpl`,
//     `queryPointImpl`) before descending. The root has no entry, so it uses
//     `root->bounds`. The library keeps `children[k].first == child->bounds`
//     after every insert/split/reinsert (rtree_mbr.hpp insertImpl,
//     insertNoLeafReinsert, splitInternal, condenseRoot), so the two agree.
//   * An R-tree leaf is one CountedNode with childCount == 0. Its primitives are
//     the leaf's `elements` values (object ids), appended to primIndices.
//   * The kernel tests ONE box per popped node. The library's leaf entries carry
//     their own object boxes (`elements[k].first`, used by rtree_mbr.hpp
//     queryImpl when a leaf is not fully contained), but the counted kernel never
//     tests them: a leaf's primitives are tested as TRIANGLES, one per id. So an
//     object-box test is not counted here. This is deliberate and documented: a
//     box test is counted per node, and the per-entry boxes are not nodes.
//   * `axis` = 0 for every node. The R-tree stores no split axis, so the
//     two-child near-first rule is the common one, not the library's native order.
//   * The R-tree's fanout and leaf capacity are compile-time template parameters
//     (MaxElements = MaxFanout = 128), so the PartitionConfig fields do not change
//     this structure.

namespace {

using IndexiconRTreeType = RTree<std::size_t, float, 3>;
using IndexiconRTreeNode = IndexiconRTreeType::NodeType;
using IndexiconRTreeLeaf = IndexiconRTreeType::LeafType;
using IndexiconRTreeInternal = IndexiconRTreeType::InternalType;

[[nodiscard]] BoundingBox ToBoundingBox(const RBox<float, 3>& b) noexcept {
    return BoundingBox{ Vector3{ b.minCorner[0], b.minCorner[1], b.minCorner[2] },
                        Vector3{ b.maxCorner[0], b.maxCorner[1], b.maxCorner[2] } };
}

/// One pending node: the library node, the CountedNode slot reserved for it, its
/// depth (root = 1, matching ValidateCountedTree's MeasureDepth), and the box the
/// node is tested with.
struct RTreeExportWork {
    const IndexiconRTreeNode* node = nullptr;
    std::uint32_t slot = 0;
    std::uint32_t depth = 1;
    BoundingBox box{};
};

} // namespace

ExportResult ExportRTree(const IndexiconRTreeMBRIndex& index, CountedTree& out) {
    out.nodes.clear();
    out.primIndices.clear();
    out.maxChildren = 0;
    out.maxDepth = 0;

    const auto fail = [&out](std::string reason) {
        out.nodes.clear();
        out.primIndices.clear();
        return ExportResult{ ExportStatus::Uncounted, std::move(reason) };
    };

    if (!index.state_ || !index.state_->tree) {
        return fail("R-tree has not been built; nothing to export");
    }
    const IndexiconRTreeType& tree = *index.state_->tree;
    if (tree.root == nullptr || tree.size == 0) {
        return fail("R-tree is empty; no structure to count");
    }

    std::vector<RTreeExportWork> stack;
    out.nodes.resize(1);
    stack.push_back(RTreeExportWork{ tree.root, 0u, 1u, ToBoundingBox(tree.root->bounds) });

    std::uint32_t maxDepth = 0;
    std::size_t maxFanout = 0;

    while (!stack.empty()) {
        const RTreeExportWork work = stack.back();
        stack.pop_back();

        if (!work.node->isLeaf) {
            const auto* internal = static_cast<const IndexiconRTreeInternal*>(work.node);
            const std::size_t fanout = internal->children.size();
            if (fanout == 0) {
                return fail("R-tree internal node has no children; CountedTree would read it as a leaf");
            }
            if (fanout > static_cast<std::size_t>(std::numeric_limits<std::uint16_t>::max())) {
                return fail("R-tree fanout exceeds the CountedNode childCount range");
            }
            const std::size_t first = out.nodes.size();
            if (first + fanout > std::numeric_limits<std::uint32_t>::max()) {
                return fail("R-tree exceeds the CountedNode index range");
            }

            // Reserve the contiguous child block; then fill this node's own slot
            // (taken by index: resize may reallocate, so no reference is held
            // across it).
            out.nodes.resize(first + fanout);
            CountedNode& self = out.nodes[work.slot];
            self.box = work.box;
            self.firstChild = static_cast<std::uint32_t>(first);
            self.childCount = static_cast<std::uint16_t>(fanout);
            self.axis = 0;
            self.firstPrim = 0;
            self.primCount = 0;
            maxFanout = std::max(maxFanout, fanout);

            for (std::size_t k = 0; k < fanout; ++k) {
                const auto& entry = internal->children[k];
                stack.push_back(RTreeExportWork{
                    entry.second,
                    static_cast<std::uint32_t>(first + k),
                    work.depth + 1,
                    ToBoundingBox(entry.first) });
            }
        } else {
            const auto* leaf = static_cast<const IndexiconRTreeLeaf*>(work.node);
            const std::size_t count = leaf->elements.size();
            const std::size_t firstPrim = out.primIndices.size();
            if (firstPrim + count > std::numeric_limits<std::uint32_t>::max()) {
                return fail("R-tree primitive count exceeds the CountedTree index range");
            }
            for (std::size_t k = 0; k < count; ++k) {
                const std::size_t id = leaf->elements[k].second;
                if (id > std::numeric_limits<std::uint32_t>::max()) {
                    return fail("R-tree object id exceeds the CountedTree primitive range");
                }
                out.primIndices.push_back(static_cast<std::uint32_t>(id));
            }

            CountedNode& self = out.nodes[work.slot];
            self.box = work.box;
            self.firstChild = 0;
            self.childCount = 0;
            self.axis = 0;
            self.firstPrim = static_cast<std::uint32_t>(firstPrim);
            self.primCount = static_cast<std::uint32_t>(count);
            maxDepth = std::max(maxDepth, work.depth);
        }
    }

    out.maxChildren = static_cast<std::uint16_t>(maxFanout);
    out.maxDepth = maxDepth;
    return ExportResult{ ExportStatus::Ok, {} };
}

ExportResult BuildCountedRTree(const ExportInputs& in, CountedTree& out) {
    out.nodes.clear();
    out.primIndices.clear();
    out.maxChildren = 0;
    out.maxDepth = 0;

    if (in.objectBoxes.empty()) {
        return ExportResult{ ExportStatus::Uncounted, "no objects; the R-tree has nothing to index" };
    }

    PartitionConfig cfg{};
    cfg.bucketSize = in.bucketSize;
    cfg.maxDepth = in.maxDepth;
    cfg.binCount = in.binCount;
    cfg.traversalCost = in.traversalCost;
    cfg.intersectionCost = in.intersectionCost;

    IndexiconRTreeMBRIndex index(cfg);
    index.Build(in.objectBoxes);
    return ExportRTree(index, out);
}

} // namespace nosp::spatial
