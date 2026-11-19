#pragma once

// Pose x candidate gain-retention matrix and greedy bucket selection
// (backlog `cached-partition-buckets`, sub-tasks retention-matrix,
// bucket-selector, regions-and-plots, heldout-and-paths; plan
// .ignore/implementation/plan_cached_partition_buckets.md section 1.3, 4 Stage 1
// Item 1-2, Stage 2 Items 1-3, 6).
//
// Source of truth: a collected .nospds (DatasetFile, DatasetSchema.hpp). Each
// record carries the cost vector of the 153 WORLD-SPACE axis candidates
// (axis x 51 normalized offsets, OptimalSliceEvaluator::GenerateCandidateGrid
// order: candidate = axis * 51 + step, offset = step / 50), the pose's SAH cost
// and the axis-family best cost. No ray is traced here.
//
// Retention (plan 1.3, the same rule as PlaneRetentionProbe / ComputeRetentionVerdict):
//   rho(c at p) = (C_SAH(p) - C_c(p)) / (C_SAH(p) - C_best(p))
//   flat(p)     = (C_SAH - C_best) / C_SAH < epsilonFlat (0.5 %) or no optimum
//   covers(c,p) = rho >= threshold (0.90), or on a flat pose C_c <= C_best (1 + eps)
//   A rejected candidate (cost +inf) has rho = -inf and covers nothing.
//
// Deviation from the plan, recorded as an open decision: the pool is the axis
// family only and C_best(p) is the AXIS-family minimum (record.bestCost), because
// the dataset does not store the view-depth family's best cost. rho <= 1 still
// holds (every axis candidate costs >= the axis minimum), but the denominator
// excludes the view-depth gain, so retention is measured against a weaker optimum
// than the plan's full-labeler C_opt.

#include "nosp/Core.hpp"
#include "nosp/spatial/DatasetSchema.hpp"
#include "nosp/spatial/MeshSplitter.hpp" // SplitPlane

#include <cstddef>
#include <cstdint>
#include <filesystem>
#include <limits>
#include <optional>
#include <span>
#include <vector>

namespace nosp::spatial {

inline constexpr std::uint32_t kRetentionAxisCount = 3;
inline constexpr std::uint32_t kRetentionStepCount = kSplitOffsetSteps;      ///< 50
inline constexpr std::uint32_t kRetentionOffsetCount = kSplitOffsetCount;    ///< 51
inline constexpr std::uint32_t kRetentionMaxBucketsDefault = 32;
inline constexpr std::uint16_t kNoBucket = 0xFFFFu;                          ///< assignment sentinel

/// NOSPRM file layout version.
inline constexpr std::uint16_t kRetentionFileVersion = 1;

/// Scoring parameters. Defaults are the plan's (epsilonFlat 0.5 %, threshold 0.90).
struct RetentionConfig {
    float epsilonFlat = 0.005f;
    float threshold = 0.90f;
};

/// Axis candidate c in [0, 153): axis = c / 51, step = c % 51, offset = step / 50.
struct AxisCandidate {
    int axis = 0;
    std::uint32_t step = 0;
    float offset = 0.0f;
};

[[nodiscard]] AxisCandidate AxisCandidateOf(std::uint32_t candidate) noexcept;

/// World-space plane of axis candidate `candidate` on the mesh bounds
/// (SplitPlane::AxisAligned, the labeler's own construction). The caller must
/// pass the same bounds the dataset was labelled with (ComputeSceneBounds of the
/// triangles).
[[nodiscard]] SplitPlane AxisCandidatePlane(std::uint32_t candidate, const BoundingBox& sceneBounds);

/// Pose x candidate retention matrix. Immutable after construction.
class RetentionMatrix {
public:
    /// Builds the matrix from dataset records (pose index = record index).
    /// @param datasetPayloadCrc32 CRC of the source payload (DatasetHeader::payloadCrc32),
    ///        stored in the .nosprm so a matrix can be traced to its dataset.
    /// @throws std::invalid_argument when records is empty or a record has a non-finite SAH cost.
    [[nodiscard]] static RetentionMatrix FromDataset(std::span<const DatasetRecord> records,
                                                     const RetentionConfig& config = {},
                                                     std::uint32_t datasetPayloadCrc32 = 0);

