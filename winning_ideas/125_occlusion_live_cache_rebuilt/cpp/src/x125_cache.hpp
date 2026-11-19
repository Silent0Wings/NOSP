#pragma once

// Idea 125 (header-only): the ball cache of one live arm. A slot holds the draw ranges (one per kept cell run) of the camera
// position where it was filled, and the ball around that position inside which those ranges stay valid. A HIT is a camera inside
// a stored ball (no same-cell key test: audit CODE-01). A MISS takes a free slot or evicts the least recently used one (LRU).
// Plan: .ignore/implementation/plan_occlusion_live_cache_rebuilt.md, section 3.
//
// Storage is reserved in the constructor (one count and one offset per group per slot). Find, Victim, Store and the table
// accessors allocate nothing, so they are safe inside the timed loop.

#include <cmath>
#include <cstddef>
#include <cstdint>
#include <vector>

namespace nosp::x125 {

/// The live ball around a camera: the ball radius of idea 99's rule (scale x 2 x distance x sin(covering / 2) x (1 + margin)).
inline double BallRadius(double distanceToRig, double coveringRadiusRad, double margin, double scale) noexcept {
    return scale * 2.0 * distanceToRig * std::sin(0.5 * coveringRadiusRad) * (1.0 + margin);
}

/// True when the point lies inside the closed ball (centre, radius): the hit rule of this idea.
inline bool BallHolds(double cx, double cy, double cz, double radius, double x, double y, double z) noexcept {
    const double dx = x - cx;
    const double dy = y - cy;
    const double dz = z - cz;
    return dx * dx + dy * dy + dz * dz <= radius * radius;
}

class BallCache {
public:
    BallCache(std::size_t slots, std::size_t groups)
        : slots_(slots),
          groups_(groups),
          used_(slots, 0),
          cx_(slots, 0.0),
          cy_(slots, 0.0),
          cz_(slots, 0.0),
          radius_(slots, 0.0),
          ranges_(slots, 0),
          keptTriangles_(slots, 0),
          lastUse_(slots, 0),
          counts_(slots * groups, 0),
          offsets_(slots * groups, nullptr) {}

    /// A used slot whose ball holds the point (touched, so it is the most recent), or -1 for a miss. \p hint (the slot the arm
    /// drew last, or -1) is tested FIRST (rework 2026-11-16): a camera that moves smoothly is nearly always still inside the ball
    /// it was in, so the typical hit costs one ball test instead of a scan of every slot. Without a hit there, the first used
    /// slot whose ball holds the point wins, as before.
    [[nodiscard]] int Find(double x, double y, double z, int hint = -1) noexcept {
        if (hint >= 0 && static_cast<std::size_t>(hint) < slots_) {
            const auto h = static_cast<std::size_t>(hint);
            if (used_[h] != 0 && BallHolds(cx_[h], cy_[h], cz_[h], radius_[h], x, y, z)) {
                lastUse_[h] = ++tick_;
                return hint;
            }
        }
        for (std::size_t s = 0; s < slots_; ++s) {
            if (used_[s] != 0 && BallHolds(cx_[s], cy_[s], cz_[s], radius_[s], x, y, z)) {
                lastUse_[s] = ++tick_;
                return static_cast<int>(s);
            }
        }
        return -1;
    }

    /// The slot a miss fills: the first unused slot, else the least recently used one. -1 when there are no slots.
    [[nodiscard]] int Victim() const noexcept {
        if (slots_ == 0) return -1;
        std::size_t best = 0;
        for (std::size_t s = 0; s < slots_; ++s) {
            if (used_[s] == 0) return static_cast<int>(s);
            if (lastUse_[s] < lastUse_[best]) best = s;
        }
        return static_cast<int>(best);
    }

    /// Marks slot \p s as holding the ranges of the ball (centre x,y,z, radius) with \p ranges ranges and \p keptTriangles.
    void Store(int s, double x, double y, double z, double radius, int ranges, std::size_t keptTriangles) noexcept {
        const auto i = static_cast<std::size_t>(s);
        used_[i] = 1;
        cx_[i] = x;
        cy_[i] = y;
        cz_[i] = z;
        radius_[i] = radius;
        ranges_[i] = ranges;
        keptTriangles_[i] = keptTriangles;
        lastUse_[i] = ++tick_;
    }

    /// Writable range table of slot \p s (groups entries): counts and offsets, filled by FillRanges before Store.
    [[nodiscard]] int* Counts(int s) noexcept { return counts_.data() + static_cast<std::size_t>(s) * groups_; }
    [[nodiscard]] const void** Offsets(int s) noexcept { return offsets_.data() + static_cast<std::size_t>(s) * groups_; }

    [[nodiscard]] const int* CountsOf(int s) const noexcept { return counts_.data() + static_cast<std::size_t>(s) * groups_; }
    [[nodiscard]] const void* const* OffsetsOf(int s) const noexcept {
        return offsets_.data() + static_cast<std::size_t>(s) * groups_;
    }
    [[nodiscard]] int RangesOf(int s) const noexcept { return ranges_[static_cast<std::size_t>(s)]; }
    [[nodiscard]] std::size_t KeptTrianglesOf(int s) const noexcept { return keptTriangles_[static_cast<std::size_t>(s)]; }

    [[nodiscard]] std::size_t Slots() const noexcept { return slots_; }
    [[nodiscard]] std::size_t Used() const noexcept {
        std::size_t n = 0;
        for (const std::uint8_t u : used_) n += u;
        return n;
    }

    /// Empties the cache (the warm-up miss is removed before the timed loop, so the loop starts with the cache as the flow
    /// describes it).
    void Clear() noexcept {
        for (std::size_t s = 0; s < slots_; ++s) used_[s] = 0;
        tick_ = 0;
    }

private:
    std::size_t slots_;
    std::size_t groups_;
    std::vector<std::uint8_t> used_;
    std::vector<double> cx_;
    std::vector<double> cy_;
    std::vector<double> cz_;
    std::vector<double> radius_;
    std::vector<int> ranges_;
    std::vector<std::size_t> keptTriangles_;
    std::vector<std::uint64_t> lastUse_;
    std::vector<int> counts_;
    std::vector<const void*> offsets_;
    std::uint64_t tick_ = 0;
};

} // namespace nosp::x125
