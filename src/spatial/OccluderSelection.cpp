#include "nosp/spatial/OccluderSelection.hpp"

#include "nosp/spatial/SpatialIndex.hpp"
#include "nosp/spatial/TriangleClusterSet.hpp"

#include <algorithm>
#include <cmath>
#include <limits>

namespace nosp::spatial {

namespace {

[[nodiscard]] double ViewDepth(const ViewFrame& f, const Vector3& p) noexcept {
    return (static_cast<double>(p.x) - f.eye.x) * f.forward.x +
           (static_cast<double>(p.y) - f.eye.y) * f.forward.y +
           (static_cast<double>(p.z) - f.eye.z) * f.forward.z;
}

/// Writes the candidates whose predicate holds, in ascending id order.
template <typename Pred>
std::uint32_t Collect(std::span<const std::uint8_t> candidate, std::span<std::uint32_t> out,
                      Pred pred) noexcept {
    std::uint32_t n = 0;
    for (std::size_t c = 0; c < candidate.size(); ++c) {
        if (candidate[c] != 0 && pred(c)) out[n++] = static_cast<std::uint32_t>(c);
    }
    return n;
}

} // namespace

const char* OccluderSourceName(OccluderSource s) noexcept {
    switch (s) {
        case OccluderSource::None: return "none";
        case OccluderSource::Temporal: return "temporal";
        case OccluderSource::DepthHeuristic: return "depth_heuristic";
        case OccluderSource::Planar: return "planar";
        case OccluderSource::Curved: return "curved";
        case OccluderSource::KnnLookup: return "knn_lookup";
        case OccluderSource::Oracle: return "oracle";
        case OccluderSource::HybridTemporalCurved: return "hybrid_temporal_curved";
    }
    return "unknown";
}

SelectResult OccluderSelection::Select(OccluderSource source, const OccluderInputs& in,
                                       const OccluderParams& params,
                                       std::span<std::uint32_t> rankScratch,
                                       std::span<std::uint32_t> out) noexcept {
    SelectResult r;
    const std::size_t n = in.candidate.size();
    auto has = [n](auto span) { return span.size() >= n; };
    if (out.size() < n) {
        r.missingInput = true;
        return r;
    }
    if (source == OccluderSource::Temporal && in.prevVisible.empty()) {
        source = OccluderSource::DepthHeuristic;
        r.fellBack = true;
    }
    if (source == OccluderSource::HybridTemporalCurved && in.prevVisible.empty()) {
        source = OccluderSource::Curved;
        r.fellBack = true;
    }

    switch (source) {
        case OccluderSource::None:
            return r;
        case OccluderSource::Temporal:
            if (!has(in.prevVisible)) break;
            r.count = Collect(in.candidate, out, [&](std::size_t c) { return in.prevVisible[c] != 0; });
            return r;
        case OccluderSource::DepthHeuristic: {
            if (!has(in.normalizedDepth) || rankScratch.size() < n) break;
            const std::uint32_t m = Collect(in.candidate, rankScratch, [](std::size_t) { return true; });
            // The epsilon keeps a float fraction such as 0.4f (0.40000000596...)
            // from rounding 0.4 * 5 up to 3.
            const double want =
                std::ceil(static_cast<double>(std::clamp(params.depthFraction, 0.0f, 1.0f)) * m - 1e-6);
            const std::uint32_t k = static_cast<std::uint32_t>(std::min<double>(want, m));
            auto nearer = [&](std::uint32_t a, std::uint32_t b) {
                const float da = in.normalizedDepth[a], db = in.normalizedDepth[b];
                return da < db || (da == db && a < b);
            };
            if (k > 0 && k < m) {
                std::nth_element(rankScratch.begin(), rankScratch.begin() + (k - 1), rankScratch.begin() + m, nearer);
            }
            std::copy(rankScratch.begin(), rankScratch.begin() + k, out.begin());
            std::sort(out.begin(), out.begin() + k);
            r.count = k;
            return r;
        }
        case OccluderSource::Planar:
            if (!has(in.normalizedDepth)) break;
            r.count = Collect(in.candidate, out, [&](std::size_t c) { return in.normalizedDepth[c] <= params.planarT; });
            return r;
        case OccluderSource::Curved:
            if (!has(in.curvedKey)) break;
            r.count = Collect(in.candidate, out, [&](std::size_t c) { return in.curvedKey[c] >= params.curvedTau; });
            return r;
        case OccluderSource::KnnLookup:
            if (!has(in.knnVote)) break;
            r.count = Collect(in.candidate, out, [&](std::size_t c) { return in.knnVote[c] != 0; });
            return r;
        case OccluderSource::Oracle:
            if (!has(in.oracleVisible)) break;
            r.count = Collect(in.candidate, out, [&](std::size_t c) { return in.oracleVisible[c] != 0; });
            return r;
        case OccluderSource::HybridTemporalCurved:
            if (!has(in.prevVisible) || !has(in.curvedKey)) break;
            r.count = Collect(in.candidate, out, [&](std::size_t c) {
                return in.prevVisible[c] != 0 || in.curvedKey[c] >= params.curvedTau;
            });
            return r;
    }
    r.count = 0;
    r.missingInput = true;
    return r;
}

std::vector<BoundingBox> ClusterBoxes(const TriangleClusterSet& set) {
    std::vector<BoundingBox> boxes;
    boxes.reserve(set.Clusters().size());
    for (const Cluster& c : set.Clusters()) boxes.push_back(c.box);
    return boxes;
}

void TwoPassScratch::Allocate(std::size_t triangles, std::size_t clusters, std::uint32_t resolution) {
    const std::size_t pixels = static_cast<std::size_t>(resolution) * resolution;
    triInclude.assign(triangles, 0);
    clusterState.assign(clusters, 0);
    clusterVisible.assign(clusters, 0);
    ids.assign(pixels, kNoTriangle);
    depth.assign(pixels, 0.0f);
    hizLevels.assign(CpuHiZ::RequiredFloats(resolution), 0.0f);
}

void ClusterVisibilityFromIds(std::span<const std::uint32_t> ids,
                              std::span<const std::uint32_t> clusterOf,
                              std::span<std::uint8_t> clusterVisible) noexcept {
    std::fill(clusterVisible.begin(), clusterVisible.end(), std::uint8_t{ 0 });
    for (const std::uint32_t id : ids) {
        if (id == kNoTriangle || id >= clusterOf.size()) continue;
        const std::uint32_t c = clusterOf[id];
        if (c < clusterVisible.size()) clusterVisible[c] = 1;
    }
}

void FrustumCandidates(const Frustum& frustum, std::span<const BoundingBox> boxes,
                       std::span<std::uint8_t> candidate) noexcept {
    const std::size_t n = std::min(boxes.size(), candidate.size());
    for (std::size_t c = 0; c < n; ++c) candidate[c] = frustum.Intersects(boxes[c]) ? 1 : 0;
}

void NormalizedClusterDepth(const ViewFrame& frame, std::span<const BoundingBox> boxes,
                            std::span<const std::uint8_t> candidate,
                            std::span<float> normalizedDepth) noexcept {
    const std::size_t n = std::min({ boxes.size(), candidate.size(), normalizedDepth.size() });
    double lo = std::numeric_limits<double>::infinity();
    double hi = -lo;
    for (std::size_t c = 0; c < n; ++c) {
        if (candidate[c] == 0) continue;
        for (int k = 0; k < 8; ++k) {
            const Vector3 p{ (k & 1) ? boxes[c].max.x : boxes[c].min.x, (k & 2) ? boxes[c].max.y : boxes[c].min.y,
                             (k & 4) ? boxes[c].max.z : boxes[c].min.z };
            const double z = ViewDepth(frame, p);
            lo = std::min(lo, z);
            hi = std::max(hi, z);
        }
    }
    const double span = hi - lo;
    for (std::size_t c = 0; c < n; ++c) {
        if (candidate[c] == 0 || !(span > 0.0)) {
            normalizedDepth[c] = candidate[c] == 0 ? 1.0f : 0.0f;
            continue;
        }
        const Vector3 centre{ (boxes[c].min.x + boxes[c].max.x) * 0.5f, (boxes[c].min.y + boxes[c].max.y) * 0.5f,
                              (boxes[c].min.z + boxes[c].max.z) * 0.5f };
        normalizedDepth[c] = static_cast<float>(std::clamp((ViewDepth(frame, centre) - lo) / span, 0.0, 1.0));
    }
}

TwoPassCounts RunTwoPass(std::span<const Triangle> tris, const ClusterView& clusters,
                         const ViewFrame& frame, const IdBufferConfig& cfg,
                         std::span<const std::uint32_t> occluders,
                         std::span<const std::uint8_t> candidate,
                         std::span<const std::uint32_t> fullIds,
                         TwoPassScratch& scratch, const TwoPassOptions& options) noexcept {
    TwoPassCounts out;
    const std::size_t nTris = tris.size();
    const std::size_t nClusters = clusters.boxes.size();
    const std::size_t pixels = static_cast<std::size_t>(cfg.resolution) * cfg.resolution;
    if (clusters.clusterOf.size() != nTris || candidate.size() != nClusters ||
        fullIds.size() < pixels || scratch.triInclude.size() < nTris ||
        scratch.clusterState.size() < nClusters || scratch.clusterVisible.size() < nClusters ||
        scratch.ids.size() < pixels || scratch.depth.size() < pixels ||
        scratch.hizLevels.size() < CpuHiZ::RequiredFloats(cfg.resolution)) {
        return out;
    }

    const std::span<std::uint8_t> visible(scratch.clusterVisible.data(), nClusters);
    ClusterVisibilityFromIds(fullIds.first(pixels), clusters.clusterOf, visible);
    for (std::size_t p = 0; p < pixels; ++p) out.coveredPixels += fullIds[p] != kNoTriangle ? 1u : 0u;
    for (std::size_t c = 0; c < nClusters; ++c) {
        out.visible += visible[c];
        out.candidates += candidate[c] != 0 ? 1u : 0u;
    }

    // Pass 1: the occluders.
    std::fill(scratch.clusterState.begin(), scratch.clusterState.begin() + static_cast<std::ptrdiff_t>(nClusters),
              std::uint8_t{ 0 });
    for (const std::uint32_t c : occluders) {
        if (c < nClusters && scratch.clusterState[c] == 0) {
            scratch.clusterState[c] = 1;
            ++out.n1;
            if (visible[c] == 0) ++out.w1;
        }
    }
    for (std::size_t t = 0; t < nTris; ++t) {
        scratch.triInclude[t] = scratch.clusterState[clusters.clusterOf[t]] == 1 ? 1 : 0;
    }
    const IdBufferView pass{ std::span<std::uint32_t>(scratch.ids.data(), pixels),
                             std::span<float>(scratch.depth.data(), pixels), cfg.resolution };
    const std::span<const std::uint8_t> include(scratch.triInclude.data(), nTris);
    bool ok = VisibilityIdBuffer::Render(tris, include, frame, cfg, pass);
    // A pyramid that fails to build answers "may be visible" for every box:
    // conservative, never lossy.
    (void)scratch.hiz.Build(pass.depth, frame, HiZGrid{ cfg.resolution, true }, scratch.hizLevels);

    // Pass 2: everything else in the frustum, against the pass-1 pyramid.
    for (std::size_t c = 0; c < nClusters; ++c) {
        if (candidate[c] == 0 || scratch.clusterState[c] == 1) continue;
        ++out.n2Tested;
        const bool may = options.exactHiZ ? scratch.hiz.MayBeVisibleExact(clusters.boxes[c])
                                          : scratch.hiz.MayBeVisible(clusters.boxes[c]);
        if (may) {
            scratch.clusterState[c] = 2;
            ++out.n2Drawn;
        }
    }
    out.drawn = out.n1 + out.n2Drawn;
    out.efficiency = out.drawn == 0 ? (out.visible == 0 ? 1.0 : 0.0)
                                    : static_cast<double>(out.visible) / static_cast<double>(out.drawn);

    // Final image: pass 1 + pass 2, diffed against the full render.
    for (std::size_t t = 0; t < nTris; ++t) {
        scratch.triInclude[t] = scratch.clusterState[clusters.clusterOf[t]] != 0 ? 1 : 0;
    }
    ok = VisibilityIdBuffer::Render(tris, include, frame, cfg, pass) && ok;
    for (std::size_t p = 0; p < pixels; ++p) out.lostPixels += pass.ids[p] != fullIds[p] ? 1u : 0u;
    out.rasterOk = ok;
    out.lossless = ok && out.lostPixels == 0;
    return out;
}

} // namespace nosp::spatial
