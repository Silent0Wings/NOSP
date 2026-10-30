#include "nosp/neural/SubFrameRefit.hpp"

#include <algorithm>
#include <cfloat>
#include <utility>

namespace nosp::neural {

namespace {

float Axis(const Vector3& v, int a) noexcept { return a == 0 ? v.x : (a == 1 ? v.y : v.z); }

BoundingBox EmptyBox() noexcept {
    return BoundingBox{ { FLT_MAX, FLT_MAX, FLT_MAX }, { -FLT_MAX, -FLT_MAX, -FLT_MAX } };
}

void Union(BoundingBox& acc, const BoundingBox& b) noexcept {
    acc.min.x = std::min(acc.min.x, b.min.x);
    acc.min.y = std::min(acc.min.y, b.min.y);
    acc.min.z = std::min(acc.min.z, b.min.z);
    acc.max.x = std::max(acc.max.x, b.max.x);
    acc.max.y = std::max(acc.max.y, b.max.y);
    acc.max.z = std::max(acc.max.z, b.max.z);
}

} // namespace

RefitPlane PlaneFromPrediction(const SplitPrediction& prediction, const BoundingBox& parent) noexcept {
    RefitPlane p;
    p.axis = std::clamp(prediction.axis, 0, 2);
    const float t = std::clamp(prediction.offset, 0.05f, 0.95f);
    const float lo = Axis(parent.min, p.axis);
    const float hi = Axis(parent.max, p.axis);
    p.position = lo + t * (hi - lo);
    return p;
}

void SubFrameRefit::Setup(std::span<const BoundingBox> boxes) {
    boxes_ = boxes;
    for (auto& b : buffers_) {
        b.resize(boxes.size());
        for (std::size_t i = 0; i < b.size(); ++i) b[i] = static_cast<std::uint32_t>(i);
    }
    front_ = 0;
    staged_ = false;
    stagedPart_ = RefitPartition{};
    published_ = RefitPartition{};
    nextGeneration_ = 1;
    counters_ = SubFrameRefitCounters{};
}

void SubFrameRefit::Stage(const RefitPlane& plane) noexcept {
    std::uint32_t* idx = buffers_[1 - front_].data();
    const std::size_t n = boxes_.size();
    const int a = std::clamp(plane.axis, 0, 2);
    const float pos = plane.position;

    // Hoare-style in-place partition on the box centre along the axis.
    std::size_t i = 0, j = n;
    while (i < j) {
        const BoundingBox& b = boxes_[idx[i]];
        const float c = 0.5f * (Axis(b.min, a) + Axis(b.max, a));
        ++counters_.instancesVisited;
        if (c < pos) {
            ++i;
        } else {
            --j;
            std::swap(idx[i], idx[j]);
            ++counters_.elementExchanges;
        }
    }

    BoundingBox lb = EmptyBox(), rb = EmptyBox();
    for (std::size_t k = 0; k < i; ++k) Union(lb, boxes_[idx[k]]);
    for (std::size_t k = i; k < n; ++k) Union(rb, boxes_[idx[k]]);
    counters_.boxUnions += n;

    stagedPart_.leftCount = static_cast<std::uint32_t>(i);
    stagedPart_.rightCount = static_cast<std::uint32_t>(n - i);
    stagedPart_.leftBox = lb;
    stagedPart_.rightBox = rb;
    stagedPart_.plane = RefitPlane{ a, pos };
    staged_ = true;
    ++counters_.stages;
}

bool SubFrameRefit::SwapAtFrameBoundary() noexcept {
    if (!staged_) return false;
    front_ = 1 - front_;
    published_ = stagedPart_;
    published_.generation = nextGeneration_++;
    staged_ = false;
    ++counters_.swaps;
    return true;
}

std::span<const std::uint32_t> SubFrameRefit::PublishedIndices() const noexcept {
    return std::span<const std::uint32_t>(buffers_[front_].data(), buffers_[front_].size());
}

} // namespace nosp::neural
