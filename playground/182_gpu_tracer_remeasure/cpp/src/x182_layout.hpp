// Idea 182: the node layouts the compute-shader tracer walks, and their CPU mirrors. No GL here.
//
// A binary nosp::spatial::CountedTree is packed into one of three layouts. Every layout is an array of 16-byte
// words (vec4 in the shader); an unsigned value sits in a float slot as its bit pattern.
//
//   n32    32 bytes per node, the parity layout: the CPU kernel's own walk (push both children, test a box when it
//          is popped, near child by the node's axis and the ray's sign), so its box and triangle test counts equal
//          TraverseCountedTree<true>'s on the same rays.
//            word 0: box min xyz | first child (internal) or first prim (leaf)
//            word 1: box max xyz | axis << 30 | leaf << 29 | prim count
//          Its prim list is the tree's own id list.
//   n64    64 bytes per node (the Aila-Laine layout): a node holds BOTH children's boxes, one fetch per step.
//            word 0: left min | left ref     word 1: left max | 0
//            word 2: right min | right ref   word 3: right max | 0
//   wide4  128 bytes per node: the binary tree collapsed to up to 4 children per node (largest surface area first).
//            words 2i, 2i+1: child i's min | ref, max | 0
//          n64 and wide4 refs: bit 31 set = leaf, the low bits index a count-prefixed block of the prim list
//          ([count, id0, id1, ...]); 0xFFFFFFFF = empty slot (its box is inverted, so it never hits); else a node.
//          Children are entered nearest first by box entry distance; a stack entry carries that distance and is
//          dropped when it lies beyond the closest hit.
//
// Refs are RELATIVE to the tree here; Tracer::Upload adds the tree's place in the shared buffers, so a tree switch
// on the GPU is one uniform (the root).
//
// The mirrors (TraceN32, TraceWide) run the shader's algorithm with the engine's own slab and triangle tests
// (detail::SlabTestInv, detail::TriIntersect). The GPU picture and counts are checked against them and, for n32,
// against TraverseCountedTree<true> itself.
#pragma once

#include "nosp/spatial/CountedTree.hpp"
#include "nosp/spatial/TraversalKernel.hpp"

#include <algorithm>
#include <cstdint>
#include <cstring>
#include <span>
#include <string>
#include <vector>

