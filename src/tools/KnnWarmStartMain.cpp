// nosp_knn_warm_start -- warm-start split search: the k nearest labelled poses of a
// pool propose a candidate window over the 153-candidate axis sweep, and the exact
// masked evaluator scores only that window on the real mesh and the real rays
// (plan_knn_warm_start_split_search.md, sections 2, 4 and Stage 2 Item 1).
//
//   nosp_knn_warm_start --pool P.nospds --out OUT.csv [--query Q.nospds]
//                       [--holdout-every N | --holdout-cap DEG [--cap-axis X,Y,Z]] [--mesh OBJ]
//                       [--k 3] [--half-width 5] [--global-top M] [--stride M]
//                       [--full-reference] [--reps R] [--limit N] [--smoke]
//
// The pool is the labelled reference set. Its labels are the pool records' measured
// costVector (winner = ArgminCandidate(costVector)); the pool is never re-evaluated.
//
// Query poses:
//   --query Q given    every record of Q is a query pose (Q and the pool must share
//                      the mesh, the ray grid, the aspect ratio and the scene bounds);
//                      the whole pool forms the index; --holdout-every is ignored.
//   --query omitted    the pool is split: records with id % N == 0 (N =
//                      --holdout-every, default 10) are query poses and are EXCLUDED
//                      from the index; the other records form the index.
//   --holdout-cap DEG  spatial split instead of --holdout-every (owner decision
//                      2026-10-16, replaces the void held_out_seed split): records whose
//                      key direction u_hat (MakePoseKey x[0..2]) lies within DEG degrees
//                      of --cap-axis (default 0,0,1; normalised) are the queries and are
//                      EXCLUDED from the index, so no query has a neighbour inside the cap.
//                      Not combinable with --query.
//
// Arms (exactly one per run; the window arm when neither baseline flag is given):
//   window       k nearest index keys (PoseKnnIndex::Query), their winners widened by
//                +-half-width offsets (BuildCandidateWindow); budget column 0.
//   global_top   first M entries of RankGlobalTopWinners(index winners) as the mask
//                (BuildCandidateWindow with k=0, includeGlobalTop, globalTopCount=M);
//                budget column M.
//   stride       BuildStrideMask(M); budget column M.
// Baseline rows print k = 0 and half_width = 0; the window row prints its flags.
//
// Every query pose is scored with OptimalSliceEvaluator::EvaluateMasked on the pose's
// own camera, its own ray grid (GenerateRayGrid with the dataset's rayGrid, aspect
// ratio and jitter seed 0, as EvaluatePoseForDataset does) and the dataset's scene
// bounds and evaluator settings. The full-sweep reference cost_full is the query
// record's measured costVector (finite minimum). rho, flat and pass come from
// ComputeRetentionVerdict(cost_masked, cost_full, sah, 0.005, 0.97), always called, so
// `flat` depends on cost_full and sah only (same population for every arm, as in
// offline_window.py); a non-finite rho (masked cost +inf) is written as 0 and fails.
// winner_masked / winner_full are strict argmins (lowest index on exact ties), not
// EvaluationResult::bestSplit, whose 1e-4 tie band may name another candidate.
//
// --full-reference additionally times the axis-only full sweep (EvaluateMasked with
// all 153 entries set, bit-identical to the full sweep's axis outputs; the view-depth
// family is out of scope, plan section 1), then runs EvaluateViewpointWithCachedRays
// once, untimed, and counts parity mismatches: entries of the full cost vector that differ from the
// record's costVector, plus masked-scored entries that differ from the full one (bit
// comparison). The count goes to the summary line; a non-zero count exits 1.
//
// Timing: steady_clock microseconds of the masked call (t_masked_us) and of the full
// call (t_full_us, 0 without --full-reference). --reps R repeats each timed call R
// times and records the median. Ray-grid generation is outside the timed calls.
//
// --smoke sets --limit 5, --reps 1 and --full-reference, overriding any other value.
//
// CSV (one row per query pose, floats with %.9g):
//   id,arm,k,half_width,budget,evaluated,winner_masked,winner_full,cost_masked,cost_full,
//   sah,rho,flat,pass,t_masked_us,t_full_us
// winner_masked is 65535 (kNoWinner) when no masked candidate is finite. rho is NaN on
// flat poses (headroom below epsilon_flat); flat and pass are then printed as 1 / per
// the verdict.
//
// Stdout last line:
//   [knn_warm_start] ok: arm=<arm> queries=<n> mean_evaluated=<x> mean_rho=<x>
//                    pass_frac=<x> parity_mismatches=<n>
// mean_rho and pass_frac are taken over the non-flat query poses only (the gate
// population, plan decision D4); mean_evaluated over all query poses.
//
// The per-pose loop allocates nothing of its own: the index, the window hit and
// winner arrays, the mask, the ray and hit scratch and the BuildArena are created once
// before the loop. EvaluateMasked itself allocates internally, which is accepted.
//
// Exit codes: 0 ok, 1 parity mismatch under --full-reference, 2 usage error or mesh
// missing / not the collected bytes, 3 dataset error (unreadable, inconsistent or
// empty pool / query set, provenance mismatch, evaluation or output I/O failure).

