// Idea 189, stage 0: the fresh-ray check (plan_189 section 3). A measurement tool. It prints no verdict.
//
//   nosp_x189_cells --self-check
//   nosp_x189_cells --stage0 --mesh PATH --sha256 HEX --bucket PATH --out DIR --name NAME
//                   --build-seed N --select-seed N --score-seeds a,b,... --grids 32,48 --grid 32
//                   --offsets 2,5,10,20 --azimuths 6 --stride 8 [--deadline-s S]
//
// Ray sets are jitter seeds. Seed 0 is idea 37's build set (fidelity and measure 1). The build set A, the select set B
// and the score set C must be three other distinct seeds; equal seeds are refused (exit 2). The rays are also counted:
// shared_rays is the number of rays equal by index across seed 0, A, B and C for every normal (grid = grid_measure2).
// --deadline-s: the tool stops with exit 1 when this many seconds have passed (the flow passes its stage timeout).
// Writes DIR/stage0.json: raw sums and rows, and timing_s (seconds per part, with counts). The flow computes gains,
// the stop rule and the validity.
// Exit codes: 0 written (validity is judged by the flow), 1 internal error or deadline, 2 bad arguments or inputs.
#include "nosp/pivb/PivbScene.hpp"
#include "nosp/pivb/SharedBucket.hpp"
#include "nosp/pivb/ViewAxes.hpp"
#include "nosp/pivb/ViewWorkload.hpp"
#include "nosp/dsb/DirectionalTreeBuilder.hpp"
#include "nosp/dsb/DsbCollect.hpp"
#include "nosp/dsb/DsbScorer.hpp"
#include "nosp/spatial/SplitConstrainedBuilder.hpp"
#include "nosp/spatial/SpatialIndex.hpp"
#include "nosp/spatial/StructureExporters.hpp"

#include "x189_rays.hpp"

#include <nlohmann/json.hpp>

#include <algorithm>
#include <array>
#include <chrono>
#include <cmath>
#include <cstdint>
#include <cstdio>
#include <filesystem>
#include <fstream>
#include <iterator>
#include <limits>
#include <map>
#include <sstream>
#include <stdexcept>
#include <string>
#include <vector>

using namespace nosp;
namespace fs = std::filesystem;
using FlatBVH = spatial::FlatBVH;
using pivb::kVariantCount;
using Clock = std::chrono::steady_clock;

