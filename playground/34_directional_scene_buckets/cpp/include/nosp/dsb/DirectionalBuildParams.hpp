#pragma once
// Directional Scene Buckets (idea 34), Stage 1 Item 4: model output contract, frozen v1.
#include "nosp/Core.hpp"
#include "nosp/spatial/MeshSplitter.hpp"

#include <array>
#include <cstdint>

namespace nosp::dsb {

enum class RootMode : std::uint8_t { Sah = 0, ForceX = 1, ForceY = 2, ForceZ = 3 };

inline constexpr std::array<float, 5>         kAlphaSteps{0.0f, 0.25f, 0.5f, 0.75f, 1.0f};
inline constexpr std::array<std::uint16_t, 3> kLeafSteps{2, 4, 8};
inline constexpr std::uint32_t kRootTSteps = 19;            // t = 0.1 + 0.8 * s / 18
inline constexpr std::uint32_t kCandidateSpace = (1 + 3 * kRootTSteps) * 5 * 3;   // 870 ids; ~72 are searched
inline constexpr std::uint32_t kDescriptorV1Dims = 35;      // SceneDescriptor.hpp pins the layout
static_assert(kCandidateSpace == (1 + 3 * kRootTSteps) * 5 * 3, "candidate space formula");
static_assert(kCandidateSpace == 870, "frozen v1 candidate space");

struct DirectionalBuildParams {
    RootMode rootMode = RootMode::Sah;
    float rootT = 0.5f;            // [0.1, 0.9], read only when rootMode != Sah
    std::uint8_t alphaIdx = 0;     // into kAlphaSteps
    std::uint8_t leafIdx = 1;      // into kLeafSteps (leaf 4 = baseline)
};

/// Axis-aligned root plane for a forced mode (SplitPlane::AxisAligned). For Sah the result is
/// a default (unused) plane; callers must check rootMode first.
[[nodiscard]] spatial::SplitPlane RootPlane(const DirectionalBuildParams&, const BoundingBox& sceneBounds) noexcept;
/// Stable id in the cost vector; {Sah,-,0,1} is the baseline id.
[[nodiscard]] std::uint32_t CandidateIndex(const DirectionalBuildParams&) noexcept;
[[nodiscard]] DirectionalBuildParams FromCandidateIndex(std::uint32_t) noexcept;

} // namespace nosp::dsb
