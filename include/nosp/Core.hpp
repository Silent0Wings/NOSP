#pragma once

#include "raylib.h"
#include "raymath.h"
#include <cstdint>
#include <cstddef>
#include <span>
#include <vector>
#include <string>
#include <array>
#include <memory>
#include <algorithm>

namespace nosp {

/// Split plane representation for view-dependent spatial decomposition.
///
/// NOTE: SpatialSplit is AXIS-ONLY (axis 0/1/2 + normalized offset in parent bounds).
/// It cannot express an oriented normal. The single oriented-plane type in the
/// engine is SplitPlane (see nosp/spatial/MeshSplitter.hpp), constructed via
/// SplitPlane::Oriented(n, d).
struct SpatialSplit {
    int axis = 0;       ///< 0: X (YZ plane), 1: Y (XZ plane), 2: Z (XY plane)
    float offset = 0.5f; ///< Normalized position within parent bounds [0.0, 1.0]

    [[nodiscard]] constexpr Vector3 GetNormal() const noexcept {
        switch (axis) {
            case 0: return { 1.0f, 0.0f, 0.0f };
            case 1: return { 0.0f, 1.0f, 0.0f };
            case 2: return { 0.0f, 0.0f, 1.0f };
            default: return { 1.0f, 0.0f, 0.0f };
        }
    }
};

/// Binary POD record representing an orbital camera viewpoint.
///
/// rotW/rotX/rotY/rotZ are a scalar-first unit quaternion whose MEANING depends
/// on the dataset's provenance `pose_quat_convention` (R5,
/// orbit-generator-reconciliation stage 2): "direction_yaw_pitch" (every v1/v2
/// dataset; view direction only, no roll) or "basis" (camera->world, local
/// (+X, +Y, -Z) -> (right, trueUp, forward), w >= 0, carries roll). Both are
/// produced only by include/nosp/camera/CameraQuaternion.hpp; for roll-free
/// look-at poses they are related by the measured constant transform
/// q_basis = [Ry(-90) Rx(180)] q_legacy [Rx(180)]^-1 (test_camera_quaternion).
#pragma pack(push, 1)
struct CameraPoseRecord {
    float posX, posY, posZ;
    float rotW, rotX, rotY, rotZ;
    float fov;
    uint32_t viewpointId;
};
#pragma pack(pop)

static_assert(sizeof(CameraPoseRecord) == 36, "CameraPoseRecord must be exactly 36 bytes for binary dataset compatibility.");

/// Version of the CameraPoseRecord layout above (36 bytes, packed, host
/// little-endian). Bump it on any layout change; datasets carry their own
/// schema version (DatasetSchema.hpp), this one names the pose record alone.
inline constexpr std::uint32_t kCameraPoseRecordVersion = 1;

/// The normalized split-offset domain the collector, evaluator and datasets use
/// today (core-type-freeze): t in [0, 1] in kSplitOffsetSteps equal steps, so
/// kSplitOffsetSteps + 1 offsets per axis. The spec-contract question
/// (`split-offset-range`: [0.1, 0.9] vs [0, 1], step 0.02 vs 0.05) is still the
/// owner's; these constants record what the code implements.
inline constexpr float kSplitOffsetMin = 0.0f;
inline constexpr float kSplitOffsetMax = 1.0f;
inline constexpr std::uint32_t kSplitOffsetSteps = 50;
inline constexpr std::uint32_t kSplitOffsetCount = kSplitOffsetSteps + 1;

} // namespace nosp
