#include "nosp/spatial/BucketPartitionCache.hpp"

#include <cmath>
#include <limits>
#include <stdexcept>
#include <string>
#include <utility>

namespace nosp::spatial {

namespace {

constexpr std::uint32_t kR = kBucketCubeResolution;
constexpr std::uint32_t kFaceCells = kR * kR;

/// Cube-map cell of (face, i, j): i runs along the first in-face axis, j along the second.
constexpr std::uint32_t CellIndex(std::uint32_t face, std::uint32_t i, std::uint32_t j) noexcept {
    return (face * kR + j) * kR + i;
}

} // namespace

Vector3 BucketPartitionCache::CellDirection(std::uint32_t face, std::uint32_t i, std::uint32_t j) noexcept {
    const std::uint32_t a = face / 2u;
    const float sign = (face % 2u) == 0u ? 1.0f : -1.0f;
    const std::uint32_t b = (a + 1u) % 3u;
    const std::uint32_t c = (a + 2u) % 3u;
    const float u = (static_cast<float>(i) + 0.5f) / static_cast<float>(kR) * 2.0f - 1.0f;
    const float v = (static_cast<float>(j) + 0.5f) / static_cast<float>(kR) * 2.0f - 1.0f;
    float comp[3] = { 0.0f, 0.0f, 0.0f };
    comp[a] = sign;
    comp[b] = u;
    comp[c] = v;
    const float len = std::sqrt(comp[0] * comp[0] + comp[1] * comp[1] + comp[2] * comp[2]);
    return Vector3{ comp[0] / len, comp[1] / len, comp[2] / len };
}

std::uint32_t BucketPartitionCache::CellIndexOf(float dx, float dy, float dz) noexcept {
    const float ax = std::fabs(dx);
    const float ay = std::fabs(dy);
    const float az = std::fabs(dz);
    std::uint32_t a = 0;
    if (ax >= ay && ax >= az) {
        a = 0;
    } else if (ay >= az) {
        a = 1;
    } else {
        a = 2;
    }
    const float comp[3] = { dx, dy, dz };
    const float major = comp[a];
    const float denom = std::fabs(major);
    std::uint32_t face = a * 2u + (major < 0.0f ? 1u : 0u);
    float u = 0.0f;
    float v = 0.0f;
    if (denom > 0.0f) {
        u = comp[(a + 1u) % 3u] / denom;
        v = comp[(a + 2u) % 3u] / denom;
    } else {
        face = 0u; // zero offset: centre cell of face 0
    }
    auto toCell = [](float t) {
        const float scaled = (t + 1.0f) * 0.5f * static_cast<float>(kR);
        const float clamped = scaled < 0.0f ? 0.0f : (scaled >= static_cast<float>(kR) ? static_cast<float>(kR - 1u) : scaled);
        return static_cast<std::uint32_t>(clamped);
    };
    const std::uint32_t i = toCell(u);
    const std::uint32_t j = toCell(v);
    return CellIndex(face, i, j);
}

BucketPartitionCache BucketPartitionCache::Build(std::span<const Triangle> tris,
                                                 std::span<const SplitPlane> bucketPlanes,
                                                 std::span<const Vector3> labelPositions,
                                                 std::span<const std::uint8_t> labelBuckets,
                                                 Vector3 center,
                                                 const BucketCacheConfig& config) {
    if (tris.empty()) throw std::invalid_argument("BucketPartitionCache::Build: no triangles");
    if (bucketPlanes.empty() || bucketPlanes.size() > kBucketMaxCount) {
        throw std::invalid_argument("BucketPartitionCache::Build: bucket count must be in [1, " +
                                    std::to_string(kBucketMaxCount) + "]");
    }
    if (labelPositions.empty() || labelPositions.size() != labelBuckets.size()) {
        throw std::invalid_argument("BucketPartitionCache::Build: label positions and buckets must be non-empty and equal in size");
    }
    for (std::size_t l = 0; l < labelBuckets.size(); ++l) {
        if (labelBuckets[l] >= bucketPlanes.size()) {
            throw std::invalid_argument("BucketPartitionCache::Build: label " + std::to_string(l) +
                                        " names bucket " + std::to_string(labelBuckets[l]) + " outside the plane list");
        }
    }

    BucketPartitionCache out;
    out.center_ = center;
    out.config_ = config;

    // One tree per bucket, built once. Flips later only swap an index.
    BuildArena arena;
    arena.Reserve(static_cast<std::uint32_t>(tris.size()));
    out.trees_.reserve(bucketPlanes.size());
    for (std::size_t slot = 0; slot < bucketPlanes.size(); ++slot) {
        FlatBVH bvh = SplitConstrainedBuilder::BuildWithSplit(tris, bucketPlanes[slot], config.build, arena);
        if (!HasUsableRoot(bvh)) {
            throw std::invalid_argument("BucketPartitionCache::Build: bucket " + std::to_string(slot) +
                                        " is degenerate on this mesh (no usable root split)");
        }
        out.trees_.push_back(std::move(bvh));
    }

    // Unit label directions (a label at the centre has no direction and scores 0 everywhere).
    const std::size_t labelCount = labelPositions.size();
    std::vector<Vector3> dirs(labelCount);
    for (std::size_t l = 0; l < labelCount; ++l) {
        const float dx = labelPositions[l].x - center.x;
        const float dy = labelPositions[l].y - center.y;
        const float dz = labelPositions[l].z - center.z;
        const float len = std::sqrt(dx * dx + dy * dy + dz * dz);
        dirs[l] = len > 0.0f ? Vector3{ dx / len, dy / len, dz / len } : Vector3{ 0.0f, 0.0f, 0.0f };
    }

    // Cube map: each cell takes the bucket of the label nearest its centre direction.
    out.cube_.assign(static_cast<std::size_t>(kBucketCubeFaces) * kFaceCells, 0u);
    for (std::uint32_t face = 0; face < kBucketCubeFaces; ++face) {
        for (std::uint32_t j = 0; j < kR; ++j) {
            for (std::uint32_t i = 0; i < kR; ++i) {
                const Vector3 cd = CellDirection(face, i, j);
                float best = -std::numeric_limits<float>::infinity();
                std::size_t bestLabel = 0;
                for (std::size_t l = 0; l < labelCount; ++l) {
                    const float dot = cd.x * dirs[l].x + cd.y * dirs[l].y + cd.z * dirs[l].z;
                    if (dot > best) {
                        best = dot;
                        bestLabel = l;
                    }
                }
                out.cube_[CellIndex(face, i, j)] = labelBuckets[bestLabel];
            }
        }
    }
    return out;
}

std::uint8_t BucketPartitionCache::Lookup(const Camera3D& camera) const noexcept {
    const float dx = camera.position.x - center_.x;
    const float dy = camera.position.y - center_.y;
    const float dz = camera.position.z - center_.z;
    return cube_[CellIndexOf(dx, dy, dz)];
}

std::uint8_t BucketPartitionCache::LookupCell(std::uint32_t face, std::uint32_t i, std::uint32_t j) const noexcept {
    return cube_[CellIndex(face, i, j)];
}

bool BucketPartitionCache::CellInterior(std::uint32_t cellIndex, std::uint8_t slot) const noexcept {
    const std::uint32_t i = cellIndex % kR;
    const std::uint32_t j = (cellIndex / kR) % kR;
    const std::uint32_t face = cellIndex / kFaceCells;
    if (i == 0u || j == 0u || i + 1u >= kR || j + 1u >= kR) return false; // face border: not provably inside
    return cube_[CellIndex(face, i - 1u, j)] == slot && cube_[CellIndex(face, i + 1u, j)] == slot &&
           cube_[CellIndex(face, i, j - 1u)] == slot && cube_[CellIndex(face, i, j + 1u)] == slot;
}

const FlatBVH& BucketPartitionCache::Update(const Camera3D& camera) noexcept {
    ++telemetry_.lookups;
    const float dx = camera.position.x - center_.x;
    const float dy = camera.position.y - center_.y;
    const float dz = camera.position.z - center_.z;
    const std::uint32_t cell = CellIndexOf(dx, dy, dz);
    const std::uint8_t candidate = cube_[cell];

    if (!initialised_) {
        initialised_ = true;
        activeSlot_ = candidate;
        pendingSlot_ = candidate;
        pendingRun_ = 0;
        return trees_[activeSlot_];
    }
    if (candidate == activeSlot_) {
        pendingSlot_ = candidate;
        pendingRun_ = 0;
        return trees_[activeSlot_];
    }

    if (candidate != pendingSlot_) {
        pendingSlot_ = candidate;
        pendingRun_ = 0;
    }
    ++pendingRun_;

    const std::uint32_t required = config_.hysteresisFrames == 0 ? 1u : config_.hysteresisFrames;
    const bool margin = config_.cellMarginFlip && CellInterior(cell, candidate);
    if (pendingRun_ >= required || margin) {
        activeSlot_ = candidate;
        ++telemetry_.flips;
        if (margin && pendingRun_ < required) ++telemetry_.marginFlips;
        pendingRun_ = 0;
    } else {
        ++telemetry_.heldFrames;
    }
    return trees_[activeSlot_];
}

std::size_t BucketPartitionCache::TreeMemoryBytes() const noexcept {
    std::size_t bytes = cube_.size();
    for (const FlatBVH& tree : trees_) {
        bytes += tree.nodes.size() * sizeof(BvhNode) + tree.primIndices.size() * sizeof(std::uint32_t);
    }
    return bytes;
}

} // namespace nosp::spatial
