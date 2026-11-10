// x79_bucket - idea 79: Fibonacci lattice of view directions and one ball of camera positions per (shell, direction).
// Implements FibonacciDirection, BuildBucket, EntryContains and FindEntry of x79_contract.hpp.

#include "x79_contract.hpp"

#include <algorithm>
#include <cmath>
#include <cstddef>
#include <cstdint>
#include <limits>
#include <numbers>
#include <span>
#include <vector>

namespace nosp::x79 {

namespace {

constexpr std::uint32_t kCoverSamples = 65536;

// pi * (3 - sqrt(5)): the golden angle in radians.
const double kGoldenAngle = std::numbers::pi_v<double> * (3.0 - std::sqrt(5.0));

/// Squared distance from the centre of \p entry to \p eye, in double.
[[nodiscard]] double CentreDist2(const BucketEntry& entry, Vector3 eye) noexcept {
    const double dx = static_cast<double>(entry.centre.x) - static_cast<double>(eye.x);
    const double dy = static_cast<double>(entry.centre.y) - static_cast<double>(eye.y);
    const double dz = static_cast<double>(entry.centre.z) - static_cast<double>(eye.z);
    return dx * dx + dy * dy + dz * dz;
}

} // namespace

Vector3 FibonacciDirection(std::uint32_t i, std::uint32_t n) noexcept {
    const double y = 1.0 - (2.0 * static_cast<double>(i) + 1.0) / static_cast<double>(n);
    const double radius = std::sqrt(std::max(0.0, 1.0 - y * y));
    const double azimuth = static_cast<double>(i) * kGoldenAngle;
    return Vector3{ static_cast<float>(radius * std::cos(azimuth)), static_cast<float>(y),
                    static_cast<float>(radius * std::sin(azimuth)) };
}

Bucket BuildBucket(Vector3 target, std::span<const float> shellDistances, std::uint32_t directions, float margin) {
    Bucket bucket;
    bucket.directions = directions;
    if (directions == 0) {
        return bucket;
    }

    // Lattice directions are built once; the build is not a per-frame path.
    std::vector<Vector3> lattice(directions);
    for (std::uint32_t j = 0; j < directions; ++j) {
        lattice[j] = FibonacciDirection(j, directions);
    }

    // Covering radius: for each sample direction, the angle to its nearest lattice direction; keep the largest.
    double covering = 0.0;
    for (std::uint32_t k = 0; k < kCoverSamples; ++k) {
        const Vector3 sample = FibonacciDirection(k, kCoverSamples);
        const double sx = static_cast<double>(sample.x);
        const double sy = static_cast<double>(sample.y);
        const double sz = static_cast<double>(sample.z);

        double best = -std::numeric_limits<double>::infinity();
        for (const Vector3& u : lattice) {
            const double dot = sx * static_cast<double>(u.x) + sy * static_cast<double>(u.y) +
                               sz * static_cast<double>(u.z);
            best = std::max(best, dot);
        }
        best = std::clamp(best, -1.0, 1.0);
        covering = std::max(covering, std::acos(best));
    }
    bucket.coveringRadius = covering;

    // Entries ordered shell, then direction.
    const double marginFactor = 1.0 + static_cast<double>(margin);
    const double tx = static_cast<double>(target.x);
    const double ty = static_cast<double>(target.y);
    const double tz = static_cast<double>(target.z);
    bucket.entries.reserve(shellDistances.size() * static_cast<std::size_t>(directions));
    for (std::size_t s = 0; s < shellDistances.size(); ++s) {
        const double d = static_cast<double>(shellDistances[s]);
        const double radius = 2.0 * d * std::sin(covering / 2.0) * marginFactor;
        for (std::uint32_t j = 0; j < directions; ++j) {
            const Vector3 u = lattice[j];
            const Vector3 centre{
                static_cast<float>(tx + d * static_cast<double>(u.x)),
                static_cast<float>(ty + d * static_cast<double>(u.y)),
                static_cast<float>(tz + d * static_cast<double>(u.z)),
            };
            bucket.entries.push_back(BucketEntry{ centre, static_cast<float>(radius),
                                                  static_cast<std::uint32_t>(s), j });
        }
    }
    return bucket;
}

bool EntryContains(const BucketEntry& entry, Vector3 eye) noexcept {
    const double r = static_cast<double>(entry.radius);
    return CentreDist2(entry, eye) <= r * r;
}

std::int32_t FindEntry(const Bucket& bucket, Vector3 eye) noexcept {
    std::int32_t best = -1;
    double bestDist2 = std::numeric_limits<double>::infinity();
    for (std::size_t i = 0; i < bucket.entries.size(); ++i) {
        const BucketEntry& entry = bucket.entries[i];
        const double dist2 = CentreDist2(entry, eye);
        const double r = static_cast<double>(entry.radius);
        // Strict comparison keeps the lowest index on a tie, since the scan runs in ascending order.
        if (dist2 <= r * r && dist2 < bestDist2) {
            bestDist2 = dist2;
            best = static_cast<std::int32_t>(i);
        }
    }
    return best;
}

} // namespace nosp::x79
