// nosp_x115_gameplay_ray_skip - idea 115 (gameplay raycasts that reuse idea 103's subtree skip): CPU time of line-of-sight
// queries walked through tinybvh's BVH8_CPU, single thread, with and without idea 103's disabled subtrees.
// Plan: .ignore/implementation/plan_gameplay_ray_skip.md. Idea 79's topology, groups and removal (compiled by path) do the
// geometry; the tree and the walk are x115_tinybvh.hpp/.cpp, a copy of idea 103's with one change (a segment end tMax).
// Idea 103's files are not edited. This file builds the gameplay queries, the per-view skip bytes and the timing.
//
//   nosp_x115_gameplay_ray_skip --self-check
//   nosp_x115_gameplay_ray_skip --mesh OBJ --max-group N --poses CSV --view-rows FILE --targets CSV --out PREFIX
//                               --warmup W --repeats R --order-seed S [--probs NAME=PATH --tau NAME=X]...
//                               [--allow-battery]
//
// A query is a segment from the view's camera position to one target (a line of the --targets CSV, x,y,z per line). The
// segment's direction is (target - camera) * 0.99, so the walk runs for tMax = 1 only: a hit with t < 1 is in front of the
// segment's end and blocks it (the target's own surface never does). The arms are full and full_b (two separate trees over
// the full mesh: the A/A pair, no node skipped), then one arm per --probs file. A --probs file holds float32 keep
// probabilities, views x G row-major (row k for the k-th row of --view-rows, G = idea 79's groups); a group is removed when
// its probability is below its --tau, and the tree skips the blocks whose triangles are all removed.
//
// Writes PREFIX_trace.csv. Columns (the same ten as idea 103's trace, read by its ray_core): view,arm,rays,nodes_visited,
// ns_median,ns_min,changed_hits,removed_tris,blocks_off,hits. ns_median and ns_min are PER PASS: one pass is all the view's
// queries once, and each timed sample is kPassesPerSample passes divided by their count. changed_hits counts the queries
// whose blocked answer differs from the full arm's on the same view (the holes; reported only). hits counts the blocked
// queries of the arm (the answers that say "in the way"). removed_tris and blocks_off are the arm's skip on the view.
// Exit codes: 0 ok, 1 write failure, 2 usage or input error, 3 not on AC power without --allow-battery.
//
// Round order: idea 80's rule, one std::mt19937 stream seeded by --order-seed, redrawn until no arm is timed twice in a row,
// including across rounds and views. Only the passes are inside the timed region; the skip bytes and the untimed trace are
// built before it. A throwaway tree is built first (audit S2: the first tree built is timed slower), and kept to the end.

#include "x79_contract.hpp"

#include "x115_tinybvh.hpp"

#include "PowerStatus.hpp"
#include "nosp/camera/OrbitRig.hpp"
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

