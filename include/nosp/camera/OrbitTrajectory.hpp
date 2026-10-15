#pragma once

// Ordered camera paths around a bounding box (orbit-generator-reconciliation
// `stage3-trajectory-mode`). OrbitRig produces a well-spread SET of directions;
// these produce a PATH, consecutive poses being neighbours on a closed great
// circle or a monotone helix. The difference matters: Model 2's
// "memorization-training" trajectory was an azimuth sort of scattered Fibonacci
// views (model2_learned_lut.py:236-238), not a path.
//
// Pure math: Raylib data types only, no Raylib calls, no RNG, bit-deterministic.
// Poses use OrbitRig's conventions exactly: OrbitRig::SphericalToCartesian for
// positions, OrbitRig::AutoRadius for radius 0, OrbitRig::PoleSafeUp for up.
// Perspective projection only.

#include "nosp/camera/OrbitRig.hpp"

#include <vector>

namespace nosp::camera {

struct GreatCircleParams {
    int count = 64;              ///< Poses on the closed circle (>= 1)
    float inclinationDeg = 0.0f; ///< Tilt of the circle's plane from the equator, about +X, [0, 90]
    float phaseDeg = 0.0f;       ///< Angle of the first pose along the circle
    float radius = 0.0f;         ///< World units; 0 = OrbitRig::AutoRadius
    float fovyDeg = 45.0f;
    float fitMargin = 1.15f;
    bool yUp = true;
};

struct HelixParams {
    int count = 64;          ///< Poses along the helix (>= 1)
    float turns = 4.0f;      ///< Azimuth revolutions from the first pose to the last
    float bandDeg = 80.0f;   ///< Elevation runs monotonically from -band to +band, (0, 90)
    float phaseDeg = 0.0f;   ///< Azimuth of the first pose
    float radius = 0.0f;     ///< World units; 0 = OrbitRig::AutoRadius
    float fovyDeg = 45.0f;
    float fitMargin = 1.15f;
    bool yUp = true;
};

class OrbitTrajectory {
public:
    /// Closed great circle: pose k sits at angle phase + 360 k / count along a
    /// circle whose plane is the equator rotated by `inclination` about +X, so
    /// every consecutive step (including last -> first) spans the same arc.
    /// Inclination 90 passes over both poles (pole-safe up applies there).
    [[nodiscard]] static std::vector<OrbitPose> GreatCircle(const BoundingBox& bounds,
                                                            const GreatCircleParams& params);

    /// Helix across both hemispheres: elevation rises linearly from -band to
    /// +band while azimuth advances `turns` full revolutions.
    [[nodiscard]] static std::vector<OrbitPose> Helix(const BoundingBox& bounds,
                                                      const HelixParams& params);
};

} // namespace nosp::camera
