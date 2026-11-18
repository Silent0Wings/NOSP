// nosp_x159_part_lod_table - idea 159 (a level of detail per mesh part, answered from a table built ahead of time).
// Plan: .ignore/implementation/plan_part_lod_table.md. A variant of idea 154's tool: the network is gone. The table is
// uploaded ONCE (every row, packed); a frame looks up its row on the CPU (x159_table.hpp, timed) and binds the row's word
// offset; the compute select pass writes each part's level and its indirect draw command; one indirect multi-draw.
// Geometry: idea 79's topology and groups and idea 124's vertex clustering (levels 1 and 2), compiled by path.
// GL helpers: idea 123's x123_gl (queries, storage buffers, compute programs), compiled by path.
//
//   nosp_x159_part_lod_table --self-check               (CPU only, no window)
//   nosp_x159_part_lod_table --gpu-check                (hidden window: the select pass and the indirect draw against the CPU)
//   nosp_x159_part_lod_table --mode draw [--mesh OBJ] --max-group N --poses CSV --view-rows FILE --out PREFIX
//                          [--width W] [--height H] --fovy F --warmup W --repeats R --draws N --order-seed S
//                          --rig-centre X,Y,Z --unit-radius R
//                          [--table-arm NAME=TABLE]... [--rule-arm NAME=T1:T2]... [--levels-arm NAME=PATH]...
//                          [--no-discrete] [--allow-battery]
//   nosp_x159_part_lod_table --mode labels [--mesh OBJ] --max-group N --poses CSV --view-rows FILE --out PREFIX
//                          [--width W] [--height H] --fovy F
//
// ARMS (draw mode). Every arm but full and full_b runs, PER FRAME and INSIDE its timer query:
//   full, full_b   one glDrawArrays of every group at level 0, from two separate uploads (the A/A control).
//   --table-arm    the table: TABLE is a uint8 file of rows x groups (levels 0..3) and TABLE.index names the rows'
//                  directions and distance edges (x159_table.hpp). The table is uploaded once, packed. Per frame: the CPU
//                  lookup of the camera's row (timed separately, column lookup_raw_ns), the row's word offset goes up as one
//                  uniform, the select pass reads the row, one indirect multi-draw. Nothing is uploaded per frame.
//   --rule-arm     the distance rule on the GPU (select pass with the camera and T1, T2). No lookup.
//   --levels-arm   given levels for one view (rows x groups, read per view and uploaded before its timing, untimed): the
//                  best case, an oracle, not a method. No lookup.
// For every table and rule arm the tool also times the decision ALONE (the lookup and the select pass without the draw):
// column decide_median_ns.
//
// DRAW MODE writes PREFIX_draw.csv: a '#' header, then
//     view,entry,arm,kept_triangles,median_ns,min_ns,psnr_db,triangles,level_counts,decide_median_ns,cpu_ns,lookup_ns,
//     lookup_raw_ns,table_row
//   one row per (view, arm): full, full_b, then the rule, table and levels arms in the order given. entry is always -1.
//   median_ns, min_ns: PER FRAME, the GPU query time of N = --draws frames divided by N (the frame's GPU work).
//   cpu_ns: CPU submission time per frame, lookup included (raw). lookup_raw_ns: the timed lookup per frame (raw, includes the
//   two clock reads); lookup_ns: the same minus clock_pair_ns (the cost of one clock pair, calibrated at start).
//   table_row: the table row the lookup chose (-1 for the other arms). The table arm's levels are read back after the timing
//   and compared with the table row on the CPU; a difference ends the run.
//   PREFIX_levels_NAME.bin for every rule, table and levels arm: uint8, rows x groups, the levels the GPU chose.
//
// LABELS MODE is idea 154's: PREFIX_sse.bin (float32, views x groups x 3: the squared colour error of group g at level 1, 2
// and 3 = removed), PREFIX_cover.bin (uint32, views x groups: the pixels of group g in the level-0 image; 0 = not visible),
// PREFIX_rows.txt.
//
// Exit codes: 0 ok, 1 write failure, 2 usage, input or GL error, 3 not on AC power without --allow-battery.

#include "x79_contract.hpp"

#include "x123_gl.hpp"
#include "x124_decimate.hpp"
#include "x159_shaders.hpp"
#include "x159_table.hpp"

#include "PowerStatus.hpp"
#include "nosp/camera/OrbitRig.hpp"
#include "nosp/render/MeshAsset.hpp"
#include "nosp/spatial/DatasetProvenance.hpp"

#include "raylib.h"
#include "raymath.h"
#include "rlgl.h"

#include <algorithm>
#include <array>
#include <chrono>
#include <cmath>
#include <cstddef>
#include <cstdint>
#include <cstdio>
#include <cstdlib>
#include <exception>
#include <fstream>
#include <iterator>
#include <limits>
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
using nosp::x123::GlBufferApi;
using nosp::x123::GlComputeApi;
using nosp::x123::GpuComputeProgram;
using nosp::x123::GpuDrawTimer;
using nosp::x123::GpuStorage;
using nosp::x159::Point3;

// GL 1.1 entry points exported by opengl32, and GLFW's loader (linked statically into raylib), as ideas 121 and 123 do.
#if defined(_WIN32)
extern "C" __declspec(dllimport) void __stdcall glReadPixels(int x, int y, int width, int height, unsigned int format,
                                                              unsigned int type, void* pixels);
extern "C" __declspec(dllimport) void __stdcall glDrawArrays(unsigned int mode, int first, int count);
#else
extern "C" void glReadPixels(int x, int y, int width, int height, unsigned int format, unsigned int type, void* pixels);
extern "C" void glDrawArrays(unsigned int mode, int first, int count);
#endif
extern "C" void (*glfwGetProcAddress(const char* procname))(void);

#if !defined(NOSP_X159_DISCRETE_EXPORTS)
#define NOSP_X159_DISCRETE_EXPORTS 0
#endif
#if NOSP_X159_DISCRETE_EXPORTS && defined(_WIN32)
extern "C" {
__declspec(dllexport) unsigned long NvOptimusEnablement = 1;
__declspec(dllexport) int AmdPowerXpressRequestHighPerformance = 1;
}
constexpr int kDiscreteExportsCompiled = 1;
#else
constexpr int kDiscreteExportsCompiled = 0;
#endif

namespace {

constexpr const char* kTag = "[x159_part_lod_table]";
constexpr int kMaxOrderDraws = 10000;
constexpr std::uint32_t kMaxSide = 8192;
constexpr std::size_t kLevels = 4;       // 0 full, 1 about 50 %, 2 about 20 %, 3 not drawn
constexpr std::size_t kMeshLevels = 3;   // the levels that have triangles
constexpr std::uint8_t kMaxLevel = 3;
constexpr std::array<double, kLevels> kLevelFraction{ 1.0, 0.5, 0.2, 0.0 };
constexpr std::size_t kLabelLevels = 3;  // labels: the SSE of levels 1, 2 and 3 (removed), per group
constexpr double kPsnrCap = 999.0;
constexpr float kAmbient = 0.25f;
constexpr std::uint32_t kMaxGroupCode = (std::uint32_t{ 1 } << 24) - 2;
constexpr std::uint32_t kWorkGroup = 64; // local_size_x of the select pass
constexpr unsigned int kGlRgba = 0x1908;
constexpr unsigned int kGlUnsignedByte = 0x1401;
constexpr unsigned int kGlVertexShader = 0x8B31;
constexpr unsigned int kGlFragmentShader = 0x8B30;
constexpr std::uint64_t kClockCalibrationPairs = 200000;

using LevelCounts = std::array<std::size_t, kLevels>;

LevelCounts CountLevels(std::span<const std::uint8_t> groupLevel) noexcept {
    LevelCounts counts{};
    for (const std::uint8_t v : groupLevel) ++counts[std::min<std::uint8_t>(v, kMaxLevel)];
    return counts;
}

// ---- arguments -----------------------------------------------------------------------------------------

struct RuleSpec {
    std::string name;
    float t1 = 0.0f;
    float t2 = 0.0f;
};

struct NamedPath {
    std::string name;
    std::string path;
};

struct Args {
    bool selfCheck = false;
    bool gpuCheck = false;
    bool noDiscrete = false;
    bool allowBattery = false;
    std::set<std::string> given;
    std::string mode = "draw";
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
    std::uint32_t draws = 0;
    std::uint32_t orderSeed = 0;
    Point3 rigCentre{};
    float unitRadius = 0.0f;
    std::vector<std::string> ruleSpecs;
    std::vector<std::string> levelsSpecs;
    std::vector<std::string> tableSpecs;
};

void Usage() {
    std::fprintf(stderr,
                 "usage: nosp_x159_part_lod_table --self-check | --gpu-check\n"
                 "       nosp_x159_part_lod_table [--mode draw] [--mesh OBJ] --max-group N --poses CSV --view-rows FILE\n"
                 "                        --out PREFIX [--width W] [--height H] --fovy F --warmup W --repeats R --draws N\n"
                 "                        --order-seed S --rig-centre X,Y,Z --unit-radius R\n"
                 "                        [--table-arm NAME=TABLE]... [--rule-arm NAME=T1:T2]... [--levels-arm NAME=PATH]...\n"
                 "                        [--no-discrete] [--allow-battery]\n"
                 "       nosp_x159_part_lod_table --mode labels [--mesh OBJ] --max-group N --poses CSV --view-rows FILE\n"
                 "                        --out PREFIX [--width W] [--height H] --fovy F\n");
}

// Parsing helpers (idea 154's, copied: Bad, ParseU32, ParseFloat, Trim, ParsePoint).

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
    if (s.empty() || end == s.c_str() || *end != '\0' || !std::isfinite(v)) return false;
    out = v;
    return true;
}

std::string Trim(const std::string& s) {
    const std::size_t b = s.find_first_not_of(" \t\r\n");
    if (b == std::string::npos) return {};
    const std::size_t e = s.find_last_not_of(" \t\r\n");
    return s.substr(b, e - b + 1);
}

/// "X,Y,Z" as three finite floats.
bool ParsePoint(const std::string& s, Point3& out) {
    const std::size_t a = s.find(',');
    const std::size_t b = a == std::string::npos ? a : s.find(',', a + 1);
    if (b == std::string::npos) return false;
    return ParseFloat(s.substr(0, a), out.x) && ParseFloat(s.substr(a + 1, b - a - 1), out.y) &&
           ParseFloat(s.substr(b + 1), out.z);
}


