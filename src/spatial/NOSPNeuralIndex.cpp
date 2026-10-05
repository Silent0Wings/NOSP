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

    RecomputeSubVolumes();
}

void NOSPNeuralIndex::Update(std::size_t id, const BoundingBox& bounds) {
    if (id >= boxes_.size()) {
        return;
    }
    boxes_[id] = bounds;

    // Recalculate scene bounds
    sceneBounds_ = MakeEmptyBox();
    for (const auto& b : boxes_) {
        ExpandBox(sceneBounds_, b);
    }

    RecomputeSubVolumes();
}

void NOSPNeuralIndex::SetSplit(const SpatialSplit& split) {
    split_ = split;
    RecomputeSubVolumes();
}

void NOSPNeuralIndex::SetView(const Camera3D& camera) {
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

void NOSPNeuralIndex::Query(const Frustum& frustum, std::vector<std::size_t>& visibleOutput) const {
    visibleOutput.clear();
    if (boxes_.empty()) {
        return;
    }

    const bool testLeft = !indicesLeft_.empty() && frustum.Intersects(boundsLeft_);
    const bool testRight = !indicesRight_.empty() && frustum.Intersects(boundsRight_);

    if (!testLeft && !testRight) {
        return;
    }

    // Advance generation stamp to avoid clearing stamp vector (Zero allocations)
    ++currentStamp_;
    if (currentStamp_ == 0) {
        std::fill(stamps_.begin(), stamps_.end(), 0);
        currentStamp_ = 1;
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
    return mem;
}

const char* NOSPNeuralIndex::Name() const noexcept {
    return "NOSPNeuralIndex";
}

} // namespace nosp::spatial
