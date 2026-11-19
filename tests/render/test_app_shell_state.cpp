#include "nosp/render/AppShellState.hpp"
#include "nosp/benchmark/ComparisonHarness.hpp"

#include <cmath>
#include <cstdio>
#include <set>
#include <string>
#include <vector>

using namespace nosp::render;

namespace {

int g_failures = 0;
int g_checks = 0;

#define CHECK(cond)                                                              \
    do {                                                                         \
        ++g_checks;                                                              \
        if (!(cond)) {                                                           \
            ++g_failures;                                                        \
            std::fprintf(stderr, "FAIL %s:%d: %s\n", __FILE__, __LINE__, #cond); \
        }                                                                        \
    } while (0)

Camera3D CamAt(float x, float y, float z) {
    Camera3D c{};
    c.position = Vector3{x, y, z};
    c.target = Vector3{0.0f, 0.0f, 0.0f};
    c.up = Vector3{0.0f, 1.0f, 0.0f};
    c.fovy = 45.0f;
    c.projection = CAMERA_PERSPECTIVE;
    return c;
}

AppShellState MakeState() {
    AppShellState s;
    std::vector<std::string> names;
    for (const auto& f : nosp::benchmark::RegisterDefaultBackends()) names.push_back(f.name);
    s.SetBackendNames(std::move(names));
    return s;
}

void TestKeyTable() {
    std::set<int> keys;
    std::set<int> actions;
    for (const KeyBinding& b : KeyTable()) {
        CHECK(keys.insert(b.key).second);
        CHECK(actions.insert(static_cast<int>(b.action)).second);
        CHECK(b.keyLabel != nullptr && b.keyLabel[0] != '\0');
        CHECK(b.description != nullptr && b.description[0] != '\0');
        ShellAction a{};
        CHECK(LookupAction(b.key, a) && a == b.action);
    }
    CHECK(keys.size() == static_cast<std::size_t>(ShellAction::Count_));  // every action bound exactly once
    ShellAction a{};
    CHECK(!LookupAction(KEY_ZERO, a));
}

void TestToggles() {
    AppShellState s = MakeState();
    CHECK(s.animate);
    CHECK(s.OnKey(KEY_M) && !s.animate);
    CHECK(s.OnKey(KEY_M) && s.animate);
    CHECK(s.showHud);
    s.OnKey(KEY_H);
    CHECK(!s.showHud);
    s.OnKey(KEY_G);
    CHECK(!s.showGizmos);
    CHECK(!s.OnKey(KEY_ZERO));
    s.OnKey(KEY_F9);
    CHECK(s.captureRequested);
}

void TestBackendRegistry() {
    const auto factories = nosp::benchmark::RegisterDefaultBackends();
    AppShellState s = MakeState();
    CHECK(!factories.empty());
    CHECK(s.BackendCount() == factories.size());
    for (std::size_t i = 0; i < factories.size(); ++i) CHECK(s.BackendName(i) == factories[i].name);
    CHECK(s.ActiveBackend() == 0);
    for (std::size_t i = 0; i < factories.size(); ++i) s.OnKey(KEY_TAB);
    CHECK(s.ActiveBackend() == 0);  // wraps after a full cycle
    s.OnKey(KEY_TAB);
    CHECK(s.ActiveBackendName() == factories[1 % factories.size()].name);
    AppShellState empty;
    empty.OnKey(KEY_TAB);  // no backends: no crash
    CHECK(empty.ActiveBackendName() == "(none)");
}

void TestCameraModes() {
    AppShellState s = MakeState();
    CHECK(s.cameraMode == ShellCameraMode::FreeOrbit);
    s.OnKey(KEY_C);
    CHECK(s.cameraMode == ShellCameraMode::Replay);
    s.OnKey(KEY_C);
    CHECK(s.cameraMode == ShellCameraMode::SnapViewpoint);
    s.OnKey(KEY_C);
    CHECK(s.cameraMode == ShellCameraMode::FreeOrbit);

    s.OnKey(KEY_V);  // from any mode, snap to the next viewpoint
    CHECK(s.cameraMode == ShellCameraMode::SnapViewpoint && s.viewpointIndex == 1);
    for (std::size_t i = 0; i < kViewpointCount; ++i) s.OnKey(KEY_V);
    CHECK(s.viewpointIndex == 1);  // wraps

    // Replay advances only while animating in Replay mode, and loops.
    AppShellState r = MakeState();
    r.TickReplay(10);
    CHECK(r.replayFrame == 0);  // FreeOrbit: no advance
    r.OnKey(KEY_C);
    r.TickReplay(10);
    CHECK(r.replayFrame == 1);
    r.OnKey(KEY_M);  // paused
    r.TickReplay(10);
    CHECK(r.replayFrame == 1);
    r.OnKey(KEY_M);
    for (int i = 0; i < 9; ++i) r.TickReplay(10);
    CHECK(r.replayFrame == 0);  // looped
    r.TickReplay(10);
    r.OnKey(KEY_R);
    CHECK(r.replayFrame == 0 && r.cameraResetRequested && r.poseDirty);

    // Snap cameras look at the target at the requested radius, finite, up not parallel to view.
    const Vector3 t{0.0f, 0.5f, 0.0f};
    for (std::size_t i = 0; i < kViewpointCount; ++i) {
        const Camera3D c = SnapViewpointCamera(i, t, 8.0f, 45.0f);
        const float dx = c.position.x - t.x, dy = c.position.y - t.y, dz = c.position.z - t.z;
        CHECK(std::fabs(std::sqrt(dx * dx + dy * dy + dz * dz) - 8.0f) < 1e-3f);
        const float dot = (dx * c.up.x + dy * c.up.y + dz * c.up.z) / 8.0f;
        CHECK(std::fabs(dot) < 0.99f);
    }
    const Camera3D p0 = ReplayPoseCamera(0, 8, t, 6.0f, 3.0f, 45.0f);
    const Camera3D p8 = ReplayPoseCamera(8, 8, t, 6.0f, 3.0f, 45.0f);
    CHECK(std::fabs(p0.position.x - p8.position.x) < 1e-4f);  // wraps
    CHECK(std::fabs(p0.position.y - 3.5f) < 1e-5f);
}

void TestHysteresis() {
    PoseDeltaGate gate(10.0f);  // 0.05 R = 0.5 units, 2.5 deg
    const Camera3D base = CamAt(6.0f, 6.0f, 6.0f);
    CHECK(gate.ShouldReinfer(base));  // first pose always infers
    // Sub-threshold jitter (0.1 units, tiny angle) never fires, no flicker.
    for (int i = 0; i < 200; ++i) {
        const float j = ((i % 2) ? 0.1f : -0.1f);
        CHECK(!gate.ShouldReinfer(CamAt(6.0f + j, 6.0f, 6.0f)));
    }
    CHECK(gate.FireCount() == 1 && gate.SkipCount() == 200);
    // Past the position threshold fires once, then holds at the new anchor.
    CHECK(gate.ShouldReinfer(CamAt(7.0f, 6.0f, 6.0f)));
    CHECK(!gate.ShouldReinfer(CamAt(7.05f, 6.0f, 6.0f)));
    // Slow drift accumulates against the last FIRE anchor and eventually fires.
    bool fired = false;
    for (int i = 1; i <= 20 && !fired; ++i) fired = gate.ShouldReinfer(CamAt(7.0f + 0.1f * i, 6.0f, 6.0f));
    CHECK(fired);
    // Pure rotation past 2.5 deg at the same position fires (large radius keeps position delta small).
    PoseDeltaGate rot(1000.0f);
    Camera3D a = CamAt(0.0f, 0.0f, 10.0f);
    CHECK(rot.ShouldReinfer(a));
    Camera3D small = a;
    small.target = Vector3{0.2f, 0.0f, 0.0f};  // ~1.1 deg
    CHECK(!rot.ShouldReinfer(small));
    Camera3D big = a;
    big.target = Vector3{1.0f, 0.0f, 0.0f};    // ~5.7 deg
    CHECK(rot.ShouldReinfer(big));
    // Non-finite pose is dirty; Reset forces a fire.
    CHECK(rot.ShouldReinfer(CamAt(std::nanf(""), 0.0f, 0.0f)));
    rot.Reset();
    CHECK(rot.FireCount() == 0);
    CHECK(rot.ShouldReinfer(a));
}

void TestResize() {
    AppShellState s = MakeState();
    CHECK(std::fabs(s.OnResize(1920, 1080) - 16.0f / 9.0f) < 1e-5f);
    CHECK(s.width == 1920 && s.height == 1080);
    CHECK(std::fabs(s.OnResize(1000, 1000) - 1.0f) < 1e-6f);
    const float kept = s.OnResize(0, 0);  // minimized: keep last good aspect and size
    CHECK(std::fabs(kept - 1.0f) < 1e-6f && s.width == 1000);
    CHECK(ComputeAspect(0, 720) == 16.0f / 9.0f);
    CHECK(ComputeAspect(800, -1, 2.0f) == 2.0f);
}

}  // namespace

int main() {
    TestKeyTable();
    TestToggles();
    TestBackendRegistry();
    TestCameraModes();
    TestHysteresis();
    TestResize();
    std::printf("app_shell_state: %d checks, %d failures\n", g_checks, g_failures);
    return g_failures == 0 ? 0 : 1;
}
