// nosp_x147_table_normal_bins - idea 147 (owner 2026-11-17): idea 121 fixed. Idea 145's table draw (a precomputed table
// strip of hidden groups, merged ranges of one resident buffer) plus NORMAL-BIN ranges: inside every kept group the
// triangles are sorted into K direction bins at build time, and per frame the bins whose whole normal cone faces away from
// the camera are not sent to the GPU. Gated against the whole mesh with the GPU's hardware back-face culling.
// Idea 145's tool (itself idea 121's), copied and renamed. Plan: .ignore/implementation/plan_one_mesh_table_normal_bins.md.
// Geometry (topology, groups, back-face and ball veto): idea 79's sources, compiled by path, never copied.
//
//   nosp_x147_table_normal_bins --self-check
//   nosp_x147_table_normal_bins [--mode draw] [--mesh OBJ] --max-group N --poses CSV --view-rows FILE --out PREFIX
//                        [--width W] [--height H] --fovy F --warmup W --repeats R --draws N [--live-draws N]
//                        --order-seed S [--bins 1|6|8] [--bins-open-always 0|1] [--prep-repeats N]
//                        [--arm NAME=mask:PATH | --arm NAME=bins:PATH | --arm NAME=backface_point |
//                         --arm NAME=cells:PATH | --arm NAME=live[:K] | --arm NAME=copies:PATH]...
//                        [--no-discrete] [--allow-battery]
//
// The full mesh is welded once (exact float bits, as idea 79's topology) and its triangles are ordered by idea 79's group, so
// each group is one contiguous index range (GroupRange). full and full_b are two separate resident uploads of it (the A/A
// control and the gate's baseline), each drawn whole with one glDrawElements. Hardware back-face culling is on in every draw
// of every unit (except the live arms' box queries), so no arm changes the picture's front faces.
//
// Every draw iteration of every unit starts with glClear(GL_DEPTH_BUFFER_BIT) inside the timed region.
//
// Arm kinds:
//   mask:PATH    (idea 145's table arm, unchanged) the one shared buffer of full. PATH is a (views x G) uint8 file, 1 = draw
//                the group. Per view the groups marked 1 become draw ranges, adjacent ranges merged, one glMultiDrawElements.
//                The ranges are built before the view's timing (the table's answer is precomputed).
//   bins:PATH    (NEW, this idea's arm) the same mask file. Its own resident index buffer on full's vertex buffer: the same
//                groups in the same order, but inside a group the triangles are sorted by normal bin (--bins K: 1 = the group
//                is one bin, 6 = dominant axis and sign, 8 = octant of the normal), then an always-drawn tail (degenerate
//                triangles; with --bins-open-always 1 also the triangles of open components). Every bin and every group has
//                a normal cone and a bounding sphere, built once. PER DRAW ITERATION, INSIDE THE TIMED REGION (CPU and GPU
//                timers both running): every group is classed all-back / all-front / mixed from its cone (SSE2, 4 groups
//                at a time), then the kept groups are walked: all-front = the whole group range, all-back = its always
//                tail only, mixed = each bin that is not all-back, plus the tail; adjacent ranges merged; one
//                glMultiDrawElements. No index upload per frame. A bin is all-back only when
//                    dot(a, d) cos(T) + |d - dot(a, d) a| sin(T) + r < -margin,   d = eye - sphere centre,
//                with a the cone axis, T its half-angle (padded by 1e-3 rad), r the sphere radius (padded): then every
//                triangle of the bin is back-facing for the eye, wherever it lies in the sphere (conservative: a front-facing
//                triangle is never dropped). kept_triangles is the triangles sent to the GPU, ranges the merged ranges.
//   backface_point, cells:PATH   idea 121's exact CPU back-face arms (the whole mesh, or the mask's groups), unchanged
//                except that their per-view CPU build + index upload is now TIMED (--prep-repeats N samples, the median is
//                the row's prep_ns): idea 121 did that work before the timer, so it cost nothing.
//   live, live:K, copies:PATH    idea 145's / idea 121's, unchanged (not used by this idea's flow).
// A view where any mask, bins, copies, cells or back-face arm keeps nothing is skipped in every arm (equally) and listed in
// the header's skipped_rows.
//
// Draw mode writes PREFIX_draw.csv (columns view,entry,arm,kept_triangles,median_ns,min_ns,ranges,cpu_ns,queries,
// visible_groups,prep_ns; the times are PER DRAW ITERATION: the GPU query time of the N iterations of a unit, divided by N,
// and the CPU steady_clock time around the same work, divided by N; prep_ns is per view, 0 for arms without per-view
// preparation), PREFIX_upload.csv (entry,arm,kept_triangles,upload_ns) and PREFIX_cpu.csv (view,arm,cpu_ns). The header
// carries bytes_NAME and peak_bytes_NAME per unit, live_draws, bins, bins_open_always, prep_repeats, bin_ranges
// (non-empty bins) and always_triangles.
//
// Round order: idea 80's rule, one std::mt19937 stream seeded by --order-seed, redrawn until no unit is drawn twice in a row,
// including across rounds. Exit codes: 0 ok, 1 write failure, 2 usage or input error, 3 not on AC power without
// --allow-battery. --no-discrete only records the request in the header (the discrete-GPU exports are compiled in).

#include "x79_contract.hpp"

#include "x147_gl.hpp"

#include "PowerStatus.hpp"
#include "nosp/camera/OrbitRig.hpp"
#include "nosp/render/MeshAsset.hpp"
#include "nosp/spatial/DatasetProvenance.hpp"
#include "nosp/spatial/StructureExporters.hpp"

#include "raylib.h"
#include "rlgl.h"

#include <algorithm>
#include <array>
#include <bit>
#include <chrono>
#include <cmath>
#include <cstddef>
#include <cstdint>
#include <cstdio>
#include <cstdlib>
#include <cstring>
#include <emmintrin.h>
#include <exception>
#include <fstream>
#include <initializer_list>
#include <iterator>
#include <limits>
#include <map>
#include <memory>
#include <numeric>
#include <random>
#include <set>
#include <span>
#include <stdexcept>
#include <string>
#include <utility>
#include <vector>

using namespace nosp::x79;

// Hybrid-graphics hints, as idea 100: read by the NVIDIA and AMD drivers when the exe starts. Compiled in only when CMake sets
// NOSP_X147_DISCRETE_EXPORTS to 1, which is the default.
#if !defined(NOSP_X147_DISCRETE_EXPORTS)
#define NOSP_X147_DISCRETE_EXPORTS 0
#endif
#if NOSP_X147_DISCRETE_EXPORTS && defined(_WIN32)
extern "C" {
__declspec(dllexport) unsigned long NvOptimusEnablement = 1;
__declspec(dllexport) int AmdPowerXpressRequestHighPerformance = 1;
}
constexpr int kDiscreteExportsCompiled = 1;
#else
constexpr int kDiscreteExportsCompiled = 0;
#endif

