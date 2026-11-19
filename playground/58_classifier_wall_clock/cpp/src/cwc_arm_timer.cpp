// cwc_arm_timer: wall-clock traversal of GIVEN (view, tree) pairs with the cost-basis audit kernel
// (playground idea 58, plan_classifier_wall_clock.md).
//
// nosp_cost_basis_audit times the uncounted kernel, but only on (view, candidate) pairs it draws at
// random, and never the SAH tree. Idea 58 needs three named trees per view: idea 56's classifier pick,
// the SAH tree and the best constant cell. This tool times exactly the rows it is given, with the
// audit's kernel and loop: TraverseRay<false> (the uncounted instantiation, TraversalKernel.hpp) over
// the view's whole ray grid, W warm-up passes, then R timed passes, median per row. It edits nothing
// and calls the engine in place.
//
//   cwc_arm_timer --dataset PATH.nospds --arms CSV --out CSV
//                 [--warmup W (20)] [--repeats R (50)] [--schedule blocks|rounds (blocks)] [--allow-battery]
//
// --arms CSV: a header line "view,arm,candidate", then one line per (view, arm). `candidate` is an axis
// cell 0..152 of the dataset's cost vector, or -1 for the SAH tree. A view's lines must be consecutive;
// its arms are timed in the order listed, so the caller decides the order (idea 58 rotates it per view).
//
// Trees: SAH is SplitConstrainedBuilder::BuildDefaultSAH; a candidate is AxisFamily's plane for that
// cell, forced at the root by BuildWithSplit -- the tree the labeler and nosp_pred_eval root mode score.
// A candidate the scorer rejects is replaced by the SAH tree and marked degenerate, as nosp_pred_eval
// does. Each row builds its own tree, outside every timed loop.
//
// Schedules: `blocks` is the audit's loop per row (W warm-up then R timed passes of that tree, then the
// next arm). `rounds` warms every arm W times in turn, then times R rounds of one pass per arm in turn.
//
// Checks written per row, never decided here: the counted pass (Count = true) on the same tree and rays
// gives box and triangle tests and the proxy Ct*box + Ci*tri; `stored_matches` is float(proxy) against
// the dataset's stored cost bit for bit (costVector[c], or sahCost for the SAH tree), and
// `scorer_matches` is the counts against the labeler's own scorer. A flow refuses rows where either is 0.
//
// One thread. Power is read at the start and the end (1 AC, 0 battery, -1 unknown). The caller owns the
// quiet machine: this tool does not look at the load.
//
// Exit codes: 0 ok; 1 write failure; 2 usage or input error; 3 not on AC power without --allow-battery.

#include "PowerStatus.hpp"

#include "nosp/camera/ViewpointMetricProfiler.hpp"
#include "nosp/render/MeshAsset.hpp"
#include "nosp/spatial/DatasetSchema.hpp"
#include "nosp/spatial/DatasetVerifier.hpp"
#include "nosp/spatial/OptimalSliceEvaluator.hpp"
#include "nosp/spatial/SplitConstrainedBuilder.hpp"
#include "nosp/spatial/SplitFamily.hpp"
#include "nosp/spatial/TraversalKernel.hpp"

#include <algorithm>
#include <chrono>
#include <cstdint>
#include <cstdio>
#include <cstdlib>
#include <exception>
#include <fstream>
#include <limits>
#include <span>
#include <sstream>
#include <string>
#include <vector>

using namespace nosp::spatial;

