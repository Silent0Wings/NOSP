// k-means Bucket Gate (idea 35), Stage 2 Item 7: serves the static tree for T0 faces.
// Hysteresis, margin flip and telemetry are idea 34's DsbBucketRuntime, delegated to unchanged.
#include "nosp/kbg/KbgBucketRuntime.hpp"

#include <utility>

namespace nosp::kbg {

KbgBucketRuntime::KbgBucketRuntime(std::array<spatial::FlatBVH, dsb::kFaceCount>&& trees,
                                   std::array<bool, dsb::kFaceCount> usesStatic, spatial::FlatBVH&& staticTree,
                                   Vector3 centre, dsb::DsbRuntimeConfig cfg)
    : inner_(std::move(trees), std::move(staticTree), centre, cfg), usesStatic_(usesStatic) {}

const spatial::FlatBVH& KbgBucketRuntime::Update(const Camera3D& cam) noexcept {
    const spatial::FlatBVH& t = inner_.Update(cam);
    return usesStatic_[inner_.ActiveFace()] ? inner_.StaticTree() : t;
}

const spatial::FlatBVH& KbgBucketRuntime::ServedTree(std::uint8_t face) const noexcept {
    const std::uint8_t f = (static_cast<std::uint32_t>(face) < dsb::kFaceCount) ? face : std::uint8_t{0};
    return usesStatic_[f] ? inner_.StaticTree() : inner_.Tree(f);
}

const spatial::FlatBVH& KbgBucketRuntime::StaticTree() const noexcept { return inner_.StaticTree(); }

bool KbgBucketRuntime::UsesStatic(std::uint8_t face) const noexcept {
    const std::uint8_t f = (static_cast<std::uint32_t>(face) < dsb::kFaceCount) ? face : std::uint8_t{0};
    return usesStatic_[f];
}

std::uint8_t KbgBucketRuntime::ActiveFace() const noexcept { return inner_.ActiveFace(); }

std::size_t KbgBucketRuntime::MemoryBytes() const noexcept { return inner_.MemoryBytes(); }

void KbgBucketRuntime::ResetRuntimeState() noexcept { inner_.ResetRuntimeState(); }

const dsb::DsbRuntimeTelemetry& KbgBucketRuntime::Telemetry() const noexcept { return inner_.Telemetry(); }

} // namespace nosp::kbg
