#pragma once

// Pure (window-free) state for the interactive app shell (src/main.cpp):
// the single key->action table, the M animation toggle, camera-mode state
// machine, the pose-delta hysteresis gate and the resize aspect computation.
// main.cpp only reads input, calls these pieces and draws.
//
// The only Raylib dependency is the Camera3D POD and the KEY_* integer codes;
// nothing here opens a window or touches the GPU.

#include "raylib.h"
#include "nosp/neural/PredictionCache.hpp"

#include <array>
#include <cstddef>
#include <string>
#include <string_view>
#include <vector>

namespace nosp::render {

// ---------------------------------------------------------------------------
// keybinding-map: one table, bound and drawn from the same rows.
// ---------------------------------------------------------------------------
enum class ShellAction {
    CycleBackend,     ///< next registry backend
    ToggleAnimation,  ///< M: animated / manual camera
    ToggleHud,
    ToggleGizmos,
    CycleCameraMode,  ///< free orbit -> replay -> snap viewpoint
    NextViewpoint,    ///< snap to the next viewpoint
    RestartCamera,    ///< restart replay / reset free orbit
    CaptureFrame,     ///< RenderDoc capture
    Count_
};

struct KeyBinding {
    int key;                 ///< Raylib KeyboardKey value
    ShellAction action;
    const char* keyLabel;    ///< shown in the HUD, e.g. "TAB"
    const char* description; ///< shown in the HUD
};

/// The one key table (fixed size, no allocation).
[[nodiscard]] const std::array<KeyBinding, static_cast<std::size_t>(ShellAction::Count_)>& KeyTable() noexcept;

/// True and `out` set when the key is bound.
[[nodiscard]] bool LookupAction(int key, ShellAction& out) noexcept;

// ---------------------------------------------------------------------------
// camera-modes
// ---------------------------------------------------------------------------
enum class ShellCameraMode { FreeOrbit, Replay, SnapViewpoint, Count_ };

[[nodiscard]] const char* ShellCameraModeName(ShellCameraMode mode) noexcept;

inline constexpr std::size_t kViewpointCount = 6;

/// Fixed snap viewpoints (front, back, left, right, top, iso) around `target`
/// at `radius`. Index wraps modulo kViewpointCount.
[[nodiscard]] Camera3D SnapViewpointCamera(std::size_t index, Vector3 target, float radius, float fovy) noexcept;
[[nodiscard]] const char* ViewpointName(std::size_t index) noexcept;

/// Recorded-trajectory stand-in: pose `i` of `count` on a circular orbit at
/// the given height. Replay loops (i wraps modulo count).
[[nodiscard]] Camera3D ReplayPoseCamera(std::size_t i, std::size_t count, Vector3 target,
                                        float radius, float height, float fovy) noexcept;

// ---------------------------------------------------------------------------
// pose-delta-hysteresis
// ---------------------------------------------------------------------------
/// Re-inference gate. Fires only when the camera moved beyond the position
/// (fraction of sceneRadius) or angle threshold since the last FIRE (not since
/// the last frame), so sub-threshold jitter never flickers and slow drift
/// still fires once it accumulates. Reuses PredictionCache::IsCameraDirty.
class PoseDeltaGate {
public:
    explicit PoseDeltaGate(float sceneRadius = 1.0f, float posThreshold = 0.05f,
                           float angleDegThreshold = 2.5f);

    /// True when inference must re-run for this pose (first call, or past a
    /// threshold). On true the anchor pose moves to `camera`.
    bool ShouldReinfer(const Camera3D& camera) noexcept;

    [[nodiscard]] std::size_t FireCount() const noexcept { return fires_; }
    [[nodiscard]] std::size_t SkipCount() const noexcept { return skips_; }
    void Reset() noexcept;

private:
    nosp::neural::PredictionCache cache_;
    float posThreshold_;
    float angleDegThreshold_;
    std::size_t fires_ = 0;
    std::size_t skips_ = 0;
};

// ---------------------------------------------------------------------------
// resize-handling
// ---------------------------------------------------------------------------
/// width/height; a zero/negative (minimized) size returns `fallback`.
[[nodiscard]] float ComputeAspect(int width, int height, float fallback = 16.0f / 9.0f) noexcept;

// ---------------------------------------------------------------------------
// AppShellState: the one mutable owner.
// ---------------------------------------------------------------------------
class AppShellState {
public:
    /// Backend names come from the registry (RegisterDefaultBackends in
    /// main.cpp); the state never hard-codes them.
    void SetBackendNames(std::vector<std::string> names);

    [[nodiscard]] std::size_t BackendCount() const noexcept { return backendNames_.size(); }
    [[nodiscard]] std::size_t ActiveBackend() const noexcept { return activeBackend_; }
    [[nodiscard]] std::string_view BackendName(std::size_t i) const noexcept;
    [[nodiscard]] std::string_view ActiveBackendName() const noexcept { return BackendName(activeBackend_); }

    /// Apply an action to the pure state. Returns true when the caller must
    /// also act (CaptureFrame, camera re-pose).
    bool Apply(ShellAction action) noexcept;

    /// LookupAction + Apply. False when the key is unbound.
    bool OnKey(int key) noexcept;

    /// Window size change; returns the new aspect (unchanged on a bad size).
    float OnResize(int newWidth, int newHeight) noexcept;

    /// Advance the replay one frame when animating in Replay mode.
    void TickReplay(std::size_t trajectoryLength) noexcept;

    bool showHud = true;
    bool showGizmos = true;
    bool animate = true;               ///< M: true = auto orbit / replay advances; false = manual camera
    ShellCameraMode cameraMode = ShellCameraMode::FreeOrbit;
    std::size_t viewpointIndex = 0;
    std::size_t replayFrame = 0;
    int width = 1280;
    int height = 720;
    float aspect = 1280.0f / 720.0f;
    bool captureRequested = false;     ///< set by CaptureFrame, cleared by the caller
    bool cameraResetRequested = false; ///< set by RestartCamera, cleared by the caller
    bool poseDirty = true;             ///< camera must be re-posed from the mode (replay/snap)

private:
    std::vector<std::string> backendNames_;
    std::size_t activeBackend_ = 0;
};

} // namespace nosp::render
