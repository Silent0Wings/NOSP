#include "nosp/spatial/NOSPNeuralIndex.hpp"
#include "nosp/math/Geometry.hpp"
#include "nosp/neural/DynamicPartitionController.hpp" // SplitPredictor, SplitPrediction
#include "nosp/neural/PoseTensorEncoder.hpp"

#include <algorithm>
#include <array>
#include <chrono>
#include <cmath>
#include <limits>
#include <stdexcept>

namespace nosp::spatial {

namespace {

using Clock = std::chrono::steady_clock;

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


BoundingBox ZeroBox() noexcept {
    return BoundingBox{ Vector3{ 0.0f, 0.0f, 0.0f }, Vector3{ 0.0f, 0.0f, 0.0f } };
}

double ElapsedUs(Clock::time_point start, Clock::time_point end) noexcept {
    return std::chrono::duration<double, std::micro>(end - start).count();
}

/// Bounding sphere of an AABB (centre + half diagonal): the scene sphere the
/// pose encoder normalises positions by. A degenerate box gives radius 0, which
/// the encoder clamps itself.
neural::BoundingSphere SphereOf(const BoundingBox& b) noexcept {
    const float dx = b.max.x - b.min.x;
    const float dy = b.max.y - b.min.y;
    const float dz = b.max.z - b.min.z;
    return neural::BoundingSphere{
        Vector3{ (b.min.x + b.max.x) * 0.5f, (b.min.y + b.max.y) * 0.5f, (b.min.z + b.max.z) * 0.5f },
        0.5f * std::sqrt(dx * dx + dy * dy + dz * dz)
    };
}

/// Rebuilds one group's id list and bounds from the membership bits. Called only
/// for a group that changed. Ids come out ascending, as before. Writes stay
/// inside the capacity reserved in Build(), so nothing allocates.
void RebuildGroup(std::span<const BoundingBox> boxes, std::span<const std::uint8_t> flags,
                  std::uint8_t bit, std::vector<std::size_t>& ids, BoundingBox& bounds) {
    ids.clear();
    bounds = nosp::math::EmptyBox();
    for (std::size_t i = 0; i < boxes.size(); ++i) {
        if ((flags[i] & bit) != 0) {
            ids.push_back(i);
            bounds = nosp::math::UnionBox(bounds, boxes[i]);
        }
    }
    if (ids.empty()) {
        bounds = ZeroBox();
    }
}

} // namespace

NOSPNeuralIndex::NOSPNeuralIndex() = default;

NOSPNeuralIndex::NOSPNeuralIndex(const PartitionConfig& /*cfg*/)
    : NOSPNeuralIndex()
{
}

NOSPNeuralIndex::NOSPNeuralIndex(neural::SplitPredictor* predictor)
    : predictor_(predictor)
{
}

void NOSPNeuralIndex::Build(std::span<const BoundingBox> objects) {
    boxes_.assign(objects.begin(), objects.end());

    sceneBounds_ = nosp::math::EmptyBox();
    for (const auto& box : boxes_) {
        sceneBounds_ = nosp::math::UnionBox(sceneBounds_, box);
    }
    if (boxes_.empty()) {
        sceneBounds_ = BoundingBox{ {0.0f, 0.0f, 0.0f}, {0.0f, 0.0f, 0.0f} };
    }

    // Pre-allocate scratch structures to guarantee zero heap allocations in hot path
    indicesLeft_.reserve(boxes_.size());
    indicesRight_.reserve(boxes_.size());
    stamps_.assign(boxes_.size(), 0);
    currentStamp_ = 1;

    // Membership bits are sized here too: repartition compares against them and
    // never grows them.
    flags_.assign(boxes_.size(), std::uint8_t{ 0 });
    groupsValid_ = false;
    flagsStale_ = false;
    leftStale_ = false;
    rightStale_ = false;

    // View-depth scratch is sized here for the same reason: the mode can be
    // toggled at runtime and Query() must never observe a growable buffer.
    depthIndices_.resize(boxes_.size());

    Repartition();
}

void NOSPNeuralIndex::Update(std::size_t id, const BoundingBox& bounds) {
    if (id >= boxes_.size()) {
        return;
    }

    // The object's old membership says which group bounds include its box, so
    // those groups must be rebuilt. A non-member may become a member, so the
    // membership of every object is re-derived.
    const std::uint8_t previous = flags_[id];
    if ((previous & kLeftGroupBit) != 0) leftStale_ = true;
    if ((previous & kRightGroupBit) != 0) rightStale_ = true;
    flagsStale_ = true;

    boxes_[id] = bounds;

    // Recalculate scene bounds
    sceneBounds_ = nosp::math::EmptyBox();
    for (const auto& b : boxes_) {
        sceneBounds_ = nosp::math::UnionBox(sceneBounds_, b);
    }

    Repartition();
}

void NOSPNeuralIndex::SetSplit(const SpatialSplit& split) {
    split_ = split;
    Repartition();
}

void NOSPNeuralIndex::SetView(const Camera3D& camera) {
    // No heuristic fallback: a view-dependent split needs a predictor. Checked
    // before any state is touched, so a refused call leaves the index as it was.
    if (predictor_ == nullptr) {
        throw std::logic_error(
            "NOSPNeuralIndex: no predictor installed (inject a neural::SplitPredictor, "
            "or use DominantAxisIndex for the dominant-axis baseline)");
    }

    // Inference bucket: encode the pose, ask the predictor, sanity-check its
    // answer. Timed on its own so it is not folded into the repartition figure.
    const auto inferenceStart = Clock::now();

    const std::array<float, neural::PoseTensorEncoder::kBaseFeatureDim> features =
        neural::PoseTensorEncoder::EncodeBase(camera, SphereOf(sceneBounds_));
    neural::SplitPrediction prediction{};
    // Predict() may throw: that propagates, and the split is left unchanged.
    const bool answered = predictor_->Predict(features, prediction);
    const bool accepted = answered && prediction.valid &&
                          prediction.axis >= 0 && prediction.axis <= 2 &&
                          std::isfinite(prediction.offset);
    if (accepted) {
        split_.axis = prediction.axis;
        split_.offset = std::clamp(prediction.offset, 0.0f, 1.0f);
    } else {
        ++telemetry_.rejectedPredictions;
    }

    const double inferenceUs = ElapsedUs(inferenceStart, Clock::now());
    ++telemetry_.inferenceCalls;
    telemetry_.lastInferenceUs = inferenceUs;
    telemetry_.inferenceUs += inferenceUs;

    // The view-dependent pose feeds the view-depth partition too, which needs
    // the full pose. Stored only once the predictor has answered.
    viewCamera_ = camera;
    Repartition();
}

void NOSPNeuralIndex::SetViewDepthEnabled(bool enabled) {
    if (viewDepthEnabled_ == enabled) {
        return;
    }
    viewDepthEnabled_ = enabled;
    Repartition();
}

void NOSPNeuralIndex::SetViewDepthT(float tDepth) {
    // Clamped on the way in so GetViewDepthT() never reports a value the plane
    // was not actually built from, and so a NaN slider cannot reach DepthAt.
    const float clamped = ClampViewDepthT(tDepth);
    if (viewDepthT_ == clamped) {
        return;
    }
    viewDepthT_ = clamped;
    Repartition();
}

void NOSPNeuralIndex::Repartition() {
    // Repartition bucket: one clock pair per pass, never per object and never
    // inside Query().
    const auto start = Clock::now();

    RecomputeSubVolumes();
    RecomputeViewDepth();

    const double us = ElapsedUs(start, Clock::now());
    ++telemetry_.repartitionCalls;
    telemetry_.lastRepartitionUs = us;
    telemetry_.repartitionUs += us;
}

void NOSPNeuralIndex::RecomputeSubVolumes() {
    telemetry_.lastGroupRebuilds = 0;

    if (boxes_.empty()) {
        indicesLeft_.clear();
        indicesRight_.clear();
        boundsLeft_ = ZeroBox();
        boundsRight_ = ZeroBox();
        return;
    }

    const int axis = std::clamp(split_.axis, 0, 2);
    const float offset = std::clamp(split_.offset, 0.0f, 1.0f);

    const float minVal = GetBoxMinComponent(sceneBounds_, axis);
    const float maxVal = GetBoxMaxComponent(sceneBounds_, axis);
    const float splitCoord = minVal + offset * (maxVal - minVal);

    const bool splitChanged = !groupsValid_ || axis != appliedAxis_ || splitCoord != appliedCoord_;
    if (!splitChanged && !flagsStale_ && !leftStale_ && !rightStale_) {
        // Same split, no box edits since the last pass: no group changed.
        ++telemetry_.unchangedPasses;
        return;
    }

    bool leftDirty = leftStale_ || !groupsValid_;
    bool rightDirty = rightStale_ || !groupsValid_;

    // Re-derive membership. Membership is compared bit by bit against the stored
    // flags, so a group is dirty only when one of its members actually flipped.
    if (splitChanged || flagsStale_) {
        const std::size_t n = boxes_.size();
        for (std::size_t i = 0; i < n; ++i) {
            const BoundingBox& box = boxes_[i];
            std::uint8_t next = 0;
            if (GetBoxMinComponent(box, axis) <= splitCoord) {
                next = static_cast<std::uint8_t>(next | kLeftGroupBit);
            }
            if (GetBoxMaxComponent(box, axis) >= splitCoord) {
                next = static_cast<std::uint8_t>(next | kRightGroupBit);
            }

            const std::uint8_t previous = flags_[i];
            if (next != previous) {
                const std::uint8_t changed = static_cast<std::uint8_t>(next ^ previous);
                if ((changed & kLeftGroupBit) != 0) leftDirty = true;
                if ((changed & kRightGroupBit) != 0) rightDirty = true;
                ++telemetry_.membershipFlips;
                flags_[i] = next;
            }
        }
    }

    // Rebuild only the groups that changed. An untouched group keeps its list
    // and its bounds, which are unions of unchanged members.
    std::size_t rebuilt = 0;
    if (leftDirty) {
        RebuildGroup(boxes_, flags_, kLeftGroupBit, indicesLeft_, boundsLeft_);
        ++rebuilt;
    }
    if (rightDirty) {
        RebuildGroup(boxes_, flags_, kRightGroupBit, indicesRight_, boundsRight_);
        ++rebuilt;
    }

    telemetry_.lastGroupRebuilds = rebuilt;
    telemetry_.groupRebuilds += rebuilt;
    if (rebuilt == 0) {
        ++telemetry_.unchangedPasses;
    }

    leftStale_ = false;
    rightStale_ = false;
    flagsStale_ = false;
    groupsValid_ = true;
    appliedAxis_ = axis;
    appliedCoord_ = splitCoord;
}

void NOSPNeuralIndex::RecomputeViewDepth() {
    viewPartition_ = ViewDepthPartitionResult{};
    boundsNear_ = ZeroBox();
    boundsFar_ = ZeroBox();
    straddleCount_ = 0;

    if (!viewDepthEnabled_ || boxes_.empty()) {
        return;
    }

    // An unset camera is Camera3D{} (position == target), which
    // ComputeViewDepthInterval reports as degenerate. That is the safe default:
    // every object stays on the NEAR side, no plane is invented, and Query()
    // then tests each object against the frustum on its own -- so the visible
    // set is still exactly the oracle's.
    viewInterval_ = ComputeViewDepthInterval(viewCamera_, sceneBounds_);
    const float t = ClampViewDepthT(viewDepthT_);
    viewDepthT_ = t; // effective, post-clamp value
    viewPartition_.tDepth = t;
    viewPartition_.splitDistance = viewInterval_.DepthAt(t);
    viewPartition_.plane = BuildViewDepthSplit(viewInterval_, t);
    viewPartition_.degenerate = viewInterval_.degenerate;

    // One in-place two-pointer partition of the identity permutation by each
    // object's REAL box (neural-index-center-proxy-classification):
    // ClassifyViewDepthBox puts a box NEAR only when all of it is in front of
    // the plane, FAR only when all of it is behind; a straddler goes to its
    // CENTRE's side (owner decision 2026-10-15; the measured reason is on the
    // classifier's header comment). Nothing is dropped or duplicated:
    // nearCount + farCount == N, which oracle parity rests on. A degenerate
    // interval classifies everything NEAR.
    const std::uint32_t total = static_cast<std::uint32_t>(depthIndices_.size());
    for (std::uint32_t i = 0; i < total; ++i) depthIndices_[i] = i;
    std::uint32_t nearEnd = 0;
    for (std::uint32_t i = 0; i < total; ++i) {
        const std::uint32_t id = depthIndices_[i];
        const BoundingBox& box = boxes_[id];
        ViewDepthBoxSide side = ClassifyViewDepthBox(viewInterval_, t, box);
        if (side == ViewDepthBoxSide::Straddle) {
            ++straddleCount_;
            const Vector3 centre{ (box.min.x + box.max.x) * 0.5f, (box.min.y + box.max.y) * 0.5f,
                                  (box.min.z + box.max.z) * 0.5f };
            side = (ClassifyViewDepthPoint(viewInterval_, t, centre) == ViewDepthSide::Near)
                       ? ViewDepthBoxSide::Near
                       : ViewDepthBoxSide::Far;
        }
        if (side != ViewDepthBoxSide::Far) {
            std::swap(depthIndices_[i], depthIndices_[nearEnd]);
            ++nearEnd;
        }
    }
    const std::uint32_t nearCount = nearEnd;

    // Tight child boxes from the real object boxes. Tightness is what lets
    // Query() reject a whole child with one test and still return the
    // oracle's exact set: a frustum that misses a container box misses every
    // box inside it, because the p-vertex plane test rejects a cube only when
    // all of it lies on the negative side.
    boundsNear_ = nosp::math::EmptyBox();
    boundsFar_ = nosp::math::EmptyBox();
    for (std::uint32_t i = 0; i < total; ++i) {
        const BoundingBox& box = boxes_[depthIndices_[i]];
        if (i < nearCount) {
            boundsNear_ = nosp::math::UnionBox(boundsNear_, box);
        } else {
            boundsFar_ = nosp::math::UnionBox(boundsFar_, box);
        }
    }
    if (nearCount == 0) boundsNear_ = ZeroBox();
    if (nearCount == total) boundsFar_ = ZeroBox();

    // Publish what Query() actually culls against. Areas and overlap now come
    // from the same tight boxes (they used to describe the centre proxies).
    viewPartition_.stats.leftCount = nearCount;
    viewPartition_.stats.rightCount = total - nearCount;
    viewPartition_.stats.leftBox = boundsNear_;
    viewPartition_.stats.rightBox = boundsFar_;
    viewPartition_.stats.leftArea = (nearCount > 0) ? MeshSplitter::SurfaceArea(boundsNear_) : 0.0f;
    viewPartition_.stats.rightArea =
        (nearCount < total) ? MeshSplitter::SurfaceArea(boundsFar_) : 0.0f;
    viewPartition_.stats.overlapVolume =
        (nearCount > 0 && nearCount < total) ? MeshSplitter::OverlapVolume(boundsNear_, boundsFar_)
                                             : 0.0f;
}

void NOSPNeuralIndex::Query(const Frustum& frustum, std::vector<std::size_t>& visibleOutput) const {
    // Query bucket: one clock pair around the whole call, not per object.
    const auto start = Clock::now();
    QueryImpl(frustum, visibleOutput);
    const double us = ElapsedUs(start, Clock::now());
    ++telemetry_.queryCalls;
    telemetry_.lastQueryUs = us;
    telemetry_.queryUs += us;
}

void NOSPNeuralIndex::QueryImpl(const Frustum& frustum, std::vector<std::size_t>& visibleOutput) const {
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
    mem += flags_.capacity() * sizeof(std::uint8_t);
    mem += stamps_.capacity() * sizeof(std::uint32_t);
    mem += depthIndices_.capacity() * sizeof(std::uint32_t);
    return mem;
}

const char* NOSPNeuralIndex::Name() const noexcept {
    return "NOSPNeuralIndex";
}

} // namespace nosp::spatial