    [[nodiscard]] std::uint32_t PoseCount() const noexcept { return poseCount_; }
    [[nodiscard]] std::uint32_t CandidateCount() const noexcept { return candidateCount_; }
    [[nodiscard]] const RetentionConfig& Config() const noexcept { return config_; }
    [[nodiscard]] std::uint32_t DatasetPayloadCrc32() const noexcept { return datasetCrc32_; }
    [[nodiscard]] std::uint32_t DatasetRecordCount() const noexcept { return poseCount_; }

    /// Viewpoint id of pose p (CameraPoseRecord::viewpointId).
    [[nodiscard]] std::uint32_t PoseId(std::uint32_t pose) const noexcept { return poseIds_[pose]; }

    /// rho for (pose, candidate): NaN on a flat pose, -inf for a rejected candidate.
    [[nodiscard]] float Rho(std::uint32_t pose, std::uint32_t candidate) const noexcept {
        return rho_[static_cast<std::size_t>(pose) * candidateCount_ + candidate];
    }

    [[nodiscard]] bool IsFlat(std::uint32_t pose) const noexcept { return flat_[pose] != 0; }

    /// Coverage bit (see the file header). Reads the column bitset.
    [[nodiscard]] bool Covers(std::uint32_t pose, std::uint32_t candidate) const noexcept {
        const std::uint64_t word =
            candidateCover_[static_cast<std::size_t>(candidate) * ColumnWords() + (pose >> 6)];
        return ((word >> (pose & 63u)) & 1u) != 0u;
    }

    /// True when the candidate has a finite cost at >= 1 pose (a degenerate
    /// axis plane is +inf everywhere and can never be a bucket).
    [[nodiscard]] bool CandidateUsable(std::uint32_t candidate) const noexcept { return usable_[candidate] != 0; }

    /// Column bitset of candidate c over poses (ColumnWords() 64-bit words; bit p = Covers(p, c)).
    [[nodiscard]] std::span<const std::uint64_t> CoverColumn(std::uint32_t candidate) const noexcept {
        return { candidateCover_.data() + static_cast<std::size_t>(candidate) * ColumnWords(), ColumnWords() };
    }

    [[nodiscard]] std::uint32_t ColumnWords() const noexcept { return (poseCount_ + 63u) >> 6; }
    [[nodiscard]] std::uint32_t FlatCount() const noexcept;

    /// Writes the .nosprm file: header (64 bytes, FileHeader in RetentionMatrix.cpp),
    /// pose ids u32[P], flat u8[P], usable u8[C], rho f32[P x C] row-major, packed
    /// cover rows u64[P x ceil(C/64)], then a trailing CRC32 over everything before it.
    /// @throws std::runtime_error on I/O failure.
    void Save(const std::filesystem::path& path) const;

