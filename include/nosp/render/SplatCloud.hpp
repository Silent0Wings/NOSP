#pragma once

// Gaussian splat storage and the deterministic mesh -> splat builder
// (backlog entry `gaussian-splat-view-culling`, plan
// .ignore/implementation/plan_gaussian_splat_view_culling.md Stage 1 Item 1,
// Stage 2 Item 1).
//
// WHY THIS EXISTS. NOSP-GS asks whether a camera pose predicts a view-aligned
// depth cutoff beyond which splats no longer change the image. That needs a
// splat scene whose geometry we control: the bunny's surface, covered by thin,
// opaque, surface-aligned Gaussians. No real 3DGS capture is in the repository
// (Stage 4 loads one through SplatPly.hpp once the user supplies it).
//
// Structure of arrays, sized once by the builder; nothing here runs per frame.

#include "nosp/Core.hpp"
#include "nosp/render/MeshAsset.hpp" // MeshData

#include <array>
#include <cstddef>
#include <cstdint>
#include <vector>

namespace nosp::render {

/// Number of floats per splat in `SplatCloud::cov3` (upper triangle of the
/// symmetric 3x3 covariance, order xx, xy, xz, yy, yz, zz).
inline constexpr std::size_t kSplatCovFloats = 6;

/// Extent of a splat in standard deviations. The tile rectangle, the 3-sigma
/// AABB, the depth-cutoff test and the viewer quad all use this one value.
inline constexpr float kSplatSigmaExtent = 3.0f;

/// N anisotropic Gaussians, structure of arrays. Every vector has `Size()`
/// entries (`cov3` has `kSplatCovFloats * Size()`).
struct SplatCloud {
    std::vector<Vector3>    mean;     ///< World-space centre
    std::vector<Vector3>    scale;    ///< Per-axis sigma in world units (already exp-activated)
    std::vector<Quaternion> rotation; ///< Unit quaternion, raylib (x, y, z, w) layout
    std::vector<float>      opacity;  ///< [0, 1], already sigmoid-activated
    std::vector<Vector3>    rgb;      ///< SH degree 0 colour, linear [0, 1]
    std::vector<float>      cov3;     ///< Sigma = R S S^T R^T, upper triangle (see kSplatCovFloats)
    BoundingBox             bounds{}; ///< Union of the 3-sigma AABBs; zeroed when empty

    [[nodiscard]] std::size_t Size() const noexcept { return mean.size(); }

    /// Resize every array to \p n (new entries value-initialised). Offline only.
    void Resize(std::size_t n);
};

/// Mesh -> splat builder parameters. Defaults give thin opaque surface discs.
struct MeshSplatParams {
    /// Splats per unit of surface area. Triangle t receives
    /// max(1, round(area_t * splatsPerUnitArea)) splats.
    float splatsPerUnitArea = 0.0f;
    float normalSigmaFrac = 0.01f;   ///< sigma_n = normalSigmaFrac * R (R = mesh bounding radius)
    float tangentSigmaScale = 0.5f;  ///< sigma_t = tangentSigmaScale * sqrt(area_t / k_t)
    float opacity = 0.95f;
    std::uint64_t seed = 0x5EED;     ///< Seeds the barycentric sampling (PCG32)
};

/// Total surface area of \p mesh (sum of triangle areas).
[[nodiscard]] double MeshSurfaceArea(const MeshData& mesh) noexcept;

/// Density that gives approximately \p targetCount splats on \p mesh (at least
/// one per triangle still applies, so very small targets give one per triangle).
[[nodiscard]] float DensityForSplatCount(const MeshData& mesh, std::size_t targetCount);

/// Build splats on the surface of \p mesh. Deterministic: identical inputs give
/// a bit-identical cloud (HashSplatCloud equal). For each triangle, in order:
/// k_t splats at seeded barycentric points; rotation from the orthonormal frame
/// (tangent = longest edge direction, normal = face normal, bitangent =
/// normal x tangent); scale = (sigma_t, sigma_t, sigma_n) along (tangent,
/// bitangent, normal); colour = Lambert shade of the face normal under the fixed
/// light kSplatLightDir (abs of the cosine, so winding does not matter);
/// covariances and bounds are computed before returning.
/// Degenerate (zero-area) triangles are skipped. An empty mesh or a
/// non-positive density yields an empty cloud.
[[nodiscard]] SplatCloud BuildSplatsFromMesh(const MeshData& mesh, const MeshSplatParams& p);

/// Fixed world light used for the Lambert colour (normalised in the builder).
inline constexpr Vector3 kSplatLightDir{ 0.4f, 0.8f, 0.45f };

/// Fill `cov3` from `scale` and `rotation` (Sigma = R S S^T R^T, R from the
/// normalised quaternion) and recompute `bounds`. Resizes `cov3` if needed.
void ComputeCovariances(SplatCloud& cloud);

/// Recompute `cloud.bounds` as the union of SplatAabb for every splat.
void ComputeSplatBounds(SplatCloud& cloud) noexcept;

/// Full symmetric 3x3 covariance of splat \p i, row-major. Requires cov3.
[[nodiscard]] std::array<float, 9> SplatCovariance(const SplatCloud& cloud, std::size_t i) noexcept;

/// Axis-aligned 3-sigma box of splat \p i: centre mean, half-extent
/// kSplatSigmaExtent * sqrt(Sigma_kk) per axis. Requires cov3. This is the box
/// fed to the frustum test (and to BruteForceIndex in the parity test).
[[nodiscard]] BoundingBox SplatAabb(const SplatCloud& cloud, std::size_t i) noexcept;

/// Nearest view depth of splat \p i's 3-sigma extent along unit \p viewDir,
/// measured from \p camPos: dot(mean - camPos, v) - 3 * sqrt(v^T Sigma v).
/// A splat is beyond a depth cutoff z only when SplatViewZNear(...) > z, so a
/// Gaussian is never sliced (plan section 2 rule 5).
[[nodiscard]] float SplatViewZNear(const SplatCloud& cloud, std::size_t i,
                                   Vector3 camPos, Vector3 viewDir) noexcept;

/// FNV-1a 64 over the raw bytes of every array in a fixed order (mean, scale,
/// rotation, opacity, rgb, cov3). The determinism test compares these.
[[nodiscard]] std::uint64_t HashSplatCloud(const SplatCloud& cloud) noexcept;

} // namespace nosp::render
