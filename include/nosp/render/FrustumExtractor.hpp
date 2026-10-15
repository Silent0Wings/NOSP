#pragma once

// Shared, headless Gribb-Hartmann frustum extraction (backlog entry
// `shared-frustum-extractor`, plan_shared_frustum_extractor.md Stage 1 Item 1).
//
// WHY THIS EXISTS. Every backend comparison in this repository must be fed the
// EXACT same six planes, or the comparison measures the frustum builder instead
// of the backend (.agents/AGENTS.md: "All spatial backends must use the exact
// same shared Frustum extraction and exact AABB-Frustum intersection test").
// Before this header landed the extraction existed as private copies inside
// interactive example models, which made that guarantee unverifiable. This is
// the one implementation; `SpatialIndex.hpp`'s `Frustum::Intersects` is the one
// intersection test.
//
// No window, no OpenGL, no Raylib function calls: only Raylib data types are
// referenced, so the extractor is usable from benchmarks, tests and offline
// dataset collection.
//
// PLANE CONVENTION (must match `nosp::spatial::Frustum::Intersects`):
// inward normals, normalized, `SignedDistance(p) >= 0` means "p is on the
// inside of this plane". `Intersects` keeps a box whose positive vertex is
// inside every plane, which is the standard conservative AABB-vs-frustum test.

#include "nosp/Core.hpp"
#include "nosp/spatial/SpatialIndex.hpp" // spatial::Frustum, spatial::FrustumPlane

#include <cstddef>
#include <span>

namespace nosp::render {

/// The camera/intrinsics tuple a frustum is derived from. Kept as a named
/// struct so a caller can record exactly what a measurement was taken with;
/// the far plane is NOT part of the ray workload, only of the culling one.
struct FrustumExtractionParams {
    float aspect = 1.0f;      ///< width / height, > 0
    float nearDist = 0.01f;   ///< Near plane distance along the view direction
    float farDist = 100.0f;   ///< Far plane distance along the view direction

    /// Sensible defaults for an offline bunny measurement at unit-ish scale.
    [[nodiscard]] static FrustumExtractionParams Default() noexcept;
};

/// Number of planes in `spatial::Frustum` (6) and corners of the truncated
/// pyramid (8); named so callers never spell the literals.
inline constexpr std::size_t kFrustumPlaneCount = 6;
inline constexpr std::size_t kFrustumCornerCount = 8;

/// Build the six inward-facing planes of `camera`'s view frustum.
///
/// Degenerate input (zero-length forward, zero-length `up` or `up` parallel to
/// the view direction, non-positive `params.aspect`, non-positive `fovy`, or
/// `farDist <= nearDist`) yields the all-zero plane set.
///
/// WHAT THE ALL-ZERO SET ACTUALLY DOES, because it is the opposite of intuitive
/// and a caller's safety argument depends on getting it right:
/// `FrustumPlane::SignedDistance` is exactly `0.0f` for a zero normal and a
/// finite box, and `Frustum::Intersects` rejects a box only when NOT
/// `SignedDistance >= 0.0f`. So all six planes pass and the degenerate frustum
/// **ACCEPTS every finite box** — it does not reject them. (Since 2026-10-15,
/// `robust-frustum-coherency`, the test is written negated so a NaN distance
/// rejects: a NaN box, and an infinite box against this all-zero set, where
/// 0 * inf = NaN, are rejected. Every finite box behaves as before.)
///
/// That is the safer of the two possible failures here, and it is why the
/// behaviour is kept rather than changed: an accept-everything frustum makes
/// every backend test every object, so every structure looks maximally
/// expensive and the comparison degenerates into a tie. A reject-everything
/// frustum would instead make every structure look FREE and could hand a
/// fabricated near-zero cost to whichever structure the tournament looked at
/// first. A silent tie is recoverable; a fabricated winner is not.
///
/// A caller that needs a hard failure rather than a silent tie must check the
/// INPUT (a valid camera and params) or call `IsDegenerateFrustum` on the
/// result. `nosp_partitioner_gradient` does the latter and refuses the pose.
[[nodiscard]] spatial::Frustum MakeFrustumFromCamera(
    const Camera3D& camera, const FrustumExtractionParams& params) noexcept;

/// Convenience overload for callers that hold the three scalars directly.
[[nodiscard]] spatial::Frustum MakeFrustumFromCamera(
    const Camera3D& camera, float aspect, float nearDist, float farDist) noexcept;

/// The eight corners of the truncated pyramid, in this fixed order:
///   0..3 = near plane (bottom-left, bottom-right, top-right, top-left)
///   4..7 = far  plane (same winding)
///
/// Writes at most `out.size()` corners and returns how many were written
/// (8 on success, 0 for degenerate input). Corners are exact by construction,
/// so a caller can cross-check the planes above: every corner must satisfy
/// `SignedDistance(corner) >= -tolerance` for all six planes.
[[nodiscard]] std::size_t FrustumCorners(const Camera3D& camera,
                                         const FrustumExtractionParams& params,
                                         std::span<Vector3> out) noexcept;

/// `FrustumCorners` with the fixed-size array a caller normally wants.
[[nodiscard]] std::size_t FrustumCorners(const Camera3D& camera,
                                         const FrustumExtractionParams& params,
                                         Vector3 out[kFrustumCornerCount]) noexcept;

/// Largest `|SignedDistance|` among `corners` and the six planes of `frustum`:
/// 0 when the planes exactly contain their own corners. This is the invariant
/// the extractor's unit test asserts, and the same number is available to any
/// caller that wants to re-verify the planes it was handed.
[[nodiscard]] float FrustumCornerResidual(const spatial::Frustum& frustum,
                                          std::span<const Vector3> corners) noexcept;

/// True when \p frustum is the degenerate all-zero plane set returned for
/// invalid input (every normal is exactly zero). See `MakeFrustumFromCamera` for
/// what such a frustum does to a query: it accepts every box.
///
/// This exists so an offline pipeline can turn "the camera was unusable" into a
/// refusal instead of a silently tied measurement.
[[nodiscard]] bool IsDegenerateFrustum(const spatial::Frustum& frustum) noexcept;

} // namespace nosp::render
