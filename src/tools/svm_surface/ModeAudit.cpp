// nosp_svm_surface audit — G1c curvature headroom (plan_svm_curved_occlusion_split.md
// Stage 2 Item 3, §4.4, Stage 0 gate table).
//
// Per view, all at pixel budget B and on the same units:
//   S_plane*      exact planar depth cut (key = -centroidDepth)           [idea 19 Stage A oracle]
//   S_curve_view  the per-view fitted field (weight set v of the per-view .nospfield),
//                 replayed through the C++ field (rule 5), exact key cut   [§4.4]
//   S_ceil(B)     best any per-unit rule can do                            [§4.4]
// S_lossless needs the CPU Hi-Z of U3 and is reported as "not computed" here.
//
//   --labels PATH          .nospvis (triangle or cluster units)
//   --field PATH           per-view .nospfield (K == view count) from train_svm_surface.py --per-view
//   --budget B             pixel budget fraction (default 0.0025)
//   --views-from K --views-count N   optional subset (the fitted views; default all)
//   --out-dir DIR          audit_per_view.csv, audit_summary.json, audit_summary.md
//   --gate                 evaluate G1c and exit 0 (PASS) / 4 (FAIL); without it the
//                          numbers are written and the gate is "not reached"
//   --delta-pp 10  --p95-cap 0.02  --p99-cap 0.05  --sff-floor 0.15   (G1c thresholds)

#include "Common.hpp"
#include "Modes.hpp"

#include "nosp/spatial/ConditionalSurfaceField.hpp"
#include "nosp/spatial/OcclusionSplitOracle.hpp"
#include "nosp/spatial/VisibilityLabelFile.hpp"

#include <cstdio>
#include <sstream>

