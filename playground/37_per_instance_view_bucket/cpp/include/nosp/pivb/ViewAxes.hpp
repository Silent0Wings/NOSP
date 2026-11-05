#pragma once
// Per-Instance View Bucket (idea 37), Stage 1 Item 2: the 12 viewpoints of a bucket.
// The face normals of a regular dodecahedron are the vertices of its dual, the icosahedron, so
// IcosphereFullSphere(0) is exactly this set. IcosphereHemisphere(0) would return 9 directions.
#include "nosp/Core.hpp"
#include "nosp/math/Icosphere.hpp"

#include <array>
#include <cstddef>
#include <cstdint>

namespace nosp::pivb {

inline constexpr std::uint32_t kVariantCount = 12;
inline constexpr std::uint8_t kUnassigned = 255;

// Geometry of the 12 normals, pinned by test_view_axes.
inline constexpr double kAdjacentNormalDeg = 63.4349488;   // between neighbouring normals
inline constexpr double kCellEdgeDeg = 37.3773681;         // farthest direction from any normal (a cell vertex)

struct ViewAxes {
    std::array<Vector3, kVariantCount> normals{};
};

/// IcosphereFullSphere(0), canonical order: variant k is built for normals[k].
[[nodiscard]] inline ViewAxes MakeDodecahedronAxes() {
    const auto v = math::IcosphereFullSphere(0);
    ViewAxes a;
    for (std::size_t k = 0; k < kVariantCount && k < v.size(); ++k) a.normals[k] = v[k];
    return a;
}

/// Index of the normal opposite to `k` (the 12 normals form 6 antipodal pairs).
[[nodiscard]] inline std::uint8_t AntipodeOf(const ViewAxes& a, std::uint32_t k) noexcept {
    std::uint8_t best = 0;
    float lowest = 2.0f;
    for (std::uint32_t j = 0; j < kVariantCount; ++j) {
        const float d = Vector3DotProduct(a.normals[k], a.normals[j]);
        if (d < lowest) { lowest = d; best = static_cast<std::uint8_t>(j); }
    }
    return best;
}

} // namespace nosp::pivb
