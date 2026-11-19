#pragma once

// Oracle refit-gate path test of the runtime replay (backlog `plane-validity-radius-heatmap`,
// sub-task `path-test`, plan_plane_validity_radius_heatmap.md Stage 2 Item 5).
//
// `nosp_runtime_replay --predictor oracle --refit-gate every-frame|fixed|radius-map [--map M.nospvrm]`
// plays the same scripted camera paths as the model paths, but the "inference" is the labeler
// (PlaneRetentionProbe::ScorePose, no ONNX): when the gate fires, the held plane becomes the
// oracle winner of THAT frame (WinningPlaneFromScore) and its tree is built once; when the gate
// holds, the previous plane stays. Every frame is scored against the oracle regardless of the
// gate, so each gate is comparable on:
//   inferred   did the gate fire (an inference ran),
//   rho        (C_SAH - C_held) / (C_SAH - C_opt) of the held plane on this frame (NaN = flat),
//   pass       rho >= 0.97, or for a flat frame C_held <= C_opt (1 + eps) (the probe's own rule,
//              ComputeRetentionVerdict, so a path rho is comparable to a heat-map rho),
//   C_held / C_SAH.
// Costs are the probe's (ViewpointMetricProfiler primaryCost on the ray grid of --rays, jitter
// seed 0). The oracle search is the expensive part and runs on every frame whatever the gate does
// (ground truth); `inference_ms` in the timing file is that wall time on the frames where the gate
// fired.
//
// ReplayRow mapping: gate = inference_ran = the gate fired; cache_hit = false; stabilizer off;
// rebuild_ran = the held plane changed (one BuildHeldTree); cost_tree = C_held (the SAH cost when the
// held plane is rejected as degenerate, counted); cost_sah = C_SAH.
//
// Refusals (exit codes follow nosp_runtime_replay): 2 map missing / truncated / bad magic, version,
// CRC; 4 the map was built for a different mesh; 3 a radius-map gate without a map.
// The held-plane source is the oracle only; `--held model` (Model 1 as the inference) is not wired.

#include "nosp/neural/RefitGate.hpp"
#include "nosp/neural/RuntimeReplay.hpp"
#include "nosp/neural/ValidityRadiusMap.hpp"
#include "nosp/spatial/PlaneRetentionProbe.hpp"

#include <cstdint>
#include <filesystem>
#include <memory>
#include <span>
#include <string>
#include <vector>

namespace nosp::neural {

struct RefitGateReplayOptions {
    RefitGateKind gate = RefitGateKind::EveryFrame;
    std::filesystem::path mapPath;       ///< required for radius-map, refused otherwise
    float fixedPositionR = 0.05f;
    float fixedAngleDeg = 2.5f;
    std::uint32_t fixedEveryFrames = 0;  ///< fixed gate: > 0 = stride of N frames instead of thresholds
};

struct RefitGateReplaySetup {
    int exitCode = 0;
    std::string error;
    RefitGateReplayOptions options;
    std::shared_ptr<const ValidityRadiusMap> map;                 ///< radius-map gate only
    std::shared_ptr<const nosp::spatial::PlaneRetentionProbe> probe; ///< the oracle (its trees are built once)
    BoundingBox bounds{};
    float sceneRadius = 1.0f;
    float retentionThreshold = 0.97f;
    float epsilonFlat = 0.005f;
    std::string summary;
};

/// Builds the oracle probe over `tris` (ray grid `rayGrid` x `rayGrid`, which must be the replay's
/// --rays) and loads the map. `tris` must outlive the setup.
[[nodiscard]] RefitGateReplaySetup PrepareRefitGateReplay(std::span<const nosp::spatial::Triangle> tris,
                                                          const RefitGateReplayOptions& options,
                                                          std::uint32_t rayGrid);

struct RefitGateReplayRow {
    bool inferred = false;
    bool switched = false;       ///< the held plane changed this frame
    bool flat = false;
    bool pass = false;
    bool heldRejected = false;   ///< the held plane was degenerate; cost_tree fell back to the SAH cost
    float rho = 0.0f;            ///< NaN when flat
    double cHeld = 0.0, cOpt = 0.0, cSah = 0.0;
};

struct RefitGateReplayRun {
    std::vector<ReplayRow> rows;
    std::vector<RefitGateReplayRow> extra;  ///< parallel to rows
    std::uint32_t inferences = 0, switches = 0, passFrames = 0, flatFrames = 0, rejected = 0;
    std::uint64_t gateInferences = 0, gateSkips = 0, gateFallbacks = 0; ///< the gate's own counters
    double passRate = 0.0;       ///< passFrames / frames (the "rho >= 0.97 on >= 97% of frames" figure)
    double minRho = 0.0;         ///< minimum non-flat rho (NaN when every frame is flat)
};

[[nodiscard]] RefitGateReplayRun RunRefitGateReplay(std::span<const nosp::spatial::Triangle> tris,
                                                    const ReplayConfig& cfg, const RefitGateReplaySetup& setup);

/// frame,inferred,switched,flat,pass,held_rejected,rho,c_held,c_opt,c_sah (deterministic).
[[nodiscard]] std::string RefitGateReplayCsv(const RefitGateReplayRun& run);
[[nodiscard]] std::string RefitGateReplayMarkdown(const RefitGateReplaySetup& setup,
                                                  std::span<const ReplaySummary> summaries,
                                                  std::span<const RefitGateReplayRun> runs);

} // namespace nosp::neural
