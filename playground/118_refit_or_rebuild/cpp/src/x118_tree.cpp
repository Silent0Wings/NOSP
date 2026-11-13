// x118_tree - the tree of idea 118 (see x118_tree.hpp). Single thread; the update functions allocate nothing once the scratch
// is reserved.

#include "x118_tree.hpp"

#include <algorithm>
#include <cstdio>
#include <stdexcept>

namespace nosp::x118 {

namespace {

constexpr std::size_t kBoxFloats = 6;  // min xyz, max xyz per group

/// Centroid of group \p g along \p axis.
inline float CentreOf(std::span<const float> gb, std::int32_t g, int axis) {
    const std::size_t base = static_cast<std::size_t>(g) * kBoxFloats;
    return 0.5f * (gb[base + static_cast<std::size_t>(axis)] + gb[base + 3 + static_cast<std::size_t>(axis)]);
}

/// Re-splits the groups ids[0..n) into the subtree of \p node, in place. Same rule as idea 100's build_tree: the longest
/// axis of the centroid box (the lowest axis on a tie), the sort key (coordinate, group id), the left child takes the first
/// n / 2 groups. A leaf takes its one group.
void AssignSubtree(Tree& t, std::span<const float> gb, std::int32_t node, std::int32_t* ids, std::size_t n) {
    const auto k = static_cast<std::size_t>(node);
    if (t.left[k] < 0) {
        t.group[k] = ids[0];
        return;
    }
    float lo[3] = { CentreOf(gb, ids[0], 0), CentreOf(gb, ids[0], 1), CentreOf(gb, ids[0], 2) };
    float hi[3] = { lo[0], lo[1], lo[2] };
    for (std::size_t i = 1; i < n; ++i) {
        for (int a = 0; a < 3; ++a) {
            const float c = CentreOf(gb, ids[i], a);
            lo[a] = std::min(lo[a], c);
            hi[a] = std::max(hi[a], c);
        }
    }
    int axis = 0;
    for (int a = 1; a < 3; ++a) {
        if (hi[a] - lo[a] > hi[axis] - lo[axis]) axis = a;
    }
    std::sort(ids, ids + n, [&](std::int32_t a, std::int32_t b) {
        const float ca = CentreOf(gb, a, axis);
        const float cb = CentreOf(gb, b, axis);
        if (ca != cb) return ca < cb;
        return a < b;
    });
    const std::size_t half = n / 2;
    AssignSubtree(t, gb, t.left[k], ids, half);
    AssignSubtree(t, gb, t.right[k], ids + half, n - half);
}

} // namespace

void LoadTree(const std::string& path, Tree& out, std::size_t& groups) {
    std::FILE* f = std::fopen(path.c_str(), "rb");
    if (f == nullptr) throw std::runtime_error("cannot open tree file " + path);
    std::int32_t n = 0;
    if (std::fread(&n, sizeof n, 1, f) != 1 || n <= 0) {
        std::fclose(f);
        throw std::runtime_error("tree file " + path + " has no node count");
    }
    const auto nn = static_cast<std::size_t>(n);
    out.left.resize(nn);
    out.right.resize(nn);
    out.group.resize(nn);
    out.box_min.resize(3 * nn);
    out.box_max.resize(3 * nn);
    const bool ok = std::fread(out.left.data(), sizeof(std::int32_t), nn, f) == nn &&
                    std::fread(out.right.data(), sizeof(std::int32_t), nn, f) == nn &&
                    std::fread(out.group.data(), sizeof(std::int32_t), nn, f) == nn &&
                    std::fread(out.box_min.data(), sizeof(float), 3 * nn, f) == 3 * nn &&
                    std::fread(out.box_max.data(), sizeof(float), 3 * nn, f) == 3 * nn;
    std::fclose(f);
    if (!ok) throw std::runtime_error("tree file " + path + " is short");
    groups = 0;
    for (std::size_t k = 0; k < nn; ++k) {
        const bool leaf = out.left[k] < 0;
        if (leaf != (out.right[k] < 0)) throw std::runtime_error("tree node " + std::to_string(k) + " has one child");
        if (leaf) {
            if (out.group[k] < 0) throw std::runtime_error("tree leaf " + std::to_string(k) + " has no group");
            ++groups;
        } else if (out.left[k] <= static_cast<std::int32_t>(k) || out.right[k] <= static_cast<std::int32_t>(k) ||
                   out.left[k] >= n || out.right[k] >= n) {
            throw std::runtime_error("tree node " + std::to_string(k) + " has a child id out of order");
        }
    }
}

void ReserveScratch(Scratch& s, std::size_t nodes, std::size_t groups) {
    s.ids.reserve(groups);
    s.stack.reserve(nodes);
    s.covered.reserve(nodes);
    s.roots.reserve(nodes);
}

void RefitAll(Tree& t, std::span<const float> group_boxes) {
    const std::size_t n = t.left.size();
    for (std::size_t k = n; k-- > 0;) {
        if (t.left[k] < 0) {
            const std::size_t base = static_cast<std::size_t>(t.group[k]) * kBoxFloats;
            for (std::size_t a = 0; a < 3; ++a) {
                t.box_min[3 * k + a] = group_boxes[base + a];
                t.box_max[3 * k + a] = group_boxes[base + 3 + a];
            }
        } else {
            const auto l = static_cast<std::size_t>(t.left[k]);
            const auto r = static_cast<std::size_t>(t.right[k]);
            for (std::size_t a = 0; a < 3; ++a) {
                t.box_min[3 * k + a] = std::min(t.box_min[3 * l + a], t.box_min[3 * r + a]);
                t.box_max[3 * k + a] = std::max(t.box_max[3 * l + a], t.box_max[3 * r + a]);
            }
        }
    }
}

double SahSum(const Tree& t) {
    double sum = 0.0;
    const std::size_t n = t.left.size();
    for (std::size_t k = 0; k < n; ++k) {
        if (t.left[k] < 0) continue;
        const double dx = std::max(0.0f, t.box_max[3 * k] - t.box_min[3 * k]);
        const double dy = std::max(0.0f, t.box_max[3 * k + 1] - t.box_min[3 * k + 1]);
        const double dz = std::max(0.0f, t.box_max[3 * k + 2] - t.box_min[3 * k + 2]);
        sum += 2.0 * (dx * dy + dy * dz + dz * dx);
    }
    return sum;
}

std::size_t RebuildSubtree(Tree& t, std::span<const float> group_boxes, std::int32_t root, Scratch& s) {
    if (t.left[static_cast<std::size_t>(root)] < 0) return 0;
    // Collect the subtree's groups and count its nodes (the walk visits every node under the root once).
    s.ids.clear();
    s.stack.clear();
    s.stack.push_back(root);
    std::size_t nodes = 0;
    while (!s.stack.empty()) {
        const auto k = static_cast<std::size_t>(s.stack.back());
        s.stack.pop_back();
        ++nodes;
        if (t.left[k] < 0) {
            s.ids.push_back(t.group[k]);
        } else {
            s.stack.push_back(t.left[k]);
            s.stack.push_back(t.right[k]);
        }
    }
    AssignSubtree(t, group_boxes, root, s.ids.data(), s.ids.size());
    return nodes;
}

void ChooseRoots(const Tree& t, std::span<const float> keep_prob, float tau, Scratch& s) {
    const std::size_t n = t.left.size();
    s.covered.assign(n, 0);
    s.roots.clear();
    for (std::size_t k = 0; k < n; ++k) {
        if (s.covered[k]) {
            if (t.left[k] >= 0) {
                s.covered[static_cast<std::size_t>(t.left[k])] = 1;
                s.covered[static_cast<std::size_t>(t.right[k])] = 1;
            }
            continue;
        }
        if (t.left[k] >= 0 && keep_prob[k] < tau) {
            s.roots.push_back(static_cast<std::int32_t>(k));
            s.covered[static_cast<std::size_t>(t.left[k])] = 1;
            s.covered[static_cast<std::size_t>(t.right[k])] = 1;
        }
    }
}

} // namespace nosp::x118
