#include "nosp/spatial/TriangleClusterSet.hpp"

#include "nosp/spatial/BinnedSAHSplitter.hpp"

#include <algorithm>
#include <cmath>
#include <limits>
#include <numeric>

namespace nosp::spatial {

namespace {

[[nodiscard]] Vector3 TriCentroid(const Triangle& t) noexcept {
    return { (t.v0.x + t.v1.x + t.v2.x) / 3.0f, (t.v0.y + t.v1.y + t.v2.y) / 3.0f,
             (t.v0.z + t.v1.z + t.v2.z) / 3.0f };
}

[[nodiscard]] std::uint32_t Spread10(std::uint32_t v) noexcept {
    v &= 0x3FFu;
    v = (v | (v << 16)) & 0x030000FFu;
    v = (v | (v << 8)) & 0x0300F00Fu;
    v = (v | (v << 4)) & 0x030C30C3u;
    v = (v | (v << 2)) & 0x09249249u;
    return v;
}

[[nodiscard]] std::uint32_t Quantize(float v, float lo, float hi) noexcept {
    const float ext = hi - lo;
    if (!(ext > 0.0f)) return 0;
    const float q = (v - lo) / ext * 1023.0f;
    return static_cast<std::uint32_t>(std::clamp(q, 0.0f, 1023.0f));
}

[[nodiscard]] BoundingBox EmptyBox() noexcept {
    constexpr float inf = std::numeric_limits<float>::infinity();
    return { { inf, inf, inf }, { -inf, -inf, -inf } };
}

void Grow(BoundingBox& b, const Vector3& p) noexcept {
    b.min = Vector3Min(b.min, p);
    b.max = Vector3Max(b.max, p);
}

void Grow(BoundingBox& b, const BoundingBox& o) noexcept {
    b.min = Vector3Min(b.min, o.min);
    b.max = Vector3Max(b.max, o.max);
}

[[nodiscard]] float Center(const BoundingBox& b, int axis) noexcept {
    const float lo = axis == 0 ? b.min.x : axis == 1 ? b.min.y : b.min.z;
    const float hi = axis == 0 ? b.max.x : axis == 1 ? b.max.y : b.max.z;
    return 0.5f * (lo + hi);
}

struct BvhBuilder {
    const std::vector<Cluster>& clusters;
    FlatBVH& bvh;
    std::vector<std::uint32_t>& items;
    std::vector<BoundingBox> boxScratch;
    BinnedSAHSplitter::Scratch sah;
    BinnedSAHSplitter::Config cfg;

