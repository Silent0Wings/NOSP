#pragma once

#include "nosp/Core.hpp"
#include <vector>

namespace nosp::camera {

/// Parameters controlling orbit pose generation.
/// All angles are degrees; the generator converts internally.
struct OrbitParams {
    int   count           = 64;    ///< Number of poses to generate (>= 1)
    float radius          = 0.0f;  ///< Orbit radius in world units; 0 = auto-fit from bounds
    float fovyDeg         = 45.0f; ///< Vertical field of view in degrees (0, 179)
    float fitMargin       = 1.15f; ///< Safety margin applied to the auto-fit radius
    float elevMinDeg      = -90.0f;///< Lower elevation clamp in degrees [-90, 90]
    float elevMaxDeg      = 90.0f; ///< Upper elevation clamp in degrees [-90, 90]
    float azimuthOffsetDeg = 0.0f; ///< Global azimuth rotation applied to every pose
    bool  yUp             = true;  ///< true = Y-up (Raylib default), false = Z-up
    int   projection      = CAMERA_PERSPECTIVE; ///< CAMERA_PERSPECTIVE or CAMERA_ORTHOGRAPHIC
};

/// One generated camera viewpoint: spherical metadata plus a ready-to-use camera.
struct OrbitPose {
    int     index;        ///< Position in the generated sequence [0, count)
    Vector3 position;     ///< World-space camera position
    Vector3 target;       ///< World-space look-at point (bounds center)
    Vector3 up;           ///< Camera up vector (pole-safe)
    float   azimuthDeg;   ///< Azimuth angle in degrees
    float   elevationDeg; ///< Elevation angle in degrees
    float   radius;       ///< Distance from target
    Camera3D camera;      ///< Ready for BeginMode3D
};

/// Deterministic spherical camera-orbit generator.
///
/// Produces N evenly distributed (Fibonacci spiral) poses on a sphere around
/// a bounding box. Pure math core: only Raylib data types are referenced,
/// never Raylib functions, so generation is testable without a window.
class OrbitRig {
public:
    /// Generate `count` poses around `bounds`.
    /// Returns an empty vector (and logs) on invalid parameters:
    /// count < 1, fovy outside (1, 179), or elevMin >= elevMax.
    /// Degenerate (zero-size) bounds fall back to a radius of 1 with a warning.
    [[nodiscard]] static std::vector<OrbitPose> Generate(const BoundingBox& bounds,
                                                         const OrbitParams& params);

    /// Conservative auto-fit radius: the bounding-sphere radius divided by
    /// sin(fovy/2), scaled by `margin`. Falls back to 1 for degenerate bounds.
    [[nodiscard]] static float AutoRadius(const BoundingBox& bounds, float fovyDeg, float margin);

    /// Convert spherical coordinates to Cartesian.
    /// az/el in radians; Z-up mode swaps the Y and Z axes.
    [[nodiscard]] static Vector3 SphericalToCartesian(float radius, float azRad, float elRad,
                                                      bool yUp);
};

} // namespace nosp::camera
