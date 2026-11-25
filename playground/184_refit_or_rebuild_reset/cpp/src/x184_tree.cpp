// x184_tree - the tree of idea 184 (see x184_tree.hpp). Single thread; the update functions allocate nothing once the scratch
// is reserved.

#include "x184_tree.hpp"

#include <algorithm>
#include <cstdio>
#include <stdexcept>

namespace nosp::x184 {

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

void LoadMlp(const std::string& path, Mlp& out) {
    std::FILE* f = std::fopen(path.c_str(), "rb");
    if (f == nullptr) throw std::runtime_error("cannot open weights file " + path);
    std::int32_t head[3] = { 0, 0, 0 };
    if (std::fread(head, sizeof(std::int32_t), 3, f) != 3) {
        std::fclose(f);
        throw std::runtime_error("weights file " + path + " has no header");
    }
    if (head[0] != static_cast<std::int32_t>(Mlp::kIn) || head[1] != static_cast<std::int32_t>(Mlp::kHidden) || head[2] != 1) {
        std::fclose(f);
        throw std::runtime_error("weights file " + path + " is not a (7, 8, 1) network");
    }
    const bool ok = std::fread(out.w1, sizeof(float), Mlp::kHidden * Mlp::kIn, f) == Mlp::kHidden * Mlp::kIn &&
                    std::fread(out.b1, sizeof(float), Mlp::kHidden, f) == Mlp::kHidden &&
                    std::fread(out.w2, sizeof(float), Mlp::kHidden, f) == Mlp::kHidden &&
                    std::fread(&out.b2, sizeof(float), 1, f) == 1;
    std::fclose(f);
    if (!ok) throw std::runtime_error("weights file " + path + " is short");
}

float MlpForward(const Mlp& m, const float* x) {
    float out = m.b2;
    for (std::size_t j = 0; j < Mlp::kHidden; ++j) {
        float h = m.b1[j];
        const float* row = m.w1 + j * Mlp::kIn;
        for (std::size_t i = 0; i < Mlp::kIn; ++i) h += row[i] * x[i];
        if (h > 0.0f) out += m.w2[j] * h;
    }
    return out;
}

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
    if (!ok) {
        std::fclose(f);
        throw std::runtime_error("tree file " + path + " is short");
    }
    groups = 0;
    for (std::size_t k = 0; k < nn; ++k) {
        const bool leaf = out.left[k] < 0;
        if (leaf != (out.right[k] < 0)) {
            std::fclose(f);
            throw std::runtime_error("tree node " + std::to_string(k) + " has one child");
        }
        if (leaf) {
            if (out.group[k] < 0) {
                std::fclose(f);
                throw std::runtime_error("tree leaf " + std::to_string(k) + " has no group");
            }
            ++groups;
        } else if (out.left[k] <= static_cast<std::int32_t>(k) || out.right[k] <= static_cast<std::int32_t>(k) ||
                   out.left[k] >= n || out.right[k] >= n) {
            std::fclose(f);
            throw std::runtime_error("tree node " + std::to_string(k) + " has a child id out of order");
        }
    }
    out.group_tri.resize(groups);
    const bool tri_ok = std::fread(out.group_tri.data(), sizeof(std::int32_t), groups, f) == groups;
    std::fclose(f);
    if (!tri_ok) throw std::runtime_error("tree file " + path + " has no triangle count per group");
    for (const std::int32_t v : out.group_tri) {
        if (v < 0) throw std::runtime_error("tree file " + path + " has a negative triangle count");
    }
    out.tri.assign(nn, 0);
}

