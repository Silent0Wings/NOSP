// nosp_x102_node_lod - idea 102 (a level of detail per tree node from the camera position). Two modes.
// Plan: .ignore/implementation/plan_occlusion_node_lod.md, sections 3 and 4. Idea 92's tool, copied and modified.
// Geometry (groups): idea 79's topology and groups, compiled by path, never copied. Tree: idea 100's tree, written by
// the Python worker as a text file (--tree). Levels 1 and 2 are made here by x102_decimate.cpp (vertex clustering).
//
//   nosp_x102_node_lod --self-check
//   nosp_x102_node_lod [--mode draw] [--mesh OBJ] --tree FILE --max-group N --poses CSV --view-rows FILE --out PREFIX
//                      [--width W] [--height H] --fovy F --warmup W --repeats R --draws N --order-seed S
//                      [--arm NAME=levels:PATH]... [--no-discrete] [--allow-battery]
//   nosp_x102_node_lod --mode labels [--mesh OBJ] --tree FILE --max-group N --poses CSV --view-rows FILE --out PREFIX
//                      [--width W] [--height H] --fovy F [--psnr-floor D]
//
// Tree file: one line per node, in index order, "# ..." lines and blank lines ignored. Each line is
//   PARENT GROUP,GROUP,...
// PARENT is -1 for the root (node 0 only), otherwise an earlier node's index. The list is every idea 79 group under the
// node (its whole subtree). The root must list every group. A node with level L > 0 covers all of its groups at level L;
// the shallowest covering node on a group's path decides, and a group no node covers is drawn at level 0.
//
// Levels: 0 = full (all triangles of the group), 1 = about 50 % of the group's triangles, 2 = about 20 %.
// Level files (--arm NAME=levels:PATH) are raw uint8, rows x nodes, row-major: row k is the k-th row of --view-rows, one
// byte per tree node (values 0..2). Each arm is drawn as one mesh per view.
//
// Draw mode writes PREFIX_draw.csv (columns view,entry,arm,kept_triangles,median_ns,min_ns,psnr_db), PREFIX_upload.csv
// (columns entry,arm,kept_triangles,upload_ns), PREFIX_cpu.csv (columns view,arm,cpu_ns). entry is always -1: idea 102 has
// no bucket. median_ns and min_ns are PER DRAW: the query time of the N = --draws consecutive DrawMesh calls, divided by N.
// psnr_db is the image of the arm against the full mesh of the same view (999 when identical). The arms are full and
// full_b (two separate uploads of the full mesh: the A/A control), then each --arm. Round order: idea 80's rule, one
// std::mt19937 stream seeded by --order-seed, redrawn until no two draws of one mesh are adjacent, including across rounds.
//
// Labels mode (plan section 3, "Labels"): for each row of --view-rows, the full mesh is rendered, then from the root the
// tree is walked depth first. At each node the coarsest level (2, then 1) that keeps the image at --psnr-floor dB against
// the full render is kept; otherwise the node is descended. Accepted levels are applied to the whole image, so the final
// image always meets the floor. Writes PREFIX_labels.bin (uint8, views x nodes, row-major: the effective level of each
// node, that is its own level or its nearest covering ancestor's), PREFIX_rows.txt (the rows in order) and
// PREFIX_labels.csv (columns view,row,psnr_db,covered_nodes,renders). Labels mode is not timed and needs no AC check.
//
// Exit codes: 0 ok, 1 write failure, 2 usage or input error, 3 not on AC power without --allow-battery.
//
// --no-discrete only records the request in the header. The discrete-GPU exports are compiled in (NOSP_X102_DISCRETE_EXPORTS,
// set by CMake), and the driver reads them when the exe starts, so this binary cannot drop them at run time. The renderer
// line of the header is the record of which GPU drew.

#include "x79_contract.hpp"

#include "x102_decimate.hpp"
#include "x102_gl_timer.hpp"

#include "PowerStatus.hpp"
#include "nosp/camera/OrbitRig.hpp"
#include "nosp/render/MeshAsset.hpp"
#include "nosp/spatial/DatasetProvenance.hpp"

#include "raylib.h"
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

// Hybrid-graphics hints. NvOptimusEnablement and AmdPowerXpressRequestHighPerformance are read by the NVIDIA and AMD
// drivers when the exe starts (the same exports as NeuralIndexDemo's NOSP_PREFER_DISCRETE_GPU build). They are compiled in
// only when CMake sets NOSP_X102_DISCRETE_EXPORTS to 1, which is the default.
#if !defined(NOSP_X102_DISCRETE_EXPORTS)
#define NOSP_X102_DISCRETE_EXPORTS 0
#endif
#if NOSP_X102_DISCRETE_EXPORTS && defined(_WIN32)
extern "C" {
__declspec(dllexport) unsigned long NvOptimusEnablement = 1;
__declspec(dllexport) int AmdPowerXpressRequestHighPerformance = 1;
}
constexpr int kDiscreteExportsCompiled = 1;
#else
constexpr int kDiscreteExportsCompiled = 0;
#endif

