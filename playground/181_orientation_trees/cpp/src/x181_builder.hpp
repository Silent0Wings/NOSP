// Idea 181: the tree builder. One code path builds every tree of the idea: the region trees (direction-aware cost,
// seen triangles only), baseline B2 (plain cost, whole mesh) and both ablations, so builder quality is equal.
//
// A binary box tree. At every node two kinds of split are costed and the cheaper is kept:
//   object split   triangles are sorted into two groups by the centre of their box (binned);
//   spatial split  a plane cuts the node; a triangle that straddles it is CUT: each side keeps the exact box of its
//                  piece (the triangle clipped to the piece's box), and the triangle is listed on both sides.
//                  A straddler is left uncut on one side when that is cheaper (Stich et al. 2009, "unsplitting").
// Cost of a split = ct + ci * (A(left) * N(left) + A(right) * N(right)) / A(node), where A is WeightedArea with the
// tree's axis weights: (1, 1, 1) is the plain surface-area rule, the mean |d| of a region's rays is the
// direction-aware rule (the box area as seen from the region). A node becomes a leaf when no split is cheaper than
// ci * N. Cuts are limited to `refSlack` * triangle count extra entries per tree.
//
// Layout: 32-byte nodes; the two children of a node are adjacent (left, left + 1); with `nearFirst` the child nearer
// to the region's camera is stored first, so a tracer may walk child 0 first without a per-node sign test.
// Leaves index a per-tree id list into the SHARED triangle buffer (ids repeat where a triangle was cut).
#pragma once

#include "x181_math.hpp"

namespace nosp::x181 {

struct Node {
    V3 lo;
    std::uint32_t left = 0;   ///< interior: index of child 0 (child 1 is left + 1); leaf: first entry in Tree::ids
    V3 hi;
    std::uint32_t count = 0;  ///< leaf: number of ids (> 0); interior: 0
    bool IsLeaf() const noexcept { return count > 0; }
};
static_assert(sizeof(Node) == 32, "the node is 32 bytes");

struct Tree {
    std::vector<Node> nodes;          ///< node 0 is the root; empty when the tree holds no triangle
    std::vector<std::uint32_t> ids;   ///< triangle ids of the leaves, into the shared triangle buffer
    std::uint32_t cutEntries = 0;     ///< ids.size() minus the number of distinct triangles
    std::uint32_t spatialSplits = 0;  ///< nodes split by a plane with at least one triangle cut
    std::uint32_t depth = 0;
};

struct BuildOptions {
    V3 weights{1.0f, 1.0f, 1.0f};  ///< axis weights of the cost rule (see WeightedArea)
    bool cutting = true;           ///< try spatial splits
    int bins = 32;
    float ct = 1.0f;               ///< cost of one traversal step (two box tests)
    float ci = 1.0f;               ///< cost of one triangle test
    float overlapAlpha = 1.0e-5f;  ///< spatial splits are tried when the object split's children overlap by more than this share of the root
    float refSlack = 0.5f;         ///< extra id entries allowed for cuts, as a share of the triangle count
    int hardLeaf = 32;             ///< a node above this size is split by the middle when no costed split exists
    bool nearFirst = false;        ///< store the child nearer along nearDir first
    V3 nearDir{0.0f, 0.0f, 1.0f};  ///< the region's direction (from the mesh centre towards the camera)
};

namespace detail {

struct Ref {
    Box box;
    std::uint32_t tri = 0;
};

struct Poly {
    V3 v[12];
    int n = 0;
};

/// Keeps the part of the polygon with coordinate[axis] <= pos (keepLow) or >= pos. Points made on the plane get the
/// plane's coordinate exactly.
inline void ClipPoly(const Poly& in, int axis, float pos, bool keepLow, Poly& out) noexcept {
    out.n = 0;
    for (int k = 0; k < in.n; ++k) {
        const V3 a = in.v[k];
        const V3 b = in.v[k + 1 == in.n ? 0 : k + 1];
        const bool ina = keepLow ? a[axis] <= pos : a[axis] >= pos;
        const bool inb = keepLow ? b[axis] <= pos : b[axis] >= pos;
        if (ina && out.n < 12) out.v[out.n++] = a;
        if (ina != inb && out.n < 12) {
            V3 c = a + (b - a) * ((pos - a[axis]) / (b[axis] - a[axis]));
            c[axis] = pos;
            out.v[out.n++] = c;
        }
    }
}

/// The triangle clipped to a box: the exact piece a cut entry stands for.
inline Poly TriInBox(const Mesh& m, std::uint32_t tri, const Box& box) noexcept {
    Poly p, q;
    p.n = 3;
    for (int k = 0; k < 3; ++k) p.v[k] = m.Vert(tri, k);
    for (int a = 0; a < 3 && p.n > 0; ++a) {
        ClipPoly(p, a, box.lo[a], false, q);
        ClipPoly(q, a, box.hi[a], true, p);
    }
    return p;
}

/// The box of a polygon, widened by two float steps (cut points carry rounding error) and kept inside `limit`.
inline Box PolyBox(const Poly& p, const Box& limit) noexcept {
    Box b;
    for (int k = 0; k < p.n; ++k) b.Grow(p.v[k]);
    if (!b.Valid()) return b;
    for (int a = 0; a < 3; ++a) {
        b.lo[a] = std::nextafter(std::nextafter(b.lo[a], -kFar), -kFar);
        b.hi[a] = std::nextafter(std::nextafter(b.hi[a], kFar), kFar);
    }
    return Intersect(b, limit);
}

struct Split {
    float cost = std::numeric_limits<float>::infinity();
    int axis = -1;
    float pos = 0.0f;   ///< spatial: the plane
    int bin = -1;       ///< object: the last bin of the left side
    Box left, right;
    int nLeft = 0, nRight = 0;
    bool Found() const noexcept { return axis >= 0; }
};

class Builder {
public:
    Builder(const Mesh& mesh, const BuildOptions& options) : m_(mesh), o_(options) {}

