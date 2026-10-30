// Directional Scene Buckets (idea 34), Stage 2 Item 4: counted ray + culling cost of a tree on a face workload.
// The scorer never counts anything itself: rays go through TraceRaySet, culling through QueryCountedTree.
#include "nosp/dsb/DsbScorer.hpp"

#include <algorithm>
#include <limits>

namespace nosp::dsb {

FaceScore ScoreFace(const spatial::FlatBVH& tree, std::span<const spatial::Triangle> tris, const FaceWorkload& w,
                    DsbScratch& scratch) {
    FaceScore s;
    const std::size_t poses = w.poses.size();
    s.poses = static_cast<std::uint32_t>(poses);
    // Any refusal leaves ok = false and NaN costs: a consumer that ignores `ok` sees a non-finite cost (the
    // collector treats that as a refused candidate) instead of a plausible-looking partial mean.
    const auto refuse = [&s]() {
        constexpr double kNaN = std::numeric_limits<double>::quiet_NaN();
        s.rayComposite = kNaN;
        s.cullTests = kNaN;
        s.ok = false;
        return s;
    };
    if (poses == 0 || tree.nodes.empty()) return refuse();
    // The workload must cover every pose, otherwise dividing by the full pose count would under-report.
    if (w.raysPerPose == 0 || w.rays.size() < poses * w.raysPerPose || w.frusta.size() < poses) return refuse();

    // ---- rays ----
    double rayCostSum = 0.0;
    const std::size_t rayPoses = poses;
    for (std::size_t i = 0; i < rayPoses; ++i) {
        const spatial::TraversalStats ts = spatial::TraceRaySet(tree, tris, w.PoseRays(i));
        s.boxTests += ts.boxTests;
        s.triTests += ts.triTests;
        rayCostSum += spatial::CompositeTraversalCost(ts);
    }
    s.rayComposite = rayCostSum / static_cast<double>(poses);

    // ---- culling: export once per tree, query per pose frustum ----
    if (!spatial::ExportFlatBvh(tree, scratch.counted).ok()) return refuse();
    spatial::ComputeTriangleBounds(tris, scratch.objectBoxes);
    scratch.cull.Reserve(scratch.counted, tris.size());
    scratch.visible.resize(tris.size());
    for (std::size_t i = 0; i < poses; ++i) {
        spatial::CullStats cs;
        std::uint32_t visibleCount = 0;
        spatial::QueryCountedTree<true>(scratch.counted, scratch.objectBoxes, w.frusta[i], scratch.cull,
                                        scratch.visible, visibleCount, &cs);
        s.nodeTests += cs.nodeTests;
        s.objectTests += cs.objectTests;
    }
    s.cullTests = static_cast<double>(s.nodeTests + s.objectTests) / static_cast<double>(poses);
    s.ok = true;
    return s;
}

} // namespace nosp::dsb
