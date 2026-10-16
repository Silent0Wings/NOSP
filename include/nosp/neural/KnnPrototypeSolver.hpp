#pragma once

// kNN prototype solver (onion-knn-prototype-solver, plan_onion_knn_prototype_solver.md
// section 4.4, playground idea 32): a Tier 0.5 plane-bin cache in front of ONNX.
//
// The prototypes are the anchors kept by spatial::CondenseOutcome. Each keeps its pose
// key, its plane-bin label (its cost-vector winner), its measured 153-entry cost
// vector and its SAH cost. The Voronoi cell of a prototype is the set of poses whose
// nearest prototype it is.
//
// Lookup = KnnConfidenceGate::Decide over the prototype index (held plane none), so
// the hit rule is the idea-29 rule bit for bit:
//   hit iff the vote margin >= marginMin (unanimity within tau_m), and
//           s_agree = min_j rho_j(voted bin) >= agreeMin (tau_a), and
//           s_dist (k-th prototype distance / median LOO k-th distance) <= distMax (tau_d).
// planeBin is the voted bin even on a miss; prototype is the nearest prototype
// (the Voronoi cell owner).
//
// .nospknn v1 layout (host byte order, little-endian on all supported targets):
//   char[8] magic "NOSPKNN\0" · u32 version(1) · u64 meshHash · u64 provenanceHash
//   u32 k · f32 epsilonFlat · f32 retentionThreshold
//   f32 agreeMin · f32 marginMin · f32 distMax          (hit thresholds; +-inf allowed)
//   u32 count
//   count × f32 key[4] · count × u16 planeBin · count × f32 sah
//   count × f32 costs[153] (dense; the plan's "sparse top-16" is not used, so s_agree
//                           is exact for every bin) · count × u32 sourceRecordId
//   u32 crc32 (DatasetSchema ComputeCRC32) over every preceding byte

#include "nosp/neural/KnnConfidenceGate.hpp"
#include "nosp/neural/PoseKnnIndex.hpp"

#include <array>
#include <cstdint>
#include <filesystem>
#include <memory>
#include <span>
#include <vector>

namespace nosp::neural {

struct KnnLookup {
    bool hit = false;
    std::uint16_t planeBin = kNoPlane;    ///< Voted bin (kNoPlane when no prototype votes)
    std::uint32_t prototype = kNoHit;     ///< Nearest prototype (Voronoi owner); kNoHit when empty
};

/// One prototype as stored in the file.
struct KnnPrototype {
    PoseKey key{};
    std::uint16_t planeBin = kNoPlane;
    float sah = 0.0f;
    std::array<float, kKnnGateCandidates> costs{};
    std::uint32_t sourceRecordId = 0;
};

class KnnPrototypeSolver {
public:
    static constexpr std::uint32_t kVersion = 1;

    KnnPrototypeSolver() = default;
    /// Builds the prototype index and gate (allocates). thresholds.k is clamped to
    /// [1, kKnnGateMaxK]. Every planeBin must equal CostVectorWinner(costs), else
    /// std::invalid_argument (the label is derived, never free).
    KnnPrototypeSolver(std::vector<KnnPrototype> prototypes, KnnGateThresholds thresholds,
                       std::uint64_t meshHash, std::uint64_t provenanceHash);

    KnnPrototypeSolver(KnnPrototypeSolver&&) noexcept = default;
    KnnPrototypeSolver& operator=(KnnPrototypeSolver&&) noexcept = default;
    KnnPrototypeSolver(const KnnPrototypeSolver&) = delete;
    KnnPrototypeSolver& operator=(const KnnPrototypeSolver&) = delete;

    /// Load and verify. @throws std::runtime_error on bad magic, version, size, CRC,
    /// a planeBin that is not its cost-vector winner, or (expectedMeshHash != 0) a mesh
    /// hash mismatch; the mismatch message contains both hashes in hex.
    [[nodiscard]] static KnnPrototypeSolver Load(const std::filesystem::path& path, std::uint64_t expectedMeshHash);

    /// @throws std::runtime_error when the file cannot be written.
    void Save(const std::filesystem::path& path) const;

    /// Allocation-free, deterministic. scratch.size() must be >= Thresholds().k, else
    /// { false, kNoPlane, kNoHit }. An empty solver returns { false, kNoPlane, kNoHit }.
    [[nodiscard]] KnnLookup Lookup(const PoseKey& q, std::span<KnnHit> scratch) const noexcept;

    /// Same lookup, also returning the gate signals (for calibration and reports).
    [[nodiscard]] KnnLookup LookupWithSignals(const PoseKey& q, std::span<KnnHit> scratch,
                                              KnnGateDecision& decision) const noexcept;

    /// Replace the hit thresholds (k must stay equal to Thresholds().k, else
    /// std::invalid_argument; epsilonFlat / retentionThreshold are kept).
    void SetHitThresholds(float agreeMin, float marginMin, float distMax);

    [[nodiscard]] std::size_t Size() const noexcept { return prototypes_.size(); }
    [[nodiscard]] const KnnPrototype& Prototype(std::uint32_t i) const noexcept { return prototypes_[i]; }
    [[nodiscard]] const KnnGateThresholds& Thresholds() const noexcept { return thresholds_; }
    [[nodiscard]] std::uint64_t MeshHash() const noexcept { return meshHash_; }
    [[nodiscard]] std::uint64_t ProvenanceHash() const noexcept { return provenanceHash_; }
    [[nodiscard]] float MedianKthDistance() const noexcept { return gate_ ? gate_->MedianKthDistance() : 1.0f; }

private:
    void Rebuild();  ///< (Re)creates index_, costs_, sah_ and gate_ from prototypes_ and thresholds_

    std::vector<KnnPrototype> prototypes_;
    KnnGateThresholds thresholds_{};
    std::uint64_t meshHash_ = 0;
    std::uint64_t provenanceHash_ = 0;
    // Heap-held so the gate's pointer / spans stay valid when the solver is moved.
    std::unique_ptr<PoseKnnIndex> index_;
    std::vector<std::array<float, kKnnGateCandidates>> costs_;
    std::vector<float> sah_;
    std::unique_ptr<KnnConfidenceGate> gate_;
};

} // namespace nosp::neural
