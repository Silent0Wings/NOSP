#include "nosp/spatial/OccClusterBuckets.hpp"

#include "nosp/math/Icosphere.hpp"

#include <algorithm>
#include <cmath>
#include <limits>
#include <numeric>
#include <stdexcept>

namespace nosp::spatial {

namespace {

[[nodiscard]] inline float Dot(Vector3 a, Vector3 b) noexcept { return a.x * b.x + a.y * b.y + a.z * b.z; }

void FillMasks(const OccClusterBuckets& bk, const TriangleClusterSet& cs, const OccBucketRange& r,
               const OccBucketFidelityScratch& s) noexcept {
    std::fill(s.clusterNear.begin(), s.clusterNear.end(), std::uint8_t{ 0 });
    const auto ord = bk.Order(r.bin);
    for (std::uint32_t k = 0; k < r.count; ++k) s.clusterNear[ord[k]] = 1;
    const auto of = cs.ClusterOfTriangle();
    for (std::size_t t = 0; t < of.size(); ++t) s.triNear[t] = s.clusterNear[of[t]];
}

} // namespace

OccClusterBuckets OccClusterBuckets::Build(const TriangleClusterSet& clusters) {
    const auto cl = clusters.Clusters();
    if (cl.empty()) throw std::invalid_argument("OccClusterBuckets::Build: empty cluster set");

    OccClusterBuckets out;
    out.dirs_ = nosp::math::IcosphereFullSphere(kBinLevel);
    if (out.dirs_.size() != kBinCount) throw std::logic_error("OccClusterBuckets: icosphere level 2 is not 162 bins");
    const std::size_t n = cl.size();
    out.clusterCount_ = static_cast<std::uint32_t>(n);
    out.order_.resize(kBinCount * n);
    out.depth_.resize(kBinCount * n);
    out.triPrefix_.resize(kBinCount * (n + 1));

    std::vector<float> proj(n);
    std::vector<std::uint32_t> idx(n);
    for (std::uint32_t b = 0; b < kBinCount; ++b) {
        const Vector3 w = out.dirs_[b];
        for (std::size_t c = 0; c < n; ++c) proj[c] = Dot(w, cl[c].centroid);
        std::iota(idx.begin(), idx.end(), 0u);
        std::stable_sort(idx.begin(), idx.end(),
                         [&](std::uint32_t x, std::uint32_t y) { return proj[x] < proj[y]; });
        std::uint32_t* ord = out.order_.data() + std::size_t(b) * n;
        float* dep = out.depth_.data() + std::size_t(b) * n;
        std::uint32_t* pre = out.triPrefix_.data() + std::size_t(b) * (n + 1);
        pre[0] = 0;
        for (std::size_t k = 0; k < n; ++k) {
            ord[k] = idx[k];
            dep[k] = proj[idx[k]];
            pre[k + 1] = pre[k] + cl[idx[k]].triCount;
        }
    }
    return out;
}

std::uint32_t OccClusterBuckets::BinOf(Vector3 d) const noexcept {
    std::uint32_t best = 0;
    float bestDot = -3.0f;
    for (std::uint32_t b = 0; b < kBinCount; ++b) {
        const float s = Dot(dirs_[b], d);
        if (s > bestDot) { bestDot = s; best = b; }
    }
    return best;
}

OccBucketRange OccClusterBuckets::NearInBin(std::uint32_t bin, float projCut) const noexcept {
    const std::span<const float> d = Depth(bin);
    const auto it = std::upper_bound(d.begin(), d.end(), projCut);
    return { bin, 0, static_cast<std::uint32_t>(it - d.begin()) };
}

OccBucketRange OccClusterBuckets::Near(Vector3 forward, Vector3 eye, float depthCut) const noexcept {
    const std::uint32_t b = BinOf(forward);
    return NearInBin(b, depthCut + Dot(dirs_[b], eye));
}

OccBucketFidelity OccBucketFidelityCheck::Compare(const OccClusterBuckets& bk, const TriangleClusterSet& cs,
                                                  std::span<const TriangleViewStats> stats,
                                                  const ViewFrame& frame, float B,
                                                  const OccBucketFidelityScratch& s) noexcept {
    OccBucketFidelity f;
    f.exact = OcclusionSplitOracle::ExactDepthCut(stats, B, s.keys.first(stats.size()), s.sort);
    if (f.exact.score.degenerate) { f.degenerate = true; return f; }

    // exact: near iff centroidDepth <= -tau (tau = +inf: nothing near).
    const std::uint32_t bin = bk.BinOf(frame.forward);
    const float eyeProj = Dot(bk.BinDirection(bin), frame.eye);
    const float cut = std::isfinite(f.exact.tau) ? -f.exact.tau : -std::numeric_limits<float>::infinity();
    f.atExactCut = bk.NearInBin(bin, cut + eyeProj);
    FillMasks(bk, cs, f.atExactCut, s);
    f.clusterAtExactCut = NearFarSplitScore::EvaluateMask(stats, s.triNear.first(stats.size()));
    f.dSAtExactCut = f.clusterAtExactCut.skipped - f.exact.score.skipped;
    f.dPAtExactCut = f.clusterAtExactCut.pixelLoss - f.exact.score.pixelLoss;

    // budgeted: P(k) is non-increasing in k -> smallest k with P <= B.
    std::uint32_t lo = 0, hi = bk.ClusterCount();
    while (lo < hi) {
        const std::uint32_t mid = lo + (hi - lo) / 2;
        FillMasks(bk, cs, { bin, 0, mid }, s);
        const NearFarScore sc = NearFarSplitScore::EvaluateMask(stats, s.triNear.first(stats.size()));
        if (sc.pixelLoss <= B) hi = mid; else lo = mid + 1;
    }
    f.atBudget = { bin, 0, lo };
    FillMasks(bk, cs, f.atBudget, s);
    f.clusterAtBudget = NearFarSplitScore::EvaluateMask(stats, s.triNear.first(stats.size()));
    f.dSAtBudget = f.clusterAtBudget.skipped - f.exact.score.skipped;
    f.dPAtBudget = f.clusterAtBudget.pixelLoss - f.exact.score.pixelLoss;
    return f;
}

} // namespace nosp::spatial
