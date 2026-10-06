#include "nosp/spatial/NOSPNeuralIndex.hpp"

#include <algorithm>
#include <cmath>
#include <limits>

namespace nosp::spatial {

namespace {

constexpr float kInfinity = std::numeric_limits<float>::infinity();

BoundingBox MakeEmptyBox() noexcept {
    return BoundingBox{
        Vector3{ kInfinity, kInfinity, kInfinity },
        Vector3{ -kInfinity, -kInfinity, -kInfinity }
    };
}

void ExpandBox(BoundingBox& box, const BoundingBox& other) noexcept {
    box.min.x = std::min(box.min.x, other.min.x);
    box.min.y = std::min(box.min.y, other.min.y);
    box.min.z = std::min(box.min.z, other.min.z);

    box.max.x = std::max(box.max.x, other.max.x);
    box.max.y = std::max(box.max.y, other.max.y);
    box.max.z = std::max(box.max.z, other.max.z);
}

float GetBoxMinComponent(const BoundingBox& b, int axis) noexcept {
    switch (axis) {
        case 0: return b.min.x;
        case 1: return b.min.y;
        case 2: return b.min.z;
        default: return b.min.x;
    }
}

float GetBoxMaxComponent(const BoundingBox& b, int axis) noexcept {
    switch (axis) {
        case 0: return b.max.x;
        case 1: return b.max.y;
        case 2: return b.max.z;
        default: return b.max.x;
    }
}

/// Degenerate proxy primitive placed at \p box 's center.
///
/// The frozen partitioner classifies a primitive by its CENTROID, and a
/// degenerate triangle's centroid is its single vertex, so this reuses
/// `PartitionTrianglesViewDepth` verbatim for a box index without a second
/// classification rule to keep in sync: a box lands on the side its center
/// falls, which is exactly `ClassifyViewDepthPoint`'s rule.
///
/// The child boxes the partitioner reports back are therefore only center
/// extents and must NOT be used for culling -- a center-only box would reject
/// primitives that are in fact visible and break oracle parity. Build()/
/// RecomputeViewDepth() recompute tight child boxes from the real boxes.
Triangle MakeCenterProxy(const BoundingBox& box) noexcept {
    const Vector3 c{
        (box.min.x + box.max.x) * 0.5f,
        (box.min.y + box.max.y) * 0.5f,
        (box.min.z + box.max.z) * 0.5f
    };
    return Triangle{ c, c, c };
}

BoundingBox ZeroBox() noexcept {
    return BoundingBox{ Vector3{ 0.0f, 0.0f, 0.0f }, Vector3{ 0.0f, 0.0f, 0.0f } };
}

} // namespace

NOSPNeuralIndex::NOSPNeuralIndex() = default;

NOSPNeuralIndex::NOSPNeuralIndex(const PartitionConfig& /*cfg*/)
    : NOSPNeuralIndex()
{
}

void NOSPNeuralIndex::Build(std::span<const BoundingBox> objects) {
    boxes_.assign(objects.begin(), objects.end());

    sceneBounds_ = MakeEmptyBox();
    for (const auto& box : boxes_) {
        ExpandBox(sceneBounds_, box);
    }
    if (boxes_.empty()) {
        sceneBounds_ = BoundingBox{ {0.0f, 0.0f, 0.0f}, {0.0f, 0.0f, 0.0f} };
    }

    // Pre-allocate scratch structures to guarantee zero heap allocations in hot path
    indicesLeft_.reserve(boxes_.size());
    indicesRight_.reserve(boxes_.size());
    stamps_.assign(boxes_.size(), 0);
    currentStamp_ = 1;

    // View-depth scratch is sized here for the same reason: the mode can be
    // toggled at runtime and Query() must never observe a growable buffer.
    depthProxies_.clear();
    depthProxies_.resize(boxes_.size());
    depthIndices_.resize(boxes_.size());
    for (std::size_t i = 0; i < boxes_.size(); ++i) {
        depthProxies_[i] = MakeCenterProxy(boxes_[i]);
    }

    RecomputeSubVolumes();
    RecomputeViewDepth();
}

void NOSPNeuralIndex::Update(std::size_t id, const BoundingBox& bounds) {
    if (id >= boxes_.size()) {
        return;
    }
    boxes_[id] = bounds;
    depthProxies_[id] = MakeCenterProxy(bounds);

    // Recalculate scene bounds
    sceneBounds_ = MakeEmptyBox();
    for (const auto& b : boxes_) {
        ExpandBox(sceneBounds_, b);
    }

    RecomputeSubVolumes();
    RecomputeViewDepth();
}

void NOSPNeuralIndex::SetSplit(const SpatialSplit& split) {
    split_ = split;
    RecomputeSubVolumes();
    RecomputeViewDepth();
}

void NOSPNeuralIndex::SetView(const Camera3D& camera) {
    // The view-dependent pose feeds both partitions: the axis-aligned one keeps
    // its dominant-axis heuristic, and the view-depth one needs the full pose.
    viewCamera_ = camera;

    // Automatically orient split plane perpendicular to dominant camera viewing axis
    const Vector3 fwd = {
        camera.target.x - camera.position.x,
        camera.target.y - camera.position.y,
        camera.target.z - camera.position.z
    };

    const float ax = std::fabs(fwd.x);
    const float ay = std::fabs(fwd.y);
    const float az = std::fabs(fwd.z);

    int dominantAxis = 0;
    if (ay >= ax && ay >= az) {
        dominantAxis = 1;
    } else if (az >= ax && az >= ay) {
        dominantAxis = 2;
    }

    split_.axis = dominantAxis;
    split_.offset = 0.5f;

    RecomputeSubVolumes();
    RecomputeViewDepth();
}

void NOSPNeuralIndex::SetViewDepthEnabled(bool enabled) {
    if (viewDepthEnabled_ == enabled) {
        return;
    }
    viewDepthEnabled_ = enabled;
    RecomputeViewDepth();
}

void NOSPNeuralIndex::SetViewDepthT(float tDepth) {
    // Clamped on the way in so GetViewDepthT() never reports a value the plane
    // was not actually built from, and so a NaN slider cannot reach DepthAt.
    const float clamped = ClampViewDepthT(tDepth);
    if (viewDepthT_ == clamped) {
        return;
    }
    viewDepthT_ = clamped;
    RecomputeViewDepth();
}

void NOSPNeuralIndex::RecomputeSubVolumes() {
    indicesLeft_.clear();
    indicesRight_.clear();

    if (boxes_.empty()) {
        boundsLeft_ = BoundingBox{ {0.0f, 0.0f, 0.0f}, {0.0f, 0.0f, 0.0f} };
        boundsRight_ = BoundingBox{ {0.0f, 0.0f, 0.0f}, {0.0f, 0.0f, 0.0f} };
        return;
    }

    const int axis = std::clamp(split_.axis, 0, 2);
    const float offset = std::clamp(split_.offset, 0.0f, 1.0f);

    const float minVal = GetBoxMinComponent(sceneBounds_, axis);
    const float maxVal = GetBoxMaxComponent(sceneBounds_, axis);
    const float splitCoord = minVal + offset * (maxVal - minVal);

    boundsLeft_ = MakeEmptyBox();
    boundsRight_ = MakeEmptyBox();

    for (std::size_t i = 0; i < boxes_.size(); ++i) {
        const auto& box = boxes_[i];
        const float bMin = GetBoxMinComponent(box, axis);
        const float bMax = GetBoxMaxComponent(box, axis);

        if (bMin <= splitCoord) {
            indicesLeft_.push_back(i);
            ExpandBox(boundsLeft_, box);
        }
        if (bMax >= splitCoord) {
            indicesRight_.push_back(i);
            ExpandBox(boundsRight_, box);
        }
    }

    if (indicesLeft_.empty()) {
        boundsLeft_ = BoundingBox{ {0.0f, 0.0f, 0.0f}, {0.0f, 0.0f, 0.0f} };
    }
    if (indicesRight_.empty()) {
        boundsRight_ = BoundingBox{ {0.0f, 0.0f, 0.0f}, {0.0f, 0.0f, 0.0f} };
    }
}

void NOSPNeuralIndex::RecomputeViewDepth() {
    viewPartition_ = ViewDepthPartitionResult{};
    boundsNear_ = ZeroBox();
    boundsFar_ = ZeroBox();

    if (!viewDepthEnabled_ || boxes_.empty()) {
        return;
    }

    // An unset camera is Camera3D{} (position == target), which
    // ComputeViewDepthInterval reports as degenerate. That is the safe default:
    // every primitive stays on the NEAR side, no plane is invented, and Query()
    // then tests each object against the frustum on its own -- so the visible
    // set is still exactly the oracle's.
    viewInterval_ = ComputeViewDepthInterval(viewCamera_, sceneBounds_);

    // Identity permutation, then one in-place partition. Nothing is dropped: the
    // union of the NEAR and FAR ranges is always the complete object set, which
    // is what oracle parity rests on.
    for (std::size_t i = 0; i < depthIndices_.size(); ++i) {
        depthIndices_[i] = static_cast<std::uint32_t>(i);
    }
    viewPartition_ = PartitionTrianglesViewDepth(depthProxies_, depthIndices_, viewInterval_, viewDepthT_);
    viewDepthT_ = viewPartition_.tDepth; // effective, post-clamp value

    // Tight child boxes from the REAL object boxes, not from the proxy centers
    // the partitioner sized its own stats against (see MakeCenterProxy). Tightness
    // is what lets Query() reject a whole child with one test and still return the
    // oracle's exact set: a frustum that misses a container box misses every box
    // inside it, because the p-vertex plane test rejects a cube only when all of
    // it lies on the negative side.
    const std::uint32_t nearCount = viewPartition_.stats.leftCount;
    boundsNear_ = MakeEmptyBox();
    boundsFar_ = MakeEmptyBox();
    for (std::size_t i = 0; i < depthIndices_.size(); ++i) {
        const BoundingBox& box = boxes_[depthIndices_[i]];
        if (i < static_cast<std::size_t>(nearCount)) {
            ExpandBox(boundsNear_, box);
        } else {
            ExpandBox(boundsFar_, box);
        }
    }

    if (nearCount == 0) {
        boundsNear_ = ZeroBox();
    }
    if (viewPartition_.stats.rightCount == 0) {
        boundsFar_ = ZeroBox();
    }

    // Publish the effective child boxes so the reported partition describes what
    // Query() actually culls against, not the proxy-center extents.
    viewPartition_.stats.leftBox = boundsNear_;
    viewPartition_.stats.rightBox = boundsFar_;
}

void NOSPNeuralIndex::Query(const Frustum& frustum, std::vector<std::size_t>& visibleOutput) const {
    visibleOutput.clear();
    if (boxes_.empty()) {
        return;
    }

    // Advance generation stamp to avoid clearing stamp vector (Zero allocations)
    ++currentStamp_;
    if (currentStamp_ == 0) {
        std::fill(stamps_.begin(), stamps_.end(), 0);
        currentStamp_ = 1;
    }

    if (viewDepthEnabled_) {
        // SET-EXACTNESS INVARIANT: this branch returns exactly the IDs
        // BruteForceIndex::Query returns for the same frustum. Only the ORDER
        // differs, because the depth permutation is submitted NEAR-first. Two
        // properties carry the invariant:
        //   1. depthIndices_ is a permutation of every object id, split into
        //      [NEAR | FAR] by the frozen partitioner, which never drops a
        //      primitive; and
        //   2. boundsNear_/boundsFar_ are the tight unions of their members'
        //      real boxes, so a rejected child cannot contain a visible object.
        // Culling the two children separately is what buys the early-out; the
        // surviving primitives are still tested individually afterwards.
        const std::uint32_t nearCount = viewPartition_.stats.leftCount;
        const std::uint32_t total = static_cast<std::uint32_t>(depthIndices_.size());
        const bool testNear = (nearCount > 0) && frustum.Intersects(boundsNear_);
        const bool testFar = (viewPartition_.stats.rightCount > 0) && frustum.Intersects(boundsFar_);

        if (testNear) {
            for (std::uint32_t i = 0; i < nearCount; ++i) {
                const std::size_t id = depthIndices_[i];
                if (stamps_[id] != currentStamp_ && frustum.Intersects(boxes_[id])) {
                    stamps_[id] = currentStamp_;
                    visibleOutput.push_back(id);
                }
            }
        }

        if (testFar) {
            for (std::uint32_t i = nearCount; i < total; ++i) {
                const std::size_t id = depthIndices_[i];
                if (stamps_[id] != currentStamp_ && frustum.Intersects(boxes_[id])) {
                    stamps_[id] = currentStamp_;
                    visibleOutput.push_back(id);
                }
            }
        }

        // Deliberately NOT sorted: near-first submission order is the point of
        // this mode (downstream consumers and early-Z see the closest geometry
        // first). The ascending-order contract still holds whenever the mode is
        // off, i.e. for every caller that has not opted in.
        return;
    }

    const bool testLeft = !indicesLeft_.empty() && frustum.Intersects(boundsLeft_);
    const bool testRight = !indicesRight_.empty() && frustum.Intersects(boundsRight_);

    if (!testLeft && !testRight) {
        return;
    }

    if (testLeft) {
        for (const std::size_t id : indicesLeft_) {
            if (stamps_[id] != currentStamp_) {
                if (frustum.Intersects(boxes_[id])) {
                    stamps_[id] = currentStamp_;
                    visibleOutput.push_back(id);
                }
            }
        }
    }

    if (testRight) {
        for (const std::size_t id : indicesRight_) {
            if (stamps_[id] != currentStamp_) {
                if (frustum.Intersects(boxes_[id])) {
                    stamps_[id] = currentStamp_;
                    visibleOutput.push_back(id);
                }
            }
        }
    }

    // Maintain 100% oracle parity contract with BruteForceIndex (strictly ascending order)
    std::sort(visibleOutput.begin(), visibleOutput.end());
}

std::size_t NOSPNeuralIndex::MemoryUsage() const {
    std::size_t mem = sizeof(*this);
    mem += boxes_.capacity() * sizeof(BoundingBox);
    mem += indicesLeft_.capacity() * sizeof(std::size_t);
    mem += indicesRight_.capacity() * sizeof(std::size_t);
    mem += stamps_.capacity() * sizeof(std::uint32_t);
    mem += depthProxies_.capacity() * sizeof(Triangle);
    mem += depthIndices_.capacity() * sizeof(std::uint32_t);
    return mem;
}

const char* NOSPNeuralIndex::Name() const noexcept {
    return "NOSPNeuralIndex";
}

} // namespace nosp::spatial
