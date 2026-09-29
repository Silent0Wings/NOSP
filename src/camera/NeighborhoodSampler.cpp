#include "nosp/camera/NeighborhoodSampler.hpp"

#include <algorithm>
#include <array>
#include <cmath>
#include <numbers>

namespace nosp::camera {
namespace {

constexpr float kPi = std::numbers::pi_v<float>;

/// Fibonacci-lattice directions on S². Count-based and seed-free, so the same
/// config always yields the same directions. Written into a fixed-size buffer
/// by the caller so that generation does not allocate.
void FillFibonacciDirections(std::span<Vector3> directions) noexcept {
    const auto count = static_cast<std::uint32_t>(directions.size());
    const float goldenRatio = (1.0f + std::sqrt(5.0f)) / 2.0f;
    const float phiStep = 2.0f * kPi / (goldenRatio * goldenRatio);

    for (std::uint32_t i = 0; i < count; ++i) {
        const float z = 1.0f - 2.0f * (static_cast<float>(i) + 0.5f) / static_cast<float>(count);
        const float r = std::sqrt(std::max(0.0f, 1.0f - z * z));
        const float phi = static_cast<float>(i) * phiStep;
        directions[i] = { r * std::cos(phi), r * std::sin(phi), z };
    }
}

/// Angular radius (degrees) of the object's bounding sphere as seen from `cam`.
float ComputeObjectAngularRadius(const Camera3D& cam, Vector3 center, float R) noexcept {
    const float distToCenter = Vector3Length(Vector3Subtract(center, cam.position));
    if (distToCenter <= R) {
        return 90.0f;  // Camera inside or on the bounding sphere
    }
    return std::asin(std::min(1.0f, R / distToCenter)) * 180.0f / kPi;
}

/// Safe up vector for the camera basis (same pole fallback as OrbitRig::SafeUp).
Vector3 SafeUp(Vector3 forward) noexcept {
    const float dotUp = Vector3DotProduct(forward, { 0.0f, 1.0f, 0.0f });
    if (std::abs(dotUp) < 0.99f) {
        return { 0.0f, 1.0f, 0.0f };
    }
    return { 1.0f, 0.0f, 0.0f };
}

} // namespace

std::uint32_t NeighborCount(const NeighborhoodConfig& config) noexcept {
    const auto noiseCount = config.noiseJitters;
    const auto positionCount = static_cast<std::uint32_t>(config.positionShells.size()) * config.directionsPerShell;
    const auto lookCount = static_cast<std::uint32_t>(config.lookShellsDeg.size()) * config.lookBearings;
    return noiseCount + positionCount + lookCount;
}

std::uint32_t GenerateNeighbors(const Camera3D& anchor, Vector3 worldCenter, float R,
                                const NeighborhoodConfig& config,
                                std::span<NeighborPose> out) noexcept {
    // Fixed-size direction table on the stack, so generation never allocates.
    // Covers the default 26 directions with headroom; larger configs are rejected.
    constexpr std::uint32_t kMaxDirections = 64;
    if (out.size() < NeighborCount(config) || config.directionsPerShell > kMaxDirections) {
        return 0;
    }
    std::array<Vector3, kMaxDirections> fibStorage{};
    const std::span<Vector3> fibDirections(fibStorage.data(), config.directionsPerShell);
    FillFibonacciDirections(fibDirections);

    // Anchor basis for look offsets. Forward is target − position.
    const Vector3 anchorForward = Vector3Normalize(Vector3Subtract(anchor.target, anchor.position));
    const Vector3 anchorUp = SafeUp(anchorForward);
    const Vector3 anchorRight = Vector3Normalize(Vector3CrossProduct(anchorForward, anchorUp));
    const Vector3 basisUp = Vector3CrossProduct(anchorRight, anchorForward);

    const float objectAngularRadius = ComputeObjectAngularRadius(anchor, worldCenter, R);
    const float maxLookDeg = anchor.fovy * 0.5f - objectAngularRadius;

    std::uint32_t idx = 0;

    // Stage 1: noise neighbors (same pose, jittered ray grid).
    for (std::uint32_t jit = 0; jit < config.noiseJitters; ++jit) {
        NeighborPose& n = out[idx++];
        n.camera = anchor;
        n.kind = NeighborKind::Noise;
        n.shell = 0;
        n.dir = static_cast<std::uint16_t>(jit);
        n.deltaP = 0.0f;
        n.betaDeg = 0.0f;
        if (jit == 0) {
            n.rayJitterSeed = 0;
        } else {
            std::uint64_t s = config.seed ^ (static_cast<std::uint64_t>(jit) * 0x9E3779B97F4A7C15ull);
            s ^= s >> 30;
            s *= 0xBF58476D1CE4E5B9ull;
            s ^= s >> 27;
            s *= 0x94D049BB133111EBull;
            s ^= s >> 31;
            const auto seed32 = static_cast<std::uint32_t>(s);
            n.rayJitterSeed = seed32 ? seed32 : 1u;
        }
    }

    // Stage 2: position neighbors (orbit + zoom), still looking at the center.
    for (std::uint32_t shell = 0; shell < config.positionShells.size(); ++shell) {
        const float deltaP = config.positionShells[shell];
        for (std::uint32_t dir = 0; dir < config.directionsPerShell; ++dir) {
            NeighborPose& n = out[idx++];
            n.camera = anchor;
            n.camera.position = Vector3Add(anchor.position,
                                           Vector3Scale(fibDirections[dir], deltaP * R));
            n.camera.target = worldCenter;
            n.kind = NeighborKind::Position;
            n.shell = static_cast<std::uint8_t>(shell);
            n.dir = static_cast<std::uint16_t>(dir);
            n.deltaP = deltaP;
            n.betaDeg = 0.0f;
            n.rayJitterSeed = 0;
        }
    }

    // Stage 3: look neighbors (same position, forward tilted by β toward a bearing).
    for (std::uint32_t shell = 0; shell < config.lookShellsDeg.size(); ++shell) {
        const float betaDeg = config.lookShellsDeg[shell];
        if (betaDeg > maxLookDeg) {
            continue;  // Out of view: not written, not scored.
        }

        const float betaRad = betaDeg * kPi / 180.0f;
        for (std::uint32_t bearing = 0; bearing < config.lookBearings; ++bearing) {
            const float bearingRad = (2.0f * kPi * static_cast<float>(bearing)) /
                                     static_cast<float>(config.lookBearings);
            // Tilt direction: unit vector ⊥ forward at this bearing.
            const Vector3 tiltDir = Vector3Normalize(Vector3Add(
                Vector3Scale(anchorRight, std::cos(bearingRad)),
                Vector3Scale(basisUp, std::sin(bearingRad))));
            const Vector3 newForward = Vector3Add(
                Vector3Scale(anchorForward, std::cos(betaRad)),
                Vector3Scale(tiltDir, std::sin(betaRad)));

            NeighborPose& n = out[idx++];
            n.camera = anchor;
            n.camera.target = Vector3Add(anchor.position, newForward);
            n.kind = NeighborKind::Look;
            n.shell = static_cast<std::uint8_t>(shell);
            n.dir = static_cast<std::uint16_t>(bearing);
            n.deltaP = 0.0f;
            n.betaDeg = betaDeg;
            n.rayJitterSeed = 0;
        }
    }

    return idx;
}

} // namespace nosp::camera
