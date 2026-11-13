// nosp_x103_ray_skip - idea 103 (ray tracing that skips the subtrees a camera's rays will miss). One mode, CPU only.
// Plan: .ignore/implementation/plan_occlusion_ray_subtree_skip.md, sections 3 and 4. Idea 100's tool, copied and renamed,
// with its GPU timer removed: the timed work is single-thread tracing on the CPU, so no window, GL context or discrete-GPU
// export is needed. Geometry (topology, groups, removal) is idea 79's sources, compiled by path, never copied. The tree
// and the walk are x103_tinybvh.hpp / .cpp (the only translation unit that includes tinybvh).
//
//   nosp_x103_ray_skip --self-check
//   nosp_x103_ray_skip --mesh OBJ --max-group N --poses CSV --view-rows FILE --rays R --fovy F
//                      --warmup W --repeats R2 --order-seed S --out PREFIX
//                      [--probs NAME=PATH]... [--tau NAME=X]... [--allow-battery]
//
// Arms. full and full_b are two separate BVH8_CPU trees of the full mesh (the A/A control), walked with an all-zero skip
// array. Each --probs NAME=PATH is a skip arm with its own tree: PATH holds a (views x G) float32 file, row k for the k-th
// row of --view-rows, G = the group count of --max-group. A group is removed for a view when its probability is below
// the arm's --tau NAME=X and the group is removable (its triangles are all in closed components, as idea 79's
// MarkGroupRemoval). A tree block is skipped when every triangle under it is removed (MarkDisabled). Rays whose closest hit
// differs from the full arm's are counted (changed_hits; holes, reported only).
//
// Timing. Per view: R x R primary rays through the pose's camera (GenerateRayGrid, the pose's fovy, aspect 1, as idea 79's
// cost grid). Each arm's skip state is built untimed, and the arm is traced once untimed for nodes_visited and changed_hits.
// Then --warmup rounds and --repeats rounds: each round times every arm once, in a std::mt19937 order seeded by
// --order-seed, reshuffled when its first arm would repeat the previous round's last. Each arm owns its own tree. ns_median and ns_min are per PASS: the time of tracing all R x R rays of the view once.
//
// Output PREFIX_trace.csv, columns view,arm,rays,nodes_visited,ns_median,ns_min,changed_hits (one row per view and arm,
// arms in the order full, full_b, then the --probs names). Lines starting with '#' are the header. Exit codes: 0 ok,
// 1 write failure, 2 usage or input error, 3 not on AC power without --allow-battery.

#include "x79_contract.hpp"

#include "x103_tinybvh.hpp"

#include "PowerStatus.hpp"
#include "nosp/camera/OrbitRig.hpp"
#include "nosp/camera/ViewpointMetricProfiler.hpp"
#include "nosp/render/MeshAsset.hpp"
#include "nosp/spatial/DatasetProvenance.hpp"

#include "raylib.h"

#include <algorithm>
#include <chrono>
#include <cmath>
#include <cstddef>
#include <cstdint>
#include <cstdio>
#include <cstdlib>
#include <cstring>
#include <exception>
#include <fstream>
#include <initializer_list>
#include <iterator>
#include <limits>
#include <numeric>
#include <random>
#include <set>
#include <span>
#include <stdexcept>
#include <string>
#include <utility>
#include <vector>

using namespace nosp::x79;
using nosp::x103::kNoPrim;
using nosp::x103::PrimaryRay;
using nosp::x103::WideTree;

