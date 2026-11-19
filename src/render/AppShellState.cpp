#include "nosp/render/AppShellState.hpp"

#include <cmath>
#include <utility>

namespace nosp::render {

namespace {
constexpr float kPi = 3.14159265358979323846f;

const std::array<KeyBinding, static_cast<std::size_t>(ShellAction::Count_)> kTable = {{
    {KEY_TAB, ShellAction::CycleBackend,    "TAB", "Next backend"},
    {KEY_M,   ShellAction::ToggleAnimation, "M",   "Animate / manual camera"},
    {KEY_H,   ShellAction::ToggleHud,       "H",   "Toggle HUD"},
    {KEY_G,   ShellAction::ToggleGizmos,    "G",   "Toggle gizmos"},
    {KEY_C,   ShellAction::CycleCameraMode, "C",   "Camera mode"},
    {KEY_V,   ShellAction::NextViewpoint,   "V",   "Snap to next viewpoint"},
    {KEY_R,   ShellAction::RestartCamera,   "R",   "Restart replay / reset camera"},
    {KEY_F9,  ShellAction::CaptureFrame,    "F9",  "RenderDoc capture"},
}};
} // namespace

const std::array<KeyBinding, static_cast<std::size_t>(ShellAction::Count_)>& KeyTable() noexcept {
    return kTable;
}

bool LookupAction(int key, ShellAction& out) noexcept {
    for (const KeyBinding& b : kTable) {
        if (b.key == key) { out = b.action; return true; }
    }
    return false;
}

const char* ShellCameraModeName(ShellCameraMode mode) noexcept {
    switch (mode) {
        case ShellCameraMode::FreeOrbit:     return "Free orbit";
        case ShellCameraMode::Replay:        return "Trajectory replay";
        case ShellCameraMode::SnapViewpoint: return "Snap viewpoint";
        default:                        return "?";
    }
}

const char* ViewpointName(std::size_t index) noexcept {
    static constexpr const char* kNames[kViewpointCount] = {"Front", "Back", "Left", "Right", "Top", "Iso"};
    return kNames[index % kViewpointCount];
}

Camera3D SnapViewpointCamera(std::size_t index, Vector3 target, float radius, float fovy) noexcept {
    static constexpr Vector3 kDirs[kViewpointCount] = {
        {0.0f, 0.0f, 1.0f}, {0.0f, 0.0f, -1.0f}, {-1.0f, 0.0f, 0.0f},
        {1.0f, 0.0f, 0.0f}, {0.0f, 1.0f, 0.0f},  {0.577350269f, 0.577350269f, 0.577350269f}};
    const std::size_t i = index % kViewpointCount;
    const Vector3 d = kDirs[i];
    Camera3D c{};
    c.position = Vector3{target.x + d.x * radius, target.y + d.y * radius, target.z + d.z * radius};
    c.target = target;
    // Top view looks along -Y, so "up" must not be parallel to the view axis.
    c.up = (i == 4) ? Vector3{0.0f, 0.0f, -1.0f} : Vector3{0.0f, 1.0f, 0.0f};
    c.fovy = fovy;
    c.projection = CAMERA_PERSPECTIVE;
    return c;
}

Camera3D ReplayPoseCamera(std::size_t i, std::size_t count, Vector3 target,
                          float radius, float height, float fovy) noexcept {
    const std::size_t n = (count == 0) ? 1 : count;
    const float a = 2.0f * kPi * static_cast<float>(i % n) / static_cast<float>(n);
    Camera3D c{};
    c.position = Vector3{target.x + radius * std::cos(a), target.y + height, target.z + radius * std::sin(a)};
    c.target = target;
    c.up = Vector3{0.0f, 1.0f, 0.0f};
    c.fovy = fovy;
    c.projection = CAMERA_PERSPECTIVE;
    return c;
}

PoseDeltaGate::PoseDeltaGate(float sceneRadius, float posThreshold, float angleDegThreshold)
    : cache_([&] {
          nosp::neural::QuantizationConfig q;
          q.sceneRadius = sceneRadius;
          return q;
      }()),
      posThreshold_(posThreshold),
      angleDegThreshold_(angleDegThreshold) {}

bool PoseDeltaGate::ShouldReinfer(const Camera3D& camera) noexcept {
    if (cache_.IsCameraDirty(camera, posThreshold_, angleDegThreshold_)) {
        cache_.UpdateLastCamera(camera);
        ++fires_;
        return true;
    }
    ++skips_;
    return false;
}

void PoseDeltaGate::Reset() noexcept {
    cache_.Clear(); // drops the anchor: the next pose fires
    fires_ = 0;
    skips_ = 0;
}

float ComputeAspect(int width, int height, float fallback) noexcept {
    if (width <= 0 || height <= 0) return fallback;
    return static_cast<float>(width) / static_cast<float>(height);
}

void AppShellState::SetBackendNames(std::vector<std::string> names) {
    backendNames_ = std::move(names);
    if (activeBackend_ >= backendNames_.size()) activeBackend_ = 0;
}

std::string_view AppShellState::BackendName(std::size_t i) const noexcept {
    return (i < backendNames_.size()) ? std::string_view(backendNames_[i]) : std::string_view("(none)");
}

bool AppShellState::Apply(ShellAction action) noexcept {
    switch (action) {
        case ShellAction::CycleBackend:
            if (!backendNames_.empty()) activeBackend_ = (activeBackend_ + 1) % backendNames_.size();
            return false;
        case ShellAction::ToggleAnimation: animate = !animate; return false;
        case ShellAction::ToggleHud:       showHud = !showHud; return false;
        case ShellAction::ToggleGizmos:    showGizmos = !showGizmos; return false;
        case ShellAction::CycleCameraMode:
            cameraMode = static_cast<ShellCameraMode>((static_cast<int>(cameraMode) + 1) %
                                                 static_cast<int>(ShellCameraMode::Count_));
            poseDirty = true;
            return true;
        case ShellAction::NextViewpoint:
            cameraMode = ShellCameraMode::SnapViewpoint;
            viewpointIndex = (viewpointIndex + 1) % kViewpointCount;
            poseDirty = true;
            return true;
        case ShellAction::RestartCamera:
            replayFrame = 0;
            cameraResetRequested = true;
            poseDirty = true;
            return true;
        case ShellAction::CaptureFrame:
            captureRequested = true;
            return true;
        default:
            return false;
    }
}

bool AppShellState::OnKey(int key) noexcept {
    ShellAction a{};
    if (!LookupAction(key, a)) return false;
    Apply(a);
    return true;
}

float AppShellState::OnResize(int newWidth, int newHeight) noexcept {
    if (newWidth > 0 && newHeight > 0) {
        width = newWidth;
        height = newHeight;
    }
    aspect = ComputeAspect(width, height, aspect);
    return aspect;
}

void AppShellState::TickReplay(std::size_t trajectoryLength) noexcept {
    if (cameraMode == ShellCameraMode::Replay && animate && trajectoryLength > 0) {
        replayFrame = (replayFrame + 1) % trajectoryLength;
        poseDirty = true;
    }
}

} // namespace nosp::render
