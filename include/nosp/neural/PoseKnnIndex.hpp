#pragma once

// Shared kNN contract over camera poses (plan_knn_warm_start_split_search.md
// section 4.2, identical in kNN plans A-E). Created by knn-confidence-gate
// (idea 29), the first kNN entry to execute.

#include "nosp/Core.hpp"

#include <array>
#include <cstddef>
#include <cstdint>
#include <limits>
#include <span>
#include <vector>

namespace nosp::neural {

/// Pose key: (u_hat, log(r / R)). u_hat is the unit direction from the object
/// center to the camera, r the camera distance, R the scene radius.
struct PoseKey {
    std::array<float, 4> x{};
};

/// One query hit. Unused slots (fewer keys than k) hold id = kNoHit, dist2 = +inf.
struct KnnHit {
    std::uint32_t id = 0;
    float dist2 = 0.0f;
};

inline constexpr std::uint32_t kNoHit = std::numeric_limits<std::uint32_t>::max();

/// Key of a camera at `position` around `center` with scene radius `sceneRadius`.
/// A camera at the center maps to u_hat = (0, 0, 1). sceneRadius <= 0 is treated as 1.
[[nodiscard]] PoseKey MakePoseKey(Vector3 position, Vector3 center, float sceneRadius) noexcept;

/// Exact k-nearest-neighbour index over pose keys (squared Euclidean distance in R^4).
///
/// Brute force for every size (exact by construction; the KD-tree for more than
/// 4096 keys named in the shared contract is a follow-up, results must stay identical).
class PoseKnnIndex {
public:
    PoseKnnIndex() = default;
    /// Copies the keys. Construction allocates; Query never does.
    explicit PoseKnnIndex(std::span<const PoseKey> keys);

    /// The min(k, Size()) nearest keys to `q`, sorted by dist2 ascending, ties by
    /// id ascending, written to out[0 .. min(k, Size())). Slots [min(k, Size()), k)
    /// are filled with { kNoHit, +inf }. Requires out.size() >= k; with a smaller
    /// span only out.size() hits are written. Returns the number of real hits.
    /// Allocation-free and deterministic (no thread-dependent state).
    std::uint32_t Query(const PoseKey& q, std::uint32_t k, std::span<KnnHit> out) const noexcept;

    [[nodiscard]] std::size_t Size() const noexcept { return keys_.size(); }
    [[nodiscard]] const PoseKey& Key(std::uint32_t id) const noexcept { return keys_[id]; }

private:
    std::vector<PoseKey> keys_;
};

} // namespace nosp::neural
