#include "nosp/spatial/OutcomeSimilarity.hpp"

#include <algorithm>
#include <limits>
#include <ostream>
#include <stdexcept>

// Outcome-space similarity graph; the contract is the comment block of OutcomeSimilarity.hpp.

namespace nosp::spatial {

bool OutcomeSimilarityGraph::HasEdge(std::uint32_t a, std::uint32_t b) const noexcept {
    if (a >= n || b >= n) {
        return false;
    }
    const auto row = Neighbours(a);
    return std::binary_search(row.begin(), row.end(), b);
}

OutcomeSimilarityGraph BuildOutcomeSimilarity(std::uint32_t n, const SimilarityRhoFn& rho, float rhoMin,
                                              std::span<const std::uint8_t> hasPlane) {
    if (!hasPlane.empty() && hasPlane.size() != n) {
        throw std::invalid_argument("BuildOutcomeSimilarity: hasPlane must be empty or hold one flag per anchor");
    }
    const auto planeOf = [&](std::uint32_t a) { return hasPlane.empty() || hasPlane[a] != 0; };

    // The outer loop visits a ascending and the inner b ascending (b > a), so every row receives
    // its smaller neighbours first (as b of earlier rows) and its larger ones later: rows stay sorted.
    std::vector<std::vector<std::uint32_t>> rows(n);
    for (std::uint32_t a = 0; a < n; ++a) {
        if (!planeOf(a)) {
            continue;
        }
        for (std::uint32_t b = a + 1; b < n; ++b) {
            if (!planeOf(b)) {
                continue;
            }
            // NaN fails both comparisons, so an undefined rho never makes an edge.
            if (rho(a, b) >= rhoMin && rho(b, a) >= rhoMin) {
                rows[a].push_back(b);
                rows[b].push_back(a);
            }
        }
    }

    OutcomeSimilarityGraph g;
    g.n = n;
    g.rowPtr.assign(static_cast<std::size_t>(n) + 1, 0);
    for (std::uint32_t a = 0; a < n; ++a) {
        g.rowPtr[a + 1] = g.rowPtr[a] + rows[a].size();
    }
    g.col.reserve(static_cast<std::size_t>(g.rowPtr[n]));
    for (std::uint32_t a = 0; a < n; ++a) {
        g.col.insert(g.col.end(), rows[a].begin(), rows[a].end());
    }
    return g;
}

OutcomeSimilarityGraph BuildOutcomeSimilarity(const RetentionMatrix& matrix, std::span<const std::uint32_t> poses,
                                              std::span<const std::uint16_t> planes, float rhoMin) {
    if (poses.size() != planes.size()) {
        throw std::invalid_argument("BuildOutcomeSimilarity: poses and planes must have one entry per anchor");
    }
    std::vector<std::uint8_t> hasPlane(poses.size(), 0);
    for (std::size_t i = 0; i < poses.size(); ++i) {
        if (poses[i] >= matrix.PoseCount()) {
            throw std::invalid_argument("BuildOutcomeSimilarity: pose index out of range");
        }
        if (planes[i] != kNoSimilarityPlane) {
            if (planes[i] >= matrix.CandidateCount()) {
                throw std::invalid_argument("BuildOutcomeSimilarity: candidate index out of range");
            }
            hasPlane[i] = 1;
        }
    }
    const auto rho = [&](std::uint32_t anchor, std::uint32_t other) -> float {
        const std::uint32_t pose = poses[anchor];
        const std::uint32_t cand = planes[other];
        if (matrix.IsFlat(pose)) {
            return matrix.Covers(pose, cand) ? 1.0f : -std::numeric_limits<float>::infinity();
        }
        return matrix.Rho(pose, cand);
    };
    return BuildOutcomeSimilarity(static_cast<std::uint32_t>(poses.size()), rho, rhoMin, hasPlane);
}

SimilarityComponents ConnectedComponents(const OutcomeSimilarityGraph& g) {
    constexpr std::uint32_t kUnset = std::numeric_limits<std::uint32_t>::max();
    SimilarityComponents cc;
    cc.label.assign(g.n, kUnset);
    std::vector<std::uint32_t> stack;
    for (std::uint32_t root = 0; root < g.n; ++root) {
        if (cc.label[root] != kUnset) {
            continue;
        }
        const std::uint32_t id = cc.count++;
        cc.size.push_back(0);
        cc.label[root] = id;
        stack.push_back(root);
        while (!stack.empty()) {
            const std::uint32_t a = stack.back();
            stack.pop_back();
            ++cc.size[id];
            for (const std::uint32_t b : g.Neighbours(a)) {
                if (cc.label[b] == kUnset) {
                    cc.label[b] = id;
                    stack.push_back(b);
                }
            }
        }
    }
    return cc;
}

SimilarityStats ComputeSimilarityStats(const OutcomeSimilarityGraph& g, const SimilarityComponents& cc) {
    SimilarityStats s;
    s.n = g.n;
    s.edges = g.EdgeCount();
    s.components = cc.count;
    for (const std::uint32_t sz : cc.size) {
        s.largestComponent = std::max(s.largestComponent, sz);
    }
    if (g.n == 0) {
        return s;
    }
    s.minDegree = std::numeric_limits<std::uint32_t>::max();
    for (std::uint32_t a = 0; a < g.n; ++a) {
        const std::uint32_t d = g.Degree(a);
        s.minDegree = std::min(s.minDegree, d);
        s.maxDegree = std::max(s.maxDegree, d);
        s.isolated += (d == 0) ? 1u : 0u;
    }
    s.meanDegree = static_cast<double>(g.col.size()) / static_cast<double>(g.n);
    return s;
}

std::vector<std::uint8_t> CoveredByKept(const OutcomeSimilarityGraph& g, std::span<const std::uint32_t> kept) {
    std::vector<std::uint8_t> covered(g.n, 0);
    for (const std::uint32_t k : kept) {
        if (k >= g.n) {
            throw std::invalid_argument("CoveredByKept: kept index out of range");
        }
        covered[k] = 1;
        for (const std::uint32_t b : g.Neighbours(k)) {
            covered[b] = 1;
        }
    }
    return covered;
}

void WriteSimilarityCsv(std::ostream& out, const OutcomeSimilarityGraph& g, const SimilarityComponents& cc,
                        std::span<const std::uint32_t> recordIds) {
    out << "anchor,record_id,degree,component,component_size,neighbours\n";
    for (std::uint32_t a = 0; a < g.n; ++a) {
        const std::uint32_t rid = recordIds.empty() ? a : recordIds[a];
        out << a << ',' << rid << ',' << g.Degree(a) << ',' << cc.label[a] << ',' << cc.size[cc.label[a]] << ',';
        bool first = true;
        for (const std::uint32_t b : g.Neighbours(a)) {
            if (!first) {
                out << ' ';
            }
            out << b;
            first = false;
        }
        out << '\n';
    }
}

} // namespace nosp::spatial
