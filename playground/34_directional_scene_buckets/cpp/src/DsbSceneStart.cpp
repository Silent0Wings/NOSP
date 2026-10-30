// Directional Scene Buckets (idea 34), Stage 2 Item 9: one-shot scene start.
// Compiled only when ONNX Runtime exists (it needs the OnnxRuntimeBridge).
//
// ONNX contract of Model D (plan Stage 2 Item 8; export_dsb_onnx.py must produce exactly this):
//   input  "scene_face_descriptor"  float32 [B, 35]   (kDescriptorV1Dims; standardisation baked in as constants;
//                                                      dynamic batch; this code calls it once with B = 6, row r = face r)
//   output "root_mode_logits"       float32 [B, 4]    raw logits, argmax -> RootMode (0 Sah,1 X,2 Y,3 Z)
//   output "root_t"                 float32 [B, 1]    already sigmoid-mapped into [0.1, 0.9]; clamped + snapped here
//   output "alpha_logits"           float32 [B, 5]    argmax -> index into kAlphaSteps
//   output "leaf_logits"            float32 [B, 3]    argmax -> index into kLeafSteps
// Outputs are bound BY NAME and their SHAPES are validated: every output must be rank 2 {6, width} (a transposed
// [4, 6] root_mode_logits is refused, not reinterpreted). Argmax ties keep the lowest index.
// Fallbacks (both counted in report.fallbacks, split into nonFiniteFallbacks / guardFallbacks):
//   - a non-finite value in a face's row is a refused decode: that face uses the static (Sah, alpha 0, leaf 4)
//     params;
//   - a forced root the 5 % guard refuses (DirectionalBuildStats::forcedRootRefused) becomes Sah keeping the
//     predicted alpha / leaf and the tree is rebuilt. ANY OTHER build failure makes RunSceneStart return false.
#include "nosp/dsb/DsbSceneStart.hpp"

#include "nosp/dsb/DirectionalTreeBuilder.hpp"
#include "nosp/dsb/SceneDescriptor.hpp"
#include "nosp/spatial/SplitConstrainedBuilder.hpp"

#include <algorithm>
#include <functional>
#include <chrono>
#include <cmath>
#include <span>
#include <utility>
#include <vector>

