#pragma once

// Idea 155 (pooled mask against the whole mesh): the CPU-only pieces. The pooled region masks with their centres and the
// lookup are idea 122's (x122_pool.hpp, copied and renamed; the tree walk, the distance rule and the thread hand-off are
// dropped: no network runs here). Added: the per-group normal cone and bounding sphere, the frustum planes and the cull test
// that the GPU cull arm's compute shader repeats (the CPU version is the reference of the self-checks).
// Plan: .ignore/implementation/plan_pooled_mask_vs_whole_mesh.md, sections 3 and 4.
//
// Masks are one byte per group, 1 = draw the group. Groups are idea 79's groups. Nothing here touches GL.
// Every function that runs per frame allocates nothing.

#include "nosp/Core.hpp"

#include <array>
#include <cstddef>
#include <cstdint>
#include <span>
#include <string>
#include <string_view>
#include <vector>

namespace nosp::x155 {

/// The pooled region masks: P rows of G bytes (1 = draw the group) and P centres with a region radius each.
struct RegionPool {
    std::size_t centres = 0;
    std::size_t groups = 0;
    std::vector<std::uint8_t> masks;  ///< P x G, row-major
    std::vector<float> centre;        ///< P x 4: x, y, z, radius
};

/// Parses the pool files: \p maskBytes (P x G bytes, each 0 or 1) and \p centreBytes (P x 4 float32, little endian). P is
/// the centre count; the mask image must hold exactly P x G bytes. False with \p err on a mismatch or a bad value.
[[nodiscard]] bool ParsePool(std::string_view maskBytes, std::string_view centreBytes, std::size_t groupCount,
                             RegionPool& out, std::string& err);

/// Bytes of the pool held on the CPU: masks plus centres.
[[nodiscard]] std::uint64_t PoolBytes(const RegionPool& pool) noexcept;

/// The pooled region for a camera (idea 122's one rule): the nearest centre whose region ball contains the camera (squared
/// distance <= radius squared); otherwise the single nearest centre of all (lowest index on a tie). \p contains is set to
/// whether a ball contained the camera. Returns the region index. One pass over the centres, no allocation.
[[nodiscard]] std::int32_t PoolLookup(const RegionPool& pool, Vector3 camera, bool& contains) noexcept;

/// Sets keep[g] = 1 for every group with removable[g] == 0: a group that may not be removed is always drawn.
void ForceNonRemovable(std::span<const std::uint8_t> removable, std::span<std::uint8_t> keep) noexcept;

/// Number of groups with value 1 in \p mask.
[[nodiscard]] std::size_t CountKept(std::span<const std::uint8_t> mask) noexcept;

/// One group's bounding sphere and normal cone. cutoff is sin(theta) for the cone half-angle theta (the largest angle
/// between the axis and a triangle normal), or kNeverCull when the group has no usable cone.
struct GroupCone {
    Vector3 centre{};
    float radius = 0.0f;
    Vector3 axis{};
    float cutoff = 2.0f;
};

inline constexpr float kNeverCull = 2.0f;     ///< a cutoff no direction reaches: the cone test never removes the group
inline constexpr float kCullMargin = 1.0e-4f; ///< relative slack of the tests, so GPU and CPU rounding never drop a visible group

/// The cone and sphere of one group: \p tris are its triangles (9 floats each: v0, v1, v2). Degenerate triangles (zero area)
/// are ignored for the cone (they are never rasterised) but count for the sphere. A group whose normals span more than
/// about 84 degrees from their mean (or with no usable normal) gets kNeverCull.
[[nodiscard]] GroupCone BuildGroupCone(std::span<const float> tris) noexcept;

/// True when every triangle of the group is back-facing for \p eye, by the cone test (conservative: never true for a group
/// with a front-facing triangle): dot(centre - eye, axis) >= cutoff * d + radius, with d = |centre - eye|, plus the margin.
[[nodiscard]] bool ConeBackFacing(const GroupCone& g, Vector3 eye) noexcept;

/// Six frustum planes (a, b, c, d), normalised, pointing inwards: a point p is inside when a*p.x + b*p.y + c*p.z + d >= 0 for
/// all six. \p rows is the view-projection matrix as 4 rows of 4 (row-major, clip = M * p). Order: left, right, bottom,
/// top, near, far.
void FrustumPlanes(const std::array<float, 16>& rows, std::array<float, 24>& planes) noexcept;

/// True when the group's sphere lies wholly outside one of the six planes (with the margin).
[[nodiscard]] bool SphereOutside(const GroupCone& g, const std::array<float, 24>& planes) noexcept;

/// The cull decision of the GPU cull arm, on the CPU (the reference): outside the frustum, or back-facing by the cone.
[[nodiscard]] bool CullGroup(const GroupCone& g, Vector3 eye, const std::array<float, 24>& planes) noexcept;

/// Hand-computed checks of the pool parser and lookup, the cone (against the exact per-triangle test on a built-in sphere
/// mesh, many eyes) and the frustum planes. Returns 0 when all hold, else the number of failures, each printed to stderr
/// with \p tag.
[[nodiscard]] int PoolSelfCheck(const char* tag);

} // namespace nosp::x155
