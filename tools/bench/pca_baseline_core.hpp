#pragma once

// PCA baseline row for a labelled dataset (backlog `baseline-rows`). A PCA plane is
// oriented, so it is not one of the 153 axis cells in a dataset's cost vector and
// HeadroomAudit cannot read it from the file: it has to be built and traced.
//
// The plane is the mesh's principal axis through the median triangle centroid, the
// same rule PCAOrientedIndex uses at its root. Shared by nosp_pca_baseline_row and its
// test. The statistics match HeadroomAudit's Summarize, so the rows are comparable;
// the test pins that against CellRatioStats.

#include "nosp/spatial/HeadroomAudit.hpp"
#include "nosp/spatial/MeshSplitter.hpp"
#include "nosp/spatial/SplitFamily.hpp"

#include <algorithm>
#include <cmath>
#include <cstddef>
#include <span>
#include <vector>

namespace nosp::bench {

/// False when the mesh has no usable principal axis.
[[nodiscard]] inline bool PcaMedianPlane(std::span<const spatial::Triangle> tris, spatial::SplitPlane& out) {
    const spatial::PcaFrame frame = spatial::ComputePcaFrame(tris);
    if (!frame.valid) return false;
    std::vector<float> proj;
    proj.reserve(tris.size());
    for (const spatial::Triangle& t : tris) {
        const float cx = (t.v0.x + t.v1.x + t.v2.x) / 3.0f;
        const float cy = (t.v0.y + t.v1.y + t.v2.y) / 3.0f;
        const float cz = (t.v0.z + t.v1.z + t.v2.z) / 3.0f;
        proj.push_back(cx * frame.axis0.x + cy * frame.axis0.y + cz * frame.axis0.z);
    }
    const auto mid = proj.begin() + static_cast<std::ptrdiff_t>(proj.size() / 2u);
    std::nth_element(proj.begin(), mid, proj.end());
    out = spatial::SplitPlane::Oriented(frame.axis0, *mid);
    return true;
}

/// Linear-interpolated percentile (HeadroomAudit's convention).
[[nodiscard]] inline double RatioPercentile(std::vector<double> v, double pct) {
    if (v.empty()) return 0.0;
    std::sort(v.begin(), v.end());
    const double pos = (pct / 100.0) * static_cast<double>(v.size() - 1u);
    const std::size_t lo = static_cast<std::size_t>(std::floor(pos));
    const std::size_t hi = std::min(lo + 1u, v.size() - 1u);
    return v[lo] + (v[hi] - v[lo]) * (pos - static_cast<double>(lo));
}

/// RatioStats over finite ratios; non-finite ones are counted and dropped.
[[nodiscard]] inline spatial::RatioStats SummarizeRatios(std::span<const double> ratios) {
    spatial::RatioStats s;
    std::vector<double> finite;
    finite.reserve(ratios.size());
    for (const double r : ratios) {
        if (std::isfinite(r)) finite.push_back(r);
        else ++s.nonFinite;
    }
    s.n = finite.size();
    if (finite.empty()) return s;
    double sum = 0.0;
    std::size_t beats = 0u;
    std::size_t beats1 = 0u;
    for (const double r : finite) {
        sum += r;
        if (r <= 1.0) ++beats;
        if (r <= 0.99) ++beats1;
    }
    const double n = static_cast<double>(finite.size());
    s.mean = sum / n;
    s.median = RatioPercentile(finite, 50.0);
    s.p10 = RatioPercentile(finite, 10.0);
    s.p90 = RatioPercentile(finite, 90.0);
    s.beatsSahPct = 100.0 * static_cast<double>(beats) / n;
    s.beatsSahBy1PctPct = 100.0 * static_cast<double>(beats1) / n;
    return s;
}

} // namespace nosp::bench
