// nosp_collect: per-pose winners (`<mesh>.winners.csv`) and the optional timing
// probe (`<mesh>.timing.csv`). Contract and rules: include/nosp/spatial/CampaignWinners.hpp.

#include "nosp/spatial/CampaignWinners.hpp"

#include "nosp/camera/ViewpointMetricProfiler.hpp"
#include "nosp/spatial/DatasetProvenance.hpp"
#include "nosp/spatial/DatasetSchema.hpp"
#include "nosp/spatial/FamilyCompare.hpp"
#include "nosp/spatial/FamilyDatasetSchema.hpp"
#include "nosp/spatial/OptimalSliceEvaluator.hpp"
#include "nosp/spatial/SplitConstrainedBuilder.hpp"
#include "nosp/spatial/SplitFamily.hpp"

#include <algorithm>
#include <chrono>
#include <cmath>
#include <cstddef>
#include <cstdio>
#include <fstream>
#include <limits>
#include <map>
#include <memory>
#include <string>
#include <system_error>
#include <vector>

namespace nosp::spatial {

namespace fs = std::filesystem;

namespace {

constexpr float kInf = std::numeric_limits<float>::infinity();

/// Tie tolerance, relative: the family-comparison default (CompareFamilies tieRel).
constexpr double kTieRel = 0.001;

/// Axis candidates per axis (AxisFamily / GenerateCandidateGrid: 50 steps -> 51 samples).
constexpr std::uint32_t kAxisSamplesPerAxis = static_cast<std::uint32_t>(kCandidateCount / 3);

/// Sink written after each pose's timed calls, so the scorer cannot be optimised away.
volatile double g_timingSink = 0.0;

/// One stored cost table: the axis (from the .nospds) or a sidecar family.
struct FamilyTable {
    std::string name;
    std::uint32_t candidates = 0;
    std::vector<float> costs;               ///< views x candidates, row-major, +inf = not scored
    std::vector<FamilyViewSummary> summary; ///< per view; empty for the axis (no sidecar summary)
};

/// Axis params as AxisFamily::Generate writes them: {axis, offset, 0, 0}, offset = step / 50.
[[nodiscard]] std::array<float, 4> AxisParams(std::uint32_t index) {
    const std::uint32_t axis = index / kAxisSamplesPerAxis;
    const std::uint32_t step = index % kAxisSamplesPerAxis;
    const float offset = static_cast<float>(step) / static_cast<float>(kAxisSamplesPerAxis - 1);
    return { static_cast<float>(axis), offset, 0.0f, 0.0f };
}

/// "%.9g" (round-trips a float), appended.
void AppendG9(std::string& s, double v) {
    char buf[40];
    std::snprintf(buf, sizeof(buf), "%.9g", v);
    s += buf;
}

[[nodiscard]] bool WriteTextFile(const fs::path& path, const std::string& text, std::string& err) {
    std::ofstream f(path, std::ios::binary | std::ios::trunc);
    if (!f) {
        err = "cannot write " + path.string();
        return false;
    }
    f << text;
    f.close();
    if (f.fail()) {
        err = "write failed: " + path.string();
        return false;
    }
    return true;
}

/// Median of \p v (sorts it in place). Requires a non-empty vector.
[[nodiscard]] double MedianOf(std::vector<double>& v) {
    std::sort(v.begin(), v.end());
    const std::size_t n = v.size();
    if (n % 2 == 1) return v[n / 2];
    return 0.5 * (v[n / 2 - 1] + v[n / 2]);
}

} // namespace

bool DeriveWinners(const fs::path& dataset, bool requireSidecar, WinnersTable& out, std::string& err) {
    out = WinnersTable{};

    // --- the .nospds: pose, SAH baseline and the axis cost vector -------------
    DatasetHeader hdr{};
    std::vector<DatasetRecord> recs;
    if (!DatasetFile::Read(dataset, hdr, recs, &err)) {
        if (err.empty()) err = "cannot read dataset " + dataset.string();
        return false;
    }
    if (recs.empty()) {
        err = "dataset has no records: " + dataset.string();
        return false;
    }
    const std::size_t views = recs.size();

    std::vector<FamilyTable> fams;
    FamilyTable axis;
    axis.name = "axis";
    axis.candidates = static_cast<std::uint32_t>(kCandidateCount);
    axis.costs.resize(views * kCandidateCount);
    for (std::size_t v = 0; v < views; ++v) {
        std::copy(recs[v].costVector, recs[v].costVector + kCandidateCount,
                  axis.costs.begin() + static_cast<std::ptrdiff_t>(v * kCandidateCount));
    }
    fams.push_back(std::move(axis));

    // --- the .nospfam sidecar: every other plane family -------------------------
    const fs::path famPath(dataset.string() + ".nospfam");
    std::error_code ec;
    const bool haveSidecar = fs::is_regular_file(famPath, ec);
    if (!haveSidecar && requireSidecar) {
        err = "split-family sidecar missing: " + famPath.string() +
              " (the campaign collected extra families, so it must exist)";
        return false;
    }
    if (haveSidecar) {
        std::vector<FamilyDescriptorRecord> desc;
        std::vector<ViewFamilyRecord> famViews;
        if (!FamilyDatasetFile::Read(famPath, desc, famViews, err)) {
            if (err.empty()) err = "cannot read " + famPath.string();
            return false;
        }
        if (famViews.size() != views) {
            err = "sidecar has " + std::to_string(famViews.size()) + " views, dataset " + std::to_string(views);
            return false;
        }
        for (std::size_t f = 0; f < desc.size(); ++f) {
            FamilyTable t;
            std::size_t n = 0;
            while (n < sizeof(desc[f].name) && desc[f].name[n] != '\0') ++n;
            t.name.assign(desc[f].name, n);
            if (t.name == "axis") {
                err = "sidecar lists the axis family, which lives in the main file";
                return false;
            }
            t.candidates = desc[f].candidateCount;
            if (t.candidates == 0) continue; // dropped, as CompareFamilies drops it
            t.costs.assign(views * t.candidates, kInf);
            t.summary.resize(views);
            for (std::size_t v = 0; v < views; ++v) {
                const ViewFamilyRecord& vr = famViews[v];
                if (f >= vr.entries.size() || vr.entries[f].costs.size() != t.candidates ||
                    vr.entries[f].familyId != desc[f].familyId) {
                    err = "sidecar view " + std::to_string(v) + " has a malformed entry for " + t.name;
                    return false;
                }
                std::copy(vr.entries[f].costs.begin(), vr.entries[f].costs.end(),
                          t.costs.begin() + static_cast<std::ptrdiff_t>(v * t.candidates));
                t.summary[v] = vr.entries[f].summary;
            }
            fams.push_back(std::move(t));
        }
    }

    // Index list of the families used (all have candidates > 0 by construction).
    out.categories.reserve(fams.size());
    for (const FamilyTable& t : fams) out.categories.push_back(t.name);

    // --- per pose: best per category, overall best, ties, 5 % guard check -------
    out.rows.resize(views);
    for (std::size_t v = 0; v < views; ++v) {
        WinnerPoseRow& row = out.rows[v];
        row.posX = recs[v].pose.posX;
        row.posY = recs[v].pose.posY;
        row.posZ = recs[v].pose.posZ;
        row.sahCost = static_cast<double>(recs[v].sahCost);
        row.cells.resize(fams.size());

        for (std::size_t k = 0; k < fams.size(); ++k) {
            const FamilyTable& t = fams[k];
            WinnerCell& c = row.cells[k];
            c.name = t.name;

            // Argmin over finite costs, first minimum wins (ScoreFamilyCandidates' rule).
            const float* costRow = t.costs.data() + v * t.candidates;
            int idx = -1;
            float best = kInf;
            for (std::uint32_t i = 0; i < t.candidates; ++i) {
                const float x = costRow[i];
                if (std::isfinite(x) && x < best) {
                    best = x;
                    idx = static_cast<int>(i);
                }
            }
            c.found = idx >= 0;
            if (!c.found) {
                if (!t.summary.empty() && t.summary[v].valid != 0) {
                    err = "view " + std::to_string(v) + ": sidecar says " + t.name +
                          " has a valid candidate, its cost vector has none";
                    return false;
                }
                continue;
            }
            c.index = static_cast<std::uint32_t>(idx);
            c.cost = static_cast<double>(best);
            if (t.summary.empty()) {
                c.params = AxisParams(c.index);
            } else {
                // The sidecar's own best must be this argmin, the same candidate and cost.
                const FamilyViewSummary& s = t.summary[v];
                if (s.valid == 0 || s.bestIndex != c.index || s.bestCost != best) {
                    err = "view " + std::to_string(v) + ": sidecar bestIndex/bestCost for " + t.name +
                          " disagree with its stored cost vector";
                    return false;
                }
                for (std::size_t p = 0; p < 4; ++p) c.params[p] = s.bestParams[p];
            }
        }

        // Overall: lowest category best; an exact tie keeps the first in order.
        int overall = -1;
        for (std::size_t k = 0; k < fams.size(); ++k) {
            const WinnerCell& c = row.cells[k];
            if (c.found && (overall < 0 || c.cost < row.cells[static_cast<std::size_t>(overall)].cost)) {
                overall = static_cast<int>(k);
            }
        }
        row.overall = overall;
        if (overall >= 0) {
            const double vb = row.cells[static_cast<std::size_t>(overall)].cost;
            for (std::size_t k = 0; k < fams.size(); ++k) {
                const WinnerCell& c = row.cells[k];
                if (static_cast<int>(k) != overall && c.found && c.cost <= vb * (1.0 + kTieRel)) {
                    row.ties.push_back(static_cast<std::uint32_t>(k));
                }
            }
        }
    }

    // --- cross-check through the family-comparison library ------------------------
    FamilyCompareInput in;
    in.views = static_cast<std::uint32_t>(views);
    in.sahCost.resize(views);
    for (std::size_t v = 0; v < views; ++v) in.sahCost[v] = recs[v].sahCost;
    for (const FamilyTable& t : fams) {
        FamilyCostTable ct;
        ct.name = t.name;
        ct.candidates = t.candidates;
        ct.costs = t.costs;
        in.families.push_back(std::move(ct));
    }
    const FamilyCompareReport rep = CompareFamilies(in, kTieRel);
    if (rep.perViewWinnerFull.size() != views) {
        err = "CompareFamilies returned no per-view winners";
        return false;
    }
    for (std::size_t v = 0; v < views; ++v) {
        const WinnerPoseRow& row = out.rows[v];
        int expect = -2; // no valid family
        if (row.overall >= 0) expect = row.ties.empty() ? row.overall : -1;
        if (rep.perViewWinnerFull[v] != expect) {
            err = "view " + std::to_string(v) + ": winner " + std::to_string(expect) +
                  " disagrees with CompareFamilies (" + std::to_string(rep.perViewWinnerFull[v]) + ")";
            return false;
        }
    }
    return true;
}

bool WriteWinnersCsv(const fs::path& csvPath, const WinnersTable& table, std::string& sha256Out,
                     std::string& err) {
    std::string text;
    text += "# nosp_collect winners: derived from the stored <mesh>.nospds and its .nospfam sidecar only, never from collector memory\n";
    text += "# cost = composite Ct*boxTests + Ci*triTests as stored; best = argmin over the finite costs of each category (first minimum)\n";
    text += "# overall_best = lowest category best; ties = the OTHER categories within 0.1 % relative, double(c) <= double(best)*(1+0.001); empty when unique\n";
    text += "# 5 % guard: a split with a side under 5 % of the triangles is +inf in the stored costs (MeshSplitter::ValidateSplit, minTriangleRatio 0.05), so only guarded splits win; the sidecar bestIndex/bestCost are checked against the argmin\n";
    text += "# gain_vs_sah_pct = (sah_cost - overall_best_cost) / sah_cost * 100\n";
    text += "# axis params: param0 = axis (0 X, 1 Y, 2 Z), param1 = offset t; other categories: the family's stored bestParams\n";
    text += "# unavailable: per-view-structure-selection (best_structure and best_structure_cost are left empty, never substituted)\n";

    text += "pose_id,pos_x,pos_y,pos_z";
    for (const std::string& name : table.categories) {
        text += ",best_" + name + "_cost,best_" + name + "_index";
        for (int p = 0; p < 4; ++p) text += ",best_" + name + "_param" + std::to_string(p);
    }
    text += ",overall_best_category,overall_best_cost,ties,sah_cost,gain_vs_sah_pct,best_structure,best_structure_cost\n";

    for (std::size_t v = 0; v < table.rows.size(); ++v) {
        const WinnerPoseRow& row = table.rows[v];
        text += std::to_string(v);
        text += ',';
        AppendG9(text, row.posX);
        text += ',';
        AppendG9(text, row.posY);
        text += ',';
        AppendG9(text, row.posZ);

        for (std::size_t k = 0; k < table.categories.size(); ++k) {
            const WinnerCell* c = (k < row.cells.size() && row.cells[k].found) ? &row.cells[k] : nullptr;
            text += ',';
            if (c) AppendG9(text, c->cost);
            text += ',';
            if (c) text += std::to_string(c->index);
            for (std::size_t p = 0; p < 4; ++p) {
                text += ',';
                if (c) AppendG9(text, static_cast<double>(c->params[p]));
            }
        }

        const bool hasOverall = row.overall >= 0;
        text += ',';
        text += hasOverall ? row.cells[static_cast<std::size_t>(row.overall)].name : std::string("none");
        text += ',';
        if (hasOverall) AppendG9(text, row.cells[static_cast<std::size_t>(row.overall)].cost);
        text += ',';
        for (std::size_t i = 0; i < row.ties.size(); ++i) {
            if (i) text += '|';
            text += row.cells[row.ties[i]].name;
        }
        text += ',';
        AppendG9(text, row.sahCost);
        text += ',';
        if (hasOverall && row.sahCost > 0.0) {
            char buf[48];
            const double gain = (row.sahCost - row.cells[static_cast<std::size_t>(row.overall)].cost) / row.sahCost * 100.0;
            std::snprintf(buf, sizeof(buf), "%.6f", gain);
            text += buf;
        }
        text += ",,\n"; // best_structure, best_structure_cost: unavailable
    }

    if (!WriteTextFile(csvPath, text, err)) return false;
    return ComputeFileSha256Hex(csvPath, sha256Out, &err);
}

bool WriteTimingCsv(const fs::path& csvPath, const WinnersTable& table, std::span<const Triangle> tris,
                    std::span<const camera::OrbitPose> poses, const TimingConfig& cfg, std::string& err) {
    if (cfg.repeats == 0) {
        err = "timing: repeats must be at least 1";
        return false;
    }
    if (poses.size() != table.rows.size()) {
        err = "timing: " + std::to_string(poses.size()) + " poses but " + std::to_string(table.rows.size()) +
              " winner rows";
        return false;
    }
    if (tris.empty()) {
        err = "timing: no triangles";
        return false;
    }

    // The collector's evaluation config for one pose (DatasetGenConfig -> EvaluatorConfig).
    EvaluatorConfig evalCfg{};
    evalCfg.stepCount = cfg.gridSteps;
    evalCfg.rayGridResolution = cfg.rayGrid;
    evalCfg.aspectRatio = cfg.aspectRatio;

    const BoundingBox bounds = OptimalSliceEvaluator::ComputeSceneBounds(tris);

    bool wantPca = false;
    for (const std::string& name : table.categories) wantPca = wantPca || name == "pca";
    std::unique_ptr<PcaFrame> pcaFrame;
    if (wantPca) pcaFrame = std::make_unique<PcaFrame>(ComputePcaFrame(tris));

    std::map<std::string, std::shared_ptr<ISplitFamily>> families;
    std::vector<Ray> rays;
    std::vector<RayHit> hits;
    std::vector<std::uint32_t> indices(tris.size());
    BuildArena arena;
    arena.Reserve(static_cast<std::uint32_t>(tris.size()));
    std::vector<double> times;
    std::vector<double> dev;
    times.reserve(cfg.repeats);
    dev.reserve(cfg.repeats);

    std::string text;
    text += "# nosp_collect timing probe: diagnostic only, quarantined from labels and winners\n";
    text += "# timed call: OptimalSliceEvaluator::ScoreFixedPlane on the overall winner's plane = BuildWithSplit (build) + ViewpointMetricProfiler::ProfileViewpoint (trace) over the pose's own ray grid\n";
    text += "# single-threaded, steady_clock, warmup untimed calls per pose; median, mad = median(|t - median|) (unscaled), min in microseconds over the timed calls\n";
    text += "pose_id,winner_category,winner_index,median_us,mad_us,min_us,repeats,warmup\n";

    char buf[160];
    for (std::size_t i = 0; i < table.rows.size(); ++i) {
        const WinnerPoseRow& row = table.rows[i];
        const camera::OrbitPose& pose = poses[i];
        const std::string repeatsWarmup = "," + std::to_string(cfg.repeats) + "," + std::to_string(cfg.warmup);

        if (row.overall < 0) {
            // pose_id,none,<index>,<median>,<mad>,<min> empty, then repeats,warmup (8 fields)
            text += std::to_string(i) + ",none,,,,," + std::to_string(cfg.repeats) + "," +
                    std::to_string(cfg.warmup) + "\n";
            continue;
        }
        const WinnerCell& w = row.cells[static_cast<std::size_t>(row.overall)];

        auto it = families.find(w.name);
        if (it == families.end()) {
            std::shared_ptr<ISplitFamily> fam = MakeSplitFamilyByName(w.name);
            if (!fam) {
                err = "timing: unknown split family '" + w.name + "'";
                return false;
            }
            it = families.emplace(w.name, std::move(fam)).first;
        }

        const FamilyContext ctx{
            .camera = pose.camera,
            .sceneBounds = bounds,
            .tris = tris,
            .pca = pcaFrame ? pcaFrame.get() : nullptr,
            .minTriangleRatio = evalCfg.minTriangleRatio,
        };
        SplitPlane plane{};
        if (!it->second->PlaneFromParams(ctx, std::span<const float, 4>(w.params), plane)) {
            err = "timing: pose " + std::to_string(i) + ": the stored winner of " + w.name +
                  " does not define a plane";
            return false;
        }

        camera::ViewpointMetricProfiler::GenerateRayGrid(pose.camera, cfg.rayGrid, cfg.aspectRatio, rays, 0);
        if (rays.empty()) {
            err = "timing: pose " + std::to_string(i) + ": empty ray grid";
            return false;
        }
        hits.assign(rays.size(), RayHit{});

        double sink = 0.0;
        auto once = [&]() -> bool {
            const OptimalSliceEvaluator::FixedPlaneScore s = OptimalSliceEvaluator::ScoreFixedPlane(
                tris, plane, rays, hits, indices, arena, evalCfg);
            sink += s.composite;
            return s.valid;
        };
        for (std::uint32_t k = 0; k < cfg.warmup; ++k) {
            if (!once()) {
                err = "timing: pose " + std::to_string(i) + ": the winner plane is rejected on replay";
                return false;
            }
        }
        times.clear();
        for (std::uint32_t k = 0; k < cfg.repeats; ++k) {
            const auto t0 = std::chrono::steady_clock::now();
            const bool ok = once();
            const auto t1 = std::chrono::steady_clock::now();
            if (!ok) {
                err = "timing: pose " + std::to_string(i) + ": the winner plane is rejected on replay";
                return false;
            }
            times.push_back(std::chrono::duration<double, std::micro>(t1 - t0).count());
        }
        g_timingSink = sink;

        const double mn = *std::min_element(times.begin(), times.end());
        const double med = MedianOf(times);
        dev.clear();
        for (double t : times) dev.push_back(std::fabs(t - med));
        const double mad = MedianOf(dev);

        std::snprintf(buf, sizeof(buf), ",%.3f,%.3f,%.3f", med, mad, mn);
        text += std::to_string(i) + "," + w.name + "," + std::to_string(w.index) + buf + repeatsWarmup + "\n";
    }

    return WriteTextFile(csvPath, text, err);
}

} // namespace nosp::spatial
