// Per-Instance View Bucket (idea 37), Stage 2 Item 4: keep cones, best single variant and the reported diagnostics.
#include "nosp/pivb/ViewTable.hpp"

#include "nosp/pivb/VariantSelector.hpp"

#include <algorithm>
#include <cmath>
#include <numeric>

namespace nosp::pivb {

namespace {

constexpr double kRadToDeg = 57.29577951308232;

double Dot(Vector3 a, Vector3 b) noexcept {
    return double(a.x) * b.x + double(a.y) * b.y + double(a.z) * b.z;
}

double MinOverVariants(const ViewCostMatrix& t, std::size_t d) noexcept {
    double best = t.Ray(0, d);
    for (std::uint32_t k = 1; k < kVariantCount; ++k) best = std::min(best, t.Ray(k, d));
    return best;
}

} // namespace

void ViewCostMatrix::Resize(std::size_t count) {
    directions.resize(count);
    ray.assign(std::size_t(kVariantCount) * count, 0.0);
    cull.assign(std::size_t(kVariantCount) * count, 0.0);
    staticRay.assign(count, 0.0);
    staticCull.assign(count, 0.0);
}

double Rho(const ViewCostMatrix& table, std::uint32_t k, std::size_t d) noexcept {
    return MinOverVariants(table, d) / table.Ray(k, d);
}

bool AnalyzeViewTable(const ViewAxes& axes, const ViewCostMatrix& t, ViewTableResult& out, std::string& err) {
    out = ViewTableResult{};
    const std::size_t n = t.directions.size();
    if (n == 0 || t.ray.size() != n * kVariantCount || t.staticRay.size() != n) {
        err = "AnalyzeViewTable: empty or malformed table";
        return false;
    }
    const auto good = [](double c) { return std::isfinite(c) && c > 0.0; };
    if (!std::all_of(t.ray.begin(), t.ray.end(), good) || !std::all_of(t.staticRay.begin(), t.staticRay.end(), good)) {
        err = "AnalyzeViewTable: a cost is not finite and positive";
        return false;
    }

    // ---- keep cones ----
    std::vector<std::size_t> order(n);
    std::vector<double> dots(n);
    for (std::uint32_t k = 0; k < kVariantCount; ++k) {
        for (std::size_t d = 0; d < n; ++d) dots[d] = Dot(axes.normals[k], t.directions[d]);
        std::iota(order.begin(), order.end(), std::size_t(0));
        std::stable_sort(order.begin(), order.end(), [&](std::size_t a, std::size_t b) { return dots[a] > dots[b]; });
        std::size_t kept = 0;
        double cosTheta = 2.0;   // no qualifying prefix
        for (std::size_t i = 0; i < n; ++i) {
            if (Rho(t, k, order[i]) >= kKeepRho) ++kept;
            // A prefix is "all directions up to that angle", so it cannot end inside a run of equal angles.
            if (i + 1 < n && dots[order[i + 1]] == dots[order[i]]) continue;
            if (double(kept) >= kKeepShare * double(i + 1)) cosTheta = dots[order[i]];
        }
        if (cosTheta > 1.0) {
            out.cosKeep[k] = 1.0f;
            out.thetaDeg[k] = 0.0;
        } else {
            out.cosKeep[k] = static_cast<float>(cosTheta);
            out.thetaDeg[k] = std::acos(std::clamp(cosTheta, -1.0, 1.0)) * kRadToDeg;
        }
    }

    // ---- best single variant: lowest mean, ties take the lowest id ----
    for (std::uint32_t k = 0; k < kVariantCount; ++k) {
        double sum = 0.0;
        for (std::size_t d = 0; d < n; ++d) sum += t.Ray(k, d);
        out.meanRay[k] = sum / double(n);
        if (out.meanRay[k] < out.meanRay[out.bestSingleVariant]) out.bestSingleVariant = static_cast<std::uint8_t>(k);
    }

    // ---- diagnostics, reported only ----
    double ceiling = 0, regret = 0, nearestGain = 0, bestGain = 0, antiRegret = 0;
    for (std::size_t d = 0; d < n; ++d) {
        const double lowest = MinOverVariants(t, d);
        const std::uint8_t closest = NearestVariant(axes, t.directions[d]);
        ceiling += 1.0 - lowest / t.staticRay[d];
        regret += t.Ray(closest, d) / lowest - 1.0;
        nearestGain += 1.0 - t.Ray(closest, d) / t.staticRay[d];
        bestGain += 1.0 - t.Ray(out.bestSingleVariant, d) / t.staticRay[d];
        antiRegret += t.Ray(AntipodeOf(axes, closest), d) / t.Ray(closest, d) - 1.0;
    }
    out.ceilingGain = ceiling / double(n);
    out.nearestRegret = regret / double(n);
    out.nearestGain = nearestGain / double(n);
    out.bestSingleGain = bestGain / double(n);
    out.antipodalRegret = antiRegret / double(n);
    double antiDiff = 0;
    std::uint32_t pairs = 0;
    for (std::uint32_t k = 0; k < kVariantCount; ++k) {
        const std::uint32_t a = AntipodeOf(axes, k);
        if (a <= k) continue;   // each of the 6 pairs once
        ++pairs;
        for (std::size_t d = 0; d < n; ++d) antiDiff += std::fabs(t.Ray(k, d) / t.Ray(a, d) - 1.0);
    }
    out.antipodalDiff = pairs ? antiDiff / (double(pairs) * double(n)) : 0.0;
    return true;
}

std::vector<CellVertex> MakeCellVertices(const ViewAxes& axes) {
    // Three mutually adjacent normals meet at one vertex. Adjacent: dot = cos 63.435 degrees = 1 / sqrt(5).
    const double adjacent = 1.0 / std::sqrt(5.0);
    const auto isAdjacent = [&](std::uint32_t a, std::uint32_t b) {
        return std::fabs(Dot(axes.normals[a], axes.normals[b]) - adjacent) < 1e-3;
    };
    std::vector<CellVertex> out;
    for (std::uint32_t a = 0; a < kVariantCount; ++a) {
        for (std::uint32_t b = a + 1; b < kVariantCount; ++b) {
            if (!isAdjacent(a, b)) continue;
            for (std::uint32_t c = b + 1; c < kVariantCount; ++c) {
                if (!isAdjacent(a, c) || !isAdjacent(b, c)) continue;
                CellVertex v;
                v.direction = Vector3Normalize(Vector3Add(Vector3Add(axes.normals[a], axes.normals[b]), axes.normals[c]));
                v.normals = {static_cast<std::uint8_t>(a), static_cast<std::uint8_t>(b), static_cast<std::uint8_t>(c)};
                out.push_back(v);
            }
        }
    }
    return out;
}

} // namespace nosp::pivb
