#pragma once

#include "nosp/Core.hpp"
#include "nosp/spatial/TraversalKernel.hpp"

#include <cstdint>
#include <filesystem>
#include <span>
#include <vector>

namespace nosp::neural {

/// Flags on a RadiusMapEntry.
enum RadiusMapFlags : std::uint8_t {
    kRadiusMapNoiseLimited = 1u << 0,  ///< The anchor's first failure is within the noise floor
};

/// One anchor on the viewing sphere around the object.
struct RadiusMapEntry {
    Vector3 dir{ 0.0f, 0.0f, 1.0f };   ///< Unit direction from the object center to the anchor camera
    float orbitRadius = 0.0f;          ///< Camera distance from the object center, in units of R
    float validRadius = 0.0f;          ///< r*: position displacement tolerance, units of R
    float lookToleranceDeg = 0.0f;     ///< β*: look tolerance, degrees
    std::uint8_t flags = 0;            ///< RadiusMapFlags bitmask
};

/// Hash of triangle geometry (FNV-1a 64 over the vertex floats). Identifies the mesh
/// a map was built for. Deterministic across runs and hosts with the same float layout.
[[nodiscard]] std::uint64_t ComputeMeshHash(std::span<const spatial::Triangle> tris) noexcept;

/// Measured validity radii over the viewing sphere, stored as a `.nospvrm` file.
///
/// Layout (host byte order, little-endian on all supported targets):
///   char[8] magic "NOSPVRM\0" · u32 version(2) · u64 meshHash · u64 provenanceHash
///   f32 center[3] · f32 sceneRadius · f32 sampledDeltaR · u32 entryCount
///   entryCount × { f32 dir[3] · f32 orbitRadius · f32 validRadius · f32 lookToleranceDeg · u8 flags · u8 pad[3] }
///   u32 crc32 over every preceding byte
class ValidityRadiusMap {
public:
    static constexpr std::uint32_t kVersion = 2;

    ValidityRadiusMap() = default;
    ValidityRadiusMap(Vector3 center, float sceneRadius, std::uint64_t meshHash,
                      std::uint64_t provenanceHash, std::vector<RadiusMapEntry> entries,
                      float sampledDeltaR = 0.4f);

    /// Load and verify a map.
    /// @throws std::runtime_error on bad magic, version, size, or CRC.
    /// @throws std::runtime_error when expectedMeshHash is non-zero and differs from the file's
    ///         mesh hash; the message contains both hashes in hex.
    [[nodiscard]] static ValidityRadiusMap Load(const std::filesystem::path& path,
                                                std::uint64_t expectedMeshHash = 0);

    void Save(const std::filesystem::path& path) const;

    /// Minimum r* over the k nearest entries by direction (k clamped to [1, 8]).
    /// Returns 0 when the map is empty. Allocation-free.
    [[nodiscard]] float RadiusAt(Vector3 dir, std::uint32_t k = 3) const noexcept;

    /// Minimum β* over the k nearest entries by direction (same rule as RadiusAt).
    [[nodiscard]] float LookToleranceAt(Vector3 dir, std::uint32_t k = 3) const noexcept;

    /// Cosine of the angle between `dir` and the nearest entry direction (1 = exact match).
    /// Returns −1 for an empty map. Allocation-free.
    [[nodiscard]] float NearestDirectionCos(Vector3 dir) const noexcept;

    [[nodiscard]] Vector3 Center() const noexcept { return center_; }
    [[nodiscard]] float SceneRadius() const noexcept { return sceneRadius_; }
    [[nodiscard]] float SampledDeltaR() const noexcept { return sampledDeltaR_; }
    [[nodiscard]] std::uint64_t MeshHash() const noexcept { return meshHash_; }
    [[nodiscard]] std::uint64_t ProvenanceHash() const noexcept { return provenanceHash_; }
    [[nodiscard]] std::span<const RadiusMapEntry> Entries() const noexcept { return entries_; }

    /// Smallest and largest orbit radius covered by the entries, in units of R.
    [[nodiscard]] float MinOrbitRadius() const noexcept { return minOrbit_; }
    [[nodiscard]] float MaxOrbitRadius() const noexcept { return maxOrbit_; }

private:
    /// Min of r* (useLook = false) or β* (useLook = true) over the k nearest entries.
    [[nodiscard]] float KNearestMin(Vector3 dir, std::uint32_t k, bool useLook) const noexcept;

    Vector3 center_{};
    float sceneRadius_ = 1.0f;
    float sampledDeltaR_ = 0.4f;
    std::uint64_t meshHash_ = 0;
    std::uint64_t provenanceHash_ = 0;
    std::vector<RadiusMapEntry> entries_;
    float minOrbit_ = 0.0f;
    float maxOrbit_ = 0.0f;
};

/// Fixed thresholds used when the map does not cover a pose.
struct FallbackThresholds {
    float positionDeltaR = 0.05f;   ///< Camera displacement, units of R
    float angleDeg = 2.5f;          ///< Look rotation, degrees
    /// Largest angle (degrees) between the camera's direction from the object center and
    /// the nearest sampled anchor direction. Beyond it the pose is out of coverage.
    float maxAnchorGapDeg = 25.0f;
};

/// Counters for the gate's decisions.
struct GateTelemetry {
    std::uint64_t inferences = 0;   ///< ShouldInfer returned true
    std::uint64_t skips = 0;        ///< ShouldInfer returned false
    std::uint64_t fallbacks = 0;    ///< Decisions made with the fixed thresholds
};

/// Skips inference while the camera stays inside the validity radius of the last inferred pose.
///
/// Usage: `if (gate.ShouldInfer(cam)) { infer(cam); gate.OnInferred(cam); }`.
/// The gate holds a pointer to the map, which must outlive it.
class RadiusMapGate {
public:
    explicit RadiusMapGate(const ValidityRadiusMap& map, FallbackThresholds fixed = {}) noexcept;

    /// True when the held plane should be re-inferred for `now`.
    /// Map rule: infer when displacement > r* or look rotation > β*, where r* and β* are
    /// read at the last inferred pose. Fixed rule when that pose or `now` is outside the
    /// map's radial band: infer when displacement > positionDeltaR·R or rotation > angleDeg.
    /// The first call always returns true. Allocation-free.
    [[nodiscard]] bool ShouldInfer(const Camera3D& now) noexcept;

    /// Record `at` as the last inferred pose and cache its r* and β*.
    void OnInferred(const Camera3D& at) noexcept;

    [[nodiscard]] const GateTelemetry& Telemetry() const noexcept { return telemetry_; }

private:
    [[nodiscard]] bool OutsideBand(const Camera3D& cam) const noexcept;

    const ValidityRadiusMap* map_;
    FallbackThresholds fixed_;
    GateTelemetry telemetry_{};
    Camera3D ref_{};
    bool hasRef_ = false;
    bool refFallback_ = true;
    float refRadius_ = 0.0f;       ///< r* at the reference pose, units of R
    float refBetaDeg_ = 0.0f;      ///< β* at the reference pose, degrees
};

} // namespace nosp::neural
