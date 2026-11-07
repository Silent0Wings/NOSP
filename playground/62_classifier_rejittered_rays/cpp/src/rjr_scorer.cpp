// rjr_scorer: the proxy cost of GIVEN (view, tree) pairs on ray grids no label was computed on
// (playground idea 62, plan_passing_ideas_confirmations.md; adapted from idea 58's cwc_arm_timer, whose
// file is left untouched).
//
// Idea 56 scored its classifier's trees on the very ray grid its labels came from (jitter 0, the
// labeler's and nosp_pred_eval's grid). This tool builds the same trees and counts them on other grids
// of the same view: ViewpointMetricProfiler::GenerateRayGrid with a jitter seed. Nothing is timed.
//
//   rjr_scorer --dataset PATH.nospds --arms CSV --out CSV --jitter-seeds 0,1,2,3,4
//
// --arms CSV: a header line "view,arm,candidate", then one line per (view, arm). `candidate` is an axis
// cell 0..152 of the dataset's cost vector, or -1 for the SAH tree. A view's lines must be consecutive.
//
// Trees, exactly as cwc_arm_timer and nosp_pred_eval root mode build them: SAH is
// SplitConstrainedBuilder::BuildDefaultSAH; a candidate is AxisFamily's plane for that cell, forced at the
// root by BuildWithSplit. A candidate the scorer rejects on the label grid (jitter 0) is replaced by the
// SAH tree and marked degenerate, as nosp_pred_eval does. A tree does not depend on the rays, so each
// (view, arm) tree is built once and counted on every grid.
//
// Checks written per row, never decided here: `scorer_matches` is the counts against the labeler's own
// scorer on the same rays; `stored_matches` (jitter 0 only, else -1) is float(proxy) against the
// dataset's stored cost bit for bit, which proves the trees are the ones idea 56 scored.
//
// Exit codes: 0 ok; 1 write failure; 2 usage or input error.

#include "nosp/camera/ViewpointMetricProfiler.hpp"
#include "nosp/render/MeshAsset.hpp"
#include "nosp/spatial/DatasetSchema.hpp"
#include "nosp/spatial/DatasetVerifier.hpp"
#include "nosp/spatial/OptimalSliceEvaluator.hpp"
#include "nosp/spatial/SplitConstrainedBuilder.hpp"
#include "nosp/spatial/SplitFamily.hpp"

#include <algorithm>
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
    std::vector<std::uint32_t> jitterSeeds;
};

struct ArmRow {
    std::uint32_t view = 0;
    std::string arm;
    int candidate = kSahCandidate;
};

struct Result {
    ArmRow row;
    std::uint32_t jitter = 0;
    bool degenerate = false;    ///< a rejected candidate, counted as the SAH tree
    std::uint64_t boxTests = 0;
    std::uint64_t triTests = 0;
    double proxy = 0.0;
    float storedCost = 0.0f;
    int storedMatches = -1;     ///< jitter 0 only
    bool scorerMatches = false;
};

