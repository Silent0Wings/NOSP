// Per-Instance View Bucket (idea 37), Stage 2 Items 5-6: counted two-level ray traversal and culling.
#include "nosp/pivb/TwoLevelTrace.hpp"

#include "nosp/math/Geometry.hpp"
#include "nosp/pivb/VariantSelector.hpp"
#include "nosp/spatial/BinnedSAHSplitter.hpp"
#include "nosp/spatial/TraversalKernel.hpp"

#include <algorithm>
#include <numeric>

namespace nosp::pivb {

namespace {

constexpr float kNoHitMax = 1e30f;   // TraverseCountedTree's default tMax

float CentroidOn(const BoundingBox& b, int axis) noexcept {
    switch (axis) {
        case 0: return (b.min.x + b.max.x) * 0.5f;
        case 1: return (b.min.y + b.max.y) * 0.5f;
        default: return (b.min.z + b.max.z) * 0.5f;
    }
}

struct TopBuilder {
    const std::vector<BoundingBox>& boxes;
    spatial::CountedTree& tree;
    std::vector<BoundingBox> sub;

    /// Fills nodes[node] for primIndices[first .. first + count); children are adjacent, as ExportFlatBvh writes them,
    /// and the left slot holds the smaller coordinate, which is what the near-child rule assumes.
    void Build(std::uint32_t node, std::uint32_t first, std::uint32_t count, std::uint32_t depth) {
        sub.clear();
        for (std::uint32_t i = 0; i < count; ++i) sub.push_back(boxes[tree.primIndices[first + i]]);
        BoundingBox box = sub[0];
        for (const BoundingBox& b : sub) box = math::UnionBox(box, b);
        tree.nodes[node].box = box;

        spatial::BinnedSAHSplitter::Candidate cand;
        if (count > kTopLeafSize && depth < kTopMaxDepth) {
            spatial::BinnedSAHSplitter::Config cfg;
            cfg.leafSize = kTopLeafSize;
            cand = spatial::BinnedSAHSplitter::Evaluate(sub, cfg);
        }
        std::uint32_t leftCount = 0;
        if (cand.valid()) {
            const auto begin = tree.primIndices.begin() + first;
            const auto mid = std::stable_partition(begin, begin + count, [&](std::uint32_t id) {
                return CentroidOn(boxes[id], cand.axis) < cand.plane;
            });
            leftCount = static_cast<std::uint32_t>(mid - begin);
        }
        if (leftCount == 0 || leftCount == count) {   // no split: a leaf, however large
            tree.nodes[node].firstPrim = first;
            tree.nodes[node].primCount = count;
            return;
        }
        const auto left = static_cast<std::uint32_t>(tree.nodes.size());
        tree.nodes.resize(tree.nodes.size() + 2);     // may reallocate: nodes[node] is re-indexed below
        tree.nodes[node].firstChild = left;
        tree.nodes[node].childCount = 2;
        tree.nodes[node].axis = static_cast<std::uint8_t>(cand.axis);
        tree.maxDepth = std::max(tree.maxDepth, depth + 2);
        Build(left, first, leftCount, depth + 1);
        Build(left + 1, first + leftCount, count - leftCount, depth + 1);
    }
};

const spatial::CountedTree& LargestTree(const SharedBucket& bucket) noexcept {
    const spatial::CountedTree* biggest = &bucket.staticTree;
    for (const spatial::CountedTree& t : bucket.variants) {
        if (t.nodes.size() > biggest->nodes.size()) biggest = &t;
    }
    return *biggest;
}

const spatial::CountedTree& ActiveTree(const InstanceRef& inst) noexcept {
    // Every entrant selects before it traces, and an unselectable instance gets variant 0 (SelectVariants).
    const std::uint8_t k = inst.activeVariant < kVariantCount ? inst.activeVariant : std::uint8_t(0);
    return inst.bucket->variants[k];
}

} // namespace

double TwoLevelStats::Composite() const noexcept {
    return spatial::CompositeTraversalCost(topNodeTests + instanceBoxTests + localBoxTests, triTests);
}

double TwoLevelStats::TopComposite() const noexcept {
    return spatial::CompositeTraversalCost(topNodeTests + instanceBoxTests, std::uint64_t(0));
}

double TwoLevelStats::LocalComposite() const noexcept {
    return spatial::CompositeTraversalCost(localBoxTests, triTests);
}

void TwoLevelScratch::Reserve(const TopLevel& topLevel, const SharedBucket& bucket) {
    const spatial::CountedTree& biggest = LargestTree(bucket);
    top.Reserve(topLevel.tree);
    local.Reserve(biggest);
    topCull.Reserve(topLevel.tree, topLevel.instanceBoxes.size());
    localCull.Reserve(biggest, bucket.localTriBoxes.size());
    visibleInstances.assign(topLevel.instanceBoxes.size(), 0u);
    visibleLocal.assign(bucket.localTriBoxes.size(), 0u);
}

bool TwoLevelScratch::IsReservedFor(const TopLevel& topLevel, const SharedBucket& bucket) const noexcept {
    const std::size_t tris = bucket.localTriBoxes.size();
    if (!top.IsReservedFor(topLevel.tree) || !topCull.IsReservedFor(topLevel.tree, topLevel.instanceBoxes.size()) ||
        !local.IsReservedFor(bucket.staticTree) || !localCull.IsReservedFor(bucket.staticTree, tris)) {
        return false;
    }
    for (const spatial::CountedTree& t : bucket.variants) {
        if (!local.IsReservedFor(t) || !localCull.IsReservedFor(t, tris)) return false;
    }
    return visibleInstances.size() >= topLevel.instanceBoxes.size() && visibleLocal.size() >= tris;
}

bool BuildTopLevel(std::span<const InstanceRef> instances, TopLevel& out, std::string& err) {
    if (instances.empty()) {
        err = "BuildTopLevel: no instances";
        return false;
    }
    out = TopLevel{};
    out.instanceBoxes.reserve(instances.size());
    for (const InstanceRef& inst : instances) out.instanceBoxes.push_back(inst.worldBounds);
    out.tree.primIndices.resize(instances.size());
    std::iota(out.tree.primIndices.begin(), out.tree.primIndices.end(), 0u);
    out.tree.maxChildren = 2;
    out.tree.maxDepth = 1;
    out.tree.nodes.resize(1);
    TopBuilder builder{out.instanceBoxes, out.tree, {}};
    builder.Build(0, 0, static_cast<std::uint32_t>(instances.size()), 0);
    return true;
}

Ray ToLocalRay(const InstanceRef& instance, const Ray& worldRay) noexcept {
    Ray local{};
    local.position = Vector3Transform(worldRay.position, instance.invTransform);
    local.direction = Vector3Normalize(instance.rotation.ApplyTranspose(worldRay.direction));
    return local;
}

TwoLevelHit TraceTwoLevel(const TopLevel& topLevel, std::span<const InstanceRef> instances, const Ray& worldRay,
                          RayVariantRule rule, TwoLevelScratch& scratch, TwoLevelStats& stats) noexcept {
    TwoLevelHit best;
    const spatial::CountedTree& tree = topLevel.tree;
    if (tree.nodes.empty()) return best;
    auto& stack = scratch.top.stack;
    const std::size_t stackCap = stack.size();
    if (stackCap == 0) return best;   // Reserve() was never called: caller bug

    std::uint32_t sp = 0;
    stack[sp++] = 0;
    const Vector3 invDir = {1.0f / worldRay.direction.x, 1.0f / worldRay.direction.y, 1.0f / worldRay.direction.z};

    while (sp > 0) {
        const std::uint32_t idx = stack[--sp];
        const spatial::CountedNode& node = tree.nodes[idx];
        ++stats.topNodeTests;
        // tmax shrink, as TraverseCountedTree does it: boxes entering beyond the closest hit so far miss.
        const float nodeMax = best.t >= 0.0f ? best.t : kNoHitMax;
        if (spatial::detail::SlabTestInv(node.box, worldRay, invDir, nodeMax) < 0.0f) continue;

        if (node.childCount == 0) {
            for (std::uint32_t k = 0; k < node.primCount; ++k) {
                const std::uint32_t id = tree.primIndices[node.firstPrim + k];
                ++stats.instanceBoxTests;
                const float boxMax = best.t >= 0.0f ? best.t : kNoHitMax;
                if (spatial::detail::SlabTestInv(topLevel.instanceBoxes[id], worldRay, invDir, boxMax) < 0.0f) continue;

                const InstanceRef& inst = instances[id];
                const SharedBucket& bucket = *inst.bucket;
                const Ray localRay = ToLocalRay(inst, worldRay);
                const spatial::CountedTree* localTree = &bucket.staticTree;
                if (rule == RayVariantRule::InstanceActive) {
                    localTree = &ActiveTree(inst);
                } else if (rule == RayVariantRule::PerRay) {
                    localTree = &bucket.variants[NearestVariant(bucket.axes, Vector3Negate(localRay.direction))];
                }
                // Local distance is world distance over scale, so a closer instance prunes this one.
                const float tLocalMax = best.t >= 0.0f ? best.t / inst.scale : kNoHitMax;
                const spatial::RayHit hit = spatial::TraverseCountedTree<true>(*localTree, bucket.localTris, localRay,
                                                                               scratch.local, nullptr, 0.0f, tLocalMax);
                stats.localBoxTests += hit.boxTests;
                stats.triTests += hit.triTests;
                if (hit.t >= 0.0f) {
                    const float tWorld = hit.t * inst.scale;
                    if (best.t < 0.0f || tWorld < best.t) {
                        best.t = tWorld;
                        best.instance = id;
                        best.prim = hit.prim;
                    }
                }
            }
            continue;
        }

        const std::uint32_t first = node.firstChild;
        if (sp + 2 > stackCap) {   // the kernel's policy; unreachable with a reserved scratch
            stack[sp++] = first;
            continue;
        }
        const std::uint32_t nearIdx = spatial::detail::NearIsFirstChild(node.axis, worldRay) ? first : first + 1;
        const std::uint32_t farIdx = nearIdx == first ? first + 1 : first;
        stack[sp++] = farIdx;
        stack[sp++] = nearIdx;
    }
    return best;
}

TwoLevelHit BruteForceTwoLevel(std::span<const InstanceRef> instances, const Ray& worldRay) noexcept {
    TwoLevelHit best;
    for (std::uint32_t id = 0; id < instances.size(); ++id) {
        const InstanceRef& inst = instances[id];
        const Ray localRay = ToLocalRay(inst, worldRay);
        const std::vector<spatial::Triangle>& tris = inst.bucket->localTris;
        for (std::uint32_t prim = 0; prim < tris.size(); ++prim) {
            const float t = spatial::detail::TriIntersect(tris[prim], localRay);
            if (t < 0.0f) continue;
            const float tWorld = t * inst.scale;
            if (best.t < 0.0f || tWorld < best.t) {
                best.t = tWorld;
                best.instance = id;
                best.prim = prim;
            }
        }
    }
    return best;
}

math::Frustum LocalFrustum(const math::Frustum& world, const InstanceRef& instance) noexcept {
    math::Frustum local{};
    for (int i = 0; i < 6; ++i) {
        const math::FrustumPlane& p = world.planes[i];
        local.planes[i].normal = instance.rotation.ApplyTranspose(p.normal);
        local.planes[i].distance = (Vector3DotProduct(p.normal, instance.translation) + p.distance) / instance.scale;
    }
    return local;
}

void CullOneInstance(const InstanceRef& instance, const math::Frustum& world, bool useStatic, TwoLevelScratch& scratch,
                     std::uint32_t& visibleCount, spatial::CullStats* stats) noexcept {
    const SharedBucket& bucket = *instance.bucket;
    const math::Frustum local = LocalFrustum(world, instance);
    const spatial::CountedTree& tree = useStatic ? bucket.staticTree : ActiveTree(instance);
    spatial::QueryCountedTree<true>(tree, bucket.localTriBoxes, local, scratch.localCull, scratch.visibleLocal,
                                    visibleCount, stats);
}

void CullTwoLevel(const TopLevel& topLevel, std::span<const InstanceRef> instances, const math::Frustum& world,
                  bool useStatic, TwoLevelScratch& scratch, spatial::CullStats& top, spatial::CullStats& local) noexcept {
    std::uint32_t visibleInstances = 0;
    spatial::QueryCountedTree<true>(topLevel.tree, topLevel.instanceBoxes, world, scratch.topCull,
                                    scratch.visibleInstances, visibleInstances, &top);
    local = spatial::CullStats{};
    for (std::uint32_t i = 0; i < visibleInstances; ++i) {
        spatial::CullStats one;
        std::uint32_t count = 0;
        CullOneInstance(instances[scratch.visibleInstances[i]], world, useStatic, scratch, count, &one);
        local.nodeTests += one.nodeTests;
        local.objectTests += one.objectTests;
        local.visible += one.visible;
    }
}

} // namespace nosp::pivb
