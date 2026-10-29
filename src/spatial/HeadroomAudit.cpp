#include "nosp/spatial/HeadroomAudit.hpp"
#include "nosp/spatial/HeadroomAuditStats.hpp"

#include <algorithm>
#include <cmath>
#include <iomanip>
#include <limits>
#include <sstream>
#include <vector>

namespace nosp::spatial {
namespace {

constexpr std::uint32_t kOffsetsPerAxis = 51; // frozen grid: 3 axes x 51 offsets (step 0.02)

double Percentile(std::vector<double> v, double pct) {
    if (v.empty()) return 0.0;
    std::sort(v.begin(), v.end());
    // Linear interpolation between closest ranks (numpy's default).
    const double pos = (pct / 100.0) * double(v.size() - 1);
    const std::size_t lo = static_cast<std::size_t>(std::floor(pos));
    const std::size_t hi = std::min(lo + 1, v.size() - 1);
    const double frac = pos - double(lo);
    return v[lo] + (v[hi] - v[lo]) * frac;
}

RatioStats Summarize(const std::vector<double>& ratios, std::size_t nonFinite) {
    RatioStats s;
    s.n = ratios.size();
    s.nonFinite = nonFinite;
    if (ratios.empty()) return s;
    double sum = 0.0;
    std::size_t beats = 0, beats1 = 0;
    for (double r : ratios) {
        sum += r;
        if (r <= 1.0) ++beats;
        if (r <= 0.99) ++beats1;
    }
    s.mean = sum / double(ratios.size());
    s.median = Percentile(ratios, 50.0);
    s.p10 = Percentile(ratios, 10.0);
    s.p90 = Percentile(ratios, 90.0);
    s.beatsSahPct = 100.0 * double(beats) / double(ratios.size());
    s.beatsSahBy1PctPct = 100.0 * double(beats1) / double(ratios.size());
    return s;
}

bool UsableSah(const DatasetRecord& r) {
    return std::isfinite(r.sahCost) && r.sahCost > 0.0f;
}

/// splitmix64 -> uniform index in [0, n): platform-identical.
std::uint32_t NextIndex(std::uint64_t& state, std::uint32_t n) {
    state += 0x9E3779B97F4A7C15ull;
    std::uint64_t z = state;
    z = (z ^ (z >> 30)) * 0xBF58476D1CE4E5B9ull;
    z = (z ^ (z >> 27)) * 0x94D049BB133111EBull;
    z = z ^ (z >> 31);
    return static_cast<std::uint32_t>(z % n);
}

CellRow MakeCellRow(std::span<const DatasetRecord> records, std::uint32_t index) {
    CellRow row;
    row.valid = true;
    row.index = index;
    row.axis = static_cast<int>(index / kOffsetsPerAxis);
    row.t = float(index % kOffsetsPerAxis) / float(kOffsetsPerAxis - 1);
    row.stats = CellRatioStats(records, index);
    return row;
}

std::string F(double v, int precision) {
    std::ostringstream ss;
    ss << std::fixed << std::setprecision(precision) << v;
    return ss.str();
}

} // namespace

RatioStats CellRatioStats(std::span<const DatasetRecord> records, std::uint32_t cellIndex) {
    std::vector<double> ratios;
    ratios.reserve(records.size());
    std::size_t nonFinite = 0;
    for (const auto& r : records) {
        if (!UsableSah(r) || cellIndex >= kCandidateCount) { ++nonFinite; continue; }
        const float c = r.costVector[cellIndex];
        if (!std::isfinite(c)) { ++nonFinite; continue; }
        ratios.push_back(double(c) / double(r.sahCost));
    }
    return Summarize(ratios, nonFinite);
}

RatioStats OracleRatioStats(std::span<const DatasetRecord> records) {
    std::vector<double> ratios;
    ratios.reserve(records.size());
    std::size_t nonFinite = 0;
    for (const auto& r : records) {
        float best = std::numeric_limits<float>::infinity();
        for (std::size_t k = 0; k < kCandidateCount; ++k) {
            if (std::isfinite(r.costVector[k]) && r.costVector[k] < best) best = r.costVector[k];
        }
        if (!UsableSah(r) || !std::isfinite(best)) { ++nonFinite; continue; }
        ratios.push_back(double(best) / double(r.sahCost));
    }
    return Summarize(ratios, nonFinite);
}

std::vector<CellRow> FixedCellProfile(std::span<const DatasetRecord> records) {
    std::vector<CellRow> profile;
    profile.reserve(kCandidateCount);
    for (std::uint32_t k = 0; k < kCandidateCount; ++k) profile.push_back(MakeCellRow(records, k));
    return profile;
}

AuditReport AuditHeadroom(std::span<const DatasetRecord> records, const AuditConfig& config,
                          const BoundingBox* sceneBounds) {
    AuditReport rep;
    rep.config = config;
    rep.views = records.size();
    if (records.empty()) {
        rep.verdictReason = "no records";
        return rep;
    }

    rep.oracle = OracleRatioStats(records);

    // Best constant: lowest mean ratio among cells finite on EVERY view (a
    // cell that is rejected on some view cannot be a pose-independent policy).
    // Ties resolve to the lowest index, so the choice is deterministic.
    double bestMean = std::numeric_limits<double>::infinity();
    std::uint32_t bestIdx = 0;
    std::uint32_t finiteEverywhere = 0;
    for (std::uint32_t k = 0; k < kCandidateCount; ++k) {
        bool allFinite = true;
        double sum = 0.0;
        for (const auto& r : records) {
            if (!UsableSah(r) || !std::isfinite(r.costVector[k])) { allFinite = false; break; }
            sum += double(r.costVector[k]) / double(r.sahCost);
        }
        if (!allFinite) continue;
        ++finiteEverywhere;
        const double mean = sum / double(records.size());
        if (mean < bestMean) {
            bestMean = mean;
            bestIdx = k;
        }
    }
    rep.cellsFiniteEverywhere = finiteEverywhere;
    if (finiteEverywhere > 0) rep.bestConstant = MakeCellRow(records, bestIdx);

    // "How many fixed cells beat SAH on average" (mean over each cell's finite views).
    for (std::uint32_t k = 0; k < kCandidateCount; ++k) {
        const RatioStats s = CellRatioStats(records, k);
        if (s.n == 0) continue;
        ++rep.cellsScoredOnMean;
        if (s.mean < 1.0) ++rep.cellsBelowSahOnMean;
    }

    // Spatial median: largest-extent axis at t = 0.50.
    if (sceneBounds != nullptr) {
        const float ex = sceneBounds->max.x - sceneBounds->min.x;
        const float ey = sceneBounds->max.y - sceneBounds->min.y;
        const float ez = sceneBounds->max.z - sceneBounds->min.z;
        const std::uint32_t axis = (ex >= ey && ex >= ez) ? 0u : (ey >= ez ? 1u : 2u);
        rep.spatialMedian = MakeCellRow(records, axis * kOffsetsPerAxis + kOffsetsPerAxis / 2);
    }

    // Random: one uniformly drawn FINITE cell per view.
    {
        std::uint64_t state = config.randomSeed;
        std::vector<double> ratios;
        std::size_t nonFinite = 0;
        std::vector<std::uint32_t> finite;
        finite.reserve(kCandidateCount);
        for (const auto& r : records) {
            finite.clear();
            for (std::uint32_t k = 0; k < kCandidateCount; ++k) {
                if (std::isfinite(r.costVector[k])) finite.push_back(k);
            }
            if (!UsableSah(r) || finite.empty()) { ++nonFinite; continue; }
            const std::uint32_t k = finite[NextIndex(state, static_cast<std::uint32_t>(finite.size()))];
            ratios.push_back(double(r.costVector[k]) / double(r.sahCost));
        }
        rep.random = Summarize(ratios, nonFinite);
    }

    // Label diagnostics.
    std::size_t ties = 0;
    std::array<std::size_t, 3> inf{};
    for (const auto& r : records) {
        if (r.nearTie) ++ties;
        for (std::uint32_t k = 0; k < kCandidateCount; ++k) {
            if (!std::isfinite(r.costVector[k])) ++inf[k / kOffsetsPerAxis];
        }
    }
    rep.nearTiePct = 100.0 * double(ties) / double(records.size());
    for (int a = 0; a < 3; ++a) {
        rep.infPctPerAxis[size_t(a)] = 100.0 * double(inf[size_t(a)]) /
                                       double(records.size() * kOffsetsPerAxis);
    }

    // Verdict.
    rep.oracleGainVsSahPct = (1.0 - rep.oracle.mean) * 100.0;
    rep.oracleGainVsConstPct = rep.bestConstant.valid
                                   ? (rep.bestConstant.stats.mean - rep.oracle.mean) * 100.0
                                   : rep.oracleGainVsSahPct;
    const double thr = double(config.minHeadroomPct);
    if (rep.oracle.n == 0) {
        rep.learnable = false;
        rep.verdictReason = "no view has a finite oracle";
    } else if (rep.oracleGainVsSahPct < thr) {
        rep.learnable = false;
        rep.verdictReason = "the per-view oracle beats SAH by only " + F(rep.oracleGainVsSahPct, 3) +
                            "% (< " + F(thr, 3) + "% threshold)";
    } else if (rep.oracleGainVsConstPct < thr) {
        rep.learnable = false;
        rep.verdictReason = "the per-view oracle beats the best constant cell by only " +
                            F(rep.oracleGainVsConstPct, 3) + "% (< " + F(thr, 3) +
                            "% threshold): a pose-independent split captures the headroom";
    } else {
        rep.learnable = true;
        rep.verdictReason = "the per-view oracle beats SAH by " + F(rep.oracleGainVsSahPct, 3) +
                            "% and the best constant cell by " + F(rep.oracleGainVsConstPct, 3) +
                            "% (>= " + F(thr, 3) + "% threshold)";
    }
    return rep;
}

std::string FormatAuditMarkdown(const AuditReport& rep) {
    std::ostringstream md;
    const char* axisName[3] = { "X", "Y", "Z" };
    auto row = [&](const std::string& name, const RatioStats& s) {
        md << "| " << name << " | " << s.n << " | " << s.nonFinite << " | " << F(s.mean, 5) << " | "
           << F(s.median, 5) << " | " << F(s.p10, 5) << " | " << F(s.p90, 5) << " | "
           << F(s.beatsSahPct, 2) << " % | " << F(s.beatsSahBy1PctPct, 2) << " % |\n";
    };
    md << "## Verdict: " << (rep.learnable ? "LEARNABLE" : "NOTHING TO LEARN") << "\n\n";
    md << rep.verdictReason << ".\n\n";
    md << "| | Value |\n|---|---:|\n";
    md << "| views | " << rep.views << " |\n";
    md << "| threshold (min headroom) | " << F(rep.config.minHeadroomPct, 3) << " % |\n";
    md << "| oracle gain vs SAH | " << F(rep.oracleGainVsSahPct, 4) << " % |\n";
    md << "| oracle gain vs best constant cell (view-dependence index) | "
       << F(rep.oracleGainVsConstPct, 4) << " % |\n\n";

    md << "## Baseline rows (C / C_SAH per view; 1.00000 = SAH; lower is better)\n\n";
    md << "| row | n | non-finite | mean | median | P10 | P90 | <= SAH | <= 0.99 SAH |\n";
    md << "|---|---:|---:|---:|---:|---:|---:|---:|---:|\n";
    row("oracle (per-view best cell)", rep.oracle);
    if (rep.bestConstant.valid) {
        row(std::string("best constant cell (") + axisName[rep.bestConstant.axis] + ", t=" +
                F(rep.bestConstant.t, 2) + ")", rep.bestConstant.stats);
    } else {
        md << "| best constant cell | - | - | no cell is finite on every view | | | | | |\n";
    }
    if (rep.spatialMedian.valid) {
        row(std::string("spatial median (") + axisName[rep.spatialMedian.axis] + ", t=0.50)",
            rep.spatialMedian.stats);
    }
    row("random finite cell (seed " + std::to_string(rep.config.randomSeed) + ")", rep.random);
    md << "\n";

    md << "## Label diagnostics\n\n";
    md << "| | Value |\n|---|---:|\n";
    md << "| cells finite on every view | " << rep.cellsFiniteEverywhere << " / " << kCandidateCount << " |\n";
    md << "| fixed cells with mean C/C_SAH < 1.000 | " << rep.cellsBelowSahOnMean << " of "
       << rep.cellsScoredOnMean << " scored |\n";
    md << "| near-tie views (2nd best within 1 %) | " << F(rep.nearTiePct, 2) << " % |\n";
    md << "| rejected (+inf) cells, X / Y / Z | " << F(rep.infPctPerAxis[0], 2) << " % / "
       << F(rep.infPctPerAxis[1], 2) << " % / " << F(rep.infPctPerAxis[2], 2) << " % |\n";
    return md.str();
}

std::vector<RadiusGroup> GroupByRadius(std::span<const DatasetRecord> records, Vector3 center,
                                       const AuditConfig& config, const BoundingBox* sceneBounds,
                                       double relTol) {
    std::vector<std::pair<double, std::size_t>> byRadius;
    byRadius.reserve(records.size());
    for (std::size_t i = 0; i < records.size(); ++i) {
        const auto& r = records[i];
        const double dx = double(r.pose.posX) - double(center.x);
        const double dy = double(r.pose.posY) - double(center.y);
        const double dz = double(r.pose.posZ) - double(center.z);
        byRadius.push_back({ std::sqrt(dx * dx + dy * dy + dz * dz), i });
    }
    std::sort(byRadius.begin(), byRadius.end(),
             [](const auto& a, const auto& b) { return a.first < b.first; });

    std::vector<RadiusGroup> groups;
    std::size_t start = 0;
    while (start < byRadius.size()) {
        std::size_t end = start + 1;
        double sum = byRadius[start].first;
        while (end < byRadius.size() &&
              byRadius[end].first <= byRadius[end - 1].first * (1.0 + relTol)) {
            sum += byRadius[end].first;
            ++end;
        }
        std::vector<DatasetRecord> group;
        group.reserve(end - start);
        for (std::size_t k = start; k < end; ++k) group.push_back(records[byRadius[k].second]);

        RadiusGroup g;
        g.radius = sum / double(end - start);
        g.report = AuditHeadroom(group, config, sceneBounds);
        groups.push_back(std::move(g));
        start = end;
    }
    return groups;
}

std::string FormatRadiusGroupsMarkdown(const std::vector<RadiusGroup>& groups, const AuditReport& pooled) {
    std::ostringstream md;
    md << "## Per-distance breakdown (" << groups.size() << " shells)\n\n";
    md << "| shell radius | views | oracle x SAH | oracle gain vs SAH | oracle gain vs best constant | verdict |\n";
    md << "|---:|---:|---:|---:|---:|---|\n";
    for (const auto& g : groups) {
        md << "| " << F(g.radius, 5) << " | " << g.report.views << " | " << F(g.report.oracle.mean, 5)
           << " | " << F(g.report.oracleGainVsSahPct, 3) << " % | "
           << F(g.report.oracleGainVsConstPct, 3) << " % | "
           << (g.report.learnable ? "LEARNABLE" : "nothing to learn") << " |\n";
    }
    md << "| **pooled (all shells)** | " << pooled.views << " | " << F(pooled.oracle.mean, 5) << " | "
       << F(pooled.oracleGainVsSahPct, 3) << " % | " << F(pooled.oracleGainVsConstPct, 3) << " % | "
       << (pooled.learnable ? "LEARNABLE" : "nothing to learn") << " |\n\n";
    return md.str();
}

} // namespace nosp::spatial

