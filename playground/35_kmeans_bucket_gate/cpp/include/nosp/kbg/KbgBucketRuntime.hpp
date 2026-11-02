#pragma once
// k-means Bucket Gate (idea 35), Stage 2 Item 7: serves the static tree for T0 faces.
//
// Wraps dsb::DsbBucketRuntime instead of editing or re-implementing it, so hysteresis, margin flip and telemetry are
// exactly idea 34's. T0 faces are given an empty tree (0 bytes in MemoryBytes) and redirected to StaticTree() here.
#include "nosp/Core.hpp"
#include "nosp/dsb/DsbBucketRuntime.hpp"
#include "nosp/dsb/FaceWorkload.hpp"
#include "nosp/spatial/TraversalKernel.hpp"

#include <array>
#include <cstddef>
#include <cstdint>

namespace nosp::kbg {

class KbgBucketRuntime {
public:
    KbgBucketRuntime(std::array<spatial::FlatBVH, dsb::kFaceCount>&& trees, std::array<bool, dsb::kFaceCount> usesStatic,
                     spatial::FlatBVH&& staticTree, Vector3 centre, dsb::DsbRuntimeConfig cfg = {});
    [[nodiscard]] const spatial::FlatBVH& Update(const Camera3D& cam) noexcept;           // zero alloc
    [[nodiscard]] const spatial::FlatBVH& ServedTree(std::uint8_t face) const noexcept;   // static for T0 faces
    [[nodiscard]] const spatial::FlatBVH& StaticTree() const noexcept;
    [[nodiscard]] bool UsesStatic(std::uint8_t face) const noexcept;
    [[nodiscard]] std::uint8_t ActiveFace() const noexcept;
    [[nodiscard]] std::size_t MemoryBytes() const noexcept;                               // static + non-T0 trees only
    void ResetRuntimeState() noexcept;
    [[nodiscard]] const dsb::DsbRuntimeTelemetry& Telemetry() const noexcept;

private:
    dsb::DsbBucketRuntime inner_;
    std::array<bool, dsb::kFaceCount> usesStatic_{};
};

} // namespace nosp::kbg
