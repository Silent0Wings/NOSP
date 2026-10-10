#pragma once

#include "nosp/Core.hpp"

#include <array>
#include <cstdint>
#include <span>

namespace nosp::camera {

/// Configuration for neighborhood sampling around an anchor pose.
struct NeighborhoodConfig {
    /// Position displacement shells in units of scene bounding-sphere radius R.
    std::array<float, 8> positionShells{0.0025f, 0.005f, 0.01f, 0.02f, 0.05f, 0.1f, 0.2f, 0.4f};

    /// Number of Fibonacci directions per position shell on S²
    /// (tangential = orbit, radial = zoom).
    std::uint32_t directionsPerShell = 26;

    /// Look-offset angles in degrees.
    std::array<float, 5> lookShellsDeg{0.5f, 1.0f, 2.0f, 4.0f, 8.0f};

    /// Number of bearings around the forward axis for look offsets.
    std::uint32_t lookBearings = 8;

    /// Number of grid jitters at shell 0 (noise floor measurement).
    std::uint32_t noiseJitters = 4;

    /// Random seed. Reserved for stochastic extensions; the current generator is
    /// fully determined by the anchor pose and the config above.
    std::uint64_t seed = 1337;
};

/// Classification of a neighbor pose relative to the anchor.
enum class NeighborKind : std::uint8_t {
    Noise,     ///< Same pose, jittered ray grid (shell 0)
    Position,  ///< Displaced camera position (orbit + zoom), still looking at the object center
    Look       ///< Same position, rotated look direction
};

/// Perturbed camera pose relative to an anchor.
struct NeighborPose {
    Camera3D camera{};                 ///< The perturbed camera pose
    NeighborKind kind = NeighborKind::Noise;
    std::uint8_t shell = 0;            ///< Position or look shell index
    std::uint16_t dir = 0;             ///< Direction index within shell (or bearing for look)
    float deltaP = 0.0f;               ///< Position displacement ‖p − p_A‖ / R
    float betaDeg = 0.0f;              ///< Look deviation from the anchor's forward vector (degrees)
    std::uint32_t rayJitterSeed = 0;   ///< Seed for ray grid jittering
};

/// Total neighbors for a configuration, including look shells that may be skipped
/// as out of view. Returns 4 + 8·26 + 5·8 = 252 by default.
[[nodiscard]] std::uint32_t NeighborCount(const NeighborhoodConfig& config) noexcept;

/// Generate deterministic neighbors around an anchor pose.
///
/// Output order: noise jitters, then position shells (shell-major), then look
/// shells (shell-major, bearing-minor). Position neighbors keep looking at
/// `worldCenter`. Look neighbors keep p_A and tilt the forward vector by β toward
/// evenly spaced bearings around the anchor's right/up axes.
///
/// A look shell is out of view when β > fovy/2 − objectAngularRadius; such
/// neighbors are not written and are never scored. The anchor's fovy is taken
/// in degrees, as in raylib's perspective Camera3D.
///
/// @param anchor Anchor camera pose
/// @param worldCenter Object center in world space
/// @param R Bounding-sphere radius of the scene
/// @param config Neighborhood parameters
/// @param out Span to receive neighbor poses (must be ≥ NeighborCount(config))
/// @return Number of neighbors written: NeighborCount(config) minus the out-of-view
///         look neighbors. Returns 0 when `out` is too small.
[[nodiscard]] std::uint32_t GenerateNeighbors(const Camera3D& anchor, Vector3 worldCenter, float R,
                                              const NeighborhoodConfig& config,
                                              std::span<NeighborPose> out) noexcept;

} // namespace nosp::camera