    Tree Run(const std::vector<std::uint32_t>& triangles) {
        Tree t;
        if (triangles.empty()) return t;
        std::vector<Ref> refs;
        refs.reserve(triangles.size());
        for (std::uint32_t tri : triangles) {
            Ref r;
            r.tri = tri;
            for (int k = 0; k < 3; ++k) r.box.Grow(m_.Vert(tri, k));
            refs.push_back(r);
        }
        budget_ = o_.cutting ? static_cast<long long>(o_.refSlack * static_cast<float>(triangles.size())) : 0;
        Box root;
        for (const Ref& r : refs) root.Grow(r.box);
        rootArea_ = WeightedArea(root, o_.weights);
        t.nodes.resize(1);
        tree_ = &t;
        Subdivide(0, std::move(refs), 1);
        t.cutEntries = static_cast<std::uint32_t>(t.ids.size() - triangles.size());
        t.nodes.shrink_to_fit();
        t.ids.shrink_to_fit();
        return t;
    }

private:
    const Mesh& m_;
    BuildOptions o_;
    Tree* tree_ = nullptr;
    long long budget_ = 0;
    float rootArea_ = 0.0f;

    float Area(const Box& b) const noexcept { return WeightedArea(b, o_.weights); }

    void MakeLeaf(std::uint32_t nodeIdx, const std::vector<Ref>& refs) {
        Node& n = tree_->nodes[nodeIdx];
        n.left = static_cast<std::uint32_t>(tree_->ids.size());
        n.count = static_cast<std::uint32_t>(refs.size());
        for (const Ref& r : refs) tree_->ids.push_back(r.tri);
    }

