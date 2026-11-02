// k-means Bucket Gate (idea 35), Stage 3 Item 1: kbg_kmeans.
#include "nosp/kbg/KMeans.hpp"

#include <cmath>
#include <cstdint>
#include <cstdio>
#include <limits>
#include <string>
#include <vector>

using namespace nosp::kbg;

namespace {

int g_checks = 0, g_fail = 0;
#define CHECK(c)                                                                                \
    do {                                                                                        \
        ++g_checks;                                                                             \
        if (!(c)) { ++g_fail; std::fprintf(stderr, "FAIL %s:%d: %s\n", __FILE__, __LINE__, #c); } \
    } while (0)

// A 2-D point; dimensions 2..23 stay zero.
GateFeatures Pt(double x, double y) {
    GateFeatures g{};
    g[0] = x;
    g[1] = y;
    return g;
}

KMeansConfig Cfg(std::uint32_t k, std::uint32_t restarts, std::uint64_t seed) {
    KMeansConfig c{};
    c.k = k;
    c.restarts = restarts;
    c.seed = seed;
    return c;
}

bool Same(const KMeansResult& a, const KMeansResult& b) {
    return a.centroids == b.centroids && a.assignment == b.assignment && a.memberDistance == b.memberDistance &&
           a.inertia == b.inertia && a.iterations == b.iterations && a.bestRestart == b.bestRestart;
}

// Sum of squared distances to the two cluster means for the partition in `mask` (bit i set = row i in cluster 1).
// Both clusters must be non-empty.
double PartitionSse(const std::vector<GateFeatures>& rows, std::uint32_t mask) {
    const std::uint32_t n = static_cast<std::uint32_t>(rows.size());
    double total = 0.0;
    for (std::uint32_t c = 0; c < 2; ++c) {
        GateFeatures mean{};
        std::uint32_t cnt = 0;
        for (std::uint32_t i = 0; i < n; ++i) {
            if (((mask >> i) & 1u) != c) continue;
            ++cnt;
            for (std::size_t d = 0; d < kGateFeatureDims; ++d) mean[d] += rows[i][d];
        }
        for (std::size_t d = 0; d < kGateFeatureDims; ++d) mean[d] /= static_cast<double>(cnt);
        for (std::uint32_t i = 0; i < n; ++i) {
            if (((mask >> i) & 1u) != c) continue;
            for (std::size_t d = 0; d < kGateFeatureDims; ++d) {
                const double t = rows[i][d] - mean[d];
                total += t * t;
            }
        }
    }
    return total;
}

double BestPartitionSse(const std::vector<GateFeatures>& rows) {
    const std::uint32_t n = static_cast<std::uint32_t>(rows.size());
    const std::uint32_t full = (1u << n) - 1u;
    double best = std::numeric_limits<double>::infinity();
    for (std::uint32_t mask = 1; mask < full; ++mask) {
        const double v = PartitionSse(rows, mask);
        if (v < best) best = v;
    }
    return best;
}

double SumSquaredMembers(const KMeansResult& r) {
    double s = 0.0;
    for (double d : r.memberDistance) s += d * d;
    return s;
}

} // namespace

int main() {
    // 3 well-separated blobs are recovered exactly (row i belongs to blob i % 3).
    {
        const double centres[3][2] = {{0.0, 0.0}, {100.0, 0.0}, {0.0, 100.0}};
        std::vector<GateFeatures> rows;
        for (std::uint32_t i = 0; i < 15; ++i) {
            const std::uint32_t b = i % 3;
            const double dx = (static_cast<double>((i / 3) % 5) - 2.0) * 0.1;
            const double dy = (static_cast<double>((i * 7) % 5) - 2.0) * 0.1;
            rows.push_back(Pt(centres[b][0] + dx, centres[b][1] + dy));
        }
        KMeansResult r;
        std::string err;
        CHECK(FitKMeans(rows, Cfg(3, 4, 7), r, err));
        CHECK(r.centroids.size() == 3);
        CHECK(r.assignment.size() == rows.size());
        CHECK(r.memberDistance.size() == rows.size());
        CHECK(r.bestRestart < 4);

        bool exact = true;
        for (std::size_t i = 0; i < rows.size(); ++i) {
            for (std::size_t j = i + 1; j < rows.size(); ++j) {
                const bool sameBlob = (i % 3) == (j % 3);
                const bool sameCluster = r.assignment[i] == r.assignment[j];
                if (sameBlob != sameCluster) exact = false;
            }
        }
        CHECK(exact);

        for (std::size_t c = 0; c < r.centroids.size(); ++c) {
            double nearest = std::numeric_limits<double>::infinity();
            for (const auto& ctr : centres) {
                const double dx = r.centroids[c][0] - ctr[0];
                const double dy = r.centroids[c][1] - ctr[1];
                const double d = std::sqrt(dx * dx + dy * dy);
                if (d < nearest) nearest = d;
            }
            CHECK(nearest < 1.0);
        }
        CHECK(std::fabs(r.inertia - SumSquaredMembers(r)) < 1e-9);
    }

    // Same seed gives identical centroids, assignments, distances, inertia and iteration count; a new seed still runs.
    {
        std::vector<GateFeatures> rows;
        for (std::uint32_t i = 0; i < 60; ++i) {
            GateFeatures g{};
            g[0] = static_cast<double>((i * 37) % 101) / 10.0;
            g[1] = static_cast<double>((i * 53) % 97) / 10.0;
            g[5] = static_cast<double>((i * 11) % 7);
            rows.push_back(g);
        }
        KMeansResult a, b, c;
        std::string err;
        CHECK(FitKMeans(rows, Cfg(5, 3, 99), a, err));
        CHECK(FitKMeans(rows, Cfg(5, 3, 99), b, err));
        CHECK(Same(a, b));
        CHECK(FitKMeans(rows, Cfg(5, 3, 100), c, err));
        CHECK(c.assignment.size() == rows.size());
    }

    // Empty clusters: four distinct locations, each repeated three times, k = 4. k-means++ takes one row per
    // location (rows at a chosen location have zero D^2 weight), so no cluster may end empty, for any seed.
    {
        std::vector<GateFeatures> rows;
        const double px[4] = {0.0, 10.0, 0.0, 10.0};
        const double py[4] = {0.0, 0.0, 10.0, 10.0};
        for (std::size_t i = 0; i < 4; ++i) {
            for (std::uint32_t rep = 0; rep < 3; ++rep) rows.push_back(Pt(px[i], py[i]));
        }
        bool allNonEmpty = true;
        for (std::uint64_t seed = 1; seed <= 30; ++seed) {
            KMeansResult r;
            std::string err;
            CHECK(FitKMeans(rows, Cfg(4, 1, seed), r, err));
            std::vector<std::uint32_t> cnt(4, 0u);
            for (std::uint32_t a : r.assignment) ++cnt[a];
            for (std::uint32_t c : cnt) {
                if (c == 0) allNonEmpty = false;
            }
            CHECK(r.inertia < 1e-12);   // every cluster is one location
        }
        CHECK(allNonEmpty);
    }

    // Fewer distinct locations than k: {A, A, B}, k = 3. Whatever the seed, the third centre duplicates A, so its
    // cluster is empty and RepairEmpty runs. A repaired row ties back to the lower id, so the loop ends at
    // maxIterations with that cluster still empty. The result stays valid: the stale centroid equals a lower-id
    // centroid, so it can never win a NearestCentroid tie.
    {
        const std::vector<GateFeatures> rows{Pt(0.0, 0.0), Pt(0.0, 0.0), Pt(5.0, 5.0)};
        for (std::uint64_t seed = 1; seed <= 10; ++seed) {
            KMeansConfig cfg = Cfg(3, 1, seed);
            cfg.maxIterations = 5;
            KMeansResult r;
            std::string err;
            CHECK(FitKMeans(rows, cfg, r, err));
            CHECK(r.iterations == 5);
            CHECK(r.inertia < 1e-12);
            std::vector<std::uint32_t> cnt(3, 0u);
            for (std::size_t i = 0; i < rows.size(); ++i) {
                ++cnt[r.assignment[i]];
                CHECK(r.centroids[r.assignment[i]] == rows[i]);
                double dist = 0.0;
                CHECK(NearestCentroid(r.centroids, rows[i], dist) == r.assignment[i]);
                CHECK(dist < 1e-12);
            }
            CHECK(cnt[2] == 0);
            CHECK(r.centroids[2] == rows[0]);
        }
    }

    // k = 1 gives the mean, every row in cluster 0, and inertia = sum of squared deviations.
    {
        std::vector<GateFeatures> rows;
        for (std::uint32_t i = 0; i < 10; ++i) {
            rows.push_back(Pt(static_cast<double>(i) * 1.5, static_cast<double>((i * i) % 7)));
        }
        double mx = 0.0, my = 0.0;
        for (const GateFeatures& g : rows) {
            mx += g[0];
            my += g[1];
        }
        mx /= 10.0;
        my /= 10.0;
        KMeansResult r;
        std::string err;
        CHECK(FitKMeans(rows, Cfg(1, 2, 5), r, err));
        CHECK(r.centroids.size() == 1);
        CHECK(std::fabs(r.centroids[0][0] - mx) < 1e-9);
        CHECK(std::fabs(r.centroids[0][1] - my) < 1e-9);
        for (std::uint32_t a : r.assignment) CHECK(a == 0u);
        double sse = 0.0;
        for (const GateFeatures& g : rows) {
            sse += (g[0] - mx) * (g[0] - mx) + (g[1] - my) * (g[1] - my);
        }
        CHECK(std::fabs(r.inertia - sse) < 1e-9);
    }

    // Refusals: empty rows, k = 0, k > n, restarts = 0. k = n is allowed.
    {
        const std::vector<GateFeatures> rows{Pt(0.0, 0.0), Pt(1.0, 1.0)};
        const std::vector<GateFeatures> none;
        KMeansResult r;
        std::string err;
        CHECK(!FitKMeans(none, Cfg(1, 1, 1), r, err));
        CHECK(!err.empty());
        CHECK(!FitKMeans(rows, Cfg(0, 1, 1), r, err));
        CHECK(!err.empty());
        CHECK(!FitKMeans(rows, Cfg(3, 1, 1), r, err));
        CHECK(!err.empty());
        CHECK(!FitKMeans(rows, Cfg(1, 0, 1), r, err));
        CHECK(!err.empty());
        CHECK(FitKMeans(rows, Cfg(2, 1, 1), r, err));
        CHECK(r.centroids.size() == 2);
    }

    // NearestCentroid: ties go to the lowest id; a strict winner is returned with its distance.
    {
        const std::vector<GateFeatures> cs{Pt(1.0, 0.0), Pt(-1.0, 0.0), Pt(0.0, 5.0)};
        double d = -1.0;
        CHECK(NearestCentroid(cs, Pt(0.0, 0.0), d) == 0u);   // tie between 0 and 1
        CHECK(std::fabs(d - 1.0) < 1e-12);

        const std::vector<GateFeatures> dup{Pt(2.0, 0.0), Pt(2.0, 0.0), Pt(9.0, 9.0)};
        CHECK(NearestCentroid(dup, Pt(0.0, 0.0), d) == 0u);  // identical centroids: lowest id
        CHECK(std::fabs(d - 2.0) < 1e-12);

        CHECK(NearestCentroid(cs, Pt(0.0, 4.9), d) == 2u);   // strict winner
        CHECK(std::fabs(d - 0.1) < 1e-9);
    }

    // Exhaustive check: 7 rows, k = 2. The inertia must equal the best of all 2-cluster partitions.
    {
        const std::vector<GateFeatures> rows{Pt(0.0, 0.0), Pt(0.0, 1.0),  Pt(1.0, 0.0), Pt(10.0, 10.0),
                                             Pt(10.0, 11.0), Pt(11.0, 10.0), Pt(10.0, 10.5)};
        const double best = BestPartitionSse(rows);
        KMeansResult r;
        std::string err;
        CHECK(FitKMeans(rows, Cfg(2, 8, 3), r, err));
        CHECK(std::fabs(r.inertia - best) < 1e-9);
        CHECK(std::fabs(r.inertia - SumSquaredMembers(r)) < 1e-9);
        CHECK(r.bestRestart < 8);
    }

    if (g_fail) {
        std::printf("test_kmeans: %d of %d checks FAILED\n", g_fail, g_checks);
        return 1;
    }
    std::printf("test_kmeans: all %d checks passed\n", g_checks);
    return 0;
}