namespace {

constexpr const char* kTag = "[x147_table_normal_bins]";
constexpr int kNoUnit = -3;          // no draw was timed before this round
constexpr int kFullEntry = -1;       // entry column of the two full arms
constexpr int kPerViewEntry = -2;    // entry column of the per-view arms (mask, live, copies, backface_point)
constexpr std::size_t kFirstArm = 2; // units 0, 1 are full and full_b, the user arms follow (idea 121's full_copy dropped)
/// A box grows by this share of its diagonal on every side, so a flat box still rasterises (idea 101's kBoxPadRel).
constexpr float kBoxPadRel = 1.0e-4f;
constexpr std::uint32_t kBoxCorners = 8;
constexpr std::uint32_t kBoxIndices = 36;
constexpr std::size_t kRangeEntryBytes = 8; // one (first, count) pair of uint32 per group: the range table of the mask arm
constexpr int kMaxOrderDraws = 10000;
constexpr std::uint32_t kMaxSide = 8192;

// ---- arguments -----------------------------------------------------------------------------------------

enum class ArmKind { Mask, Copies, BackfacePoint, CellsBackface, Live, Bins };

struct ArmArg {
    std::string name;
    ArmKind kind = ArmKind::Mask;
    std::string maskPath;            ///< Mask and Copies
    std::vector<std::uint8_t> keep;  ///< Mask, Copies and CellsBackface: views x groups, row-major, 1 = draw the group
    std::uint32_t cluster = 1;       ///< Live: K consecutive groups per query
};

struct Args {
    bool selfCheck = false;
    bool noDiscrete = false;
    bool allowBattery = false;
    std::set<std::string> given; ///< every value flag that appeared, for the required-argument checks
    std::string mode = "draw";   ///< draw only (kept for the idea 100 command line)
    std::string meshPath;
    std::uint32_t maxGroup = 0;
    std::string posesPath;
    std::string viewRowsPath;
    std::string outPrefix;
    std::uint32_t width = 1024;
    std::uint32_t height = 1024;
    float fovy = 0.0f;
    std::uint32_t warmup = 0;
    std::uint32_t repeats = 0;
    std::uint32_t draws = 0; ///< N draws of the unit inside one timer query (required, >= 1)
    std::uint32_t liveDraws = 0; ///< N draw iterations of a live arm per timer query (0 = --draws)
    std::uint32_t orderSeed = 0;
    std::uint32_t bins = 8;        ///< normal bins per group of a bins arm: 1, 6 or 8
    std::uint32_t openAlways = 1;  ///< 1: triangles of open components go to the always-drawn tail
    std::uint32_t prepRepeats = 1; ///< timed samples of a back-face arm's per-view CPU build + upload
    std::vector<std::string> armSpecs;
};

void Usage() {
    std::fprintf(stderr,
                 "usage: nosp_x147_table_normal_bins --self-check\n"
                 "       nosp_x147_table_normal_bins [--mode draw] [--mesh OBJ] --max-group N --poses CSV --view-rows FILE\n"
                 "                        --out PREFIX [--width W] [--height H] --fovy F --warmup W --repeats R --draws N\n"
                 "                        [--live-draws N] --order-seed S [--bins 1|6|8] [--bins-open-always 0|1]\n"
                 "                        [--prep-repeats N] [--arm NAME=mask:MASKPATH | --arm NAME=bins:MASKPATH |\n"
                 "                         --arm NAME=backface_point | --arm NAME=cells:MASKPATH | --arm NAME=live[:K] |\n"
                 "                         --arm NAME=copies:MASKPATH]... [--no-discrete] [--allow-battery]\n"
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
    if (flag == "--mode") {
        a.mode = v;
        return true;
    }
    if (flag == "--mesh") { a.meshPath = v; return true; }
    if (flag == "--poses") { a.posesPath = v; return true; }
    if (flag == "--view-rows") { a.viewRowsPath = v; return true; }
    if (flag == "--out") { a.outPrefix = v; return true; }
    if (flag == "--arm") { a.armSpecs.push_back(v); return true; }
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
    if (flag == "--bins-open-always") {
        if (u > 1) return Bad(flag, "0 or 1");
        a.openAlways = u;
        return true;
    }
    if (flag == "--bins") {
        if (u != 1 && u != 6 && u != 8) return Bad(flag, "1, 6 or 8");
        a.bins = u;
        return true;
    }
    if (u == 0) return Bad(flag, "an integer > 0");
    if (flag == "--max-group") a.maxGroup = u;
    else if (flag == "--repeats") a.repeats = u;
    else if (flag == "--draws") a.draws = u;
    else if (flag == "--live-draws") a.liveDraws = u;
    else if (flag == "--prep-repeats") a.prepRepeats = u;
    else if (flag == "--width") {
        if (u > kMaxSide) return Bad(flag, "an integer in 1..8192");
        a.width = u;
    }
    else if (flag == "--height") {
        if (u > kMaxSide) return Bad(flag, "an integer in 1..8192");
        a.height = u;
    }
    else return Bad(flag, "a known flag");
    return true;
}

bool ParseArgs(int argc, char** argv, Args& a) {
    static const char* const kValueFlags[] = {
        "--mode", "--mesh", "--max-group", "--poses", "--view-rows", "--out", "--width", "--height", "--fovy", "--warmup",
        "--repeats", "--draws", "--live-draws", "--order-seed", "--arm", "--bins", "--bins-open-always", "--prep-repeats"};
    for (int i = 1; i < argc; ++i) {
        const std::string arg = argv[i];
        if (arg == "--help" || arg == "-h") return false;
        if (arg == "--self-check") { a.selfCheck = true; continue; }
        if (arg == "--no-discrete") { a.noDiscrete = true; continue; }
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
    if (a.mode != "draw") {
        std::fprintf(stderr, "%s --mode needs draw\n", kTag);
        return false;
    }
    bool ok = true;
    for (const char* f : {"--max-group", "--poses", "--view-rows", "--out", "--fovy", "--warmup", "--repeats", "--draws",
                          "--order-seed"}) {
        ok = Need(a, f) && ok;
    }
    return ok;
}

// NAME=mask:MASKPATH | NAME=copies:MASKPATH | NAME=backface_point. NAME is [A-Za-z0-9_.-]+ and not one of the two reserved
// units (full, full_b).
bool NameIsValid(const std::string& name) {
    return !name.empty() && name != "full" && name != "full_b" && name != "full_copy" &&
           std::all_of(name.begin(), name.end(), [](char c) {
               return (c >= 'a' && c <= 'z') || (c >= 'A' && c <= 'Z') || (c >= '0' && c <= '9') || c == '_' ||
                      c == '-' || c == '.';
           });
}

bool ParseArmArg(const std::string& text, ArmArg& spec, std::string& err) {
    const std::size_t eq = text.find('=');
    if (eq == std::string::npos || !NameIsValid(text.substr(0, eq))) {
        err = "--arm needs NAME=mask:MASKPATH, NAME=live[:K], NAME=copies:MASKPATH or NAME=backface_point (NAME: [A-Za-z0-9_.-]+, not "
              "full or full_b): " + text;
        return false;
    }
    spec = ArmArg{};
    spec.name = text.substr(0, eq);
    const std::string kind = text.substr(eq + 1);
    if (kind == "live" || kind.rfind("live:", 0) == 0) {
        spec.kind = ArmKind::Live;
        spec.cluster = 1;
        if (kind.size() > 4) {
            std::uint32_t k = 0;
            if (!ParseU32(kind.substr(5), k) || k == 0) {
                err = "--arm " + spec.name + ": live:K needs an integer K >= 1";
                return false;
            }
            spec.cluster = k;
        }
        return true;
    }
    if (kind == "backface_point") {
        spec.kind = ArmKind::BackfacePoint;
        return true;
    }
    if (kind.rfind("mask:", 0) == 0) {
        spec.maskPath = kind.substr(std::string("mask:").size());
        if (spec.maskPath.empty()) {
            err = "--arm " + spec.name + " mask needs a mask path";
            return false;
        }
        spec.kind = ArmKind::Mask;
        return true;
    }
    if (kind.rfind("bins:", 0) == 0) {
        spec.maskPath = kind.substr(std::string("bins:").size());
        if (spec.maskPath.empty()) {
            err = "--arm " + spec.name + " bins needs a mask path";
            return false;
        }
        spec.kind = ArmKind::Bins;
        return true;
    }
    if (kind.rfind("copies:", 0) == 0) {
        spec.maskPath = kind.substr(std::string("copies:").size());
        if (spec.maskPath.empty()) {
            err = "--arm " + spec.name + " copies needs a mask path";
            return false;
        }
        spec.kind = ArmKind::Copies;
        return true;
    }
    if (kind.rfind("cells:", 0) == 0) {
        spec.maskPath = kind.substr(std::string("cells:").size());
        if (spec.maskPath.empty()) {
            err = "--arm " + spec.name + " cells needs a mask path";
            return false;
        }
        spec.kind = ArmKind::CellsBackface;
        return true;
    }
    err = "--arm " + spec.name + ": unknown kind (use mask:MASKPATH, bins:MASKPATH, live[:K], copies:MASKPATH, cells:MASKPATH or backface_point)";
    return false;
}

// A mask is one byte per row x group, row-major, each 0 or 1 (1 = draw the group).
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

// ---- the layout (CPU only, before any window) ----------------------------------------------------------

/// One group's slice of the draw-ordered index list: first index and index count (3 per triangle), first triangle in draw
/// order and triangle count.
struct GroupRange {
    std::uint32_t firstIndex = 0;
    std::uint32_t indexCount = 0;
    std::uint32_t firstTriangle = 0;
    std::uint32_t triangles = 0;
};

/// The triangles in draw order: each group is one run, ascending triangle id within a group.
struct Layout {
    std::vector<std::uint32_t> order;  ///< per draw position, the triangle id
    std::vector<GroupRange> groups;    ///< per group
};

Layout BuildLayout(const Groups& groups) {
    Layout out;
    const std::size_t n = groups.groupOf.size();
    const std::size_t groupCount = groups.desc.size();
    std::vector<std::uint32_t> counts(groupCount, 0);
    for (const std::uint32_t g : groups.groupOf) ++counts[g];

    out.groups.assign(groupCount, GroupRange{});
    std::vector<std::uint32_t> cursor(groupCount, 0);
    std::uint32_t firstTriangle = 0;
    for (std::size_t g = 0; g < groupCount; ++g) {
        GroupRange& r = out.groups[g];
        r.firstTriangle = firstTriangle;
        r.triangles = counts[g];
        r.firstIndex = 3 * firstTriangle;
        r.indexCount = 3 * counts[g];
        cursor[g] = firstTriangle;
        firstTriangle += counts[g];
    }
    out.order.assign(n, 0);
    for (std::size_t t = 0; t < n; ++t) {
        out.order[cursor[groups.groupOf[t]]++] = static_cast<std::uint32_t>(t);
    }
    return out;
}

/// Positions (3 floats per vertex) and indices (3 per triangle, into the positions) of one uploadable mesh.
struct IndexedMesh {
    std::vector<float> positions;
    std::vector<std::uint32_t> indices;
};

/// Welds the vertices of the triangles of \p order (triangle ids, in draw order) by exact float bits, as idea 79's topology
/// does, and writes the index list in that order. Clears \p mesh first; its capacity is kept by the caller's reserve.
void WeldTriangles(std::span<const Triangle> tris, std::span<const std::uint32_t> order, IndexedMesh& mesh) {
    mesh.positions.clear();
    mesh.indices.clear();
    mesh.indices.reserve(3 * order.size());
    std::map<std::array<std::uint32_t, 3>, std::uint32_t> ids;
    for (const std::uint32_t t : order) {
        const Vector3 p[3] = { tris[t].v0, tris[t].v1, tris[t].v2 };
        for (const Vector3& v : p) {
            const std::array<std::uint32_t, 3> key = { std::bit_cast<std::uint32_t>(v.x),
                                                        std::bit_cast<std::uint32_t>(v.y),
                                                        std::bit_cast<std::uint32_t>(v.z) };
            auto it = ids.find(key);
            if (it == ids.end()) {
                it = ids.emplace(key, static_cast<std::uint32_t>(ids.size())).first;
                mesh.positions.push_back(v.x);
                mesh.positions.push_back(v.y);
                mesh.positions.push_back(v.z);
            }
            mesh.indices.push_back(it->second);
        }
    }
}

std::uint64_t MeshBytes(const IndexedMesh& mesh) noexcept {
    return static_cast<std::uint64_t>(mesh.positions.size() * sizeof(float) +
                                      mesh.indices.size() * sizeof(std::uint32_t));
}

/// The draw ranges of one view: the element ranges of the groups its row keeps, in draw order, adjacent ranges merged.
/// counts is glMultiDrawElements' count array (indices), offsets the byte offset of each range in the element buffer.
struct RangeList {
    std::vector<int> counts;
    std::vector<const void*> offsets;
};

void PushRange(RangeList& out, std::uint32_t firstIndex, std::uint32_t indexCount) {
    out.counts.push_back(static_cast<int>(indexCount));
    out.offsets.push_back(reinterpret_cast<const void*>(static_cast<std::uintptr_t>(firstIndex) * sizeof(std::uint32_t)));
}

/// Fills \p out with the ranges of the groups marked 1 in \p keep (one entry per group), and \p kept with their triangle
/// count. Returns the number of ranges. Reserve out to the group count first: nothing is allocated here.
std::size_t BuildRanges(std::span<const std::uint8_t> keep, std::span<const GroupRange> groups, RangeList& out,
                        std::size_t& kept) {
    out.counts.clear();
    out.offsets.clear();
    kept = 0;
    bool open = false;
    std::uint32_t runFirst = 0;
    std::uint32_t runCount = 0;
    for (std::size_t g = 0; g < groups.size(); ++g) {
        if (keep[g] == 0) continue;
        const GroupRange& r = groups[g];
        kept += r.triangles;
        if (open && runFirst + runCount == r.firstIndex) {
            runCount += r.indexCount;
            continue;
        }
        if (open) PushRange(out, runFirst, runCount);
        runFirst = r.firstIndex;
        runCount = r.indexCount;
        open = true;
    }
    if (open) PushRange(out, runFirst, runCount);
    return out.counts.size();
}

// ---- normal bins (CPU only): the layout, the cones, the per-frame side test and the range walk -----------

constexpr double kConePadRad = 1.0e-3;    ///< every cone half-angle grows by this (0.057 degrees)
constexpr double kConeMinCos = 0.02;      ///< a padded cone wider than about 88.85 degrees can never be all-back
constexpr double kSpherePadRel = 1.0e-5;  ///< every sphere radius grows by this share
constexpr float kSideMarginRel = 1.0e-5f; ///< a side test must clear zero by this share of |x| + y + r
constexpr std::uint8_t kSideBack = 0;     ///< every triangle of the cone is back-facing for the eye
constexpr std::uint8_t kSideFront = 1;    ///< every triangle of the cone is front-facing for the eye
constexpr std::uint8_t kSideMixed = 2;    ///< not proven either way

/// A normal cone on a bounding sphere: every triangle it stands for has its unit normal within the half-angle T of the
/// axis and all its points inside the sphere. The default cone can never be all-back or all-front (cos 0, sin 1, an
/// infinite radius): the always-drawn kind.
struct BinCone {
    float cx = 0.0f, cy = 0.0f, cz = 0.0f;
    float ax = 0.0f, ay = 0.0f, az = 1.0f;
    float cosT = 0.0f, sinT = 1.0f;
    float r = std::numeric_limits<float>::infinity();
};

/// The side of the eye (ex, ey, ez) for every triangle of \p c. With d = eye - centre, x = dot(a, d) and y the length of d's
/// part across the axis, the largest dot(n, eye - p) over the cone's normals n and the sphere's points p is at most
/// x cos T + y sin T + r, the smallest at least x cos T - y sin T - r. Back only when the first is below zero by a margin
/// (a triangle is back-facing when dot(n, eye - p) <= 0 for a point p of its plane): conservative, never the reverse.
/// The operation order is fixed and is the one of ClassifyGroups, so both give the same class.
inline std::uint8_t ConeSide(const BinCone& c, float ex, float ey, float ez) noexcept {
    const float dx = ex - c.cx;
    const float dy = ey - c.cy;
    const float dz = ez - c.cz;
    const float x = (c.ax * dx + c.ay * dy) + c.az * dz;
    const float px = dx - x * c.ax;
    const float py = dy - x * c.ay;
    const float pz = dz - x * c.az;
    const float y = std::sqrt((px * px + py * py) + pz * pz);
    const float xc = x * c.cosT;
    const float ys = y * c.sinT;
    const float m = kSideMarginRel * ((std::fabs(x) + y) + c.r);
    if ((xc + ys) + c.r < -m) return kSideBack;
    if ((xc - ys) - c.r > m) return kSideFront;
    return kSideMixed;
}

/// The cones of all groups as nine float arrays (structure of arrays, padded with default cones to a multiple of 4), for
/// the 4-wide test.
struct ConeTable {
    std::vector<float> cx, cy, cz, ax, ay, az, cosT, sinT, r;
    std::size_t count = 0; ///< real cones; the arrays hold Padded() entries

    void Push(const BinCone& c) {
        cx.push_back(c.cx); cy.push_back(c.cy); cz.push_back(c.cz);
        ax.push_back(c.ax); ay.push_back(c.ay); az.push_back(c.az);
        cosT.push_back(c.cosT); sinT.push_back(c.sinT); r.push_back(c.r);
    }
    void Finish() {
        count = cx.size();
        while (cx.size() % 4 != 0) Push(BinCone{});
    }
    [[nodiscard]] std::size_t Padded() const noexcept { return cx.size(); }
    [[nodiscard]] BinCone At(std::size_t i) const noexcept {
        BinCone c;
        c.cx = cx[i]; c.cy = cy[i]; c.cz = cz[i];
        c.ax = ax[i]; c.ay = ay[i]; c.az = az[i];
        c.cosT = cosT[i]; c.sinT = sinT[i]; c.r = r[i];
        return c;
    }
};

/// ConeSide of every cone of \p t for the eye, one byte per cone into \p out (t.Padded() bytes). SSE2 (always present on
/// x64), 4 cones per step, no branch; elsewhere the scalar ConeSide (the fallback, same results).
void ClassifyGroups(const ConeTable& t, float ex, float ey, float ez, std::uint8_t* out) noexcept {
    const std::size_t n = t.Padded();
#if defined(_M_X64) || defined(__x86_64__)
    const __m128 vex = _mm_set1_ps(ex);
    const __m128 vey = _mm_set1_ps(ey);
    const __m128 vez = _mm_set1_ps(ez);
    const __m128 margin = _mm_set1_ps(kSideMarginRel);
    const __m128 absMask = _mm_castsi128_ps(_mm_set1_epi32(0x7fffffff));
    const __m128 signMask = _mm_castsi128_ps(_mm_set1_epi32(static_cast<int>(0x80000000u)));
    const __m128i one = _mm_set1_epi32(1);
    const __m128i two = _mm_set1_epi32(2);
    for (std::size_t i = 0; i < n; i += 4) {
        const __m128 ax = _mm_loadu_ps(t.ax.data() + i);
        const __m128 ay = _mm_loadu_ps(t.ay.data() + i);
        const __m128 az = _mm_loadu_ps(t.az.data() + i);
        const __m128 r = _mm_loadu_ps(t.r.data() + i);
        const __m128 dx = _mm_sub_ps(vex, _mm_loadu_ps(t.cx.data() + i));
        const __m128 dy = _mm_sub_ps(vey, _mm_loadu_ps(t.cy.data() + i));
        const __m128 dz = _mm_sub_ps(vez, _mm_loadu_ps(t.cz.data() + i));
        const __m128 x = _mm_add_ps(_mm_add_ps(_mm_mul_ps(ax, dx), _mm_mul_ps(ay, dy)), _mm_mul_ps(az, dz));
        const __m128 px = _mm_sub_ps(dx, _mm_mul_ps(x, ax));
        const __m128 py = _mm_sub_ps(dy, _mm_mul_ps(x, ay));
        const __m128 pz = _mm_sub_ps(dz, _mm_mul_ps(x, az));
        const __m128 y = _mm_sqrt_ps(_mm_add_ps(_mm_add_ps(_mm_mul_ps(px, px), _mm_mul_ps(py, py)), _mm_mul_ps(pz, pz)));
        const __m128 xc = _mm_mul_ps(x, _mm_loadu_ps(t.cosT.data() + i));
        const __m128 ys = _mm_mul_ps(y, _mm_loadu_ps(t.sinT.data() + i));
        const __m128 m = _mm_mul_ps(margin, _mm_add_ps(_mm_add_ps(_mm_and_ps(x, absMask), y), r));
        const __m128 back = _mm_cmplt_ps(_mm_add_ps(_mm_add_ps(xc, ys), r), _mm_xor_ps(m, signMask));
        const __m128 front = _mm_cmpgt_ps(_mm_sub_ps(_mm_sub_ps(xc, ys), r), m);
        // back -> 0, else front -> 1, else 2
        const __m128i cls = _mm_andnot_si128(_mm_castps_si128(back),
                                             _mm_sub_epi32(two, _mm_and_si128(_mm_castps_si128(front), one)));
        const __m128i p16 = _mm_packs_epi32(cls, cls);
        const __m128i p8 = _mm_packus_epi16(p16, p16);
        const int packed = _mm_cvtsi128_si32(p8);
        std::memcpy(out + i, &packed, 4);
    }
#else
    for (std::size_t i = 0; i < n; ++i) out[i] = ConeSide(t.At(i), ex, ey, ez);
#endif
}

/// The unit normal of \p t in double, cross(v1 - v0, v2 - v0) (idea 79's front side). False when the cross has no usable
/// length (a degenerate triangle).
bool UnitNormal(const Triangle& t, double& nx, double& ny, double& nz) noexcept {
    const double e1x = static_cast<double>(t.v1.x) - t.v0.x;
    const double e1y = static_cast<double>(t.v1.y) - t.v0.y;
    const double e1z = static_cast<double>(t.v1.z) - t.v0.z;
    const double e2x = static_cast<double>(t.v2.x) - t.v0.x;
    const double e2y = static_cast<double>(t.v2.y) - t.v0.y;
    const double e2z = static_cast<double>(t.v2.z) - t.v0.z;
    const double cx = e1y * e2z - e1z * e2y;
    const double cy = e1z * e2x - e1x * e2z;
    const double cz = e1x * e2y - e1y * e2x;
    const double len = std::sqrt(cx * cx + cy * cy + cz * cz);
    if (!(len > 0.0) || !std::isfinite(len)) return false;
    nx = cx / len;
    ny = cy / len;
    nz = cz / len;
    return true;
}

/// The normal bin of a unit normal for \p k bins: 1 = one bin; 6 = the dominant axis and its sign (2 axis + negative, ties
/// to the lower axis); 8 = the octant (bit 0 x < 0, bit 1 y < 0, bit 2 z < 0).
std::uint32_t BinOf(double nx, double ny, double nz, std::uint32_t k) noexcept {
    if (k == 6) {
        const double ax = std::fabs(nx);
        const double ay = std::fabs(ny);
        const double az = std::fabs(nz);
        if (ax >= ay && ax >= az) return nx < 0.0 ? 1u : 0u;
        if (ay >= az) return ny < 0.0 ? 3u : 2u;
        return nz < 0.0 ? 5u : 4u;
    }
    if (k == 8) return (nx < 0.0 ? 1u : 0u) | (ny < 0.0 ? 2u : 0u) | (nz < 0.0 ? 4u : 0u);
    return 0;
}

/// The padded cone and sphere of the triangles \p ids (all non-degenerate). The axis is the normalised sum of the unit
/// normals; the half-angle is the largest angle to a normal plus kConePadRad; the sphere is centred on the middle of the
/// vertices' box and reaches the farthest vertex, grown by kSpherePadRel. The default (never) cone when there is no
/// triangle, no usable axis, or the padded cone is wider than kConeMinCos allows.
BinCone MakeCone(std::span<const Triangle> tris, std::span<const std::uint32_t> ids) {
    const BinCone never;
    if (ids.empty()) return never;
    double sx = 0.0, sy = 0.0, sz = 0.0;
    double lo[3] = { std::numeric_limits<double>::max(), std::numeric_limits<double>::max(), std::numeric_limits<double>::max() };
    double hi[3] = { -lo[0], -lo[1], -lo[2] };
    for (const std::uint32_t t : ids) {
        double nx = 0.0, ny = 0.0, nz = 0.0;
        if (!UnitNormal(tris[t], nx, ny, nz)) return never;
        sx += nx;
        sy += ny;
        sz += nz;
        for (const Vector3& v : { tris[t].v0, tris[t].v1, tris[t].v2 }) {
            const double q[3] = { v.x, v.y, v.z };
            for (int k = 0; k < 3; ++k) {
                lo[k] = std::min(lo[k], q[k]);
                hi[k] = std::max(hi[k], q[k]);
            }
        }
    }
    const double len = std::sqrt(sx * sx + sy * sy + sz * sz);
    if (!(len > 1.0e-9)) return never;
    BinCone c;
    c.ax = static_cast<float>(sx / len);
    c.ay = static_cast<float>(sy / len);
    c.az = static_cast<float>(sz / len);
    // The angle is measured against the stored (float) axis, renormalised in double.
    const double fx = c.ax, fy = c.ay, fz = c.az;
    const double flen = std::sqrt(fx * fx + fy * fy + fz * fz);
    if (!(flen > 0.5)) return never;
    double minDot = 1.0;
    for (const std::uint32_t t : ids) {
        double nx = 0.0, ny = 0.0, nz = 0.0;
        if (!UnitNormal(tris[t], nx, ny, nz)) return never;
        minDot = std::min(minDot, (fx * nx + fy * ny + fz * nz) / flen);
    }
    minDot = std::min(1.0, minDot);
    const double sinMin = std::sqrt(std::max(0.0, 1.0 - minDot * minDot));
    const double cosT = minDot * std::cos(kConePadRad) - sinMin * std::sin(kConePadRad);
    if (!(cosT >= kConeMinCos)) return never;
    c.cosT = static_cast<float>(cosT);
    c.sinT = static_cast<float>(std::sqrt(std::max(0.0, 1.0 - cosT * cosT)));
    c.cx = static_cast<float>(0.5 * (lo[0] + hi[0]));
    c.cy = static_cast<float>(0.5 * (lo[1] + hi[1]));
    c.cz = static_cast<float>(0.5 * (lo[2] + hi[2]));
    double far2 = 0.0;
    for (const std::uint32_t t : ids) {
        for (const Vector3& v : { tris[t].v0, tris[t].v1, tris[t].v2 }) {
            const double qx = static_cast<double>(v.x) - c.cx;
            const double qy = static_cast<double>(v.y) - c.cy;
            const double qz = static_cast<double>(v.z) - c.cz;
            far2 = std::max(far2, qx * qx + qy * qy + qz * qz);
        }
    }
    c.r = std::nextafter(static_cast<float>(std::sqrt(far2) * (1.0 + kSpherePadRel)), std::numeric_limits<float>::infinity());
    return c;
}

/// One cullable bin of a group: its cone and its index range in the binned buffer.
struct BinEntry {
    BinCone cone;
    std::uint32_t firstIndex = 0;
    std::uint32_t indexCount = 0;
};

/// One group of the binned buffer: its whole index range (the same as the Layout's GroupRange), its cullable bins
/// [binBegin, binEnd) of BinLayout::bins in bin order, then its always-drawn tail (tailCount may be 0).
struct GroupWalk {
    std::uint32_t firstIndex = 0;
    std::uint32_t indexCount = 0;
    std::uint32_t binBegin = 0;
    std::uint32_t binEnd = 0;
    std::uint32_t tailFirst = 0;
    std::uint32_t tailCount = 0;
};

/// The binned draw order and its tables, built once per mesh.
struct BinLayout {
    std::uint32_t k = 8;
    std::vector<std::uint32_t> order; ///< per position of the binned buffer, the position in the Layout's draw order
    std::vector<GroupWalk> walk;      ///< per group
    std::vector<BinEntry> bins;       ///< the non-empty cullable bins, group by group
    ConeTable groupCone;              ///< per group, the cone of its cullable triangles (default when it has none)
    std::size_t alwaysTriangles = 0;  ///< triangles in an always-drawn tail

    [[nodiscard]] std::uint64_t TableBytes() const noexcept {
        return static_cast<std::uint64_t>(walk.size() * sizeof(GroupWalk) + bins.size() * sizeof(BinEntry) +
                                          groupCone.Padded() * 9 * sizeof(float));
    }
};

/// Sorts every group's triangles by normal bin (\p k bins, BinOf), ascending draw position inside a bin, and puts the
/// always-drawn ones last: the degenerate triangles and, with \p openAlways, the triangles of open components
/// (\p closedTriangle 0). Every non-empty bin and every group gets its cone.
BinLayout BuildBinLayout(std::span<const Triangle> tris, std::span<const std::uint8_t> closedTriangle, const Layout& layout,
                         std::uint32_t k, bool openAlways) {
    BinLayout out;
    out.k = k;
    out.order.reserve(layout.order.size());
    out.walk.reserve(layout.groups.size());
    std::vector<std::vector<std::uint32_t>> bucket(static_cast<std::size_t>(k) + 1); // positions; bucket k is the tail
    std::vector<std::uint32_t> ids;
    std::vector<std::uint32_t> groupIds;
    for (const GroupRange& gr : layout.groups) {
        for (auto& b : bucket) b.clear();
        for (std::uint32_t i = 0; i < gr.triangles; ++i) {
            const std::uint32_t pos = gr.firstTriangle + i;
            const std::uint32_t t = layout.order[pos];
            double nx = 0.0, ny = 0.0, nz = 0.0;
            const bool usable = UnitNormal(tris[t], nx, ny, nz);
            const bool always = !usable || (openAlways && closedTriangle[t] == 0);
            bucket[always ? k : BinOf(nx, ny, nz, k)].push_back(pos);
        }
        GroupWalk w;
        w.firstIndex = gr.firstIndex;
        w.indexCount = gr.indexCount;
        w.binBegin = static_cast<std::uint32_t>(out.bins.size());
        groupIds.clear();
        for (std::uint32_t b = 0; b < k; ++b) {
            if (bucket[b].empty()) continue;
            ids.clear();
            for (const std::uint32_t pos : bucket[b]) ids.push_back(layout.order[pos]);
            groupIds.insert(groupIds.end(), ids.begin(), ids.end());
            BinEntry e;
            e.cone = MakeCone(tris, ids);
            e.firstIndex = 3 * static_cast<std::uint32_t>(out.order.size());
            e.indexCount = 3 * static_cast<std::uint32_t>(bucket[b].size());
            out.bins.push_back(e);
            out.order.insert(out.order.end(), bucket[b].begin(), bucket[b].end());
        }
        w.binEnd = static_cast<std::uint32_t>(out.bins.size());
        w.tailFirst = 3 * static_cast<std::uint32_t>(out.order.size());
        w.tailCount = 3 * static_cast<std::uint32_t>(bucket[k].size());
        out.alwaysTriangles += bucket[k].size();
        out.order.insert(out.order.end(), bucket[k].begin(), bucket[k].end());
        out.groupCone.Push(MakeCone(tris, groupIds));
        out.walk.push_back(w);
    }
    out.groupCone.Finish();
    return out;
}

/// Per-frame storage of a bins arm, sized once: the groups' classes and the draw ranges.
struct BinScratch {
    std::vector<std::uint8_t> side;
    std::vector<int> counts;
    std::vector<const void*> offsets;
    std::size_t ranges = 0;

    void Reserve(const BinLayout& l) {
        side.assign(l.groupCone.Padded(), kSideMixed);
        // At most one range per cullable bin and one per tail (a whole group is fewer).
        counts.assign(l.bins.size() + l.walk.size() + 1, 0);
        offsets.assign(l.bins.size() + l.walk.size() + 1, nullptr);
        ranges = 0;
    }
};

/// THE PER-FRAME WORK of a bins arm: classes every group for the eye (ClassifyGroups), then walks the groups \p keep marks 1
/// (the table's answer): an all-front group is its whole range; an all-back group only its always-drawn tail; a mixed group
/// every bin that is not all-back (a group with one cullable bin has that bin's cone, so it is not tested twice), then its
/// tail. Adjacent ranges are merged. Fills s.counts / s.offsets (glMultiDrawElements' arrays) and returns the number of
/// ranges. Allocates nothing; needs s.Reserve(l) once.
std::size_t BuildBinRanges(const BinLayout& l, std::span<const std::uint8_t> keep, Vector3 eye, BinScratch& s) noexcept {
    ClassifyGroups(l.groupCone, eye.x, eye.y, eye.z, s.side.data());
    int* const counts = s.counts.data();
    const void** const offsets = s.offsets.data();
    const GroupWalk* const walk = l.walk.data();
    const BinEntry* const bins = l.bins.data();
    const std::uint8_t* const side = s.side.data();
    std::size_t n = 0;
    std::uint32_t runFirst = 0;
    std::uint32_t runCount = 0; // 0 = no open run
    const auto emit = [&](std::uint32_t first, std::uint32_t count) noexcept {
        if (runCount != 0 && runFirst + runCount == first) {
            runCount += count;
            return;
        }
        if (runCount != 0) {
            counts[n] = static_cast<int>(runCount);
            offsets[n] = reinterpret_cast<const void*>(static_cast<std::uintptr_t>(runFirst) * sizeof(std::uint32_t));
            ++n;
        }
        runFirst = first;
        runCount = count;
    };
    const std::size_t groupCount = l.walk.size();
    for (std::size_t g = 0; g < groupCount; ++g) {
        if (keep[g] == 0) continue;
        const GroupWalk& w = walk[g];
        const std::uint8_t cls = side[g];
        if (cls == kSideFront) {
            emit(w.firstIndex, w.indexCount);
            continue;
        }
        if (cls == kSideMixed) {
            if (w.binEnd - w.binBegin == 1) {
                emit(bins[w.binBegin].firstIndex, bins[w.binBegin].indexCount);
            } else {
                for (std::uint32_t b = w.binBegin; b < w.binEnd; ++b) {
                    if (ConeSide(bins[b].cone, eye.x, eye.y, eye.z) != kSideBack) emit(bins[b].firstIndex, bins[b].indexCount);
                }
            }
        }
        if (w.tailCount != 0) emit(w.tailFirst, w.tailCount);
    }
    if (runCount != 0) {
        counts[n] = static_cast<int>(runCount);
        offsets[n] = reinterpret_cast<const void*>(static_cast<std::uintptr_t>(runFirst) * sizeof(std::uint32_t));
        ++n;
    }
    s.ranges = n;
    return n;
}

/// The triangles the last BuildBinRanges sends to the GPU (reporting, outside the timed region).
std::size_t RangeTriangles(const BinScratch& s) noexcept {
    std::size_t indices = 0;
    for (std::size_t i = 0; i < s.ranges; ++i) indices += static_cast<std::size_t>(s.counts[i]);
    return indices / 3;
}

// ---- live culling: clusters, boxes and the front-to-back order (CPU only) --------------------------------

/// One cluster of K consecutive group ids: its contiguous index range, its groups and its padded box.
struct Cluster {
    std::uint32_t firstGroup = 0;
    std::uint32_t groups = 0;
    std::uint32_t firstIndex = 0;
    std::uint32_t indexCount = 0;
    Vector3 lo{};
    Vector3 hi{};
};

/// Clusters of \p k consecutive groups of \p layout (the last one may be shorter); each box is the union of its groups'
/// triangle bounds, grown by kBoxPadRel of its diagonal on every side (at least 1e-6). \p groupLo / \p groupHi are per group.
std::vector<Cluster> BuildClusters(std::span<const GroupRange> groups, std::span<const Vector3> groupLo,
                                   std::span<const Vector3> groupHi, std::uint32_t k) {
    std::vector<Cluster> out;
    const std::size_t n = groups.size();
    for (std::size_t g0 = 0; g0 < n; g0 += k) {
        const std::size_t g1 = std::min(n, g0 + k);
        Cluster c;
        c.firstGroup = static_cast<std::uint32_t>(g0);
        c.groups = static_cast<std::uint32_t>(g1 - g0);
        c.firstIndex = groups[g0].firstIndex;
        c.indexCount = groups[g1 - 1].firstIndex + groups[g1 - 1].indexCount - groups[g0].firstIndex;
        c.lo = groupLo[g0];
        c.hi = groupHi[g0];
        for (std::size_t g = g0 + 1; g < g1; ++g) {
            c.lo = Vector3{ std::min(c.lo.x, groupLo[g].x), std::min(c.lo.y, groupLo[g].y), std::min(c.lo.z, groupLo[g].z) };
            c.hi = Vector3{ std::max(c.hi.x, groupHi[g].x), std::max(c.hi.y, groupHi[g].y), std::max(c.hi.z, groupHi[g].z) };
        }
        const float dx = c.hi.x - c.lo.x;
        const float dy = c.hi.y - c.lo.y;
        const float dz = c.hi.z - c.lo.z;
        const float pad = std::max(1.0e-6f, kBoxPadRel * std::sqrt(dx * dx + dy * dy + dz * dz));
        c.lo = Vector3{ c.lo.x - pad, c.lo.y - pad, c.lo.z - pad };
        c.hi = Vector3{ c.hi.x + pad, c.hi.y + pad, c.hi.z + pad };
        out.push_back(c);
    }
    return out;
}

/// The box mesh of \p clusters: 8 corners (24 floats) and 36 indices per cluster; cluster c's indices start at 36 c and
/// point into its own corners 8 c .. 8 c + 7. Winding does not matter: the boxes are drawn with culling off.
IndexedMesh BuildBoxMesh(std::span<const Cluster> clusters) {
    static constexpr std::uint32_t kFaces[kBoxIndices] = { 0, 1, 2, 0, 2, 3, 4, 6, 5, 4, 7, 6, 0, 4, 5, 0, 5, 1,
                                                          3, 2, 6, 3, 6, 7, 0, 3, 7, 0, 7, 4, 1, 5, 6, 1, 6, 2 };
    IndexedMesh m;
    m.positions.reserve(clusters.size() * kBoxCorners * 3);
    m.indices.reserve(clusters.size() * kBoxIndices);
    for (std::size_t c = 0; c < clusters.size(); ++c) {
        const Vector3 lo = clusters[c].lo;
        const Vector3 hi = clusters[c].hi;
        const Vector3 corners[kBoxCorners] = { { lo.x, lo.y, lo.z }, { hi.x, lo.y, lo.z }, { hi.x, hi.y, lo.z },
                                               { lo.x, hi.y, lo.z }, { lo.x, lo.y, hi.z }, { hi.x, lo.y, hi.z },
                                               { hi.x, hi.y, hi.z }, { lo.x, hi.y, hi.z } };
        for (const Vector3& v : corners) {
            m.positions.push_back(v.x);
            m.positions.push_back(v.y);
            m.positions.push_back(v.z);
        }
        const auto base = static_cast<std::uint32_t>(c * kBoxCorners);
        for (const std::uint32_t f : kFaces) m.indices.push_back(base + f);
    }
    return m;
}

/// Fills \p order with the cluster ids sorted front to back (squared camera distance to the box centre, ties by id).
/// \p dist is caller-owned scratch of clusters.size(); nothing is allocated when both are reserved.
void FrontToBack(std::span<const Cluster> clusters, Vector3 eye, std::vector<std::uint32_t>& order, std::vector<float>& dist) {
    const std::size_t n = clusters.size();
    order.resize(n);
    dist.resize(n);
    for (std::size_t c = 0; c < n; ++c) {
        const float x = 0.5f * (clusters[c].lo.x + clusters[c].hi.x) - eye.x;
        const float y = 0.5f * (clusters[c].lo.y + clusters[c].hi.y) - eye.y;
        const float z = 0.5f * (clusters[c].lo.z + clusters[c].hi.z) - eye.z;
        dist[c] = x * x + y * y + z * z;
        order[c] = static_cast<std::uint32_t>(c);
    }
    std::sort(order.begin(), order.end(), [&dist](std::uint32_t l, std::uint32_t r) {
        return dist[l] < dist[r] || (dist[l] == dist[r] && l < r);
    });
}

// ---- raylib and GL owners (created after the layout, destroyed before CloseWindow) ----------------------

/// Hidden window with a current GL context. Its destructor is the last resource released.
class RaylibWindow {
public:
    RaylibWindow(int width, int height) {
        SetConfigFlags(FLAG_WINDOW_HIDDEN);
        InitWindow(width, height, "nosp_x147_table_normal_bins");
    }
    ~RaylibWindow() {
        if (IsWindowReady()) CloseWindow();
    }
    RaylibWindow(const RaylibWindow&) = delete;
    RaylibWindow& operator=(const RaylibWindow&) = delete;
};

/// Offscreen colour target of the draws (strict RAII: UnloadRenderTexture while the window is alive).
class OffscreenTarget {
public:
    OffscreenTarget(int width, int height) : target_(LoadRenderTexture(width, height)) {}
    ~OffscreenTarget() {
        if (target_.id != 0 && IsWindowReady()) UnloadRenderTexture(target_);
    }
    OffscreenTarget(const OffscreenTarget&) = delete;
    OffscreenTarget& operator=(const OffscreenTarget&) = delete;

    [[nodiscard]] bool Valid() const noexcept { return target_.id != 0; }
    [[nodiscard]] RenderTexture2D Get() const noexcept { return target_; }

private:
    RenderTexture2D target_{};
};

/// The uniforms and attribute constants of raylib's default shader, read once after the window opens.
struct ShaderRefs {
    unsigned int program = 0;
    int mvpLoc = -1;
    int colorLoc = -1;
    nosp::x147::GlBufferApi api{};
};

/// What one unit draws: one element buffer, either one glDrawElements of \p count indices (multi false) or one
/// glMultiDrawElements over \p ranges (multi true). A default spec draws nothing.
struct DrawSpec {
    const nosp::x147::GpuIndexBuffer* buffer = nullptr;
    std::uint32_t count = 0;
    bool multi = false;
    const int* counts = nullptr;
    const void* const* offsets = nullptr;
    int ranges = 0;

    [[nodiscard]] bool HasWork() const noexcept { return multi ? ranges > 0 : count > 0; }
};

DrawSpec WholeSpec(const nosp::x147::GpuIndexBuffer* buffer, std::uint32_t count) noexcept {
    DrawSpec s;
    s.buffer = buffer;
    s.count = count;
    return s;
}

DrawSpec RangeSpec(const nosp::x147::GpuIndexBuffer* buffer, const RangeList& list) noexcept {
    DrawSpec s;
    s.buffer = buffer;
    s.multi = true;
    s.counts = list.counts.data();
    s.offsets = list.offsets.data();
    s.ranges = static_cast<int>(list.counts.size());
    return s;
}

/// The vertex and index buffers of one per-view arm's kept mesh for the current view (freed at the end of the view).
struct PerViewMesh {
    std::unique_ptr<nosp::x147::GpuVertexBuffer> vertices;
    std::unique_ptr<nosp::x147::GpuIndexBuffer> indices;
};

// ---- order (idea 80's rule, copied) --------------------------------------------------------------------

/// Fills \p order with 0..n-1 in a random order (Fisher-Yates).
void ShuffleIndices(std::mt19937& rng, std::vector<std::size_t>& order) {
    std::iota(order.begin(), order.end(), std::size_t{ 0 });
    for (std::size_t i = order.size(); i > 1; --i) std::swap(order[i - 1], order[rng() % i]);
}

/// One round's draw order: a shuffle, redrawn until no two draws of one unit are adjacent, counting the draw timed last
/// before the round. \p keys holds each draw's unit; \p previous is that last unit, or kNoUnit when there is none.
std::vector<std::size_t> DrawOrder(std::mt19937& rng, std::span<const int> keys, int previous) {
    const std::size_t n = keys.size();
    std::vector<std::size_t> order(n);
    for (int attempt = 0; attempt < kMaxOrderDraws; ++attempt) {
        ShuffleIndices(rng, order);
        bool ok = keys[order[0]] != previous;
        for (std::size_t k = 1; ok && k < n; ++k) ok = keys[order[k]] != keys[order[k - 1]];
        if (ok) return order;
    }
    throw std::runtime_error("no draw order keeps the draws of one unit apart");
}

// ---- the timed draw ------------------------------------------------------------------------------------

/// \p draws consecutive draws of \p spec (the unit's own buffer, identity transform, raylib's default shader) inside ONE
/// timer query, into the offscreen target. The shader, its matrix and the colour are set before the query begins, as idea
/// 99's DrawBound. Returns the CPU time spent in the query (steady_clock), reported only: when it is close to the GPU query
/// time, the GPU was waiting on submission and the query measures the CPU. Allocates nothing.
std::uint64_t DrawUnit(RenderTexture2D target, const Camera3D& camera, const DrawSpec& spec, const ShaderRefs& sh,
                       nosp::x147::GpuDrawTimer& timer, std::size_t query, std::uint32_t draws) {
    BeginTextureMode(target);
    ClearBackground(BLACK);
    BeginMode3D(camera);
    rlDrawRenderBatchActive();
    rlEnableShader(sh.program);
    const Matrix mvp = MatrixMultiply(rlGetMatrixModelview(), rlGetMatrixProjection());
    rlSetUniformMatrix(sh.mvpLoc, mvp);
    if (sh.colorLoc >= 0) {
        const float white[4] = { 1.0f, 1.0f, 1.0f, 1.0f };
        rlSetUniform(sh.colorLoc, white, RL_SHADER_UNIFORM_VEC4, 1);
    }
    sh.api.vertexAttrib4f(3, 1.0f, 1.0f, 1.0f, 1.0f); // colour attribute: the arrays carry positions only
    rlEnableBackfaceCulling();

    const auto c0 = std::chrono::steady_clock::now();
    timer.Begin(query);
    if (spec.HasWork()) {
        for (std::uint32_t d = 0; d < draws; ++d) {
            nosp::x147::GlClearDepth(); // a frame starts with an empty depth buffer (every unit, inside the timed region)
            if (spec.multi) {
                spec.buffer->MultiDraw(spec.counts, spec.offsets, spec.ranges);
            } else {
                spec.buffer->Draw(0, spec.count);
            }
        }
    }
    timer.End();
    const auto c1 = std::chrono::steady_clock::now();
    rlDisableShader();
    EndMode3D();
    EndTextureMode();
    return static_cast<std::uint64_t>(std::chrono::duration_cast<std::chrono::nanoseconds>(c1 - c0).count());
}

/// \p draws iterations of a bins arm inside ONE timer query: per iteration a depth clear, THE PER-FRAME WORK
/// (BuildBinRanges: the cone tests and the range building, counted by both timers) and one glMultiDrawElements over the
/// binned resident buffer. Returns the CPU time of the timed work (steady_clock). Allocates nothing.
std::uint64_t BinsUnit(RenderTexture2D target, const Camera3D& camera, const BinLayout& layout,
                       std::span<const std::uint8_t> keep, const nosp::x147::GpuIndexBuffer& buffer, BinScratch& scratch,
                       const ShaderRefs& sh, nosp::x147::GpuDrawTimer& timer, std::size_t query, std::uint32_t draws) {
    BeginTextureMode(target);
    ClearBackground(BLACK);
    BeginMode3D(camera);
    rlDrawRenderBatchActive();
    rlEnableShader(sh.program);
    const Matrix mvp = MatrixMultiply(rlGetMatrixModelview(), rlGetMatrixProjection());
    rlSetUniformMatrix(sh.mvpLoc, mvp);
    if (sh.colorLoc >= 0) {
        const float white[4] = { 1.0f, 1.0f, 1.0f, 1.0f };
        rlSetUniform(sh.colorLoc, white, RL_SHADER_UNIFORM_VEC4, 1);
    }
    sh.api.vertexAttrib4f(3, 1.0f, 1.0f, 1.0f, 1.0f);
    rlEnableBackfaceCulling();

    const auto c0 = std::chrono::steady_clock::now();
    timer.Begin(query);
    for (std::uint32_t d = 0; d < draws; ++d) {
        nosp::x147::GlClearDepth();
        const std::size_t n = BuildBinRanges(layout, keep, camera.position, scratch);
        if (n != 0) buffer.MultiDraw(scratch.counts.data(), scratch.offsets.data(), static_cast<int>(n));
    }
    timer.End();
    const auto c1 = std::chrono::steady_clock::now();
    rlDisableShader();
    EndMode3D();
    EndTextureMode();
    return static_cast<std::uint64_t>(std::chrono::duration_cast<std::chrono::nanoseconds>(c1 - c0).count());
}

/// One live arm: its own upload of the full mesh, its cluster boxes and queries, and its per-view lists. Created after the
/// window (it owns GL objects), destroyed before CloseWindow.
struct LiveState {
    std::uint32_t cluster = 1;
    std::vector<Cluster> clusters;
    nosp::x147::GpuVertexBuffer vbo;
    nosp::x147::GpuIndexBuffer mesh;
    nosp::x147::GpuVertexBuffer boxVbo;
    nosp::x147::GpuIndexBuffer boxes;
    nosp::x147::OcclusionQueries queries;
    RangeList prePass;                    ///< the previous view's visible groups as merged ranges (every group at first)
    std::vector<std::uint8_t> visible;    ///< per group, the last view's result (1 = its cluster passed)
    std::vector<std::uint8_t> visibleBin; ///< views x groups, PREFIX_visible_NAME.bin
    std::vector<std::uint32_t> order;     ///< scratch: the front-to-back cluster order
    std::vector<float> dist;              ///< scratch: squared distances
};

/// \p draws iterations of the live pass of \p L on \p camera inside ONE timer query (steps a, b, c of the header). Returns
/// the CPU time of the timed work (steady_clock): the per-frame sort, the submission of the pre-pass, the queries and the
/// conditional draws. Nothing is read back from the GPU here.
std::uint64_t LiveUnit(RenderTexture2D target, const Camera3D& camera, LiveState& L, const ShaderRefs& sh,
                       nosp::x147::GpuDrawTimer& timer, std::size_t query, std::uint32_t draws) {
    BeginTextureMode(target);
    ClearBackground(BLACK);
    BeginMode3D(camera);
    rlDrawRenderBatchActive();
    rlEnableShader(sh.program);
    const Matrix mvp = MatrixMultiply(rlGetMatrixModelview(), rlGetMatrixProjection());
    rlSetUniformMatrix(sh.mvpLoc, mvp);
    if (sh.colorLoc >= 0) {
        const float white[4] = { 1.0f, 1.0f, 1.0f, 1.0f };
        rlSetUniform(sh.colorLoc, white, RL_SHADER_UNIFORM_VEC4, 1);
    }
    sh.api.vertexAttrib4f(3, 1.0f, 1.0f, 1.0f, 1.0f);
    rlEnableBackfaceCulling();

    const auto c0 = std::chrono::steady_clock::now();
    timer.Begin(query);
    for (std::uint32_t d = 0; d < draws; ++d) {
        nosp::x147::GlClearDepth();
        // (a) depth pre-pass: the groups visible on the previous view, colour writes off.
        rlColorMask(false, false, false, false);
        if (!L.prePass.counts.empty()) {
            L.mesh.MultiDraw(L.prePass.counts.data(), L.prePass.offsets.data(), static_cast<int>(L.prePass.counts.size()));
        }
        // (b) the clusters front to back, one any-samples query per box, colour and depth writes off, culling off.
        FrontToBack(L.clusters, camera.position, L.order, L.dist);
        rlDisableDepthMask();
        rlDisableBackfaceCulling();
        L.boxes.Bind();
        for (const std::uint32_t c : L.order) {
            L.queries.Begin(c);
            L.boxes.DrawBound(static_cast<std::size_t>(c) * kBoxIndices, kBoxIndices);
            L.queries.End();
        }
        L.boxes.Unbind();
        // (c) colour and depth writes on, culling on, each cluster drawn only when its query passed (the GPU waits).
        rlColorMask(true, true, true, true);
        rlEnableDepthMask();
        rlEnableBackfaceCulling();
        L.mesh.Bind();
        for (const std::uint32_t c : L.order) {
            L.queries.BeginConditional(c);
            L.mesh.DrawBound(L.clusters[c].firstIndex, L.clusters[c].indexCount);
            L.queries.EndConditional();
        }
        L.mesh.Unbind();
    }
    timer.End();
    const auto c1 = std::chrono::steady_clock::now();
    rlDisableShader();
    EndMode3D();
    EndTextureMode();
    return static_cast<std::uint64_t>(std::chrono::duration_cast<std::chrono::nanoseconds>(c1 - c0).count());
}

/// Uploads \p mesh into \p vbo and an index buffer \p idx on it, and times it: GL finishes before and after, the CPU
/// preparation excluded. Throws on a GL failure.
std::uint64_t UploadTimed(const nosp::x147::GlBufferApi& api, const IndexedMesh& mesh, nosp::x147::GpuVertexBuffer& vbo,
                          nosp::x147::GpuIndexBuffer& idx) {
    std::string err;
    nosp::x147::GlFinish();
    const auto t0 = std::chrono::steady_clock::now();
    const bool ok = vbo.Create(api, mesh.positions.data(), mesh.positions.size(), err) &&
                    idx.Create(api, vbo, mesh.indices.size(), mesh.indices.data(), false, err);
    nosp::x147::GlFinish();
    const auto t1 = std::chrono::steady_clock::now();
    if (!ok) throw std::runtime_error(err);
    return static_cast<std::uint64_t>(std::chrono::duration_cast<std::chrono::nanoseconds>(t1 - t0).count());
}

/// Median and minimum of the timed samples of one draw, in nanoseconds PER DRAW: each sample is the query time of \p draws
/// draws, so both statistics are divided by \p draws. Allocates, so it runs outside the timed rounds.
void Stats(const std::vector<std::uint64_t>& samples, std::uint32_t draws, double& median, double& minimum) {
    median = 0.0;
    minimum = 0.0;
    if (samples.empty()) return;
    std::vector<std::uint64_t> sorted = samples;
    std::sort(sorted.begin(), sorted.end());
    const std::size_t n = sorted.size();
    median = (n % 2 == 1) ? static_cast<double>(sorted[n / 2])
                          : (static_cast<double>(sorted[n / 2 - 1]) + static_cast<double>(sorted[n / 2])) / 2.0;
    minimum = static_cast<double>(sorted.front());
    const auto per = static_cast<double>(draws);
    median /= per;
    minimum /= per;
}

struct DrawRow {
    std::uint32_t view = 0;
    std::int32_t entry = -1;
    std::string arm;
    std::size_t kept = 0;
    std::size_t ranges = 0;
    double median = 0.0;    ///< ns per draw
    double minimum = 0.0;   ///< ns per draw
    double cpuMedian = 0.0; ///< CPU ns per draw iteration (steady_clock around the timed work)
    std::size_t queries = 0;       ///< live: cluster queries per iteration; 0 otherwise
    std::size_t visibleGroups = 0; ///< live: groups visible; others: groups drawn
    double prepNs = 0.0;           ///< back-face arms: per-view CPU build + index upload, ns (median); 0 otherwise
};

struct UploadRow {
    std::int32_t entry = -1;
    std::string arm;
    std::size_t kept = 0;
    std::uint64_t uploadNs = 0;
};

std::string UnitName(const std::vector<ArmArg>& arms, std::size_t u) {
    if (u == 0) return "full";
    if (u == 1) return "full_b";
    return arms[u - kFirstArm].name;
}

// ---- the run (draw mode) -------------------------------------------------------------------------------

int Run(const Args& a, std::span<const Triangle> tris) {
    const std::size_t triCount = tris.size();
    const Topology topo = AnalyseTopology(tris);
    const Groups groups = BuildGroups(tris, topo, a.maxGroup);
    const std::size_t groupCount = groups.desc.size();
    const Layout layout = BuildLayout(groups);
    const BinLayout binLayout = BuildBinLayout(tris, topo.closedTriangle, layout, a.bins, a.openAlways != 0);
    // Per group, the bounds of its triangles (the live arms' boxes are unions of them).
    std::vector<Vector3> groupLo(groupCount, Vector3{ std::numeric_limits<float>::max(), std::numeric_limits<float>::max(),
                                                      std::numeric_limits<float>::max() });
    std::vector<Vector3> groupHi(groupCount, Vector3{ -std::numeric_limits<float>::max(), -std::numeric_limits<float>::max(),
                                                      -std::numeric_limits<float>::max() });
    for (std::size_t t = 0; t < triCount; ++t) {
        const std::uint32_t g = groups.groupOf[t];
        for (const Vector3& v : { tris[t].v0, tris[t].v1, tris[t].v2 }) {
            groupLo[g] = Vector3{ std::min(groupLo[g].x, v.x), std::min(groupLo[g].y, v.y), std::min(groupLo[g].z, v.z) };
            groupHi[g] = Vector3{ std::max(groupHi[g].x, v.x), std::max(groupHi[g].y, v.y), std::max(groupHi[g].z, v.z) };
        }
    }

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
    // The draw camera is the pose's own camera (as idea 100's PrepareViews); --fovy must name the same field of view.
    for (const std::uint32_t row : rows) {
        if (std::fabs(poses[row].camera.fovy - a.fovy) > 1.0e-3f * a.fovy) {
            std::fprintf(stderr, "%s --fovy %.6g differs from the pose %u camera fovy %.6g\n", kTag,
                         static_cast<double>(a.fovy), row, static_cast<double>(poses[row].camera.fovy));
            return 2;
        }
    }

    std::vector<ArmArg> arms;
    for (const std::string& text : a.armSpecs) {
        ArmArg spec;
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
        // A mask arm and a copies arm read one row per view row: (views x G) bytes.
        if (spec.kind != ArmKind::BackfacePoint && spec.kind != ArmKind::Live &&
            !ReadMaskFile(spec.maskPath, rows.size() * groupCount, spec.keep, err)) {
            std::fprintf(stderr, "%s %s\n", kTag, err.c_str());
            return 2;
        }
        arms.push_back(std::move(spec));
    }
    const std::size_t unitCount = kFirstArm + arms.size();
    std::fprintf(stderr, "%s %zu triangles, %zu groups, %zu arms, %zu views\n", kTag, triCount, groupCount, arms.size(),
                 rows.size());

    // Power: a laptop on battery throttles about 3x, so the timing refuses to run unless --allow-battery.
    const int powerStart = nosp::tools::AcLineStatus();
    if (powerStart != 1 && !a.allowBattery) {
        std::fprintf(stderr, "%s power: %s -- refusing to time (about 3x throttling); plug in or pass --allow-battery\n",
                     kTag, powerStart == 0 ? "on battery" : "unknown");
        return 3;
    }
    if (a.noDiscrete && kDiscreteExportsCompiled != 0) {
        std::fprintf(stderr, "%s note: --no-discrete only records the request; this exe still exports the discrete-GPU "
                             "hints (build with NOSP_X147_DISCRETE_EXPORTS=OFF for a binary without them)\n", kTag);
    }

    RaylibWindow window(static_cast<int>(a.width), static_cast<int>(a.height));
    if (!IsWindowReady()) {
        std::fprintf(stderr, "%s cannot open the hidden window\n", kTag);
        return 2;
    }
    OffscreenTarget target(static_cast<int>(a.width), static_cast<int>(a.height));
    if (!target.Valid()) {
        std::fprintf(stderr, "%s cannot create the %u x %u render target\n", kTag, a.width, a.height);
        return 2;
    }
    const std::string renderer = nosp::x147::GlString(nosp::x147::kGlRenderer);
    const std::string vendor = nosp::x147::GlString(nosp::x147::kGlVendor);
    std::fprintf(stderr, "%s renderer: %s\n", kTag, renderer.c_str());

    ShaderRefs sh;
    if (!nosp::x147::LoadGlBufferApi(sh.api, err)) {
        std::fprintf(stderr, "%s %s\n", kTag, err.c_str());
        return 2;
    }
    sh.program = rlGetShaderIdDefault();
    sh.mvpLoc = rlGetLocationUniform(sh.program, "mvp");
    sh.colorLoc = rlGetLocationUniform(sh.program, "colDiffuse");
    if (sh.mvpLoc < 0) {
        std::fprintf(stderr, "%s the default shader has no mvp uniform\n", kTag);
        return 2;
    }
    nosp::x147::GpuDrawTimer timer;
    if (!timer.Init(unitCount, err)) {
        std::fprintf(stderr, "%s %s\n", kTag, err.c_str());
        return 2;
    }

    // The full mesh, welded and in draw order: vboA and fullA are the resident full arm, the one shared buffer of every mask
    // arm, and the vertex buffer under the two back-face arms' resident index buffers. vboB and fullB are the A/A control's own
    // upload (full_b). Idea 121's full_copy unit is dropped.
    IndexedMesh full;
    full.positions.reserve(9 * triCount);
    full.indices.reserve(3 * triCount);
    WeldTriangles(tris, layout.order, full);
    const std::uint64_t fullBytes = MeshBytes(full);
    nosp::x147::GpuVertexBuffer vboA;
    nosp::x147::GpuVertexBuffer vboB;
    nosp::x147::GpuIndexBuffer fullA;
    nosp::x147::GpuIndexBuffer fullB;
    std::vector<UploadRow> uploadRows;
    uploadRows.reserve(3 + rows.size() * (arms.size() + 1));
    uploadRows.push_back(UploadRow{ kFullEntry, "full", triCount, UploadTimed(sh.api, full, vboA, fullA) });
    uploadRows.push_back(UploadRow{ kFullEntry, "full_b", triCount, UploadTimed(sh.api, full, vboB, fullB) });

    // The two back-face arms draw from one resident index buffer each, sized for the whole mesh, on vboA. Per view the kept
    // indices are written into it with glBufferSubData before the view's timing (untimed), as idea 99 did, so the back-face
    // arms and the mask arms draw from resident buffers, not from a fresh upload.
    std::vector<std::unique_ptr<nosp::x147::GpuIndexBuffer>> dynIndex(arms.size());
    for (std::size_t i = 0; i < arms.size(); ++i) {
        if (arms[i].kind != ArmKind::BackfacePoint && arms[i].kind != ArmKind::CellsBackface) continue;
        dynIndex[i] = std::make_unique<nosp::x147::GpuIndexBuffer>();
        if (!dynIndex[i]->Create(sh.api, vboA, full.indices.size(), nullptr, true, err)) throw std::runtime_error(err);
    }

    // The bins arms share ONE resident index buffer on vboA: the groups in the same order, each group's triangles sorted by
    // normal bin (BuildBinLayout). Uploaded once; no index is uploaded per frame.
    const bool anyBins = std::any_of(arms.begin(), arms.end(), [](const ArmArg& x) { return x.kind == ArmKind::Bins; });
    nosp::x147::GpuIndexBuffer binned;
    BinScratch binScratch;
    std::uint64_t binnedBytes = 0;
    if (anyBins) {
        std::vector<std::uint32_t> idx(full.indices.size());
        for (std::size_t q = 0; q < binLayout.order.size(); ++q) {
            const std::size_t pos = binLayout.order[q];
            for (std::size_t c = 0; c < 3; ++c) idx[3 * q + c] = full.indices[3 * pos + c];
        }
        nosp::x147::GlFinish();
        const auto t0 = std::chrono::steady_clock::now();
        const bool ok = binned.Create(sh.api, vboA, idx.size(), idx.data(), false, err);
        nosp::x147::GlFinish();
        const auto t1 = std::chrono::steady_clock::now();
        if (!ok) throw std::runtime_error(err);
        const auto ns = static_cast<std::uint64_t>(std::chrono::duration_cast<std::chrono::nanoseconds>(t1 - t0).count());
        for (const ArmArg& x : arms) {
            if (x.kind == ArmKind::Bins) uploadRows.push_back(UploadRow{ kFullEntry, x.name, triCount, ns });
        }
        binnedBytes = static_cast<std::uint64_t>(idx.size() * sizeof(std::uint32_t)) + binLayout.TableBytes();
        binScratch.Reserve(binLayout);
    }

    // The live arms: each its own upload of the full mesh (as full_b), its cluster boxes and one query per cluster.
    std::vector<std::unique_ptr<LiveState>> live(arms.size());
    const std::vector<std::uint8_t> allGroups(groupCount, 1);
    for (std::size_t i = 0; i < arms.size(); ++i) {
        if (arms[i].kind != ArmKind::Live) continue;
        auto L = std::make_unique<LiveState>();
        L->cluster = arms[i].cluster;
        L->clusters = BuildClusters(layout.groups, groupLo, groupHi, L->cluster);
        uploadRows.push_back(UploadRow{ kFullEntry, arms[i].name, triCount, UploadTimed(sh.api, full, L->vbo, L->mesh) });
        const IndexedMesh boxMesh = BuildBoxMesh(L->clusters);
        if (!L->boxVbo.Create(sh.api, boxMesh.positions.data(), boxMesh.positions.size(), err) ||
            !L->boxes.Create(sh.api, L->boxVbo, boxMesh.indices.size(), boxMesh.indices.data(), false, err) ||
            !L->queries.Init(L->clusters.size(), err)) {
            std::fprintf(stderr, "%s live arm %s: %s\n", kTag, arms[i].name.c_str(), err.c_str());
            return 2;
        }
        L->prePass.counts.reserve(groupCount);
        L->prePass.offsets.reserve(groupCount);
        std::size_t keptAll = 0;
        BuildRanges(allGroups, layout.groups, L->prePass, keptAll); // the first view's pre-pass: every group
        L->visible.assign(groupCount, 0);
        L->visibleBin.assign(rows.size() * groupCount, 0);
        L->order.reserve(L->clusters.size());
        L->dist.reserve(L->clusters.size());
        live[i] = std::move(L);
    }

    // Bytes per unit: the full units hold the full mesh;
    // a mask arm holds the shared buffer plus its range table; a back-face arm holds the resident vertex buffer and its index
    // buffer, sized for the full mesh; a copies arm sums its per-view uploads (total) and keeps the largest held (peak).
    std::vector<std::uint64_t> totalBytes(unitCount, 0);
    std::vector<std::uint64_t> peakBytes(unitCount, 0);
    for (std::size_t u = 0; u < kFirstArm; ++u) {
        totalBytes[u] = fullBytes;
        peakBytes[u] = fullBytes;
    }
    for (std::size_t i = 0; i < arms.size(); ++i) {
        const std::size_t u = kFirstArm + i;
        if (arms[i].kind == ArmKind::Mask) totalBytes[u] = fullBytes + groupCount * kRangeEntryBytes;
        // A bins arm: the shared vertex buffer and full's index buffer are not needed by it, but the mesh's positions are;
        // counted as the full mesh's positions and its own index buffer and tables (the full index buffer stays counted too).
        if (arms[i].kind == ArmKind::Bins) totalBytes[u] = fullBytes + binnedBytes;
        if (arms[i].kind == ArmKind::BackfacePoint || arms[i].kind == ArmKind::CellsBackface) totalBytes[u] = fullBytes;
        if (arms[i].kind == ArmKind::Live) {
            totalBytes[u] = fullBytes + live[i]->clusters.size() * (kBoxCorners * 3 * sizeof(float) +
                                                                    kBoxIndices * sizeof(std::uint32_t));
        }
        if (arms[i].kind != ArmKind::Copies) peakBytes[u] = totalBytes[u];
    }

    // Per view storage, reserved once: the mask arms' ranges, the per-view meshes, the masks and the kept order.
    std::vector<RangeList> ranges(arms.size());
    for (RangeList& list : ranges) {
        list.counts.reserve(groupCount);
        list.offsets.reserve(groupCount);
    }
    std::vector<PerViewMesh> perView(arms.size());
    std::vector<std::uint8_t> viewMask(triCount, 0);
    std::vector<std::uint32_t> keptOrder;
    keptOrder.reserve(triCount);
    std::vector<std::uint32_t> keptPos;
    keptPos.reserve(triCount);
    std::vector<std::uint32_t> dynIdx;
    dynIdx.reserve(3 * triCount);
    IndexedMesh viewMesh;
    viewMesh.positions.reserve(9 * triCount);
    viewMesh.indices.reserve(3 * triCount);
    std::vector<std::uint32_t> skippedRows;

    std::vector<DrawSpec> specs(unitCount);
    std::vector<std::size_t> keptCount(unitCount, 0);
    std::vector<std::size_t> rangeCount(unitCount, 0);
    specs[0] = WholeSpec(&fullA, static_cast<std::uint32_t>(3 * triCount));
    specs[1] = WholeSpec(&fullB, static_cast<std::uint32_t>(3 * triCount));
    keptCount[0] = triCount;
    keptCount[1] = triCount;
    rangeCount[0] = 1;
    rangeCount[1] = 1;
    std::vector<double> prepNs(unitCount, 0.0); // per view: a back-face arm's CPU build + index upload (median)
    std::vector<std::uint64_t> prepSamples;
    prepSamples.reserve(a.prepRepeats);
    std::vector<std::size_t> queryCount(unitCount, 0);
    std::vector<std::size_t> groupsShown(unitCount, groupCount);
    std::vector<std::uint32_t> unitDraws(unitCount, a.draws);
    const std::uint32_t liveDraws = a.liveDraws == 0 ? a.draws : a.liveDraws;
    for (std::size_t i = 0; i < arms.size(); ++i) {
        if (arms[i].kind == ArmKind::Live) {
            unitDraws[kFirstArm + i] = liveDraws;
            queryCount[kFirstArm + i] = live[i]->clusters.size();
        }
    }

    std::vector<int> keys(unitCount);
    std::iota(keys.begin(), keys.end(), 0); // one key per unit: the order rule keeps each unit apart from itself
    std::vector<std::vector<std::uint64_t>> samples(unitCount);
    std::vector<std::vector<std::uint64_t>> cpuSamples(unitCount);
    std::vector<std::uint64_t> cpuRound(unitCount, 0);
    std::vector<DrawRow> drawRows;
    drawRows.reserve(rows.size() * unitCount);

    std::mt19937 orderRng(a.orderSeed);
    std::uint64_t adjacent = 0;
    const auto clock0 = std::chrono::steady_clock::now();

    for (std::size_t r = 0; r < rows.size(); ++r) {
        const std::uint32_t row = rows[r];
        const Camera3D& camera = poses[row].camera;

        // Untimed work of this view: the units of each user arm (the live arms are drawn by LiveUnit).
        for (std::size_t i = 0; i < arms.size(); ++i) {
            const std::size_t u = kFirstArm + i;
            const ArmArg& arm = arms[i];
            if (arm.kind == ArmKind::Live) {
                specs[u] = DrawSpec{};
                rangeCount[u] = live[i]->clusters.size();
                continue;
            }
            if (arm.kind != ArmKind::BackfacePoint) {
                groupsShown[u] = static_cast<std::size_t>(
                    std::count(arm.keep.begin() + static_cast<std::ptrdiff_t>(r * groupCount),
                               arm.keep.begin() + static_cast<std::ptrdiff_t>((r + 1) * groupCount), std::uint8_t{ 1 }));
            }
            if (arm.kind == ArmKind::Bins) {
                // Untimed here: only the row's kept_triangles and ranges (and the skip rule). The timed rounds redo this
                // work in every draw iteration (BinsUnit).
                const std::span<const std::uint8_t> keep(arm.keep.data() + r * groupCount, groupCount);
                rangeCount[u] = BuildBinRanges(binLayout, keep, camera.position, binScratch);
                keptCount[u] = RangeTriangles(binScratch);
                specs[u] = DrawSpec{};
                continue;
            }
            if (arm.kind == ArmKind::Mask) {
                const std::span<const std::uint8_t> keep(arm.keep.data() + r * groupCount, groupCount);
                std::size_t kept = 0;
                rangeCount[u] = BuildRanges(keep, layout.groups, ranges[i], kept);
                keptCount[u] = kept;
                specs[u] = RangeSpec(&fullA, ranges[i]);
                continue;
            }

            if (arm.kind == ArmKind::Copies) {
                keptOrder.clear();
                for (std::size_t g = 0; g < groupCount; ++g) {
                    if (arm.keep[r * groupCount + g] == 0) continue;
                    const GroupRange& gr = layout.groups[g];
                    for (std::uint32_t k = 0; k < gr.triangles; ++k) {
                        keptOrder.push_back(layout.order[gr.firstTriangle + k]);
                    }
                }
                keptCount[u] = keptOrder.size();
                if (keptOrder.empty()) {
                    specs[u] = DrawSpec{};
                    rangeCount[u] = 0;
                    continue;
                }
                WeldTriangles(tris, keptOrder, viewMesh);
                PerViewMesh& pv = perView[i];
                pv.vertices = std::make_unique<nosp::x147::GpuVertexBuffer>();
                pv.indices = std::make_unique<nosp::x147::GpuIndexBuffer>();
                const std::uint64_t bytes = MeshBytes(viewMesh);
                const std::uint64_t ns = UploadTimed(sh.api, viewMesh, *pv.vertices, *pv.indices);
                uploadRows.push_back(UploadRow{ kPerViewEntry, arm.name, keptCount[u], ns });
                totalBytes[u] += bytes;
                peakBytes[u] = std::max(peakBytes[u], bytes);
                specs[u] = WholeSpec(pv.indices.get(), static_cast<std::uint32_t>(3 * keptCount[u]));
                rangeCount[u] = 1;
                continue;
            }

            // Back-face arms: exact back-face culling at the camera position with the ball veto (idea 100's rule). The
            // cells_backface arm first keeps only the groups its mask row marks 1. The kept triangles are positions in the draw
            // order, so their three indices are the full mesh's own indices: drawn from this arm's resident index buffer.
            // NEW in idea 147: this per-view CPU build and its index upload are TIMED (GL finished before and after),
            // --prep-repeats samples, the median is the row's prep_ns. Idea 121 did this work before the timer.
            nosp::x147::GpuIndexBuffer& dyn = *dynIndex[i];
            prepSamples.clear();
            for (std::uint32_t rep = 0; rep < a.prepRepeats; ++rep) {
                nosp::x147::GlFinish();
                const auto p0 = std::chrono::steady_clock::now();
                MarkBackfaceRemoval(tris, topo.closedTriangle, camera.position, 0.0f, viewMask);
                ApplyBallVeto(topo, camera.position, 0.0f, viewMask);
                keptPos.clear();
                if (arm.kind == ArmKind::BackfacePoint) {
                    for (std::size_t p = 0; p < triCount; ++p) {
                        if (viewMask[layout.order[p]] == 0) keptPos.push_back(static_cast<std::uint32_t>(p));
                    }
                } else {
                    for (std::size_t g = 0; g < groupCount; ++g) {
                        if (arm.keep[r * groupCount + g] == 0) continue;
                        const GroupRange& gr = layout.groups[g];
                        for (std::uint32_t k = 0; k < gr.triangles; ++k) {
                            const std::uint32_t p = gr.firstTriangle + k;
                            if (viewMask[layout.order[p]] == 0) keptPos.push_back(p);
                        }
                    }
                }
                dynIdx.clear();
                for (const std::uint32_t p : keptPos) {
                    for (std::size_t c = 0; c < 3; ++c) dynIdx.push_back(full.indices[3 * static_cast<std::size_t>(p) + c]);
                }
                if (!dynIdx.empty()) dyn.Upload(0, dynIdx);
                nosp::x147::GlFinish();
                const auto p1 = std::chrono::steady_clock::now();
                prepSamples.push_back(
                    static_cast<std::uint64_t>(std::chrono::duration_cast<std::chrono::nanoseconds>(p1 - p0).count()));
            }
            double prepMin = 0.0;
            Stats(prepSamples, 1, prepNs[u], prepMin);
            keptCount[u] = keptPos.size();
            if (keptPos.empty()) {
                specs[u] = DrawSpec{};
                rangeCount[u] = 0;
                continue;
            }
            specs[u] = WholeSpec(&dyn, static_cast<std::uint32_t>(dynIdx.size()));
            rangeCount[u] = 1;
        }

        // A view where some user arm draws nothing is skipped in every arm (equally): an empty query has no time to report.
        // Its row number goes to the header's skipped_rows; the flow excludes it from every arm.
        bool skip = false;
        for (std::size_t i = 0; i < arms.size(); ++i) {
            skip = skip || (arms[i].kind != ArmKind::Live && keptCount[kFirstArm + i] == 0);
        }
        if (skip) {
            skippedRows.push_back(row);
            for (PerViewMesh& pv : perView) {
                pv.indices.reset();
                pv.vertices.reset();
            }
            continue;
        }

        // Timing: one round draws every unit once, in idea 80's order.
        for (auto& s : samples) {
            s.clear();
            s.reserve(a.repeats);
        }
        for (auto& s : cpuSamples) {
            s.clear();
            s.reserve(a.repeats);
        }
        int previous = kNoUnit;
        const std::uint32_t rounds = a.warmup + a.repeats;
        for (std::uint32_t rd = 0; rd < rounds; ++rd) {
            const std::vector<std::size_t> order = DrawOrder(orderRng, keys, previous);
            for (std::size_t k = 0; k < unitCount; ++k) {
                const std::size_t u = order[k];
                if (keys[u] == previous) ++adjacent; // DrawOrder keeps this at 0
                previous = keys[u];
                const std::size_t ai = u - kFirstArm;
                if (u >= kFirstArm && live[ai]) {
                    cpuRound[u] = LiveUnit(target.Get(), camera, *live[ai], sh, timer, k, unitDraws[u]);
                } else if (u >= kFirstArm && arms[ai].kind == ArmKind::Bins) {
                    const std::span<const std::uint8_t> keep(arms[ai].keep.data() + r * groupCount, groupCount);
                    cpuRound[u] = BinsUnit(target.Get(), camera, binLayout, keep, binned, binScratch, sh, timer, k,
                                           unitDraws[u]);
                } else {
                    cpuRound[u] = DrawUnit(target.Get(), camera, specs[u], sh, timer, k, unitDraws[u]);
                }
            }
            nosp::x147::GlFinish();
            if (rd >= a.warmup) {
                for (std::size_t k = 0; k < unitCount; ++k) samples[order[k]].push_back(timer.Elapsed(k));
                for (std::size_t u = 0; u < unitCount; ++u) cpuSamples[u].push_back(cpuRound[u]);
            }
        }

        // The live arms' results of the view's last round (untimed; every round ended with glFinish): every group of a
        // passed cluster is visible; the visible groups are the next view's pre-pass.
        for (std::size_t i = 0; i < arms.size(); ++i) {
            if (!live[i]) continue;
            LiveState& L = *live[i];
            for (std::size_t c = 0; c < L.clusters.size(); ++c) {
                const std::uint8_t passed = L.queries.AnySamplesPassed(c) ? 1 : 0;
                for (std::uint32_t k = 0; k < L.clusters[c].groups; ++k) L.visible[L.clusters[c].firstGroup + k] = passed;
            }
            std::size_t kept = 0;
            BuildRanges(L.visible, layout.groups, L.prePass, kept);
            keptCount[kFirstArm + i] = kept;
            groupsShown[kFirstArm + i] =
                static_cast<std::size_t>(std::count(L.visible.begin(), L.visible.end(), std::uint8_t{ 1 }));
            std::copy(L.visible.begin(), L.visible.end(),
                      L.visibleBin.begin() + static_cast<std::ptrdiff_t>(r * groupCount));
        }

        // Report: the two full units, then each user arm. Full units report entry -1, per-view arms -2.
        const auto emit = [&](const std::string& name, std::int32_t entryColumn, std::size_t u) {
            DrawRow d;
            d.view = row;
            d.entry = entryColumn;
            d.arm = name;
            d.kept = keptCount[u];
            d.ranges = rangeCount[u];
            d.queries = queryCount[u];
            d.visibleGroups = groupsShown[u];
            d.prepNs = prepNs[u];
            Stats(samples[u], unitDraws[u], d.median, d.minimum);
            double cpuMin = 0.0;
            Stats(cpuSamples[u], unitDraws[u], d.cpuMedian, cpuMin);
            drawRows.push_back(std::move(d));
        };
        emit("full", kFullEntry, 0);
        emit("full_b", kFullEntry, 1);
        for (std::size_t i = 0; i < arms.size(); ++i) emit(arms[i].name, kPerViewEntry, kFirstArm + i);

        // The per-view meshes of this view are released before the next view builds its own.
        for (PerViewMesh& pv : perView) {
            pv.indices.reset();
            pv.vertices.reset();
        }
    }

    const double seconds = std::chrono::duration<double>(std::chrono::steady_clock::now() - clock0).count();
    const int powerEnd = nosp::tools::AcLineStatus();
    if (powerEnd != 1 && !a.allowBattery) {
        std::fprintf(stderr, "%s power ended %s; the timings are not reported\n", kTag,
                     powerEnd == 0 ? "on battery" : "unknown");
        return 3;
    }

    std::string drawCsv = "# nosp_x147_table_normal_bins v1\n";
    char buf[512];
    drawCsv += "# renderer=" + renderer + "\n# vendor=" + vendor + "\n";
    std::snprintf(buf, sizeof buf, "# discrete_requested=%d discrete_exports_compiled=%d\n", a.noDiscrete ? 0 : 1,
                  kDiscreteExportsCompiled);
    drawCsv += buf;
    std::snprintf(buf, sizeof buf, "# power_start=%d power_end=%d allow_battery=%d\n", powerStart, powerEnd,
                  a.allowBattery ? 1 : 0);
    drawCsv += buf;
    std::snprintf(buf, sizeof buf, "# order_seed=%u\n# adjacent_same_mesh=%llu\n", a.orderSeed,
                  static_cast<unsigned long long>(adjacent));
    drawCsv += buf;
    std::snprintf(buf, sizeof buf, "# warmup=%u repeats=%u draws=%u\n", a.warmup, a.repeats, a.draws);
    drawCsv += buf;
    std::snprintf(buf, sizeof buf, "# live_draws=%u\n", liveDraws);
    drawCsv += buf;
    std::snprintf(buf, sizeof buf, "# bins=%u bins_open_always=%u prep_repeats=%u\n", a.bins, a.openAlways, a.prepRepeats);
    drawCsv += buf;
    std::snprintf(buf, sizeof buf, "# bin_ranges=%zu always_triangles=%zu\n", binLayout.bins.size(),
                  binLayout.alwaysTriangles);
    drawCsv += buf;
    std::snprintf(buf, sizeof buf, "# width=%u height=%u fovy=%.9g\n", a.width, a.height, static_cast<double>(a.fovy));
    drawCsv += buf;
    std::snprintf(buf, sizeof buf, "# triangles=%zu groups=%zu arms=%zu views=%zu seconds=%.3f\n", triCount, groupCount,
                  arms.size(), rows.size(), seconds);
    drawCsv += buf;
    for (std::size_t u = 0; u < unitCount; ++u) {
        const std::string name = UnitName(arms, u);
        drawCsv += "# bytes_" + name + "=" + std::to_string(totalBytes[u]) + "\n";
        drawCsv += "# peak_bytes_" + name + "=" + std::to_string(peakBytes[u]) + "\n";
    }
    std::string skipped;
    for (std::size_t k = 0; k < skippedRows.size(); ++k) {
        skipped += (k == 0 ? "" : ",") + std::to_string(skippedRows[k]);
    }
    drawCsv += "# skipped_rows=" + skipped + "\n";
    drawCsv += "view,entry,arm,kept_triangles,median_ns,min_ns,ranges,cpu_ns,queries,visible_groups,prep_ns\n";
    for (const DrawRow& d : drawRows) {
        std::snprintf(buf, sizeof buf, "%u,%d,%s,%zu,%.3f,%.3f,%zu,%.3f,%zu,%zu,%.3f\n", d.view, d.entry, d.arm.c_str(),
                      d.kept, d.median, d.minimum, d.ranges, d.cpuMedian, d.queries, d.visibleGroups, d.prepNs);
        drawCsv += buf;
    }

    std::string cpuCsv = "view,arm,cpu_ns\n";
    for (const DrawRow& d : drawRows) {
        std::snprintf(buf, sizeof buf, "%u,%s,%.3f\n", d.view, d.arm.c_str(), d.cpuMedian);
        cpuCsv += buf;
    }

    std::string uploadCsv = "entry,arm,kept_triangles,upload_ns\n";
    for (const UploadRow& u : uploadRows) {
        std::snprintf(buf, sizeof buf, "%d,%s,%zu,%llu\n", u.entry, u.arm.c_str(), u.kept,
                      static_cast<unsigned long long>(u.uploadNs));
        uploadCsv += buf;
    }

    if (!WriteText(a.outPrefix + "_draw.csv", drawCsv)) return 1;
    if (!WriteText(a.outPrefix + "_upload.csv", uploadCsv)) return 1;
    if (!WriteText(a.outPrefix + "_cpu.csv", cpuCsv)) return 1;
    for (std::size_t i = 0; i < arms.size(); ++i) {
        if (!live[i]) continue;
        const std::string bin(live[i]->visibleBin.begin(), live[i]->visibleBin.end());
        if (!WriteText(a.outPrefix + "_visible_" + arms[i].name + ".bin", bin)) return 1;
    }
    std::fprintf(stderr, "%s done: %zu views, %zu draw rows, %zu uploads, renderer %s, adjacent %llu\n", kTag,
                 rows.size(), drawRows.size(), uploadRows.size(), renderer.c_str(),
                 static_cast<unsigned long long>(adjacent));
    return 0;
}

// ---- self-check (no window, no GL) ---------------------------------------------------------------------

std::vector<std::uintptr_t> OffsetsOf(const RangeList& list) {
    std::vector<std::uintptr_t> out;
    for (const void* p : list.offsets) out.push_back(reinterpret_cast<std::uintptr_t>(p));
    return out;
}

int RunToolSelfCheck() {
    int failures = 0;
    const auto expect = [&failures](bool ok, const char* what) {
        if (ok) return;
        ++failures;
        std::fprintf(stderr, "%s self-check FAILED: %s\n", kTag, what);
    };

    // The arm parser: accepted forms, and the rejected ones, including drive-letter mask paths.
    ArmArg spec;
    std::string err;
    expect(ParseArmArg("a=mask:C:/tmp/m.bin", spec, err) && spec.name == "a" && spec.kind == ArmKind::Mask &&
               spec.maskPath == "C:/tmp/m.bin",
           "NAME=mask:MASKPATH keeps a drive-letter path");
    expect(ParseArmArg("b=copies:C:/tmp/c.bin", spec, err) && spec.name == "b" && spec.kind == ArmKind::Copies &&
               spec.maskPath == "C:/tmp/c.bin",
           "NAME=copies:MASKPATH keeps a drive-letter path");
    expect(ParseArmArg("e=backface_point", spec, err) && spec.name == "e" && spec.kind == ArmKind::BackfacePoint,
           "NAME=backface_point is parsed");
    expect(!ParseArmArg("=mask:x", spec, err), "an empty name is rejected");
    expect(!ParseArmArg("c=mask:", spec, err), "a mask arm without a path is rejected");
    expect(!ParseArmArg("c=copies:", spec, err), "a copies arm without a path is rejected");
    expect(!ParseArmArg("d=backface", spec, err), "idea 100's bucket arm is not an arm of this tool");
    expect(!ParseArmArg("d=net:x.mask", spec, err), "idea 100's net arm is not an arm of this tool");
    expect(!ParseArmArg("d=other", spec, err), "an unknown kind is rejected");
    expect(!ParseArmArg("h=backface_points", spec, err), "a near-miss kind is rejected");
    expect(!ParseArmArg("full=mask:x", spec, err), "the reserved name full is rejected");
    expect(!ParseArmArg("full_b=backface_point", spec, err), "the reserved name full_b is rejected");
    expect(!ParseArmArg("full_copy=cells:x", spec, err), "the reserved name full_copy is rejected");
    expect(ParseArmArg("f=cells:C:/tmp/c.bin", spec, err) && spec.kind == ArmKind::CellsBackface &&
               spec.maskPath == "C:/tmp/c.bin",
           "NAME=cells:MASKPATH keeps a drive-letter path");
    expect(!ParseArmArg("bad name=copies:x", spec, err), "a name with a space is rejected");
    expect(ParseArmArg("l=live", spec, err) && spec.kind == ArmKind::Live && spec.cluster == 1, "NAME=live is K = 1");
    expect(ParseArmArg("l16=live:16", spec, err) && spec.kind == ArmKind::Live && spec.cluster == 16,
           "NAME=live:16 is K = 16");
    expect(!ParseArmArg("l=live:0", spec, err), "live:0 is rejected");
    expect(!ParseArmArg("l=live:x", spec, err), "live:x is rejected");
    expect(!ParseArmArg("l=lively", spec, err), "a near-miss of live is rejected");
    {
        Args la;
        expect(SetArg("--live-draws", "8", la) && la.liveDraws == 8, "--live-draws 8 is read");
        Args lb;
        expect(!SetArg("--live-draws", "0", lb), "--live-draws 0 is rejected");
    }
    expect(!ParseArmArg("noequals", spec, err), "a missing = is rejected");

    // Mask reading on tiny in-memory cases.
    std::vector<std::uint8_t> out;
    expect(ParseMaskBytes(std::string("\x01\x00\x01\x00", 4), 4, out, err) &&
               out == std::vector<std::uint8_t>({ 1, 0, 1, 0 }),
           "a 2 x 2 mask is read row-major");
    expect(!ParseMaskBytes(std::string("\x01\x00\x01", 3), 4, out, err), "a short mask is rejected");
    expect(!ParseMaskBytes(std::string("\x01\x02\x01\x00", 4), 4, out, err), "a mask byte other than 0 or 1 is rejected");
    expect(ParseMaskBytes(std::string("\x01\x00\x00\x00\x01\x01", 6), 6, out, err) &&
               out == std::vector<std::uint8_t>({ 1, 0, 0, 0, 1, 1 }) && out[1 * 3 + 1] == 1 && out[0 * 3 + 1] == 0,
           "a 2 x 3 mask is read row-major");

    // The layout: triangles 0..3 in groups {1, 0, 1, 2}: draw order 1, 0, 2, 3 (ascending id inside a group).
    Groups toy;
    toy.groupOf = { 1, 0, 1, 2 };
    toy.desc.resize(3);
    const Layout lay = BuildLayout(toy);
    expect(lay.order == std::vector<std::uint32_t>({ 1, 0, 2, 3 }),
           "triangles are ordered by group, ascending id within a group");
    expect(lay.groups[1].firstIndex == 3 && lay.groups[1].indexCount == 6 && lay.groups[1].triangles == 2,
           "group 1 is one run of two triangles");

    // Range merging on a 6-group table of 1, 1, 2, 1, 1, 1 triangles, with a gap after group 1 and after group 3.
    const std::vector<GroupRange> table = {
        { 0, 3, 0, 1 }, { 3, 3, 1, 1 }, { 6, 6, 2, 2 }, { 12, 3, 4, 1 }, { 15, 3, 5, 1 }, { 18, 3, 6, 1 } };
    RangeList list;
    list.counts.reserve(table.size());
    list.offsets.reserve(table.size());
    std::size_t kept = 0;
    std::size_t n = BuildRanges(std::vector<std::uint8_t>{ 1, 1, 0, 1, 1, 0 }, table, list, kept);
    expect(n == 2 && list.counts == std::vector<int>({ 6, 6 }) && OffsetsOf(list) == std::vector<std::uintptr_t>({ 0, 48 }) &&
               kept == 4,
           "adjacent kept groups merge into one range each (1 1 0 1 1 0)");
    n = BuildRanges(std::vector<std::uint8_t>{ 1, 0, 1, 0, 1, 0 }, table, list, kept);
    expect(n == 3 && list.counts == std::vector<int>({ 3, 6, 3 }) &&
               OffsetsOf(list) == std::vector<std::uintptr_t>({ 0, 24, 60 }) && kept == 4,
           "gapped groups stay separate ranges (1 0 1 0 1 0)");
    n = BuildRanges(std::vector<std::uint8_t>{ 1, 1, 1, 1, 1, 1 }, table, list, kept);
    expect(n == 1 && list.counts == std::vector<int>({ 21 }) && kept == 7, "every group kept is one range of 21 indices");
    n = BuildRanges(std::vector<std::uint8_t>{ 0, 0, 0, 0, 0, 0 }, table, list, kept);
    expect(n == 0 && list.counts.empty() && kept == 0, "no group kept is no range");

    // Clusters of K = 4 over the 6-group table (the last cluster is shorter), their boxes, and the box index layout.
    {
        std::vector<Vector3> lo(table.size());
        std::vector<Vector3> hi(table.size());
        for (std::size_t g = 0; g < table.size(); ++g) {
            lo[g] = Vector3{ static_cast<float>(g), 0.0f, 0.0f };
            hi[g] = Vector3{ static_cast<float>(g) + 1.0f, 1.0f, 1.0f };
        }
        const std::vector<Cluster> cl = BuildClusters(table, lo, hi, 4);
        expect(cl.size() == 2 && cl[0].groups == 4 && cl[1].groups == 2, "6 groups in clusters of 4: 4 + 2");
        expect(cl[0].firstIndex == 0 && cl[0].indexCount == 15 && cl[1].firstIndex == 15 && cl[1].indexCount == 6,
               "a cluster is the contiguous index range of its groups");
        expect(cl[0].lo.x < 0.0f && cl[0].hi.x > 4.0f && cl[0].hi.x < 4.01f && cl[1].lo.x < 4.0f && cl[1].hi.x > 6.0f,
               "a cluster box is the padded union of its groups' boxes");
        const std::vector<Cluster> one = BuildClusters(table, lo, hi, 1);
        expect(one.size() == table.size() && one[3].firstIndex == 12 && one[3].indexCount == 3, "K = 1 is one cluster per group");
        const IndexedMesh boxes = BuildBoxMesh(cl);
        bool inOwn = boxes.indices.size() == 2 * kBoxIndices && boxes.positions.size() == 2 * kBoxCorners * 3;
        for (std::size_t c = 0; inOwn && c < 2; ++c) {
            for (std::size_t k = 0; k < kBoxIndices; ++k) {
                const std::uint32_t v = boxes.indices[c * kBoxIndices + k];
                inOwn = inOwn && v >= c * kBoxCorners && v < (c + 1) * kBoxCorners;
            }
        }
        expect(inOwn, "box c's 36 indices start at 36 c and point into its own 8 corners");
        // Front to back from far to the left: cluster 0 (centre x about 2) before cluster 1 (about 5); from the right, reversed.
        std::vector<std::uint32_t> order;
        std::vector<float> dist;
        FrontToBack(cl, Vector3{ -10.0f, 0.5f, 0.5f }, order, dist);
        expect(order == std::vector<std::uint32_t>({ 0, 1 }), "front to back from the left: 0 then 1");
        FrontToBack(cl, Vector3{ 20.0f, 0.5f, 0.5f }, order, dist);
        expect(order == std::vector<std::uint32_t>({ 1, 0 }), "front to back from the right: 1 then 0");
        FrontToBack(one, Vector3{ 2.5f, 0.5f, 0.5f }, order, dist);
        expect(order.size() == 6 && order[0] == 2 && order[5] == 5, "front to back over 6 clusters from the middle");
    }

    // Welding: two triangles sharing an edge have 4 vertices and 6 indices.
    std::vector<Triangle> quad(2);
    quad[0].v0 = Vector3{ 0.0f, 0.0f, 0.0f };
    quad[0].v1 = Vector3{ 1.0f, 0.0f, 0.0f };
    quad[0].v2 = Vector3{ 0.0f, 1.0f, 0.0f };
    quad[1].v0 = Vector3{ 1.0f, 0.0f, 0.0f };
    quad[1].v1 = Vector3{ 1.0f, 1.0f, 0.0f };
    quad[1].v2 = Vector3{ 0.0f, 1.0f, 0.0f };
    IndexedMesh welded;
    const std::vector<std::uint32_t> both = { 0, 1 };
    WeldTriangles(quad, both, welded);
    expect(welded.positions.size() == 12 && welded.indices == std::vector<std::uint32_t>({ 0, 1, 2, 1, 3, 2 }),
           "shared vertices are welded and the index list follows the draw order");

    // The order rule over many rounds, for distinct and repeated keys: each round is a permutation, no two draws of one
    // unit are adjacent, including across rounds, and the first draw of a round never repeats the last of the previous.
    std::mt19937 rng(20261118u);
    for (const std::vector<int>& keys : { std::vector<int>{ 0, 1 }, std::vector<int>{ 0, 1, 2 },
                                          std::vector<int>{ 0, 1, 2, 3, 4 }, std::vector<int>{ 7, 7, 8, 9 } }) {
        const std::size_t count = keys.size();
        constexpr int kRounds = 20000;
        int previous = kNoUnit;
        bool allPermutations = true;
        bool allApart = true;
        bool drew = true;
        try {
            for (int r = 0; r < kRounds; ++r) {
                const std::vector<std::size_t> order = DrawOrder(rng, keys, previous);
                std::vector<std::size_t> sorted = order;
                std::sort(sorted.begin(), sorted.end());
                for (std::size_t k = 0; k < count; ++k) {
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
        expect(allApart, "no two draws of one unit are adjacent, across rounds too");
    }

    // ---- idea 147: the bins arm -----------------------------------------------------------------------------
    expect(ParseArmArg("b=bins:C:/tmp/m.bin", spec, err) && spec.kind == ArmKind::Bins && spec.maskPath == "C:/tmp/m.bin",
           "NAME=bins:MASKPATH keeps a drive-letter path");
    expect(!ParseArmArg("b=bins:", spec, err), "a bins arm without a path is rejected");
    {
        Args ba;
        expect(SetArg("--bins", "6", ba) && ba.bins == 6 && SetArg("--bins", "1", ba) && ba.bins == 1 &&
                   SetArg("--bins", "8", ba) && ba.bins == 8,
               "--bins takes 1, 6 and 8");
        expect(!SetArg("--bins", "7", ba) && !SetArg("--bins", "0", ba), "--bins 7 and 0 are rejected");
        expect(SetArg("--bins-open-always", "0", ba) && ba.openAlways == 0 && SetArg("--bins-open-always", "1", ba) &&
                   ba.openAlways == 1 && !SetArg("--bins-open-always", "2", ba),
               "--bins-open-always takes 0 or 1");
        expect(SetArg("--prep-repeats", "5", ba) && ba.prepRepeats == 5 && !SetArg("--prep-repeats", "0", ba),
               "--prep-repeats takes an integer > 0");
    }
    // The bin of a normal.
    expect(BinOf(1, 0, 0, 6) == 0 && BinOf(-1, 0, 0, 6) == 1 && BinOf(0, 1, 0, 6) == 2 && BinOf(0, -1, 0, 6) == 3 &&
               BinOf(0, 0, 1, 6) == 4 && BinOf(0, 0, -1, 6) == 5 && BinOf(0.6, -0.7, 0.3, 6) == 3,
           "6 bins: the dominant axis and its sign");
    expect(BinOf(0.5, 0.5, 0.5, 8) == 0 && BinOf(-0.5, 0.5, 0.5, 8) == 1 && BinOf(0.5, -0.5, 0.5, 8) == 2 &&
               BinOf(0.5, 0.5, -0.5, 8) == 4 && BinOf(-0.5, -0.5, -0.5, 8) == 7,
           "8 bins: the octant of the normal");
    expect(BinOf(0.3, -0.2, 0.9, 1) == 0, "1 bin: every normal is bin 0");
    // The cone test by hand: a flat patch facing +z around the origin, radius 0.1.
    {
        BinCone flat;
        flat.cx = flat.cy = flat.cz = 0.0f;
        flat.ax = 0.0f; flat.ay = 0.0f; flat.az = 1.0f;
        flat.cosT = static_cast<float>(std::cos(0.2));
        flat.sinT = static_cast<float>(std::sin(0.2));
        flat.r = 0.1f;
        expect(ConeSide(flat, 0.0f, 0.0f, 5.0f) == kSideFront, "an eye in front of a +z patch: all front");
        expect(ConeSide(flat, 0.0f, 0.0f, -5.0f) == kSideBack, "an eye behind a +z patch: all back");
        expect(ConeSide(flat, 5.0f, 0.0f, 0.0f) == kSideMixed, "an eye in the patch's plane: not proven (drawn)");
        expect(ConeSide(flat, 5.0f, 0.0f, -0.5f) == kSideMixed, "an eye just behind the plane, inside the cone's doubt: drawn");
        expect(ConeSide(flat, 0.0f, 0.0f, -0.05f) == kSideMixed, "an eye inside the sphere: drawn");
        const BinCone never;
        expect(ConeSide(never, 0.0f, 0.0f, -5.0f) == kSideMixed && ConeSide(never, 0.0f, 0.0f, 5.0f) == kSideMixed,
               "the default cone is never all-back or all-front");
    }
    // Conservative-ness on a built-in mesh: a closed sphere (528 triangles), an open 8-triangle patch and one degenerate
    // triangle, idea 79's groups of at most 8. For every K and tail rule, over 600 eyes (far, near, grazing, inside):
    // a triangle the bins arm does not send is in a kept group, is not degenerate, and is back-facing for the eye by the
    // exact double test dot(cross(v1 - v0, v2 - v0), eye - v0) <= 0; with the open tail on it is also closed. A triangle of a
    // dropped group is never sent; no triangle is sent twice; adjacent ranges are merged; the 4-wide classes equal the
    // scalar ones; and from far away the bins do skip a real share of the sphere.
    {
        std::vector<Triangle> mesh;
        const auto addTri = [&mesh](Vector3 p0, Vector3 p1, Vector3 p2, bool outward) {
            if (outward) {
                const double ux = static_cast<double>(p1.x) - p0.x, uy = static_cast<double>(p1.y) - p0.y,
                             uz = static_cast<double>(p1.z) - p0.z;
                const double vx = static_cast<double>(p2.x) - p0.x, vy = static_cast<double>(p2.y) - p0.y,
                             vz = static_cast<double>(p2.z) - p0.z;
                const double nx = uy * vz - uz * vy, ny = uz * vx - ux * vz, nz = ux * vy - uy * vx;
                const double mx = static_cast<double>(p0.x) + p1.x + p2.x, my = static_cast<double>(p0.y) + p1.y + p2.y,
                             mz = static_cast<double>(p0.z) + p1.z + p2.z;
                if (nx * mx + ny * my + nz * mz < 0.0) std::swap(p1, p2);
            }
            Triangle t;
            t.v0 = p0;
            t.v1 = p1;
            t.v2 = p2;
            mesh.push_back(t);
        };
        constexpr int kRings = 12;
        constexpr int kSegs = 24;
        constexpr double kPi = 3.14159265358979323846;
        const auto point = [&](int i, int j) {
            if (i == 0) return Vector3{ 0.0f, 1.0f, 0.0f };
            if (i == kRings) return Vector3{ 0.0f, -1.0f, 0.0f };
            const double th = kPi * i / kRings;
            const double ph = 2.0 * kPi * (j % kSegs) / kSegs;
            return Vector3{ static_cast<float>(std::sin(th) * std::cos(ph)), static_cast<float>(std::cos(th)),
                            static_cast<float>(std::sin(th) * std::sin(ph)) };
        };
        for (int i = 0; i < kRings; ++i) {
            for (int j = 0; j < kSegs; ++j) {
                const Vector3 p00 = point(i, j), p10 = point(i + 1, j), p11 = point(i + 1, j + 1), p01 = point(i, j + 1);
                if (i == 0) addTri(p00, p10, p11, true);
                else if (i == kRings - 1) addTri(p00, p10, p01, true);
                else {
                    addTri(p00, p10, p11, true);
                    addTri(p00, p11, p01, true);
                }
            }
        }
        const std::size_t sphereTris = mesh.size();
        for (int i = 0; i < 2; ++i) {
            for (int j = 0; j < 2; ++j) {
                const float x0 = -0.5f + 0.5f * static_cast<float>(i), y0 = -0.5f + 0.5f * static_cast<float>(j);
                const Vector3 q00{ x0, y0, 3.0f }, q10{ x0 + 0.5f, y0, 3.0f }, q11{ x0 + 0.5f, y0 + 0.5f, 3.0f },
                    q01{ x0, y0 + 0.5f, 3.0f };
                addTri(q00, q10, q11, false);
                addTri(q00, q11, q01, false);
            }
        }
        addTri(Vector3{ 5.0f, 5.0f, 5.0f }, Vector3{ 5.0f, 5.0f, 5.0f }, Vector3{ 6.0f, 5.0f, 5.0f }, false);
        const std::size_t degenerate = mesh.size() - 1;
        expect(sphereTris == 528, "the built-in sphere has 528 triangles");

        const Topology topoM = AnalyseTopology(mesh);
        std::size_t closedCount = 0;
        for (std::size_t t = 0; t < mesh.size(); ++t) closedCount += topoM.closedTriangle[t] != 0 ? 1 : 0;
        expect(closedCount == sphereTris, "the sphere is closed, the patch and the degenerate triangle are open");
        const Groups groupsM = BuildGroups(mesh, topoM, 8);
        const Layout layM = BuildLayout(groupsM);
        const std::size_t gM = layM.groups.size();

        std::vector<Vector3> eyes;
        std::mt19937 eyeRng(147u);
        std::uniform_real_distribution<float> uni(-1.0f, 1.0f);
        const float dists[] = { 0.3f, 1.02f, 1.2f, 2.0f, 5.0f, 50.0f };
        while (eyes.size() < 600) {
            const Vector3 dir{ uni(eyeRng), uni(eyeRng), uni(eyeRng) };
            const float len = std::sqrt(dir.x * dir.x + dir.y * dir.y + dir.z * dir.z);
            if (len < 0.1f) continue;
            const float d = dists[eyes.size() % 6] / len;
            eyes.push_back(Vector3{ dir.x * d, dir.y * d, dir.z * d });
        }
        eyes.push_back(Vector3{ 0.0f, 0.0f, 3.0f });   // on the open patch's plane
        eyes.push_back(Vector3{ 0.0f, 0.0f, 10.0f });  // in front of the patch
        eyes.push_back(Vector3{ 0.0f, 0.0f, 2.0f });   // behind the patch, in front of the sphere
        eyes.push_back(Vector3{ 3.0f, 0.0f, 0.0f });
        eyes.push_back(Vector3{ 0.0f, -4.0f, 0.0f });

        for (const std::uint32_t k : { 1u, 6u, 8u }) {
            for (const bool openAlways : { true, false }) {
                const BinLayout bl = BuildBinLayout(mesh, topoM.closedTriangle, layM, k, openAlways);
                bool permutation = bl.order.size() == mesh.size() && bl.walk.size() == gM && bl.groupCone.count == gM;
                for (std::size_t g = 0; permutation && g < gM; ++g) {
                    std::vector<std::uint32_t> part(bl.order.begin() + layM.groups[g].firstTriangle,
                                                    bl.order.begin() + layM.groups[g].firstTriangle + layM.groups[g].triangles);
                    std::sort(part.begin(), part.end());
                    for (std::size_t i = 0; i < part.size(); ++i) {
                        permutation = permutation && part[i] == layM.groups[g].firstTriangle + i;
                    }
                    const GroupWalk& w = bl.walk[g];
                    std::uint32_t cursor = w.firstIndex;
                    for (std::uint32_t b = w.binBegin; b < w.binEnd; ++b) {
                        permutation = permutation && bl.bins[b].firstIndex == cursor && bl.bins[b].indexCount > 0;
                        cursor += bl.bins[b].indexCount;
                    }
                    permutation = permutation && w.tailFirst == cursor && cursor + w.tailCount == w.firstIndex + w.indexCount &&
                                  w.binEnd - w.binBegin <= k;
                }
                expect(permutation, "the binned order keeps every group's triangles in its own range: bins, then the tail");
                expect(openAlways ? bl.alwaysTriangles == mesh.size() - sphereTris : bl.alwaysTriangles == 1,
                       "the always-drawn tail holds the degenerate triangle (and the open ones when asked)");
                if (!permutation) continue;

                BinScratch scratch;
                scratch.Reserve(bl);
                std::vector<std::uint8_t> keepAll(gM, 1);
                std::vector<std::uint8_t> keepSome(gM, 1);
                for (std::size_t g = 0; g < gM; g += 3) keepSome[g] = 0;
                std::vector<std::uint8_t> sent(mesh.size(), 0);
                bool conservative = true, onlyKept = true, once = true, merged = true, sameClass = true, tailKept = true;
                std::size_t farSkipped = 0, farTotal = 0, farBack = 0;
                for (std::size_t e = 0; e < eyes.size(); ++e) {
                    const Vector3 eye = eyes[e];
                    const std::vector<std::uint8_t>& keep = (e % 4 == 3) ? keepSome : keepAll;
                    const std::size_t rangeN = BuildBinRanges(bl, keep, eye, scratch);
                    for (std::size_t g = 0; g < gM; ++g) {
                        sameClass = sameClass && scratch.side[g] == ConeSide(bl.groupCone.At(g), eye.x, eye.y, eye.z);
                    }
                    std::fill(sent.begin(), sent.end(), std::uint8_t{ 0 });
                    std::uintptr_t previousEnd = std::numeric_limits<std::uintptr_t>::max();
                    for (std::size_t i = 0; i < rangeN; ++i) {
                        const std::uintptr_t first = reinterpret_cast<std::uintptr_t>(scratch.offsets[i]) / sizeof(std::uint32_t);
                        const auto count = static_cast<std::uintptr_t>(scratch.counts[i]);
                        merged = merged && first != previousEnd && count > 0 && count % 3 == 0 && first % 3 == 0;
                        previousEnd = first + count;
                        for (std::uintptr_t q = first / 3; q < (first + count) / 3; ++q) {
                            const std::uint32_t t = layM.order[bl.order[q]];
                            once = once && sent[t] == 0;
                            sent[t] = 1;
                        }
                    }
                    const float eyeDist = std::sqrt(eye.x * eye.x + eye.y * eye.y + eye.z * eye.z);
                    for (std::size_t t = 0; t < mesh.size(); ++t) {
                        const bool inKept = keep[groupsM.groupOf[t]] != 0;
                        if (!inKept) {
                            onlyKept = onlyKept && sent[t] == 0;
                            continue;
                        }
                        if (sent[t] != 0) continue;
                        const Triangle& tr = mesh[t];
                        const double ux = static_cast<double>(tr.v1.x) - tr.v0.x, uy = static_cast<double>(tr.v1.y) - tr.v0.y,
                                     uz = static_cast<double>(tr.v1.z) - tr.v0.z;
                        const double vx = static_cast<double>(tr.v2.x) - tr.v0.x, vy = static_cast<double>(tr.v2.y) - tr.v0.y,
                                     vz = static_cast<double>(tr.v2.z) - tr.v0.z;
                        const double nx = uy * vz - uz * vy, ny = uz * vx - ux * vz, nz = ux * vy - uy * vx;
                        const double sideOfEye = nx * (static_cast<double>(eye.x) - tr.v0.x) +
                                                 ny * (static_cast<double>(eye.y) - tr.v0.y) +
                                                 nz * (static_cast<double>(eye.z) - tr.v0.z);
                        conservative = conservative && t != degenerate && sideOfEye <= 0.0;
                        tailKept = tailKept && t != degenerate && (!openAlways || topoM.closedTriangle[t] != 0);
                    }
                    if (eyeDist >= 2.0f && e % 4 != 3) {
                        farTotal += sphereTris;
                        for (std::size_t t = 0; t < sphereTris; ++t) {
                            farSkipped += sent[t] == 0 ? 1 : 0;
                            const Triangle& tr = mesh[t];
                            const double ux = static_cast<double>(tr.v1.x) - tr.v0.x, uy = static_cast<double>(tr.v1.y) - tr.v0.y,
                                         uz = static_cast<double>(tr.v1.z) - tr.v0.z;
                            const double vx = static_cast<double>(tr.v2.x) - tr.v0.x, vy = static_cast<double>(tr.v2.y) - tr.v0.y,
                                         vz = static_cast<double>(tr.v2.z) - tr.v0.z;
                            const double nx = uy * vz - uz * vy, ny = uz * vx - ux * vz, nz = ux * vy - uy * vx;
                            const double sideOfEye = nx * (static_cast<double>(eye.x) - tr.v0.x) +
                                                     ny * (static_cast<double>(eye.y) - tr.v0.y) +
                                                     nz * (static_cast<double>(eye.z) - tr.v0.z);
                            farBack += sideOfEye <= 0.0 ? 1 : 0;
                        }
                    }
                }
                expect(conservative, "CONSERVATIVE: every triangle a bins arm skips is back-facing for the eye (exact test)");
                expect(tailKept, "the always-drawn tail is always sent for a kept group");
                expect(onlyKept, "no triangle of a group the table drops is sent");
                expect(once, "no triangle is sent twice");
                expect(merged, "adjacent ranges are merged and hold whole triangles");
                expect(sameClass, "the 4-wide group classes equal the scalar ConeSide");
                const double share = farTotal == 0 ? 0.0 : static_cast<double>(farSkipped) / static_cast<double>(farTotal);
                const double backShare = farTotal == 0 ? 0.0 : static_cast<double>(farBack) / static_cast<double>(farTotal);
                std::fprintf(stderr, "%s self-check: bins %u open_always %d: %zu bins over %zu groups; eyes at 2 to 50 radii skip "
                                     "%.1f %% of the sphere's triangles, %.1f %% are back-facing\n",
                             kTag, k, openAlways ? 1 : 0, bl.bins.size(), gM, 100.0 * share, 100.0 * backShare);
                expect(share > 0.15 && farSkipped <= farBack, "the bins skip a real share of the sphere, never more than its back faces");
            }
        }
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
        nosp::render::MeshLoadResult mesh;
        if (!LoadMesh(args.meshPath, mesh)) return 2;
        const std::span<const Triangle> tris{ mesh.mesh.triangles };
        return Run(args, tris);
    } catch (const std::exception& e) {
        std::fprintf(stderr, "%s %s\n", kTag, e.what());
        return 2;
    }
}
