// Pose key and exact brute-force kNN index for knn-confidence-gate (idea 29,
// .ignore/implementation/plan_knn_confidence_gate.md), following the shared kNN
// contract in plan_knn_warm_start_split_search.md section 4.2.

#include "nosp/neural/PoseKnnIndex.hpp"

#include <algorithm>
#include <cmath>
#include <cstddef>
#include <limits>
#include <span>

namespace nosp::neural {
namespace {

constexpr float kMinRadius = 1e-12f;

/// Squared Euclidean distance in R^4.
float SquaredDistance(const PoseKey& a, const PoseKey& b) noexcept {
    const float d0 = a.x[0] - b.x[0];
    const float d1 = a.x[1] - b.x[1];
    const float d2 = a.x[2] - b.x[2];
    const float d3 = a.x[3] - b.x[3];
    return d0 * d0 + d1 * d1 + d2 * d2 + d3 * d3;
}

/// Strict order on (dist2, id): smaller distance first, ties by smaller id.
bool Precedes(float dist2, std::uint32_t id, const KnnHit& other) noexcept {
    return dist2 < other.dist2 || (dist2 == other.dist2 && id < other.id);
}

} // namespace

PoseKey MakePoseKey(Vector3 position, Vector3 center, float sceneRadius) noexcept {
    const float dx = position.x - center.x;
    const float dy = position.y - center.y;
    const float dz = position.z - center.z;
    const float r = std::sqrt(dx * dx + dy * dy + dz * dz);

    PoseKey key;
    if (std::isfinite(r) && r > 0.0f) {
        key.x[0] = dx / r;
        key.x[1] = dy / r;
        key.x[2] = dz / r;
    } else {
        // Camera at the center, or a non-finite offset: fixed direction (0, 0, 1).
        key.x[0] = 0.0f;
        key.x[1] = 0.0f;
        key.x[2] = 1.0f;
    }

    // Non-finite distances are clamped to the same floor as zero so the log stays finite.
    const float rClamped = std::isfinite(r) ? std::max(r, kMinRadius) : kMinRadius;
    const float scale = sceneRadius > 0.0f ? sceneRadius : 1.0f;
    key.x[3] = std::log(rClamped / scale);
    return key;
}

PoseKnnIndex::PoseKnnIndex(std::span<const PoseKey> keys)
    : keys_(keys.begin(), keys.end()) {}

std::uint32_t PoseKnnIndex::Query(const PoseKey& q, std::uint32_t k, std::span<KnnHit> out) const noexcept {
    if (k == 0 || out.empty()) {
        return 0;
    }

    // Slots that receive hits; the sorted top list lives directly in out[0 .. slots).
    const std::size_t slots = std::min<std::size_t>(k, out.size());
    std::size_t filled = 0;

    // Keys are visited in ascending id order, so an equal-distance newcomer never
    // displaces an earlier key: the insertion below keeps ties ordered by id.
    for (std::size_t i = 0; i < keys_.size(); ++i) {
        const auto id = static_cast<std::uint32_t>(i);
        const float dist2 = SquaredDistance(q, keys_[i]);

        std::size_t pos = 0;
        if (filled < slots) {
            pos = filled++;
        } else if (Precedes(dist2, id, out[slots - 1])) {
            pos = slots - 1;  // overwrites the current worst hit
        } else {
            continue;
        }

        while (pos > 0 && Precedes(dist2, id, out[pos - 1])) {
            out[pos] = out[pos - 1];
            --pos;
        }
        out[pos] = KnnHit{ id, dist2 };
    }

    constexpr float kInf = std::numeric_limits<float>::infinity();
    for (std::size_t j = filled; j < slots; ++j) {
        out[j] = KnnHit{ kNoHit, kInf };
    }
    return static_cast<std::uint32_t>(filled);
}

} // namespace nosp::neural
