// Idea 181: the counted closest-hit walk and the camera. One walk for every tree of the step (B1, B2, region trees,
// ablations), so the counts compare trees and nothing else.
//
// Counted: one box test for the root, two box tests per interior node entered (both children are tested), one
// triangle test per id of every leaf entered. A node popped from the stack whose entry distance is not nearer than
// the best hit is dropped without a test (a compare, as a GPU walk does it).
// Child order when both children are hit:
//   kNearestFirst  the child whose box is entered first (the usual walk)
//   kStoredFirst   child 0 always (the region trees store the nearer child first; no per-node decision)
#pragma once

#include "x181_builder.hpp"

namespace nosp::x181 {

struct Ray {
    V3 o, d;
};

struct Hit {
    float t = kFar;
    std::uint32_t tri = kNoTri;
};

struct Counts {
    std::uint64_t box = 0, tri = 0;
};

/// kDirFirst: the child whose box centre is nearer along a given direction first. On any tree this walks exactly as
/// kStoredFirst walks ReorderNearFirst(tree, dir), without the copy.
enum class Order { kNearestFirst, kStoredFirst, kDirFirst };

/// The shared triangle buffer in the form the triangle test reads: a vertex and two edges per triangle.
struct TriBuffer {
    std::vector<V3> v0, e1, e2;
    explicit TriBuffer(const Mesh& m) {
        const std::size_t n = m.TriCount();
        v0.resize(n); e1.resize(n); e2.resize(n);
        for (std::size_t t = 0; t < n; ++t) {
            v0[t] = m.Vert(t, 0);
            e1[t] = m.Vert(t, 1) - v0[t];
            e2[t] = m.Vert(t, 2) - v0[t];
        }
    }
};

inline float Reciprocal(float d) noexcept {
    if (d != 0.0f) return 1.0f / d;
    return std::signbit(d) ? -kFar : kFar;
}

inline bool Slab(const Node& n, V3 o, V3 inv, float tBest, float& tEnter) noexcept {
    const float x0 = (n.lo.x - o.x) * inv.x, x1 = (n.hi.x - o.x) * inv.x;
    const float y0 = (n.lo.y - o.y) * inv.y, y1 = (n.hi.y - o.y) * inv.y;
    const float z0 = (n.lo.z - o.z) * inv.z, z1 = (n.hi.z - o.z) * inv.z;
    const float enter = std::max(std::max(std::min(x0, x1), std::min(y0, y1)), std::max(std::min(z0, z1), 0.0f));
    const float leave = std::min(std::min(std::max(x0, x1), std::max(y0, y1)), std::min(std::max(z0, z1), tBest));
    tEnter = enter;
    return enter <= leave;
}

/// Moeller-Trumbore, both faces, t in (0, tMax).
inline bool TriHit(const TriBuffer& tb, std::uint32_t k, const Ray& r, float tMax, float& t) noexcept {
    const V3 e1 = tb.e1[k], e2 = tb.e2[k];
    const V3 h = Cross(r.d, e2);
    const float det = Dot(e1, h);
    if (det == 0.0f) return false;
    const float f = 1.0f / det;
    const V3 s = r.o - tb.v0[k];
    const float u = f * Dot(s, h);
    if (!(u >= 0.0f && u <= 1.0f)) return false;
    const V3 q = Cross(s, e1);
    const float v = f * Dot(r.d, q);
    if (!(v >= 0.0f && u + v <= 1.0f)) return false;
    const float tt = f * Dot(e2, q);
    if (!(tt > 0.0f && tt < tMax)) return false;
    t = tt;
    return true;
}

/// Closest hit of the ray in the tree. `counts` may be null (uncounted walk, used for the seen set).
/// `enteredRoot`, when given, is set to whether the ray hits the root box.
inline Hit Trace(const Tree& tree, const TriBuffer& tb, const Ray& ray, Order order, Counts* counts,
                 bool* enteredRoot = nullptr, V3 nearDir = V3{}) noexcept {
    Hit hit;
    if (enteredRoot) *enteredRoot = false;
    if (tree.nodes.empty()) return hit;
    const V3 inv{Reciprocal(ray.d.x), Reciprocal(ray.d.y), Reciprocal(ray.d.z)};
    std::uint64_t box = 1, tri = 0;
    float tEnter = 0.0f;
    if (Slab(tree.nodes[0], ray.o, inv, hit.t, tEnter)) {
        if (enteredRoot) *enteredRoot = true;
        struct Entry { std::uint32_t node; float t; };
        Entry stack[128];
        int sp = 0;
        std::uint32_t cur = 0;
        for (;;) {
            const Node& n = tree.nodes[cur];
            bool descend = false;
            if (n.IsLeaf()) {
                tri += n.count;
                for (std::uint32_t k = 0; k < n.count; ++k) {
                    const std::uint32_t id = tree.ids[n.left + k];
                    float t = 0.0f;
                    if (TriHit(tb, id, ray, hit.t, t)) { hit.t = t; hit.tri = id; }
                }
            } else {
                box += 2;
                float t0 = 0.0f, t1 = 0.0f;
                const bool h0 = Slab(tree.nodes[n.left], ray.o, inv, hit.t, t0);
                const bool h1 = Slab(tree.nodes[n.left + 1], ray.o, inv, hit.t, t1);
                if (h0 && h1) {
                    bool zeroFirst = true;
                    if (order == Order::kNearestFirst) zeroFirst = t0 <= t1;
                    else if (order == Order::kDirFirst) {
                        const Node& c0 = tree.nodes[n.left];
                        const Node& c1 = tree.nodes[n.left + 1];
                        zeroFirst = !(Dot((c0.lo + c0.hi) * 0.5f - (c1.lo + c1.hi) * 0.5f, nearDir) < 0.0f);
                    }
                    if (sp < 127) stack[sp++] = zeroFirst ? Entry{n.left + 1, t1} : Entry{n.left, t0};
                    cur = zeroFirst ? n.left : n.left + 1;
                    descend = true;
                } else if (h0) { cur = n.left; descend = true; }
                else if (h1) { cur = n.left + 1; descend = true; }
            }
            if (descend) continue;
            bool popped = false;
            while (sp > 0) {
                const Entry e = stack[--sp];
                if (e.t < hit.t) { cur = e.node; popped = true; break; }
            }
            if (!popped) break;
        }
    }
    if (counts) { counts->box += box; counts->tri += tri; }
    return hit;
}

/// Brute force over a triangle list: the reference of the self-check.
inline Hit TraceBrute(const TriBuffer& tb, const std::vector<std::uint32_t>& triangles, const Ray& ray) noexcept {
    Hit hit;
    for (std::uint32_t id : triangles) {
        float t = 0.0f;
        if (TriHit(tb, id, ray, hit.t, t)) { hit.t = t; hit.tri = id; }
    }
    return hit;
}

/// A pinhole camera looking at `target` from `eye`, square picture, vertical field of view fovDeg.
struct Camera {
    V3 eye, forward, right, up;
    float tanHalf = 0.0f;
    Camera(V3 eyePos, V3 target, float fovDeg) : eye(eyePos) {
        forward = Normalize(target - eyePos);
        const V3 world = std::fabs(forward.y) > 0.99f ? V3{1.0f, 0.0f, 0.0f} : V3{0.0f, 1.0f, 0.0f};
        right = Normalize(Cross(forward, world));
        up = Cross(right, forward);
        tanHalf = std::tan(fovDeg * 0.5f * 3.14159265358979f / 180.0f);
    }
    Ray Pixel(int x, int y, int res) const noexcept {
        const float u = ((static_cast<float>(x) + 0.5f) / static_cast<float>(res) * 2.0f - 1.0f) * tanHalf;
        const float v = (1.0f - (static_cast<float>(y) + 0.5f) / static_cast<float>(res) * 2.0f) * tanHalf;
        return {eye, Normalize(forward + right * u + up * v)};
    }
};

/// Two hits show the same thing: both miss, or both hit at the same distance (cut triangles and shared edges may
/// report another id for the same surface point).
inline bool SamePixel(const Hit& a, const Hit& b) noexcept {
    const bool ha = a.tri != kNoTri, hb = b.tri != kNoTri;
    if (ha != hb) return false;
    if (!ha) return true;
    return std::fabs(a.t - b.t) <= 1.0e-4f * std::max(a.t, b.t);
}

} // namespace nosp::x181