#include "nosp/camera/ViewpointMetricProfiler.hpp"
#include "nosp/neural/PoseKnnIndex.hpp"
#include "nosp/render/MeshAsset.hpp"
#include "nosp/spatial/BatchDataCollector.hpp" // PoseEvalScratch
#include "nosp/spatial/CandidateWindow.hpp"
#include "nosp/spatial/DatasetProvenance.hpp"
#include "nosp/spatial/DatasetSchema.hpp"
#include "nosp/spatial/DatasetVerifier.hpp"
#include "nosp/spatial/OptimalSliceEvaluator.hpp"
#include "nosp/spatial/PlaneRetentionProbe.hpp"

#include <algorithm>
#include <array>
#include <bit>
#include <chrono>
#include <cerrno>
#include <cmath>
#include <cstddef>
#include <cstdint>
#include <cstdio>
#include <cstdlib>
#include <filesystem>
#include <limits>
#include <span>
#include <string>
#include <vector>

namespace {

using nosp::neural::KnnHit;
using nosp::neural::PoseKey;
using nosp::neural::PoseKnnIndex;
using nosp::spatial::ArgminCandidate;
using nosp::spatial::BuildCandidateWindow;
using nosp::spatial::BuildStrideMask;
using nosp::spatial::DatasetRecord;
using nosp::spatial::EvaluationResult;
using nosp::spatial::kCandidateCount;
using nosp::spatial::kNoWinner;
using nosp::spatial::kWindowCandidateCount;
using nosp::spatial::LoadedDataset;
using nosp::spatial::PoseEvalScratch;
using nosp::spatial::RayHit;
using nosp::spatial::WindowConfig;

static_assert(kWindowCandidateCount == kCandidateCount, "mask width must match the dataset candidate count");

constexpr float kEpsilonFlat = 0.005f;
constexpr float kRetentionThreshold = 0.97f;
constexpr std::uint32_t kDefaultK = 3;
constexpr std::uint32_t kDefaultHalfWidth = 5;
constexpr std::uint32_t kDefaultHoldoutEvery = 10;
constexpr std::uint32_t kSmokeLimit = 5;
constexpr float kMaxCapDeg = 90.0f; ///< --holdout-cap upper bound: a cap must leave an index outside it
constexpr std::uint32_t kMaxK = 64; ///< --k cap: the window unions k winners; more is never useful

enum class ArgStatus { Ok, Help, Usage };
enum class Arm { Window, GlobalTop, Stride };

struct Args {
    std::string pool;
    std::string query;
    std::string out;
    std::string mesh;
    std::uint32_t holdoutEvery = kDefaultHoldoutEvery;
    float holdoutCapDeg = 0.0f; ///< > 0 selects the spatial cap split
    Vector3 capAxis{ 0.0f, 0.0f, 1.0f };
    std::uint32_t k = kDefaultK;
    std::uint32_t halfWidth = kDefaultHalfWidth;
    std::uint32_t globalTop = 0;
    bool globalTopGiven = false;
    std::uint32_t stride = 0;
    bool strideGiven = false;
    bool fullReference = false;
    std::uint32_t reps = 1;
    std::uint32_t limit = 0; ///< 0 = every query pose
    bool smoke = false;
};

/// Pose key frame of the scene: centre of the bounds and half its diagonal
/// (the same frame nosp_knn_confidence uses).
struct KeyFrame {
    Vector3 center{ 0.0f, 0.0f, 0.0f };
    float radius = 1.0f;
};

[[nodiscard]] bool ParseU32(const char* text, std::uint32_t& out) {
    if (text == nullptr || *text == '\0') return false;
    // strtoul wraps "-1" to 0xFFFFFFFF without ERANGE, so reject a sign prefix outright.
    if (*text == '-' || *text == '+' || *text == ' ' || *text == '\t') return false;
    errno = 0;
    char* end = nullptr;
    const unsigned long v = std::strtoul(text, &end, 10);
    if (end == text || *end != '\0') return false;
    if (errno == ERANGE || v > 0xFFFFFFFFul) return false;
    out = static_cast<std::uint32_t>(v);
    return true;
}

/// Finite float in (lo, hi]; rejects empty text, trailing characters and leading whitespace.
[[nodiscard]] bool ParseFloatIn(const char* text, float lo, float hi, float& out) {
    if (text == nullptr || *text == '\0' || *text == ' ' || *text == '\t') return false;
    char* end = nullptr;
    const float v = std::strtof(text, &end);
    if (end == text || *end != '\0' || !std::isfinite(v) || !(v > lo) || v > hi) return false;
    out = v;
    return true;
}

/// "X,Y,Z" with a non-zero length; the result is normalised.
[[nodiscard]] bool ParseAxis(const char* text, Vector3& out) {
    if (text == nullptr) return false;
    float c[3] = { 0.0f, 0.0f, 0.0f };
    const char* cur = text;
    for (int i = 0; i < 3; ++i) {
        char* end = nullptr;
        c[i] = std::strtof(cur, &end);
        if (end == cur || !std::isfinite(c[i])) return false;
        if (i < 2) {
            if (*end != ',') return false;
            cur = end + 1;
        } else if (*end != '\0') {
            return false;
        }
    }
    const float len = std::sqrt(c[0] * c[0] + c[1] * c[1] + c[2] * c[2]);
    if (!(len > 1e-6f)) return false;
    out = { c[0] / len, c[1] / len, c[2] / len };
    return true;
}

void PrintUsage(std::FILE* to) {
    std::fprintf(to,
                 "usage: nosp_knn_warm_start --pool P.nospds --out OUT.csv [--query Q.nospds]\n"
                 "                           [--holdout-every N | --holdout-cap DEG [--cap-axis X,Y,Z]]\n"
                 "                           [--mesh OBJ]\n"
                 "                           [--k 3] [--half-width 5] [--global-top M] [--stride M]\n"
                 "                           [--full-reference] [--reps R] [--limit N] [--smoke]\n"
                 "\n"
                 "  --pool P          labelled reference dataset; its provenance sits beside it (required)\n"
                 "  --out OUT.csv     per-pose CSV output (required)\n"
                 "  --query Q         query dataset on the same mesh; every record is a query pose\n"
                 "  --holdout-every N without --query: records with id %% N == 0 are the queries and are\n"
                 "                    excluded from the index (default 10)\n"
                 "  --holdout-cap DEG spatial split instead: poses within DEG (0, 90] degrees of --cap-axis\n"
                 "                    are the queries and are excluded from the index (not with --query)\n"
                 "  --cap-axis X,Y,Z  cap centre direction from the scene centre (default 0,0,1)\n"
                 "  --mesh OBJ        mesh to score on (default: the provenance mesh path); its SHA-256\n"
                 "                    must equal the provenance meshSha256\n"
                 "  --k K             neighbours whose winners form the window (default 3, 1..64)\n"
                 "  --half-width W    offsets added on each side, same axis (default 5)\n"
                 "  --global-top M    baseline arm: first M of the ranked index winners\n"
                 "  --stride M        baseline arm: uniform stride of budget M\n"
                 "  --full-reference  also run the full sweep, check parity and time it\n"
                 "  --reps R          repeat each timed call R times, report the median (default 1)\n"
                 "  --limit N         only the first N query poses\n"
                 "  --smoke           limit 5, reps 1, full-reference on\n");
}

[[nodiscard]] ArgStatus ParseArgs(int argc, char** argv, Args& args) {
    for (int i = 1; i < argc; ++i) {
        const std::string flag = argv[i];
        if (flag == "--help" || flag == "-h") return ArgStatus::Help;
        if (flag == "--full-reference") {
            args.fullReference = true;
            continue;
        }
        if (flag == "--smoke") {
            args.smoke = true;
            continue;
        }
        const bool takesValue = flag == "--pool" || flag == "--query" || flag == "--out" || flag == "--mesh" ||
                                flag == "--holdout-every" || flag == "--k" || flag == "--half-width" ||
                                flag == "--global-top" || flag == "--stride" || flag == "--reps" ||
                                flag == "--limit" || flag == "--holdout-cap" || flag == "--cap-axis";
        if (!takesValue || i + 1 >= argc) return ArgStatus::Usage;
        const char* value = argv[++i];
        if (flag == "--pool") {
            args.pool = value;
        } else if (flag == "--query") {
            args.query = value;
        } else if (flag == "--out") {
            args.out = value;
        } else if (flag == "--mesh") {
            args.mesh = value;
        } else if (flag == "--holdout-cap") {
            if (!ParseFloatIn(value, 0.0f, kMaxCapDeg, args.holdoutCapDeg)) return ArgStatus::Usage;
        } else if (flag == "--cap-axis") {
            if (!ParseAxis(value, args.capAxis)) return ArgStatus::Usage;
        } else if (flag == "--global-top") {
            if (!ParseU32(value, args.globalTop)) return ArgStatus::Usage;
            args.globalTopGiven = true;
        } else if (flag == "--stride") {
            if (!ParseU32(value, args.stride)) return ArgStatus::Usage;
            args.strideGiven = true;
        } else {
            std::uint32_t parsed = 0;
            if (!ParseU32(value, parsed)) return ArgStatus::Usage;
            if (flag == "--holdout-every") {
                args.holdoutEvery = parsed;
            } else if (flag == "--k") {
                args.k = parsed;
            } else if (flag == "--half-width") {
                args.halfWidth = parsed;
            } else if (flag == "--reps") {
                args.reps = parsed;
            } else {
                args.limit = parsed;
            }
        }
    }
    if (args.pool.empty() || args.out.empty()) return ArgStatus::Usage;
    if (args.globalTopGiven && args.strideGiven) return ArgStatus::Usage;
    if (args.holdoutEvery == 0 || args.k == 0 || args.reps == 0) return ArgStatus::Usage;
    if (args.k > kMaxK) return ArgStatus::Usage;
    if (args.holdoutCapDeg > 0.0f && !args.query.empty()) return ArgStatus::Usage;
    return ArgStatus::Ok;
}

/// True when \p a and \p b name the same file: equal weakly_canonical paths, or
/// (both existing) the same file under std::filesystem::equivalent.
[[nodiscard]] bool IsSameFile(const std::filesystem::path& a, const std::filesystem::path& b) {
    std::error_code ecA;
    std::error_code ecB;
    const std::filesystem::path canonA = std::filesystem::weakly_canonical(a, ecA);
    const std::filesystem::path canonB = std::filesystem::weakly_canonical(b, ecB);
    if (!ecA && !ecB && canonA == canonB) return true;
    std::error_code ecSame;
    const bool same = std::filesystem::equivalent(a, b, ecSame);
    return !ecSame && same;
}

[[nodiscard]] KeyFrame MakeKeyFrame(const BoundingBox& b) {
    KeyFrame kf;
    kf.center = { 0.5f * (b.min.x + b.max.x), 0.5f * (b.min.y + b.max.y), 0.5f * (b.min.z + b.max.z) };
    const float dx = b.max.x - b.min.x;
    const float dy = b.max.y - b.min.y;
    const float dz = b.max.z - b.min.z;
    kf.radius = 0.5f * std::sqrt(dx * dx + dy * dy + dz * dz);
    return kf;
}

[[nodiscard]] Vector3 RecordPosition(const DatasetRecord& rec) {
    return Vector3{ rec.pose.posX, rec.pose.posY, rec.pose.posZ };
}

[[nodiscard]] bool SameBounds(const BoundingBox& a, const BoundingBox& b) {
    return a.min.x == b.min.x && a.min.y == b.min.y && a.min.z == b.min.z && a.max.x == b.max.x &&
           a.max.y == b.max.y && a.max.z == b.max.z;
}

/// Median of \p v (reorders it; no allocation). Even counts average the two middle values.
[[nodiscard]] double MedianOf(std::vector<double>& v) {
    if (v.empty()) return 0.0;
    const std::size_t mid = v.size() / 2;
    std::nth_element(v.begin(), v.begin() + static_cast<std::ptrdiff_t>(mid), v.end());
    if (v.size() % 2 == 1) return v[mid];
    const double lower = *std::max_element(v.begin(), v.begin() + static_cast<std::ptrdiff_t>(mid));
    return 0.5 * (lower + v[mid]);
}

[[nodiscard]] std::uint32_t Bits(float v) { return std::bit_cast<std::uint32_t>(v); }

} // namespace

