// The app's free (fly) camera on the running screen (owner 2026-11-23): yaw turns all the way round and keeps going (it is
// wrapped into [-pi, pi), never clamped); pitch stops just short of straight up and down (+-89 degrees) so the view never
// flips. Header-only maths on raylib's Camera3D, so the turn can be tested without a window (tests/ui/test_fly_camera.cpp).
// The recorded camera paths never come here: they set the camera from their own files.
#pragma once

#include "raylib.h"

#include <algorithm>
#include <cmath>

namespace nosp::ui {

inline constexpr float kFlyPi = 3.14159265358979323846f;
inline constexpr float kFlyPitchLimit = 89.0f * kFlyPi / 180.0f;

/// `a` wrapped into [-pi, pi).
inline float WrapAngle(float a) {
    a = std::fmod(a + kFlyPi, 2.0f * kFlyPi);
    if (a < 0.0f) a += 2.0f * kFlyPi;
    return a - kFlyPi;
}

/// The fly camera's own angles. Yaw 0 looks along +Z; a positive yaw step turns left (counter-clockwise seen from above).
struct FlyCamera {
    float yaw = 0.0f;   ///< radians, always in [-pi, pi)
    float pitch = 0.0f; ///< radians, in [-89, 89] degrees
    bool ready = false; ///< false: the angles are taken from the camera on the next step
};

/// One frame of input, already scaled by the frame time: turns in radians, moves in world units.
struct FlyInput {
    float turnRight = 0.0f; ///< > 0 turns right
    float lookUp = 0.0f;    ///< > 0 looks up
    float forward = 0.0f;   ///< along the view direction
    float right = 0.0f;     ///< sideways, level with the ground
    float up = 0.0f;        ///< straight up (world Y)
};

/// The view direction of the angles (unit length).
inline Vector3 FlyDirection(const FlyCamera& f) {
    return Vector3{ std::cos(f.pitch) * std::sin(f.yaw), std::sin(f.pitch), std::cos(f.pitch) * std::cos(f.yaw) };
}

/// Takes the angles from a camera's position and target (the path's last frame when the free camera starts).
inline void FlyFromCamera(FlyCamera& f, const Camera3D& cam) {
    const float dx = cam.target.x - cam.position.x, dy = cam.target.y - cam.position.y, dz = cam.target.z - cam.position.z;
    const float flat = std::sqrt(dx * dx + dz * dz);
    f.yaw = flat > 1e-6f ? WrapAngle(std::atan2(dx, dz)) : 0.0f;
    f.pitch = std::clamp(std::atan2(dy, std::max(flat, 1e-6f)), -kFlyPitchLimit, kFlyPitchLimit);
    f.ready = true;
}

/// Applies one frame: yaw wraps (no limit), pitch is clamped, the camera moves and looks along the new direction.
inline void FlyStep(FlyCamera& f, Camera3D& cam, const FlyInput& in) {
    if (!f.ready) FlyFromCamera(f, cam);
    f.yaw = WrapAngle(f.yaw - in.turnRight);
    f.pitch = std::clamp(f.pitch + in.lookUp, -kFlyPitchLimit, kFlyPitchLimit);
    const Vector3 d = FlyDirection(f);
    const Vector3 r{ -std::cos(f.yaw), 0.0f, std::sin(f.yaw) }; // level right vector: d x (0, 1, 0), normalised
    const float dx = cam.target.x - cam.position.x, dy = cam.target.y - cam.position.y, dz = cam.target.z - cam.position.z;
    const float dist = std::max(std::sqrt(dx * dx + dy * dy + dz * dz), 1e-3f);
    cam.position.x += d.x * in.forward + r.x * in.right;
    cam.position.y += d.y * in.forward + in.up;
    cam.position.z += d.z * in.forward + r.z * in.right;
    cam.target = Vector3{ cam.position.x + d.x * dist, cam.position.y + d.y * dist, cam.position.z + d.z * dist };
    cam.up = Vector3{ 0.0f, 1.0f, 0.0f };
}

/// One frame of the user's input for the fly camera (every free camera of the app uses it): W / S forward / back, A / D
/// sideways, E / Q (or Space / Left Ctrl) up / down, the arrows turn and look, the mouse turns while the right button is held
/// (the cursor is hidden and locked then, so a turn never stops at the window's edge), Shift moves three times faster, the
/// wheel moves forward / back. `mouseLook` keeps the right-button state between frames.
inline FlyInput ReadFlyInput(bool& mouseLook, float unitsPerSecond) {
    if (IsMouseButtonPressed(MOUSE_BUTTON_RIGHT) && !mouseLook) {
        DisableCursor();
        mouseLook = true;
    }
    if (mouseLook && !IsMouseButtonDown(MOUSE_BUTTON_RIGHT)) {
        EnableCursor();
        mouseLook = false;
    }
    const float dt = std::min(GetFrameTime(), 0.1f);
    const float speed = (IsKeyDown(KEY_LEFT_SHIFT) ? 3.0f : 1.0f) * unitsPerSecond * dt;
    constexpr float kTurn = 1.5f;    // radians a second with the arrow keys
    constexpr float kMouse = 0.003f; // radians per pixel of mouse movement
    FlyInput in;
    if (mouseLook) {
        const Vector2 d = GetMouseDelta();
        in.turnRight += d.x * kMouse;
        in.lookUp -= d.y * kMouse;
    }
    if (IsKeyDown(KEY_RIGHT)) in.turnRight += kTurn * dt;
    if (IsKeyDown(KEY_LEFT)) in.turnRight -= kTurn * dt;
    if (IsKeyDown(KEY_UP)) in.lookUp += kTurn * dt;
    if (IsKeyDown(KEY_DOWN)) in.lookUp -= kTurn * dt;
    if (IsKeyDown(KEY_W)) in.forward += speed;
    if (IsKeyDown(KEY_S)) in.forward -= speed;
    if (IsKeyDown(KEY_D)) in.right += speed;
    if (IsKeyDown(KEY_A)) in.right -= speed;
    if (IsKeyDown(KEY_E) || IsKeyDown(KEY_SPACE)) in.up += speed;
    if (IsKeyDown(KEY_Q) || IsKeyDown(KEY_LEFT_CONTROL)) in.up -= speed;
    in.forward += GetMouseWheelMove() * unitsPerSecond * 0.2f;
    return in;
}

} // namespace nosp::ui