bool SetArg(const std::string& flag, const std::string& v, Args& a) {
    if (flag == "--mode") { a.mode = v; return true; }
    if (flag == "--mesh") { a.meshPath = v; return true; }
    if (flag == "--poses") { a.posesPath = v; return true; }
    if (flag == "--view-rows") { a.viewRowsPath = v; return true; }
    if (flag == "--out") { a.outPrefix = v; return true; }
    if (flag == "--rule-arm") { a.ruleSpecs.push_back(v); return true; }
    if (flag == "--levels-arm") { a.levelsSpecs.push_back(v); return true; }
    if (flag == "--table-arm") { a.tableSpecs.push_back(v); return true; }
    if (flag == "--rig-centre") return ParsePoint(v, a.rigCentre);
    if (flag == "--fovy") return ParseFloat(v, a.fovy);
    if (flag == "--unit-radius") return ParseFloat(v, a.unitRadius);
    std::uint32_t u = 0;
    if (!ParseU32(v, u)) return Bad(flag, "a non-negative integer");
    if (flag == "--max-group") a.maxGroup = u;
    else if (flag == "--warmup") a.warmup = u;
    else if (flag == "--repeats") a.repeats = u;
    else if (flag == "--draws") a.draws = u;
    else if (flag == "--order-seed") a.orderSeed = u;
    else if (flag == "--width" || flag == "--height") {
        if (u == 0 || u > kMaxSide) return Bad(flag, "a size from 1 to 8192");
        (flag == "--width" ? a.width : a.height) = u;
    } else {
        return false;
    }
    return true;
}

bool ParseArgs(int argc, char** argv, Args& a) {
    static const std::set<std::string> kValued = {
        "--mode", "--mesh", "--max-group", "--poses", "--view-rows", "--out", "--width", "--height", "--fovy", "--warmup",
        "--repeats", "--draws", "--order-seed", "--rig-centre", "--unit-radius", "--rule-arm", "--levels-arm", "--table-arm"};
    for (int i = 1; i < argc; ++i) {
        const std::string arg = argv[i];
        if (arg == "--help" || arg == "-h") return false;
        if (arg == "--self-check") { a.selfCheck = true; continue; }
        if (arg == "--gpu-check") { a.gpuCheck = true; continue; }
        if (arg == "--no-discrete") { a.noDiscrete = true; continue; }
        if (arg == "--allow-battery") { a.allowBattery = true; continue; }
        if (!kValued.count(arg)) {
            std::fprintf(stderr, "%s unknown argument %s\n", kTag, arg.c_str());
            return false;
        }
        if (i + 1 >= argc) return Bad(arg, "a value");
        const std::string value = argv[++i];
        a.given.insert(arg);
        if (!SetArg(arg, value, a)) return false;
    }
    return true;
}

bool Need(const Args& a, const char* flag) {
    if (a.given.count(flag)) return true;
    std::fprintf(stderr, "%s %s is required here\n", kTag, flag);
    return false;
}

bool ValidateArgs(const Args& a) {
    if (a.selfCheck || a.gpuCheck) return true;
    if (a.mode != "draw" && a.mode != "labels") {
        std::fprintf(stderr, "%s --mode is draw or labels, not %s\n", kTag, a.mode.c_str());
        return false;
    }
    bool ok = Need(a, "--mesh") && Need(a, "--max-group") && Need(a, "--poses") && Need(a, "--view-rows") &&
              Need(a, "--out") && Need(a, "--fovy");
    if (a.mode == "draw") {
        ok = Need(a, "--warmup") && Need(a, "--repeats") && Need(a, "--draws") && Need(a, "--order-seed") &&
             Need(a, "--rig-centre") && Need(a, "--unit-radius") && ok;
        if (a.repeats == 0 || a.draws == 0 || a.draws > static_cast<std::uint32_t>(kMaxOrderDraws) * 1000u) {
            std::fprintf(stderr, "%s --repeats and --draws must be positive\n", kTag);
            ok = false;
        }
        if (!(a.unitRadius > 0.0f)) {
            std::fprintf(stderr, "%s --unit-radius must be positive\n", kTag);
            ok = false;
        }
    }
    return ok;
}

bool NameIsValid(const std::string& name) {
    return !name.empty() && name != "full" && name != "full_b" &&
           std::all_of(name.begin(), name.end(), [](char c) {
               return (c >= 'a' && c <= 'z') || (c >= 'A' && c <= 'Z') || (c >= '0' && c <= '9') || c == '_' ||
                      c == '-' || c == '.';
           });
}

/// Splits "NAME=REST". False when the name is not valid.
bool SplitName(const std::string& text, std::string& name, std::string& rest) {
    const std::size_t eq = text.find('=');
    if (eq == std::string::npos || !NameIsValid(text.substr(0, eq))) return false;
    name = text.substr(0, eq);
    rest = text.substr(eq + 1);
    return true;
}

/// NAME=T1:T2 with 0 <= T1 <= T2.
bool ParseRuleSpec(const std::string& text, RuleSpec& spec, std::string& err) {
    std::string rest;
    spec = RuleSpec{};
    const bool named = SplitName(text, spec.name, rest);
    const std::size_t c = rest.find(':');
    if (!named || c == std::string::npos || !ParseFloat(rest.substr(0, c), spec.t1) ||
        !ParseFloat(rest.substr(c + 1), spec.t2) || spec.t1 < 0.0f || spec.t2 < spec.t1) {
        err = "--rule-arm needs NAME=T1:T2 (0 <= T1 <= T2): " + text;
        return false;
    }
    return true;
}

/// NAME=PATH (the path may hold a drive letter: only the first '=' splits).
bool ParseNamedPath(const std::string& text, const char* flag, NamedPath& spec, std::string& err) {
    spec = NamedPath{};
    if (!SplitName(text, spec.name, spec.path) || spec.path.empty()) {
        err = std::string(flag) + " needs NAME=PATH: " + text;
        return false;
    }
    return true;
}

bool ParseLevelBytes(const std::string& bytes, std::size_t expected, std::vector<std::uint8_t>& out, std::string& err) {
    if (bytes.size() != expected) {
        err = "levels has " + std::to_string(bytes.size()) + " bytes, expected " + std::to_string(expected);
        return false;
    }
    out.assign(bytes.size(), 0);
    for (std::size_t i = 0; i < bytes.size(); ++i) {
        const auto v = static_cast<std::uint8_t>(bytes[i]);
        if (v > kMaxLevel) {
            err = "levels byte " + std::to_string(i) + " is above " + std::to_string(kMaxLevel);
            return false;
        }
        out[i] = v;
    }
    return true;
}

