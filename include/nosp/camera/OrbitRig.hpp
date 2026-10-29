#pragma once

#include <cmath>

#include "nosp/Core.hpp"
#include <cstdint>
#include <vector>

namespace nosp::camera {

/// Camera-distance sampling mode (multi-distance-orbit-sampling.md §1.2).
enum class RadiusMode : int {
    Fixed      = 0, ///< Today's behaviour: one radius for every pose (bit-identical default).
    Shells     = 1, ///< `radiusScales.size()` shells, each sharing the same relaxed direction
                    ///< set; pose index = shell * count + direction.
    LogUniform = 2, ///< `count` poses, each paired with its own radius drawn log-uniformly
                    ///< (stratified) from [radiusMin, radiusMax].
};

/// Parameters controlling orbit pose generation.
/// All angles are degrees; the generator converts internally.
struct OrbitParams {
    int   count           = 64;    ///< Directions to generate (>= 1); see RadiusMode for how
                                    ///< this maps to the total pose count.
    float radius          = 0.0f;  ///< Fixed mode only: orbit radius in world units; 0 = auto-fit
    float fovyDeg         = 45.0f; ///< Vertical field of view in degrees (0, 179)
    float fitMargin       = 1.15f; ///< Safety margin applied to the auto-fit radius
    float elevMinDeg      = -90.0f;///< Lower elevation clamp in degrees [-90, 90]
    float elevMaxDeg      = 90.0f; ///< Upper elevation clamp in degrees [-90, 90]
    float azimuthOffsetDeg = 0.0f; ///< Global azimuth rotation applied to every pose
    bool  yUp             = true;  ///< true = Y-up (Raylib default), false = Z-up
    int   projection      = CAMERA_PERSPECTIVE; ///< CAMERA_PERSPECTIVE or CAMERA_ORTHOGRAPHIC
    /// Annealed repulsion steps applied to the Fibonacci seed (design_intent.md
    /// §2: "Fibonacci sphere lattice, refined by 50-100 annealed repulsion
    /// steps"). 0 = the raw golden-angle spiral, bit-identical to the
    /// pre-relaxation generator. Clamped to [0, kMaxRelaxSteps] with a notice.
    /// Default 50: measured best min-spacing and min/mean spacing ratio for
    /// N = 64..5000 (more steps slowly re-roughen the lattice; see
    /// .ignore/benchmark_results/orbit_relaxation_stats.md).
    int   relaxSteps      = 50;
    /// Seed of the symmetry-breaking jitter applied before the first step.
    std::uint64_t relaxSeed = 1337;

    /// Distance-sampling mode; see RadiusMode. Default Fixed keeps `Generate`
    /// bit-identical to the pre-multi-distance generator.
    RadiusMode radiusMode = RadiusMode::Fixed;
    /// Shells mode: one entry per shell, in units of the auto-fit radius
    /// unless `radiusAbsolute`. Must be non-empty, finite, > 0, no duplicates.
    std::vector<float> radiusScales;
    /// LogUniform mode: inclusive bounds (radiusMin < radiusMax, both finite,
    /// > 0), in units of the auto-fit radius unless `radiusAbsolute`.
    float radiusMin = 0.0f;
    float radiusMax = 0.0f;
    /// true: radiusScales / radiusMin / radiusMax are absolute world-unit
    /// radii. false (default): multiples of AutoRadius(bounds, fovyDeg, fitMargin).
    bool  radiusAbsolute = false;
    /// Seed for the LogUniform per-pose stratified jitter (independent of relaxSeed).
    std::uint64_t radiusSeed = 2027;