    /// Reads and verifies a .nosprm file. Refuses (std::runtime_error with the
    /// reason) on bad magic, version, size, CRC or flat count mismatch.
    [[nodiscard]] static RetentionMatrix Load(const std::filesystem::path& path);

private:
    std::uint32_t poseCount_ = 0;
    std::uint32_t candidateCount_ = 0;
    RetentionConfig config_{};
    std::uint32_t datasetCrc32_ = 0;
    std::uint32_t datasetRecords_ = 0;
    std::vector<std::uint32_t> poseIds_;         ///< [P]
    std::vector<std::uint8_t> flat_;             ///< [P]
    std::vector<float> rho_;                     ///< [P x C], row-major
    std::vector<std::uint8_t> usable_;           ///< [C]
    std::vector<std::uint64_t> candidateCover_;  ///< [C x ColumnWords()], column-major bitsets
};

// ---------------------------------------------------------------------------
// Coverage curve, greedy selection and knee
// ---------------------------------------------------------------------------

/// Coverage statistics for one bucket set over a pose mask. Every coverage
/// figure travels with the flat share and the non-flat-only coverage (plan
/// section 6 risk 1).
struct CoveragePoint {
    std::uint32_t n = 0;                  ///< number of buckets
    std::uint32_t poses = 0;              ///< poses in the mask
    std::uint32_t covered = 0;
    std::uint32_t uncovered = 0;
    double coverage = 0.0;                ///< covered / poses
    std::uint32_t nonFlatPoses = 0;
    double nonFlatCoverage = 0.0;         ///< covered among non-flat poses / non-flat poses
    double flatShare = 0.0;               ///< flat poses / poses
    double meanBestRho = std::numeric_limits<double>::quiet_NaN(); ///< mean L(p) over non-flat poses with finite L
    double p10BestRho = std::numeric_limits<double>::quiet_NaN();  ///< nearest-rank 10th percentile of L(p)
    double optimumUpperBound = 0.0;       ///< covered / (1 - 1/e): no set of size n covers more (greedy guarantee)
};

struct BucketSuggestion {
    std::vector<CoveragePoint> curve;     ///< greedy prefix n = 1 .. curve.size() (monotone by construction)
    std::vector<std::uint32_t> greedyOrder; ///< candidate ids in greedy pick order
    std::uint32_t kneeN = 0;              ///< Kneedle knee of the coverage curve (1-based n)
    std::optional<std::uint32_t> fullCoverageN; ///< smallest n with every masked pose covered; empty when none
};

struct BucketSelection {
    std::uint32_t n = 0;
    std::vector<std::uint32_t> buckets;        ///< candidate ids, slot order
    std::vector<std::uint16_t> assignment;     ///< [P] slot per pose; kNoBucket when no slot scores
    std::vector<float> bestRho;                ///< [P] L(p) = max over slots of rho; NaN on flat poses
    CoveragePoint point{};                     ///< coverage over the mask after refinement
    std::uint32_t swapsApplied = 0;
};

/// Greedy max coverage over the mask, with the curve for n = 1..nMax.
/// Gain tie -> larger sum of max(rho, 0) over the mask -> lower candidate id.
/// poseMask: empty = all poses; otherwise size P, nonzero = in the set.
/// @throws std::invalid_argument on a wrong mask size or an empty mask.
[[nodiscard]] BucketSuggestion SuggestBucketCount(const RetentionMatrix& matrix,
                                                  std::uint32_t nMax = kRetentionMaxBucketsDefault,
                                                  std::span<const std::uint8_t> poseMask = {});

/// Greedy cover of size n followed by 1-swap refinement (replace one chosen
/// bucket by one unchosen usable candidate when that strictly raises the
/// masked coverage; passes capped at maxSwapPasses). Assignment: each pose goes
/// to the slot with the highest score (rho; for flat poses 1 when covered, else
/// -inf), ties to the lowest slot.
[[nodiscard]] BucketSelection SelectBuckets(const RetentionMatrix& matrix, std::uint32_t n,
                                            std::span<const std::uint8_t> poseMask = {},
                                            std::uint32_t maxSwapPasses = 10);

/// Coverage of a fixed bucket set over a pose mask (held-out evaluation).
[[nodiscard]] CoveragePoint EvaluateBuckets(const RetentionMatrix& matrix,
                                            std::span<const std::uint32_t> buckets,
                                            std::span<const std::uint8_t> poseMask = {});

/// Kneedle knee (Satopaa et al. 2011) of a non-decreasing coverage curve
/// (index 0 = n of 1). Returns the 1-based n of the largest distance above the
/// normalized chord. A flat curve returns 1.
[[nodiscard]] std::uint32_t KneedleKnee(std::span<const double> coverage);

} // namespace nosp::spatial
