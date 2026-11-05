#pragma once
// Per-Instance View Bucket (idea 37), Stage 1 Item 3: the immutable per-mesh bucket and its build.
// One bucket holds the local triangles and 12 trees, one per dodecahedron normal. Partition data exists exactly
// once per mesh; instances hold a const pointer to it. Nothing here opens configs/scenes.json, so the variants,
// the keep cones and the best single variant are fixed from mesh-only viewpoints before any scene exists.
#include "nosp/Core.hpp"
#include "nosp/dsb/DirectionalBuildParams.hpp"
#include "nosp/dsb/DsbCollect.hpp"
#include "nosp/pivb/ViewAxes.hpp"
#include "nosp/pivb/ViewTable.hpp"
#include "nosp/spatial/CountedTree.hpp"

#include <array>
#include <cstddef>
#include <cstdint>
#include <span>
#include <string>
#include <vector>

namespace nosp::pivb {

struct SharedBucket {
    std::vector<spatial::Triangle> localTris;
    std::vector<BoundingBox> localTriBoxes;      // culling objects, mesh order
    BoundingBox localBounds{};
    Vector3 localCentre{};
    ViewAxes axes{};
    std::array<dsb::DirectionalBuildParams, kVariantCount> params{};
    std::array<spatial::CountedTree, kVariantCount> variants{};
    spatial::CountedTree staticTree;             // E0: BuildDefaultSAH, exported
    std::array<float, kVariantCount> cosKeep{};  // E2 keep cones, from the view table
    std::uint8_t bestSingleVariant = 0;          // C1
    /// Bytes of the 12 variant trees (nodes + prim indices). The static tree is not part of the bucket's cost.
    [[nodiscard]] std::size_t PartitionBytes() const noexcept;
};

[[nodiscard]] std::size_t TreeBytes(const spatial::CountedTree& tree) noexcept;

struct BucketBuildConfig {
    std::uint32_t gridM = 32;
    std::array<float, 3> radiusScale{1.0f, 2.0f, 4.0f};
    std::uint32_t viewDirections = 256;
    std::uint32_t relaxSteps = 75;
    std::uint64_t seed = 37;
    dsb::SearchSpace search;                     // default: the 15 + 57 = 72 candidate search
    std::string searchName = "full";
    std::string meshSha256;                      // recorded in bucket.json, checked by the bench
    std::uint32_t parityRayStride = 8;           // brute-force check of every n-th view ray
};

/// idea 34's smoke candidates (3 + 9 = 12), for quick runs and tests.
[[nodiscard]] dsb::SearchSpace QuickSearchSpace();

/// One variant as bucket.json stores it. The bench rebuilds the tree from these params, which avoids a binary format.
struct BucketVariantRecord {
    std::uint32_t candidateId = 0;
    double rayComposite = 0;                     // of the winner on its own view workload
    double cullTests = 0;
    double staticRay = 0;                        // static SAH on the same workload
    double staticCull = 0;
    std::vector<dsb::DsbCandidateCost> searched; // every searched candidate, sorted by id
    std::vector<std::uint32_t> ties;
};

struct BucketParity {
    std::uint64_t rayChecks = 0, rayOk = 0, rayHits = 0, cullChecks = 0, cullOk = 0;
    [[nodiscard]] bool Full() const noexcept { return rayChecks == rayOk && cullChecks == cullOk; }
};

struct BucketBuildReport {
    std::array<BucketVariantRecord, kVariantCount> rows{};
    ViewCostMatrix table;
    ViewTableResult analysis;
    double meanGainAtNormal = 0;                 // 1 - C[k] / C_static at n_k, mean over k
    double meanGainAtCellEdge = 0;               // same at the 37.377 degree cell vertices, on the three adjacent variants
    std::uint32_t refusedCandidates = 0;
    BucketParity parity;
};

/// Everything the bench needs from bucket.json.
struct BucketParamsFile {
    std::string meshSha256;
    std::uint64_t triangles = 0;
    std::uint32_t gridM = 0;
    std::array<float, 3> radiusScale{};
    std::array<std::uint32_t, kVariantCount> candidateId{};
    std::array<double, kVariantCount> rayComposite{}, cullTests{};
    std::array<float, kVariantCount> cosKeep{};
    std::uint8_t bestSingleVariant = 0;
};

/// The search, the view table and the brute-force parity of every variant.
[[nodiscard]] bool BuildBucket(std::span<const spatial::Triangle> tris, const BucketBuildConfig& cfg,
                               SharedBucket& out, BucketBuildReport& report, std::string& err);

/// Rebuild the trees from stored params; refused when any variant's score differs from the stored value.
[[nodiscard]] bool RebuildBucketFromParams(std::span<const spatial::Triangle> tris, const BucketParamsFile& file,
                                           SharedBucket& out, std::string& err);

/// Brute force vs every variant and the static tree: closest hit on every n-th ray of the view workloads,
/// culled set on the frusta (BruteForceIndex).
[[nodiscard]] bool CheckBucketParity(const SharedBucket& bucket, std::uint32_t gridM,
                                     const std::array<float, 3>& radiusScale, std::uint32_t rayStride,
                                     BucketParity& parity, std::string& err);

/// bucket.json bytes (deterministic: no time, no path).
[[nodiscard]] std::string BucketJsonText(const BucketBuildConfig& cfg, const SharedBucket& bucket,
                                         const BucketBuildReport& report);
[[nodiscard]] bool ParseBucketJson(const std::string& text, BucketParamsFile& out, std::string& err);

/// view_table.csv bytes.
[[nodiscard]] std::string ViewTableCsv(const ViewCostMatrix& table);

} // namespace nosp::pivb