namespace {

constexpr int kSahCandidate = -1;

struct Args {
    std::string dataset;
    std::string arms;
    std::string out;
    std::uint32_t warmup = 20;
    std::uint32_t repeats = 50;
    std::string schedule = "blocks";
    bool allowBattery = false;
};

struct ArmRow {
    std::uint32_t view = 0;
    std::string arm;
    int candidate = kSahCandidate;
};

struct Result {
    ArmRow row;
    std::uint32_t order = 0;    ///< position among the view's arms, 0 = timed first
    bool degenerate = false;    ///< a rejected candidate, timed as the SAH tree
    std::uint64_t boxTests = 0;
    std::uint64_t triTests = 0;
    double proxy = 0.0;
    float storedCost = 0.0f;
    bool storedMatches = false;
    bool scorerMatches = false;
    double medianNs = 0.0;
    double p10Ns = 0.0;
    double p90Ns = 0.0;
};

void Usage() {
    std::fprintf(stderr,
                 "usage: cwc_arm_timer --dataset PATH.nospds --arms CSV --out CSV\n"
                 "                     [--warmup W (20)] [--repeats R (50)] [--schedule blocks|rounds (blocks)]\n"
                 "                     [--allow-battery]\n"
                 "  --arms: header 'view,arm,candidate'; candidate 0..152 (axis cell) or -1 (SAH tree);\n"
                 "          a view's lines consecutive, timed in file order\n"
                 "exit codes: 0 ok, 1 write failure, 2 usage or input error, 3 not on AC without --allow-battery\n");
}

bool ParseU32(const std::string& s, std::uint32_t& out) {
    if (s.empty() || s[0] == '-' || s[0] == '+') return false;
    char* end = nullptr;
    const unsigned long long v = std::strtoull(s.c_str(), &end, 10);
    if (end == s.c_str() || *end != '\0' || v > std::numeric_limits<std::uint32_t>::max()) return false;
    out = static_cast<std::uint32_t>(v);
    return true;
}

bool ParseInt(const std::string& s, int& out) {
    if (s.empty()) return false;
    char* end = nullptr;
    const long v = std::strtol(s.c_str(), &end, 10);
    if (end == s.c_str() || *end != '\0' || v < kSahCandidate || v > 100000) return false;
    out = static_cast<int>(v);
    return true;
}

bool ParseArgs(int argc, char** argv, Args& a) {
    for (int i = 1; i < argc; ++i) {
        const std::string arg = argv[i];
        if (arg == "--allow-battery") {
            a.allowBattery = true;
            continue;
        }
        if (i + 1 >= argc) return false;
        const std::string v = argv[++i];
        if (arg == "--dataset") a.dataset = v;
        else if (arg == "--arms") a.arms = v;
        else if (arg == "--out") a.out = v;
        else if (arg == "--schedule") a.schedule = v;
        else if (arg == "--warmup") { if (!ParseU32(v, a.warmup)) return false; }
        else if (arg == "--repeats") { if (!ParseU32(v, a.repeats)) return false; }
        else return false;
    }
    return !a.dataset.empty() && !a.arms.empty() && !a.out.empty() && a.repeats > 0 &&
           (a.schedule == "blocks" || a.schedule == "rounds");
}

std::vector<std::string> SplitComma(const std::string& line) {
    std::vector<std::string> out;
    std::stringstream ss(line);
    for (std::string tok; std::getline(ss, tok, ',');) {
        while (!tok.empty() && (tok.back() == '\r' || tok.back() == ' ')) tok.pop_back();
        out.push_back(tok);
    }
    return out;
}

/// The arms file, refused unless every line parses, every candidate is a cell or the SAH tree, every view
/// exists, and a view's lines are consecutive with distinct arm names.
bool ReadArms(const std::string& path, std::size_t records, std::uint32_t cells, std::vector<std::vector<ArmRow>>& groups,
              std::string& err) {
    std::ifstream in(path);
    if (!in) {
        err = "cannot open " + path;
        return false;
    }
    std::string line;
    if (!std::getline(in, line) || SplitComma(line) != std::vector<std::string>{ "view", "arm", "candidate" }) {
        err = path + ": the header must be 'view,arm,candidate'";
        return false;
    }
    std::vector<std::uint32_t> seen;
    for (std::size_t n = 2; std::getline(in, line); ++n) {
        if (line.empty() || line == "\r") continue;
        const std::vector<std::string> f = SplitComma(line);
        ArmRow row;
        if (f.size() != 3 || !ParseU32(f[0], row.view) || f[1].empty() || !ParseInt(f[2], row.candidate)) {
            err = path + ":" + std::to_string(n) + ": not 'view,arm,candidate'";
            return false;
        }
        row.arm = f[1];
        if (row.view >= records) {
            err = path + ":" + std::to_string(n) + ": view " + f[0] + " but the dataset has " + std::to_string(records);
            return false;
        }
        if (row.candidate != kSahCandidate && static_cast<std::uint32_t>(row.candidate) >= cells) {
            err = path + ":" + std::to_string(n) + ": candidate " + f[2] + " outside 0.." + std::to_string(cells - 1) + " and not -1";
            return false;
        }
        if (groups.empty() || groups.back().front().view != row.view) {
            if (std::find(seen.begin(), seen.end(), row.view) != seen.end()) {
                err = path + ":" + std::to_string(n) + ": view " + f[0] + " again after another view; a view's lines must be consecutive";
                return false;
            }
            seen.push_back(row.view);
            groups.emplace_back();
        }
        for (const ArmRow& other : groups.back()) {
            if (other.arm == row.arm) {
                err = path + ":" + std::to_string(n) + ": arm '" + row.arm + "' twice for view " + f[0];
                return false;
            }
        }
        groups.back().push_back(row);
    }
    if (groups.empty()) {
        err = path + ": no rows";
        return false;
    }
    return true;
}

/// The audit's percentile: linear interpolation on a sorted, non-empty vector.
double PercentileOfSorted(const std::vector<double>& sorted, double q) noexcept {
    const double pos = q * static_cast<double>(sorted.size() - 1);
    const std::size_t lo = static_cast<std::size_t>(pos);
    const std::size_t hi = std::min(sorted.size() - 1, lo + 1);
    return sorted[lo] + (pos - static_cast<double>(lo)) * (sorted[hi] - sorted[lo]);
}

void Summarize(std::vector<double> times, Result& r) {
    std::sort(times.begin(), times.end());
    r.medianNs = PercentileOfSorted(times, 0.5);
    r.p10Ns = PercentileOfSorted(times, 0.1);
    r.p90Ns = PercentileOfSorted(times, 0.9);
}

std::string Csv(const std::vector<Result>& results, const Args& a, const std::string& dataset, std::uint32_t rayGrid,
                float aspect, float ct, float ci, int powerStart, int powerEnd, double seconds) {
    std::ostringstream os;
    os << "# cwc_arm_timer v1\n"
       << "# dataset=" << dataset << "\n"
       << "# kernel=TraverseRay<false> uncounted single-thread steady_clock\n"
       << "# rays=" << rayGrid << " aspect=" << aspect << " warmup=" << a.warmup << " repeats=" << a.repeats
       << " schedule=" << a.schedule << " ct=" << ct << " ci=" << ci << "\n"
       << "# power_start=" << powerStart << " power_end=" << powerEnd << " allow_battery=" << (a.allowBattery ? 1 : 0) << "\n";
    char secs[64];
    std::snprintf(secs, sizeof(secs), "%.3f", seconds);
    os << "# seconds=" << secs << "\n"
       << "view,arm,candidate,order,degenerate,box_tests,tri_tests,proxy,stored_cost,stored_matches,scorer_matches,"
          "median_ns,p10_ns,p90_ns\n";
    char buf[320];
    for (const Result& r : results) {
        std::snprintf(buf, sizeof(buf), "%u,%s,%d,%u,%d,%llu,%llu,%.17g,%.9g,%d,%d,%.1f,%.1f,%.1f\n", r.row.view,
                      r.row.arm.c_str(), r.row.candidate, r.order, r.degenerate ? 1 : 0,
                      static_cast<unsigned long long>(r.boxTests), static_cast<unsigned long long>(r.triTests), r.proxy,
                      double(r.storedCost), r.storedMatches ? 1 : 0, r.scorerMatches ? 1 : 0, r.medianNs, r.p10Ns, r.p90Ns);
        os << buf;
    }
    return os.str();
}

} // namespace

