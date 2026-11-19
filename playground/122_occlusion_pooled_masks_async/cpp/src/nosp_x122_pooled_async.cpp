// nosp_x122_pooled_async - idea 122 (pooled region masks, then the exact mask): the GPU draw-time tool.
// Plan: .ignore/implementation/plan_occlusion_pooled_masks_async.md, sections 3 and 4. Idea 121's one-mesh draw tool with idea
// 99's camera path and ONNX session machinery. Geometry (topology, groups, back-face removal): idea 79's sources, compiled by
// path, never copied. The network is idea 100's (tree file of idea 101, camera input of idea 100).
//
//   nosp_x122_pooled_async --self-check
//   nosp_x122_pooled_async [--mesh OBJ] --max-group N --path CSV --target x,y,z --rig x,y,z --fovy F
//                          --tree FILE --removable FILE --centroids FILE --pool-centres FILE --unit-radius X
//                          --pool NAME=FILE [--pool ...] --onnx-arm NAME=ONNXPATH:TAU [--onnx-arm ...]
//                          --out PREFIX [--width W] [--height H] --warmup W --repeats R --draws N --order-seed S
//                          [--no-discrete] [--allow-battery]
//
// --path CSV needs a header line with the columns frame,path,x,y,z (any order): one camera position per row. The camera looks
// at --target with up (0,1,0) and --fovy. --rig is the network's rig centre (its features). The flow passes the same point as
// --target, so both are the rig centre in this idea. --tree is idea 101's binary tree (query_core.tree_bytes), --removable one
// uint8 per group (1 = may be removed), --centroids float32 G x 3 (idea 79's group centroids, for the distance rule),
// --pool-centres float32 P x 4 (x, y, z, radius). --pool NAME=FILE is uint8 P x G region masks (1 = draw the group) of the
// network NAME: one pool per network, the same NAME as its --onnx-arm. Every --onnx-arm needs exactly one --pool of the same
// name, and every --pool needs one --onnx-arm.
//
// Units, in this order (all masked arms draw from the one shared element buffer of the full mesh):
//   full                 the whole mesh (reported).
//   backface             the BASELINE: exact back-face culling at the camera position with the ball veto (idea 121's
//                        backface_point rule), per frame. The kept triangles' indices are written into this arm's resident
//                        index buffer with glBufferSubData before the frame's rounds (untimed), then drawn in one call.
//   backface_b           the same, a second buffer: the A/A control of the baseline.
// Then per --onnx-arm NAME:
//   pooled_async_NAME    render thread: the pooled mask of the region that contains the camera (else the single nearest centre)
//                        until the first exact mask of THIS path is ready; from then on the exact mask alone, the latest one
//                        the async thread has finished. It then hands the current camera to the async thread and never waits.
//                        An exact mask taken for another path is never used (the path change resets the hold).
//   pooled_only_NAME     the pooled mask alone (reported).
//   exact_now_NAME       idea 121's exact mask, computed synchronously on the render thread (inference and walk timed).
//   distance_rule_NAME   ablation, reported only, no network: the non-removable groups plus the removable groups nearest the
//                        camera (by centroid), the same NUMBER of removable groups as exact_now_NAME keeps on this frame.
// The async worker of each network runs during the rounds of every arm of the frame: its CPU load is part of every arm's
// timing (noted in the flow's summary).
//
// Writes PREFIX_frames.csv with columns frame,path,arm,source,cells_drawn,age,mask_id,differ_cells,inference_ns,cpu_ns,
// gpu_ns_median,gpu_ns_min,resident_bytes (the flow's FRAME_COLUMNS, pooled_core.py; triangles_drawn follows cells_drawn). source
// is full, pooled, exact, rule or backface.
//   cells_drawn   groups drawn for the masked arms, triangles drawn for the back-face arms, all groups for full.
//   triangles_drawn  triangles drawn by the frame's draw (BuildRanges' count for the masked arms): the draw volume.
//                 A frame with no draw has cells_drawn 0 and gpu_ns_median 0; the flow counts those, it never divides by them.
//   age           frame distance between the camera of the exact mask in use and this frame; -1 when none, 0 for exact_now.
//   mask_id       63-bit FNV-1a hash of the exact mask in use; -1 when the frame draws no exact mask.
//   differ_cells  cells where the exact mask in use differs from this frame's pooled mask; 0 when none.
//   inference_ns  computation time of the exact mask in use (worker busy time, or the render thread's inference and walk for
//                 exact_now); -1 when none.
//   cpu_ns        the render thread's decision time for the frame plus the median submission time of ONE draw (the same unit
//                 as gpu_ns).
//   gpu_ns_median, gpu_ns_min   GL_TIME_ELAPSED per draw over the timed rounds.
//   resident_bytes   GPU bytes the arm draws from: the shared element buffer for the masked arms; the vertex buffer plus its
//                 index buffer for the back-face arms. The pools and the range tables are CPU bytes (in the header).
// Frame time is max(cpu_ns, gpu_ns_median), computed by the flow.
//
// Rounds: each frame runs W warm-up rounds, then R timed rounds, every unit once per round in idea 80's order (one std::mt19937
// stream seeded by --order-seed, redrawn until no unit is drawn twice in a row, including across frames).
//
// Exit codes: 0 ok, 1 write failure, 2 usage or input error, 3 not on AC power without --allow-battery.
// --no-discrete only records the request in the header. The discrete-GPU exports are compiled in (NOSP_X122_DISCRETE_EXPORTS,
// set by CMake), and the driver reads them when the exe starts, so this binary cannot drop them at run time.
//
// Zero allocation in the timed loops: every per-frame buffer is sized before the first frame. The ONNX Run call allocates
// inside ONNX Runtime, as idea 99's did; that is outside this file's control (audit item 12).

