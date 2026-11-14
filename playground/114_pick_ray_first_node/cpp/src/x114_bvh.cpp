// Idea 114: the tree file reader, the group attach, the node boxes and the closest-hit walk (plan 3.2 to 3.4). See x114_bvh.hpp.

#include "x114_bvh.hpp"

#include <algorithm>
#include <array>
#include <cmath>
#include <cstring>
#include <fstream>
#include <initializer_list>
#include <iterator>
#include <limits>
#include <string>
#include <utility>

namespace nosp::x114 {
namespace {

constexpr float kInf = std::numeric_limits<float>::infinity();
constexpr float kParallelEps = 1.0e-9f;

/// Slab test of a box against the ray. A component of d that is (almost) zero is a parallel slab: a miss when the origin lies
/// outside it. \p tEnter is the distance the ray enters the box (at least 0); the box is a hit when it is entered by \p tMax.
bool BoxEntry(Vector3 lo, Vector3 hi, Vector3 o, Vector3 d, float tMax, float& tEnter) {
    const float oc[3] = { o.x, o.y, o.z };
    const float dc[3] = { d.x, d.y, d.z };
    const float lc[3] = { lo.x, lo.y, lo.z };
    const float hc[3] = { hi.x, hi.y, hi.z };
    float t0 = 0.0f;
    float t1 = tMax;
    for (int a = 0; a < 3; ++a) {
        if (std::fabs(dc[a]) < kParallelEps) {
            if (oc[a] < lc[a] || oc[a] > hc[a]) return false;
            continue;
        }
        const float inv = 1.0f / dc[a];
        float ta = (lc[a] - oc[a]) * inv;
        float tb = (hc[a] - oc[a]) * inv;
        if (ta > tb) std::swap(ta, tb);
        t0 = std::max(t0, ta);
        t1 = std::min(t1, tb);
        if (t0 > t1) return false;
    }
    tEnter = t0;
    return true;
}

/// Moller-Trumbore. A hit must lie in front of the origin and nearer than \p tMax.
bool TriHit(const nosp::x79::Triangle& tr, Vector3 o, Vector3 d, float tMax, float& t) {
    const Vector3 e1 = Vector3Subtract(tr.v1, tr.v0);
    const Vector3 e2 = Vector3Subtract(tr.v2, tr.v0);
    const Vector3 p = Vector3CrossProduct(d, e2);
    const float det = Vector3DotProduct(e1, p);
    if (std::fabs(det) < kParallelEps) return false;
    const float inv = 1.0f / det;
    const Vector3 s = Vector3Subtract(o, tr.v0);
    const float u = Vector3DotProduct(s, p) * inv;
    if (u < 0.0f || u > 1.0f) return false;
    const Vector3 q = Vector3CrossProduct(s, e1);
    const float v = Vector3DotProduct(d, q) * inv;
    if (v < 0.0f || u + v > 1.0f) return false;
    const float tt = Vector3DotProduct(e2, q) * inv;
    if (tt < 0.0f || tt >= tMax) return false;
    t = tt;
    return true;
}

/// Tests the triangles of group \p g; returns the hit index, updating \p best when a triangle is nearer.
std::int32_t TestGroup(std::span<const nosp::x79::Triangle> tris, const Tree& tree, std::int32_t g, Vector3 o, Vector3 d,
                       float& best, std::int32_t hit, RayStats& stats) {
    const auto first = static_cast<std::size_t>(tree.offsets[static_cast<std::size_t>(g)]);
    const auto last = static_cast<std::size_t>(tree.offsets[static_cast<std::size_t>(g) + 1]);
    for (std::size_t k = first; k < last; ++k) {
        ++stats.triTests;
        const std::int32_t ti = tree.tris[k];
        float t = 0.0f;
        if (TriHit(tris[static_cast<std::size_t>(ti)], o, d, best, t)) {
            best = t;
            hit = ti;
        }
    }
    return hit;
}

/// Reads the whole file as int32 values. False with \p err when it is missing or not a whole number of values.
bool ReadInt32File(const std::string& path, std::vector<std::int32_t>& out, std::string& err) {
    std::ifstream in(path, std::ios::binary);
    if (!in) {
        err = "cannot open " + path;
        return false;
    }
    const std::vector<char> bytes((std::istreambuf_iterator<char>(in)), std::istreambuf_iterator<char>());
    if (bytes.empty() || bytes.size() % sizeof(std::int32_t) != 0) {
        err = path + " is empty or not a whole number of int32 values";
        return false;
    }
    out.resize(bytes.size() / sizeof(std::int32_t));
    std::memcpy(out.data(), bytes.data(), bytes.size());
    return true;
}

Vector3 BoxCentre(Vector3 lo, Vector3 hi) {
    return Vector3{ 0.5f * (lo.x + hi.x), 0.5f * (lo.y + hi.y), 0.5f * (lo.z + hi.z) };
}

float DistSq(Vector3 a, Vector3 b) {
    const Vector3 d = Vector3Subtract(a, b);
    return Vector3DotProduct(d, d);
}

} // namespace

bool FinishTree(std::span<const nosp::x79::Triangle> tris, Tree& t, std::string& err) {
    const std::size_t n = t.left.size();
    if (n == 0 || t.right.size() != n || t.group.size() != n) {
        err = "the tree arrays are empty or disagree in length";
        return false;
    }
    if (t.offsets.size() < 2) {
        err = "the tree has no group";
        return false;
    }
    const std::size_t groups = t.offsets.size() - 1;
    if (t.offsets.front() != 0 || static_cast<std::size_t>(t.offsets.back()) != t.tris.size()) {
        err = "the group offsets do not cover the triangle list";
        return false;
    }
    for (std::size_t g = 0; g < groups; ++g) {
        if (t.offsets[g + 1] < t.offsets[g]) {
            err = "the group offsets decrease";
            return false;
        }
    }
    for (const std::int32_t ti : t.tris) {
        if (ti < 0 || static_cast<std::size_t>(ti) >= tris.size()) {
            err = "a tree triangle index is outside the mesh";
            return false;
        }
    }

    // Depths and the stack bound: children have larger ids, so one forward pass sets every depth.
    t.depth.assign(n, 0);
    std::uint32_t maxDepth = 0;
    for (std::size_t k = 0; k < n; ++k) {
        if (t.left[k] < 0) continue;
        const auto l = static_cast<std::size_t>(t.left[k]);
        const auto r = static_cast<std::size_t>(t.right[k]);
        if (t.right[k] < 0 || l <= k || r <= k || l >= n || r >= n) {
            err = "an inner node has a child outside the tree or not after it";
            return false;
        }
        t.depth[l] = t.depth[r] = t.depth[k] + 1;
        maxDepth = std::max(maxDepth, t.depth[k] + 1);
    }
    if (maxDepth + 2 > kStackDepth) {
        err = "the tree is deeper than the walk stack (" + std::to_string(maxDepth) + " levels)";
        return false;
    }

    // Boxes bottom-up: a leaf bounds its group's triangles, an inner node bounds its two children.
    t.boxMin.assign(n, Vector3{ kInf, kInf, kInf });
    t.boxMax.assign(n, Vector3{ -kInf, -kInf, -kInf });
    t.boxCentre.assign(n, Vector3{ 0.0f, 0.0f, 0.0f });
    for (std::size_t k = n; k-- > 0;) {
        if (t.left[k] >= 0) {
            const auto l = static_cast<std::size_t>(t.left[k]);
            const auto r = static_cast<std::size_t>(t.right[k]);
            t.boxMin[k] = Vector3{ std::min(t.boxMin[l].x, t.boxMin[r].x), std::min(t.boxMin[l].y, t.boxMin[r].y),
                                   std::min(t.boxMin[l].z, t.boxMin[r].z) };
            t.boxMax[k] = Vector3{ std::max(t.boxMax[l].x, t.boxMax[r].x), std::max(t.boxMax[l].y, t.boxMax[r].y),
                                   std::max(t.boxMax[l].z, t.boxMax[r].z) };
            t.boxCentre[k] = BoxCentre(t.boxMin[k], t.boxMax[k]);
            continue;
        }
        if (t.right[k] >= 0 || t.group[k] < 0 || static_cast<std::size_t>(t.group[k]) >= groups) {
            err = "a leaf has children or a group id outside the tree";
            return false;
        }
        const auto g = static_cast<std::size_t>(t.group[k]);
        if (t.offsets[g + 1] == t.offsets[g]) {
            err = "a leaf group has no triangles";
            return false;
        }
        for (std::int32_t p = t.offsets[g]; p < t.offsets[g + 1]; ++p) {
            const nosp::x79::Triangle& tr = tris[static_cast<std::size_t>(t.tris[static_cast<std::size_t>(p)])];
            for (const Vector3 v : { tr.v0, tr.v1, tr.v2 }) {
                t.boxMin[k] = Vector3{ std::min(t.boxMin[k].x, v.x), std::min(t.boxMin[k].y, v.y), std::min(t.boxMin[k].z, v.z) };
                t.boxMax[k] = Vector3{ std::max(t.boxMax[k].x, v.x), std::max(t.boxMax[k].y, v.y), std::max(t.boxMax[k].z, v.z) };
            }
        }
        t.boxCentre[k] = BoxCentre(t.boxMin[k], t.boxMax[k]);
    }
    return true;
}

bool LoadTree(const std::string& path, Tree& out, std::string& err) {
    std::vector<std::int32_t> raw;
    if (!ReadInt32File(path, raw, err)) return false;
    std::size_t pos = 0;
    const auto take = [&raw, &pos](std::size_t count, std::vector<std::int32_t>& dst) {
        if (count > raw.size() - pos) return false;
        dst.assign(raw.begin() + static_cast<std::ptrdiff_t>(pos), raw.begin() + static_cast<std::ptrdiff_t>(pos + count));
        pos += count;
        return true;
    };
    std::vector<std::int32_t> count;
    if (!take(1, count) || count[0] < 1) {
        err = "the tree file has no node count";
        return false;
    }
    const auto n = static_cast<std::size_t>(count[0]);
    if (!take(n, out.left) || !take(n, out.right) || !take(n, out.group) || !take(1, count) || count[0] < 1 ||
        !take(static_cast<std::size_t>(count[0]), out.groupCounts) || pos != raw.size()) {
        err = "the tree file does not have the size its header says";
        return false;
    }
    for (const std::int32_t c : out.groupCounts) {
        if (c < 1) {
            err = "the tree file names a group with no triangles";
            return false;
        }
    }
    return true;
}

bool AttachGroups(std::span<const nosp::x79::Triangle> tris, const std::vector<std::uint32_t>& groupOf, std::size_t groupCount,
                  Tree& t, std::string& err) {
    if (groupCount != t.groupCounts.size()) {
        err = "the mesh has " + std::to_string(groupCount) + " groups, the tree file names " +
              std::to_string(t.groupCounts.size());
        return false;
    }
    if (groupOf.size() != tris.size()) {
        err = "the group map does not cover the triangles";
        return false;
    }
    std::vector<std::int32_t> counts(groupCount, 0);
    for (const std::uint32_t g : groupOf) {
        if (g >= groupCount) {
            err = "a triangle is in a group outside the mesh's groups";
            return false;
        }
        ++counts[g];
    }
    for (std::size_t g = 0; g < groupCount; ++g) {
        if (counts[g] != t.groupCounts[g]) {
            err = "group " + std::to_string(g) + " has " + std::to_string(counts[g]) + " triangles, the tree file names " +
                  std::to_string(t.groupCounts[g]);
            return false;
        }
    }
    // Every group id appears on exactly one leaf.
    std::vector<std::uint8_t> seen(groupCount, 0);
    for (std::size_t k = 0; k < t.group.size(); ++k) {
        if (t.group[k] < 0) continue;
        if (static_cast<std::size_t>(t.group[k]) >= groupCount || seen[static_cast<std::size_t>(t.group[k])] != 0) {
            err = "the tree's leaf group ids are not each one group once";
            return false;
        }
        seen[static_cast<std::size_t>(t.group[k])] = 1;
    }
    // Offsets, then the triangles of each group in increasing triangle index (a counting fill).
    t.offsets.assign(groupCount + 1, 0);
    for (std::size_t g = 0; g < groupCount; ++g) t.offsets[g + 1] = t.offsets[g] + counts[g];
    t.tris.assign(tris.size(), 0);
    std::vector<std::int32_t> fill(t.offsets.begin(), t.offsets.end() - 1);
    for (std::size_t ti = 0; ti < groupOf.size(); ++ti) {
        t.tris[static_cast<std::size_t>(fill[groupOf[ti]]++)] = static_cast<std::int32_t>(ti);
    }
    return FinishTree(tris, t, err);
}

bool ReadKeep(const std::string& path, std::size_t views, std::size_t nodes, std::vector<float>& out, std::string& err) {
    std::ifstream in(path, std::ios::binary);
    if (!in) {
        err = "cannot open " + path;
        return false;
    }
    const std::vector<char> bytes((std::istreambuf_iterator<char>(in)), std::istreambuf_iterator<char>());
    const std::size_t want = views * nodes * sizeof(float);
    if (views == 0 || nodes == 0 || bytes.size() != want) {
        err = path + " holds " + std::to_string(bytes.size()) + " bytes, expected " + std::to_string(want) +
              " (views x nodes float32)";
        return false;
    }
    out.resize(views * nodes);
    std::memcpy(out.data(), bytes.data(), bytes.size());
    for (const float v : out) {
        if (!std::isfinite(v)) {
            err = path + " holds a value that is not finite";
            return false;
        }
    }
    return true;
}

std::int32_t ClosestHit(std::span<const nosp::x79::Triangle> tris, const Tree& tree, Vector3 o, Vector3 d, const Policy& policy,
                        RayStats& stats, float& tHit) {
    float best = kInf;
    std::int32_t hit = -1;

    // The near-first walk. Pending nodes carry their entry distance; a pending node whose entry is beyond the best hit found
    // so far is dropped without a test. The order rule only decides which child is popped first, so every rule is exact.
    std::array<std::int32_t, kStackDepth> node{};
    std::array<float, kStackDepth> entry{};
    std::size_t sp = 0;
    float tRoot = 0.0f;
    ++stats.boxTests;
    if (BoxEntry(tree.boxMin[0], tree.boxMax[0], o, d, best, tRoot)) {
        node[sp] = 0;
        entry[sp] = tRoot;
        ++sp;
    }
    while (sp > 0) {
        --sp;
        const std::int32_t k = node[sp];
        if (entry[sp] > best) continue;
        const auto ku = static_cast<std::size_t>(k);
        if (tree.group[ku] >= 0) {
            hit = TestGroup(tris, tree, tree.group[ku], o, d, best, hit, stats);
            continue;
        }
        const auto l = static_cast<std::size_t>(tree.left[ku]);
        const auto r = static_cast<std::size_t>(tree.right[ku]);
        float tl = 0.0f;
        float tr = 0.0f;
        stats.boxTests += 2;
        const bool hitL = BoxEntry(tree.boxMin[l], tree.boxMax[l], o, d, best, tl);
        const bool hitR = BoxEntry(tree.boxMin[r], tree.boxMax[r], o, d, best, tr);
        if (hitL && hitR) {
            ++stats.bothHit;
            const bool leftNear = tl <= tr; // the ray-entry rule (the standard walk's choice)
            bool leftFirst = leftNear;
            switch (policy.kind) {
                case Policy::Kind::Bvh: break;
                case Policy::Kind::Const: leftFirst = true; break;
                case Policy::Kind::CamDist:
                    leftFirst = DistSq(policy.camera, tree.boxCentre[l]) <= DistSq(policy.camera, tree.boxCentre[r]);
                    break;
                case Policy::Kind::Order: {
                    const float pl = policy.keep[l];
                    const float pr = policy.keep[r];
                    leftFirst = pl > pr || (pl == pr && leftNear);
                    break;
                }
            }
            if (leftFirst != leftNear) ++stats.orderFlips;
            const std::size_t firstId = leftFirst ? l : r;
            const std::size_t secondId = leftFirst ? r : l;
            const float firstEntry = leftFirst ? tl : tr;
            const float secondEntry = leftFirst ? tr : tl;
            // The second child is pushed first, so the first one is popped first.
            node[sp] = static_cast<std::int32_t>(secondId);
            entry[sp] = secondEntry;
            ++sp;
            node[sp] = static_cast<std::int32_t>(firstId);
            entry[sp] = firstEntry;
            ++sp;
        } else if (hitL) {
            node[sp] = static_cast<std::int32_t>(l);
            entry[sp] = tl;
            ++sp;
        } else if (hitR) {
            node[sp] = static_cast<std::int32_t>(r);
            entry[sp] = tr;
            ++sp;
        }
    }
    tHit = best;
    return hit;
}

} // namespace nosp::x114
