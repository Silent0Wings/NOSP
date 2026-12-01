// nosp_x241_table_vs_live - idea 241 (owner 2026-12-01): winner 145's tool, copied, with one more arm kind: prev, prev:K,
// live GPU occlusion culling that NEVER WAITS for a query. Everything else is winner 145's tool, unchanged:
//   prev, prev:K per draw iteration: (a) the previous view's query results are read without waiting (result-available,
//                then the result; a result that is not ready counts as visible), (b) the clusters that passed become merged
//                draw ranges (CPU, inside the timed region) drawn with one glMultiDrawElements, colour and depth writes on,
//                (c) one GL_ANY_SAMPLES_PASSED query per cluster box is issued for THIS view, colour and depth writes off,
//                culling off; nothing waits for them and nothing is drawn from them in this frame. Two sets of query
//                objects: one holds the previous view's results (read, never re-issued during this view), the other takes
//                this view's queries; they swap after the view's last round. Before the first timed view one untimed pass
//                draws everything and issues that view's queries (so the first view reads its own results).
//                PREFIX_visible_NAME.bin holds the groups this arm DREW on each view (the previous view's visible set).
// The text below is winner 145's own.
//
// nosp_x145_table_vs_live - idea 145 (owner 2026-11-17): a precomputed table strip of hidden groups against live GPU
// occlusion culling, whole-frame time. Idea 121's tool, copied and renamed; idea 101's occlusion-query code copied.
// Plan: .ignore/implementation/plan_table_vs_live_occlusion.md, sections 1 and 3.
// Geometry (topology, groups, back-face and ball veto): idea 79's sources, compiled by path, never copied.
//
//   nosp_x145_table_vs_live --self-check
//   nosp_x145_table_vs_live [--mode draw] [--mesh OBJ] --max-group N --poses CSV --view-rows FILE --out PREFIX
//                        [--width W] [--height H] --fovy F --warmup W --repeats R --draws N [--live-draws N]
//                        --order-seed S
//                        [--arm NAME=mask:PATH | --arm NAME=live | --arm NAME=live:K | --arm NAME=copies:PATH |
//                         --arm NAME=backface_point]... [--no-discrete] [--allow-battery]
//
// The full mesh is welded once (exact float bits, as idea 79's topology) and its triangles are ordered by idea 79's group, so
// each group is one contiguous index range (GroupRange). full and full_b are two separate resident uploads of it (the A/A
// control), each drawn whole with one glDrawElements. Hardware back-face culling is on in every draw of every unit, except
// the live arms' box queries. Idea 121's full_copy unit is dropped.
//
// Every draw iteration of every unit starts with glClear(GL_DEPTH_BUFFER_BIT) inside the timed region (a frame starts with an
// empty depth buffer; without it the live arm's queries would test against the previous iteration's depth).
//
// Arm kinds:
//   mask:PATH    (the table arm) the one shared buffer of full. PATH is a (views x G) uint8 file, 1 = draw the group. Per view
//                the groups marked 1 become draw ranges of that buffer, adjacent ranges merged, drawn with one
//                glMultiDrawElements. The ranges are built before the view's timing (the table's answer is precomputed).
//   live, live:K live GPU occlusion culling over clusters of K consecutive group ids (K = 1 for plain live; groups are
//                contiguous in the buffer, so a cluster is one contiguous index range; the last cluster may be shorter).
//                Its own resident upload of the full mesh (like full_b) and one resident box buffer (8 padded AABB corners
//                and 36 indices per cluster, the union of its groups' boxes). Per draw iteration: (a) a depth pre-pass of the
//                groups visible on the previous view (every group on the first view), one glMultiDrawElements, colour
//                writes off; (b) the clusters sorted front to back by camera distance to the box centre (inside the timed
//                region: per-frame CPU work), then per cluster one GL_ANY_SAMPLES_PASSED query around its box, colour and
//                depth writes off, culling off; (c) colour and depth writes on, culling on, per cluster in the same order
//                glBeginConditionalRender(query, GL_QUERY_WAIT), its range, glEndConditionalRender. No CPU read-back while
//                timed. After the view's last round (untimed, after glFinish) each cluster's query result is read: every
//                group of a passed cluster is visible; the visible groups are the next view's pre-pass,
//                PREFIX_visible_NAME.bin (views x G uint8, 1 = visible) and the row's visible_groups and kept_triangles.
//                --live-draws N iterations per timer query (default --draws).
//   copies:PATH, cells:PATH, backface_point: idea 121's, unchanged (reported comparisons only).
// A view where any mask, copies, cells or back-face arm keeps nothing is skipped in every arm (equally) and listed in the
// header's skipped_rows.
//
// Draw mode writes PREFIX_draw.csv (columns view,entry,arm,kept_triangles,median_ns,min_ns,ranges,cpu_ns,queries,
// visible_groups; the times are PER DRAW ITERATION: the GPU query time of the N iterations of a unit, divided by N, and the
// CPU steady_clock time around the same work, divided by N; queries = cluster queries per iteration (live), else 0;
// visible_groups = groups visible (live) or groups drawn (others)), PREFIX_upload.csv (entry,arm,kept_triangles,upload_ns)
// and PREFIX_cpu.csv (view,arm,cpu_ns). The header carries bytes_NAME and peak_bytes_NAME per unit, and live_draws.
//
// Round order: idea 80's rule, one std::mt19937 stream seeded by --order-seed, redrawn until no unit is drawn twice in a row,
// including across rounds. Exit codes: 0 ok, 1 write failure, 2 usage or input error, 3 not on AC power without
// --allow-battery. --no-discrete only records the request in the header (the discrete-GPU exports are compiled in).

