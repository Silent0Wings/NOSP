#include "nosp/spatial/PartitionConfigSchema.hpp"

#include <cmath>
#include <sstream>

namespace nosp::spatial {

ValidationResult PartitionConfigSchema::Validate(const PartitionConfig& config) {
    if (config.bucketSize < kMinBucketSize || config.bucketSize > kMaxBucketSize) {
        return ValidationResult{
            false,
            "bucketSize (" + std::to_string(config.bucketSize) + ") out of valid range [1, 1024]"
        };
    }

    if (config.maxDepth < kMinMaxDepth || config.maxDepth > kMaxMaxDepth) {
        return ValidationResult{
            false,
            "maxDepth (" + std::to_string(config.maxDepth) + ") out of valid range [1, 64]"
        };
    }

    if (config.binCount < kMinBinCount || config.binCount > kMaxBinCount) {
        return ValidationResult{
            false,
            "binCount (" + std::to_string(config.binCount) + ") out of valid range [2, 256]"
        };
    }

    if (!std::isfinite(config.traversalCost) || config.traversalCost <= 0.0f) {
        return ValidationResult{
            false,
            "traversalCost must be finite and positive (> 0.0)"
        };
    }

    if (!std::isfinite(config.intersectionCost) || config.intersectionCost <= 0.0f) {
        return ValidationResult{
            false,
            "intersectionCost must be finite and positive (> 0.0)"
        };
    }

    if (!std::isfinite(config.loosenessFactor) || config.loosenessFactor < kMinLooseness) {
        return ValidationResult{
            false,
            "loosenessFactor must be >= 1.0"
        };
    }

    if (!std::isfinite(config.spatialSplitAlpha) ||
        config.spatialSplitAlpha < kMinAlpha ||
        config.spatialSplitAlpha > kMaxAlpha) {
        return ValidationResult{
            false,
            "spatialSplitAlpha must be within [0.0, 1.0]"
        };
    }

    if (!std::isfinite(config.splitAngleRadians)) {
        return ValidationResult{
            false,
            "splitAngleRadians must be a finite number"
        };
    }

    return ValidationResult{ true, "" };
}

} // namespace nosp::spatial