Shape MakeShape(const Tree& t, std::int32_t max_root_depth) {
    if (max_root_depth < 0) throw std::invalid_argument("the candidate depth cap must not be negative");
    const std::size_t n = t.left.size();
    std::vector<std::int32_t> depth(n, 0);
    std::vector<std::int32_t> parent_node(n, -1);
    for (std::size_t k = 0; k < n; ++k) {
        if (t.left[k] >= 0) {
            const auto l = static_cast<std::size_t>(t.left[k]);
            const auto r = static_cast<std::size_t>(t.right[k]);
            depth[l] = depth[k] + 1;
            depth[r] = depth[k] + 1;
            parent_node[l] = static_cast<std::int32_t>(k);
            parent_node[r] = static_cast<std::int32_t>(k);
        }
    }
    Shape s;
    for (std::size_t k = 0; k < n; ++k) s.max_depth = std::max(s.max_depth, depth[k]);
    std::vector<std::int32_t> cand_index(n, -1);
    for (std::size_t k = 0; k < n; ++k) {
        if (t.left[k] >= 0 && depth[k] <= max_root_depth) {
            cand_index[k] = static_cast<std::int32_t>(s.cand.size());
            s.cand.push_back(static_cast<std::int32_t>(k));
        }
    }
    const double scale = static_cast<double>(std::max(s.max_depth, 1));
    for (const std::int32_t k : s.cand) {
        const std::int32_t p = parent_node[static_cast<std::size_t>(k)];
        // A candidate's parent is shallower, hence a candidate too (depth at most the cap), except for the root.
        s.parent.push_back(p >= 0 ? cand_index[static_cast<std::size_t>(p)] : -1);
        s.depth_norm.push_back(static_cast<double>(depth[static_cast<std::size_t>(k)]) / scale);
    }
    double total = 0.0;
    for (const std::int32_t v : t.group_tri) total += static_cast<double>(v);
    const double mean = t.group_tri.empty() ? 0.0 : total / static_cast<double>(t.group_tri.size());
    s.mean_group_tri = std::max(mean, 1.0);
    return s;
}

void ReserveScratch(Scratch& s, std::size_t nodes, std::size_t groups) {
    s.ids.reserve(groups);
    s.stack.reserve(nodes);
    s.nodes.reserve(nodes);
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

void SumTriangles(Tree& t) {
    const std::size_t n = t.left.size();
    for (std::size_t k = n; k-- > 0;) {
        if (t.left[k] < 0) {
            t.tri[k] = t.group_tri[static_cast<std::size_t>(t.group[k])];
        } else {
            t.tri[k] = t.tri[static_cast<std::size_t>(t.left[k])] + t.tri[static_cast<std::size_t>(t.right[k])];
        }
    }
}

void RefreshTriangles(Tree& t, std::int32_t root, Scratch& s) {
    // Preorder collection: a parent precedes its children, so walking the list backwards visits children first.
    s.nodes.clear();
    s.stack.clear();
    s.stack.push_back(root);
    while (!s.stack.empty()) {
        const auto k = static_cast<std::size_t>(s.stack.back());
        s.stack.pop_back();
        s.nodes.push_back(static_cast<std::int32_t>(k));
        if (t.left[k] >= 0) {
            s.stack.push_back(t.left[k]);
            s.stack.push_back(t.right[k]);
        }
    }
    for (std::size_t i = s.nodes.size(); i-- > 0;) {
        const auto k = static_cast<std::size_t>(s.nodes[i]);
        if (t.left[k] < 0) {
            t.tri[k] = t.group_tri[static_cast<std::size_t>(t.group[k])];
        } else {
            t.tri[k] = t.tri[static_cast<std::size_t>(t.left[k])] + t.tri[static_cast<std::size_t>(t.right[k])];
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

void ChooseRoots(const Shape& shape, std::span<const float> keep, float tau, Scratch& s) {
    // Candidates come in ascending node id, so a parent candidate is decided before its children.
    const std::size_t c_count = shape.cand.size();
    s.covered.assign(c_count, 0);
    s.roots.clear();
    for (std::size_t c = 0; c < c_count; ++c) {
        const std::int32_t p = shape.parent[c];
        if (p >= 0 && s.covered[static_cast<std::size_t>(p)]) {
            s.covered[c] = 1;  // under a chosen root (directly, or through a covered ancestor)
            continue;
        }
        if (keep[c] < tau) {
            s.roots.push_back(shape.cand[c]);
            s.covered[c] = 1;
        }
    }
}

} // namespace nosp::x184
