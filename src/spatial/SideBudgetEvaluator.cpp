// nosp_pred_eval side_budget mode (measured-prediction-evaluator). See
// EvaluateSideBudgetPredictions in PredictionEvaluator.hpp. The structure of
// every (dNear, dFar) pair is rebuilt exactly as nosp_depth_budget_sweep mode A
// builds it (labeler with per-side budgets -> SidedSplitBuilder) and traced with
// the labels' cost; nothing is read from a stored cost except the SAH parity.

#include "nosp/camera/ViewpointMetricProfiler.hpp"
#include "nosp/spatial/HierarchicalLabeler.hpp"
#include "nosp/spatial/PredictionEvaluatorDetail.hpp"
#include "nosp/spatial/SidedSplitBuilder.hpp"

#include <array>
#include <cmath>
#include <limits>
#include <map>

namespace nosp::spatial {

namespace {

constexpr std::uint32_t kBudgets = kSideBudgetMax + 1;

/// Measured cost of one (dn, df) cell; false when the pair has no usable tree.
bool ScoreBudgetCell(std::span<const Triangle> tris, const camera::OrbitPose& pose, const BoundingBox& bounds,
                     std::span<const Ray> rays, std::vector<RayHit>& hits, BuildArena& arena,
                     const EvaluatorConfig& cfg, std::uint32_t dn, std::uint32_t df, float& cost) {
    HierarchicalLabelerConfig lcfg;
    lcfg.evaluator = cfg;
    lcfg.minTriangleRatio = cfg.minTriangleRatio;
    lcfg.nearDepth = dn;
    lcfg.farDepth = df;
    const HierarchicalLabel label =
        HierarchicalLabeler::LabelViewpointWithCachedRays(tris, pose.camera, bounds, rays, lcfg);
    if (!label.valid || label.nodes.empty() || label.nodes[0].isLeaf || label.nodes[0].axis < 0 ||
        label.nodes[0].axis > 2) {
        return false;
    }
    const SplitPlane rootPlane = SplitPlane::AxisAligned(label.nodes[0].axis, bounds, label.nodes[0].t);
    const std::vector<SplitConstrainedBuilder::PlaneNode> table = SidedSplitBuilder::PlaneTableFromLabel(label);
    BuildConfig build = cfg.buildConfig;
    build.minTriangleRatio = cfg.minTriangleRatio;
    const SideBuildConfig sideCfg{ build, build };
    SideInfo info{};
    const FlatBVH bvh = SidedSplitBuilder::BuildWithSplitSided(tris, rootPlane, pose.camera, sideCfg, table, arena, &info);
    if (info.degenerateRoot || !HasUsableRoot(bvh)) return false;
    camera::ViewpointProfilerConfig prof;
    prof.gridResolution = cfg.rayGridResolution;
    prof.aspectRatio = cfg.aspectRatio;
    prof.ct = cfg.ct;
    prof.ci = cfg.ci;
    hits.assign(rays.size(), RayHit{});
    cost = float(camera::ViewpointMetricProfiler::ProfileViewpoint(bvh, tris, rays, hits, prof).primaryCost);
    return true;
}

} // namespace

PredEvalStatus EvaluateSideBudgetPredictions(const std::filesystem::path& labels, std::span<const Triangle> tris,
                                             const PredictionsCsv& csv, const PredEvalOptions& opts,
                                             std::vector<ViewScore>& perView, PredEvalReport& report,
                                             std::string& err) {
    report = PredEvalReport{};
    report.mode = "side_budget";
    report.requiredEta = opts.requiredEta;
    report.minHeadroomPct = opts.minHeadroomPct;
    perView.clear();
    if (csv.mode != PredictionMode::SideBudget) {
        err = "EvaluateSideBudgetPredictions needs a mode=side_budget predictions CSV";
        return PredEvalStatus::ModeUnavailable;
    }
    detail::LabelContext lc;
    if (const PredEvalStatus st = detail::LoadLabelContext(labels, tris, lc, err); st != PredEvalStatus::Ok) return st;

    std::map<std::uint32_t, SideBudgetPrediction> byView;
    for (const SideBudgetPrediction& r : csv.sideRows) {
        if (r.viewId >= lc.recs.size()) {
            err = "prediction for view " + std::to_string(r.viewId) + " but the labels have " +
                  std::to_string(lc.recs.size()) + " views";
            return PredEvalStatus::IoError;
        }
        if (r.dNear > kSideBudgetMax || r.dFar > kSideBudgetMax) {
            err = "view " + std::to_string(r.viewId) + " budget (" + std::to_string(r.dNear) + "," +
                  std::to_string(r.dFar) + ") outside 0..3";
            return PredEvalStatus::IoError;
        }
        if (!byView.emplace(r.viewId, r).second) {
            err = "duplicate row for view " + std::to_string(r.viewId);
            return PredEvalStatus::IoError;
        }
    }

    const EvaluatorConfig& cfg = lc.cfg;
    std::vector<Ray> rays;
    std::vector<RayHit> hits;
    BuildArena arena;
    arena.Reserve(std::uint32_t(tris.size()));
    detail::ReportAcc acc;
    for (const auto& [view, p] : byView) {
        const camera::OrbitPose& pose = lc.poses[view];
        rays.clear();
        camera::ViewpointMetricProfiler::GenerateRayGrid(pose.camera, cfg.rayGridResolution, cfg.aspectRatio, rays, 0);
        hits.assign(rays.size(), RayHit{});
        ViewScore s;
        s.viewId = view;
        s.sahCostDataset = lc.recs[view].sahCost;
        s.sahCostRebuilt = OptimalSliceEvaluator::ScoreDefaultSah(tris, rays, hits, arena, cfg);
        if (!detail::CheckSahParity(s, opts, report, err)) return PredEvalStatus::ParityRefused;

        // Oracle: the cheapest of the 16 budget pairs, measured the same way.
        float best = std::numeric_limits<float>::infinity();
        float predicted = 0.0f;
        bool predValid = false;
        for (std::uint32_t dn = 0; dn < kBudgets; ++dn) {
            for (std::uint32_t df = 0; df < kBudgets; ++df) {
                float c = 0.0f;
                if (!ScoreBudgetCell(tris, pose, lc.prov.sceneBounds, rays, hits, arena, cfg, dn, df, c)) continue;
                if (c < best) best = c;
                if (dn == p.dNear && df == p.dFar) {
                    predicted = c;
                    predValid = true;
                }
            }
        }
        s.optCost = std::isfinite(best) ? best : s.sahCostRebuilt;
        if (predValid) {
            s.predCost = predicted;
        } else {
            s.predCost = s.sahCostRebuilt; // no root plane / degenerate root: the SAH fallback
            s.degenerate = true;
            ++report.degenerateCount;
        }
        acc.Add(s, opts, report);
        perView.push_back(s);
    }
    acc.Finish(report, perView.size(), opts);
    return PredEvalStatus::Ok;
}

} // namespace nosp::spatial
