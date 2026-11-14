// nosp_x115_gameplay_ray_skip - idea 103: the only translation unit that includes tinybvh. Compiled with /arch:AVX2 (set in
// cpp/CMakeLists.txt), which defines __AVX2__ and so BVH_USEAVX2, without which BVH8_CPU does not exist.
//
// The tree is tinybvh's own BVH8_CPU build. The walk is written here, not called from tinybvh: it reads the same node and
// leaf structs (BVH8_CPU::BVHNode, BVHTri4Leaf), but it tests a block's skip byte before it enters the block, and it is the
// one code path both arms share. Node layout (tiny_bvh_base.h, EmitNode and ConvertFrom): a 256-byte interior node with eight
// child slots, each a block index with bit 30 (LEAF_BIT) set for a 192-byte leaf of four triangles; unused slots have
// inverted bounds (xmin > xmax) and point at a shared null leaf. The walk and MarkDisabled rely on those facts.

#include "x115_tinybvh.hpp"

#include <algorithm>
#include <cmath>
#include <cstdint>
#include <memory>
#include <stdexcept>
#include <vector>

// The header's own implementation section (explicit instantiations of the templated classes) is emitted here, once.
// No nosp or raylib header is included here (see x115_tinybvh.hpp).
#define TINYBVH_IMPLEMENTATION
#include "tiny_bvh.h"

#ifndef BVH_USEAVX2
#error "x115_tinybvh.cpp needs AVX2 (/arch:AVX2): BVH8_CPU is not available without it"
#endif

