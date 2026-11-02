#include "nosp/onionkm/OutcomeClusters.hpp"

#include "nosp/spatial/SwapBucket.hpp"

#include <algorithm>
#include <cstddef>
#include <limits>
#include <numeric>

namespace nosp::onionkm {

namespace {

/// Union-find with the lowest id as the root, so component order is deterministic.
std::uint32_t FindRoot(std::vector<std::uint32_t>& parent, std::uint32_t a) {
    while (parent[a] != a) {
        parent[a] = parent[parent[a]];
        a = parent[a];
    }
    return a;
}

void Unite(std::vector<std::uint32_t>& parent, std::uint32_t a, std::uint32_t b) {
    const std::uint32_t ra = FindRoot(parent, a);
    const std::uint32_t rb = FindRoot(parent, b);
    if (ra < rb) {
        parent[rb] = ra;
    } else {
        parent[ra] = rb;
    }
}

} // namespace

std::vector<double> BuildServingLoss(std::span<const Costs> costs, std::span<const float> sah, float epsilonFlat,
                                     float retention) {
    const std::size_t n = costs.size();
    std::vector<std::uint16_t> winners(n);
    for (std::size_t i = 0; i < n; ++i) winners[i] = neural::CostVectorWinner(costs[i]);

    std::vector<double> d(n * n, 0.0);
    for (std::size_t i = 0; i < n; ++i) {
        for (std::size_t s = 0; s < n; ++s) {
            if (i == s) continue;
            const float rho = neural::EffectiveRetention(costs[s], sah[s], winners[i], epsilonFlat, retention);
            // Written so a NaN retention counts as the full loss.
            const double kept = rho > 0.0f ? std::min(static_cast<double>(rho), 1.0) : 0.0;
            d[i * n + s] = 1.0 - kept;
        }
    }
    return d;
}

bool ClusterOutcomes(std::span<const neural::PoseKey> keys, std::span<const Costs> costs, std::span<const float> sah,
                     const ClusterConfig& cfg, ClusterResult& out, std::string& err) {
    out = ClusterResult{};
    if (keys.size() != costs.size() || keys.size() != sah.size()) {
        err = "keys, costs and sah must have the same size";
        return false;
    }
    if (cfg.clusters == 0 || cfg.graphNeighbours == 0) {
        err = "clusters and graphNeighbours must be >= 1";
        return false;
    }

    // Anchors with a valid plane, in input order.
    std::vector<std::uint32_t> valid;
    valid.reserve(keys.size());
    for (std::uint32_t a = 0; a < keys.size(); ++a) {
        if (neural::CostVectorWinner(costs[a]) != neural::kNoPlane) valid.push_back(a);
    }
    out.clusterOf.assign(keys.size(), kNoCluster);
    out.excludedNoPlane = static_cast<std::uint32_t>(keys.size() - valid.size());
    const std::uint32_t n = static_cast<std::uint32_t>(valid.size());
    if (cfg.clusters > n) {
        err = "clusters " + std::to_string(cfg.clusters) + " exceeds the " + std::to_string(n) +
              " anchors with a valid plane";
        return false;
    }

    std::vector<neural::PoseKey> validKeys(n);
    std::vector<Costs> validCosts(n);
    std::vector<float> validSah(n);
    for (std::uint32_t v = 0; v < n; ++v) {
        validKeys[v] = keys[valid[v]];
        validCosts[v] = costs[valid[v]];
        validSah[v] = sah[valid[v]];
    }

    const std::vector<double> d = BuildServingLoss(validCosts, validSah, cfg.epsilonFlat, cfg.retention);
    const spatial::PamResult pam = spatial::KMedoids(d, n, cfg.clusters);
    if (pam.medoids.size() != cfg.clusters || pam.assignment.size() != n) {
        err = "k-medoids selection failed";
        return false;
    }
    out.pamCost = pam.totalCost;
    std::vector<bool> used(cfg.clusters, false);
    for (std::uint32_t v = 0; v < n; ++v) {
        out.clusterOf[valid[v]] = pam.assignment[v];
        used[pam.assignment[v]] = true;
    }
    out.clustersUsed = static_cast<std::uint32_t>(std::count(used.begin(), used.end(), true));

    // Pose-connected components inside each cluster.
    std::vector<std::uint32_t> parent(n);
    std::iota(parent.begin(), parent.end(), 0u);
    const neural::PoseKnnIndex index{ std::span<const neural::PoseKey>(validKeys) };
    const std::uint32_t queryK = cfg.graphNeighbours + 1;  // The anchor finds itself first.
    std::vector<neural::KnnHit> hits(queryK);
    for (std::uint32_t v = 0; v < n; ++v) {
        const std::uint32_t found = index.Query(validKeys[v], queryK, hits);
        for (std::uint32_t h = 0; h < found; ++h) {
            if (hits[h].id != v && pam.assignment[hits[h].id] == pam.assignment[v]) Unite(parent, v, hits[h].id);
        }
    }

    std::vector<std::vector<std::uint32_t>> components(n);
    for (std::uint32_t v = 0; v < n; ++v) components[FindRoot(parent, v)].push_back(v);

    for (const std::vector<std::uint32_t>& members : components) {
        if (members.empty()) continue;
        std::uint32_t best = members.front();
        double bestLoss = std::numeric_limits<double>::infinity();
        for (const std::uint32_t i : members) {
            double loss = 0.0;
            for (const std::uint32_t s : members) loss += d[std::size_t{ i } * n + s];
            if (loss < bestLoss) {  // Members ascend, so ties keep the lowest anchor.
                bestLoss = loss;
                best = i;
            }
        }
        PrototypePick pick;
        pick.anchor = valid[best];
        pick.cluster = pam.assignment[best];
        pick.componentSize = static_cast<std::uint32_t>(members.size());
        out.prototypes.push_back(pick);
    }
    std::sort(out.prototypes.begin(), out.prototypes.end(),
              [](const PrototypePick& a, const PrototypePick& b) { return a.anchor < b.anchor; });
    return true;
}

} // namespace nosp::onionkm