int main(int argc, char** argv) {
    Args args;
    const ArgStatus status = ParseArgs(argc, argv, args);
    if (status == ArgStatus::Help) {
        PrintUsage(stdout);
        return 0;
    }
    if (status == ArgStatus::Usage) {
        PrintUsage(stderr);
        return 2;
    }
    if (args.smoke) {
        args.limit = kSmokeLimit;
        args.reps = 1;
        args.fullReference = true;
    }

    Arm arm = Arm::Window;
    if (args.globalTopGiven) arm = Arm::GlobalTop;
    if (args.strideGiven) arm = Arm::Stride;
    const char* armName = arm == Arm::Window ? "window" : (arm == Arm::GlobalTop ? "global_top" : "stride");
    const bool haveQuery = !args.query.empty();

    const std::filesystem::path poolPath = args.pool;
    const std::filesystem::path queryPath = args.query;
    const std::filesystem::path outPath = args.out;
    if (IsSameFile(outPath, poolPath) || (haveQuery && IsSameFile(outPath, queryPath))) {
        std::fprintf(stderr, "nosp_knn_warm_start: --out must not be an input dataset\n");
        return 2;
    }
    if (haveQuery && IsSameFile(queryPath, poolPath)) {
        // Every query would be its own nearest neighbour at dist2 = 0: full leakage.
        std::fprintf(stderr, "nosp_knn_warm_start: --query must not be the pool (use --holdout-every)\n");
        return 2;
    }

    // Pool provenance -> mesh path and hash check (before any mesh bytes are trusted).
    nosp::spatial::DatasetProvenance prov;
    std::string err;
    if (!nosp::spatial::ReadProvenance(nosp::spatial::ProvenancePathFor(poolPath), prov, &err)) {
        std::fprintf(stderr, "nosp_knn_warm_start: provenance: %s\n", err.c_str());
        return 3;
    }
    const std::string meshPath = args.mesh.empty() ? prov.meshPath : args.mesh;
    std::string meshSha;
    if (meshPath.empty() || !nosp::spatial::ComputeFileSha256Hex(meshPath, meshSha, &err) ||
        meshSha != prov.meshSha256) {
        std::fprintf(stderr, "nosp_knn_warm_start: mesh '%s' missing or not the collected bytes\n",
                     meshPath.c_str());
        return 2;
    }
    const nosp::render::MeshLoadResult mesh = nosp::render::LoadObjMesh(meshPath);
    if (!mesh.ok) {
        std::fprintf(stderr, "nosp_knn_warm_start: cannot load %s\n", meshPath.c_str());
        return 2;
    }
    const std::span<const nosp::spatial::Triangle> tris = mesh.mesh.triangles;

    LoadedDataset pool;
    if (nosp::spatial::LoadDatasetForReplay(poolPath, tris, pool, err) != nosp::spatial::DatasetVerifyStatus::Ok) {
        std::fprintf(stderr, "nosp_knn_warm_start: pool: %s\n", err.c_str());
        return 3;
    }
    if (pool.poses.size() != pool.records.size()) {
        std::fprintf(stderr, "nosp_knn_warm_start: pool regenerates %zu poses for %zu records\n",
                     pool.poses.size(), pool.records.size());
        return 3;
    }

    LoadedDataset queryDs;
    if (haveQuery) {
        if (nosp::spatial::LoadDatasetForReplay(queryPath, tris, queryDs, err) !=
            nosp::spatial::DatasetVerifyStatus::Ok) {
            std::fprintf(stderr, "nosp_knn_warm_start: query: %s\n", err.c_str());
            return 3;
        }
        if (queryDs.poses.size() != queryDs.records.size()) {
            std::fprintf(stderr, "nosp_knn_warm_start: query regenerates %zu poses for %zu records\n",
                         queryDs.poses.size(), queryDs.records.size());
            return 3;
        }
        const nosp::spatial::DatasetProvenance& qp = queryDs.provenance;
        if (qp.meshSha256 != prov.meshSha256 || !SameBounds(qp.sceneBounds, prov.sceneBounds) ||
            qp.rayGrid != prov.rayGrid || Bits(qp.aspectRatio) != Bits(prov.aspectRatio)) {
            std::fprintf(stderr, "nosp_knn_warm_start: query and pool differ in mesh, scene bounds, ray grid or "
                                 "aspect ratio\n");
            return 3;
        }
    }
    const LoadedDataset& qds = haveQuery ? queryDs : pool;
    const std::uint32_t rayGrid = qds.provenance.rayGrid;
    const float aspectRatio = qds.provenance.aspectRatio;
    const BoundingBox& bounds = qds.provenance.sceneBounds;
    const nosp::spatial::EvaluatorConfig& evalCfg = qds.evalCfg;
    if (rayGrid == 0) {
        std::fprintf(stderr, "nosp_knn_warm_start: dataset provenance has no ray grid\n");
        return 3;
    }

    // Index: pool records not held out (all of them with --query). Keys use the pool's
    // scene frame; labels are the measured winners of the pool records.
    const KeyFrame kf = MakeKeyFrame(prov.sceneBounds);
    const auto poolCount = static_cast<std::uint32_t>(pool.records.size());
    const bool capSplit = args.holdoutCapDeg > 0.0f;
    const float capCos = std::cos(args.holdoutCapDeg * (3.14159265358979323846f / 180.0f));
    // True when pool record `id` is held out (a query) under the pool split.
    const auto heldOut = [&](std::uint32_t id) {
        if (capSplit) {
            const PoseKey key = nosp::neural::MakePoseKey(RecordPosition(pool.records[id]), kf.center, kf.radius);
            const float d = key.x[0] * args.capAxis.x + key.x[1] * args.capAxis.y + key.x[2] * args.capAxis.z;
            return d >= capCos;
        }
        return id % args.holdoutEvery == 0;
    };
    std::vector<std::uint32_t> indexIds;
    std::vector<PoseKey> keys;
    std::vector<std::uint16_t> indexWinners;
    for (std::uint32_t id = 0; id < poolCount; ++id) {
        const bool inIndex = haveQuery || !heldOut(id);
        if (!inIndex) continue;
        const DatasetRecord& rec = pool.records[id];
        indexIds.push_back(id);
        keys.push_back(nosp::neural::MakePoseKey(RecordPosition(rec), kf.center, kf.radius));
        indexWinners.push_back(ArgminCandidate(std::span<const float>(rec.costVector, kCandidateCount)));
    }
    if (keys.empty()) {
        std::fprintf(stderr, "nosp_knn_warm_start: the index is empty (pool %u records, holdout-every %u, "
                             "holdout-cap %g deg)\n",
                     poolCount, args.holdoutEvery, static_cast<double>(args.holdoutCapDeg));
        return 3;
    }
    const PoseKnnIndex index(keys);

    // Query poses, in ascending record id, truncated by --limit.
    std::vector<std::uint32_t> queryIds;
    const auto queryCount = static_cast<std::uint32_t>(qds.records.size());
    for (std::uint32_t id = 0; id < queryCount; ++id) {
        if (haveQuery || heldOut(id)) queryIds.push_back(id);
    }
    if (args.limit > 0 && queryIds.size() > args.limit) queryIds.resize(args.limit);
    if (queryIds.empty()) {
        std::fprintf(stderr, "nosp_knn_warm_start: no query poses\n");
        return 3;
    }

    // Baseline masks are fixed for the whole run: build them once.
    std::array<std::uint8_t, kWindowCandidateCount> mask{};
    std::array<std::uint8_t, kWindowCandidateCount> fullMask{};
    fullMask.fill(1);
    std::uint32_t budget = 0;
    if (arm == Arm::Stride) {
        budget = args.stride;
        BuildStrideMask(budget, mask);
    } else if (arm == Arm::GlobalTop) {
        budget = args.globalTop;
        const std::vector<std::uint16_t> globalTop = nosp::spatial::RankGlobalTopWinners(indexWinners);
        WindowConfig cfg;
        cfg.k = 0;
        cfg.halfWidth = 0;
        cfg.includeGlobalTop = true;
        cfg.globalTopCount = budget;
        static_cast<void>(BuildCandidateWindow(std::span<const std::uint16_t>{}, cfg, mask, globalTop));
    }
    WindowConfig windowCfg;
    windowCfg.k = args.k;
    windowCfg.halfWidth = args.halfWidth;

    // Per-run scratch, allocated once: ray grid and hits and index scratch, BuildArena,
    // the window hit array and winners, the timing buffers.
    PoseEvalScratch scratch;
    const std::size_t gridRays = static_cast<std::size_t>(rayGrid) * rayGrid;
    scratch.rays.reserve(gridRays);
    scratch.hits.reserve(gridRays);
    scratch.indices.resize(tris.size());
    scratch.arena.Reserve(static_cast<std::uint32_t>(tris.size()));
    const bool useWindow = arm == Arm::Window;
    std::vector<KnnHit> knnHits(useWindow ? args.k : 0);
    std::vector<std::uint16_t> winners(useWindow ? args.k : 0);
    std::vector<double> maskedTimes(args.reps, 0.0);
    std::vector<double> fullTimes(args.reps, 0.0);
    EvaluationResult masked;
    EvaluationResult full;
    EvaluationResult fullAxis;

    std::FILE* csv = std::fopen(args.out.c_str(), "w");
    if (csv == nullptr) {
        std::fprintf(stderr, "nosp_knn_warm_start: cannot write '%s'\n", args.out.c_str());
        return 3;
    }
    std::fprintf(csv, "id,arm,k,half_width,budget,evaluated,winner_masked,winner_full,cost_masked,cost_full,sah,"
                      "rho,flat,pass,t_masked_us,t_full_us\n");

    using Clock = std::chrono::steady_clock;
    using Micro = std::chrono::duration<double, std::micro>;
    const std::uint32_t csvK = useWindow ? args.k : 0;
    const std::uint32_t csvHalfWidth = useWindow ? args.halfWidth : 0;

    double sumEvaluated = 0.0;
    double sumRho = 0.0;
    std::uint64_t nonFlat = 0;
    std::uint64_t nonFlatPass = 0;
    std::uint64_t parityMismatches = 0;

    for (const std::uint32_t qid : queryIds) {
        const DatasetRecord& rec = qds.records[qid];
        const Camera3D& cam = qds.poses[qid].camera;

        // The pose's own ray grid, exactly as EvaluatePoseForDataset builds it.
        scratch.rays.clear();
        nosp::camera::ViewpointMetricProfiler::GenerateRayGrid(cam, rayGrid, aspectRatio, scratch.rays, 0);
        scratch.hits.assign(scratch.rays.size(), RayHit{});

        if (useWindow) {
            const PoseKey key = nosp::neural::MakePoseKey(RecordPosition(rec), kf.center, kf.radius);
            const std::uint32_t found = index.Query(key, args.k, knnHits);
            for (std::uint32_t i = 0; i < found; ++i) winners[i] = indexWinners[knnHits[i].id];
            static_cast<void>(BuildCandidateWindow(std::span<const std::uint16_t>(winners.data(), found), windowCfg,
                                                   mask));
        }

        for (std::uint32_t r = 0; r < args.reps; ++r) {
            const auto t0 = Clock::now();
            masked = nosp::spatial::OptimalSliceEvaluator::EvaluateMasked(
                tris, cam, bounds, scratch.rays, scratch.hits, scratch.indices, scratch.arena, mask, evalCfg);
            const auto t1 = Clock::now();
            maskedTimes[r] = std::chrono::duration_cast<Micro>(t1 - t0).count();
        }
        const double tMaskedUs = MedianOf(maskedTimes);

        double tFullUs = 0.0;
        if (args.fullReference) {
            // Timed reference: the axis-only 153-candidate sweep (same scorer, no view-depth family).
            for (std::uint32_t r = 0; r < args.reps; ++r) {
                const auto t0 = Clock::now();
                fullAxis = nosp::spatial::OptimalSliceEvaluator::EvaluateMasked(
                    tris, cam, bounds, scratch.rays, scratch.hits, scratch.indices, scratch.arena, fullMask, evalCfg);
                const auto t1 = Clock::now();
                fullTimes[r] = std::chrono::duration_cast<Micro>(t1 - t0).count();
            }
            tFullUs = MedianOf(fullTimes);

            // Untimed parity reference: the collector's full evaluation of this pose.
            full = nosp::spatial::OptimalSliceEvaluator::EvaluateViewpointWithCachedRays(
                tris, cam, bounds, scratch.rays, scratch.hits, scratch.indices, scratch.arena, evalCfg);

            if (full.costVector.size() != kCandidateCount || masked.costVector.size() != kCandidateCount ||
                fullAxis.costVector.size() != kCandidateCount) {
                std::fprintf(stderr, "nosp_knn_warm_start: pose id %u: cost vector size is not %zu\n", qid,
                             kCandidateCount);
                std::fclose(csv);
                return 3;
            }
            for (std::size_t c = 0; c < kCandidateCount; ++c) {
                if (Bits(full.costVector[c]) != Bits(rec.costVector[c])) ++parityMismatches;
                if (mask[c] != 0 && Bits(masked.costVector[c]) != Bits(full.costVector[c])) ++parityMismatches;
                if (Bits(fullAxis.costVector[c]) != Bits(full.costVector[c])) ++parityMismatches;
            }
        }

        // Labels and rho. cost_full is the record's measured sweep (finite minimum).
        const std::span<const float> recCosts(rec.costVector, kCandidateCount);
        const std::uint16_t winnerFull = ArgminCandidate(recCosts);
        const std::uint16_t winnerMasked = ArgminCandidate(masked.costVector);
        const double costFull =
            winnerFull == kNoWinner ? std::numeric_limits<double>::infinity() : static_cast<double>(recCosts[winnerFull]);
        const double costMasked = winnerMasked == kNoWinner
                                      ? std::numeric_limits<double>::infinity()
                                      : static_cast<double>(masked.costVector[winnerMasked]);
        const double sah = static_cast<double>(rec.sahCost);

        const nosp::spatial::RetentionVerdict verdict =
            nosp::spatial::ComputeRetentionVerdict(costMasked, costFull, sah, kEpsilonFlat, kRetentionThreshold);
        const bool flat = verdict.flat;
        const bool pass = verdict.pass && std::isfinite(costMasked);
        // A masked sweep with no finite candidate has rho = -inf; write 0 so means stay finite.
        const float rho = (std::isfinite(verdict.rho) || std::isnan(verdict.rho)) ? verdict.rho : 0.0f;

        sumEvaluated += static_cast<double>(masked.evaluatedCount);
        if (!flat) {
            ++nonFlat;
            sumRho += static_cast<double>(rho);
            if (pass) ++nonFlatPass;
        }

        std::fprintf(csv, "%u,%s,%u,%u,%u,%u,%u,%u,%.9g,%.9g,%.9g,%.9g,%d,%d,%.9g,%.9g\n", qid, armName, csvK,
                     csvHalfWidth, budget, masked.evaluatedCount, static_cast<unsigned>(winnerMasked),
                     static_cast<unsigned>(winnerFull), costMasked, costFull, sah, static_cast<double>(rho),
                     flat ? 1 : 0, pass ? 1 : 0, tMaskedUs, tFullUs);
    }

    if (std::fflush(csv) != 0 || std::ferror(csv) != 0) {
        std::fprintf(stderr, "nosp_knn_warm_start: write error on '%s'\n", args.out.c_str());
        std::fclose(csv);
        return 3;
    }
    std::fclose(csv);

    const auto n = static_cast<double>(queryIds.size());
    const double meanEvaluated = sumEvaluated / n;
    const double meanRho = nonFlat > 0 ? sumRho / static_cast<double>(nonFlat) : 0.0;
    const double passFrac = nonFlat > 0 ? static_cast<double>(nonFlatPass) / static_cast<double>(nonFlat) : 0.0;
    std::printf("[knn_warm_start] ok: arm=%s queries=%zu mean_evaluated=%.9g mean_rho=%.9g pass_frac=%.9g "
                "parity_mismatches=%llu\n",
                armName, queryIds.size(), meanEvaluated, meanRho, passFrac,
                static_cast<unsigned long long>(parityMismatches));

    if (args.fullReference && parityMismatches > 0) {
        std::fprintf(stderr, "nosp_knn_warm_start: %llu parity mismatches under --full-reference\n",
                     static_cast<unsigned long long>(parityMismatches));
        return 1;
    }
    return 0;
}