void Usage() {
    std::fprintf(stderr,
                 "usage: rjr_scorer --dataset PATH.nospds --arms CSV --out CSV --jitter-seeds S[,S...]\n"
                 "  --arms: header 'view,arm,candidate'; candidate 0..152 (axis cell) or -1 (SAH tree);\n"
                 "          a view's lines consecutive\n"
                 "exit codes: 0 ok, 1 write failure, 2 usage or input error\n");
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

std::vector<std::string> SplitComma(const std::string& line) {
    std::vector<std::string> out;
    std::stringstream ss(line);
    for (std::string tok; std::getline(ss, tok, ',');) {
        while (!tok.empty() && (tok.back() == '\r' || tok.back() == ' ')) tok.pop_back();
        out.push_back(tok);
    }
    return out;
}

bool ParseArgs(int argc, char** argv, Args& a) {
    for (int i = 1; i < argc; ++i) {
        const std::string arg = argv[i];
        if (i + 1 >= argc) return false;
        const std::string v = argv[++i];
        if (arg == "--dataset") a.dataset = v;
        else if (arg == "--arms") a.arms = v;
        else if (arg == "--out") a.out = v;
        else if (arg == "--jitter-seeds") {
            for (const std::string& tok : SplitComma(v)) {
                std::uint32_t s = 0;
                if (!ParseU32(tok, s) || std::find(a.jitterSeeds.begin(), a.jitterSeeds.end(), s) != a.jitterSeeds.end()) {
                    return false;
                }
                a.jitterSeeds.push_back(s);
            }
        } else return false;
    }
    return !a.dataset.empty() && !a.arms.empty() && !a.out.empty() && !a.jitterSeeds.empty();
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

std::string Csv(const std::vector<Result>& results, const Args& a, std::uint32_t rayGrid, float aspect, float ct, float ci) {
    std::ostringstream os;
    os << "# rjr_scorer v1\n"
       << "# dataset=" << a.dataset << "\n"
       << "# kernel=ViewpointMetricProfiler::ProfileViewpoint counted\n"
       << "# rays=" << rayGrid << " aspect=" << aspect << " ct=" << ct << " ci=" << ci << " jitter_seeds=";
    for (std::size_t i = 0; i < a.jitterSeeds.size(); ++i) os << (i ? "," : "") << a.jitterSeeds[i];
    os << "\n"
       << "view,arm,candidate,jitter,degenerate,box_tests,tri_tests,proxy,stored_cost,stored_matches,scorer_matches\n";
    char buf[320];
    for (const Result& r : results) {
        std::snprintf(buf, sizeof(buf), "%u,%s,%d,%u,%d,%llu,%llu,%.17g,%.9g,%d,%d\n", r.row.view, r.row.arm.c_str(),
                      r.row.candidate, r.jitter, r.degenerate ? 1 : 0, static_cast<unsigned long long>(r.boxTests),
                      static_cast<unsigned long long>(r.triTests), r.proxy, double(r.storedCost), r.storedMatches,
                      r.scorerMatches ? 1 : 0);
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
            std::fprintf(stderr, "[rjr_scorer] cannot load the canonical bunny; run from inside the repository\n");
            return 2;
        }
        const std::span<const Triangle> tris{ mesh.mesh.triangles };

        LoadedDataset ds;
        std::string err;
        if (LoadDatasetForReplay(args.dataset, tris, ds, err) != DatasetVerifyStatus::Ok) {
            std::fprintf(stderr, "[rjr_scorer] %s: %s\n", args.dataset.c_str(), err.c_str());
            return 2;
        }
        if (!ds.provenance.meshSha256.empty() && ds.provenance.meshSha256 != nosp::render::kBunnyAssetSha256) {
            std::fprintf(stderr, "[rjr_scorer] %s was collected on another mesh (sha256 %s); this tool scores the bunny\n",
                         args.dataset.c_str(), ds.provenance.meshSha256.c_str());
            return 2;
        }
        const EvaluatorConfig& cfg = ds.evalCfg;
        const AxisFamily axis(cfg.stepCount);
        if (axis.CandidateCount() != kCandidateCount) {
            std::fprintf(stderr, "[rjr_scorer] the axis family has %u cells, the dataset schema %zu\n", axis.CandidateCount(),
                         kCandidateCount);
            return 2;
        }
        std::vector<std::vector<ArmRow>> groups;
        if (!ReadArms(args.arms, ds.records.size(), axis.CandidateCount(), groups, err)) {
            std::fprintf(stderr, "[rjr_scorer] %s\n", err.c_str());
            return 2;
        }

        nosp::camera::ViewpointProfilerConfig prof;
        prof.gridResolution = cfg.rayGridResolution;
        prof.aspectRatio = cfg.aspectRatio;
        prof.ct = cfg.ct;
        prof.ci = cfg.ci;

        BuildArena arena;
        arena.Reserve(static_cast<std::uint32_t>(tris.size()));
        std::vector<Ray> labelRays;
        std::vector<Ray> rays;
        std::vector<RayHit> hits;
        std::vector<std::uint32_t> indices(tris.size());
        std::vector<FamilyCandidate> candidates(axis.CandidateCount());
        std::vector<FlatBVH> trees;
        std::vector<bool> degenerate;
        std::vector<Result> results;

        for (const std::vector<ArmRow>& group : groups) {
            const std::uint32_t view = group.front().view;
            const DatasetRecord& rec = ds.records[view];
            const Camera3D& camera = ds.poses[view].camera;
            labelRays.clear();
            nosp::camera::ViewpointMetricProfiler::GenerateRayGrid(camera, cfg.rayGridResolution, cfg.aspectRatio, labelRays, 0);
            if (labelRays.empty()) {
                std::fprintf(stderr, "[rjr_scorer] view %u: the ray generator returned no rays\n", view);
                return 2;
            }
            const FamilyContext ctx{ camera, ds.provenance.sceneBounds, tris, nullptr, cfg.minTriangleRatio };
            axis.Generate(ctx, candidates);

            // Every tree of the view once, with the label grid's accept / reject decision (nosp_pred_eval's).
            trees.assign(group.size(), FlatBVH{});
            degenerate.assign(group.size(), false);
            for (std::size_t k = 0; k < group.size(); ++k) {
                bool built = false;
                if (group[k].candidate != kSahCandidate) {
                    const FamilyCandidate& cand = candidates[static_cast<std::size_t>(group[k].candidate)];
                    hits.assign(labelRays.size(), RayHit{});
                    const OptimalSliceEvaluator::FixedPlaneScore score =
                        OptimalSliceEvaluator::ScoreFixedPlane(tris, cand.plane, labelRays, hits, indices, arena, cfg);
                    if (score.valid && !cand.degenerate) {
                        SplitConstrainedBuilder::BuildWithSplit(tris, cand.plane, cfg.buildConfig, arena, trees[k]);
                        built = true;
                    } else {
                        degenerate[k] = true;
                    }
                }
                if (!built) SplitConstrainedBuilder::BuildDefaultSAH(tris, cfg.buildConfig, arena, trees[k]);
            }

            for (const std::uint32_t jitter : args.jitterSeeds) {
                rays.clear();
                nosp::camera::ViewpointMetricProfiler::GenerateRayGrid(camera, cfg.rayGridResolution, cfg.aspectRatio, rays, jitter);
                if (rays.empty()) {
                    std::fprintf(stderr, "[rjr_scorer] view %u jitter %u: the ray generator returned no rays\n", view, jitter);
                    return 2;
                }
                for (std::size_t k = 0; k < group.size(); ++k) {
                    Result r;
                    r.row = group[k];
                    r.jitter = jitter;
                    r.degenerate = degenerate[k];
                    hits.assign(rays.size(), RayHit{});
                    const nosp::camera::ViewpointMetrics counted =
                        nosp::camera::ViewpointMetricProfiler::ProfileViewpoint(trees[k], tris, rays, hits, prof);
                    r.boxTests = counted.boxTests;
                    r.triTests = counted.triTests;
                    r.proxy = counted.primaryCost;
                    hits.assign(rays.size(), RayHit{});
                    if (r.row.candidate != kSahCandidate && !r.degenerate) {
                        const SplitPlane& plane = candidates[static_cast<std::size_t>(r.row.candidate)].plane;
                        const OptimalSliceEvaluator::FixedPlaneScore score =
                            OptimalSliceEvaluator::ScoreFixedPlane(tris, plane, rays, hits, indices, arena, cfg);
                        r.scorerMatches = counted.boxTests == score.boxTests && counted.triTests == score.triTests;
                        r.storedCost = rec.costVector[static_cast<std::size_t>(r.row.candidate)];
                    } else {
                        r.scorerMatches = float(counted.primaryCost) == OptimalSliceEvaluator::ScoreDefaultSah(tris, rays, hits, arena, cfg);
                        r.storedCost = rec.sahCost;
                    }
                    if (jitter == 0) r.storedMatches = float(r.proxy) == r.storedCost ? 1 : 0;
                    results.push_back(r);
                }
            }
        }

        std::ofstream o(args.out, std::ios::binary);
        o << Csv(results, args, cfg.rayGridResolution, cfg.aspectRatio, cfg.ct, cfg.ci);
        if (!o) {
            std::fprintf(stderr, "[rjr_scorer] cannot write %s\n", args.out.c_str());
            return 1;
        }
        std::size_t degenerateRows = 0, mismatched = 0;
        for (const Result& r : results) {
            degenerateRows += r.degenerate ? 1 : 0;
            mismatched += (r.scorerMatches && r.storedMatches != 0) ? 0 : 1;
        }
        std::printf("rjr_scorer: %zu rows over %zu views x %zu grids, %zu degenerate, %zu count mismatches -> %s\n",
                    results.size(), groups.size(), args.jitterSeeds.size(), degenerateRows, mismatched, args.out.c_str());
        return 0;
    } catch (const std::exception& e) {
        std::fprintf(stderr, "[rjr_scorer] %s\n", e.what());
        return 2;
    }
}