    Split BestObjectSplit(const std::vector<Ref>& refs, float nodeArea) const {
        Split best;
        Box cb;
        for (const Ref& r : refs) cb.Grow(r.box.Center());
        const int B = o_.bins;
        std::vector<Box> bb(static_cast<std::size_t>(B)), rightAcc(static_cast<std::size_t>(B));
        std::vector<int> cnt(static_cast<std::size_t>(B));
        for (int a = 0; a < 3; ++a) {
            const float ext = cb.hi[a] - cb.lo[a];
            if (!(ext > 0.0f)) continue;
            std::fill(bb.begin(), bb.end(), Box{});
            std::fill(cnt.begin(), cnt.end(), 0);
            const float scale = static_cast<float>(B) / ext;
            for (const Ref& r : refs) {
                const int b = std::clamp(static_cast<int>((r.box.Center()[a] - cb.lo[a]) * scale), 0, B - 1);
                bb[static_cast<std::size_t>(b)].Grow(r.box);
                ++cnt[static_cast<std::size_t>(b)];
            }
            Box acc;
            for (int i = B - 1; i >= 1; --i) {
                acc.Grow(bb[static_cast<std::size_t>(i)]);
                rightAcc[static_cast<std::size_t>(i)] = acc;
            }
            Box left;
            int nl = 0;
            for (int i = 0; i + 1 < B; ++i) {
                left.Grow(bb[static_cast<std::size_t>(i)]);
                nl += cnt[static_cast<std::size_t>(i)];
                const int nr = static_cast<int>(refs.size()) - nl;
                if (nl == 0 || nr == 0) continue;
                const Box& right = rightAcc[static_cast<std::size_t>(i + 1)];
                const float c = o_.ct + o_.ci * (Area(left) * static_cast<float>(nl) + Area(right) * static_cast<float>(nr)) / nodeArea;
                if (c < best.cost) {
                    best.cost = c; best.axis = a; best.bin = i; best.left = left; best.right = right;
                    best.nLeft = nl; best.nRight = nr;
                    best.pos = cb.lo[a] + ext * static_cast<float>(i + 1) / static_cast<float>(B);
                }
            }
        }
        return best;
    }

    Split BestSpatialSplit(const std::vector<Ref>& refs, const Box& nb, float nodeArea) const {
        Split best;
        const int B = o_.bins;
        const int n = static_cast<int>(refs.size());
        std::vector<Box> sb(static_cast<std::size_t>(B)), rightAcc(static_cast<std::size_t>(B));
        std::vector<int> in(static_cast<std::size_t>(B)), out(static_cast<std::size_t>(B));
        for (int a = 0; a < 3; ++a) {
            const float ext = nb.hi[a] - nb.lo[a];
            if (!(ext > 0.0f)) continue;
            std::fill(sb.begin(), sb.end(), Box{});
            std::fill(in.begin(), in.end(), 0);
            std::fill(out.begin(), out.end(), 0);
            const float scale = static_cast<float>(B) / ext;
            auto plane = [&](int j) { return nb.lo[a] + ext * static_cast<float>(j) / static_cast<float>(B); };
            for (const Ref& r : refs) {
                int b1 = std::clamp(static_cast<int>((r.box.lo[a] - nb.lo[a]) * scale), 0, B - 1);
                int b2 = std::clamp(static_cast<int>((r.box.hi[a] - nb.lo[a]) * scale), 0, B - 1);
                // The bins are decided by the planes themselves, so the partition below agrees with the counts.
                while (b1 > 0 && r.box.lo[a] < plane(b1)) --b1;
                while (b1 + 1 < B && r.box.lo[a] >= plane(b1 + 1)) ++b1;
                b2 = std::max(b2, b1);
                while (b2 > b1 && r.box.hi[a] <= plane(b2)) --b2;
                while (b2 + 1 < B && r.box.hi[a] > plane(b2 + 1)) ++b2;
                ++in[static_cast<std::size_t>(b1)];
                ++out[static_cast<std::size_t>(b2)];
                if (b1 == b2) {
                    sb[static_cast<std::size_t>(b1)].Grow(r.box);
                    continue;
                }
                Poly rest = TriInBox(m_, r.tri, r.box), low, high;
                for (int j = b1; j <= b2 && rest.n > 0; ++j) {
                    if (j == b2) {
                        Box pb = PolyBox(rest, r.box);
                        if (pb.Valid()) sb[static_cast<std::size_t>(j)].Grow(pb);
                        break;
                    }
                    const float pos = plane(j + 1);
                    ClipPoly(rest, a, pos, true, low);
                    ClipPoly(rest, a, pos, false, high);
                    Box pb = PolyBox(low, r.box);
                    if (pb.Valid()) sb[static_cast<std::size_t>(j)].Grow(pb);
                    rest = high;
                }
            }
            Box acc;
            for (int i = B - 1; i >= 1; --i) {
                acc.Grow(sb[static_cast<std::size_t>(i)]);
                rightAcc[static_cast<std::size_t>(i)] = acc;
            }
            Box left;
            int nl = 0, nr = n;
            for (int i = 0; i + 1 < B; ++i) {
                left.Grow(sb[static_cast<std::size_t>(i)]);
                nl += in[static_cast<std::size_t>(i)];
                nr -= out[static_cast<std::size_t>(i)];
                if (nl == 0 || nr == 0) continue;
                if (nl == n || nr == n) continue;                // nothing separated
                if (static_cast<long long>(nl) + nr - n > budget_) continue;
                const Box& right = rightAcc[static_cast<std::size_t>(i + 1)];
                const float c = o_.ct + o_.ci * (Area(left) * static_cast<float>(nl) + Area(right) * static_cast<float>(nr)) / nodeArea;
                if (c < best.cost) {
                    best.cost = c; best.axis = a; best.bin = i; best.pos = plane(i + 1);
                    best.left = left; best.right = right; best.nLeft = nl; best.nRight = nr;
                }
            }
        }
        return best;
    }

