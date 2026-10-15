#pragma once

// Placement of hostile boxes in the stamped spatial indices
// (runtime-latency-zero-alloc-bridge `robust-frustum-coherency`, degenerate
// half). A box with a NaN or infinite coordinate cannot be placed: NaN poisons
// node bounds, centroids and cell keys, and an infinite extent makes the
// uniform grid's world size invalid (sparse_spatial_hash throws). Measured on
// 2026-10-15 before this file existed: one NaN coordinate broke set parity on
// 14-128 of 128 frusta across grid/octree/BVH, and one infinite extent made
// UniformGridIndex::Build throw out of a noexcept-documented contract.
//
// The rule every stamped backend follows: build the STRUCTURE from the
// sanitized copy below (each unplaceable box replaced by a zero-size box at
// the centre of the placeable ones), keep the REAL boxes for the exact test,
// and exact-test the listed unplaceable ids on every query. Visibility is
// therefore decided by Frustum::Intersects on the real box alone -- the same
// call the oracle makes -- whatever the structure did with the placeholder.

#include "nosp/Core.hpp"

#include <cmath>
#include <cstddef>
#include <span>
#include <vector>

namespace nosp::spatial::detail {

/// True when every coordinate of \p b is finite (inverted boxes are placeable:
/// they are finite, and the p-vertex test already handles them).
[[nodiscard]] inline bool IsPlaceable(const BoundingBox& b) noexcept {
    return std::isfinite(b.min.x) && std::isfinite(b.min.y) && std::isfinite(b.min.z) &&
           std::isfinite(b.max.x) && std::isfinite(b.max.y) && std::isfinite(b.max.z);
}

/// Copy \p boxes into \p placed with every unplaceable box replaced by a
/// zero-size box at the centre of the placeable boxes' bounds (the origin when
/// there are none), and list the replaced ids in \p unplaced (ascending).
/// Allocates; called from Build/Update only.
inline void SanitizeForPlacement(std::span<const BoundingBox> boxes,
                                 std::vector<BoundingBox>& placed,
                                 std::vector<std::size_t>& unplaced) {
    placed.assign(boxes.begin(), boxes.end());
    unplaced.clear();
    bool any = false;
    const float big = 3.0e38f;
    BoundingBox bounds{ { big, big, big }, { -big, -big, -big } };
    for (std::size_t i = 0; i < boxes.size(); ++i) {
        const BoundingBox& b = boxes[i];
        if (!IsPlaceable(b)) {
            unplaced.push_back(i);
            continue;
        }
        any = true;
        bounds.min.x = std::fmin(bounds.min.x, std::fmin(b.min.x, b.max.x));
        bounds.min.y = std::fmin(bounds.min.y, std::fmin(b.min.y, b.max.y));
        bounds.min.z = std::fmin(bounds.min.z, std::fmin(b.min.z, b.max.z));
        bounds.max.x = std::fmax(bounds.max.x, std::fmax(b.min.x, b.max.x));
        bounds.max.y = std::fmax(bounds.max.y, std::fmax(b.min.y, b.max.y));
        bounds.max.z = std::fmax(bounds.max.z, std::fmax(b.min.z, b.max.z));
    }
    const Vector3 centre = any ? Vector3{ 0.5f * (bounds.min.x + bounds.max.x),
                                          0.5f * (bounds.min.y + bounds.max.y),
                                          0.5f * (bounds.min.z + bounds.max.z) }
                               : Vector3{ 0.0f, 0.0f, 0.0f };
    for (const std::size_t id : unplaced) placed[id] = BoundingBox{ centre, centre };
}

} // namespace nosp::spatial::detail
