// nosp_x91_culled_wide_timer - idea 91 (idea 89's culled buckets over tinybvh's 8-wide tree): CPU traversal time of the kept
// meshes of idea 79's buckets, each kept mesh its own BVH8_CPU, against one BVH8_CPU over the full mesh.
// Plan: .ignore/implementation/plan_culled_buckets_wide_tree.md, sections 3 and 5.
// Geometry (buckets, groups, back-face and group removal, ball veto): idea 79's sources, compiled by path, never copied.
// Trees: idea 86's tinybvh wrapper (x86_tinybvh.hpp / x86_tinybvh.cpp), compiled by path. Correctness: idea 86's default SAH tree.
//
//   nosp_x91_culled_wide_timer --self-check
//   nosp_x91_culled_wide_timer [--mesh OBJ] --target x,y,z --shell-distances a,b,c --directions N --max-group N --margin X
//                              --poses CSV --view-rows FILE --out PREFIX --rays M --fovy F --bucket N --bins N --ct X --ci X
//                              --warmup W --repeats R --order-seed S --arm NAME=backface --arm NAME=net:MASKPATH
//                              [--allow-battery]
//
// --rays M is the side of the ray grid (M x M rays per view, 16 <= M <= 128), jitter 0, closest hit.
//
// Writes PREFIX_time.csv, PREFIX_trees.csv and PREFIX_check.csv.
//   PREFIX_time.csv: '#' header lines (idea 86's key format), then view,entry,arm,kept_triangles,median_ns,min_ns,hits.
//   PREFIX_trees.csv: entry,arm,kept_triangles,bytes,build_ns (one row per tree: slot 0 full8, slot 1 full8_b, then every
//                     kept mesh).
//   PREFIX_check.csv: view,full8_mismatches (full8's closest hit against the default SAH tree, both misses counting as equal,
//                     two hits within 1e-4 relative).
// Exit codes: 0 ok, 1 write failure, 2 usage or input error, 3 not on AC power without --allow-battery.
//
// Arms: full8 and full8_b, then each --arm. full8 is slot 0 (the full mesh) and full8_b is slot 1: two separate TinyTree
// objects built over the full mesh (the baseline and the A/A control). An --arm draws the slot its view's entry keeps (slot 0
// when the view is in no ball, or the entry keeps all or none of the triangles). Every slot is one tinybvh tree object, built
// once per mesh before the views; the trees are built with SetVertices (untimed copy) and Rebuild (timed). full8 and full8_b
// report the median of 3 builds, every other tree one build.
//
// Timing: per view, each distinct tree of the view (its slots, full8 first) gets one TracePass per round. Warmup rounds are
// untimed; repeats rounds are timed one pass at a time with std::chrono::steady_clock. The round order is a shuffle from one
// std::mt19937 stream (--order-seed), redrawn until no two draws of one tree are adjacent, across rounds too (idea 80's rule).
// An arm that resolves to slot 0 shares full8's samples. Rays are converted to each tree's format (PrepareRays) once per view,
// outside timing. One thread. Power is read at the start and the end (1 AC, 0 battery, -1 unknown).

#include "x79_contract.hpp"

#include "x86_tinybvh.hpp"

#include "PowerStatus.hpp"
#include "nosp/camera/OrbitRig.hpp"
#include "nosp/camera/ViewpointMetricProfiler.hpp"
#include "nosp/render/MeshAsset.hpp"
#include "nosp/spatial/CountedTree.hpp"
#include "nosp/spatial/DatasetProvenance.hpp"
#include "nosp/spatial/OptimalSliceEvaluator.hpp"
#include "nosp/spatial/StructureExporters.hpp"
#include "nosp/spatial/VendoredExporters.hpp"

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
using nosp::x86::TinyLayout;
using nosp::x86::TinyTree;

