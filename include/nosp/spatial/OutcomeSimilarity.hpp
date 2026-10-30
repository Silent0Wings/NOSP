#pragma once

// Outcome-space similarity graph of onion anchors (onion-knn-prototype-solver sub-task
// `outcome-similarity`, plan_onion_knn_prototype_solver.md decision D2).
//
// Anchors a and b are similar when swapping their planes keeps the retention at both poses:
//   S(a, b) = [ rho(plane_b @ pose_a) >= rhoMin  AND  rho(plane_a @ pose_b) >= rhoMin ]
// with rhoMin = 0.97 by default. S is symmetric by construction and S(a, a) is not an edge.
// The graph is stored as a symmetric CSR (every undirected edge appears in both rows, each
// row sorted ascending).
//
// The lossless condenser (OutcomeCondenser.hpp) does NOT compute this: it tests the k-NN vote
// of a kept set against each anchor, never the pairwise plane swap. This graph is a separate,
// explicit view used for diagnostics (degree, connected components) and to ask which anchors
// have a kept similar neighbour (CoveredByKept).
//
// rho source: either any callable (Build with SimilarityRhoFn) or a RetentionMatrix (the matrix
// overload; non-flat pose -> Rho(), flat pose -> 1 when Covers() else -inf, the same convention
// as neural::EffectiveRetention). An anchor without a plane (kNoSimilarityPlane) gets no edge.

#include "nosp/spatial/RetentionMatrix.hpp"

#include <cstddef>
#include <cstdint>
#include <functional>
#include <iosfwd>
#include <span>
#include <vector>

namespace nosp::spatial {

inline constexpr float kSimilarityRhoMinDefault = 0.97f;
inline constexpr std::uint16_t kNoSimilarityPlane = 0xFFFFu;

/// Symmetric adjacency in CSR form. Row a lists its neighbours in col[rowPtr[a] .. rowPtr[a+1]).
struct OutcomeSimilarityGraph {
    std::uint32_t n = 0;
    std::vector<std::uint64_t> rowPtr;  ///< size n + 1 (empty for a default-constructed graph)
    std::vector<std::uint32_t> col;     ///< size 2 * edges

    [[nodiscard]] std::uint64_t EdgeCount() const noexcept { return col.size() / 2; }
    [[nodiscard]] std::uint32_t Degree(std::uint32_t a) const noexcept {
        return static_cast<std::uint32_t>(rowPtr[a + 1] - rowPtr[a]);
    }
    [[nodiscard]] std::span<const std::uint32_t> Neighbours(std::uint32_t a) const noexcept {
        return { col.data() + rowPtr[a], static_cast<std::size_t>(rowPtr[a + 1] - rowPtr[a]) };
    }
    /// Binary search in the sorted row.
    [[nodiscard]] bool HasEdge(std::uint32_t a, std::uint32_t b) const noexcept;
};

/// rho of the plane of anchor `other` evaluated at the pose of anchor `anchor`.
using SimilarityRhoFn = std::function<float(std::uint32_t anchor, std::uint32_t other)>;

/// Builds the graph over n anchors; an edge needs rho(a, b) >= rhoMin and rho(b, a) >= rhoMin
/// (NaN never passes). `hasPlane` (empty = all anchors have one) marks anchors without a plane,
/// which get no edges. O(n^2) rho evaluations.
/// @throws std::invalid_argument when hasPlane is non-empty with a size other than n.
[[nodiscard]] OutcomeSimilarityGraph BuildOutcomeSimilarity(std::uint32_t n, const SimilarityRhoFn& rho,
                                                            float rhoMin = kSimilarityRhoMinDefault,
                                                            std::span<const std::uint8_t> hasPlane = {});

/// Matrix overload: anchor i sits at retention-matrix pose poses[i] and carries axis candidate
/// planes[i] (kNoSimilarityPlane = none). rho(a, b) = matrix at (poses[a], planes[b]).
/// @throws std::invalid_argument on a size mismatch or an out-of-range pose / candidate.
[[nodiscard]] OutcomeSimilarityGraph BuildOutcomeSimilarity(const RetentionMatrix& matrix,
                                                            std::span<const std::uint32_t> poses,
                                                            std::span<const std::uint16_t> planes,
                                                            float rhoMin = kSimilarityRhoMinDefault);

/// Connected components; labels are 0.. in order of each component's lowest anchor index.
struct SimilarityComponents {
    std::uint32_t count = 0;
    std::vector<std::uint32_t> label;  ///< [n]
    std::vector<std::uint32_t> size;   ///< [count]
};
[[nodiscard]] SimilarityComponents ConnectedComponents(const OutcomeSimilarityGraph& g);

struct SimilarityStats {
    std::uint32_t n = 0;
    std::uint64_t edges = 0;
    std::uint32_t isolated = 0;  ///< degree 0
    std::uint32_t minDegree = 0;
    std::uint32_t maxDegree = 0;
    double meanDegree = 0.0;
    std::uint32_t components = 0;
    std::uint32_t largestComponent = 0;
};
[[nodiscard]] SimilarityStats ComputeSimilarityStats(const OutcomeSimilarityGraph& g,
                                                     const SimilarityComponents& cc);

/// covered[a] = 1 when a is in `kept` or has a similar neighbour in `kept`: a kept plane can
/// replace the plane of a at rho >= rhoMin in both directions. `kept` holds anchor indices.
/// @throws std::invalid_argument on an out-of-range kept index.
[[nodiscard]] std::vector<std::uint8_t> CoveredByKept(const OutcomeSimilarityGraph& g,
                                                      std::span<const std::uint32_t> kept);

/// One row per anchor: anchor,record_id,degree,component,component_size,neighbours
/// (neighbours = anchor indices separated by single spaces). recordIds may be empty (then the
/// anchor index is written). LF line endings, ascending anchor order.
void WriteSimilarityCsv(std::ostream& out, const OutcomeSimilarityGraph& g, const SimilarityComponents& cc,
                        std::span<const std::uint32_t> recordIds = {});

} // namespace nosp::spatial
