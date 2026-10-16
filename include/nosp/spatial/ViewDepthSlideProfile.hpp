#pragma once

// ViewDepthSlideProfile.hpp -- view-depth-camera-to-object-slide, stages 1 + 3
// (plan_view_depth_camera_to_object_slide.md §1.2 / §4).
//
// The full camera-to-object slide curve of one pose: the forward-axis plane at
// `steps` stations uniform in camera distance (the stations, planes and params
// of ViewDepthFamily(steps, ViewDepthRange::CameraToFar), so the profile and
// the dense family describe the same planes), each scored by the shared scorer
// (OptimalSliceEvaluator::ScoreFixedPlane, the scorer EvaluateFamilies uses)
// or labelled with WHY it cannot be scored. Degenerate stations are kept with
// their reason, never dropped (golden rule 1).
//
// Datagen / report / viewer path, not a per-frame path: it allocates the
// station vector once per call.

#include "nosp/Core.hpp"
#include "nosp/spatial/OptimalSliceEvaluator.hpp"
#include "nosp/spatial/TraversalKernel.hpp"

#include <cstdint>
#include <span>
#include <string>
#include <vector>

namespace nosp::spatial {

/// Why a station has no finite cost. The near side is the builder's h >= 0
/// ("left") side, i.e. the camera side of the plane.
enum class SlideStationReason : std::uint8_t {
    Scored = 0,          ///< Both sides pass the guard; `cost` is finite
    CameraSideEmpty = 1, ///< No triangle on the camera side (plane in front of the object)
    FarSideEmpty = 2,    ///< No triangle on the far side (plane behind the object)
    Guard5pct = 3,       ///< A side is non-empty but under config.minTriangleRatio (5 % default)
    DegenerateCamera = 4,///< The view axis is undefined (ViewDepthInterval::degenerate)
};

/// Stable lower-case name for CSV / reports: "scored", "camera_side_empty",
/// "far_side_empty", "guard_5pct", "degenerate_camera".
[[nodiscard]] const char* SlideStationReasonName(SlideStationReason r) noexcept;

struct ViewDepthSlideStation {
    float distance = 0.0f;  ///< Camera distance of the plane (world units)
    float tObject = 0.0f;   ///< (distance - zNear) / depthExtent; negative in front of the object
    std::uint32_t leftCount = 0;  ///< Camera-side (h >= 0) triangles
    std::uint32_t rightCount = 0; ///< Far-side triangles
    SlideStationReason reason = SlideStationReason::DegenerateCamera;
    float cost = 0.0f;      ///< float(composite) when Scored, else +inf
    std::uint64_t boxTests = 0;
    std::uint64_t triTests = 0;
};

struct ViewDepthSlideProfile {
    std::vector<ViewDepthSlideStation> stations;
    float zNear = 0.0f;
    float zFar = 0.0f;
    float sahCost = 0.0f;   ///< ScoreDefaultSah on the same rays (the baseline)
    std::uint32_t bestIndex = 0; ///< First minimum among Scored stations (strict <)
    float bestDistance = 0.0f;
    float bestTObject = 0.0f;
    float bestCost = 0.0f;  ///< +inf when no station is Scored
    float firstValidDistance = 0.0f; ///< Distance of the first Scored station
    float lastValidDistance = 0.0f;  ///< Distance of the last Scored station
    std::uint32_t scoredCount = 0;
    bool valid = false;     ///< At least one Scored station on a defined view axis
};

/// Profile one pose. `rays` is the pose's cached ray grid; `scratchHits` needs
/// rays.size() entries and `scratchIndices` tris.size(). `steps` >= 1.
[[nodiscard]] ViewDepthSlideProfile ProfileViewDepthSlide(std::span<const Triangle> tris,
                                                          const Camera3D& camera,
                                                          const BoundingBox& sceneBounds,
                                                          std::span<const Ray> rays,
                                                          std::span<RayHit> scratchHits,
                                                          std::span<std::uint32_t> scratchIndices,
                                                          BuildArena& arena,
                                                          const EvaluatorConfig& config = {},
                                                          std::uint32_t steps = 64);

/// CSV header of WriteSlideProfileCsvRows (one line, '\n'-terminated).
[[nodiscard]] std::string SlideProfileCsvHeader();

/// One CSV row per station of `profile`, tagged with `view`:
/// view,station,distance,t_object,left_count,right_count,reason,cost,box_tests,tri_tests,sah_cost.
/// A non-scored station's cost is written as "inf".
[[nodiscard]] std::string SlideProfileCsvRows(std::uint32_t view, const ViewDepthSlideProfile& profile);

/// Header + rows of every profile (view = its index) written to `path`.
/// Returns false (and leaves `err` set) when the file cannot be written.
[[nodiscard]] bool WriteSlideProfileCsv(const std::string& path, std::span<const ViewDepthSlideProfile> profiles,
                                        std::string& err);

} // namespace nosp::spatial
