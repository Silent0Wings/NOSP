#include "nosp/kbg/GateCalibration.hpp"

#include "nosp/dsb/DirectionalBuildParams.hpp"
#include "nosp/dsb/DsbDatasetFile.hpp"

#include <algorithm>
#include <atomic>
#include <cmath>
#include <cstddef>
#include <cstdint>
#include <limits>
#include <span>
#include <string>
#include <string_view>
#include <thread>
#include <utility>
#include <vector>

namespace nosp::kbg {

namespace {

bool IsHeldOutScene(std::string_view id) noexcept {
    // By base number, so V08_* to V10_* would be refused too; idea 34 generates variants only for train bases 1..7.
    return BaseOfSceneId(id) >= 8;
}

bool EndsWithE(std::string_view id) noexcept {
    return id.size() > 2 && id.substr(id.size() - 2) == "@E";
}

// One held-out base: its training and held rows, with the features computed once and shared by every k.
struct Fold {
    std::vector<const dsb::DsbRow*> trainRows;
    std::vector<const dsb::DsbRow*> heldRows;
    std::vector<GateFeatures> trainRaw;   // unscaled; the fold scaler is fitted on these only
    std::vector<GateFeatures> heldRaw;
};

// Result of one (fold, k) clustering: labels for every threshold combination, and the held rows' nearest cluster.
struct TaskResult {
    bool fitted = false;                 // false: k could not be fitted on this fold (recorded as infeasible)
    bool hard = false;                   // true: LabelClusters refused; `error` says why
    std::string error;
    std::vector<std::uint32_t> heldCluster;   // per held row, in fold.heldRows order
    std::vector<double> heldDist;
    std::vector<std::vector<ClusterRecord>> labels;   // [threshold combination]
};

// Threshold combination index q = (sg * nPr + pr) * nRq + rq, the same order as the output rows.
void RunTask(const Fold& fold, std::uint32_t k, const CalibrationGrid& grid, const KMeansConfig& kmeansBase,
             const GateThresholds& baseTh, TaskResult& res) {
    FeatureScaler scaler = FitScaler(fold.trainRaw);
    std::vector<GateFeatures> trainX = fold.trainRaw;
    for (GateFeatures& f : trainX) scaler.Apply(f);

    KMeansConfig cfg = kmeansBase;
    cfg.k = k;
    KMeansResult km;
    std::string err;
    if (!FitKMeans(trainX, cfg, km, err)) return;   // e.g. k > training rows: infeasible setting, not an error
    res.fitted = true;

    const std::size_t combos = grid.staticGainMax.size() * grid.paramRegretMax.size() * grid.radiusQuantile.size();
    res.labels.assign(combos, std::vector<ClusterRecord>{});
    std::size_t q = 0;
    for (double sg : grid.staticGainMax) {
        for (double pr : grid.paramRegretMax) {
            for (double rq : grid.radiusQuantile) {
                GateThresholds th = baseTh;
                th.staticGainMax = sg;
                th.paramRegretMax = pr;
                th.radiusQuantile = rq;
                if (!LabelClusters(fold.trainRows, km.assignment, km.memberDistance, k, th, res.labels[q], err)) {
                    res.hard = true;
                    res.error = err;
                    return;
                }
                ++q;
            }
        }
    }

    res.heldCluster.clear();
    res.heldDist.clear();
    for (GateFeatures x : fold.heldRaw) {
        scaler.Apply(x);
        double d = 0.0;
        const std::uint32_t c = NearestCentroid(km.centroids, x, d);
        res.heldCluster.push_back(c);
        res.heldDist.push_back(d);
    }
}

bool Preferred(const CalibrationRow& a, const CalibrationRow& b) noexcept {
    if (a.skipRate != b.skipRate) return a.skipRate > b.skipRate;
    if (a.k != b.k) return a.k < b.k;
    if (a.th.staticGainMax != b.th.staticGainMax) return a.th.staticGainMax < b.th.staticGainMax;
    if (a.th.paramRegretMax != b.th.paramRegretMax) return a.th.paramRegretMax < b.th.paramRegretMax;
    return a.th.radiusQuantile < b.th.radiusQuantile;
}

} // namespace

bool SelectTrainRows(const dsb::DsbDataset& ds, std::vector<const dsb::DsbRow*>& out, std::string& err) {
    out.clear();
    for (const dsb::DsbRow& row : ds.rows) {
        const std::string_view id = SceneIdOf(row);
        if (IsHeldOutScene(id)) {
            err = "SelectTrainRows: held-out scene " + std::string(id) + " in the training dataset";
            return false;
        }
        if (EndsWithE(id)) continue;
        if (BaseOfSceneId(id) < 0) {
            err = "SelectTrainRows: scene " + std::string(id) + " has no valid base";
            return false;
        }
        out.push_back(&row);
    }
    return true;
}

bool Calibrate(std::span<const dsb::DsbRow* const> rows, const CalibrationGrid& grid,
               const CalibrationConstraint& constraint, const KMeansConfig& kmeansBase,
               const GateThresholds& baseThresholds, unsigned threads, CalibrationResult& out, std::string& err) {
    out = CalibrationResult{};
    if (grid.k.empty() || grid.staticGainMax.empty() || grid.paramRegretMax.empty() || grid.radiusQuantile.empty()) {
        err = "Calibrate: empty grid dimension";
        return false;
    }
    for (std::uint32_t k : grid.k) {
        if (k == 0) {
            err = "Calibrate: k must be at least 1";
            return false;
        }
    }

    std::vector<int> rowBase(rows.size(), -1);
    std::vector<int> bases;
    bases.reserve(rows.size());
    for (std::size_t i = 0; i < rows.size(); ++i) {
        if (rows[i] == nullptr) {
            err = "Calibrate: null row at index " + std::to_string(i);
            return false;
        }
        const int b = BaseOfSceneId(SceneIdOf(*rows[i]));
        if (b < 0) {
            err = "Calibrate: row " + std::to_string(i) + " has no valid base";
            return false;
        }
        double ray = 0.0, cull = 0.0;
        const bool winnerOk = RowCandidateCost(*rows[i], rows[i]->winnerCandidate, ray, cull) && std::isfinite(ray) && ray > 0.0;
        const bool staticOk = std::isfinite(rows[i]->staticRay) && rows[i]->staticRay > 0.0;
        if (!winnerOk || !staticOk) {
            err = "Calibrate: row " + std::to_string(i) + " has no usable winner or staticRay";
            return false;
        }
        rowBase[i] = b;
        bases.push_back(b);
    }
    std::sort(bases.begin(), bases.end());
    bases.erase(std::unique(bases.begin(), bases.end()), bases.end());
    if (bases.size() < 2) {
        err = "Calibrate: fewer than 2 distinct bases";
        return false;
    }

    std::vector<GateFeatures> raw(rows.size());
    for (std::size_t i = 0; i < rows.size(); ++i) {
        raw[i] = ExtractFeatures(std::span<const float, dsb::kDescriptorV1Dims>(rows[i]->descriptor));
    }

    std::vector<Fold> folds(bases.size());
    for (std::size_t f = 0; f < bases.size(); ++f) {
        Fold& fd = folds[f];
        for (std::size_t i = 0; i < rows.size(); ++i) {
            if (rowBase[i] == bases[f]) {
                fd.heldRows.push_back(rows[i]);
                fd.heldRaw.push_back(raw[i]);
            } else {
                fd.trainRows.push_back(rows[i]);
                fd.trainRaw.push_back(raw[i]);
            }
        }
    }

    const std::size_t F = folds.size();
    const std::size_t K = grid.k.size();
    const std::size_t total = F * K;
    std::vector<TaskResult> results(total);
    std::atomic<std::size_t> next{0};
    const unsigned nThreads = threads == 0 ? 1u : threads;
    auto worker = [&]() {
        for (;;) {
            const std::size_t t = next.fetch_add(1);
            if (t >= total) return;
            RunTask(folds[t / K], grid.k[t % K], grid, kmeansBase, baseThresholds, results[t]);
        }
    };
    const std::size_t spawn = std::min<std::size_t>(nThreads, total);
    std::vector<std::thread> pool;
    pool.reserve(spawn);
    for (std::size_t i = 0; i < spawn; ++i) pool.emplace_back(worker);
    for (std::thread& th : pool) th.join();

    for (const TaskResult& r : results) {
        if (r.hard) {
            err = r.error;
            return false;
        }
    }

    const std::size_t nSg = grid.staticGainMax.size();
    const std::size_t nPr = grid.paramRegretMax.size();
    const std::size_t nRq = grid.radiusQuantile.size();
    const double inf = std::numeric_limits<double>::infinity();
    const double totalRows = static_cast<double>(rows.size());
    out.rows.reserve(K * nSg * nPr * nRq);

    for (std::size_t ki = 0; ki < K; ++ki) {
        for (std::size_t si = 0; si < nSg; ++si) {
            for (std::size_t pi = 0; pi < nPr; ++pi) {
                for (std::size_t ri = 0; ri < nRq; ++ri) {
                    const std::size_t q = (si * nPr + pi) * nRq + ri;
                    CalibrationRow row;
                    row.k = grid.k[ki];
                    row.th = baseThresholds;
                    row.th.staticGainMax = grid.staticGainMax[si];
                    row.th.paramRegretMax = grid.paramRegretMax[pi];
                    row.th.radiusQuantile = grid.radiusQuantile[ri];

                    bool infinite = false;
                    double pooledChosen = 0.0, pooledWinner = 0.0, worst = 0.0;
                    for (std::size_t f = 0; f < F; ++f) {
                        const TaskResult& tr = results[f * K + ki];
                        const Fold& fd = folds[f];
                        if (!tr.fitted) {
                            infinite = true;
                            row.t2 += static_cast<std::uint32_t>(fd.heldRows.size());
                            continue;
                        }
                        double foldChosen = 0.0, foldWinner = 0.0;
                        for (std::size_t j = 0; j < fd.heldRows.size(); ++j) {
                            const dsb::DsbRow& hr = *fd.heldRows[j];
                            const ClusterRecord& rec = tr.labels[q][tr.heldCluster[j]];
                            if (tr.heldDist[j] > rec.radius || rec.tier == Tier::RunModel) {
                                ++row.t2;
                                continue;
                            }
                            double winRay = 0.0, winCull = 0.0;
                            (void)RowCandidateCost(hr, hr.winnerCandidate, winRay, winCull);   // validated above
                            foldWinner += winRay;
                            if (rec.tier == Tier::ReuseStatic) {
                                ++row.t0;
                                foldChosen += hr.staticRay;
                            } else {
                                ++row.t1;
                                double ray = 0.0, cull = 0.0;
                                if (RowCandidateCost(hr, rec.candidateId, ray, cull)) {
                                    foldChosen += ray;
                                } else {
                                    infinite = true;   // T1 candidate refused or missing: regret unbounded
                                }
                            }
                        }
                        pooledChosen += foldChosen;
                        pooledWinner += foldWinner;
                        const double foldRegret = foldWinner > 0.0 ? foldChosen / foldWinner - 1.0 : 0.0;
                        worst = std::max(worst, foldRegret);
                    }

                    row.pooledRegret = pooledWinner > 0.0 ? pooledChosen / pooledWinner - 1.0 : 0.0;
                    row.worstFoldRegret = worst;
                    if (infinite) {
                        row.pooledRegret = inf;
                        row.worstFoldRegret = inf;
                    }
                    row.skipRate = static_cast<double>(row.t0 + row.t1) / totalRows;
                    row.feasible = !infinite && row.pooledRegret <= constraint.pooledRegretMax &&
                                   row.worstFoldRegret <= constraint.worstFoldRegretMax;
                    out.rows.push_back(row);
                }
            }
        }
    }

    for (const CalibrationRow& r : out.rows) {
        if (!r.feasible) continue;
        if (!out.anyFeasible || Preferred(r, out.chosen)) {
            out.chosen = r;
            out.anyFeasible = true;
        }
    }
    return true;
}

bool FitFinalGate(std::span<const dsb::DsbRow* const> rows, std::uint32_t k, const GateThresholds& th,
                  const KMeansConfig& kmeansBase, bool forceAllRunModel, KbgModel& out, std::string& err) {
    if (rows.empty()) {
        err = "FitFinalGate: no rows";
        return false;
    }
    if (k == 0) {
        err = "FitFinalGate: k is zero";
        return false;
    }
    std::vector<GateFeatures> x(rows.size());
    for (std::size_t i = 0; i < rows.size(); ++i) {
        if (rows[i] == nullptr) {
            err = "FitFinalGate: null row at index " + std::to_string(i);
            return false;
        }
        x[i] = ExtractFeatures(std::span<const float, dsb::kDescriptorV1Dims>(rows[i]->descriptor));
    }
    FeatureScaler scaler = FitScaler(x);
    for (GateFeatures& f : x) scaler.Apply(f);

    KMeansConfig cfg = kmeansBase;
    cfg.k = k;
    KMeansResult km;
    if (!FitKMeans(x, cfg, km, err)) return false;

    std::vector<ClusterRecord> recs;
    if (!LabelClusters(rows, km.assignment, km.memberDistance, k, th, recs, err)) return false;
    if (forceAllRunModel) {
        for (ClusterRecord& r : recs) {
            r.tier = Tier::RunModel;
            r.candidateId = kStaticCandidateId;
        }
    }
    out.scaler = scaler;
    out.centroids = std::move(km.centroids);
    out.clusters = std::move(recs);
    return true;
}

} // namespace nosp::kbg
