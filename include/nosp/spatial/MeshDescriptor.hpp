#pragma once

// Mesh descriptors: an 8D geometry vector that mirrors
// scripts/geometry_descriptors.py extract_geometry_descriptors(), and a 16-bin
// projected silhouette signature. Together they form the 24D MeshDescriptor.
//
// Everything here is a pure function of the input: no randomness, no global
// state, and the silhouette bins do not depend on triangle order.

#include "nosp/Core.hpp"
#include "nosp/spatial/TraversalKernel.hpp" // Triangle

#include <array>
#include <cstddef>
#include <cstdint>
#include <span>

namespace nosp::spatial {

/// Dimension of the geometry part (matches geometry_descriptors.py DESCRIPTOR_DIM).
inline constexpr std::size_t kGeometryDescriptorDim = 8;

/// Number of projected silhouette directions (Fibonacci sphere).
inline constexpr std::size_t kSilhouetteBins = 16;

/// Full descriptor dimension: geometry followed by silhouette.
inline constexpr std::size_t kMeshDescriptorDim = 24; // 8 + 16

/// Silhouette raster resolution: G x G cells over [-1, 1]^2 per direction.
inline constexpr std::uint32_t kSilhouetteGrid = 64;

/// Fixed-size mesh descriptor. g[0..8) is the geometry part, g[8..24) the silhouette.
struct MeshDescriptor {
    std::array<float, kMeshDescriptorDim> g{};
};

/// 8D geometry descriptor. Parity with scripts/geometry_descriptors.py
/// extract_geometry_descriptors(vertices, triangle_count):
///   [aspect_y, aspect_z, compactness, pca_l1, pca_l2, pca_l3,
///    log_triangles, density_factor].
/// Empty positions yield all zeros. Computed in double, returned as float.
///
/// Input provenance: the Python reference counts every `f` line and keeps every
/// `v` line of the file, whereas this function uses the parsed positions and
/// `triangleCount` (the caller's tris.size()). The two agree on well-formed OBJ
/// files and diverge only on malformed faces or vertices, which the flow's parity
/// stage is expected to catch.
[[nodiscard]] std::array<float, kGeometryDescriptorDim> ComputeGeometryDescriptor(
    std::span<const Vector3> positions, std::size_t triangleCount);

/// 16 projected silhouette-area fractions (covered cells / G^2), sorted DESCENDING.
/// Empty input yields all zeros.
[[nodiscard]] std::array<float, kSilhouetteBins> ComputeSilhouetteSignature(
    std::span<const Triangle> tris);

/// g[0..8) = ComputeGeometryDescriptor(positions, tris.size());
/// g[8..24) = ComputeSilhouetteSignature(tris).
[[nodiscard]] MeshDescriptor ComputeMeshDescriptor(std::span<const Vector3> positions,
                                                   std::span<const Triangle> tris);

/// The 16 Fibonacci projection directions used by ComputeSilhouetteSignature (unit length).
[[nodiscard]] std::array<Vector3, kSilhouetteBins> SilhouetteDirections() noexcept;

} // namespace nosp::spatial
