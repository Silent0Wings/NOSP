#include "nosp/spatial/TinyBVHFlat.hpp"

// MSVC raises C4702 (unreachable code) inside tinybvh from the optimizer,
// which /external:W0 does not cover; silence it for the vendored code only.
#if defined(_MSC_VER)
#pragma warning(push)
#pragma warning(disable : 4702)
#endif
#include "tinybvh/tiny_bvh.h" // interface only; implementation in TinyBVHImpl.cpp
#if defined(_MSC_VER)
#pragma warning(pop)
#endif

#include <cmath>
#include <limits>
#include <utility>
#include <vector>

namespace nosp::spatial {

TinyFlatResult BuildTinyFlatBVH(std::span<const Triangle> tris, TinyBuildMode mode) {
    TinyFlatResult out;
    if (tris.empty()) return out;

    std::vector<tinybvh::bvhvec4> verts(tris.size() * 3);
    for (std::size_t i = 0; i < tris.size(); ++i) {
        const Triangle& t = tris[i];
        verts[3 * i + 0] = tinybvh::bvhvec4(t.v0.x, t.v0.y, t.v0.z, 0.0f);
        verts[3 * i + 1] = tinybvh::bvhvec4(t.v1.x, t.v1.y, t.v1.z, 0.0f);
        verts[3 * i + 2] = tinybvh::bvhvec4(t.v2.x, t.v2.y, t.v2.z, 0.0f);
    }
    tinybvh::BVH tb;
    const auto n = static_cast<std::uint32_t>(tris.size());
    if (mode == TinyBuildMode::Sbvh) {
        tb.BuildHQ(verts.data(), n);
    } else {
        tb.Build(verts.data(), n);
    }
    out.tinyNodesUsed = tb.usedNodes;
    out.primReferences = tb.idxCount;

    // Breadth-first re-allocation: the root keeps slot 0, every internal node's
    // two children get the next two consecutive slots.
    FlatBVH& f = out.bvh;
    f.primIndices.assign(tb.primIdx, tb.primIdx + tb.idxCount);
    f.nodes.clear();
    f.nodes.reserve(tb.usedNodes);
    std::vector<std::pair<std::uint32_t, std::uint32_t>> queue; // (tinybvh index, flat index)
    queue.reserve(tb.usedNodes);
    f.nodes.push_back(BvhNode{});
    queue.emplace_back(0u, 0u);
    for (std::size_t q = 0; q < queue.size(); ++q) {
        const auto [ti, fi] = queue[q];
        const auto& tn = tb.bvhNode[ti];
        BvhNode& node = f.nodes[fi];
        node.box.min = Vector3{ tn.aabbMin.x, tn.aabbMin.y, tn.aabbMin.z };
        node.box.max = Vector3{ tn.aabbMax.x, tn.aabbMax.y, tn.aabbMax.z };
        node.pad = 0;
        if (tn.isLeaf()) {
            if (tn.triCount > std::numeric_limits<std::uint16_t>::max()) return TinyFlatResult{};
            node.leftOrFirst = tn.leftFirst;
            node.count = static_cast<std::uint16_t>(tn.triCount);
            node.axis = 0;
            continue;
        }
        // Axis hint: the axis along which the two children's centres separate most.
        const auto& l = tb.bvhNode[tn.leftFirst];
        const auto& r = tb.bvhNode[tn.leftFirst + 1];
        const float d[3] = { std::fabs((l.aabbMin.x + l.aabbMax.x) - (r.aabbMin.x + r.aabbMax.x)),
                             std::fabs((l.aabbMin.y + l.aabbMax.y) - (r.aabbMin.y + r.aabbMax.y)),
                             std::fabs((l.aabbMin.z + l.aabbMax.z) - (r.aabbMin.z + r.aabbMax.z)) };
        const std::uint8_t axis = (d[0] >= d[1] && d[0] >= d[2]) ? 0 : (d[1] >= d[2] ? 1 : 2);
        const auto first = static_cast<std::uint32_t>(f.nodes.size());
        node.leftOrFirst = first;
        node.count = 0;
        node.axis = axis;
        // The kernel visits leftOrFirst first when the ray points to +axis, i.e. it
        // assumes the left child is the lower side: order the pair that way.
        const float lc = axis == 0 ? l.aabbMin.x + l.aabbMax.x : axis == 1 ? l.aabbMin.y + l.aabbMax.y : l.aabbMin.z + l.aabbMax.z;
        const float rc = axis == 0 ? r.aabbMin.x + r.aabbMax.x : axis == 1 ? r.aabbMin.y + r.aabbMax.y : r.aabbMin.z + r.aabbMax.z;
        const std::uint32_t lowT = lc <= rc ? tn.leftFirst : tn.leftFirst + 1;
        const std::uint32_t highT = lc <= rc ? tn.leftFirst + 1 : tn.leftFirst;
        f.nodes.push_back(BvhNode{}); // invalidates `node`; not used below
        f.nodes.push_back(BvhNode{});
        queue.emplace_back(lowT, first);
        queue.emplace_back(highT, first + 1);
    }
    out.ok = true;
    return out;
}

} // namespace nosp::spatial