// =============================================================================
// HeadroomAuditStats.hpp definitions (opt-in statistics). Kept in this TU so no
// build target needs a new source file; the declarations live in their own
// header so DepthPlaneAudit.hpp's include graph (nosp_depthplane_datagen) is
// untouched. Nothing above this line was changed by that work.
// =============================================================================
namespace nosp::spatial {
namespace {

double RadiusOf(const DatasetRecord& r, Vector3 c) {
    const double dx = double(r.pose.posX) - double(c.x);
    const double dy = double(r.pose.posY) - double(c.y);
    const double dz = double(r.pose.posZ) - double(c.z);
    return std::sqrt(dx * dx + dy * dy + dz * dz);
}

/// Index of the lowest-cost finite cell (lowest index on ties); kCandidateCount if none.
std::uint32_t ArgminCell(const DatasetRecord& r) {
    std::uint32_t best = kCandidateCount;
    float bc = std::numeric_limits<float>::infinity();
    for (std::uint32_t k = 0; k < kCandidateCount; ++k) {
        if (std::isfinite(r.costVector[k]) && r.costVector[k] < bc) { bc = r.costVector[k]; best = k; }
    }
    return best;
}

} // namespace

std::vector<RecordGroup> PartitionByRadius(std::span<const DatasetRecord> records, Vector3 center,
                                           double relTol) {
    std::vector<std::pair<double, std::size_t>> byRadius;
    byRadius.reserve(records.size());
    for (std::size_t i = 0; i < records.size(); ++i) byRadius.push_back({ RadiusOf(records[i], center), i });
    std::sort(byRadius.begin(), byRadius.end(),
              [](const auto& a, const auto& b) { return a.first < b.first; });
    std::vector<RecordGroup> groups;
    std::size_t start = 0;
    while (start < byRadius.size()) {
        std::size_t end = start + 1;
        double sum = byRadius[start].first;
        while (end < byRadius.size() && byRadius[end].first <= byRadius[end - 1].first * (1.0 + relTol)) {
            sum += byRadius[end].first;
            ++end;
        }
        RecordGroup g;
        g.records.reserve(end - start);
        for (std::size_t k = start; k < end; ++k) g.records.push_back(records[byRadius[k].second]);
        g.key = sum / double(end - start);
        g.label = F(g.key, 5);
        groups.push_back(std::move(g));
        start = end;
    }
    return groups;
}

std::vector<RecordGroup> PartitionByRadiusDecade(std::span<const DatasetRecord> records, Vector3 center,
                                                 double rRef, double base) {
    std::vector<RecordGroup> groups;
    if (!(rRef > 0.0) || !(base > 1.0)) return groups;
    std::vector<std::pair<long long, std::size_t>> keyed;
    std::vector<double> radius(records.size());
    keyed.reserve(records.size());
    const double invLogBase = 1.0 / std::log(base);
    for (std::size_t i = 0; i < records.size(); ++i) {
        radius[i] = RadiusOf(records[i], center);
        if (!(radius[i] > 0.0)) continue; // camera at the centre: no defined bin
        // +1e-9 keeps an exact power of the base (e.g. r = 2*rRef) in its own bin
        // despite log() rounding.
        keyed.push_back({ static_cast<long long>(std::floor(std::log(radius[i] / rRef) * invLogBase + 1e-9)), i });
    }
    std::stable_sort(keyed.begin(), keyed.end(),
                     [](const auto& a, const auto& b) { return a.first < b.first; });
    std::size_t start = 0;
    while (start < keyed.size()) {
        std::size_t end = start;
        double sum = 0.0;
        RecordGroup g;
        while (end < keyed.size() && keyed[end].first == keyed[start].first) {
            g.records.push_back(records[keyed[end].second]);
            sum += radius[keyed[end].second];
            ++end;
        }
        g.key = sum / double(end - start);
        g.label = "bin " + std::to_string(keyed[start].first) + " (r~" + F(g.key, 5) + ")";
        groups.push_back(std::move(g));
        start = end;
    }
    return groups;
}

std::vector<RadiusGroup> AuditGroups(const std::vector<RecordGroup>& groups, const AuditConfig& config,
                                     const BoundingBox* sceneBounds) {
    std::vector<RadiusGroup> out;
    out.reserve(groups.size());
    for (const auto& g : groups) {
        RadiusGroup rg;
        rg.radius = g.key;
        rg.report = AuditHeadroom(g.records, config, sceneBounds);
        out.push_back(std::move(rg));
    }
    return out;
}

GainCI BootstrapGainCI(std::span<const DatasetRecord> records, const AuditConfig& config,
                       const BootstrapConfig& boot) {
    GainCI ci;
    ci.samples = boot.samples;
    ci.seed = boot.seed;
    if (records.empty() || boot.samples == 0) return ci;
    const AuditReport rep = AuditHeadroom(records, config);
    if (!rep.bestConstant.valid) return ci;
    ci.gainPct = rep.oracleGainVsConstPct;

    // Cells finite on every (usable) view: the only admissible constants, exactly
    // as in AuditHeadroom. Their ratios and each view's oracle ratio, once.
    const std::size_t n = records.size();
    std::vector<std::uint32_t> cells;
    for (std::uint32_t k = 0; k < kCandidateCount; ++k) {
        bool ok = true;
        for (const auto& r : records) {
            if (!UsableSah(r) || !std::isfinite(r.costVector[k])) { ok = false; break; }
        }
        if (ok) cells.push_back(k);
    }
    const std::size_t m = cells.size();
    std::vector<double> ratio(n * m), oracle(n);
    for (std::size_t v = 0; v < n; ++v) {
        const auto& r = records[v];
        for (std::size_t j = 0; j < m; ++j) ratio[v * m + j] = double(r.costVector[cells[j]]) / double(r.sahCost);
        float best = std::numeric_limits<float>::infinity();
        for (std::size_t k = 0; k < kCandidateCount; ++k) {
            if (std::isfinite(r.costVector[k]) && r.costVector[k] < best) best = r.costVector[k];
        }
        oracle[v] = double(best) / double(r.sahCost);
    }

    std::uint64_t state = boot.seed;
    std::vector<double> gains;
    gains.reserve(boot.samples);
    std::vector<std::uint32_t> w(n);
    std::vector<double> sums(m);
    for (std::size_t b = 0; b < boot.samples; ++b) {
        std::fill(w.begin(), w.end(), 0u);
        for (std::size_t i = 0; i < n; ++i) ++w[NextIndex(state, static_cast<std::uint32_t>(n))];
        std::fill(sums.begin(), sums.end(), 0.0);
        double oSum = 0.0;
        for (std::size_t v = 0; v < n; ++v) {
            if (w[v] == 0) continue;
            const double wv = double(w[v]);
            oSum += wv * oracle[v];
            const double* row = &ratio[v * m];
            for (std::size_t j = 0; j < m; ++j) sums[j] += wv * row[j];
        }
        double bestSum = sums[0];
        for (std::size_t j = 1; j < m; ++j) bestSum = std::min(bestSum, sums[j]);
        gains.push_back((bestSum - oSum) / double(n) * 100.0);
    }
    ci.valid = true;
    ci.ciLowPct = Percentile(gains, 2.5);
    ci.ciHighPct = Percentile(gains, 97.5);
    ci.learnableByCi = ci.ciLowPct >= double(config.minHeadroomPct) &&
                       rep.oracleGainVsSahPct >= double(config.minHeadroomPct);
    return ci;
}

TransferRegret ComputeTransferRegret(const std::vector<RecordGroup>& groups) {
    TransferRegret tr;
    const std::size_t g = groups.size();
    tr.groups = g;
    tr.matrix.assign(g * g, std::numeric_limits<double>::quiet_NaN());
    tr.n.assign(g * g, 0);
    tr.dropped.assign(g * g, 0);
    std::vector<std::vector<const DatasetRecord*>> ordered(g);
    for (std::size_t a = 0; a < g; ++a) {
        for (const auto& r : groups[a].records) ordered[a].push_back(&r);
        std::stable_sort(ordered[a].begin(), ordered[a].end(),
                         [](const DatasetRecord* x, const DatasetRecord* y) {
                             return x->pose.viewpointId < y->pose.viewpointId;
                         });
    }
    for (std::size_t a = 0; a < g; ++a) {
        for (std::size_t b = 0; b < g; ++b) {
            if (ordered[a].size() != ordered[b].size() || ordered[a].empty()) continue;
            double sum = 0.0;
            std::size_t cnt = 0, drop = 0;
            for (std::size_t v = 0; v < ordered[a].size(); ++v) {
                const DatasetRecord& ra = *ordered[a][v];
                const DatasetRecord& rb = *ordered[b][v];
                const std::uint32_t ca = ArgminCell(ra);
                const std::uint32_t cb = ArgminCell(rb);
                if (ca == kCandidateCount || cb == kCandidateCount) { ++drop; continue; }
                const float costAinB = rb.costVector[ca];
                const float costBinB = rb.costVector[cb];
                if (!std::isfinite(costAinB) || !(costBinB > 0.0f)) { ++drop; continue; }
                sum += double(costAinB) / double(costBinB);
                ++cnt;
            }
            tr.n[a * g + b] = cnt;
            tr.dropped[a * g + b] = drop;
            if (cnt > 0) tr.matrix[a * g + b] = sum / double(cnt) - 1.0;
        }
    }
    return tr;
}

double FramingFraction(std::span<const Vector3> points, Vector3 eye, Vector3 target, Vector3 up,
                       double fovyDeg, double aspect) {
    if (points.empty() || !(fovyDeg > 0.0 && fovyDeg < 180.0)) return 0.0;
    if (!(aspect > 0.0)) aspect = 1.0;
    double f[3] = { double(target.x) - double(eye.x), double(target.y) - double(eye.y),
                    double(target.z) - double(eye.z) };
    const double fl = std::sqrt(f[0] * f[0] + f[1] * f[1] + f[2] * f[2]);
    if (!(fl > 0.0)) return 0.0;
    for (double& c : f) c /= fl;
    double r[3] = { f[1] * double(up.z) - f[2] * double(up.y), f[2] * double(up.x) - f[0] * double(up.z),
                    f[0] * double(up.y) - f[1] * double(up.x) };
    const double rl = std::sqrt(r[0] * r[0] + r[1] * r[1] + r[2] * r[2]);
    if (!(rl > 1e-12)) return 0.0;
    for (double& c : r) c /= rl;
    const double u[3] = { r[1] * f[2] - r[2] * f[1], r[2] * f[0] - r[0] * f[2], r[0] * f[1] - r[1] * f[0] };
    const double ty = std::tan(fovyDeg * 0.5 * (3.14159265358979323846 / 180.0));
    const double tx = ty * aspect;
    std::size_t inside = 0;
    for (const Vector3& p : points) {
        const double d[3] = { double(p.x) - double(eye.x), double(p.y) - double(eye.y), double(p.z) - double(eye.z) };
        const double depth = d[0] * f[0] + d[1] * f[1] + d[2] * f[2];
        if (!(depth > 0.0)) continue;
        const double x = d[0] * r[0] + d[1] * r[1] + d[2] * r[2];
        const double y = d[0] * u[0] + d[1] * u[1] + d[2] * u[2];
        if (std::fabs(x) <= depth * tx && std::fabs(y) <= depth * ty) ++inside;
    }
    return double(inside) / double(points.size());
}

std::vector<double> FramingPerView(std::span<const DatasetRecord> records, std::span<const Vector3> centroids,
                                   Vector3 target, double fovyFallbackDeg, double aspect) {
    std::vector<double> phi;
    phi.reserve(records.size());
    for (const auto& r : records) {
        const Vector3 eye = { r.pose.posX, r.pose.posY, r.pose.posZ };
        const double dx = double(target.x) - double(eye.x), dy = double(target.y) - double(eye.y),
                     dz = double(target.z) - double(eye.z);
        const double len = std::sqrt(dx * dx + dy * dy + dz * dz);
        const bool nearPole = len > 0.0 && std::fabs(dy / len) > 0.999;
        const Vector3 up = nearPole ? Vector3{ 0.0f, 0.0f, 1.0f } : Vector3{ 0.0f, 1.0f, 0.0f };
        const double fovy = (r.pose.fov > 0.0f) ? double(r.pose.fov) : fovyFallbackDeg;
        phi.push_back(FramingFraction(centroids, eye, target, up, fovy, aspect));
    }
    return phi;
}

FramingStats SummarizeFraming(const std::vector<double>& phi) {
    FramingStats s;
    s.n = phi.size();
    if (phi.empty()) return s;
    double sum = 0.0;
    s.min = phi[0];
    for (double v : phi) { sum += v; s.min = std::min(s.min, v); }
    s.mean = sum / double(phi.size());
    s.p10 = Percentile(phi, 10.0);
    return s;
}

} // namespace nosp::spatial
