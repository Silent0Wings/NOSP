#include "CostBasisAudit.hpp"

#include "nosp/camera/ViewpointMetricProfiler.hpp"
#include "nosp/spatial/SplitConstrainedBuilder.hpp"
#include "nosp/spatial/SplitFamily.hpp"

#include <algorithm>
#include <chrono>
#include <cmath>
#include <cstdio>
#include <limits>
#include <memory>
#include <numeric>
#include <sstream>

namespace nosp::tools {
namespace {

using nosp::spatial::BuildArena;
using nosp::spatial::FamilyCandidate;
using nosp::spatial::FamilyContext;
using nosp::spatial::FlatBVH;
using nosp::spatial::OptimalSliceEvaluator;
using nosp::spatial::RayHit;
using nosp::spatial::SplitConstrainedBuilder;
using nosp::spatial::Triangle;

/// splitmix64 step: the sampling stream is the same on every standard library.
std::uint64_t NextRandom(std::uint64_t& state) noexcept {
    state += 0x9E3779B97F4A7C15ull;
    std::uint64_t z = state;
    z = (z ^ (z >> 30)) * 0xBF58476D1CE4E5B9ull;
    z = (z ^ (z >> 27)) * 0x94D049BB133111EBull;
    return z ^ (z >> 31);
}

/// Linear-interpolated percentile of a sorted, non-empty vector.
double PercentileOfSorted(const std::vector<double>& sorted, double q) noexcept {
    const double pos = q * static_cast<double>(sorted.size() - 1);
    const std::size_t lo = static_cast<std::size_t>(pos);
    const std::size_t hi = std::min(sorted.size() - 1, lo + 1);
    return sorted[lo] + (pos - static_cast<double>(lo)) * (sorted[hi] - sorted[lo]);
}

/// Views grouped by band, in a fixed band order; only the non-empty groups.
std::vector<std::vector<std::uint32_t>> ViewsByBand(const std::vector<AuditView>& views) {
    std::vector<std::vector<std::uint32_t>> groups(kHeadroomBandNames.size() + 1);
    for (std::uint32_t i = 0; i < views.size(); ++i) {
        const int band = views[i].band;
        groups[band == kUnlabelledBand ? kHeadroomBandNames.size() : static_cast<std::size_t>(band)].push_back(i);
    }
    groups.erase(std::remove_if(groups.begin(), groups.end(),
                                [](const std::vector<std::uint32_t>& g) { return g.empty(); }),
                 groups.end());
    return groups;
}

std::string Fixed(double v, int digits) {
    char buf[64];
    std::snprintf(buf, sizeof(buf), "%.*f", digits, v);
    return buf;
}

} // namespace

int HeadroomBand(float headroomPct) noexcept {
    if (!std::isfinite(headroomPct)) return kUnlabelledBand;
    if (headroomPct <= 0.0f) return 0;
    if (headroomPct <= 0.5f) return 1;
    if (headroomPct <= 1.0f) return 2;
    if (headroomPct <= 5.0f) return 3;
    return 4;
}

AuditRun RunCostBasisAudit(std::span<const Triangle> tris, const std::vector<AuditView>& views,
                           const AuditOptions& opts) {
    AuditRun run;
    if (tris.empty() || views.empty() || opts.repeats == 0) return run;

    const BoundingBox bounds = OptimalSliceEvaluator::ComputeSceneBounds(tris);
    const nosp::spatial::PcaFrame pca = nosp::spatial::ComputePcaFrame(tris);
    const std::vector<std::vector<std::uint32_t>> bands = ViewsByBand(views);

    nosp::spatial::EvaluatorConfig evalCfg = opts.evalCfg;
    evalCfg.rayGridResolution = opts.rayGrid;
    evalCfg.aspectRatio = opts.aspectRatio;

    camera::ViewpointProfilerConfig prof;
    prof.gridResolution = opts.rayGrid;
    prof.aspectRatio = opts.aspectRatio;
    prof.ct = evalCfg.ct;
    prof.ci = evalCfg.ci;

    BuildArena arena;
    FlatBVH tree;
    std::vector<Ray> rays;
    std::vector<RayHit> hits;
    std::vector<std::uint32_t> indices(tris.size());
    std::vector<double> times(opts.repeats);
    std::vector<FamilyCandidate> candidates;
    float sink = 0.0f; // keeps the timed traversal observable

    using Clock = std::chrono::steady_clock;

    for (const std::string& name : opts.families) {
        const std::shared_ptr<nosp::spatial::ISplitFamily> family = nosp::spatial::MakeSplitFamilyByName(name);
        if (!family) continue;
        candidates.resize(family->CandidateCount());
        // Each family has its own stream, so adding a family leaves the others' pairs alone.
        std::uint64_t state = opts.seed ^ (0x100000001B3ull * (static_cast<std::uint64_t>(family->Id()) + 1ull));

        std::uint32_t taken = 0;
        // Bounded: a family that is degenerate everywhere ends here, and the report says
        // how many pairs it got instead of looping forever.
        const std::uint64_t maxDraws = 20ull * opts.pairsPerFamily + 200ull;
        for (std::uint64_t draw = 0; draw < maxDraws && taken < opts.pairsPerFamily; ++draw) {
            const std::vector<std::uint32_t>& group = bands[taken % bands.size()];
            const std::uint32_t viewIndex = group[NextRandom(state) % group.size()];
            const AuditView& view = views[viewIndex];
            const std::uint32_t candidateIndex =
                static_cast<std::uint32_t>(NextRandom(state) % candidates.size());

            const FamilyContext ctx{ view.camera, bounds, tris, &pca, evalCfg.minTriangleRatio };
            family->Generate(ctx, candidates);
            const FamilyCandidate& candidate = candidates[candidateIndex];
            if (candidate.degenerate) continue;

            rays.clear();
            camera::ViewpointMetricProfiler::GenerateRayGrid(view.camera, opts.rayGrid, opts.aspectRatio, rays, 0);
            hits.assign(rays.size(), RayHit{});

            // The labeler's scorer decides validity and is the reference for the counts.
            const OptimalSliceEvaluator::FixedPlaneScore score =
                OptimalSliceEvaluator::ScoreFixedPlane(tris, candidate.plane, rays, hits, indices, arena, evalCfg);
            if (!score.valid) continue;

            // The same forced tree, kept this time: the only variable left is the clock.
            SplitConstrainedBuilder::BuildWithSplit(tris, candidate.plane, evalCfg.buildConfig, arena, tree);
            hits.assign(rays.size(), RayHit{});
            const camera::ViewpointMetrics counted =
                camera::ViewpointMetricProfiler::ProfileViewpoint(tree, tris, rays, hits, prof);
            if (counted.boxTests != score.boxTests || counted.triTests != score.triTests) {
                ++run.scorerMismatches;
            }

            for (std::uint32_t w = 0; w < opts.warmup; ++w) {
                for (const Ray& ray : rays) sink += nosp::spatial::TraverseRay<false>(tree, tris, ray, nullptr).t;
            }
            for (std::uint32_t r = 0; r < opts.repeats; ++r) {
                const auto t0 = Clock::now();
                for (const Ray& ray : rays) sink += nosp::spatial::TraverseRay<false>(tree, tris, ray, nullptr).t;
                times[r] = std::chrono::duration<double, std::nano>(Clock::now() - t0).count();
            }
            std::sort(times.begin(), times.end());

            AuditSample sample;
            sample.family = name;
            sample.view = viewIndex;
            sample.candidate = candidateIndex;
            sample.band = view.band;
            sample.boxTests = counted.boxTests;
            sample.triTests = counted.triTests;
            sample.proxy = counted.primaryCost;
            sample.medianNs = PercentileOfSorted(times, 0.5);
            sample.p10Ns = PercentileOfSorted(times, 0.1);
            sample.p90Ns = PercentileOfSorted(times, 0.9);
            if (view.storedAxisCosts != nullptr && family->Id() == nosp::spatial::kFamilyIdAxis &&
                candidateIndex < nosp::spatial::kCandidateCount) {
                sample.storedChecked = true;
                sample.storedMatches = float(score.composite) == view.storedAxisCosts[candidateIndex];
            }
            run.samples.push_back(std::move(sample));
            ++taken;
        }
    }
    if (sink == 12345.678f) std::printf("%f\n", double(sink));
    return run;
}

double PearsonCorrelation(std::span<const double> x, std::span<const double> y) noexcept {
    const std::size_t n = std::min(x.size(), y.size());
    if (n < 2) return std::numeric_limits<double>::quiet_NaN();
    double mx = 0.0, my = 0.0;
    for (std::size_t i = 0; i < n; ++i) {
        mx += x[i];
        my += y[i];
    }
    mx /= static_cast<double>(n);
    my /= static_cast<double>(n);
    double sxy = 0.0, sxx = 0.0, syy = 0.0;
    for (std::size_t i = 0; i < n; ++i) {
        sxy += (x[i] - mx) * (y[i] - my);
        sxx += (x[i] - mx) * (x[i] - mx);
        syy += (y[i] - my) * (y[i] - my);
    }
    return (sxx > 0.0 && syy > 0.0) ? sxy / std::sqrt(sxx * syy) : std::numeric_limits<double>::quiet_NaN();
}

double SpearmanCorrelation(std::span<const double> x, std::span<const double> y) {
    const auto ranks = [](std::span<const double> v) {
        std::vector<std::size_t> order(v.size());
        std::iota(order.begin(), order.end(), std::size_t{ 0 });
        std::sort(order.begin(), order.end(), [&v](std::size_t a, std::size_t b) { return v[a] < v[b]; });
        std::vector<double> out(v.size());
        for (std::size_t i = 0; i < order.size();) {
            std::size_t j = i;
            while (j + 1 < order.size() && v[order[j + 1]] == v[order[i]]) ++j;
            const double rank = 0.5 * (static_cast<double>(i) + static_cast<double>(j));
            for (std::size_t k = i; k <= j; ++k) out[order[k]] = rank;
            i = j + 1;
        }
        return out;
    };
    const std::size_t n = std::min(x.size(), y.size());
    const std::vector<double> rx = ranks(x.first(n));
    const std::vector<double> ry = ranks(y.first(n));
    return PearsonCorrelation(rx, ry);
}

LinearFit FitWeights(std::span<const AuditSample> samples) noexcept {
    LinearFit fit;
    double bb = 0.0, bt = 0.0, tt = 0.0, by = 0.0, ty = 0.0, sumY = 0.0;
    for (const AuditSample& s : samples) {
        const double b = static_cast<double>(s.boxTests);
        const double t = static_cast<double>(s.triTests);
        bb += b * b;
        bt += b * t;
        tt += t * t;
        by += b * s.medianNs;
        ty += t * s.medianNs;
        sumY += s.medianNs;
    }
    const double det = bb * tt - bt * bt;
    if (samples.size() < 2 || !(std::fabs(det) > 0.0)) return fit;
    fit.nsPerBoxTest = (by * tt - ty * bt) / det;
    fit.nsPerTriTest = (ty * bb - by * bt) / det;
    const double meanY = sumY / static_cast<double>(samples.size());
    double ssRes = 0.0, ssTot = 0.0;
    for (const AuditSample& s : samples) {
        const double pred = fit.nsPerBoxTest * static_cast<double>(s.boxTests) +
                            fit.nsPerTriTest * static_cast<double>(s.triTests);
        ssRes += (s.medianNs - pred) * (s.medianNs - pred);
        ssTot += (s.medianNs - meanY) * (s.medianNs - meanY);
    }
    fit.r2 = ssTot > 0.0 ? 1.0 - ssRes / ssTot : 0.0;
    fit.ok = fit.nsPerBoxTest > 0.0 && fit.nsPerTriTest > 0.0;
    fit.ciOverCt = fit.ok ? fit.nsPerTriTest / fit.nsPerBoxTest : 0.0;
    return fit;
}

std::vector<FamilyRow> SummarizeByFamily(std::span<const AuditSample> samples) {
    std::vector<std::string> names;
    for (const AuditSample& s : samples) {
        if (std::find(names.begin(), names.end(), s.family) == names.end()) names.push_back(s.family);
    }
    const auto summarize = [&samples](const std::string& label, bool all) {
        std::vector<AuditSample> own;
        for (const AuditSample& s : samples) {
            if (all || s.family == label) own.push_back(s);
        }
        std::vector<double> proxy, ns;
        proxy.reserve(own.size());
        ns.reserve(own.size());
        FamilyRow row;
        row.family = label;
        row.pairs = own.size();
        for (const AuditSample& s : own) {
            proxy.push_back(s.proxy);
            ns.push_back(s.medianNs);
            if (s.band == kUnlabelledBand) {
                ++row.unlabelledPairs;
            } else {
                ++row.pairsPerBand[static_cast<std::size_t>(s.band)];
            }
        }
        row.pearson = PearsonCorrelation(proxy, ns);
        row.spearman = SpearmanCorrelation(proxy, ns);
        row.fit = FitWeights(own);
        return row;
    };
    std::vector<FamilyRow> rows;
    rows.reserve(names.size() + 1);
    for (const std::string& name : names) rows.push_back(summarize(name, false));
    if (!samples.empty()) rows.push_back(summarize("all families", true));
    return rows;
}

std::vector<std::string> NotReportableReasons(const AuditRun& run, const AuditOptions& opts,
                                              const ReportContext& ctx) {
    std::vector<std::string> reasons;
    if (!ctx.fromDataset) reasons.push_back("no dataset: the poses carry no headroom band");
    if (opts.repeats < 50) reasons.push_back("median of fewer than 50 repeats");
    if (ctx.powerAtStart != 1 || ctx.powerAtEnd != 1) reasons.push_back("not on AC power for the whole run");
    if (run.scorerMismatches != 0) reasons.push_back("tree counts differ from the labeler's scorer");
    for (const FamilyRow& row : SummarizeByFamily(run.samples)) {
        if (row.family != "all families" && row.pairs < 200) {
            reasons.push_back(row.family + " has fewer than 200 pairs");
        }
    }
    std::size_t stored = 0, matched = 0;
    for (const AuditSample& s : run.samples) {
        stored += s.storedChecked ? 1 : 0;
        matched += s.storedMatches ? 1 : 0;
    }
    if (stored != matched) reasons.push_back("recomputed proxy differs from the stored costVector");
    return reasons;
}

std::string AuditCsv(const AuditRun& run) {
    std::ostringstream os;
    os << "family,view,candidate,band,box_tests,tri_tests,proxy,median_ns,p10_ns,p90_ns,stored_checked,stored_matches\n";
    char buf[192];
    for (const AuditSample& s : run.samples) {
        std::snprintf(buf, sizeof(buf), ",%u,%u,%d,%llu,%llu,%.9g,%.1f,%.1f,%.1f,%d,%d\n", s.view, s.candidate, s.band,
                      static_cast<unsigned long long>(s.boxTests), static_cast<unsigned long long>(s.triTests),
                      s.proxy, s.medianNs, s.p10Ns, s.p90Ns, s.storedChecked ? 1 : 0, s.storedMatches ? 1 : 0);
        os << s.family << buf;
    }
    return os.str();
}

std::string AuditMarkdown(const AuditRun& run, const AuditOptions& opts, const ReportContext& ctx) {
    const std::vector<std::string> reasons = NotReportableReasons(run, opts, ctx);
    const std::vector<FamilyRow> rows = SummarizeByFamily(run.samples);
    std::size_t stored = 0, matched = 0;
    for (const AuditSample& s : run.samples) {
        stored += s.storedChecked ? 1 : 0;
        matched += s.storedMatches ? 1 : 0;
    }

    std::ostringstream os;
    os << "# Proxy cost vs wall clock (headroom-cost-basis-audit)\n\n";
    if (reasons.empty()) {
        os << "**Reportable.**\n\n";
    } else {
        os << "**NOT REPORTABLE:** ";
        for (std::size_t i = 0; i < reasons.size(); ++i) os << (i ? "; " : "") << reasons[i];
        os << ".\n\n";
    }
    os << "- source: `" << ctx.source << "`\n"
       << "- rays: " << opts.rayGrid << " x " << opts.rayGrid << ", seed " << opts.seed << ", "
       << opts.warmup << " warm-up + " << opts.repeats << " timed repeats per pair, median\n"
       << "- proxy basis: Ct = " << opts.evalCfg.ct << ", Ci = " << opts.evalCfg.ci
       << ", counted kernel on the labeler's forced tree\n"
       << "- wall-clock basis: uncounted kernel, same tree and rays, single thread\n"
       << "- power at start / end: " << ctx.powerAtStart << " / " << ctx.powerAtEnd << " (1 AC, 0 battery, -1 unknown)\n"
       << "- run time: " << Fixed(ctx.seconds, 1) << " s\n"
       << "- tree counts vs the labeler's scorer: " << run.scorerMismatches << " mismatches\n"
       << "- recomputed proxy vs the stored costVector (axis family): " << matched << " of " << stored << " equal\n\n";

    os << "## Correlation per family\n\n"
       << "| family | pairs | Pearson (proxy vs wall-clock) | Spearman (proxy vs wall-clock) | "
          "fitted Ct (wall-clock ns) | fitted Ci (wall-clock ns) | fitted Ci/Ct (wall-clock) | R2 (wall-clock) |\n"
       << "|---|---:|---:|---:|---:|---:|---:|---:|\n";
    for (const FamilyRow& r : rows) {
        os << "| " << r.family << " | " << r.pairs << " | " << Fixed(r.pearson, 4) << " | " << Fixed(r.spearman, 4)
           << " | " << Fixed(r.fit.nsPerBoxTest, 4) << " | " << Fixed(r.fit.nsPerTriTest, 4) << " | "
           << (r.fit.ok ? Fixed(r.fit.ciOverCt, 3) : std::string("not usable")) << " | " << Fixed(r.fit.r2, 4) << " |\n";
    }

    os << "\n## Pairs per headroom band (proxy headroom of the view)\n\n| family |";
    for (const char* band : kHeadroomBandNames) os << " " << band << " |";
    os << " unlabelled |\n|---|";
    for (std::size_t i = 0; i <= kHeadroomBandNames.size(); ++i) os << "---:|";
    os << "\n";
    for (const FamilyRow& r : rows) {
        os << "| " << r.family << " |";
        for (const std::size_t count : r.pairsPerBand) os << " " << count << " |";
        os << " " << r.unlabelledPairs << " |\n";
    }
    return os.str();
}

bool RepriceRecords(std::span<const Triangle> tris, std::span<const AuditView> views,
                    std::span<const nosp::spatial::DatasetRecord> records, const AuditOptions& opts, float ciOverCt,
                    std::vector<nosp::spatial::DatasetRecord>& out, std::string& err) {
    if (views.size() != records.size()) {
        err = "views and records do not line up";
        return false;
    }
    if (!(ciOverCt > 0.0f) || !std::isfinite(ciOverCt)) {
        err = "--ci-over-ct must be a positive number";
        return false;
    }
    nosp::spatial::EvaluatorConfig evalCfg = opts.evalCfg;
    evalCfg.rayGridResolution = opts.rayGrid;
    evalCfg.aspectRatio = opts.aspectRatio;
    const BoundingBox bounds = OptimalSliceEvaluator::ComputeSceneBounds(tris);
    const nosp::spatial::PcaFrame pca = nosp::spatial::ComputePcaFrame(tris);
    const nosp::spatial::AxisFamily axisFamily;
    if (axisFamily.CandidateCount() != nosp::spatial::kCandidateCount) {
        err = "axis family candidate count differs from the dataset schema";
        return false;
    }
    std::vector<FamilyCandidate> candidates(axisFamily.CandidateCount());
    BuildArena arena;
    std::vector<Ray> rays;
    std::vector<RayHit> hits;
    std::vector<std::uint32_t> indices(tris.size());
    const FlatBVH sah = SplitConstrainedBuilder::BuildDefaultSAH(tris, evalCfg.buildConfig, arena);
    const auto price = [ciOverCt](std::uint64_t box, std::uint64_t tri) {
        return float(static_cast<double>(box) + static_cast<double>(ciOverCt) * static_cast<double>(tri));
    };

    out.assign(records.begin(), records.end());
    for (std::size_t v = 0; v < out.size(); ++v) {
        rays.clear();
        camera::ViewpointMetricProfiler::GenerateRayGrid(views[v].camera, opts.rayGrid, opts.aspectRatio, rays, 0);
        hits.assign(rays.size(), RayHit{});
        const nosp::spatial::TraversalStats sahStats = nosp::spatial::TraceRaySet(sah, tris, rays);

        nosp::spatial::DatasetRecord& rec = out[v];
        const FamilyContext ctx{ views[v].camera, bounds, tris, &pca, evalCfg.minTriangleRatio };
        axisFamily.Generate(ctx, candidates);
        float best = std::numeric_limits<float>::infinity();
        float second = std::numeric_limits<float>::infinity();
        std::uint32_t bestIndex = 0;
        for (std::uint32_t k = 0; k < axisFamily.CandidateCount(); ++k) {
            const OptimalSliceEvaluator::FixedPlaneScore score = OptimalSliceEvaluator::ScoreFixedPlane(
                tris, candidates[k].plane, rays, hits, indices, arena, evalCfg);
            if (score.valid == std::isinf(records[v].costVector[k])) {
                err = "record " + std::to_string(v) + " candidate " + std::to_string(k) +
                      ": scorer validity disagrees with the stored cost (wrong mesh or ray grid?)";
                return false;
            }
            const float cost = score.valid ? price(score.boxTests, score.triTests)
                                           : std::numeric_limits<float>::infinity();
            rec.costVector[k] = cost;
            if (cost < best) {
                second = best;
                best = cost;
                bestIndex = k;
            } else if (cost < second) {
                second = cost;
            }
        }
        rec.sahCost = price(sahStats.boxTests, sahStats.triTests);
        if (std::isfinite(best)) {
            rec.bestCost = best;
            rec.bestAxis = bestIndex / (nosp::spatial::kCandidateCount / 3u);
            rec.bestT = float(bestIndex % (nosp::spatial::kCandidateCount / 3u)) /
                        float(nosp::spatial::kCandidateCount / 3u - 1u);
            rec.headroomPct = rec.sahCost > 0.0f ? (rec.sahCost - best) / rec.sahCost * 100.0f : 0.0f;
            rec.nearTie = (std::isfinite(second) && best > 0.0f && (second - best) / best <= 0.01f) ? 1 : 0;
        }
    }
    return true;
}

} // namespace nosp::tools
