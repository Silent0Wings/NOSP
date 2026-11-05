#pragma once
// Per-Instance View Bucket (idea 37), Stage 1 Item 5: the selection policies and group-by-variant.
// All 12 trees stay resident, so a swap is one byte write. Frame paths allocate nothing.
#include "nosp/Core.hpp"
#include "nosp/pivb/InstanceRef.hpp"
#include "nosp/pivb/ViewAxes.hpp"

#include <array>
#include <cstddef>
#include <cstdint>
#include <span>
#include <vector>

namespace nosp::pivb {

enum class SelectPolicy : std::uint8_t { Hysteresis, KeepCone, Nearest, BestSingle, RandomFixed };

struct SelectorConfig {
    float hysteresisDot = 0.03f;   // about 1.6 degrees past the boundary between adjacent cells
};

struct SelectTelemetry {
    std::uint64_t flips = 0;       // an assigned instance changed variant
    std::uint64_t assigned = 0;    // an unassigned instance got its first variant
    std::uint64_t evaluated = 0;   // instances visited
};

/// Normal closest to v; ties take the lowest id.
[[nodiscard]] std::uint8_t NearestVariant(const ViewAxes& axes, Vector3 v) noexcept;

/// One selection step for every instance, against the instance's own bucket:
///   Hysteresis   switch to k* only if dot(v, n_k*) - dot(v, n_active) > hysteresisDot
///   KeepCone     stay while dot(v, n_active) >= cosKeep[active], otherwise take k*
///   Nearest      always k*
///   BestSingle   always bestSingleVariant
///   RandomFixed  no change (AssignRandomFixed set the variant at scene start)
/// An unassigned instance always takes k*. A camera at the mesh centre keeps its variant (0 if unassigned).
void SelectVariants(SelectPolicy policy, Vector3 cameraPos, const SelectorConfig& cfg, std::span<InstanceRef> instances,
                    SelectTelemetry& telemetry) noexcept;

/// Selection state back to "unassigned" (once per scripted path).
void ResetSelection(std::span<InstanceRef> instances) noexcept;

/// C2: one variant per instance from raw mt19937_64 words, so the angle link is gone and the instance mix stays.
void AssignRandomFixed(std::span<InstanceRef> instances, std::uint64_t seed) noexcept;

struct VariantGroups {
    std::vector<std::uint32_t> order;                     // instance ids, stable within a variant
    std::array<std::uint32_t, kVariantCount + 1> offsets{};
    std::uint32_t nonEmpty = 0;                           // bounds the draw groups of a mesh at 12

    void Reserve(std::size_t instanceCount) { order.reserve(instanceCount); }
};

/// Stable counting sort of the assigned instances. `Reserve` first: this call then allocates nothing.
void GroupByVariant(std::span<const InstanceRef> instances, VariantGroups& groups) noexcept;

} // namespace nosp::pivb
