#pragma once
// Per-Instance View Bucket (idea 37), Stage 2 Item 1: rays and frusta for one local viewpoint.
// A view workload reuses idea 34's FaceWorkload struct with face = 0, because ScoreFace never reads `face`.
#include "nosp/Core.hpp"
#include "nosp/dsb/FaceWorkload.hpp"

#include <array>
#include <cstdint>
#include <string>
#include <vector>

namespace nosp::pivb {

[[nodiscard]] Vector3 BoxCentre(const BoundingBox& b) noexcept;

/// Camera at centre + dir * radius, looking at the centre, with the rig's fovy and pole-safe up.
[[nodiscard]] Camera3D MakeLookAtCamera(Vector3 centre, Vector3 dir, float radius) noexcept;

/// One pose per shell at distance AutoRadius(bounds) * radiusScale[i] along `dir`: gridM * gridM rays and one
/// MakeCullFrustum frustum each. The far shells stand in for distant instances, whose rays are nearly parallel.
[[nodiscard]] bool BuildViewWorkload(const BoundingBox& bounds, Vector3 dir, std::uint32_t gridM,
                                     const std::array<float, 3>& radiusScale, dsb::FaceWorkload& out, std::string& err);

/// `count` relaxed orbit directions around the bounds (OrbitRig::Generate), as unit vectors.
[[nodiscard]] bool MakeOrbitDirections(const BoundingBox& bounds, std::uint32_t count, std::uint32_t relaxSteps,
                                       std::uint64_t seed, std::vector<Vector3>& out, std::string& err);

} // namespace nosp::pivb
