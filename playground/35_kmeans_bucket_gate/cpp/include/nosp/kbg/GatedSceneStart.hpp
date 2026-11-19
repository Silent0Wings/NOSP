#pragma once
// k-means Bucket Gate (idea 35), Stage 1 Item 8 / Stage 2 Item 6: scene start with the gate in front of Model D.
// Compiled only when ONNX Runtime exists.
//
// dsb::RunSceneStart cannot be reused: it validates a batch of exactly 6. This composes the same steps:
//   1. T_static (BuildDefaultSAH)   2. six descriptors (paid whatever the gate decides)   3. a decision per face
//   4. t2 > 0: ONE ONNX call [t2, 35] over the T2 rows in face order; t2 == 0: no call. Shapes validated as {t2, width},
//      outputs bound by name. A refused decode uses dsb::detail::StaticParams, as E2 does.
//   5. t1 + t2 > 0: BuildFaceWorkloads, then T1 and T2 trees through dsb::detail::BuildWithGuardFallback.
//      T0 faces get an empty tree. t1 + t2 == 0: no workload is built.
//   6. KbgBucketRuntime.
#include "nosp/dsb/DirectionalBuildParams.hpp"
#include "nosp/dsb/DsbScene.hpp"
#include "nosp/dsb/FaceWorkload.hpp"
#include "nosp/kbg/BucketGate.hpp"
#include "nosp/kbg/KbgBucketRuntime.hpp"
#include "nosp/neural/OnnxRuntimeBridge.hpp"

#include <array>
#include <cstdint>
#include <optional>
#include <string>

namespace nosp::kbg {

struct GatedStartReport {
    std::array<GateDecision, dsb::kFaceCount> decisions{};
    std::array<dsb::DirectionalBuildParams, dsb::kFaceCount> params{};   // final build params (T0: the static params)
    std::uint32_t t0 = 0, t1 = 0, t2 = 0, onnxCalls = 0, treesBuilt = 0;
    // fallbacks = guardFallbacks + nonFiniteFallbacks (a face can count in both), as dsb::SceneStartReport.
    std::uint32_t fallbacks = 0, guardFallbacks = 0, nonFiniteFallbacks = 0;
    double staticBuildMs = 0, descriptorMs = 0, gateMs = 0, inferenceMs = 0, workloadMs = 0, buildMs = 0;
};

[[nodiscard]] bool RunGatedSceneStart(const dsb::DsbScene& scene, const BucketGate& gate, neural::OnnxRuntimeBridge& model,
                                      const dsb::PoseSetConfig& faceRays, std::optional<KbgBucketRuntime>& out,
                                      GatedStartReport& report, std::string& err);

/// The same start with the decisions supplied by the caller (the shuffled-tiers control C2 and tests).
/// `model` may be uninitialised when no decision is T2; otherwise an uninitialised model is an error.
[[nodiscard]] bool RunSceneStartWithDecisions(const dsb::DsbScene& scene,
                                              const std::array<GateDecision, dsb::kFaceCount>& decisions,
                                              neural::OnnxRuntimeBridge& model, const dsb::PoseSetConfig& faceRays,
                                              std::optional<KbgBucketRuntime>& out, GatedStartReport& report,
                                              std::string& err);

} // namespace nosp::kbg
