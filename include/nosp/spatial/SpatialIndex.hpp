#pragma once

#include "nosp/Core.hpp"
#include <span>
#include <vector>

namespace nosp::spatial {

struct FrustumPlane {
    Vector3 normal;
    float distance;

    [[nodiscard]] constexpr float SignedDistance(Vector3 point) const noexcept {
        return (normal.x * point.x + normal.y * point.y + normal.z * point.z) + distance;
    }
};

struct Frustum {
    FrustumPlane planes[6]; // Left, Right, Bottom, Top, Near, Far

    [[nodiscard]] bool Intersects(const BoundingBox& box) const noexcept {
        for (const auto& plane : planes) {
            // Compute positive vertex (p-vertex) in direction of plane normal
            Vector3 p = {
                (plane.normal.x >= 0.0f) ? box.max.x : box.min.x,
                (plane.normal.y >= 0.0f) ? box.max.y : box.min.y,
                (plane.normal.z >= 0.0f) ? box.max.z : box.min.z
            };

            if (plane.SignedDistance(p) < 0.0f) {
                return false; // Entirely outside this plane
            }
        }
        return true;
    }
};

class SpatialIndex {
public:
    virtual ~SpatialIndex() = default;

    /// Build spatial acceleration structure over input bounding boxes
    virtual void Build(std::span<const BoundingBox> objects) = 0;

    /// Update bounding box of dynamic object
    virtual void Update(std::size_t id, const BoundingBox& bounds) = 0;

    /// Query visible object indices intersecting camera viewing frustum
    virtual void Query(const Frustum& frustum, std::vector<std::size_t>& visibleOutput) const = 0;

    /// Return estimated memory usage in bytes
    [[nodiscard]] virtual std::size_t MemoryUsage() const = 0;

    /// Human-readable backend name
    [[nodiscard]] virtual const char* Name() const noexcept = 0;
};

} // namespace nosp::spatial
