#include "nosp/spatial/HeadroomAudit.hpp"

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
