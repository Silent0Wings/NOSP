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

using nosp::render::example::Box3;
using nosp::render::example::BuildRayFan;
using nosp::render::example::ClipPlaneQuadToAabb;
using nosp::render::example::Cross;
using nosp::render::example::Dot;
using nosp::render::example::FrustumCorners;
using nosp::render::example::kDegToRad;
using nosp::render::example::kMaxPlaneQuadVertices;
using nosp::render::example::Length;
using nosp::render::example::MakeAxisPlane;
using nosp::render::example::MakePlane;
using nosp::render::example::Normalize;
using nosp::render::example::OrbitCameraPosition;
using nosp::render::example::OrbitCameraState;
using nosp::render::example::Plane3;
using nosp::render::example::RayFanRay;
using nosp::render::example::SignedDistance;
using nosp::render::example::SplitTrianglesByPlane;
using nosp::render::example::Vec3;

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
    TestSplitTrianglesByPlane();

    std::printf("scene_draw_math: %d checks, %d failures\n", g_checks, g_failures);
    return (g_failures == 0) ? 0 : 1;
}
