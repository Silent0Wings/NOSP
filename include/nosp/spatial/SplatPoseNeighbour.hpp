#pragma once

// Nearest spatial neighbour of a camera pose within a held-out view set (backlog
// entry `gaussian-splat-view-culling`, sub-task `splat-smooth-path-b1`).
//
// WHY THIS EXISTS. The B1 "previous-pose reuse" baseline must reuse the cutoff
// of a pose that is genuinely close in space. Fibonacci-adjacent view ids are
// NOT spatial neighbours, so "the previous row" is a teleport. B1 ring instead
// reuses the oracle cutoff of the held-out view whose pose is nearest by
// squared distance of (position, target), ties broken by the lowest index.

#include <array>
#include <cstddef>
#include <limits>
#include <span>

namespace nosp::spatial {

struct SplatPoseKey {
    std::array<float, 3> pos{};
    std::array<float, 3> tgt{};
};

inline constexpr std::size_t kNoPoseNeighbour = std::numeric_limits<std::size_t>::max();

[[nodiscard]] inline double SplatPoseDistanceSq(const SplatPoseKey& a, const SplatPoseKey& b) {
    double d = 0.0;
    for (std::size_t k = 0; k < 3; ++k) {
        const double dp = static_cast<double>(a.pos[k]) - static_cast<double>(b.pos[k]);
        const double dt = static_cast<double>(a.tgt[k]) - static_cast<double>(b.tgt[k]);
        d += dp * dp + dt * dt;
    }
    return d;
}

/// Index of the pose nearest to poses[i] excluding i itself; kNoPoseNeighbour when
/// fewer than two poses (or i out of range).
[[nodiscard]] inline std::size_t NearestPoseNeighbour(std::span<const SplatPoseKey> poses, std::size_t i) {
    if (poses.size() < 2 || i >= poses.size()) {
        return kNoPoseNeighbour;
    }
    std::size_t best = kNoPoseNeighbour;
    double bestD = std::numeric_limits<double>::infinity();
    for (std::size_t j = 0; j < poses.size(); ++j) {
        if (j == i) {
            continue;
        }
        const double d = SplatPoseDistanceSq(poses[i], poses[j]);
        if (d < bestD) {
            bestD = d;
            best = j;
        }
    }
    return best;
}

} // namespace nosp::spatial
