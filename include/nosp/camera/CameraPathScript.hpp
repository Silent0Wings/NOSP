#pragma once

#include "nosp/Core.hpp"

#include <cstdint>
#include <string_view>
#include <vector>

namespace nosp::camera {

/// Scripted camera path families for path-replay benchmarking (plan
/// .ignore/implementation/plan_onion_operational_inference_layer.md, Phase 0).
///
/// A path is a deterministic, stateless function of (bounds, config, frameIndex):
/// frame i has timestamp t = i / hz and its camera is derived from the frame
/// index alone, so replays are bit-identical across runs, machines, and thread
/// configurations, and any frame can be evaluated independently (no integrator
/// state). Generation is pure math: only Raylib data types are referenced,
/// never Raylib functions, so paths are testable without a window.
enum class PathKind : std::uint8_t {
    SlowOrbit = 0,  ///< Inspection turntable: constant radius, one full azimuth revolution
    FlyThrough,     ///< Radial zoom traversing multiple concentric shells (log-space dolly)
    SubpixelJitter, ///< Resting pose with sub-pixel noise-floor jitter
    FastFlick,      ///< High-velocity sudden pans: piecewise holds with fast smoothstep slews
};

/// Parameters controlling scripted path generation. All angles are degrees.
struct PathScriptConfig {
    PathKind kind = PathKind::SlowOrbit;
    float hz = 60.0f;           ///< Frame rate; frame i has t = i / hz seconds
    float durationSec = 10.0f;  ///< Total frames = max(1, round(hz * durationSec))
    float fovyDeg = 45.0f;      ///< Vertical field of view in degrees (0, 179)
    float fitMargin = 1.15f;    ///< Auto-fit radius margin (same convention as OrbitParams)
    std::uint64_t seed = 1337;  ///< Jitter / flick target sequence seed
};

/// One path sample: a ready-to-use camera plus its timestamp in seconds.
struct PathFrame {
    Camera3D camera{};
    float t = 0.0f; ///< Seconds since path start (frameIndex / hz)
};

/// Parse a CLI path name ("slow_orbit", "fly_through", "subpixel_jitter",
/// "fast_flick") into a PathKind. Returns false on an unknown name (out untouched).
[[nodiscard]] bool ParsePathKind(std::string_view name, PathKind& out) noexcept;

/// Stable lowercase name of a path kind (inverse of ParsePathKind).
[[nodiscard]] std::string_view PathKindName(PathKind kind) noexcept;

/// Total frame count: max(1, round(hz * durationSec)). Non-positive hz or
/// duration yields 1 frame (the path degenerates to its t = 0 pose).
[[nodiscard]] std::uint32_t PathFrameCount(const PathScriptConfig& config) noexcept;

/// Generate one frame of the scripted path around `bounds`.
///
/// Deterministic pure function of (bounds, config, frameIndex): identical inputs
/// produce bit-identical cameras. frameIndex is wrapped modulo PathFrameCount,
/// so out-of-range indices cycle instead of clamping.
[[nodiscard]] PathFrame GeneratePathFrame(const BoundingBox& bounds,
                                          const PathScriptConfig& config,
                                          std::uint32_t frameIndex) noexcept;

/// Whole-path convenience: GeneratePathFrame for every frame, in order.
[[nodiscard]] std::vector<PathFrame> GeneratePath(const BoundingBox& bounds,
                                                  const PathScriptConfig& config);

/// Camera pose record for view `id`, using the frozen datagen convention
/// (plan_batch_data_collector section 3, BatchDataCollector::MakePoseRecord):
/// dir = normalize(target - position), yaw = atan2(dir.z, dir.x),
/// pitch = asin(dir.y), quaternion q = Ry(yaw) * Rx(pitch), canonicalized to
/// qw >= 0. Pure double math; deterministic across platforms and thread counts.
[[nodiscard]] CameraPoseRecord MakePoseRecord(const Camera3D& cam, std::uint32_t id) noexcept;

} // namespace nosp::camera
