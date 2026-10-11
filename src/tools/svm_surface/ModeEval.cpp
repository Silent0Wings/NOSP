// nosp_svm_surface eval — G2c replay of the deployed conditional field
// (plan_svm_curved_occlusion_split.md Stage 2 Item 6).
//
// Per held-out view: theta(p) from the deployed ONNX (`--onnx`) or, when no
// ONNX is given, from the closed form of the .nospfield. The summary then
// records source = "closed_form" and its numbers are not gate numbers (rule 5).
// Every unit is evaluated through the C++ field, and the cut is at the GLOBAL
// tau stored in the field file. Rows on the same views:
//   S_cond / P_cond     deployed field, global tau              (the gated row)
//   S_cond_tau*         same field, per-view exact tau*         (ranking quality)
//   S_plane*            planar depth oracle at B
//   S_ceil(B)           ceiling
//   S_knn(k)            IDW visible-fraction of the k nearest training views by
//                       (omega, rho), cut at --knn-tau (default 0.5); and at the
//                       per-view exact tau* (kNN ranking quality)
//   AUC                 per-view ROC-AUC of f on front-facing units (visible vs not)
//
//   --labels PATH  held-out .nospvis    --field PATH   conditional .nospfield (K = 1)
//   --onnx PATH    deployed model       --train-labels PATH  training .nospvis (for kNN)
//   --views LIST   comma-separated view indices to score (default: all)
//   --train-views LIST   training-split indices into --train-labels for kNN (default: all)
//   --budget B (0.0025)  --knn-tau 0.5  --out-dir DIR

#include "Common.hpp"
#include "Modes.hpp"

#include "nosp/neural/SurfaceCoefficientPredictor.hpp"
#include "nosp/spatial/ConditionalSurfaceField.hpp"
#include "nosp/spatial/OcclusionSplitOracle.hpp"
#include "nosp/spatial/VisibilityLabelFile.hpp"

#include <algorithm>
#include <cmath>
#include <cstdio>
#include <numeric>
#include <sstream>

