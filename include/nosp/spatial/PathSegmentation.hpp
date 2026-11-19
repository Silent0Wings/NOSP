#pragma once

// Path segmentation for the path segment swap scheduler
// (plan_path_segment_swap_scheduler.md Stage 1 Item 1, Stage 2 Item 1).
//
// An ordered camera path (pose file, ReadPosesCsv) is cut into N contiguous
// frame ranges of equal arc length. The arc of a frame step is
//   |p_f - p_{f-1}| + angularWeight * meshRadius * angle(d_f, d_{f-1})
// where d is the unit view direction (target - position), so a pure in-place
// rotation still advances the arc. Segment boundaries are the N equal arc
// quantiles; every segment holds at least one frame (F < N is refused).

#include "nosp/camera/OrbitRig.hpp"

#include <array>
#include <cstdint>
#include <span>
#include <string>
#include <vector>

namespace nosp::spatial {

struct SegmentationConfig {
    std::uint32_t segments = 64;  ///< N (D1 default; swept over {32, 64, 128})
    float angularWeight = 1.0f;   ///< Weight of the angular term, scaled by meshRadius
};

struct PathSegment {
    std::uint32_t firstFrame = 0;  ///< First frame index of the segment
    std::uint32_t frameCount = 0;  ///< >= 1
    float arcStart = 0.0f;         ///< Normalized arc position [0, 1] of the first frame
    float arcEnd = 0.0f;           ///< Normalized arc position of the segment's end boundary
};

class PathSegmentation {
public:
    /// Cuts `poses` into cfg.segments equal-arc segments. Returns false with
    /// `err` (and leaves `out` empty) when poses.size() < cfg.segments,
    /// cfg.segments == 0, meshRadius <= 0 or not finite, or any pose is
    /// non-finite. A path with zero total arc (all poses identical) is cut
    /// by frame index instead (equal frame counts, remainder to the last).
    [[nodiscard]] static bool Build(std::span<const camera::OrbitPose> poses, float meshRadius,
                                    const SegmentationConfig& cfg, PathSegmentation& out, std::string& err);

    /// Builds a segmentation from an explicit per-frame segment table, for a
    /// run that reuses another path's segments by arc position (a perturbed
    /// run: frame f belongs to nominal.SegmentOfArc(arc of f)). `frameSegment`
    /// must be non-decreasing with every segment in [0, segments) holding at
    /// least one frame; `frameArc` (same size, values in [0, 1]) becomes
    /// FrameArc(). arcStart / arcEnd come from frameArc like Build. False with
    /// `err` (and `out` empty) otherwise. The fingerprint covers both tables.
    [[nodiscard]] static bool FromFrameSegments(std::span<const std::uint32_t> frameSegment,
                                                std::span<const float> frameArc, std::uint32_t segments,
                                                PathSegmentation& out, std::string& err);

    [[nodiscard]] std::span<const PathSegment> Segments() const noexcept { return segments_; }
    [[nodiscard]] std::uint32_t SegmentCount() const noexcept { return static_cast<std::uint32_t>(segments_.size()); }
    [[nodiscard]] std::uint32_t FrameCount() const noexcept { return static_cast<std::uint32_t>(frameToSegment_.size()); }

    /// O(1) table lookup. Precondition: frame < FrameCount().
    [[nodiscard]] std::uint32_t SegmentOfFrame(std::uint32_t frame) const noexcept;

    /// Segment containing normalized arc position `arc01` (clamped to [0, 1];
    /// 1 maps to the last segment). Used by perturbed runs and replays by arc
    /// position, so n_x / n_y mean the same place on the path in every run.
    [[nodiscard]] std::uint32_t SegmentOfArc(float arc01) const noexcept;

    /// Normalized arc position [0, 1] of each frame (frame 0 = 0, last = 1;
    /// all zero for a zero-arc path).
    [[nodiscard]] std::span<const float> FrameArc() const noexcept { return frameArc_; }

    /// SHA-256 over the canonical little-endian bytes of the poses
    /// (position, target, up as float32), the config and the segment table.
    [[nodiscard]] std::array<std::uint8_t, 32> Fingerprint() const noexcept { return fingerprint_; }

private:
    std::vector<PathSegment> segments_;
    std::vector<std::uint32_t> frameToSegment_;
    std::vector<float> frameArc_;
    std::array<std::uint8_t, 32> fingerprint_{};
};

} // namespace nosp::spatial
