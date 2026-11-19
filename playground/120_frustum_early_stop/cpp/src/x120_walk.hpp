#pragma once

// Idea 120: the frustum walk over idea 100's tree, CPU only. Header-only so the timed loop is inlined into the tool.
// Plan: .ignore/implementation/plan_frustum_early_stop.md, section 3.3.
//
// The baseline is the standard hierarchical frustum walk (Ericson, Real-Time Collision Detection, ch. 7; positive and
// negative vertex tests against six planes): every reached node's box is tested, and the children of every node that is
// not outside are reached. The exact early stop additionally accepts a subtree whose root box lies fully inside the
// frustum. The learned arm adds a probability early stop: a node whose keep_prob is at least tau_hi is accepted with no
// box test. Every accept keeps the whole subtree's leaves.
//
// Zero allocation in the walk: the two stacks are reserved by the caller at construction. The kept array is NOT cleared
// by Walk (that would be timed work common to every arm); the caller clears it with ClearKept before a counting walk.

#include <algorithm>
#include <cstddef>
#include <cstdint>
#include <span>
#include <vector>

namespace nosp::x120 {

/// A plane n . p + d; a point is inside the half-space when the value is >= 0.
struct Plane {
    float n[3];
    float d;
};

/// The six planes of a view frustum, in the order left, right, bottom, top, near, far (any order works for the walk).
struct Frustum {
    Plane p[6];
};

enum class BoxClass : std::uint8_t { Outside, Intersect, Inside };

/// Non-owning view of the tree arrays read from the tree file (plan section 3.1 layout).
struct TreeView {
    std::span<const std::int32_t> left;   // -1 for a leaf
    std::span<const std::int32_t> right;  // -1 for a leaf
    std::span<const std::int32_t> group;  // group index of a leaf, -1 for an inner node
    std::span<const float> box_min;       // 3 per node
    std::span<const float> box_max;       // 3 per node

    [[nodiscard]] std::size_t Nodes() const noexcept { return left.size(); }
};

/// Classifies an axis-aligned box [lo, hi] against the frustum. Positive vertex outside any plane: Outside. Negative
/// vertex inside every plane: Inside. Otherwise Intersect.
[[nodiscard]] inline BoxClass ClassifyBox(const Frustum& f, const float* lo, const float* hi) noexcept {
    bool intersect = false;
    for (const Plane& pl : f.p) {
        const float px = pl.n[0] >= 0.0f ? hi[0] : lo[0];
        const float py = pl.n[1] >= 0.0f ? hi[1] : lo[1];
        const float pz = pl.n[2] >= 0.0f ? hi[2] : lo[2];
        if (pl.n[0] * px + pl.n[1] * py + pl.n[2] * pz + pl.d < 0.0f) return BoxClass::Outside;
        const float qx = pl.n[0] >= 0.0f ? lo[0] : hi[0];
        const float qy = pl.n[1] >= 0.0f ? lo[1] : hi[1];
        const float qz = pl.n[2] >= 0.0f ? lo[2] : hi[2];
        if (pl.n[0] * qx + pl.n[1] * qy + pl.n[2] * qz + pl.d < 0.0f) intersect = true;
    }
    return intersect ? BoxClass::Intersect : BoxClass::Inside;
}

/// What one walk did: box tests run, subtrees accepted (by box or by probability), and the probability accepts alone.
struct WalkCounts {
    std::uint64_t box_tests = 0;
    std::uint64_t accepted = 0;
    std::uint64_t prob_accepts = 0;
};

class FrustumWalker {
public:
    /// \p groups is the length of the kept array (one byte per group index). The two stacks are sized to the node count
    /// here, so the walk itself never allocates: each node is pushed at most once, so a stack never holds more.
    FrustumWalker(TreeView tree, std::size_t groups)
        : tree_(tree), groups_(groups), stack_(tree.Nodes()), sub_(tree.Nodes()) {}

    /// Zeroes the kept array (groups bytes). Called outside the timed loops.
    void ClearKept(std::uint8_t* kept) const noexcept { std::fill_n(kept, groups_, std::uint8_t{0}); }

    /// One walk. \p exact_stop: a node whose box is Inside accepts its subtree. \p prob (nullptr for none): a node with
    /// prob[node] >= tau_hi accepts its subtree without a box test. \p kept (groups bytes) must be zeroed by the caller
    /// (ClearKept) before a walk whose kept groups are read; 1 is written for every kept group.
    WalkCounts Walk(const Frustum& f, bool exact_stop, const float* prob, float tau_hi, std::uint8_t* kept) noexcept {
        WalkCounts c;
        top_ = 0;
        stack_[top_++] = 0;
        while (top_ > 0) {
            const auto node = static_cast<std::size_t>(stack_[--top_]);
            if (prob != nullptr && prob[node] >= tau_hi) {
                ++c.prob_accepts;
                Accept(node, kept, c);
                continue;
            }
            ++c.box_tests;
            const BoxClass cls = ClassifyBox(f, &tree_.box_min[3 * node], &tree_.box_max[3 * node]);
            if (cls == BoxClass::Outside) continue;
            if (exact_stop && cls == BoxClass::Inside) {
                Accept(node, kept, c);
                continue;
            }
            if (tree_.left[node] < 0) {
                kept[static_cast<std::size_t>(tree_.group[node])] = 1;
                continue;
            }
            stack_[top_++] = tree_.left[node];
            stack_[top_++] = tree_.right[node];
        }
        return c;
    }

private:
    // Keeps every leaf under \p root with no box test, on the scratch stack sub_ (sized to the node count, no allocation).
    void Accept(std::size_t root, std::uint8_t* kept, WalkCounts& c) noexcept {
        ++c.accepted;
        std::size_t sub_top = 0;
        sub_[sub_top++] = static_cast<std::int32_t>(root);
        while (sub_top > 0) {
            const auto node = static_cast<std::size_t>(sub_[--sub_top]);
            if (tree_.left[node] < 0) {
                kept[static_cast<std::size_t>(tree_.group[node])] = 1;
            } else {
                sub_[sub_top++] = tree_.left[node];
                sub_[sub_top++] = tree_.right[node];
            }
        }
    }

    TreeView tree_;
    std::size_t groups_;
    std::vector<std::int32_t> stack_;
    std::vector<std::int32_t> sub_;
    std::size_t top_ = 0;
};

}  // namespace nosp::x120