    /// Partitions by the plane; cuts straddlers (or leaves one whole on the cheaper side). Returns false when a side
    /// would be empty, and then leaves `refs` untouched.
    bool PartitionSpatial(std::vector<Ref>& refs, const Split& s, std::vector<Ref>& left, std::vector<Ref>& right,
                          bool& cutAny) {
        const int a = s.axis;
        std::vector<Ref> l, r, straddle;
        Box lb, rb;
        for (const Ref& ref : refs) {
            // Same sides as the binned counts: an entry lying flat ON the plane was counted on the right.
            if (ref.box.lo[a] >= s.pos) { r.push_back(ref); rb.Grow(ref.box); }
            else if (ref.box.hi[a] <= s.pos) { l.push_back(ref); lb.Grow(ref.box); }
            else straddle.push_back(ref);
        }
        // Start from the costed boxes so the unsplit test sees the whole children.
        lb.Grow(s.left);
        rb.Grow(s.right);
        long long nl = static_cast<long long>(l.size() + straddle.size());
        long long nr = static_cast<long long>(r.size() + straddle.size());
        long long budget = budget_;
        cutAny = false;
        for (const Ref& ref : straddle) {
            Poly whole = TriInBox(m_, ref.tri, ref.box), low, high;
            ClipPoly(whole, a, s.pos, true, low);
            ClipPoly(whole, a, s.pos, false, high);
            Box lowBox = PolyBox(low, ref.box), highBox = PolyBox(high, ref.box);
            if (lowBox.Valid()) lowBox.hi[a] = std::min(lowBox.hi[a], s.pos);
            if (highBox.Valid()) highBox.lo[a] = std::max(highBox.lo[a], s.pos);
            const bool lowOk = low.n >= 3 && lowBox.Valid(), highOk = high.n >= 3 && highBox.Valid();
            Box lWhole = lb, rWhole = rb;
            lWhole.Grow(ref.box);
            rWhole.Grow(ref.box);
            const float cSplit = Area(lb) * static_cast<float>(nl) + Area(rb) * static_cast<float>(nr);
            const float cLeft = Area(lWhole) * static_cast<float>(nl) + Area(rb) * static_cast<float>(nr - 1);
            const float cRight = Area(lb) * static_cast<float>(nl - 1) + Area(rWhole) * static_cast<float>(nr);
            int choice = 0;  // 0 cut, 1 whole on the left, 2 whole on the right
            if (!lowOk && !highOk) choice = cLeft <= cRight ? 1 : 2;
            else if (!highOk) choice = 1;
            else if (!lowOk) choice = 2;
            else if (budget <= 0) choice = cLeft <= cRight ? 1 : 2;
            else if (cLeft < cSplit && cLeft <= cRight && nr > 1) choice = 1;
            else if (cRight < cSplit && nl > 1) choice = 2;
            if (choice == 1) { l.push_back(ref); lb = lWhole; --nr; }
            else if (choice == 2) { r.push_back(ref); rb = rWhole; --nl; }
            else {
                l.push_back({lowBox, ref.tri});
                r.push_back({highBox, ref.tri});
                lb.Grow(lowBox);
                rb.Grow(highBox);
                --budget;
                cutAny = true;
            }
        }
        if (l.empty() || r.empty() || l.size() == refs.size() || r.size() == refs.size()) return false;
        budget_ = budget;
        left = std::move(l);
        right = std::move(r);
        return true;
    }

