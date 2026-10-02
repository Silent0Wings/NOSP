#pragma once

#include <cstddef>
#include <cstdint>
#include <string>

namespace nosp::spatial {

/// Standardized configuration schema controlling tree depth, leaf size,
/// binning thresholds, and cost parameters for all spatial partitioners.
struct PartitionConfig {
    // Structural constraints
    std::size_t bucketSize = 8;         ///< Primitives per leaf before subdivision [1, 1024]
    std::size_t maxDepth = 12;          ///< Recursion depth ceiling [1, 64]
    std::size_t binCount = 16;          ///< SAH candidate bin evaluation count [2, 256]

    // Heuristic & cost weights
    float traversalCost = 1.0f;        ///< Ct: Relative cost of node traversal (> 0.0)
    float intersectionCost = 1.2f;     ///< Ci: Relative cost of primitive intersection (> 0.0)
    float loosenessFactor = 1.0f;      ///< Node boundary expansion multiplier (>= 1.0)
    float spatialSplitAlpha = 0.5f;    ///< SBVH blend: 0.0 = full spatial splits, 1.0 = pure object splits [0.0, 1.0]

    // Orientation control
    float splitAngleRadians = 0.0f;    ///< Continuous orientation angle for rotated partitioning
};

/// Standardized telemetry and traversal performance results.
struct PartitionResult {
    double buildTimeMs = 0.0;
    double queryTimeMs = 0.0;
    std::uint64_t nodeTests = 0;
    std::uint64_t primitiveTests = 0;
    std::uint64_t memoryBytes = 0;
    std::uint64_t duplicateReferences = 0;
    std::size_t visibleCount = 0;
};

/// Validation result reporting configuration validity and detailed error diagnostics.
struct ValidationResult {
    bool valid = true;
    std::string errorMessage;

    [[nodiscard]] explicit operator bool() const noexcept {
        return valid;
    }
};

/// Optional mixin interface allowing spatial indices to be parameterized without bloat.
class IConfigurable {
public:
    virtual ~IConfigurable() = default;

    /// Apply partition configuration
    virtual void Configure(const PartitionConfig& config) = 0;

    /// Retrieve active partition configuration
    [[nodiscard]] virtual PartitionConfig GetConfig() const = 0;
};

/// Validator and utilities for PartitionConfigSchema.
class PartitionConfigSchema {
public:
    static constexpr std::size_t kMinBucketSize = 1;
    static constexpr std::size_t kMaxBucketSize = 1024;
    static constexpr std::size_t kMinMaxDepth = 1;
    static constexpr std::size_t kMaxMaxDepth = 64;
    static constexpr std::size_t kMinBinCount = 2;
    static constexpr std::size_t kMaxBinCount = 256;
    static constexpr float kMinLooseness = 1.0f;
    static constexpr float kMinAlpha = 0.0f;
    static constexpr float kMaxAlpha = 1.0f;

    /// Validate configuration without silent clamping; returns error message on invalid parameters.
    [[nodiscard]] static ValidationResult Validate(const PartitionConfig& config);
};

} // namespace nosp::spatial
