#include "nosp/spatial/TinyBVHIndex.hpp"
#include "nosp/spatial/PartitionConfigSchema.hpp"
#include "nosp/spatial/VendoredExporters.hpp"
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
#include <string>
#include <utility>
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

namespace {

[[nodiscard]] ExportResult TinyUncounted(std::string reason) {
    return ExportResult{ ExportStatus::Uncounted, std::move(reason) };
}

} // namespace

// tinybvh node layout (external/tinybvh/tiny_bvh_base.h, BVH::Build() binned SAH
// path, reached from BuildAABB):
//   * node 0 is the root (BuildAABB sets root.leftFirst = 0);
//   * newNodePtr starts at 2 and every split allocates a PAIR n, n+1 for the
//     children, so the children of an internal node are leftFirst and leftFirst + 1;
//   * node 1 is an unused pad (memset to zero, never reached from the root);
//   * a leaf has triCount > 0 and its primitives are primIdx[leftFirst ..
//     leftFirst + triCount), holding the caller's object indices (BuildAABB
//     sets primIdx[i] = i before the build permutes it);
//   * usedNodes = newNodePtr is the node count actually in use.
//
// The output is emitted breadth-first by sibling pair: a node's two children are
// appended together as the node is expanded, so firstChild > its own index (the
// ValidateCountedTree invariant) and the children are contiguous (the kernel's
// requirement). That is the same shape ExportFlatBvh produces. It is NOT a strict
// depth-first preorder: contiguous sibling pairs and strict DFS preorder cannot
// both hold for a binary tree with more than one level.
ExportResult ExportTinyBvh(const TinyBVHIndex& index, CountedTree& out) {
    out.nodes.clear();
    out.primIndices.clear();
    out.maxChildren = 0;
    out.maxDepth = 0;

    if (!index.state_) {
        return TinyUncounted("tinybvh index has no state (moved-from); nothing to export");
    }
    const detail::TinyBVHState& state = *index.state_;
    if (!state.built || state.bvh.bvhNode == nullptr || state.bvh.usedNodes == 0 ||
        state.bvh.primIdx == nullptr) {
        return TinyUncounted("tinybvh has no built node set; build it before exporting");
    }

    const tinybvh::BVH::BVHNode* src = state.bvh.bvhNode;
    const std::size_t srcCount = static_cast<std::size_t>(state.bvh.usedNodes);
    const std::size_t primTotal = static_cast<std::size_t>(state.bvh.idxCount);

    // Work list of source node indices; entry i is exported as out.nodes[i].
    // depthOf[i] is the root-to-node depth counted in nodes (root = 1), the same
    // convention as ValidateCountedTree's MeasureDepth.
    std::vector<std::uint32_t> srcOf;
    std::vector<std::uint32_t> depthOf;
    srcOf.reserve(srcCount);
    depthOf.reserve(srcCount);
    srcOf.push_back(0u);
    depthOf.push_back(1u);

    out.nodes.reserve(srcCount);
    out.primIndices.reserve(primTotal);

    std::uint32_t deepest = 1u;
    for (std::size_t i = 0; i < srcOf.size(); ++i) {
        deepest = std::max(deepest, depthOf[i]);
        const std::size_t s = srcOf[i];
        if (s >= srcCount) {
            return TinyUncounted("tinybvh child index " + std::to_string(s) +
                                 " is past usedNodes (" + std::to_string(srcCount) + ")");
        }
        const tinybvh::BVH::BVHNode& node = src[s];

        CountedNode dst{};
        dst.box = BoundingBox{
            Vector3{ node.aabbMin.x, node.aabbMin.y, node.aabbMin.z },
            Vector3{ node.aabbMax.x, node.aabbMax.y, node.aabbMax.z }
        };

        if (node.isLeaf()) {
            const std::size_t first = static_cast<std::size_t>(node.leftFirst);
            const std::size_t count = static_cast<std::size_t>(node.triCount);
            if (first + count > primTotal) {
                return TinyUncounted("tinybvh leaf primitive range is past primIdx");
            }
            dst.childCount = 0;
            dst.firstChild = 0;
            dst.firstPrim = static_cast<std::uint32_t>(out.primIndices.size());
            dst.primCount = static_cast<std::uint32_t>(count);
            for (std::size_t k = 0; k < count; ++k) {
                out.primIndices.push_back(static_cast<std::uint32_t>(state.bvh.primIdx[first + k]));
            }
        } else {
            // A tree cannot hold more than srcCount distinct reachable nodes, so a
            // larger work list means a cycle in the library's links: refuse it.
            if (srcOf.size() + 2 > srcCount) {
                return TinyUncounted("tinybvh node links exceed usedNodes; refusing a cyclic export");
            }
            dst.childCount = static_cast<std::uint16_t>(2);
            dst.firstChild = static_cast<std::uint32_t>(srcOf.size());
            dst.firstPrim = 0;
            dst.primCount = 0;
            const std::uint32_t childDepth = depthOf[i] + 1u;
            srcOf.push_back(node.leftFirst);
            srcOf.push_back(node.leftFirst + 1u);
            depthOf.push_back(childDepth);
            depthOf.push_back(childDepth);
        }

        // out.nodes[i] is pushed exactly once per i, in order, so the index matches.
        out.nodes.push_back(dst);
    }

    out.maxChildren = 2;
    out.maxDepth = deepest;
    AssignNearFirstHints(out);
    return ExportResult{ ExportStatus::Ok, {} };
}

ExportResult BuildCountedTinyBvh(const ExportInputs& in, CountedTree& out) {
    if (in.objectBoxes.empty()) {
        return TinyUncounted("no objects; nothing for the tinybvh builder to partition");
    }
    PartitionConfig cfg{};
    cfg.bucketSize = in.bucketSize;
    cfg.maxDepth = in.maxDepth;
    cfg.binCount = in.binCount;
    cfg.traversalCost = in.traversalCost;
    cfg.intersectionCost = in.intersectionCost;

    TinyBVHIndex index(cfg);
    index.Build(in.objectBoxes);
    return ExportTinyBvh(index, out);
}

} // namespace nosp::spatial
