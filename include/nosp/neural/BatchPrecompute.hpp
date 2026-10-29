#pragma once

/**
 * @file BatchPrecompute.hpp
 * @brief Startup batch precompute: run the Model 2 LUT over a dense OrbitRig
 *        pose grid through OnnxRuntimeBridge::RunModel2InferenceBatch.
 *
 * Feature contract (settled from the code, see the batch-api report):
 *  - Model 2 LUT ("nosp_model2_lut.onnx") takes the 28-wide Fourier row, the
 *    same row PoseTensorEncoder::Encode(camera, bounds, row, true) writes and
 *    that DynamicPartitionController feeds in its default Fourier28 mode.
 *  - Model 1 takes the raw 7-wide Pose7 row (PoseTensorEncoder::EncodePose7).
 *    Only Model 2 has a batch entry point here; see the Model 1 note in the
 *    report.
 *
 * SanitizeSplitPrediction is the rule set that DynamicPartitionController::Refit
 * applies to every predictor answer. It is inline and header-only so the
 * controller and the batch path share one definition without a new link
 * dependency.
 */

#include "nosp/Core.hpp"
#include "nosp/camera/OrbitRig.hpp"
#include "nosp/neural/DynamicPartitionController.hpp" // SplitPrediction, Config::kMinOffset / kMaxOffset
#include "nosp/neural/PoseTensorEncoder.hpp"          // BoundingSphere

#include <cmath>
#include <cstddef>
#include <cstdint>
#include <string>
#include <vector>

namespace nosp::neural {

class OnnxRuntimeBridge;

/// Outcome of SanitizeSplitPrediction. Maps one-to-one onto the controller's
/// rejection paths so Refit keeps its exact stats and LastError() text.
enum class SplitPredictionCheck : std::uint8_t {
    Accepted,        ///< Usable: valid, finite offset, axis in [0, 2] (offset may have been clamped)
    NotValid,        ///< The predictor did not run, or returned valid == false
    NonFiniteOffset, ///< The offset is NaN or infinite
    AxisOutOfRange,  ///< The axis is outside [0, 2]
};

/// The sanitisation rules shared by DynamicPartitionController::Refit and the
/// batch precompute. The order is fixed: validity, then finiteness, then the
/// axis range, then the offset clamp. The clamp is the only mutation, and
/// \p offsetClamped reports whether it moved the offset (Refit counts that in
/// ControllerStats::clampCount).
///
/// A structurally invalid axis is REJECTED, never clamped: an out-of-range axis
/// means a broken decoder, and clamping would trust garbage.
inline SplitPredictionCheck SanitizeSplitPrediction(SplitPrediction& prediction,
                                                    bool ran,
                                                    bool& offsetClamped) noexcept {
    using Limits = DynamicPartitionController::Config;
    offsetClamped = false;
    if (!ran || !prediction.valid) return SplitPredictionCheck::NotValid;
    if (!std::isfinite(prediction.offset)) return SplitPredictionCheck::NonFiniteOffset;
    if (prediction.axis < 0 || prediction.axis > 2) return SplitPredictionCheck::AxisOutOfRange;
    if (prediction.offset < Limits::kMinOffset) {
        prediction.offset = Limits::kMinOffset;
        offsetClamped = true;
    } else if (prediction.offset > Limits::kMaxOffset) {
        prediction.offset = Limits::kMaxOffset;
        offsetClamped = true;
    }
    return SplitPredictionCheck::Accepted;
}

/// Grid and populate configuration for PopulatePoseGrid.
struct BatchPopulateConfig {
    /// Must use RadiusMode::Shells: the grid is `count` relaxed-Fibonacci
    /// directions times `radiusScales.size()` shells, index = shell * count + direction.
    camera::OrbitParams orbit{};
    BoundingBox orbitBounds{};      ///< OrbitRig::Generate bounds (the scene box)
    BoundingSphere encoderBounds{}; ///< PoseTensorEncoder bounds (the controller's Config::bounds)
    std::size_t chunkSize = 64;     ///< Poses per batched session Run; must be >= 1 (clamped to the grid size)
};

/// Timing REPORT only. Filled by PopulatePoseGrid; never asserted by any test.
struct BatchPopulateTiming {
    std::size_t gridSize = 0;
    double totalMs = 0.0;   ///< Wall clock for grid build + encode + batched runs + sanitise
    double perPoseUs = 0.0; ///< totalMs * 1000 / gridSize
};

/// Result of PopulatePoseGrid.
struct BatchPopulateResult {
    bool ok = false;
    std::string error;                        ///< Set when !ok; predictions are then empty
    std::vector<camera::OrbitPose> poses;     ///< The grid, in order (poses[i].index == i)
    std::vector<SplitPrediction> predictions; ///< One per pose; valid == false marks a rejected pose
    std::size_t rejected = 0;                 ///< Poses rejected by SanitizeSplitPrediction
    std::size_t clamped = 0;                  ///< Offsets moved into [kMinOffset, kMaxOffset]
    BatchPopulateTiming timing{};             ///< Report only
};

/// Builds the OrbitRig grid for \p orbit (RadiusMode::Shells) and checks it:
/// the pose count must equal count * radiusScales.size() and each pose's index
/// must equal its position. Refuses an empty grid, a non-Shells mode and a
/// generator refusal (for example a shell that puts the camera inside the
/// bounds) with a static reason in \p error.
[[nodiscard]] bool BuildPoseGrid(const camera::OrbitParams& orbit,
                                 const BoundingBox& bounds,
                                 std::vector<camera::OrbitPose>& outPoses,
                                 std::string& error);

/// Encodes every grid pose with PoseTensorEncoder::Encode(..., includeFourier =
/// true), runs the Model 2 LUT over it in chunks of `chunkSize` through
/// OnnxRuntimeBridge::RunModel2InferenceBatch, and sanitises each answer with
/// SanitizeSplitPrediction (the rules Refit applies). Any batched-run failure
/// fails the whole populate: no partial table is returned.
///
/// Thread-invariant and deterministic: each pose's answer depends only on its
/// own encoded row. Chunk size changes only how the rows are grouped into runs.
/// Allocates (grid, predictions, chunk buffers); this is a startup path.
[[nodiscard]] BatchPopulateResult PopulatePoseGrid(const OnnxRuntimeBridge& model2,
                                                   const BatchPopulateConfig& config);

} // namespace nosp::neural