namespace nosp::tools::svm_surface {

namespace {

using namespace nosp::spatial;

int RunAudit(int argc, char** argv) {
    const Args args(argc, argv);
    const std::string labelsPath = args.Str("labels");
    const std::string fieldPath = args.Str("field");
    const std::string outDir = args.Str("out-dir");
    const auto budget = static_cast<float>(args.Num("budget", 0.0025));
    const bool gate = args.Has("gate");
    const double deltaPp = args.Num("delta-pp", 10.0);
    const double p95Cap = args.Num("p95-cap", 0.02);
    const double p99Cap = args.Num("p99-cap", 0.05);
    const double sffFloor = args.Num("sff-floor", 0.15);
    const auto viewsFrom = static_cast<std::size_t>(args.Int("views-from", 0));
    const auto viewsCount = args.Int("views-count", -1);
    for (const auto& k : args.Unused()) std::fprintf(stderr, "audit: unknown argument --%s\n", k.c_str());
    if (labelsPath.empty() || fieldPath.empty() || outDir.empty()) {
        std::fprintf(stderr, "audit: --labels, --field and --out-dir are required\n");
        return kExitUsage;
    }
    VisLabelData labels;
    FieldParams params;
    std::string err;
    if (!VisibilityLabelFile::Read(labelsPath, labels, &err)) {
        std::fprintf(stderr, "audit: %s\n", err.c_str());
        return kExitUsage;
    }
    if (!LoadFieldFile(fieldPath, params, &err)) {
        std::fprintf(stderr, "audit: %s\n", err.c_str());
        return kExitUsage;
    }
    const std::size_t V = labels.views.size();
    const std::size_t U = labels.unitPoints.size();
    const std::size_t vEnd = viewsCount < 0 ? V : std::min(V, viewsFrom + std::size_t(viewsCount));
    if (viewsFrom >= vEnd) {
        std::fprintf(stderr, "audit: empty view range\n");
        return kExitUsage;
    }
    const std::size_t K = params.WeightSetCount();
    if (K != vEnd - viewsFrom && K != V) {
        std::fprintf(stderr, "audit: field has %zu weight sets, expected %zu (fitted views) or %zu (all)\n",
                     K, vEnd - viewsFrom, V);
        return kExitUsage;
    }
    const ConditionalSurfaceField field(params, labels.unitPoints);

    std::vector<TriangleViewStats> stats(U);
    std::vector<float> keys(U), f(U), theta(field.CoeffCount());
    std::vector<std::uint32_t> scratch(U);
    std::vector<double> sPlane, sCurve, pCurve, pPlane, delta, sCeil, jCurve, jPlane;
    std::size_t degenerate = 0, curveFeasible = 0, planeFeasible = 0;
    std::ostringstream csv;
    csv << "view,covered,S_plane,P_plane,J_plane,S_curve,P_curve,J_curve,S_ceil,delta_pp,"
           "S_all_curve,near_curve,feasible_plane,feasible_curve\n";
    for (std::size_t v = viewsFrom; v < vEnd; ++v) {
        VisibilityLabelFile::ToStats(labels, v, stats);
        const KeyCut plane = OcclusionSplitOracle::ExactDepthCut(stats, budget, keys, scratch);
        const std::size_t set = K == V ? v : v - viewsFrom;
        field.CoefficientsFor(params.WeightSet(set), labels.Eye(v), theta);
        field.EvaluateUnits(theta, labels.Eye(v), f);
        const KeyCut curve = OcclusionSplitOracle::ExactKeyCut(f, stats, budget, scratch);
        const float ceil = OcclusionSplitOracle::CeilingSkip(stats, budget, scratch);
        if (plane.score.degenerate) {
            ++degenerate;
            continue;
        }
        planeFeasible += plane.feasible ? 1 : 0;
        curveFeasible += curve.feasible ? 1 : 0;
        const double d = 100.0 * (double(curve.score.skipped) - plane.score.skipped);
        sPlane.push_back(plane.score.skipped);
        pPlane.push_back(plane.score.pixelLoss);
        jPlane.push_back(plane.score.visObjective);
        sCurve.push_back(curve.score.skipped);
        pCurve.push_back(curve.score.pixelLoss);
        jCurve.push_back(curve.score.visObjective);
        sCeil.push_back(ceil);
        delta.push_back(d);
        csv << v << ',' << labels.views[v].coveredPixels << ',' << plane.score.skipped << ','
            << plane.score.pixelLoss << ',' << plane.score.visObjective << ',' << curve.score.skipped << ','
            << curve.score.pixelLoss << ',' << curve.score.visObjective << ',' << ceil << ',' << d << ','
            << curve.score.skippedAll << ',' << curve.score.nearCount << ',' << int(plane.feasible) << ','
            << int(curve.feasible) << '\n';
    }
    std::error_code ec;
    std::filesystem::create_directories(outDir, ec);
    const std::filesystem::path dir(outDir);
    if (!WriteText(dir / "audit_per_view.csv", csv.str())) return kExitError;

    const double medDelta = Median(delta), medP = Median(pCurve), p95 = Percentile(pCurve, 0.95),
                 p99 = Percentile(pCurve, 0.99), medS = Median(sCurve);
    const bool pass = !delta.empty() && medDelta >= deltaPp && medP <= budget && p95 <= p95Cap &&
                      p99 <= p99Cap && medS >= sffFloor;
    const std::string status = !gate ? "not reached (smoke / ungated run)" : (pass ? "PASS" : "FAIL");
    std::vector<std::string> failing;
    if (gate && !pass) {
        if (!(medDelta >= deltaPp)) failing.push_back("curvature adds < delta over the planar oracle");
        if (!(medS >= sffFloor)) failing.push_back("curved S_ff below floor");
        if (!(medP <= budget) || !(p95 <= p95Cap) || !(p99 <= p99Cap)) failing.push_back("pixel budget");
    }
    std::string failingJson = "[";
    for (std::size_t i = 0; i < failing.size(); ++i) failingJson += (i ? ", \"" : "\"") + failing[i] + "\"";
    failingJson += "]";

    JsonObject s;
    s.Str("gate", "G1c").Str("status", status).Raw("failing", failingJson)
        .Str("labels", labelsPath).Str("field", fieldPath)
        .Str("unitKind", labels.header.unitKind == VisUnitKind::Cluster ? "cluster" : "triangle")
        .Int("units", static_cast<long long>(U)).Int("viewsScored", static_cast<long long>(delta.size()))
        .Int("viewsDegenerate", static_cast<long long>(degenerate)).Num("budget", budget)
        .Int("D", params.D).Num("sigmaX", params.sigmaX).Num("sigmaOmega", params.sigmaOmega)
        .Num("sigmaRho", params.sigmaRho)
        .Num("median_S_plane", Median(sPlane)).Num("median_S_curve_view", medS)
        .Num("median_S_ceil", Median(sCeil)).Num("median_delta_pp", medDelta)
        .Num("p25_delta_pp", Percentile(delta, 0.25)).Num("p75_delta_pp", Percentile(delta, 0.75))
        .Num("median_P_plane", Median(pPlane)).Num("median_P_curve", medP).Num("p95_P_curve", p95)
        .Num("p99_P_curve", p99).Num("median_J_plane", Median(jPlane)).Num("median_J_curve", Median(jCurve))
        .Int("feasible_plane", static_cast<long long>(planeFeasible))
        .Int("feasible_curve", static_cast<long long>(curveFeasible))
        .Str("S_lossless", "not computed (needs U3 CpuHiZ)")
        .Raw("thresholds", JsonObject().Num("delta_pp", deltaPp).Num("p95_cap", p95Cap).Num("p99_cap", p99Cap)
                               .Num("sff_floor", sffFloor).Dump(4));
    if (!WriteText(dir / "audit_summary.json", s.Dump() + "\n")) return kExitError;

    std::ostringstream md;
    md << "# G1c curvature headroom audit\n\n"
       << "Status: **" << status << "**\n\n"
       << "| Row (median over " << delta.size() << " views, B = " << budget << ") | value |\n|---|---|\n"
       << "| S_plane* (planar depth oracle) | " << Median(sPlane) << " |\n"
       << "| S_curve_view (per-view curved fit, exact tau*) | " << medS << " |\n"
       << "| S_ceil(B) (any per-unit rule) | " << Median(sCeil) << " |\n"
       << "| delta S_curve - S_plane (pp) | " << medDelta << " |\n"
       << "| P_curve median / p95 / p99 | " << medP << " / " << p95 << " / " << p99 << " |\n"
       << "| J plane / curve | " << Median(jPlane) << " / " << Median(jCurve) << " |\n"
       << "| S_lossless | not computed (U3 CpuHiZ) |\n\n"
       << "Field: D = " << params.D << ", sigma_x = " << params.sigmaX << ", units = "
       << (labels.header.unitKind == VisUnitKind::Cluster ? "cluster" : "triangle") << ".\n";
    if (!WriteText(dir / "audit_summary.md", md.str())) return kExitError;
    std::printf("audit: %zu views, median S_plane %.4f, S_curve %.4f, S_ceil %.4f, delta %.2f pp -> %s\n",
                delta.size(), Median(sPlane), medS, Median(sCeil), medDelta, status.c_str());
    if (!gate) return kExitOk;
    return pass ? kExitOk : kExitGateFail;
}

} // namespace

NOSP_SVM_SURFACE_MODE(audit, "U1a G1c curvature headroom: per-view curved fit vs planar oracle vs ceiling", RunAudit);

} // namespace nosp::tools::svm_surface
