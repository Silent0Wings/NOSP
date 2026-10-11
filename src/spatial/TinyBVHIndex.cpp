#include "nosp/spatial/TinyBVHIndex.hpp"
#include "nosp/spatial/PartitionConfigSchema.hpp"
// MSVC raises C4702 (unreachable code) inside tinybvh from the optimizer,
// which /external:W0 does not cover; silence it for the vendored code only.
#if defined(_MSC_VER)
#pragma warning(push)
#pragma warning(disable : 4702)
#endif
#include "tinybvh/tiny_bvh.h" // interface only; the implementation is compiled in TinyBVHImpl.cpp
#if defined(_MSC_VER)
#pragma warning(pop)
#endif

#include <algorithm>
#include <cstdint>
#include <vector>

namespace nosp::spatial {

namespace detail {

struct TinyBVHState {
    tinybvh::BVH bvh;
    bool built = false; ///< BuildAABB refuses 0 primitives (fatal), so an empty scene never builds
    std::vector<BoundingBox> originalBoxes;
    std::vector<tinybvh::bvhvec4> bvhBoxes; ///< BuildAABB input: (min, max) per primitive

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
    // Accepted for the PartitionConfig contract but not mapped: the real tinybvh
    // bins with the compile-time BVHBINS (8) and applies its own leaf policy.
    bucketSize_ = std::clamp<std::size_t>(cfg.bucketSize, 1, 64);
    binCount_ = std::clamp<std::size_t>(cfg.binCount, 4, 32);
}

TinyBVHIndex::~TinyBVHIndex() = default;

void TinyBVHIndex::Build(std::span<const BoundingBox> objects) {
    state_->originalBoxes.assign(objects.begin(), objects.end());
    state_->bvhBoxes.resize(objects.size() * 2);

    for (std::size_t i = 0; i < objects.size(); ++i) {
        state_->bvhBoxes[2 * i] = tinybvh::bvhvec4(objects[i].min.x, objects[i].min.y, objects[i].min.z, 0.0f);
        state_->bvhBoxes[2 * i + 1] = tinybvh::bvhvec4(objects[i].max.x, objects[i].max.y, objects[i].max.z, 0.0f);
    }

    state_->built = !objects.empty();
    if (state_->built) {
        state_->bvh.BuildAABB(state_->bvhBoxes.data(), static_cast<std::uint32_t>(objects.size()));
    }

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

    if (state_->originalBoxes.empty() || !state_->built) {
        return;
    }

    ++state_->currentStamp;
    if (state_->currentStamp == 0) {
        std::fill(state_->stamps.begin(), state_->stamps.end(), 0);
        state_->currentStamp = 1;
    }

    state_->traversalStack.clear();
    state_->traversalStack.push_back(0); // tinybvh: root at node 0 (node 1 is an unused pad)

    while (!state_->traversalStack.empty()) {
        const std::uint32_t nodeIdx = state_->traversalStack.back();
        state_->traversalStack.pop_back();
        state_->lastStats.nodesVisited++;

        const auto& node = state_->bvh.bvhNode[nodeIdx];
        const BoundingBox nodeBox{
            Vector3{ node.aabbMin.x, node.aabbMin.y, node.aabbMin.z },
            Vector3{ node.aabbMax.x, node.aabbMax.y, node.aabbMax.z }
        };

        if (!frustum.Intersects(nodeBox)) {
            continue;
        }

        if (node.isLeaf()) {
            state_->lastStats.leavesVisited++;
            const std::uint32_t first = node.leftFirst;
            const std::uint32_t last = first + node.triCount;
            for (std::uint32_t i = first; i < last; ++i) {
                const std::uint32_t primId = state_->bvh.primIdx[i];
                if (state_->stamps[primId] != state_->currentStamp) {
                    state_->lastStats.objectsTested++;
                    if (frustum.Intersects(state_->originalBoxes[primId])) {
                        state_->stamps[primId] = state_->currentStamp;
                        visibleOutput.push_back(primId);
                    }
                }
            }
        } else {
            // tinybvh stores the two children side by side at leftFirst / leftFirst + 1.
            state_->traversalStack.push_back(node.leftFirst + 1);
            state_->traversalStack.push_back(node.leftFirst);
        }
    }

    // Maintain the oracle parity contract with BruteForceIndex (strictly ascending order)
    std::sort(visibleOutput.begin(), visibleOutput.end());
}

std::size_t TinyBVHIndex::MaxDepth() const {
    if (!state_->built) return 0;

    std::function<std::size_t(std::uint32_t)> getDepth = [&](std::uint32_t nodeIdx) -> std::size_t {
        const auto& node = state_->bvh.bvhNode[nodeIdx];
        if (node.isLeaf()) return 1;
        return 1 + std::max(getDepth(node.leftFirst), getDepth(node.leftFirst + 1));
    };
    return getDepth(0);
}

void TinyBVHIndex::ForEachNodeAtDepth(std::size_t targetDepth, std::function<void(const BoundingBox&, bool isLeaf)> callback) const {
    if (!state_->built) return;

    std::function<void(std::uint32_t, std::size_t)> traverse = [&](std::uint32_t nodeIdx, std::size_t currentDepth) {
        const auto& node = state_->bvh.bvhNode[nodeIdx];
        if (currentDepth == targetDepth) {
            callback(BoundingBox{
                Vector3{ node.aabbMin.x, node.aabbMin.y, node.aabbMin.z },
                Vector3{ node.aabbMax.x, node.aabbMax.y, node.aabbMax.z }
            }, node.isLeaf());
            return;
        }
        if (!node.isLeaf()) {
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
    mem += state_->bvhBoxes.capacity() * sizeof(tinybvh::bvhvec4);
    mem += std::size_t(state_->bvh.allocatedNodes) * sizeof(tinybvh::BVH::BVHNode);
    mem += std::size_t(state_->bvh.idxCount) * sizeof(std::uint32_t);
    mem += state_->traversalStack.capacity() * sizeof(std::uint32_t);
    mem += state_->stamps.capacity() * sizeof(std::uint32_t);
    return mem;
}

const char* TinyBVHIndex::Name() const noexcept {
    return "TinyBVHIndex (jbikker/tinybvh 1.9.0 BuildAABB binned SAH; rebuild-on-dirty in Update)";
}

} // namespace nosp::spatial
