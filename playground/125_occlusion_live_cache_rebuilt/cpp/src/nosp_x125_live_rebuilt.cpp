// nosp_x125_live_rebuilt - idea 125 (occlusion live cache, rebuilt): GPU draw time of a camera path under three kinds of arm, all
// drawn from ONE shared vertex and element buffer (idea 121's one mesh, its triangles ordered by idea 79's groups):
//   full, full_b       the full mesh (an A/A pair, two separate uploads)
//   --net-arm          idea 100's camera network (one per seed), behind a ball cache: a HIT is a camera inside a stored ball;
//                      a MISS runs the network ONCE on the camera's five features, walks idea 100's tree with its tau, and
//                      writes the kept cells' draw ranges into the slot. Nothing is rebuilt or uploaded.
//   --fixed-arm        constant (one fixed mask from the flow, no cache) and all_cells (every cell, through the same multi-draw)
// Plan: .ignore/implementation/plan_occlusion_live_cache_rebuilt.md, section 3. Geometry (topology, groups): idea 79's sources and
// the GL helpers of idea 121, compiled by path, never copied. The camera network is idea 100's graph, run through onnxruntime.
//
//   nosp_x125_live_rebuilt --self-check
//   nosp_x125_live_rebuilt [--mesh OBJ] --max-group N --target x,y,z --unit-radius X --covering-radius-rad X --margin X
//                        --live-radius-scale X --cache-slots N --tree CSV --removable BIN --path CSV --out PREFIX
//                        --width W --height H --fovy F --warmup W --repeats R --draws N --order-seed S
//                        [--net-arm NAME=ONNXPATH:TAU]... [--fixed-arm NAME=constant:MASKPATH]... [--fixed-arm NAME=all_cells]...
//                        [--no-discrete] [--allow-battery]
//
// --tree CSV: a header line left,right,group, then one row per tree node (breadth-first, children after their parent; left -1 for
// a leaf, group the group index of a leaf and -1 for an inner node), as idea 100's tree. --removable BIN: one byte per group,
// 1 = the group may be dropped (idea 79's removable flag). --path CSV: a header with the columns frame,path,x,y,z.
//
// Writes PREFIX_frames.csv with columns frame,path,arm,hit,kept_ranges,kept_triangles,features_ns,infer_ns,walk_mask_ns,upload_ns,
// lookup_ns,cpu_ns,gpu_ns_median,gpu_ns_min. cpu_ns is the SUM of the phase timers of the frame's first timed round: lookup_ns on
// every frame, and on a miss features_ns, infer_ns, walk_mask_ns and upload_ns (the copy into the slot and a GL wait). The header
// carries the guard counts per net arm (misses, distinct masks, misses that kept every cell, misses that dropped every removable
// cell). Exit codes: 0 ok, 1 write failure, 2 usage or input error, 3 not on AC power without --allow-battery.
//
// ZERO ALLOCATION IN THE TIMED LOOP (audit CPP-01): every buffer (the cache tables, the mask and range scratch, the tree walk
// scratch, the frame rows, the per-miss hash list, the timer queries) is sized before the loop. The loop is marked by
// "[timed-loop begin]" and "[timed-loop end]"; the test tests/test_live_rebuilt.py greps that span for allocating calls. The
// ONNX session's own internal allocations are not ours and are not measured here. [ambigious] [need revision]
//
// Rounds: each frame runs W warm-up rounds, then R timed rounds, every unit once per round in idea 80's order (one std::mt19937
// stream seeded by --order-seed, redrawn until no unit is drawn twice in a row, including across rounds). The warm-up rounds of a
// net arm draw the range it last bound (the full mesh before its first miss) and do no cache work, so the first timed round is the
// frame's real lookup. Before the timed loop: one untimed network run and one untimed miss per net arm, then the cache is cleared
// (audit INFER-03). [ambigious] [need revision]: the GL wait around the lookup (drain before, wait after the copy) follows idea 99.
//
// --no-discrete only records the request in the header. The discrete-GPU exports are compiled in (NOSP_X125_DISCRETE_EXPORTS, set
// by CMake), and the driver reads them when the exe starts, so this binary cannot drop them at run time.

#include "x79_contract.hpp"

#include "x121_gl.hpp"
#include "x125_cache.hpp"
#include "x125_camera_net.hpp"
#include "x125_layout.hpp"

#include "PowerStatus.hpp"
#include "nosp/render/MeshAsset.hpp"
#include "nosp/spatial/DatasetProvenance.hpp"

#include "raylib.h"
#include "rlgl.h"

#include "onnxruntime_cxx_api.h"

#include <algorithm>
#include <array>
#include <chrono>
#include <cmath>
#include <cstddef>
#include <cstdint>
#include <cstdio>
#include <cstdlib>
#include <exception>
#include <filesystem>
#include <fstream>
#include <initializer_list>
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

// Hybrid-graphics hints, as idea 121: read by the NVIDIA and AMD drivers when the exe starts.
#if !defined(NOSP_X125_DISCRETE_EXPORTS)
#define NOSP_X125_DISCRETE_EXPORTS 0
#endif
#if NOSP_X125_DISCRETE_EXPORTS && defined(_WIN32)
extern "C" {
__declspec(dllexport) unsigned long NvOptimusEnablement = 1;
__declspec(dllexport) int AmdPowerXpressRequestHighPerformance = 1;
}
constexpr int kDiscreteExportsCompiled = 1;
#else
constexpr int kDiscreteExportsCompiled = 0;
#endif

