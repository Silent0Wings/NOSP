// k-means Bucket Gate (idea 35), Stage 2 Item 6: scene start with the gate in front of Model D.
// Compiled only when ONNX Runtime exists (it needs the OnnxRuntimeBridge).
//
// One shared flow (RunGatedFlow) serves both entry points. It composes the steps of dsb::RunSceneStart (idea 34, E2)
// instead of calling it, because RunSceneStart validates a batch of exactly 6:
//   1. T_static (BuildDefaultSAH, shared BuildArena)   2. six descriptors (paid whatever the gate decides)
//   3. decisions: gate.Decide per face (RunGatedSceneStart) or the caller's array (RunSceneStartWithDecisions)
//   4. t2 > 0: ONE ONNX call [t2, 35] over the T2 rows in face order; outputs bound by name, shapes {t2, width}.
//      A refused decode uses dsb::detail::StaticParams and counts as nonFiniteFallbacks, as E2 does.
//   5. t1 + t2 > 0: BuildFaceWorkloads, then T1 and T2 trees through dsb::detail::BuildWithGuardFallback.
//      T0 faces get an empty tree and are served the static tree. t1 + t2 == 0: no workload is built.
//   6. KbgBucketRuntime.
// Output contract and fallbacks: see playground/34_directional_scene_buckets/cpp/src/DsbSceneStart.cpp.
#include "nosp/kbg/GatedSceneStart.hpp"

#include "nosp/dsb/DirectionalTreeBuilder.hpp"
#include "nosp/dsb/SceneDescriptor.hpp"
#include "nosp/spatial/SplitConstrainedBuilder.hpp"

#include <algorithm>
#include <chrono>
#include <cmath>
#include <cstddef>
#include <cstdint>
#include <functional>
#include <span>
#include <string>
#include <utility>
#include <vector>

// Re-declared from playground/34_directional_scene_buckets/cpp/src/DsbSceneStart.cpp (non-inline, C++-mangled).
// Signatures and noexcept specs must match exactly; a change fails at link time.
namespace nosp::dsb::detail {
bool DecodeFaceParams(const float* modeLogits4, float rootT, const float* alphaLogits5, const float* leafLogits3,
                      DirectionalBuildParams& out) noexcept;
DirectionalBuildParams StaticParams() noexcept;
using BuildFn = std::function<bool(const DirectionalBuildParams&, DirectionalBuildStats&, std::string&)>;
bool BuildWithGuardFallback(const BuildFn& build, DirectionalBuildParams& p, std::uint32_t& guardFallbacks,
                            std::string& err);
} // namespace nosp::dsb::detail

