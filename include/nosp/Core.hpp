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

/// Binary POD record representing an orbital camera viewpoint
#pragma pack(push, 1)
struct CameraPoseRecord {
    float posX, posY, posZ;
    float rotW, rotX, rotY, rotZ;
    float fov;
    uint32_t viewpointId;
};
#pragma pack(pop)

static_assert(sizeof(CameraPoseRecord) == 36, "CameraPoseRecord must be exactly 36 bytes for binary dataset compatibility.");

} // namespace nosp