namespace nosp::x182 {

using nosp::spatial::CountedNode;
using nosp::spatial::CountedTree;
using nosp::spatial::Triangle;

enum class Layout : int { N32 = 0, N64 = 1, Wide4 = 2 };
inline constexpr int kLayoutCount = 3;

inline const char* LayoutName(Layout l) noexcept {
    return l == Layout::N32 ? "n32" : l == Layout::N64 ? "n64" : "wide4";
}
inline bool ParseLayout(const std::string& s, Layout& out) noexcept {
    if (s == "n32") { out = Layout::N32; return true; }
    if (s == "n64") { out = Layout::N64; return true; }
    if (s == "wide4") { out = Layout::Wide4; return true; }
    return false;
}
/// 16-byte words per node.
inline constexpr std::uint32_t WordsPerNode(Layout l) noexcept {
    return l == Layout::N32 ? 2u : l == Layout::N64 ? 4u : 8u;
}
/// Children per node of the two wide layouts.
inline constexpr std::uint32_t Fanout(Layout l) noexcept { return l == Layout::Wide4 ? 4u : 2u; }

inline constexpr std::uint32_t kLeafBit = 0x80000000u;
inline constexpr std::uint32_t kEmptyRef = 0xFFFFFFFFu;
inline constexpr std::uint32_t kN32LeafBit = 1u << 29;
inline constexpr std::uint32_t kN32CountMask = kN32LeafBit - 1u;
inline constexpr float kRayTMax = 1e30f;  // TraverseCountedTree's default tMax

/// One packed tree, refs relative to the tree.
struct PackedTree {
    Layout layout = Layout::N32;
    std::vector<std::uint32_t> words;  ///< 4 per 16-byte word: x, y, z bit patterns, then the unsigned slot
    std::vector<std::uint32_t> prims;  ///< n32: the id list; n64 and wide4: count-prefixed blocks
    std::uint32_t nodeCount = 0;       ///< nodes of this layout
    std::uint32_t root = 0;            ///< always 0
    std::uint32_t stackNeed = 0;       ///< entries the shader's stack must hold for this tree
    std::uint32_t maxLeafPrims = 0;
    [[nodiscard]] std::size_t Bytes() const noexcept { return (words.size() + prims.size()) * 4u; }
};

inline std::uint32_t FloatBits(float f) noexcept {
    std::uint32_t u;
    std::memcpy(&u, &f, 4);
    return u;
}
inline float BitsFloat(std::uint32_t u) noexcept {
    float f;
    std::memcpy(&f, &u, 4);
    return f;
}

namespace detail {

inline void PutWord(std::vector<std::uint32_t>& words, std::size_t word, const Vector3& v, std::uint32_t u) {
    words[4 * word + 0] = FloatBits(v.x);
    words[4 * word + 1] = FloatBits(v.y);
    words[4 * word + 2] = FloatBits(v.z);
    words[4 * word + 3] = u;
}

inline float HalfArea(const BoundingBox& b) noexcept {
    const float dx = b.max.x - b.min.x, dy = b.max.y - b.min.y, dz = b.max.z - b.min.z;
    return dx * dy + dy * dz + dz * dx;
}

inline bool BinaryOrLeaf(const CountedTree& t, std::string& why) {
    if (t.nodes.empty()) { why = "the tree has no nodes"; return false; }
    for (std::size_t i = 0; i < t.nodes.size(); ++i) {
        const CountedNode& n = t.nodes[i];
        if (n.childCount != 0 && n.childCount != 2) { why = "node " + std::to_string(i) + " is not binary"; return false; }
        if (n.childCount == 2 && std::size_t{ n.firstChild } + 1 >= t.nodes.size()) { why = "child out of range"; return false; }
        if (n.childCount == 0) {
            if (std::size_t{ n.firstPrim } + n.primCount > t.primIndices.size()) { why = "prim range out of bounds"; return false; }
            if (n.primCount >= kN32LeafBit) { why = "a leaf holds too many prims"; return false; }
        }
    }
    if (t.nodes.size() >= 0x7FFFFFFFu / 8u || t.primIndices.size() >= 0x3FFFFFFFu) { why = "the tree is too large"; return false; }
    return true;
}

}  // namespace detail

/// n32: one 32-byte node per CountedNode, in the tree's own order.
inline bool PackN32(const CountedTree& t, PackedTree& out, std::string& why) {
    if (!detail::BinaryOrLeaf(t, why)) return false;
    out = PackedTree{};
    out.layout = Layout::N32;
    out.nodeCount = static_cast<std::uint32_t>(t.nodes.size());
    out.words.assign(std::size_t{ out.nodeCount } * 8u, 0u);
    out.prims = t.primIndices;
    for (std::uint32_t i = 0; i < out.nodeCount; ++i) {
        const CountedNode& n = t.nodes[i];
        const bool leaf = n.childCount == 0;
        detail::PutWord(out.words, 2u * i, n.box.min, leaf ? n.firstPrim : n.firstChild);
        detail::PutWord(out.words, 2u * i + 1u, n.box.max,
                        (static_cast<std::uint32_t>(n.axis & 3u) << 30) | (leaf ? (kN32LeafBit | n.primCount) : 0u));
        if (leaf) out.maxLeafPrims = std::max(out.maxLeafPrims, n.primCount);
    }
    out.stackNeed = t.maxDepth + 2u;  // one more entry per level, as the CPU kernel's walk
    return true;
}

/// n64 (fanout 2) and wide4 (fanout 4).
inline bool PackWide(const CountedTree& t, Layout layout, PackedTree& out, std::string& why) {
    if (layout == Layout::N32) { why = "PackWide packs n64 and wide4"; return false; }
    if (!detail::BinaryOrLeaf(t, why)) return false;
    const std::uint32_t fan = Fanout(layout);
    const std::uint32_t wpn = WordsPerNode(layout);
    out = PackedTree{};
    out.layout = layout;

    struct Item { std::uint32_t src; std::uint32_t dst; };
    std::vector<Item> todo;          // binary internal node -> wide node
    std::vector<std::uint32_t> need; // per wide node: stack entries below it (filled bottom-up afterwards)
    std::vector<std::vector<std::uint32_t>> kids; // per wide node: the wide nodes it points to
    std::vector<std::uint32_t> kidCount;

    const auto leafBlock = [&](const CountedNode& n) {
        const std::uint32_t at = static_cast<std::uint32_t>(out.prims.size());
        out.prims.push_back(n.primCount);
        for (std::uint32_t k = 0; k < n.primCount; ++k) out.prims.push_back(t.primIndices[n.firstPrim + k]);
        out.maxLeafPrims = std::max(out.maxLeafPrims, n.primCount);
        return at | kLeafBit;
    };
    const auto newNode = [&]() {
        const std::uint32_t id = out.nodeCount++;
        out.words.resize(std::size_t{ out.nodeCount } * wpn * 4u, 0u);
        kids.emplace_back();
        kidCount.push_back(0);
        return id;
    };
    const Vector3 inf{ 1e30f, 1e30f, 1e30f }, ninf{ -1e30f, -1e30f, -1e30f };

    const std::uint32_t rootId = newNode();
    if (t.nodes[0].childCount == 0) {
        // A single leaf: one node whose first child is that leaf.
        detail::PutWord(out.words, 0, t.nodes[0].box.min, leafBlock(t.nodes[0]));
        detail::PutWord(out.words, 1, t.nodes[0].box.max, 0u);
        for (std::uint32_t c = 1; c < fan; ++c) {
            detail::PutWord(out.words, 2u * c, inf, kEmptyRef);
            detail::PutWord(out.words, 2u * c + 1u, ninf, 0u);
        }
        kidCount[0] = 1;
        out.stackNeed = 2;
        return true;
    }
    todo.push_back({ 0u, rootId });
    for (std::size_t q = 0; q < todo.size(); ++q) {
        const Item it = todo[q];
        const CountedNode& n = t.nodes[it.src];
        std::vector<std::uint32_t> ch{ n.firstChild, n.firstChild + 1u };
        while (ch.size() < fan) {
            // Open the internal child with the largest surface area (the first on a tie), in place.
            int best = -1;
            float bestArea = -1.0f;
            for (std::size_t k = 0; k < ch.size(); ++k) {
                const CountedNode& c = t.nodes[ch[k]];
                if (c.childCount != 2) continue;
                const float a = detail::HalfArea(c.box);
                if (a > bestArea) { bestArea = a; best = static_cast<int>(k); }
            }
            if (best < 0) break;
            const std::uint32_t open = ch[static_cast<std::size_t>(best)];
            ch[static_cast<std::size_t>(best)] = t.nodes[open].firstChild;
            ch.insert(ch.begin() + best + 1, t.nodes[open].firstChild + 1u);
        }
        kidCount[it.dst] = static_cast<std::uint32_t>(ch.size());
        for (std::uint32_t c = 0; c < fan; ++c) {
            const std::size_t w = std::size_t{ it.dst } * wpn + 2u * c;
            if (c >= ch.size()) {
                detail::PutWord(out.words, w, inf, kEmptyRef);
                detail::PutWord(out.words, w + 1u, ninf, 0u);
                continue;
            }
            const CountedNode& cn = t.nodes[ch[c]];
            std::uint32_t ref;
            if (cn.childCount == 0) {
                ref = leafBlock(cn);
            } else {
                ref = newNode();
                kids[it.dst].push_back(ref);
                todo.push_back({ ch[c], ref });
            }
            detail::PutWord(out.words, w, cn.box.min, ref);
            detail::PutWord(out.words, w + 1u, cn.box.max, 0u);
        }
    }
    // Stack entries: a node pushes all its hit children but the nearest, then the walk goes down one of them.
    need.assign(out.nodeCount, 0u);
    for (std::uint32_t i = out.nodeCount; i-- > 0;) {  // children have larger ids than their parent
        std::uint32_t below = 0;
        for (const std::uint32_t k : kids[i]) below = std::max(below, need[k]);
        need[i] = (kidCount[i] > 0 ? kidCount[i] - 1u : 0u) + below;
    }
    out.stackNeed = need[0] + 2u;
    return true;
}

inline bool Pack(const CountedTree& t, Layout layout, PackedTree& out, std::string& why) {
    return layout == Layout::N32 ? PackN32(t, out, why) : PackWide(t, layout, out, why);
}

// ---- the CPU mirrors of the shader ----------------------------------------------------------------------------

struct MirrorHit {
    float t = -1.0f;
    std::uint32_t prim = 0xFFFFFFFFu;
    std::uint32_t boxTests = 0;
    std::uint32_t triTests = 0;
};

namespace detail {

inline BoundingBox WordBox(const PackedTree& p, std::size_t wordMin) noexcept {
    BoundingBox b;
    b.min = { BitsFloat(p.words[4 * wordMin]), BitsFloat(p.words[4 * wordMin + 1]), BitsFloat(p.words[4 * wordMin + 2]) };
    b.max = { BitsFloat(p.words[4 * wordMin + 4]), BitsFloat(p.words[4 * wordMin + 5]), BitsFloat(p.words[4 * wordMin + 6]) };
    return b;
}

inline void HitTriangle(std::span<const Triangle> tris, std::uint32_t prim, const Ray& ray, MirrorHit& hit) noexcept {
    ++hit.triTests;
    const float t = nosp::spatial::detail::TriIntersect(tris[prim], ray);
    if (t >= 0.0f && t <= kRayTMax && (hit.t < 0.0f || t < hit.t)) {
        hit.t = t;
        hit.prim = prim;
    }
}

}  // namespace detail

/// The n32 shader on the CPU. \p stack must hold p.stackNeed entries.
inline MirrorHit TraceN32(const PackedTree& p, std::span<const Triangle> tris, const Ray& ray,
                          std::vector<std::uint32_t>& stack) noexcept {
    MirrorHit hit;
    const Vector3 inv{ 1.0f / ray.direction.x, 1.0f / ray.direction.y, 1.0f / ray.direction.z };
    std::uint32_t sp = 0;
    stack[sp++] = p.root;
    while (sp > 0) {
        const std::uint32_t idx = stack[--sp];
        ++hit.boxTests;
        const float nodeMax = hit.t >= 0.0f ? hit.t : kRayTMax;
        if (nosp::spatial::detail::SlabTestInv(detail::WordBox(p, 2u * std::size_t{ idx }), ray, inv, nodeMax) < 0.0f) continue;
        const std::uint32_t first = p.words[8u * std::size_t{ idx } + 3u];
        const std::uint32_t info = p.words[8u * std::size_t{ idx } + 7u];
        if ((info & kN32LeafBit) != 0u) {
            const std::uint32_t count = info & kN32CountMask;
            for (std::uint32_t k = 0; k < count; ++k) detail::HitTriangle(tris, p.prims[first + k], ray, hit);
            continue;
        }
        const std::uint32_t axis = info >> 30;
        const float d = axis == 0u ? ray.direction.x : axis == 1u ? ray.direction.y : ray.direction.z;
        const bool nearFirst = d >= 0.0f;
        stack[sp++] = nearFirst ? first + 1u : first;
        stack[sp++] = nearFirst ? first : first + 1u;
    }
    return hit;
}

/// The n64 and wide4 shader on the CPU. \p stackRef and \p stackT must hold p.stackNeed entries.
inline MirrorHit TraceWide(const PackedTree& p, std::span<const Triangle> tris, const Ray& ray,
                           std::vector<std::uint32_t>& stackRef, std::vector<float>& stackT) noexcept {
    MirrorHit hit;
    const std::uint32_t fan = Fanout(p.layout);
    const std::uint32_t wpn = WordsPerNode(p.layout);
    const Vector3 inv{ 1.0f / ray.direction.x, 1.0f / ray.direction.y, 1.0f / ray.direction.z };
    std::uint32_t sp = 0;
    std::uint32_t e = p.root;
    for (;;) {
        if ((e & kLeafBit) != 0u) {
            const std::uint32_t at = e & ~kLeafBit;
            const std::uint32_t count = p.prims[at];
            for (std::uint32_t k = 0; k < count; ++k) detail::HitTriangle(tris, p.prims[at + 1u + k], ray, hit);
        } else {
            std::uint32_t hitRef[4];
            float hitT[4];
            std::uint32_t nh = 0;
            const float nodeMax = hit.t >= 0.0f ? hit.t : kRayTMax;
            for (std::uint32_t c = 0; c < fan; ++c) {
                const std::size_t w = std::size_t{ e } * wpn + 2u * c;
                const std::uint32_t ref = p.words[4 * w + 3];
                if (ref == kEmptyRef) continue;
                ++hit.boxTests;
                const float t = nosp::spatial::detail::SlabTestInv(detail::WordBox(p, w), ray, inv, nodeMax);
                if (t < 0.0f) continue;
                std::uint32_t k = nh++;  // insertion, nearest first, the earlier child first on a tie
                while (k > 0 && hitT[k - 1] > t) {
                    hitT[k] = hitT[k - 1];
                    hitRef[k] = hitRef[k - 1];
                    --k;
                }
                hitT[k] = t;
                hitRef[k] = ref;
            }
            for (std::uint32_t k = nh; k-- > 1;) {
                stackRef[sp] = hitRef[k];
                stackT[sp++] = hitT[k];
            }
            if (nh > 0) {
                e = hitRef[0];
                continue;
            }
        }
        bool found = false;
        while (sp > 0) {
            --sp;
            if (hit.t >= 0.0f && stackT[sp] > hit.t) continue;
            e = stackRef[sp];
            found = true;
            break;
        }
        if (!found) break;
    }
    return hit;
}

/// Reusable stacks for the mirrors.
struct MirrorScratch {
    std::vector<std::uint32_t> refs;
    std::vector<float> dist;
    void Reserve(const PackedTree& p) {
        if (refs.size() < p.stackNeed) refs.resize(p.stackNeed);
        if (dist.size() < p.stackNeed) dist.resize(p.stackNeed);
    }
};

inline MirrorHit TraceMirror(const PackedTree& p, std::span<const Triangle> tris, const Ray& ray, MirrorScratch& s) noexcept {
    return p.layout == Layout::N32 ? TraceN32(p, tris, ray, s.refs) : TraceWide(p, tris, ray, s.refs, s.dist);
}

}  // namespace nosp::x182