bool ReadWholeFile(const std::string& path, std::string& bytes, std::string& err) {
    std::ifstream in(path, std::ios::binary);
    if (!in) {
        err = "cannot open " + path;
        return false;
    }
    bytes.assign((std::istreambuf_iterator<char>(in)), std::istreambuf_iterator<char>());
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
            err = "bad view row '" + t + "' in " + path + " (" + std::to_string(poseCount) + " poses)";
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

bool WriteRaw(const std::string& path, const void* data, std::size_t size) {
    std::FILE* f = std::fopen(path.c_str(), "wb");
    if (f == nullptr) {
        std::fprintf(stderr, "%s cannot write %s\n", kTag, path.c_str());
        return false;
    }
    const bool wrote = std::fwrite(data, 1, size, f) == size;
    const bool closed = std::fclose(f) == 0;
    if (!(wrote && closed)) std::fprintf(stderr, "%s failed writing %s\n", kTag, path.c_str());
    return wrote && closed;
}

bool WriteText(const std::string& path, const std::string& text) { return WriteRaw(path, text.data(), text.size()); }

// ---- mesh and levels (CPU only) ------------------------------------------------------------------------

bool LoadMesh(const std::string& meshArg, nosp::render::MeshLoadResult& out) {
    std::string meshPath = meshArg;
    if (meshPath.empty()) {
        meshPath = nosp::render::ResolveBunnyAssetPath();
        std::string sha;
        std::string shaErr;
        if (meshPath.empty() || !nosp::spatial::ComputeFileSha256Hex(meshPath, sha, &shaErr) ||
            sha != nosp::render::kBunnyAssetSha256) {
            std::fprintf(stderr, "%s the canonical mesh is missing or unverified\n", kTag);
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

/// Every group at levels 0, 1 and 2 (idea 124's library): level 0 is the group as idea 79 made it, levels 1 and 2 come from
/// one clustering grid per level over the whole mesh, about kLevelFraction[L] of the mesh's triangles kept in all.
struct LevelLibrary {
    std::array<std::vector<std::vector<Triangle>>, kMeshLevels> levels;
};

void BuildLevelLibrary(std::span<const Triangle> tris, const Groups& groups, LevelLibrary& lib) {
    const std::size_t groupCount = groups.desc.size();
    lib.levels[0].assign(groupCount, {});
    for (std::size_t t = 0; t < tris.size(); ++t) lib.levels[0][groups.groupOf[t]].push_back(tris[t]);
    nosp::x124::ClusterGrid grid;
    for (std::size_t level = 1; level < kMeshLevels; ++level) {
        const auto target = static_cast<std::size_t>(std::llround(kLevelFraction[level] * static_cast<double>(tris.size())));
        nosp::x124::ChooseClusterGrid(tris, std::max<std::size_t>(target, 1), grid);
        lib.levels[level].assign(groupCount, {});
        for (std::size_t g = 0; g < groupCount; ++g) nosp::x124::ClusterGroup(lib.levels[0][g], grid, lib.levels[level][g]);
    }
}

/// The one vertex buffer of the tool, level-major: every group at level 0 (in group order), then at level 1, then at level 2.
/// Non-indexed triangles, 3 vertices each. shade: the baked light of idea 124 (grey, two-sided). ids: the group's index + 1
/// in 24-bit RGB (the labels mode's id pass). ranges: per group (first vertex, vertex count) at levels 0, 1, 2.
struct Geometry {
    std::vector<float> pos;
    std::vector<std::uint8_t> shade;
    std::vector<std::uint8_t> ids;
    std::vector<std::uint32_t> ranges;
    std::array<std::uint32_t, kMeshLevels> levelFirst{};
    std::array<std::uint32_t, kMeshLevels> levelCount{};
    std::size_t groupCount = 0;
};

void BuildGeometry(const LevelLibrary& lib, bool withIds, Geometry& geo) {
    const std::size_t groupCount = lib.levels[0].size();
    std::size_t triangles = 0;
    for (const auto& level : lib.levels) {
        for (const auto& group : level) triangles += group.size();
    }
    if (triangles * 3 > static_cast<std::size_t>(std::numeric_limits<std::int32_t>::max())) {
        throw std::runtime_error("the level library has too many vertices for one draw");
    }
    geo = Geometry{};
    geo.groupCount = groupCount;
    geo.pos.reserve(triangles * 9);
    geo.shade.reserve(triangles * 12);
    if (withIds) geo.ids.reserve(triangles * 12);
    geo.ranges.assign(groupCount * 2 * kMeshLevels, 0u);
    const Vector3 light = Vector3Normalize(Vector3{ 0.4f, 0.7f, 0.6f });
    std::uint32_t vertex = 0;
    for (std::size_t level = 0; level < kMeshLevels; ++level) {
        geo.levelFirst[level] = vertex;
        for (std::size_t g = 0; g < groupCount; ++g) {
            const std::vector<Triangle>& tris = lib.levels[level][g];
            geo.ranges[g * 6 + 2 * level] = vertex;
            geo.ranges[g * 6 + 2 * level + 1] = static_cast<std::uint32_t>(tris.size() * 3);
            const auto code = static_cast<std::uint32_t>(g + 1);
            for (const Triangle& t : tris) {
                const Vector3 p[3] = { t.v0, t.v1, t.v2 };
                const Vector3 n = Vector3Normalize(Vector3CrossProduct(Vector3Subtract(p[1], p[0]), Vector3Subtract(p[2], p[0])));
                const float lit = std::fabs(Vector3DotProduct(n, light));
                const float s = std::clamp(kAmbient + (1.0f - kAmbient) * lit, 0.0f, 1.0f);
                const auto c = static_cast<std::uint8_t>(s * 255.0f + 0.5f);
                for (const Vector3& q : p) {
                    geo.pos.insert(geo.pos.end(), { q.x, q.y, q.z });
                    geo.shade.insert(geo.shade.end(), { c, c, c, std::uint8_t{ 255 } });
                    if (withIds) {
                        geo.ids.insert(geo.ids.end(), { static_cast<std::uint8_t>((code >> 16) & 0xFFu),
                                                        static_cast<std::uint8_t>((code >> 8) & 0xFFu),
                                                        static_cast<std::uint8_t>(code & 0xFFu), std::uint8_t{ 255 } });
                    }
                }
            }
            vertex += static_cast<std::uint32_t>(tris.size() * 3);
        }
        geo.levelCount[level] = vertex - geo.levelFirst[level];
    }
    if (geo.levelCount[0] == 0) throw std::runtime_error("the mesh has no triangle at level 0");
}

/// Triangles an arm draws for one row of group levels.
std::size_t KeptTriangles(const Geometry& geo, std::span<const std::uint8_t> levels) noexcept {
    std::size_t vertices = 0;
    for (std::size_t g = 0; g < levels.size(); ++g) {
        if (levels[g] < kMeshLevels) vertices += geo.ranges[g * 6 + 2 * levels[g] + 1];
    }
    return vertices / 3;
}

// ---- image metric and labels attribution (CPU, pure; idea 124's rules) -----------------------------------

/// PSNR over the RGB channels of two RGBA8 buffers of one size, in dB, capped at kPsnrCap (identical images give the cap).
double Psnr(std::span<const std::uint8_t> a, std::span<const std::uint8_t> b) {
    if (a.size() != b.size() || a.size() % 4 != 0 || a.empty()) throw std::runtime_error("PSNR needs two RGBA8 images of one size");
    const std::size_t pixels = a.size() / 4;
    std::uint64_t sse = 0;
    for (std::size_t i = 0; i < pixels; ++i) {
        for (std::size_t c = 0; c < 3; ++c) {
            const int d = static_cast<int>(a[4 * i + c]) - static_cast<int>(b[4 * i + c]);
            sse += static_cast<std::uint64_t>(d * d);
        }
    }
    if (sse == 0) return kPsnrCap;
    const double mse = static_cast<double>(sse) / static_cast<double>(pixels * 3);
    return std::min(10.0 * std::log10(255.0 * 255.0 / mse), kPsnrCap);
}

void DecodeIds(std::span<const std::uint8_t> rgba, std::span<std::uint32_t> ids) noexcept {
    for (std::size_t i = 0; i < ids.size(); ++i) {
        ids[i] = (static_cast<std::uint32_t>(rgba[4 * i + 0]) << 16) | (static_cast<std::uint32_t>(rgba[4 * i + 1]) << 8) |
                 static_cast<std::uint32_t>(rgba[4 * i + 2]);
    }
}

/// One level of one view: each pixel's squared colour error goes to the group of the level-0 id, or where that is
/// background, to the group of the level-L id. sse[g * kLabelLevels + levelIndex] += e.
void AccumulateLevelError(std::span<const std::uint8_t> rgba0, std::span<const std::uint32_t> id0,
                          std::span<const std::uint8_t> rgbaL, std::span<const std::uint32_t> idL, std::size_t groupCount,
                          std::size_t levelIndex, std::span<double> sse) noexcept {
    for (std::size_t i = 0; i < id0.size(); ++i) {
        const std::uint32_t id = id0[i] != 0 ? id0[i] : idL[i];
        if (id == 0 || id > groupCount) continue;
        std::int64_t e = 0;
        for (std::size_t c = 0; c < 3; ++c) {
            const std::int64_t d = static_cast<std::int64_t>(rgba0[4 * i + c]) - static_cast<std::int64_t>(rgbaL[4 * i + c]);
            e += d * d;
        }
        sse[(static_cast<std::size_t>(id) - 1) * kLabelLevels + levelIndex] += static_cast<double>(e);
    }
}

void CountCover(std::span<const std::uint32_t> id0, std::size_t groupCount, std::span<std::uint32_t> cover) noexcept {
    std::fill(cover.begin(), cover.end(), std::uint32_t{ 0 });
    for (const std::uint32_t id : id0) {
        if (id != 0 && id <= groupCount) ++cover[static_cast<std::size_t>(id) - 1];
    }
}

// ---- order and statistics ------------------------------------------------------------------------------

void ShuffleIndices(std::mt19937& rng, std::span<std::size_t> order) {
    std::iota(order.begin(), order.end(), std::size_t{ 0 });
    for (std::size_t i = order.size(); i > 1; --i) std::swap(order[i - 1], order[rng() % i]);
}

/// One round's order (idea 80's rule): a shuffle, redrawn until no unit follows itself, across rounds too.
void DrawOrder(std::mt19937& rng, std::span<const int> keys, int previous, std::span<std::size_t> order) {
    const std::size_t n = keys.size();
    if (order.size() != n) throw std::runtime_error("draw order buffer has the wrong size");
    for (int attempt = 0; attempt < kMaxOrderDraws; ++attempt) {
        ShuffleIndices(rng, order);
        bool ok = keys[order[0]] != previous;
        for (std::size_t k = 1; ok && k < n; ++k) ok = keys[order[k]] != keys[order[k - 1]];
        if (ok) return;
    }
    throw std::runtime_error("no draw order keeps the draws of one unit apart");
}

/// Median and minimum of the samples, per frame (each sample is the query time of \p draws frames).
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
    median /= static_cast<double>(draws);
    minimum /= static_cast<double>(draws);
}

// ---- raylib owners -------------------------------------------------------------------------------------

class RaylibWindow {
public:
    RaylibWindow(int width, int height) {
        SetConfigFlags(FLAG_WINDOW_HIDDEN);
        SetTraceLogLevel(LOG_WARNING);
        InitWindow(width, height, "nosp_x159_part_lod_table");
    }
    ~RaylibWindow() {
        if (IsWindowReady()) CloseWindow();
    }
    RaylibWindow(const RaylibWindow&) = delete;
    RaylibWindow& operator=(const RaylibWindow&) = delete;
};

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

// ---- the GPU side --------------------------------------------------------------------------------------

using MultiDrawArraysIndirectFn = void(NOSP_X123_GLAPI*)(unsigned int, const void*, int, int);

struct RuleArm {
    std::string name;
    float t1 = 0.0f;
    float t2 = 0.0f;
};

/// Given levels of one view (the best case): rows x groups bytes on the CPU, one row of packed words on the GPU, uploaded
/// before the view's timing (untimed). An oracle, not a method.
struct LevelsArm {
    std::string name;
    std::vector<std::uint8_t> levels;
    std::unique_ptr<GpuStorage> words;
};

/// The table arm: every row of the table, packed, uploaded ONCE. Index: the lookup's directions and edges.
struct TableArm {
    std::string name;
    std::string path;
    nosp::x159::TableIndex index;
    std::vector<std::uint8_t> levels; ///< rows x groups, the CPU reference of the table
    std::uint32_t wordsPerRow = 0;
    std::unique_ptr<GpuStorage> words;
};

/// The GPU side of one arm set: the buffers, the select pass and the draws of one mesh.
class GpuScene {
public:
    GpuScene() = default;
    ~GpuScene() {
        if (!IsWindowReady()) return;
        if (!vaos_.empty()) buffers_.deleteVertexArrays(static_cast<int>(vaos_.size()), vaos_.data());
        if (!vbos_.empty()) buffers_.deleteBuffers(static_cast<int>(vbos_.size()), vbos_.data());
        if (drawProgram_ != 0) compute_.deleteProgram(drawProgram_);
    }
    GpuScene(const GpuScene&) = delete;
    GpuScene& operator=(const GpuScene&) = delete;

    /// \p centres holds 4 floats per group (x, y, z, 0).
    void Init(const Geometry& geo, std::span<const float> centres) {
        std::string err;
        bool indirectCount = false;
        if (!nosp::x123::LoadGlBufferApi(buffers_, err) || !nosp::x123::LoadGlComputeApi(compute_, indirectCount, err)) {
            throw std::runtime_error(err);
        }
        mdi_ = reinterpret_cast<MultiDrawArraysIndirectFn>(glfwGetProcAddress("glMultiDrawArraysIndirect"));
        if (mdi_ == nullptr) throw std::runtime_error("the driver lacks glMultiDrawArraysIndirect (GL 4.3)");
        groupCount_ = static_cast<std::uint32_t>(geo.groupCount);
        levelFirst_ = geo.levelFirst;
        levelCount_ = geo.levelCount;

        // The draw program.
        const unsigned int vs = Compile(kGlVertexShader, nosp::x159::kDrawVertSource);
        const unsigned int fs = Compile(kGlFragmentShader, nosp::x159::kDrawFragSource);
        drawProgram_ = compute_.createProgram();
        compute_.attachShader(drawProgram_, vs);
        compute_.attachShader(drawProgram_, fs);
        compute_.linkProgram(drawProgram_);
        compute_.deleteShader(vs);
        compute_.deleteShader(fs);
        int status = 0;
        compute_.getProgramiv(drawProgram_, nosp::x123::kGlLinkStatus, &status);
        mvpLoc_ = compute_.getUniformLocation(drawProgram_, "mvp");
        if (status == 0 || mvpLoc_ < 0) throw std::runtime_error("the draw program does not link");

        // The vertex arrays: A (all levels, the baked light), B (level 0 again, a separate upload: the A/A control) and,
        // when the geometry carries them, the id colours on A's positions.
        const unsigned int posA = Vbo(geo.pos.data(), geo.pos.size() * sizeof(float));
        const unsigned int shadeA = Vbo(geo.shade.data(), geo.shade.size());
        vaoA_ = Vao(posA, shadeA);
        const std::size_t level0 = geo.levelCount[0];
        const unsigned int posB = Vbo(geo.pos.data(), level0 * 3 * sizeof(float));
        const unsigned int shadeB = Vbo(geo.shade.data(), level0 * 4);
        vaoB_ = Vao(posB, shadeB);
        if (!geo.ids.empty()) vaoIds_ = Vao(posA, Vbo(geo.ids.data(), geo.ids.size()));
        residentBytes_ = geo.pos.size() * sizeof(float) + geo.shade.size();

        // The select pass and the shared group buffers.
        if (!select_.Create(compute_, nosp::x159::kSelectShaderSource, err)) throw std::runtime_error(err);
        loc_.groupCount = select_.Location("groupCount");
        loc_.mode = select_.Location("mode");
        loc_.wordBase = select_.Location("wordBase");
        loc_.camera = select_.Location("camera");
        loc_.t1 = select_.Location("t1");
        loc_.t2 = select_.Location("t2");
        select_.Use();
        compute_.uniform1ui(loc_.groupCount, groupCount_);
        compute_.useProgram(0);

        Make(ranges_, geo.ranges.size() * sizeof(std::uint32_t), geo.ranges.data(), false);
        Make(centres_, centres.size() * sizeof(float), centres.data(), false);
        Make(commands_, geo.groupCount * 4 * sizeof(std::uint32_t), nullptr, true);
        Make(levelOut_, geo.groupCount * sizeof(std::uint32_t), nullptr, true);
        const std::vector<std::uint32_t> zeros(4, 0u);
        Make(dummy_, zeros.size() * sizeof(std::uint32_t), zeros.data(), false);
        ranges_.Bind(3);
        centres_.Bind(4);
        commands_.Bind(6);
        levelOut_.Bind(7);
    }

    void Make(GpuStorage& s, std::size_t bytes, const void* data, bool dynamic) const {
        std::string err;
        if (!s.Create(buffers_, compute_, bytes, data, dynamic, err)) throw std::runtime_error(err);
    }

    /// The table, every row packed, uploaded once. Row r starts at word r * wordsPerRow.
    void Upload(TableArm& arm) const {
        arm.wordsPerRow = static_cast<std::uint32_t>(nosp::x159::WordsForGroups(groupCount_));
        const std::size_t rows = arm.index.rows;
        std::vector<std::uint32_t> all(rows * arm.wordsPerRow, 0u);
        for (std::size_t r = 0; r < rows; ++r) {
            nosp::x159::PackLevels(std::span<const std::uint8_t>(arm.levels).subspan(r * groupCount_, groupCount_),
                                   std::span<std::uint32_t>(all).subspan(r * arm.wordsPerRow, arm.wordsPerRow));
        }
        arm.words = std::make_unique<GpuStorage>();
        Make(*arm.words, all.size() * sizeof(std::uint32_t), all.data(), false);
    }

    void Upload(LevelsArm& arm) const {
        arm.words = std::make_unique<GpuStorage>();
        Make(*arm.words, nosp::x159::WordsForGroups(groupCount_) * sizeof(std::uint32_t), nullptr, true);
    }

    // -- per unit, before its frames ---------------------------------------------------------------------------

    void BindRule(const RuleArm& arm) const noexcept {
        dummy_.Bind(0);
        dummy_.Bind(1);
        dummy_.Bind(5);
        select_.Use();
        compute_.uniform1ui(loc_.mode, 1u);
        compute_.uniform1f(loc_.t1, arm.t1);
        compute_.uniform1f(loc_.t2, arm.t2);
    }

    /// The given levels of one view: the row is the only word range (base 0).
    void BindLevels(const LevelsArm& arm) const noexcept {
        dummy_.Bind(0);
        dummy_.Bind(1);
        arm.words->Bind(5);
        select_.Use();
        compute_.uniform1ui(loc_.mode, 2u);
        compute_.uniform1ui(loc_.wordBase, 0u);
    }

    /// The table: all rows are resident; a frame only sets the row's word offset.
    void BindTable(const TableArm& arm) const noexcept {
        dummy_.Bind(0);
        dummy_.Bind(1);
        arm.words->Bind(5);
        select_.Use();
        compute_.uniform1ui(loc_.mode, 2u);
    }

    // -- per frame ------------------------------------------------------------------------------------------------

    /// The table row to read (one uniform). The row's words are the table's, already on the GPU.
    void SetTableRow(const TableArm& arm, std::uint32_t row) const noexcept {
        select_.Use();
        compute_.uniform1ui(loc_.wordBase, row * arm.wordsPerRow);
    }

    /// The distance rule's select pass, with the camera position as the frame's only CPU-to-GPU traffic.
    void RuleDecide(Point3 camera) const noexcept {
        compute_.memoryBarrier(nosp::x123::kGlShaderStorageBarrierBit | nosp::x123::kGlCommandBarrierBit);
        select_.Use();
        compute_.uniform3f(loc_.camera, camera.x, camera.y, camera.z);
        Select();
    }

    /// The select pass of the bound levels (given or table row): no upload.
    void LevelsDecide() const noexcept {
        compute_.memoryBarrier(nosp::x123::kGlShaderStorageBarrierBit | nosp::x123::kGlCommandBarrierBit);
        Select();
    }

    // -- per frame: the draws ------------------------------------------------------------------------------------

    /// The indirect multi-draw of the commands the select pass wrote: one command per group, count 0 for a dropped group.
    void DrawIndirect() const noexcept {
        compute_.useProgram(drawProgram_);
        buffers_.bindVertexArray(vaoA_);
        commands_.BindTo(nosp::x123::kGlDrawIndirectBuffer);
        mdi_(nosp::x123::kGlTriangles, nullptr, static_cast<int>(groupCount_), 0);
        buffers_.bindVertexArray(0);
    }

    /// One glDrawArrays of every group at level 0, from upload A or B.
    void DrawWhole(bool second) const noexcept {
        compute_.useProgram(drawProgram_);
        buffers_.bindVertexArray(second ? vaoB_ : vaoA_);
        glDrawArrays(nosp::x123::kGlTriangles, 0, static_cast<int>(levelCount_[0]));
        buffers_.bindVertexArray(0);
    }

    /// Every group at one level (the labels mode), with the baked light or the id colours.
    void DrawLevel(std::size_t level, bool idPass) const noexcept {
        compute_.useProgram(drawProgram_);
        buffers_.bindVertexArray(idPass ? vaoIds_ : vaoA_);
        glDrawArrays(nosp::x123::kGlTriangles, static_cast<int>(levelFirst_[level]), static_cast<int>(levelCount_[level]));
        buffers_.bindVertexArray(0);
    }

    /// The levels of the last select pass, read back. Call only after GlFinish(), never inside a timed round.
    void ReadLevels(std::span<std::uint8_t> out, std::vector<std::uint32_t>& scratch) const {
        scratch.resize(groupCount_);
        levelOut_.Read(0, scratch.data(), scratch.size() * sizeof(std::uint32_t));
        for (std::size_t g = 0; g < groupCount_ && g < out.size(); ++g) out[g] = static_cast<std::uint8_t>(scratch[g]);
    }

    [[nodiscard]] unsigned int DrawProgram() const noexcept { return drawProgram_; }
    [[nodiscard]] int MvpLoc() const noexcept { return mvpLoc_; }
    [[nodiscard]] std::size_t ResidentBytes() const noexcept { return residentBytes_; }

private:
    void Select() const noexcept {
        select_.Use();
        compute_.dispatchCompute((groupCount_ + kWorkGroup - 1) / kWorkGroup, 1, 1);
        compute_.memoryBarrier(nosp::x123::kGlShaderStorageBarrierBit | nosp::x123::kGlCommandBarrierBit);
    }

    unsigned int Compile(unsigned int kind, const char* source) const {
        const unsigned int shader = compute_.createShader(kind);
        compute_.shaderSource(shader, 1, &source, nullptr);
        compute_.compileShader(shader);
        int status = 0;
        compute_.getShaderiv(shader, nosp::x123::kGlCompileStatus, &status);
        if (shader == 0 || status == 0) {
            char log[1024] = {};
            if (shader != 0) compute_.getShaderInfoLog(shader, sizeof log - 1, nullptr, log);
            throw std::runtime_error(std::string("a draw shader does not compile: ") + log);
        }
        return shader;
    }

    unsigned int Vbo(const void* data, std::size_t bytes) {
        unsigned int id = 0;
        buffers_.genBuffers(1, &id);
        if (id == 0) throw std::runtime_error("GL refused a vertex buffer");
        vbos_.push_back(id);
        buffers_.bindBuffer(nosp::x123::kGlArrayBuffer, id);
        buffers_.bufferData(nosp::x123::kGlArrayBuffer, static_cast<std::ptrdiff_t>(bytes), data, nosp::x123::kGlStaticDraw);
        buffers_.bindBuffer(nosp::x123::kGlArrayBuffer, 0);
        return id;
    }

    unsigned int Vao(unsigned int positions, unsigned int colours) {
        unsigned int id = 0;
        buffers_.genVertexArrays(1, &id);
        if (id == 0) throw std::runtime_error("GL refused a vertex array");
        vaos_.push_back(id);
        buffers_.bindVertexArray(id);
        buffers_.bindBuffer(nosp::x123::kGlArrayBuffer, positions);
        buffers_.vertexAttribPointer(0, 3, nosp::x123::kGlFloat, 0, 0, nullptr);
        buffers_.enableVertexAttribArray(0);
        buffers_.bindBuffer(nosp::x123::kGlArrayBuffer, colours);
        buffers_.vertexAttribPointer(1, 4, kGlUnsignedByte, 1, 0, nullptr);
        buffers_.enableVertexAttribArray(1);
        buffers_.bindVertexArray(0);
        buffers_.bindBuffer(nosp::x123::kGlArrayBuffer, 0);
        return id;
    }

    struct SelectLocs {
        int groupCount = -1, mode = -1, wordBase = -1, camera = -1, t1 = -1, t2 = -1;
    };

    GlBufferApi buffers_{};
    GlComputeApi compute_{};
    MultiDrawArraysIndirectFn mdi_ = nullptr;
    std::uint32_t groupCount_ = 0;
    std::array<std::uint32_t, kMeshLevels> levelFirst_{};
    std::array<std::uint32_t, kMeshLevels> levelCount_{};
    unsigned int drawProgram_ = 0;
    int mvpLoc_ = -1;
    unsigned int vaoA_ = 0;
    unsigned int vaoB_ = 0;
    unsigned int vaoIds_ = 0;
    std::vector<unsigned int> vaos_;
    std::vector<unsigned int> vbos_;
    std::size_t residentBytes_ = 0;
    GpuComputeProgram select_;
    SelectLocs loc_{};
    GpuStorage ranges_;
    GpuStorage centres_;
    GpuStorage commands_;
    GpuStorage levelOut_;
    GpuStorage dummy_;
};

/// Runs \p body into the offscreen target with the draw program and the view's MVP set, culling off (clustering can flip
/// triangles). With \p timer the body sits inside ONE timer query; the CPU time around it is returned (reported only).
template <class Body>
std::uint64_t Frame(RenderTexture2D target, const Camera3D& camera, const GpuScene& gpu, GpuDrawTimer* timer,
                    std::size_t query, Body&& body) {
    BeginTextureMode(target);
    ClearBackground(BLACK);
    BeginMode3D(camera);
    rlDisableBackfaceCulling();
    rlDrawRenderBatchActive();
    rlEnableShader(gpu.DrawProgram());
    rlSetUniformMatrix(gpu.MvpLoc(), MatrixMultiply(rlGetMatrixModelview(), rlGetMatrixProjection()));
    const auto c0 = std::chrono::steady_clock::now();
    if (timer != nullptr) timer->Begin(query);
    body();
    if (timer != nullptr) timer->End();
    const auto c1 = std::chrono::steady_clock::now();
    rlDisableShader();
    EndMode3D();
    EndTextureMode();
    return static_cast<std::uint64_t>(std::chrono::duration_cast<std::chrono::nanoseconds>(c1 - c0).count());
}

/// Renders \p body untimed and reads the colour target back as RGBA8 into \p dst (4 x width x height bytes).
template <class Body>
void RenderToBuffer(RenderTexture2D target, const Camera3D& camera, const GpuScene& gpu, std::span<std::uint8_t> dst,
                    int width, int height, Body&& body) {
    Frame(target, camera, gpu, nullptr, 0, body);
    nosp::x123::GlFinish();
    rlEnableFramebuffer(target.id);
    glReadPixels(0, 0, width, height, kGlRgba, kGlUnsignedByte, dst.data());
    rlDisableFramebuffer();
}

// ---- the scene (CPU only) ------------------------------------------------------------------------------

struct Scene {
    Topology topo;
    Groups groups;
    LevelLibrary lib;
    std::vector<nosp::camera::OrbitPose> poses;
    std::vector<std::uint32_t> rows;
};

bool LoadScene(const Args& a, std::span<const Triangle> tris, Scene& s, std::string& err) {
    s.topo = AnalyseTopology(tris);
    s.groups = BuildGroups(tris, s.topo, a.maxGroup);
    BuildLevelLibrary(tris, s.groups, s.lib);
    if (!nosp::spatial::ReadPosesCsv(a.posesPath, s.poses, err) || s.poses.empty()) {
        err = "cannot read poses " + a.posesPath + ": " + err;
        return false;
    }
    if (!ReadViewRows(a.viewRowsPath, s.poses.size(), s.rows, err)) return false;
    for (const std::uint32_t row : s.rows) {
        if (std::fabs(s.poses[row].camera.fovy - a.fovy) > 1.0e-3f * a.fovy) {
            err = "--fovy " + std::to_string(a.fovy) + " differs from the camera fovy of pose " + std::to_string(row);
            return false;
        }
    }
    return true;
}

std::vector<float> GroupCentres(const Groups& groups) {
    std::vector<float> centres(groups.desc.size() * 4, 0.0f);
    for (std::size_t g = 0; g < groups.desc.size(); ++g) {
        centres[4 * g + 0] = groups.desc[g].centroid.x;
        centres[4 * g + 1] = groups.desc[g].centroid.y;
        centres[4 * g + 2] = groups.desc[g].centroid.z;
    }
    return centres;
}

// ---- the run (draw mode) -------------------------------------------------------------------------------

enum class UnitKind { Whole, Rule, Levels, Table };

struct Unit {
    std::string name;
    UnitKind kind = UnitKind::Whole;
    std::size_t source = 0;   ///< index into the arms of its kind (Whole: 0 = upload A, 1 = upload B)
    bool decideOnly = false;  ///< the decision alone (the lookup and the select pass), no draw
};

struct DrawRow {
    std::uint32_t view = 0;
    std::string arm;
    std::size_t kept = 0;
    double median = 0.0;
    double minimum = 0.0;
    double psnr = 0.0;
    LevelCounts levels{};
    double decide = 0.0;
    double cpu = 0.0;
    double lookup = 0.0;
    double lookupRaw = 0.0;
    long long tableRow = -1;
};

using Clock = std::chrono::steady_clock;

/// The cost of one pair of clock reads (ns), averaged over many pairs. Subtracted from every timed lookup.
double ClockPairNs() {
    std::uint64_t total = 0;
    for (std::uint64_t i = 0; i < kClockCalibrationPairs; ++i) {
        const auto t0 = Clock::now();
        const auto t1 = Clock::now();
        total += static_cast<std::uint64_t>(std::chrono::duration_cast<std::chrono::nanoseconds>(t1 - t0).count());
    }
    return static_cast<double>(total) / static_cast<double>(kClockCalibrationPairs);
}

int RunDraw(const Args& a, std::span<const Triangle> tris) {
    Scene scene;
    std::string err;
    if (!LoadScene(a, tris, scene, err)) {
        std::fprintf(stderr, "%s %s\n", kTag, err.c_str());
        return 2;
    }
    const std::size_t groupCount = scene.groups.desc.size();
    const std::size_t rowCount = scene.rows.size();

    // The arms, parsed and loaded before any window is opened.
    std::vector<RuleArm> rules;
    std::vector<LevelsArm> given;
    std::vector<TableArm> tables;
    std::set<std::string> names;
    const auto fail = [&err]() {
        std::fprintf(stderr, "%s %s\n", kTag, err.c_str());
        return 2;
    };
    for (const std::string& text : a.ruleSpecs) {
        RuleSpec spec;
        if (!ParseRuleSpec(text, spec, err)) return fail();
        if (!names.insert(spec.name).second) { err = "duplicate arm name " + spec.name; return fail(); }
        rules.push_back(RuleArm{ spec.name, spec.t1, spec.t2 });
    }
    for (const std::string& text : a.tableSpecs) {
        NamedPath spec;
        TableArm arm;
        std::string bytes;
        std::string indexText;
        std::string why;
        if (!ParseNamedPath(text, "--table-arm", spec, err)) return fail();
        if (!ReadWholeFile(spec.path, bytes, err)) return fail();
        if (!ReadWholeFile(spec.path + ".index", indexText, err)) return fail();
        if (!nosp::x159::ParseIndex(indexText, groupCount, arm.index, err)) {
            err = spec.path + ".index: " + err;
            return fail();
        }
        if (!ParseLevelBytes(bytes, arm.index.rows * groupCount, arm.levels, why)) {
            err = spec.path + ": " + why;
            return fail();
        }
        arm.name = spec.name;
        arm.path = spec.path;
        if (!names.insert(arm.name).second) { err = "duplicate arm name " + arm.name; return fail(); }
        tables.push_back(std::move(arm));
    }
    for (const std::string& text : a.levelsSpecs) {
        NamedPath spec;
        LevelsArm arm;
        std::string bytes;
        std::string why;
        if (!ParseNamedPath(text, "--levels-arm", spec, err) || !ReadWholeFile(spec.path, bytes, err)) return fail();
        if (!ParseLevelBytes(bytes, rowCount * groupCount, arm.levels, why)) { err = spec.path + ": " + why; return fail(); }
        arm.name = spec.name;
        if (!names.insert(arm.name).second) { err = "duplicate arm name " + arm.name; return fail(); }
        given.push_back(std::move(arm));
    }

    // Units: full, full_b, every arm (decision + draw), then the decision alone of every table and rule arm.
    std::vector<Unit> units{ Unit{ "full", UnitKind::Whole, 0, false }, Unit{ "full_b", UnitKind::Whole, 1, false } };
    for (std::size_t i = 0; i < rules.size(); ++i) units.push_back(Unit{ rules[i].name, UnitKind::Rule, i, false });
    for (std::size_t i = 0; i < tables.size(); ++i) units.push_back(Unit{ tables[i].name, UnitKind::Table, i, false });
    for (std::size_t i = 0; i < given.size(); ++i) units.push_back(Unit{ given[i].name, UnitKind::Levels, i, false });
    const std::size_t armEnd = units.size();
    for (std::size_t i = 0; i < rules.size(); ++i) units.push_back(Unit{ rules[i].name, UnitKind::Rule, i, true });
    for (std::size_t i = 0; i < tables.size(); ++i) units.push_back(Unit{ tables[i].name, UnitKind::Table, i, true });
    const std::size_t unitCount = units.size();
    std::fprintf(stderr, "%s %zu triangles, %zu groups, %zu rule, %zu table, %zu levels arms, %zu views\n", kTag,
                 tris.size(), groupCount, rules.size(), tables.size(), given.size(), rowCount);

    const int powerStart = nosp::tools::AcLineStatus();
    if (powerStart != 1 && !a.allowBattery) {
        std::fprintf(stderr, "%s power: %s -- refusing to time; plug in or pass --allow-battery\n", kTag,
                     powerStart == 0 ? "on battery" : "unknown");
        return 3;
    }

    Geometry geo;
    BuildGeometry(scene.lib, false, geo);
    const std::vector<float> centres = GroupCentres(scene.groups);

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
    int glMajor = 0;
    int glMinor = 0;
    nosp::x123::GlVersion(glMajor, glMinor);
    if (glMajor < 4 || (glMajor == 4 && glMinor < 3)) {
        std::fprintf(stderr, "%s the context is GL %d.%d; compute shaders need 4.3\n", kTag, glMajor, glMinor);
        return 2;
    }
    GpuDrawTimer timer;
    if (!timer.Init(unitCount, err)) return fail();
    const std::string renderer = nosp::x123::GlString(nosp::x123::kGlRenderer);
    const std::string vendor = nosp::x123::GlString(nosp::x123::kGlVendor);
    std::fprintf(stderr, "%s renderer: %s (GL %d.%d)\n", kTag, renderer.c_str(), glMajor, glMinor);

    GpuScene gpu;
    gpu.Init(geo, centres);
    for (TableArm& arm : tables) gpu.Upload(arm);
    for (LevelsArm& arm : given) gpu.Upload(arm);
    nosp::x123::GlFinish();
    const double clockPair = ClockPairNs();

    // Scratch, sized once.
    std::vector<int> keys(unitCount);
    std::iota(keys.begin(), keys.end(), 0);
    std::vector<std::size_t> order(unitCount, 0);
    std::vector<std::vector<std::uint64_t>> samples(unitCount);
    std::vector<std::vector<std::uint64_t>> cpuSamples(unitCount);
    std::vector<std::vector<std::uint64_t>> lookupSamples(unitCount);
    std::vector<std::uint64_t> cpuRound(unitCount, 0);
    std::vector<std::uint64_t> lookupRound(unitCount, 0);
    for (std::size_t u = 0; u < unitCount; ++u) {
        samples[u].reserve(a.repeats);
        cpuSamples[u].reserve(a.repeats);
        lookupSamples[u].reserve(a.repeats);
    }
    const std::size_t pixels = static_cast<std::size_t>(a.width) * a.height;
    std::vector<std::uint8_t> fullImage(4 * pixels, 0);
    std::vector<std::uint8_t> armImage(4 * pixels, 0);
    std::vector<std::uint32_t> words(nosp::x159::WordsForGroups(groupCount), 0u);
    std::vector<std::uint32_t> levelScratch;
    std::vector<std::vector<std::uint8_t>> chosen(armEnd); // per arm unit: rows x groups, the levels the GPU chose
    for (std::size_t u = 2; u < armEnd; ++u) chosen[u].assign(rowCount * groupCount, 0);
    std::vector<DrawRow> drawRows;
    drawRows.reserve(rowCount * armEnd);

    std::mt19937 orderRng(a.orderSeed);
    std::uint64_t adjacent = 0;
    const auto clock0 = Clock::now();
    const Point3 rig = a.rigCentre;

    for (std::size_t k = 0; k < rowCount; ++k) {
        const std::uint32_t row = scene.rows[k];
        const Camera3D& camera = scene.poses[row].camera;
        const Point3 camPos{ camera.position.x, camera.position.y, camera.position.z };

        // The given levels of this view go to the GPU before the timing (untimed: they are the best case).
        for (LevelsArm& arm : given) {
            nosp::x159::PackLevels(std::span<const std::uint8_t>(arm.levels).subspan(k * groupCount, groupCount), words);
            arm.words->Upload(0, words.data(), words.size() * sizeof(std::uint32_t));
        }

        // One unit: \p frames frames of its decision and its draw.
        const auto runUnit = [&](std::size_t u, std::uint32_t frames) {
            const Unit& unit = units[u];
            switch (unit.kind) {
            case UnitKind::Whole:
                for (std::uint32_t d = 0; d < frames; ++d) gpu.DrawWhole(unit.source == 1);
                break;
            case UnitKind::Rule:
                gpu.BindRule(rules[unit.source]);
                for (std::uint32_t d = 0; d < frames; ++d) {
                    gpu.RuleDecide(camPos);
                    if (!unit.decideOnly) gpu.DrawIndirect();
                }
                break;
            case UnitKind::Levels:
                gpu.BindLevels(given[unit.source]);
                for (std::uint32_t d = 0; d < frames; ++d) {
                    gpu.LevelsDecide();
                    gpu.DrawIndirect();
                }
                break;
            case UnitKind::Table: {
                const TableArm& arm = tables[unit.source];
                gpu.BindTable(arm);
                std::uint64_t spent = 0;
                for (std::uint32_t d = 0; d < frames; ++d) {
                    const auto t0 = Clock::now();
                    const std::uint32_t tableRow = nosp::x159::LookupRow(arm.index, camPos, rig);
                    const auto t1 = Clock::now();
                    spent += static_cast<std::uint64_t>(std::chrono::duration_cast<std::chrono::nanoseconds>(t1 - t0).count());
                    gpu.SetTableRow(arm, tableRow);
                    gpu.LevelsDecide();
                    if (!unit.decideOnly) gpu.DrawIndirect();
                }
                lookupRound[u] = spent;
                break;
            }
            }
        };

        for (std::size_t u = 0; u < unitCount; ++u) {
            samples[u].clear();
            cpuSamples[u].clear();
            lookupSamples[u].clear();
        }
        int previous = -3;
        const std::uint32_t rounds = a.warmup + a.repeats;
        for (std::uint32_t r = 0; r < rounds; ++r) {
            DrawOrder(orderRng, keys, previous, order);
            for (std::size_t slot = 0; slot < unitCount; ++slot) {
                const std::size_t u = order[slot];
                if (keys[u] == previous) ++adjacent;
                previous = keys[u];
                lookupRound[u] = 0;
                cpuRound[u] = Frame(target.Get(), camera, gpu, &timer, slot, [&runUnit, u, &a]() { runUnit(u, a.draws); });
            }
            nosp::x123::GlFinish();
            if (r >= a.warmup) {
                for (std::size_t slot = 0; slot < unitCount; ++slot) {
                    const std::size_t u = order[slot];
                    samples[u].push_back(timer.Elapsed(slot));
                    cpuSamples[u].push_back(cpuRound[u]);
                    lookupSamples[u].push_back(lookupRound[u]);
                }
            }
        }

        // Untimed: the image of every arm (one frame), the levels the GPU chose, the table check, and the report rows.
        const int width = static_cast<int>(a.width);
        const int height = static_cast<int>(a.height);
        RenderToBuffer(target.Get(), camera, gpu, fullImage, width, height, [&]() { runUnit(0, 1); });
        for (std::size_t u = 0; u < armEnd; ++u) {
            DrawRow d;
            d.view = row;
            d.arm = units[u].name;
            Stats(samples[u], a.draws, d.median, d.minimum);
            double cpuMin = 0.0;
            Stats(cpuSamples[u], a.draws, d.cpu, cpuMin);
            double lookupMin = 0.0;
            Stats(lookupSamples[u], a.draws, d.lookupRaw, lookupMin);
            d.lookup = std::max(0.0, d.lookupRaw - clockPair);
            if (u < 2) {
                d.kept = geo.levelCount[0] / 3;
                d.levels[0] = groupCount;
                d.psnr = kPsnrCap;
                if (u == 1) {
                    RenderToBuffer(target.Get(), camera, gpu, armImage, width, height, [&]() { runUnit(1, 1); });
                    d.psnr = Psnr(armImage, fullImage);
                }
            } else {
                RenderToBuffer(target.Get(), camera, gpu, armImage, width, height, [&]() { runUnit(u, 1); });
                const std::span<std::uint8_t> lv = std::span<std::uint8_t>(chosen[u]).subspan(k * groupCount, groupCount);
                gpu.ReadLevels(lv, levelScratch);
                d.kept = KeptTriangles(geo, lv);
                d.levels = CountLevels(lv);
                d.psnr = Psnr(armImage, fullImage);
                if (units[u].kind == UnitKind::Table) {
                    // The table arm's levels must be the table's row, read on the CPU.
                    const TableArm& arm = tables[units[u].source];
                    const std::uint32_t tableRow = nosp::x159::LookupRow(arm.index, camPos, rig);
                    d.tableRow = static_cast<long long>(tableRow);
                    const auto want = std::span<const std::uint8_t>(arm.levels).subspan(tableRow * groupCount, groupCount);
                    if (!std::equal(lv.begin(), lv.end(), want.begin())) {
                        err = "table arm " + arm.name + ": the levels the GPU drew for view " + std::to_string(row) +
                              " differ from table row " + std::to_string(tableRow);
                        return fail();
                    }
                }
                for (std::size_t v = armEnd; v < unitCount; ++v) {
                    if (units[v].kind == units[u].kind && units[v].source == units[u].source) {
                        double decideMin = 0.0;
                        Stats(samples[v], a.draws, d.decide, decideMin);
                    }
                }
            }
            drawRows.push_back(std::move(d));
        }
    }

    const double seconds = std::chrono::duration<double>(Clock::now() - clock0).count();
    const int powerEnd = nosp::tools::AcLineStatus();
    if (powerEnd != 1 && !a.allowBattery) {
        std::fprintf(stderr, "%s power ended %s; the timings are not reported\n", kTag, powerEnd == 0 ? "on battery" : "unknown");
        return 3;
    }

    std::string csv = "# nosp_x159_part_lod_table v1\n";
    char buf[640];
    csv += "# renderer=" + renderer + "\n# vendor=" + vendor + "\n";
    std::snprintf(buf, sizeof buf, "# discrete_requested=%d discrete_exports_compiled=%d\n", a.noDiscrete ? 0 : 1,
                  kDiscreteExportsCompiled);
    csv += buf;
    std::snprintf(buf, sizeof buf, "# power_start=%d power_end=%d allow_battery=%d\n", powerStart, powerEnd,
                  a.allowBattery ? 1 : 0);
    csv += buf;
    std::snprintf(buf, sizeof buf, "# order_seed=%u\n# adjacent_same_mesh=%llu\n", a.orderSeed,
                  static_cast<unsigned long long>(adjacent));
    csv += buf;
    std::snprintf(buf, sizeof buf, "# warmup=%u repeats=%u draws=%u\n", a.warmup, a.repeats, a.draws);
    csv += buf;
    std::snprintf(buf, sizeof buf, "# width=%u height=%u fovy=%.9g\n", a.width, a.height, static_cast<double>(a.fovy));
    csv += buf;
    std::snprintf(buf, sizeof buf, "# triangles=%zu groups=%zu arms=%zu views=%zu seconds=%.3f\n", tris.size(), groupCount,
                  armEnd - 2, rowCount, seconds);
    csv += buf;
    std::snprintf(buf, sizeof buf,
                  "# rule_arms=%zu table_arms=%zu levels_arms=%zu gl_version=%d.%d resident_vertex_bytes=%zu\n",
                  rules.size(), tables.size(), given.size(), glMajor, glMinor, gpu.ResidentBytes());
    csv += buf;
    std::snprintf(buf, sizeof buf, "# clock_pair_ns=%.3f table_rows=%zu\n", clockPair,
                  tables.empty() ? std::size_t{ 0 } : tables.front().index.rows);
    csv += buf;
    csv += "view,entry,arm,kept_triangles,median_ns,min_ns,psnr_db,triangles,level_counts,decide_median_ns,cpu_ns,lookup_ns,"
           "lookup_raw_ns,table_row\n";
    for (const DrawRow& d : drawRows) {
        std::snprintf(buf, sizeof buf, "%u,-1,%s,%zu,%.3f,%.3f,%.3f,%zu,%zu;%zu;%zu;%zu,%.3f,%.3f,%.3f,%.3f,%lld\n", d.view,
                      d.arm.c_str(), d.kept, d.median, d.minimum, d.psnr, tris.size(), d.levels[0], d.levels[1], d.levels[2],
                      d.levels[3], d.decide, d.cpu, d.lookup, d.lookupRaw, d.tableRow);
        csv += buf;
    }
    if (!WriteText(a.outPrefix + "_draw.csv", csv)) return 1;
    for (std::size_t u = 2; u < armEnd; ++u) {
        if (!WriteRaw(a.outPrefix + "_levels_" + units[u].name + ".bin", chosen[u].data(), chosen[u].size())) return 1;
    }
    std::fprintf(stderr, "%s done: %zu views, %zu rows, renderer %s, adjacent %llu, %.1f s\n", kTag, rowCount,
                 drawRows.size(), renderer.c_str(), static_cast<unsigned long long>(adjacent), seconds);
    return 0;
}

// ---- the run (labels mode) ---------------------------------------------------------------

int RunLabels(const Args& a, std::span<const Triangle> tris) {
    Scene scene;
    std::string err;
    if (!LoadScene(a, tris, scene, err)) {
        std::fprintf(stderr, "%s %s\n", kTag, err.c_str());
        return 2;
    }
    const std::size_t groupCount = scene.groups.desc.size();
    const std::size_t rowCount = scene.rows.size();
    if (groupCount > kMaxGroupCode) {
        std::fprintf(stderr, "%s %zu groups do not fit the 24-bit group code\n", kTag, groupCount);
        return 2;
    }
    Geometry geo;
    BuildGeometry(scene.lib, true, geo);
    const std::vector<float> centres = GroupCentres(scene.groups);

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
    GpuScene gpu;
    gpu.Init(geo, centres);

    const int width = static_cast<int>(a.width);
    const int height = static_cast<int>(a.height);
    const std::size_t pixels = static_cast<std::size_t>(a.width) * a.height;
    std::vector<std::uint8_t> colour0(4 * pixels, 0);
    std::vector<std::uint8_t> colourL(4 * pixels, 0);
    std::vector<std::uint8_t> idRaw(4 * pixels, 0);
    std::vector<std::uint32_t> id0(pixels, 0);
    std::vector<std::uint32_t> idL(pixels, 0);
    const std::vector<std::uint8_t> removedColour(4 * pixels, 0);
    const std::vector<std::uint32_t> removedIds(pixels, 0);
    std::vector<double> sseRow(groupCount * kLabelLevels, 0.0);
    std::vector<float> sse(rowCount * groupCount * kLabelLevels, 0.0f);
    std::vector<std::uint32_t> cover(rowCount * groupCount, 0);
    std::string rowsText;

    for (std::size_t k = 0; k < rowCount; ++k) {
        const std::uint32_t row = scene.rows[k];
        const Camera3D& camera = scene.poses[row].camera;
        std::fill(sseRow.begin(), sseRow.end(), 0.0);
        RenderToBuffer(target.Get(), camera, gpu, colour0, width, height, [&]() { gpu.DrawLevel(0, false); });
        RenderToBuffer(target.Get(), camera, gpu, idRaw, width, height, [&]() { gpu.DrawLevel(0, true); });
        DecodeIds(idRaw, id0);
        CountCover(id0, groupCount, std::span<std::uint32_t>(cover).subspan(k * groupCount, groupCount));
        for (std::size_t level = 1; level < kMeshLevels; ++level) {
            RenderToBuffer(target.Get(), camera, gpu, colourL, width, height, [&]() { gpu.DrawLevel(level, false); });
            RenderToBuffer(target.Get(), camera, gpu, idRaw, width, height, [&]() { gpu.DrawLevel(level, true); });
            DecodeIds(idRaw, idL);
            AccumulateLevelError(colour0, id0, colourL, idL, groupCount, level - 1, sseRow);
        }
        // Level 3 (removed): no render, the removed image is black with no ids (idea 124's rule).
        AccumulateLevelError(colour0, id0, removedColour, removedIds, groupCount, kLabelLevels - 1, sseRow);
        for (std::size_t i = 0; i < sseRow.size(); ++i) sse[k * groupCount * kLabelLevels + i] = static_cast<float>(sseRow[i]);
        rowsText += std::to_string(row) + "\n";
        if (k % 256 == 0) std::fprintf(stderr, "%s labels: view %zu of %zu\n", kTag, k, rowCount);
    }

    if (!WriteRaw(a.outPrefix + "_sse.bin", sse.data(), sse.size() * sizeof(float))) return 1;
    if (!WriteRaw(a.outPrefix + "_cover.bin", cover.data(), cover.size() * sizeof(std::uint32_t))) return 1;
    if (!WriteText(a.outPrefix + "_rows.txt", rowsText)) return 1;
    std::fprintf(stderr, "%s labels: %zu views, %zu groups, 6 renders per view\n", kTag, rowCount, groupCount);
    return 0;
}

// ---- checks --------------------------------------------------------------------------------------------

/// An index text with kDirections Fibonacci directions (unit vectors) and the given rows, groups and edges.
std::string SyntheticIndexText(std::size_t rows, std::size_t groups, float e1, float e2) {
    std::ostringstream out;
    out << "table_index v1\nrows " << rows << "\ngroups " << groups << "\ndirs " << nosp::x159::kDirections << "\n";
    for (std::size_t i = 0; i < nosp::x159::kDirections; ++i) {
        const double z = 1.0 - (2.0 * static_cast<double>(i) + 1.0) / static_cast<double>(nosp::x159::kDirections);
        const double r = std::sqrt(std::max(0.0, 1.0 - z * z));
        const double phi = static_cast<double>(i) * 2.399963229728653;
        out << r * std::cos(phi) << " " << r * std::sin(phi) << " " << z << "\n";
    }
    out << "edges " << e1 << " " << e2 << "\n";
    return out.str();
}

int RunToolSelfCheck() {
    int failures = 0;
    const auto expect = [&failures](bool ok, const char* what) {
        if (ok) return;
        ++failures;
        std::fprintf(stderr, "%s self-check FAILED: %s\n", kTag, what);
    };
    std::string err;

    // Arm parsers.
    RuleSpec rule;
    expect(ParseRuleSpec("distance=0.5:2.5", rule, err) && rule.name == "distance" && rule.t1 == 0.5f && rule.t2 == 2.5f,
           "NAME=T1:T2 parses");
    expect(!ParseRuleSpec("bad=2:1", rule, err), "a T2 below T1 is rejected");
    expect(!ParseRuleSpec("full=0:1", rule, err), "the reserved name full is rejected");
    NamedPath named;
    expect(ParseNamedPath("t=C:/x/table.bin", "--table-arm", named, err) && named.name == "t" &&
               named.path == "C:/x/table.bin",
           "NAME=PATH keeps a drive-letter path");
    expect(!ParseNamedPath("t=", "--table-arm", named, err), "an empty path is rejected");
    expect(!ParseNamedPath("full=x.bin", "--table-arm", named, err), "the reserved name full is rejected for a table arm");

    // Packing: four bytes per word, group g in byte g % 4.
    const std::vector<std::uint8_t> levels{ 1, 2, 3, 0, 2 };
    std::vector<std::uint32_t> words(nosp::x159::WordsForGroups(levels.size()), 0u);
    nosp::x159::PackLevels(levels, words);
    bool packed = words.size() == 2;
    for (std::size_t g = 0; g < levels.size(); ++g) packed = packed && nosp::x159::LevelOfPacked(words, g) == levels[g];
    expect(packed, "the packed levels read back group by group");

    // The index: a valid text parses; a wrong size, wrong edges or a missing header do not.
    nosp::x159::TableIndex idx;
    expect(nosp::x159::ParseIndex(SyntheticIndexText(108, 7, 1.0f, 2.0f), 7, idx, err) && idx.rows == 108 && idx.e1 == 1.0f &&
               idx.e2 == 2.0f,
           "a valid index parses");
    expect(!nosp::x159::ParseIndex(SyntheticIndexText(108, 7, 1.0f, 2.0f), 8, idx, err), "an index for other groups is rejected");
    expect(!nosp::x159::ParseIndex(SyntheticIndexText(107, 7, 1.0f, 2.0f), 7, idx, err), "an index with 107 rows is rejected");
    expect(!nosp::x159::ParseIndex(SyntheticIndexText(108, 7, 2.0f, 1.0f), 7, idx, err), "edges E1 > E2 are rejected");
    expect(!nosp::x159::ParseIndex("rows 108\n", 7, idx, err), "an index without its header is rejected");

    // The lookup: a camera on direction i at distance 1.5 (between the edges 1 and 2) takes row 3 i + 1; nearer than
    // the first edge, band 0; beyond the second, band 2; at the rig centre, row 0.
    const nosp::x159::TableIndex t = [&]() {
        nosp::x159::TableIndex out;
        nosp::x159::ParseIndex(SyntheticIndexText(108, 7, 1.0f, 2.0f), 7, out, err);
        return out;
    }();
    const Point3 rig{ 0.5f, -0.25f, 0.0f };
    bool bandsOk = true;
    for (std::size_t i = 0; i < nosp::x159::kDirections; ++i) {
        const auto& d = t.dirs[i];
        const auto at = [&](float s) { return Point3{ rig.x + d[0] * s, rig.y + d[1] * s, rig.z + d[2] * s }; };
        bandsOk = bandsOk && nosp::x159::LookupRow(t, at(1.5f), rig) == i * 3 + 1;
        bandsOk = bandsOk && nosp::x159::LookupRow(t, at(0.5f), rig) == i * 3;
        bandsOk = bandsOk && nosp::x159::LookupRow(t, at(3.0f), rig) == i * 3 + 2;
    }
    expect(bandsOk, "a camera on direction i takes row 3 i + the band of its distance");
    expect(nosp::x159::LookupRow(t, rig, rig) == 0, "a camera at the rig centre takes row 0");

    // The lookup is the nearest direction: against a brute-force search over 300 deterministic directions.
    bool nearestOk = true;
    std::uint64_t seed = 159u;
    const auto next = [&seed]() {
        seed = seed * 6364136223846793005ull + 1442695040888963407ull;
        return static_cast<float>((seed >> 33) & 0xFFFFFFu) / static_cast<float>(0x1000000u) * 2.0f - 1.0f;
    };
    for (int n = 0; n < 300 && nearestOk; ++n) {
        float vx = next();
        float vy = next();
        float vz = next();
        const float norm = std::sqrt(vx * vx + vy * vy + vz * vz);
        if (norm < 1e-3f) continue;
        const Point3 cam{ rig.x + 1.5f * vx / norm, rig.y + 1.5f * vy / norm, rig.z + 1.5f * vz / norm };
        std::size_t best = 0;
        float bestDot = -2.0f;
        for (std::size_t i = 0; i < nosp::x159::kDirections; ++i) {
            const float dot = (vx * t.dirs[i][0] + vy * t.dirs[i][1] + vz * t.dirs[i][2]) / norm;
            if (dot > bestDot) {
                bestDot = dot;
                best = i;
            }
        }
        nearestOk = nosp::x159::LookupRow(t, cam, rig) / 3 == best;
    }
    expect(nearestOk, "the lookup picks the nearest direction (brute force, 300 directions)");

    // The distance rule (idea 154's): level 0 at or below T1, 1 up to T2, 2 above.
    expect(nosp::x159::RuleLevel(0.5f, 1.0f, 2.0f) == 0 && nosp::x159::RuleLevel(1.5f, 1.0f, 2.0f) == 1 &&
               nosp::x159::RuleLevel(2.5f, 1.0f, 2.0f) == 2,
           "the distance rule's levels");

    if (failures == 0) std::fprintf(stderr, "%s self-check ok\n", kTag);
    return failures == 0 ? 0 : 2;
}

/// The GPU check: a hidden window, a small scene; the select pass against the CPU reference for the distance rule and for
/// every row of a table; the indirect draw of an all-zero row against the whole draw.
int RunGpuCheck() {
    int failures = 0;
    const auto expect = [&failures](bool ok, const std::string& what) {
        if (ok) return;
        ++failures;
        std::fprintf(stderr, "%s gpu-check FAILED: %s\n", kTag, what.c_str());
    };
    constexpr std::uint32_t kGroups = 203; // not a multiple of the work group or of 4
    constexpr int kSide = 128;

    // Groups on a 3D lattice, one triangle each at level 0 and 1, none at level 2 for every third group.
    LevelLibrary lib;
    for (auto& level : lib.levels) level.assign(kGroups, {});
    std::vector<float> centres(kGroups * 4, 0.0f);
    for (std::uint32_t g = 0; g < kGroups; ++g) {
        const float x = static_cast<float>(g % 7) - 3.0f;
        const float y = static_cast<float>((g / 7) % 7) - 3.0f;
        const float z = static_cast<float>(g / 49) - 2.0f;
        const Triangle t{ Vector3{ x, y, z }, Vector3{ x + 0.8f, y, z }, Vector3{ x, y + 0.8f, z + 0.3f } };
        lib.levels[0][g] = { t };
        lib.levels[1][g] = { t };
        if (g % 3 != 0) lib.levels[2][g] = { t };
        centres[4 * g] = x;
        centres[4 * g + 1] = y;
        centres[4 * g + 2] = z;
    }
    Geometry geo;
    BuildGeometry(lib, false, geo);

    RaylibWindow window(kSide, kSide);
    if (!IsWindowReady()) {
        std::fprintf(stderr, "%s cannot open the hidden window\n", kTag);
        return 2;
    }
    OffscreenTarget target(kSide, kSide);
    if (!target.Valid()) {
        std::fprintf(stderr, "%s cannot create the render target\n", kTag);
        return 2;
    }
    GpuScene gpu;
    gpu.Init(geo, centres);
    nosp::x123::GlFinish();

    const Point3 rig{ 0.1f, -0.2f, 0.3f };
    const std::vector<Point3> cams{ Point3{ 9.0f, 7.0f, 11.0f }, Point3{ -4.0f, 2.0f, 6.5f }, Point3{ 1.0f, -8.0f, -3.0f } };
    std::vector<std::uint8_t> got(kGroups, 0);
    std::vector<std::uint32_t> scratch;

    // The distance rule: the select pass on the GPU against the CPU rule (groups within 1e-4 of a threshold are skipped).
    const float t1 = 2.0f;
    const float t2 = 3.5f;
    {
        std::size_t wrong = 0;
        std::size_t skipped = 0;
        for (const Point3& cam : cams) {
            gpu.BindRule(RuleArm{ "rule", t1, t2 });
            gpu.RuleDecide(cam);
            nosp::x123::GlFinish();
            gpu.ReadLevels(got, scratch);
            for (std::uint32_t g = 0; g < kGroups; ++g) {
                const float dx = cam.x - centres[4 * g];
                const float dy = cam.y - centres[4 * g + 1];
                const float dz = cam.z - centres[4 * g + 2];
                const float d = std::sqrt(dx * dx + dy * dy + dz * dz);
                if (std::fabs(d - t1) < 1e-4f || std::fabs(d - t2) < 1e-4f) {
                    ++skipped;
                    continue;
                }
                if (got[g] != nosp::x159::RuleLevel(d, t1, t2)) ++wrong;
            }
        }
        expect(wrong == 0, "the distance rule's levels on the GPU equal the CPU rule (" + std::to_string(skipped) + " skipped)");
    }

    // The table: each row, uploaded once, read by the select pass through its word offset, equals the CPU row.
    constexpr std::size_t kTestRows = 5;
    nosp::x159::TableIndex index;
    index.rows = kTestRows;
    index.groups = kGroups;
    TableArm table;
    table.name = "table";
    table.index = index;
    table.levels.assign(kTestRows * kGroups, 0);
    for (std::size_t r = 0; r < kTestRows; ++r) {
        for (std::size_t g = 0; g < kGroups; ++g) table.levels[r * kGroups + g] = static_cast<std::uint8_t>((r * 7 + g * 3) % 4);
    }
    gpu.Upload(table);
    {
        std::size_t wrong = 0;
        for (std::size_t r = 0; r < kTestRows; ++r) {
            gpu.BindTable(table);
            gpu.SetTableRow(table, static_cast<std::uint32_t>(r));
            gpu.LevelsDecide();
            nosp::x123::GlFinish();
            gpu.ReadLevels(got, scratch);
            for (std::size_t g = 0; g < kGroups; ++g) {
                if (got[g] != table.levels[r * kGroups + g]) ++wrong;
            }
        }
        expect(wrong == 0, "every table row read by the select pass equals its CPU row");
    }

    // The indirect draw: a row of level 0 everywhere gives the whole draw's image; a dropped group changes it.
    TableArm zero;
    zero.name = "zero";
    zero.index = index;
    zero.index.rows = 2;
    zero.levels.assign(2 * kGroups, 0);
    for (std::size_t g = 0; g < kGroups; ++g) zero.levels[kGroups + g] = 3;
    zero.levels[kGroups + 1] = 0;
    gpu.Upload(zero);

    Camera3D camera{};
    camera.position = Vector3{ 9.0f, 7.0f, 11.0f };
    camera.target = Vector3{ 0.0f, 0.0f, 0.0f };
    camera.up = Vector3{ 0.0f, 1.0f, 0.0f };
    camera.fovy = 45.0f;
    camera.projection = CAMERA_PERSPECTIVE;
    std::vector<std::uint8_t> whole(4 * kSide * kSide, 0);
    std::vector<std::uint8_t> wholeB(4 * kSide * kSide, 0);
    std::vector<std::uint8_t> indirect(4 * kSide * kSide, 0);
    RenderToBuffer(target.Get(), camera, gpu, whole, kSide, kSide, [&]() { gpu.DrawWhole(false); });
    RenderToBuffer(target.Get(), camera, gpu, wholeB, kSide, kSide, [&]() { gpu.DrawWhole(true); });
    const bool drewSomething = std::any_of(whole.begin(), whole.end(), [](std::uint8_t v) { return v != 0 && v != 255; });
    expect(drewSomething, "the whole draw shades some pixels");
    expect(Psnr(whole, wholeB) == kPsnrCap, "the two uploads of the full mesh give one image");
    RenderToBuffer(target.Get(), camera, gpu, indirect, kSide, kSide, [&]() {
        gpu.BindTable(zero);
        gpu.SetTableRow(zero, 0);
        gpu.LevelsDecide();
        gpu.DrawIndirect();
    });
    expect(Psnr(indirect, whole) == kPsnrCap, "the indirect draw of a row at level 0 everywhere is the whole draw's image");
    RenderToBuffer(target.Get(), camera, gpu, indirect, kSide, kSide, [&]() {
        gpu.BindTable(zero);
        gpu.SetTableRow(zero, 1);
        gpu.LevelsDecide();
        gpu.DrawIndirect();
    });
    expect(Psnr(indirect, whole) < kPsnrCap, "a row that drops groups changes the image");

    if (failures == 0) std::fprintf(stderr, "%s gpu-check ok\n", kTag);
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
        if (args.gpuCheck) return RunGpuCheck();
        nosp::render::MeshLoadResult mesh;
        if (!LoadMesh(args.meshPath, mesh)) return 2;
        const std::span<const Triangle> tris{ mesh.mesh.triangles };
        return args.mode == "labels" ? RunLabels(args, tris) : RunDraw(args, tris);
    } catch (const std::exception& e) {
        std::fprintf(stderr, "%s %s\n", kTag, e.what());
        return 2;
    }
}