    // --- camera roll / target pan (orbit-target-fov-roll-sweeps §2.1) --------
    // Applied AFTER direction generation, so the direction set is identical in
    // every configuration. Defaults (0, 0, 0) take the pre-existing code path
    // untouched: `Generate` output stays bit-identical (golden-tested).
    /// Roll about the view axis, degrees (u_rho = cos(rho)*u' + sin(rho)*r').
    float rollDeg = 0.0f;
    /// Target pan in the image plane, in bounding-sphere radii (half bounds
    /// diagonal): t = c + delta*R_bs*(cos(beta)*r + sin(beta)*u). Must be >= 0.
    float targetOffsetFrac = 0.0f;
    /// Direction of that pan in the image plane, degrees (0 = camera right).
    float targetBearingDeg = 0.0f;
};

/// Spacing statistics of a pose set, measured as great-circle angles between
/// the unit view-from-center directions (radius-independent).
struct SamplingStats {
    double minAngularSpacingDeg = 0.0;   ///< Smallest nearest-neighbour angle
    double meanNearestNeighbourDeg = 0.0;///< Mean nearest-neighbour angle
    double cvNearestNeighbour = 0.0;     ///< Coefficient of variation (std / mean) of the NN angle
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
    // Camera-dimension sweep metadata (orbit-target-fov-roll-sweeps). All zero
    // for every pose produced without roll / pan (and for ordered paths).
    float   rollDeg = 0.0f;           ///< roll about the view axis, degrees
    float   targetOffsetFrac = 0.0f;  ///< pan offset of `target`, in bounding-sphere radii
    float   targetBearingDeg = 0.0f;  ///< pan direction in the image plane, degrees
};

/// Deterministic spherical camera-orbit generator.
///
/// Produces N evenly distributed poses on a sphere around a bounding box:
/// a Fibonacci (golden-angle) seed refined by OrbitParams::relaxSteps
/// annealed short-range repulsion steps (design_intent.md §2). Pure math core: only Raylib data types are referenced,
/// never Raylib functions, so generation is testable without a window.
class OrbitRig {
public:
    /// Upper clamp on OrbitParams::relaxSteps.
    static constexpr int kMaxRelaxSteps = 200;

    /// Generate `count` poses around `bounds`.
    /// Returns an empty vector (and logs) on invalid parameters:
    /// count < 1, fovy outside (1, 179), or elevMin >= elevMax.
    /// Degenerate (zero-size) bounds fall back to a radius of 1 with a warning.
    [[nodiscard]] static std::vector<OrbitPose> Generate(const BoundingBox& bounds,
                                                         const OrbitParams& params);

    /// Conservative auto-fit radius: the bounding-sphere radius divided by
    /// sin(fovy/2), scaled by `margin`. Falls back to 1 for degenerate bounds.
    [[nodiscard]] static float AutoRadius(const BoundingBox& bounds, float fovyDeg, float margin);

    /// Near-pole threshold on |dot(dir, worldUp)| (R4).
    static constexpr double kPoleThreshold = 0.9995;

    /// World up, or an alternate up when the camera offset is within the pole
    /// threshold (|dot| > 0.9995) of world up, so look-at never flips. The one
    /// implementation OrbitRig, OrbitTrajectory and the camera-frame split
    /// family share; inline so users need not link OrbitRig.cpp.
    [[nodiscard]] static Vector3 PoleSafeUp(Vector3 offset, bool yUp) noexcept {
        const Vector3 worldUp = yUp ? Vector3{ 0.0f, 1.0f, 0.0f } : Vector3{ 0.0f, 0.0f, 1.0f };
        const Vector3 altUp = yUp ? Vector3{ 0.0f, 0.0f, -1.0f } : Vector3{ 0.0f, 1.0f, 0.0f };
        const double len = std::sqrt(double(offset.x) * offset.x + double(offset.y) * offset.y +
                                     double(offset.z) * offset.z);
        if (len <= 0.0) return worldUp;
        const double d = (double(offset.x) * worldUp.x + double(offset.y) * worldUp.y +
                          double(offset.z) * worldUp.z) / len;
        return std::abs(d) > kPoleThreshold ? altUp : worldUp;
    }

    /// Convert spherical coordinates to Cartesian.
    /// az/el in radians; Z-up mode swaps the Y and Z axes.
    [[nodiscard]] static Vector3 SphericalToCartesian(float radius, float azRad, float elRad,
                                                      bool yUp);

    /// Nearest-neighbour spacing statistics of `poses` (O(N^2); offline use).
    /// Returns zeros for fewer than two poses.
    [[nodiscard]] static SamplingStats ComputeSamplingStats(const std::vector<OrbitPose>& poses);
};

} // namespace nosp::camera
