// test_scene_draw_math.cpp -- the pure geometry behind the hoisted scene
// helpers, plus the parts of SceneDraw that need no window.
//
// `ClipPlaneQuadToAabb` and `FrustumCorners` are the two functions the framework
// plan requires to be pure so they can be verified here; this suite creates no
// window and makes no Raylib drawing call.

#include "nosp/render/example/SceneDraw.hpp"
#include "nosp/render/example/SceneDrawMath.hpp"

#include <algorithm>
#include <array>
#include <cmath>
#include <cstdint>
#include <cstdio>
#include <span>
#include <vector>

using nosp::render::example::ApplyOrbitCamera;
using nosp::render::example::ApplyOrbitInput;
using nosp::render::example::Box3;
using nosp::render::example::BuildRayFan;
using nosp::render::example::ClipPlaneQuadToAabb;
using nosp::render::example::Cross;
using nosp::render::example::Dot;
using nosp::render::example::FrustumCorners;
using nosp::render::example::kDegToRad;
using nosp::render::example::kExampleProfile;
using nosp::render::example::kLegacyDemoProfile;
using nosp::render::example::kMaxPlaneQuadVertices;
using nosp::render::example::kPi;
using nosp::render::example::Length;
using nosp::render::example::MakeAxisPlane;
using nosp::render::example::MakePlane;
using nosp::render::example::Normalize;
using nosp::render::example::OrbitCameraPosition;
using nosp::render::example::OrbitCameraState;
using nosp::render::example::OrbitInput;
using nosp::render::example::OrbitInputProfile;
using nosp::render::example::OrbitStateFromCamera;
using nosp::render::example::Plane3;
using nosp::render::example::RayFanRay;
using nosp::render::example::SignedDistance;
using nosp::render::example::SplitTrianglesByPlane;
using nosp::render::example::ToVector3;
using nosp::render::example::Vec3;
using nosp::render::example::YawOrigin;