namespace {

constexpr const char* kTag = "[x91_culled_wide]";
constexpr int kNoTree = -1;          // no tree was timed before this round
constexpr int kMaxOrderDraws = 10000;
constexpr int kBuildRepeats = 3;     // full8 and full8_b: median of 3 builds; every other tree: one build
constexpr std::size_t kFullSlots = 2;
constexpr std::uint32_t kMinRaySide = 16;
constexpr std::uint32_t kMaxRaySide = 128;
constexpr float kRelTol = 1.0e-4f;
constexpr const char* kOrderRule =
    "shuffle: one mt19937 stream, redrawn each round until no two arms of one tree are adjacent, across rounds too";

using Clock = std::chrono::steady_clock;

double ElapsedNs(Clock::time_point start) {
    return std::chrono::duration<double, std::nano>(Clock::now() - start).count();
}

// ---- arguments -----------------------------------------------------------------------------------------

struct ArmArg {
    enum class Kind { Backface, Net };
    std::string name;
    Kind kind = Kind::Backface;
    std::string maskPath;                  ///< Net only
    std::vector<std::uint8_t> removeGroup; ///< Net only: entries x groups, row-major, 1 = remove the group
};

struct Args {
    bool selfCheck = false;
    bool allowBattery = false;
    std::set<std::string> given; ///< every value flag that appeared, for the required-argument checks
    std::string meshPath;
    Vector3 target{};
    std::vector<float> shells;
    std::uint32_t directions = 0;
    std::uint32_t maxGroup = 0;
    float margin = 0.0f;
    std::string posesPath;
    std::string viewRowsPath;
    std::string outPrefix;
    std::uint32_t rays = 0;
    float fovy = 0.0f;
    std::size_t bucket = 0;
    std::size_t bins = 0;
    float ct = 0.0f;
    float ci = 0.0f;
    std::uint32_t warmup = 0;
    std::uint32_t repeats = 0;
    std::uint32_t orderSeed = 0;
    std::vector<std::string> armSpecs;
};

void Usage() {
    std::fprintf(stderr,
                 "usage: nosp_x91_culled_wide_timer --self-check\n"
                 "       nosp_x91_culled_wide_timer [--mesh OBJ] --target x,y,z --shell-distances a,b,c --directions N\n"
                 "                        --max-group N --margin X --poses CSV --view-rows FILE --out PREFIX --rays M\n"
                 "                        --fovy F --bucket N --bins N --ct X --ci X --warmup W --repeats R --order-seed S\n"
                 "                        [--arm NAME=backface | --arm NAME=net:MASKPATH]... [--allow-battery]\n"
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

std::vector<std::string> Split(const std::string& s, char sep) {
    std::vector<std::string> parts;
    std::size_t start = 0;
    for (;;) {
        const std::size_t at = s.find(sep, start);
        parts.push_back(s.substr(start, at == std::string::npos ? std::string::npos : at - start));
        if (at == std::string::npos) break;
        start = at + 1;
    }
    return parts;
}

std::string Trim(const std::string& s) {
    const std::size_t b = s.find_first_not_of(" \t\r\n");
    if (b == std::string::npos) return {};
    const std::size_t e = s.find_last_not_of(" \t\r\n");
    return s.substr(b, e - b + 1);
}

bool ParseVec3(const std::string& s, Vector3& out) {
    const std::vector<std::string> parts = Split(s, ',');
    if (parts.size() != 3) return false;
    float c[3] = {};
    for (std::size_t i = 0; i < 3; ++i) {
        if (!ParseFloat(parts[i], c[i])) return false;
    }
    out.x = c[0];
    out.y = c[1];
    out.z = c[2];
    return true;
}

bool ParseShells(const std::string& s, std::vector<float>& out) {
    out.clear();
    for (const std::string& part : Split(s, ',')) {
        float d = 0.0f;
        if (!ParseFloat(part, d) || !(d > 0.0f)) return false;
        out.push_back(d);
    }
    return !out.empty();
}

bool SetArg(const std::string& flag, const std::string& v, Args& a) {
    if (flag == "--mesh") { a.meshPath = v; return true; }
    if (flag == "--poses") { a.posesPath = v; return true; }
    if (flag == "--view-rows") { a.viewRowsPath = v; return true; }
    if (flag == "--out") { a.outPrefix = v; return true; }
    if (flag == "--arm") { a.armSpecs.push_back(v); return true; }
    if (flag == "--target") return ParseVec3(v, a.target) || Bad(flag, "x,y,z with three finite values");
    if (flag == "--shell-distances") return ParseShells(v, a.shells) || Bad(flag, "a,b,c positive distances");
    if (flag == "--margin") {
        float f = 0.0f;
        if (!ParseFloat(v, f) || f < 0.0f) return Bad(flag, "a finite value >= 0");
        a.margin = f;
        return true;
    }
    if (flag == "--fovy") {
        float f = 0.0f;
        if (!ParseFloat(v, f) || !(f > 0.0f)) return Bad(flag, "a finite value > 0");
        a.fovy = f;
        return true;
    }
    if (flag == "--ct" || flag == "--ci") {
        float f = 0.0f;
        if (!ParseFloat(v, f) || !(f > 0.0f)) return Bad(flag, "a finite value > 0");
        if (flag == "--ct") a.ct = f;
        else a.ci = f;
        return true;
    }

    std::uint32_t u = 0;
    if (!ParseU32(v, u)) return Bad(flag, "a non-negative integer");
    if (flag == "--warmup") { a.warmup = u; return true; }
    if (flag == "--order-seed") { a.orderSeed = u; return true; }
    if (flag == "--rays") {
        if (u < kMinRaySide || u > kMaxRaySide) return Bad(flag, "an integer in 16..128");
        a.rays = u;
        return true;
    }
    if (flag == "--bins") {
        if (u < 2) return Bad(flag, "an integer >= 2");
        a.bins = u;
        return true;
    }
    if (u == 0) return Bad(flag, "an integer > 0");
    if (flag == "--directions") a.directions = u;
    else if (flag == "--max-group") a.maxGroup = u;
    else if (flag == "--repeats") a.repeats = u;
    else if (flag == "--bucket") a.bucket = u;
    else return Bad(flag, "a known flag");
    return true;
}

bool ParseArgs(int argc, char** argv, Args& a) {
    static const char* const kValueFlags[] = {
        "--mesh", "--target", "--shell-distances", "--directions", "--max-group", "--margin", "--poses", "--view-rows",
        "--out", "--rays", "--fovy", "--bucket", "--bins", "--ct", "--ci", "--warmup", "--repeats", "--order-seed",
        "--arm"};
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
    for (const char* f : {"--target", "--shell-distances", "--directions", "--max-group", "--margin", "--poses",
                          "--view-rows", "--out", "--rays", "--fovy", "--bucket", "--bins", "--ct", "--ci", "--warmup",
                          "--repeats", "--order-seed"}) {
        ok = Need(a, f) && ok;
    }
    return ok;
}

// NAME=backface | NAME=net:MASKPATH. NAME is [A-Za-z0-9_.-]+ and not one of the two reserved arms (full8, full8_b).
bool NameIsValid(const std::string& name) {
    return !name.empty() && name != "full8" && name != "full8_b" &&
           std::all_of(name.begin(), name.end(), [](char c) {
               return (c >= 'a' && c <= 'z') || (c >= 'A' && c <= 'Z') || (c >= '0' && c <= '9') || c == '_' ||
                      c == '-' || c == '.';
           });
}

bool ParseArmArg(const std::string& text, ArmArg& spec, std::string& err) {
    const std::size_t eq = text.find('=');
    if (eq == std::string::npos || !NameIsValid(text.substr(0, eq))) {
        err = "--arm needs NAME=backface or NAME=net:MASKPATH (NAME: [A-Za-z0-9_.-]+, not full8 or full8_b): " + text;
        return false;
    }
    spec = ArmArg{};
    spec.name = text.substr(0, eq);
    const std::string kind = text.substr(eq + 1);
    if (kind == "backface") {
        spec.kind = ArmArg::Kind::Backface;
        return true;
    }
    if (kind.rfind("net:", 0) == 0) {
        spec.maskPath = kind.substr(std::string("net:").size());
        if (spec.maskPath.empty()) {
            err = "--arm " + spec.name + " net needs a mask path";
            return false;
        }
        spec.kind = ArmArg::Kind::Net;
        return true;
    }
    err = "--arm " + spec.name + ": unknown kind (use backface or net:MASKPATH)";
    return false;
}

// A mask is one byte per entry x group, row-major, each 0 or 1 (1 = remove the group), as idea 79 writes it.
bool ParseMaskBytes(const std::string& bytes, std::size_t expected, std::vector<std::uint8_t>& out, std::string& err) {
    if (bytes.size() != expected) {
        err = "mask has " + std::to_string(bytes.size()) + " bytes, expected " + std::to_string(expected);
        return false;
    }
    out.assign(bytes.size(), 0);
    for (std::size_t i = 0; i < bytes.size(); ++i) {
        const auto v = static_cast<std::uint8_t>(bytes[i]);
        if (v > 1) {
            err = "mask byte " + std::to_string(i) + " is not 0 or 1";
            return false;
        }
        out[i] = v;
    }
    return true;
}

bool ReadMaskFile(const std::string& path, std::size_t expected, std::vector<std::uint8_t>& out, std::string& err) {
    std::ifstream in(path, std::ios::binary);
    if (!in) {
        err = "cannot open mask " + path;
        return false;
    }
    const std::string bytes((std::istreambuf_iterator<char>(in)), std::istreambuf_iterator<char>());
    if (!ParseMaskBytes(bytes, expected, out, err)) {
        err = "mask " + path + ": " + err;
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

// ---- mesh ----------------------------------------------------------------------------------------------

// Canonical bunny when \p meshArg is empty (SHA-256 verified, as idea 79's tool does); otherwise the OBJ at that path.
bool LoadMesh(const std::string& meshArg, nosp::render::MeshLoadResult& out) {
    std::string meshPath = meshArg;
    if (meshPath.empty()) {
        meshPath = nosp::render::ResolveBunnyAssetPath();
        if (meshPath.empty()) {
            std::fprintf(stderr, "%s canonical mesh not found: %s\n", kTag, nosp::render::kBunnyAssetRelativePath);
            return false;
        }
        std::string sha;
        std::string shaErr;
        if (!nosp::spatial::ComputeFileSha256Hex(meshPath, sha, &shaErr) || sha != nosp::render::kBunnyAssetSha256) {
            std::fprintf(stderr, "%s refusing an unverified canonical bunny at %s\n", kTag, meshPath.c_str());
            return false;
        }
    }
    out = nosp::render::LoadObjMesh(meshPath);
    if (!out.ok || out.mesh.Empty()) {
        std::fprintf(stderr, "%s mesh has no usable triangles: %s\n", kTag, meshPath.c_str());
        return false;
    }
    return true;
}

// ---- the removal plan (CPU only) -----------------------------------------------------------------------

/// One kept mesh: the full mesh (slots 0 and 1) or one arm's kept triangles of one entry. Each slot is one tree.
struct Slot {
    std::string label;                 ///< "full8", "full8_b", or the arm that first asked for this mesh
    std::int32_t entry = -1;           ///< bucket entry, -1 for the two full meshes
    std::size_t kept = 0;              ///< triangles in the tree
    std::vector<std::uint8_t> removed; ///< per triangle, 1 = removed; empty for the full meshes
};

struct Plan {
    std::vector<Slot> slots;                       ///< slot 0 = full8, slot 1 = full8_b
    std::vector<std::vector<std::size_t>> armSlot; ///< per entry, per user arm: the slot it draws
};

/// Per entry and arm: MarkBackfaceRemoval, then for a net arm AddGroupRemoval with that entry's mask row, then
/// ApplyBallVeto, as idea 79's BuildEntries. An entry that removes nothing or everything uses the full mesh (slot 0).
/// Identical masks within one entry share one slot.
void BuildPlan(std::span<const Triangle> tris, const Topology& topo, const Groups& groups, const Bucket& bucket,
               const std::vector<ArmArg>& arms, Plan& plan) {
    const std::size_t triCount = tris.size();
    const std::size_t entryCount = bucket.entries.size();
    const std::size_t groupCount = groups.desc.size();

    plan.slots.clear();
    plan.slots.push_back(Slot{ "full8", -1, triCount, {} });
    plan.slots.push_back(Slot{ "full8_b", -1, triCount, {} });
    plan.armSlot.assign(entryCount, std::vector<std::size_t>(arms.size(), 0));

    std::vector<std::vector<std::uint8_t>> masks(arms.size());
    for (std::size_t e = 0; e < entryCount; ++e) {
        const BucketEntry& be = bucket.entries[e];
        for (std::size_t a = 0; a < arms.size(); ++a) {
            const ArmArg& arm = arms[a];
            std::vector<std::uint8_t>& mask = masks[a];
            mask.assign(triCount, 0);
            MarkBackfaceRemoval(tris, topo.closedTriangle, be.centre, be.radius, mask);
            if (arm.kind == ArmArg::Kind::Net) {
                AddGroupRemoval(groups, std::span<const std::uint8_t>(arm.removeGroup).subspan(e * groupCount, groupCount),
                                mask);
            }
            ApplyBallVeto(topo, be.centre, be.radius, mask);
            const auto removed = static_cast<std::size_t>(std::count(mask.begin(), mask.end(), std::uint8_t{ 1 }));
            if (removed == 0 || removed == triCount) {
                plan.armSlot[e][a] = 0; // the full mesh, as idea 79's fallback
                continue;
            }
            std::size_t slot = 0;
            for (std::size_t b = 0; b < a && slot == 0; ++b) {
                if (plan.armSlot[e][b] != 0 && masks[b] == mask) slot = plan.armSlot[e][b];
            }
            if (slot == 0) {
                slot = plan.slots.size();
                plan.slots.push_back(Slot{ arm.name, static_cast<std::int32_t>(e), triCount - removed, mask });
            }
            plan.armSlot[e][a] = slot;
        }
    }
}

/// The kept triangles as nine floats each (v0, v1, v2, each x, y, z), in triangle order. An empty \p removed keeps all.
std::vector<float> KeptFloats(std::span<const Triangle> tris, std::span<const std::uint8_t> removed) {
    std::vector<float> xyz;
    xyz.reserve(tris.size() * 9);
    for (std::size_t t = 0; t < tris.size(); ++t) {
        if (!removed.empty() && removed[t] != 0) continue;
        for (const Vector3 v : { tris[t].v0, tris[t].v1, tris[t].v2 }) xyz.insert(xyz.end(), { v.x, v.y, v.z });
    }
    return xyz;
}

// ---- order (idea 80's rule, copied) --------------------------------------------------------------------

/// Fills \p order with 0..n-1 in a random order (Fisher-Yates).
void ShuffleIndices(std::mt19937& rng, std::vector<std::size_t>& order) {
    std::iota(order.begin(), order.end(), std::size_t{ 0 });
    for (std::size_t i = order.size(); i > 1; --i) std::swap(order[i - 1], order[rng() % i]);
}

/// One round's draw order: a shuffle, redrawn until no two draws of one tree are adjacent, counting the draw timed last
/// before the round. \p keys holds each draw's tree; \p previous is that last tree, or kNoTree when there is none.
std::vector<std::size_t> DrawOrder(std::mt19937& rng, std::span<const int> keys, int previous) {
    const std::size_t n = keys.size();
    std::vector<std::size_t> order(n);
    for (int attempt = 0; attempt < kMaxOrderDraws; ++attempt) {
        ShuffleIndices(rng, order);
        bool ok = keys[order[0]] != previous;
        for (std::size_t k = 1; ok && k < n; ++k) ok = keys[order[k]] != keys[order[k - 1]];
        if (ok) return order;
    }
    throw std::runtime_error("no draw order keeps the draws of one tree apart");
}

// ---- rays and statistics -------------------------------------------------------------------------------

/// Six floats per ray (origin x, y, z, then direction x, y, z), into a buffer reused across views, outside every timed loop.
std::span<const float> RayFloats(std::span<const Ray> rays, std::vector<float>& buffer) {
    buffer.clear();
    for (const Ray& r : rays) {
        buffer.insert(buffer.end(), { r.position.x, r.position.y, r.position.z, r.direction.x, r.direction.y, r.direction.z });
    }
    return buffer;
}

/// Same closest hit: both misses (t < 0), or both hits within kRelTol relative. One miss and one hit differ.
bool SameHit(float a, float b) noexcept {
    const bool missA = a < 0.0f, missB = b < 0.0f;
    if (missA || missB) return missA && missB;
    return std::abs(a - b) <= kRelTol * std::max(std::abs(a), std::abs(b));
}

/// Median of the samples (allocates; outside the timed rounds).
double MedianOf(std::vector<double> v) {
    std::sort(v.begin(), v.end());
    const std::size_t n = v.size();
    return (n % 2 == 1) ? v[n / 2] : 0.5 * (v[n / 2 - 1] + v[n / 2]);
}

struct TimeRow {
    std::uint32_t view = 0;
    std::int32_t entry = -1;
    std::string arm;
    std::size_t kept = 0;
    double median = 0.0;
    double minimum = 0.0;
    std::size_t hits = 0;
};

struct TreeRow {
    std::int32_t entry = -1;
    std::string arm;
    std::size_t kept = 0;
    std::size_t bytes = 0;
    double buildNs = 0.0;
};

struct CheckRow {
    std::uint32_t view = 0;
    std::size_t mismatches = 0;
};

/// The tinybvh and SAH trees of one mesh: the SAH tree is the correctness reference, the TinyTrees are timed.
/// Built with idea 86's settings (bucket, bins, Ct, Ci from the command line, depth 48).
nosp::spatial::ExportInputs MakeInputs(std::span<const Triangle> tris, std::span<const BoundingBox> boxes, std::size_t bucket,
                                       std::size_t bins, float ct, float ci) {
    nosp::spatial::ExportInputs in{};
    in.triangles = tris;
    in.objectBoxes = boxes;
    in.bucketSize = bucket;
    in.maxDepth = 48;
    in.binCount = bins;
    in.traversalCost = ct;
    in.intersectionCost = ci;
    return in;
}

// ---- the run -------------------------------------------------------------------------------------------

int Run(const Args& a, std::span<const Triangle> tris) {
    const std::size_t triCount = tris.size();
    const Topology topo = AnalyseTopology(tris);
    const Groups groups = BuildGroups(tris, topo, a.maxGroup);
    const Bucket bucket = BuildBucket(a.target, a.shells, a.directions, a.margin);
    const std::size_t entryCount = bucket.entries.size();
    const std::size_t groupCount = groups.desc.size();

    std::vector<ArmArg> arms;
    for (const std::string& text : a.armSpecs) {
        ArmArg spec;
        std::string err;
        if (!ParseArmArg(text, spec, err)) {
            std::fprintf(stderr, "%s %s\n", kTag, err.c_str());
            return 2;
        }
        for (const ArmArg& other : arms) {
            if (other.name == spec.name) {
                std::fprintf(stderr, "%s duplicate arm name %s\n", kTag, spec.name.c_str());
                return 2;
            }
        }
        if (spec.kind == ArmArg::Kind::Net && !ReadMaskFile(spec.maskPath, entryCount * groupCount, spec.removeGroup, err)) {
            std::fprintf(stderr, "%s %s\n", kTag, err.c_str());
            return 2;
        }
        arms.push_back(std::move(spec));
    }

    std::vector<nosp::camera::OrbitPose> poses;
    std::string err;
    if (!nosp::spatial::ReadPosesCsv(a.posesPath, poses, err) || poses.empty()) {
        std::fprintf(stderr, "%s cannot read poses %s: %s\n", kTag, a.posesPath.c_str(), err.c_str());
        return 2;
    }
    std::vector<std::uint32_t> rows;
    if (!ReadViewRows(a.viewRowsPath, poses.size(), rows, err)) {
        std::fprintf(stderr, "%s %s\n", kTag, err.c_str());
        return 2;
    }
    // The timed camera is the pose's own camera (as idea 79's PrepareViews); --fovy must name the same field of view.
    for (const std::uint32_t row : rows) {
        if (std::fabs(poses[row].camera.fovy - a.fovy) > 1.0e-3f * a.fovy) {
            std::fprintf(stderr, "%s --fovy %.6g differs from the pose %u camera fovy %.6g\n", kTag,
                         static_cast<double>(a.fovy), row, static_cast<double>(poses[row].camera.fovy));
            return 2;
        }
    }

    Plan plan;
    BuildPlan(tris, topo, groups, bucket, arms, plan);
    std::fprintf(stderr, "%s %zu triangles, %zu groups, %zu entries, %zu arms, %zu trees at most\n", kTag, triCount,
                 groupCount, entryCount, arms.size(), plan.slots.size());

    // Power: a laptop on battery throttles about 3x, so the timing refuses to run unless --allow-battery.
    const int powerStart = nosp::tools::AcLineStatus();
    if (powerStart != 1 && !a.allowBattery) {
        std::fprintf(stderr, "%s power: %s -- refusing to time (about 3x throttling); plug in or pass --allow-battery\n",
                     kTag, powerStart == 0 ? "on battery" : "unknown");
        return 3;
    }

    // The correctness reference: idea 86's default SAH tree over the full mesh, traversed with the same kernel.
    std::vector<BoundingBox> boxes;
    nosp::spatial::ComputeTriangleBounds(tris, boxes);
    nosp::spatial::CountedTree sah;
    {
        const auto r = nosp::spatial::BuildCountedSahTree(MakeInputs(tris, boxes, a.bucket, a.bins, a.ct, a.ci), sah);
        if (!r.ok()) throw std::runtime_error("BuildCountedSahTree: " + r.reason);
    }
    std::string vwhy;
    if (!nosp::spatial::ValidateCountedTree(sah, triCount, &vwhy)) throw std::runtime_error("sah: " + vwhy);
    nosp::spatial::CountedScratch sahScratch;
    sahScratch.Reserve(sah);
    if (!sahScratch.IsReservedFor(sah)) throw std::runtime_error("scratch is not reserved for the SAH tree");

    // One TinyTree per slot, built once before the views (untimed copy, timed Rebuild).
    std::vector<TinyTree> trees;
    trees.reserve(plan.slots.size());
    std::vector<TreeRow> treeRows;
    std::vector<double> samples;
    // Only the slots a timed view uses are built (audit S2): the far cap views touch a few entries of the bucket, and a
    // tree for every entry and arm would hold gigabytes on the larger meshes. An unused slot keeps an empty placeholder.
    std::vector<char> used(plan.slots.size(), 0);
    for (std::size_t s = 0; s < kFullSlots && s < used.size(); ++s) used[s] = 1;
    for (const std::uint32_t row : rows) {
        const std::int32_t e = FindEntry(bucket, poses[row].camera.position);
        if (e >= 0) {
            for (const std::size_t s : plan.armSlot[static_cast<std::size_t>(e)]) used[s] = 1;
        }
    }
    for (std::size_t s = 0; s < plan.slots.size(); ++s) {
        const Slot& slot = plan.slots[s];
        TinyTree& tree = trees.emplace_back(TinyLayout::Wide8);
        if (!used[s]) continue;
        const std::vector<float> xyz = KeptFloats(tris, slot.removed);
        tree.SetVertices(xyz);
        const int reps = s < kFullSlots ? kBuildRepeats : 1;
        samples.clear();
        for (int b = 0; b < reps; ++b) {
            const auto start = Clock::now();
            tree.Rebuild();
            samples.push_back(ElapsedNs(start));
        }
        TreeRow row;
        row.entry = slot.entry;
        row.arm = slot.label;
        row.kept = slot.kept;
        row.bytes = tree.Bytes();
        row.buildNs = MedianOf(samples);
        treeRows.push_back(row);
    }
    std::fprintf(stderr, "%s built %zu trees\n", kTag, trees.size());

    std::vector<Ray> grid;
    std::vector<float> rayFloats, ref, got;
    std::vector<TimeRow> timeRows;
    std::vector<CheckRow> checkRows;
    timeRows.reserve(rows.size() * (arms.size() + kFullSlots));
    checkRows.reserve(rows.size());
    std::mt19937 orderRng(a.orderSeed);
    std::mt19937 rebuildRng(a.orderSeed ^ 0x9E3779B9u);  // the per-view rebuild order, apart from the arm order
    std::uint64_t adjacent = 0;
    float sink = 0.0f; // keeps the timed traversal observable
    const auto clock0 = Clock::now();

    for (const std::uint32_t row : rows) {
        const Camera3D& camera = poses[row].camera;
        const std::int32_t e = FindEntry(bucket, camera.position);
        // A view in no ball draws the full mesh for every arm (slot 0), as idea 79's fallback.
        std::vector<std::size_t> armSlot(arms.size(), 0);
        if (e >= 0) armSlot = plan.armSlot[static_cast<std::size_t>(e)];

        // Units: the distinct trees this view draws, full8 first. Each unit is one tree and one timed draw per round.
        std::vector<std::size_t> units{ 0, 1 };
        for (const std::size_t s : armSlot) {
            if (std::find(units.begin(), units.end(), s) == units.end()) units.push_back(s);
        }
        std::vector<int> keys(units.size());
        for (std::size_t i = 0; i < units.size(); ++i) keys[i] = static_cast<int>(units[i]);

        // Outside timing: this view's rays in each used tree's format, the SAH reference and each unit's hits.
        grid.clear();
        nosp::camera::ViewpointMetricProfiler::GenerateRayGrid(camera, a.rays, 1.0f, grid, 0);
        if (grid.empty()) {
            std::fprintf(stderr, "%s view %u: the ray generator returned no rays\n", kTag, row);
            return 2;
        }
        // Fresh tree copies per view (the gate's rule; idea 90's first full run showed two BVH8 trees built once per mesh
        // reading up to 2.7 % apart): every tree this view traces is rebuilt over its stored vertices, untimed, in an
        // order shuffled from its own stream. Rebuild drops prepared rays, so the rays are prepared after it.
        {
            std::vector<std::size_t> rebuild(units.size());
            std::iota(rebuild.begin(), rebuild.end(), std::size_t{ 0 });
            for (std::size_t i = rebuild.size(); i > 1; --i) std::swap(rebuild[i - 1], rebuild[rebuildRng() % i]);
            for (const std::size_t r : rebuild) trees[units[r]].Rebuild();
        }
        const std::span<const float> floats = RayFloats(grid, rayFloats);
        for (const std::size_t s : units) trees[s].PrepareRays(floats);
        ref.assign(grid.size(), 0.0f);
        for (std::size_t i = 0; i < grid.size(); ++i) {
            ref[i] = nosp::spatial::TraverseCountedTree<false>(sah, tris, grid[i], sahScratch).t;
        }
        got.assign(grid.size(), 0.0f);
        std::vector<std::size_t> unitHits(units.size(), 0);
        CheckRow check;
        check.view = row;
        for (std::size_t k = 0; k < units.size(); ++k) {
            trees[units[k]].TraceTo(got);
            for (std::size_t i = 0; i < got.size(); ++i) {
                if (got[i] >= 0.0f) ++unitHits[k];
                if (k == 0 && !SameHit(got[i], ref[i])) ++check.mismatches;
            }
        }
        checkRows.push_back(check);

        // Timed rounds: warmup untimed, then repeats timed, one TracePass per unit per round.
        std::vector<std::vector<double>> times(units.size(), std::vector<double>(a.repeats, 0.0));
        int previous = kNoTree;
        for (std::uint32_t w = 0; w < a.warmup; ++w) {
            const std::vector<std::size_t> order = DrawOrder(orderRng, keys, previous);
            for (const std::size_t u : order) {
                if (keys[u] == previous) ++adjacent; // DrawOrder keeps this at 0
                previous = keys[u];
                sink += trees[units[u]].TracePass();
            }
        }
        for (std::uint32_t r = 0; r < a.repeats; ++r) {
            const std::vector<std::size_t> order = DrawOrder(orderRng, keys, previous);
            for (const std::size_t u : order) {
                if (keys[u] == previous) ++adjacent; // DrawOrder keeps this at 0
                previous = keys[u];
                const auto start = Clock::now();
                sink += trees[units[u]].TracePass();
                times[u][r] = ElapsedNs(start);
            }
        }

        // Report: full8, full8_b, then each user arm. An arm that drew the full mesh (slot 0) reports entry -1.
        const auto unitOf = [&units](std::size_t slot) {
            return static_cast<std::size_t>(std::find(units.begin(), units.end(), slot) - units.begin());
        };
        const auto emit = [&](const std::string& name, std::int32_t entryColumn, std::size_t slot) {
            const std::size_t u = unitOf(slot);
            TimeRow d;
            d.view = row;
            d.entry = entryColumn;
            d.arm = name;
            d.kept = plan.slots[slot].kept;
            d.median = MedianOf(times[u]);
            d.minimum = *std::min_element(times[u].begin(), times[u].end());
            d.hits = unitHits[u];
            timeRows.push_back(std::move(d));
        };
        emit("full8", -1, 0);
        emit("full8_b", -1, 1);
        for (std::size_t ai = 0; ai < arms.size(); ++ai) {
            const std::size_t slot = armSlot[ai];
            emit(arms[ai].name, slot == 0 ? -1 : e, slot);
        }
    }

    const double seconds = std::chrono::duration<double>(Clock::now() - clock0).count();
    const int powerEnd = nosp::tools::AcLineStatus();
    if (sink == 12345.678f) std::printf("%f\n", static_cast<double>(sink));
    if (powerEnd != 1 && !a.allowBattery) {
        std::fprintf(stderr, "%s power ended %s; the timings are not reported\n", kTag,
                     powerEnd == 0 ? "on battery" : "unknown");
        return 3;
    }

    // PREFIX_time.csv: '#' header (idea 86's key format), then the rows.
    std::string timeCsv = "# nosp_x91_culled_wide_timer v1\n";
    char buf[512];
    timeCsv += std::string("# order=") + kOrderRule + "\n";
    std::snprintf(buf, sizeof buf, "# rays=%u warmup=%u repeats=%u bucket=%zu bins=%zu ct=%.9g ci=%.9g order_seed=%u\n",
                  a.rays, a.warmup, a.repeats, a.bucket, a.bins, static_cast<double>(a.ct), static_cast<double>(a.ci),
                  a.orderSeed);
    timeCsv += buf;
    std::snprintf(buf, sizeof buf, "# power_start=%d power_end=%d allow_battery=%d\n", powerStart, powerEnd,
                  a.allowBattery ? 1 : 0);
    timeCsv += buf;
    std::snprintf(buf, sizeof buf, "# adjacent_same_tree=%llu\n", static_cast<unsigned long long>(adjacent));
    timeCsv += buf;
    std::snprintf(buf, sizeof buf, "# seconds=%.3f\n", seconds);
    timeCsv += buf;
    std::snprintf(buf, sizeof buf, "# triangles=%zu entries=%zu groups=%zu arms=%zu views=%zu trees=%zu\n", triCount,
                  entryCount, groupCount, arms.size(), rows.size(), trees.size());
    timeCsv += buf;
    std::snprintf(buf, sizeof buf, "# target=%.9g,%.9g,%.9g directions=%u max_group=%u margin=%.9g fovy=%.9g\n",
                  static_cast<double>(a.target.x), static_cast<double>(a.target.y), static_cast<double>(a.target.z),
                  a.directions, a.maxGroup, static_cast<double>(a.margin), static_cast<double>(a.fovy));
    timeCsv += buf;
    timeCsv += "view,entry,arm,kept_triangles,median_ns,min_ns,hits\n";
    for (const TimeRow& d : timeRows) {
        std::snprintf(buf, sizeof buf, "%u,%d,%s,%zu,%.1f,%.1f,%zu\n", d.view, d.entry, d.arm.c_str(), d.kept, d.median,
                      d.minimum, d.hits);
        timeCsv += buf;
    }

    std::string treesCsv = "entry,arm,kept_triangles,bytes,build_ns\n";
    for (const TreeRow& t : treeRows) {
        std::snprintf(buf, sizeof buf, "%d,%s,%zu,%zu,%.1f\n", t.entry, t.arm.c_str(), t.kept, t.bytes, t.buildNs);
        treesCsv += buf;
    }

    std::string checkCsv = "view,full8_mismatches\n";
    for (const CheckRow& c : checkRows) {
        std::snprintf(buf, sizeof buf, "%u,%zu\n", c.view, c.mismatches);
        checkCsv += buf;
    }

    if (!WriteText(a.outPrefix + "_time.csv", timeCsv)) return 1;
    if (!WriteText(a.outPrefix + "_trees.csv", treesCsv)) return 1;
    if (!WriteText(a.outPrefix + "_check.csv", checkCsv)) return 1;
    std::fprintf(stderr, "%s done: %zu views, %zu time rows, %zu trees, adjacent %llu\n", kTag, rows.size(), timeRows.size(),
                 trees.size(), static_cast<unsigned long long>(adjacent));
    return 0;
}

// ---- self-check (no file, no window) -------------------------------------------------------------------

/// A bumpy sphere, 768 triangles, deterministic.
std::vector<Triangle> BuiltinMesh() {
    constexpr int kLat = 16, kLon = 24;
    constexpr float kPi = 3.14159265358979f;
    const auto point = [](int i, int j) {
        const float th = kPi * static_cast<float>(i) / static_cast<float>(kLat);
        const float ph = 2.0f * kPi * static_cast<float>(j % kLon) / static_cast<float>(kLon);
        const float r = 1.0f + 0.25f * std::sin(3.0f * th) * std::cos(2.0f * ph) + 0.1f * std::sin(5.0f * ph);
        return Vector3{ r * std::sin(th) * std::cos(ph), 1.4f * r * std::cos(th), r * std::sin(th) * std::sin(ph) };
    };
    std::vector<Triangle> tris;
    for (int i = 0; i < kLat; ++i) {
        for (int j = 0; j < kLon; ++j) {
            tris.push_back(Triangle{ point(i, j), point(i + 1, j), point(i + 1, j + 1) });
            tris.push_back(Triangle{ point(i, j), point(i + 1, j + 1), point(i, j + 1) });
        }
    }
    return tris;
}

int RunToolSelfCheck() {
    int failures = 0;
    const auto expect = [&failures](bool ok, const char* what) {
        if (ok) return;
        ++failures;
        std::fprintf(stderr, "%s self-check FAILED: %s\n", kTag, what);
    };

    // The arm parser: accepted forms, and the rejected ones, including a drive-letter mask path.
    ArmArg spec;
    std::string err;
    expect(ParseArmArg("a=backface", spec, err) && spec.name == "a" && spec.kind == ArmArg::Kind::Backface,
           "NAME=backface is parsed");
    expect(ParseArmArg("b=net:C:/tmp/x.mask", spec, err) && spec.name == "b" && spec.kind == ArmArg::Kind::Net &&
               spec.maskPath == "C:/tmp/x.mask",
           "NAME=net:MASKPATH keeps a drive-letter path");
    expect(!ParseArmArg("=backface", spec, err), "an empty name is rejected");
    expect(!ParseArmArg("c=net:", spec, err), "a net arm without a path is rejected");
    expect(!ParseArmArg("d=other", spec, err), "an unknown kind is rejected");
    expect(!ParseArmArg("full8=backface", spec, err), "the reserved name full8 is rejected");
    expect(!ParseArmArg("full8_b=backface", spec, err), "the reserved name full8_b is rejected");
    expect(!ParseArmArg("bad name=backface", spec, err), "a name with a space is rejected");
    expect(!ParseArmArg("noequals", spec, err), "a missing = is rejected");

    // Mask reading on a tiny in-memory case: 2 entries x 2 groups.
    std::vector<std::uint8_t> out;
    expect(ParseMaskBytes(std::string("\x01\x00\x01\x00", 4), 4, out, err) &&
               out == std::vector<std::uint8_t>({ 1, 0, 1, 0 }),
           "a 2 x 2 mask is read row-major");
    expect(!ParseMaskBytes(std::string("\x01\x00\x01", 3), 4, out, err), "a short mask is rejected");
    expect(!ParseMaskBytes(std::string("\x01\x02\x01\x00", 4), 4, out, err), "a mask byte other than 0 or 1 is rejected");

    // The order rule over many rounds, for distinct and repeated keys: each round is a permutation, no two draws of one
    // tree are adjacent, including across rounds, and the first draw of a round never repeats the last of the previous.
    std::mt19937 rng(20261118u);
    for (const std::vector<int>& keys : { std::vector<int>{ 0, 1 }, std::vector<int>{ 0, 1, 2 },
                                          std::vector<int>{ 0, 1, 2, 3, 4 }, std::vector<int>{ 7, 7, 8, 9 } }) {
        const std::size_t n = keys.size();
        constexpr int kRounds = 20000;
        int previous = kNoTree;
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
        expect(allPermutations, "every round is a permutation of the draws");
        expect(allApart, "no two draws of one tree are adjacent, across rounds too");
    }

    // The kept-mesh floats: nine per kept triangle, and a removed triangle is left out.
    const std::vector<Triangle> tris = BuiltinMesh();
    std::vector<std::uint8_t> removed(tris.size(), 0);
    removed[0] = 1;
    expect(KeptFloats(tris, {}).size() == tris.size() * 9, "a full mesh keeps nine floats per triangle");
    expect(KeptFloats(tris, removed).size() == (tris.size() - 1) * 9, "a removed triangle is left out of the kept floats");

    // Full8 agrees with the SAH tree on the closest hit of nearly every ray, for a few cameras of the built-in sphere.
    std::vector<BoundingBox> boxes;
    nosp::spatial::ComputeTriangleBounds(tris, boxes);
    nosp::spatial::CountedTree sah;
    try {
        const auto r = nosp::spatial::BuildCountedSahTree(MakeInputs(tris, boxes, 4, 16, 1.0f, 1.2f), sah);
        if (!r.ok()) throw std::runtime_error("BuildCountedSahTree: " + r.reason);
    } catch (const std::exception& e) {
        std::fprintf(stderr, "%s self-check: %s\n", kTag, e.what());
        return 2;
    }
    nosp::spatial::CountedScratch scratch;
    scratch.Reserve(sah);
    expect(scratch.IsReservedFor(sah), "the SAH scratch is reserved for its tree");
    TinyTree full8(TinyLayout::Wide8);
    const std::vector<float> xyz = KeptFloats(tris, {});
    full8.Build(xyz);

    const Vector3 dirs[3] = { { 1.0f, 0.3f, 0.2f }, { -0.4f, 1.0f, 0.5f }, { 0.2f, -0.6f, -1.0f } };
    std::size_t totalHits = 0;
    std::vector<Ray> grid;
    std::vector<float> rayFloats, ref, got;
    for (const Vector3& d : dirs) {
        const float len = std::sqrt(d.x * d.x + d.y * d.y + d.z * d.z);
        Camera3D cam{};
        cam.position = Vector3{ 4.0f * d.x / len, 4.0f * d.y / len, 4.0f * d.z / len };
        cam.target = Vector3{ 0.0f, 0.0f, 0.0f };
        cam.up = Vector3{ 0.0f, 1.0f, 0.0f };
        cam.fovy = 45.0f;
        cam.projection = 0;
        grid.clear();
        nosp::camera::ViewpointMetricProfiler::GenerateRayGrid(cam, 32, 1.0f, grid, 0);
        full8.PrepareRays(RayFloats(grid, rayFloats));
        ref.assign(grid.size(), 0.0f);
        got.assign(grid.size(), 0.0f);
        for (std::size_t i = 0; i < grid.size(); ++i) {
            ref[i] = nosp::spatial::TraverseCountedTree<false>(sah, tris, grid[i], scratch).t;
        }
        full8.TraceTo(got);
        std::size_t bad = 0;
        for (std::size_t i = 0; i < grid.size(); ++i) {
            totalHits += (got[i] >= 0.0f) ? 1 : 0;
            bad += SameHit(got[i], ref[i]) ? 0 : 1;
        }
        if (bad > 1) std::fprintf(stderr, "%s self-check: full8 differs from the SAH tree on %zu rays\n", kTag, bad);
        expect(bad <= 1, "full8's closest hits differ from the SAH tree on more than one ray of a camera");
    }
    expect(totalHits > 0, "no ray hit the built-in mesh");

    std::fprintf(stderr, "%s self-check: %zu hits over three cameras, %d failure(s)\n", kTag, totalHits, failures);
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
        return Run(args, std::span<const Triangle>{ mesh.mesh.triangles });
    } catch (const std::exception& e) {
        std::fprintf(stderr, "%s %s\n", kTag, e.what());
        return 2;
    }
}