namespace nosp::dsb {

// Pure helpers, exposed (non-static, in `detail`) so tests can reach them without a model.
// Tests re-declare these signatures; they are intentionally not in DsbSceneStart.hpp.
namespace detail {

/// Nearest of the 19 t steps (t = 0.1 + 0.8 * s / 18), input clamped to [0.1, 0.9].
float SnapRootT(float t) noexcept {
    if (!std::isfinite(t)) return 0.5f;
    const float top = static_cast<float>(kRootTSteps - 1);
    const float s = std::round((t - 0.1f) / 0.8f * top);
    const float sc = s < 0.0f ? 0.0f : (s > top ? top : s);
    return 0.1f + 0.8f * sc / top;
}

/// Argmax over n floats, ties -> lowest index. False when any value is non-finite.
bool ArgmaxFinite(const float* v, std::size_t n, std::uint8_t& idx) noexcept {
    std::size_t best = 0;
    for (std::size_t i = 0; i < n; ++i) {
        if (!std::isfinite(v[i])) return false;
        if (v[i] > v[best]) best = i;
    }
    idx = static_cast<std::uint8_t>(best);
    return true;
}

/// Decode the 4 heads of one face. False (params untouched) on any non-finite value.
bool DecodeFaceParams(const float* modeLogits4, float rootT, const float* alphaLogits5, const float* leafLogits3,
                      DirectionalBuildParams& out) noexcept {
    std::uint8_t mode = 0, alpha = 0, leaf = 0;
    if (!ArgmaxFinite(modeLogits4, 4, mode) || !ArgmaxFinite(alphaLogits5, 5, alpha) ||
        !ArgmaxFinite(leafLogits3, 3, leaf) || !std::isfinite(rootT)) {
        return false;
    }
    DirectionalBuildParams p;
    p.rootMode = static_cast<RootMode>(mode);
    p.rootT = SnapRootT(rootT);
    p.alphaIdx = alpha;
    p.leafIdx = leaf;
    out = p;
    return true;
}

/// Static params: {Sah, t unused, alpha 0, leaf 4} = the baseline id.
DirectionalBuildParams StaticParams() noexcept {
    DirectionalBuildParams p;
    p.rootMode = RootMode::Sah;
    p.rootT = 0.5f;
    p.alphaIdx = 0;
    p.leafIdx = 1;
    return p;
}

/// Guard fallback: a refused forced root becomes Sah keeping the predicted alpha / leaf. True if it changed anything.
bool ApplyGuardFallback(DirectionalBuildParams& p) noexcept {
    if (p.rootMode == RootMode::Sah) return false;
    p.rootMode = RootMode::Sah;
    p.rootT = 0.5f;
    return true;
}

/// Output-shape check of the Model D heads: 4 outputs, each rank 2 {kFaceCount, width}.
bool ValidateOutputShapes(const neural::InferenceResult& res, std::string& err) {
    static const std::int64_t widths[4] = {4, 1, 5, 3};
    static const char* const names[4] = {"root_mode_logits", "root_t", "alpha_logits", "leaf_logits"};
    if (res.outputs.size() != 4 || res.outputShapes.size() != 4) {
        err = "RunSceneStart: expected 4 model outputs with shapes";
        return false;
    }
    for (int h = 0; h < 4; ++h) {
        const auto& sh = res.outputShapes[h];
        if (sh.size() != 2 || sh[0] != static_cast<std::int64_t>(kFaceCount) || sh[1] != widths[h]) {
            err = std::string("RunSceneStart: output '") + names[h] + "' has the wrong shape (want [" +
                  std::to_string(kFaceCount) + ", " + std::to_string(widths[h]) + "])";
            return false;
        }
        if (res.outputs[h].size() != static_cast<std::size_t>(widths[h]) * kFaceCount) {
            err = std::string("RunSceneStart: output '") + names[h] + "' has the wrong element count";
            return false;
        }
    }
    return true;
}

using BuildFn = std::function<bool(const DirectionalBuildParams&, DirectionalBuildStats&, std::string&)>;

/// Build one face tree. Only a guard refusal (stats.forcedRootRefused) triggers the Sah fallback (alpha / leaf kept,
/// guardFallbacks incremented); any other failure returns false with the ORIGINAL build error in `err`.
bool BuildWithGuardFallback(const BuildFn& build, DirectionalBuildParams& p, std::uint32_t& guardFallbacks,
                            std::string& err) {
    DirectionalBuildStats stats;
    std::string berr;
    if (build(p, stats, berr)) return true;
    if (!stats.forcedRootRefused || !ApplyGuardFallback(p)) { err = berr; return false; }
    ++guardFallbacks;
    stats = DirectionalBuildStats{};
    berr.clear();
    if (build(p, stats, berr)) return true;
    err = berr;
    return false;
}

} // namespace detail

namespace {

using Clock = std::chrono::steady_clock;
double MsSince(Clock::time_point t0) {
    return std::chrono::duration<double, std::milli>(Clock::now() - t0).count();
}

} // namespace

bool RunSceneStart(const DsbScene& scene, neural::OnnxRuntimeBridge& model, const PoseSetConfig& faceRays,
                   std::optional<DsbBucketRuntime>& out, SceneStartReport& report, std::string& err) {
    report = SceneStartReport{};
    out.reset();
    if (!model.IsInitialized()) { err = "RunSceneStart: model not initialised"; return false; }
    if (scene.tris.empty()) { err = "RunSceneStart: empty scene"; return false; }

    // Step 2: static tree (also the probe tree of the descriptors and the runtime fallback).
    spatial::BuildArena arena;
    const spatial::BuildConfig baseCfg{};
    spatial::FlatBVH staticTree = spatial::SplitConstrainedBuilder::BuildDefaultSAH(scene.tris, baseCfg, arena);

    // Step 3: six descriptors.
    const auto tDesc = Clock::now();
    std::vector<float> input(static_cast<std::size_t>(kFaceCount) * kDescriptorV1Dims, 0.0f);
    for (std::uint32_t f = 0; f < kFaceCount; ++f) {
        SceneDescriptor d{};
        if (!ComputeSceneDescriptor(scene, staticTree, static_cast<std::uint8_t>(f), d, err)) return false;
        std::copy(d.begin(), d.end(), input.begin() + static_cast<std::ptrdiff_t>(f * kDescriptorV1Dims));
    }
    report.descriptorMs = MsSince(tDesc);

    // Step 4: ONE batched call [6, 35].
    const auto tInf = Clock::now();
    const std::vector<std::string> outNames{"root_mode_logits", "root_t", "alpha_logits", "leaf_logits"};
    const neural::InferenceResult res = model.RunInference(
        "scene_face_descriptor", input.data(),
        {static_cast<std::int64_t>(kFaceCount), static_cast<std::int64_t>(kDescriptorV1Dims)}, outNames);
    report.inferenceMs = MsSince(tInf);
    if (!res.success) { err = "RunSceneStart: inference failed: " + res.errorMessage; return false; }
    if (!detail::ValidateOutputShapes(res, err)) return false;

    // Step 5: decode (+ snap); a refused decode falls back to the static params.
    for (std::uint32_t f = 0; f < kFaceCount; ++f) {
        DirectionalBuildParams p;
        if (!detail::DecodeFaceParams(&res.outputs[0][f * 4], res.outputs[1][f], &res.outputs[2][f * 5],
                                      &res.outputs[3][f * 3], p)) {
            p = detail::StaticParams();
            ++report.nonFiniteFallbacks;
        }
        report.params[f] = p;
    }

    // Step 6: face rays + six trees.
    std::array<FaceWorkload, kFaceCount> workloads;
    if (!BuildFaceWorkloads(scene, faceRays, workloads, err)) return false;

    const auto tBuild = Clock::now();
    std::array<spatial::FlatBVH, kFaceCount> trees;
    for (std::uint32_t f = 0; f < kFaceCount; ++f) {
        const std::span<const Ray> rays(workloads[f].rays);
        DirectionalBuildParams& p = report.params[f];
        std::string berr;
        const detail::BuildFn build = [&](const DirectionalBuildParams& bp, DirectionalBuildStats& st,
                                          std::string& e) {
            return DirectionalTreeBuilder::Build(scene.tris, rays, bp, baseCfg, arena, trees[f], e, &st);
        };
        if (!detail::BuildWithGuardFallback(build, p, report.guardFallbacks, berr)) {
            err = "RunSceneStart: build failed for face " + std::to_string(f) + ": " + berr;
            return false;
        }
    }
    report.buildMs = MsSince(tBuild);
    report.fallbacks = report.guardFallbacks + report.nonFiniteFallbacks;

    const BoundingBox& b = scene.bounds;
    const Vector3 centre{0.5f * (b.min.x + b.max.x), 0.5f * (b.min.y + b.max.y), 0.5f * (b.min.z + b.max.z)};
    out.emplace(std::move(trees), std::move(staticTree), centre, DsbRuntimeConfig{});
    return true;
}

} // namespace nosp::dsb
