#pragma once
// Per-Instance View Bucket (idea 37), Stage 1 Item 4: the lightweight instance and its local view direction.
// An instance holds a bucket reference, a transform and one active-variant byte. It never holds tree data.
#include "nosp/Core.hpp"
#include "nosp/benchmark/SceneGenerator.hpp"
#include "nosp/pivb/ViewAxes.hpp"

#include <cstdint>
#include <string>

namespace nosp::pivb {

struct SharedBucket;

/// Rotation part of a transform (raylib has no 3x3 type). Columns: m[0..2], m[3..5], m[6..8].
struct Matrix3Rotation {
    float m[9] = {1.0f, 0.0f, 0.0f, 0.0f, 1.0f, 0.0f, 0.0f, 0.0f, 1.0f};

    /// R * v
    [[nodiscard]] Vector3 Apply(Vector3 v) const noexcept {
        return {m[0] * v.x + m[3] * v.y + m[6] * v.z,
                m[1] * v.x + m[4] * v.y + m[7] * v.z,
                m[2] * v.x + m[5] * v.y + m[8] * v.z};
    }
    /// R^T * v
    [[nodiscard]] Vector3 ApplyTranspose(Vector3 v) const noexcept {
        return {m[0] * v.x + m[1] * v.y + m[2] * v.z,
                m[3] * v.x + m[4] * v.y + m[5] * v.z,
                m[6] * v.x + m[7] * v.y + m[8] * v.z};
    }
};

struct InstanceRef {
    const SharedBucket* bucket = nullptr;
    Matrix transform{}, invTransform{};
    Matrix3Rotation rotation{};
    Vector3 translation{};
    float scale = 1.0f;               // uniform
    BoundingBox worldBounds{};
    std::uint8_t activeVariant = kUnassigned;
};

// Bucket pointer 8 + 2 matrices 128 + rotation 36 + translation 12 + scale 4 + box 24 + byte 1, padded to 8.
// Tree storage would change this size, which is the point of the assert (plan Golden Rule 2).
static_assert(sizeof(InstanceRef) == 216, "InstanceRef holds no partition data");

/// false: non-uniform scale (axis lengths differ by more than 1e-4, relative), shear or a singular transform.
[[nodiscard]] bool MakeInstanceRef(const benchmark::SceneInstance& instance, const SharedBucket& bucket,
                                   InstanceRef& out, std::string& err);

/// Unit vector from the mesh's local centre towards the camera, in the instance's local frame:
/// v = normalize(invTransform * cameraPos - localCentre). false when the camera sits at the centre.
[[nodiscard]] bool LocalViewDirection(const InstanceRef& instance, Vector3 cameraPos, Vector3& v) noexcept;

} // namespace nosp::pivb
