// Idea 181: the only translation unit that includes tinybvh (external/tinybvh, read only). See x181_tinybvh.hpp.
// Threaded builds are compiled out: the tool decides its own thread count.

#include "x181_tinybvh.hpp"

#include <stdexcept>

#define NO_THREADED_BUILDS
#define TINYBVH_IMPLEMENTATION
#include "tiny_bvh.h"

namespace nosp::x181 {

Tree BuildTinyBvhHQ(const Mesh& mesh, int bins) {
    const std::size_t n = mesh.TriCount();
    std::vector<tinybvh::bvhvec4> verts(n * 3);
    for (std::size_t t = 0; t < n; ++t)
        for (int k = 0; k < 3; ++k) {
            const V3 v = mesh.Vert(t, k);
            verts[t * 3 + static_cast<std::size_t>(k)] = tinybvh::bvhvec4(v.x, v.y, v.z, 0.0f);
        }
    tinybvh::BVH bvh;
    bvh.hqbvhbins = static_cast<std::uint32_t>(bins);
    bvh.BuildHQ(verts.data(), static_cast<std::uint32_t>(n));

    // Copy into pairs of adjacent children, depth first, child order as tinybvh stored it.
    Tree out;
    out.nodes.resize(1);
    struct Item { std::uint32_t src, dst, depth; };
    std::vector<Item> stack{{0u, 0u, 1u}};
    while (!stack.empty()) {
        const Item it = stack.back();
        stack.pop_back();
        if (it.src >= bvh.usedNodes) throw std::runtime_error("tinybvh node index out of range");
        const auto& s = bvh.bvhNode[it.src];
        out.depth = std::max(out.depth, it.depth);
        Node d;
        d.lo = {s.aabbMin.x, s.aabbMin.y, s.aabbMin.z};
        d.hi = {s.aabbMax.x, s.aabbMax.y, s.aabbMax.z};
        if (s.isLeaf()) {
            d.left = static_cast<std::uint32_t>(out.ids.size());
            d.count = s.triCount;
            for (std::uint32_t k = 0; k < s.triCount; ++k) {
                const std::uint32_t id = bvh.primIdx[s.leftFirst + k];
                if (id >= n) throw std::runtime_error("tinybvh leaf id out of range");
                out.ids.push_back(id);
            }
            out.nodes[it.dst] = d;
            continue;
        }
        const std::uint32_t child = static_cast<std::uint32_t>(out.nodes.size());
        out.nodes.resize(out.nodes.size() + 2);
        d.left = child;
        d.count = 0;
        out.nodes[it.dst] = d;
        stack.push_back({s.leftFirst + 1, child + 1, it.depth + 1});
        stack.push_back({s.leftFirst, child, it.depth + 1});
    }
    out.cutEntries = static_cast<std::uint32_t>(out.ids.size() - n);
    return out;
}

} // namespace nosp::x181