namespace nosp::kbg {

namespace {

using Clock = std::chrono::steady_clock;

double MsSince(Clock::time_point t0) {
    return std::chrono::duration<double, std::milli>(Clock::now() - t0).count();
}

/// Where the decisions come from. Exactly one of the two is set.
struct DecisionSource {
    const BucketGate* gate = nullptr;                                     // decided here (timed into gateMs)
    const std::array<GateDecision, dsb::kFaceCount>* supplied = nullptr;  // used as given
};

/// Output-shape check of the Model D heads for a batch of `rows` (the T2 faces): 4 outputs, each rank 2 {rows, width}.
/// Same checks as dsb::detail::ValidateOutputShapes, which is fixed to a batch of 6.
bool ValidateBatchOutputs(const neural::InferenceResult& res, std::size_t rows, std::string& err) {
    static const std::int64_t widths[4] = {4, 1, 5, 3};
    static const char* const names[4] = {"root_mode_logits", "root_t", "alpha_logits", "leaf_logits"};
    if (res.outputs.size() != 4 || res.outputShapes.size() != 4) {
        err = "GatedSceneStart: expected 4 model outputs with shapes";
        return false;
    }
    for (std::size_t h = 0; h < 4; ++h) {
        const auto& sh = res.outputShapes[h];
        if (sh.size() != 2 || sh[0] != static_cast<std::int64_t>(rows) || sh[1] != widths[h]) {
            err = std::string("GatedSceneStart: output '") + names[h] + "' has the wrong shape (want [" +
                  std::to_string(rows) + ", " + std::to_string(widths[h]) + "])";
            return false;
        }
        if (res.outputs[h].size() != static_cast<std::size_t>(widths[h]) * rows) {
            err = std::string("GatedSceneStart: output '") + names[h] + "' has the wrong element count";
            return false;
        }
    }
    return true;
}

bool RunGatedFlow(const dsb::DsbScene& scene, const DecisionSource& src, neural::OnnxRuntimeBridge& model,
                  const dsb::PoseSetConfig& faceRays, std::optional<KbgBucketRuntime>& out, GatedStartReport& report,
                  std::string& err) {
    report = GatedStartReport{};
    out.reset();
    if (scene.tris.empty()) { err = "GatedSceneStart: empty scene"; return false; }
    if (src.gate == nullptr && src.supplied == nullptr) { err = "GatedSceneStart: no decision source"; return false; }

    // Step 1: static tree (also the probe tree of the descriptors and the runtime fallback).
    spatial::BuildArena arena;
    const spatial::BuildConfig baseCfg{};
    const auto tStatic = Clock::now();
    spatial::FlatBVH staticTree = spatial::SplitConstrainedBuilder::BuildDefaultSAH(scene.tris, baseCfg, arena);
    report.staticBuildMs = MsSince(tStatic);

    // Step 2: six descriptors, computed whatever the decisions are, so the timing is comparable.
    const auto tDesc = Clock::now();
    std::vector<float> desc(static_cast<std::size_t>(dsb::kFaceCount) * dsb::kDescriptorV1Dims, 0.0f);
    for (std::uint32_t f = 0; f < dsb::kFaceCount; ++f) {
        dsb::SceneDescriptor d{};
        if (!dsb::ComputeSceneDescriptor(scene, staticTree, static_cast<std::uint8_t>(f), d, err)) return false;
        std::copy(d.begin(), d.end(), desc.begin() + static_cast<std::ptrdiff_t>(f * dsb::kDescriptorV1Dims));
    }
    report.descriptorMs = MsSince(tDesc);

    // Step 3: decisions.
    if (src.gate != nullptr) {
        const auto tGate = Clock::now();
        for (std::uint32_t f = 0; f < dsb::kFaceCount; ++f) {
            const std::span<const float, dsb::kDescriptorV1Dims> row(
                desc.data() + static_cast<std::size_t>(f) * dsb::kDescriptorV1Dims,
                static_cast<std::size_t>(dsb::kDescriptorV1Dims));
            src.gate->Decide(row, report.decisions[f]);
        }
        report.gateMs = MsSince(tGate);
    } else {
        report.decisions = *src.supplied;
    }

    for (std::uint32_t f = 0; f < dsb::kFaceCount; ++f) {
        const Tier tier = report.decisions[f].tier;
        if (tier == Tier::ReuseStatic) ++report.t0;
        else if (tier == Tier::CentroidParams) ++report.t1;
        else ++report.t2;
        report.params[f] = report.decisions[f].params;   // T0 / T1 final; T2 overwritten by the decode below
    }

    // An uninitialised model is an error only when some bucket needs it. Checked after deciding.
    if (report.t2 > 0 && !model.IsInitialized()) {
        err = "GatedSceneStart: model not initialised, but " + std::to_string(report.t2) + " bucket(s) are T2";
        return false;
    }

    // Step 4: ONE batched call over the T2 rows, [t2, 35], in face order.
    if (report.t2 > 0) {
        const std::size_t rows = report.t2;
        std::vector<float> input(rows * dsb::kDescriptorV1Dims, 0.0f);
        std::array<std::size_t, dsb::kFaceCount> t2Row{};   // batch row of each T2 face
        std::size_t r = 0;
        for (std::uint32_t f = 0; f < dsb::kFaceCount; ++f) {
            if (report.decisions[f].tier != Tier::RunModel) continue;
            std::copy(desc.begin() + static_cast<std::ptrdiff_t>(f * dsb::kDescriptorV1Dims),
                      desc.begin() + static_cast<std::ptrdiff_t>((f + 1) * dsb::kDescriptorV1Dims),
                      input.begin() + static_cast<std::ptrdiff_t>(r * dsb::kDescriptorV1Dims));
            t2Row[f] = r;
            ++r;
        }

        const auto tInf = Clock::now();
        const std::vector<std::string> outNames{"root_mode_logits", "root_t", "alpha_logits", "leaf_logits"};
        const neural::InferenceResult res = model.RunInference(
            "scene_face_descriptor", input.data(),
            {static_cast<std::int64_t>(rows), static_cast<std::int64_t>(dsb::kDescriptorV1Dims)}, outNames);
        report.inferenceMs = MsSince(tInf);
        if (!res.success) { err = "GatedSceneStart: inference failed: " + res.errorMessage; return false; }
        if (!ValidateBatchOutputs(res, rows, err)) return false;
        report.onnxCalls = 1;

        // Step 5 (decode + snap): a refused decode falls back to the static params, as E2 does.
        for (std::uint32_t f = 0; f < dsb::kFaceCount; ++f) {
            if (report.decisions[f].tier != Tier::RunModel) continue;
            const std::size_t q = t2Row[f];
            dsb::DirectionalBuildParams p;
            if (!dsb::detail::DecodeFaceParams(&res.outputs[0][q * 4], res.outputs[1][q], &res.outputs[2][q * 5],
                                               &res.outputs[3][q * 3], p)) {
                p = dsb::detail::StaticParams();
                ++report.nonFiniteFallbacks;
            }
            report.params[f] = p;
        }
    }

    // Step 6: face rays and T1 / T2 trees. T0 faces keep an empty tree and are served the static tree.
    std::array<spatial::FlatBVH, dsb::kFaceCount> trees;
    std::array<bool, dsb::kFaceCount> usesStatic{};
    for (std::uint32_t f = 0; f < dsb::kFaceCount; ++f) usesStatic[f] = report.decisions[f].tier == Tier::ReuseStatic;

    const auto tBuild = Clock::now();
    if (report.t1 + report.t2 > 0) {
        std::array<dsb::FaceWorkload, dsb::kFaceCount> workloads;
        const auto tWork = Clock::now();
        if (!dsb::BuildFaceWorkloads(scene, faceRays, workloads, err)) return false;
        report.workloadMs = MsSince(tWork);

        for (std::uint32_t f = 0; f < dsb::kFaceCount; ++f) {
            if (usesStatic[f]) continue;
            dsb::DirectionalBuildParams& p = report.params[f];
            std::string berr;
            const dsb::detail::BuildFn build = [&](const dsb::DirectionalBuildParams& bp,
                                                   dsb::DirectionalBuildStats& st, std::string& e) {
                return dsb::DirectionalTreeBuilder::Build(scene.tris, workloads[f].rays, bp, baseCfg, arena, trees[f],
                                                          e, &st);
            };
            if (!dsb::detail::BuildWithGuardFallback(build, p, report.guardFallbacks, berr)) {
                err = "GatedSceneStart: build failed for face " + std::to_string(f) + ": " + berr;
                return false;
            }
        }
    }
    report.buildMs = MsSince(tBuild);
    report.treesBuilt = report.t1 + report.t2;
    report.onnxCalls = report.t2 > 0 ? 1u : 0u;
    report.fallbacks = report.guardFallbacks + report.nonFiniteFallbacks;

    const BoundingBox& b = scene.bounds;
    const Vector3 centre{0.5f * (b.min.x + b.max.x), 0.5f * (b.min.y + b.max.y), 0.5f * (b.min.z + b.max.z)};
    out.emplace(std::move(trees), usesStatic, std::move(staticTree), centre, dsb::DsbRuntimeConfig{});
    return true;
}

} // namespace

bool RunGatedSceneStart(const dsb::DsbScene& scene, const BucketGate& gate, neural::OnnxRuntimeBridge& model,
                        const dsb::PoseSetConfig& faceRays, std::optional<KbgBucketRuntime>& out,
                        GatedStartReport& report, std::string& err) {
    return RunGatedFlow(scene, DecisionSource{&gate, nullptr}, model, faceRays, out, report, err);
}

bool RunSceneStartWithDecisions(const dsb::DsbScene& scene,
                                const std::array<GateDecision, dsb::kFaceCount>& decisions,
                                neural::OnnxRuntimeBridge& model, const dsb::PoseSetConfig& faceRays,
                                std::optional<KbgBucketRuntime>& out, GatedStartReport& report, std::string& err) {
    return RunGatedFlow(scene, DecisionSource{nullptr, &decisions}, model, faceRays, out, report, err);
}

} // namespace nosp::kbg
