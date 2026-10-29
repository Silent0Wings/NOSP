#include "nosp/neural/BatchPrecompute.hpp"

#include "nosp/neural/OnnxRuntimeBridge.hpp"
#include "nosp/neural/PoseTensorEncoder.hpp"

#include <algorithm>
#include <chrono>
#include <cmath>
#include <span>
#include <utility>

namespace nosp::neural {

namespace {

// Model 2 LUT decode, the same rule as Model2LUTPredictor::Predict in
// DynamicPartitionController.cpp: argmax over [axis_x, axis_y, axis_z] with
// ties keeping the LOWEST index, a non-finite axis component disqualifies the
// row, offset is component 3, and a non-finite view_depth_distance disqualifies
// the row. Returns false (out.valid stays false) when the row is disqualified.
bool DecodeModel2Row(const float* axisOffset4, float viewDepth, SplitPrediction& out) {
    out.valid = false;
    int best = -1;
    for (int i = 0; i < 3; ++i) {
        const float logit = axisOffset4[i];
        if (!std::isfinite(logit)) return false;
        if (best < 0 || logit > axisOffset4[best]) best = i;
    }
    if (best < 0) return false;
    if (!std::isfinite(viewDepth)) return false;
    out.axis = best;
    out.offset = axisOffset4[3]; // finiteness is checked by SanitizeSplitPrediction
    out.viewDepthDistance = viewDepth;
    std::copy(axisOffset4, axisOffset4 + 3, out.axisLogits.begin());
    out.axisLogitCount = 3;
    out.valid = true;
    return true;
}

} // namespace

bool BuildPoseGrid(const camera::OrbitParams& orbit,
                   const BoundingBox& bounds,
                   std::vector<camera::OrbitPose>& outPoses,
                   std::string& error) {
    outPoses.clear();
    error.clear();
    if (orbit.radiusMode != camera::RadiusMode::Shells) {
        error = "BuildPoseGrid: grid requires RadiusMode::Shells";
        return false;
    }
    if (orbit.count < 1 || orbit.radiusScales.empty()) {
        error = "BuildPoseGrid: grid refused (count < 1 or no radiusScales)";
        return false;
    }

    std::vector<camera::OrbitPose> poses = camera::OrbitRig::Generate(bounds, orbit);
    const std::size_t expected = static_cast<std::size_t>(orbit.count) * orbit.radiusScales.size();
    if (poses.size() != expected) {
        error = "BuildPoseGrid: OrbitRig refused the parameters (empty or wrong-size grid)";
        return false;
    }
    for (std::size_t i = 0; i < poses.size(); ++i) {
        if (poses[i].index != static_cast<int>(i)) {
            error = "BuildPoseGrid: pose index out of order";
            return false;
        }
    }
    outPoses = std::move(poses);
    return true;
}

BatchPopulateResult PopulatePoseGrid(const OnnxRuntimeBridge& model2,
                                     const BatchPopulateConfig& config) {
    BatchPopulateResult result;
    const auto t0 = std::chrono::steady_clock::now();

    if (config.chunkSize == 0) {
        result.error = "PopulatePoseGrid: chunkSize must be >= 1";
        return result;
    }
    if (!BuildPoseGrid(config.orbit, config.orbitBounds, result.poses, result.error)) {
        return result;
    }

    constexpr std::size_t kWidth = PoseTensorEncoder::kFourierFeatureDim; // Model 2 row width
    constexpr std::size_t kAxisOffsetWidth = 4;
    const std::size_t n = result.poses.size();
    const std::size_t chunk = std::min(config.chunkSize, n);

    // Chunk buffers, allocated once per populate (startup path).
    std::vector<float> features(chunk * kWidth);
    std::vector<float> axisOffset(chunk * kAxisOffsetWidth);
    std::vector<float> viewDepth(chunk);
    result.predictions.assign(n, SplitPrediction{});

    for (std::size_t begin = 0; begin < n; begin += chunk) {
        const std::size_t count = std::min(chunk, n - begin);

        // Same encoder call as the single-pose runtime (Fourier28 mode).
        for (std::size_t r = 0; r < count; ++r) {
            PoseTensorEncoder::Encode(result.poses[begin + r].camera, config.encoderBounds,
                                      std::span<float>(features.data() + r * kWidth, kWidth),
                                      /*includeFourier=*/true);
        }

        std::string runError;
        if (!model2.RunModel2InferenceBatch(
                std::span<const float>(features.data(), count * kWidth), count, kWidth,
                std::span<float>(axisOffset.data(), count * kAxisOffsetWidth),
                std::span<float>(viewDepth.data(), count), runError)) {
            result.ok = false;
            result.error = runError.empty() ? "PopulatePoseGrid: batched run failed" : runError;
            result.predictions.clear();
            return result;
        }

        for (std::size_t r = 0; r < count; ++r) {
            SplitPrediction& prediction = result.predictions[begin + r];
            const bool decoded = DecodeModel2Row(axisOffset.data() + r * kAxisOffsetWidth,
                                                 viewDepth[r], prediction);
            bool offsetClamped = false;
            const SplitPredictionCheck check =
                SanitizeSplitPrediction(prediction, decoded, offsetClamped);
            if (offsetClamped) ++result.clamped;
            if (check != SplitPredictionCheck::Accepted) {
                ++result.rejected;
                prediction.valid = false;
            }
        }
    }

    const auto t1 = std::chrono::steady_clock::now();
    result.timing.gridSize = n;
    result.timing.totalMs = std::chrono::duration<double, std::milli>(t1 - t0).count();
    result.timing.perPoseUs = (n > 0) ? result.timing.totalMs * 1000.0 / static_cast<double>(n) : 0.0;
    result.ok = true;
    return result;
}

} // namespace nosp::neural