#include "x79_contract.hpp"

#include "x145_gl.hpp"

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
// NOSP_X145_DISCRETE_EXPORTS to 1, which is the default.
#if !defined(NOSP_X145_DISCRETE_EXPORTS)
#define NOSP_X145_DISCRETE_EXPORTS 0
#endif
#if NOSP_X145_DISCRETE_EXPORTS && defined(_WIN32)
extern "C" {
__declspec(dllexport) unsigned long NvOptimusEnablement = 1;
__declspec(dllexport) int AmdPowerXpressRequestHighPerformance = 1;
}
constexpr int kDiscreteExportsCompiled = 1;
#else
constexpr int kDiscreteExportsCompiled = 0;
#endif

namespace {

constexpr const char* kTag = "[x241_table_vs_live]";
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

enum class ArmKind { Mask, Copies, BackfacePoint, CellsBackface, Live };

struct ArmArg {
    std::string name;
    ArmKind kind = ArmKind::Mask;
    std::string maskPath;            ///< Mask and Copies
    std::vector<std::uint8_t> keep;  ///< Mask, Copies and CellsBackface: views x groups, row-major, 1 = draw the group
    std::uint32_t cluster = 1;       ///< Live: K consecutive groups per query
    bool noWait = false;             ///< Live, idea 241: prev / prev:K, the previous view's results, never waiting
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
    std::vector<std::string> armSpecs;
};

void Usage() {
    std::fprintf(stderr,
                 "usage: nosp_x241_table_vs_live --self-check\n"
                 "       nosp_x241_table_vs_live [--mode draw] [--mesh OBJ] --max-group N --poses CSV --view-rows FILE\n"
                 "                        --out PREFIX [--width W] [--height H] --fovy F --warmup W --repeats R --draws N\n"
                 "                        [--live-draws N] --order-seed S [--arm NAME=mask:MASKPATH | --arm NAME=live[:K] |\n"
                 "                         --arm NAME=copies:MASKPATH | --arm NAME=backface_point]... [--no-discrete]\n"
                 "                        [--allow-battery]\n"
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
    if (u == 0) return Bad(flag, "an integer > 0");
    if (flag == "--max-group") a.maxGroup = u;
    else if (flag == "--repeats") a.repeats = u;
    else if (flag == "--draws") a.draws = u;
    else if (flag == "--live-draws") a.liveDraws = u;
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
        "--repeats", "--draws", "--live-draws", "--order-seed", "--arm"};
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
    const bool prevKind = kind == "prev" || kind.rfind("prev:", 0) == 0; // idea 241
    if (kind == "live" || kind.rfind("live:", 0) == 0 || prevKind) {
        spec.kind = ArmKind::Live;
        spec.noWait = prevKind;
        spec.cluster = 1;
        if (kind.size() > 4) {
            std::uint32_t k = 0;
            if (!ParseU32(kind.substr(5), k) || k == 0) {
                err = "--arm " + spec.name + ": live:K and prev:K need an integer K >= 1";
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
    err = "--arm " + spec.name + ": unknown kind (use mask:MASKPATH, live[:K], copies:MASKPATH, cells:MASKPATH or backface_point)";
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
        InitWindow(width, height, "nosp_x241_table_vs_live");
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
    nosp::x145::GlBufferApi api{};
};

/// What one unit draws: one element buffer, either one glDrawElements of \p count indices (multi false) or one
/// glMultiDrawElements over \p ranges (multi true). A default spec draws nothing.
struct DrawSpec {
    const nosp::x145::GpuIndexBuffer* buffer = nullptr;
    std::uint32_t count = 0;
    bool multi = false;
    const int* counts = nullptr;
    const void* const* offsets = nullptr;
    int ranges = 0;

    [[nodiscard]] bool HasWork() const noexcept { return multi ? ranges > 0 : count > 0; }
};

DrawSpec WholeSpec(const nosp::x145::GpuIndexBuffer* buffer, std::uint32_t count) noexcept {
    DrawSpec s;
    s.buffer = buffer;
    s.count = count;
    return s;
}

DrawSpec RangeSpec(const nosp::x145::GpuIndexBuffer* buffer, const RangeList& list) noexcept {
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
    std::unique_ptr<nosp::x145::GpuVertexBuffer> vertices;
    std::unique_ptr<nosp::x145::GpuIndexBuffer> indices;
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
                       nosp::x145::GpuDrawTimer& timer, std::size_t query, std::uint32_t draws) {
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
            nosp::x145::GlClearDepth(); // a frame starts with an empty depth buffer (every unit, inside the timed region)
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

/// One live arm: its own upload of the full mesh, its cluster boxes and queries, and its per-view lists. Created after the
/// window (it owns GL objects), destroyed before CloseWindow.
struct LiveState {
    std::uint32_t cluster = 1;
    std::vector<Cluster> clusters;
    nosp::x145::GpuVertexBuffer vbo;
    nosp::x145::GpuIndexBuffer mesh;
    nosp::x145::GpuVertexBuffer boxVbo;
    nosp::x145::GpuIndexBuffer boxes;
    nosp::x145::OcclusionQueries queries;
    RangeList prePass;                    ///< the previous view's visible groups as merged ranges (every group at first)
    std::vector<std::uint8_t> visible;    ///< per group, the last view's result (1 = its cluster passed)
    std::vector<std::uint8_t> visibleBin; ///< views x groups, PREFIX_visible_NAME.bin
    std::vector<std::uint32_t> order;     ///< scratch: the front-to-back cluster order
    std::vector<float> dist;              ///< scratch: squared distances
    // idea 241 (prev, prev:K): `queries` and `queriesB` are the two sets; set `prevSet` holds the previous view's results
    bool noWait = false;
    nosp::x145::OcclusionQueries queriesB;
    int prevSet = 0;
    bool primed = false;                  ///< the untimed first pass has issued the first view's queries
    RangeList drawList;                   ///< scratch: the merged ranges of the clusters that passed
    std::vector<std::uint8_t> passedGroups; ///< scratch: per group, 1 = its cluster passed on the previous view
    [[nodiscard]] nosp::x145::OcclusionQueries& Set(int which) noexcept { return which == 0 ? queries : queriesB; }
};

/// \p draws iterations of the live pass of \p L on \p camera inside ONE timer query (steps a, b, c of the header). Returns
/// the CPU time of the timed work (steady_clock): the per-frame sort, the submission of the pre-pass, the queries and the
/// conditional draws. Nothing is read back from the GPU here.
std::uint64_t LiveUnit(RenderTexture2D target, const Camera3D& camera, LiveState& L, const ShaderRefs& sh,
                       nosp::x145::GpuDrawTimer& timer, std::size_t query, std::uint32_t draws) {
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
        nosp::x145::GlClearDepth();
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

/// Idea 241: the previous view's visible set from set L.prevSet, read without waiting, as merged ranges in L.drawList.
/// Returns the triangles kept. Used inside the timed region (per frame) and, untimed, for the view's record.
std::size_t ReadPreviousVisible(LiveState& L, std::span<const GroupRange> groups) {
    const nosp::x145::OcclusionQueries& prev = L.Set(L.prevSet);
    for (std::size_t c = 0; c < L.clusters.size(); ++c) {
        const std::uint8_t passed = prev.PassedNoWait(c) ? 1 : 0;
        for (std::uint32_t k = 0; k < L.clusters[c].groups; ++k) L.passedGroups[L.clusters[c].firstGroup + k] = passed;
    }
    std::size_t kept = 0;
    BuildRanges(L.passedGroups, groups, L.drawList, kept);
    return kept;
}

/// Idea 241: \p draws iterations of the never-waiting pass of \p L on \p camera inside ONE timer query (steps a, b, c of
/// the header). Returns the CPU time of the timed work: reading the previous results, building the ranges, the one
/// multi-draw and the submission of this view's queries. With \p prime the pass is the untimed first one: everything is
/// drawn and the queries go into the set that will be read.
std::uint64_t NoWaitUnit(RenderTexture2D target, const Camera3D& camera, LiveState& L, std::span<const GroupRange> groups,
                         const ShaderRefs& sh, nosp::x145::GpuDrawTimer* timer, std::size_t query, std::uint32_t draws,
                         bool prime) {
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
    nosp::x145::OcclusionQueries& issue = L.Set(prime ? L.prevSet : 1 - L.prevSet);

    const auto c0 = std::chrono::steady_clock::now();
    if (timer != nullptr) timer->Begin(query);
    for (std::uint32_t d = 0; d < draws; ++d) {
        nosp::x145::GlClearDepth();
        // (a) the previous view's results, read without waiting, and (b) their clusters as one multi-draw.
        if (prime) {
            L.mesh.MultiDraw(L.prePass.counts.data(), L.prePass.offsets.data(), static_cast<int>(L.prePass.counts.size()));
        } else {
            ReadPreviousVisible(L, groups);
            if (!L.drawList.counts.empty()) {
                L.mesh.MultiDraw(L.drawList.counts.data(), L.drawList.offsets.data(), static_cast<int>(L.drawList.counts.size()));
            }
        }
        // (c) this view's queries for the next view: one per cluster box, colour and depth writes off, culling off.
        rlColorMask(false, false, false, false);
        rlDisableDepthMask();
        rlDisableBackfaceCulling();
        L.boxes.Bind();
        for (std::size_t c = 0; c < L.clusters.size(); ++c) {
            issue.Begin(c);
            L.boxes.DrawBound(c * kBoxIndices, kBoxIndices);
            issue.End();
        }
        L.boxes.Unbind();
        rlColorMask(true, true, true, true);
        rlEnableDepthMask();
        rlEnableBackfaceCulling();
    }
    if (timer != nullptr) timer->End();
    const auto c1 = std::chrono::steady_clock::now();
    rlDisableShader();
    EndMode3D();
    EndTextureMode();
    return static_cast<std::uint64_t>(std::chrono::duration_cast<std::chrono::nanoseconds>(c1 - c0).count());
}

/// Uploads \p mesh into \p vbo and an index buffer \p idx on it, and times it: GL finishes before and after, the CPU
/// preparation excluded. Throws on a GL failure.
std::uint64_t UploadTimed(const nosp::x145::GlBufferApi& api, const IndexedMesh& mesh, nosp::x145::GpuVertexBuffer& vbo,
                          nosp::x145::GpuIndexBuffer& idx) {
    std::string err;
    nosp::x145::GlFinish();
    const auto t0 = std::chrono::steady_clock::now();
    const bool ok = vbo.Create(api, mesh.positions.data(), mesh.positions.size(), err) &&
                    idx.Create(api, vbo, mesh.indices.size(), mesh.indices.data(), false, err);
    nosp::x145::GlFinish();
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
                             "hints (build with NOSP_X145_DISCRETE_EXPORTS=OFF for a binary without them)\n", kTag);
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
    const std::string renderer = nosp::x145::GlString(nosp::x145::kGlRenderer);
    const std::string vendor = nosp::x145::GlString(nosp::x145::kGlVendor);
    std::fprintf(stderr, "%s renderer: %s\n", kTag, renderer.c_str());

    ShaderRefs sh;
    if (!nosp::x145::LoadGlBufferApi(sh.api, err)) {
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
    nosp::x145::GpuDrawTimer timer;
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
    nosp::x145::GpuVertexBuffer vboA;
    nosp::x145::GpuVertexBuffer vboB;
    nosp::x145::GpuIndexBuffer fullA;
    nosp::x145::GpuIndexBuffer fullB;
    std::vector<UploadRow> uploadRows;
    uploadRows.reserve(3 + rows.size() * (arms.size() + 1));
    uploadRows.push_back(UploadRow{ kFullEntry, "full", triCount, UploadTimed(sh.api, full, vboA, fullA) });
    uploadRows.push_back(UploadRow{ kFullEntry, "full_b", triCount, UploadTimed(sh.api, full, vboB, fullB) });

    // The two back-face arms draw from one resident index buffer each, sized for the whole mesh, on vboA. Per view the kept
    // indices are written into it with glBufferSubData before the view's timing (untimed), as idea 99 did, so the back-face
    // arms and the mask arms draw from resident buffers, not from a fresh upload.
    std::vector<std::unique_ptr<nosp::x145::GpuIndexBuffer>> dynIndex(arms.size());
    for (std::size_t i = 0; i < arms.size(); ++i) {
        if (arms[i].kind != ArmKind::BackfacePoint && arms[i].kind != ArmKind::CellsBackface) continue;
        dynIndex[i] = std::make_unique<nosp::x145::GpuIndexBuffer>();
        if (!dynIndex[i]->Create(sh.api, vboA, full.indices.size(), nullptr, true, err)) throw std::runtime_error(err);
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
            !L->queries.Init(L->clusters.size(), err) ||
            (arms[i].noWait && !L->queriesB.Init(L->clusters.size(), err))) {
            std::fprintf(stderr, "%s live arm %s: %s\n", kTag, arms[i].name.c_str(), err.c_str());
            return 2;
        }
        L->prePass.counts.reserve(groupCount);
        L->prePass.offsets.reserve(groupCount);
        std::size_t keptAll = 0;
        BuildRanges(allGroups, layout.groups, L->prePass, keptAll); // the first view's pre-pass: every group
        L->visible.assign(groupCount, 0);
        L->visibleBin.assign(rows.size() * groupCount, 0);
        L->noWait = arms[i].noWait;
        L->passedGroups.assign(groupCount, 0);
        L->drawList.counts.reserve(groupCount);
        L->drawList.offsets.reserve(groupCount);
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
                pv.vertices = std::make_unique<nosp::x145::GpuVertexBuffer>();
                pv.indices = std::make_unique<nosp::x145::GpuIndexBuffer>();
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
            keptCount[u] = keptPos.size();
            if (keptPos.empty()) {
                specs[u] = DrawSpec{};
                rangeCount[u] = 0;
                continue;
            }
            dynIdx.clear();
            for (const std::uint32_t p : keptPos) {
                for (std::size_t c = 0; c < 3; ++c) dynIdx.push_back(full.indices[3 * static_cast<std::size_t>(p) + c]);
            }
            nosp::x145::GpuIndexBuffer& dyn = *dynIndex[i];
            dyn.Upload(0, dynIdx);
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

        // Idea 241: before the first timed view, one untimed pass of each never-waiting arm draws everything and issues that
        // view's queries, so the first view reads its own results (there is no earlier frame).
        for (std::size_t i = 0; i < arms.size(); ++i) {
            if (!live[i] || !live[i]->noWait || live[i]->primed) continue;
            NoWaitUnit(target.Get(), camera, *live[i], layout.groups, sh, nullptr, 0, 1, true);
            nosp::x145::GlFinish();
            live[i]->primed = true;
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
                if (u >= kFirstArm && live[ai] && live[ai]->noWait) {
                    cpuRound[u] = NoWaitUnit(target.Get(), camera, *live[ai], layout.groups, sh, &timer, k, unitDraws[u], false);
                } else {
                    cpuRound[u] = (u >= kFirstArm && live[ai])
                                      ? LiveUnit(target.Get(), camera, *live[ai], sh, timer, k, unitDraws[u])
                                      : DrawUnit(target.Get(), camera, specs[u], sh, timer, k, unitDraws[u]);
                }
            }
            nosp::x145::GlFinish();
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
            if (L.noWait) {
                // Idea 241: the record of this view is what the arm DREW (the previous view's results, complete by now);
                // then the sets swap: this view's queries (issued in the last round, finished) are the next view's input.
                const std::size_t keptNw = ReadPreviousVisible(L, layout.groups);
                keptCount[kFirstArm + i] = keptNw;
                groupsShown[kFirstArm + i] =
                    static_cast<std::size_t>(std::count(L.passedGroups.begin(), L.passedGroups.end(), std::uint8_t{ 1 }));
                rangeCount[kFirstArm + i] = L.drawList.counts.size();
                std::copy(L.passedGroups.begin(), L.passedGroups.end(),
                          L.visibleBin.begin() + static_cast<std::ptrdiff_t>(r * groupCount));
                L.prevSet = 1 - L.prevSet;
                continue;
            }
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

    std::string drawCsv = "# nosp_x145_table_vs_live v1\n";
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
    drawCsv += "view,entry,arm,kept_triangles,median_ns,min_ns,ranges,cpu_ns,queries,visible_groups\n";
    for (const DrawRow& d : drawRows) {
        std::snprintf(buf, sizeof buf, "%u,%d,%s,%zu,%.3f,%.3f,%zu,%.3f,%zu,%zu\n", d.view, d.entry, d.arm.c_str(), d.kept,
                      d.median, d.minimum, d.ranges, d.cpuMedian, d.queries, d.visibleGroups);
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
    expect(spec.noWait == false, "NAME=live waits (winner 145's arm)");
    expect(ParseArmArg("p=prev", spec, err) && spec.kind == ArmKind::Live && spec.noWait && spec.cluster == 1,
           "NAME=prev is the never-waiting arm, K = 1");
    expect(ParseArmArg("p16=prev:16", spec, err) && spec.kind == ArmKind::Live && spec.noWait && spec.cluster == 16,
           "NAME=prev:16 is the never-waiting arm, K = 16");
    expect(!ParseArmArg("p0=prev:0", spec, err), "prev:0 is refused");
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
