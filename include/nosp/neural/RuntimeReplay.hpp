#pragma once

// Runtime inference replay (runtime-inference-replay-runner,
// plan_runtime_inference_replay_runner.md): the runtime loop assembled with a
// real predictor along scripted camera paths, measuring per frame what ran
// (refit gate -> cache -> inference -> stabilizer -> rebuild) and what the
// current tree costs against SAH on the SAME rays.

#include "nosp/Core.hpp"
#include "nosp/neural/DynamicPartitionController.hpp"
#include "nosp/spatial/MeshSplitter.hpp" // Triangle

#include <cstdint>
#include <filesystem>
#include <span>
#include <string>
#include <string_view>
#include <vector>

namespace nosp::neural {

/// Scripted replay paths (deterministic functions of (bounds, seed, frame)):
///  static      one pose for every frame;
///  slow_orbit  azimuth +0.2 deg / frame;
///  fast_orbit  azimuth +3 deg / frame;
///  jitter      the static pose + N(0, 0.1 deg) azimuth/elevation noise;
///  revisit     azimuth 30 -> 150 deg over the first half, back over the second (1 deg / frame);
///  teleport    jumps between 6 fixed poses every 20 frames.
enum class ReplayPath : std::uint8_t { Static, SlowOrbit, FastOrbit, Jitter, Revisit, Teleport };
inline constexpr ReplayPath kAllReplayPaths[] = { ReplayPath::Static, ReplayPath::SlowOrbit, ReplayPath::FastOrbit,
                                                  ReplayPath::Jitter, ReplayPath::Revisit, ReplayPath::Teleport };

/// Outcome of preparing a controller Config for a Model 1 ONNX.
struct Model1Setup {
    int exitCode = 0;    ///< 0 ok; 2 missing file / bad pose stamps; 4 unbound (no nosp.dataset_sha256)
    std::string error;   ///< one sentence when exitCode != 0
    std::string encoder; ///< "pose7 (center ..., radius ...)" or "default (PoseTensorEncoder)"
};

/// Point `cc` at the Model 1 ONNX `path`: refuse a missing or unbound model, and
/// select FeatureMode::Pose7 with the stamped normalization when the model says
/// `nosp.pose_features=p_hat_quat7` (runtime-encoder-parity). The caller still
/// checks DynamicPartitionController::HasModel1Predictor() after construction
/// (an inert model -- wrong outputs or width -- is exit 2 there too). Shared by
/// nosp_runtime_replay and NeuralRuntimeDemo.
[[nodiscard]] Model1Setup ConfigureModel1(const std::string& path, DynamicPartitionController::Config& cc);

[[nodiscard]] std::string_view ReplayPathName(ReplayPath p) noexcept;
[[nodiscard]] bool ParseReplayPath(std::string_view name, ReplayPath& out) noexcept;

struct ReplayConfig {
    ReplayPath path = ReplayPath::Static;
    std::uint32_t frames = 300;
    float hz = 60.0f;            ///< frame i has t = i / hz (the stabilizer's clock)
    std::uint32_t rayGrid = 32;  ///< M x M rays per frame for both cost columns
    std::uint64_t seed = 1337;   ///< jitter noise
    float elevationDeg = 20.0f;
    bool useCache = true;
    bool useStabilizer = true;
};

/// Frame `frame` of the path around `bounds` (orbit radius: OrbitRig::AutoRadius, fovy 45).
[[nodiscard]] Camera3D ReplayCamera(const BoundingBox& bounds, const ReplayConfig& cfg, std::uint32_t frame,
                                    float* azimuthDeg = nullptr, float* elevationDeg = nullptr) noexcept;

struct ReplayRow {
    std::uint32_t frame = 0;
    float azimuthDeg = 0.0f, elevationDeg = 0.0f;
    bool gate = false;          ///< ShouldRefit() answered true
    bool cacheHit = false, inferenceRan = false, stabilizerAccepted = true, rebuildRan = false;
    int axis = -1;              ///< split of the tree built this frame (-1: none built / SAH)
    float offset = 0.0f;
    float costTree = 0.0f;      ///< the CURRENT tree on this frame's rays
    float costSah = 0.0f;       ///< the SAH tree on the same rays
    float inferenceMs = 0.0f, rebuildMs = 0.0f; ///< timing (separate file; not deterministic)
    /// The counters behind costTree / costSah (separate file, ReplayCountsCsv).
    /// Filled by RunReplay; the other replay runners leave them at 0.
    std::uint64_t boxTestsTree = 0, triTestsTree = 0, boxTestsSah = 0, triTestsSah = 0;
};

struct ReplaySummary {
    std::string path;
    std::uint32_t frames = 0, gateOpen = 0, inferences = 0, cacheHits = 0, rebuilds = 0, suppressed = 0;
    double inferencesPerFrame = 0.0, rebuildsPerSec = 0.0, cacheHitRate = 0.0, meanCostRatio = 0.0;
    double p50InferenceMs = 0.0, p99InferenceMs = 0.0, p50RebuildMs = 0.0, p99RebuildMs = 0.0;
};

/// Run one path. The controller is the caller's (its predictor installed); the
/// runner owns the PredictionCache and SplitStabilizer it hooks in (per
/// `cfg.useCache` / `cfg.useStabilizer`) and unhooks them on return. The SAH
/// reference tree is built once (static scene).
[[nodiscard]] std::vector<ReplayRow> RunReplay(std::span<const nosp::spatial::Triangle> tris,
                                               const ReplayConfig& cfg, DynamicPartitionController& controller);

[[nodiscard]] ReplaySummary Summarize(const ReplayConfig& cfg, std::span<const ReplayRow> rows);

/// Non-timing columns only (deterministic for a fixed path, model and seed).
[[nodiscard]] std::string ReplayCsv(std::span<const ReplayRow> rows);
/// frame,inference_ms,rebuild_ms.
[[nodiscard]] std::string ReplayTimingCsv(std::span<const ReplayRow> rows);
/// frame,box_tests_tree,tri_tests_tree,box_tests_sah,tri_tests_sah (deterministic).
/// A file of its own, so ReplayCsv's columns stay byte-identical.
[[nodiscard]] std::string ReplayCountsCsv(std::span<const ReplayRow> rows);
[[nodiscard]] std::string ReplaySummaryMarkdown(std::span<const ReplaySummary> rows, const std::string& model);

} // namespace nosp::neural
