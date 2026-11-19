// Idea 101: the node tree and keep-probability parsers, as plain arrays. Declarations and the file layout: x101_tree.hpp.
// Plan: .ignore/implementation/plan_occlusion_query_skip.md, section 3.

#include "x101_tree.hpp"

#include <cmath>
#include <cstring>

namespace nosp::x101 {

namespace {

constexpr std::size_t kWord = 4; // int32 and float32

std::int32_t ReadI32(const std::string& bytes, std::size_t at) {
    std::int32_t v = 0;
    std::memcpy(&v, bytes.data() + at, kWord);
    return v;
}

float ReadF32(const std::string& bytes, std::size_t at) {
    float v = 0.0f;
    std::memcpy(&v, bytes.data() + at, kWord);
    return v;
}

bool Finite(float v) noexcept { return std::isfinite(v); }

} // namespace

bool ParseTreeBytes(const std::string& bytes, NodeTree& out, std::string& err) {
    out = NodeTree{};
    if (bytes.size() < kWord) {
        err = "tree file is shorter than its node count";
        return false;
    }
    const std::int32_t count = ReadI32(bytes, 0);
    if (count < 1) {
        err = "tree has no nodes";
        return false;
    }
    const auto nodes = static_cast<std::size_t>(count);
    const std::size_t expected = kWord + nodes * 36; // three int32 arrays and two float32 box arrays of 3 per node
    if (bytes.size() != expected) {
        err = "tree file has " + std::to_string(bytes.size()) + " bytes, expected " + std::to_string(expected) + " for " +
              std::to_string(nodes) + " nodes";
        return false;
    }
    const std::size_t leftAt = kWord;
    const std::size_t rightAt = leftAt + nodes * kWord;
    const std::size_t groupAt = rightAt + nodes * kWord;
    const std::size_t boxAt = groupAt + nodes * kWord;

    out.left.resize(nodes);
    out.right.resize(nodes);
    out.group.resize(nodes);
    for (std::size_t k = 0; k < nodes; ++k) {
        out.left[k] = ReadI32(bytes, leftAt + k * kWord);
        out.right[k] = ReadI32(bytes, rightAt + k * kWord);
        out.group[k] = ReadI32(bytes, groupAt + k * kWord);
    }

    // Structure: a leaf has no children and a group; an inner node has two distinct later children and no group. Every
    // node except the root has exactly one parent.
    std::vector<std::uint8_t> parents(nodes, 0);
    const auto lim = static_cast<long long>(nodes);
    for (std::size_t k = 0; k < nodes; ++k) {
        const std::string where = "node " + std::to_string(k) + ": ";
        const auto kk = static_cast<long long>(k);
        if (out.left[k] < 0) {
            if (out.right[k] >= 0 || out.group[k] < 0) {
                err = where + "a leaf needs right -1 and a group index";
                return false;
            }
            continue;
        }
        const auto l = static_cast<long long>(out.left[k]);
        const auto r = static_cast<long long>(out.right[k]);
        if (l <= kk || l >= lim || r <= kk || r >= lim || l == r) {
            err = where + "children must be two distinct nodes after this one";
            return false;
        }
        if (out.group[k] != -1) {
            err = where + "an inner node has group -1";
            return false;
        }
        if (parents[static_cast<std::size_t>(l)]++ != 0 || parents[static_cast<std::size_t>(r)]++ != 0) {
            err = where + "a child has two parents";
            return false;
        }
    }
    for (std::size_t k = 1; k < nodes; ++k) {
        if (parents[k] != 1) {
            err = "node " + std::to_string(k) + " has no parent";
            return false;
        }
    }

    // Boxes: finite, and min <= max on every axis.
    for (std::size_t k = 0; k < nodes; ++k) {
        for (std::size_t c = 0; c < 3; ++c) {
            const float lo = ReadF32(bytes, boxAt + (k * 3 + c) * kWord);
            const float hi = ReadF32(bytes, boxAt + (nodes * 3 + k * 3 + c) * kWord);
            if (!Finite(lo) || !Finite(hi) || lo > hi) {
                err = "node " + std::to_string(k) + ": a box bound is not finite or min > max";
                return false;
            }
        }
    }
    return true;
}

bool ValidateTreeGroups(const NodeTree& tree, std::size_t groupCount, std::string& err) {
    std::vector<std::uint8_t> seen(groupCount, 0);
    for (std::size_t k = 0; k < tree.Nodes(); ++k) {
        if (!tree.IsLeaf(k)) continue;
        const auto g = static_cast<long long>(tree.group[k]);
        if (g < 0 || g >= static_cast<long long>(groupCount)) {
            err = "leaf " + std::to_string(k) + " names group " + std::to_string(g) + ", outside the " +
                  std::to_string(groupCount) + " groups of the mesh";
            return false;
        }
        const auto gi = static_cast<std::size_t>(g);
        if (seen[gi] != 0) {
            err = "group " + std::to_string(gi) + " is the group of two leaves";
            return false;
        }
        seen[gi] = 1;
    }
    for (std::size_t g = 0; g < groupCount; ++g) {
        if (seen[g] == 0) {
            err = "group " + std::to_string(g) + " has no leaf";
            return false;
        }
    }
    return true;
}

bool ParseProbsBytes(const std::string& bytes, std::size_t views, std::size_t nodes, std::vector<float>& out,
                     std::string& err) {
    const std::size_t expected = views * nodes * kWord;
    if (bytes.size() != expected) {
        err = "probability file has " + std::to_string(bytes.size()) + " bytes, expected " + std::to_string(expected) +
              " for " + std::to_string(views) + " views x " + std::to_string(nodes) + " nodes";
        return false;
    }
    out.resize(views * nodes);
    for (std::size_t i = 0; i < views * nodes; ++i) {
        out[i] = ReadF32(bytes, i * kWord);
        if (!Finite(out[i])) {
            err = "probability " + std::to_string(i) + " is not finite";
            return false;
        }
    }
    return true;
}

void ComputeNodeBoxes(const NodeTree& tree, std::span<const BoundingBox> groupBox, std::vector<BoundingBox>& out) {
    const std::size_t nodes = tree.Nodes();
    out.resize(nodes);
    for (std::size_t i = nodes; i-- > 0;) {
        if (tree.IsLeaf(i)) {
            out[i] = groupBox[static_cast<std::size_t>(tree.group[i])];
        } else {
            out[i] = UnionBox(out[static_cast<std::size_t>(tree.left[i])], out[static_cast<std::size_t>(tree.right[i])]);
        }
    }
}

} // namespace nosp::x101
