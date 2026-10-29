#include "nosp/spatial/SidedSplitBuilder.hpp"

#include "nosp/spatial/HierarchicalLabeler.hpp"
#include "nosp/spatial/MeshSplitter.hpp"

#include <algorithm>
#include <array>
#include <cmath>
#include <cstddef>
#include <cstdint>
#include <numeric>
#include <vector>

namespace nosp::spatial {
namespace {

using PlaneNode = SplitConstrainedBuilder::PlaneNode;

/// The depth cap a child subtree gets: NormalizeConfig clamps maxDepth to
/// kMaxStackDepth - 1, and a child sits one level below the forced root, so its
/// subtree's own cap is one less. maxDepth <= 1 leaves the child as a single leaf.
[[nodiscard]] std::uint16_t ChildSubtreeMaxDepth(std::uint16_t absoluteMaxDepth) noexcept {
    const std::uint32_t capped = std::min<std::uint32_t>(absoluteMaxDepth, kMaxStackDepth - 1u);
    return static_cast<std::uint16_t>(capped >= 1u ? capped - 1u : 0u);
}

/// Tight box of the finite vertices of \p tris, folded in order (same selection
/// rule as the builder's ExpandByVertex; used only to rank the two sides).
[[nodiscard]] BoundingBox FoldBox(std::span<const Triangle> tris) {
    BoundingBox box{};
    bool seen = false;
    auto expand = [&box, &seen](const Vector3& v) {
        if (!std::isfinite(v.x) || !std::isfinite(v.y) || !std::isfinite(v.z)) return;
        if (!seen) {
            box.min = v;
            box.max = v;
            seen = true;
            return;
        }
        if (v.x < box.min.x) box.min.x = v.x;
        if (v.x > box.max.x) box.max.x = v.x;
        if (v.y < box.min.y) box.min.y = v.y;
        if (v.y > box.max.y) box.max.y = v.y;
        if (v.z < box.min.z) box.min.z = v.z;
        if (v.z > box.max.z) box.max.z = v.z;
    };
    for (const Triangle& t : tris) {
        expand(t.v0);
        expand(t.v1);
        expand(t.v2);
    }
    return box;
}

/// Plane table of one side: entry j is the global node sideRoot's descendant at
/// local heap index j (children 2j+1, 2j+2 of the side's own subtree). Entries
/// whose global index falls outside \p planes stay inactive.
[[nodiscard]] std::vector<PlaneNode> SubtreePlanes(std::span<const PlaneNode> planes,
                                                   std::size_t sideRoot) {
    std::vector<PlaneNode> sub(planes.size());
    for (std::size_t j = 0; j < sub.size(); ++j) {
        // Directions from the side root down to j: a node 2p+1 is a left
        // (dir 0) child of p, 2p+2 a right (dir 1) child.
        std::vector<std::uint8_t> dirs;
        for (std::size_t k = j; k > 0; k = (k - 1) / 2) {
            dirs.push_back(static_cast<std::uint8_t>((k - 1) % 2));
        }
        std::size_t g = sideRoot;
        for (std::size_t i = dirs.size(); i-- > 0;) g = 2 * g + 1 + dirs[i];
        if (g < planes.size()) sub[j] = planes[g];
    }
    return sub;
}

/// Append the subtree rooted at sub.nodes[subIdx] into \p out at \p slot, using
/// the builder's emission order: a node's two child slots are pushed when the
/// node is emitted, then the left child's subtree, then the right's (DFS).
/// Leaves are rebased by \p primOffset into out.primIndices.
void AppendSubtree(FlatBVH& out, const FlatBVH& sub, std::uint32_t subIdx,
                   std::uint32_t slot, std::uint32_t primOffset) {
    const BvhNode src = sub.nodes[subIdx]; // copy: out and sub never alias
    if (src.count > 0) {
        out.nodes[slot] = BvhNode{ src.box, src.leftOrFirst + primOffset,
                                   src.count, src.axis };
        return;
    }
    const auto left = static_cast<std::uint32_t>(out.nodes.size());
    out.nodes.push_back(BvhNode{});
    out.nodes.push_back(BvhNode{});
    out.nodes[slot] = BvhNode{ src.box, left, static_cast<std::uint16_t>(0), src.axis };
    AppendSubtree(out, sub, src.leftOrFirst, left, primOffset);
    AppendSubtree(out, sub, src.leftOrFirst + 1u, left + 1u, primOffset);
}

/// Fill \p table from the labelled subtree at label node \p node placed at heap
/// index \p heap. Axis-aligned labels only: the plane normal is +axis, so
/// child[0] (h >= 0) is the upper side and child[1] (h < 0) the lower side.
void FillPlaneTable(const HierarchicalLabel& label, std::uint32_t node, std::size_t heap,
                    std::vector<PlaneNode>& table) {
    if (heap >= table.size() || node >= label.nodes.size()) return;
    const LabelNode& ln = label.nodes[node];
    if (ln.isLeaf || ln.axis < 0 || ln.axis >= SplitConstrainedBuilder::kOrientedAxis) return;
    if (ln.child[0] == kInvalidLabelNode || ln.child[1] == kInvalidLabelNode) return;

    PlaneNode& pn = table[heap];
    pn.axis = ln.axis;
    pn.t = ln.t;
    pn.present = true;
    FillPlaneTable(label, ln.child[1], 2 * heap + 1, table); // lower side -> left slot
    FillPlaneTable(label, ln.child[0], 2 * heap + 2, table); // upper side -> right slot
}

[[nodiscard]] bool ValidateOneSide(const BuildConfig& c, const char* side, std::string& err) {
    if (c.leafSize < 1 || c.leafSize > 64) {
        err = std::string(side) + ": leafSize must be in [1, 64]";
        return false;
    }
    if (c.binCount < 2 || c.binCount > 64) {
        err = std::string(side) + ": binCount must be in [2, 64]";
        return false;
    }
    if (c.maxDepth < 1u || static_cast<std::uint32_t>(c.maxDepth) > kMaxStackDepth - 1u) {
        err = std::string(side) + ": maxDepth must be in [1, " + std::to_string(kMaxStackDepth - 1u) + "]";
        return false;
    }
    if (!std::isfinite(c.traversalCost) || c.traversalCost < 0.0f) {
        err = std::string(side) + ": traversalCost must be finite and >= 0";
        return false;
    }
    if (!std::isfinite(c.intersectionCost) || c.intersectionCost <= 0.0f) {
        err = std::string(side) + ": intersectionCost must be finite and > 0";
        return false;
    }
    return true;
}

} // namespace

bool SidedSplitBuilder::ValidateSideConfig(const SideBuildConfig& cfg, std::string& err) {
    return ValidateOneSide(cfg.nearCfg, "nearCfg", err) && ValidateOneSide(cfg.farCfg, "farCfg", err);
}

FlatBVH SidedSplitBuilder::BuildWithSplitSided(std::span<const Triangle> tris,
                                               const SplitPlane& rootPlane,
                                               const Camera3D& camera,
                                               const SideBuildConfig& cfg,
                                               std::span<const PlaneNode> planes,
                                               BuildArena& arena,
                                               SideInfo* out) {
    SideInfo info{};
    FlatBVH bvh;
    const auto n = static_cast<std::uint32_t>(tris.size());
    if (n == 0) {
        if (out != nullptr) *out = info;
        return bvh;
    }

    // 1. Root partition, exactly as EmitSubtree's forced branch: ClassifyTriangles
    //    puts h >= 0 first; with a +axis normal the h < 0 (lower) side must lead.
    std::vector<std::uint32_t> order(n);
    std::iota(order.begin(), order.end(), 0u);
    std::uint32_t lc = 0;
    MeshSplitter::ClassifyTriangles(rootPlane, tris, order, lc);
    if (lc == 0 || lc == n) {
        // Same single-leaf fallback as BuildWithSplit (never a usable candidate).
        info.degenerateRoot = true;
        if (out != nullptr) *out = info;
        return SplitConstrainedBuilder::BuildWithSplit(tris, rootPlane, cfg.nearCfg, arena);
    }

    const int axis = OrderingAxis(rootPlane);
    const float along = axis == 0 ? rootPlane.normal.x
                                  : (axis == 1 ? rootPlane.normal.y : rootPlane.normal.z);
    std::vector<std::uint32_t> lowerIds;
    std::vector<std::uint32_t> upperIds;
    const auto split = static_cast<std::ptrdiff_t>(lc);
    if (along > 0.0f) {
        lowerIds.assign(order.begin() + split, order.end());
        upperIds.assign(order.begin(), order.begin() + split);
    } else {
        lowerIds.assign(order.begin(), order.begin() + split);
        upperIds.assign(order.begin() + split, order.end());
    }

    std::vector<Triangle> lowerTris;
    std::vector<Triangle> upperTris;
    lowerTris.reserve(lowerIds.size());
    upperTris.reserve(upperIds.size());
    for (const std::uint32_t id : lowerIds) lowerTris.push_back(tris[id]);
    for (const std::uint32_t id : upperIds) upperTris.push_back(tris[id]);

    // 2. Near / far by the shared rule. The config follows the side; the slot does not.
    const bool lowerIsNear = NearIsFirst(FoldBox(lowerTris), FoldBox(upperTris), camera);
    BuildConfig lowerCfg = lowerIsNear ? cfg.nearCfg : cfg.farCfg;
    BuildConfig upperCfg = lowerIsNear ? cfg.farCfg : cfg.nearCfg;
    lowerCfg.maxDepth = ChildSubtreeMaxDepth(lowerCfg.maxDepth);
    upperCfg.maxDepth = ChildSubtreeMaxDepth(upperCfg.maxDepth);

    // 3. Each side as its own subtree: labelled planes (if any) plus binned SAH
    //    with the side's budget. Side subtrees use the same arena, one after another.
    const std::vector<PlaneNode> lowerPlanes = SubtreePlanes(planes, 1u);
    const std::vector<PlaneNode> upperPlanes = SubtreePlanes(planes, 2u);
    const FlatBVH lowerBvh =
        SplitConstrainedBuilder::BuildWithSplitTree(lowerTris, lowerPlanes, lowerCfg, arena);
    const FlatBVH upperBvh =
        SplitConstrainedBuilder::BuildWithSplitTree(upperTris, upperPlanes, upperCfg, arena);

    // 4. Root box: the root node of a depth-0 build is TightBox(all triangles),
    //    the same value the forced root of BuildWithSplit would store.
    BuildConfig probeCfg = cfg.nearCfg;
    probeCfg.maxDepth = 0;
    const FlatBVH probe = SplitConstrainedBuilder::BuildDefaultSAH(tris, probeCfg, arena);
    const BoundingBox rootBox = probe.nodes.empty() ? BoundingBox{} : probe.nodes[0].box;

    // 5. Join: root at 0, its slot pair at 1 (lower) and 2 (upper), then the
    //    subtrees in DFS order, exactly as the builder emits them.
    bvh.nodes.reserve(lowerBvh.nodes.size() + upperBvh.nodes.size() + 1u);
    bvh.primIndices.reserve(n);
    bvh.nodes.push_back(BvhNode{});
    bvh.nodes.push_back(BvhNode{});
    bvh.nodes.push_back(BvhNode{});
    bvh.nodes[0] = BvhNode{ rootBox, 1u, static_cast<std::uint16_t>(0),
                            static_cast<std::uint8_t>(axis) };
    AppendSubtree(bvh, lowerBvh, 0u, 1u, 0u);
    AppendSubtree(bvh, upperBvh, 0u, 2u, static_cast<std::uint32_t>(lowerTris.size()));
    for (const std::uint32_t k : lowerBvh.primIndices) {
        if (k < lowerIds.size()) bvh.primIndices.push_back(lowerIds[k]);
    }
    for (const std::uint32_t k : upperBvh.primIndices) {
        if (k < upperIds.size()) bvh.primIndices.push_back(upperIds[k]);
    }

    info.nearIsLeft = lowerIsNear;
    info.nearChildSlot = lowerIsNear ? 1u : 2u;
    info.leftCount = static_cast<std::uint32_t>(lowerTris.size());
    info.rightCount = static_cast<std::uint32_t>(upperTris.size());
    info.leftNodes = static_cast<std::uint32_t>(lowerBvh.nodes.size());
    info.rightNodes = static_cast<std::uint32_t>(upperBvh.nodes.size());
    if (out != nullptr) *out = info;
    return bvh;
}

std::vector<PlaneNode> SidedSplitBuilder::PlaneTableFromLabel(const HierarchicalLabel& label) {
    std::vector<PlaneNode> table(kPlaneTableSize);
    if (label.nodes.empty()) return table;
    FillPlaneTable(label, 0u, 0u, table);
    table[0] = PlaneNode{}; // the root plane is supplied to BuildWithSplitSided directly
    return table;
}

FarShareStats SidedSplitBuilder::MeasureFarShare(const FlatBVH& bvh,
                                                 std::span<const Triangle> tris,
                                                 std::span<const Ray> rays,
                                                 const Camera3D& camera,
                                                 double ct,
                                                 double ci) {
    FarShareStats s{};
    if (!HasUsableRoot(bvh)) return s;

    const std::uint32_t rootLeft = bvh.nodes[0].leftOrFirst;
    s.nearIsLeft = NearIsFirst(bvh.nodes[rootLeft].box, bvh.nodes[rootLeft + 1u].box, camera);

    // Buckets: 0 = root node, 1 = camera-near root child, 2 = camera-far root child.
    constexpr std::uint8_t kRoot = 0;
    constexpr std::uint8_t kNear = 1;
    constexpr std::uint8_t kFar = 2;
    std::array<std::uint64_t, 3> boxes{ 0, 0, 0 };
    std::array<std::uint64_t, 3> tritests{ 0, 0, 0 };

    for (const Ray& ray : rays) {
        // Mirrors TraverseRay<true> step for step (same tests, same order, same cap).
        const Vector3 invDir{ 1.0f / ray.direction.x, 1.0f / ray.direction.y, 1.0f / ray.direction.z };
        std::array<std::uint32_t, kMaxStackDepth> stackIdx{};
        std::array<std::uint8_t, kMaxStackDepth> stackBucket{};
        std::uint32_t sp = 0;
        stackIdx[sp] = 0u;
        stackBucket[sp] = kRoot;
        ++sp;
        float bestT = -1.0f;

        while (sp > 0) {
            --sp;
            const std::uint32_t idx = stackIdx[sp];
            const std::uint8_t bucket = stackBucket[sp];
            const BvhNode& node = bvh.nodes[idx];

            ++boxes[bucket];
            const float tMax = (bestT >= 0.0f) ? bestT : 1e30f;
            const float tnear = detail::SlabTestInv(node.box, ray, invDir, tMax);
            if (tnear < 0.0f) continue;

            if (node.count > 0) {
                for (std::uint16_t k = 0; k < node.count; ++k) {
                    const std::uint32_t primIdx = node.leftOrFirst + k;
                    if (primIdx >= bvh.primIndices.size()) break;
                    const std::uint32_t prim = bvh.primIndices[primIdx];
                    if (prim >= tris.size()) continue;
                    ++tritests[bucket];
                    const float t = detail::TriIntersect(tris[prim], ray);
                    if (t >= 0.0f && (bestT < 0.0f || t < bestT)) bestT = t;
                }
            } else {
                const std::uint32_t left = node.leftOrFirst;
                const std::uint32_t right = left + 1u;
                if (right >= bvh.nodes.size()) break;

                bool kernelNearIsLeft = true;
                switch (node.axis & 3u) {
                    case 0:  kernelNearIsLeft = ray.direction.x >= 0.0f; break;
                    case 1:  kernelNearIsLeft = ray.direction.y >= 0.0f; break;
                    default: kernelNearIsLeft = ray.direction.z >= 0.0f; break;
                }
                const std::uint32_t nearIdx = kernelNearIsLeft ? left : right;
                const std::uint32_t farIdx = kernelNearIsLeft ? right : left;

                // A root child belongs to the camera-near or far bucket; deeper
                // nodes inherit their root child's bucket.
                const auto childBucket = [&](std::uint32_t child) -> std::uint8_t {
                    if (bucket != kRoot) return bucket;
                    return ((child == left) == s.nearIsLeft) ? kNear : kFar;
                };

                if (sp + 2u <= kMaxStackDepth) {
                    stackIdx[sp] = farIdx;
                    stackBucket[sp] = childBucket(farIdx);
                    ++sp;
                    stackIdx[sp] = nearIdx;
                    stackBucket[sp] = childBucket(nearIdx);
                    ++sp;
                } else {
                    // Depth cap: the kernel descends the near child only.
                    stackIdx[sp] = nearIdx;
                    stackBucket[sp] = childBucket(nearIdx);
                    ++sp;
                }
            }
        }
    }

    s.boxRoot = boxes[kRoot];
    s.boxNear = boxes[kNear];
    s.boxFar = boxes[kFar];
    s.triNear = tritests[kNear];
    s.triFar = tritests[kFar];
    s.rootCost = ct * static_cast<double>(s.boxRoot);
    s.nearCost = ct * static_cast<double>(s.boxNear) + ci * static_cast<double>(s.triNear);
    s.farCost = ct * static_cast<double>(s.boxFar) + ci * static_cast<double>(s.triFar);
    s.totalCost = s.rootCost + s.nearCost + s.farCost;
    s.farShare = s.totalCost > 0.0 ? s.farCost / s.totalCost : 0.0;
    return s;
}

} // namespace nosp::spatial
