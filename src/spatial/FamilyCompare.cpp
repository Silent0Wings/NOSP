#include "nosp/spatial/FamilyCompare.hpp"

#include "nosp/spatial/DatasetSchema.hpp"
#include "nosp/spatial/FamilyDatasetSchema.hpp"

#include <algorithm>
#include <cmath>
#include <cstdio>
#include <limits>
#include <sstream>

namespace nosp::spatial {

std::vector<std::uint32_t> EqualBudgetIndices(std::uint32_t candidates, std::uint32_t budget) {
    std::vector<std::uint32_t> idx;
    if (candidates == 0) return idx;
    if (budget >= candidates || budget == 0) {
        idx.resize(candidates);
        for (std::uint32_t i = 0; i < candidates; ++i) idx[i] = i;
        return idx;
    }
    idx.reserve(budget);
    for (std::uint32_t k = 0; k < budget; ++k) {
        const double pos = (double(k) + 0.5) * double(candidates) / double(budget);
        idx.push_back(std::min(candidates - 1, std::uint32_t(pos)));
    }
    return idx;
}

namespace {

constexpr float kInf = std::numeric_limits<float>::infinity();

/// Per-view best over the chosen candidate subset.
std::vector<float> ViewBest(const FamilyCostTable& f, std::uint32_t views,
                            const std::vector<std::uint32_t>& subset) {
    std::vector<float> best(views, kInf);
    for (std::uint32_t v = 0; v < views; ++v) {
        const float* row = f.costs.data() + std::size_t(v) * f.candidates;
        for (const std::uint32_t c : subset) {
            const float x = row[c];
            if (std::isfinite(x) && x < best[v]) best[v] = x;
        }
    }
    return best;
}

std::vector<FamilyStats> StatsFor(const FamilyCompareInput& in,
                                  const std::vector<std::vector<std::uint32_t>>& subsets,
                                  double tieRel, std::vector<int>& winners) {
    const std::size_t nf = in.families.size();
    std::vector<std::vector<float>> best(nf);
    for (std::size_t f = 0; f < nf; ++f) best[f] = ViewBest(in.families[f], in.views, subsets[f]);

    std::vector<FamilyStats> out(nf);
    winners.assign(in.views, -2);
    for (std::uint32_t v = 0; v < in.views; ++v) {
        float vb = kInf;
        for (std::size_t f = 0; f < nf; ++f) vb = std::min(vb, best[f][v]);
        if (!std::isfinite(vb)) continue;
        int count = 0;
        int who = -1;
        for (std::size_t f = 0; f < nf; ++f) {
            if (std::isfinite(best[f][v]) && double(best[f][v]) <= double(vb) * (1.0 + tieRel)) {
                ++count;
                who = int(f);
            }
        }
        if (count == 1) {
            winners[v] = who;
            ++out[std::size_t(who)].wins;
        } else {
            winners[v] = -1;
            for (std::size_t f = 0; f < nf; ++f) {
                if (std::isfinite(best[f][v]) && double(best[f][v]) <= double(vb) * (1.0 + tieRel)) {
                    ++out[f].ties;
                }
            }
        }
    }

    for (std::size_t f = 0; f < nf; ++f) {
        const FamilyCostTable& t = in.families[f];
        FamilyStats& s = out[f];
        s.name = t.name;
        s.candidates = std::uint32_t(subsets[f].size());
        double sumBest = 0.0;
        double sumHead = 0.0;
        for (std::uint32_t v = 0; v < in.views; ++v) {
            if (!std::isfinite(best[f][v])) continue;
            ++s.validViews;
            sumBest += best[f][v];
            const double sah = (v < in.sahCost.size()) ? double(in.sahCost[v]) : 0.0;
            if (sah > 0.0) sumHead += (sah - double(best[f][v])) / sah * 100.0;
        }
        if (s.validViews > 0) {
            s.meanOracle = sumBest / s.validViews;
            s.meanHeadroomPct = sumHead / s.validViews;
        }
        // Best constant candidate: lowest mean over views where it is finite,
        // requiring finiteness on every valid view (a candidate that is
        // unscoreable somewhere cannot be "the one fixed choice").
        double bestMean = std::numeric_limits<double>::infinity();
        for (const std::uint32_t c : subsets[f]) {
            double sum = 0.0;
            std::uint32_t n = 0;
            bool ok = true;
            for (std::uint32_t v = 0; v < in.views; ++v) {
                if (!std::isfinite(best[f][v])) continue;
                const float x = t.costs[std::size_t(v) * t.candidates + c];
                if (!std::isfinite(x)) { ok = false; break; }
                sum += x;
                ++n;
            }
            if (ok && n > 0 && sum / n < bestMean) {
                bestMean = sum / n;
                s.bestConstIndex = c;
            }
        }
        if (std::isfinite(bestMean)) {
            s.meanBestConst = bestMean;
            s.viewDependencePct = (bestMean > 0.0) ? (bestMean - s.meanOracle) / bestMean * 100.0 : 0.0;
        }
    }
    return out;
}

} // namespace

FamilyCompareReport CompareFamilies(const FamilyCompareInput& input, double tieRel) {
    FamilyCompareReport r;
    r.views = input.views;
    r.tieRel = tieRel;
    FamilyCompareInput in = input;
    in.families.erase(std::remove_if(in.families.begin(), in.families.end(),
                                     [](const FamilyCostTable& f) { return f.candidates == 0; }),
                      in.families.end());
    if (in.families.empty() || in.views == 0) return r;

    r.equalBudget = std::numeric_limits<std::uint32_t>::max();
    for (const auto& f : in.families) r.equalBudget = std::min(r.equalBudget, f.candidates);

    std::vector<std::vector<std::uint32_t>> fullSub;
    std::vector<std::vector<std::uint32_t>> eqSub;
    for (const auto& f : in.families) {
        fullSub.push_back(EqualBudgetIndices(f.candidates, f.candidates));
        eqSub.push_back(EqualBudgetIndices(f.candidates, r.equalBudget));
    }
    r.full = StatsFor(in, fullSub, tieRel, r.perViewWinnerFull);
    r.equal = StatsFor(in, eqSub, tieRel, r.perViewWinnerEqual);

    // Verdicts: built only from numbers printed in the tables.
    auto leader = [](const std::vector<FamilyStats>& s) {
        std::size_t b = 0;
        for (std::size_t i = 1; i < s.size(); ++i) {
            if (s[i].validViews > 0 && (s[b].validViews == 0 || s[i].meanOracle < s[b].meanOracle)) b = i;
        }
        return b;
    };
    char buf[320];
    const std::size_t lf = leader(r.full);
    const std::size_t le = leader(r.equal);
    std::snprintf(buf, sizeof(buf),
                  "At full budget, %s has the lowest mean oracle cost (%.4f) and wins %u of %u views outright.",
                  r.full[lf].name.c_str(), r.full[lf].meanOracle, r.full[lf].wins, r.views);
    r.verdicts.emplace_back(buf);
    std::snprintf(buf, sizeof(buf),
                  "At equal budget (%u candidates each), %s has the lowest mean oracle cost (%.4f) and wins %u of %u views outright.",
                  r.equalBudget, r.equal[le].name.c_str(), r.equal[le].meanOracle, r.equal[le].wins, r.views);
    r.verdicts.emplace_back(buf);
    if (lf != le) {
        std::snprintf(buf, sizeof(buf),
                      "The full-budget lead of %s does not survive equal budget: its advantage comes at least partly from having more candidates.",
                      r.full[lf].name.c_str());
        r.verdicts.emplace_back(buf);
    }
    std::size_t vd = 0;
    for (std::size_t i = 1; i < r.full.size(); ++i) {
        if (r.full[i].viewDependencePct > r.full[vd].viewDependencePct) vd = i;
    }
    std::snprintf(buf, sizeof(buf),
                  "The most view-dependent family is %s: its per-view oracle beats its best single fixed candidate by %.3f%% on average (the most a view-conditioned model choosing within it could gain).",
                  r.full[vd].name.c_str(), r.full[vd].viewDependencePct);
    r.verdicts.emplace_back(buf);
    return r;
}

std::string FormatFamilyCompareMarkdown(const FamilyCompareReport& r, const std::string& source) {
    std::ostringstream os;
    os << "# Split-family comparison\n\nSource: `" << source << "`, " << r.views
       << " views. Costs are the shared composite traversal cost; +inf candidates are excluded. Ties: within "
       << r.tieRel * 100.0 << " % of the view's best.\n\n";
    auto table = [&](const char* title, const std::vector<FamilyStats>& s) {
        os << "## " << title << "\n\n| family | candidates | valid views | mean oracle cost | mean headroom vs SAH % | outright wins | shared wins | best fixed candidate | its mean cost | view dependence % |\n|---|---|---|---|---|---|---|---|---|---|\n";
        char line[400];
        for (const auto& f : s) {
            std::snprintf(line, sizeof(line), "| %s | %u | %u | %.4f | %.3f | %u | %u | %u | %.4f | %.3f |\n",
                          f.name.c_str(), f.candidates, f.validViews, f.meanOracle, f.meanHeadroomPct, f.wins,
                          f.ties, f.bestConstIndex, f.meanBestConst, f.viewDependencePct);
            os << line;
        }
        os << "\n";
    };
    table("Full budget", r.full);
    os << "Equal budget: every family subsampled deterministically (evenly spaced) to " << r.equalBudget
       << " candidates.\n\n";
    table("Equal budget", r.equal);
    os << "## Verdict\n\n";
    for (const auto& v : r.verdicts) os << "- " << v << "\n";
    return os.str();
}

bool LoadFamilyCompareInput(const std::filesystem::path& dataset, FamilyCompareInput& out, std::string& err) {
    DatasetHeader hdr{};
    std::vector<DatasetRecord> recs;
    if (!DatasetFile::Read(dataset, hdr, recs, &err)) {
        if (err.empty()) err = "cannot read dataset " + dataset.string();
        return false;
    }
    const std::filesystem::path famPath(dataset.string() + ".nospfam");
    std::vector<FamilyDescriptorRecord> desc;
    std::vector<ViewFamilyRecord> views;
    if (!FamilyDatasetFile::Read(famPath, desc, views, err)) {
        err = "split-family sidecar missing or unreadable: " + famPath.string() +
              (err.empty() ? std::string() : " (" + err + ")") +
              " -- collect with nosp_datagen --families ...";
        return false;
    }
    if (views.size() != recs.size()) {
        err = "sidecar has " + std::to_string(views.size()) + " views, dataset " + std::to_string(recs.size());
        return false;
    }
    out = FamilyCompareInput{};
    out.views = std::uint32_t(recs.size());
    FamilyCostTable axis;
    axis.name = "axis";
    axis.candidates = kCandidateCount;
    axis.costs.resize(std::size_t(out.views) * kCandidateCount);
    out.sahCost.resize(out.views);
    for (std::uint32_t v = 0; v < out.views; ++v) {
        out.sahCost[v] = recs[v].sahCost;
        std::copy(recs[v].costVector, recs[v].costVector + kCandidateCount,
                  axis.costs.begin() + std::ptrdiff_t(std::size_t(v) * kCandidateCount));
    }
    out.families.push_back(std::move(axis));
    for (std::size_t f = 0; f < desc.size(); ++f) {
        FamilyCostTable t;
        t.name = std::string(desc[f].name, strnlen(desc[f].name, sizeof(desc[f].name)));
        t.candidates = desc[f].candidateCount;
        t.costs.assign(std::size_t(out.views) * t.candidates, kInf);
        for (std::uint32_t v = 0; v < out.views; ++v) {
            if (f >= views[v].entries.size() || views[v].entries[f].costs.size() != t.candidates) {
                err = "sidecar view " + std::to_string(v) + " has a malformed entry for " + t.name;
                return false;
            }
            std::copy(views[v].entries[f].costs.begin(), views[v].entries[f].costs.end(),
                      t.costs.begin() + std::ptrdiff_t(std::size_t(v) * t.candidates));
        }
        out.families.push_back(std::move(t));
    }
    return true;
}

} // namespace nosp::spatial
