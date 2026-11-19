#pragma once

// Idea 107 (learned depth slicing of the camera-aligned light clusters): the clustered binning of one view, on one thread.
// Plan: .ignore/implementation/plan_clustered_depth_slices.md, sections 3.3 and 3.5. The formulas are those of
// scripts/clustered_depth_slices_core.py (slice_edges, slice_range, light_tests): a light overlaps slice k when
// z + r >= edges[k] and z - r <= edges[k + 1]; the tiles of its projected box, clipped to the screen; the whole screen when
// the camera is inside its sphere. Lights that are behind the camera or off the screen are skipped (they cost nothing).
//
// Two parts, so that only what differs between the arms is timed:
//   PrepareView  the view transform of every light on the screen and its tile range. It depends on the view and the grid
//                only, is the same for every arm of the view, and runs outside the timed loop.
//   Binner::Run  per arm (near, far, gamma): the slice edges, then per light a binary search of its slice range and the
//                counter increments. Timed. Summarise() reads the counters (empty, overfull, occupied); it runs untimed.
// Zero allocation in Run(): the edge and counter buffers are sized by Reserve(); PrepareView sizes its own vectors.

#include <cstddef>
#include <cstdint>
#include <vector>

namespace nosp::x107 {

struct Vec3 {
    double x = 0.0;
    double y = 0.0;
    double z = 0.0;
};

/// A world-space light: centre and radius.
struct Light {
    double x = 0.0;
    double y = 0.0;
    double z = 0.0;
    double r = 0.0;
};

/// A camera pose as idea 95's poses.csv gives it (position, target, up, vertical fov in degrees).
struct Pose {
    Vec3 camera{};
    Vec3 target{};
    Vec3 up{};
    double fovyDeg = 45.0;
};

/// The counts of one binning, read by Summarise() after the timed loop: light tests (cluster memberships), the clusters with
/// no light (empty), more than the capacity (overfull), and at least one light (occupied).
struct BinCounts {
    std::uint64_t tests = 0;
    std::uint32_t empty = 0;
    std::uint32_t overfull = 0;
    std::uint32_t occupied = 0;
};

/// The arm-independent part of one view: for each light on the screen, its depth interval [zLo, zHi] and its tile range.
struct PreparedView {
    std::vector<double> zLo;
    std::vector<double> zHi;
    std::vector<int> tx0;
    std::vector<int> tx1;
    std::vector<int> ty0;
    std::vector<int> ty1;

    /// Lights kept (on the screen and in front of the camera).
    [[nodiscard]] std::size_t Count() const noexcept { return zLo.size(); }
};

/// Transforms the lights into \p out for one view on a tilesX x tilesY grid, keeping only those on the screen. aspect is
/// width / height.
void PrepareView(const Pose& pose, const Light* lights, std::size_t count, std::uint32_t tilesX, std::uint32_t tilesY,
                 double aspect, PreparedView& out);

class Binner {
public:
    /// Sizes the edge and counter buffers for the grid. Call once, before any Run().
    void Reserve(std::uint32_t slices, std::uint32_t tilesX, std::uint32_t tilesY, std::uint32_t capacity);

    /// Bins the prepared view with the slices of [zNear, zFar] and exponent gamma (edges z_k = zNear * (zFar / zNear) **
    /// ((k / K) ** gamma)). Fills the counters and returns the number of light tests (timed by the caller).
    std::uint64_t Run(const PreparedView& view, double zNear, double zFar, double gamma);

    /// Reads the counters left by the last Run(): fills empty, overfull, occupied and tests (untimed).
    void Summarise(BinCounts& out) const;

    [[nodiscard]] std::uint32_t Slices() const noexcept { return slices_; }

private:
    std::uint32_t slices_ = 0;
    std::uint32_t tilesX_ = 0;
    std::uint32_t tilesY_ = 0;
    std::uint32_t capacity_ = 0;
    std::vector<double> edges_;          // slices + 1
    std::vector<std::uint32_t> counts_;  // slices x tiles
};

/// The view-space frame (forward, right, up) of a pose, the same formulas as the Python core's view_frame.
void ViewFrame(const Pose& pose, Vec3& forward, Vec3& right, Vec3& up);

/// Hand case used by --self-check: one light at depth 1.5, radius 0.1, one slice [1, 2], a 2 x 2 screen. Returns true
/// when the counts are tests 4, empty 0, and overfull 4 with capacity 0.
[[nodiscard]] bool SelfCheck();

} // namespace nosp::x107