#include "x79_contract.hpp"
#include "x122_gl.hpp"
#include "x122_net.hpp"
#include "x122_pool.hpp"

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
#include <filesystem>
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
// NOSP_X122_DISCRETE_EXPORTS to 1, which is the default.
#if !defined(NOSP_X122_DISCRETE_EXPORTS)
#define NOSP_X122_DISCRETE_EXPORTS 0
#endif
#if NOSP_X122_DISCRETE_EXPORTS && defined(_WIN32)
extern "C" {
__declspec(dllexport) unsigned long NvOptimusEnablement = 1;
__declspec(dllexport) int AmdPowerXpressRequestHighPerformance = 1;
}
constexpr int kDiscreteExportsCompiled = 1;
#else
constexpr int kDiscreteExportsCompiled = 0;
#endif

namespace {

constexpr const char* kTag = "[x122_pooled_async]";
constexpr int kNoUnit = -3;           // no unit was drawn before this round
constexpr int kMaxOrderDraws = 10000;
constexpr std::uint32_t kMaxSide = 8192;
constexpr std::size_t kFirstNetUnit = 3; // units 0 to 2 are full, backface and backface_b; each network adds four units
constexpr std::size_t kUnitsPerNet = 4;  // pooled_async, pooled_only, exact_now, distance_rule
constexpr std::size_t kFixedUnits = 3;

// ---- arguments -----------------------------------------------------------------------------------------

/// One --onnx-arm: the network's name, its ONNX file and its threshold tau.
struct NetArmSpec {
    std::string name;
    std::string onnxPath;
    float tau = 0.0f;
};

/// One --pool: the pooled masks of the network of the same name, and the file that holds them.
struct PoolArmSpec {
    std::string name;
    std::string path;
};

struct Args {
    bool selfCheck = false;
    bool noDiscrete = false;
    bool allowBattery = false;
    std::set<std::string> given; ///< every value flag that appeared, for the required-argument checks
    std::string meshPath;
    std::uint32_t maxGroup = 0;
    std::string pathCsv;
    Vector3 target{};
    Vector3 rig{};
    float fovy = 0.0f;
    std::uint32_t width = 1024;
    std::uint32_t height = 1024;
    std::string treePath;
    std::string removablePath;
    std::string centroidsPath;
    std::vector<std::string> poolSpecs; ///< --pool NAME=FILE, in order
    std::string poolCentresPath;
    double unitRadius = 0.0;
    std::uint32_t warmup = 0;
    std::uint32_t repeats = 0;
    std::uint32_t draws = 0; ///< N draws of the unit inside one timer query (idea 92's lesson: one draw is too short to time)
    std::uint32_t orderSeed = 0;
    std::string outPrefix;
    std::vector<std::string> netSpecs; ///< --onnx-arm, in order
};

void Usage() {
    std::fprintf(stderr,
                 "usage: nosp_x122_pooled_async --self-check\n"
                 "       nosp_x122_pooled_async [--mesh OBJ] --max-group N --path CSV --target x,y,z --rig x,y,z --fovy F\n"
                 "                        --tree FILE --removable FILE --centroids FILE --pool-centres FILE --unit-radius X\n"
                 "                        --pool NAME=FILE [--pool ...] --onnx-arm NAME=ONNXPATH:TAU [--onnx-arm ...]\n"
                 "                        --out PREFIX [--width W] [--height H] --warmup W --repeats R --draws N --order-seed S\n"
                 "                        [--no-discrete] [--allow-battery]\n"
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
    if (flag == "--tree") { a.treePath = v; return true; }
    if (flag == "--removable") { a.removablePath = v; return true; }
    if (flag == "--centroids") { a.centroidsPath = v; return true; }
    if (flag == "--pool") { a.poolSpecs.push_back(v); return true; }
    if (flag == "--pool-centres") { a.poolCentresPath = v; return true; }
    if (flag == "--onnx-arm") { a.netSpecs.push_back(v); return true; }
    if (flag == "--target") {
        if (!ParseVec3(v, a.target)) return Bad(flag, "x,y,z with three finite numbers");
        return true;
    }
    if (flag == "--rig") {
        if (!ParseVec3(v, a.rig)) return Bad(flag, "x,y,z with three finite numbers");
        return true;
    }
    if (flag == "--fovy") {
        float f = 0.0f;
        if (!ParseFloat(v, f) || !(f > 0.0f)) return Bad(flag, "a finite value > 0");
        a.fovy = f;
        return true;
    }
    if (flag == "--unit-radius") {
        double d = 0.0;
        if (!ParseDouble(v, d) || !(d > 0.0)) return Bad(flag, "a finite value > 0");
        a.unitRadius = d;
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
        "--mesh", "--max-group", "--path", "--target", "--rig", "--fovy", "--width", "--height", "--tree", "--removable",
        "--centroids", "--pool", "--pool-centres", "--unit-radius", "--onnx-arm", "--warmup", "--repeats", "--draws",
        "--order-seed", "--out"};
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
    bool ok = true;
    for (const char* f : {"--max-group", "--path", "--target", "--rig", "--fovy", "--tree", "--removable", "--centroids",
                          "--pool-centres", "--unit-radius", "--warmup", "--repeats", "--draws", "--order-seed", "--out"}) {
        ok = Need(a, f) && ok;
    }
    if (a.netSpecs.empty()) {
        std::fprintf(stderr, "%s at least one --onnx-arm NAME=ONNXPATH:TAU is required\n", kTag);
        ok = false;
    }
    if (a.poolSpecs.empty()) {
        std::fprintf(stderr, "%s at least one --pool NAME=FILE is required (one per --onnx-arm)\n", kTag);
        ok = false;
    }
    return ok;
}

// NAME is [A-Za-z0-9_.-]+ and not one of the two reserved units (full, full_b).
bool NameIsValid(const std::string& name) {
    return !name.empty() && name != "full" && name != "full_b" &&
           std::all_of(name.begin(), name.end(), [](char c) {
               return (c >= 'a' && c <= 'z') || (c >= 'A' && c <= 'Z') || (c >= '0' && c <= '9') || c == '_' ||
                      c == '-' || c == '.';
           });
}

// NAME=ONNXPATH:TAU. The tau is after the last colon, so a drive-letter path (C:/...) is kept whole.
bool ParseNetSpec(const std::string& text, NetArmSpec& spec, std::string& err) {
    const std::size_t eq = text.find('=');
    if (eq == std::string::npos || !NameIsValid(text.substr(0, eq))) {
        err = "--onnx-arm needs NAME=ONNXPATH:TAU (NAME: [A-Za-z0-9_.-]+, not full or full_b): " + text;
        return false;
    }
    spec = NetArmSpec{};
    spec.name = text.substr(0, eq);
    const std::string rest = text.substr(eq + 1);
    const std::size_t colon = rest.rfind(':');
    if (colon == std::string::npos || colon == 0) {
        err = "--onnx-arm " + spec.name + " needs ONNXPATH:TAU";
        return false;
    }
    spec.onnxPath = rest.substr(0, colon);
    if (!ParseFloat(Trim(rest.substr(colon + 1)), spec.tau)) {
        err = "--onnx-arm " + spec.name + " needs a finite tau after the last colon";
        return false;
    }
    return true;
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

/// G x 3 float32 little endian (idea 79's group centroids). False with \p err on a size mismatch or a non-finite value.
bool ReadCentroids(const std::string& path, std::size_t groupCount, std::vector<float>& out, std::string& err) {
    std::string bytes;
    if (!ReadFileBytes(path, bytes, err)) return false;
    if (bytes.size() != groupCount * 3 * sizeof(float)) {
        err = "centroids " + path + " have " + std::to_string(bytes.size()) + " bytes, expected " +
              std::to_string(groupCount * 3 * sizeof(float));
        return false;
    }
    out.assign(groupCount * 3, 0.0f);
    std::memcpy(out.data(), bytes.data(), bytes.size()); // little endian host (x64 Windows)
    for (const float v : out) {
        if (!std::isfinite(v)) {
            err = "centroids " + path + " hold a value that is not finite";
            return false;
        }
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
        InitWindow(width, height, "nosp_x122_pooled_async");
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
    nosp::x122::GlBufferApi api{};
};

/// What one unit draws: one element buffer, either one glDrawElements of \p count indices (multi false) or one
/// glMultiDrawElements over \p ranges (multi true). A default spec draws nothing.
struct DrawSpec {
    const nosp::x122::GpuIndexBuffer* buffer = nullptr;
    std::uint32_t count = 0;
    bool multi = false;
    const int* counts = nullptr;
    const void* const* offsets = nullptr;
    int ranges = 0;

    [[nodiscard]] bool HasWork() const noexcept { return multi ? ranges > 0 : count > 0; }
};

DrawSpec WholeSpec(const nosp::x122::GpuIndexBuffer* buffer, std::uint32_t count) noexcept {
    DrawSpec s;
    s.buffer = buffer;
    s.count = count;
    return s;
}

DrawSpec RangeSpec(const nosp::x122::GpuIndexBuffer* buffer, const RangeList& list) noexcept {
    DrawSpec s;
    s.buffer = buffer;
    s.multi = true;
    s.counts = list.counts.data();
    s.offsets = list.offsets.data();
    s.ranges = static_cast<int>(list.counts.size());
    return s;
}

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

// ---- the timed draw ------------------------------------------------------------------------------------

/// \p draws consecutive draws of \p spec (raylib's default shader, identity transform) inside ONE timer query, into the
/// offscreen target, as idea 121's DrawUnit. Returns the CPU time of the whole submission (steady_clock around the query);
/// the caller divides it by \p draws to get the CPU time of one draw. Allocates nothing.
std::uint64_t DrawUnit(RenderTexture2D target, const Camera3D& camera, const DrawSpec& spec, const ShaderRefs& sh,
                       nosp::x122::GpuDrawTimer& timer, std::size_t query, std::uint32_t draws) {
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

    const auto c0 = std::chrono::steady_clock::now();
    timer.Begin(query);
    if (spec.HasWork()) {
        for (std::uint32_t d = 0; d < draws; ++d) {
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

/// Uploads \p mesh into \p vbo and the index buffer \p idx on it. Throws on a GL failure.
void UploadMesh(const nosp::x122::GlBufferApi& api, const IndexedMesh& mesh, nosp::x122::GpuVertexBuffer& vbo,
                nosp::x122::GpuIndexBuffer& idx) {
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

// ---- the units -----------------------------------------------------------------------------------------

enum class UnitKind { Full, Backface, BackfaceB, PooledAsync, PooledOnly, ExactNow, DistanceRule };

/// Read-only inputs of the per-frame decisions, shared by every unit. Built once in Run.
struct Shared {
    const nosp::x122::NetTree* tree = nullptr;
    std::span<const std::uint8_t> removable;
    std::span<const float> centroids;        ///< G x 3, idea 79's group centroids
    std::span<const std::uint32_t> framePath; ///< per frame (global index), its path id
    std::span<const GroupRange> groupRanges;
    const nosp::x122::GpuIndexBuffer* fullBuffer = nullptr;
    Vector3 rig{};
    double unitRadius = 1.0;
};

/// One unit: its mask, its ranges and its draw spec, plus the per-frame record that the decision fills.
struct Unit {
    std::string name;
    UnitKind kind = UnitKind::Full;
    float tau = 0.0f;
    const nosp::x122::RegionPool* pool = nullptr;    ///< the network's pooled masks (net units)
    nosp::x122::NetRunner* runner = nullptr;         ///< exact_now: the render thread's session
    nosp::x122::AsyncExactWorker* worker = nullptr;  ///< pooled_async: the arm's async thread
    const Unit* budgetFrom = nullptr;                ///< distance_rule: the exact_now unit whose kept count it matches
    std::vector<std::uint8_t> keep;     ///< G: the mask drawn this frame (1 = draw the group)
    std::vector<std::uint8_t> exact;    ///< G: the latest exact mask taken from the handoff slot (pooled_async)
    std::vector<std::uint8_t> poolRow;  ///< G: this frame's pooled mask, for the differing count only
    std::vector<std::int32_t> stack;    ///< N: the walk's stack (exact_now)
    std::vector<std::uint32_t> scratch; ///< G: the distance rule's candidate list
    std::vector<float> dist2;           ///< G: the distance rule's squared distances
    RangeList ranges;                   ///< reserved to G
    DrawSpec spec;
    bool haveExact = false;             ///< pooled_async: an exact mask of the current path is held
    std::uint32_t exactFrame = 0;       ///< the frame of the exact mask in use
    std::uint64_t exactBusyNs = 0;      ///< its computation time
    std::size_t cells = 0;              ///< groups (or triangles, back-face arms) drawn
    std::size_t trianglesDrawn = 0;     ///< triangles drawn (the draw volume of the frame)
    std::size_t rangeCount = 0;
    const char* source = "full";
    std::int64_t age = -1;
    std::int64_t maskId = -1;
    std::size_t differCells = 0;
    std::int64_t inferNs = -1;
    std::uint64_t decisionNs = 0;
    std::uint64_t bytes = 0;            ///< resident GPU bytes of the unit (reported per row)
};

void CopyPoolRow(const nosp::x122::RegionPool& pool, std::int32_t centre, std::span<std::uint8_t> out) noexcept {
    const auto row = static_cast<std::size_t>(centre) * pool.groups;
    std::copy_n(pool.masks.data() + row, pool.groups, out.data());
}

std::int64_t NsBetween(std::chrono::steady_clock::time_point from, std::chrono::steady_clock::time_point to) noexcept {
    return static_cast<std::int64_t>(std::chrono::duration_cast<std::chrono::nanoseconds>(to - from).count());
}

/// The decision of one network unit for frame \p frame at camera \p pos, on the render thread. decisionNs covers the mask,
/// the ranges, the hand-over of the current camera (pooled_async), the network or the rule. The per-frame record (mask id,
/// differing cells) is computed after the timed part. Allocates nothing.
void Decide(Unit& un, std::uint32_t frame, Vector3 pos, const Shared& s) {
    const auto t0 = std::chrono::steady_clock::now();
    const std::span<std::uint8_t> keep(un.keep);
    bool exactUsed = false;
    switch (un.kind) {
    case UnitKind::Full:
    case UnitKind::Backface:
    case UnitKind::BackfaceB:
        return; // prepared before the rounds (untimed) by the frame loop
    case UnitKind::PooledOnly: {
        bool contains = false;
        CopyPoolRow(*un.pool, nosp::x122::PoolLookup(*un.pool, pos, contains), keep);
        nosp::x122::ForceNonRemovable(s.removable, keep);
        un.source = "pooled";
        un.age = -1;
        un.inferNs = -1;
        break;
    }
    case UnitKind::PooledAsync: {
        std::uint32_t sourceFrame = 0;
        std::uint64_t busy = 0;
        if (un.worker->TryTake(un.exact, sourceFrame, busy)) {
            un.haveExact = true;
            un.exactFrame = sourceFrame;
            un.exactBusyNs = busy;
        }
        // Path change (owner round 51 follow-up): a mask computed for another path is never used.
        if (un.haveExact && s.framePath[un.exactFrame] != s.framePath[frame]) un.haveExact = false;
        if (un.haveExact) {
            // The exact mask replaces the pooled mask once it is ready; the latest one taken is held until a newer one arrives.
            std::copy_n(un.exact.data(), keep.size(), keep.data());
            exactUsed = true;
            un.source = "exact";
            un.age = static_cast<std::int64_t>(frame) - static_cast<std::int64_t>(un.exactFrame);
            un.inferNs = static_cast<std::int64_t>(un.exactBusyNs);
        } else {
            bool contains = false;
            CopyPoolRow(*un.pool, nosp::x122::PoolLookup(*un.pool, pos, contains), keep);
            nosp::x122::ForceNonRemovable(s.removable, keep);
            un.source = "pooled";
            un.age = -1;
            un.inferNs = -1;
        }
        break;
    }
    case UnitKind::ExactNow: {
        const auto i0 = std::chrono::steady_clock::now();
        un.runner->Infer(pos, s.rig, s.unitRadius);
        nosp::x122::WalkKeep(*s.tree, un.runner->Probs(), un.tau, keep, un.stack);
        nosp::x122::ForceNonRemovable(s.removable, keep);
        un.inferNs = NsBetween(i0, std::chrono::steady_clock::now());
        exactUsed = true;
        un.source = "exact";
        un.age = 0;
        break;
    }
    case UnitKind::DistanceRule: {
        // The budget: the removable groups the exact_now unit of this network keeps on this frame (decided earlier this frame).
        std::size_t budget = 0;
        const std::vector<std::uint8_t>& exactKeep = un.budgetFrom->keep;
        for (std::size_t g = 0; g < s.removable.size(); ++g) budget += (s.removable[g] != 0 && exactKeep[g] != 0) ? 1 : 0;
        nosp::x122::DistanceBudgetKeep(s.centroids, s.removable, pos, budget, un.scratch, un.dist2, keep);
        un.source = "rule";
        un.age = -1;
        un.inferNs = -1;
        break;
    }
    }

    std::size_t kept = 0;
    BuildRanges(keep, s.groupRanges, un.ranges, kept);
    un.spec = RangeSpec(s.fullBuffer, un.ranges);
    un.rangeCount = un.ranges.counts.size();
    un.cells = nosp::x122::CountKept(keep);
    un.trianglesDrawn = kept; // BuildRanges' triangle count of the kept groups
    if (un.kind == UnitKind::PooledAsync) un.worker->Post(frame, pos); // after the take: the request is this camera
    const auto t1 = std::chrono::steady_clock::now();
    un.decisionNs = static_cast<std::uint64_t>(NsBetween(t0, t1));

    // Per-frame record, outside the timed part. The mask id is the exact mask in use; the differing count compares it with
    // this frame's pooled mask (computed here, not timed).
    un.maskId = -1;
    un.differCells = 0;
    if (exactUsed) {
        un.maskId = static_cast<std::int64_t>(nosp::x122::MaskId(keep));
        bool contains = false;
        CopyPoolRow(*un.pool, nosp::x122::PoolLookup(*un.pool, pos, contains), un.poolRow);
        un.differCells = nosp::x122::CountDiffering(keep, un.poolRow);
    }
}

struct FrameRow {
    std::uint32_t frame = 0;
    std::uint32_t path = 0;
    std::size_t unit = 0;
    std::size_t cells = 0;
    std::size_t triangles = 0;
    double cpuNs = 0.0;
    double gpuMedian = 0.0;
    double gpuMin = 0.0;
    std::int64_t age = -1;
    std::int64_t maskId = -1;
    std::size_t differCells = 0;
    std::int64_t inferNs = -1;
    const char* source = "full";  ///< this frame's mask source (main session fix 2026-11-14: was read from the unit at write time)
};

std::string UnitNameOf(UnitKind kind, const std::string& net) {
    switch (kind) {
    case UnitKind::Full: return "full";
    case UnitKind::Backface: return "backface";
    case UnitKind::BackfaceB: return "backface_b";
    case UnitKind::PooledAsync: return "pooled_async_" + net;
    case UnitKind::PooledOnly: return "pooled_only_" + net;
    case UnitKind::ExactNow: return "exact_now_" + net;
    case UnitKind::DistanceRule: return "distance_rule_" + net;
    }
    return "unknown";
}

// ---- the run (draw mode) -------------------------------------------------------------------------------

int Run(const Args& a, std::span<const Triangle> tris, const std::vector<NetArmSpec>& nets,
        const std::vector<PoolArmSpec>& poolSpecs) {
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
    for (const PathFrame& pf : frames) {
        const float dx = pf.pos.x - a.rig.x;
        const float dy = pf.pos.y - a.rig.y;
        const float dz = pf.pos.z - a.rig.z;
        if (!(dx * dx + dy * dy + dz * dz > 0.0f)) {
            std::fprintf(stderr, "%s path frame %u sits at the rig centre, which has no direction for the network\n", kTag,
                         pf.frame);
            return 2;
        }
    }

    // The tree (idea 101's layout), the removable flags, the centroids, the pooled masks of every network. Read once; every
    // per-frame buffer is sized here.
    std::string treeBytes;
    if (!ReadFileBytes(a.treePath, treeBytes, err)) {
        std::fprintf(stderr, "%s tree: %s\n", kTag, err.c_str());
        return 2;
    }
    nosp::x122::NetTree tree;
    if (!nosp::x122::ParseTreeBytes(treeBytes, groupCount, tree, err)) {
        std::fprintf(stderr, "%s tree %s: %s\n", kTag, a.treePath.c_str(), err.c_str());
        return 2;
    }
    std::vector<std::uint8_t> removable;
    if (!ReadRemovable(a.removablePath, groupCount, removable, err)) {
        std::fprintf(stderr, "%s %s\n", kTag, err.c_str());
        return 2;
    }
    std::vector<float> centroids;
    if (!ReadCentroids(a.centroidsPath, groupCount, centroids, err)) {
        std::fprintf(stderr, "%s %s\n", kTag, err.c_str());
        return 2;
    }
    std::string centreBytes;
    if (!ReadFileBytes(a.poolCentresPath, centreBytes, err)) {
        std::fprintf(stderr, "%s pool centres: %s\n", kTag, err.c_str());
        return 2;
    }
    std::vector<nosp::x122::RegionPool> pools(nets.size());
    std::uint64_t poolBytesTotal = 0;
    for (std::size_t i = 0; i < nets.size(); ++i) {
        const PoolArmSpec* match = nullptr;
        for (const PoolArmSpec& p : poolSpecs) {
            if (p.name == nets[i].name) match = &p;
        }
        if (match == nullptr) {
            std::fprintf(stderr, "%s net arm %s has no --pool %s\n", kTag, nets[i].name.c_str(), nets[i].name.c_str());
            return 2;
        }
        std::string maskBytes;
        if (!ReadFileBytes(match->path, maskBytes, err) ||
            !nosp::x122::ParsePool(maskBytes, centreBytes, groupCount, pools[i], err)) {
            std::fprintf(stderr, "%s pool %s: %s\n", kTag, match->path.c_str(), err.c_str());
            return 2;
        }
        poolBytesTotal += nosp::x122::PoolBytes(pools[i]);
    }
    for (const NetArmSpec& s : nets) {
        if (!std::filesystem::exists(s.onnxPath)) {
            std::fprintf(stderr, "%s net arm %s: no model at %s\n", kTag, s.name.c_str(), s.onnxPath.c_str());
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
    if (a.noDiscrete && kDiscreteExportsCompiled != 0) {
        std::fprintf(stderr, "%s note: --no-discrete only records the request; this exe still exports the discrete-GPU "
                             "hints (build with NOSP_X122_DISCRETE_EXPORTS=OFF for a binary without them)\n", kTag);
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
    const std::string renderer = nosp::x122::GlString(nosp::x122::kGlRenderer);
    const std::string vendor = nosp::x122::GlString(nosp::x122::kGlVendor);
    std::fprintf(stderr, "%s renderer: %s\n", kTag, renderer.c_str());

    ShaderRefs sh;
    if (!nosp::x122::LoadGlBufferApi(sh.api, err)) {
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
    const std::size_t unitCount = kFixedUnits + kUnitsPerNet * nets.size();
    nosp::x122::GpuDrawTimer timer;
    if (!timer.Init(unitCount, err)) {
        std::fprintf(stderr, "%s %s\n", kTag, err.c_str());
        return 2;
    }

    // The full mesh, welded and in draw order: vboA and fullA (the full arm and the shared element buffer of every masked
    // unit), and the back-face arms' vertex buffer vboB with two resident index buffers, dynA and dynB (rewritten per frame).
    IndexedMesh full;
    full.positions.reserve(9 * triCount);
    full.indices.reserve(3 * triCount);
    WeldTriangles(tris, layout.order, full);
    const std::uint64_t fullBytes = MeshBytes(full);
    const std::uint64_t backBytes = fullBytes + static_cast<std::uint64_t>(3 * triCount * sizeof(std::uint32_t));
    nosp::x122::GpuVertexBuffer vboA;
    nosp::x122::GpuIndexBuffer fullA;
    UploadMesh(sh.api, full, vboA, fullA);
    nosp::x122::GpuIndexBuffer dynA;
    nosp::x122::GpuIndexBuffer dynB;
    if (!dynA.Create(sh.api, vboA, 3 * triCount, nullptr, true, err) || !dynB.Create(sh.api, vboA, 3 * triCount, nullptr, true, err)) {
        std::fprintf(stderr, "%s %s\n", kTag, err.c_str());
        return 2;
    }

    // ONNX: one session per network for the render thread (exact_now) and one for its async thread (pooled_async). Both are
    // opened before the frame loop, so no session is created while frames are timed.
    Ort::Env env(ORT_LOGGING_LEVEL_WARNING, "nosp_x122_pooled_async");
    Ort::MemoryInfo memInfo = Ort::MemoryInfo::CreateCpu(OrtArenaAllocator, OrtMemTypeDefault);
    std::vector<std::unique_ptr<nosp::x122::NetRunner>> exactRunners;
    std::vector<std::unique_ptr<nosp::x122::NetRunner>> asyncRunners;
    exactRunners.reserve(nets.size());
    asyncRunners.reserve(nets.size());
    for (const NetArmSpec& s : nets) {
        try {
            exactRunners.push_back(std::make_unique<nosp::x122::NetRunner>(env, memInfo, s.onnxPath, tree.Nodes()));
            asyncRunners.push_back(std::make_unique<nosp::x122::NetRunner>(env, memInfo, s.onnxPath, tree.Nodes()));
        } catch (const std::exception& e) {
            std::fprintf(stderr, "%s net arm %s: %s\n", kTag, s.name.c_str(), e.what());
            return 2;
        }
    }

    // Path id of every frame (the global frame index), so a mask computed for another path is recognised.
    std::vector<std::uint32_t> framePath(frames.size());
    for (std::size_t f = 0; f < frames.size(); ++f) framePath[f] = frames[f].path;

    Shared shared;
    shared.tree = &tree;
    shared.removable = removable;
    shared.centroids = centroids;
    shared.framePath = framePath;
    shared.groupRanges = layout.groups;
    shared.fullBuffer = &fullA;
    shared.rig = a.rig;
    shared.unitRadius = a.unitRadius;

    std::vector<Unit> units(unitCount);
    const auto G = groupCount;
    const auto N = tree.Nodes();
    units[0].name = "full";
    units[0].kind = UnitKind::Full;
    units[0].spec = WholeSpec(&fullA, static_cast<std::uint32_t>(3 * triCount));
    units[0].cells = G;
    units[0].trianglesDrawn = triCount;
    units[0].rangeCount = 1;
    units[0].bytes = fullBytes;
    for (std::size_t k = 1; k <= 2; ++k) {
        Unit& un = units[k];
        un.kind = k == 1 ? UnitKind::Backface : UnitKind::BackfaceB;
        un.name = UnitNameOf(un.kind, "");
        un.bytes = backBytes;
        un.source = "backface";
    }

    constexpr std::array<UnitKind, kUnitsPerNet> kNetKinds = { UnitKind::PooledAsync, UnitKind::PooledOnly, UnitKind::ExactNow,
                                                               UnitKind::DistanceRule };
    std::vector<std::unique_ptr<nosp::x122::AsyncExactWorker>> workers;
    workers.reserve(nets.size());
    for (std::size_t i = 0; i < nets.size(); ++i) {
        const std::string& net = nets[i].name;
        const std::size_t base = kFirstNetUnit + kUnitsPerNet * i;
        // The worker owns asyncRunners[i]; it starts now and runs in parallel with the frame loop.
        workers.push_back(std::make_unique<nosp::x122::AsyncExactWorker>(std::move(asyncRunners[i]), tree, a.rig, a.unitRadius,
                                                                       nets[i].tau, removable));
        for (std::size_t k = 0; k < kUnitsPerNet; ++k) {
            Unit& un = units[base + k];
            un.kind = kNetKinds[k];
            un.name = UnitNameOf(un.kind, net);
            un.tau = nets[i].tau;
            un.pool = &pools[i];
            un.keep.assign(G, 0);
            un.poolRow.assign(G, 0);
            un.ranges.counts.reserve(G);
            un.ranges.offsets.reserve(G);
            un.bytes = fullBytes; // the masked arms draw from the one shared element buffer
        }
        units[base].worker = workers.back().get();
        units[base].exact.assign(G, 0);
        units[base + 2].runner = exactRunners[i].get();
        units[base + 2].stack.assign(N, 0);
        units[base + 3].budgetFrom = &units[base + 2];
        units[base + 3].scratch.assign(G, 0);
        units[base + 3].dist2.assign(G, 0.0f);
    }

    std::fprintf(stderr, "%s %zu triangles, %zu groups, %zu frames, %zu networks, tree %zu nodes, pool %zu centres\n", kTag,
                 triCount, groupCount, frames.size(), nets.size(), N, pools.empty() ? std::size_t{ 0 } : pools[0].centres);

    // Round bookkeeping and the untimed back-face buffers, all sized here.
    const auto repeats = static_cast<std::size_t>(a.repeats);
    const std::uint32_t rounds = a.warmup + a.repeats;
    std::vector<int> keys(unitCount);
    std::iota(keys.begin(), keys.end(), 0); // one key per unit: the order rule keeps each unit apart from itself
    std::vector<std::size_t> order(unitCount);
    std::vector<std::uint64_t> gpu(unitCount * repeats, 0);
    std::vector<std::uint64_t> sub(unitCount * repeats, 0);
    std::vector<FrameRow> rows(frames.size() * unitCount);
    std::vector<std::uint8_t> viewMask(triCount, 0);
    std::vector<std::uint32_t> backIdx;
    backIdx.reserve(3 * triCount);

    std::mt19937 orderRng(a.orderSeed);
    std::uint64_t adjacent = 0;
    int previous = kNoUnit;
    const auto clock0 = std::chrono::steady_clock::now();

    for (std::size_t f = 0; f < frames.size(); ++f) {
        const PathFrame& pf = frames[f];
        const Camera3D camera = MakeCamera(pf.pos, a.target, a.fovy);

        // Untimed: exact back-face culling at the camera position with the ball veto (idea 121's backface_point rule), the
        // kept triangles' indices written into both resident buffers before this frame's rounds.
        MarkBackfaceRemoval(tris, topo.closedTriangle, pf.pos, 0.0f, viewMask);
        ApplyBallVeto(topo, pf.pos, 0.0f, viewMask);
        backIdx.clear();
        for (std::size_t p = 0; p < triCount; ++p) {
            if (viewMask[layout.order[p]] != 0) continue;
            for (std::size_t c = 0; c < 3; ++c) backIdx.push_back(full.indices[3 * p + c]);
        }
        if (!backIdx.empty()) {
            dynA.Upload(0, backIdx);
            dynB.Upload(0, backIdx);
        }
        for (std::size_t k = 1; k <= 2; ++k) {
            units[k].spec = backIdx.empty() ? DrawSpec{} : WholeSpec(k == 1 ? &dynA : &dynB, static_cast<std::uint32_t>(backIdx.size()));
            units[k].cells = backIdx.size() / 3;
            units[k].trianglesDrawn = backIdx.size() / 3;
            units[k].rangeCount = backIdx.empty() ? 0 : 1;
        }

        // Decisions on the render thread (untimed by the rounds; each is timed inside Decide). The async workers compute while
        // this frame's rounds draw.
        for (Unit& un : units) {
            if (un.kind == UnitKind::PooledAsync || un.kind == UnitKind::PooledOnly || un.kind == UnitKind::ExactNow ||
                un.kind == UnitKind::DistanceRule) {
                Decide(un, static_cast<std::uint32_t>(f), pf.pos, shared);
            }
        }
        for (const auto& w : workers) {
            if (w->Failed()) throw std::runtime_error("async worker stopped: " + w->Error());
        }

        // Rounds: every unit once per round, in idea 80's order. The first warmup rounds are not recorded.
        for (std::uint32_t r = 0; r < rounds; ++r) {
            DrawOrderInto(orderRng, keys, previous, order);
            for (std::size_t k = 0; k < unitCount; ++k) {
                const std::size_t u = order[k];
                if (keys[u] == previous) ++adjacent; // DrawOrderInto keeps this at 0
                previous = keys[u];
                const std::uint64_t submitNs = DrawUnit(target.Get(), camera, units[u].spec, sh, timer, u, a.draws);
                if (r >= a.warmup) sub[u * repeats + (r - a.warmup)] = submitNs;
            }
            nosp::x122::GlFinish();
            if (r >= a.warmup) {
                for (std::size_t u = 0; u < unitCount; ++u) {
                    gpu[u * repeats + (r - a.warmup)] = timer.Elapsed(u) / a.draws; // ns per draw
                }
            }
        }

        for (std::size_t u = 0; u < unitCount; ++u) {
            const Unit& un = units[u];
            FrameRow& row = rows[f * unitCount + u];
            row.frame = pf.frame;
            row.path = pf.path;
            row.unit = u;
            row.cells = un.cells;
            row.triangles = un.trianglesDrawn;
            double subMedian = 0.0;
            double subMin = 0.0;
            MedianMin(std::span<std::uint64_t>(sub.data() + u * repeats, repeats), subMedian, subMin);
            // One draw per frame: the decision of the frame plus the submission of one draw, the same unit as the GPU time.
            row.cpuNs = static_cast<double>(un.decisionNs) + subMedian / static_cast<double>(a.draws);
            MedianMin(std::span<std::uint64_t>(gpu.data() + u * repeats, repeats), row.gpuMedian, row.gpuMin);
            row.age = un.age;
            row.maskId = un.maskId;
            row.differCells = un.differCells;
            row.inferNs = un.inferNs;
            row.source = un.source;
        }
    }

    const double seconds = std::chrono::duration<double>(std::chrono::steady_clock::now() - clock0).count();
    const int powerEnd = nosp::tools::AcLineStatus();
    if (powerEnd != 1 && !a.allowBattery) {
        std::fprintf(stderr, "%s power ended %s; the timings are not reported\n", kTag,
                     powerEnd == 0 ? "on battery" : "unknown");
        return 3;
    }

    // Stop the async threads before the report (the destructors join them; no more requests are sent).
    workers.clear();

    std::string csv = "# nosp_x122_pooled_async v3\n";
    char buf[1024];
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
    std::snprintf(buf, sizeof buf, "# width=%u height=%u fovy=%.9g target=%.9g,%.9g,%.9g rig=%.9g,%.9g,%.9g unit_radius=%.9g\n",
                  a.width, a.height, static_cast<double>(a.fovy), static_cast<double>(a.target.x),
                  static_cast<double>(a.target.y), static_cast<double>(a.target.z), static_cast<double>(a.rig.x),
                  static_cast<double>(a.rig.y), static_cast<double>(a.rig.z), a.unitRadius);
    csv += buf;
    std::snprintf(buf, sizeof buf,
                  "# triangles=%zu groups=%zu frames=%zu net_arms=%zu tree_nodes=%zu pool_centres=%zu async_threads=%zu "
                  "seconds=%.3f\n",
                  triCount, groupCount, frames.size(), nets.size(), N, pools.empty() ? std::size_t{ 0 } : pools[0].centres,
                  nets.size(), seconds);
    csv += buf;
    std::snprintf(buf, sizeof buf, "# pool_bytes=%llu tree_bytes=%llu full_mesh_bytes=%llu\n",
                  static_cast<unsigned long long>(poolBytesTotal),
                  static_cast<unsigned long long>(nosp::x122::TreeBytes(tree)),
                  static_cast<unsigned long long>(fullBytes));
    csv += buf;
    for (const Unit& un : units) {
        csv += "# bytes_" + un.name + "=" + std::to_string(un.bytes) + "\n";
    }
    csv += "# source: full = whole mesh, backface = exact back-face culling at the camera point (the baseline), pooled = pooled "
           "mask, exact = the exact mask in use (pooled_async: the latest one of this path; exact_now: this frame's), rule = the "
           "budget-matched distance rule.\n";
    csv += "# cpu_ns: render thread decision plus the median submission of one draw, ns. gpu_ns: GL_TIME_ELAPSED per draw, median "
           "and minimum over the timed rounds.\n"
           "# mask_id: 63-bit FNV-1a of the exact mask in use, -1 none. differ_cells: cells where that mask differs from this "
           "frame's pooled mask. inference_ns: computation time of the exact mask in use, -1 none.\n"
           "# cells_drawn: groups for the masked arms, triangles for the back-face arms.\n";
    csv += "frame,path,arm,source,cells_drawn,triangles_drawn,age,mask_id,differ_cells,inference_ns,cpu_ns,gpu_ns_median,"
           "gpu_ns_min,"
           "resident_bytes\n";
    for (const FrameRow& row : rows) {
        const Unit& un = units[row.unit];
        std::snprintf(buf, sizeof buf, "%u,%u,%s,%s,%zu,%zu,%lld,%lld,%zu,%lld,%.3f,%.3f,%.3f,%llu\n", row.frame, row.path,
                      un.name.c_str(), row.source, row.cells, row.triangles, static_cast<long long>(row.age),
                      static_cast<long long>(row.maskId), row.differCells, static_cast<long long>(row.inferNs), row.cpuNs,
                      row.gpuMedian, row.gpuMin, static_cast<unsigned long long>(un.bytes));
        csv += buf;
    }

    if (!WriteText(a.outPrefix + "_frames.csv", csv)) return 1;
    std::fprintf(stderr, "%s done: %zu frames, %zu rows, renderer %s, adjacent %llu\n", kTag, frames.size(), rows.size(),
                 renderer.c_str(), static_cast<unsigned long long>(adjacent));
    return 0;
}

// ---- self-check (no window, no GL, no network) ---------------------------------------------------------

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

    // The net arm parser: accepted forms, and the rejected ones, including drive-letter paths.
    NetArmSpec spec;
    std::string err;
    expect(ParseNetSpec("a=C:/tmp/x.onnx:0.25", spec, err) && spec.name == "a" && spec.onnxPath == "C:/tmp/x.onnx" &&
               spec.tau == 0.25f,
           "NAME=ONNXPATH:TAU keeps a drive-letter path and reads tau after the last colon");
    expect(!ParseNetSpec("b=x.onnx", spec, err), "a net arm without a tau is rejected");
    expect(!ParseNetSpec("c=x.onnx:", spec, err), "a net arm with an empty tau is rejected");
    expect(!ParseNetSpec("d=x.onnx:abc", spec, err), "a net arm with a non-number tau is rejected");
    expect(!ParseNetSpec("full=x.onnx:0.5", spec, err), "the reserved name full is rejected");
    expect(!ParseNetSpec("full_b=x.onnx:0.5", spec, err), "the reserved name full_b is rejected");
    expect(!ParseNetSpec("bad name=x.onnx:0.5", spec, err), "a name with a space is rejected");

    // The pool parser: NAME=PATH, split at the first '=', the path may hold colons.
    PoolArmSpec pool;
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

    // The camera row of the network: unit(camera - rig), log(|camera - rig| / unit), 1.0.
    std::array<float, nosp::x122::kCameraFeatures> row{};
    nosp::x122::CameraFeatures(Vector3{ 2.0f, 0.0f, 0.0f }, Vector3{ 0.0f, 0.0f, 0.0f }, 1.0, row);
    expect(std::fabs(row[0] - 1.0f) < 1e-6f && std::fabs(row[1]) < 1e-6f && std::fabs(row[2]) < 1e-6f &&
               std::fabs(row[3] - static_cast<float>(std::log(2.0))) < 1e-6f && row[4] == 1.0f,
           "the camera row is (unit direction, log(distance / unit), 1)");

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

    // The pool, the walk, the mask record, the distance rule and the handoff slot (single-threaded; see x122_pool.cpp).
    failures += nosp::x122::PoolSelfCheck(kTag);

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
        std::vector<NetArmSpec> nets;
        for (const std::string& text : args.netSpecs) {
            NetArmSpec spec;
            std::string err;
            if (!ParseNetSpec(text, spec, err)) {
                std::fprintf(stderr, "%s %s\n", kTag, err.c_str());
                return 2;
            }
            for (const NetArmSpec& other : nets) {
                if (other.name == spec.name) {
                    std::fprintf(stderr, "%s duplicate net arm name %s\n", kTag, spec.name.c_str());
                    return 2;
                }
            }
            nets.push_back(std::move(spec));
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
        // One pool per network and one network per pool, by name.
        if (pools.size() != nets.size()) {
            std::fprintf(stderr, "%s %zu --pool but %zu --onnx-arm: each network needs exactly one pool of its name\n", kTag,
                         pools.size(), nets.size());
            return 2;
        }
        const std::span<const Triangle> tris{ mesh.mesh.triangles };
        return Run(args, tris, nets, pools);
    } catch (const std::exception& e) {
        std::fprintf(stderr, "%s %s\n", kTag, e.what());
        return 2;
    }
}
