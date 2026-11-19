#pragma once
// Directional Scene Buckets (idea 34), Stage 1 Item 5: forced root + path-weighted children.
#include "nosp/Core.hpp"
#include "nosp/dsb/DirectionalBuildParams.hpp"
#include "nosp/spatial/PathWeightedBuilder.hpp"
#include "nosp/spatial/SplitConstrainedBuilder.hpp"

#include <cstdint>
#include <span>
#include <string>

namespace nosp::dsb {

struct DirectionalBuildStats {
    bool forcedRootRefused = false;
    std::uint32_t leftTris = 0, rightTris = 0;
    spatial::PathBuildStats left{}, right{};
};

class DirectionalTreeBuilder {
public:
    /// faceRays are raylib `Ray` (the engine has no spatial::Ray).
    [[nodiscard]] static bool Build(std::span<const spatial::Triangle> tris, std::span<const Ray> faceRays,
                                    const DirectionalBuildParams& p, const spatial::BuildConfig& base,
                                    spatial::BuildArena& arena, spatial::FlatBVH& out, std::string& err,
                                    DirectionalBuildStats* stats = nullptr);
};

} // namespace nosp::dsb
