// Directional Scene Buckets (idea 34), Stage 2 Item 3: forced root + path-weighted children.
// Composes engine pieces only (MeshSplitter rule, PathWeightedBuilder); no engine source is patched.
//
// Known approximation (also in the plan): each child's p_ray uses t_hit_ref from a SAH reference over that
// child's triangles only, so occlusion by the sibling child is ignored when weighting.
//
// Child-slot rule: the engine's near-first traversal assumes the LEFT slot holds the smaller coordinate along
// the root axis (SplitConstrainedBuilder::BuildWithSplit child-slot contract). With n = +e_axis the h < 0 side
// is the lower side, so it goes into the left slot and the h >= 0 side into the right slot. Classification is
// MeshSplitter::ClassifyTriangles; the guard is MeshSplitter::ValidateSplit.
#include "nosp/dsb/DirectionalTreeBuilder.hpp"

#include "nosp/spatial/MeshSplitter.hpp"

#include <algorithm>
#include <cstddef>
#include <limits>
#include <vector>

namespace nosp::dsb {
namespace {

BoundingBox TightBounds(std::span<const spatial::Triangle> tris) {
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

BoundingBox Union(const BoundingBox& a, const BoundingBox& b) {
    return {{std::min(a.min.x, b.min.x), std::min(a.min.y, b.min.y), std::min(a.min.z, b.min.z)},
            {std::max(a.max.x, b.max.x), std::max(a.max.y, b.max.y), std::max(a.max.z, b.max.z)}};
}

} // namespace

bool DirectionalTreeBuilder::Build(std::span<const spatial::Triangle> tris, std::span<const Ray> faceRays,
                                   const DirectionalBuildParams& p, const spatial::BuildConfig& base,
                                   spatial::BuildArena& arena, spatial::FlatBVH& out, std::string& err,
                                   DirectionalBuildStats* stats) {
    if (stats) *stats = DirectionalBuildStats{};
    out.nodes.clear();
    out.primIndices.clear();
    if (tris.empty()) { err = "empty triangle set"; return false; }
    if (p.alphaIdx >= kAlphaSteps.size() || p.leafIdx >= kLeafSteps.size()) {
        err = "alphaIdx/leafIdx out of range";
        return false;
    }
    if (p.rootMode != RootMode::Sah && !(p.rootT >= 0.1f && p.rootT <= 0.9f)) {
        err = "rootT outside [0.1, 0.9]";
        return false;
    }

    spatial::PathBuildConfig cfg;
    cfg.base = base;
    cfg.base.leafSize = kLeafSteps[p.leafIdx];
    cfg.alpha = kAlphaSteps[p.alphaIdx];
    cfg.kMin = 1;
    cfg.leafSizeCold = std::max<std::uint16_t>(cfg.base.leafSize, 16);

    if (p.rootMode == RootMode::Sah) {
        spatial::PathBuildStats ps;
        if (!spatial::PathWeightedBuilder::Build(tris, faceRays, cfg, arena, out, err, &ps)) return false;
        if (stats) { stats->left = ps; stats->leftTris = static_cast<std::uint32_t>(tris.size()); }
        return true;
    }

    // ---- forced root ----
    const int axis = static_cast<int>(p.rootMode) - static_cast<int>(RootMode::ForceX);
    const spatial::SplitPlane plane = RootPlane(p, TightBounds(tris));

    std::vector<std::uint32_t> idx(tris.size());
    for (std::size_t i = 0; i < idx.size(); ++i) idx[i] = static_cast<std::uint32_t>(i);
    std::uint32_t upperCount = 0;   // h >= 0, first in `idx` after classification
    spatial::MeshSplitter::ClassifyTriangles(plane, tris, idx, upperCount);
    const std::uint32_t lowerCount = static_cast<std::uint32_t>(tris.size()) - upperCount;

    // Slot order: lower side (h < 0) left, upper side (h >= 0) right. Sorted so child content order is canonical.
    std::vector<std::uint32_t> leftIdx(idx.begin() + upperCount, idx.end());
    std::vector<std::uint32_t> rightIdx(idx.begin(), idx.begin() + upperCount);
    std::sort(leftIdx.begin(), leftIdx.end());
    std::sort(rightIdx.begin(), rightIdx.end());

    if (stats) {
        stats->leftTris = lowerCount;
        stats->rightTris = upperCount;
    }
    // The guard is symmetric in the two counts.
    const spatial::SplitReject rej =
        spatial::MeshSplitter::ValidateSplit(upperCount, lowerCount, base.minTriangleRatio);
    if (rej != spatial::SplitReject::None) {
        if (stats) stats->forcedRootRefused = true;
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
    if (stats) { stats->left = cs[0]; stats->right = cs[1]; }

    // ---- stitch ----
    // The engine layout keeps the two children of a node ADJACENT (left = leftOrFirst, right = leftOrFirst + 1),
    // so the root's children must be nodes 1 and 2: [root][L root][R root][L rest][R rest]. Child-local node j
    // (j >= 1, always the target of some internal node) maps to base + j - 1 after the two roots.
    const std::uint32_t leftNodes = static_cast<std::uint32_t>(child[0].nodes.size());
    const std::uint32_t leftPrims = static_cast<std::uint32_t>(child[0].primIndices.size());
    const std::uint32_t restBase[2] = {3u, 3u + (leftNodes - 1u)};
    const std::uint32_t primOff[2] = {0u, leftPrims};
    out.nodes.reserve(1 + leftNodes + child[1].nodes.size());
    spatial::BvhNode root{};
    root.box = Union(child[0].nodes[0].box, child[1].nodes[0].box);
    root.leftOrFirst = 1;
    root.count = 0;
    root.axis = static_cast<std::uint8_t>(axis);
    out.nodes.push_back(root);
    out.nodes.resize(1 + leftNodes + child[1].nodes.size());
    for (int c = 0; c < 2; ++c) {
        for (std::size_t j = 0; j < child[c].nodes.size(); ++j) {
            spatial::BvhNode n = child[c].nodes[j];
            if (n.count > 0) n.leftOrFirst += primOff[c];
            else n.leftOrFirst = restBase[c] + n.leftOrFirst - 1u;   // child pair index >= 1
            const std::size_t dst = (j == 0) ? std::size_t(1 + c) : std::size_t(restBase[c] + j - 1u);
            out.nodes[dst] = n;
        }
    }
    out.primIndices.reserve(tris.size());
    for (int c = 0; c < 2; ++c)
        for (std::uint32_t local : child[c].primIndices) out.primIndices.push_back((*sets[c])[local]);
    return true;
}

} // namespace nosp::dsb