namespace {

constexpr const char* kBucketSchema = "pivb-bucket-v1";
constexpr const char* kRawSchema = "x189-stage0-raw-v1";
constexpr double kPi = 3.14159265358979323846;

int Fail(int code, const std::string& message) {
    std::fprintf(stderr, "nosp_x189_cells: %s\n", message.c_str());
    return code;
}

double Since(Clock::time_point t) {
    return std::chrono::duration<double>(Clock::now() - t).count();
}

// Seconds per part of the run, and the counts of builds and scoring calls.
struct Timing {
    std::map<std::string, double> seconds;
    std::uint64_t builds = 0;
    std::uint64_t scoreCalls = 0;
    std::uint64_t raysScored = 0;
    void add(const char* part, Clock::time_point t) { seconds[part] += Since(t); }
};

// --deadline-s: a limit on the whole run, checked between normals. limitS = 0 means no limit.
struct Deadline {
    Clock::time_point start = Clock::now();
    double limitS = 0.0;
    bool expired() const { return limitS > 0.0 && Since(start) > limitS; }
};

struct Args {
    std::map<std::string, std::string> values;
    bool stage0 = false;
    bool selfCheck = false;
};

bool ParseArgs(int argc, char** argv, Args& a, std::string& err) {
    static const char* const kValued[] = {"mesh",        "sha256",   "bucket", "out",      "name",
                                          "build-seed",  "select-seed", "score-seeds", "grids",
                                          "grid",        "offsets",  "azimuths", "stride", "deadline-s"};
    for (int i = 1; i < argc; ++i) {
        const std::string token = argv[i];
        if (token.rfind("--", 0) != 0) {
            err = "bad argument: " + token;
            return false;
        }
        const std::string key = token.substr(2);
        if (key == "stage0") {
            a.stage0 = true;
            continue;
        }
        if (key == "self-check") {
            a.selfCheck = true;
            continue;
        }
        if (std::find(std::begin(kValued), std::end(kValued), key) == std::end(kValued)) {
            err = "unknown flag: " + token;
            return false;
        }
        if (i + 1 >= argc) {
            err = "missing value for " + token;
            return false;
        }
        a.values[key] = argv[++i];
    }
    if (a.stage0 == a.selfCheck) {
        err = "give exactly one of --stage0 or --self-check";
        return false;
    }
    return true;
}

const std::string& Need(const Args& a, const char* key) {
    const auto it = a.values.find(key);
    if (it == a.values.end()) throw std::invalid_argument(std::string("missing --") + key);
    return it->second;
}

std::vector<std::uint32_t> ParseList(const std::string& text) {
    std::vector<std::uint32_t> out;
    std::stringstream ss(text);
    std::string item;
    while (std::getline(ss, item, ',')) {
        if (item.empty()) throw std::invalid_argument("empty list item in " + text);
        out.push_back(static_cast<std::uint32_t>(std::stoul(item)));
    }
    if (out.empty()) throw std::invalid_argument("empty list");
    return out;
}

bool SameRay(const Ray& a, const Ray& b) {
    return a.position.x == b.position.x && a.position.y == b.position.y && a.position.z == b.position.z &&
           a.direction.x == b.direction.x && a.direction.y == b.direction.y && a.direction.z == b.direction.z;
}

BoundingBox UnionOf(const std::vector<BoundingBox>& boxes) {
    constexpr float inf = std::numeric_limits<float>::infinity();
    BoundingBox b{{inf, inf, inf}, {-inf, -inf, -inf}};
    for (const BoundingBox& t : boxes) {
        b.min = {std::min(b.min.x, t.min.x), std::min(b.min.y, t.min.y), std::min(b.min.z, t.min.z)};
        b.max = {std::max(b.max.x, t.max.x), std::max(b.max.y, t.max.y), std::max(b.max.z, t.max.z)};
    }
    return b;
}

// The shared geometry of one mesh: the same bounds, boxes and normals as idea 37's InitBucket.
struct Geometry {
    std::vector<spatial::Triangle> tris;
    std::vector<BoundingBox> triBoxes;
    BoundingBox bounds{};
    pivb::ViewAxes axes{};
};

void MakeGeometry(std::vector<spatial::Triangle> tris, Geometry& g) {
    g.tris = std::move(tris);
    spatial::ComputeTriangleBounds(g.tris, g.triBoxes);
    g.bounds = UnionOf(g.triBoxes);
    g.axes = pivb::MakeDodecahedronAxes();
}

// Timed wrappers. Every build and every scoring call goes through one of these, so the counts are complete.
bool Workload(const BoundingBox& bounds, Vector3 dir, std::uint32_t gridM, const std::array<float, 3>& shells,
              std::uint32_t seed, dsb::FaceWorkload& w, std::string& err, Timing& tm) {
    const Clock::time_point t = Clock::now();
    const bool ok = x189::BuildSeededWorkload(bounds, dir, gridM, shells, seed, w, err);
    tm.add("workloads", t);
    return ok;
}

// One candidate built on the given rays, as idea 37's BucketBuilder does (idea 34's collect eval).
void BuildTimed(const std::vector<spatial::Triangle>& tris, const dsb::FaceWorkload& w, std::uint32_t id,
                spatial::BuildArena& arena, FlatBVH& out, bool& refused, Timing& tm, const char* part) {
    const Clock::time_point t = Clock::now();
    dsb::DirectionalBuildStats stats;
    std::string berr;
    const bool ok = dsb::DirectionalTreeBuilder::Build(tris, w.rays, dsb::FromCandidateIndex(id),
                                                       spatial::BuildConfig{}, arena, out, berr, &stats);
    refused = !ok || stats.forcedRootRefused;
    tm.add(part, t);
    ++tm.builds;
}

// A tree with known parameters, rebuilt on the given rays.
bool RebuildTimed(const std::vector<spatial::Triangle>& tris, const dsb::FaceWorkload& w, std::uint32_t id,
                  spatial::BuildArena& arena, FlatBVH& out, std::string& err, Timing& tm, const char* part) {
    const Clock::time_point t = Clock::now();
    const bool ok = dsb::DirectionalTreeBuilder::Build(tris, w.rays, dsb::FromCandidateIndex(id),
                                                       spatial::BuildConfig{}, arena, out, err);
    tm.add(part, t);
    ++tm.builds;
    return ok;
}

dsb::FaceScore ScoreTimed(const FlatBVH& tree, const std::vector<spatial::Triangle>& tris, const dsb::FaceWorkload& w,
                          dsb::DsbScratch& scratch, Timing& tm, const char* part) {
    const Clock::time_point t = Clock::now();
    dsb::FaceScore s = dsb::ScoreFace(tree, tris, w, scratch);
    tm.add(part, t);
    ++tm.scoreCalls;
    tm.raysScored += w.rays.size();
    return s;
}

// idea 37's bucket.json, read and checked. Any malformed field makes this return false (the caller exits 2).
struct StoredBucket {
    std::uint32_t gridM = 0;
    std::array<float, 3> shells{};
    nlohmann::json variants;
};

bool LoadBucket(const fs::path& path, const std::string& meshSha, std::size_t triangles, StoredBucket& out,
                std::string& err) {
    try {
        std::ifstream in(path, std::ios::binary);
        if (!in) {
            err = "cannot read " + path.string();
            return false;
        }
        const nlohmann::json bj = nlohmann::json::parse(in);
        if (bj.at("schema").get<std::string>() != kBucketSchema) {
            err = "bucket.json: unknown schema";
            return false;
        }
        if (bj.at("mesh_sha256").get<std::string>() != meshSha) {
            err = "bucket.json was made for another mesh";
            return false;
        }
        if (bj.at("triangles").get<std::size_t>() != triangles) {
            err = "bucket.json triangle count differs from the mesh";
            return false;
        }
        out.gridM = bj.at("grid_m").get<std::uint32_t>();
        const nlohmann::json& sh = bj.at("shells");
        if (sh.size() != out.shells.size()) {
            err = "bucket.json: shells must have 3 entries";
            return false;
        }
        for (std::size_t i = 0; i < out.shells.size(); ++i) out.shells[i] = sh.at(i).get<float>();
        out.variants = bj.at("variants");
        if (!out.variants.is_array() || out.variants.size() != kVariantCount) {
            err = "bucket.json: expected 12 variants";
            return false;
        }
        for (const nlohmann::json& v : out.variants) {
            (void)v.at("candidate").get<std::uint32_t>();
            (void)v.at("static_ray").get<double>();
            (void)v.at("static_cull").get<double>();
            for (const nlohmann::json& r : v.at("searched")) {
                (void)r.at("id").get<std::uint32_t>();
                (void)r.at("refused").get<bool>();
            }
        }
        return true;
    } catch (const std::exception& e) {
        err = std::string("malformed bucket.json: ") + e.what();
        return false;
    }
}

// The bucket view of the geometry, for idea 37's CheckBucketParity (brute force on its own workload).
bool FillBucket(const Geometry& g, const std::vector<FlatBVH>& variants, const FlatBVH& stat,
                pivb::SharedBucket& out, std::string& err) {
    out = pivb::SharedBucket{};
    out.localTris = g.tris;
    out.localTriBoxes = g.triBoxes;
    out.localBounds = g.bounds;
    out.localCentre = pivb::BoxCentre(g.bounds);
    out.axes = g.axes;
    for (std::uint32_t k = 0; k < kVariantCount; ++k) {
        const spatial::ExportResult r = spatial::ExportFlatBvh(variants[k], out.variants[k]);
        if (!r.ok()) {
            err = "variant export: " + r.reason;
            return false;
        }
    }
    const spatial::ExportResult rs = spatial::ExportFlatBvh(stat, out.staticTree);
    if (!rs.ok()) {
        err = "static tree export: " + rs.reason;
        return false;
    }
    return true;
}

int SelfCheck() {
    int failed = 0;
    const auto check = [&failed](bool ok, const char* what) {
        std::printf("  %s %s\n", ok ? "ok  " : "FAIL", what);
        if (!ok) ++failed;
    };

    std::string why;
    x189::SeedPlan plan;
    plan.build = 1;
    plan.select = 2;
    plan.score = {3, 4, 5};
    check(x189::SeedsDisjoint(plan, why), "seeds 0, 1, 2, 3, 4, 5 are disjoint");
    x189::SeedPlan equal = plan;
    equal.select = 1;
    check(!x189::SeedsDisjoint(equal, why), "equal build and select seeds are refused");
    x189::SeedPlan reused = plan;
    reused.score = {1, 4};
    check(!x189::SeedsDisjoint(reused, why), "a score seed equal to the build seed is refused");

    const BoundingBox box{{-1.0f, -1.0f, -1.0f}, {1.0f, 1.0f, 1.0f}};
    const Vector3 dir{0.0f, 0.0f, 1.0f};
    const std::array<float, 3> shells{1.0f, 2.0f, 4.0f};
    std::string err;
    dsb::FaceWorkload seed0;
    dsb::FaceWorkload idea37;
    const bool made0 = x189::BuildSeededWorkload(box, dir, 16, shells, 0u, seed0, err);
    const bool made37 = pivb::BuildViewWorkload(box, dir, 16, shells, idea37, err);
    bool same = made0 && made37 && seed0.rays.size() == idea37.rays.size();
    for (std::size_t i = 0; same && i < seed0.rays.size(); ++i) same = SameRay(seed0.rays[i], idea37.rays[i]);
    check(same, "seed 0 reproduces idea 37's view workload ray by ray");

    dsb::FaceWorkload seed1;
    const bool made1 = x189::BuildSeededWorkload(box, dir, 16, shells, 1u, seed1, err);
    bool everyRayDiffers = made1 && seed1.rays.size() == seed0.rays.size() && !seed0.rays.empty();
    for (std::size_t i = 0; everyRayDiffers && i < seed0.rays.size(); ++i) {
        everyRayDiffers = !SameRay(seed0.rays[i], seed1.rays[i]);
    }
    check(everyRayDiffers, "jitter seed 1 changes every ray against seed 0");

    const Vector3 a{0.0f, 0.0f, 0.0f};
    const Vector3 b{1.0f, 0.0f, 0.0f};
    const Vector3 c{0.0f, 1.0f, 0.0f};
    const Vector3 d{0.0f, 0.0f, 1.0f};
    Geometry geo;
    MakeGeometry(std::vector<spatial::Triangle>{{a, b, c}, {a, b, d}, {a, c, d}, {b, c, d}}, geo);
    spatial::BuildArena arena;
    FlatBVH flat;
    spatial::SplitConstrainedBuilder::BuildDefaultSAH(geo.tris, spatial::BuildConfig{}, arena, flat);
    pivb::SharedBucket bucket;
    std::string perr;
    pivb::BucketParity parity;
    const bool filled = FillBucket(geo, std::vector<FlatBVH>(kVariantCount, flat), flat, bucket, perr);
    const bool checked = filled && pivb::CheckBucketParity(bucket, 16, shells, 1u, parity, perr);
    check(checked && parity.Full() && parity.rayHits > 0, "brute-force parity holds on a tetrahedron, with hits counted");

    if (failed == 0) {
        std::printf("self-check: PASS\n");
        return 0;
    }
    std::printf("self-check: FAIL (%d)\n", failed);
    return 1;
}

int RunStage0(const Args& a) {
    Deadline deadline;
    if (a.values.count("deadline-s")) deadline.limitS = std::stod(a.values.at("deadline-s"));
    Timing tm;

    x189::SeedPlan plan;
    plan.build = static_cast<std::uint32_t>(std::stoul(Need(a, "build-seed")));
    plan.select = static_cast<std::uint32_t>(std::stoul(Need(a, "select-seed")));
    plan.score = ParseList(Need(a, "score-seeds"));
    std::string why;
    if (!x189::SeedsDisjoint(plan, why)) return Fail(2, "seeds are not disjoint: " + why);

    const std::string meshSha = Need(a, "sha256");
    const std::string name = Need(a, "name");
    const std::vector<std::uint32_t> grids1 = ParseList(Need(a, "grids"));
    const std::uint32_t gridM2 = static_cast<std::uint32_t>(std::stoul(Need(a, "grid")));
    const std::vector<std::uint32_t> offsets = ParseList(Need(a, "offsets"));
    const std::uint32_t azimuths = static_cast<std::uint32_t>(std::stoul(Need(a, "azimuths")));
    const std::uint32_t stride = static_cast<std::uint32_t>(std::stoul(Need(a, "stride")));
    if (azimuths == 0) return Fail(2, "--azimuths must be at least 1");
    const fs::path outDir = Need(a, "out");
    const fs::path bucketPath = Need(a, "bucket");

    // ---- load: the mesh (hash checked) and idea 37's stored bucket ----
    const Clock::time_point tLoad = Clock::now();
    std::string err;
    render::MeshData mesh;
    if (!pivb::LoadPivbMesh(fs::path(Need(a, "mesh")), meshSha, mesh, err)) return Fail(2, err);
    Geometry geo;
    MakeGeometry(mesh.triangles, geo);
    StoredBucket stored;
    if (!LoadBucket(bucketPath, meshSha, geo.tris.size(), stored, err)) return Fail(2, err);
    tm.add("load", tLoad);
    const std::uint32_t gridFid = stored.gridM;
    const std::array<float, 3> shells = stored.shells;
    const nlohmann::json& storedVariants = stored.variants;

    spatial::BuildArena arena;
    dsb::DsbScratch scratch;
    FlatBVH flatStatic;
    const Clock::time_point tStatic = Clock::now();
    spatial::SplitConstrainedBuilder::BuildDefaultSAH(geo.tris, spatial::BuildConfig{}, arena, flatStatic);
    tm.add("static_build", tStatic);
    ++tm.builds;

    // ---- ray audit: rays equal by index across the seed-0, A, B and C sets, per normal (grid = grid_measure2) ----
    std::uint64_t sharedRays = 0;
    {
        std::vector<std::uint32_t> seeds{plan.build37, plan.build, plan.select};
        seeds.insert(seeds.end(), plan.score.begin(), plan.score.end());
        for (std::uint32_t k = 0; k < kVariantCount; ++k) {
            if (deadline.expired()) return Fail(1, "deadline passed during the ray audit");
            std::vector<dsb::FaceWorkload> sets(seeds.size());
            for (std::size_t s = 0; s < seeds.size(); ++s) {
                if (!Workload(geo.bounds, geo.axes.normals[k], gridM2, shells, seeds[s], sets[s], err, tm)) {
                    return Fail(1, err);
                }
            }
            const Clock::time_point t = Clock::now();
            for (std::size_t i = 0; i < sets.size(); ++i) {
                for (std::size_t j = i + 1; j < sets.size(); ++j) {
                    const std::size_t n = std::min(sets[i].rays.size(), sets[j].rays.size());
                    for (std::size_t r = 0; r < n; ++r) {
                        if (SameRay(sets[i].rays[r], sets[j].rays[r])) ++sharedRays;
                    }
                }
            }
            tm.add("ray_audit", t);
        }
    }

    // ---- fidelity: rebuild idea 37's 12 winners on seed 0 and compare with bucket.json ----
    std::vector<FlatBVH> seed0Trees(kVariantCount);
    std::vector<std::string> mismatches;
    bool candidatesEqual = true;
    bool scoresEqual = true;
    for (std::uint32_t k = 0; k < kVariantCount; ++k) {
        if (deadline.expired()) return Fail(1, "deadline passed during fidelity");
        const std::string tag = "normal " + std::to_string(k) + ": ";
        dsb::FaceWorkload w0;
        if (!Workload(geo.bounds, geo.axes.normals[k], gridFid, shells, 0u, w0, err, tm)) return Fail(1, err);
        FlatBVH cand;
        const dsb::CandidateEval eval = [&](std::uint32_t id) {
            dsb::DsbCandidateCost c;
            c.candidateId = id;
            c.refused = 0;
            bool refused = false;
            BuildTimed(geo.tris, w0, id, arena, cand, refused, tm, "fidelity_build");
            if (refused) {
                c.refused = 1;
                return c;
            }
            const dsb::FaceScore s = ScoreTimed(cand, geo.tris, w0, scratch, tm, "fidelity_score");
            c.rayComposite = s.rayComposite;
            c.cullTests = s.cullTests;
            return c;
        };
        dsb::FaceSearchResult res;
        if (!dsb::SearchFace(dsb::SearchSpace{}, eval, res, err)) return Fail(1, tag + err);

        const nlohmann::json& v = storedVariants.at(k);
        if (res.winner != v.at("candidate").get<std::uint32_t>()) {
            candidatesEqual = false;
            mismatches.push_back(tag + "winner differs");
        }
        const nlohmann::json& rows = v.at("searched");
        if (rows.size() != res.searched.size()) {
            candidatesEqual = false;
            mismatches.push_back(tag + "searched count differs");
        } else {
            for (std::size_t i = 0; i < rows.size(); ++i) {
                const nlohmann::json& r = rows.at(i);
                const dsb::DsbCandidateCost& ours = res.searched[i];
                const bool storedRefused = r.at("refused").get<bool>();
                if (r.at("id").get<std::uint32_t>() != ours.candidateId || storedRefused != (ours.refused != 0)) {
                    candidatesEqual = false;
                    mismatches.push_back(tag + "candidate row " + std::to_string(ours.candidateId) + " differs");
                    continue;
                }
                if (!storedRefused && (r.at("ray").get<double>() != ours.rayComposite ||
                                       r.at("cull").get<double>() != ours.cullTests)) {
                    scoresEqual = false;
                    mismatches.push_back(tag + "scores of candidate " + std::to_string(ours.candidateId) + " differ");
                }
            }
        }
        // Idea 37's static SAH tree on the same seed-0 rays (BucketBuilder.cpp: static_ray, static_cull).
        const dsb::FaceScore st = ScoreTimed(flatStatic, geo.tris, w0, scratch, tm, "fidelity_score");
        if (st.rayComposite != v.at("static_ray").get<double>() || st.cullTests != v.at("static_cull").get<double>()) {
            scoresEqual = false;
            mismatches.push_back(tag + "static tree scores differ from bucket.json");
        }
        if (!RebuildTimed(geo.tris, w0, res.winner, arena, seed0Trees[k], err, tm, "fidelity_build")) {
            return Fail(1, tag + "winner rebuild: " + err);
        }
    }

    // ---- measure 1: idea 37's trees as built, scored on fresh C rays at their own normal ----
    nlohmann::json measure1 = nlohmann::json::array();
    for (std::uint32_t k = 0; k < kVariantCount; ++k) {
        if (deadline.expired()) return Fail(1, "deadline passed during measure 1");
        for (const std::uint32_t g : grids1) {
            for (const std::uint32_t c : plan.score) {
                dsb::FaceWorkload wc;
                if (!Workload(geo.bounds, geo.axes.normals[k], g, shells, c, wc, err, tm)) return Fail(1, err);
                const dsb::FaceScore tree = ScoreTimed(seed0Trees[k], geo.tris, wc, scratch, tm, "measure1_score");
                const dsb::FaceScore stat = ScoreTimed(flatStatic, geo.tris, wc, scratch, tm, "measure1_score");
                if (!tree.ok || !stat.ok) return Fail(1, "a tree was refused by the scorer in measure 1");
                measure1.push_back({{"k", k}, {"grid", g}, {"seed", c}, {"tree_ray", tree.rayComposite},
                                    {"static_ray", stat.rayComposite}, {"tree_cull", tree.cullTests},
                                    {"static_cull", stat.cullTests}});
            }
        }
    }

    // ---- measure 2: honest rebuild. Build on A, select among the searched candidates and SAH on B, score on C ----
    std::vector<FlatBVH> chosen(kVariantCount);
    nlohmann::json select = nlohmann::json::array();
    nlohmann::json measure2 = nlohmann::json::array();
    for (std::uint32_t k = 0; k < kVariantCount; ++k) {
        if (deadline.expired()) return Fail(1, "deadline passed during measure 2");
        dsb::FaceWorkload wA;
        dsb::FaceWorkload wB;
        if (!Workload(geo.bounds, geo.axes.normals[k], gridM2, shells, plan.build, wA, err, tm)) return Fail(1, err);
        if (!Workload(geo.bounds, geo.axes.normals[k], gridM2, shells, plan.select, wB, err, tm)) return Fail(1, err);
        std::map<std::uint32_t, double> selectCost;
        FlatBVH cand;
        const dsb::CandidateEval eval = [&](std::uint32_t id) {
            dsb::DsbCandidateCost c;
            c.candidateId = id;
            c.refused = 0;
            bool refused = false;
            BuildTimed(geo.tris, wA, id, arena, cand, refused, tm, "measure2_build");
            if (refused) {
                c.refused = 1;
                return c;
            }
            const dsb::FaceScore onA = ScoreTimed(cand, geo.tris, wA, scratch, tm, "measure2_score_A");
            const dsb::FaceScore onB = ScoreTimed(cand, geo.tris, wB, scratch, tm, "measure2_score_B");
            if (!onA.ok || !onB.ok) {
                c.refused = 1;
                return c;
            }
            selectCost[id] = onB.rayComposite;
            c.rayComposite = onA.rayComposite;
            c.cullTests = onA.cullTests;
            return c;
        };
        dsb::FaceSearchResult res;
        if (!dsb::SearchFace(dsb::SearchSpace{}, eval, res, err)) return Fail(1, err);

        bool haveCand = false;
        double bestB = 0.0;
        std::uint32_t bestId = 0;
        std::size_t visited = 0;
        for (const dsb::DsbCandidateCost& c : res.searched) {
            if (c.refused) continue;
            ++visited;
            const double b = selectCost.at(c.candidateId);
            if (!haveCand || b < bestB) {   // ties keep the lower id: res.searched is sorted by id
                haveCand = true;
                bestB = b;
                bestId = c.candidateId;
            }
        }
        if (!haveCand) return Fail(1, "normal " + std::to_string(k) + ": no candidate survived the search");
        const dsb::FaceScore sahB = ScoreTimed(flatStatic, geo.tris, wB, scratch, tm, "measure2_score_B");
        if (!sahB.ok) return Fail(1, "the static tree was refused on B");
        // SAH wins ties: it is chosen when its B cost is at most the best searched candidate's B cost.
        const bool useSah = sahB.rayComposite <= bestB;
        if (useSah) {
            chosen[k] = flatStatic;
        } else if (!RebuildTimed(geo.tris, wA, bestId, arena, chosen[k], err, tm, "measure2_build")) {
            return Fail(1, "normal " + std::to_string(k) + " chosen rebuild: " + err);
        }
        select.push_back({{"k", k}, {"visited", visited},
                          {"chosen_candidate", useSah ? -1 : static_cast<long long>(bestId)},
                          {"chosen_b_ray", useSah ? sahB.rayComposite : bestB},
                          {"sah_b_ray", sahB.rayComposite}});

        for (const std::uint32_t c : plan.score) {
            dsb::FaceWorkload wc;
            if (!Workload(geo.bounds, geo.axes.normals[k], gridM2, shells, c, wc, err, tm)) return Fail(1, err);
            const dsb::FaceScore tree = ScoreTimed(chosen[k], geo.tris, wc, scratch, tm, "measure2_score_final");
            const dsb::FaceScore stat = ScoreTimed(flatStatic, geo.tris, wc, scratch, tm, "measure2_score_final");
            if (!tree.ok || !stat.ok) return Fail(1, "a tree was refused by the scorer in measure 2");
            measure2.push_back({{"k", k}, {"seed", c}, {"tree_ray", tree.rayComposite},
                                {"static_ray", stat.rayComposite}, {"tree_cull", tree.cullTests},
                                {"static_cull", stat.cullTests}});
        }
    }

    // ---- measure 3: the honest trees at offset directions, on C ----
    nlohmann::json measure3 = nlohmann::json::array();
    for (std::uint32_t k = 0; k < kVariantCount; ++k) {
        if (deadline.expired()) return Fail(1, "deadline passed during measure 3");
        for (const std::uint32_t offset : offsets) {
            for (std::uint32_t j = 0; j < azimuths; ++j) {
                const Vector3 dir = x189::OffsetDirection(geo.axes.normals[k], offset * kPi / 180.0,
                                                          2.0 * kPi * j / azimuths);
                for (const std::uint32_t c : plan.score) {
                    dsb::FaceWorkload wd;
                    if (!Workload(geo.bounds, dir, gridM2, shells, c, wd, err, tm)) return Fail(1, err);
                    const dsb::FaceScore tree = ScoreTimed(chosen[k], geo.tris, wd, scratch, tm, "measure3_score");
                    const dsb::FaceScore stat = ScoreTimed(flatStatic, geo.tris, wd, scratch, tm, "measure3_score");
                    if (!tree.ok || !stat.ok) return Fail(1, "a tree was refused by the scorer in measure 3");
                    measure3.push_back({{"k", k}, {"offset_deg", offset}, {"azimuth", j}, {"seed", c},
                                        {"tree_ray", tree.rayComposite}, {"static_ray", stat.rayComposite},
                                        {"tree_cull", tree.cullTests}, {"static_cull", stat.cullTests}});
                }
            }
        }
    }

    // ---- parity: every chosen tree and the static tree against brute force (idea 37's check) ----
    const Clock::time_point tParity = Clock::now();
    pivb::SharedBucket bucket;
    if (!FillBucket(geo, chosen, flatStatic, bucket, err)) return Fail(1, err);
    pivb::BucketParity parity;
    if (!pivb::CheckBucketParity(bucket, gridM2, shells, stride, parity, err)) return Fail(1, err);
    tm.add("parity", tParity);

    // ---- output ----
    nlohmann::json out;
    out["schema"] = kRawSchema;
    out["mesh"] = name;
    out["mesh_sha256"] = meshSha;
    out["triangles"] = geo.tris.size();
    out["seeds"] = {{"build_37", plan.build37}, {"build", plan.build}, {"select", plan.select}, {"score", plan.score}};
    out["shared_rays"] = sharedRays;
    out["disjoint"] = sharedRays == 0;
    out["grid_fidelity"] = gridFid;
    out["grid_measure2"] = gridM2;
    out["shells"] = {shells[0], shells[1], shells[2]};
    out["fidelity"] = {{"candidates_equal", candidatesEqual}, {"scores_equal", scoresEqual},
                       {"mismatches", mismatches}};
    out["measure1"] = measure1;
    out["measure2"] = {{"rows", measure2}, {"select", select}};
    out["measure3"] = measure3;
    out["parity"] = {{"ray_checks", parity.rayChecks}, {"ray_ok", parity.rayOk}, {"ray_hits", parity.rayHits},
                     {"cull_checks", parity.cullChecks}, {"cull_ok", parity.cullOk}, {"full", parity.Full()}};

    // The "write" part is the time to serialise the output (a first dump); the file write itself is in "unaccounted".
    const Clock::time_point tWrite = Clock::now();
    (void)out.dump(1);
    tm.add("write", tWrite);

    nlohmann::json timing = nlohmann::json::object();
    double accounted = 0.0;
    for (const auto& [part, s] : tm.seconds) {
        timing[part] = s;
        accounted += s;
    }
    const double total = Since(deadline.start);
    timing["unaccounted"] = std::max(0.0, total - accounted);
    timing["total"] = total;
    timing["counts"] = {{"builds", tm.builds}, {"score_calls", tm.scoreCalls}, {"rays_scored", tm.raysScored}};
    out["timing_s"] = timing;

    std::error_code ec;
    fs::create_directories(outDir, ec);
    std::ofstream f(outDir / "stage0.json", std::ios::binary | std::ios::trunc);
    if (!f) return Fail(1, "cannot write stage0.json in " + outDir.string());
    f << out.dump(1) << "\n";
    std::printf("nosp_x189_cells: %s written (fidelity %s, shared rays %llu, parity %llu/%llu rays, %.1f s)\n",
                (outDir / "stage0.json").string().c_str(),
                (candidatesEqual && scoresEqual) ? "equal" : "DIFFERS",
                static_cast<unsigned long long>(sharedRays),
                static_cast<unsigned long long>(parity.rayOk), static_cast<unsigned long long>(parity.rayChecks),
                total);
    return 0;
}

} // namespace

int main(int argc, char** argv) {
    try {
        Args a;
        std::string err;
        if (!ParseArgs(argc, argv, a, err)) return Fail(2, err);
        if (a.selfCheck) return SelfCheck();
        return RunStage0(a);
    } catch (const std::invalid_argument& e) {   // a missing flag or a bad number
        return Fail(2, e.what());
    } catch (const std::exception& e) {
        return Fail(1, e.what());
    }
}
