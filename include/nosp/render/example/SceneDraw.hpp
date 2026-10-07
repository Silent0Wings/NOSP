#pragma once

// SceneDraw -- the hoisted scene helpers every demo currently copies.
//
// plan_example_step_player_framework.md section 1.2 item 6: one implementation of
//   * building a Raylib `Model` from CPU triangles,
//   * mouse orbit,
//   * a plane quad clipped to an AABB,
//   * side-coloured mesh drawing,
//   * frustum wireframe, ray fan and child boxes,
// so the ~10 demos that paste these can migrate onto it.
//
// The pure geometry lives in `SceneDrawMath.hpp`, which is Raylib-free and
// unit-tested by tests/render/test_scene_draw_math.cpp. This header only adds
// Raylib-typed conversions and the GPU-side calls, and every GPU entry point is
// a documented no-op while `IsWindowReady()` is false so a headless `--verify`
// or a unit test can call them safely.
//
// RAII: `BuildTriangleModel` / `BuildSideColoredModel` return
// `nosp::render::ModelHandle`, which calls `UnloadModel` exactly once in its
// destructor, so no example has to remember the unload.

#include "nosp/render/MeshAsset.hpp"
#include "nosp/render/example/SceneDrawMath.hpp"
#include "nosp/spatial/TraversalKernel.hpp"

#include <cstddef>
#include <cstdint>
#include <span>
#include <vector>

namespace nosp::render::example {

// ---------------------------------------------------------------------------
// Raylib <-> SceneDrawMath conversions
// ---------------------------------------------------------------------------

[[nodiscard]] inline Vec3 ToVec3(const Vector3& v) noexcept { return Vec3{ v.x, v.y, v.z }; }
[[nodiscard]] inline Vector3 ToVector3(const Vec3& v) noexcept { return Vector3{ v.x, v.y, v.z }; }
[[nodiscard]] inline Box3 ToBox3(const BoundingBox& box) noexcept {
    return Box3{ ToVec3(box.min), ToVec3(box.max) };
}
[[nodiscard]] inline BoundingBox ToBoundingBox(const Box3& box) noexcept {
    return BoundingBox{ ToVector3(box.min), ToVector3(box.max) };
}

/// Unit forward vector of a Raylib camera: `normalize(target - position)`.
[[nodiscard]] inline Vec3 CameraForward(const Camera3D& camera) noexcept {
    return Normalize(ToVec3(camera.target) - ToVec3(camera.position));
}

/// Unit up vector of a Raylib camera (its own `up` field, normalised).
[[nodiscard]] inline Vec3 CameraUp(const Camera3D& camera) noexcept {
    return Normalize(ToVec3(camera.up));
}

/// `FrustumCorners` for a Raylib camera, writing raylib `Vector3`s. Returns 8,
/// or 0 for a degenerate camera or an undersized `out` (see `SceneDrawMath` for
/// the corner order).
[[nodiscard]] std::size_t FrustumCorners(const Camera3D& camera, float aspect,
                                         float nearDist, float farDist,
                                         std::span<Vector3> out) noexcept;

/// A regular fan of rays through the near plane of a Raylib camera.
[[nodiscard]] std::size_t BuildRayFan(const Camera3D& camera, float aspect, float nearDist,
                                      std::uint32_t gridSide,
                                      std::span<RayFanRay> out) noexcept;

// ---------------------------------------------------------------------------
// Orbit camera
// ---------------------------------------------------------------------------

/// Fit `state` around `box` so the whole box is visible from the current angles.
void FitOrbitToBox(OrbitCameraState& state, const Box3& box, float margin = 1.6f) noexcept;

/// Write an orbit state into a Raylib camera (position, target, up, fovy).
void ApplyOrbitCamera(const OrbitCameraState& state, Camera3D& camera) noexcept;

/// Mouse orbit: left-drag yaws/pitches, the wheel dollies, and the target is
/// kept. Requires a window; returns false (and changes nothing) when none is
/// ready. Rotation speed is in radians per pixel.
bool HandleMouseOrbit(OrbitCameraState& state, float radiansPerPixel = 0.008f,
                      float dollyPerWheelStep = 0.12f) noexcept;

// ---------------------------------------------------------------------------
// Mesh -> Model
// ---------------------------------------------------------------------------

/// Build a Raylib `Model` from a CPU triangle soup, one colour per triangle
/// (`triangleColors.size()` must be >= `triangles.size()`; extra entries are
/// ignored). Vertices are written non-indexed with a colour per vertex, so a
/// single default material shows per-triangle tinting.
///
/// Returns an inert handle when there is no window (nothing can be uploaded) or
/// when the input is empty; the caller can test `ModelHandle::Valid()`.
[[nodiscard]] nosp::render::ModelHandle BuildTriangleModel(
    std::span<const nosp::spatial::Triangle> triangles,
    std::span<const Color> triangleColors);

/// Convenience: one uniform colour for every triangle.
[[nodiscard]] nosp::render::ModelHandle BuildTriangleModel(
    std::span<const nosp::spatial::Triangle> triangles, Color tint);

/// Split `triangles` by which side of `plane` their centroid falls on, appending
/// the source indices to `leftOut` / `rightOut` (both cleared first, capacity
/// kept). Pure: no Raylib call, no allocation once capacity exists.
void SplitTrianglesByPlane(std::span<const nosp::spatial::Triangle> triangles,
                           const Plane3& plane,
                           std::vector<std::size_t>& leftOut,
                           std::vector<std::size_t>& rightOut);

/// "Side-coloured mesh drawing": build one `Model` that draws `leftTint` on the
/// left of `plane` and `rightTint` on its right, in a single draw call, from the
/// CPU triangles. `colorScratch` is caller-owned and reused so a rebuild costs no
/// new allocation. Inert handle without a window.
[[nodiscard]] nosp::render::ModelHandle BuildSideColoredModel(
    std::span<const nosp::spatial::Triangle> triangles, const Plane3& plane,
    Color leftTint, Color rightTint, std::vector<Color>& colorScratch);

// ---------------------------------------------------------------------------
// Wireframe drawing (no-ops while no window is ready)
// ---------------------------------------------------------------------------

/// Draw the `plane ∩ box` cross-section (see `ClipPlaneQuadToAabb`) as a closed
/// polyline. `thickness` widens the polyline.
void DrawPlaneQuad(const Plane3& plane, const Box3& box, Color color, float thickness = 1.0f);

/// Draw the 12 edges of a perspective frustum.
void DrawFrustumWireframe(const Camera3D& camera, float aspect, float nearDist,
                          float farDist, Color color);

/// Draw a fan of rays from the camera through the near plane.
void DrawRayFan(const Camera3D& camera, float aspect, float nearDist,
                std::uint32_t gridSide, Color color);

/// Draw the 12 edges of every box in `boxes`.
void DrawChildBoxes(std::span<const BoundingBox> boxes, Color color);

} // namespace nosp::render::example