    void Build(std::uint32_t node, std::size_t begin, std::size_t end, std::uint32_t depth) {
        BoundingBox box = EmptyBox();
        for (std::size_t i = begin; i < end; ++i) Grow(box, clusters[items[i]].box);
        bvh.nodes[node].box = box;
        const std::size_t count = end - begin;
        if (count <= 1 || depth + 1 >= kMaxStackDepth) {
            bvh.nodes[node].leftOrFirst = static_cast<std::uint32_t>(bvh.primIndices.size());
            bvh.nodes[node].count = static_cast<std::uint16_t>(count);
            bvh.nodes[node].axis = 0;
            for (std::size_t i = begin; i < end; ++i) bvh.primIndices.push_back(items[i]);
            return;
        }
        boxScratch.clear();
        for (std::size_t i = begin; i < end; ++i) boxScratch.push_back(clusters[items[i]].box);
        const auto cand = BinnedSAHSplitter::Evaluate(boxScratch, cfg, sah);
        std::size_t mid = begin;
        int axis = cand.axis;
        if (cand.valid()) {
            const auto it = std::stable_partition(
                items.begin() + std::ptrdiff_t(begin), items.begin() + std::ptrdiff_t(end),
                [&](std::uint32_t c) { return Center(clusters[c].box, axis) < cand.plane; });
            mid = std::size_t(it - items.begin());
        }
        if (!cand.valid() || mid == begin || mid == end) {
            // Median split on the largest centroid extent (always balanced).
            const Vector3 ext = Vector3Subtract(box.max, box.min);
            axis = ext.x >= ext.y && ext.x >= ext.z ? 0 : (ext.y >= ext.z ? 1 : 2);
            mid = begin + count / 2;
            std::nth_element(items.begin() + std::ptrdiff_t(begin), items.begin() + std::ptrdiff_t(mid),
                             items.begin() + std::ptrdiff_t(end), [&](std::uint32_t a, std::uint32_t b) {
                                 const float ca = Center(clusters[a].box, axis);
                                 const float cb = Center(clusters[b].box, axis);
                                 return ca < cb || (ca == cb && a < b);
                             });
        }
        const auto left = static_cast<std::uint32_t>(bvh.nodes.size());
        bvh.nodes.emplace_back();
        bvh.nodes.emplace_back();
        bvh.nodes[node].leftOrFirst = left;
        bvh.nodes[node].count = 0;
        bvh.nodes[node].axis = static_cast<std::uint8_t>(axis);
        Build(left, begin, mid, depth + 1);
        Build(left + 1, mid, end, depth + 1);
    }
};

} // namespace

TriangleClusterSet TriangleClusterSet::Build(std::span<const Triangle> tris,
                                             const ClusterConfig& cfg) {
    TriangleClusterSet set;
    set.perCluster_ = std::max<std::uint32_t>(1, cfg.trianglesPerCluster);
    const std::size_t n = tris.size();
    if (n == 0) return set;

    std::vector<Vector3> cent(n);
    BoundingBox cb = EmptyBox();
    for (std::size_t t = 0; t < n; ++t) {
        cent[t] = TriCentroid(tris[t]);
        Grow(cb, cent[t]);
    }
    std::vector<std::uint32_t> code(n);
    for (std::size_t t = 0; t < n; ++t) {
        code[t] = (Spread10(Quantize(cent[t].x, cb.min.x, cb.max.x)) << 2) |
                  (Spread10(Quantize(cent[t].y, cb.min.y, cb.max.y)) << 1) |
                  Spread10(Quantize(cent[t].z, cb.min.z, cb.max.z));
    }
    set.perm_.resize(n);
    std::iota(set.perm_.begin(), set.perm_.end(), 0u);
    std::sort(set.perm_.begin(), set.perm_.end(), [&](std::uint32_t a, std::uint32_t b) {
        return code[a] < code[b] || (code[a] == code[b] && a < b);
    });

    set.clusterOf_.assign(n, 0);
    for (std::size_t first = 0; first < n; first += set.perCluster_) {
        Cluster c;
        c.firstTri = static_cast<std::uint32_t>(first);
        c.triCount = static_cast<std::uint32_t>(std::min<std::size_t>(set.perCluster_, n - first));
        c.box = EmptyBox();
        double sx = 0.0, sy = 0.0, sz = 0.0;
        const auto ci = static_cast<std::uint32_t>(set.clusters_.size());
        for (std::uint32_t k = 0; k < c.triCount; ++k) {
            const std::uint32_t t = set.perm_[first + k];
            const Triangle& tri = tris[t];
            Grow(c.box, tri.v0);
            Grow(c.box, tri.v1);
            Grow(c.box, tri.v2);
            sx += cent[t].x;
            sy += cent[t].y;
            sz += cent[t].z;
            set.clusterOf_[t] = ci;
        }
        c.centroid = { float(sx / c.triCount), float(sy / c.triCount), float(sz / c.triCount) };
        float r2 = 0.0f;
        for (std::uint32_t k = 0; k < c.triCount; ++k) {
            const Triangle& tri = tris[set.perm_[first + k]];
            for (const Vector3& v : { tri.v0, tri.v1, tri.v2 }) {
                r2 = std::max(r2, Vector3DistanceSqr(v, c.centroid));
            }
        }
        c.radius = std::sqrt(r2);
        set.clusters_.push_back(c);
    }

    // BVH over clusters, one cluster per leaf.
    std::vector<std::uint32_t> items(set.clusters_.size());
    std::iota(items.begin(), items.end(), 0u);
    set.bvh_.nodes.reserve(2 * items.size());
    set.bvh_.primIndices.reserve(items.size());
    set.bvh_.nodes.emplace_back();
    BvhBuilder builder{ set.clusters_, set.bvh_, items, {}, {}, {} };
    builder.cfg.binCount = 16;
    builder.cfg.leafSize = 1;
    builder.sah.Resize(builder.cfg.binCount);
    builder.Build(0, 0, items.size(), 0);
    return set;
}

std::vector<Vector3> TriangleClusterSet::Centroids() const {
    std::vector<Vector3> out;
    out.reserve(clusters_.size());
    for (const Cluster& c : clusters_) out.push_back(c.centroid);
    return out;
}

} // namespace nosp::spatial