int main(int argc, char** argv) {
    Args args;
    if (!ParseArgs(argc, argv, args)) {
        Usage();
        return 2;
    }
    try {
        const nosp::render::MeshLoadResult mesh = nosp::render::LoadBunnyMesh();
        if (!mesh.ok || mesh.mesh.Empty()) {
            std::fprintf(stderr, "[cwc_arm_timer] cannot load the canonical bunny; run from inside the repository\n");
            return 2;
        }
        const std::span<const Triangle> tris{ mesh.mesh.triangles };

        LoadedDataset ds;
        std::string err;
        if (LoadDatasetForReplay(args.dataset, tris, ds, err) != DatasetVerifyStatus::Ok) {
            std::fprintf(stderr, "[cwc_arm_timer] %s: %s\n", args.dataset.c_str(), err.c_str());
            return 2;
        }
        if (!ds.provenance.meshSha256.empty() && ds.provenance.meshSha256 != nosp::render::kBunnyAssetSha256) {
            std::fprintf(stderr, "[cwc_arm_timer] %s was collected on another mesh (sha256 %s); this tool times the bunny\n",
                         args.dataset.c_str(), ds.provenance.meshSha256.c_str());
            return 2;
        }
        const EvaluatorConfig& cfg = ds.evalCfg;
        const AxisFamily axis(cfg.stepCount);
        if (axis.CandidateCount() != kCandidateCount) {
            std::fprintf(stderr, "[cwc_arm_timer] the axis family has %u cells, the dataset schema %zu\n", axis.CandidateCount(),
                         kCandidateCount);
            return 2;
        }
        std::vector<std::vector<ArmRow>> groups;
        if (!ReadArms(args.arms, ds.records.size(), axis.CandidateCount(), groups, err)) {
            std::fprintf(stderr, "[cwc_arm_timer] %s\n", err.c_str());
            return 2;
        }

        const int powerStart = nosp::tools::AcLineStatus();
        if (powerStart != 1 && !args.allowBattery) {
            std::fprintf(stderr, "[cwc_arm_timer] power: %s -- refusing to time (about 3x throttling); plug in or pass "
                                 "--allow-battery\n", powerStart == 0 ? "on battery" : "unknown");
            return 3;
        }

        nosp::camera::ViewpointProfilerConfig prof;
        prof.gridResolution = cfg.rayGridResolution;
        prof.aspectRatio = cfg.aspectRatio;
        prof.ct = cfg.ct;
        prof.ci = cfg.ci;

        BuildArena arena;
        arena.Reserve(static_cast<std::uint32_t>(tris.size()));
        std::vector<Ray> rays;
        std::vector<RayHit> hits;
        std::vector<std::uint32_t> indices(tris.size());
        std::vector<FamilyCandidate> candidates(axis.CandidateCount());
        std::vector<FlatBVH> trees;
        std::vector<Result> results;
        std::vector<std::vector<double>> times;
        float sink = 0.0f; // keeps the timed traversal observable, as in the audit
        using Clock = std::chrono::steady_clock;
        const auto t0 = Clock::now();

        for (const std::vector<ArmRow>& group : groups) {
            const std::uint32_t view = group.front().view;
            const DatasetRecord& rec = ds.records[view];
            const Camera3D& camera = ds.poses[view].camera;
            rays.clear();
            nosp::camera::ViewpointMetricProfiler::GenerateRayGrid(camera, cfg.rayGridResolution, cfg.aspectRatio, rays, 0);
            if (rays.empty()) {
                std::fprintf(stderr, "[cwc_arm_timer] view %u: the ray generator returned no rays\n", view);
                return 2;
            }
            const FamilyContext ctx{ camera, ds.provenance.sceneBounds, tris, nullptr, cfg.minTriangleRatio };
            axis.Generate(ctx, candidates);

            // Every tree of the view first, outside every timed loop.
            trees.assign(group.size(), FlatBVH{});
            const std::size_t first = results.size();
            for (std::size_t k = 0; k < group.size(); ++k) {
                Result r;
                r.row = group[k];
                r.order = static_cast<std::uint32_t>(k);
                bool built = false;
                if (r.row.candidate != kSahCandidate) {
                    const SplitPlane& plane = candidates[static_cast<std::size_t>(r.row.candidate)].plane;
                    hits.assign(rays.size(), RayHit{});
                    const OptimalSliceEvaluator::FixedPlaneScore score =
                        OptimalSliceEvaluator::ScoreFixedPlane(tris, plane, rays, hits, indices, arena, cfg);
                    if (score.valid && !candidates[static_cast<std::size_t>(r.row.candidate)].degenerate) {
                        SplitConstrainedBuilder::BuildWithSplit(tris, plane, cfg.buildConfig, arena, trees[k]);
                        hits.assign(rays.size(), RayHit{});
                        const nosp::camera::ViewpointMetrics counted =
                            nosp::camera::ViewpointMetricProfiler::ProfileViewpoint(trees[k], tris, rays, hits, prof);
                        r.boxTests = counted.boxTests;
                        r.triTests = counted.triTests;
                        r.proxy = counted.primaryCost;
                        r.scorerMatches = counted.boxTests == score.boxTests && counted.triTests == score.triTests;
                        r.storedCost = rec.costVector[static_cast<std::size_t>(r.row.candidate)];
                        built = true;
                    } else {
                        r.degenerate = true; // nosp_pred_eval's fallback: the SAH tree
                    }
                }
                if (!built) {
                    SplitConstrainedBuilder::BuildDefaultSAH(tris, cfg.buildConfig, arena, trees[k]);
                    hits.assign(rays.size(), RayHit{});
                    const nosp::camera::ViewpointMetrics counted =
                        nosp::camera::ViewpointMetricProfiler::ProfileViewpoint(trees[k], tris, rays, hits, prof);
                    r.boxTests = counted.boxTests;
                    r.triTests = counted.triTests;
                    r.proxy = counted.primaryCost;
                    hits.assign(rays.size(), RayHit{});
                    r.scorerMatches = float(counted.primaryCost) == OptimalSliceEvaluator::ScoreDefaultSah(tris, rays, hits, arena, cfg);
                    r.storedCost = rec.sahCost;
                }
                r.storedMatches = float(r.proxy) == r.storedCost;
                results.push_back(r);
            }

            // The audit's kernel: the whole ray grid per pass, uncounted.
            times.assign(group.size(), std::vector<double>(args.repeats, 0.0));
            const auto pass = [&](std::size_t k) {
                for (const Ray& ray : rays) sink += TraverseRay<false>(trees[k], tris, ray, nullptr).t;
            };
            const auto timedPass = [&](std::size_t k, std::uint32_t r) {
                const auto start = Clock::now();
                pass(k);
                times[k][r] = std::chrono::duration<double, std::nano>(Clock::now() - start).count();
            };
            if (args.schedule == "blocks") {
                for (std::size_t k = 0; k < group.size(); ++k) {
                    for (std::uint32_t w = 0; w < args.warmup; ++w) pass(k);
                    for (std::uint32_t r = 0; r < args.repeats; ++r) timedPass(k, r);
                }
            } else {
                for (std::uint32_t w = 0; w < args.warmup; ++w) {
                    for (std::size_t k = 0; k < group.size(); ++k) pass(k);
                }
                for (std::uint32_t r = 0; r < args.repeats; ++r) {
                    for (std::size_t k = 0; k < group.size(); ++k) timedPass(k, r);
                }
            }
            for (std::size_t k = 0; k < group.size(); ++k) Summarize(times[k], results[first + k]);
        }
        const double seconds = std::chrono::duration<double>(Clock::now() - t0).count();
        const int powerEnd = nosp::tools::AcLineStatus();
        if (sink == 12345.678f) std::printf("%f\n", double(sink));

        std::ofstream o(args.out, std::ios::binary);
        o << Csv(results, args, args.dataset, cfg.rayGridResolution, cfg.aspectRatio, cfg.ct, cfg.ci, powerStart, powerEnd,
                 seconds);
        if (!o) {
            std::fprintf(stderr, "[cwc_arm_timer] cannot write %s\n", args.out.c_str());
            return 1;
        }
        std::size_t degenerate = 0, mismatched = 0;
        for (const Result& r : results) {
            degenerate += r.degenerate ? 1 : 0;
            mismatched += (r.storedMatches && r.scorerMatches) ? 0 : 1;
        }
        std::printf("cwc_arm_timer: %zu rows over %zu views, %.1f s, %zu degenerate, %zu count mismatches, power %d -> %d -> %s\n",
                    results.size(), groups.size(), seconds, degenerate, mismatched, powerStart, powerEnd, args.out.c_str());
        return 0;
    } catch (const std::exception& e) {
        std::fprintf(stderr, "[cwc_arm_timer] %s\n", e.what());
        return 2;
    }
}