namespace {

constexpr const char* kTag = "[x125_live_rebuilt]";
constexpr int kNoUnit = -3;          // no unit was drawn before this round
constexpr int kMaxOrderDraws = 10000;
constexpr std::uint32_t kMaxSide = 8192;
constexpr std::size_t kFirstLive = 2; // units 0 and 1 are full and full_b; the arms follow
constexpr double kPi = 3.14159265358979323846;

using Clock = std::chrono::steady_clock;

std::uint64_t NsSince(Clock::time_point t0) {
    return static_cast<std::uint64_t>(std::chrono::duration_cast<std::chrono::nanoseconds>(Clock::now() - t0).count());
}

// ---- arguments -----------------------------------------------------------------------------------------

enum class ArmKind { Net, Constant, AllCells };

/// One --net-arm (NAME=ONNXPATH:TAU) or --fixed-arm (NAME=constant:MASKPATH, NAME=all_cells).
struct ArmSpec {
    std::string name;
    ArmKind kind = ArmKind::Net;
    std::string path; ///< net: the ONNX model; constant: the mask file
    float tau = 0.0f; ///< net only
};

struct Args {
    bool selfCheck = false;
    bool noDiscrete = false;
    bool allowBattery = false;
    std::set<std::string> given; ///< every value flag that appeared, for the required-argument checks
    std::string meshPath;
    std::string treePath;
    std::string removablePath;
    std::string pathCsv;
    std::string outPrefix;
    Vector3 target{};
    std::uint32_t maxGroup = 0;
    std::uint32_t width = 1024;
    std::uint32_t height = 1024;
    float fovy = 0.0f;
    std::uint32_t warmup = 0;
    std::uint32_t repeats = 0;
    std::uint32_t draws = 0;
    std::uint32_t orderSeed = 0;
    std::uint32_t cacheSlots = 512;
    double unitRadius = 0.0;
    double coveringRad = 0.0;
    double margin = 0.0;
    double liveScale = 1.0;
    std::vector<std::string> netSpecs;
    std::vector<std::string> fixedSpecs;
};

void Usage() {
    std::fprintf(stderr,
                 "usage: nosp_x125_live_rebuilt --self-check\n"
                 "       nosp_x125_live_rebuilt [--mesh OBJ] --max-group N --target x,y,z --unit-radius X\n"
                 "                        --covering-radius-rad X --margin X [--live-radius-scale X] [--cache-slots N]\n"
                 "                        --tree CSV --removable BIN --path CSV --out PREFIX [--width W] [--height H]\n"
                 "                        --fovy F --warmup W --repeats R --draws N --order-seed S\n"
                 "                        [--net-arm NAME=ONNXPATH:TAU]... [--fixed-arm NAME=constant:MASKPATH]...\n"
                 "                        [--fixed-arm NAME=all_cells]... [--no-discrete] [--allow-battery]\n"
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

bool SetArg(const std::string& flag, const std::string& v, Args& a) {
    if (flag == "--mesh") { a.meshPath = v; return true; }
    if (flag == "--tree") { a.treePath = v; return true; }
    if (flag == "--removable") { a.removablePath = v; return true; }
    if (flag == "--path") { a.pathCsv = v; return true; }
    if (flag == "--out") { a.outPrefix = v; return true; }
    if (flag == "--net-arm") { a.netSpecs.push_back(v); return true; }
    if (flag == "--fixed-arm") { a.fixedSpecs.push_back(v); return true; }
    if (flag == "--target") return ParseVec3(v, a.target) || Bad(flag, "x,y,z with three finite values");
    if (flag == "--fovy") {
        float f = 0.0f;
        if (!ParseFloat(v, f) || !(f > 0.0f)) return Bad(flag, "a finite value > 0");
        a.fovy = f;
        return true;
    }
    if (flag == "--unit-radius" || flag == "--covering-radius-rad" || flag == "--margin" || flag == "--live-radius-scale") {
        double d = 0.0;
        if (!ParseDouble(v, d)) return Bad(flag, "a finite number");
        if (flag == "--unit-radius") {
            if (!(d > 0.0)) return Bad(flag, "a value > 0");
            a.unitRadius = d;
        } else if (flag == "--covering-radius-rad") {
            if (!(d > 0.0 && d < kPi)) return Bad(flag, "a value in (0, pi)");
            a.coveringRad = d;
        } else if (flag == "--margin") {
            if (!(d >= 0.0)) return Bad(flag, "a value >= 0");
            a.margin = d;
        } else {
            if (!(d > 0.0)) return Bad(flag, "a value > 0");
            a.liveScale = d;
        }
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
    else if (flag == "--cache-slots") a.cacheSlots = u;
    else if (flag == "--width") {
        if (u > kMaxSide) return Bad(flag, "an integer in 1..8192");
        a.width = u;
    } else if (flag == "--height") {
        if (u > kMaxSide) return Bad(flag, "an integer in 1..8192");
        a.height = u;
    } else {
        return Bad(flag, "a known flag");
    }
    return true;
}

bool ParseArgs(int argc, char** argv, Args& a) {
    static const char* const kValueFlags[] = {
        "--mesh", "--tree", "--removable", "--path", "--out", "--net-arm", "--fixed-arm", "--target", "--fovy", "--unit-radius",
        "--covering-radius-rad", "--margin", "--live-radius-scale", "--max-group", "--width", "--height", "--warmup",
        "--repeats", "--draws", "--order-seed", "--cache-slots"};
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
    if (a.draws < 1) return Bad("--draws", "an integer >= 1 (draws per timer query)");
    bool ok = true;
    for (const char* f : {"--max-group", "--target", "--unit-radius", "--covering-radius-rad", "--margin", "--tree",
                          "--removable", "--path", "--out", "--fovy", "--warmup", "--repeats", "--draws", "--order-seed"}) {
        ok = Need(a, f) && ok;
    }
    return ok;
}

// NAME is [A-Za-z0-9_.-]+ and not one of the reserved units (full, full_b).
bool NameIsValid(const std::string& name) {
    return !name.empty() && name != "full" && name != "full_b" &&
           std::all_of(name.begin(), name.end(), [](char c) {
               return (c >= 'a' && c <= 'z') || (c >= 'A' && c <= 'Z') || (c >= '0' && c <= '9') || c == '_' ||
                      c == '-' || c == '.';
           });
}

// NAME=ONNXPATH:TAU. The tau is read after the LAST colon, so a drive-letter path (C:/...) is kept whole.
bool ParseNetSpec(const std::string& text, ArmSpec& spec, std::string& err) {
    const std::size_t eq = text.find('=');
    if (eq == std::string::npos || !NameIsValid(text.substr(0, eq))) {
        err = "--net-arm needs NAME=ONNXPATH:TAU (NAME: [A-Za-z0-9_.-]+, not full or full_b): " + text;
        return false;
    }
    const std::string rest = text.substr(eq + 1);
    const std::size_t colon = rest.rfind(':');
    float tau = 0.0f;
    if (colon == std::string::npos || colon == 0 || !ParseFloat(rest.substr(colon + 1), tau)) {
        err = "--net-arm needs NAME=ONNXPATH:TAU with a finite TAU: " + text;
        return false;
    }
    spec = ArmSpec{};
    spec.name = text.substr(0, eq);
    spec.kind = ArmKind::Net;
    spec.path = rest.substr(0, colon);
    spec.tau = tau;
    return true;
}

// NAME=constant:MASKPATH or NAME=all_cells.
bool ParseFixedSpec(const std::string& text, ArmSpec& spec, std::string& err) {
    const std::size_t eq = text.find('=');
    if (eq == std::string::npos || !NameIsValid(text.substr(0, eq))) {
        err = "--fixed-arm needs NAME=constant:MASKPATH or NAME=all_cells: " + text;
        return false;
    }
    const std::string kind = text.substr(eq + 1);
    spec = ArmSpec{};
    spec.name = text.substr(0, eq);
    if (kind == "all_cells") {
        spec.kind = ArmKind::AllCells;
        return true;
    }
    if (kind.rfind("constant:", 0) == 0 && kind.size() > std::string("constant:").size()) {
        spec.kind = ArmKind::Constant;
        spec.path = kind.substr(std::string("constant:").size());
        return true;
    }
    err = "--fixed-arm needs NAME=constant:MASKPATH or NAME=all_cells: " + text;
    return false;
}

bool BuildSpecs(const Args& a, std::vector<ArmSpec>& specs) {
    for (const std::string& text : a.netSpecs) {
        ArmSpec s;
        std::string err;
        if (!ParseNetSpec(text, s, err)) {
            std::fprintf(stderr, "%s %s\n", kTag, err.c_str());
            return false;
        }
        specs.push_back(s);
    }
    for (const std::string& text : a.fixedSpecs) {
        ArmSpec s;
        std::string err;
        if (!ParseFixedSpec(text, s, err)) {
            std::fprintf(stderr, "%s %s\n", kTag, err.c_str());
            return false;
        }
        specs.push_back(s);
    }
    for (std::size_t i = 0; i < specs.size(); ++i) {
        for (std::size_t j = 0; j < i; ++j) {
            if (specs[i].name == specs[j].name) {
                std::fprintf(stderr, "%s duplicate arm name %s\n", kTag, specs[i].name.c_str());
                return false;
            }
        }
    }
    return true;
}

// ---- inputs --------------------------------------------------------------------------------------------

/// One row of --path: the frame number, the path id and the camera position of that frame.
struct PathFrame {
    std::uint32_t frame = 0;
    std::uint32_t path = 0;
    Vector3 pos{};
};

bool ParseU32Field(const std::string& s, std::uint32_t& out) { return ParseU32(Trim(s), out); }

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
        if (!ParseU32Field(cols[col[0]], pf.frame) || !ParseU32Field(cols[col[1]], pf.path) ||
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

/// idea 100's tree: the arrays of node_core.Tree, breadth-first, read from the flow's CSV.
struct TreeData {
    std::vector<std::int32_t> left;
    std::vector<std::int32_t> right;
    std::vector<std::int32_t> group;
};

bool ReadTree(const std::string& path, TreeData& tree, std::string& err) {
    std::ifstream in(path);
    if (!in) {
        err = "cannot open tree CSV " + path;
        return false;
    }
    std::string line;
    bool headerRead = false;
    while (std::getline(in, line)) {
        const std::string t = Trim(line);
        if (t.empty() || t[0] == '#') continue;
        if (!headerRead) {
            if (t != "left,right,group") {
                err = "tree CSV " + path + " must start with the header left,right,group";
                return false;
            }
            headerRead = true;
            continue;
        }
        const std::vector<std::string> cols = Split(t, ',');
        if (cols.size() != 3) {
            err = "tree CSV " + path + ": a row has " + std::to_string(cols.size()) + " columns, not 3";
            return false;
        }
        std::array<long long, 3> v{};
        for (std::size_t c = 0; c < 3; ++c) {
            char* end = nullptr;
            const std::string f = Trim(cols[c]);
            v[c] = std::strtoll(f.c_str(), &end, 10);
            if (end == f.c_str() || *end != '\0') {
                err = "tree CSV " + path + ": bad row " + t;
                return false;
            }
        }
        tree.left.push_back(static_cast<std::int32_t>(v[0]));
        tree.right.push_back(static_cast<std::int32_t>(v[1]));
        tree.group.push_back(static_cast<std::int32_t>(v[2]));
    }
    const std::size_t n = tree.left.size();
    if (n == 0) {
        err = "tree CSV " + path + " has no nodes";
        return false;
    }
    for (std::size_t k = 0; k < n; ++k) {
        const bool leaf = tree.left[k] < 0;
        if (leaf) {
            if (tree.right[k] >= 0 || tree.group[k] < 0) {
                err = "tree CSV " + path + ": node " + std::to_string(k) + " is a leaf with bad children or group";
                return false;
            }
            continue;
        }
        const auto inRange = [n, k](std::int32_t c) { return c > static_cast<std::int32_t>(k) && static_cast<std::size_t>(c) < n; };
        if (!inRange(tree.left[k]) || !inRange(tree.right[k]) || tree.group[k] != -1) {
            err = "tree CSV " + path + ": node " + std::to_string(k) + " is an inner node with bad children (ids must follow it)";
            return false;
        }
    }
    return true;
}

bool ReadBytes(const std::string& path, std::vector<std::uint8_t>& out, std::string& err) {
    std::ifstream in(path, std::ios::binary);
    if (!in) {
        err = "cannot open " + path;
        return false;
    }
    out.assign((std::istreambuf_iterator<char>(in)), std::istreambuf_iterator<char>());
    for (const std::uint8_t b : out) {
        if (b > 1) {
            err = path + " holds a byte that is not 0 or 1";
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

// ---- order (idea 80's rule, as idea 121; the storage is the caller's, so the frame loop allocates nothing) -------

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

/// Median and minimum of the GPU samples of one unit, in place (sorts \p samples; nanoseconds per draw, no scaling).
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

/// FNV-1a over a mask (the identity of a miss's mask, for the distinct-masks guard). Runs outside the phase timers.
std::uint64_t Fnv1a(std::span<const std::uint8_t> bytes) noexcept {
    std::uint64_t h = 1469598103934665603ULL;
    for (const std::uint8_t b : bytes) {
        h ^= b;
        h *= 1099511628211ULL;
    }
    return h;
}

// ---- raylib and GL owners (created after the inputs, destroyed before CloseWindow) ---------------------

/// Hidden window with a current GL context. Its destructor is the last resource released.
class RaylibWindow {
public:
    RaylibWindow(int width, int height) {
        SetConfigFlags(FLAG_WINDOW_HIDDEN);
        InitWindow(width, height, "nosp_x125_live_rebuilt");
    }
    ~RaylibWindow() {
        if (IsWindowReady()) CloseWindow();
    }
    RaylibWindow(const RaylibWindow&) = delete;
    RaylibWindow& operator=(const RaylibWindow&) = delete;
};

/// The offscreen colour target every draw renders into (strict RAII: UnloadRenderTexture while the window is alive).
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
    nosp::x121::GlBufferApi api{};
};

/// What one unit draws from the shared element buffer: one glDrawElements of \p count indices, or (multi) one
/// glMultiDrawElements over \p ranges ranges. A unit with nothing to draw has no work.
struct Bound {
    bool multi = false;
    const nosp::x121::GpuIndexBuffer* buffer = nullptr;
    std::uint32_t count = 0;
    const int* counts = nullptr;
    const void* const* offsets = nullptr;
    int ranges = 0;
    std::size_t kept = 0; ///< triangles the unit draws
};

/// The cost of the miss phases of one frame and arm, in ns (lookup on every frame, the rest on a miss only).
struct Phases {
    std::uint64_t lookup = 0;
    std::uint64_t features = 0;
    std::uint64_t infer = 0;
    std::uint64_t walk = 0;
    std::uint64_t upload = 0;
};

/// One live arm: a net arm's ball cache and camera network, or a fixed arm's one range table. Owns no GL buffer: every arm draws
/// the one shared element buffer.
struct LiveArm {
    LiveArm(std::string armName, ArmKind kind, double tau, std::size_t slots, std::size_t groups, std::size_t frames)
        : name(std::move(armName)),
          kind(kind),
          tau(tau),
          cache(slots, groups),
          fixedCounts(groups, 0),
          fixedOffsets(groups, nullptr),
          hashes(frames, 0) {}

    std::string name;
    ArmKind kind = ArmKind::Net;
    double tau = 0.0;
    nosp::x125::BallCache cache;                    ///< net only (slots may be 0 for a fixed arm)
    std::unique_ptr<nosp::x125::CameraNet> net;     ///< net only
    std::vector<int> fixedCounts;                   ///< fixed only: the range table of the arm's mask
    std::vector<const void*> fixedOffsets;          ///< fixed only
    int fixedRanges = 0;
    std::size_t fixedKept = 0;
    std::uint64_t hits = 0;
    std::uint64_t misses = 0;
    std::uint64_t allKeptMisses = 0;
    std::uint64_t removableDroppedMisses = 0;
    std::vector<std::uint64_t> hashes;              ///< one mask hash per miss, reserved to the frame count
    std::size_t hashCount = 0;
};

/// The read-only inputs of the miss path, plus its scratch (all sized once, before the loop).
struct MissContext {
    nosp::x125::Layout layout;
    std::vector<std::uint8_t> removable;
    std::vector<std::int32_t> left;
    std::vector<std::int32_t> right;
    std::vector<std::int32_t> group;
    std::size_t nodes = 0;
    std::size_t groups = 0;
    std::size_t removableCount = 0;
    Vector3 rig{};
    double unitRadius = 1.0;
    double coveringRad = 0.0;
    double margin = 0.0;
    double liveScale = 1.0;
    std::vector<std::uint8_t> keptGroup; ///< G: the walk's kept groups
    std::vector<std::uint8_t> tested;    ///< N: the walk's tested nodes
    std::vector<std::uint8_t> mask;      ///< G: 1 = draw the cell (kept or non-removable)
    std::vector<int> scratchCounts;      ///< G: the range table of the mask, before the copy into the slot
    std::vector<const void*> scratchOffsets;
};

/// The result of one lookup or miss.
struct MissOut {
    bool hit = false;
    int slot = -1;
};

/// The cache work of one net arm for one camera: the lookup (every frame) and, on a miss, the network, the walk and the copy of
/// the range table into the slot. Each phase has its own clock, so the phases sum to the frame's cpu time. Allocates nothing.
bool LookupOrMiss(MissContext& c, LiveArm& arm, Vector3 eye, Phases& ph, MissOut& out) {
    ph = Phases{};
    auto t0 = Clock::now();
    const int found = arm.cache.Find(eye.x, eye.y, eye.z);
    ph.lookup = NsSince(t0);
    if (found >= 0) {
        out.hit = true;
        out.slot = found;
        return true;
    }
    out.hit = false;
    const int s = arm.cache.Victim();
    if (s < 0) throw std::runtime_error("the ball cache has no slot");
    const double dx = static_cast<double>(eye.x) - static_cast<double>(c.rig.x);
    const double dy = static_cast<double>(eye.y) - static_cast<double>(c.rig.y);
    const double dz = static_cast<double>(eye.z) - static_cast<double>(c.rig.z);
    const double radius = nosp::x125::BallRadius(std::sqrt(dx * dx + dy * dy + dz * dz), c.coveringRad, c.margin, c.liveScale);

    t0 = Clock::now();
    if (!nosp::x125::CameraFeatures(eye.x, eye.y, eye.z, c.rig.x, c.rig.y, c.rig.z, c.unitRadius, arm.net->Features())) {
        throw std::runtime_error("a camera lies at the rig centre, which has no direction");
    }
    ph.features = NsSince(t0);

    t0 = Clock::now();
    arm.net->Run();
    ph.infer = NsSince(t0);

    t0 = Clock::now();
    nosp::x125::WalkTree(arm.net->Probs(), c.nodes, arm.tau, c.left.data(), c.right.data(), c.group.data(), c.tested.data(),
                         c.keptGroup.data(), c.groups);
    for (std::size_t g = 0; g < c.groups; ++g) {
        c.mask[g] = (c.keptGroup[g] != 0 || c.removable[g] == 0) ? 1 : 0;
    }
    std::size_t keptTriangles = 0;
    const int n = nosp::x125::FillRanges(c.mask, c.layout.groups, c.scratchCounts.data(), c.scratchOffsets.data(), keptTriangles);
    ph.walk = NsSince(t0);

    // The upload of the miss: the range table is copied into the slot (host memory; glMultiDrawElements takes host arrays of
    // counts and offsets, so no GPU buffer is written), then the GL wait that closes the miss, as idea 99's.
    t0 = Clock::now();
    std::copy_n(c.scratchCounts.data(), static_cast<std::size_t>(n), arm.cache.Counts(s));
    std::copy_n(c.scratchOffsets.data(), static_cast<std::size_t>(n), arm.cache.Offsets(s));
    arm.cache.Store(s, eye.x, eye.y, eye.z, radius, n, keptTriangles);
    nosp::x121::GlFinish();
    ph.upload = NsSince(t0);

    out.slot = s;
    return false;
}

/// Untimed bookkeeping of one miss (after its phases are read): the guard counts and the mask hash of the arm.
void BookkeepMiss(MissContext& c, LiveArm& arm) {
    std::size_t kept = 0;
    std::size_t removableKept = 0;
    for (std::size_t g = 0; g < c.groups; ++g) {
        kept += c.mask[g];
        if (c.keptGroup[g] != 0 && c.removable[g] != 0) ++removableKept;
    }
    ++arm.misses;
    if (kept == c.groups) ++arm.allKeptMisses;
    if (c.removableCount > 0 && removableKept == 0) ++arm.removableDroppedMisses;
    if (arm.hashCount < arm.hashes.size()) arm.hashes[arm.hashCount++] = Fnv1a(c.mask);
}

/// \p draws consecutive draws of \p bound (the shared element buffer, identity transform, raylib's default shader) inside ONE timer
/// query, into the offscreen target, as idea 121's DrawUnit. Allocates nothing.
void DrawBound(RenderTexture2D target, const Camera3D& camera, const Bound& bound, const ShaderRefs& sh,
               nosp::x121::GpuDrawTimer& timer, std::size_t query, std::uint32_t draws) {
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
    const bool work = bound.multi ? bound.ranges > 0 : bound.count > 0;
    timer.Begin(query);
    if (work) {
        for (std::uint32_t d = 0; d < draws; ++d) {
            if (bound.multi) {
                bound.buffer->MultiDraw(bound.counts, bound.offsets, bound.ranges);
            } else {
                bound.buffer->Draw(0, bound.count);
            }
        }
    }
    timer.End();
    rlDisableShader();
    EndMode3D();
    EndTextureMode();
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

struct FrameRow {
    std::uint32_t frame = 0;
    std::uint32_t path = 0;
    std::size_t unit = 0;
    std::uint8_t hit = 0;
    int keptRanges = 0;
    std::size_t keptTriangles = 0;
    Phases ph{};
    std::uint64_t cpuNs = 0;
    double gpuMedian = 0.0;
    double gpuMin = 0.0;
};

// ---- the run -------------------------------------------------------------------------------------------

int Run(const Args& a, std::span<const Triangle> tris, const TreeData& tree, const std::vector<std::uint8_t>& removable,
        const std::vector<ArmSpec>& specs) {
    const std::size_t triCount = tris.size();
    const Topology topo = AnalyseTopology(tris);
    const Groups groups = BuildGroups(tris, topo, a.maxGroup);
    const std::size_t groupCount = groups.desc.size();
    const nosp::x125::Layout layout = nosp::x125::BuildLayout(groups);
    const std::size_t nodeCount = tree.left.size();
    if (removable.size() != groupCount) {
        std::fprintf(stderr, "%s removable has %zu cells, the mesh has %zu groups\n", kTag, removable.size(), groupCount);
        return 2;
    }
    for (std::size_t k = 0; k < nodeCount; ++k) {
        if (tree.left[k] < 0 && static_cast<std::size_t>(tree.group[k]) >= groupCount) {
            std::fprintf(stderr, "%s tree node %zu names group %d, the mesh has %zu\n", kTag, k, tree.group[k], groupCount);
            return 2;
        }
    }

    std::string err;
    std::vector<PathFrame> frames;
    if (!ReadPathCsv(a.pathCsv, frames, err)) {
        std::fprintf(stderr, "%s %s\n", kTag, err.c_str());
        return 2;
    }
    for (const ArmSpec& s : specs) {
        if (s.kind == ArmKind::Net && !std::filesystem::exists(s.path)) {
            std::fprintf(stderr, "%s net arm %s: no model at %s\n", kTag, s.name.c_str(), s.path.c_str());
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
        std::fprintf(stderr, "%s note: --no-discrete only records the request; this exe still exports the discrete-GPU hints\n",
                     kTag);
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
    const std::string renderer = nosp::x121::GlString(nosp::x121::kGlRenderer);
    const std::string vendor = nosp::x121::GlString(nosp::x121::kGlVendor);
    std::fprintf(stderr, "%s renderer: %s\n", kTag, renderer.c_str());

    ShaderRefs sh;
    if (!nosp::x121::LoadGlBufferApi(sh.api, err)) {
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

    const std::size_t unitCount = kFirstLive + specs.size();
    nosp::x121::GpuDrawTimer timer;
    if (!timer.Init(unitCount, err)) {
        std::fprintf(stderr, "%s %s\n", kTag, err.c_str());
        return 2;
    }

    // The one shared mesh: welded once in idea 79's group order. vboA and fullA are the shared buffers of every arm; vboB and
    // fullB are the A/A control's own upload (full_b).
    nosp::x125::IndexedMesh full; // idea 125's copy of idea 121's IndexedMesh (x125_layout.hpp)
    full.positions.reserve(9 * triCount);
    full.indices.reserve(3 * triCount);
    nosp::x125::WeldTriangles(tris, layout.order, full);
    nosp::x121::GpuVertexBuffer vboA;
    nosp::x121::GpuVertexBuffer vboB;
    nosp::x121::GpuIndexBuffer fullA;
    nosp::x121::GpuIndexBuffer fullB;
    if (!vboA.Create(sh.api, full.positions.data(), full.positions.size(), err) ||
        !vboB.Create(sh.api, full.positions.data(), full.positions.size(), err) ||
        !fullA.Create(sh.api, vboA, full.indices.size(), full.indices.data(), false, err) ||
        !fullB.Create(sh.api, vboB, full.indices.size(), full.indices.data(), false, err)) {
        std::fprintf(stderr, "%s %s\n", kTag, err.c_str());
        return 2;
    }
    const std::uint64_t meshBytes = static_cast<std::uint64_t>(full.positions.size() * sizeof(float) +
                                                              full.indices.size() * sizeof(std::uint32_t));

    Ort::Env env(ORT_LOGGING_LEVEL_WARNING, "nosp_x125_live_rebuilt");
    Ort::MemoryInfo memInfo = Ort::MemoryInfo::CreateCpu(OrtArenaAllocator, OrtMemTypeDefault);

    MissContext c;
    c.layout = layout;
    c.removable = removable;
    c.left = tree.left;
    c.right = tree.right;
    c.group = tree.group;
    c.nodes = nodeCount;
    c.groups = groupCount;
    c.removableCount = static_cast<std::size_t>(std::count(removable.begin(), removable.end(), std::uint8_t{ 1 }));
    c.rig = a.target;
    c.unitRadius = a.unitRadius;
    c.coveringRad = a.coveringRad;
    c.margin = a.margin;
    c.liveScale = a.liveScale;
    c.keptGroup.assign(groupCount, 0);
    c.tested.assign(nodeCount, 0);
    c.mask.assign(groupCount, 0);
    c.scratchCounts.assign(groupCount, 0);
    c.scratchOffsets.assign(groupCount, nullptr);

    // The arms: the net arms open their model (session and tensors bound, one untimed run); the fixed arms build their range
    // table once, from their mask file or all cells.
    std::vector<std::unique_ptr<LiveArm>> arms;
    arms.reserve(specs.size());
    for (const ArmSpec& s : specs) {
        const std::size_t slots = s.kind == ArmKind::Net ? a.cacheSlots : 0;
        auto arm = std::make_unique<LiveArm>(s.name, s.kind, static_cast<double>(s.tau), slots, groupCount, frames.size());
        if (s.kind == ArmKind::Net) {
            arm->net = std::make_unique<nosp::x125::CameraNet>();
            if (!arm->net->Open(env, memInfo, s.path, nodeCount, err)) {
                std::fprintf(stderr, "%s net arm %s: %s\n", kTag, s.name.c_str(), err.c_str());
                return 2;
            }
        } else {
            std::vector<std::uint8_t> mask(groupCount, 1);
            if (s.kind == ArmKind::Constant && !ReadBytes(s.path, mask, err)) {
                std::fprintf(stderr, "%s fixed arm %s: %s\n", kTag, s.name.c_str(), err.c_str());
                return 2;
            }
            if (mask.size() != groupCount) {
                std::fprintf(stderr, "%s fixed arm %s: mask has %zu cells, the mesh has %zu\n", kTag, s.name.c_str(),
                             mask.size(), groupCount);
                return 2;
            }
            std::size_t kept = 0;
            arm->fixedRanges = nosp::x125::FillRanges(mask, layout.groups, arm->fixedCounts.data(), arm->fixedOffsets.data(), kept);
            arm->fixedKept = kept;
        }
        arms.push_back(std::move(arm));
    }
    std::fprintf(stderr, "%s %zu triangles, %zu groups, %zu tree nodes, %zu frames, %zu live arms\n", kTag, triCount, groupCount,
                 nodeCount, frames.size(), specs.size());

    // Units: full, full_b, then the arms in the order given (nets, then fixed).
    std::vector<std::string> names;
    names.reserve(unitCount);
    names.push_back("full");
    names.push_back("full_b");
    for (const auto& arm : arms) names.push_back(arm->name);

    const auto fullCount = static_cast<std::uint32_t>(3 * triCount);
    std::vector<Bound> bound(unitCount);
    bound[0] = Bound{ false, &fullA, fullCount, nullptr, nullptr, 0, triCount };
    bound[1] = Bound{ false, &fullB, fullCount, nullptr, nullptr, 0, triCount };
    for (std::size_t i = 0; i < arms.size(); ++i) {
        LiveArm& arm = *arms[i];
        if (arm.kind == ArmKind::Net) {
            bound[kFirstLive + i] = Bound{ false, &fullA, fullCount, nullptr, nullptr, 0, triCount }; // the full mesh before the first miss
        } else {
            bound[kFirstLive + i] = Bound{ true, &fullA, 0, arm.fixedCounts.data(), arm.fixedOffsets.data(), arm.fixedRanges,
                                           arm.fixedKept };
        }
    }

    // Untimed warm-up (audit INFER-03): one network run and one miss per net arm, then the cache is cleared.
    Phases warmPh{};
    MissOut warmOut{};
    for (const auto& arm : arms) {
        if (arm->kind != ArmKind::Net) continue;
        arm->net->Run();
        LookupOrMiss(c, *arm, frames[0].pos, warmPh, warmOut);
        arm->cache.Clear();
        arm->hashCount = 0;
    }
    nosp::x121::GlFinish();

    const auto repeats = static_cast<std::size_t>(a.repeats);
    const std::uint32_t rounds = a.warmup + a.repeats;
    std::vector<std::uint64_t> gpu(unitCount * repeats, 0);
    std::vector<FrameRow> rows(frames.size() * unitCount);
    std::vector<std::uint8_t> hit(unitCount, 0);
    std::vector<std::uint64_t> cpuNs(unitCount, 0);
    std::vector<Phases> phases(unitCount);
    std::vector<int> keys(unitCount);
    std::iota(keys.begin(), keys.end(), 0);
    std::vector<std::size_t> order(unitCount);

    std::mt19937 orderRng(a.orderSeed);
    std::uint64_t adjacent = 0;
    volatile std::int32_t sink = 0; // written by every cache lookup, so the work cannot be optimised away
    int previous = kNoUnit;          // the order rule carries across frames: the first draw of a frame never repeats the last
    const auto clock0 = Clock::now();

    for (std::size_t f = 0; f < frames.size(); ++f) {
        const PathFrame& pf = frames[f];
        const Camera3D camera = MakeCamera(pf.pos, a.target, a.fovy);

        // [timed-loop begin]
        std::fill(hit.begin(), hit.end(), std::uint8_t{ 0 });
        std::fill(cpuNs.begin(), cpuNs.end(), std::uint64_t{ 0 });
        std::fill(phases.begin(), phases.end(), Phases{});
        for (std::uint32_t r = 0; r < rounds; ++r) {
            DrawOrderInto(orderRng, keys, previous, order);
            for (std::size_t k = 0; k < unitCount; ++k) {
                const std::size_t u = order[k];
                if (keys[u] == previous) ++adjacent; // DrawOrderInto keeps this at 0
                previous = keys[u];
                if (u >= kFirstLive && r == a.warmup) {
                    // The first timed round: the frame's real cache work, timed by phase. The queued draws are drained first
                    // (untimed), so the lookup is not charged for the draws before it.
                    LiveArm& arm = *arms[u - kFirstLive];
                    if (arm.kind == ArmKind::Net) {
                        nosp::x121::GlFinish();
                        MissOut mo;
                        const bool h = LookupOrMiss(c, arm, pf.pos, phases[u], mo);
                        hit[u] = static_cast<std::uint8_t>(h ? 1 : 0);
                        const Phases& p = phases[u];
                        cpuNs[u] = p.lookup + (h ? 0 : p.features + p.infer + p.walk + p.upload);
                        bound[u] = Bound{ true, &fullA, fullCount, arm.cache.CountsOf(mo.slot), arm.cache.OffsetsOf(mo.slot),
                                          arm.cache.RangesOf(mo.slot), arm.cache.KeptTrianglesOf(mo.slot) };
                        if (h) {
                            ++arm.hits;
                        } else {
                            BookkeepMiss(c, arm); // untimed: after the phases are read
                        }
                        sink = sink ^ static_cast<std::int32_t>(mo.slot);
                    }
                }
                DrawBound(target.Get(), camera, bound[u], sh, timer, u, a.draws);
            }
            nosp::x121::GlFinish();
            if (r >= a.warmup) {
                for (std::size_t u = 0; u < unitCount; ++u) {
                    gpu[u * repeats + (r - a.warmup)] = timer.Elapsed(u) / a.draws; // ns per draw
                }
            }
        }
        // [timed-loop end]

        for (std::size_t u = 0; u < unitCount; ++u) {
            FrameRow& row = rows[f * unitCount + u];
            row.frame = pf.frame;
            row.path = pf.path;
            row.unit = u;
            row.hit = hit[u];
            row.keptRanges = bound[u].multi ? bound[u].ranges : 1;
            row.keptTriangles = bound[u].kept;
            row.ph = phases[u];
            row.cpuNs = cpuNs[u];
            MedianMin(std::span<std::uint64_t>(gpu.data() + u * repeats, repeats), row.gpuMedian, row.gpuMin);
        }
    }

    const double seconds = std::chrono::duration<double>(Clock::now() - clock0).count();
    const int powerEnd = nosp::tools::AcLineStatus();
    if (powerEnd != 1 && !a.allowBattery) {
        std::fprintf(stderr, "%s power ended %s; the timings are not reported\n", kTag,
                     powerEnd == 0 ? "on battery" : "unknown");
        return 3;
    }

    // The guard counts and the distinct masks per net arm (outside the timed loop).
    std::vector<std::size_t> distinct(arms.size(), 0);
    for (std::size_t i = 0; i < arms.size(); ++i) {
        std::vector<std::uint64_t> h(arms[i]->hashes.begin(), arms[i]->hashes.begin() + static_cast<std::ptrdiff_t>(arms[i]->hashCount));
        std::sort(h.begin(), h.end());
        distinct[i] = static_cast<std::size_t>(std::unique(h.begin(), h.end()) - h.begin());
    }

    std::string csv = "# nosp_x125_live_rebuilt v1\n";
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
    std::snprintf(buf, sizeof buf, "# draws=%u\n", a.draws);
    csv += buf;
    std::snprintf(buf, sizeof buf, "# warmup=%u repeats=%u path_csv=%s frames=%zu\n", a.warmup, a.repeats,
                  a.pathCsv.c_str(), frames.size());
    csv += buf;
    std::snprintf(buf, sizeof buf, "# width=%u height=%u fovy=%.9g target=%.9g,%.9g,%.9g\n", a.width, a.height,
                  static_cast<double>(a.fovy), static_cast<double>(a.target.x), static_cast<double>(a.target.y),
                  static_cast<double>(a.target.z));
    csv += buf;
    std::snprintf(buf, sizeof buf,
                  "# triangles=%zu groups=%zu tree_nodes=%zu removable=%zu live_arms=%zu cache_slots=%u seconds=%.3f\n",
                  triCount, groupCount, nodeCount, c.removableCount, specs.size(), a.cacheSlots, seconds);
    csv += buf;
    std::snprintf(buf, sizeof buf, "# cache_slots=%u live_radius_scale=%.9g margin=%.9g covering_radius_rad=%.9g "
                                   "unit_radius=%.9g ball_rule=inside\n",
                  a.cacheSlots, a.liveScale, a.margin, a.coveringRad, a.unitRadius);
    csv += buf;
    std::snprintf(buf, sizeof buf, "# gpu_bytes_mesh=%llu host_table_bytes=%llu\n",
                  static_cast<unsigned long long>(meshBytes),
                  static_cast<unsigned long long>(static_cast<std::uint64_t>(arms.size()) * a.cacheSlots * groupCount *
                                                  (sizeof(int) + sizeof(const void*))));
    csv += buf;
    for (std::size_t i = 0; i < arms.size(); ++i) {
        const LiveArm& arm = *arms[i];
        if (arm.kind == ArmKind::Net) {
            std::snprintf(buf, sizeof buf,
                          "# hits_%s=%llu misses_%s=%llu distinct_masks_%s=%zu all_cells_kept_misses_%s=%llu "
                          "removable_all_dropped_misses_%s=%llu\n",
                          arm.name.c_str(), static_cast<unsigned long long>(arm.hits), arm.name.c_str(),
                          static_cast<unsigned long long>(arm.misses), arm.name.c_str(), distinct[i], arm.name.c_str(),
                          static_cast<unsigned long long>(arm.allKeptMisses), arm.name.c_str(),
                          static_cast<unsigned long long>(arm.removableDroppedMisses));
        } else {
            std::snprintf(buf, sizeof buf, "# kept_triangles_%s=%zu ranges_%s=%d\n", arm.name.c_str(), arm.fixedKept,
                          arm.name.c_str(), arm.fixedRanges);
        }
        csv += buf;
    }
    csv += "# arm_names=";
    for (std::size_t u = 0; u < names.size(); ++u) csv += (u == 0 ? "" : ",") + names[u];
    csv += "\n";
    std::snprintf(buf, sizeof buf, "# sink=%d\n", static_cast<int>(sink));
    csv += buf;
    csv += "# cpu_ns: lookup_ns + (on a miss) features_ns + infer_ns + walk_mask_ns + upload_ns, the first timed round.\n"
           "# gpu_ns: GL_TIME_ELAPSED of the N draws divided by N; median and minimum over the timed rounds.\n";
    csv += "frame,path,arm,hit,kept_ranges,kept_triangles,features_ns,infer_ns,walk_mask_ns,upload_ns,lookup_ns,cpu_ns,"
           "gpu_ns_median,gpu_ns_min\n";
    for (const FrameRow& row : rows) {
        std::snprintf(buf, sizeof buf, "%u,%u,%s,%u,%d,%zu,%llu,%llu,%llu,%llu,%llu,%llu,%.3f,%.3f\n", row.frame, row.path,
                      names[row.unit].c_str(), static_cast<unsigned>(row.hit), row.keptRanges, row.keptTriangles,
                      static_cast<unsigned long long>(row.ph.features), static_cast<unsigned long long>(row.ph.infer),
                      static_cast<unsigned long long>(row.ph.walk), static_cast<unsigned long long>(row.ph.upload),
                      static_cast<unsigned long long>(row.ph.lookup), static_cast<unsigned long long>(row.cpuNs),
                      row.gpuMedian, row.gpuMin);
        csv += buf;
    }

    if (!WriteText(a.outPrefix + "_frames.csv", csv)) return 1;
    std::fprintf(stderr, "%s done: %zu frames, %zu rows, renderer %s, adjacent %llu\n", kTag, frames.size(), rows.size(),
                 renderer.c_str(), static_cast<unsigned long long>(adjacent));
    return 0;
}

// ---- self-check (no window, no GL, no model) -------------------------------------------------------------

int RunToolSelfCheck() {
    int failures = 0;
    const auto expect = [&failures](bool ok, const char* what) {
        if (ok) return;
        ++failures;
        std::fprintf(stderr, "%s self-check FAILED: %s\n", kTag, what);
    };

    // The arm parsers: accepted forms, and the rejected ones, including a drive-letter model path.
    ArmSpec spec;
    std::string err;
    expect(ParseNetSpec("b=C:/tmp/x.onnx:0.25", spec, err) && spec.kind == ArmKind::Net && spec.name == "b" &&
               spec.path == "C:/tmp/x.onnx" && spec.tau == 0.25f,
           "NAME=ONNXPATH:TAU keeps a drive-letter path and reads the tau after the last colon");
    expect(!ParseNetSpec("c=x.onnx", spec, err), "a net arm without a tau is rejected");
    expect(!ParseNetSpec("full=x.onnx:0.5", spec, err), "the reserved name full is rejected");
    expect(ParseFixedSpec("constant=constant:C:/m.bin", spec, err) && spec.kind == ArmKind::Constant && spec.path == "C:/m.bin",
           "NAME=constant:MASKPATH keeps a drive-letter mask path");
    expect(ParseFixedSpec("all=all_cells", spec, err) && spec.kind == ArmKind::AllCells, "NAME=all_cells is parsed");
    expect(!ParseFixedSpec("x=other", spec, err), "an unknown fixed arm kind is rejected");

    // The range builder: two groups kept with a gap between them, one run for adjacent groups, and no kept group.
    const std::array<nosp::x125::GroupRange, 3> toy = { nosp::x125::GroupRange{ 0, 6, 0, 2 }, nosp::x125::GroupRange{ 6, 3, 2, 1 },
                                                        nosp::x125::GroupRange{ 9, 6, 3, 2 } };
    std::array<int, 3> counts{};
    std::array<const void*, 3> offsets{};
    std::size_t kept = 0;
    const std::array<std::uint8_t, 3> gapKeep = { 1, 0, 1 };
    int n = nosp::x125::FillRanges(gapKeep, toy, counts.data(), offsets.data(), kept);
    expect(n == 2 && counts[0] == 6 && counts[1] == 6 && kept == 4, "FillRanges keeps a gap as two ranges");
    expect(reinterpret_cast<std::uintptr_t>(offsets[1]) == 9 * sizeof(std::uint32_t), "FillRanges offsets are byte offsets");
    const std::array<std::uint8_t, 3> allKeep = { 1, 1, 1 };
    n = nosp::x125::FillRanges(allKeep, toy, counts.data(), offsets.data(), kept);
    expect(n == 1 && counts[0] == 15 && kept == 5, "FillRanges merges adjacent groups into one range");
    const std::array<std::uint8_t, 3> noneKeep = { 0, 0, 0 };
    n = nosp::x125::FillRanges(noneKeep, toy, counts.data(), offsets.data(), kept);
    expect(n == 0 && kept == 0, "FillRanges with no kept group gives no range");

    // The walk: a root with two leaves (groups 0 and 1). tau 0.5 keeps group 1 only; tau 0.95 drops the root's subtree.
    const std::array<std::int32_t, 3> left = { 1, -1, -1 };
    const std::array<std::int32_t, 3> right = { 2, -1, -1 };
    const std::array<std::int32_t, 3> leafGroup = { -1, 0, 1 };
    const std::array<float, 3> kp = { 0.9f, 0.2f, 0.8f };
    std::array<std::uint8_t, 3> tested{};
    std::array<std::uint8_t, 2> keptGroup{};
    std::size_t visited = nosp::x125::WalkTree(kp.data(), 3, 0.5, left.data(), right.data(), leafGroup.data(), tested.data(),
                                               keptGroup.data(), 2);
    expect(keptGroup[0] == 0 && keptGroup[1] == 1 && visited == 3, "WalkTree keeps the leaf whose probability reaches tau");
    visited = nosp::x125::WalkTree(kp.data(), 3, 0.95, left.data(), right.data(), leafGroup.data(), tested.data(),
                                   keptGroup.data(), 2);
    expect(keptGroup[0] == 0 && keptGroup[1] == 0 && visited == 1, "WalkTree drops a subtree below tau at its root");

    // The camera features: a camera two units along x from the rig gives the unit direction, log 2 and the bias.
    std::array<float, 5> feat{};
    expect(nosp::x125::CameraFeatures(2.0, 0.0, 0.0, 0.0, 0.0, 0.0, 1.0, feat.data()) && std::fabs(feat[0] - 1.0f) < 1e-6f &&
               std::fabs(feat[3] - std::log(2.0f)) < 1e-6f && feat[4] == 1.0f,
           "CameraFeatures: unit direction, log distance over unit radius, bias");
    expect(!nosp::x125::CameraFeatures(0.0, 0.0, 0.0, 0.0, 0.0, 0.0, 1.0, feat.data()), "a camera at the rig is rejected");

    // The ball: radius rule, the closed inside test, LRU eviction and the miss after a clear.
    expect(std::fabs(nosp::x125::BallRadius(2.0, kPi / 2.0, 0.0, 1.0) - 2.0 * 2.0 * std::sin(kPi / 4.0)) < 1e-12,
           "BallRadius is scale x 2 x distance x sin(covering / 2) x (1 + margin)");
    nosp::x125::BallCache cache(2, 3);
    expect(cache.Find(0.0, 0.0, 0.0) == -1, "an empty cache misses");
    cache.Store(cache.Victim(), 0.0, 0.0, 0.0, 1.0, 1, 3);
    cache.Store(cache.Victim(), 10.0, 0.0, 0.0, 1.0, 1, 3);
    expect(cache.Find(0.5, 0.0, 0.0) == 0 && cache.Find(10.0, 0.5, 0.0) == 1, "a point inside a stored ball hits its slot");
    expect(cache.Find(5.0, 0.0, 0.0) == -1, "a point outside every ball misses");
    static_cast<void>(cache.Find(0.0, 0.0, 0.0)); // touches slot 0, so slot 1 is now the least recently used
    expect(cache.Victim() == 1, "the least recently used slot is the victim");
    cache.Clear();
    expect(cache.Used() == 0 && cache.Find(0.0, 0.0, 0.0) == -1, "Clear empties the cache");

    // Idea 80's order rule for distinct keys: every round is a permutation with no two draws of one unit adjacent.
    std::mt19937 rng(20261125u);
    const std::vector<int> keys = { 0, 1, 2 };
    std::vector<std::size_t> order(keys.size());
    int previous = kNoUnit;
    bool apart = true;
    for (int r = 0; r < 2000; ++r) {
        DrawOrderInto(rng, keys, previous, order);
        for (std::size_t k = 0; k < keys.size(); ++k) {
            if (keys[order[k]] == previous) apart = false;
            previous = keys[order[k]];
        }
    }
    expect(apart, "no two draws of one unit are adjacent, across rounds too");

    // Median and minimum: the median of an odd and an even sample set.
    std::array<std::uint64_t, 3> odd = { 300, 100, 200 };
    double median = 0.0;
    double minimum = 0.0;
    MedianMin(odd, median, minimum);
    expect(median == 200.0 && minimum == 100.0, "MedianMin on {300,100,200} gives median 200 and minimum 100");

    // The mask hash: equal masks hash equal, a different mask hashes differently.
    const std::array<std::uint8_t, 3> m1 = { 1, 0, 1 };
    const std::array<std::uint8_t, 3> m2 = { 1, 1, 0 };
    expect(Fnv1a(m1) == Fnv1a(m1) && Fnv1a(m1) != Fnv1a(m2), "Fnv1a tells two masks apart");

    // The network's output-size guard is checked at run time (CameraNet::Open); here only the names are fixed.
    expect(std::string(nosp::x125::kNetInputName) == "camera" && std::string(nosp::x125::kNetOutputName) == "keep_prob",
           "the network's tensor names are idea 100's");

    if (failures == 0) std::fprintf(stderr, "%s self-check ok\n", kTag);
    return failures == 0 ? 0 : 2;
}

// The run after the self-check. It lives inside the anonymous namespace so that ArmSpec here is idea 125's own struct: from the
// global scope, main() would find nosp::x79::ArmSpec (the using-directive above) instead and the specs would not match BuildSpecs
// and Run.
int RunFromArgs(const Args& args) {
    std::vector<ArmSpec> specs;
    if (!BuildSpecs(args, specs)) return 2;
    TreeData tree;
    std::string err;
    if (!ReadTree(args.treePath, tree, err)) {
        std::fprintf(stderr, "%s %s\n", kTag, err.c_str());
        return 2;
    }
    std::vector<std::uint8_t> removable;
    if (!ReadBytes(args.removablePath, removable, err)) {
        std::fprintf(stderr, "%s %s\n", kTag, err.c_str());
        return 2;
    }
    nosp::render::MeshLoadResult mesh;
    if (!LoadMesh(args.meshPath, mesh)) return 2;
    return Run(args, std::span<const Triangle>{ mesh.mesh.triangles }, tree, removable, specs);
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
        return RunFromArgs(args);
    } catch (const std::exception& e) {
        std::fprintf(stderr, "%s %s\n", kTag, e.what());
        return 2;
    }
}
