#pragma once

#include "nosp/Core.hpp"

#include <array>
#include <cstddef>
#include <cstdint>
#include <span>
#include <vector>

namespace nosp::camera {

struct OrbitPose;  // defined in OrbitRig.hpp

// ---------------------------------------------------------------------------
// Quaternion convention used throughout this module:
//   Rotations are stored SCALAR-FIRST as (w, x, y, z), matching
//   nosp::CameraPoseRecord's rotW/rotX/rotY/rotZ field order. Raylib's
//   Vector4-based Quaternion is the same four numbers reordered to
//   (x, y, z, w), so converting between the two is a pure field shuffle, never
//   a sign change. Every quaternion handed out by the sampler is unit length.
// ---------------------------------------------------------------------------

/// One sampled pose along a trajectory.
struct TrajectorySample {
    Vector3 position{ 0.0f, 0.0f, 0.0f };
    float rotW = 1.0f;
    float rotX = 0.0f;
    float rotY = 0.0f;
    float rotZ = 0.0f;
    float fovyDeg = 45.0f;

    /// Build a sample from a raylib camera by deriving a rotation quaternion
    /// from the camera basis: forward = normalize(target - position),
    /// right = normalize(cross(forward, up)), trueUp = cross(right, forward).
    /// The quaternion maps the camera's local +X/+Y/-Z axes to
    /// right/trueUp/forward (derivation lives in TrajectorySmoother.cpp).
    [[nodiscard]] static TrajectorySample FromCamera(const Camera3D& camera);

    /// Same basis convention, sourced from an orbit pose's position/target/up.
    [[nodiscard]] static TrajectorySample FromOrbitPose(const OrbitPose& pose);
};

/// A waypoint with a per-waypoint tension that scales its Catmull-Rom tangent.
struct TrajectoryWaypoint {
    TrajectorySample sample;
    /// Scales this waypoint's tangent. 0.5 reproduces the standard Catmull-Rom
    /// curve; larger values sharpen the corner, smaller values flatten it.
    float tension = 0.5f;
};

/// Parameterization options for the smoother.
struct TrajectoryParams {
    /// 0 = uniform, 0.5 = centripetal (recommended), 1 = chordal knot spacing.
    float alpha = 0.5f;
    bool closedLoop = false;
    bool arcLengthParameterize = true;
    /// Chord samples per segment used to build the arc-length table.
    std::uint32_t arcLengthSamplesPerSegment = 16;
    /// Default tension used by Build(samples); 0.5 = the usual curve.
    float tension = 0.5f;
};

/// A sampled pose along the interpolated trajectory.
struct TrajectoryPose {
    Vector3 position{ 0.0f, 0.0f, 0.0f };
    float rotW = 1.0f, rotX = 0.0f, rotY = 0.0f, rotZ = 0.0f;
    Vector3 tangent{ 1.0f, 0.0f, 0.0f };  ///< unit first derivative of position
    float fovyDeg = 45.0f;
};

/// Catmull-Rom cubic-spline interpolation over discrete camera samples: a
/// smooth position path plus a continuous quaternion orientation path, exposed
/// behind a non-allocating sampler interface.
///
/// Degenerate behaviour (all methods stay finite, none divide by zero):
///   0 waypoints -> Empty() is true, SampleAt() returns a default identity
///       pose at the origin.
///   1 waypoint  -> Empty() is false, SampleAt() returns that waypoint for any
///       t (tangent is an arbitrary unit vector, total arc length is 0).
///   2 waypoints -> a straight segment; SampleAt() interpolates between them.
///   identical consecutive waypoints -> the chord is replaced by a scale-aware
///       epsilon so the knot spacing never collapses to zero.
class TrajectorySmoother {
public:
    TrajectorySmoother() = default;

    /// Build from waypoints carrying per-waypoint tension.
    static TrajectorySmoother Build(std::span<const TrajectoryWaypoint> waypoints,
                                    const TrajectoryParams& params = {});

    /// Build from plain samples, all sharing params.tension.
    static TrajectorySmoother Build(std::span<const TrajectorySample> samples,
                                    const TrajectoryParams& params = {});

    [[nodiscard]] std::size_t WaypointCount() const noexcept;
    [[nodiscard]] std::size_t SegmentCount() const noexcept;
    [[nodiscard]] float TotalArcLength() const noexcept;
    [[nodiscard]] bool Empty() const noexcept;

    /// t is the NORMALIZED parameter in [0, 1] (clamped). When
    /// arcLengthParameterize is true, equal dt travels approximately equal arc
    /// length - that is the whole point of the arc-length table.
    [[nodiscard]] TrajectoryPose SampleAt(float t) const noexcept;

    /// Raw (non-arc-length) curve parameter, exposed for tests. The parameter
    /// is the underlying knot-space coordinate u in [0, RawEnd], clamped; it is
    /// what the Catmull-Rom basis uses before any arc-length remapping.
    [[nodiscard]] TrajectoryPose SampleSegment(float segmentParam) const noexcept;

    /// Writes n+1 evenly spaced poses into caller-owned storage. Returns the
    /// number written. Never allocates.
    std::size_t SampleUniform(std::span<TrajectoryPose> out, std::size_t n) const;

    /// Resolves normalized t to (segment index, local parameter in [0, 1]).
    void FindClosest(float t, std::size_t* outSegment, float* outLocal) const noexcept;

    /// Sampled-point continuation: locates prev on the curve (coarse nearest
    /// table sample + local tangent refinement), advances by deltaT in
    /// normalized parameter (wrapped for closed loops), and resamples. Never
    /// rebuilds the arc-length table.
    TrajectoryPose ContinueFrom(const TrajectoryPose& prev, float deltaT) const;

private:
    // ---- storage -----------------------------------------------------------
    std::vector<TrajectorySample> samples_;     ///< normalized + hemisphere-oriented
    std::vector<float> tensions_;               ///< per-waypoint tension (parallel)
    std::vector<float> knots_;                  ///< raw knot parameter (n open, n+1 closed)
    std::vector<std::array<float, 3>> tanPos_;  ///< scaled Catmull-Rom tangent per waypoint
    std::vector<std::array<float, 4>> tanQuat_; ///< scaled quaternion-component tangent
    std::vector<float> arcU_;                   ///< raw parameter per arc-length entry
    std::vector<float> arcS_;                   ///< cumulative chord length per entry
    TrajectoryParams params_{};
    bool closed_ = false;

    // ---- build helpers -----------------------------------------------------
    void FinishBuild();
    void BuildKnots();
    void ComputeTangents();
    void BuildArcLengthTable();

    // ---- evaluation helpers (noexcept, allocation-free) --------------------
    [[nodiscard]] float RawEnd() const noexcept;
    [[nodiscard]] std::size_t NextIndex(std::size_t j) const noexcept;
    void LocateSegment(float u, std::size_t* outSegment, float* outLocal) const noexcept;
    [[nodiscard]] float RawParameterForT(float t) const noexcept;
    [[nodiscard]] float RawToNormalized(float u) const noexcept;
    [[nodiscard]] TrajectoryPose EvaluateRaw(float u) const noexcept;
    [[nodiscard]] Vector3 EvaluatePosition(float u) const noexcept;
    [[nodiscard]] float LocateParameter(const TrajectoryPose& prev) const noexcept;
};

}  // namespace nosp::camera