namespace nosp::tools::svm_surface {

namespace {

using namespace nosp::spatial;

[[nodiscard]] std::vector<std::size_t> ParseViews(const std::string& s, std::size_t V) {
    std::vector<std::size_t> out;
    if (s.empty()) {
        out.resize(V);
        std::iota(out.begin(), out.end(), std::size_t{ 0 });
        return out;
    }
    std::stringstream ss(s);
    std::string tok;
    while (std::getline(ss, tok, ',')) {
        if (!tok.empty()) out.push_back(static_cast<std::size_t>(std::stoull(tok)));
    }
    return out;
}

/// ROC-AUC of score on front-facing units (positive = pixels > 0). NaN when
/// one class is empty.
[[nodiscard]] double ViewAuc(std::span<const float> score, std::span<const TriangleViewStats> st,
                             std::vector<std::uint32_t>& idx) {
    idx.clear();
    std::size_t pos = 0, neg = 0;
    for (std::size_t u = 0; u < st.size(); ++u) {
        if (!st[u].frontFacing) continue;
        idx.push_back(static_cast<std::uint32_t>(u));
        (st[u].pixels > 0 ? pos : neg)++;
    }
    if (pos == 0 || neg == 0) return std::nan("");
    std::sort(idx.begin(), idx.end(), [&](std::uint32_t a, std::uint32_t b) { return score[a] < score[b]; });
    double rankSumPos = 0.0;
    for (std::size_t i = 0; i < idx.size();) {
        std::size_t j = i;
        while (j < idx.size() && score[idx[j]] == score[idx[i]]) ++j;
        const double avgRank = 0.5 * double(i + 1 + j);
        for (std::size_t k = i; k < j; ++k) {
            if (st[idx[k]].pixels > 0) rankSumPos += avgRank;
        }
        i = j;
    }
    return (rankSumPos - double(pos) * double(pos + 1) / 2.0) / (double(pos) * double(neg));
}

[[nodiscard]] Vector3 ViewDir(const Vector3& eye, const VisLabelHeader& h, float& rho) {
    const Vector3 d = Vector3Subtract(eye, h.frameCenter);
    const float len = Vector3Length(d);
    rho = std::log(std::max(len, 1e-12f) / h.frameRadius);
    return len > 0.0f ? Vector3Scale(d, 1.0f / len) : Vector3{ 0.0f, 0.0f, 1.0f };
}

int RunEval(int argc, char** argv) {
    const Args args(argc, argv);
    const std::string labelsPath = args.Str("labels"), fieldPath = args.Str("field");
    const std::string onnxPath = args.Str("onnx"), trainPath = args.Str("train-labels");
    const std::string outDir = args.Str("out-dir"), viewsArg = args.Str("views");
    const std::string trainViewsArg = args.Str("train-views");
    const auto budget = static_cast<float>(args.Num("budget", 0.0025));
    const auto knnTau = static_cast<float>(args.Num("knn-tau", 0.5));
    for (const auto& k : args.Unused()) std::fprintf(stderr, "eval: unknown argument --%s\n", k.c_str());
    if (labelsPath.empty() || fieldPath.empty() || outDir.empty()) {
        std::fprintf(stderr, "eval: --labels, --field and --out-dir are required\n");
        return kExitUsage;
    }
    VisLabelData labels, train;
    FieldParams params;
    std::string err;
    if (!VisibilityLabelFile::Read(labelsPath, labels, &err) || !LoadFieldFile(fieldPath, params, &err)) {
        std::fprintf(stderr, "eval: %s\n", err.c_str());
        return kExitUsage;
    }
    const bool haveTrain = !trainPath.empty();
    if (haveTrain && (!VisibilityLabelFile::Read(trainPath, train, &err) ||
                      train.unitPoints.size() != labels.unitPoints.size())) {
        std::fprintf(stderr, "eval: training labels unusable: %s\n", err.c_str());
        return kExitUsage;
    }
    const ConditionalSurfaceField field(params, labels.unitPoints);
    neural::SurfaceCoefficientPredictor predictor;
    const bool useOnnx = !onnxPath.empty();
    if (useOnnx && !predictor.Initialize(onnxPath, field.CoeffCount(), 1, &err)) {
        std::fprintf(stderr, "eval: %s\n", err.c_str());
        return kExitError;
    }
    const std::size_t U = labels.unitPoints.size();
    const std::vector<std::size_t> views = ParseViews(viewsArg, labels.views.size());

    // Training-view directions for kNN.
    // --train-views restricts the lookup to the training split (never the
    // evaluated views themselves).
    std::vector<Vector3> trainDir;
    std::vector<float> trainRho;
    std::vector<std::size_t> trainIdx;
    if (haveTrain) {
        for (const std::size_t t : ParseViews(trainViewsArg, train.views.size())) {
            if (t >= train.views.size()) continue;
            float r = 0.0f;
            trainDir.push_back(ViewDir(train.Eye(t), train.header, r));
            trainRho.push_back(r);
            trainIdx.push_back(t);
        }
    }

    std::vector<TriangleViewStats> stats(U);
    std::vector<float> f(U), keys(U), knnKey(U), theta(field.CoeffCount()), thetaRef(field.CoeffCount());
    std::vector<std::uint32_t> scratch(U), aucIdx;
    aucIdx.reserve(U);
    struct Rows {
        std::vector<double> sCond, pCond, sCondTau, sPlane, sCeil, auc, sKnn1, pKnn1, sKnn8, pKnn8, sKnn8Tau;
    } r;
    double maxThetaDiff = 0.0;
    std::ostringstream csv;
    csv << "view,S_cond,P_cond,S_cond_tau_star,S_plane,S_ceil,auc,S_knn1,P_knn1,S_knn8,P_knn8,S_knn8_tau_star\n";
    for (const std::size_t v : views) {
        if (v >= labels.views.size()) continue;
        VisibilityLabelFile::ToStats(labels, v, stats);
        const Vector3 eye = labels.Eye(v);
        field.Coefficients(eye, thetaRef);
        if (useOnnx) {
            const auto& p = labels.views[v].pose;
            const CameraPoseRecord rec{ p[0], p[1], p[2], p[3], p[4], p[5], p[6], labels.header.fovyDeg,
                                         static_cast<std::uint32_t>(v) };
            if (!predictor.Predict(rec, theta)) {
                std::fprintf(stderr, "eval: ONNX inference failed on view %zu\n", v);
                return kExitError;
            }
            for (std::size_t i = 0; i < theta.size(); ++i)
                maxThetaDiff = std::max(maxThetaDiff, double(std::abs(theta[i] - thetaRef[i])));
        } else {
            theta = thetaRef;
        }
        field.EvaluateUnits(theta, eye, f);
        const NearFarScore dep = NearFarSplitScore::EvaluateKey(stats, f, params.tau);
        if (dep.degenerate) continue;
        const KeyCut condStar = OcclusionSplitOracle::ExactKeyCut(f, stats, budget, scratch);
        const KeyCut plane = OcclusionSplitOracle::ExactDepthCut(stats, budget, keys, scratch);
        const float ceil = OcclusionSplitOracle::CeilingSkip(stats, budget, scratch);
        const double auc = ViewAuc(f, stats, aucIdx);
        r.sCond.push_back(dep.skipped);
        r.pCond.push_back(dep.pixelLoss);
        r.sCondTau.push_back(condStar.score.skipped);
        r.sPlane.push_back(plane.score.skipped);
        r.sCeil.push_back(ceil);
        if (std::isfinite(auc)) r.auc.push_back(auc);
        double k1s = std::nan(""), k1p = std::nan(""), k8s = std::nan(""), k8p = std::nan(""), k8t = std::nan("");
        if (haveTrain && !trainDir.empty()) {
            float rho = 0.0f;
            const Vector3 dir = ViewDir(eye, labels.header, rho);
            std::vector<std::pair<float, std::size_t>> nn;
            nn.reserve(trainDir.size());
            for (std::size_t t = 0; t < trainDir.size(); ++t) {
                const float dd = Vector3DistanceSqr(dir, trainDir[t]) + (rho - trainRho[t]) * (rho - trainRho[t]);
                nn.push_back({ dd, t });
            }
            for (const std::size_t k : { std::size_t{ 1 }, std::size_t{ 8 } }) {
                const std::size_t kk = std::min(k, nn.size());
                std::partial_sort(nn.begin(), nn.begin() + std::ptrdiff_t(kk), nn.end());
                std::fill(knnKey.begin(), knnKey.end(), 0.0f);
                double wsum = 0.0;
                for (std::size_t i = 0; i < kk; ++i) {
                    const double w = 1.0 / (std::sqrt(double(nn[i].first)) + 1e-6);
                    wsum += w;
                    const VisLabelView& tv = train.views[trainIdx[nn[i].second]];
                    for (std::size_t u = 0; u < U; ++u) {
                        if (tv.pixels[u] > 0) knnKey[u] += static_cast<float>(w);
                    }
                }
                for (float& x : knnKey) x = static_cast<float>(x / wsum);
                const NearFarScore ks = NearFarSplitScore::EvaluateKey(stats, knnKey, knnTau);
                if (k == 1) {
                    k1s = ks.skipped;
                    k1p = ks.pixelLoss;
                } else {
                    k8s = ks.skipped;
                    k8p = ks.pixelLoss;
                    k8t = OcclusionSplitOracle::ExactKeyCut(knnKey, stats, budget, scratch).score.skipped;
                }
            }
            r.sKnn1.push_back(k1s);
            r.pKnn1.push_back(k1p);
            r.sKnn8.push_back(k8s);
            r.pKnn8.push_back(k8p);
            r.sKnn8Tau.push_back(k8t);
        }
        csv << v << ',' << dep.skipped << ',' << dep.pixelLoss << ',' << condStar.score.skipped << ','
            << plane.score.skipped << ',' << ceil << ',' << auc << ',' << k1s << ',' << k1p << ',' << k8s << ','
            << k8p << ',' << k8t << '\n';
    }
    std::error_code ec;
    std::filesystem::create_directories(outDir, ec);
    const std::filesystem::path dir(outDir);
    if (!WriteText(dir / "eval_per_view.csv", csv.str())) return kExitError;
    JsonObject s;
    s.Str("gate", "G2c").Str("source", useOnnx ? "onnx" : "closed_form")
        .Str("note", useOnnx ? "deployed ONNX through the C++ field" : "closed form: NOT a gate number (rule 5)")
        .Int("views", static_cast<long long>(r.sCond.size())).Num("budget", budget).Num("tau", params.tau)
        .Num("max_abs_theta_onnx_vs_closed_form", useOnnx ? maxThetaDiff : std::nan(""))
        .Num("median_S_cond", Median(r.sCond)).Num("median_P_cond", Median(r.pCond))
        .Num("p95_P_cond", Percentile(r.pCond, 0.95)).Num("p99_P_cond", Percentile(r.pCond, 0.99))
        .Num("max_P_cond", Percentile(r.pCond, 1.0)).Num("median_S_cond_tau_star", Median(r.sCondTau))
        .Num("median_S_plane_star", Median(r.sPlane)).Num("median_S_ceil", Median(r.sCeil))
        .Num("median_auc", Median(r.auc)).Num("median_S_knn1", Median(r.sKnn1)).Num("median_P_knn1", Median(r.pKnn1))
        .Num("median_S_knn8", Median(r.sKnn8)).Num("median_P_knn8", Median(r.pKnn8))
        .Num("median_S_knn8_tau_star", Median(r.sKnn8Tau)).Num("knn_tau", knnTau);
    if (!WriteText(dir / "eval_summary.json", s.Dump() + "\n")) return kExitError;
    std::printf("eval (%s): %zu views, S_cond %.4f P_cond %.5f (p95 %.5f), S_plane* %.4f, AUC %.3f\n",
                useOnnx ? "onnx" : "closed form", r.sCond.size(), Median(r.sCond), Median(r.pCond),
                Percentile(r.pCond, 0.95), Median(r.sPlane), Median(r.auc));
    return kExitOk;
}

} // namespace

NOSP_SVM_SURFACE_MODE(eval, "U1b G2c replay of the deployed field (ONNX) with plane / ceiling / kNN rows", RunEval);

} // namespace nosp::tools::svm_surface
