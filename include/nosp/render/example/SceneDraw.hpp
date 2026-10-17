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

#include "nosp/camera/OrbitRig.hpp"
#include "nosp/render/MeshAsset.hpp"
#include "nosp/render/example/SceneDrawMath.hpp"
#include "nosp/spatial/MeshSplitter.hpp"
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
[[nodiscard]] inline Plane3 ToPlane3(const nosp::spatial::SplitPlane& plane) noexcept {
    return Plane3{ ToVec3(plane.normal), plane.d };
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
/// Defined inline in this header rather than in `SceneDraw.cpp` so that every
/// demo TU sharing this header gets the one implementation even when its CMake
/// target links only raylib (e.g. `nosp_viewpoint_radar_demo`); there is
/// deliberately no second, differently-linked copy anywhere.
inline void ApplyOrbitCamera(const OrbitCameraState& state, Camera3D& camera) noexcept {
    camera.position = ToVector3(OrbitCameraPosition(state));
    camera.target = ToVector3(state.target);
    camera.up = Vector3{ 0.0f, 1.0f, 0.0f };
    camera.fovy = state.fovyDeg;
    camera.projection = CAMERA_PERSPECTIVE;
}

/// Mouse orbit: left-drag yaws/pitches, the wheel dollies, and the target is
/// kept. Requires a window; returns false (and changes nothing) when none is
/// ready. Rotation speed is in radians per pixel.
bool HandleMouseOrbit(OrbitCameraState& state, float radiansPerPixel = 0.008f,
                      float dollyPerWheelStep = 0.12f) noexcept;

/// Exact inverse of `ApplyOrbitCamera`: recovers an orbit state from a camera
/// the way the legacy demos do. `origin` declares which axis the camera's yaw
/// was measured from and is copied into the returned state: `PlusZ` (the
/// default, `atan2(v.x, v.z)`) or `PlusX` (`atan2(v.z, v.x)`, the inverse of
/// the legacy demos' +X writer). The distance is floored at 1e-4 and the pitch
/// is read with the legacy `asin(clamp(v.y / r, -0.999, 0.999))` guard, so a
/// `OrbitStateFromCamera` -> `ApplyOrbitInput(kLegacyDemoProfile)` ->
/// `ApplyOrbitCamera` round-trip reproduces the legacy handler bit for bit.
[[nodiscard]] OrbitCameraState OrbitStateFromCamera(
    const Camera3D& camera, YawOrigin origin = YawOrigin::PlusZ) noexcept;

/// Profile-aware mouse orbit over a `Camera3D`, the shape the legacy demos used.
/// Re-derives the state from the camera every call (never cached) so a demo that
/// moves `cam.position` elsewhere (keyboard pose cycling) cannot desync. Requires
/// a window; returns false (and leaves the camera untouched) when none is ready
/// or when nothing changed.
bool HandleMouseOrbit(Camera3D& camera,
                      const OrbitInputProfile& profile = kLegacyDemoProfile) noexcept;

/// Profile-aware mouse orbit over an `OrbitCameraState`. Requires a window.
bool HandleMouseOrbit(OrbitCameraState& state, const OrbitInputProfile& profile) noexcept;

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

/// Draw the `plane ∩ box` cross-section as a filled triangle fan (both windings,
/// so it is visible from either side) plus a closed outline. This is the legacy
/// demos' semi-transparent split-plane quad, hoisted.
void DrawPlaneQuad(const Plane3& plane, const Box3& box, Color fill, Color edge,
                   float thickness = 1.0f);

/// Draw the 12 edges of a perspective frustum.
void DrawFrustumWireframe(const Camera3D& camera, float aspect, float nearDist,
                          float farDist, Color color);

/// Draw the legacy demos' camera "viewing cone" for an orbit pose: the four
/// edges from `pose.position` to the corners of a plane `distFraction` of the
/// way toward `pose.target`, plus that plane's four edges (8 lines total -- the
/// legacy `DrawFrustumEdges` idiom). `aspect` is the plane width/height ratio.
void DrawFrustumWireframe(const nosp::camera::OrbitPose& pose, float fovyDeg,
                          float aspect, float distFraction, Color color);

/// Draw a fan of rays from the camera through the near plane.
void DrawRayFan(const Camera3D& camera, float aspect, float nearDist,
                std::uint32_t gridSide, Color color);

/// Draw the 12 edges of every box in `boxes`.
void DrawChildBoxes(std::span<const BoundingBox> boxes, Color color);

/// Scales every 2D draw in its lifetime by `scale` (logical -> device pixels),
/// so HUD code written against a `HudLayout` grows with the window. Open it
/// AFTER `EndMode3D` and after any `BeginTextureMode`/`EndTextureMode` pair:
/// those reset the model-view matrix and would silently drop the scale.
/// A scale of 1 is a no-op, so 1280x720 frames stay pixel-identical.
class HudScaleScope {
public:
    explicit HudScaleScope(float scale) noexcept;
    ~HudScaleScope();
    HudScaleScope(const HudScaleScope&) = delete;
    HudScaleScope& operator=(const HudScaleScope&) = delete;

private:
    bool active_ = false;
};

/// `BeginScissorMode` for a rect in logical pixels: the scissor test runs in
/// device pixels, so the rect is multiplied by `scale` and rounded OUTWARD.
/// (The shell used to truncate, e.g. a 332.8 px column to 332, which clipped
/// the panels' right and bottom outlines even at 1280x720; those border
/// pixels are the only change at scale 1.)
void BeginHudScissor(float x, float y, float width, float height, float scale);

} // namespace nosp::render::example
