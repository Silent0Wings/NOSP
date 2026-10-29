// DepthAudit: see DepthAudit.hpp for the contract.

#include "nosp/spatial/DepthAudit.hpp"

#include <algorithm>
#include <cmath>
#include <cstdio>
#include <limits>
#include <map>
#include <set>

namespace nosp::spatial {
namespace {

constexpr double kInf = std::numeric_limits<double>::infinity();
constexpr double kBoundaryEps = 1e-9; // "exactly 1 %" must count as reaching 1 %

struct Layout {
    std::vector<std::uint16_t> entrants;
    std::vector<std::vector<std::uint32_t>> slotsOf; // per entrant, ascending slot
    std::vector<std::uint32_t> entrantOfSlot;
};

Layout MakeLayout(const DepthAuditInput& in) {
    Layout l;
    l.entrantOfSlot.resize(in.slots.size());
    for (std::size_t s = 0; s < in.slots.size(); ++s) {
        const std::uint16_t id = in.slots[s].entrantId;
        std::size_t e = 0;
        for (; e < l.entrants.size(); ++e) {
            if (l.entrants[e] == id) break;
        }
        if (e == l.entrants.size()) {
            l.entrants.push_back(id);
            l.slotsOf.emplace_back();
        }
        l.slotsOf[e].push_back(static_cast<std::uint32_t>(s));
        l.entrantOfSlot[s] = static_cast<std::uint32_t>(e);
    }
    return l;
}

bool Usable(const DepthAuditCell& c, std::size_t slotCount) {
    if (c.cost.size() != slotCount) return false;
    for (double v : c.cost) {
        if (std::isfinite(v)) return true;
    }
    return false;
}

double Cost(const DepthAuditCell& c, std::uint32_t slot) {
    const double v = c.cost[slot];
    return std::isfinite(v) ? v : kInf;
}

/// Lowest-slot argmin over \p slots; kInf when none is finite.
double MinOver(const DepthAuditCell& c, const std::vector<std::uint32_t>& slots,
               std::uint32_t* arg = nullptr) {
    double best = kInf;
    std::uint32_t bestSlot = slots.empty() ? 0u : slots.front();
    for (std::uint32_t s : slots) {
        const double v = Cost(c, s);
        if (v < best) {
            best = v;
            bestSlot = s;
        }
    }
    if (arg) *arg = bestSlot;
    return best;
}

double PctGain(double num, double den) {
    return den > 0.0 ? 100.0 * (1.0 - num / den) : 0.0;
}

} // namespace

DepthAuditResult RunDepthAudit(const DepthAuditInput& input, const DepthAuditConfig& config) {
    DepthAuditResult result;
    const std::size_t slotCount = input.slots.size();
    const Layout layout = MakeLayout(input);
    result.entrants = layout.entrants;

    std::vector<const DepthAuditCell*> cells;
    for (const DepthAuditCell& c : input.cells) {
        if (Usable(c, slotCount)) cells.push_back(&c);
    }
    result.verdict = "no usable cells";
    if (cells.empty() || slotCount == 0) return result;
    result.valid = true;

    // (b) best fixed rung per entrant and (d) best fixed pair, over the WHOLE input.
    std::vector<double> slotTotal(slotCount, 0.0);
    for (const DepthAuditCell* c : cells) {
        for (std::size_t s = 0; s < slotCount; ++s) slotTotal[s] += Cost(*c, static_cast<std::uint32_t>(s));
    }
    std::vector<std::uint32_t> fixedSlot(layout.entrants.size(), 0);
    result.bestFixedRung.assign(layout.entrants.size(), 0);
    for (std::size_t e = 0; e < layout.entrants.size(); ++e) {
        double best = kInf;
        fixedSlot[e] = layout.slotsOf[e].front();
        for (std::uint32_t s : layout.slotsOf[e]) {
            if (slotTotal[s] < best) {
                best = slotTotal[s];
                fixedSlot[e] = s;
            }
        }
        result.bestFixedRung[e] = input.slots[fixedSlot[e]].rung;
    }
    {
        double best = kInf;
        for (std::size_t s = 0; s < slotCount; ++s) {
            if (slotTotal[s] < best) {
                best = slotTotal[s];
                result.bestFixedPairSlot = static_cast<std::uint16_t>(s);
            }
        }
    }
    // Default-rung slot per entrant for (c); an entrant with no flagged default
    // falls back to its first slot.
    std::vector<std::uint32_t> defaultSlot(layout.entrants.size(), 0);
    for (std::size_t e = 0; e < layout.entrants.size(); ++e) {
        defaultSlot[e] = layout.slotsOf[e].front();
        for (std::uint32_t s : layout.slotsOf[e]) {
            if (input.slots[s].isDefaultRung) {
                defaultSlot[e] = s;
                break;
            }
        }
    }

    std::set<std::int32_t> levels;
    for (const DepthAuditCell* c : cells) levels.insert(c->depthLevel);

    const auto buildRow = [&](std::int32_t level) {
        DepthAuditRow row;
        row.depthLevel = level;
        std::vector<std::uint64_t> off(layout.entrants.size(), 0);
        for (const DepthAuditCell* c : cells) {
            if (level != kPooledDepthLevel && c->depthLevel != level) continue;
            double a = kInf, b = kInf, cc = kInf;
            for (std::size_t e = 0; e < layout.entrants.size(); ++e) {
                a = std::min(a, MinOver(*c, layout.slotsOf[e], nullptr));
                b = std::min(b, Cost(*c, fixedSlot[e]));
                cc = std::min(cc, Cost(*c, defaultSlot[e]));
            }
            const double d = Cost(*c, result.bestFixedPairSlot);
            if (!std::isfinite(a) || !std::isfinite(b) || !std::isfinite(cc) || !std::isfinite(d)) {
                ++row.cellsSkippedNonFinite;
                continue;
            }
            ++row.cells;
            for (std::size_t e = 0; e < layout.entrants.size(); ++e) {
                std::uint32_t arg = 0;
                const double best = MinOver(*c, layout.slotsOf[e], &arg);
                if (std::isfinite(best) && arg != fixedSlot[e] &&
                    Cost(*c, arg) < Cost(*c, fixedSlot[e])) {
                    ++off[e]; // strictly better rung exists; a tie keeps the fixed rung
                }
            }
            row.costA += a;
            row.costB += b;
            row.costC += cc;
            row.costD += d;
        }
        row.gainDepthPct = PctGain(row.costA, row.costB);
        row.gainPhase1Pct = PctGain(row.costA, row.costC);
        row.reachesThreshold = level != kPooledDepthLevel &&
                               row.gainDepthPct >= config.worthLearningPct - kBoundaryEps;
        row.spread.resize(layout.entrants.size(), 0.0);
        for (std::size_t e = 0; e < off.size(); ++e) {
            row.spread[e] = row.cells ? static_cast<double>(off[e]) / static_cast<double>(row.cells) : 0.0;
        }
        return row;
    };

    for (std::int32_t level : levels) {
        DepthAuditRow row = buildRow(level);
        if (row.reachesThreshold) ++result.levelsReachingThreshold;
        result.rows.push_back(std::move(row));
    }
    result.rows.push_back(buildRow(kPooledDepthLevel));

    result.depthWorthLearning = result.levelsReachingThreshold >= config.minLevels;
    result.verdict = result.depthWorthLearning ? "depth worth learning" : "fixed rungs suffice";
    return result;
}

namespace {

std::string Fmt(const char* f, double v) {
    char buf[64];
    std::snprintf(buf, sizeof(buf), f, v);
    return buf;
}

std::string LevelName(std::int32_t level) {
    return level == kPooledDepthLevel ? std::string("pooled") : std::to_string(level);
}

std::string JsonEscape(const std::string& s) {
    std::string o;
    for (char ch : s) {
        if (ch == '"' || ch == '\\') o.push_back('\\');
        o.push_back(ch);
    }
    return o;
}

} // namespace

std::string DepthAuditMarkdown(const DepthAuditInput& input, const DepthAuditResult& result) {
    std::string md;
    md += "# Gate D: depth audit (" + input.name + ", " + std::string(WorkloadName(input.workload)) + ")\n\n";
    md += "Verdict: **" + result.verdict + "** (" + std::to_string(result.levelsReachingThreshold) +
          " level(s) reach the threshold)\n\n";
    if (!result.valid) return md;

    md += "| level | cells | (a) pair oracle | (b) best fixed rungs | (c) default rungs | (d) best fixed pair |"
          " depth gain % | Phase1 gain % |\n|---|---|---|---|---|---|---|---|\n";
    for (const DepthAuditRow& r : result.rows) {
        md += "| " + LevelName(r.depthLevel) + " | " + std::to_string(r.cells) + " | " + Fmt("%.3f", r.costA) +
              " | " + Fmt("%.3f", r.costB) + " | " + Fmt("%.3f", r.costC) + " | " + Fmt("%.3f", r.costD) +
              " | " + Fmt("%.3f", r.gainDepthPct) + " | " + Fmt("%.3f", r.gainPhase1Pct) + " |\n";
    }

    md += "\n(b) best fixed rung per entrant and (e) depth spread (share of cells whose best rung differs):\n\n";
    md += "| entrant | best fixed rung |";
    for (const DepthAuditRow& r : result.rows) md += " spread " + LevelName(r.depthLevel) + " |";
    md += "\n|---|---|";
    for (std::size_t i = 0; i < result.rows.size(); ++i) md += "---|";
    md += "\n";
    for (std::size_t e = 0; e < result.entrants.size(); ++e) {
        md += "| " + std::string(EntrantName(result.entrants[e])) + " | " + std::to_string(result.bestFixedRung[e]) + " |";
        for (const DepthAuditRow& r : result.rows) md += " " + Fmt("%.4f", r.spread[e]) + " |";
        md += "\n";
    }
    if (result.bestFixedPairSlot < input.slots.size()) {
        const DepthAuditSlot& s = input.slots[result.bestFixedPairSlot];
        md += "\nBest fixed pair (d): " + std::string(EntrantName(s.entrantId)) + " rung " +
              std::to_string(s.rung) + " (slot " + std::to_string(result.bestFixedPairSlot) + ")\n";
    }
    if (!result.depthWorthLearning) {
        md += "\nFixed per-algorithm best rungs suffice: hand the (b) rungs back to Phase 1 and do not train Model 5.\n";
    }
    return md;
}

std::string DepthAuditJson(const DepthAuditInput& input, const DepthAuditResult& result) {
    std::string j = "{\n";
    j += "  \"name\": \"" + JsonEscape(input.name) + "\",\n";
    j += "  \"workload\": \"" + std::string(WorkloadName(input.workload)) + "\",\n";
    j += "  \"valid\": " + std::string(result.valid ? "true" : "false") + ",\n";
    j += "  \"verdict\": \"" + JsonEscape(result.verdict) + "\",\n";
    j += "  \"depth_worth_learning\": " + std::string(result.depthWorthLearning ? "true" : "false") + ",\n";
    j += "  \"levels_reaching_threshold\": " + std::to_string(result.levelsReachingThreshold) + ",\n";
    j += "  \"best_fixed_pair_slot\": " + std::to_string(result.bestFixedPairSlot) + ",\n";
    j += "  \"entrants\": [";
    for (std::size_t e = 0; e < result.entrants.size(); ++e) {
        if (e) j += ", ";
        j += "{\"id\": " + std::to_string(result.entrants[e]) + ", \"name\": \"" +
             std::string(EntrantName(result.entrants[e])) + "\", \"best_fixed_rung\": " +
             std::to_string(result.bestFixedRung[e]) + "}";
    }
    j += "],\n  \"rows\": [\n";
    for (std::size_t i = 0; i < result.rows.size(); ++i) {
        const DepthAuditRow& r = result.rows[i];
        j += "    {\"level\": " + std::to_string(r.depthLevel) + ", \"cells\": " + std::to_string(r.cells) +
             ", \"cost_a\": " + Fmt("%.6f", r.costA) + ", \"cost_b\": " + Fmt("%.6f", r.costB) +
             ", \"cost_c\": " + Fmt("%.6f", r.costC) + ", \"cost_d\": " + Fmt("%.6f", r.costD) +
             ", \"gain_depth_pct\": " + Fmt("%.6f", r.gainDepthPct) +
             ", \"gain_phase1_pct\": " + Fmt("%.6f", r.gainPhase1Pct) + ", \"spread\": [";
        for (std::size_t e = 0; e < r.spread.size(); ++e) {
            if (e) j += ", ";
            j += Fmt("%.6f", r.spread[e]);
        }
        j += "]}";
        j += (i + 1 < result.rows.size()) ? ",\n" : "\n";
    }
    j += "  ]\n}\n";
    return j;
}

} // namespace nosp::spatial
