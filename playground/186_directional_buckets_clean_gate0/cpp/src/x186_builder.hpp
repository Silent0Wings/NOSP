#pragma once
// Idea 186: idea 34's DirectionalTreeBuilder (cpp/src/DirectionalTreeBuilder.cpp, read only) with the two settings
// that 34 hard-codes made parameters. Everything else is 34's code, copied line for line:
//   34 hard-codes  cfg.kMin = 1                          (the cfg block in DirectionalTreeBuilder.cpp)
//                  cfg.leafSizeCold = max(leaf, 16)     (same block)
// Here: kMin = ColdRule::kMin and cold cap = leaf (coldIsLeaf) or max(leaf, 16) (34's rule).
// The root-split, guard and child-stitch steps are unchanged.
#include "nosp/Core.hpp"
#include "nosp/dsb/DirectionalBuildParams.hpp"
#include "nosp/spatial/MeshSplitter.hpp"
#include "nosp/spatial/PathWeightedBuilder.hpp"
#include "nosp/spatial/SplitConstrainedBuilder.hpp"

#include <algorithm>
#include <cstdint>
#include <limits>
#include <span>
#include <string>
#include <vector>

namespace nosp::x186 {

struct ColdRule {
    std::uint32_t kMin;      // nodes with fewer build rays than this are cold (no cost-driven split)
    bool coldIsLeaf;         // true: cold cap = leaf size; false: max(leaf, 16) as idea 34 has it
};

inline constexpr ColdRule kOldRule{1, false};     // idea 34 as recorded (replay arm R1 and the replay check)
inline constexpr ColdRule kCleanRule{64, true};   // arm G, the gated arm
inline constexpr ColdRule kRule16{16, true};      // arm R2, reported

[[nodiscard]] inline std::uint16_t ColdCap(const ColdRule& r, std::uint16_t leaf) noexcept {
    return r.coldIsLeaf ? leaf : std::max<std::uint16_t>(leaf, 16);
}

namespace detail {

inline BoundingBox TightBounds(std::span<const spatial::Triangle> tris) {
    constexpr float inf = std::numeric_limits<float>::infinity();
    BoundingBox b{{inf, inf, inf}, {-inf, -inf, -inf}};
    for (const auto& t : tris) {
        for (const Vector3& v : {t.v0, t.v1, t.v2}) {
            b.min = {std::min(b.min.x, v.x), std::min(b.min.y, v.y), std::min(b.min.z, v.z)};
            b.max = {std::max(b.max.x, v.x), std::max(b.max.y, v.y), std::max(b.max.z, v.z)};
        }
    }
    return b;
}

inline BoundingBox UnionBox(const BoundingBox& a, const BoundingBox& b) {
    return {{std::min(a.min.x, b.min.x), std::min(a.min.y, b.min.y), std::min(a.min.z, b.min.z)},
            {std::max(a.max.x, b.max.x), std::max(a.max.y, b.max.y), std::max(a.max.z, b.max.z)}};
}

} // namespace detail

/// Same contract as idea 34's DirectionalTreeBuilder::Build. `forcedRefused` is set when the 5 % guard refuses a
/// forced root (34's stats->forcedRootRefused).
[[nodiscard]] inline bool BuildTree(std::span<const spatial::Triangle> tris, std::span<const Ray> faceRays,
                                    const dsb::DirectionalBuildParams& p, const ColdRule& rule,
                                    const spatial::BuildConfig& base, spatial::BuildArena& arena,
                                    spatial::FlatBVH& out, std::string& err, bool* forcedRefused = nullptr) {
    if (forcedRefused) *forcedRefused = false;
    out.nodes.clear();
    out.primIndices.clear();
    if (tris.empty()) { err = "empty triangle set"; return false; }
    if (p.alphaIdx >= dsb::kAlphaSteps.size() || p.leafIdx >= dsb::kLeafSteps.size()) {
        err = "alphaIdx/leafIdx out of range";
        return false;
    }
    if (p.rootMode != dsb::RootMode::Sah && !(p.rootT >= 0.1f && p.rootT <= 0.9f)) {
        err = "rootT outside [0.1, 0.9]";
        return false;
    }

    spatial::PathBuildConfig cfg;
    cfg.base = base;
    cfg.base.leafSize = dsb::kLeafSteps[p.leafIdx];
    cfg.alpha = dsb::kAlphaSteps[p.alphaIdx];
    cfg.kMin = rule.kMin;
    cfg.leafSizeCold = ColdCap(rule, cfg.base.leafSize);

    if (p.rootMode == dsb::RootMode::Sah) {
        return spatial::PathWeightedBuilder::Build(tris, faceRays, cfg, arena, out, err);
    }

    // ---- forced root (34's code) ----
    const int axis = static_cast<int>(p.rootMode) - static_cast<int>(dsb::RootMode::ForceX);
    const spatial::SplitPlane plane = dsb::RootPlane(p, detail::TightBounds(tris));

    std::vector<std::uint32_t> idx(tris.size());
    for (std::size_t i = 0; i < idx.size(); ++i) idx[i] = static_cast<std::uint32_t>(i);
    std::uint32_t upperCount = 0;   // h >= 0, first in `idx` after classification
    spatial::MeshSplitter::ClassifyTriangles(plane, tris, idx, upperCount);
    const std::uint32_t lowerCount = static_cast<std::uint32_t>(tris.size()) - upperCount;

    std::vector<std::uint32_t> leftIdx(idx.begin() + upperCount, idx.end());
    std::vector<std::uint32_t> rightIdx(idx.begin(), idx.begin() + upperCount);
    std::sort(leftIdx.begin(), leftIdx.end());
    std::sort(rightIdx.begin(), rightIdx.end());

    const spatial::SplitReject rej =
        spatial::MeshSplitter::ValidateSplit(upperCount, lowerCount, base.minTriangleRatio);
    if (rej != spatial::SplitReject::None) {
        if (forcedRefused) *forcedRefused = true;
        err = "forced root refused by the 5% guard";
        return false;
    }

    std::vector<spatial::Triangle> sub;
    spatial::FlatBVH child[2];
    spatial::PathBuildStats cs[2]{};
    const std::vector<std::uint32_t>* sets[2] = {&leftIdx, &rightIdx};
    for (int c = 0; c < 2; ++c) {
        sub.clear();
        sub.reserve(sets[c]->size());
        for (std::uint32_t i : *sets[c]) sub.push_back(tris[i]);
        if (!spatial::PathWeightedBuilder::Build(sub, faceRays, cfg, arena, child[c], err, &cs[c])) return false;
        if (child[c].nodes.empty()) { err = "child build produced no nodes"; return false; }
    }

    // ---- stitch (34's layout: [root][L root][R root][L rest][R rest]) ----
    const std::uint32_t leftNodes = static_cast<std::uint32_t>(child[0].nodes.size());
    const std::uint32_t leftPrims = static_cast<std::uint32_t>(child[0].primIndices.size());
    const std::uint32_t restBase[2] = {3u, 3u + (leftNodes - 1u)};
    const std::uint32_t primOff[2] = {0u, leftPrims};
    out.nodes.reserve(1 + leftNodes + child[1].nodes.size());
    spatial::BvhNode root{};
    root.box = detail::UnionBox(child[0].nodes[0].box, child[1].nodes[0].box);
    root.leftOrFirst = 1;
    root.count = 0;
    root.axis = static_cast<std::uint8_t>(axis);
    out.nodes.push_back(root);
    out.nodes.resize(1 + leftNodes + child[1].nodes.size());
    for (int c = 0; c < 2; ++c) {
        for (std::size_t j = 0; j < child[c].nodes.size(); ++j) {
            spatial::BvhNode n = child[c].nodes[j];
            if (n.count > 0) n.leftOrFirst += primOff[c];
            else n.leftOrFirst = restBase[c] + n.leftOrFirst - 1u;
            const std::size_t dst = (j == 0) ? std::size_t(1 + c) : std::size_t(restBase[c] + j - 1u);
            out.nodes[dst] = n;
        }
    }
    out.primIndices.reserve(tris.size());
    for (int c = 0; c < 2; ++c)
        for (std::uint32_t local : child[c].primIndices) out.primIndices.push_back((*sets[c])[local]);
    return true;
}

} // namespace nosp::x186