namespace {

constexpr const char* kTag = "[x115_gameplay_ray_skip]";
constexpr int kNoArm = -3;           // no arm was timed before this round
constexpr int kMaxOrderDraws = 10000;
constexpr float kSegmentEnd = 0.99f; // must equal SEGMENT_END in scripts/gameplay_ray_skip_core.py
constexpr float kSegmentTMax = 1.0f; // the segment's end in the units of its direction (direction = (target - cam) * 0.99)
constexpr std::uint32_t kPassesPerSample = 8; // passes timed together (audit S2: a single pass is tens of microseconds)

// ---- arguments -----------------------------------------------------------------------------------------

struct Args {
    bool selfCheck = false;
    bool allowBattery = false;
    std::set<std::string> given; ///< every value flag that appeared, for the required-argument checks
    std::string meshPath;
    std::string posesPath;
    std::string viewRowsPath;
    std::string targetsPath;
    std::string outPrefix;
    std::uint32_t maxGroup = 0;
    std::uint32_t warmup = 0;
    std::uint32_t repeats = 0;
    std::uint32_t orderSeed = 0;
    std::vector<std::string> probSpecs; ///< NAME=PATH, repeatable
    std::vector<std::string> tauSpecs;  ///< NAME=X, repeatable, one per --probs
};

void Usage() {
    std::fprintf(stderr,
                 "usage: nosp_x115_gameplay_ray_skip --self-check\n"
                 "       nosp_x115_gameplay_ray_skip --mesh OBJ --max-group N --poses CSV --view-rows FILE\n"
                 "                                   --targets CSV --out PREFIX --warmup W --repeats R --order-seed S\n"
                 "                                   [--probs NAME=PATH --tau NAME=X]... [--allow-battery]\n"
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
    if (flag == "--targets") { a.targetsPath = v; return true; }
    if (flag == "--out") { a.outPrefix = v; return true; }
    if (flag == "--probs") { a.probSpecs.push_back(v); return true; }
    if (flag == "--tau") { a.tauSpecs.push_back(v); return true; }

    std::uint32_t u = 0;
    if (!ParseU32(v, u)) return Bad(flag, "a non-negative integer");
    if (flag == "--warmup") { a.warmup = u; return true; }
    if (flag == "--order-seed") { a.orderSeed = u; return true; }
    if (flag == "--repeats") {
        if (u == 0) return Bad(flag, "an integer > 0");
        a.repeats = u;
        return true;
    }
    if (flag == "--max-group") {
        if (u == 0) return Bad(flag, "an integer > 0");
        a.maxGroup = u;
        return true;
    }
    return Bad(flag, "a known flag");
}

bool ParseArgs(int argc, char** argv, Args& a) {
    static const char* const kValueFlags[] = {
        "--mesh", "--max-group", "--poses", "--view-rows", "--targets", "--probs", "--tau", "--out", "--warmup",
        "--repeats", "--order-seed"};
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
    for (const char* f : {"--mesh", "--max-group", "--poses", "--view-rows", "--targets", "--out", "--warmup", "--repeats",
                          "--order-seed"}) {
        ok = Need(a, f) && ok;
    }
    if (a.probSpecs.size() != a.tauSpecs.size()) {
        std::fprintf(stderr, "%s each --probs needs one --tau (%zu and %zu given)\n", kTag, a.probSpecs.size(),
                     a.tauSpecs.size());
        ok = false;
    }
    return ok;
}

// NAME=VALUE, split at the first '=' (a drive-letter path keeps its colon). NAME is [A-Za-z0-9_.-]+, not full or full_b.
bool SplitNamed(const std::string& text, std::string& name, std::string& value) {
    const std::size_t eq = text.find('=');
    if (eq == std::string::npos) return false;
    name = text.substr(0, eq);
    value = text.substr(eq + 1);
    if (name.empty() || value.empty() || name == "full" || name == "full_b") return false;
    return std::all_of(name.begin(), name.end(), [](char c) {
        return (c >= 'a' && c <= 'z') || (c >= 'A' && c <= 'Z') || (c >= '0' && c <= '9') || c == '_' || c == '-' || c == '.';
    });
}

// ---- inputs --------------------------------------------------------------------------------------------

/// One arm: the full walks (probIndex -1) or one skip (probIndex into the --probs list).
struct Arm {
    std::string name;
    int probIndex = -1;
    float tau = 0.0f;
};

bool BuildArms(const Args& a, std::vector<Arm>& arms, std::string& err) {
    arms.clear();
    arms.push_back(Arm{ "full", -1, 0.0f });
    arms.push_back(Arm{ "full_b", -1, 0.0f });
    std::set<std::string> names;
    for (std::size_t i = 0; i < a.probSpecs.size(); ++i) {
        std::string name;
        std::string path;
        if (!SplitNamed(a.probSpecs[i], name, path)) {
            err = "--probs needs NAME=PATH (NAME: [A-Za-z0-9_.-]+, not full or full_b): " + a.probSpecs[i];
            return false;
        }
        if (!names.insert(name).second) {
            err = "duplicate --probs name " + name;
            return false;
        }
        arms.push_back(Arm{ name, static_cast<int>(i), 0.0f });
    }
    std::set<std::string> tauNames;
    for (const std::string& text : a.tauSpecs) {
        std::string name;
        std::string value;
        float tau = 0.0f;
        if (!SplitNamed(text, name, value) || !ParseFloat(value, tau) || names.count(name) == 0) {
            err = "--tau needs NAME=X with NAME a --probs name: " + text;
            return false;
        }
        if (!tauNames.insert(name).second) {
            err = "duplicate --tau for " + name;
            return false;
        }
        for (Arm& arm : arms) {
            if (arm.name == name) arm.tau = tau;
        }
    }
    if (tauNames.size() != names.size()) {
        err = "every --probs name needs its own --tau";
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
        if (!ParseU32(t, row) || row >= poseCount) {
            err = "bad view row '" + t + "' in " + path + " (poses: " + std::to_string(poseCount) + ")";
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

/// The gameplay targets: one "x,y,z" line each, finite. Read once; the same targets serve every view.
bool ReadTargets(const std::string& path, std::vector<Vector3>& out, std::string& err) {
    std::ifstream in(path);
    if (!in) {
        err = "cannot open targets " + path;
        return false;
    }
    std::string line;
    while (std::getline(in, line)) {
        const std::string t = Trim(line);
        if (t.empty()) continue;
        float x = 0.0f;
        float y = 0.0f;
        float z = 0.0f;
        if (std::sscanf(t.c_str(), "%f,%f,%f", &x, &y, &z) != 3 || !std::isfinite(x) || !std::isfinite(y) || !std::isfinite(z)) {
            err = "bad target line '" + t + "' in " + path;
            return false;
        }
        out.push_back(Vector3{ x, y, z });
    }
    if (out.empty()) {
        err = "no targets in " + path;
        return false;
    }
    return true;
}

/// A --probs file: float32, views x groups, row-major, every value finite in [0, 1]; the size must be exact.
bool ReadProbs(const std::string& path, std::size_t views, std::size_t groups, std::vector<float>& out, std::string& err) {
    std::ifstream in(path, std::ios::binary);
    if (!in) {
        err = "cannot open probabilities " + path;
        return false;
    }
    const std::size_t count = views * groups;
    out.assign(count, 0.0f);
    in.read(reinterpret_cast<char*>(out.data()), static_cast<std::streamsize>(count * sizeof(float)));
    if (in.gcount() != static_cast<std::streamsize>(count * sizeof(float)) || in.peek() != std::char_traits<char>::eof()) {
        err = "probabilities " + path + " are not " + std::to_string(views) + " x " + std::to_string(groups) + " float32";
        return false;
    }
    for (const float p : out) {
        if (!(std::isfinite(p) && p >= 0.0f && p <= 1.0f)) {
            err = "probabilities " + path + " hold a value outside [0, 1]";
            return false;
        }
    }
    return true;
}

// ---- order (idea 80's rule, copied from idea 97's tool) -----------------------------------------------

void ShuffleIndices(std::mt19937& rng, std::vector<std::size_t>& order) {
    std::iota(order.begin(), order.end(), std::size_t{ 0 });
    for (std::size_t i = order.size(); i > 1; --i) std::swap(order[i - 1], order[rng() % i]);
}

/// One round's arm order: a shuffle, redrawn until no two draws of one key are adjacent, counting the arm timed last before
/// the round. \p previous is that last key, or kNoArm when there is none.
std::vector<std::size_t> DrawOrder(std::mt19937& rng, std::span<const int> keys, int previous) {
    const std::size_t n = keys.size();
    std::vector<std::size_t> order(n);
    for (int attempt = 0; attempt < kMaxOrderDraws; ++attempt) {
        ShuffleIndices(rng, order);
        bool ok = keys[order[0]] != previous;
        for (std::size_t k = 1; ok && k < n; ++k) ok = keys[order[k]] != keys[order[k - 1]];
        if (ok) return order;
    }
    throw std::runtime_error("no arm order keeps the draws of one arm apart");
}

// ---- statistics and the reference answer ----------------------------------------------------------------

/// Median and minimum of the samples, in nanoseconds per pass. Allocates, so it runs outside the timed rounds.
void Stats(const std::vector<double>& samples, double& median, double& minimum) {
    median = 0.0;
    minimum = 0.0;
    if (samples.empty()) return;
    std::vector<double> sorted = samples;
    std::sort(sorted.begin(), sorted.end());
    const std::size_t n = sorted.size();
    median = (n % 2 == 1) ? sorted[n / 2] : (sorted[n / 2 - 1] + sorted[n / 2]) / 2.0;
    minimum = sorted.front();
}

/// A query is blocked when a triangle was hit at a distance below 1 (the segment's end). Same rule as ray_core's blocked().
bool Blocked(float t, std::uint32_t prim) {
    return prim != nosp::x115::kNoPrim && t < kSegmentTMax;
}

struct TraceRow {
    std::uint32_t view = 0;
    std::string arm;
    std::size_t rays = 0;
    std::uint64_t nodes = 0;
    double median = 0.0;
    double minimum = 0.0;
    std::uint64_t changed = 0;
    std::uint64_t removed = 0; ///< triangles the arm removes on this view (0 for full and full_b)
    std::uint64_t blocks = 0;  ///< tree blocks the arm skips on this view
    std::uint64_t hits = 0;    ///< queries blocked in the arm's untimed pass
};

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

// ---- the run -------------------------------------------------------------------------------------------

int Run(const Args& a) {
    nosp::render::MeshLoadResult mesh = nosp::render::LoadObjMesh(a.meshPath);
    if (!mesh.ok || mesh.mesh.Empty()) {
        std::fprintf(stderr, "%s mesh has no usable triangles: %s\n", kTag, a.meshPath.c_str());
        return 2;
    }
    const std::span<const Triangle> tris{ mesh.mesh.triangles };
    const std::size_t triCount = tris.size();
    const Topology topo = AnalyseTopology(tris);
    const Groups groups = BuildGroups(tris, topo, a.maxGroup);
    const std::size_t groupCount = groups.desc.size();

    std::vector<Arm> arms;
    std::string err;
    if (!BuildArms(a, arms, err)) {
        std::fprintf(stderr, "%s %s\n", kTag, err.c_str());
        return 2;
    }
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
    std::vector<Vector3> targets;
    if (!ReadTargets(a.targetsPath, targets, err)) {
        std::fprintf(stderr, "%s %s\n", kTag, err.c_str());
        return 2;
    }
    // Per arm: its keep probabilities (views x groups) when it is a skip arm.
    std::vector<std::vector<float>> probs(arms.size());
    for (std::size_t i = 0; i < arms.size(); ++i) {
        if (arms[i].probIndex < 0) continue;
        std::string name;
        std::string path;
        SplitNamed(a.probSpecs[static_cast<std::size_t>(arms[i].probIndex)], name, path);
        if (!ReadProbs(path, rows.size(), groupCount, probs[i], err)) {
            std::fprintf(stderr, "%s %s\n", kTag, err.c_str());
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

    std::vector<float> xyz(9 * triCount);
    for (std::size_t t = 0; t < triCount; ++t) {
        const Vector3 p[3] = { tris[t].v0, tris[t].v1, tris[t].v2 };
        for (int k = 0; k < 3; ++k) {
            xyz[9 * t + 3 * k + 0] = p[k].x;
            xyz[9 * t + 3 * k + 1] = p[k].y;
            xyz[9 * t + 3 * k + 2] = p[k].z;
        }
    }
    // A throwaway tree built first and kept to the end (audit S2): the first tree built is timed slower.
    nosp::x115::WideTree warmupTree;
    warmupTree.Build(xyz);
    // One tree per arm, built once (untimed); full and full_b are two separate copies of the full tree (the A/A pair).
    std::vector<nosp::x115::WideTree> trees(arms.size());
    std::vector<std::vector<std::uint8_t>> blockOff(arms.size());
    for (std::size_t i = 0; i < arms.size(); ++i) {
        trees[i].Build(xyz);
        blockOff[i].assign(trees[i].BlockCount(), std::uint8_t{ 0 });
    }
    std::fprintf(stderr, "%s %zu triangles, %zu groups, %zu arms, %zu views, %zu blocks in full (throwaway tree %zu)\n",
                 kTag, triCount, groupCount, arms.size(), rows.size(), trees[0].BlockCount(), warmupTree.BlockCount());

    // Scratch, sized here: nothing below allocates inside a timed interval.
    const std::size_t queries = targets.size();
    std::vector<nosp::x115::PrimaryRay> segments(queries);
    std::vector<std::vector<float>> outT(arms.size(), std::vector<float>(queries, 0.0f));
    std::vector<std::vector<std::uint32_t>> outPrim(arms.size(), std::vector<std::uint32_t>(queries, nosp::x115::kNoPrim));
    std::vector<float> refT(queries, 0.0f);
    std::vector<std::uint32_t> refPrim(queries, nosp::x115::kNoPrim);
    std::vector<float> timedT(queries, 0.0f);
    std::vector<std::uint32_t> timedPrim(queries, nosp::x115::kNoPrim);
    std::vector<std::uint8_t> removeGroup(groupCount, 0);
    std::vector<std::uint8_t> removeTri(triCount, 0);
    std::vector<std::vector<double>> samples(arms.size());
    for (auto& s : samples) s.reserve(a.repeats);
    std::vector<double> roundNs(arms.size(), 0.0);
    std::vector<std::uint64_t> nodes(arms.size(), 0);
    std::vector<std::uint64_t> changed(arms.size(), 0);
    std::vector<std::uint64_t> removed(arms.size(), 0);
    std::vector<std::uint64_t> blocks(arms.size(), 0);
    std::vector<std::uint64_t> hits(arms.size(), 0);

    std::vector<TraceRow> traceRows;
    traceRows.reserve(rows.size() * arms.size());
    std::mt19937 orderRng(a.orderSeed);
    std::uint64_t adjacent = 0;
    std::uint64_t walkMismatches = 0; // the custom walk against tinybvh's Intersect on the full tree, every view
    std::uint64_t sink = 0;           // the timed passes' visit counts, kept so the walk is observable
    int previous = kNoArm;
    const auto clock0 = std::chrono::steady_clock::now();

    std::vector<int> keys(arms.size());
    for (std::size_t i = 0; i < arms.size(); ++i) keys[i] = static_cast<int>(i);
    const std::uint32_t rounds = a.warmup + a.repeats;

    for (std::size_t k = 0; k < rows.size(); ++k) {
        const std::uint32_t view = rows[k];
        const Vector3 cam = poses[view].camera.position;
        // Segments from the camera to each target, direction (target - camera) * kSegmentEnd, walked for tMax = 1.
        for (std::size_t q = 0; q < queries; ++q) {
            segments[q] = nosp::x115::PrimaryRay{ cam.x, cam.y, cam.z,
                                                  (targets[q].x - cam.x) * kSegmentEnd,
                                                  (targets[q].y - cam.y) * kSegmentEnd,
                                                  (targets[q].z - cam.z) * kSegmentEnd };
        }
        // Untimed, per arm: the skip bytes (the groups below the arm's tau are removed, idea 79's removal; then idea 103's
        // block bytes), the counts of what it removed and skipped, and one untimed pass for nodes, hits and holes.
        for (std::size_t u = 0; u < arms.size(); ++u) {
            if (arms[u].probIndex < 0) {
                std::fill(blockOff[u].begin(), blockOff[u].end(), std::uint8_t{ 0 });
                std::fill(removeTri.begin(), removeTri.end(), std::uint8_t{ 0 });
            } else {
                const float* p = probs[u].data() + k * groupCount;
                for (std::size_t g = 0; g < groupCount; ++g) removeGroup[g] = (p[g] < arms[u].tau) ? 1 : 0;
                std::fill(removeTri.begin(), removeTri.end(), std::uint8_t{ 0 });
                MarkGroupRemoval(groups, removeGroup, removeTri);
                trees[u].MarkDisabled(removeTri, blockOff[u]);
            }
            removed[u] = static_cast<std::uint64_t>(std::count(removeTri.begin(), removeTri.end(), std::uint8_t{ 1 }));
            blocks[u] = static_cast<std::uint64_t>(std::count(blockOff[u].begin(), blockOff[u].end(), std::uint8_t{ 1 }));
            nodes[u] = trees[u].Pass(segments, blockOff[u], kSegmentTMax, outT[u], outPrim[u]);
            std::uint64_t blockedCount = 0;
            for (std::size_t q = 0; q < queries; ++q) blockedCount += Blocked(outT[u][q], outPrim[u][q]) ? 1u : 0u;
            hits[u] = blockedCount;
        }
        for (std::size_t u = 0; u < arms.size(); ++u) {
            std::uint64_t diff = 0;
            for (std::size_t q = 0; q < queries; ++q) {
                diff += Blocked(outT[u][q], outPrim[u][q]) != Blocked(outT[0][q], outPrim[0][q]) ? 1u : 0u;
            }
            changed[u] = diff;
        }
        // Parity (audit S2 of idea 103, kept): the custom walk against tinybvh's own Intersect, both with tMax.
        trees[0].ReferencePass(segments, kSegmentTMax, refT, refPrim);
        for (std::size_t q = 0; q < queries; ++q) {
            const bool a1 = refPrim[q] != nosp::x115::kNoPrim;
            const bool a2 = outPrim[0][q] != nosp::x115::kNoPrim;
            if (a1 != a2 || (a1 && std::fabs(refT[q] - outT[0][q]) > 1e-4f * std::max(1.0f, refT[q]))) ++walkMismatches;
        }

        // Timed rounds: every arm once per round, in a shuffled order. Warmup rounds are not kept.
        for (auto& s : samples) s.clear();
        for (std::uint32_t r = 0; r < rounds; ++r) {
            const std::vector<std::size_t> order = DrawOrder(orderRng, keys, previous);
            for (std::size_t j = 0; j < arms.size(); ++j) {
                const std::size_t u = order[j];
                if (keys[u] == previous) ++adjacent; // DrawOrder keeps this at 0
                previous = keys[u];
                const auto t0 = std::chrono::steady_clock::now();
                for (std::uint32_t p = 0; p < kPassesPerSample; ++p) {
                    sink += trees[u].Pass(segments, blockOff[u], kSegmentTMax, timedT, timedPrim);
                }
                const auto t1 = std::chrono::steady_clock::now();
                roundNs[u] = static_cast<double>(std::chrono::duration_cast<std::chrono::nanoseconds>(t1 - t0).count()) /
                             static_cast<double>(kPassesPerSample);
            }
            if (r >= a.warmup) {
                for (std::size_t u = 0; u < arms.size(); ++u) samples[u].push_back(roundNs[u]);
            }
        }

        for (std::size_t u = 0; u < arms.size(); ++u) {
            TraceRow row;
            row.view = view;
            row.arm = arms[u].name;
            row.rays = queries;
            row.nodes = nodes[u];
            row.changed = changed[u];
            row.removed = removed[u];
            row.blocks = blocks[u];
            row.hits = hits[u];
            Stats(samples[u], row.median, row.minimum);
            traceRows.push_back(std::move(row));
        }
    }

    const double seconds = std::chrono::duration<double>(std::chrono::steady_clock::now() - clock0).count();
    const int powerEnd = nosp::tools::AcLineStatus();
    if (powerEnd != 1 && !a.allowBattery) {
        std::fprintf(stderr, "%s power ended %s; the timings are not reported\n", kTag,
                     powerEnd == 0 ? "on battery" : "unknown");
        return 3;
    }

    std::string csv = "# nosp_x115_gameplay_ray_skip v1\n";
    char buf[512];
    std::snprintf(buf, sizeof buf, "# power_start=%d power_end=%d allow_battery=%d\n", powerStart, powerEnd,
                  a.allowBattery ? 1 : 0);
    csv += buf;
    std::snprintf(buf, sizeof buf, "# order_seed=%u warmup=%u repeats=%u queries=%zu passes_per_sample=%u\n", a.orderSeed,
                  a.warmup, a.repeats, queries, kPassesPerSample);
    csv += buf;
    std::snprintf(buf, sizeof buf, "# adjacent_same_arm=%llu walk_mismatches=%llu sink=%llu\n",
                  static_cast<unsigned long long>(adjacent), static_cast<unsigned long long>(walkMismatches),
                  static_cast<unsigned long long>(sink));
    csv += buf;
    std::snprintf(buf, sizeof buf, "# triangles=%zu groups=%zu views=%zu arms=%zu max_group=%u seconds=%.3f\n", triCount,
                  groupCount, rows.size(), arms.size(), a.maxGroup, seconds);
    csv += buf;
    csv += "view,arm,rays,nodes_visited,ns_median,ns_min,changed_hits,removed_tris,blocks_off,hits\n";
    for (const TraceRow& r : traceRows) {
        std::snprintf(buf, sizeof buf, "%u,%s,%zu,%llu,%.3f,%.3f,%llu,%llu,%llu,%llu\n", r.view, r.arm.c_str(), r.rays,
                      static_cast<unsigned long long>(r.nodes), r.median, r.minimum,
                      static_cast<unsigned long long>(r.changed), static_cast<unsigned long long>(r.removed),
                      static_cast<unsigned long long>(r.blocks), static_cast<unsigned long long>(r.hits));
        csv += buf;
    }
    if (!WriteText(a.outPrefix + "_trace.csv", csv)) return 1;
    std::fprintf(stderr, "%s done: %zu views, %zu trace rows, %.3f s, walk mismatches %llu, adjacent %llu\n", kTag,
                 rows.size(), traceRows.size(), seconds, static_cast<unsigned long long>(walkMismatches),
                 static_cast<unsigned long long>(adjacent));
    return 0;
}

// ---- self-check (no mesh, no tree) -------------------------------------------------------------------------

int RunToolSelfCheck() {
    int failures = 0;
    const auto expect = [&failures](bool ok, const char* what) {
        if (ok) return;
        ++failures;
        std::fprintf(stderr, "%s self-check FAILED: %s\n", kTag, what);
    };

    std::string name;
    std::string value;
    expect(SplitNamed("a=C:/tmp/x.f32", name, value) && name == "a" && value == "C:/tmp/x.f32",
           "NAME=PATH keeps a drive-letter path");
    expect(!SplitNamed("full=C:/x", name, value), "the reserved name full is rejected");
    expect(!SplitNamed("full_b=1", name, value), "the reserved name full_b is rejected");
    expect(!SplitNamed("noequals", name, value), "a missing = is rejected");
    expect(!SplitNamed("bad name=1", name, value), "a name with a space is rejected");

    // Stats are per pass: {300, 100, 200} gives median 200 and minimum 100 (no division by a count).
    double median = 0.0;
    double minimum = 0.0;
    Stats(std::vector<double>{ 300.0, 100.0, 200.0 }, median, minimum);
    expect(median == 200.0 && minimum == 100.0, "Stats on {300,100,200} gives median 200 and minimum 100");

    // The reference answer: blocked only for a hit before the segment's end.
    expect(Blocked(0.5f, 7u) && !Blocked(1.5f, 7u) && !Blocked(0.5f, nosp::x115::kNoPrim), "blocked: hit before the end only");
    expect(kSegmentEnd > 0.0f && kSegmentEnd < 1.0f && kSegmentTMax == 1.0f, "the segment end is inside (0, 1)");

    // The order rule over many rounds, for distinct and repeated keys.
    std::mt19937 rng(20261115u);
    for (const std::vector<int>& keys : { std::vector<int>{ 0, 1 }, std::vector<int>{ 0, 1, 2 }, std::vector<int>{ 7, 7, 8, 9 } }) {
        const std::size_t n = keys.size();
        constexpr int kRounds = 20000;
        int previous = kNoArm;
        bool allPermutations = true;
        bool allApart = true;
        bool drew = true;
        try {
            for (int r = 0; r < kRounds; ++r) {
                const std::vector<std::size_t> order = DrawOrder(rng, keys, previous);
                std::vector<std::size_t> sorted = order;
                std::sort(sorted.begin(), sorted.end());
                for (std::size_t k = 0; k < n; ++k) {
                    if (sorted[k] != k) allPermutations = false;
                    if (keys[order[k]] == previous) allApart = false;
                    previous = keys[order[k]];
                }
            }
        } catch (const std::exception&) {
            drew = false;
        }
        expect(drew, "the order rule found a feasible order");
        expect(allPermutations, "every round is a permutation of the arms");
        expect(allApart, "no two draws of one arm are adjacent, across rounds too");
    }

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
        return Run(args);
    } catch (const std::exception& e) {
        std::fprintf(stderr, "%s %s\n", kTag, e.what());
        return 2;
    }
}