    static bool PartitionObject(const std::vector<Ref>& refs, const Split& s, int bins, std::vector<Ref>& left,
                                std::vector<Ref>& right) {
        Box cb;
        for (const Ref& r : refs) cb.Grow(r.box.Center());
        const int a = s.axis;
        const float ext = cb.hi[a] - cb.lo[a];
        const float scale = static_cast<float>(bins) / ext;
        for (const Ref& r : refs) {
            const int b = std::clamp(static_cast<int>((r.box.Center()[a] - cb.lo[a]) * scale), 0, bins - 1);
            (b <= s.bin ? left : right).push_back(r);
        }
        return !left.empty() && !right.empty();
    }

    void Subdivide(std::uint32_t nodeIdx, std::vector<Ref> refs, std::uint32_t depth) {
        Box nb;
        for (const Ref& r : refs) nb.Grow(r.box);
        tree_->nodes[nodeIdx].lo = nb.lo;
        tree_->nodes[nodeIdx].hi = nb.hi;
        tree_->depth = std::max(tree_->depth, depth);
        const int n = static_cast<int>(refs.size());
        const float nodeArea = Area(nb);
        if (n <= 1 || depth >= 96) { MakeLeaf(nodeIdx, refs); return; }

        std::vector<Ref> left, right;
        bool split = false, usedCut = false;
        if (nodeArea > 0.0f) {
            const float leafCost = o_.ci * static_cast<float>(n);
            const Split object = BestObjectSplit(refs, nodeArea);
            Split spatial;
            if (o_.cutting && budget_ > 0) {
                const float overlap = object.Found() ? Area(Intersect(object.left, object.right)) : rootArea_;
                if (!object.Found() || overlap > o_.overlapAlpha * rootArea_) spatial = BestSpatialSplit(refs, nb, nodeArea);
            }
            const float bestCost = std::min(object.cost, spatial.cost);
            if (bestCost < leafCost || n > o_.hardLeaf) {
                if (spatial.Found() && spatial.cost < object.cost) split = PartitionSpatial(refs, spatial, left, right, usedCut);
                if (!split && object.Found() && (object.cost < leafCost || n > o_.hardLeaf)) {
                    left.clear();
                    right.clear();
                    usedCut = false;
                    split = PartitionObject(refs, object, o_.bins, left, right);
                }
            }
        }
        if (!split) {
            if (n <= o_.hardLeaf) { MakeLeaf(nodeIdx, refs); return; }
            left.assign(refs.begin(), refs.begin() + n / 2);  // no costed split exists: halve the list
            right.assign(refs.begin() + n / 2, refs.end());
        }
        refs.clear();
        refs.shrink_to_fit();
        if (usedCut) ++tree_->spatialSplits;

        if (o_.nearFirst) {
            Box lb, rb;
            for (const Ref& r : left) lb.Grow(r.box);
            for (const Ref& r : right) rb.Grow(r.box);
            if (Dot(lb.Center() - rb.Center(), o_.nearDir) < 0.0f) left.swap(right);
        }
        const std::uint32_t child = static_cast<std::uint32_t>(tree_->nodes.size());
        tree_->nodes.resize(tree_->nodes.size() + 2);
        tree_->nodes[nodeIdx].left = child;
        tree_->nodes[nodeIdx].count = 0;
        Subdivide(child, std::move(left), depth + 1);
        Subdivide(child + 1, std::move(right), depth + 1);
    }
};

} // namespace detail

/// Builds a tree over the listed triangles of the mesh.
inline Tree BuildTree(const Mesh& mesh, const std::vector<std::uint32_t>& triangles, const BuildOptions& options) {
    return detail::Builder(mesh, options).Run(triangles);
}

/// A copy of the tree with, at every interior node, the child nearer along `nearDir` stored first. The boxes and the
/// leaves are unchanged; only the order of each pair is.
inline Tree ReorderNearFirst(const Tree& in, V3 nearDir) {
    Tree t = in;
    for (std::size_t i = 0; i < t.nodes.size(); ++i) {
        if (t.nodes[i].IsLeaf()) continue;
        Node& a = t.nodes[t.nodes[i].left];
        Node& b = t.nodes[t.nodes[i].left + 1];
        const V3 ca = (a.lo + a.hi) * 0.5f, cb = (b.lo + b.hi) * 0.5f;
        if (Dot(ca - cb, nearDir) < 0.0f) std::swap(a, b);
    }
    return t;
}

/// Structural check: every node's box holds its children's boxes, every leaf id is one of `triangles`, every listed
/// triangle is in at least one leaf, and no leaf lists a triangle twice. Returns an empty string when it holds.
inline std::string CheckTree(const Tree& t, const std::vector<std::uint32_t>& triangles, std::size_t triCount) {
    if (triangles.empty()) return t.nodes.empty() ? "" : "a tree without triangles has nodes";
    if (t.nodes.empty()) return "no nodes";
    std::vector<std::uint8_t> allowed(triCount, 0), found(triCount, 0);
    for (std::uint32_t tri : triangles) allowed[tri] = 1;
    std::vector<std::uint8_t> visited(t.nodes.size(), 0);
    std::vector<std::uint32_t> stack{0};
    while (!stack.empty()) {
        const std::uint32_t i = stack.back();
        stack.pop_back();
        if (i >= t.nodes.size()) return "child index out of range";
        if (visited[i]) return "a node is reached twice";
        visited[i] = 1;
        const Node& n = t.nodes[i];
        if (n.IsLeaf()) {
            if (static_cast<std::size_t>(n.left) + n.count > t.ids.size()) return "leaf range out of the id list";
            for (std::uint32_t k = 0; k < n.count; ++k) {
                const std::uint32_t tri = t.ids[n.left + k];
                if (tri >= triCount || !allowed[tri]) return "a leaf lists a triangle outside the tree's set";
                for (std::uint32_t j = 0; j < k; ++j)
                    if (t.ids[n.left + j] == tri) return "a leaf lists a triangle twice";
                found[tri] = 1;
            }
            continue;
        }
        for (std::uint32_t c = n.left; c <= n.left + 1; ++c) {
            if (c >= t.nodes.size()) return "child index out of range";
            const Node& ch = t.nodes[c];
            for (int a = 0; a < 3; ++a)
                if (ch.lo[a] < n.lo[a] || ch.hi[a] > n.hi[a]) return "a child box leaves its parent's box";
            stack.push_back(c);
        }
    }
    for (std::uint32_t tri : triangles)
        if (!found[tri]) return "a triangle of the set is in no leaf";
    for (std::uint8_t v : visited)
        if (!v) return "an unreachable node";
    return "";
}

} // namespace nosp::x181
