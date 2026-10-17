#pragma once
// Scale-aware epsilon policy (scale-aware-epsilons-unwired). Header-only and
// free of raylib so camera, spatial and traversal code can derive their
// tolerances from a scene radius without linking the mesh loader.
// `nosp/render/MeshAsset.hpp` re-exports it; the contract is unchanged.

#include <cmath>

namespace nosp::render {

/// Each ratio is named so the choice is reviewable rather than a literal buried
/// in an expression. All are relative to the bounding-sphere radius, which is
/// what makes them correct for both the bunny (R ~ 0.125) and a unit-scale
/// scene with one set of numbers.
inline constexpr float kNearPlaneRatio = 1.0e-2f;       ///< Camera near plane: 1% of R
inline constexpr float kRayEpsilonRatio = 1.0e-4f;      ///< Self-intersection offset
inline constexpr float kDegenerateBoxRatio = 1.0e-6f;   ///< Thin-box threshold
inline constexpr float kDistanceEpsilonRatio = 1.0e-5f; ///< Distance comparison tolerance

/// Tolerances derived from a mesh's bounding-sphere radius, so a 0.125-radius
/// scan and a unit-scale scene get proportionally correct constants instead of
/// one absolute set that is wrong for at least one of them.
struct ScaleAwareEpsilons {
    float radius = 1.0f;              ///< Radius the epsilons were derived from
    float nearPlane = 0.0f;           ///< Camera near plane
    float rayEpsilon = 0.0f;          ///< Self-intersection / shadow-ray offset
    float degenerateBoxExtent = 0.0f; ///< Boxes thinner than this are degenerate
    float distanceEpsilon = 0.0f;     ///< Distance comparison tolerance
};

/// Derive the epsilons from \p boundingSphereRadius.
/// A radius that is not finite or not positive yields the unit-scale fallback
/// set rather than zeros or NaNs -- a caller that computed a radius from an
/// empty mesh must still get usable tolerances.
[[nodiscard]] inline ScaleAwareEpsilons MakeScaleAwareEpsilons(float boundingSphereRadius) noexcept {
    const float radius =
        (std::isfinite(boundingSphereRadius) && boundingSphereRadius > 0.0f)
            ? boundingSphereRadius
            : 1.0f; // unit-scale fallback: callers always get usable tolerances

    ScaleAwareEpsilons eps{};
    eps.radius = radius;
    eps.nearPlane = radius * kNearPlaneRatio;
    eps.rayEpsilon = radius * kRayEpsilonRatio;
    eps.degenerateBoxExtent = radius * kDegenerateBoxRatio;
    eps.distanceEpsilon = radius * kDistanceEpsilonRatio;
    return eps;
}

} // namespace nosp::render
