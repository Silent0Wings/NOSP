#include "nosp/spatial/IndexiconAdapters.hpp"

#include "kdtree.hpp"
#include "quadtree.hpp"
#include "rtree_mbr.hpp"

#include <algorithm>
#include <cmath>
#include <cstddef>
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

} // namespace nosp::spatial
