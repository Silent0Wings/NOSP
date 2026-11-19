#pragma once

// Seeded perturbed runs of a nominal camera path (regime R2) and the
// half-frame held-out path (regime R1) for the path segment swap scheduler
// (plan_path_segment_swap_scheduler.md Stage 1 Item 6, D5).

#include "nosp/camera/OrbitRig.hpp"

#include <cstdint>
#include <span>
#include <vector>

namespace nosp::spatial {

struct PerturbConfig {
    float speedMin = 0.5f;       ///< Speed multiplier range (piecewise constant per speed block)
    float speedMax = 2.0f;
    std::uint32_t speedBlocks = 16;  ///< Number of equal nominal-time blocks with one speed each
    float lateralMax = 0.25f;    ///< Max lateral offset as a fraction of meshRadius
    float lookJitterDeg = 8.0f;  ///< Max angle between the perturbed and nominal view direction
};

/// One perturbed run. The run re-times the nominal path: within speed block
/// b the camera advances along the nominal frame index at speed s_b in
/// [speedMin, speedMax] nominal frames per output frame; positions, targets
/// and ups are linearly interpolated between nominal frames (up re-normalized).
/// The run ends when it reaches the last nominal frame (the last output pose
/// is sampled there and perturbed like every other pose). A smooth seeded lateral offset (perpendicular to the
/// view direction, |offset| <= lateralMax * meshRadius) moves position and
/// target together; a seeded look jitter rotates the target about the
/// position by <= lookJitterDeg. Same seed -> identical output. Each output
/// pose has index = output frame, a rebuilt Camera3D (fovy and projection
/// copied from the nominal pose), radius = |position - target|, and
/// azimuth/elevation recomputed from (position - target).
/// Empty input -> empty output; one pose -> that pose (no motion).
/// When `nominalFrameU` is non-null it receives, per output pose, the nominal
/// (fractional) frame index the pose was sampled at, so a run can be mapped to
/// the nominal segmentation by arc position (PathSegmentation::FromFrameSegments).
[[nodiscard]] std::vector<camera::OrbitPose> PerturbPath(std::span<const camera::OrbitPose> nominal,
                                                         float meshRadius, const PerturbConfig& cfg,
                                                         std::uint64_t seed,
                                                         std::vector<float>* nominalFrameU = nullptr);

/// R1 held-out path: F-1 poses at the midpoints of consecutive nominal
/// frames (position and target lerp at 0.5, up normalized-lerp, Camera3D
/// rebuilt, index = f). No midpoint equals a nominal pose unless two
/// consecutive nominal poses are identical. Fewer than 2 poses -> empty.
[[nodiscard]] std::vector<camera::OrbitPose> HalfFramePath(std::span<const camera::OrbitPose> nominal);

} // namespace nosp::spatial