namespace {

constexpr const char* kTag = "[x102_node_lod]";
constexpr int kNoUnit = -3;          // no draw was timed before this round
constexpr int kMaxOrderDraws = 10000;
constexpr std::uint32_t kMaxSide = 8192;
constexpr std::size_t kLevels = 3;   // level 0 (full), 1 (about 50 %), 2 (about 20 %)
constexpr std::uint8_t kMaxLevel = 2;
constexpr std::array<double, kLevels> kLevelFraction{ 1.0, 0.5, 0.2 };
constexpr double kPsnrCap = 999.0;   // reported for identical images
constexpr float kAmbient = 0.25f;    // the fixed directional light, baked into the vertex colours

// ---- arguments -----------------------------------------------------------------------------------------

struct ArmArg {
    std::string name;
    std::string levelsPath;
    std::vector<std::uint8_t> levels; ///< rows x nodes, row-major, values 0..2
};

struct Args {
    bool selfCheck = false;
    bool noDiscrete = false;
    bool allowBattery = false;
    std::set<std::string> given; ///< every value flag that appeared, for the required-argument checks
    std::string mode = "draw";   ///< draw | labels
    std::string meshPath;
    std::string treePath;
    std::uint32_t maxGroup = 0;
    std::string posesPath;
    std::string viewRowsPath;
    std::string outPrefix;
    std::uint32_t width = 1024;
    std::uint32_t height = 1024;
    float fovy = 0.0f;
    std::uint32_t warmup = 0;
    std::uint32_t repeats = 0;
    std::uint32_t draws = 0; ///< N draws of the arm's mesh inside one timer query (required, >= 1)
    std::uint32_t orderSeed = 0;
    float psnrFloor = 40.0f; ///< labels: the image must stay at or above this many dB against the full render
    std::vector<std::string> armSpecs;
};

void Usage() {
    std::fprintf(stderr,
                 "usage: nosp_x102_node_lod --self-check\n"
                 "       nosp_x102_node_lod [--mode draw] [--mesh OBJ] --tree FILE --max-group N --poses CSV\n"
                 "                        --view-rows FILE --out PREFIX [--width W] [--height H] --fovy F\n"
                 "                        --warmup W --repeats R --draws N --order-seed S\n"
                 "                        [--arm NAME=levels:PATH]... [--no-discrete] [--allow-battery]\n"
                 "       nosp_x102_node_lod --mode labels [--mesh OBJ] --tree FILE --max-group N --poses CSV\n"
                 "                        --view-rows FILE --out PREFIX [--width W] [--height H] --fovy F [--psnr-floor D]\n"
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

bool ParseI32(const std::string& s, std::int32_t& out) {
    if (s.empty()) return false;
    char* end = nullptr;
    const long long v = std::strtoll(s.c_str(), &end, 10);
    if (end == s.c_str() || *end != '\0') return false;
    if (v < std::numeric_limits<std::int32_t>::min() || v > std::numeric_limits<std::int32_t>::max()) return false;
    out = static_cast<std::int32_t>(v);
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

bool SetArg(const std::string& flag, const std::string& v, Args& a) {
    if (flag == "--mode") { a.mode = v; return true; }
    if (flag == "--mesh") { a.meshPath = v; return true; }
    if (flag == "--tree") { a.treePath = v; return true; }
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
    if (flag == "--psnr-floor") {
        float f = 0.0f;
        if (!ParseFloat(v, f) || f < 0.0f) return Bad(flag, "a finite value >= 0");
        a.psnrFloor = f;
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
        "--mode", "--mesh", "--tree", "--max-group", "--poses", "--view-rows", "--out", "--width", "--height", "--fovy",
        "--warmup", "--repeats", "--draws", "--order-seed", "--arm", "--psnr-floor"};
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
    if (a.mode != "draw" && a.mode != "labels") {
        std::fprintf(stderr, "%s --mode needs draw or labels\n", kTag);
        return false;
    }
    bool ok = true;
    for (const char* f : { "--tree", "--max-group", "--poses", "--view-rows", "--out", "--fovy" }) {
        ok = Need(a, f) && ok;
    }
    if (a.mode == "draw") {
        for (const char* f : { "--warmup", "--repeats", "--draws", "--order-seed" }) {
            ok = Need(a, f) && ok;
        }
        if (a.given.count("--psnr-floor") != 0) {
            std::fprintf(stderr, "%s --psnr-floor is for --mode labels only\n", kTag);
            ok = false;
        }
    } else {
        if (!a.armSpecs.empty()) {
            std::fprintf(stderr, "%s --arm is for --mode draw only\n", kTag);
            ok = false;
        }
        for (const char* f : { "--warmup", "--repeats", "--draws", "--order-seed" }) {
            if (a.given.count(f) != 0) {
                std::fprintf(stderr, "%s %s is for --mode draw only\n", kTag, f);
                ok = false;
            }
        }
    }
    return ok;
}

// NAME=levels:PATH. NAME is [A-Za-z0-9_.-]+ and not one of the two reserved arms (full, full_b).
bool NameIsValid(const std::string& name) {
    return !name.empty() && name != "full" && name != "full_b" &&
           std::all_of(name.begin(), name.end(), [](char c) {
               return (c >= 'a' && c <= 'z') || (c >= 'A' && c <= 'Z') || (c >= '0' && c <= '9') || c == '_' ||
                      c == '-' || c == '.';
           });
}

bool ParseArmArg(const std::string& text, ArmArg& spec, std::string& err) {
    const std::size_t eq = text.find('=');
    if (eq == std::string::npos || !NameIsValid(text.substr(0, eq))) {
        err = "--arm needs NAME=levels:PATH (NAME: [A-Za-z0-9_.-]+, not full or full_b): " + text;
        return false;
    }
    spec = ArmArg{};
    spec.name = text.substr(0, eq);
    const std::string kind = text.substr(eq + 1);
    const std::string prefix = "levels:";
    if (kind.rfind(prefix, 0) != 0) {
        err = "--arm " + spec.name + ": unknown kind (use levels:PATH)";
        return false;
    }
    spec.levelsPath = kind.substr(prefix.size());
    if (spec.levelsPath.empty()) {
        err = "--arm " + spec.name + " levels needs a path";
        return false;
    }
    return true;
}

// A level file is one byte per row x node, each 0 .. kMaxLevel.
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

bool ReadLevelFile(const std::string& path, std::size_t expected, std::vector<std::uint8_t>& out, std::string& err) {
    std::string bytes;
    if (!ReadWholeFile(path, bytes, err)) return false;
    std::string why;
    if (!ParseLevelBytes(bytes, expected, out, why)) {
        err = "levels " + path + ": " + why;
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

bool WriteRaw(const std::string& path, const void* data, std::size_t size) {
    std::FILE* f = std::fopen(path.c_str(), "wb");
    if (f == nullptr) {
        std::fprintf(stderr, "%s cannot write %s\n", kTag, path.c_str());
        return false;
    }
    const bool wrote = std::fwrite(data, 1, size, f) == size;
    const bool closed = std::fclose(f) == 0;
    if (!(wrote && closed)) {
        std::fprintf(stderr, "%s failed writing %s\n", kTag, path.c_str());
        return false;
    }
    return true;
}

bool WriteText(const std::string& path, const std::string& text) { return WriteRaw(path, text.data(), text.size()); }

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

// ---- tree and levels (CPU only) ------------------------------------------------------------------------

/// The tree of --tree: node i has parent[i] (-1 for the root) and the groups of its subtree. children[i] is ascending.
struct LodTree {
    std::vector<std::int32_t> parent;
    std::vector<std::vector<std::uint32_t>> groups;
    std::vector<std::vector<std::uint32_t>> children;
    [[nodiscard]] std::size_t NodeCount() const noexcept { return parent.size(); }
};

bool ParseTreeText(const std::string& text, std::size_t groupCount, LodTree& tree, std::string& err) {
    tree = LodTree{};
    for (const std::string& raw : Split(text, '\n')) {
        const std::string line = Trim(raw);
        if (line.empty() || line[0] == '#') continue;
        const std::size_t sep = line.find_first_of(" \t");
        if (sep == std::string::npos) {
            err = "tree line needs a parent and a group list: " + line;
            return false;
        }
        std::int32_t parent = 0;
        if (!ParseI32(line.substr(0, sep), parent)) {
            err = "bad parent in tree line: " + line;
            return false;
        }
        const auto index = static_cast<std::int32_t>(tree.parent.size());
        const bool parentOk = index == 0 ? parent == -1 : (parent >= 0 && parent < index);
        if (!parentOk) {
            err = "tree node " + std::to_string(index) + " has parent " + std::to_string(parent) +
                  " (the root is node 0 with -1; other parents are earlier nodes)";
            return false;
        }
        std::vector<std::uint32_t> groups;
        for (const std::string& part : Split(Trim(line.substr(sep)), ',')) {
            std::uint32_t g = 0;
            if (!ParseU32(Trim(part), g) || g >= groupCount) {
                err = "bad group in tree line: " + line;
                return false;
            }
            groups.push_back(g);
        }
        tree.parent.push_back(parent);
        tree.groups.push_back(std::move(groups));
    }
    if (tree.parent.empty()) {
        err = "tree has no nodes";
        return false;
    }
    std::vector<bool> covered(groupCount, false);
    for (const std::uint32_t g : tree.groups[0]) covered[g] = true;
    for (std::size_t g = 0; g < groupCount; ++g) {
        if (!covered[g]) {
            err = "the root does not list group " + std::to_string(g);
            return false;
        }
    }
    tree.children.assign(tree.parent.size(), {});
    for (std::size_t n = 1; n < tree.parent.size(); ++n) {
        tree.children[static_cast<std::size_t>(tree.parent[n])].push_back(static_cast<std::uint32_t>(n));
    }
    return true;
}

bool ReadTreeFile(const std::string& path, std::size_t groupCount, LodTree& tree, std::string& err) {
    std::string text;
    if (!ReadWholeFile(path, text, err)) return false;
    std::string why;
    if (!ParseTreeText(text, groupCount, tree, why)) {
        err = "tree " + path + ": " + why;
        return false;
    }
    return true;
}

/// groupLevel[g] = the level of the shallowest node whose level is above 0 and that lists g; 0 when none does. Nodes come
/// in index order with parents first, so the first covering node met is the shallowest. Writes groupLevel only.
void ResolveGroupLevels(const LodTree& tree, std::span<const std::uint8_t> nodeLevel, std::span<std::uint8_t> groupLevel) noexcept {
    std::fill(groupLevel.begin(), groupLevel.end(), std::uint8_t{ 0 });
    for (std::size_t n = 0; n < tree.NodeCount(); ++n) {
        const std::uint8_t level = nodeLevel[n];
        if (level == 0) continue;
        for (const std::uint32_t g : tree.groups[n]) {
            if (groupLevel[g] == 0) groupLevel[g] = level;
        }
    }
}

/// effective[n] = nodeLevel[n] when above 0, else the effective level of the parent (0 for the root). Writes effective only.
void EffectiveNodeLevels(const LodTree& tree, std::span<const std::uint8_t> nodeLevel, std::span<std::uint8_t> effective) noexcept {
    for (std::size_t n = 0; n < tree.NodeCount(); ++n) {
        if (nodeLevel[n] != 0) {
            effective[n] = nodeLevel[n];
        } else {
            effective[n] = tree.parent[n] >= 0 ? effective[static_cast<std::size_t>(tree.parent[n])] : std::uint8_t{ 0 };
        }
    }
}

/// Every group at every level: lib.levels[L][g] are the triangles of group g drawn at level L. Level 0 is the group as
/// idea 79 made it; levels 1 and 2 come from DecimateGroup with about kLevelFraction[L] of its triangles.
struct LevelLibrary {
    std::array<std::vector<std::vector<Triangle>>, kLevels> levels;
};

void BuildLevelLibrary(std::span<const Triangle> tris, const Groups& groups, LevelLibrary& lib) {
    const std::size_t groupCount = groups.desc.size();
    std::vector<std::vector<Triangle>> full(groupCount);
    for (std::size_t t = 0; t < tris.size(); ++t) full[groups.groupOf[t]].push_back(tris[t]);
    lib.levels[0] = full;
    for (std::size_t level = 1; level < kLevels; ++level) {
        lib.levels[level].assign(groupCount, {});
        for (std::size_t g = 0; g < groupCount; ++g) {
            const auto target = static_cast<std::size_t>(
                std::llround(kLevelFraction[level] * static_cast<double>(full[g].size())));
            nosp::x102::DecimateGroup(full[g], std::max<std::size_t>(target, 1), lib.levels[level][g]);
        }
    }
}

/// A raylib mesh with room for \p triangles, CPU memory only. Its arrays belong to the mesh until UnloadMesh (or the
/// upload, which frees the CPU copy).
Mesh AllocMesh(std::size_t triangles) {
    const std::size_t vertexCount = triangles * 3;
    Mesh m{};
    m.triangleCount = static_cast<int>(triangles);
    m.vertexCount = static_cast<int>(vertexCount);
    m.vertices = static_cast<float*>(MemAlloc(static_cast<unsigned>(vertexCount * 3 * sizeof(float))));
    m.normals = static_cast<float*>(MemAlloc(static_cast<unsigned>(vertexCount * 3 * sizeof(float))));
    m.colors = static_cast<unsigned char*>(MemAlloc(static_cast<unsigned>(vertexCount * 4)));
    return m;
}

/// Non-indexed triangles with face normals and a baked light: a fixed directional light, two-sided, so geometry changes
/// show in the image. The default raylib material is unlit, and colour is the only shading.
void FillTriangles(Mesh& m, std::size_t& v, std::span<const Triangle> tris) noexcept {
    const Vector3 light = Vector3Normalize(Vector3{ 0.4f, 0.7f, 0.6f });
    for (const Triangle& t : tris) {
        const Vector3 p[3] = { t.v0, t.v1, t.v2 };
        const Vector3 n = Vector3Normalize(Vector3CrossProduct(Vector3Subtract(p[1], p[0]), Vector3Subtract(p[2], p[0])));
        const float lit = std::fabs(Vector3DotProduct(n, light));
        const float shade = std::clamp(kAmbient + (1.0f - kAmbient) * lit, 0.0f, 1.0f);
        const auto c = static_cast<unsigned char>(shade * 255.0f + 0.5f);
        for (int k = 0; k < 3; ++k, ++v) {
            m.vertices[3 * v + 0] = p[k].x;
            m.vertices[3 * v + 1] = p[k].y;
            m.vertices[3 * v + 2] = p[k].z;
            m.normals[3 * v + 0] = n.x;
            m.normals[3 * v + 1] = n.y;
            m.normals[3 * v + 2] = n.z;
            m.colors[4 * v + 0] = c;
            m.colors[4 * v + 1] = c;
            m.colors[4 * v + 2] = c;
            m.colors[4 * v + 3] = 255;
        }
    }
}

/// All groups at the levels in \p groupLevel, as one mesh.
Mesh BuildMeshFromLevels(const LevelLibrary& lib, std::span<const std::uint8_t> groupLevel) {
    std::size_t triangles = 0;
    for (std::size_t g = 0; g < groupLevel.size(); ++g) triangles += lib.levels[groupLevel[g]][g].size();
    if (triangles == 0) throw std::runtime_error("a level mesh has no triangles");
    Mesh m = AllocMesh(triangles);
    std::size_t v = 0;
    for (std::size_t g = 0; g < groupLevel.size(); ++g) FillTriangles(m, v, lib.levels[groupLevel[g]][g]);
    return m;
}

/// One group at one level, as its own mesh (labels mode).
Mesh BuildGroupMesh(const LevelLibrary& lib, std::size_t group, std::uint8_t level) {
    const std::vector<Triangle>& tris = lib.levels[level][group];
    Mesh m = AllocMesh(tris.size());
    std::size_t v = 0;
    FillTriangles(m, v, tris);
    return m;
}

// ---- raylib and GL owners (created after the plan, destroyed before CloseWindow) -----------------------

/// Hidden window with a current GL context. Its destructor is the last resource released.
class RaylibWindow {
public:
    RaylibWindow(int width, int height) {
        SetConfigFlags(FLAG_WINDOW_HIDDEN);
        InitWindow(width, height, "nosp_x102_node_lod");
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

/// The GPU copy of one mesh (strict RAII: UnloadMesh while the window is alive).
class GpuMesh {
public:
    GpuMesh() = default;
    ~GpuMesh() { Release(); }
    GpuMesh(const GpuMesh&) = delete;
    GpuMesh& operator=(const GpuMesh&) = delete;

    /// Takes ownership of an uploaded mesh.
    void Set(const Mesh& uploaded) {
        Release();
        mesh_ = uploaded;
        loaded_ = true;
    }
    [[nodiscard]] bool Loaded() const noexcept { return loaded_; }
    [[nodiscard]] const Mesh& Get() const noexcept { return mesh_; }

private:
    void Release() noexcept {
        if (loaded_ && IsWindowReady()) UnloadMesh(mesh_);
        loaded_ = false;
    }
    Mesh mesh_{};
    bool loaded_ = false;
};

/// A CPU image read back from the GPU (strict RAII: UnloadImage). Default-constructed empty.
class ImageOwner {
public:
    ImageOwner() = default;
    ~ImageOwner() { Release(); }
    ImageOwner(const ImageOwner&) = delete;
    ImageOwner& operator=(const ImageOwner&) = delete;

    void Set(const Image& img) {
        Release();
        img_ = img;
        loaded_ = true;
    }
    [[nodiscard]] bool Loaded() const noexcept { return loaded_; }
    [[nodiscard]] const Image& Get() const noexcept { return img_; }

private:
    void Release() noexcept {
        if (loaded_) UnloadImage(img_);
        loaded_ = false;
    }
    Image img_{};
    bool loaded_ = false;
};

// ---- image metric (CPU) --------------------------------------------------------------------------------

/// PSNR over the RGB channels of two RGBA8 images of one size, in dB, capped at kPsnrCap (identical images give the cap).
double Psnr(const Image& a, const Image& b) {
    const auto rgba = static_cast<int>(PIXELFORMAT_UNCOMPRESSED_R8G8B8A8);
    if (a.width != b.width || a.height != b.height || a.format != rgba || b.format != rgba || a.data == nullptr ||
        b.data == nullptr) {
        throw std::runtime_error("PSNR needs two RGBA8 images of one size");
    }
    const auto* pa = static_cast<const std::uint8_t*>(a.data);
    const auto* pb = static_cast<const std::uint8_t*>(b.data);
    const std::size_t pixels = static_cast<std::size_t>(a.width) * static_cast<std::size_t>(a.height);
    std::uint64_t sse = 0;
    for (std::size_t i = 0; i < pixels; ++i) {
        for (std::size_t c = 0; c < 3; ++c) {
            const int d = static_cast<int>(pa[4 * i + c]) - static_cast<int>(pb[4 * i + c]);
            sse += static_cast<std::uint64_t>(d * d);
        }
    }
    if (sse == 0) return kPsnrCap;
    const double mse = static_cast<double>(sse) / static_cast<double>(pixels * 3);
    return std::min(10.0 * std::log10(255.0 * 255.0 / mse), kPsnrCap);
}

// ---- timed draw helpers --------------------------------------------------------------------------------

/// Fills \p order with 0..n-1 in a random order (Fisher-Yates). No allocation.
void ShuffleIndices(std::mt19937& rng, std::span<std::size_t> order) {
    std::iota(order.begin(), order.end(), std::size_t{ 0 });
    for (std::size_t i = order.size(); i > 1; --i) std::swap(order[i - 1], order[rng() % i]);
}

/// One round's draw order into \p order: a shuffle, redrawn until no two draws of one mesh are adjacent, counting the draw
/// timed last before the round. \p keys holds each draw's mesh; \p previous is that last mesh, or kNoUnit when there is none.
void DrawOrder(std::mt19937& rng, std::span<const int> keys, int previous, std::span<std::size_t> order) {
    const std::size_t n = keys.size();
    if (order.size() != n) throw std::runtime_error("draw order buffer has the wrong size");
    for (int attempt = 0; attempt < kMaxOrderDraws; ++attempt) {
        ShuffleIndices(rng, order);
        bool ok = keys[order[0]] != previous;
        for (std::size_t k = 1; ok && k < n; ++k) ok = keys[order[k]] != keys[order[k - 1]];
        if (ok) return;
    }
    throw std::runtime_error("no draw order keeps the draws of one mesh apart");
}

/// \p draws consecutive DrawMesh calls of \p mesh (default material, identity transform) inside ONE timer query, into the
/// offscreen target. The batch is flushed before the query begins and after the last draw, so the query brackets the
/// draws alone; the clear is before it.
/// Returns the CPU time spent submitting the draws (steady_clock from the query's begin to its end), reported only: when
/// it is close to the GPU query time, the GPU was waiting on submission and the query measures the CPU (audit S1).
std::uint64_t DrawUnit(RenderTexture2D target, const Camera3D& camera, const Mesh& mesh, const Material& material,
                       nosp::x102::GpuDrawTimer& timer, std::size_t slot, std::uint32_t draws) {
    BeginTextureMode(target);
    ClearBackground(BLACK);
    BeginMode3D(camera);
    rlDrawRenderBatchActive();
    const auto c0 = std::chrono::steady_clock::now();
    timer.Begin(slot);
    for (std::uint32_t d = 0; d < draws; ++d) DrawMesh(mesh, material, MatrixIdentity());
    rlDrawRenderBatchActive();
    timer.End();
    const auto c1 = std::chrono::steady_clock::now();
    EndMode3D();
    EndTextureMode();
    return static_cast<std::uint64_t>(std::chrono::duration_cast<std::chrono::nanoseconds>(c1 - c0).count());
}

/// Renders with \p draw (untimed) into the target and reads the colour buffer back into \p out.
template <class Draw>
void RenderImage(RenderTexture2D target, const Camera3D& camera, ImageOwner& out, Draw&& draw) {
    BeginTextureMode(target);
    ClearBackground(BLACK);
    BeginMode3D(camera);
    draw();
    rlDrawRenderBatchActive();
    EndMode3D();
    EndTextureMode();
    const Image img = LoadImageFromTexture(target.texture);
    if (img.data == nullptr) throw std::runtime_error("cannot read the render target");
    out.Set(img);
}

/// Uploads \p m (the CPU copy is freed by the upload) and times the upload (UploadMesh plus glFinish, the CPU fill excluded).
std::uint64_t UploadTimed(Mesh& m, GpuMesh& gpu) {
    nosp::x102::GlFinish();
    const auto t0 = std::chrono::steady_clock::now();
    UploadMesh(&m, false);
    nosp::x102::GlFinish();
    const auto t1 = std::chrono::steady_clock::now();
    gpu.Set(m);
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
    double median = 0.0;    ///< ns per draw
    double minimum = 0.0;   ///< ns per draw
    double cpuMedian = 0.0; ///< CPU submission ns per draw (steady_clock around the query), reported only
    double psnr = 0.0;      ///< dB against the full mesh of the same view
};

struct UploadRow {
    std::int32_t entry = -1;
    std::string arm;
    std::size_t kept = 0;
    std::uint64_t uploadNs = 0;
};

// ---- the scene (CPU only) ------------------------------------------------------------------------------

struct Scene {
    Topology topo;
    Groups groups;
    LevelLibrary lib;
    LodTree tree;
    std::vector<nosp::camera::OrbitPose> poses;
    std::vector<std::uint32_t> rows;
};

bool LoadScene(const Args& a, std::span<const Triangle> tris, Scene& s, std::string& err) {
    s.topo = AnalyseTopology(tris);
    s.groups = BuildGroups(tris, s.topo, a.maxGroup);
    BuildLevelLibrary(tris, s.groups, s.lib);
    if (!ReadTreeFile(a.treePath, s.groups.desc.size(), s.tree, err)) return false;
    if (!nosp::spatial::ReadPosesCsv(a.posesPath, s.poses, err) || s.poses.empty()) {
        err = "cannot read poses " + a.posesPath + ": " + err;
        return false;
    }
    if (!ReadViewRows(a.viewRowsPath, s.poses.size(), s.rows, err)) return false;
    // The draw camera is the pose's own camera (as idea 79's PrepareViews); --fovy must name the same field of view.
    for (const std::uint32_t row : s.rows) {
        if (std::fabs(s.poses[row].camera.fovy - a.fovy) > 1.0e-3f * a.fovy) {
            err = "--fovy " + std::to_string(a.fovy) + " differs from the pose " + std::to_string(row) + " camera fovy " +
                  std::to_string(s.poses[row].camera.fovy);
            return false;
        }
    }
    return true;
}

// ---- the run (draw mode) -------------------------------------------------------------------------------

int RunDraw(const Args& a, std::span<const Triangle> tris) {
    Scene scene;
    std::string err;
    if (!LoadScene(a, tris, scene, err)) {
        std::fprintf(stderr, "%s %s\n", kTag, err.c_str());
        return 2;
    }
    const std::size_t groupCount = scene.groups.desc.size();
    const std::size_t nodeCount = scene.tree.NodeCount();
    const std::size_t rowCount = scene.rows.size();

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
        if (!ReadLevelFile(spec.levelsPath, rowCount * nodeCount, spec.levels, err)) {
            std::fprintf(stderr, "%s %s\n", kTag, err.c_str());
            return 2;
        }
        arms.push_back(std::move(spec));
    }
    // Two full arms plus one unit per user arm is the most meshes a view can draw.
    const std::size_t maxUnits = 2 + arms.size();
    std::fprintf(stderr, "%s %zu triangles, %zu groups, %zu tree nodes, %zu arms, %zu views, %zu meshes per view at most\n",
                 kTag, tris.size(), groupCount, nodeCount, arms.size(), rowCount, maxUnits);

    // Power: a laptop on battery throttles about 3x, so the timing refuses to run unless --allow-battery.
    const int powerStart = nosp::tools::AcLineStatus();
    if (powerStart != 1 && !a.allowBattery) {
        std::fprintf(stderr, "%s power: %s -- refusing to time (about 3x throttling); plug in or pass --allow-battery\n",
                     kTag, powerStart == 0 ? "on battery" : "unknown");
        return 3;
    }
    if (a.noDiscrete && kDiscreteExportsCompiled != 0) {
        std::fprintf(stderr, "%s note: --no-discrete only records the request; this exe still exports the discrete-GPU "
                             "hints (build with NOSP_X102_DISCRETE_EXPORTS=OFF for a binary without them)\n", kTag);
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
    nosp::x102::GpuDrawTimer timer;
    if (!timer.Init(maxUnits, err)) {
        std::fprintf(stderr, "%s %s\n", kTag, err.c_str());
        return 2;
    }
    const std::string renderer = nosp::x102::GlString(nosp::x102::kGlRenderer);
    const std::string vendor = nosp::x102::GlString(nosp::x102::kGlVendor);
    std::fprintf(stderr, "%s renderer: %s\n", kTag, renderer.c_str());

    const Material material = LoadMaterialDefault(); // raylib's default shader: owned by raylib, not unloaded here

    // Scratch, sized once: the per-view loop only clears and refills these.
    std::vector<std::uint8_t> armGroupLevel(arms.size() * groupCount, 0);
    std::vector<std::uint8_t> unitLevel(maxUnits * groupCount, 0);
    std::vector<std::size_t> armUnit(arms.size(), 0);
    std::vector<std::size_t> unitKept(maxUnits, 0);
    std::vector<std::string> unitName(maxUnits);
    std::vector<std::size_t> uploadOrder(maxUnits, 0);
    std::vector<std::size_t> roundOrder(maxUnits, 0);
    std::vector<int> keys(maxUnits, 0);
    std::vector<std::vector<std::uint64_t>> samples(maxUnits);
    std::vector<std::vector<std::uint64_t>> cpuSamples(maxUnits);
    std::vector<std::uint64_t> cpuRound(maxUnits, 0);
    std::vector<GpuMesh> gpu(maxUnits);
    std::vector<ImageOwner> images(maxUnits);
    std::vector<DrawRow> drawRows;
    std::vector<UploadRow> uploadRows;
    drawRows.reserve(rowCount * (arms.size() + 2));
    uploadRows.reserve(maxUnits);

    std::mt19937 orderRng(a.orderSeed);
    std::mt19937 uploadRng(a.orderSeed ^ 0x9E3779B9u); // the per-view upload order, apart from the draw order
    std::uint64_t adjacent = 0;
    const auto clock0 = std::chrono::steady_clock::now();

    for (std::size_t k = 0; k < rowCount; ++k) {
        const std::uint32_t row = scene.rows[k];
        const Camera3D& camera = scene.poses[row].camera;

        // Group levels per arm for this view, from the arm's node levels.
        for (std::size_t ai = 0; ai < arms.size(); ++ai) {
            const std::span<const std::uint8_t> nodeLevel(arms[ai].levels.data() + k * nodeCount, nodeCount);
            ResolveGroupLevels(scene.tree, nodeLevel,
                               std::span<std::uint8_t>(armGroupLevel).subspan(ai * groupCount, groupCount));
        }

        // Units: the distinct meshes this view draws. Units 0 and 1 are the full mesh (the A/A pair); an arm whose group
        // levels are all 0 draws unit 0, and arms with equal group levels share one unit.
        std::fill(unitLevel.begin(), unitLevel.begin() + static_cast<std::ptrdiff_t>(2 * groupCount), std::uint8_t{ 0 });
        std::size_t unitCount = 2;
        for (std::size_t ai = 0; ai < arms.size(); ++ai) {
            const std::span<const std::uint8_t> gl = std::span<const std::uint8_t>(armGroupLevel).subspan(ai * groupCount, groupCount);
            if (std::all_of(gl.begin(), gl.end(), [](std::uint8_t v) { return v == 0; })) {
                armUnit[ai] = 0;
                continue;
            }
            std::size_t u = 2;
            while (u < unitCount && !std::equal(gl.begin(), gl.end(), unitLevel.begin() + static_cast<std::ptrdiff_t>(u * groupCount))) {
                ++u;
            }
            if (u == unitCount) {
                std::copy(gl.begin(), gl.end(), unitLevel.begin() + static_cast<std::ptrdiff_t>(u * groupCount));
                ++unitCount;
            }
            armUnit[ai] = u;
        }
        unitName[0] = "full";
        unitName[1] = "full_b";
        for (std::size_t u = 2; u < unitCount; ++u) unitName[u].clear();
        for (std::size_t ai = 0; ai < arms.size(); ++ai) {
            if (unitName[armUnit[ai]].empty()) unitName[armUnit[ai]] = arms[ai].name;
        }

        // Fresh uploads per view (the first full run's A/A control read about 0.3 % apart on 9 meshes with each mesh
        // uploaded once): every mesh this view draws is built and uploaded again, in an order shuffled from the upload
        // stream. The upload report keeps the first view.
        ShuffleIndices(uploadRng, std::span<std::size_t>(uploadOrder).first(unitCount));
        for (std::size_t j = 0; j < unitCount; ++j) {
            const std::size_t u = uploadOrder[j];
            Mesh m = BuildMeshFromLevels(scene.lib, std::span<const std::uint8_t>(unitLevel).subspan(u * groupCount, groupCount));
            unitKept[u] = static_cast<std::size_t>(m.triangleCount);
            const std::uint64_t uploadNs = UploadTimed(m, gpu[u]);
            if (k == 0) {
                UploadRow up;
                up.entry = -1;
                up.arm = unitName[u];
                up.kept = unitKept[u];
                up.uploadNs = uploadNs;
                uploadRows.push_back(std::move(up));
            }
        }

        for (std::size_t u = 0; u < unitCount; ++u) {
            keys[u] = static_cast<int>(u);
            samples[u].clear();
            cpuSamples[u].clear();
            samples[u].reserve(a.repeats);
            cpuSamples[u].reserve(a.repeats);
            cpuRound[u] = 0;
        }

        // The timed rounds.
        const std::span<const int> keySpan = std::span<const int>(keys).first(unitCount);
        const std::span<std::size_t> orderSpan = std::span<std::size_t>(roundOrder).first(unitCount);
        int previous = kNoUnit;
        const std::uint32_t rounds = a.warmup + a.repeats;
        for (std::uint32_t r = 0; r < rounds; ++r) {
            DrawOrder(orderRng, keySpan, previous, orderSpan);
            for (std::size_t slot = 0; slot < unitCount; ++slot) {
                const std::size_t u = orderSpan[slot];
                if (keys[u] == previous) ++adjacent; // DrawOrder keeps this at 0
                previous = keys[u];
                cpuRound[u] = DrawUnit(target.Get(), camera, gpu[u].Get(), material, timer, slot, a.draws);
            }
            nosp::x102::GlFinish();
            if (r >= a.warmup) {
                for (std::size_t slot = 0; slot < unitCount; ++slot) {
                    const std::size_t u = orderSpan[slot];
                    samples[u].push_back(timer.Elapsed(slot));
                    cpuSamples[u].push_back(cpuRound[u]);
                }
            }
        }

        // Untimed: each unit's image of this view, for the PSNR against unit 0 (the full mesh).
        for (std::size_t u = 0; u < unitCount; ++u) {
            RenderImage(target.Get(), camera, images[u], [&]() { DrawMesh(gpu[u].Get(), material, MatrixIdentity()); });
        }

        // Report: the two full arms, then each user arm. The PSNR of each row is its image against unit 0.
        const auto emit = [&](const std::string& name, std::size_t u) {
            DrawRow d;
            d.view = row;
            d.entry = -1;
            d.arm = name;
            d.kept = unitKept[u];
            Stats(samples[u], a.draws, d.median, d.minimum);
            double cpuMin = 0.0;
            Stats(cpuSamples[u], a.draws, d.cpuMedian, cpuMin);
            d.psnr = Psnr(images[u].Get(), images[0].Get());
            drawRows.push_back(std::move(d));
        };
        emit("full", 0);
        emit("full_b", 1);
        for (std::size_t ai = 0; ai < arms.size(); ++ai) emit(arms[ai].name, armUnit[ai]);
    }

    const double seconds = std::chrono::duration<double>(std::chrono::steady_clock::now() - clock0).count();
    const int powerEnd = nosp::tools::AcLineStatus();
    if (powerEnd != 1 && !a.allowBattery) {
        std::fprintf(stderr, "%s power ended %s; the timings are not reported\n", kTag,
                     powerEnd == 0 ? "on battery" : "unknown");
        return 3;
    }

    std::string drawCsv = "# nosp_x102_node_lod v1\n";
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
    std::snprintf(buf, sizeof buf, "# width=%u height=%u fovy=%.9g\n", a.width, a.height, static_cast<double>(a.fovy));
    drawCsv += buf;
    std::snprintf(buf, sizeof buf, "# triangles=%zu groups=%zu nodes=%zu arms=%zu views=%zu seconds=%.3f\n",
                  tris.size(), groupCount, nodeCount, arms.size(), rowCount, seconds);
    drawCsv += buf;
    drawCsv += "view,entry,arm,kept_triangles,median_ns,min_ns,psnr_db\n";
    for (const DrawRow& d : drawRows) {
        std::snprintf(buf, sizeof buf, "%u,%d,%s,%zu,%.3f,%.3f,%.3f\n", d.view, d.entry, d.arm.c_str(), d.kept, d.median,
                      d.minimum, d.psnr);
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
    std::fprintf(stderr, "%s done: %zu views, %zu draw rows, %zu uploads, renderer %s, adjacent %llu\n", kTag,
                 rowCount, drawRows.size(), uploadRows.size(), renderer.c_str(),
                 static_cast<unsigned long long>(adjacent));
    return 0;
}

// ---- the run (labels mode) -----------------------------------------------------------------------------

/// For each view, in --view-rows order: the full render, then the tree walk of the header comment. Single thread.
int RunLabels(const Args& a, std::span<const Triangle> tris) {
    Scene scene;
    std::string err;
    if (!LoadScene(a, tris, scene, err)) {
        std::fprintf(stderr, "%s %s\n", kTag, err.c_str());
        return 2;
    }
    const std::size_t groupCount = scene.groups.desc.size();
    const std::size_t nodeCount = scene.tree.NodeCount();
    const std::size_t rowCount = scene.rows.size();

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
    const Material material = LoadMaterialDefault();

    // Every group at every level, uploaded once: index g * kLevels + level.
    std::vector<GpuMesh> groupMeshes(groupCount * kLevels);
    for (std::size_t g = 0; g < groupCount; ++g) {
        for (std::size_t level = 0; level < kLevels; ++level) {
            Mesh m = BuildGroupMesh(scene.lib, g, static_cast<std::uint8_t>(level));
            (void)UploadTimed(m, groupMeshes[g * kLevels + level]);
        }
    }

    std::vector<std::uint8_t> nodeLevel(nodeCount, 0);
    std::vector<std::uint8_t> groupLevel(groupCount, 0);
    std::vector<std::uint8_t> effective(nodeCount, 0);
    std::vector<std::uint8_t> labels(rowCount * nodeCount, 0);
    std::vector<std::uint32_t> stack;
    stack.reserve(nodeCount);
    ImageOwner reference;
    ImageOwner candidate;
    std::string csv = "view,row,psnr_db,covered_nodes,renders\n";
    std::string rowsText;
    char buf[160];

    const auto drawGroups = [&](const Camera3D& camera, ImageOwner& out) {
        RenderImage(target.Get(), camera, out, [&]() {
            for (std::size_t g = 0; g < groupCount; ++g) {
                DrawMesh(groupMeshes[g * kLevels + groupLevel[g]].Get(), material, MatrixIdentity());
            }
        });
    };

    for (std::size_t k = 0; k < rowCount; ++k) {
        const std::uint32_t row = scene.rows[k];
        const Camera3D& camera = scene.poses[row].camera;
        std::fill(nodeLevel.begin(), nodeLevel.end(), std::uint8_t{ 0 });
        ResolveGroupLevels(scene.tree, nodeLevel, groupLevel);
        drawGroups(camera, reference);

        double currentPsnr = kPsnrCap;
        std::size_t covered = 0;
        std::size_t renders = 0;
        stack.clear();
        stack.push_back(0);
        while (!stack.empty()) {
            const std::uint32_t n = stack.back();
            stack.pop_back();
            bool accepted = false;
            for (const std::uint8_t level : { std::uint8_t{ 2 }, std::uint8_t{ 1 } }) {
                nodeLevel[n] = level;
                ResolveGroupLevels(scene.tree, nodeLevel, groupLevel);
                drawGroups(camera, candidate);
                ++renders;
                const double psnr = Psnr(candidate.Get(), reference.Get());
                if (psnr >= static_cast<double>(a.psnrFloor)) {
                    accepted = true;
                    currentPsnr = psnr;
                    break;
                }
            }
            if (accepted) {
                ++covered;
                continue; // the subtree of an accepted node is not visited
            }
            nodeLevel[n] = 0;
            ResolveGroupLevels(scene.tree, nodeLevel, groupLevel);
            const std::vector<std::uint32_t>& kids = scene.tree.children[n];
            for (auto it = kids.rbegin(); it != kids.rend(); ++it) stack.push_back(*it);
        }

        EffectiveNodeLevels(scene.tree, nodeLevel, effective);
        std::copy(effective.begin(), effective.end(), labels.begin() + static_cast<std::ptrdiff_t>(k * nodeCount));
        std::snprintf(buf, sizeof buf, "%zu,%u,%.3f,%zu,%zu\n", k, row, currentPsnr, covered, renders);
        csv += buf;
        std::snprintf(buf, sizeof buf, "%u\n", row);
        rowsText += buf;
    }

    if (!WriteRaw(a.outPrefix + "_labels.bin", labels.data(), labels.size())) return 1;
    if (!WriteText(a.outPrefix + "_rows.txt", rowsText)) return 1;
    if (!WriteText(a.outPrefix + "_labels.csv", csv)) return 1;
    const auto coarse = static_cast<std::size_t>(std::count_if(labels.begin(), labels.end(), [](std::uint8_t v) { return v > 0; }));
    std::fprintf(stderr, "%s labels: %zu views, %zu nodes, %zu groups, %zu coarse node labels\n", kTag, rowCount, nodeCount,
                 groupCount, coarse);
    return 0;
}

// ---- self-check (no window; GenImageColor is CPU only) -------------------------------------------------

int RunToolSelfCheck() {
    int failures = 0;
    const auto expect = [&failures](bool ok, const char* what) {
        if (ok) return;
        ++failures;
        std::fprintf(stderr, "%s self-check FAILED: %s\n", kTag, what);
    };

    // The arm parser: accepted forms, and the rejected ones, including a drive-letter level path.
    ArmArg spec;
    std::string err;
    expect(ParseArmArg("a=levels:x.u8", spec, err) && spec.name == "a" && spec.levelsPath == "x.u8",
           "NAME=levels:PATH is parsed");
    expect(ParseArmArg("b=levels:C:/tmp/x.u8", spec, err) && spec.levelsPath == "C:/tmp/x.u8",
           "NAME=levels:PATH keeps a drive-letter path");
    expect(!ParseArmArg("=levels:x", spec, err), "an empty name is rejected");
    expect(!ParseArmArg("c=levels:", spec, err), "a levels arm without a path is rejected");
    expect(!ParseArmArg("d=backface", spec, err), "an unknown kind is rejected");
    expect(!ParseArmArg("full=levels:x", spec, err), "the reserved name full is rejected");
    expect(!ParseArmArg("full_b=levels:x", spec, err), "the reserved name full_b is rejected");
    expect(!ParseArmArg("bad name=levels:x", spec, err), "a name with a space is rejected");
    expect(!ParseArmArg("noequals", spec, err), "a missing = is rejected");

    // Level bytes: 2 rows x 2 nodes, values 0..2 only.
    std::vector<std::uint8_t> out;
    expect(ParseLevelBytes(std::string("\x00\x01\x02\x00", 4), 4, out, err) &&
               out == std::vector<std::uint8_t>({ 0, 1, 2, 0 }),
           "a 2 x 2 level file is read row-major");
    expect(!ParseLevelBytes(std::string("\x00\x01\x03\x00", 4), 4, out, err), "a level above 2 is rejected");
    expect(!ParseLevelBytes(std::string("\x00\x01\x02", 3), 4, out, err), "a short level file is rejected");

    // The tree parser: a valid 4-group tree, then rejected ones.
    LodTree tree;
    expect(ParseTreeText("# test tree\n-1 0,1,2,3\n0 0,1\n0 2,3\n", 4, tree, err) && tree.NodeCount() == 3 &&
               tree.children[0] == std::vector<std::uint32_t>({ 1, 2 }),
           "a valid tree is parsed with its children");
    expect(!ParseTreeText("0 0,1,2,3\n", 4, tree, err), "a root with a parent is rejected");
    expect(!ParseTreeText("-1 0,1,2\n", 4, tree, err), "a root that misses a group is rejected");
    expect(!ParseTreeText("-1 0,1,2,3\n2 0\n", 4, tree, err), "a parent that comes later is rejected");
    expect(!ParseTreeText("-1 0,1,2,9\n", 4, tree, err), "a group outside the groups is rejected");
    expect(!ParseTreeText("-1 0,1,2,3\n0\n", 4, tree, err), "a node without a group list is rejected");

    // Group levels: the shallowest covering node wins; the root at level 1 covers everything.
    const std::vector<std::uint8_t> groupLevel3 = [&]() {
        std::vector<std::uint8_t> g(4, 9);
        std::array<std::uint8_t, 3> nodes{ 0, 2, 1 };
        ResolveGroupLevels(tree, nodes, g);
        return g;
    }();
    expect(groupLevel3 == std::vector<std::uint8_t>({ 2, 2, 1, 1 }), "node levels 0,2,1 give groups 2,2,1,1");
    std::vector<std::uint8_t> groupLevelRoot(4, 9);
    const std::array<std::uint8_t, 3> rootNodes{ 1, 2, 0 };
    ResolveGroupLevels(tree, rootNodes, groupLevelRoot);
    expect(groupLevelRoot == std::vector<std::uint8_t>({ 1, 1, 1, 1 }), "a covering root overrides its children");

    // Effective node levels: a descended node takes its parent's level.
    std::vector<std::uint8_t> eff(3, 9);
    const std::array<std::uint8_t, 3> covered{ 1, 0, 0 };
    EffectiveNodeLevels(tree, covered, eff);
    expect(eff == std::vector<std::uint8_t>({ 1, 1, 1 }), "a covering root gives every node level 1");
    EffectiveNodeLevels(tree, std::array<std::uint8_t, 3>{ 0, 2, 0 }, eff);
    expect(eff == std::vector<std::uint8_t>({ 0, 2, 0 }), "a covering child gives its own level and no others");

    // The order rule over many rounds, for distinct and repeated keys: each round is a permutation, no two draws of one
    // mesh are adjacent, including across rounds, and the first draw of a round never repeats the last of the previous.
    std::mt19937 rng(20261118u);
    for (const std::vector<int>& keys : { std::vector<int>{ 0, 1 }, std::vector<int>{ 0, 1, 2 },
                                          std::vector<int>{ 0, 1, 2, 3, 4 }, std::vector<int>{ 7, 7, 8, 9 } }) {
        const std::size_t n = keys.size();
        constexpr int kRounds = 20000;
        int previous = kNoUnit;
        bool allPermutations = true;
        bool allApart = true;
        bool drew = true;
        std::vector<std::size_t> order(n);
        try {
            for (int r = 0; r < kRounds; ++r) {
                DrawOrder(rng, keys, previous, order);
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
        expect(allApart, "no two draws of one mesh are adjacent, across rounds too");
    }

    // Vertex clustering: one triangle survives a small cell and collapses in a large one.
    const std::vector<Triangle> one{ Triangle{ Vector3{ 0, 0, 0 }, Vector3{ 1, 0, 0 }, Vector3{ 0, 1, 0 } } };
    expect(nosp::x102::ClusteredTriangleCount(one, Vector3{ 0, 0, 0 }, 0.5) == 1, "a small cell keeps the triangle");
    expect(nosp::x102::ClusteredTriangleCount(one, Vector3{ 0, 0, 0 }, 10.0) == 0, "a large cell collapses the triangle");

    // Decimation of an 8 x 8 quad grid (128 triangles): a target of 64 keeps some, fewer than all, and repeats exactly.
    std::vector<Triangle> grid;
    for (int i = 0; i < 8; ++i) {
        for (int j = 0; j < 8; ++j) {
            const auto x0 = static_cast<float>(i);
            const auto y0 = static_cast<float>(j);
            grid.push_back(Triangle{ Vector3{ x0, y0, 0 }, Vector3{ x0 + 1, y0, 0 }, Vector3{ x0 + 1, y0 + 1, 0 } });
            grid.push_back(Triangle{ Vector3{ x0, y0, 0 }, Vector3{ x0 + 1, y0 + 1, 0 }, Vector3{ x0, y0 + 1, 0 } });
        }
    }
    std::vector<Triangle> dec1;
    std::vector<Triangle> dec2;
    nosp::x102::DecimateGroup(grid, 64, dec1);
    nosp::x102::DecimateGroup(grid, 64, dec2);
    expect(!dec1.empty() && dec1.size() < grid.size(), "a 64-triangle target decimates the grid");
    bool same = dec1.size() == dec2.size();
    for (std::size_t i = 0; same && i < dec1.size(); ++i) {
        same = dec1[i].v0.x == dec2[i].v0.x && dec1[i].v1.y == dec2[i].v1.y && dec1[i].v2.z == dec2[i].v2.z;
    }
    expect(same, "decimation is deterministic");
    std::vector<Triangle> whole;
    nosp::x102::DecimateGroup(grid, 1000, whole);
    expect(whole.size() == grid.size(), "a target above the count keeps every triangle");
    const std::vector<Triangle> flat{ Triangle{ Vector3{ 1, 1, 1 }, Vector3{ 1, 1, 1 }, Vector3{ 1, 1, 1 } } };
    std::vector<Triangle> flatOut;
    nosp::x102::DecimateGroup(flat, 0, flatOut);
    expect(flatOut.size() == 1, "a zero-size group keeps its triangle");

    // PSNR: identical images give the cap; one channel off by one in a 2 x 2 image gives 10 log10(255^2 * 12).
    ImageOwner ia;
    ImageOwner ib;
    ia.Set(GenImageColor(2, 2, BLACK));
    ib.Set(GenImageColor(2, 2, BLACK));
    expect(Psnr(ia.Get(), ib.Get()) == kPsnrCap, "identical images give the cap");
    static_cast<std::uint8_t*>(ib.Get().data)[0] = 1;
    const double one_off = Psnr(ia.Get(), ib.Get());
    expect(one_off > 58.9 && one_off < 58.95, "one channel off by one gives about 58.92 dB");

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
        return args.mode == "labels" ? RunLabels(args, tris) : RunDraw(args, tris);
    } catch (const std::exception& e) {
        std::fprintf(stderr, "%s %s\n", kTag, e.what());
        return 2;
    }
}
