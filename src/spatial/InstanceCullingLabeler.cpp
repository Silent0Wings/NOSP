#include "nosp/spatial/InstanceCullingLabeler.hpp"

#include "nosp/math/Crc32.hpp"
#include "nosp/math/Geometry.hpp"
#include "nosp/render/FrustumExtractor.hpp"

#include <algorithm>
#include <bit>
#include <cmath>
#include <cstring>
#include <fstream>
#include <iterator>
#include <limits>
#include <stdexcept>

namespace nosp::spatial {

namespace {

constexpr std::uint64_t kFnvOffsetBasis = 1469598103934665603ULL;
constexpr std::uint64_t kFnvPrime = 1099511628211ULL;

void MixFloat(std::uint64_t& hash, float value) noexcept {
    const auto bits = std::bit_cast<std::uint32_t>(value);
    for (int shift = 0; shift < 32; shift += 8) {
        hash ^= static_cast<std::uint64_t>((bits >> shift) & 0xFFu);
        hash *= kFnvPrime;
    }
}

float MinOn(const BoundingBox& box, int axis) noexcept {
    return axis == 0 ? box.min.x : (axis == 1 ? box.min.y : box.min.z);
}

float MaxOn(const BoundingBox& box, int axis) noexcept {
    return axis == 0 ? box.max.x : (axis == 1 ? box.max.y : box.max.z);
}

// --- little-endian byte helpers ----------------------------------------------

void PutU32(std::vector<std::uint8_t>& out, std::uint32_t value) {
    for (int shift = 0; shift < 32; shift += 8) {
        out.push_back(static_cast<std::uint8_t>((value >> shift) & 0xFFu));
    }
}

void PutU64(std::vector<std::uint8_t>& out, std::uint64_t value) {
    PutU32(out, static_cast<std::uint32_t>(value & 0xFFFFFFFFu));
    PutU32(out, static_cast<std::uint32_t>(value >> 32));
}

void PutF32(std::vector<std::uint8_t>& out, float value) {
    PutU32(out, std::bit_cast<std::uint32_t>(value));
}

std::uint32_t GetU32(const std::uint8_t* p) noexcept {
    return static_cast<std::uint32_t>(p[0]) | (static_cast<std::uint32_t>(p[1]) << 8) |
           (static_cast<std::uint32_t>(p[2]) << 16) | (static_cast<std::uint32_t>(p[3]) << 24);
}

std::uint64_t GetU64(const std::uint8_t* p) noexcept {
    return static_cast<std::uint64_t>(GetU32(p)) | (static_cast<std::uint64_t>(GetU32(p + 4)) << 32);
}

float GetF32(const std::uint8_t* p) noexcept {
    return std::bit_cast<float>(GetU32(p));
}

constexpr std::size_t kCameraRecordBytes = 44;

} // namespace

std::uint64_t SceneFingerprint(std::span<const BoundingBox> boxes) noexcept {
    std::uint64_t hash = kFnvOffsetBasis;
    for (const BoundingBox& box : boxes) {
        MixFloat(hash, box.min.x);
        MixFloat(hash, box.min.y);
        MixFloat(hash, box.min.z);
        MixFloat(hash, box.max.x);
        MixFloat(hash, box.max.y);
        MixFloat(hash, box.max.z);
    }
    return hash;
}

BoundingBox SceneBoundsOf(std::span<const BoundingBox> boxes) noexcept {
    if (boxes.empty()) {
        return BoundingBox{ Vector3{ 0.0f, 0.0f, 0.0f }, Vector3{ 0.0f, 0.0f, 0.0f } };
    }
    BoundingBox bounds = nosp::math::EmptyBox();
    for (const BoundingBox& box : boxes) {
        bounds = nosp::math::UnionBox(bounds, box);
    }
    return bounds;
}

// Same float expressions as the SphereOf helper in src/spatial/NOSPNeuralIndex.cpp
// (anonymous namespace): the labelled features must be computed from the sphere the
// index itself uses, or the oracle would look up the wrong pose.
neural::BoundingSphere SphereOfBounds(const BoundingBox& bounds) noexcept {
    const float dx = bounds.max.x - bounds.min.x;
    const float dy = bounds.max.y - bounds.min.y;
    const float dz = bounds.max.z - bounds.min.z;
    return neural::BoundingSphere{
        Vector3{ (bounds.min.x + bounds.max.x) * 0.5f, (bounds.min.y + bounds.max.y) * 0.5f,
                 (bounds.min.z + bounds.max.z) * 0.5f },
        0.5f * std::sqrt(dx * dx + dy * dy + dz * dz)
    };
}

CandidateCount CountCandidate(std::span<const BoundingBox> boxes, const BoundingBox& sceneBounds,
                              const SpatialSplit& split, const nosp::math::Frustum& frustum) {
    CandidateCount result{};
    if (boxes.empty()) {
        return result;
    }

    // Same split coordinate as NOSPNeuralIndex::RecomputeSubVolumes.
    const int axis = std::clamp(split.axis, 0, 2);
    const float offset = std::clamp(split.offset, 0.0f, 1.0f);
    const float minVal = MinOn(sceneBounds, axis);
    const float maxVal = MaxOn(sceneBounds, axis);
    const float splitCoord = minVal + offset * (maxVal - minVal);

    // Group sizes and tight group boxes (the boxes the query tests first).
    std::size_t leftCount = 0;
    std::size_t rightCount = 0;
    BoundingBox boundsLeft = nosp::math::EmptyBox();
    BoundingBox boundsRight = nosp::math::EmptyBox();
    for (const BoundingBox& box : boxes) {
        if (MinOn(box, axis) <= splitCoord) {
            ++leftCount;
            boundsLeft = nosp::math::UnionBox(boundsLeft, box);
        }
        if (MaxOn(box, axis) >= splitCoord) {
            ++rightCount;
            boundsRight = nosp::math::UnionBox(boundsRight, box);
        }
    }

    // Each non-empty group costs one AABB test, whether or not it passes.
    const bool testLeft = leftCount > 0 && frustum.Intersects(boundsLeft);
    const bool testRight = rightCount > 0 && frustum.Intersects(boundsRight);
    result.aabbTests = (leftCount > 0 ? 1u : 0u) + (rightCount > 0 ? 1u : 0u);

    // Left scan: every member is tested. The flags say which ids the query
    // returned here, so the right scan can skip them as the stamp check does.
    std::vector<std::uint8_t> returnedLeft(boxes.size(), std::uint8_t{ 0 });
    std::uint32_t visible = 0;
    if (testLeft) {
        for (std::size_t i = 0; i < boxes.size(); ++i) {
            if (MinOn(boxes[i], axis) <= splitCoord) {
                ++result.aabbTests;
                if (frustum.Intersects(boxes[i])) {
                    returnedLeft[i] = 1;
                    ++visible;
                }
            }
        }
    }

    if (testRight) {
        for (std::size_t i = 0; i < boxes.size(); ++i) {
            if (MaxOn(boxes[i], axis) >= splitCoord) {
                if (returnedLeft[i] != 0) {
                    continue; // already returned by the left scan: no test, no second return
                }
                ++result.aabbTests;
                if (frustum.Intersects(boxes[i])) {
                    ++visible;
                }
            }
        }
    }

    result.returned = visible;
    return result;
}

InstanceLabelSet LabelInstanceCulling(std::span<const BoundingBox> instances,
                                      std::span<const Camera3D> poses,
                                      const LabelFrustum& frustum) {
    InstanceLabelSet labels;
    labels.sceneFingerprint = SceneFingerprint(instances);
    labels.instanceCount = static_cast<std::uint32_t>(instances.size());
    const BoundingBox sceneBounds = SceneBoundsOf(instances);
    labels.sphere = SphereOfBounds(sceneBounds);
    labels.frustum = frustum;
    labels.poses.reserve(poses.size());

    for (const Camera3D& camera : poses) {
        PoseLabel label;
        label.pose = camera;
        label.aabbTests.assign(kCandidateCount, 0u);

        const nosp::math::Frustum planes =
            nosp::render::MakeFrustumFromCamera(camera, frustum.aspect, frustum.nearDist, frustum.farDist);
        for (std::size_t candidate = 0; candidate < kCandidateCount; ++candidate) {
            const SpatialSplit split{ CandidateAxis(candidate), CandidateOffset(CandidateOffsetIndex(candidate)) };
            const CandidateCount count = CountCandidate(instances, sceneBounds, split, planes);
            label.aabbTests[candidate] = count.aabbTests;
            // The visible set does not depend on the split (set-exact parity), so every
            // candidate reports the same count and the last write is the value.
            label.visibleCount = count.returned;
        }
        labels.poses.push_back(std::move(label));
    }
    return labels;
}

std::uint64_t CandidateCost(const PoseLabel& label, std::size_t candidate) noexcept {
    if (candidate >= label.aabbTests.size()) {
        return std::numeric_limits<std::uint64_t>::max();
    }
    return static_cast<std::uint64_t>(label.aabbTests[candidate]) + label.visibleCount;
}

std::size_t ArgminCandidate(const PoseLabel& label) noexcept {
    std::size_t best = 0;
    std::uint64_t bestCost = std::numeric_limits<std::uint64_t>::max();
    for (std::size_t candidate = 0; candidate < label.aabbTests.size(); ++candidate) {
        const std::uint64_t cost = CandidateCost(label, candidate);
        if (cost < bestCost) { // strict: ties keep the lowest index
            bestCost = cost;
            best = candidate;
        }
    }
    return best;
}

std::vector<std::uint8_t> SerializeInstanceLabels(const InstanceLabelSet& labels) {
    for (const PoseLabel& label : labels.poses) {
        if (label.aabbTests.size() != kCandidateCount) {
            throw std::invalid_argument("SerializeInstanceLabels: a pose does not hold kCandidateCount tests");
        }
    }

    std::vector<std::uint8_t> out;
    out.reserve(kInstanceLabelHeaderBytes + labels.poses.size() * kInstanceLabelPoseBytes +
                kInstanceLabelTrailerBytes);

    for (const char ch : kInstanceLabelMagic) {
        out.push_back(static_cast<std::uint8_t>(ch));
    }
    PutU32(out, kInstanceLabelVersion);
    PutU32(out, static_cast<std::uint32_t>(kCandidateAxisCount));
    PutU32(out, kSplitOffsetCount);
    PutU32(out, kSplitOffsetSteps);
    PutF32(out, kSplitOffsetMin);
    PutF32(out, kSplitOffsetMax);
    PutU32(out, labels.instanceCount);
    PutU32(out, static_cast<std::uint32_t>(labels.poses.size()));
    PutU64(out, labels.sceneFingerprint);
    PutF32(out, labels.sphere.center.x);
    PutF32(out, labels.sphere.center.y);
    PutF32(out, labels.sphere.center.z);
    PutF32(out, labels.sphere.radius);
    PutF32(out, labels.frustum.aspect);
    PutF32(out, labels.frustum.nearDist);
    PutF32(out, labels.frustum.farDist);
    PutU32(out, 0u); // reserved

    for (const PoseLabel& label : labels.poses) {
        PutF32(out, label.pose.position.x);
        PutF32(out, label.pose.position.y);
        PutF32(out, label.pose.position.z);
        PutF32(out, label.pose.target.x);
        PutF32(out, label.pose.target.y);
        PutF32(out, label.pose.target.z);
        PutF32(out, label.pose.up.x);
        PutF32(out, label.pose.up.y);
        PutF32(out, label.pose.up.z);
        PutF32(out, label.pose.fovy);
        PutU32(out, static_cast<std::uint32_t>(label.pose.projection));
        PutU32(out, label.visibleCount);
        for (const std::uint32_t tests : label.aabbTests) {
            PutU32(out, tests);
        }
    }

    PutU32(out, nosp::math::Crc32(out.data(), out.size()));
    return out;
}

bool ParseInstanceLabels(std::span<const std::uint8_t> bytes, InstanceLabelSet& out, std::string& error) {
    const std::size_t minBytes = kInstanceLabelHeaderBytes + kInstanceLabelTrailerBytes;
    if (bytes.size() < minBytes) {
        error = "instance labels: file is shorter than the header and trailer";
        return false;
    }
    if (std::memcmp(bytes.data(), kInstanceLabelMagic, sizeof(kInstanceLabelMagic)) != 0) {
        error = "instance labels: bad magic (not a .nospinst file)";
        return false;
    }

    // Integrity first: a corrupted body is refused before any field is trusted.
    const std::size_t bodyBytes = bytes.size() - kInstanceLabelTrailerBytes;
    const std::uint32_t storedCrc = GetU32(bytes.data() + bodyBytes);
    const std::uint32_t actualCrc = nosp::math::Crc32(bytes.data(), bodyBytes);
    if (storedCrc != actualCrc) {
        error = "instance labels: CRC-32 mismatch (file is corrupt)";
        return false;
    }

    const std::uint8_t* p = bytes.data() + sizeof(kInstanceLabelMagic);
    const std::uint32_t version = GetU32(p);
    p += 4;
    if (version != kInstanceLabelVersion) {
        error = "instance labels: unsupported version";
        return false;
    }
    const std::uint32_t axisCount = GetU32(p);
    p += 4;
    const std::uint32_t offsetCount = GetU32(p);
    p += 4;
    const std::uint32_t offsetSteps = GetU32(p);
    p += 4;
    const float offsetMin = GetF32(p);
    p += 4;
    const float offsetMax = GetF32(p);
    p += 4;
    if (axisCount != kCandidateAxisCount || offsetCount != kSplitOffsetCount ||
        offsetSteps != kSplitOffsetSteps || offsetMin != kSplitOffsetMin || offsetMax != kSplitOffsetMax) {
        error = "instance labels: candidate grid does not match this build";
        return false;
    }

    InstanceLabelSet parsed;
    parsed.instanceCount = GetU32(p);
    p += 4;
    const std::uint32_t poseCount = GetU32(p);
    p += 4;
    parsed.sceneFingerprint = GetU64(p);
    p += 8;
    parsed.sphere.center.x = GetF32(p);
    p += 4;
    parsed.sphere.center.y = GetF32(p);
    p += 4;
    parsed.sphere.center.z = GetF32(p);
    p += 4;
    parsed.sphere.radius = GetF32(p);
    p += 4;
    parsed.frustum.aspect = GetF32(p);
    p += 4;
    parsed.frustum.nearDist = GetF32(p);
    p += 4;
    parsed.frustum.farDist = GetF32(p);
    p += 4;
    if (GetU32(p) != 0u) {
        error = "instance labels: reserved header field is not zero";
        return false;
    }
    p += 4;

    const std::uint64_t expectedBody = static_cast<std::uint64_t>(kInstanceLabelHeaderBytes) +
                                       static_cast<std::uint64_t>(poseCount) * kInstanceLabelPoseBytes;
    if (expectedBody + kInstanceLabelTrailerBytes != bytes.size()) {
        error = "instance labels: pose count does not match the file size";
        return false;
    }

    parsed.poses.reserve(poseCount);
    for (std::uint32_t i = 0; i < poseCount; ++i) {
        PoseLabel label;
        label.pose.position = Vector3{ GetF32(p), GetF32(p + 4), GetF32(p + 8) };
        label.pose.target = Vector3{ GetF32(p + 12), GetF32(p + 16), GetF32(p + 20) };
        label.pose.up = Vector3{ GetF32(p + 24), GetF32(p + 28), GetF32(p + 32) };
        label.pose.fovy = GetF32(p + 36);
        label.pose.projection = static_cast<int>(GetU32(p + 40));
        p += kCameraRecordBytes;
        label.visibleCount = GetU32(p);
        p += 4;
        label.aabbTests.resize(kCandidateCount);
        for (std::size_t c = 0; c < kCandidateCount; ++c) {
            label.aabbTests[c] = GetU32(p);
            p += 4;
        }
        parsed.poses.push_back(std::move(label));
    }

    out = std::move(parsed);
    return true;
}

bool WriteInstanceLabels(const std::filesystem::path& path, const InstanceLabelSet& labels, std::string& error) {
    const std::vector<std::uint8_t> bytes = SerializeInstanceLabels(labels);
    std::ofstream file(path, std::ios::binary | std::ios::trunc);
    if (!file) {
        error = "instance labels: cannot open for writing: " + path.string();
        return false;
    }
    file.write(reinterpret_cast<const char*>(bytes.data()), static_cast<std::streamsize>(bytes.size()));
    file.close();
    if (!file) {
        error = "instance labels: write failed: " + path.string();
        return false;
    }
    return true;
}

bool ReadInstanceLabels(const std::filesystem::path& path, InstanceLabelSet& out, std::string& error) {
    std::ifstream file(path, std::ios::binary);
    if (!file) {
        error = "instance labels: cannot open: " + path.string();
        return false;
    }
    const std::vector<std::uint8_t> bytes((std::istreambuf_iterator<char>(file)),
                                          std::istreambuf_iterator<char>());
    return ParseInstanceLabels(bytes, out, error);
}

} // namespace nosp::spatial
