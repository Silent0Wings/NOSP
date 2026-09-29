#pragma once

#include "nosp/Core.hpp"
#include <array>
#include <cstddef>
#include <cstdint>
#include <memory>
#include <span>
#include <string>
#include <vector>

namespace nosp::neural {

/// Feature dimension of the view-conditioned parameter proposal model
inline constexpr std::size_t kViewParamInputDim = 30;

/// Output split parameters predicted by the view-conditioned proposal model
struct PredictedSplitPlane {
    Vector3 normal{0.0f, 0.0f, 1.0f};  ///< Unit normal direction of splitting hyperplane (normalized)
    float offset{0.5f};                 ///< Normalized offset d in (0, 1) relative to node extent along normal
    float splitProbability{1.0f};       ///< Stop / split probability in [0, 1]
    bool shouldSplit{true};             ///< True if splitProbability >= stopThreshold
};

/// Geometric descriptors and covariance representation of a local node / primitive set
struct GeometryDescriptors {
    Vector3 centroid{0.0f, 0.0f, 0.0f};      ///< Mean centroid of primitives
    Vector3 extents{0.0f, 0.0f, 0.0f};       ///< Bounding box extents (max - min)
    Vector3 minBox{0.0f, 0.0f, 0.0f};        ///< Conservative minimum bounding box corner
    Vector3 maxBox{0.0f, 0.0f, 0.0f};        ///< Conservative maximum bounding box corner
    float covariance[9]{0.0f};               ///< 3x3 symmetric covariance matrix (row-major)
    Vector3 pcaAxis{1.0f, 0.0f, 0.0f};       ///< Dominant PCA eigenvector (unit vector)
    float lambdaMax{0.0f};                   ///< Largest eigenvalue of covariance
    float lambda2{0.0f};                     ///< Second eigenvalue of covariance
    float lambda3{0.0f};                     ///< Third eigenvalue of covariance
    std::size_t primitiveCount{0};           ///< Number of primitives in this cluster/node
};

/// Configuration for ViewParameterPredictor
struct ViewParameterPredictorConfig {
    std::string onnxModelPath;               ///< Optional path to ONNX parameter predictor model
    float stopThreshold = 0.5f;              ///< Probability cutoff: halts subdivision if splitProbability < threshold
    bool enforceUnitNormal = true;           ///< Enforce normalization of predicted normal vector
    bool useDirectPcaFallback = false;       ///< Force analytical PCA-median proposal instead of neural forward pass
};

/// View-Conditioned Parameter Proposal Engine wrapped around deterministic partition builder.
///
/// Encapsulates neural parameter prediction (and deterministic analytical PCA fallback)
/// for oriented BSP/BVH partitioning.
///
/// ZERO-ALLOCATION IN INFERENCE & PARTITIONING:
/// Pre-allocated tensor scratch buffers ensure `Predict()` and `PartitionPrimitives()`
/// perform zero dynamic heap allocations.
class ViewParameterPredictor {
public:
    ViewParameterPredictor();
    explicit ViewParameterPredictor(const ViewParameterPredictorConfig& config);
    ~ViewParameterPredictor();

    ViewParameterPredictor(const ViewParameterPredictor&) = delete;
    ViewParameterPredictor& operator=(const ViewParameterPredictor&) = delete;
    ViewParameterPredictor(ViewParameterPredictor&&) noexcept;
    ViewParameterPredictor& operator=(ViewParameterPredictor&&) noexcept;

    /// Initialize model session or analytical engine
    bool Initialize(const ViewParameterPredictorConfig& config);

    /// Compute geometric covariance, bounds, and PCA dominant axis from bounding boxes
    [[nodiscard]] static GeometryDescriptors ComputeGeometryDescriptors(
        std::span<const BoundingBox> boxes) noexcept;

    /// Compute geometric covariance, bounds, and PCA dominant axis from 3D points
    [[nodiscard]] static GeometryDescriptors ComputeGeometryDescriptors(
        std::span<const Vector3> points) noexcept;

    /// Encode camera pose and geometric descriptors into 30-dim model input vector
    /// [0..2: camPos/R, 3..5: camDir, 6..8: camUp, 9: radiusNorm, 10: fovNorm,
    ///  11..14: harmonics (sin/cos theta, sin/cos 2*theta),
    ///  15..17: centroidNorm, 18..20: extentsNorm,
    ///  21..26: unique covariance (xx, yy, zz, xy, xz, yz),
    ///  27..29: pcaAxis]
    static void EncodeFeatures(
        const Camera3D& camera,
        const GeometryDescriptors& geom,
        std::span<float> outFeatures) noexcept;

    /// Predict optimal split hyperplane parameters for given camera and geometry.
    /// Allocation-free hot path.
    [[nodiscard]] PredictedSplitPlane Predict(
        const Camera3D& camera,
        const GeometryDescriptors& geom) const;

    /// Convenience overload predicting directly from bounding boxes.
    [[nodiscard]] PredictedSplitPlane Predict(
        const Camera3D& camera,
        std::span<const BoundingBox> boxes) const;

    /// Partition primitives into left (negative halfspace) and right (positive halfspace).
    /// Zero heap allocation if leftIndices and rightIndices have sufficient capacity reserved.
    void PartitionPrimitives(
        std::span<const BoundingBox> primitives,
        const PredictedSplitPlane& split,
        std::vector<std::size_t>& leftIndices,
        std::vector<std::size_t>& rightIndices) const;

    /// Evaluate camera ray traversal cost through this partition.
    /// Returns traversal cost = c_t * n_nodes + c_i * n_prims
    [[nodiscard]] float EvaluateTraversalCost(
        std::span<const BoundingBox> primitives,
        const PredictedSplitPlane& split,
        const Ray& ray,
        float costTraversal = 1.0f,
        float costIntersect = 1.5f) const noexcept;

    /// Telemetry & diagnostics
    [[nodiscard]] bool IsInitialized() const noexcept { return initialized_; }
    [[nodiscard]] bool HasLoadedOnnxModel() const noexcept { return hasLoadedOnnxModel_; }
    [[nodiscard]] float GetLastInferenceLatencyMs() const noexcept { return lastLatencyMs_; }
    [[nodiscard]] std::uint64_t GetInferenceCount() const noexcept { return inferenceCount_; }
    [[nodiscard]] const ViewParameterPredictorConfig& GetConfig() const noexcept { return config_; }

private:
    struct Impl;
    std::unique_ptr<Impl> impl_;

    ViewParameterPredictorConfig config_;
    bool initialized_ = false;
    bool hasLoadedOnnxModel_ = false;
    mutable float lastLatencyMs_ = 0.0f;
    mutable std::uint64_t inferenceCount_ = 0;

    // Persistent pre-allocated feature buffer for zero-allocation calls
    mutable std::array<float, 32> featureScratch_{};
    mutable std::array<float, 5> outputScratch_{};
};

} // namespace nosp::neural