namespace {

constexpr const char* kTag = "[x103_ray_skip]";
constexpr std::uint32_t kMinRays = 16;   ///< --rays range, as GenerateRayGrid's clamp
constexpr std::uint32_t kMaxRays = 128;
constexpr std::size_t kReservedArms = 2; ///< full and full_b

// ---- arguments -----------------------------------------------------------------------------------------

struct Args {
    bool selfCheck = false;
    bool allowBattery = false;
    std::set<std::string> given; ///< every value flag that appeared, for the required-argument checks
    std::string meshPath;
    std::string posesPath;
    std::string viewRowsPath;
    std::string outPrefix;
    std::uint32_t maxGroup = 0;
    std::uint32_t rays = 0;     ///< rays per side of the grid, 16..128
    std::uint32_t warmup = 0;
    std::uint32_t repeats = 0;  ///< timed rounds, >= 1
    std::uint32_t orderSeed = 0;
    float fovy = 0.0f;
    std::vector<std::string> probSpecs; ///< NAME=PATH, one per skip arm
    std::vector<std::string> tauSpecs;  ///< NAME=X, one per skip arm
};

void Usage() {
    std::fprintf(stderr,
                 "usage: nosp_x103_ray_skip --self-check\n"
                 "       nosp_x103_ray_skip --mesh OBJ --max-group N --poses CSV --view-rows FILE --rays R --fovy F\n"
                 "                        --warmup W --repeats R2 --order-seed S --out PREFIX\n"
                 "                        [--probs NAME=PATH]... [--tau NAME=X]... [--allow-battery]\n"
                 "exit codes: 0 ok, 1 write failure, 2 usage or input error, 3 not on AC power without --allow-battery\n");
}

bool Bad(const std::string& flag, const char* what) {
    std::fprintf(stderr, "%s %s needs %s\n", kTag, flag.c_str(), what);
    return false;
}

bool ParseU32(const std::string& s, std::uint32_t& out) {
    if (s.empty() || s[0] == '-' || s[0] == '+') return false;
    char* end = nullptr;
    const unsigned long long v = std::strtoull(s.c_str(), &end, 10);
    if (end == s.c_str() || *end != '\0' || v > std::numeric_limits<std::uint32_t>::max()) return false;
    out = static_cast<std::uint32_t>(v);
    return true;
}

bool ParseFloat(const std::string& s, float& out) {
    char* end = nullptr;
    const float v = std::strtof(s.c_str(), &end);
    if (end == s.c_str() || *end != '\0' || !std::isfinite(v)) return false;
    out = v;
    return true;
}

std::string Trim(const std::string& s) {
    const std::size_t b = s.find_first_not_of(" \t\r\n");
    if (b == std::string::npos) return {};
    const std::size_t e = s.find_last_not_of(" \t\r\n");
    return s.substr(b, e - b + 1);
}

bool SetArg(const std::string& flag, const std::string& v, Args& a) {
    if (flag == "--mesh") { a.meshPath = v; return true; }
    if (flag == "--poses") { a.posesPath = v; return true; }
    if (flag == "--view-rows") { a.viewRowsPath = v; return true; }
    if (flag == "--out") { a.outPrefix = v; return true; }
    if (flag == "--probs") { a.probSpecs.push_back(v); return true; }
    if (flag == "--tau") { a.tauSpecs.push_back(v); return true; }
    if (flag == "--fovy") {
        float f = 0.0f;
        if (!ParseFloat(v, f) || !(f > 0.0f)) return Bad(flag, "a finite value > 0");
        a.fovy = f;
        return true;
    }

    std::uint32_t u = 0;
    if (!ParseU32(v, u)) return Bad(flag, "a non-negative integer");
    if (flag == "--warmup") { a.warmup = u; return true; }
    if (flag == "--order-seed") { a.orderSeed = u; return true; }
    if (u == 0) return Bad(flag, "an integer > 0");
    if (flag == "--max-group") a.maxGroup = u;
    else if (flag == "--repeats") a.repeats = u;
    else if (flag == "--rays") {
        if (u < kMinRays || u > kMaxRays) return Bad(flag, "an integer in 16..128");
        a.rays = u;
    }
    else return Bad(flag, "a known flag");
    return true;
}

bool ParseArgs(int argc, char** argv, Args& a) {
    static const char* const kValueFlags[] = {
        "--mesh", "--max-group", "--poses", "--view-rows", "--out", "--rays", "--fovy", "--warmup", "--repeats",
        "--order-seed", "--probs", "--tau"};
    for (int i = 1; i < argc; ++i) {
        const std::string arg = argv[i];
        if (arg == "--help" || arg == "-h") return false;
        if (arg == "--self-check") { a.selfCheck = true; continue; }
        if (arg == "--allow-battery") { a.allowBattery = true; continue; }
        const bool known = std::any_of(std::begin(kValueFlags), std::end(kValueFlags),
                                       [&arg](const char* f) { return arg == f; });
        if (!known) {
            std::fprintf(stderr, "%s unknown argument: %s\n", kTag, arg.c_str());
            return false;
        }
        if (i + 1 >= argc) {
            std::fprintf(stderr, "%s %s needs a value\n", kTag, arg.c_str());
            return false;
        }
        const std::string v = argv[++i];
        a.given.insert(arg);
        if (!SetArg(arg, v, a)) return false;
    }
    return true;
}

bool Need(const Args& a, const char* flag) {
    if (a.given.count(flag) != 0) return true;
    std::fprintf(stderr, "%s %s is required\n", kTag, flag);
    return false;
}

bool ValidateArgs(const Args& a) {
    if (a.selfCheck) return true;
    bool ok = true;
    for (const char* f : {"--mesh", "--max-group", "--poses", "--view-rows", "--out", "--rays", "--fovy", "--warmup",
                          "--repeats", "--order-seed"}) {
        ok = Need(a, f) && ok;
    }
    return ok;
}

// NAME is [A-Za-z0-9_.-]+ and not one of the two reserved arms (full, full_b).
bool NameIsValid(const std::string& name) {
    return !name.empty() && name != "full" && name != "full_b" &&
           std::all_of(name.begin(), name.end(), [](char c) {
               return (c >= 'a' && c <= 'z') || (c >= 'A' && c <= 'Z') || (c >= '0' && c <= '9') || c == '_' ||
                      c == '-' || c == '.';
           });
}

/// NAME=REST, with NAME as in NameIsValid. False when there is no '=' or the name is not valid.
bool SplitNamed(const std::string& text, std::string& name, std::string& rest) {
    const std::size_t eq = text.find('=');
    if (eq == std::string::npos || !NameIsValid(text.substr(0, eq))) return false;
    name = text.substr(0, eq);
    rest = text.substr(eq + 1);
    return true;
}

struct ProbSpec {
    std::string name;
    std::string path;
};

bool ParseProbSpec(const std::string& text, ProbSpec& spec, std::string& err) {
    std::string rest;
    if (!SplitNamed(text, spec.name, rest) || rest.empty()) {
        err = "--probs needs NAME=PATH (NAME: [A-Za-z0-9_.-]+, not full or full_b): " + text;
        return false;
    }
    spec.path = rest;
    return true;
}

/// NAME=X with X a probability threshold in [0, 1].
bool ParseTauSpec(const std::string& text, std::string& name, float& tau, std::string& err) {
    std::string rest;
    float v = 0.0f;
    if (!SplitNamed(text, name, rest) || !ParseFloat(rest, v) || v < 0.0f || v > 1.0f) {
        err = "--tau needs NAME=X with X in [0, 1] (NAME: [A-Za-z0-9_.-]+, not full or full_b): " + text;
        return false;
    }
    tau = v;
    return true;
}

// ---- files ---------------------------------------------------------------------------------------------

/// Reads a (views x G) float32 file from its bytes: \p expected values, each finite and in [0, 1] (a keep probability).
bool ParseProbBytes(const std::string& bytes, std::size_t expected, std::vector<float>& out, std::string& err) {
    if (bytes.size() != expected * sizeof(float)) {
        err = "probability file has " + std::to_string(bytes.size()) + " bytes, expected " +
              std::to_string(expected * sizeof(float));
        return false;
    }
    out.resize(expected);
    if (expected > 0) std::memcpy(out.data(), bytes.data(), bytes.size());
    for (std::size_t i = 0; i < expected; ++i) {
        if (!(out[i] >= 0.0f && out[i] <= 1.0f)) {
            err = "probability " + std::to_string(i) + " is not a finite value in [0, 1]";
            return false;
        }
    }
    return true;
}

bool ReadProbFile(const std::string& path, std::size_t expected, std::vector<float>& out, std::string& err) {
    std::ifstream in(path, std::ios::binary);
    if (!in) {
        err = "cannot open probabilities " + path;
        return false;
    }
    const std::string bytes((std::istreambuf_iterator<char>(in)), std::istreambuf_iterator<char>());
    if (!ParseProbBytes(bytes, expected, out, err)) {
        err = "probabilities " + path + ": " + err;
        return false;
    }
    return true;
}

bool ReadViewRows(const std::string& path, std::size_t poseCount, std::vector<std::uint32_t>& rows, std::string& err) {
    std::ifstream in(path);
    if (!in) {
        err = "cannot open view rows " + path;
        return false;
    }
    std::string line;
    while (std::getline(in, line)) {
        const std::string t = Trim(line);
        if (t.empty()) continue;
        std::uint32_t row = 0;
        if (!ParseU32(t, row)) {
            err = "bad view row '" + t + "' in " + path;
            return false;
        }
        if (row >= poseCount) {
            err = "view row " + t + " is outside the " + std::to_string(poseCount) + " poses";
            return false;
        }
        rows.push_back(row);
    }
    if (rows.empty()) {
        err = "no view rows in " + path;
        return false;
    }
    return true;
}

bool WriteText(const std::string& path, const std::string& text) {
    std::FILE* f = std::fopen(path.c_str(), "wb");
    if (f == nullptr) {
        std::fprintf(stderr, "%s cannot write %s\n", kTag, path.c_str());
        return false;
    }
    const bool wrote = std::fwrite(text.data(), 1, text.size(), f) == text.size();
    const bool closed = std::fclose(f) == 0;
    if (!(wrote && closed)) {
        std::fprintf(stderr, "%s failed writing %s\n", kTag, path.c_str());
        return false;
    }
    return true;
}

bool LoadMesh(const std::string& path, nosp::render::MeshLoadResult& out) {
    out = nosp::render::LoadObjMesh(path);
    if (!out.ok || out.mesh.Empty()) {
        std::fprintf(stderr, "%s mesh has no usable triangles: %s\n", kTag, path.c_str());
        return false;
    }
    return true;
}

/// Nine floats per triangle (v0, v1, v2, each x, y, z), in triangle order: the input of WideTree::Build.
void ToXyz(std::span<const Triangle> tris, std::vector<float>& xyz) {
    xyz.clear();
    xyz.reserve(tris.size() * 9);
    for (const Triangle& t : tris) {
        for (const Vector3 p : { t.v0, t.v1, t.v2 }) {
            xyz.push_back(p.x);
            xyz.push_back(p.y);
            xyz.push_back(p.z);
        }
    }
}

// ---- order and statistics ------------------------------------------------------------------------------

/// Fills \p order with 0..n-1 in a random order (Fisher-Yates).
void ShuffleIndices(std::mt19937& rng, std::vector<std::size_t>& order) {
    std::iota(order.begin(), order.end(), std::size_t{ 0 });
    for (std::size_t i = order.size(); i > 1; --i) std::swap(order[i - 1], order[rng() % i]);
}

/// Median and minimum of the samples, in the samples' unit. Allocates, so it runs outside the timed rounds.
void MedianMin(const std::vector<std::uint64_t>& samples, double& median, double& minimum) {
    median = 0.0;
    minimum = 0.0;
    if (samples.empty()) return;
    std::vector<std::uint64_t> sorted = samples;
    std::sort(sorted.begin(), sorted.end());
    const std::size_t n = sorted.size();
    median = (n % 2 == 1) ? static_cast<double>(sorted[n / 2])
                          : (static_cast<double>(sorted[n / 2 - 1]) + static_cast<double>(sorted[n / 2])) / 2.0;
    minimum = static_cast<double>(sorted.front());
}

/// Raylib ray to the tree's plain ray. Only the origin and direction are copied.
PrimaryRay ToPrimary(const Ray& r) {
    PrimaryRay p;
    p.ox = r.position.x;
    p.oy = r.position.y;
    p.oz = r.position.z;
    p.dx = r.direction.x;
    p.dy = r.direction.y;
    p.dz = r.direction.z;
    return p;
}

// ---- the run -------------------------------------------------------------------------------------------

/// A skip arm before its tree is built: its probabilities (views x G) and its threshold.
struct SkipArm {
    std::string name;
    std::vector<float> probs;
    float tau = 0.0f;
    bool hasTau = false;
};

/// One arm with its own tree and skip array. Index 0 is full, 1 is full_b, then the skip arms in --probs order.
struct ArmUnit {
    std::string name;
    WideTree tree;
    std::vector<std::uint8_t> blockOff; ///< one byte per tree block, 1 = skipped; all zero for full and full_b
};

struct TraceRow {
    std::uint32_t view = 0;
    std::string arm;
    std::size_t rays = 0;
    std::uint64_t nodesVisited = 0;
    double median = 0.0; ///< ns per pass (all rays of the view once)
    double minimum = 0.0;
    std::uint64_t changedHits = 0;
    std::uint64_t removedTris = 0; ///< triangles the arm removes on this view (0 for full and full_b)
    std::uint64_t blocksOff = 0;   ///< tree blocks the arm skips on this view
    std::uint64_t hits = 0;        ///< rays with a closest hit in the arm's untimed trace
};

int Run(const Args& a, std::span<const Triangle> tris) {
    const std::size_t triCount = tris.size();
    const Topology topo = AnalyseTopology(tris);
    const Groups groups = BuildGroups(tris, topo, a.maxGroup);
    const std::size_t groupCount = groups.desc.size();

    std::string err;
    std::vector<nosp::camera::OrbitPose> poses;
    if (!nosp::spatial::ReadPosesCsv(a.posesPath, poses, err) || poses.empty()) {
        std::fprintf(stderr, "%s cannot read poses %s: %s\n", kTag, a.posesPath.c_str(), err.c_str());
        return 2;
    }
    std::vector<std::uint32_t> rows;
    if (!ReadViewRows(a.viewRowsPath, poses.size(), rows, err)) {
        std::fprintf(stderr, "%s %s\n", kTag, err.c_str());
        return 2;
    }
    // The draw camera is the pose's own camera; --fovy must name the same field of view.
    for (const std::uint32_t row : rows) {
        if (std::fabs(poses[row].camera.fovy - a.fovy) > 1.0e-3f * a.fovy) {
            std::fprintf(stderr, "%s --fovy %.6g differs from the pose %u camera fovy %.6g\n", kTag,
                         static_cast<double>(a.fovy), row, static_cast<double>(poses[row].camera.fovy));
            return 2;
        }
    }

    // The skip arms: one --probs per arm, one --tau per arm, same NAME.
    std::vector<SkipArm> skips;
    for (const std::string& text : a.probSpecs) {
        ProbSpec spec;
        if (!ParseProbSpec(text, spec, err)) {
            std::fprintf(stderr, "%s %s\n", kTag, err.c_str());
            return 2;
        }
        for (const SkipArm& other : skips) {
            if (other.name == spec.name) {
                std::fprintf(stderr, "%s duplicate --probs name %s\n", kTag, spec.name.c_str());
                return 2;
            }
        }
        SkipArm arm;
        arm.name = spec.name;
        if (!ReadProbFile(spec.path, rows.size() * groupCount, arm.probs, err)) {
            std::fprintf(stderr, "%s %s\n", kTag, err.c_str());
            return 2;
        }
        skips.push_back(std::move(arm));
    }
    for (const std::string& text : a.tauSpecs) {
        std::string name;
        float tau = 0.0f;
        if (!ParseTauSpec(text, name, tau, err)) {
            std::fprintf(stderr, "%s %s\n", kTag, err.c_str());
            return 2;
        }
        const auto arm = std::find_if(skips.begin(), skips.end(), [&name](const SkipArm& s) { return s.name == name; });
        if (arm == skips.end()) {
            std::fprintf(stderr, "%s --tau %s has no --probs %s\n", kTag, name.c_str(), name.c_str());
            return 2;
        }
        if (arm->hasTau) {
            std::fprintf(stderr, "%s duplicate --tau name %s\n", kTag, name.c_str());
            return 2;
        }
        arm->tau = tau;
        arm->hasTau = true;
    }
    for (const SkipArm& s : skips) {
        if (!s.hasTau) {
            std::fprintf(stderr, "%s --probs %s needs --tau %s=X\n", kTag, s.name.c_str(), s.name.c_str());
            return 2;
        }
    }

    // Power: a laptop on battery throttles about 3x, so the timing refuses to run unless --allow-battery.
    const int powerStart = nosp::tools::AcLineStatus();
    if (powerStart != 1 && !a.allowBattery) {
        std::fprintf(stderr, "%s power: %s -- refusing to time (about 3x throttling); plug in or pass --allow-battery\n",
                     kTag, powerStart == 0 ? "on battery" : "unknown");
        return 3;
    }

    std::vector<float> xyz;
    ToXyz(tris, xyz);
    // A throwaway tree built first and kept to the end (main session): the first quick run's full arm, the first tree
    // built, timed 7 % slower than its identical copy full_b, so no timed tree is the allocator's first.
    nosp::x103::WideTree warmupTree;
    warmupTree.Build(xyz);
    std::vector<ArmUnit> units;
    units.reserve(kReservedArms + skips.size());
    for (const char* name : { "full", "full_b" }) {
        ArmUnit u;
        u.name = name;
        u.tree.Build(xyz);
        u.blockOff.assign(u.tree.BlockCount(), std::uint8_t{ 0 });
        units.push_back(std::move(u));
    }
    for (const SkipArm& s : skips) {
        ArmUnit u;
        u.name = s.name;
        u.tree.Build(xyz);
        u.blockOff.assign(u.tree.BlockCount(), std::uint8_t{ 0 });
        units.push_back(std::move(u));
    }
    const std::size_t armCount = units.size();
    std::fprintf(stderr, "%s %zu triangles, %zu groups, %zu views, %zu arms (%zu skip), %zu blocks in full\n", kTag,
                 triCount, groupCount, rows.size(), armCount, skips.size(), units[0].tree.BlockCount());

    // Scratch, all reserved or sized here: nothing below allocates inside a timed round.
    const std::size_t rayCount = static_cast<std::size_t>(a.rays) * a.rays;
    std::vector<Ray> rayGrid;
    rayGrid.reserve(rayCount);
    std::vector<PrimaryRay> primRays;
    primRays.reserve(rayCount);
    std::vector<float> tOut(rayCount, 0.0f);
    std::vector<std::uint32_t> refPrim(rayCount, kNoPrim);
    std::vector<std::uint32_t> armPrim(rayCount, kNoPrim);
    std::vector<std::uint32_t> timedPrim(rayCount, kNoPrim);
    std::vector<std::uint8_t> removeTri(triCount, std::uint8_t{ 0 });
    std::vector<std::uint8_t> removeGroup(groupCount, std::uint8_t{ 0 });
    std::vector<std::vector<std::uint64_t>> samples(armCount);
    for (auto& s : samples) s.reserve(a.repeats);
    std::vector<std::uint64_t> visited(armCount, 0);
    std::vector<std::uint64_t> changed(armCount, 0);
    std::vector<std::uint64_t> removedTris(armCount, 0);
    std::vector<std::uint64_t> blocksOff(armCount, 0);
    std::vector<std::uint64_t> hitCount(armCount, 0);
    std::vector<float> refT(rayCount, 0.0f);
    std::vector<std::uint32_t> refIntersect(rayCount, kNoPrim);
    std::uint64_t walkMismatches = 0; // custom walk vs tinybvh's Intersect on the full tree, over every view
    std::vector<std::size_t> order(armCount);
    std::vector<TraceRow> traceRows;
    traceRows.reserve(rows.size() * armCount);

    std::mt19937 orderRng(a.orderSeed);
    std::uint64_t sink = 0; // the timed passes' visit counts, kept so the walk is observable
    const auto clock0 = std::chrono::steady_clock::now();

    for (std::size_t r = 0; r < rows.size(); ++r) {
        const std::uint32_t row = rows[r];
        const Camera3D& camera = poses[row].camera;
        nosp::camera::ViewpointMetricProfiler::GenerateRayGrid(camera, a.rays, 1.0f, rayGrid, 0u);
        if (rayGrid.size() != rayCount) {
            std::fprintf(stderr, "%s the ray grid of view %u is invalid\n", kTag, row);
            return 2;
        }
        primRays.clear();
        for (const Ray& ray : rayGrid) primRays.push_back(ToPrimary(ray));

        // Untimed: each arm's skip state for this view, then one untimed trace per arm. The full arm is the reference.
        for (std::size_t k = 0; k < armCount; ++k) {
            ArmUnit& u = units[k];
            if (k >= kReservedArms) {
                const SkipArm& s = skips[k - kReservedArms];
                const float* probRow = s.probs.data() + r * groupCount;
                for (std::size_t g = 0; g < groupCount; ++g) {
                    removeGroup[g] = static_cast<std::uint8_t>(probRow[g] < s.tau ? 1 : 0);
                }
                MarkGroupRemoval(groups, removeGroup, removeTri);
                u.tree.MarkDisabled(removeTri, u.blockOff);
                removedTris[k] = static_cast<std::uint64_t>(std::count(removeTri.begin(), removeTri.end(), std::uint8_t{ 1 }));
                blocksOff[k] = static_cast<std::uint64_t>(std::count(u.blockOff.begin(), u.blockOff.end(), std::uint8_t{ 1 }));
            }
            const std::span<std::uint32_t> out = k == 0 ? std::span<std::uint32_t>(refPrim)
                                                        : std::span<std::uint32_t>(armPrim);
            visited[k] = u.tree.Pass(primRays, u.blockOff, tOut, out);
            hitCount[k] = static_cast<std::uint64_t>(std::count_if(out.begin(), out.end(),
                                                                   [](std::uint32_t p) { return p != kNoPrim; }));
            if (k == 0) {
                // Parity (audit S2): the custom walk's hit distances against tinybvh's own Intersect on the full tree.
                u.tree.ReferencePass(primRays, refT, refIntersect);
                for (std::size_t i = 0; i < rayCount; ++i) {
                    const bool a1 = refIntersect[i] != kNoPrim, a2 = out[i] != kNoPrim;
                    if (a1 != a2 || (a1 && std::fabs(refT[i] - tOut[i]) > 1e-4f * std::max(1.0f, refT[i]))) ++walkMismatches;
                }
            }
            if (k == 0) {
                changed[k] = 0;
            } else {
                std::uint64_t diff = 0;
                for (std::size_t i = 0; i < rayCount; ++i) diff += armPrim[i] != refPrim[i] ? 1u : 0u;
                changed[k] = diff;
            }
        }

        // Timed rounds: every arm once per round, in a shuffled order. Warmup rounds are not kept.
        for (auto& s : samples) s.clear();
        const std::uint32_t rounds = a.warmup + a.repeats;
        for (std::uint32_t rd = 0; rd < rounds; ++rd) {
            // Idea 80's rule across rounds (pre-run audit S2): no arm runs twice in a row.
            const std::size_t previousLast = rd > 0 ? order.back() : order.size();
            do {
                ShuffleIndices(orderRng, order);
            } while (order.size() > 1 && order.front() == previousLast);
            for (const std::size_t k : order) {
                ArmUnit& u = units[k];
                const auto t0 = std::chrono::steady_clock::now();
                sink += u.tree.Pass(primRays, u.blockOff, tOut, timedPrim);
                const auto t1 = std::chrono::steady_clock::now();
                if (rd >= a.warmup) {
                    samples[k].push_back(
                        static_cast<std::uint64_t>(std::chrono::duration_cast<std::chrono::nanoseconds>(t1 - t0).count()));
                }
            }
        }

        for (std::size_t k = 0; k < armCount; ++k) {
            TraceRow t;
            t.view = row;
            t.arm = units[k].name;
            t.rays = rayCount;
            t.nodesVisited = visited[k];
            t.changedHits = changed[k];
            t.removedTris = removedTris[k];
            t.blocksOff = blocksOff[k];
            t.hits = hitCount[k];
            MedianMin(samples[k], t.median, t.minimum);
            traceRows.push_back(std::move(t));
        }
    }

    const double seconds = std::chrono::duration<double>(std::chrono::steady_clock::now() - clock0).count();
    const int powerEnd = nosp::tools::AcLineStatus();
    if (powerEnd != 1 && !a.allowBattery) {
        std::fprintf(stderr, "%s power ended %s; the timings are not reported\n", kTag,
                     powerEnd == 0 ? "on battery" : "unknown");
        return 3;
    }

    std::string csv = "# nosp_x103_ray_skip v1\n";
    char buf[512];
    std::snprintf(buf, sizeof buf, "# power_start=%d power_end=%d allow_battery=%d\n", powerStart, powerEnd,
                  a.allowBattery ? 1 : 0);
    csv += buf;
    std::snprintf(buf, sizeof buf, "# order_seed=%u warmup=%u repeats=%u rays_per_side=%u fovy=%.9g\n", a.orderSeed,
                  a.warmup, a.repeats, a.rays, static_cast<double>(a.fovy));
    csv += buf;
    std::snprintf(buf, sizeof buf, "# triangles=%zu groups=%zu views=%zu arms=%zu max_group=%u seconds=%.3f\n",
                  triCount, groupCount, rows.size(), armCount, a.maxGroup, seconds);
    csv += buf;
    std::snprintf(buf, sizeof buf, "# walk_mismatches=%llu\n", static_cast<unsigned long long>(walkMismatches));
    csv += buf;
    csv += "view,arm,rays,nodes_visited,ns_median,ns_min,changed_hits,removed_tris,blocks_off,hits\n";
    for (const TraceRow& t : traceRows) {
        std::snprintf(buf, sizeof buf, "%u,%s,%zu,%llu,%.3f,%.3f,%llu,%llu,%llu,%llu\n", t.view, t.arm.c_str(), t.rays,
                      static_cast<unsigned long long>(t.nodesVisited), t.median, t.minimum,
                      static_cast<unsigned long long>(t.changedHits), static_cast<unsigned long long>(t.removedTris),
                      static_cast<unsigned long long>(t.blocksOff), static_cast<unsigned long long>(t.hits));
        csv += buf;
    }
    if (!WriteText(a.outPrefix + "_trace.csv", csv)) return 1;
    std::fprintf(stderr, "%s done: %zu views, %zu arms, %zu rows, %.3f s, sink %llu\n", kTag, rows.size(), armCount,
                 traceRows.size(), seconds, static_cast<unsigned long long>(sink));
    return 0;
}

// ---- self-check (no file, no window) -------------------------------------------------------------------

/// Closest hit by brute force over the kept triangles of \p xyz (nine floats each); the oracle of the self-check.
std::uint32_t BruteClosest(std::span<const float> xyz, std::span<const std::uint8_t> removeTri, const PrimaryRay& r) {
    float best = 1.0e30f;
    std::uint32_t prim = kNoPrim;
    const std::size_t n = xyz.size() / 9;
    for (std::size_t t = 0; t < n; ++t) {
        if (!removeTri.empty() && removeTri[t] != 0) continue;
        const float* p = xyz.data() + 9 * t;
        const float e1[3] = { p[3] - p[0], p[4] - p[1], p[5] - p[2] };
        const float e2[3] = { p[6] - p[0], p[7] - p[1], p[8] - p[2] };
        const float d[3] = { r.dx, r.dy, r.dz };
        const float h[3] = { d[1] * e2[2] - d[2] * e2[1], d[2] * e2[0] - d[0] * e2[2], d[0] * e2[1] - d[1] * e2[0] };
        const float det = e1[0] * h[0] + e1[1] * h[1] + e1[2] * h[2];
        if (det == 0.0f) continue;
        const float f = 1.0f / det;
        const float s[3] = { r.ox - p[0], r.oy - p[1], r.oz - p[2] };
        const float u = f * (s[0] * h[0] + s[1] * h[1] + s[2] * h[2]);
        if (!(u >= 0.0f && u <= 1.0f)) continue;
        const float q[3] = { s[1] * e1[2] - s[2] * e1[1], s[2] * e1[0] - s[0] * e1[2], s[0] * e1[1] - s[1] * e1[0] };
        const float v = f * (d[0] * q[0] + d[1] * q[1] + d[2] * q[2]);
        if (!(v >= 0.0f && u + v <= 1.0f)) continue;
        const float tt = f * (e2[0] * q[0] + e2[1] * q[1] + e2[2] * q[2]);
        if (tt > 0.0f && tt < best) {
            best = tt;
            prim = static_cast<std::uint32_t>(t);
        }
    }
    return prim;
}

int RunToolSelfCheck() {
    int failures = 0;
    const auto expect = [&failures](bool ok, const char* what) {
        if (ok) return;
        ++failures;
        std::fprintf(stderr, "%s self-check FAILED: %s\n", kTag, what);
    };

    // The --probs and --tau parsers: accepted forms, and the rejected ones.
    ProbSpec ps;
    std::string err;
    expect(ParseProbSpec("p1=C:/tmp/p.bin", ps, err) && ps.name == "p1" && ps.path == "C:/tmp/p.bin",
           "NAME=PATH keeps a drive-letter path");
    expect(!ParseProbSpec("=x", ps, err), "an empty probs name is rejected");
    expect(!ParseProbSpec("full=x", ps, err), "the reserved name full is rejected for probs");
    expect(!ParseProbSpec("full_b=x", ps, err), "the reserved name full_b is rejected for probs");
    expect(!ParseProbSpec("p=", ps, err), "probs without a path is rejected");
    expect(!ParseProbSpec("noequals", ps, err), "probs without = is rejected");
    expect(!ParseProbSpec("bad name=x", ps, err), "a probs name with a space is rejected");

    std::string tauName;
    float tau = -1.0f;
    expect(ParseTauSpec("p1=0.5", tauName, tau, err) && tauName == "p1" && tau == 0.5f, "NAME=0.5 is parsed");
    expect(ParseTauSpec("p1=0", tauName, tau, err) && tau == 0.0f, "NAME=0 is accepted");
    expect(ParseTauSpec("p1=1", tauName, tau, err) && tau == 1.0f, "NAME=1 is accepted");
    expect(!ParseTauSpec("p1=1.5", tauName, tau, err), "a tau above 1 is rejected");
    expect(!ParseTauSpec("p1=-0.1", tauName, tau, err), "a negative tau is rejected");
    expect(!ParseTauSpec("p1=abc", tauName, tau, err), "a tau that is not a number is rejected");
    expect(!ParseTauSpec("p1", tauName, tau, err), "a tau without = is rejected");
    expect(!ParseTauSpec("full=0.5", tauName, tau, err), "the reserved name full is rejected for tau");

    // Probability files: two floats, little-endian, row-major.
    const float good[2] = { 0.25f, 1.0f };
    std::string bytes(sizeof good, '\0');
    std::memcpy(bytes.data(), good, sizeof good);
    std::vector<float> probs;
    expect(ParseProbBytes(bytes, 2, probs, err) && probs.size() == 2 && probs[0] == 0.25f && probs[1] == 1.0f,
           "two float32 probabilities are read in order");
    expect(!ParseProbBytes(bytes, 3, probs, err), "a probability file with the wrong size is rejected");
    const float tooBig[2] = { 0.25f, 1.5f };
    std::memcpy(bytes.data(), tooBig, sizeof tooBig);
    expect(!ParseProbBytes(bytes, 2, probs, err), "a probability above 1 is rejected");
    const float notFinite[2] = { 0.25f, std::numeric_limits<float>::quiet_NaN() };
    std::memcpy(bytes.data(), notFinite, sizeof notFinite);
    expect(!ParseProbBytes(bytes, 2, probs, err), "a NaN probability is rejected");

    // Median and minimum.
    double median = 0.0;
    double minimum = 0.0;
    MedianMin({ 5, 1, 3 }, median, minimum);
    expect(median == 3.0 && minimum == 1.0, "odd sample count: median 3, minimum 1");
    MedianMin({ 4, 2 }, median, minimum);
    expect(median == 3.0 && minimum == 2.0, "even sample count: median 3, minimum 2");
    MedianMin({}, median, minimum);
    expect(median == 0.0 && minimum == 0.0, "no samples: 0 and 0");

    // The shuffle is a permutation every time.
    std::mt19937 rng(20261113u);
    bool permutations = true;
    for (int round = 0; round < 100; ++round) {
        std::vector<std::size_t> order(7);
        ShuffleIndices(rng, order);
        std::vector<std::size_t> sorted = order;
        std::sort(sorted.begin(), sorted.end());
        for (std::size_t i = 0; i < sorted.size(); ++i) permutations = permutations && sorted[i] == i;
    }
    expect(permutations, "every shuffle is a permutation");

    // The walk against brute force on a bumpy 16 x 16 grid (512 triangles), with random rays.
    constexpr int kGrid = 16;
    std::vector<float> xyz;
    xyz.reserve(static_cast<std::size_t>(kGrid) * kGrid * 18);
    const auto corner = [](int i, int j, float* out) {
        const float x = -1.0f + 2.0f * static_cast<float>(i) / kGrid;
        const float y = -1.0f + 2.0f * static_cast<float>(j) / kGrid;
        out[0] = x;
        out[1] = y;
        out[2] = 0.05f * std::sin(3.0f * x) * std::cos(2.0f * y);
    };
    for (int i = 0; i < kGrid; ++i) {
        for (int j = 0; j < kGrid; ++j) {
            float p00[3], p10[3], p01[3], p11[3];
            corner(i, j, p00);
            corner(i + 1, j, p10);
            corner(i, j + 1, p01);
            corner(i + 1, j + 1, p11);
            for (const float* v : { p00, p10, p11, p00, p11, p01 }) {
                xyz.push_back(v[0]);
                xyz.push_back(v[1]);
                xyz.push_back(v[2]);
            }
        }
    }
    const std::size_t triCount = xyz.size() / 9;
    std::vector<std::uint8_t> noRemoval(triCount, std::uint8_t{ 0 });

    std::uint32_t state = 20261113u;
    const auto unit = [&state]() {
        state = state * 1664525u + 1013904223u;
        return static_cast<float>(state >> 8) / 16777216.0f;
    };
    std::vector<PrimaryRay> rays;
    for (int i = 0; i < 400; ++i) {
        PrimaryRay r;
        r.ox = (2.0f * unit() - 1.0f) * 1.5f;
        r.oy = (2.0f * unit() - 1.0f) * 1.5f;
        r.oz = 2.0f + unit();
        const float tx = (2.0f * unit() - 1.0f) * 1.2f;
        const float ty = (2.0f * unit() - 1.0f) * 1.2f;
        r.dx = tx - r.ox;
        r.dy = ty - r.oy;
        r.dz = 0.0f - r.oz;
        rays.push_back(r);
    }

    WideTree tree;
    tree.Build(xyz);
    std::vector<std::uint8_t> off(tree.BlockCount(), std::uint8_t{ 0 });
    std::vector<float> tOut(rays.size());
    std::vector<std::uint32_t> prim(rays.size());

    tree.MarkDisabled(noRemoval, off);
    expect(off[0] == 0, "nothing removed: the root is not skipped");
    static_cast<void>(tree.Pass(rays, off, tOut, prim));
    std::size_t mismatches = 0;
    std::size_t hits = 0;
    for (std::size_t i = 0; i < rays.size(); ++i) {
        const std::uint32_t want = BruteClosest(xyz, {}, rays[i]);
        mismatches += prim[i] != want ? 1u : 0u;
        hits += want != kNoPrim ? 1u : 0u;
    }
    expect(mismatches == 0, "the walk with nothing skipped matches brute force on every ray");
    expect(hits > 50, "the random rays hit the grid (the parity test has hits)");

    // Skip the triangles with centroid x < 0: no hit may be one of them, and the rest match brute force on that subset.
    std::vector<std::uint8_t> left(triCount, std::uint8_t{ 0 });
    for (std::size_t t = 0; t < triCount; ++t) {
        const float cx = (xyz[9 * t] + xyz[9 * t + 3] + xyz[9 * t + 6]) / 3.0f;
        left[t] = static_cast<std::uint8_t>(cx < 0.0f ? 1 : 0);
    }
    tree.MarkDisabled(left, off);
    expect(off[0] == 0, "half removed: the root is not skipped");
    static_cast<void>(tree.Pass(rays, off, tOut, prim));
    mismatches = 0;
    std::size_t removedHits = 0;
    for (std::size_t i = 0; i < rays.size(); ++i) {
        const std::uint32_t want = BruteClosest(xyz, left, rays[i]);
        mismatches += prim[i] != want ? 1u : 0u;
        removedHits += (prim[i] != kNoPrim && left[prim[i]] != 0) ? 1u : 0u;
    }
    expect(removedHits == 0, "a skipped triangle is never reported as a hit");
    expect(mismatches == 0, "the walk with half skipped matches brute force on the kept triangles");

    // Everything removed: the root is skipped, and every ray misses without visiting a block.
    const std::vector<std::uint8_t> all(triCount, std::uint8_t{ 1 });
    tree.MarkDisabled(all, off);
    expect(off[0] == 1, "all removed: the root is skipped");
    const std::uint64_t visited = tree.Pass(rays, off, tOut, prim);
    bool allMiss = true;
    for (std::size_t i = 0; i < rays.size(); ++i) allMiss = allMiss && prim[i] == kNoPrim;
    expect(allMiss && visited == 0, "all removed: every ray misses and no block is visited");

    // A wrong-size skip array is refused, not walked.
    bool refused = false;
    try {
        std::vector<std::uint8_t> shortOff(off.size() - 1, std::uint8_t{ 0 });
        static_cast<void>(tree.Pass(rays, shortOff, tOut, prim));
    } catch (const std::runtime_error&) {
        refused = true;
    }
    expect(refused, "a skip array of the wrong size is refused");

    if (failures == 0) std::fprintf(stderr, "%s self-check ok\n", kTag);
    return failures == 0 ? 0 : 2;
}

} // namespace

int main(int argc, char** argv) {
    Args args;
    if (!ParseArgs(argc, argv, args) || !ValidateArgs(args)) {
        Usage();
        return 2;
    }
    try {
        if (args.selfCheck) return RunToolSelfCheck();
        nosp::render::MeshLoadResult mesh;
        if (!LoadMesh(args.meshPath, mesh)) return 2;
        const std::span<const Triangle> tris{ mesh.mesh.triangles };
        return Run(args, tris);
    } catch (const std::exception& e) {
        std::fprintf(stderr, "%s %s\n", kTag, e.what());
        return 2;
    }
}
