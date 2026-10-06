#include "nosp/spatial/TinyBVHIndex.hpp"
#include "nosp/spatial/PartitionConfigSchema.hpp"
#include "tinybvh/tiny_bvh.h"

#include <algorithm>
#include <cstdint>
#include <vector>

namespace nosp::spatial {

namespace detail {

struct TinyBVHState {
    tinybvh::BVH bvh;
    std::vector<BoundingBox> originalBoxes;
    std::vector<tinybvh::bvhaabb> bvhBoxes;

    // Zero-alloc query scratch
    mutable std::vector<std::uint32_t> traversalStack;
    mutable std::vector<std::uint32_t> stamps;
    mutable std::uint32_t currentStamp = 1;

    // Stats from last query
    mutable TinyBVHStats lastStats;
};

} // namespace detail

TinyBVHIndex::TinyBVHIndex()
    : state_(std::make_shared<detail::TinyBVHState>())
{
}

TinyBVHIndex::TinyBVHIndex(const PartitionConfig& cfg)
    : TinyBVHIndex()
{
    bucketSize_ = std::clamp<std::size_t>(cfg.bucketSize, 1, 64);
    binCount_ = std::clamp<std::size_t>(cfg.binCount, 4, 32);
}

TinyBVHIndex::~TinyBVHIndex() = default;

void TinyBVHIndex::Build(std::span<const BoundingBox> objects) {
    state_->originalBoxes.assign(objects.begin(), objects.end());
    state_->bvhBoxes.resize(objects.size());

    for (std::size_t i = 0; i < objects.size(); ++i) {
        state_->bvhBoxes[i].bmin = { objects[i].min.x, objects[i].min.y, objects[i].min.z };
        state_->bvhBoxes[i].bmax = { objects[i].max.x, objects[i].max.y, objects[i].max.z };
    }

    state_->bvh.Build(state_->bvhBoxes.data(), static_cast<std::uint32_t>(objects.size()),
                      static_cast<std::uint32_t>(binCount_), static_cast<std::uint32_t>(bucketSize_));

    state_->traversalStack.reserve(128);
    state_->stamps.assign(objects.size(), 0);
    state_->currentStamp = 1;
}

void TinyBVHIndex::Update(std::size_t id, const BoundingBox& bounds) {
    if (id >= state_->originalBoxes.size()) {
        return;
    }
    state_->originalBoxes[id] = bounds;

    // Rebuild-on-dirty semantics
    Build(state_->originalBoxes);
}

void TinyBVHIndex::Query(const Frustum& frustum, std::vector<std::size_t>& visibleOutput) const {
    visibleOutput.clear();
    state_->lastStats = {};

    if (state_->originalBoxes.empty() || state_->bvh.nodes.empty()) {
        return;
    }

    ++state_->currentStamp;
    if (state_->currentStamp == 0) {
        std::fill(state_->stamps.begin(), state_->stamps.end(), 0);
        state_->currentStamp = 1;
    }

    state_->traversalStack.clear();
    state_->traversalStack.push_back(0); // Root node at index 0

    while (!state_->traversalStack.empty()) {
        const std::uint32_t nodeIdx = state_->traversalStack.back();
        state_->traversalStack.pop_back();
        state_->lastStats.nodesVisited++;

        const auto& node = state_->bvh.nodes[nodeIdx];
        const BoundingBox nodeBox{
            Vector3{ node.aabbMin.x, node.aabbMin.y, node.aabbMin.z },
            Vector3{ node.aabbMax.x, node.aabbMax.y, node.aabbMax.z }
        };

        if (!frustum.Intersects(nodeBox)) {
            continue;
        }

        if (node.is_leaf()) {
            state_->lastStats.leavesVisited++;
            const std::uint32_t first = node.leftFirst;
            const std::uint32_t last = first + node.count;
            for (std::uint32_t i = first; i < last; ++i) {
                const std::uint32_t primId = state_->bvh.primIndices[i];
                if (state_->stamps[primId] != state_->currentStamp) {
                    state_->lastStats.objectsTested++;
                    if (frustum.Intersects(state_->originalBoxes[primId])) {
                        state_->stamps[primId] = state_->currentStamp;
                        visibleOutput.push_back(primId);
                    }
                }
            }
        } else {
            // Push right child then left child so left is processed first
            state_->traversalStack.push_back(node.leftFirst + 1);
            state_->traversalStack.push_back(node.leftFirst);
        }
    }

    // Maintain 100% oracle parity contract with BruteForceIndex (strictly ascending order)
    std::sort(visibleOutput.begin(), visibleOutput.end());
}

std::size_t TinyBVHIndex::MaxDepth() const {
    if (state_->bvh.nodes.empty()) return 0;
    
    std::function<std::size_t(std::uint32_t)> getDepth = [&](std::uint32_t nodeIdx) -> std::size_t {
        const auto& node = state_->bvh.nodes[nodeIdx];
        if (node.is_leaf()) return 1;
        return 1 + std::max(getDepth(node.leftFirst), getDepth(node.leftFirst + 1));
    };
    return getDepth(0);
}

void TinyBVHIndex::ForEachNodeAtDepth(std::size_t targetDepth, std::function<void(const BoundingBox&, bool isLeaf)> callback) const {
    if (state_->bvh.nodes.empty()) return;

    std::function<void(std::uint32_t, std::size_t)> traverse = [&](std::uint32_t nodeIdx, std::size_t currentDepth) {
        const auto& node = state_->bvh.nodes[nodeIdx];
        if (currentDepth == targetDepth) {
            callback(BoundingBox{
                Vector3{ node.aabbMin.x, node.aabbMin.y, node.aabbMin.z },
                Vector3{ node.aabbMax.x, node.aabbMax.y, node.aabbMax.z }
            }, node.is_leaf());
            return;
        }
        if (!node.is_leaf()) {
            traverse(node.leftFirst, currentDepth + 1);
            traverse(node.leftFirst + 1, currentDepth + 1);
        }
    };
    traverse(0, 0);
}

TinyBVHStats TinyBVHIndex::LastQueryStats() const {
    return state_->lastStats;
}

std::size_t TinyBVHIndex::MemoryUsage() const {
    std::size_t mem = sizeof(*this) + sizeof(detail::TinyBVHState);
    mem += state_->originalBoxes.capacity() * sizeof(BoundingBox);
    mem += state_->bvhBoxes.capacity() * sizeof(tinybvh::bvhaabb);
    mem += state_->bvh.nodes.capacity() * sizeof(tinybvh::BVHNode);
    mem += state_->bvh.primIndices.capacity() * sizeof(std::uint32_t);
    mem += state_->traversalStack.capacity() * sizeof(std::uint32_t);
    mem += state_->stamps.capacity() * sizeof(std::uint32_t);
    return mem;
}

const char* TinyBVHIndex::Name() const noexcept {
    return "TinyBVHIndex (tinybvh binned-SAH; rebuild-on-dirty in Update)";
}

} // namespace nosp::spatial
