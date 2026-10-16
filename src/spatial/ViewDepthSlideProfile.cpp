#include "nosp/spatial/ViewDepthSlideProfile.hpp"

#include "nosp/spatial/MeshSplitter.hpp"
#include "nosp/spatial/SplitFamily.hpp"
#include "nosp/spatial/ViewAlignedSplitter.hpp"

#include <cstdio>
#include <fstream>
#include <limits>
#include <numeric>
#include <sstream>

namespace nosp::spatial {

const char* SlideStationReasonName(SlideStationReason r) noexcept {
    switch (r) {
        case SlideStationReason::Scored: return "scored";
        case SlideStationReason::CameraSideEmpty: return "camera_side_empty";
        case SlideStationReason::FarSideEmpty: return "far_side_empty";
        case SlideStationReason::Guard5pct: return "guard_5pct";
        case SlideStationReason::DegenerateCamera: return "degenerate_camera";
    }
    return "unknown";
}

ViewDepthSlideProfile ProfileViewDepthSlide(std::span<const Triangle> tris,
                                            const Camera3D& camera,
                                            const BoundingBox& sceneBounds,
                                            std::span<const Ray> rays,
                                            std::span<RayHit> scratchHits,
                                            std::span<std::uint32_t> scratchIndices,
                                            BuildArena& arena,
                                            const EvaluatorConfig& config,
                                            std::uint32_t steps) {
    constexpr float kInf = std::numeric_limits<float>::infinity();
    ViewDepthSlideProfile profile{};
    profile.bestCost = kInf;
    if (steps == 0) return profile;
    profile.stations.resize(steps);
    for (ViewDepthSlideStation& s : profile.stations) s.cost = kInf;

    const ViewDepthInterval interval = ComputeViewDepthInterval(camera, sceneBounds);
    profile.zNear = interval.zNear;
    profile.zFar = interval.zFar;
    if (interval.degenerate || tris.empty() || rays.empty() || scratchIndices.size() < tris.size() ||
        scratchHits.size() < rays.size()) {
        return profile; // every station stays DegenerateCamera / +inf
    }
    profile.sahCost = OptimalSliceEvaluator::ScoreDefaultSah(tris, rays, scratchHits, arena, config);

    // The dense family's own stations (same distances, tObject and planes).
    const ViewDepthFamily family(steps, ViewDepthRange::CameraToFar);
    std::vector<FamilyCandidate> candidates(steps);
    family.Generate(FamilyContext{ camera, sceneBounds, tris, nullptr, config.minTriangleRatio }, candidates);

    const std::span<std::uint32_t> idx = scratchIndices.first(tris.size());
    const std::uint32_t total = static_cast<std::uint32_t>(tris.size());
    for (std::uint32_t k = 0; k < steps; ++k) {
        ViewDepthSlideStation& s = profile.stations[k];
        const FamilyCandidate& c = candidates[k];
        s.distance = c.params[0];
        s.tObject = c.params[1];
        std::iota(idx.begin(), idx.end(), 0u);
        MeshSplitter::ClassifyTriangles(c.plane, tris, idx, s.leftCount);
        s.rightCount = total - s.leftCount;
        // The scorer's own guard (ScorePlaneOnRays calls ValidateSplit with the
        // same counts and ratio), so the reason is the scorer's verdict.
        switch (MeshSplitter::ValidateSplit(s.leftCount, s.rightCount, config.minTriangleRatio)) {
            case SplitReject::None: s.reason = SlideStationReason::Scored; break;
            case SplitReject::LeftEmpty: s.reason = SlideStationReason::CameraSideEmpty; break;
            case SplitReject::RightEmpty: s.reason = SlideStationReason::FarSideEmpty; break;
            case SplitReject::LeftTooSmall:
            case SplitReject::RightTooSmall: s.reason = SlideStationReason::Guard5pct; break;
            case SplitReject::EmptyParent: s.reason = SlideStationReason::DegenerateCamera; break;
        }
        if (s.reason != SlideStationReason::Scored) continue;
        const OptimalSliceEvaluator::FixedPlaneScore score =
            OptimalSliceEvaluator::ScoreFixedPlane(tris, c.plane, rays, scratchHits, scratchIndices, arena, config);
        if (!score.valid) { // unreachable while ScoreFixedPlane and ValidateSplit agree
            s.reason = SlideStationReason::Guard5pct;
            continue;
        }
        s.cost = static_cast<float>(score.composite);
        s.boxTests = score.boxTests;
        s.triTests = score.triTests;
        if (profile.scoredCount == 0) profile.firstValidDistance = s.distance;
        profile.lastValidDistance = s.distance;
        ++profile.scoredCount;
        if (s.cost < profile.bestCost) { // strict: first minimum wins (EvaluateFamilies' rule)
            profile.bestCost = s.cost;
            profile.bestIndex = k;
            profile.bestDistance = s.distance;
            profile.bestTObject = s.tObject;
        }
    }
    profile.valid = profile.scoredCount > 0;
    return profile;
}

std::string SlideProfileCsvHeader() {
    return "view,station,distance,t_object,left_count,right_count,reason,cost,box_tests,tri_tests,sah_cost\n";
}

std::string SlideProfileCsvRows(std::uint32_t view, const ViewDepthSlideProfile& profile) {
    std::ostringstream os;
    char buf[320];
    for (std::size_t k = 0; k < profile.stations.size(); ++k) {
        const ViewDepthSlideStation& s = profile.stations[k];
        char cost[32];
        if (s.reason == SlideStationReason::Scored) {
            std::snprintf(cost, sizeof(cost), "%.9g", double(s.cost));
        } else {
            std::snprintf(cost, sizeof(cost), "inf");
        }
        std::snprintf(buf, sizeof(buf), "%u,%zu,%.9g,%.9g,%u,%u,%s,%s,%llu,%llu,%.9g\n", view, k,
                      double(s.distance), double(s.tObject), s.leftCount, s.rightCount,
                      SlideStationReasonName(s.reason), cost, static_cast<unsigned long long>(s.boxTests),
                      static_cast<unsigned long long>(s.triTests), double(profile.sahCost));
        os << buf;
    }
    return os.str();
}

bool WriteSlideProfileCsv(const std::string& path, std::span<const ViewDepthSlideProfile> profiles,
                          std::string& err) {
    std::ofstream out(path, std::ios::binary | std::ios::trunc);
    if (!out) {
        err = "cannot open " + path + " for writing";
        return false;
    }
    out << SlideProfileCsvHeader();
    for (std::size_t v = 0; v < profiles.size(); ++v) {
        out << SlideProfileCsvRows(static_cast<std::uint32_t>(v), profiles[v]);
    }
    out.flush();
    if (!out) {
        err = "write failed: " + path;
        return false;
    }
    return true;
}

} // namespace nosp::spatial
