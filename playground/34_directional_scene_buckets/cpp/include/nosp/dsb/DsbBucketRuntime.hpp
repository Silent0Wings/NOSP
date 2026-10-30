#pragma once
// Directional Scene Buckets (idea 34), Stage 1 Item 9a: six directional trees + static tree, index-swap switching.
#include "nosp/Core.hpp"
#include "nosp/dsb/FaceWorkload.hpp"
#include "nosp/spatial/TraversalKernel.hpp"

#include <array>
#include <cstddef>
#include <cstdint>

namespace nosp::dsb {

struct DsbRuntimeConfig {
    std::uint32_t hysteresisFrames = 3;
    float marginFlip = 1.0f / 32.0f;
};

struct DsbRuntimeTelemetry {
    std::uint64_t frames = 0, flips = 0, heldFrames = 0, marginFlips = 0;
};

class DsbBucketRuntime {
public:
    DsbBucketRuntime(std::array<spatial::FlatBVH, kFaceCount>&& trees, spatial::FlatBVH&& staticTree,
                     Vector3 centre, DsbRuntimeConfig cfg = {});
    [[nodiscard]] const spatial::FlatBVH& Update(const Camera3D& cam) noexcept;   // zero alloc
    [[nodiscard]] std::uint8_t ActiveFace() const noexcept;
    [[nodiscard]] const spatial::FlatBVH& Tree(std::uint8_t face) const noexcept;
    [[nodiscard]] const spatial::FlatBVH& StaticTree() const noexcept;
    [[nodiscard]] std::size_t MemoryBytes() const noexcept;                       // 7 trees
    void ResetRuntimeState() noexcept;
    [[nodiscard]] const DsbRuntimeTelemetry& Telemetry() const noexcept;

private:
    // Private state is an implementation detail of the runtime lane and may be adjusted there.
    std::array<spatial::FlatBVH, kFaceCount> trees_;
    spatial::FlatBVH static_;
    Vector3 centre_{};
    DsbRuntimeConfig cfg_{};
    DsbRuntimeTelemetry telemetry_{};
    std::uint8_t active_ = 0;
    std::uint8_t candidate_ = 0;
    std::uint32_t candidateRun_ = 0;
    bool primed_ = false;
};

} // namespace nosp::dsb