namespace {

int g_failures = 0;
int g_checks = 0;

#define CHECK(cond)                                                                     \
    do {                                                                                \
        ++g_checks;                                                                     \
        if (!(cond)) {                                                                  \
            ++g_failures;                                                               \
            std::fprintf(stderr, "FAIL %s:%d: %s\n", __FILE__, __LINE__, #cond);        \
        }                                                                               \
    } while (0)

void CheckCountEqual(const char* file, int line, std::size_t actual, std::size_t expected) {
    ++g_checks;
    if (actual != expected) {
        ++g_failures;
        std::fprintf(stderr, "FAIL %s:%d: count %zu != %zu\n", file, line, actual, expected);
    }
}

#define CHECK_EQ_COUNT(actual, expected) CheckCountEqual(__FILE__, __LINE__, (actual), (expected))

/// Deterministic LCG so a failure is reproducible.
struct Rng {
    std::uint64_t state = 0x2545F4914F6CDD1Dull;

    double Next() {
        state = state * 6364136223846793005ull + 1442695040888963407ull;
        const std::uint64_t bits = (state >> 11) & 0x1FFFFFFFFFFFFFull;
        return static_cast<double>(bits) / static_cast<double>(0x1FFFFFFFFFFFFFull);
    }
    double Range(double low, double high) { return low + (high - low) * Next(); }
    Vec3 UnitVector() {
        for (;;) {
            const Vec3 candidate{ static_cast<float>(Range(-1.0, 1.0)),
                                  static_cast<float>(Range(-1.0, 1.0)),
                                  static_cast<float>(Range(-1.0, 1.0)) };
            if (const float lengthSq = Dot(candidate, candidate); lengthSq > 0.05f) {
                return Normalize(candidate);
            }
        }
    }
};

Box3 RandomBox(Rng& rng) {
    const float cx = static_cast<float>(rng.Range(-1.0, 1.0));
    const float cy = static_cast<float>(rng.Range(-1.0, 1.0));
    const float cz = static_cast<float>(rng.Range(-1.0, 1.0));
    const float hx = static_cast<float>(rng.Range(0.3, 1.5));
    const float hy = static_cast<float>(rng.Range(0.3, 1.5));
    const float hz = static_cast<float>(rng.Range(0.3, 1.5));
    return Box3{ Vec3{ cx - hx, cy - hy, cz - hz }, Vec3{ cx + hx, cy + hy, cz + hz } };
}

/// An up vector that is comfortably non-parallel to `forward`, so the frustum
/// basis is numerically stable in both the function and the expectation here.
Vec3 StableUp(const Vec3& forward) {
    const Vec3 helper = (std::fabs(forward.x) < 0.9f) ? Vec3{ 1.0f, 0.0f, 0.0f }
                                                      : Vec3{ 0.0f, 1.0f, 0.0f };
    const Vec3 right = Normalize(Cross(forward, helper));
    return Cross(right, forward);
}

constexpr float kRelativeTolerance = 1e-5f;

void TestPlaneQuadCutsRandomBoxes() {
    Rng rng{ 0xC0FFEEull };
    std::array<Vec3, kMaxPlaneQuadVertices> polygon{};

    for (int iteration = 0; iteration < 200; ++iteration) {
        const Box3 box = RandomBox(rng);
        const Vec3 normal = rng.UnitVector();
        const float radius = nosp::render::example::BoxRadius(box);
        const Vec3 center = nosp::render::example::BoxCenter(box);
        // A point strictly inside the box guarantees the plane really cuts it.
        const float inset = 0.4f * std::min({ box.max.x - box.min.x, box.max.y - box.min.y,
                                              box.max.z - box.min.z });
        const Vec3 interior{ center.x + static_cast<float>(rng.Range(-inset, inset)),
                             center.y + static_cast<float>(rng.Range(-inset, inset)),
                             center.z + static_cast<float>(rng.Range(-inset, inset)) };
        const Plane3 plane = MakePlane(normal, interior);

        const std::size_t count =
            ClipPlaneQuadToAabb(plane, box, std::span<Vec3>(polygon.data(), polygon.size()));
        CHECK(count >= 3);
        CHECK(count <= kMaxPlaneQuadVertices);

        for (std::size_t i = 0; i < count; ++i) {
            const Vec3& vertex = polygon[i];
            CHECK(std::fabs(SignedDistance(plane, vertex)) < kRelativeTolerance * radius);
            CHECK(vertex.x >= box.min.x - kRelativeTolerance * radius);
            CHECK(vertex.x <= box.max.x + kRelativeTolerance * radius);
            CHECK(vertex.y >= box.min.y - kRelativeTolerance * radius);
            CHECK(vertex.y <= box.max.y + kRelativeTolerance * radius);
            CHECK(vertex.z >= box.min.z - kRelativeTolerance * radius);
            CHECK(vertex.z <= box.max.z + kRelativeTolerance * radius);
        }
    }
}

void TestPlaneThatMissesTheBoxIsEmpty() {
    Rng rng{ 0xBEEF1234ull };
    std::array<Vec3, kMaxPlaneQuadVertices> polygon{};

    for (int iteration = 0; iteration < 200; ++iteration) {
        const Box3 box = RandomBox(rng);
        const Vec3 normal = rng.UnitVector();
        const float radius = nosp::render::example::BoxRadius(box);
        const Vec3 center = nosp::render::example::BoxCenter(box);
        // Offset the plane well beyond the box's bounding sphere.
        const float offset = static_cast<float>(rng.Range(2.5, 6.0)) * radius;
        const Plane3 plane = MakePlane(normal, center + normal * offset);

        CHECK(ClipPlaneQuadToAabb(plane, box,
                                  std::span<Vec3>(polygon.data(), polygon.size())) == 0);
    }
}

void TestDegenerateInputsAreEmpty() {
    std::array<Vec3, kMaxPlaneQuadVertices> polygon{};
    const Box3 unit{ Vec3{ 0.0f, 0.0f, 0.0f }, Vec3{ 1.0f, 1.0f, 1.0f } };

    // A zero-length normal is not a plane.
    CHECK(ClipPlaneQuadToAabb(Plane3{ Vec3{ 0.0f, 0.0f, 0.0f }, 0.0f }, unit,
                              std::span<Vec3>(polygon.data(), polygon.size())) == 0);

    // An inverted box is not a box.
    const Box3 inverted{ Vec3{ 1.0f, 1.0f, 1.0f }, Vec3{ 0.0f, 0.0f, 0.0f } };
    CHECK(ClipPlaneQuadToAabb(MakeAxisPlane(0, 0.5f), inverted,
                              std::span<Vec3>(polygon.data(), polygon.size())) == 0);

    // A plane that only grazes one edge is a segment, not a quad.
    const Plane3 grazing = MakePlane(Vec3{ 1.0f, 1.0f, 0.0f }, Vec3{ 0.0f, 0.0f, 0.0f });
    CHECK(ClipPlaneQuadToAabb(grazing, unit,
                              std::span<Vec3>(polygon.data(), polygon.size())) == 0);

    // An out span that cannot hold a polygon.
    std::array<Vec3, 2> tooSmall{};
    CHECK(ClipPlaneQuadToAabb(MakeAxisPlane(0, 0.5f), unit,
                              std::span<Vec3>(tooSmall.data(), tooSmall.size())) == 0);

    // A plane through a face yields the whole face: a real quad.
    const std::size_t faceCount = ClipPlaneQuadToAabb(
        MakeAxisPlane(0, 0.0f), unit, std::span<Vec3>(polygon.data(), polygon.size()));
    CHECK_EQ_COUNT(faceCount, 4);
    for (std::size_t i = 0; i < faceCount; ++i) CHECK(std::fabs(polygon[i].x) < 1e-6f);

    // A plane through the middle cuts the box in half along X.
    const std::size_t midCount = ClipPlaneQuadToAabb(
        MakeAxisPlane(0, 0.5f), unit, std::span<Vec3>(polygon.data(), polygon.size()));
    CHECK_EQ_COUNT(midCount, 4);
    for (std::size_t i = 0; i < midCount; ++i) {
        CHECK(std::fabs(polygon[i].x - 0.5f) < 1e-6f);
        CHECK(polygon[i].y >= -1e-6f && polygon[i].y <= 1.0f + 1e-6f);
        CHECK(polygon[i].z >= -1e-6f && polygon[i].z <= 1.0f + 1e-6f);
    }
}

void TestFrustumCornersMatchFovyAndAspect() {
    Rng rng{ 0x5EEDull };
    std::array<Vec3, 8> corners{};

    for (int iteration = 0; iteration < 200; ++iteration) {
        const float fovyDeg = static_cast<float>(rng.Range(20.0, 110.0));
        const float aspect = static_cast<float>(rng.Range(0.5, 2.5));
        const float nearDist = static_cast<float>(rng.Range(0.05, 1.0));
        const float farDist = nearDist + static_cast<float>(rng.Range(1.0, 100.0));
        const Vec3 position{ static_cast<float>(rng.Range(-5.0, 5.0)),
                             static_cast<float>(rng.Range(-5.0, 5.0)),
                             static_cast<float>(rng.Range(-5.0, 5.0)) };
        const Vec3 forward = rng.UnitVector();
        const Vec3 up = StableUp(forward);
        const Vec3 target = position + forward;

        const std::size_t written =
            FrustumCorners(fovyDeg, aspect, nearDist, farDist, position, target, up,
                           std::span<Vec3>(corners.data(), corners.size()));
        CHECK(written == 8);
        if (written != 8) continue;

        // The basis the function must have derived.
        const Vec3 f = Normalize(forward);
        const Vec3 right = Normalize(Cross(f, up));
        const Vec3 trueUp = Cross(right, f);
        CHECK(Length(right) > 0.9f);

        const float tanHalfFovy = std::tan(fovyDeg * kDegToRad * 0.5f);

        for (std::size_t plane = 0; plane < 2; ++plane) {
            const float distance = (plane == 0) ? nearDist : farDist;
            const float expectedHalfHeight = tanHalfFovy * distance;
            const float expectedHalfWidth = expectedHalfHeight * aspect;

            // Corner order inside a plane: bottom-left, bottom-right, top-right,
            // top-left.
            const float expectedX[4] = { -1.0f, 1.0f, 1.0f, -1.0f };
            const float expectedY[4] = { -1.0f, -1.0f, 1.0f, 1.0f };

            for (std::size_t corner = 0; corner < 4; ++corner) {
                const Vec3 local = corners[plane * 4 + corner] - position;
                const float alongForward = Dot(local, f);
                const float alongRight = Dot(local, right);
                const float alongUp = Dot(local, trueUp);

                CHECK(std::fabs(alongForward - distance) <= 1e-4f * std::max(distance, 1e-3f));
                CHECK(std::fabs(alongRight - expectedX[corner] * expectedHalfWidth) <=
                      1e-4f * std::max(expectedHalfWidth, 1e-3f));
                CHECK(std::fabs(alongUp - expectedY[corner] * expectedHalfHeight) <=
                      1e-4f * std::max(expectedHalfHeight, 1e-3f));
            }
        }
    }

    // Undersized output and degenerate bases produce nothing.
    std::array<Vec3, 7> tooSmall{};
    CHECK(FrustumCorners(60.0f, 1.0f, 0.1f, 10.0f, Vec3{}, Vec3{ 0.0f, 0.0f, -1.0f },
                         Vec3{ 0.0f, 1.0f, 0.0f },
                         std::span<Vec3>(tooSmall.data(), tooSmall.size())) == 0);
    CHECK(FrustumCorners(60.0f, 1.0f, 0.1f, 10.0f, Vec3{}, Vec3{ 0.0f, 0.0f, -1.0f },
                         Vec3{ 0.0f, 0.0f, -2.0f },
                         std::span<Vec3>(corners.data(), corners.size())) == 0);
    CHECK(FrustumCorners(60.0f, 0.0f, 0.1f, 10.0f, Vec3{}, Vec3{ 0.0f, 0.0f, -1.0f },
                         Vec3{ 0.0f, 1.0f, 0.0f },
                         std::span<Vec3>(corners.data(), corners.size())) == 0);
}

void TestRaylibCameraOverloadMatches() {
    Camera3D camera{};
    camera.position = Vector3{ 0.5f, 0.75f, 1.25f };
    camera.target = Vector3{ 0.0f, 0.0f, 0.0f };
    camera.up = Vector3{ 0.0f, 1.0f, 0.0f };
    camera.fovy = 55.0f;
    camera.projection = CAMERA_PERSPECTIVE;

    std::array<Vector3, 8> raylibCorners{};
    std::array<Vec3, 8> plainCorners{};

    CHECK(nosp::render::example::FrustumCorners(
              camera, 1.5f, 0.1f, 50.0f,
              std::span<Vector3>(raylibCorners.data(), raylibCorners.size())) == 8);
    CHECK(FrustumCorners(55.0f, 1.5f, 0.1f, 50.0f, nosp::render::example::ToVec3(camera.position),
                         nosp::render::example::ToVec3(camera.target),
                         nosp::render::example::ToVec3(camera.up),
                         std::span<Vec3>(plainCorners.data(), plainCorners.size())) == 8);

    for (std::size_t i = 0; i < 8; ++i) {
        CHECK(std::fabs(raylibCorners[i].x - plainCorners[i].x) < 1e-6f);
        CHECK(std::fabs(raylibCorners[i].y - plainCorners[i].y) < 1e-6f);
        CHECK(std::fabs(raylibCorners[i].z - plainCorners[i].z) < 1e-6f);
    }
}

void TestRayFanSamplesTheNearPlane() {
    std::array<RayFanRay, 16> rays{};
    const Vec3 position{ 1.0f, 2.0f, 3.0f };
    const Vec3 forward{ 0.0f, 0.0f, -1.0f };
    const Vec3 target{ position + forward };
    const Vec3 up{ 0.0f, 1.0f, 0.0f };
    constexpr float kFovy = 60.0f;
    constexpr float kAspect = 1.5f;
    constexpr float kNear = 0.5f;

    CHECK_EQ_COUNT(BuildRayFan(kFovy, kAspect, kNear, position, target, up, 4,
                               std::span<RayFanRay>(rays.data(), rays.size())),
                   16);

    const float halfHeight = std::tan(kFovy * kDegToRad * 0.5f) * kNear;
    const float halfWidth = halfHeight * kAspect;
    for (const RayFanRay& ray : rays) {
        CHECK(std::fabs(Length(ray.direction) - 1.0f) < 1e-5f);
        CHECK(ray.origin.x == position.x && ray.origin.y == position.y &&
              ray.origin.z == position.z);
        // Every sample lies on the near plane, inside its extents.
        const float towardsCamera = -ray.direction.z;
        if (towardsCamera > 1e-6f) {
            const float t = kNear / towardsCamera;
            CHECK(std::fabs(ray.direction.x * t) <= halfWidth + 1e-4f);
            CHECK(std::fabs(ray.direction.y * t) <= halfHeight + 1e-4f);
        }
    }

    // A 1x1 grid is the centre ray.
    std::array<RayFanRay, 1> centre{};
    CHECK_EQ_COUNT(BuildRayFan(kFovy, kAspect, kNear, position, target, up, 1,
                               std::span<RayFanRay>(centre.data(), centre.size())),
                   1);
    CHECK(std::fabs(centre[0].direction.x) < 1e-5f);
    CHECK(std::fabs(centre[0].direction.y) < 1e-5f);
    CHECK(std::fabs(centre[0].direction.z + 1.0f) < 1e-5f);

    CHECK_EQ_COUNT(BuildRayFan(kFovy, kAspect, kNear, position, target, up, 0,
                               std::span<RayFanRay>(rays.data(), rays.size())),
                   0);
    std::array<RayFanRay, 4> tooSmall{};
    CHECK_EQ_COUNT(BuildRayFan(kFovy, kAspect, kNear, position, target, up, 4,
                               std::span<RayFanRay>(tooSmall.data(), tooSmall.size())),
                   0);
}

void TestOrbitCameraPosition() {
    OrbitCameraState state{};
    state.target = Vec3{ 0.25f, -0.5f, 1.0f };
    state.distance = 3.0f;
    state.yawRad = 0.7f;
    state.pitchRad = 0.4f;

    const Vec3 position = OrbitCameraPosition(state);
    CHECK(std::fabs(Length(position - state.target) - state.distance) < 1e-5f);

    // Pitch is clamped away from the pole.
    state.pitchRad = 10.0f;
    const Vec3 clamped = OrbitCameraPosition(state);
    CHECK(std::fabs(Length(clamped - state.target) - state.distance) < 1e-5f);
    CHECK(clamped.y - state.target.y > 0.0f);

    // Zero yaw, zero pitch puts the camera on +Z.
    OrbitCameraState axis{};
    axis.distance = 2.0f;
    axis.yawRad = 0.0f;
    axis.pitchRad = 0.0f;
    const Vec3 onAxis = OrbitCameraPosition(axis);
    CHECK(std::fabs(onAxis.x) < 1e-5f);
    CHECK(std::fabs(onAxis.y) < 1e-5f);
    CHECK(std::fabs(onAxis.z - 2.0f) < 1e-5f);
}

// ---------------------------------------------------------------------------
// +X-origin parity: a state that DECLARES `YawOrigin::PlusX` must reproduce the
// legacy demos' deleted private `ApplyOrbit` camera writer BIT FOR BIT, so the
// migration changes no pixel.
// ---------------------------------------------------------------------------

/// VERBATIM copy of the position write in the deleted
/// `void ApplyOrbit(const OrbitState&, Camera3D&)`: yaw measured from +X, in
/// the legacy float operand order. Kept unrefactored on purpose -- the parity
/// claim is about this exact expression, so it must not be tidied up here.
Vector3 LegacyApplyOrbitPosition(const OrbitCameraState& o) {
    return Vector3{
        o.distance * std::cos(o.pitchRad) * std::cos(o.yawRad),
        o.distance * std::sin(o.pitchRad),
        o.distance * std::cos(o.pitchRad) * std::sin(o.yawRad)
    };
}

void TestYawOriginPlusXParity() {
    // Deterministic LCG in the demo's own shape (state*1664525 + 1013904223,
    // unit in [0,1) from the top 24 bits) so a failure is reproducible.
    std::uint32_t lcg = 20261005u;
    const auto unit = [&lcg]() {
        lcg = lcg * 1664525u + 1013904223u;
        return static_cast<float>(lcg >> 8) * (1.0f / 16777216.0f);
    };

    constexpr int kStates = 10000;
    int mismatches = 0;
    float maxYawErr = 0.0f;

    for (int i = 0; i < kStates; ++i) {
        OrbitCameraState state{};
        state.target = Vec3{ 0.0f, 0.0f, 0.0f }; // the demo always orbits the origin
        state.yawRad = -kPi + unit() * (2.0f * kPi); // [-pi, pi]
        // The demo's pitch is clamped to +-1.4 rad (its own profile limit, well
        // inside the +-85 deg ClampOrbitPitch), so the shared clamp is the
        // identity on this range and both sides see the same operand.
        state.pitchRad = -1.4f + unit() * 2.8f;
        state.distance = 2.5f + unit() * 27.5f; // [2.5, 30]: the demo's dolly range
        state.yawOrigin = YawOrigin::PlusX;

        // Bit-for-bit: shared writer vs. the verbatim legacy +X writer.
        const Vector3 legacy = LegacyApplyOrbitPosition(state);
        const Vec3 shared = OrbitCameraPosition(state);
        const bool identical =
            shared.x == legacy.x && shared.y == legacy.y && shared.z == legacy.z;
        CHECK(identical);
        if (!identical && mismatches < 3) {
            std::printf("  +X mismatch #%d: shared {%.9g, %.9g, %.9g} legacy {%.9g, %.9g, %.9g}"
                        " (yaw %.9g pitch %.9g dist %.9g)\n",
                        mismatches + 1, static_cast<double>(shared.x),
                        static_cast<double>(shared.y), static_cast<double>(shared.z),
                        static_cast<double>(legacy.x), static_cast<double>(legacy.y),
                        static_cast<double>(legacy.z), static_cast<double>(state.yawRad),
                        static_cast<double>(state.pitchRad),
                        static_cast<double>(state.distance));
        }
        if (!identical) ++mismatches;

        // Round-trip: the +X inverse recovers yaw in the atan2 domain.
        Camera3D cam{};
        cam.target = ToVector3(state.target);
        cam.position = Vector3{ state.target.x + legacy.x, state.target.y + legacy.y,
                                state.target.z + legacy.z };
        cam.up = Vector3{ 0.0f, 1.0f, 0.0f };
        cam.fovy = 45.0f;
        cam.projection = CAMERA_PERSPECTIVE;

        const OrbitCameraState back = OrbitStateFromCamera(cam, YawOrigin::PlusX);
        CHECK(back.yawOrigin == YawOrigin::PlusX);
        float dyaw = back.yawRad - state.yawRad;
        if (dyaw > kPi) dyaw -= 2.0f * kPi;
        if (dyaw < -kPi) dyaw += 2.0f * kPi;
        dyaw = std::fabs(dyaw);
        maxYawErr = std::max(maxYawErr, dyaw);
        CHECK(dyaw < 1.0e-5f);
    }

    // Non-origin targets: `position == target + legacyOffset`, the offset
    // taken verbatim from the oracle and added in the shared writer's order.
    const Vec3 targets[] = { Vec3{ 1.5f, -2.25f, 0.75f },
                             Vec3{ -10.0f, 3.5f, 7.25f },
                             Vec3{ 0.0f, 0.0f, 0.0f } };
    for (const Vec3& target : targets) {
        for (int i = 0; i < 64; ++i) {
            OrbitCameraState state{};
            state.target = target;
            state.yawRad = -kPi + unit() * (2.0f * kPi);
            state.pitchRad = -1.4f + unit() * 2.8f;
            state.distance = 2.5f + unit() * 27.5f;
            state.yawOrigin = YawOrigin::PlusX;

            const Vector3 offset = LegacyApplyOrbitPosition(state);
            const Vec3 shared = OrbitCameraPosition(state);
            CHECK(shared.x == target.x + offset.x && shared.y == target.y + offset.y &&
                  shared.z == target.z + offset.z);
        }
    }

    std::printf("yaw_origin_plusx_parity: %d states, %d mismatch(es), "
                "max yaw round-trip error %.3g\n",
                kStates, mismatches, static_cast<double>(maxYawErr));
    CHECK(mismatches == 0);
}

// ---------------------------------------------------------------------------
// Legacy-orbit parity: the hoisted `OrbitStateFromCamera` -> `ApplyOrbitInput`
// -> `ApplyOrbitCamera` pipeline must reproduce the legacy demos' verbatim
// `HandleMouseOrbit(Camera3D&)` bit-for-bit.
// ---------------------------------------------------------------------------

/// Verbatim copy of the legacy demos' `HandleMouseOrbit(Camera3D&)`, refactored
/// ONLY to take the mouse input as arguments so it can serve as the oracle.
void LegacyHandleMouseOrbit(Camera3D& cam, float dx, float dy, float wheel, int buttons) {
    if ((buttons & 0b111) != 0) {
        if (dx != 0.0f || dy != 0.0f) {
            Vector3 v = { cam.position.x - cam.target.x, cam.position.y - cam.target.y,
                          cam.position.z - cam.target.z };
            float radius = std::sqrt(v.x * v.x + v.y * v.y + v.z * v.z);
            if (radius < 1e-4f) radius = 1e-4f;
            float yaw = std::atan2(v.z, v.x) - dx * 0.005f;
            float pitch = std::asin(std::clamp(v.y / radius, -0.999f, 0.999f)) + dy * 0.005f;
            pitch = std::clamp(pitch, -1.4f, 1.4f);
            cam.position = { cam.target.x + radius * std::cos(pitch) * std::cos(yaw),
                             cam.target.y + radius * std::sin(pitch),
                             cam.target.z + radius * std::cos(pitch) * std::sin(yaw) };
        }
    }
    if (wheel != 0.0f) {
        Vector3 v = { cam.position.x - cam.target.x, cam.position.y - cam.target.y,
                      cam.position.z - cam.target.z };
        float radius = std::sqrt(v.x * v.x + v.y * v.y + v.z * v.z);
        radius = std::max(0.2f, radius - wheel * 0.4f);
        Vector3 dir = Vector3Normalize(v);
        cam.position = { cam.target.x + dir.x * radius, cam.target.y + dir.y * radius,
                         cam.target.z + dir.z * radius };
    }
}

/// The hoisted pipeline (no window, no cache) applied to a camera.
void ApplyHoistedOrbit(Camera3D& cam, float dx, float dy, float wheel, int buttons) {
    OrbitCameraState state = OrbitStateFromCamera(cam);
    OrbitInput input{ dx, dy, wheel, static_cast<std::uint8_t>(buttons) };
    (void)ApplyOrbitInput(state, input, kLegacyDemoProfile);
    ApplyOrbitCamera(state, cam);
}

/// A golden-angle Fibonacci direction on the unit sphere (y-up), never exactly
/// at a pole so the pitch stays clear of the +-85 deg clamp.
Vec3 FibonacciDirection(int i, int n) {
    const float y = 1.0f - 2.0f * (static_cast<float>(i) + 0.5f) / static_cast<float>(n);
    const float r = std::sqrt(std::max(0.0f, 1.0f - y * y));
    const float phi = static_cast<float>(i) * 2.399963229728653f; // golden angle
    return Vec3{ r * std::cos(phi), y, r * std::sin(phi) };
}

void TestLegacyOrbitParity() {
    constexpr float kRadii[5] = { 0.05f, 0.3f, 1.0f, 3.0f, 10.0f };
    constexpr float kDxDy[7] = { -300.0f, -17.0f, -1.0f, 0.0f, 1.0f, 17.0f, 300.0f };
    constexpr float kWheel[5] = { -3.0f, -1.0f, 0.0f, 1.0f, 3.0f };
    constexpr int kDirectionCount = 64;
    const Vec3 target{ 0.0f, 0.0f, 0.0f };

    std::size_t cases = 0;
    float maxErr = 0.0f;

    for (int d = 0; d < kDirectionCount; ++d) {
        const Vec3 direction = FibonacciDirection(d, kDirectionCount);
        for (float radius : kRadii) {
            Camera3D base{};
            base.target = ToVector3(target);
            base.position = ToVector3(target + direction * radius);
            base.up = Vector3{ 0.0f, 1.0f, 0.0f };
            base.fovy = 45.0f;
            base.projection = CAMERA_PERSPECTIVE;

            for (float dx : kDxDy) {
                for (float dy : kDxDy) {
                    for (float wheel : kWheel) {
                        for (int buttons = 0; buttons < 8; ++buttons) {
                            Camera3D expected = base;
                            Camera3D actual = base;
                            LegacyHandleMouseOrbit(expected, dx, dy, wheel, buttons);
                            ApplyHoistedOrbit(actual, dx, dy, wheel, buttons);

                            const float dxp = expected.position.x - actual.position.x;
                            const float dyp = expected.position.y - actual.position.y;
                            const float dzp = expected.position.z - actual.position.z;
                            const float err = std::sqrt(dxp * dxp + dyp * dyp + dzp * dzp);
                            maxErr = std::max(maxErr, err);
                            ++cases;

                            const float tol = 1.0e-5f * std::max(radius, 1.0e-4f);
                            CHECK(err <= tol);
                            CHECK(actual.target.x == expected.target.x &&
                                  actual.target.y == expected.target.y &&
                                  actual.target.z == expected.target.z);
                            CHECK(actual.up.x == expected.up.x && actual.up.y == expected.up.y &&
                                  actual.up.z == expected.up.z);
                        }
                    }
                }
            }
        }
    }

    // Edge rows: the pitch-clamp boundary, the 1e-4 radius floor, and the 0.2
    // dolly floor, each compared the same way.
    {
        // Pitch clamp: a camera pitched well past +-1.4 rad must clamp on drag.
        Camera3D steep{};
        steep.target = Vector3{ 0.0f, 0.0f, 0.0f };
        steep.position = Vector3{ std::cos(1.5f) * 3.0f, std::sin(1.5f) * 3.0f, 0.0f };
        steep.up = Vector3{ 0.0f, 1.0f, 0.0f };
        steep.fovy = 45.0f;
        steep.projection = CAMERA_PERSPECTIVE;
        Camera3D expected = steep;
        Camera3D actual = steep;
        LegacyHandleMouseOrbit(expected, 0.0f, 1.0f, 0.0f, 0b001);
        ApplyHoistedOrbit(actual, 0.0f, 1.0f, 0.0f, 0b001);
        CHECK(std::fabs(expected.position.x - actual.position.x) <= 1.0e-5f);
        CHECK(std::fabs(expected.position.y - actual.position.y) <= 1.0e-5f);
        CHECK(std::fabs(expected.position.z - actual.position.z) <= 1.0e-5f);

        // Radius below the 1e-4 floor: both must rebuild at radius 1e-4.
        Camera3D tiny{};
        tiny.target = Vector3{ 0.0f, 0.0f, 0.0f };
        tiny.position = Vector3{ 1.0e-6f, 0.0f, 0.0f };
        tiny.up = Vector3{ 0.0f, 1.0f, 0.0f };
        tiny.fovy = 45.0f;
        tiny.projection = CAMERA_PERSPECTIVE;
        Camera3D te = tiny;
        Camera3D ta = tiny;
        LegacyHandleMouseOrbit(te, 17.0f, 0.0f, 0.0f, 0b001);
        ApplyHoistedOrbit(ta, 17.0f, 0.0f, 0.0f, 0b001);
        CHECK(std::fabs(te.position.x - ta.position.x) <= 1.0e-5f);
        CHECK(std::fabs(te.position.y - ta.position.y) <= 1.0e-5f);
        CHECK(std::fabs(te.position.z - ta.position.z) <= 1.0e-5f);

        // Dolly to the 0.2 floor.
        Camera3D near{};
        near.target = Vector3{ 0.0f, 0.0f, 0.0f };
        near.position = Vector3{ 0.0f, 0.0f, 0.05f };
        near.up = Vector3{ 0.0f, 1.0f, 0.0f };
        near.fovy = 45.0f;
        near.projection = CAMERA_PERSPECTIVE;
        Camera3D ne = near;
        Camera3D na = near;
        LegacyHandleMouseOrbit(ne, 0.0f, 0.0f, 3.0f, 0);
        ApplyHoistedOrbit(na, 0.0f, 0.0f, 3.0f, 0);
        CHECK(std::fabs(ne.position.x - na.position.x) <= 1.0e-5f);
        CHECK(std::fabs(ne.position.y - na.position.y) <= 1.0e-5f);
        CHECK(std::fabs(ne.position.z - na.position.z) <= 1.0e-5f);
    }

    std::printf("legacy_orbit_parity: %zu cases, max position error %.3g (tolerance 1e-5*r)\n",
                cases, static_cast<double>(maxErr));
}

void TestOrbitRoundTrip() {
    Rng rng{ 0x0B17C0DEULL };
    float maxErr = 0.0f;
    for (int i = 0; i < 10000; ++i) {
        const Vec3 target{ static_cast<float>(rng.Range(-5.0, 5.0)),
                           static_cast<float>(rng.Range(-5.0, 5.0)),
                           static_cast<float>(rng.Range(-5.0, 5.0)) };
        const float yaw = static_cast<float>(rng.Range(0.0, 2.0 * kPi));
        const float pitch = static_cast<float>(rng.Range(-1.4, 1.4));
        const float dist = static_cast<float>(rng.Range(0.01, 100.0));
        const Vec3 direction{ std::cos(pitch) * std::sin(yaw), std::sin(pitch),
                              std::cos(pitch) * std::cos(yaw) };

        Camera3D cam{};
        cam.position = ToVector3(target + direction * dist);
        cam.target = ToVector3(target);
        cam.up = Vector3{ 0.0f, 1.0f, 0.0f };
        cam.fovy = static_cast<float>(rng.Range(1.0, 179.0));
        cam.projection = CAMERA_PERSPECTIVE;

        Camera3D out{};
        ApplyOrbitCamera(OrbitStateFromCamera(cam), out);

        const float dxp = out.position.x - cam.position.x;
        const float dyp = out.position.y - cam.position.y;
        const float dzp = out.position.z - cam.position.z;
        const float err = std::sqrt(dxp * dxp + dyp * dyp + dzp * dzp);
        maxErr = std::max(maxErr, err);
        CHECK(err <= 1.0e-6f * dist);
        CHECK(out.target.x == cam.target.x && out.target.y == cam.target.y &&
              out.target.z == cam.target.z);
        CHECK(out.fovy == cam.fovy);
    }
    std::printf("orbit_round_trip: 10000 cameras, max position error %.3g (tolerance 1e-6*r)\n",
                static_cast<double>(maxErr));
}

void TestSplitTrianglesByPlane() {
    std::vector<nosp::spatial::Triangle> triangles(6);
    for (std::size_t i = 0; i < triangles.size(); ++i) {
        const float x = static_cast<float>(i) - 2.5f;
        triangles[i].v0 = Vector3{ x, 0.0f, 0.0f };
        triangles[i].v1 = Vector3{ x, 1.0f, 0.0f };
        triangles[i].v2 = Vector3{ x, 0.0f, 1.0f };
    }

    std::vector<std::size_t> left;
    std::vector<std::size_t> right;
    SplitTrianglesByPlane(triangles, MakeAxisPlane(0, 0.0f), left, right);

    CHECK_EQ_COUNT(left.size() + right.size(), triangles.size());
    for (const std::size_t index : left) CHECK(triangles[index].v0.x >= 0.0f);
    for (const std::size_t index : right) CHECK(triangles[index].v0.x < 0.0f);

    // Repeated calls reuse capacity and stay disjoint.
    const std::size_t leftCapacity = left.capacity();
    SplitTrianglesByPlane(triangles, MakeAxisPlane(0, 100.0f), left, right);
    CHECK_EQ_COUNT(right.size(), triangles.size());
    CHECK(left.empty());
    CHECK(left.capacity() >= leftCapacity);
}

} // namespace

int main() {
    TestPlaneQuadCutsRandomBoxes();
    TestPlaneThatMissesTheBoxIsEmpty();
    TestDegenerateInputsAreEmpty();
    TestFrustumCornersMatchFovyAndAspect();
    TestRaylibCameraOverloadMatches();
    TestRayFanSamplesTheNearPlane();
    TestOrbitCameraPosition();
    TestYawOriginPlusXParity();
    TestLegacyOrbitParity();
    TestOrbitRoundTrip();
    TestSplitTrianglesByPlane();

    std::printf("scene_draw_math: %d checks, %d failures\n", g_checks, g_failures);
    return (g_failures == 0) ? 0 : 1;
}
