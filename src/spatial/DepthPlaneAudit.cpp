#include "nosp/spatial/DepthPlaneAudit.hpp"

#include <algorithm>
#include <cmath>
#include <cstddef>
#include <cstdint>
#include <limits>
#include <random>
#include <sstream>
#include <string>
#include <vector>

namespace nosp::spatial {
namespace {

/// Distribution summary for one row. Deliberately NOT reusing HeadroomAudit's
/// RatioStats builder: that one is defined over DatasetRecord cost vectors with
/// per-cell finiteness rules that do not apply here, and quietly reusing it
/// would mean the two audits could disagree about what "finite row" means.
[[nodiscard]] RatioStats StatsOf(std::vector<double> values) {
    RatioStats s;
    values.erase(std::remove_if(values.begin(), values.end(),
                                [](double v) { return !std::isfinite(v); }),
                 values.end());
    s.n = values.size();
    if (values.empty()) return s;
    std::sort(values.begin(), values.end());
    double sum = 0.0;
    for (double v : values) sum += v;
    s.mean = sum / static_cast<double>(values.size());
    s.median = values[values.size() / 2];
    const auto pct = [&values](double p) {
        const double idx = p * static_cast<double>(values.size() - 1);
        return values[static_cast<std::size_t>(std::lround(idx))];
    };
    s.p10 = pct(0.10);
    s.p90 = pct(0.90);
    std::size_t beats = 0, beats1 = 0;
    for (double v : values) {
        if (v <= 1.0) ++beats;
        if (v <= 0.99) ++beats1;
    }
    s.beatsSahPct = 100.0 * static_cast<double>(beats) / static_cast<double>(values.size());
    s.beatsSahBy1PctPct = 100.0 * static_cast<double>(beats1) / static_cast<double>(values.size());
    return s;
}

/// Per-view C(D)/C_SAH, or NaN where the view is unusable or that budget was
/// never measured. NaN (not a substituted 1.0) is what keeps an unmeasured
/// budget from silently counting as "no better than SAH".
[[nodiscard]] bool RatioOf(const DepthPlaneRecord& r, std::uint32_t budget, double& out) {
    if (!(std::isfinite(r.sahCost) && r.sahCost > 0.0f)) return false;
    const float cost = r.costByBudget[budget];
    if (!std::isfinite(cost)) return false;
    out = static_cast<double>(cost) / static_cast<double>(r.sahCost);
    return true;
}

/// One lambda's row over a set of records.
[[nodiscard]] DepthPlaneLambdaRow RowFor(std::span<const DepthPlaneRecord> records,
                                         float lambda, std::uint64_t randomSeed) {
    DepthPlaneLambdaRow row;
    row.lambda = lambda;

    std::vector<double> perViewBest;      // min_D [ C(D)/C_SAH + lambda*planes(D) ]
    std::vector<std::vector<double>> byBudget(kDepthPlaneBudgetCount);
    perViewBest.reserve(records.size());

    // The pose-blind floor: one D for every view. Its mean is computed from the
    // SAME per-view ratios the oracle uses, so the gain below is a like-for-like
    // difference and not an artefact of two different population filters.
    std::vector<std::size_t> usable;
    usable.reserve(records.size());

    std::vector<double> ratios(kDepthPlaneBudgetCount, std::numeric_limits<double>::quiet_NaN());
    for (std::size_t i = 0; i < records.size(); ++i) {
        bool any = false;
        for (std::uint32_t d = 0; d < kDepthPlaneBudgetCount; ++d) {
            double ratio = 0.0;
            if (RatioOf(records[i], d, ratio)) {
                ratios[d] = ratio;
                byBudget[d].push_back(ratio);
                any = true;
            } else {
                ratios[d] = std::numeric_limits<double>::quiet_NaN();
            }
        }
        if (!any) continue;
        usable.push_back(i);

        double best = std::numeric_limits<double>::infinity();
        for (std::uint32_t d = 0; d < kDepthPlaneBudgetCount; ++d) {
            if (!std::isfinite(ratios[d])) continue;
            const double objective =
                ratios[d] + static_cast<double>(lambda) *
                                static_cast<double>(PlaneCountForBudget(d));
            best = std::min(best, objective);
        }
        perViewBest.push_back(best);
    }

    row.oracleBestBudget = StatsOf(perViewBest);
    for (std::uint32_t d = 0; d < kDepthPlaneBudgetCount; ++d) {
        row.rootOnly = (d == 1u) ? StatsOf(byBudget[d]) : row.rootOnly;
    }

    // Best FIXED depth = the D whose mean OBJECTIVE (ratio + lambda*planes(D))
    // over the usable views is lowest -- the same objective the oracle
    // minimises per view, so at lambda > 0 the two sides pay the same price.
    // Computed over `usable` only, so a view that cannot be evaluated at some
    // budget cannot tilt the comparison toward a depth it happens to favour.
    std::uint32_t bestFixed = 0;
    double bestFixedObjective = std::numeric_limits<double>::infinity();
    for (std::uint32_t d = 0; d < kDepthPlaneBudgetCount; ++d) {
        std::vector<double> vals;
        vals.reserve(usable.size());
        for (std::size_t i : usable) {
            double ratio = 0.0;
            if (RatioOf(records[i], d, ratio)) vals.push_back(ratio);
        }
        const RatioStats st = StatsOf(vals);
        const double objective =
            st.mean + static_cast<double>(lambda) * static_cast<double>(PlaneCountForBudget(d));
        if (st.n > 0 && objective < bestFixedObjective) {
            bestFixedObjective = objective;
            bestFixed = d;
        }
    }
    row.bestFixedDepth = bestFixed;

    {
        std::vector<double> vals;
        vals.reserve(usable.size());
        for (std::size_t i : usable) {
            double ratio = 0.0;
            if (RatioOf(records[i], bestFixed, ratio)) vals.push_back(ratio);
        }
        row.bestFixedDepthAny = StatsOf(vals);
    }

    // Random budget: a uniformly drawn D per usable view, from a seeded generator
    // so the row is reproducible and its seed is the recorded one.
    {
        std::mt19937_64 rng(randomSeed);
        std::uniform_int_distribution<std::uint32_t> pick(0, kDepthPlaneBudgetCount - 1);
        std::vector<double> vals;
        vals.reserve(usable.size());
        for (std::size_t i : usable) {
            const std::uint32_t d = pick(rng);
            double ratio = 0.0;
            if (RatioOf(records[i], d, ratio)) vals.push_back(ratio);
        }
        row.randomBudget = StatsOf(vals);
    }

    // Like for like: oracleBestBudget is a mean of penalised objectives, so the
    // fixed side carries its own lambda*planes(bestFixed) before subtracting.
    // (bestFixedDepthAny.mean stays the raw C/C_SAH, as the report prints it.)
    if (std::isfinite(row.bestFixedDepthAny.mean) && std::isfinite(row.oracleBestBudget.mean)) {
        const double fixedObjective =
            row.bestFixedDepthAny.mean +
            static_cast<double>(lambda) * static_cast<double>(PlaneCountForBudget(bestFixed));
        row.gainPct = (fixedObjective - row.oracleBestBudget.mean) * 100.0;
    }
    return row;
}

/// Camera centre used for shell grouping: the passed scene bounds' centre when
/// available, else the centroid of the camera positions (which IS the orbit
/// centre for any orbit rig, so the two agree in practice).
[[nodiscard]] Vector3 OrbitCentre(std::span<const DepthPlaneRecord> records,
                                  const BoundingBox* sceneBounds) {
    if (sceneBounds != nullptr) {
        return Vector3{ 0.5f * (sceneBounds->min.x + sceneBounds->max.x),
                        0.5f * (sceneBounds->min.y + sceneBounds->max.y),
                        0.5f * (sceneBounds->min.z + sceneBounds->max.z) };
    }
    double sx = 0, sy = 0, sz = 0;
    for (const DepthPlaneRecord& r : records) {
        sx += r.pose.posX; sy += r.pose.posY; sz += r.pose.posZ;
    }
    const double n = records.empty() ? 1.0 : static_cast<double>(records.size());
    return Vector3{ static_cast<float>(sx / n), static_cast<float>(sy / n),
                    static_cast<float>(sz / n) };
}

[[nodiscard]] double RadiusOf(const DepthPlaneRecord& r, Vector3 c) {
    const double dx = double(r.pose.posX) - double(c.x);
    const double dy = double(r.pose.posY) - double(c.y);
    const double dz = double(r.pose.posZ) - double(c.z);
    return std::sqrt(dx * dx + dy * dy + dz * dz);
}

/// Group records into distance shells by sorting on radius and starting a new
/// group wherever consecutive radii jump by more than `relTol` relative. The
/// same rule HeadroomAudit::GroupByRadius uses, restated for this record type
/// (the two record layouts share no field names, so the template cannot be
/// reused directly).
[[nodiscard]] std::vector<std::vector<std::uint32_t>> ShellsOf(
    std::span<const DepthPlaneRecord> records, Vector3 centre, double relTol) {
    std::vector<std::uint32_t> order(records.size());
    for (std::uint32_t i = 0; i < order.size(); ++i) order[i] = i;
    std::stable_sort(order.begin(), order.end(), [&](std::uint32_t a, std::uint32_t b) {
        return RadiusOf(records[a], centre) < RadiusOf(records[b], centre);
    });

    std::vector<std::vector<std::uint32_t>> groups;
    double prev = -1.0;
    for (std::uint32_t idx : order) {
        const double rad = RadiusOf(records[idx], centre);
        if (groups.empty() || (prev > 0.0 && rad - prev > relTol * prev)) groups.emplace_back();
        groups.back().push_back(idx);
        prev = rad;
    }
    return groups;
}

[[nodiscard]] std::string F(double v, int digits = 5) {
    if (!std::isfinite(v)) return "n/a";
    std::ostringstream os;
    os.setf(std::ios::fixed);
    os.precision(digits);
    os << v;
    return os.str();
}

/// The gate table for one group: one row per lambda.
void AppendRows(std::ostringstream& os, const std::vector<DepthPlaneLambdaRow>& rows) {
    os << "| lambda | best fixed D | fixed mean C/C_SAH | root-only mean | oracle D* mean | "
          "gain % | random mean | views | gate (>= 1.0 %) |\n";
    os << "|---:|---:|---:|---:|---:|---:|---:|---:|---|\n";
    for (const DepthPlaneLambdaRow& r : rows) {
        os << "| " << F(r.lambda) << " | " << r.bestFixedDepth << " | "
           << F(r.bestFixedDepthAny.mean) << " | " << F(r.rootOnly.mean) << " | "
           << F(r.oracleBestBudget.mean) << " | **" << F(r.gainPct, 3) << "** | "
           << F(r.randomBudget.mean) << " | " << r.oracleBestBudget.n << " | "
           << (r.passed ? "PASS" : "fail") << " |\n";
    }
}

} // namespace

DepthPlaneAuditReport AuditDepthPlanes(std::span<const DepthPlaneRecord> records,
                                       const AuditConfig& config, bool groupByRadius) {
    DepthPlaneAuditReport rep;
    rep.config = config;
    rep.groupByRadius = groupByRadius;
    rep.gateThresholdPct = static_cast<double>(config.minHeadroomPct);
    rep.views = records.size();

    for (const DepthPlaneRecord& r : records) {
        if (std::isfinite(r.sahCost) && r.sahCost > 0.0f) ++rep.validViews;
    }
    {
        std::vector<double> ones(rep.validViews, 1.0);
        rep.sah = StatsOf(ones);
    }

    // --- Pooled rows, one per lambda --------------------------------------
    for (std::uint32_t li = 0; li < kDepthPlaneLambdaCount; ++li) {
        DepthPlaneLambdaRow row =
            RowFor(records, kDepthPlaneLambdaGrid[li], config.randomSeed + li);
        row.passed = row.gainPct >= rep.gateThresholdPct;
        if (li == 0u) {
            rep.bestFixedDepthPooled = row.bestFixedDepth;
            rep.bestFixedDepthPlanes = row.bestFixedDepthAny;
            rep.rootOnlyPooled = row.rootOnly;
            rep.randomPooled = row.randomBudget;
        }
        rep.pooledRows.push_back(row);
    }

    // --- Per-shell rows ---------------------------------------------------
    if (groupByRadius && !records.empty()) {
        const Vector3 centre = OrbitCentre(records, nullptr);
        // 5 % relative, not 1e-3: the centre is the mean camera position, which
        // with few directions per shell sits slightly off the orbit centre, so
        // radii inside ONE shell spread by ~1e-3 relative (measured: 0.4 shell,
        // 8 views -> split into two groups of 4, each able to count toward the
        // ">= 2 shells" gate). Distinct shells differ by >= 1.5x by design.
        std::vector<std::vector<std::uint32_t>> groups = ShellsOf(records, centre, 0.05);

        for (const std::vector<std::uint32_t>& g : groups) {
            DepthPlaneShellAudit shell;
            std::vector<DepthPlaneRecord> sub;
            sub.reserve(g.size());
            double rsum = 0.0;
            for (std::uint32_t idx : g) {
                sub.push_back(records[idx]);
                rsum += RadiusOf(records[idx], centre);
            }
            shell.views = sub.size();
            shell.radius = rsum / static_cast<double>(sub.size());
            for (std::uint32_t li = 0; li < kDepthPlaneLambdaCount; ++li) {
                DepthPlaneLambdaRow row =
                    RowFor(sub, kDepthPlaneLambdaGrid[li], config.randomSeed + li);
                row.passed = row.gainPct >= rep.gateThresholdPct;
                shell.rows.push_back(row);
            }
            rep.shells.push_back(std::move(shell));
        }
    }

    // --- Gate 1 ------------------------------------------------------------
    // "gain >= threshold on at least two shells, for SOME lambda in the grid".
    // The best lambda is chosen by SHELL COUNT first and pooled gain second: a
    // lambda that clears the bar on three shells is a stronger result than one
    // that clears it on two with a larger pooled number, and the gate is stated
    // per shell.
    rep.shellsPassingBest = 0;
    for (std::uint32_t li = 0; li < kDepthPlaneLambdaCount; ++li) {
        std::uint32_t passing = 0;
        for (const DepthPlaneShellAudit& s : rep.shells) {
            if (li < s.rows.size() && s.rows[li].passed) ++passing;
        }
        const double pooledGain = li < rep.pooledRows.size() ? rep.pooledRows[li].gainPct : 0.0;
        const bool better = passing > rep.shellsPassingBest ||
                            (passing == rep.shellsPassingBest && pooledGain > rep.bestGainPct);
        if (better) {
            rep.shellsPassingBest = passing;
            rep.bestLambda = kDepthPlaneLambdaGrid[li];
            rep.bestGainPct = pooledGain;
        }
    }
    rep.gatePassed = rep.shellsPassingBest >= 2u;

    {
        std::ostringstream os;
        if (rep.validViews == 0) {
            os << "no usable views: every record has a non-finite or non-positive C_SAH, so no "
                  "ratio exists and no gate decision can be made";
        } else if (rep.gatePassed) {
            os << "LEARNABLE: per-view depth choice gains >= " << F(rep.gateThresholdPct, 1)
               << " % over the best fixed depth on " << rep.shellsPassingBest
               << " shells at lambda = " << F(rep.bestLambda, 5) << " (pooled gain "
               << F(rep.bestGainPct, 3) << " %)";
        } else {
            os << "NOTHING TO LEARN: the best lambda (" << F(rep.bestLambda, 5)
               << ") clears " << F(rep.gateThresholdPct, 1)
               << " % over the best fixed depth on only " << rep.shellsPassingBest
               << " shell(s) (need 2); pooled gain " << F(rep.bestGainPct, 3)
               << " %. The depth head is not worth training on this dataset.";
        }
        rep.verdictReason = os.str();
    }
    return rep;
}

std::string FormatDepthPlaneAuditMarkdown(const DepthPlaneAuditReport& report) {
    std::ostringstream os;
    os << "# Depth-budget headroom audit (`.nospdp`, Model 3)\n\n";
    os << "Question: **is choosing the split depth PER VIEW worth anything over fixing one depth "
          "for every view?**\n\n";
    os << "- views: " << report.views << " (" << report.validViews << " usable)\n";
    os << "- gate: gain >= " << F(report.gateThresholdPct, 1)
       << " % over the best fixed depth on >= 2 shells, for some lambda\n";
    os << "- best fixed depth (pooled): D = " << report.bestFixedDepthPooled
       << " (mean C/C_SAH " << F(report.bestFixedDepthPlanes.mean) << ")\n";
    os << "- **verdict: " << report.verdictReason << "**\n\n";

    os << "## Pooled\n\n";
    AppendRows(os, report.pooledRows);

    if (!report.shells.empty()) {
        os << "\n## Per distance shell\n\n";
        for (std::size_t i = 0; i < report.shells.size(); ++i) {
            const DepthPlaneShellAudit& s = report.shells[i];
            os << "\n### shell " << i << " (mean radius " << F(s.radius, 4) << ", " << s.views
               << " views)\n\n";
            AppendRows(os, s.rows);
        }
    }

    os << "\n## Not reported, and why\n\n";
    os << "Plan section 1.2 row (d), \"best fixed depth with the best constant planes\", needs the "
          "cost of a tree built from ONE pose-independent (axis, t) set. That number cannot be "
          "derived from the stored cost vectors -- it requires rebuilding the tree per view with "
          "the constant planes and re-tracing that view's rays -- so this audit does not print a "
          "number for it rather than estimating one.\n";
    return os.str();
}

std::string FormatDepthPlaneAuditJson(const DepthPlaneAuditReport& report) {
    std::ostringstream os;
    const auto jsonRow = [&os](const DepthPlaneLambdaRow& r) {
        os << "{\"lambda\": " << r.lambda << ", \"bestFixedDepth\": " << r.bestFixedDepth
           << ", \"fixedMean\": " << (std::isfinite(r.bestFixedDepthAny.mean)
                                          ? std::to_string(r.bestFixedDepthAny.mean) : "null")
           << ", \"oracleMean\": " << (std::isfinite(r.oracleBestBudget.mean)
                                           ? std::to_string(r.oracleBestBudget.mean) : "null")
           << ", \"rootOnlyMean\": " << (std::isfinite(r.rootOnly.mean)
                                             ? std::to_string(r.rootOnly.mean) : "null")
           << ", \"randomMean\": " << (std::isfinite(r.randomBudget.mean)
                                           ? std::to_string(r.randomBudget.mean) : "null")
           << ", \"gainPct\": " << r.gainPct << ", \"passed\": "
           << (r.passed ? "true" : "false") << ", \"views\": " << r.oracleBestBudget.n << "}";
    };

    os << "{\n  \"views\": " << report.views << ",\n  \"validViews\": " << report.validViews
       << ",\n  \"gateThresholdPct\": " << report.gateThresholdPct
       << ",\n  \"gatePassed\": " << (report.gatePassed ? "true" : "false")
       << ",\n  \"passingShells\": " << report.shellsPassingBest
       << ",\n  \"bestLambda\": " << report.bestLambda
       << ",\n  \"bestGainPct\": " << report.bestGainPct
       << ",\n  \"bestFixedDepthPooled\": " << report.bestFixedDepthPooled
       << ",\n  \"shellCount\": " << report.shells.size()
       << ",\n  \"verdict\": \"" << (report.gatePassed ? "LEARNABLE" : "NOTHING_TO_LEARN")
       << "\",\n  \"reason\": \"" << report.verdictReason << "\",\n";

    os << "  \"pooled\": [\n";
    for (std::size_t i = 0; i < report.pooledRows.size(); ++i) {
        os << "    ";
        jsonRow(report.pooledRows[i]);
        os << (i + 1 < report.pooledRows.size() ? ",\n" : "\n");
    }
    os << "  ],\n  \"shells\": [\n";
    for (std::size_t i = 0; i < report.shells.size(); ++i) {
        os << "    {\"radius\": " << report.shells[i].radius
           << ", \"views\": " << report.shells[i].views << ", \"rows\": [";
        for (std::size_t j = 0; j < report.shells[i].rows.size(); ++j) {
            if (j) os << ", ";
            jsonRow(report.shells[i].rows[j]);
        }
        os << "]}" << (i + 1 < report.shells.size() ? ",\n" : "\n");
    }
    os << "  ]\n}\n";
    return os.str();
}

} // namespace nosp::spatial
