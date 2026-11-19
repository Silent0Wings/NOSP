// nosp_x155_pooled_whole - idea 155 (idea 122's pooled mask alone, against the whole mesh): the GPU draw-time tool.
// Plan: .ignore/implementation/plan_pooled_mask_vs_whole_mesh.md, section 4. Idea 122's one-mesh tool with every network
// removed: NO network runs in this tool, on any thread. Geometry (topology, groups): idea 79's sources, compiled by path.
//
//   nosp_x155_pooled_whole --self-check
//   nosp_x155_pooled_whole --gl-check
//   nosp_x155_pooled_whole --print-groups [--mesh OBJ] --max-group N     (prints 'groups=G triangles=T', no window)
//   nosp_x155_pooled_whole [--mesh OBJ] --max-group N --path CSV --target x,y,z --fovy F --removable FILE
//                          --pool-centres FILE --pool NAME=FILE [--pool ...] [--fixed-mask FILE] [--no-gpu-cull]
//                          --out PREFIX [--width W] [--height H] --warmup W --repeats R --draws N --order-seed S
//                          [--no-discrete] [--allow-battery]
//
// --path CSV needs a header line with the columns frame,path,x,y,z (any order): one camera position per row. The camera looks
// at --target with up (0,1,0) and --fovy. --removable is one uint8 per group (1 = may be removed). --pool-centres is float32
// P x 4 (x, y, z, radius). --pool NAME=FILE is uint8 P x G region masks (1 = draw the group), built ahead of time by the flow.
// --fixed-mask FILE is uint8 G (1 = draw the group): idea 125's one fixed mask.
//
// Units, in this order. Every unit is drawn with the GPU's hardware back-face culling on:
//   full            the BASELINE: the whole mesh, one glDrawElements.
//   full_b          the same from a second upload: the A/A control.
//   pooled_NAME     GATED. Per frame: the lookup of the camera's region among the P pooled regions (the nearest ball that
//                   holds the camera, else the nearest centre), then ONE glMultiDrawElements over that region's draw ranges.
//                   The ranges of every region are built once at start (non-removable groups forced on, adjacent groups
//                   merged) and stay resident on the CPU; nothing is uploaded per frame.
//   fixed_mask      reported: idea 125's one fixed mask, its ranges built once, one glMultiDrawElements. No lookup.
//   gpu_cull        reported: a live cull ON the GPU. One compute pass tests every group (bounding sphere against the six
//                   frustum planes, normal cone against the camera: a group whose triangles all face away is skipped) and
//                   writes the indirect draw commands into a GPU buffer; one indirect multi-draw reads them. Nothing comes
//                   back to the CPU in the timed path. With glMultiDrawElementsIndirectCount the kept commands are packed
//                   and counted on the GPU; without it every group has a command with 0 or 1 instances.
//
// Timing. Each frame runs W warm-up rounds, then R timed rounds, every unit once per round in idea 80's order (one
// std::mt19937 stream seeded by --order-seed, redrawn until no unit is drawn twice in a row, including across frames). One
// unit's turn is ONE GL_TIME_ELAPSED query around N iterations (--draws); each iteration is a depth clear, the unit's whole
// per-frame work (the lookup for pooled_NAME; the plane extraction, the uniforms and the compute pass for gpu_cull) and its
// draw. So every cost of a unit is inside both clocks: the GPU query and the steady_clock around it.
//
// Writes PREFIX_frames.csv, one row per frame and unit (the flow's FRAME_COLUMNS, pooled_whole_core.py):
//   frame,path,arm,source,region,contains,cells_drawn,triangles_drawn,ranges,decision_ns,cpu_ns,cpu_ns_max,gpu_ns_median,
//   gpu_ns_min,resident_bytes
//   source          full, pooled, fixed or gpu_cull.
//   region          the pooled region drawn (-1 for the other units); contains is 1 when a ball held the camera.
//   cells_drawn     groups drawn; triangles_drawn their triangles. For gpu_cull both are read back from the GPU ONCE per
//                   frame after the timed rounds (untimed) and compared with the CPU reference (mismatches in the header).
//   ranges          draw ranges (or indirect commands) of the frame's draw.
//   decision_ns     the unit's decision alone, per frame: the mean of 256 lookups timed in one block before the rounds
//                   (pooled_NAME; a single lookup is below the clock's 100 ns tick); 0 for the units that decide nothing
//                   on the CPU. Reported as p50 / p95 / p99 over frames by the flow. It is ALSO inside cpu_ns.
//   cpu_ns          the render thread's time for one iteration (clear + per-frame work + submission): the median over the
//                   timed rounds of (steady_clock around the query) / N. cpu_ns_max is the largest round.
//   gpu_ns_median, gpu_ns_min   GL_TIME_ELAPSED per iteration over the timed rounds.
//   resident_bytes  GPU bytes the unit draws from (vertex buffer + element buffer; gpu_cull adds its group and command
//                   buffers). The pools and range tables are CPU bytes (in the header).
// The frame cost is max(cpu_ns, gpu_ns_median), computed by the flow.
//
// --gl-check opens the hidden window, builds a small sphere mesh and checks, untimed: the GL 4.3 context, the compute
// program, the GPU cull's decisions against the CPU reference on 64 cameras, and that every draw path leaves no GL error.
//
// Exit codes: 0 ok, 1 write failure, 2 usage or input error, 3 not on AC power without --allow-battery, 5 no GL 4.3 context.
// --no-discrete only records the request in the header. The discrete-GPU exports are compiled in (NOSP_X155_DISCRETE_EXPORTS,
// set by CMake), and the driver reads them when the exe starts, so this binary cannot drop them at run time.
//
// Zero allocation in the timed loops: every per-frame buffer is sized before the first frame.

#include "x79_contract.hpp"
#include "x155_gl.hpp"
#include "x155_pool.hpp"

#include "PowerStatus.hpp"
#include "nosp/render/MeshAsset.hpp"
#include "nosp/spatial/DatasetProvenance.hpp"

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
#include <exception>
#include <fstream>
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

// Hybrid-graphics hints, as idea 121: read by the NVIDIA and AMD drivers when the exe starts. Compiled in only when CMake sets
// NOSP_X155_DISCRETE_EXPORTS to 1, which is the default.
#if !defined(NOSP_X155_DISCRETE_EXPORTS)
#define NOSP_X155_DISCRETE_EXPORTS 0
#endif
#if NOSP_X155_DISCRETE_EXPORTS && defined(_WIN32)
extern "C" {
__declspec(dllexport) unsigned long NvOptimusEnablement = 1;
__declspec(dllexport) int AmdPowerXpressRequestHighPerformance = 1;
}
constexpr int kDiscreteExportsCompiled = 1;
#else
constexpr int kDiscreteExportsCompiled = 0;
#endif

