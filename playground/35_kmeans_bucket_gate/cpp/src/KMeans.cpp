// k-means Bucket Gate (idea 35), Stage 2 Item 2: Lloyd with k-means++ seeding, restarts and empty-cluster repair.
#include "nosp/kbg/KMeans.hpp"

#include <algorithm>
#include <cmath>
#include <cstddef>
#include <limits>
#include <random>
#include <utility>

namespace nosp::kbg {
namespace {

constexpr double kU01Scale = 1.0 / 9007199254740992.0;   // 2^-53

// One raw mt19937_64 word -> U[0,1). std:: distributions are not used (not portable across standard libraries).
double Unit(std::mt19937_64& gen) {
    return static_cast<double>(gen() >> 11) * kU01Scale;
}

double Dist2(const GateFeatures& a, const GateFeatures& b) noexcept {
    double s = 0.0;
    for (std::size_t d = 0; d < kGateFeatureDims; ++d) {
        const double t = a[d] - b[d];
        s += t * t;
    }
    return s;
}

// Nearest centroid by squared distance; ties -> lowest id. Precondition: centroids non-empty.
std::uint32_t NearestD2(std::span<const GateFeatures> centroids, const GateFeatures& x, double& d2) noexcept {
    std::uint32_t best = 0;
    d2 = Dist2(centroids[0], x);
    for (std::size_t c = 1; c < centroids.size(); ++c) {
        const double v = Dist2(centroids[c], x);
        if (v < d2) {
            d2 = v;
            best = static_cast<std::uint32_t>(c);
        }
    }
    return best;
}

// k-means++: first centre rows[rng() % n]; each next centre by D^2 sampling. If the total weight is 0 (every row
// coincides with a chosen centre), the lowest-index row not yet chosen is taken.
void SeedPlusPlus(std::span<const GateFeatures> rows, std::uint32_t k, std::uint64_t seed,
                  std::vector<GateFeatures>& centroids) {
    const std::size_t n = rows.size();
    std::mt19937_64 gen(seed);
    std::vector<char> chosen(n, 0);
    std::vector<double> minD2(n, std::numeric_limits<double>::infinity());
    centroids.clear();

    auto take = [&](std::size_t idx) {
        chosen[idx] = 1;
        centroids.push_back(rows[idx]);
        for (std::size_t i = 0; i < n; ++i) minD2[i] = std::min(minD2[i], Dist2(rows[i], rows[idx]));
    };

    take(static_cast<std::size_t>(gen() % static_cast<std::uint64_t>(n)));
    for (std::uint32_t c = 1; c < k; ++c) {
        double total = 0.0;
        for (std::size_t i = 0; i < n; ++i) total += minD2[i];

        std::size_t pick = n;
        if (total > 0.0) {
            const double u = Unit(gen) * total;
            double cum = 0.0;
            std::size_t lastPositive = n;
            for (std::size_t i = 0; i < n && pick == n; ++i) {
                if (minD2[i] > 0.0) {
                    lastPositive = i;
                    cum += minD2[i];
                    if (u < cum) pick = i;
                }
            }
            if (pick == n) pick = lastPositive;   // rounding guard; lastPositive is valid because total > 0
        } else {
            for (std::size_t i = 0; i < n; ++i) {
                if (!chosen[i]) {
                    pick = i;
                    break;
                }
            }
        }
        // pick < n: k <= n is validated by FitKMeans, so an unchosen row always exists when total == 0.
        take(pick);
    }
}

// Assigns every row to its nearest centroid and stores the squared distance per row. True if any assignment changed.
bool AssignAll(std::span<const GateFeatures> rows, std::span<const GateFeatures> centroids,
               std::vector<std::uint32_t>& assignment, std::vector<double>& d2) {
    bool changed = false;
    for (std::size_t i = 0; i < rows.size(); ++i) {
        double v = 0.0;
        const std::uint32_t id = NearestD2(centroids, rows[i], v);
        if (id != assignment[i]) changed = true;
        assignment[i] = id;
        d2[i] = v;
    }
    return changed;
}

// Mean of each non-empty cluster. Empty clusters keep their old centroid until RepairEmpty runs.
void UpdateMeans(std::span<const GateFeatures> rows, const std::vector<std::uint32_t>& assignment,
                 std::vector<GateFeatures>& centroids, std::vector<GateFeatures>& sums,
                 std::vector<std::uint32_t>& counts) {
    std::fill(sums.begin(), sums.end(), GateFeatures{});
    std::fill(counts.begin(), counts.end(), 0u);
    for (std::size_t i = 0; i < rows.size(); ++i) {
        const std::uint32_t c = assignment[i];
        ++counts[c];
        for (std::size_t d = 0; d < kGateFeatureDims; ++d) sums[c][d] += rows[i][d];
    }
    for (std::size_t c = 0; c < centroids.size(); ++c) {
        if (counts[c] == 0) continue;
        const double m = static_cast<double>(counts[c]);
        for (std::size_t d = 0; d < kGateFeatureDims; ++d) centroids[c][d] = sums[c][d] / m;
    }
}

// Each empty cluster (ascending id) is re-seeded with the row farthest from its own centroid. Candidates are rows
// whose cluster has at least 2 members, so no cluster is emptied by the move; ties -> lowest row index.
// Distances use the centroids from UpdateMeans. Returns true if any row moved.
// With k <= n, a cluster with 2 members always exists while some cluster is empty, so a candidate is always found.
bool RepairEmpty(std::span<const GateFeatures> rows, std::vector<std::uint32_t>& assignment,
                 std::vector<GateFeatures>& centroids, std::vector<std::uint32_t>& counts) {
    const std::size_t n = rows.size();
    bool moved = false;
    for (std::size_t j = 0; j < centroids.size(); ++j) {
        if (counts[j] != 0) continue;
        std::size_t best = n;
        double bestD2 = -1.0;
        for (std::size_t i = 0; i < n; ++i) {
            const std::uint32_t c = assignment[i];
            if (counts[c] <= 1) continue;
            const double v = Dist2(rows[i], centroids[c]);
            if (v > bestD2) {
                bestD2 = v;
                best = i;
            }
        }
        if (best == n) break;   // unreachable when k <= n
        --counts[assignment[best]];
        assignment[best] = static_cast<std::uint32_t>(j);
        ++counts[j];
        centroids[j] = rows[best];
        moved = true;
    }
    return moved;
}

// One Lloyd run from the seed `seed`. Fills res completely except bestRestart.
void RunOnce(std::span<const GateFeatures> rows, const KMeansConfig& cfg, std::uint64_t seed, KMeansResult& res) {
    const std::size_t n = rows.size();
    const std::size_t k = cfg.k;
    SeedPlusPlus(rows, cfg.k, seed, res.centroids);

    res.assignment.assign(n, 0u);
    res.memberDistance.assign(n, 0.0);
    std::vector<double> d2(n, 0.0);
    std::vector<GateFeatures> sums(k);
    std::vector<std::uint32_t> counts(k, 0u);

    AssignAll(rows, res.centroids, res.assignment, d2);
    res.iterations = 0;
    for (std::uint32_t it = 1; it <= cfg.maxIterations; ++it) {
        UpdateMeans(rows, res.assignment, res.centroids, sums, counts);
        const bool repaired = RepairEmpty(rows, res.assignment, res.centroids, counts);
        const bool reassigned = AssignAll(rows, res.centroids, res.assignment, d2);
        res.iterations = it;
        if (!repaired && !reassigned) break;
    }

    // d2 was produced by the last AssignAll, so it matches the final centroids and assignment.
    double inertia = 0.0;
    for (std::size_t i = 0; i < n; ++i) {
        res.memberDistance[i] = std::sqrt(d2[i]);
        inertia += d2[i];
    }
    res.inertia = inertia;
}

} // namespace

bool FitKMeans(std::span<const GateFeatures> rows, const KMeansConfig& cfg, KMeansResult& out, std::string& err) {
    out = KMeansResult{};
    if (rows.empty()) {
        err = "k-means: no rows";
        return false;
    }
    if (cfg.k == 0) {
        err = "k-means: k must be at least 1";
        return false;
    }
    if (cfg.k > rows.size()) {
        err = "k-means: k exceeds the number of rows";
        return false;
    }
    if (cfg.restarts == 0) {
        err = "k-means: restarts must be at least 1";
        return false;
    }

    KMeansResult cur;
    for (std::uint32_t r = 0; r < cfg.restarts; ++r) {
        RunOnce(rows, cfg, cfg.seed + r, cur);
        cur.bestRestart = r;
        if (r == 0 || cur.inertia < out.inertia) std::swap(out, cur);   // strict <: ties keep the lower r
    }
    err.clear();
    return true;
}

std::uint32_t NearestCentroid(std::span<const GateFeatures> centroids, const GateFeatures& x, double& dist) noexcept {
    if (centroids.empty()) {
        dist = 0.0;
        return 0;
    }
    double d2 = 0.0;
    const std::uint32_t id = NearestD2(centroids, x, d2);
    dist = std::sqrt(d2);
    return id;
}

} // namespace nosp::kbg
