// The running screen's free camera (include/nosp/ui/FlyCamera.hpp): yaw turns past 360 degrees and keeps going (wrapped, never
// clamped), pitch stops at +-89 degrees, moving keeps the view direction. Prints the yaw sequence of a 2.5-turn spin.
#include "nosp/ui/FlyCamera.hpp"

#include <cmath>
#include <cstdio>

namespace {

int failures = 0;

void Check(bool ok, const char* what) {
    if (!ok) {
        std::printf("FAIL %s\n", what);
        ++failures;
    }
}

float Deg(float r) { return r * 180.0f / nosp::ui::kFlyPi; }

} // namespace

int main() {
    using namespace nosp::ui;
    Camera3D cam{};
    cam.position = Vector3{ 0.0f, 1.0f, -5.0f };
    cam.target = Vector3{ 0.0f, 1.0f, 0.0f };
    cam.up = Vector3{ 0.0f, 1.0f, 0.0f };
    cam.fovy = 45.0f;
    FlyCamera fly;

    // 2.5 turns to the right in 1-degree steps: the view direction must follow the total angle every step (no stop).
    const float step = kFlyPi / 180.0f;
    float total = 0.0f;
    int stuck = 0;
    for (int i = 1; i <= 900; ++i) {
        const float before = fly.ready ? fly.yaw : 0.0f;
        FlyInput in;
        in.turnRight = step;
        FlyStep(fly, cam, in);
        total += step;
        const float expectYaw = WrapAngle(-total);
        if (std::fabs(WrapAngle(fly.yaw - expectYaw)) > 1e-3f) ++stuck;
        if (std::fabs(WrapAngle(fly.yaw - before)) < 0.5f * step) ++stuck;
        Check(fly.yaw >= -kFlyPi && fly.yaw < kFlyPi, "yaw stays in [-pi, pi)");
        if (i % 90 == 0) std::printf("  turned %4d deg -> yaw %7.1f deg\n", i, Deg(fly.yaw));
    }
    Check(stuck == 0, "yaw follows every step of a 900-degree turn");
    // after 900 degrees right (2.5 turns) the camera looks the opposite way: from +Z to -Z
    const Vector3 d = FlyDirection(fly);
    Check(std::fabs(d.z + 1.0f) < 1e-3f && std::fabs(d.x) < 1e-3f, "2.5 turns end looking backwards");
    // the camera's target follows the angle
    Check(std::fabs((cam.target.z - cam.position.z) / 5.0f - d.z) < 1e-3f, "the target follows the yaw");

    // turning left wraps the other way
    for (int i = 0; i < 720; ++i) {
        FlyInput in;
        in.turnRight = -step;
        FlyStep(fly, cam, in);
    }
    Check(std::fabs(WrapAngle(fly.yaw - WrapAngle(-total + 720.0f * step))) < 1e-3f, "720 degrees left wraps too");

    // pitch stops just short of straight up and down
    for (int i = 0; i < 400; ++i) {
        FlyInput in;
        in.lookUp = step;
        FlyStep(fly, cam, in);
    }
    Check(std::fabs(Deg(fly.pitch) - 89.0f) < 1e-3f, "pitch stops at +89 degrees");
    for (int i = 0; i < 400; ++i) {
        FlyInput in;
        in.lookUp = -step;
        FlyStep(fly, cam, in);
    }
    Check(std::fabs(Deg(fly.pitch) + 89.0f) < 1e-3f, "pitch stops at -89 degrees");

    // moving forward goes along the view direction; up goes along world Y
    fly.pitch = 0.0f;
    fly.yaw = 0.0f;
    cam.position = Vector3{ 0.0f, 0.0f, 0.0f };
    FlyInput move;
    move.forward = 2.0f;
    move.up = 1.0f;
    FlyStep(fly, cam, move);
    Check(std::fabs(cam.position.z - 2.0f) < 1e-4f && std::fabs(cam.position.y - 1.0f) < 1e-4f, "forward and up move the camera");
    move = FlyInput{};
    move.right = 1.0f;
    FlyStep(fly, cam, move);
    Check(std::fabs(cam.position.x + 1.0f) < 1e-4f, "right moves to the camera's right (-X when looking along +Z)");

    std::printf("%s (%d failure(s))\n", failures == 0 ? "PASS fly camera" : "FAIL fly camera", failures);
    return failures == 0 ? 0 : 1;
}
