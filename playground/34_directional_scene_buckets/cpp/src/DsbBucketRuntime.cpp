// Directional Scene Buckets (idea 34), Stage 2 Item 10: runtime face switching.
// Re-expression of nosp::spatial::BucketPartitionCache::Update (K-frame hysteresis + margin flip):
// the one-cell rule becomes "dominant component exceeds the runner-up by more than marginFlip * dominant".
#include "nosp/dsb/DsbBucketRuntime.hpp"

#include <cmath>
#include <utility>

namespace nosp::dsb {

namespace {

struct FaceMargin {
    std::uint8_t face = 0;
    bool decisive = false;   // dominant exceeds runner-up by > marginFlip * dominant
};

// NOTE: local twin of dsb::FaceOf (FaceWorkload.hpp, owned by the FaceWorkload lane) so this TU does not
// depend on that lane's object. Convention is identical: dominant axis of (pos - centre), ties -> lower axis,
// id = 2*axis + (negative ? 1 : 0). The margin is computed in the same pass.
inline FaceMargin ClassifyFace(Vector3 pos, Vector3 centre, float marginFlip) noexcept {
    const float d[3] = {pos.x - centre.x, pos.y - centre.y, pos.z - centre.z};
    const float a[3] = {std::fabs(d[0]), std::fabs(d[1]), std::fabs(d[2])};
    int axis = 0;
    if (a[1] > a[axis]) axis = 1;
    if (a[2] > a[axis]) axis = 2;   // strict '>' : ties keep the lower axis
    float runner = 0.0f;
    for (int i = 0; i < 3; ++i) {
        if (i != axis && a[i] > runner) runner = a[i];
    }
    FaceMargin r;
    r.face = static_cast<std::uint8_t>(2 * axis + (d[axis] < 0.0f ? 1 : 0));
    r.decisive = (a[axis] - runner) > marginFlip * a[axis];
    return r;
}

std::size_t TreeBytes(const spatial::FlatBVH& t) noexcept {
    return t.nodes.size() * sizeof(spatial::BvhNode) + t.primIndices.size() * sizeof(std::uint32_t);
}

} // namespace

DsbBucketRuntime::DsbBucketRuntime(std::array<spatial::FlatBVH, kFaceCount>&& trees, spatial::FlatBVH&& staticTree,
                                   Vector3 centre, DsbRuntimeConfig cfg)
    : trees_(std::move(trees)), static_(std::move(staticTree)), centre_(centre), cfg_(cfg) {}

const spatial::FlatBVH& DsbBucketRuntime::Update(const Camera3D& cam) noexcept {
    ++telemetry_.frames;
    const FaceMargin c = ClassifyFace(cam.position, centre_, cfg_.marginFlip);

    if (!primed_) {   // first frame primes the active face, not a flip
        primed_ = true;
        active_ = candidate_ = c.face;
        candidateRun_ = 0;
        return trees_[active_];
    }
    if (c.face == active_) {
        candidate_ = c.face;
        candidateRun_ = 0;
        return trees_[active_];
    }
    if (c.face != candidate_) {
        candidate_ = c.face;
        candidateRun_ = 0;
    }
    ++candidateRun_;

    const std::uint32_t required = cfg_.hysteresisFrames == 0 ? 1u : cfg_.hysteresisFrames;
    if (candidateRun_ >= required || c.decisive) {
        active_ = c.face;
        ++telemetry_.flips;
        if (c.decisive && candidateRun_ < required) ++telemetry_.marginFlips;
        candidateRun_ = 0;
    } else {
        ++telemetry_.heldFrames;
    }
    return trees_[active_];
}

std::uint8_t DsbBucketRuntime::ActiveFace() const noexcept { return active_; }

const spatial::FlatBVH& DsbBucketRuntime::Tree(std::uint8_t face) const noexcept {
    return trees_[face < kFaceCount ? face : 0];
}

const spatial::FlatBVH& DsbBucketRuntime::StaticTree() const noexcept { return static_; }

std::size_t DsbBucketRuntime::MemoryBytes() const noexcept {
    std::size_t bytes = TreeBytes(static_);
    for (const spatial::FlatBVH& t : trees_) bytes += TreeBytes(t);
    return bytes;
}

void DsbBucketRuntime::ResetRuntimeState() noexcept {
    active_ = 0;
    candidate_ = 0;
    candidateRun_ = 0;
    primed_ = false;
    telemetry_ = DsbRuntimeTelemetry{};
}

const DsbRuntimeTelemetry& DsbBucketRuntime::Telemetry() const noexcept { return telemetry_; }

} // namespace nosp::dsb
