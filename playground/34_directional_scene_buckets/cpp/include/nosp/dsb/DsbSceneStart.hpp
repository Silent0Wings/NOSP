#pragma once
// Directional Scene Buckets (idea 34), Stage 1 Item 9b: one-shot scene start (descriptor -> ONNX -> 6 trees).
#include "nosp/dsb/DirectionalBuildParams.hpp"
#include "nosp/dsb/DsbBucketRuntime.hpp"
#include "nosp/dsb/DsbScene.hpp"
#include "nosp/dsb/FaceWorkload.hpp"
#include "nosp/neural/OnnxRuntimeBridge.hpp"

#include <array>
#include <cstdint>
#include <optional>
#include <string>

namespace nosp::dsb {

struct SceneStartReport {
    std::array<DirectionalBuildParams, kFaceCount> params{};
    // fallbacks = guardFallbacks + nonFiniteFallbacks (a face can count in both):
    std::uint32_t fallbacks = 0;
    std::uint32_t guardFallbacks = 0;      // forced root refused by the 5 % guard -> Sah, predicted alpha / leaf kept
    std::uint32_t nonFiniteFallbacks = 0;  // non-finite model row -> static params (Sah, alpha 0, leaf 4)
    double descriptorMs = 0, inferenceMs = 0, buildMs = 0;
};

[[nodiscard]] bool RunSceneStart(const DsbScene& scene, neural::OnnxRuntimeBridge& model,
                                 const PoseSetConfig& faceRays, std::optional<DsbBucketRuntime>& out,
                                 SceneStartReport& report, std::string& err);

} // namespace nosp::dsb
