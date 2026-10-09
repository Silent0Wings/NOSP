// GradientTournament — see GradientTournament.hpp for the rules and why they are
// mechanical. This file computes; it does not decide by taste.

#include "nosp/spatial/GradientTournament.hpp"

#include <algorithm>
#include <cmath>
#include <limits>
#include <sstream>

namespace nosp::spatial {
namespace {

[[nodiscard]] double Cost(const CellCounts& counts, const CellCounts& overhead,
                          const GradientConfig& g, GradientWorkload workload,
                          bool includeOverhead) noexcept {
    const bool ray = (workload == GradientWorkload::RayTraversal);
    const CellCounts zero{};
    const CellCounts& ov = includeOverhead ? overhead : zero;
    if (ray) {
        const double nodes = static_cast<double>(counts.rayNodeTests + ov.rayNodeTests);
        const double tris = static_cast<double>(counts.rayTriTests + ov.rayTriTests);
        return g.ct * nodes + g.ci * tris;
    }
    const double nodes = static_cast<double>(counts.cullNodeTests + ov.cullNodeTests);
    const double objects = static_cast<double>(counts.cullObjectTests + ov.cullObjectTests);
    return g.cn * nodes + g.co * objects;
}

/// Total cost of one slot over one pose (summed across the pose's cells).
[[nodiscard]] double PoseSlotCost(const GradientPoseRecord& record,
                                  std::uint32_t cellCount,
                                  std::uint32_t slotCount,
                                  std::uint32_t slot,
                                  const GradientConfig& g,
                                  GradientWorkload workload,
                                  bool includeOverhead) noexcept {
    double total = 0.0;
    for (std::uint32_t cell = 0; cell < cellCount; ++cell) {
        total += Cost(record.counts[cell * slotCount + slot], record.overhead[cell],
                      g, workload, includeOverhead);
    }
    return total;
}

/// The lowest per-pose cost across a pose's cells' winners — the ORACLE: every
/// cell is served by the structure that is cheapest for it.
[[nodiscard]] double PoseOracleCost(const GradientPoseRecord& record,
                                    std::uint32_t cellCount,
                                    std::uint32_t slotCount,
                                    const GradientConfig& g,
                                    GradientWorkload workload,
                                    bool includeOverhead) noexcept {
    double total = 0.0;
    for (std::uint32_t cell = 0; cell < cellCount; ++cell) {
        double best = std::numeric_limits<double>::infinity();
        for (std::uint32_t slot = 0; slot < slotCount; ++slot) {
            const double cost = Cost(record.counts[cell * slotCount + slot], record.overhead[cell],
                                     g, workload, includeOverhead);
            if (cost < best) best = cost;
        }
        if (std::isfinite(best)) total += best;
    }
    return total;
}

[[nodiscard]] double PctGain(double globalBest, double value) noexcept {
    if (!(globalBest > 0.0)) return 0.0;
    return 100.0 * (1.0 - value / globalBest);
}

[[nodiscard]] std::string JsonNumber(double v) {
    if (!std::isfinite(v)) return "null";
    std::ostringstream out;
    out.precision(6);
    out << std::fixed << v;
    return out.str();
}

} // namespace

std::string_view WorkloadName(GradientWorkload workload) noexcept {
    switch (workload) {
        case GradientWorkload::RayTraversal: return "W_ray";
        case GradientWorkload::FrustumCulling: return "W_cull";
    }
    return "unknown";
}

Gate1Result RunGate1(std::span<const TournamentVariant> variants,
                     double nothingToLearnPct,
                     double flatPct) {
    Gate1Result result;
    const GradientWorkload workloads[2] = { GradientWorkload::RayTraversal,
                                            GradientWorkload::FrustumCulling };

    for (const TournamentVariant& variant : variants) {
        if (variant.records.empty() || variant.slotCount == 0 || variant.cellCount == 0) continue;

        // Depth levels actually present, ascending, so the per-level rows are
        // stable regardless of the order the poses were collected in.
        std::vector<std::int32_t> levels;
        for (const GradientPoseRecord& record : variant.records) {
            const std::int32_t level = static_cast<std::int32_t>(record.depthLevel);
            if (std::find(levels.begin(), levels.end(), level) == levels.end()) levels.push_back(level);
        }
        std::sort(levels.begin(), levels.end());

        const bool useBaseline = !variant.baseline.empty() &&
                                 variant.baseline.size() == variant.records.size() &&
                                 variant.baselineCellCount > 0;

        for (const GradientWorkload workload : workloads) {
            const bool ray = (workload == GradientWorkload::RayTraversal);

            // Cost of one slot over pose `i` as the status quo would pay it: from
            // the whole-view baseline when present (no layout overhead), else
            // summed over this variant's own cells.
            const auto globalPoseCost = [&](std::size_t i, std::uint32_t slot, bool includeOverhead) {
                if (useBaseline) {
                    return PoseSlotCost(variant.baseline[i], variant.baselineCellCount,
                                        variant.slotCount, slot, variant.config, workload, false);
                }
                return PoseSlotCost(variant.records[i], variant.cellCount, variant.slotCount, slot,
                                    variant.config, workload, includeOverhead);
            };

            // ---- global best: the single structure with the lowest total cost
            // over the WHOLE dataset. This is the status quo every variant has to
            // beat; it is not a per-level optimum, by definition of the plan.
            std::vector<double> pooledPerSlot(variant.slotCount, 0.0);
            for (std::size_t i = 0; i < variant.records.size(); ++i) {
                for (std::uint32_t slot = 0; slot < variant.slotCount; ++slot) {
                    pooledPerSlot[slot] += globalPoseCost(i, slot, true);
                }
            }
            std::uint32_t globalBestSlot = 0;
            for (std::uint32_t slot = 1; slot < variant.slotCount; ++slot) {
                if (pooledPerSlot[slot] < pooledPerSlot[globalBestSlot]) globalBestSlot = slot;
            }

            // ---- per-level and pooled rows -----------------------------------
            double pooledOracle = 0.0;
            double pooledGlobal = 0.0;
            double pooledOracleGross = 0.0;
            double pooledGlobalGross = 0.0;
            std::uint64_t pooledCells = 0;
            std::uint64_t differingCells = 0;
            std::uint64_t flatCells = 0;

            double levelOracle[64] = {};
            double levelGlobal[64] = {};
            double levelOracleGross[64] = {};
            double levelGlobalGross[64] = {};
            std::uint64_t levelPoses[64] = {};
            std::uint64_t levelCells[64] = {};
            std::uint64_t levelDiffering[64] = {};
            std::uint64_t levelFlat[64] = {};

            for (std::size_t recordIndex = 0; recordIndex < variant.records.size(); ++recordIndex) {
                const GradientPoseRecord& record = variant.records[recordIndex];
                const std::int32_t level = static_cast<std::int32_t>(record.depthLevel);
                const std::size_t li = static_cast<std::size_t>(
                    std::lower_bound(levels.begin(), levels.end(), level) - levels.begin());
                if (li >= 64) continue;

                const double oracle = PoseOracleCost(record, variant.cellCount, variant.slotCount,
                                                     variant.config, workload, true);
                const double global = globalPoseCost(recordIndex, globalBestSlot, true);
                const double oracleGross = PoseOracleCost(record, variant.cellCount,
                                                          variant.slotCount, variant.config,
                                                          workload, false);
                const double globalGross = globalPoseCost(recordIndex, globalBestSlot, false);
                pooledOracle += oracle;
                pooledGlobal += global;
                pooledOracleGross += oracleGross;
                pooledGlobalGross += globalGross;
                levelOracle[li] += oracle;
                levelGlobal[li] += global;
                levelOracleGross[li] += oracleGross;
                levelGlobalGross[li] += globalGross;
                ++levelPoses[li];

                // Cell-level shares. `tieMask` is deliberately ignored here: a
                // tie is still a cell the variant would have to choose for, and
                // whether its choice differs from the global best is the
                // view-dependence question.
                for (std::uint32_t cell = 0; cell < variant.cellCount; ++cell) {
                    ++pooledCells;
                    ++levelCells[li];
                    const CellLabel& label = ray ? record.ray[cell] : record.cull[cell];
                    const bool differs = (label.winner != globalBestSlot);
                    if (differs) {
                        ++differingCells;
                        ++levelDiffering[li];
                    }
                    const double gb = Cost(record.counts[cell * variant.slotCount + globalBestSlot],
                                           record.overhead[cell], variant.config, workload, true);
                    const bool flat = gb > 0.0 && (gb - label.oracleCost) / gb < flatPct / 100.0;
                    if (flat) {
                        ++flatCells;
                        ++levelFlat[li];
                    }
                }
            }

            const double pooledNet = PctGain(pooledGlobal, pooledOracle);
            const double pooledGross = PctGain(pooledGlobalGross, pooledOracleGross);

            TournamentRow pooled{};
            pooled.variant = variant.name;
            pooled.workload = workload;
            pooled.depthLevel = kPooledDepthLevel;
            pooled.oracleCost = pooledOracle;
            pooled.globalBestCost = pooledGlobal;
            pooled.netGainPct = pooledNet;
            pooled.grossGainPct = pooledGross;
            pooled.viewDependenceIndex =
                pooledCells ? static_cast<double>(differingCells) / static_cast<double>(pooledCells) : 0.0;
            pooled.flatShare =
                pooledCells ? static_cast<double>(flatCells) / static_cast<double>(pooledCells) : 0.0;
            pooled.globalBestSlot = static_cast<std::uint16_t>(globalBestSlot);
            pooled.poses = variant.records.size();
            pooled.cells = pooledCells;
            pooled.memoryBytes = variant.memoryBytes;
            result.rows.push_back(pooled);

            bool anyLevelAboveThreshold = false;
            for (std::size_t li = 0; li < levels.size() && li < 64; ++li) {
                TournamentRow row{};
                row.variant = variant.name;
                row.workload = workload;
                row.depthLevel = levels[li];
                row.oracleCost = levelOracle[li];
                row.globalBestCost = levelGlobal[li];
                row.netGainPct = PctGain(levelGlobal[li], levelOracle[li]);
                row.grossGainPct = PctGain(levelGlobalGross[li], levelOracleGross[li]);
                // Per-level shares, not the pooled ones repeated: a level where
                // every cell agrees with the global best looks completely
                // different from one where none does, and copying the pooled
                // number into both rows would hide exactly that.
                row.viewDependenceIndex = levelCells[li]
                                              ? static_cast<double>(levelDiffering[li]) /
                                                    static_cast<double>(levelCells[li])
                                              : 0.0;
                row.flatShare = levelCells[li]
                                    ? static_cast<double>(levelFlat[li]) /
                                          static_cast<double>(levelCells[li])
                                    : 0.0;
                row.globalBestSlot = static_cast<std::uint16_t>(globalBestSlot);
                row.poses = levelPoses[li];
                row.cells = levelCells[li];
                row.memoryBytes = variant.memoryBytes;
                result.rows.push_back(row);
                if (row.netGainPct >= nothingToLearnPct) anyLevelAboveThreshold = true;
            }

            PairOutcome outcome{};
            outcome.variant = variant.name;
            outcome.workload = workload;
            outcome.pooledNetGainPct = pooledNet;
            outcome.nothingToLearn = !anyLevelAboveThreshold;
            result.outcomes.push_back(outcome);
        }
    }

    // ---- rule 2: drop the worst per workload (only meaningful with >= 2) -----
    for (const GradientWorkload workload : workloads) {
        std::vector<std::size_t> candidates;
        for (std::size_t i = 0; i < result.outcomes.size(); ++i) {
            if (result.outcomes[i].workload == workload && !result.outcomes[i].nothingToLearn) {
                candidates.push_back(i);
            }
        }
        if (candidates.size() < 2) continue; // nothing to compare: rule 2 does not fire

        std::size_t worst = candidates.front();
        for (const std::size_t i : candidates) {
            const double a = result.outcomes[i].pooledNetGainPct;
            const double b = result.outcomes[worst].pooledNetGainPct;
            if (a < b) {
                worst = i;
                continue;
            }
            if (a == b) {
                // Tie -> the variant with the higher memory is dropped.
                const auto memoryOf = [&](std::size_t idx) {
                    for (const TournamentRow& row : result.rows) {
                        if (row.variant == result.outcomes[idx].variant &&
                            row.workload == result.outcomes[idx].workload &&
                            row.depthLevel == kPooledDepthLevel) {
                            return row.memoryBytes;
                        }
                    }
                    return std::size_t{ 0 };
                };
                if (memoryOf(i) > memoryOf(worst)) worst = i;
            }
        }
        result.outcomes[worst].dropped = true;
    }

    // ---- rules 3-5 ----------------------------------------------------------
    bool everyPairNothingToLearn = !result.outcomes.empty();
    for (const PairOutcome& outcome : result.outcomes) {
        if (!outcome.nothingToLearn) everyPairNothingToLearn = false;
    }
    result.allNothingToLearn = everyPairNothingToLearn;

    if (!everyPairNothingToLearn) {
        // Rule 4: the workload whose best surviving variant has the higher pooled
        // net gain is the recommendation.
        double bestRay = -std::numeric_limits<double>::infinity();
        double bestCull = -std::numeric_limits<double>::infinity();
        for (const PairOutcome& outcome : result.outcomes) {
            if (outcome.nothingToLearn || outcome.dropped) continue;
            if (outcome.workload == GradientWorkload::RayTraversal) {
                bestRay = std::max(bestRay, outcome.pooledNetGainPct);
            } else {
                bestCull = std::max(bestCull, outcome.pooledNetGainPct);
            }
        }
        if (std::isfinite(bestRay) || std::isfinite(bestCull)) {
            result.recommendation = (bestRay >= bestCull)
                                        ? std::string(WorkloadName(GradientWorkload::RayTraversal))
                                        : std::string(WorkloadName(GradientWorkload::FrustumCulling));
        } else {
            result.recommendation = "none";
        }
    } else {
        result.recommendation = "none";
    }

    return result;
}

std::string Gate1Markdown(std::span<const TournamentVariant> variants, const Gate1Result& result) {
    std::ostringstream out;
    out << "# Gate 1 — partitioner-gradient tournament\n\n";
    out << "Net gain = `1 - C_oracle(variant, overhead included) / C_globalBest`. ";
    out << "Gross gain = the same with layout overhead excluded (diagnostic). ";
    out << "`globalBestSlot` is the single structure with the lowest total cost over the whole ";
    out << "dataset, per workload — the status quo every variant must beat.\n\n";
    for (const TournamentVariant& variant : variants) {
        if (!variant.baseline.empty() && variant.baseline.size() == variant.records.size()) {
            out << "- `" << variant.name << "`: global best taken from the whole-view baseline "
                   "over the same poses (one structure, whole mesh, no layout overhead).\n";
        }
    }
    out << "\n";

    out << "| variant | workload | depth | poses | oracle cost | global-best cost | net gain % | "
           "gross gain % | view-dep index | flat share | global-best slot | memory (B) |\n";
    out << "|---|---|---:|---:|---:|---:|---:|---:|---:|---:|---:|---:|\n";
    for (const TournamentRow& row : result.rows) {
        out << "| " << row.variant << " | " << WorkloadName(row.workload) << " | "
            << (row.depthLevel == kPooledDepthLevel ? std::string("pooled")
                                                    : std::to_string(row.depthLevel))
            << " | " << row.poses << " | " << JsonNumber(row.oracleCost) << " | "
            << JsonNumber(row.globalBestCost) << " | " << JsonNumber(row.netGainPct) << " | "
            << JsonNumber(row.grossGainPct) << " | " << JsonNumber(row.viewDependenceIndex) << " | "
            << JsonNumber(row.flatShare) << " | " << row.globalBestSlot << " | " << row.memoryBytes
            << " |\n";
    }

    out << "\n## Computed outcomes\n\n";
    for (const PairOutcome& outcome : result.outcomes) {
        out << "- **" << outcome.variant << " / " << WorkloadName(outcome.workload)
            << "**: pooled net gain " << JsonNumber(outcome.pooledNetGainPct) << "% — ";
        if (outcome.nothingToLearn) {
            out << "NOTHING TO LEARN (below the threshold on every depth level)";
        } else if (outcome.dropped) {
            out << "DROPPED (lowest pooled net gain in this workload)";
        } else {
            out << "KEPT";
        }
        out << "\n";
    }
    out << "\n**Recommendation (workload):** " << result.recommendation << "\n";
    if (result.allNothingToLearn) {
        out << "\n> Every (variant, workload) pair is NOTHING TO LEARN. Per-view structure "
               "switching has no value on this mesh under either workload with the structures "
               "measured here. No model is trained. This is a valid closing result.\n";
    }

    out << "\n## Bucket table\n\n";
    for (const TournamentVariant& variant : variants) {
        out << "### " << variant.name << "\n\n";
        out << "| slot | label |\n|---:|---|\n";
        for (std::size_t i = 0; i < variant.slotLabels.size(); ++i) {
            out << "| " << i << " | " << variant.slotLabels[i] << " |\n";
        }
        out << "\n";
    }
    return out.str();
}

std::string Gate1Json(std::span<const TournamentVariant> variants, const Gate1Result& result) {
    std::ostringstream out;
    out << "{\n  \"gate\": \"Gate 1\",\n  \"rows\": [\n";
    for (std::size_t i = 0; i < result.rows.size(); ++i) {
        const TournamentRow& row = result.rows[i];
        out << "    {\"variant\": \"" << row.variant << "\", \"workload\": \""
            << WorkloadName(row.workload) << "\", \"depthLevel\": " << row.depthLevel
            << ", \"poses\": " << row.poses << ", \"cells\": " << row.cells
            << ", \"oracleCost\": " << JsonNumber(row.oracleCost)
            << ", \"globalBestCost\": " << JsonNumber(row.globalBestCost)
            << ", \"netGainPct\": " << JsonNumber(row.netGainPct)
            << ", \"grossGainPct\": " << JsonNumber(row.grossGainPct)
            << ", \"viewDependenceIndex\": " << JsonNumber(row.viewDependenceIndex)
            << ", \"flatShare\": " << JsonNumber(row.flatShare)
            << ", \"globalBestSlot\": " << row.globalBestSlot
            << ", \"memoryBytes\": " << row.memoryBytes << "}"
            << (i + 1 == result.rows.size() ? "\n" : ",\n");
    }
    out << "  ],\n  \"outcomes\": [\n";
    for (std::size_t i = 0; i < result.outcomes.size(); ++i) {
        const PairOutcome& outcome = result.outcomes[i];
        out << "    {\"variant\": \"" << outcome.variant << "\", \"workload\": \""
            << WorkloadName(outcome.workload) << "\", \"pooledNetGainPct\": "
            << JsonNumber(outcome.pooledNetGainPct) << ", \"nothingToLearn\": "
            << (outcome.nothingToLearn ? "true" : "false") << ", \"dropped\": "
            << (outcome.dropped ? "true" : "false") << "}"
            << (i + 1 == result.outcomes.size() ? "\n" : ",\n");
    }
    out << "  ],\n  \"recommendation\": \"" << result.recommendation
        << "\",\n  \"allNothingToLearn\": " << (result.allNothingToLearn ? "true" : "false")
        << ",\n  \"variantSlotLabels\": {\n";
    for (std::size_t v = 0; v < variants.size(); ++v) {
        out << "    \"" << variants[v].name << "\": [";
        for (std::size_t i = 0; i < variants[v].slotLabels.size(); ++i) {
            out << "\"" << variants[v].slotLabels[i] << "\""
                << (i + 1 == variants[v].slotLabels.size() ? "" : ", ");
        }
        out << "]" << (v + 1 == variants.size() ? "\n" : ",\n");
    }
    out << "  }\n}\n";
    return out.str();
}

} // namespace nosp::spatial