namespace nosp::x115 {

namespace {

using Wide = tinybvh::BVH8_CPU;
using Node = tinybvh::BVH8_CPU::BVHNode;
using Leaf = tinybvh::BVHTri4Leaf;

constexpr std::uint32_t kLeafBit = static_cast<std::uint32_t>(tinybvh::BVH8_CPU::LEAF_BIT);
constexpr std::uint32_t kIndexMask = 0x1fffffffu;   ///< the block index of a child slot (bits 28..0)
constexpr std::size_t kLanes = 8;                   ///< child slots per interior node
constexpr std::size_t kLeafPrims = 4;               ///< triangles per leaf
constexpr float kFar = 1.0e30f;                     ///< the far distance of a ray, and of a miss
constexpr std::size_t kStackCap = 2048;             ///< DFS entries; a walk of depth d pushes at most 7 d + 8

/// The stack of the walk, on the calling thread's stack: no heap traffic inside Pass.
struct WalkStack {
    std::uint32_t block[kStackCap];
    float tmin[kStackCap];
};

inline const Node* NodeAt(const Wide& tree, std::uint32_t block) noexcept {
    return reinterpret_cast<const Node*>(tree.bvh8Data + block);
}

inline const Leaf* LeafAt(const Wide& tree, std::uint32_t block) noexcept {
    return reinterpret_cast<const Leaf*>(tree.bvh8Data + block);
}

/// True for an unused child slot: its bounds are inverted (see EmitNode). Real bounds never are.
inline bool EmptyLane(const Node& n, std::size_t lane) noexcept {
    return n.xmin[lane] > n.xmax[lane];
}

/// 1 / d with a huge value for a zero component, so the slab test stays finite.
inline float Reciprocal(float d) noexcept {
    if (d != 0.0f) return 1.0f / d;
    return std::signbit(d) ? -kFar : kFar;
}

/// Slab test of one child slot against the ray. Returns true when the box is entered before tBest, and sets tmin.
inline bool SlabHit(const Node& n, std::size_t lane, const PrimaryRay& r, float ix, float iy, float iz, float tBest,
                    float& tmin) noexcept {
    const float x0 = (n.xmin[lane] - r.ox) * ix, x1 = (n.xmax[lane] - r.ox) * ix;
    const float y0 = (n.ymin[lane] - r.oy) * iy, y1 = (n.ymax[lane] - r.oy) * iy;
    const float z0 = (n.zmin[lane] - r.oz) * iz, z1 = (n.zmax[lane] - r.oz) * iz;
    const float enter = std::max(std::max(std::min(x0, x1), std::min(y0, y1)), std::max(std::min(z0, z1), 0.0f));
    const float leave = std::min(std::min(std::max(x0, x1), std::max(y0, y1)), std::min(std::max(z0, z1), tBest));
    tmin = enter;
    return enter <= leave;
}

/// Moeller-Trumbore on triangle \p k of a leaf, as BVHTri4Leaf::Intersect (without opacity). Returns true for a hit in
/// (0, tMax) and sets t.
inline bool LeafHit(const Leaf& leaf, std::size_t k, const PrimaryRay& r, float tMax, float& t) noexcept {
    const float e1x = leaf.e1x[k], e1y = leaf.e1y[k], e1z = leaf.e1z[k];
    const float e2x = leaf.e2x[k], e2y = leaf.e2y[k], e2z = leaf.e2z[k];
    const float hx = r.dy * e2z - r.dz * e2y;
    const float hy = r.dz * e2x - r.dx * e2z;
    const float hz = r.dx * e2y - r.dy * e2x;
    const float det = e1x * hx + e1y * hy + e1z * hz;
    if (det == 0.0f) return false;
    const float f = 1.0f / det;
    const float sx = r.ox - leaf.v0x[k], sy = r.oy - leaf.v0y[k], sz = r.oz - leaf.v0z[k];
    const float u = f * (sx * hx + sy * hy + sz * hz);
    if (!(u >= 0.0f && u <= 1.0f)) return false;
    const float qx = sy * e1z - sz * e1y;
    const float qy = sz * e1x - sx * e1z;
    const float qz = sx * e1y - sy * e1x;
    const float v = f * (r.dx * qx + r.dy * qy + r.dz * qz);
    if (!(v >= 0.0f && u + v <= 1.0f)) return false;
    const float tt = f * (e2x * qx + e2y * qy + e2z * qz);
    if (!(tt > 0.0f && tt < tMax)) return false;
    t = tt;
    return true;
}

/// Writes the skip byte of every block below interior block \p block that holds only removed triangles. Returns true when
/// every triangle under \p block is removed. Recursion depth is the tree depth (a few dozen at most).
bool MarkBlock(const Wide& tree, std::uint32_t block, const std::uint8_t* removeTri, std::uint8_t* blockOff) {
    const Node& n = *NodeAt(tree, block);
    bool all = true;
    for (std::size_t lane = 0; lane < kLanes; ++lane) {
        if (EmptyLane(n, lane)) continue;
        const std::uint32_t child = n.child[lane];
        const std::uint32_t index = child & kIndexMask;
        bool childAll = true;
        if (child & kLeafBit) {
            const Leaf& leaf = *LeafAt(tree, index);
            for (std::size_t k = 0; k < kLeafPrims; ++k) childAll = childAll && removeTri[leaf.primIdx[k]] != 0;
        } else {
            childAll = MarkBlock(tree, index, removeTri, blockOff);
        }
        if (childAll) blockOff[index] = 1;
        all = all && childAll;
    }
    return all;
}

/// The closest-hit walk over every ray (see WideTree::Pass). A block with a nonzero skip byte is never tested or entered.
std::uint64_t TracePass(const Wide& tree, std::span<const PrimaryRay> rays, const std::uint8_t* blockOff, float tMax,
                        float* tOut, std::uint32_t* primOut) {
    static thread_local WalkStack stack;  // one per thread, reused; allocated once, not per call
    std::uint64_t visited = 0;
    for (std::size_t r = 0; r < rays.size(); ++r) {
        const PrimaryRay& ray = rays[r];
        const float ix = Reciprocal(ray.dx), iy = Reciprocal(ray.dy), iz = Reciprocal(ray.dz);
        float tBest = tMax;  // the segment's own end: a hit at t >= tMax is not a hit (audit S0 item 2)
        std::uint32_t primBest = kNoPrim;
        if (blockOff[0] != 0) {  // the whole tree is removed
            tOut[r] = tMax;
            primOut[r] = kNoPrim;
            continue;
        }
        std::uint32_t block = 0;  // the root is an interior node
        std::size_t sp = 0;
        for (;;) {
            ++visited;
            if (block & kLeafBit) {
                const Leaf& leaf = *LeafAt(tree, block & kIndexMask);
                for (std::size_t k = 0; k < kLeafPrims; ++k) {
                    float t = 0.0f;
                    if (LeafHit(leaf, k, ray, tBest, t)) {
                        tBest = t;
                        primBest = leaf.primIdx[k];
                    }
                }
            } else {
                const Node& n = *NodeAt(tree, block);
                const std::size_t base = sp;
                for (std::size_t lane = 0; lane < kLanes; ++lane) {
                    if (EmptyLane(n, lane)) continue;
                    const std::uint32_t child = n.child[lane];
                    if (blockOff[child & kIndexMask] != 0) continue;  // the skip: nothing under it is tested
                    float tmin = 0.0f;
                    if (!SlabHit(n, lane, ray, ix, iy, iz, tBest, tmin)) continue;
                    if (sp >= kStackCap) throw std::runtime_error("x115: traversal stack overflow");
                    stack.block[sp] = child;
                    stack.tmin[sp] = tmin;
                    ++sp;
                }
                // Front to back (audit S1): the pushed children sorted by entry distance, the nearest on top of the
                // stack, so the best hit tightens early as in tinybvh's own BVH8_CPU::Intersect. At most 8, insertion.
                for (std::size_t i = base + 1; i < sp; ++i) {
                    const std::uint32_t b = stack.block[i];
                    const float t = stack.tmin[i];
                    std::size_t j = i;
                    while (j > base && stack.tmin[j - 1] < t) {
                        stack.block[j] = stack.block[j - 1];
                        stack.tmin[j] = stack.tmin[j - 1];
                        --j;
                    }
                    stack.block[j] = b;
                    stack.tmin[j] = t;
                }
            }
            // Pop the nearest entry that is still closer than the best hit so far; stop when none is.
            bool more = false;
            while (sp > 0) {
                --sp;
                if (stack.tmin[sp] <= tBest) {
                    block = stack.block[sp];
                    more = true;
                    break;
                }
            }
            if (!more) break;
        }
        tOut[r] = tBest;
        primOut[r] = primBest;
    }
    return visited;
}

} // namespace

struct WideTree::Impl {
    std::vector<tinybvh::bvhvec4> verts; ///< the vertex copy handed to the build (3 per triangle), kept with the tree
    Wide tree;                           ///< tinybvh's BVH8_CPU over verts
    std::size_t triCount = 0;
};

namespace {

constexpr const char* kNoBuild = "x115: the tree has no build (moved from, or Build was never called)";

} // namespace

WideTree::WideTree() : impl_(std::make_unique<Impl>()) {}
WideTree::~WideTree() = default;
WideTree::WideTree(WideTree&&) noexcept = default;
WideTree& WideTree::operator=(WideTree&&) noexcept = default;

void WideTree::Build(std::span<const float> xyz) {
    if (xyz.empty() || xyz.size() % 9 != 0) {
        throw std::runtime_error("x115: the vertex array is not nine floats per triangle");
    }
    impl_ = std::make_unique<Impl>();  // a fresh tinybvh object for every build
    impl_->verts.reserve(xyz.size() / 3);
    for (std::size_t i = 0; i < xyz.size(); i += 3) impl_->verts.emplace_back(xyz[i], xyz[i + 1], xyz[i + 2], 0.0f);
    impl_->triCount = xyz.size() / 9;
    impl_->tree.settings.enableThreading = false;
    impl_->tree.Build(impl_->verts.data(), static_cast<std::uint32_t>(impl_->triCount));
}

std::size_t WideTree::BlockCount() const noexcept {
    return impl_ ? static_cast<std::size_t>(impl_->tree.usedBlocks) : 0;
}

std::size_t WideTree::Bytes() const noexcept {
    return BlockCount() * 64u;
}

void WideTree::MarkDisabled(std::span<const std::uint8_t> removeTri, std::span<std::uint8_t> blockOff) const {
    if (!impl_) throw std::runtime_error(kNoBuild);
    const Impl& im = *impl_;
    if (removeTri.size() != im.triCount) throw std::runtime_error("x115: MarkDisabled needs one flag per triangle");
    if (blockOff.size() != BlockCount()) throw std::runtime_error("x115: MarkDisabled needs one byte per block");
    std::fill(blockOff.begin(), blockOff.end(), std::uint8_t{ 0 });
    if (MarkBlock(im.tree, 0, removeTri.data(), blockOff.data())) blockOff[0] = 1;
}

void WideTree::ReferencePass(std::span<const PrimaryRay> rays, float tMax, std::span<float> tOut,
                             std::span<std::uint32_t> primOut) const {
    if (!impl_) throw std::runtime_error(kNoBuild);
    for (std::size_t r = 0; r < rays.size(); ++r) {
        const PrimaryRay& q = rays[r];
        tinybvh::Ray ray(tinybvh::bvhvec3(q.ox, q.oy, q.oz), tinybvh::bvhvec3(q.dx, q.dy, q.dz));
        ray.hit.t = tMax;
        impl_->tree.Intersect(ray);
        const bool hit = ray.hit.t < tMax;
        tOut[r] = hit ? ray.hit.t : tMax;
        primOut[r] = hit ? static_cast<std::uint32_t>(ray.hit.prim) : kNoPrim;
    }
}

std::uint64_t WideTree::Pass(std::span<const PrimaryRay> rays, std::span<const std::uint8_t> blockOff, float tMax,
                             std::span<float> tOut, std::span<std::uint32_t> primOut) const {
    if (!impl_) throw std::runtime_error(kNoBuild);
    const Impl& im = *impl_;
    if (blockOff.size() != BlockCount()) throw std::runtime_error("x115: Pass needs one skip byte per block");
    if (tOut.size() != rays.size() || primOut.size() != rays.size()) {
        throw std::runtime_error("x115: Pass needs one output per ray");
    }
    if (!(tMax > 0.0f && tMax <= kFar)) throw std::runtime_error("x115: Pass needs 0 < tMax <= 1e30");
    return TracePass(im.tree, rays, blockOff.data(), tMax, tOut.data(), primOut.data());
}

} // namespace nosp::x115