namespace {

constexpr const char* kTag = "[x155_pooled_whole]";
constexpr int kNoUnit = -3;           // no unit was drawn before this round
constexpr int kMaxOrderDraws = 10000;
constexpr std::uint32_t kMaxSide = 8192;
constexpr std::size_t kFixedUnits = 2;        // full and full_b
constexpr std::uint32_t kDecisionBatch = 256; // lookups timed in one block for decision_ns
constexpr std::uint32_t kWorkGroup = 64;      // the compute pass's local size
constexpr int kExitNoGl43 = 5;

// ---- arguments -----------------------------------------------------------------------------------------

/// One --pool: the name of the pooled masks (the seed of the network that built them), and the file that holds them.
struct PoolArmSpec {
    std::string name;
    std::string path;
};

struct Args {
    bool selfCheck = false;
    bool glCheck = false;
    bool printGroups = false;
    bool noDiscrete = false;
    bool allowBattery = false;
    bool noGpuCull = false;
    std::set<std::string> given; ///< every value flag that appeared, for the required-argument checks
    std::string meshPath;
    std::uint32_t maxGroup = 0;
    std::string pathCsv;
    Vector3 target{};
    float fovy = 0.0f;
    std::uint32_t width = 1024;
    std::uint32_t height = 1024;
    std::string removablePath;
    std::vector<std::string> poolSpecs; ///< --pool NAME=FILE, in order
    std::string poolCentresPath;
    std::string fixedMaskPath;          ///< empty: no fixed_mask unit
    std::uint32_t warmup = 0;
    std::uint32_t repeats = 0;
    std::uint32_t draws = 0; ///< N iterations of the unit inside one timer query (one draw is too short to time)
    std::uint32_t orderSeed = 0;
    std::string outPrefix;
};

void Usage() {
    std::fprintf(stderr,
                 "usage: nosp_x155_pooled_whole --self-check\n"
                 "       nosp_x155_pooled_whole --gl-check\n"
                 "       nosp_x155_pooled_whole --print-groups [--mesh OBJ] --max-group N\n"
                 "       nosp_x155_pooled_whole [--mesh OBJ] --max-group N --path CSV --target x,y,z --fovy F --removable FILE\n"
                 "                        --pool-centres FILE --pool NAME=FILE [--pool ...] [--fixed-mask FILE] [--no-gpu-cull]\n"
                 "                        --out PREFIX [--width W] [--height H] --warmup W --repeats R --draws N --order-seed S\n"
                 "                        [--no-discrete] [--allow-battery]\n"
                 "exit codes: 0 ok, 1 write failure, 2 usage or input error, 3 not on AC power without --allow-battery,\n"
                 "            5 no GL 4.3 context\n");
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

bool ParseDouble(const std::string& s, double& out) {
    char* end = nullptr;
    const double v = std::strtod(s.c_str(), &end);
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

std::vector<std::string> Split(const std::string& s, char sep) {
    std::vector<std::string> out;
    std::size_t start = 0;
    for (;;) {
        const std::size_t at = s.find(sep, start);
        out.push_back(s.substr(start, at == std::string::npos ? std::string::npos : at - start));
        if (at == std::string::npos) break;
        start = at + 1;
    }
    return out;
}

/// "x,y,z" with three finite numbers.
bool ParseVec3(const std::string& s, Vector3& out) {
    const std::vector<std::string> parts = Split(s, ',');
    if (parts.size() != 3) return false;
    return ParseFloat(Trim(parts[0]), out.x) && ParseFloat(Trim(parts[1]), out.y) && ParseFloat(Trim(parts[2]), out.z);
}

bool SetArg(const std::string& flag, const std::string& v, Args& a) {
    if (flag == "--mesh") { a.meshPath = v; return true; }
    if (flag == "--path") { a.pathCsv = v; return true; }
    if (flag == "--out") { a.outPrefix = v; return true; }
    if (flag == "--removable") { a.removablePath = v; return true; }
    if (flag == "--pool") { a.poolSpecs.push_back(v); return true; }
    if (flag == "--pool-centres") { a.poolCentresPath = v; return true; }
    if (flag == "--fixed-mask") { a.fixedMaskPath = v; return true; }
    if (flag == "--target") {
        if (!ParseVec3(v, a.target)) return Bad(flag, "x,y,z with three finite numbers");
        return true;
    }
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
        "--mesh", "--max-group", "--path", "--target", "--fovy", "--width", "--height", "--removable", "--pool",
        "--pool-centres", "--fixed-mask", "--warmup", "--repeats", "--draws", "--order-seed", "--out"};
    for (int i = 1; i < argc; ++i) {
        const std::string arg = argv[i];
        if (arg == "--help" || arg == "-h") return false;
        if (arg == "--self-check") { a.selfCheck = true; continue; }
        if (arg == "--gl-check") { a.glCheck = true; continue; }
        if (arg == "--print-groups") { a.printGroups = true; continue; }
        if (arg == "--no-discrete") { a.noDiscrete = true; continue; }
        if (arg == "--allow-battery") { a.allowBattery = true; continue; }
        if (arg == "--no-gpu-cull") { a.noGpuCull = true; continue; }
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
    if (a.selfCheck || a.glCheck) return true;
    if (a.printGroups) return Need(a, "--max-group");
    bool ok = true;
    for (const char* f : {"--max-group", "--path", "--target", "--fovy", "--removable", "--pool-centres", "--warmup",
                          "--repeats", "--draws", "--order-seed", "--out"}) {
        ok = Need(a, f) && ok;
    }
    if (a.poolSpecs.empty()) {
        std::fprintf(stderr, "%s at least one --pool NAME=FILE is required\n", kTag);
        ok = false;
    }
    return ok;
}

// NAME is [A-Za-z0-9_.-]+ and not one of the two reserved names (full, full_b).
bool NameIsValid(const std::string& name) {
    return !name.empty() && name != "full" && name != "full_b" &&
           std::all_of(name.begin(), name.end(), [](char c) {
               return (c >= 'a' && c <= 'z') || (c >= 'A' && c <= 'Z') || (c >= '0' && c <= '9') || c == '_' ||
                      c == '-' || c == '.';
           });
}

// NAME=PATH, split at the first '=' (a path may hold colons).
bool ParsePoolSpec(const std::string& text, PoolArmSpec& spec, std::string& err) {
    const std::size_t eq = text.find('=');
    if (eq == std::string::npos || !NameIsValid(text.substr(0, eq)) || eq + 1 >= text.size()) {
        err = "--pool needs NAME=FILE (NAME: [A-Za-z0-9_.-]+, not full or full_b): " + text;
        return false;
    }
    spec.name = text.substr(0, eq);
    spec.path = text.substr(eq + 1);
    return true;
}

// ---- inputs --------------------------------------------------------------------------------------------

/// One row of --path: the frame number, the path id and the camera position of that frame.
struct PathFrame {
    std::uint32_t frame = 0;
    std::uint32_t path = 0;
    Vector3 pos{};
};

/// Reads the CSV with a header line naming the columns frame, path, x, y and z (any order). '#' lines are comments.
bool ReadPathCsv(const std::string& path, std::vector<PathFrame>& out, std::string& err) {
    std::ifstream in(path);
    if (!in) {
        err = "cannot open path CSV " + path;
        return false;
    }
    const std::array<std::string, 5> wanted = { "frame", "path", "x", "y", "z" };
    std::array<std::size_t, 5> col{};
    std::size_t width = 0;
    bool headerRead = false;
    std::string line;
    while (std::getline(in, line)) {
        const std::string t = Trim(line);
        if (t.empty() || t[0] == '#') continue;
        const std::vector<std::string> cols = Split(t, ',');
        if (!headerRead) {
            for (std::size_t k = 0; k < wanted.size(); ++k) {
                std::size_t found = cols.size();
                for (std::size_t c = 0; c < cols.size(); ++c) {
                    if (Trim(cols[c]) == wanted[k]) found = c;
                }
                if (found == cols.size()) {
                    err = "path CSV " + path + " needs the columns frame,path,x,y,z";
                    return false;
                }
                col[k] = found;
                width = std::max(width, found + 1);
            }
            headerRead = true;
            continue;
        }
        if (cols.size() < width) {
            err = "short row in path CSV " + path + ": " + t;
            return false;
        }
        PathFrame pf;
        if (!ParseU32(Trim(cols[col[0]]), pf.frame) || !ParseU32(Trim(cols[col[1]]), pf.path) ||
            !ParseFloat(Trim(cols[col[2]]), pf.pos.x) || !ParseFloat(Trim(cols[col[3]]), pf.pos.y) ||
            !ParseFloat(Trim(cols[col[4]]), pf.pos.z)) {
            err = "bad row in path CSV " + path + ": " + t;
            return false;
        }
        out.push_back(pf);
    }
    if (out.empty()) {
        err = "no frames in path CSV " + path;
        return false;
    }
    return true;
}

bool ReadFileBytes(const std::string& path, std::string& bytes, std::string& err) {
    std::ifstream in(path, std::ios::binary);
    if (!in) {
        err = "cannot open " + path;
        return false;
    }
    bytes.assign(std::istreambuf_iterator<char>(in), std::istreambuf_iterator<char>());
    return true;
}

/// One byte per group, each 0 or 1. False with \p err on a size or value mismatch.
bool ReadRemovable(const std::string& path, std::size_t groupCount, std::vector<std::uint8_t>& out, std::string& err) {
    std::string bytes;
    if (!ReadFileBytes(path, bytes, err)) return false;
    if (bytes.size() != groupCount) {
        err = "removable " + path + " has " + std::to_string(bytes.size()) + " bytes, expected " + std::to_string(groupCount);
        return false;
    }
    out.assign(groupCount, 0);
    for (std::size_t g = 0; g < groupCount; ++g) {
        const auto v = static_cast<std::uint8_t>(bytes[g]);
        if (v > 1) {
            err = "removable " + path + " byte " + std::to_string(g) + " is not 0 or 1";
            return false;
        }
        out[g] = v;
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

// Canonical bunny when \p meshArg is empty (SHA-256 verified, as idea 121's tool does); otherwise the OBJ at that path.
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
/// does, and writes the index list in that order. Clears \p mesh first.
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

/// The draw ranges of one unit: the element ranges of the groups its mask keeps, in draw order, adjacent ranges merged.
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
/// count. Reserve out to the group count first: nothing is allocated here.
void BuildRanges(std::span<const std::uint8_t> keep, std::span<const GroupRange> groups, RangeList& out, std::size_t& kept) {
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
}

// ---- raylib and GL owners (created after the layout, destroyed before CloseWindow) ----------------------

/// Hidden window with a current GL context. Its destructor is the last resource released.
class RaylibWindow {
public:
    RaylibWindow(int width, int height) {
        SetConfigFlags(FLAG_WINDOW_HIDDEN);
        InitWindow(width, height, "nosp_x155_pooled_whole");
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

// ---- order (idea 80's rule, as idea 121; the storage is the caller's, so the frame loop allocates nothing) ----

/// Fills \p order with 0..n-1 in a random order (Fisher-Yates).
void ShuffleInto(std::mt19937& rng, std::span<std::size_t> order) {
    std::iota(order.begin(), order.end(), std::size_t{ 0 });
    for (std::size_t i = order.size(); i > 1; --i) std::swap(order[i - 1], order[rng() % i]);
}

/// One round's draw order into \p order: a shuffle, redrawn until no two draws of one key are adjacent, counting the unit
/// drawn last before the round. \p keys holds each unit's key; \p previous is that last key, or kNoUnit when there is none.
void DrawOrderInto(std::mt19937& rng, std::span<const int> keys, int previous, std::span<std::size_t> order) {
    const std::size_t n = keys.size();
    for (int attempt = 0; attempt < kMaxOrderDraws; ++attempt) {
        ShuffleInto(rng, order);
        bool ok = keys[order[0]] != previous;
        for (std::size_t k = 1; ok && k < n; ++k) ok = keys[order[k]] != keys[order[k - 1]];
        if (ok) return;
    }
    throw std::runtime_error("no draw order keeps the draws of one unit apart");
}

/// Median and minimum of the samples, in place (sorts \p samples). Nanoseconds, no scaling.
void MedianMin(std::span<std::uint64_t> samples, double& median, double& minimum) {
    median = 0.0;
    minimum = 0.0;
    if (samples.empty()) return;
    std::sort(samples.begin(), samples.end());
    const std::size_t n = samples.size();
    median = (n % 2 == 1) ? static_cast<double>(samples[n / 2])
                          : (static_cast<double>(samples[n / 2 - 1]) + static_cast<double>(samples[n / 2])) / 2.0;
    minimum = static_cast<double>(samples.front());
}

// ---- the draw pass (raylib's default shader, hardware back-face culling on) -----------------------------

/// The uniforms and attribute constants of raylib's default shader, read once after the window opens.
struct ShaderRefs {
    unsigned int program = 0;
    int mvpLoc = -1;
    int colorLoc = -1;
    nosp::x155::GlBufferApi api{};
};

/// Opens the offscreen pass: target, camera, raylib's default shader with its matrix and colour, back-face culling ON.
/// Returns the view-projection matrix (the GPU cull takes its frustum planes from it). Outside every timer.
Matrix BeginPass(RenderTexture2D target, const Camera3D& camera, const ShaderRefs& sh) {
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
    // raylib's 1 x 1 white texture on unit 0, so every unit shades white (the gl-check compares the pictures).
    rlActiveTextureSlot(0);
    rlEnableTexture(rlGetTextureIdDefault());
    rlEnableBackfaceCulling();
    return mvp;
}

void EndPass() {
    rlDisableShader();
    EndMode3D();
    EndTextureMode();
}

/// raylib's Matrix as 4 rows of 4 (its fields m0, m4, m8, m12 are the first row).
std::array<float, 16> RowsOf(const Matrix& m) noexcept {
    return { m.m0, m.m4, m.m8, m.m12, m.m1, m.m5, m.m9, m.m13, m.m2, m.m6, m.m10, m.m14, m.m3, m.m7, m.m11, m.m15 };
}

/// Uploads \p mesh into \p vbo and the index buffer \p idx on it. Throws on a GL failure.
void UploadMesh(const nosp::x155::GlBufferApi& api, const IndexedMesh& mesh, nosp::x155::GpuVertexBuffer& vbo,
                nosp::x155::GpuIndexBuffer& idx) {
    std::string err;
    if (!vbo.Create(api, mesh.positions.data(), mesh.positions.size(), err) ||
        !idx.Create(api, vbo, mesh.indices.size(), mesh.indices.data(), false, err)) {
        throw std::runtime_error(err);
    }
}

Camera3D MakeCamera(Vector3 eye, Vector3 target, float fovy) {
    Camera3D camera{};
    camera.position = eye;
    camera.target = target;
    camera.up = Vector3{ 0.0f, 1.0f, 0.0f };
    camera.fovy = fovy;
    camera.projection = CAMERA_PERSPECTIVE;
    return camera;
}

// ---- the GPU cull (one compute pass, the commands stay on the GPU) --------------------------------------

/// One group as the compute pass reads it (std430: 48 bytes).
struct GpuGroup {
    float sphere[4]; ///< centre xyz, radius
    float cone[4];   ///< axis xyz, cutoff (kNeverCull: no cone)
    std::uint32_t range[4]; ///< index count, first index, 0, 0
};
static_assert(sizeof(GpuGroup) == 48, "GpuGroup must match the shader's std430 layout");

/// One indirect draw command (DrawElementsIndirectCommand: 20 bytes).
struct DrawCmd {
    std::uint32_t count;
    std::uint32_t instanceCount;
    std::uint32_t firstIndex;
    std::uint32_t baseVertex;
    std::uint32_t baseInstance;
};
static_assert(sizeof(DrawCmd) == 20, "DrawCmd must be 5 uint32");

// The same two tests as x155_pool.cpp's CullGroup (frustum, then cone), with the same margin.
constexpr char kCullShader[] = R"GLSL(#version 430
layout(local_size_x = 64) in;
struct GroupInfo { vec4 sphere; vec4 cone; uvec4 range; };
struct DrawCmd { uint count; uint instanceCount; uint firstIndex; uint baseVertex; uint baseInstance; };
layout(std430, binding = 0) readonly buffer GroupBuf { GroupInfo groups[]; };
layout(std430, binding = 1) writeonly buffer CmdBuf { DrawCmd cmds[]; };
layout(std430, binding = 2) buffer CountBuf { uint drawCount; };
uniform uint groupCount;
uniform uint compact;
uniform vec3 eye;
uniform vec4 planes[6];
const float kMargin = 1.0e-4;
void main() {
    uint i = gl_GlobalInvocationID.x;
    if (i >= groupCount) return;
    vec4 s = groups[i].sphere;
    vec4 c = groups[i].cone;
    bool keep = true;
    for (int p = 0; p < 6; ++p) {
        float dist = dot(planes[p].xyz, s.xyz) + planes[p].w;
        if (dist < -(s.w + kMargin * (abs(dist) + s.w))) keep = false;
    }
    vec3 v = s.xyz - eye;
    float d = length(v);
    if (c.w < 2.0 && d > s.w && dot(v, c.xyz) >= c.w * d + s.w + kMargin * (d + s.w)) keep = false;
    if (compact != 0u) {
        if (!keep) return;
        uint slot = atomicAdd(drawCount, 1u);
        cmds[slot] = DrawCmd(groups[i].range.x, 1u, groups[i].range.y, 0u, 0u);
    } else {
        cmds[i] = DrawCmd(groups[i].range.x, keep ? 1u : 0u, groups[i].range.y, 0u, 0u);
    }
}
)GLSL";

/// The compute side of the gpu_cull unit: the program, the group buffer, the command buffer and the counter. Run issues the
/// pass; Draw issues the indirect multi-draw. Neither reads anything back.
struct CullPass {
    nosp::x155::GlBufferApi buffers{};
    nosp::x155::GlComputeApi compute{};
    bool countDraw = false;   ///< glMultiDrawElementsIndirectCount is available: commands packed and counted on the GPU
    unsigned int rayProgram = 0;
    nosp::x155::GpuComputeProgram program;
    nosp::x155::GpuStorage groupBuf;
    nosp::x155::GpuStorage cmdBuf;
    nosp::x155::GpuStorage counter;
    int eyeLoc = -1;
    int planesLoc = -1;
    std::uint32_t groupCount = 0;

    [[nodiscard]] bool Init(const nosp::x155::GlBufferApi& bufferApi, std::span<const GpuGroup> groups, unsigned int ray,
                            std::string& err) {
        buffers = bufferApi;
        rayProgram = ray;
        groupCount = static_cast<std::uint32_t>(groups.size());
        if (!nosp::x155::LoadGlComputeApi(compute, countDraw, err)) return false;
        if (!program.Create(compute, kCullShader, err)) return false;
        const std::uint32_t zero[4] = { 0, 0, 0, 0 };
        if (!groupBuf.Create(buffers, compute, groups.size_bytes(), groups.data(), false, err) ||
            !cmdBuf.Create(buffers, compute, groups.size() * sizeof(DrawCmd), nullptr, true, err) ||
            !counter.Create(buffers, compute, sizeof zero, zero, true, err)) {
            return false;
        }
        eyeLoc = program.Location("eye");
        planesLoc = program.Location("planes");
        const int countLoc = program.Location("groupCount");
        const int compactLoc = program.Location("compact");
        if (eyeLoc < 0 || planesLoc < 0 || countLoc < 0 || compactLoc < 0) {
            err = "the cull program lacks a uniform (eye, planes, groupCount or compact)";
            return false;
        }
        program.Use();
        compute.uniform1ui(countLoc, groupCount);
        compute.uniform1ui(compactLoc, countDraw ? 1u : 0u);
        compute.useProgram(rayProgram);
        groupBuf.Bind(0);
        cmdBuf.Bind(1);
        counter.Bind(2);
        return true;
    }

    /// The pass for one camera: the counter reset (packed mode), the uniforms, the dispatch and the barrier before the draw.
    void Run(Vector3 eye, const std::array<float, 24>& planes) const noexcept {
        if (countDraw) {
            counter.ClearWord();
            compute.memoryBarrier(nosp::x155::kGlBufferUpdateBarrierBit | nosp::x155::kGlShaderStorageBarrierBit |
                                  nosp::x155::kGlCommandBarrierBit);
        }
        program.Use();
        compute.uniform3f(eyeLoc, eye.x, eye.y, eye.z);
        compute.uniform4fv(planesLoc, 6, planes.data());
        compute.dispatchCompute((groupCount + kWorkGroup - 1) / kWorkGroup, 1, 1);
        compute.memoryBarrier(nosp::x155::kGlShaderStorageBarrierBit | nosp::x155::kGlCommandBarrierBit);
    }

    /// One indirect multi-draw of the shared element buffer, from the command buffer.
    void Draw(const nosp::x155::GpuIndexBuffer& index) const noexcept {
        compute.useProgram(rayProgram);
        index.Bind();
        cmdBuf.BindTo(nosp::x155::kGlDrawIndirectBuffer);
        if (countDraw) {
            counter.BindTo(nosp::x155::kGlParameterBuffer);
            compute.multiDrawElementsIndirectCount(nosp::x155::kGlTriangles, nosp::x155::kGlUnsignedInt, nullptr, 0,
                                                   static_cast<int>(groupCount), 0);
        } else {
            compute.multiDrawElementsIndirect(nosp::x155::kGlTriangles, nosp::x155::kGlUnsignedInt, nullptr,
                                              static_cast<int>(groupCount), 0);
        }
        index.BindNone();
    }

    /// Untimed, after GlFinish: the groups and triangles the last pass kept, read back from the GPU.
    void ReadKept(std::vector<DrawCmd>& scratch, std::size_t& cells, std::size_t& triangles) const {
        cells = 0;
        triangles = 0;
        compute.memoryBarrier(nosp::x155::kGlBufferUpdateBarrierBit);
        std::uint32_t n = groupCount;
        if (countDraw) {
            counter.Read(0, &n, sizeof n);
            n = std::min(n, groupCount);
        }
        scratch.resize(groupCount);
        if (n != 0) cmdBuf.Read(0, scratch.data(), static_cast<std::size_t>(n) * sizeof(DrawCmd));
        for (std::uint32_t i = 0; i < n; ++i) {
            if (scratch[i].instanceCount == 0) continue;
            ++cells;
            triangles += scratch[i].count / 3;
        }
    }

    [[nodiscard]] std::uint64_t Bytes() const noexcept {
        return static_cast<std::uint64_t>(groupBuf.Bytes() + cmdBuf.Bytes() + counter.Bytes());
    }
};

/// The groups as the compute pass reads them: each group's sphere and cone (from its triangles in draw order) and its range
/// of the element buffer. \p cones gets the same cones for the CPU reference.
std::vector<GpuGroup> BuildGpuGroups(std::span<const Triangle> tris, const Layout& layout,
                                     std::vector<nosp::x155::GroupCone>& cones) {
    std::vector<GpuGroup> out(layout.groups.size());
    cones.assign(layout.groups.size(), nosp::x155::GroupCone{});
    std::vector<float> scratch;
    for (std::size_t g = 0; g < layout.groups.size(); ++g) {
        const GroupRange& r = layout.groups[g];
        scratch.clear();
        for (std::uint32_t p = r.firstTriangle; p < r.firstTriangle + r.triangles; ++p) {
            const Triangle& t = tris[layout.order[p]];
            for (const Vector3& v : { t.v0, t.v1, t.v2 }) {
                scratch.push_back(v.x);
                scratch.push_back(v.y);
                scratch.push_back(v.z);
            }
        }
        const nosp::x155::GroupCone c = nosp::x155::BuildGroupCone(scratch);
        cones[g] = c;
        out[g] = GpuGroup{ { c.centre.x, c.centre.y, c.centre.z, c.radius },
                           { c.axis.x, c.axis.y, c.axis.z, c.cutoff },
                           { r.indexCount, r.firstIndex, 0u, 0u } };
    }
    return out;
}

/// The CPU reference of the cull for one camera: the groups and triangles kept.
void ReferenceKept(std::span<const nosp::x155::GroupCone> cones, std::span<const GroupRange> ranges, Vector3 eye,
                   const std::array<float, 24>& planes, std::size_t& cells, std::size_t& triangles) noexcept {
    cells = 0;
    triangles = 0;
    for (std::size_t g = 0; g < cones.size(); ++g) {
        if (nosp::x155::CullGroup(cones[g], eye, planes)) continue;
        ++cells;
        triangles += ranges[g].triangles;
    }
}

// ---- the units -----------------------------------------------------------------------------------------

enum class UnitKind { Full, FullB, Pooled, Fixed, GpuCull };

/// One unit: what it draws, and the per-frame record of its decision.
struct Unit {
    std::string name;
    UnitKind kind = UnitKind::Full;
    const char* source = "full";
    const nosp::x155::GpuIndexBuffer* buffer = nullptr;
    std::uint32_t fullCount = 0;                  ///< Full, FullB: the index count of the whole mesh
    const nosp::x155::RegionPool* pool = nullptr; ///< Pooled
    std::vector<RangeList> regionRanges;          ///< Pooled: per region, built once; Fixed: one entry
    std::vector<std::uint32_t> regionCells;       ///< groups drawn per entry of regionRanges
    std::vector<std::uint32_t> regionTriangles;   ///< triangles drawn per entry of regionRanges
    std::int32_t region = -1;
    bool contains = false;
    std::size_t cells = 0;
    std::size_t triangles = 0;
    std::size_t ranges = 0;
    double decisionNs = 0.0;
    std::uint64_t bytes = 0; ///< resident GPU bytes of the unit
    Matrix lastMvp{};        ///< the view-projection matrix of the unit's last turn (the untimed reference reads it)
};

/// Adds the cached ranges of one mask (non-removable groups forced on) to \p un.
void AddMaskRanges(Unit& un, std::span<const std::uint8_t> mask, std::span<const std::uint8_t> removable,
                   std::span<const GroupRange> groups, std::vector<std::uint8_t>& keepScratch) {
    keepScratch.assign(mask.begin(), mask.end());
    nosp::x155::ForceNonRemovable(removable, keepScratch);
    RangeList list;
    list.counts.reserve(groups.size());
    list.offsets.reserve(groups.size());
    std::size_t kept = 0;
    BuildRanges(keepScratch, groups, list, kept);
    list.counts.shrink_to_fit();
    list.offsets.shrink_to_fit();
    un.regionRanges.push_back(std::move(list));
    un.regionCells.push_back(static_cast<std::uint32_t>(nosp::x155::CountKept(keepScratch)));
    un.regionTriangles.push_back(static_cast<std::uint32_t>(kept));
}

std::uint64_t RangeTableBytes(const Unit& un) noexcept {
    std::uint64_t n = 0;
    for (const RangeList& l : un.regionRanges) n += l.counts.size() * (sizeof(int) + sizeof(const void*));
    return n;
}

/// One unit's turn: \p draws iterations inside ONE timer query. Each iteration is a depth clear, the unit's whole per-frame
/// work and its draw, so every cost is inside both the GPU query and the returned CPU time (steady_clock, whole query).
/// Allocates nothing.
std::uint64_t TimedUnit(RenderTexture2D target, const Camera3D& camera, Unit& un, const ShaderRefs& sh,
                        nosp::x155::GpuDrawTimer& timer, std::size_t query, std::uint32_t draws, const CullPass* cull) {
    const Matrix mvp = BeginPass(target, camera, sh);
    un.lastMvp = mvp;
    const auto c0 = std::chrono::steady_clock::now();
    timer.Begin(query);
    switch (un.kind) {
    case UnitKind::Full:
    case UnitKind::FullB:
        for (std::uint32_t d = 0; d < draws; ++d) {
            nosp::x155::GlClearDepth();
            un.buffer->Draw(0, un.fullCount);
        }
        break;
    case UnitKind::Pooled:
        for (std::uint32_t d = 0; d < draws; ++d) {
            nosp::x155::GlClearDepth();
            // The per-frame decision, every iteration: which pooled region holds the camera.
            bool contains = false;
            const std::int32_t region = nosp::x155::PoolLookup(*un.pool, camera.position, contains);
            un.region = region;
            const RangeList& list = un.regionRanges[static_cast<std::size_t>(region)];
            if (!list.counts.empty()) {
                un.buffer->MultiDraw(list.counts.data(), list.offsets.data(), static_cast<int>(list.counts.size()));
            }
        }
        break;
    case UnitKind::Fixed: {
        const RangeList& list = un.regionRanges[0];
        for (std::uint32_t d = 0; d < draws; ++d) {
            nosp::x155::GlClearDepth();
            if (!list.counts.empty()) {
                un.buffer->MultiDraw(list.counts.data(), list.offsets.data(), static_cast<int>(list.counts.size()));
            }
        }
        break;
    }
    case UnitKind::GpuCull:
        for (std::uint32_t d = 0; d < draws; ++d) {
            nosp::x155::GlClearDepth();
            // The per-frame work, every iteration: the planes of this camera, then the pass and the draw, all on the GPU.
            std::array<float, 24> planes{};
            nosp::x155::FrustumPlanes(RowsOf(mvp), planes);
            cull->Run(camera.position, planes);
            cull->Draw(*un.buffer);
        }
        break;
    }
    timer.End();
    const auto c1 = std::chrono::steady_clock::now();
    EndPass();
    return static_cast<std::uint64_t>(std::chrono::duration_cast<std::chrono::nanoseconds>(c1 - c0).count());
}

struct FrameRow {
    std::uint32_t frame = 0;
    std::uint32_t path = 0;
    std::size_t unit = 0;
    std::int32_t region = -1;
    int contains = 0;
    std::size_t cells = 0;
    std::size_t triangles = 0;
    std::size_t ranges = 0;
    double decisionNs = 0.0;
    double cpuNs = 0.0;
    double cpuMax = 0.0;
    double gpuMedian = 0.0;
    double gpuMin = 0.0;
};

// ---- the run (draw mode) -------------------------------------------------------------------------------

int Run(const Args& a, std::span<const Triangle> tris, const std::vector<PoolArmSpec>& poolSpecs) {
    const std::size_t triCount = tris.size();
    const Topology topo = AnalyseTopology(tris);
    const Groups groups = BuildGroups(tris, topo, a.maxGroup);
    const std::size_t groupCount = groups.desc.size();
    const Layout layout = BuildLayout(groups);

    std::string err;
    std::vector<PathFrame> frames;
    if (!ReadPathCsv(a.pathCsv, frames, err)) {
        std::fprintf(stderr, "%s %s\n", kTag, err.c_str());
        return 2;
    }

    // The removable flags, the pooled masks and the fixed mask. Read once; every per-frame buffer is sized here.
    std::vector<std::uint8_t> removable;
    if (!ReadRemovable(a.removablePath, groupCount, removable, err)) {
        std::fprintf(stderr, "%s %s\n", kTag, err.c_str());
        return 2;
    }
    std::string centreBytes;
    if (!ReadFileBytes(a.poolCentresPath, centreBytes, err)) {
        std::fprintf(stderr, "%s pool centres: %s\n", kTag, err.c_str());
        return 2;
    }
    std::vector<nosp::x155::RegionPool> pools(poolSpecs.size());
    std::uint64_t poolBytesTotal = 0;
    for (std::size_t i = 0; i < poolSpecs.size(); ++i) {
        std::string maskBytes;
        if (!ReadFileBytes(poolSpecs[i].path, maskBytes, err) ||
            !nosp::x155::ParsePool(maskBytes, centreBytes, groupCount, pools[i], err)) {
            std::fprintf(stderr, "%s pool %s: %s\n", kTag, poolSpecs[i].path.c_str(), err.c_str());
            return 2;
        }
        poolBytesTotal += nosp::x155::PoolBytes(pools[i]);
    }
    std::vector<std::uint8_t> fixedMask;
    const bool haveFixed = !a.fixedMaskPath.empty();
    if (haveFixed && !ReadRemovable(a.fixedMaskPath, groupCount, fixedMask, err)) { // the same layout: one 0/1 byte per group
        std::fprintf(stderr, "%s fixed mask: %s\n", kTag, err.c_str());
        return 2;
    }
    const bool haveCull = !a.noGpuCull;

    // Power: a laptop on battery throttles about 3x, so the timing refuses to run unless --allow-battery.
    const int powerStart = nosp::tools::AcLineStatus();
    if (powerStart != 1 && !a.allowBattery) {
        std::fprintf(stderr, "%s power: %s -- refusing to time (about 3x throttling); plug in or pass --allow-battery\n",
                     kTag, powerStart == 0 ? "on battery" : "unknown");
        return 3;
    }
    if (a.noDiscrete && kDiscreteExportsCompiled != 0) {
        std::fprintf(stderr, "%s note: --no-discrete only records the request; this exe still exports the discrete-GPU "
                             "hints (build with NOSP_X155_DISCRETE_EXPORTS=OFF for a binary without them)\n", kTag);
    }

    RaylibWindow window(static_cast<int>(a.width), static_cast<int>(a.height));
    if (!IsWindowReady()) {
        std::fprintf(stderr, "%s cannot open the hidden window\n", kTag);
        return 2;
    }
    const std::string renderer = nosp::x155::GlString(nosp::x155::kGlRenderer);
    const std::string vendor = nosp::x155::GlString(nosp::x155::kGlVendor);
    int glMajor = 0;
    int glMinor = 0;
    nosp::x155::GlVersion(glMajor, glMinor);
    if (haveCull && (glMajor < 4 || (glMajor == 4 && glMinor < 3))) {
        std::fprintf(stderr, "%s BLOCKED: no GL 4.3 context (GL %d.%d; the gpu_cull unit needs 4.3)\n", kTag, glMajor, glMinor);
        return kExitNoGl43;
    }
    std::fprintf(stderr, "%s renderer: %s (GL %d.%d)\n", kTag, renderer.c_str(), glMajor, glMinor);
    OffscreenTarget target(static_cast<int>(a.width), static_cast<int>(a.height));
    if (!target.Valid()) {
        std::fprintf(stderr, "%s cannot create the %u x %u render target\n", kTag, a.width, a.height);
        return 2;
    }

    ShaderRefs sh;
    if (!nosp::x155::LoadGlBufferApi(sh.api, err)) {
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
    const std::size_t unitCount = kFixedUnits + pools.size() + (haveFixed ? 1 : 0) + (haveCull ? 1 : 0);
    nosp::x155::GpuDrawTimer timer;
    if (!timer.Init(unitCount, err)) {
        std::fprintf(stderr, "%s %s\n", kTag, err.c_str());
        return 2;
    }

    // The whole mesh, welded and in draw order, uploaded twice: A (full, and the shared element buffer of every other unit)
    // and B (full_b, the A/A control).
    IndexedMesh full;
    full.positions.reserve(9 * triCount);
    full.indices.reserve(3 * triCount);
    WeldTriangles(tris, layout.order, full);
    const std::uint64_t fullBytes = MeshBytes(full);
    nosp::x155::GpuVertexBuffer vboA;
    nosp::x155::GpuIndexBuffer fullA;
    nosp::x155::GpuVertexBuffer vboB;
    nosp::x155::GpuIndexBuffer fullB;
    UploadMesh(sh.api, full, vboA, fullA);
    UploadMesh(sh.api, full, vboB, fullB);

    // The GPU cull: the group buffer and the program. Built here, before any frame.
    std::vector<nosp::x155::GroupCone> cones;
    CullPass cull;
    if (haveCull) {
        const std::vector<GpuGroup> gpuGroups = BuildGpuGroups(tris, layout, cones);
        if (!cull.Init(sh.api, gpuGroups, sh.program, err)) {
            std::fprintf(stderr, "%s gpu_cull: %s\n", kTag, err.c_str());
            return 2;
        }
    }

    std::vector<Unit> units(unitCount);
    std::vector<std::uint8_t> keepScratch;
    units[0].name = "full";
    units[0].kind = UnitKind::Full;
    units[0].buffer = &fullA;
    units[1].name = "full_b";
    units[1].kind = UnitKind::FullB;
    units[1].buffer = &fullB;
    for (std::size_t k = 0; k < kFixedUnits; ++k) {
        units[k].fullCount = static_cast<std::uint32_t>(3 * triCount);
        units[k].cells = groupCount;
        units[k].triangles = triCount;
        units[k].ranges = 1;
        units[k].bytes = fullBytes;
    }
    std::uint64_t rangeBytesTotal = 0;
    std::size_t next = kFixedUnits;
    for (std::size_t i = 0; i < pools.size(); ++i, ++next) {
        Unit& un = units[next];
        un.name = "pooled_" + poolSpecs[i].name;
        un.kind = UnitKind::Pooled;
        un.source = "pooled";
        un.buffer = &fullA;
        un.pool = &pools[i];
        un.bytes = fullBytes;
        un.regionRanges.reserve(pools[i].centres);
        for (std::size_t p = 0; p < pools[i].centres; ++p) {
            AddMaskRanges(un, std::span<const std::uint8_t>(pools[i].masks.data() + p * groupCount, groupCount), removable,
                          layout.groups, keepScratch);
        }
        rangeBytesTotal += RangeTableBytes(un);
    }
    if (haveFixed) {
        Unit& un = units[next++];
        un.name = "fixed_mask";
        un.kind = UnitKind::Fixed;
        un.source = "fixed";
        un.buffer = &fullA;
        un.bytes = fullBytes;
        AddMaskRanges(un, fixedMask, removable, layout.groups, keepScratch);
        un.cells = un.regionCells[0];
        un.triangles = un.regionTriangles[0];
        un.ranges = un.regionRanges[0].counts.size();
        rangeBytesTotal += RangeTableBytes(un);
    }
    if (haveCull) {
        Unit& un = units[next++];
        un.name = "gpu_cull";
        un.kind = UnitKind::GpuCull;
        un.source = "gpu_cull";
        un.buffer = &fullA;
        un.bytes = fullBytes + cull.Bytes();
        un.ranges = groupCount;
    }

    std::fprintf(stderr, "%s %zu triangles, %zu groups, %zu frames, %zu pools of %zu regions, fixed mask %d, gpu cull %d "
                         "(packed %d)\n", kTag, triCount, groupCount, frames.size(), pools.size(),
                 pools.empty() ? std::size_t{ 0 } : pools[0].centres, haveFixed ? 1 : 0, haveCull ? 1 : 0,
                 cull.countDraw ? 1 : 0);

    // Round bookkeeping, all sized here.
    const auto repeats = static_cast<std::size_t>(a.repeats);
    const std::uint32_t rounds = a.warmup + a.repeats;
    std::vector<int> keys(unitCount);
    std::iota(keys.begin(), keys.end(), 0); // one key per unit: the order rule keeps each unit apart from itself
    std::vector<std::size_t> order(unitCount);
    std::vector<std::uint64_t> gpu(unitCount * repeats, 0);
    std::vector<std::uint64_t> sub(unitCount * repeats, 0);
    std::vector<FrameRow> rows(frames.size() * unitCount);
    std::vector<DrawCmd> cmdScratch;
    cmdScratch.reserve(groupCount);

    std::mt19937 orderRng(a.orderSeed);
    std::uint64_t adjacent = 0;
    std::uint64_t cullMismatchFrames = 0;
    std::uint64_t cullCellDiffMax = 0;
    int previous = kNoUnit;
    volatile std::int32_t sink = 0;
    const auto clock0 = std::chrono::steady_clock::now();

    for (std::size_t f = 0; f < frames.size(); ++f) {
        const PathFrame& pf = frames[f];
        const Camera3D camera = MakeCamera(pf.pos, a.target, a.fovy);

        // The pooled units' record of this frame, and the decision alone timed over a block of lookups (a single lookup is
        // below the clock's tick). The same lookup runs again inside every timed iteration.
        for (Unit& un : units) {
            if (un.kind != UnitKind::Pooled) continue;
            bool contains = false;
            std::int32_t region = 0;
            const auto t0 = std::chrono::steady_clock::now();
            for (std::uint32_t k = 0; k < kDecisionBatch; ++k) {
                region = nosp::x155::PoolLookup(*un.pool, pf.pos, contains);
                sink = region;
            }
            const auto t1 = std::chrono::steady_clock::now();
            un.decisionNs = static_cast<double>(std::chrono::duration_cast<std::chrono::nanoseconds>(t1 - t0).count()) /
                            static_cast<double>(kDecisionBatch);
            const auto r = static_cast<std::size_t>(region);
            un.region = region;
            un.contains = contains;
            un.cells = un.regionCells[r];
            un.triangles = un.regionTriangles[r];
            un.ranges = un.regionRanges[r].counts.size();
        }

        // Rounds: every unit once per round, in idea 80's order. The first warmup rounds are not recorded.
        for (std::uint32_t r = 0; r < rounds; ++r) {
            DrawOrderInto(orderRng, keys, previous, order);
            for (std::size_t k = 0; k < unitCount; ++k) {
                const std::size_t u = order[k];
                if (keys[u] == previous) ++adjacent; // DrawOrderInto keeps this at 0
                previous = keys[u];
                const std::uint64_t cpuNs = TimedUnit(target.Get(), camera, units[u], sh, timer, u, a.draws, &cull);
                if (r >= a.warmup) sub[u * repeats + (r - a.warmup)] = cpuNs;
            }
            nosp::x155::GlFinish();
            if (r >= a.warmup) {
                for (std::size_t u = 0; u < unitCount; ++u) {
                    gpu[u * repeats + (r - a.warmup)] = timer.Elapsed(u) / a.draws; // ns per iteration
                }
            }
        }

        // Untimed: what the GPU cull kept on this frame, read back once and compared with the CPU reference.
        if (haveCull) {
            Unit& un = units[unitCount - 1];
            cull.ReadKept(cmdScratch, un.cells, un.triangles);
            un.ranges = cull.countDraw ? un.cells : groupCount;
            std::array<float, 24> planes{};
            nosp::x155::FrustumPlanes(RowsOf(un.lastMvp), planes);
            std::size_t refCells = 0;
            std::size_t refTriangles = 0;
            ReferenceKept(cones, layout.groups, camera.position, planes, refCells, refTriangles);
            if (refCells != un.cells) {
                ++cullMismatchFrames;
                const std::uint64_t diff = refCells > un.cells ? refCells - un.cells : un.cells - refCells;
                cullCellDiffMax = std::max(cullCellDiffMax, diff);
            }
        }

        for (std::size_t u = 0; u < unitCount; ++u) {
            const Unit& un = units[u];
            FrameRow& row = rows[f * unitCount + u];
            row.frame = pf.frame;
            row.path = pf.path;
            row.unit = u;
            row.region = un.kind == UnitKind::Pooled ? un.region : -1;
            row.contains = un.kind == UnitKind::Pooled && un.contains ? 1 : 0;
            row.cells = un.cells;
            row.triangles = un.triangles;
            row.ranges = un.ranges;
            row.decisionNs = un.kind == UnitKind::Pooled ? un.decisionNs : 0.0;
            const std::span<std::uint64_t> cpuSamples(sub.data() + u * repeats, repeats);
            double cpuMedian = 0.0;
            double cpuMin = 0.0;
            MedianMin(cpuSamples, cpuMedian, cpuMin); // sorts
            row.cpuNs = cpuMedian / static_cast<double>(a.draws);
            row.cpuMax = static_cast<double>(cpuSamples.back()) / static_cast<double>(a.draws);
            MedianMin(std::span<std::uint64_t>(gpu.data() + u * repeats, repeats), row.gpuMedian, row.gpuMin);
        }
    }

    const double seconds = std::chrono::duration<double>(std::chrono::steady_clock::now() - clock0).count();
    const int powerEnd = nosp::tools::AcLineStatus();
    if (powerEnd != 1 && !a.allowBattery) {
        std::fprintf(stderr, "%s power ended %s; the timings are not reported\n", kTag,
                     powerEnd == 0 ? "on battery" : "unknown");
        return 3;
    }

    std::string csv = "# nosp_x155_pooled_whole v1\n";
    char buf[1024];
    csv += "# renderer=" + renderer + "\n# vendor=" + vendor + "\n";
    std::snprintf(buf, sizeof buf, "# gl_major=%d gl_minor=%d\n", glMajor, glMinor);
    csv += buf;
    std::snprintf(buf, sizeof buf, "# discrete_requested=%d discrete_exports_compiled=%d\n", a.noDiscrete ? 0 : 1,
                  kDiscreteExportsCompiled);
    csv += buf;
    std::snprintf(buf, sizeof buf, "# power_start=%d power_end=%d allow_battery=%d\n", powerStart, powerEnd,
                  a.allowBattery ? 1 : 0);
    csv += buf;
    std::snprintf(buf, sizeof buf, "# order_seed=%u\n# adjacent_same_mesh=%llu\n", a.orderSeed,
                  static_cast<unsigned long long>(adjacent));
    csv += buf;
    std::snprintf(buf, sizeof buf, "# warmup=%u repeats=%u draws=%u decision_batch=%u\n", a.warmup, a.repeats, a.draws,
                  kDecisionBatch);
    csv += buf;
    std::snprintf(buf, sizeof buf, "# width=%u height=%u fovy=%.9g target=%.9g,%.9g,%.9g\n", a.width, a.height,
                  static_cast<double>(a.fovy), static_cast<double>(a.target.x), static_cast<double>(a.target.y),
                  static_cast<double>(a.target.z));
    csv += buf;
    std::snprintf(buf, sizeof buf, "# triangles=%zu groups=%zu frames=%zu pools=%zu pool_centres=%zu seconds=%.3f\n",
                  triCount, groupCount, frames.size(), pools.size(), pools.empty() ? std::size_t{ 0 } : pools[0].centres,
                  seconds);
    csv += buf;
    std::snprintf(buf, sizeof buf, "# pool_bytes=%llu range_table_bytes=%llu full_mesh_bytes=%llu\n",
                  static_cast<unsigned long long>(poolBytesTotal), static_cast<unsigned long long>(rangeBytesTotal),
                  static_cast<unsigned long long>(fullBytes));
    csv += buf;
    std::snprintf(buf, sizeof buf,
                  "# network_at_run_time=0 fixed_mask=%d gpu_cull=%d gpu_cull_packed=%d gpu_cull_mismatch_frames=%llu "
                  "gpu_cull_cell_diff_max=%llu\n",
                  haveFixed ? 1 : 0, haveCull ? 1 : 0, cull.countDraw ? 1 : 0,
                  static_cast<unsigned long long>(cullMismatchFrames), static_cast<unsigned long long>(cullCellDiffMax));
    csv += buf;
    for (const Unit& un : units) {
        csv += "# bytes_" + un.name + "=" + std::to_string(un.bytes) + "\n";
    }
    csv += "# every unit: hardware back-face culling on; one timer query = draws iterations of (depth clear, the unit's "
           "per-frame work, its draw).\n"
           "# cpu_ns: steady_clock around the query / draws, median and largest of the timed rounds. gpu_ns: GL_TIME_ELAPSED "
           "/ draws, median and minimum.\n"
           "# decision_ns: the pooled lookup alone, mean of a block of decision_batch lookups, per frame (also inside "
           "cpu_ns).\n";
    csv += "frame,path,arm,source,region,contains,cells_drawn,triangles_drawn,ranges,decision_ns,cpu_ns,cpu_ns_max,"
           "gpu_ns_median,gpu_ns_min,resident_bytes\n";
    for (const FrameRow& row : rows) {
        const Unit& un = units[row.unit];
        std::snprintf(buf, sizeof buf, "%u,%u,%s,%s,%d,%d,%zu,%zu,%zu,%.3f,%.3f,%.3f,%.3f,%.3f,%llu\n", row.frame, row.path,
                      un.name.c_str(), un.source, row.region, row.contains, row.cells, row.triangles, row.ranges,
                      row.decisionNs, row.cpuNs, row.cpuMax, row.gpuMedian, row.gpuMin,
                      static_cast<unsigned long long>(un.bytes));
        csv += buf;
    }

    if (!WriteText(a.outPrefix + "_frames.csv", csv)) return 1;
    std::fprintf(stderr, "%s done: %zu frames, %zu rows, renderer %s, adjacent %llu, gpu cull mismatch frames %llu\n", kTag,
                 frames.size(), rows.size(), renderer.c_str(), static_cast<unsigned long long>(adjacent),
                 static_cast<unsigned long long>(cullMismatchFrames));
    return 0;
}

// ---- the built-in sphere (self-checks only) ------------------------------------------------------------

/// A sphere of radius 1 at the origin as \p lat x \p lon quads cut into triangles, outward winding.
std::vector<Triangle> SphereTriangles(int lat, int lon) {
    constexpr double kPi = 3.14159265358979323846;
    const auto point = [&](int i, int j) {
        const double th = kPi * static_cast<double>(i) / lat;
        const double ph = 2.0 * kPi * static_cast<double>(j % lon) / lon;
        return Vector3{ static_cast<float>(std::sin(th) * std::cos(ph)), static_cast<float>(std::cos(th)),
                        static_cast<float>(std::sin(th) * std::sin(ph)) };
    };
    std::vector<Triangle> out;
    const auto push = [&out](Vector3 a, Vector3 b, Vector3 c) {
        const Vector3 n = Vector3CrossProduct(Vector3Subtract(b, a), Vector3Subtract(c, a));
        const Vector3 mid = Vector3Scale(Vector3Add(Vector3Add(a, b), c), 1.0f / 3.0f);
        if (Vector3DotProduct(n, mid) < 0.0f) std::swap(b, c);
        Triangle t{};
        t.v0 = a;
        t.v1 = b;
        t.v2 = c;
        out.push_back(t);
    };
    for (int i = 0; i < lat; ++i) {
        for (int j = 0; j < lon; ++j) {
            if (i > 0) push(point(i, j), point(i + 1, j), point(i, j + 1));
            if (i < lat - 1) push(point(i, j + 1), point(i + 1, j), point(i + 1, j + 1));
        }
    }
    return out;
}

/// A layout of consecutive groups of \p size triangles (no topology needed).
Layout ChunkLayout(std::size_t triangles, std::uint32_t size) {
    Groups g;
    g.groupOf.resize(triangles);
    for (std::size_t t = 0; t < triangles; ++t) g.groupOf[t] = static_cast<std::uint32_t>(t / size);
    g.desc.resize((triangles + size - 1) / size);
    return BuildLayout(g);
}

// ---- gl-check (hidden window, untimed) -----------------------------------------------------------------

int RunGlCheck() {
    int failures = 0;
    const auto expect = [&failures](bool ok, const char* what) {
        if (ok) return;
        ++failures;
        std::fprintf(stderr, "%s gl-check FAILED: %s\n", kTag, what);
    };
    constexpr int kSide = 256;
    RaylibWindow window(kSide, kSide);
    if (!IsWindowReady()) {
        std::fprintf(stderr, "%s gl-check: cannot open the hidden window\n", kTag);
        return 2;
    }
    int glMajor = 0;
    int glMinor = 0;
    nosp::x155::GlVersion(glMajor, glMinor);
    std::fprintf(stderr, "%s gl-check renderer: %s (GL %d.%d)\n", kTag, nosp::x155::GlString(nosp::x155::kGlRenderer).c_str(),
                 glMajor, glMinor);
    if (glMajor < 4 || (glMajor == 4 && glMinor < 3)) {
        std::fprintf(stderr, "%s gl-check BLOCKED: no GL 4.3 context\n", kTag);
        return kExitNoGl43;
    }
    OffscreenTarget target(kSide, kSide);
    std::string err;
    ShaderRefs sh;
    nosp::x155::GpuDrawTimer timer;
    if (!target.Valid() || !nosp::x155::LoadGlBufferApi(sh.api, err) || !timer.Init(5, err)) {
        std::fprintf(stderr, "%s gl-check: %s\n", kTag, err.empty() ? "no render target" : err.c_str());
        return 2;
    }
    sh.program = rlGetShaderIdDefault();
    sh.mvpLoc = rlGetLocationUniform(sh.program, "mvp");
    sh.colorLoc = rlGetLocationUniform(sh.program, "colDiffuse");

    // A sphere of 960 triangles in 120 groups of 8; two pooled regions (all groups; even groups) and a fixed mask (odd groups).
    const std::vector<Triangle> tris = SphereTriangles(16, 32);
    const Layout layout = ChunkLayout(tris.size(), 8);
    const std::size_t groupCount = layout.groups.size();
    IndexedMesh mesh;
    WeldTriangles(tris, layout.order, mesh);
    nosp::x155::GpuVertexBuffer vbo;
    nosp::x155::GpuIndexBuffer index;
    UploadMesh(sh.api, mesh, vbo, index);

    std::vector<nosp::x155::GroupCone> cones;
    const std::vector<GpuGroup> gpuGroups = BuildGpuGroups(tris, layout, cones);
    CullPass cull;
    if (!cull.Init(sh.api, gpuGroups, sh.program, err)) {
        std::fprintf(stderr, "%s gl-check: %s\n", kTag, err.c_str());
        return 2;
    }
    expect(nosp::x155::GlError() == 0, "no GL error after the buffers and the compute program are made");

    nosp::x155::RegionPool pool;
    pool.centres = 2;
    pool.groups = groupCount;
    pool.masks.assign(2 * groupCount, 1);
    for (std::size_t g = 1; g < groupCount; g += 2) pool.masks[groupCount + g] = 0;
    pool.centre = { 0.0f, 0.0f, 4.0f, 1.0f, 0.0f, 0.0f, -4.0f, 1.0f };
    const std::vector<std::uint8_t> removable(groupCount, 1);
    std::vector<std::uint8_t> fixed(groupCount, 0);
    for (std::size_t g = 1; g < groupCount; g += 2) fixed[g] = 1;
    std::vector<std::uint8_t> keepScratch;

    std::vector<Unit> units(5);
    units[0].name = "full";
    units[0].kind = UnitKind::Full;
    units[1].name = "full_b";
    units[1].kind = UnitKind::FullB;
    for (std::size_t k = 0; k < 2; ++k) {
        units[k].buffer = &index;
        units[k].fullCount = static_cast<std::uint32_t>(mesh.indices.size());
    }
    units[2].name = "pooled_check";
    units[2].kind = UnitKind::Pooled;
    units[2].buffer = &index;
    units[2].pool = &pool;
    for (std::size_t p = 0; p < 2; ++p) {
        AddMaskRanges(units[2], std::span<const std::uint8_t>(pool.masks.data() + p * groupCount, groupCount), removable,
                      layout.groups, keepScratch);
    }
    units[3].name = "fixed_mask";
    units[3].kind = UnitKind::Fixed;
    units[3].buffer = &index;
    AddMaskRanges(units[3], fixed, removable, layout.groups, keepScratch);
    units[4].name = "gpu_cull";
    units[4].kind = UnitKind::GpuCull;
    units[4].buffer = &index;
    expect(units[2].regionCells[0] == groupCount && units[2].regionCells[1] == (groupCount + 1) / 2 &&
               units[2].regionRanges[0].counts.size() == 1 && units[2].regionRanges[1].counts.size() == (groupCount + 1) / 2,
           "the cached ranges of the two pooled regions: one merged range, then one range per kept group");

    // 64 cameras on three shells around the sphere: every unit draws without a GL error, the pooled unit picks the region
    // the CPU rule picks, and the GPU cull keeps exactly the groups the CPU reference keeps.
    std::vector<DrawCmd> cmdScratch;
    std::size_t culledSome = 0;
    std::size_t mismatches = 0;
    std::size_t rounded = 0;
    std::size_t glErrors = 0;
    std::size_t wrongRegion = 0;
    std::size_t blankFull = 0;
    std::size_t pictureDiffers = 0;
    std::size_t cullPictureDiffers = 0;
    std::size_t fixedSame = 0;
    std::array<std::vector<unsigned char>, 5> shots;
    for (int e = 0; e < 64; ++e) {
        const double z = 1.0 - 2.0 * (e + 0.5) / 64.0;
        const double rr = std::sqrt(1.0 - z * z);
        const double ph = e * 2.399963229728653;
        const double dist = e % 3 == 0 ? 2.0 : (e % 3 == 1 ? 4.0 : 12.0);
        const Vector3 eye{ static_cast<float>(dist * rr * std::cos(ph)), static_cast<float>(dist * z),
                           static_cast<float>(dist * rr * std::sin(ph)) };
        // Every third camera looks past the sphere, so the frustum test has work too.
        const Vector3 lookAt = e % 3 == 2 ? Vector3{ 1.5f, 0.0f, 0.0f } : Vector3{ 0.0f, 0.0f, 0.0f };
        const Camera3D camera = MakeCamera(eye, lookAt, 30.0f);
        for (std::size_t u = 0; u < units.size(); ++u) {
            (void)TimedUnit(target.Get(), camera, units[u], sh, timer, u, 2, &cull);
            if (nosp::x155::GlError() != 0) ++glErrors;
            // The picture each unit leaves: read back (untimed) and compared below.
            Image img = LoadImageFromTexture(target.Get().texture);
            const auto* px = static_cast<const unsigned char*>(img.data);
            shots[u].assign(px, px + static_cast<std::size_t>(img.width) * static_cast<std::size_t>(img.height) * 4);
            UnloadImage(img);
        }
        nosp::x155::GlFinish();
        bool contains = false;
        if (units[2].region != nosp::x155::PoolLookup(pool, eye, contains)) ++wrongRegion;
        // full_b and gpu_cull must leave the picture of full (the cull only skips what the hardware culls or clips anyway);
        // the pooled unit too when it draws region 0 (every group); the fixed mask (half the groups) must not.
        std::size_t lit = 0;
        for (std::size_t i = 0; i + 3 < shots[0].size(); i += 4) lit += (shots[0][i] | shots[0][i + 1] | shots[0][i + 2]) != 0 ? 1 : 0;
        if (e % 3 != 2 && lit == 0) ++blankFull;
        if (shots[1] != shots[0]) ++pictureDiffers;
        if (shots[4] != shots[0]) ++cullPictureDiffers;
        if (units[2].region == 0 && shots[2] != shots[0]) ++pictureDiffers;
        if (lit != 0 && shots[3] == shots[0]) ++fixedSame;

        std::size_t gpuCells = 0;
        std::size_t gpuTriangles = 0;
        cull.ReadKept(cmdScratch, gpuCells, gpuTriangles);
        std::array<float, 24> planes{};
        nosp::x155::FrustumPlanes(RowsOf(units[4].lastMvp), planes);
        std::size_t refCells = 0;
        std::size_t refTriangles = 0;
        ReferenceKept(cones, layout.groups, eye, planes, refCells, refTriangles);
        // A group exactly on a threshold may round differently on the GPU: one group of slack per camera.
        const std::size_t diff = gpuCells > refCells ? gpuCells - refCells : refCells - gpuCells;
        if (diff > 1) ++mismatches;
        if (diff != 0) ++rounded;
        (void)gpuTriangles;
        (void)refTriangles;
        if (refCells < groupCount) ++culledSome;
    }
    expect(glErrors == 0, "no draw path leaves a GL error");
    expect(wrongRegion == 0, "the pooled unit draws the region of the CPU lookup");
    expect(blankFull == 0, "the whole mesh leaves a picture on every camera that looks at it");
    expect(pictureDiffers == 0, "full_b, and the pooled unit when its region keeps every group, leave the picture of full");
    expect(cullPictureDiffers == 0, "the GPU cull leaves the picture of full on all 64 cameras (it skips only unseen groups)");
    expect(fixedSame == 0, "a mask that drops half the groups leaves another picture");
    expect(mismatches == 0 && rounded <= 3, "the GPU cull keeps the groups of the CPU reference on the 64 cameras");
    expect(culledSome == 64, "the cull removes groups on every camera (the far side of the sphere)");
    std::uint64_t ns = 0;
    for (std::size_t u = 0; u < units.size(); ++u) ns += timer.Elapsed(u);
    expect(ns > 0, "the timer queries return a time");

    if (failures == 0) {
        std::fprintf(stderr, "%s gl-check ok (GL %d.%d, gpu cull packed %d, %zu groups)\n", kTag, glMajor, glMinor,
                     cull.countDraw ? 1 : 0, groupCount);
    }
    return failures == 0 ? 0 : 2;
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

    // The pool parser: NAME=PATH, split at the first '=', the path may hold colons.
    PoolArmSpec pool;
    std::string err;
    expect(ParsePoolSpec("seed7=C:/tmp/pool.bin", pool, err) && pool.name == "seed7" && pool.path == "C:/tmp/pool.bin",
           "NAME=PATH keeps a drive-letter path");
    expect(!ParsePoolSpec("seed7", pool, err) && !ParsePoolSpec("seed7=", pool, err) && !ParsePoolSpec("full=p.bin", pool, err),
           "a pool without a path, and the reserved name full, are rejected");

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
    BuildRanges(std::vector<std::uint8_t>{ 1, 1, 0, 1, 1, 0 }, table, list, kept);
    expect(list.counts == std::vector<int>({ 6, 6 }) && OffsetsOf(list) == std::vector<std::uintptr_t>({ 0, 48 }) &&
               kept == 4,
           "adjacent kept groups merge into one range each (1 1 0 1 1 0)");
    BuildRanges(std::vector<std::uint8_t>{ 1, 0, 1, 0, 1, 0 }, table, list, kept);
    expect(list.counts == std::vector<int>({ 3, 6, 3 }) && OffsetsOf(list) == std::vector<std::uintptr_t>({ 0, 24, 60 }) &&
               kept == 4,
           "gapped groups stay separate ranges (1 0 1 0 1 0)");
    BuildRanges(std::vector<std::uint8_t>{ 0, 0, 0, 0, 0, 0 }, table, list, kept);
    expect(list.counts.empty() && kept == 0, "no group kept is no range");

    // The cached ranges of a unit: the mask 0 0 1 0 0 0 with group 0 not removable draws groups 0 and 2.
    {
        Unit un;
        std::vector<std::uint8_t> scratch;
        AddMaskRanges(un, std::vector<std::uint8_t>{ 0, 0, 1, 0, 0, 0 }, std::vector<std::uint8_t>{ 0, 1, 1, 1, 1, 1 }, table,
                      scratch);
        expect(un.regionRanges.size() == 1 && un.regionRanges[0].counts == std::vector<int>({ 3, 6 }) &&
                   un.regionCells[0] == 2 && un.regionTriangles[0] == 3 && RangeTableBytes(un) == 2 * (sizeof(int) + sizeof(void*)),
               "a unit's cached ranges force the non-removable group on and count groups, triangles and bytes");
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

    // The GPU group records of the built-in sphere: one per group, the range of its triangles, a sphere that holds them, and
    // the CPU reference of the cull from far away on +z: the far half goes, nothing in front goes.
    {
        const std::vector<Triangle> tris = SphereTriangles(16, 32);
        const Layout layout = ChunkLayout(tris.size(), 8);
        std::vector<nosp::x155::GroupCone> cones;
        const std::vector<GpuGroup> gg = BuildGpuGroups(tris, layout, cones);
        bool rangesOk = gg.size() == layout.groups.size() && cones.size() == gg.size();
        bool spheresOk = true;
        for (std::size_t g = 0; rangesOk && g < gg.size(); ++g) {
            rangesOk = gg[g].range[0] == layout.groups[g].indexCount && gg[g].range[1] == layout.groups[g].firstIndex;
            for (std::uint32_t p = layout.groups[g].firstTriangle; p < layout.groups[g].firstTriangle + layout.groups[g].triangles; ++p) {
                const Triangle& t = tris[layout.order[p]];
                for (const Vector3& v : { t.v0, t.v1, t.v2 }) {
                    if (Vector3Distance(v, cones[g].centre) > cones[g].radius) spheresOk = false;
                }
            }
        }
        expect(rangesOk, "every GPU group carries its own index range");
        expect(spheresOk, "every group's sphere holds all its vertices");
        const Vector3 eye{ 0.0f, 0.0f, 30.0f };
        const Matrix m = MatrixMultiply(MatrixLookAt(eye, Vector3{ 0.0f, 0.0f, 0.0f }, Vector3{ 0.0f, 1.0f, 0.0f }),
                                        MatrixPerspective(30.0f * DEG2RAD, 1.0f, 0.01f, 1000.0f));
        std::array<float, 24> planes{};
        nosp::x155::FrustumPlanes(RowsOf(m), planes);
        std::size_t cells = 0;
        std::size_t triangles = 0;
        ReferenceKept(cones, layout.groups, eye, planes, cells, triangles);
        bool frontKept = true;
        for (std::size_t g = 0; g < cones.size(); ++g) {
            if (cones[g].centre.z > 0.3f && nosp::x155::CullGroup(cones[g], eye, planes)) frontKept = false;
        }
        expect(frontKept, "no group on the camera's side of the sphere is removed");
        expect(cells < gg.size() && 10 * cells >= 4 * gg.size() && 10 * cells <= 9 * gg.size() && triangles < tris.size(),
               "from far away the cull keeps between 40 % and 90 % of the sphere's groups");
    }

    // The order rule over many rounds, for distinct and repeated keys: each round is a permutation, no two draws of one unit
    // are adjacent, including across rounds.
    std::mt19937 rng(20261118u);
    for (const std::vector<int>& keys : { std::vector<int>{ 0, 1 }, std::vector<int>{ 0, 1, 2 },
                                          std::vector<int>{ 7, 7, 8, 9 } }) {
        const std::size_t count = keys.size();
        constexpr int kRounds = 5000;
        int prev = kNoUnit;
        bool allPermutations = true;
        bool allApart = true;
        std::vector<std::size_t> order(count);
        try {
            for (int r = 0; r < kRounds; ++r) {
                DrawOrderInto(rng, keys, prev, order);
                std::vector<std::size_t> sorted = order;
                std::sort(sorted.begin(), sorted.end());
                for (std::size_t k = 0; k < count; ++k) {
                    if (sorted[k] != k) allPermutations = false;
                    if (keys[order[k]] == prev) allApart = false;
                    prev = keys[order[k]];
                }
            }
        } catch (const std::exception&) {
            allApart = false;
        }
        expect(allPermutations, "every round is a permutation of the draws");
        expect(allApart, "no two draws of one unit are adjacent, across rounds too");
    }

    // The pool, the lookup, the cone and the frustum planes (x155_pool.cpp).
    failures += nosp::x155::PoolSelfCheck(kTag);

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
        if (args.glCheck) return RunGlCheck();
        nosp::render::MeshLoadResult mesh;
        if (!LoadMesh(args.meshPath, mesh)) return 2;
        if (args.printGroups) {
            const std::span<const Triangle> all{ mesh.mesh.triangles };
            const Groups g = BuildGroups(all, AnalyseTopology(all), args.maxGroup);
            std::printf("groups=%zu triangles=%zu\n", g.desc.size(), all.size());
            return 0;
        }
        std::vector<PoolArmSpec> pools;
        for (const std::string& text : args.poolSpecs) {
            PoolArmSpec spec;
            std::string err;
            if (!ParsePoolSpec(text, spec, err)) {
                std::fprintf(stderr, "%s %s\n", kTag, err.c_str());
                return 2;
            }
            for (const PoolArmSpec& other : pools) {
                if (other.name == spec.name) {
                    std::fprintf(stderr, "%s duplicate pool name %s\n", kTag, spec.name.c_str());
                    return 2;
                }
            }
            pools.push_back(std::move(spec));
        }
        const std::span<const Triangle> tris{ mesh.mesh.triangles };
        return Run(args, tris, pools);
    } catch (const std::exception& e) {
        std::fprintf(stderr, "%s %s\n", kTag, e.what());
        return 2;
    }
}
