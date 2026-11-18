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
//                        [--engine ort|native] [--ort-threads T] [--net-weights NAME=WEIGHTPATH]...
//                        [--miss-budget-share X] [--miss-budget-cap-frames N]
//                        [--net-arm NAME=ONNXPATH:TAU]... [--fixed-arm NAME=constant:MASKPATH]... [--fixed-arm NAME=all_cells]...
//                        [--no-discrete] [--allow-battery]
//   nosp_x125_live_rebuilt --bench-infer --tree CSV --path CSV --target x,y,z --unit-radius X --out PREFIX
//                        [--bench-threads 1,4,8] [--bench-frames N] [--bench-flush-mb MB]
//                        --net-arm NAME=ONNXPATH:TAU... [--net-weights NAME=WEIGHTPATH]...
//
// --tree CSV: a header line left,right,group, then one row per tree node (breadth-first, children after their parent; left -1 for
// a leaf, group the group index of a leaf and -1 for an inner node), as idea 100's tree. --removable BIN: one byte per group,
// 1 = the group may be dropped (idea 79's removable flag). --path CSV: a header with the columns frame,path,x,y,z.
//
// Rework 2026-11-16 (owner request: "no optimisation, no speed-up, no fallback behaviours"):
//   * --engine ort runs idea 100's graph in onnxruntime with --ort-threads intra-op threads (explicit, recorded; ENABLE_ALL,
//     fixed shapes, bound I/O, a warm session). --engine native runs x125_native_mlp.hpp: float32 AVX2 hidden layers and a LAZY
//     output layer (only the units of the nodes the walk tests are computed) in float32, float16 or int8 (the type of the
//     --net-weights file), with the conservative margin rule (an unsure node is kept, never dropped).
//   * --bench-infer (no window, no GL): per net arm, every engine (ort at each --bench-threads count, native for each
//     --net-weights file) runs features + network + walk on the first N path frames, with the caches flushed before each call
//     (a miss is cold in the live loop), and its kept groups are compared with onnxruntime at 1 thread (the reference). Writes
//     PREFIX_infer_bench.csv; the flow's infer stage picks the engine from it and logs the pick.
//   * --miss-budget-share X (> 0) turns on the fallback: each frame adds X x the full mesh's GPU draw time (measured before the
//     loop) of credit, capped at --miss-budget-cap-frames frames; a miss runs the network only when the credit is not negative,
//     and its measured cost is subtracted. A miss that may not run is a FALLBACK: the arm draws its previous ranges (the previous
//     mask; the full mesh before the first miss) and tries again on the next frame. 0 = no budget (every miss runs).
//   * Each phase is timed apart and written per frame (lookup, features, infer, walk_mask, ranges, upload; draw_submit is the CPU
//     time of issuing the frame's draw, reported only). The miss no longer waits on the GPU: nothing is written to the GPU (the
//     ranges are host arrays of glMultiDrawElements over fixed per-group ranges), so idea 99's glFinish is gone.
//
// Writes PREFIX_frames.csv with columns frame,path,arm,hit,fallback,kept_ranges,kept_triangles,units_evaluated,unsure_units,
// lookup_ns,features_ns,infer_ns,walk_mask_ns,ranges_ns,upload_ns,cpu_ns,draw_submit_ns,gpu_ns_median,gpu_ns_min. cpu_ns is the
// SUM of the cache phases of the frame's first timed round: lookup_ns on every frame, and on a miss that ran features_ns,
// infer_ns, walk_mask_ns, ranges_ns and upload_ns (draw_submit_ns is NOT in cpu_ns: the gate's sum is unchanged). The header
// carries the guard counts per net arm (misses that ran the network, distinct masks, misses that kept every cell, misses that
// dropped every removable cell), the fallbacks, the engine and its threads. Exit codes: 0 ok, 1 write failure, 2 usage or input
// error, 3 not on AC power without --allow-battery.
//
// ZERO ALLOCATION IN THE TIMED LOOP (audit CPP-01): every buffer (the cache tables, the mask and range scratch, the tree walk
// scratch, the native network's activations, the frame rows, the per-miss hash list, the timer queries) is sized before the loop.
// The loop is marked by "[timed-loop begin]" and "[timed-loop end]"; the test tests/test_live_rebuilt.py greps that span for
// allocating calls. The ONNX session's own internal allocations are not ours and are not measured here. [ambigious] [need
// revision]
//
// Rounds: each frame runs W warm-up rounds, then R timed rounds, every unit once per round in idea 80's order (one std::mt19937
// stream seeded by --order-seed, redrawn until no unit is drawn twice in a row, including across rounds). The warm-up rounds of a
// net arm draw the range it last bound (the full mesh before its first miss) and do no cache work, so the first timed round is the
// frame's real lookup. Before the timed loop: one untimed network run and one untimed miss per net arm, then the cache is cleared
// (audit INFER-03). The queued draws are drained (untimed) before each lookup, so the lookup is not charged for them.
//
// --no-discrete only records the request in the header. The discrete-GPU exports are compiled in (NOSP_X125_DISCRETE_EXPORTS, set
// by CMake), and the driver reads them when the exe starts, so this binary cannot drop them at run time.

#include "x79_contract.hpp"

#include "x121_gl.hpp"
#include "x125_cache.hpp"
#include "x125_camera_net.hpp"
#include "x125_layout.hpp"
#include "x125_native_mlp.hpp"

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
    std::vector<std::string> weights; ///< net only: the native weight files (--net-weights NAME=PATH); one in a live run
};

enum class Engine { Ort, Native };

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
    std::vector<std::string> weightSpecs;   ///< --net-weights NAME=PATH
    Engine engine = Engine::Ort;
    std::uint32_t ortThreads = 1;
    double missBudgetShare = 0.0;          ///< 0 = no budget: every miss runs the network
    std::uint32_t missBudgetCapFrames = 32;
    bool benchInfer = false;
    std::string benchThreads = "1,4,8";
    std::uint32_t benchFrames = 240;
    std::uint32_t benchFlushMb = 64;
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
                 "                        [--engine ort|native] [--ort-threads T] [--net-weights NAME=WEIGHTPATH]...\n"
                 "                        [--miss-budget-share X] [--miss-budget-cap-frames N]\n"
                 "       nosp_x125_live_rebuilt --bench-infer --tree CSV --path CSV --target x,y,z --unit-radius X --out PREFIX\n"
                 "                        [--bench-threads 1,4,8] [--bench-frames N] [--bench-flush-mb MB]\n"
                 "                        --net-arm NAME=ONNXPATH:TAU... [--net-weights NAME=WEIGHTPATH]...\n"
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
    if (flag == "--net-weights") { a.weightSpecs.push_back(v); return true; }
    if (flag == "--bench-threads") { a.benchThreads = v; return true; }
    if (flag == "--engine") {
        if (v == "ort") a.engine = Engine::Ort;
        else if (v == "native") a.engine = Engine::Native;
        else return Bad(flag, "ort or native");
        return true;
    }
    if (flag == "--miss-budget-share") {
        double d = 0.0;
        if (!ParseDouble(v, d) || !(d >= 0.0)) return Bad(flag, "a finite value >= 0 (0 = no budget)");
        a.missBudgetShare = d;
        return true;
    }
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
    if (flag == "--bench-flush-mb") {
        if (u > 4096) return Bad(flag, "an integer in 0..4096");
        a.benchFlushMb = u;
        return true;
    }
    if (u == 0) return Bad(flag, "an integer > 0");
    if (flag == "--max-group") a.maxGroup = u;
    else if (flag == "--repeats") a.repeats = u;
    else if (flag == "--draws") a.draws = u;
    else if (flag == "--cache-slots") a.cacheSlots = u;
    else if (flag == "--ort-threads") {
        if (u > 64) return Bad(flag, "an integer in 1..64");
        a.ortThreads = u;
    } else if (flag == "--miss-budget-cap-frames") a.missBudgetCapFrames = u;
    else if (flag == "--bench-frames") a.benchFrames = u;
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
        "--repeats", "--draws", "--order-seed", "--cache-slots", "--net-weights", "--engine", "--ort-threads",
        "--miss-budget-share", "--miss-budget-cap-frames", "--bench-threads", "--bench-frames", "--bench-flush-mb"};
    for (int i = 1; i < argc; ++i) {
        const std::string arg = argv[i];
        if (arg == "--help" || arg == "-h") return false;
        if (arg == "--self-check") { a.selfCheck = true; continue; }
        if (arg == "--no-discrete") { a.noDiscrete = true; continue; }
        if (arg == "--allow-battery") { a.allowBattery = true; continue; }
        if (arg == "--bench-infer") { a.benchInfer = true; continue; }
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
    if (a.benchInfer) {
        bool ok = true;
        for (const char* f : {"--tree", "--path", "--out", "--target", "--unit-radius", "--net-arm"}) ok = Need(a, f) && ok;
        return ok;
    }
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

// NAME=WEIGHTPATH (the native weight file of a net arm).
bool ParseWeightSpec(const std::string& text, std::string& name, std::string& path, std::string& err) {
    const std::size_t eq = text.find('=');
    if (eq == std::string::npos || !NameIsValid(text.substr(0, eq)) || eq + 1 >= text.size()) {
        err = "--net-weights needs NAME=WEIGHTPATH: " + text;
        return false;
    }
    name = text.substr(0, eq);
    path = text.substr(eq + 1);
    return true;
}

/// "1,4,8" -> {1, 4, 8}: positive thread counts, at most 64 each, no repeats.
bool ParseThreadList(const std::string& text, std::vector<int>& out) {
    out.clear();
    for (const std::string& part : Split(text, ',')) {
        std::uint32_t u = 0;
        if (!ParseU32(Trim(part), u) || u == 0 || u > 64) return false;
        if (std::find(out.begin(), out.end(), static_cast<int>(u)) != out.end()) return false;
        out.push_back(static_cast<int>(u));
    }
    return !out.empty();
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
    for (const std::string& text : a.weightSpecs) {
        std::string name;
        std::string path;
        std::string err;
        if (!ParseWeightSpec(text, name, path, err)) {
            std::fprintf(stderr, "%s %s\n", kTag, err.c_str());
            return false;
        }
        const auto it = std::find_if(specs.begin(), specs.end(),
                                     [&name](const ArmSpec& s) { return s.kind == ArmKind::Net && s.name == name; });
        if (it == specs.end()) {
            std::fprintf(stderr, "%s --net-weights names %s, which is not a --net-arm\n", kTag, name.c_str());
            return false;
        }
        it->weights.push_back(path);
    }
    if (!a.benchInfer && a.engine == Engine::Native) {
        for (const ArmSpec& s : specs) {
            if (s.kind == ArmKind::Net && s.weights.size() != 1) {
                std::fprintf(stderr, "%s --engine native needs exactly one --net-weights for net arm %s\n", kTag, s.name.c_str());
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

/// The cost of the cache phases of one frame and arm, in ns (lookup on every frame, the rest on a miss that ran the network).
struct Phases {
    std::uint64_t lookup = 0;
    std::uint64_t features = 0;
    std::uint64_t infer = 0;   ///< ort: the session Run; native: the hidden layers
    std::uint64_t walk = 0;    ///< the tree walk (native: with the lazily evaluated output units) and the cell mask
    std::uint64_t ranges = 0;  ///< the index work: the kept cells' draw ranges, written straight into the slot (FillRanges)
    std::uint64_t upload = 0;  ///< the slot's ball record (host only: nothing on the GPU is written, nothing is waited for)
};

/// The fallback budget (rework 2026-11-16, owner request). Each frame adds \p perFrame ns of credit, capped at \p cap.
[[nodiscard]] inline double AccrueCredit(double credit, double perFrame, double cap) noexcept {
    return std::min(cap, credit + perFrame);
}

/// A miss may run the network only when the credit is not negative; its measured cost is then subtracted (the credit may go
/// below zero: the following frames pay the debt). Otherwise the miss is a FALLBACK (the previous ranges are drawn).
[[nodiscard]] inline bool MissMayRun(double credit) noexcept { return credit >= 0.0; }

/// One live arm: a net arm's ball cache and camera network (onnxruntime or native), or a fixed arm's one range table. Owns no GL
/// buffer: every arm draws the one shared element buffer.
struct LiveArm {
    LiveArm(std::string armName, ArmKind kind, double tau, std::size_t slots, std::size_t groups, std::size_t frames)
        : name(std::move(armName)),
          kind(kind),
          tau(tau),
          thr(nosp::x125::LogitThreshold(tau)),
          cache(slots, groups),
          fixedCounts(groups, 0),
          fixedOffsets(groups, nullptr),
          hashes(frames, 0) {}

    std::string name;
    ArmKind kind = ArmKind::Net;
    double tau = 0.0;
    float thr = 0.0f;                               ///< logit(tau), the native engine's threshold
    nosp::x125::BallCache cache;                    ///< net only (slots may be 0 for a fixed arm)
    std::unique_ptr<nosp::x125::CameraNet> net;     ///< net arm, --engine ort
    std::unique_ptr<nosp::x125::NativeMlp> mlp;     ///< net arm, --engine native
    std::vector<int> fixedCounts;                   ///< fixed only: the range table of the arm's mask
    std::vector<const void*> fixedOffsets;          ///< fixed only
    int fixedRanges = 0;
    std::size_t fixedKept = 0;
    int lastSlot = -1;                              ///< the slot the arm draws (the lookup's hint, and the fallback's ranges)
    double credit = 0.0;                            ///< the fallback budget, ns (see AccrueCredit)
    std::uint64_t hits = 0;
    std::uint64_t misses = 0;                       ///< misses that ran the network
    std::uint64_t fallbacks = 0;                    ///< misses that did not (no credit left): the previous ranges were drawn
    std::uint64_t allKeptMisses = 0;
    std::uint64_t removableDroppedMisses = 0;
    std::uint64_t unitsTotal = 0;                   ///< output units evaluated over the timed misses
    std::uint64_t unsureTotal = 0;                  ///< of which inside the margin (kept conservatively)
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
    Engine engine = Engine::Ort;
    bool budgetOn = false;
    double creditPerFrame = 0.0;
    double creditCap = 0.0;
    std::vector<std::uint8_t> keptGroup; ///< G: the walk's kept groups
    std::vector<std::uint8_t> tested;    ///< N: the walk's tested nodes
    std::vector<std::uint8_t> mask;      ///< G: 1 = draw the cell (kept or non-removable)
};

/// The result of one lookup or miss.
struct MissOut {
    bool hit = false;
    bool fallback = false;
    int slot = -1;
    std::size_t units = 0;  ///< output units evaluated (ort: the walk's tested nodes; every unit was computed anyway)
    std::size_t unsure = 0; ///< native only: units inside the margin
};

/// The cache work of one net arm for one camera: the lookup (every frame, the arm's last slot tested first) and, on a miss, the
/// network, the walk, the ranges written into the slot and the slot's record. With \p budgeted, a miss without credit is a
/// fallback (nothing else runs). Each phase has its own clock, so the phases sum to the frame's cpu time. Allocates nothing.
void LookupOrMiss(MissContext& c, LiveArm& arm, Vector3 eye, bool budgeted, Phases& ph, MissOut& out) {
    ph = Phases{};
    out = MissOut{};
    auto t0 = Clock::now();
    const int found = arm.cache.Find(eye.x, eye.y, eye.z, arm.lastSlot);
    ph.lookup = NsSince(t0);
    if (found >= 0) {
        out.hit = true;
        out.slot = found;
        arm.lastSlot = found;
        return;
    }
    if (budgeted && !MissMayRun(arm.credit)) {
        out.fallback = true;
        out.slot = arm.lastSlot;
        return;
    }
    const int s = arm.cache.Victim();
    if (s < 0) throw std::runtime_error("the ball cache has no slot");
    const double dx = static_cast<double>(eye.x) - static_cast<double>(c.rig.x);
    const double dy = static_cast<double>(eye.y) - static_cast<double>(c.rig.y);
    const double dz = static_cast<double>(eye.z) - static_cast<double>(c.rig.z);
    const double radius = nosp::x125::BallRadius(std::sqrt(dx * dx + dy * dy + dz * dz), c.coveringRad, c.margin, c.liveScale);
    const bool native = c.engine == Engine::Native;

    t0 = Clock::now();
    float* feat = native ? arm.mlp->Features() : arm.net->Features();
    if (!nosp::x125::CameraFeatures(eye.x, eye.y, eye.z, c.rig.x, c.rig.y, c.rig.z, c.unitRadius, feat)) {
        throw std::runtime_error("a camera lies at the rig centre, which has no direction");
    }
    ph.features = NsSince(t0);

    t0 = Clock::now();
    if (native) {
        arm.mlp->Hidden();
    } else {
        arm.net->Run();
    }
    ph.infer = NsSince(t0);

    t0 = Clock::now();
    if (native) {
        const nosp::x125::LazyCounts lc = nosp::x125::LazyWalk(*arm.mlp, arm.thr, c.nodes, c.left.data(), c.right.data(),
                                                               c.group.data(), c.tested.data(), c.keptGroup.data(), c.groups);
        out.units = lc.visited;
        out.unsure = lc.unsure;
    } else {
        out.units = nosp::x125::WalkTree(arm.net->Probs(), c.nodes, arm.tau, c.left.data(), c.right.data(), c.group.data(),
                                         c.tested.data(), c.keptGroup.data(), c.groups);
    }
    for (std::size_t g = 0; g < c.groups; ++g) {
        c.mask[g] = (c.keptGroup[g] != 0 || c.removable[g] == 0) ? 1 : 0;
    }
    ph.walk = NsSince(t0);

    // The index work: the kept cells' ranges over the FIXED per-group index ranges of the one shared mesh (idea 99's lesson: no
    // per-triangle mask, no index rebuild), written straight into the slot's host arrays for glMultiDrawElements.
    t0 = Clock::now();
    std::size_t keptTriangles = 0;
    const int n = nosp::x125::FillRanges(c.mask, c.layout.groups, arm.cache.Counts(s), arm.cache.Offsets(s), keptTriangles);
    ph.ranges = NsSince(t0);

    // The "upload": the slot's ball record. Nothing is written to the GPU, so the miss waits for nothing (idea 99's glFinish
    // removed, rework 2026-11-16).
    t0 = Clock::now();
    arm.cache.Store(s, eye.x, eye.y, eye.z, radius, n, keptTriangles);
    ph.upload = NsSince(t0);

    if (budgeted) {
        arm.credit -= static_cast<double>(ph.features + ph.infer + ph.walk + ph.ranges + ph.upload);
    }
    out.slot = s;
    arm.lastSlot = s;
}

/// Untimed bookkeeping of one miss (after its phases are read): the guard counts and the mask hash of the arm.
void BookkeepMiss(MissContext& c, LiveArm& arm, const MissOut& mo) {
    std::size_t kept = 0;
    std::size_t removableKept = 0;
    for (std::size_t g = 0; g < c.groups; ++g) {
        kept += c.mask[g];
        if (c.keptGroup[g] != 0 && c.removable[g] != 0) ++removableKept;
    }
    ++arm.misses;
    arm.unitsTotal += mo.units;
    arm.unsureTotal += mo.unsure;
    if (kept == c.groups) ++arm.allKeptMisses;
    if (c.removableCount > 0 && removableKept == 0) ++arm.removableDroppedMisses;
    if (arm.hashCount < arm.hashes.size()) arm.hashes[arm.hashCount++] = Fnv1a(c.mask);
}

/// \p draws consecutive draws of \p bound (the shared element buffer, identity transform, raylib's default shader) inside ONE timer
/// query, into the offscreen target, as idea 121's DrawUnit. Returns the CPU time of issuing the draws (steady clock, ns; the
/// draw_submit_ns column, reported only). Allocates nothing.
std::uint64_t DrawBound(RenderTexture2D target, const Camera3D& camera, const Bound& bound, const ShaderRefs& sh,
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
    const auto t0 = Clock::now();
    if (work) {
        for (std::uint32_t d = 0; d < draws; ++d) {
            if (bound.multi) {
                bound.buffer->MultiDraw(bound.counts, bound.offsets, bound.ranges);
            } else {
                bound.buffer->Draw(0, bound.count);
            }
        }
    }
    const std::uint64_t submit = NsSince(t0);
    timer.End();
    rlDisableShader();
    EndMode3D();
    EndTextureMode();
    return submit;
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
    std::uint8_t fallback = 0;
    int keptRanges = 0;
    std::size_t keptTriangles = 0;
    std::size_t units = 0;
    std::size_t unsure = 0;
    Phases ph{};
    std::uint64_t cpuNs = 0;
    std::uint64_t drawSubmitNs = 0;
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
    const bool avx2Cpu = nosp::x125::CpuHasAvx2FmaF16c();
    if (a.engine == Engine::Native && nosp::x125::kAvx2Compiled && !avx2Cpu) {
        std::fprintf(stderr, "%s --engine native: this binary's vector path needs AVX2, FMA and F16C, which this CPU lacks\n", kTag);
        return 2;
    }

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
    c.engine = a.engine;
    c.keptGroup.assign(groupCount, 0);
    c.tested.assign(nodeCount, 0);
    c.mask.assign(groupCount, 0);

    // The arms: the net arms open their model (onnxruntime: session and tensors bound at --ort-threads, one untimed run; native:
    // the weight file); the fixed arms build their range table once, from their mask file or all cells.
    std::vector<std::unique_ptr<LiveArm>> arms;
    arms.reserve(specs.size());
    std::string outputType = "onnx_f32";
    std::uint64_t outputBytes = 0;
    for (const ArmSpec& s : specs) {
        const std::size_t slots = s.kind == ArmKind::Net ? a.cacheSlots : 0;
        auto arm = std::make_unique<LiveArm>(s.name, s.kind, static_cast<double>(s.tau), slots, groupCount, frames.size());
        if (s.kind == ArmKind::Net && a.engine == Engine::Native) {
            arm->mlp = std::make_unique<nosp::x125::NativeMlp>();
            if (!arm->mlp->Load(s.weights.front(), nosp::x125::kCameraFeatureDim, nodeCount, err)) {
                std::fprintf(stderr, "%s net arm %s: %s\n", kTag, s.name.c_str(), err.c_str());
                return 2;
            }
            const nosp::x125::WeightType t = arm->mlp->OutputType();
            outputType = t == nosp::x125::WeightType::F16 ? "f16" : (t == nosp::x125::WeightType::I8 ? "i8" : "f32");
            outputBytes += arm->mlp->OutputBytes();
        } else if (s.kind == ArmKind::Net) {
            arm->net = std::make_unique<nosp::x125::CameraNet>();
            if (!arm->net->Open(env, memInfo, s.path, nodeCount, static_cast<int>(a.ortThreads), err)) {
                std::fprintf(stderr, "%s net arm %s: %s\n", kTag, s.name.c_str(), err.c_str());
                return 2;
            }
            outputBytes += static_cast<std::uint64_t>(nodeCount) * 256u * sizeof(float); // idea 100's last hidden width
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
    std::fprintf(stderr, "%s %zu triangles, %zu groups, %zu tree nodes, %zu frames, %zu live arms, engine %s (%s, %u ort threads)\n",
                 kTag, triCount, groupCount, nodeCount, frames.size(), specs.size(),
                 a.engine == Engine::Native ? "native" : "ort", outputType.c_str(), a.ortThreads);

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

    // The fallback budget's reference: the full mesh's GPU draw time at the first camera (untimed, 9 queries, median, ns per
    // draw). Each frame adds missBudgetShare x this of credit to every net arm, capped at missBudgetCapFrames frames.
    double fullRefNs = 0.0;
    {
        std::array<std::uint64_t, 9> ref{};
        const Camera3D camera0 = MakeCamera(frames[0].pos, a.target, a.fovy);
        for (std::uint64_t& v : ref) {
            static_cast<void>(DrawBound(target.Get(), camera0, bound[0], sh, timer, 0, a.draws));
            nosp::x121::GlFinish();
            v = timer.Elapsed(0) / a.draws;
        }
        double refMin = 0.0;
        MedianMin(ref, fullRefNs, refMin);
    }
    c.budgetOn = a.missBudgetShare > 0.0;
    c.creditPerFrame = c.budgetOn ? a.missBudgetShare * fullRefNs : 0.0;
    c.creditCap = c.creditPerFrame * static_cast<double>(a.missBudgetCapFrames);

    // Untimed warm-up (audit INFER-03): one network run and one miss per net arm (no budget), then the cache is cleared.
    Phases warmPh{};
    MissOut warmOut{};
    for (const auto& arm : arms) {
        if (arm->kind != ArmKind::Net) continue;
        if (a.engine == Engine::Native) {
            if (!nosp::x125::CameraFeatures(frames[0].pos.x, frames[0].pos.y, frames[0].pos.z, c.rig.x, c.rig.y, c.rig.z,
                                            c.unitRadius, arm->mlp->Features())) {
                throw std::runtime_error("a camera lies at the rig centre, which has no direction");
            }
            arm->mlp->Hidden();
        } else {
            arm->net->Run();
        }
        LookupOrMiss(c, *arm, frames[0].pos, false, warmPh, warmOut);
        arm->cache.Clear();
        arm->hashCount = 0;
        arm->lastSlot = -1;
        arm->credit = 0.0;
    }
    nosp::x121::GlFinish();

    const auto repeats = static_cast<std::size_t>(a.repeats);
    const std::uint32_t rounds = a.warmup + a.repeats;
    std::vector<std::uint64_t> gpu(unitCount * repeats, 0);
    std::vector<FrameRow> rows(frames.size() * unitCount);
    std::vector<std::uint8_t> hit(unitCount, 0);
    std::vector<std::uint8_t> fellBack(unitCount, 0);
    std::vector<std::size_t> units(unitCount, 0);
    std::vector<std::size_t> unsure(unitCount, 0);
    std::vector<std::uint64_t> cpuNs(unitCount, 0);
    std::vector<std::uint64_t> submitNs(unitCount, 0);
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
        std::fill(fellBack.begin(), fellBack.end(), std::uint8_t{ 0 });
        std::fill(units.begin(), units.end(), std::size_t{ 0 });
        std::fill(unsure.begin(), unsure.end(), std::size_t{ 0 });
        std::fill(cpuNs.begin(), cpuNs.end(), std::uint64_t{ 0 });
        std::fill(submitNs.begin(), submitNs.end(), std::uint64_t{ 0 });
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
                        if (c.budgetOn) arm.credit = AccrueCredit(arm.credit, c.creditPerFrame, c.creditCap);
                        MissOut mo;
                        LookupOrMiss(c, arm, pf.pos, c.budgetOn, phases[u], mo);
                        const Phases& p = phases[u];
                        hit[u] = static_cast<std::uint8_t>(mo.hit ? 1 : 0);
                        fellBack[u] = static_cast<std::uint8_t>(mo.fallback ? 1 : 0);
                        units[u] = mo.units;
                        unsure[u] = mo.unsure;
                        cpuNs[u] = p.lookup + p.features + p.infer + p.walk + p.ranges + p.upload; // zero phases on a hit or fallback
                        if (!mo.fallback) {
                            bound[u] = Bound{ true, &fullA, fullCount, arm.cache.CountsOf(mo.slot), arm.cache.OffsetsOf(mo.slot),
                                              arm.cache.RangesOf(mo.slot), arm.cache.KeptTrianglesOf(mo.slot) };
                        } // a fallback keeps drawing the previous ranges (the previous mask, or the full mesh before any miss)
                        if (mo.hit) {
                            ++arm.hits;
                        } else if (mo.fallback) {
                            ++arm.fallbacks;
                        } else {
                            BookkeepMiss(c, arm, mo); // untimed: after the phases are read
                        }
                        sink = sink ^ static_cast<std::int32_t>(mo.slot);
                    }
                }
                const std::uint64_t submit = DrawBound(target.Get(), camera, bound[u], sh, timer, u, a.draws);
                if (r == a.warmup) submitNs[u] = submit / a.draws;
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
            row.fallback = fellBack[u];
            row.keptRanges = bound[u].multi ? bound[u].ranges : 1;
            row.keptTriangles = bound[u].kept;
            row.units = units[u];
            row.unsure = unsure[u];
            row.ph = phases[u];
            row.cpuNs = cpuNs[u];
            row.drawSubmitNs = submitNs[u];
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

    std::string csv = "# nosp_x125_live_rebuilt v2\n";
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
                                   "unit_radius=%.9g ball_rule=inside lookup_hint=last_slot\n",
                  a.cacheSlots, a.liveScale, a.margin, a.coveringRad, a.unitRadius);
    csv += buf;
    std::snprintf(buf, sizeof buf, "# engine=%s output_type=%s ort_threads=%u ort_graph_opt=all avx2_compiled=%d avx2_cpu=%d "
                                   "output_layer_bytes=%llu\n",
                  a.engine == Engine::Native ? "native" : "ort", outputType.c_str(), a.ortThreads,
                  nosp::x125::kAvx2Compiled ? 1 : 0, avx2Cpu ? 1 : 0, static_cast<unsigned long long>(outputBytes));
    csv += buf;
    std::snprintf(buf, sizeof buf, "# miss_budget_share=%.9g miss_budget_cap_frames=%u full_ref_ns=%.3f "
                                   "budget_ns_per_frame=%.3f budget_cap_ns=%.3f fallback_rule=previous_ranges\n",
                  a.missBudgetShare, a.missBudgetCapFrames, fullRefNs, c.creditPerFrame, c.creditCap);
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
                          "# hits_%s=%llu misses_%s=%llu fallbacks_%s=%llu distinct_masks_%s=%zu all_cells_kept_misses_%s=%llu "
                          "removable_all_dropped_misses_%s=%llu units_evaluated_%s=%llu unsure_units_%s=%llu\n",
                          arm.name.c_str(), static_cast<unsigned long long>(arm.hits), arm.name.c_str(),
                          static_cast<unsigned long long>(arm.misses), arm.name.c_str(),
                          static_cast<unsigned long long>(arm.fallbacks), arm.name.c_str(), distinct[i], arm.name.c_str(),
                          static_cast<unsigned long long>(arm.allKeptMisses), arm.name.c_str(),
                          static_cast<unsigned long long>(arm.removableDroppedMisses), arm.name.c_str(),
                          static_cast<unsigned long long>(arm.unitsTotal), arm.name.c_str(),
                          static_cast<unsigned long long>(arm.unsureTotal));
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
    csv += "# cpu_ns: lookup_ns + (on a miss that ran the network) features_ns + infer_ns + walk_mask_ns + ranges_ns + upload_ns,\n"
           "#   the first timed round; draw_submit_ns (the CPU time of issuing the draw, per draw) is reported, not in cpu_ns.\n"
           "# gpu_ns: GL_TIME_ELAPSED of the N draws divided by N; median and minimum over the timed rounds.\n";
    csv += "frame,path,arm,hit,fallback,kept_ranges,kept_triangles,units_evaluated,unsure_units,lookup_ns,features_ns,infer_ns,"
           "walk_mask_ns,ranges_ns,upload_ns,cpu_ns,draw_submit_ns,gpu_ns_median,gpu_ns_min\n";
    for (const FrameRow& row : rows) {
        std::snprintf(buf, sizeof buf, "%u,%u,%s,%u,%u,%d,%zu,%zu,%zu,%llu,%llu,%llu,%llu,%llu,%llu,%llu,%llu,%.3f,%.3f\n",
                      row.frame, row.path, names[row.unit].c_str(), static_cast<unsigned>(row.hit),
                      static_cast<unsigned>(row.fallback), row.keptRanges, row.keptTriangles, row.units, row.unsure,
                      static_cast<unsigned long long>(row.ph.lookup), static_cast<unsigned long long>(row.ph.features),
                      static_cast<unsigned long long>(row.ph.infer), static_cast<unsigned long long>(row.ph.walk),
                      static_cast<unsigned long long>(row.ph.ranges), static_cast<unsigned long long>(row.ph.upload),
                      static_cast<unsigned long long>(row.cpuNs), static_cast<unsigned long long>(row.drawSubmitNs),
                      row.gpuMedian, row.gpuMin);
        csv += buf;
    }

    if (!WriteText(a.outPrefix + "_frames.csv", csv)) return 1;
    std::fprintf(stderr, "%s done: %zu frames, %zu rows, renderer %s, adjacent %llu\n", kTag, frames.size(), rows.size(),
                 renderer.c_str(), static_cast<unsigned long long>(adjacent));
    return 0;
}

// ---- --bench-infer (no window, no GL): the engines of a miss, timed cold and checked against onnxruntime at 1 thread ----------

/// One engine of the bench: onnxruntime at a thread count, or the native network of one weight file.
struct BenchEngine {
    std::string label; ///< ort_t<T>, native_f32, native_f16 or native_i8
    int threads = 1;   ///< ort: intra-op threads; native: 1
    std::unique_ptr<nosp::x125::CameraNet> net;
    std::unique_ptr<nosp::x125::NativeMlp> mlp;
    std::vector<std::uint64_t> ns;
    std::uint64_t unitsTotal = 0;
    std::uint64_t unsureTotal = 0;
    std::uint64_t framesDiffer = 0;
    std::uint64_t extraDrop = 0; ///< groups the reference keeps and this engine drops (possible new holes)
    std::uint64_t extraKeep = 0; ///< groups this engine keeps and the reference drops (extra drawn cells)
};

/// Percentile (nearest rank, p in [0, 1]) of a copy of the samples.
double Percentile(std::vector<std::uint64_t> v, double p) {
    if (v.empty()) return 0.0;
    std::sort(v.begin(), v.end());
    const auto k = static_cast<std::size_t>(std::ceil(p * static_cast<double>(v.size())));
    return static_cast<double>(v[std::min(v.size() - 1, k == 0 ? 0 : k - 1)]);
}

int RunBench(const Args& a, const TreeData& tree, const std::vector<ArmSpec>& specs) {
    std::string err;
    std::vector<int> threadList;
    if (!ParseThreadList(a.benchThreads, threadList)) {
        std::fprintf(stderr, "%s --bench-threads needs a list like 1,4,8 (1..64, no repeats)\n", kTag);
        return 2;
    }
    std::vector<PathFrame> frames;
    if (!ReadPathCsv(a.pathCsv, frames, err)) {
        std::fprintf(stderr, "%s %s\n", kTag, err.c_str());
        return 2;
    }
    const std::size_t nodeCount = tree.left.size();
    std::size_t groupCount = 0;
    for (std::size_t k = 0; k < nodeCount; ++k) {
        if (tree.left[k] < 0) groupCount = std::max(groupCount, static_cast<std::size_t>(tree.group[k]) + 1);
    }
    const std::size_t m = std::min<std::size_t>(a.benchFrames, frames.size());
    const bool avx2Cpu = nosp::x125::CpuHasAvx2FmaF16c();
    const bool nativeOk = !nosp::x125::kAvx2Compiled || avx2Cpu;

    Ort::Env env(ORT_LOGGING_LEVEL_WARNING, "nosp_x125_live_rebuilt_bench");
    Ort::MemoryInfo memInfo = Ort::MemoryInfo::CreateCpu(OrtArenaAllocator, OrtMemTypeDefault);
    std::vector<std::uint8_t> flush(static_cast<std::size_t>(a.benchFlushMb) << 20, 1);
    volatile std::uint64_t flushSink = 0;
    const auto flushCaches = [&flush, &flushSink]() {
        std::uint64_t acc = 0;
        for (std::size_t i = 0; i < flush.size(); i += 64) acc += flush[i]++;
        flushSink = flushSink + acc;
    };

    std::vector<std::uint8_t> tested(nodeCount, 0);
    std::vector<std::uint8_t> refKept(groupCount, 0);
    std::vector<std::uint8_t> kept(groupCount, 0);
    std::array<float, nosp::x125::kCameraFeatureDim> feat{};

    std::string csv = "# nosp_x125_live_rebuilt infer bench v1\n";
    char buf[1024];
    std::snprintf(buf, sizeof buf, "# frames=%zu flush_mb=%u threads=%s avx2_compiled=%d avx2_cpu=%d tree_nodes=%zu groups=%zu "
                                   "reference=ort_t1 timed=features+network+walk\n",
                  m, a.benchFlushMb, a.benchThreads.c_str(), nosp::x125::kAvx2Compiled ? 1 : 0, avx2Cpu ? 1 : 0, nodeCount,
                  groupCount);
    csv += buf;
    csv += "net,engine,threads,frames,median_ns,p90_ns,mean_ns,units_mean,unsure_mean,nodes,ref_kept_total,frames_mask_differs,"
           "extra_drop,extra_keep,output_bytes\n";

    for (const ArmSpec& spec : specs) {
        if (spec.kind != ArmKind::Net) continue;
        nosp::x125::CameraNet reference;
        if (!reference.Open(env, memInfo, spec.path, nodeCount, 1, err)) {
            std::fprintf(stderr, "%s net arm %s: %s\n", kTag, spec.name.c_str(), err.c_str());
            return 2;
        }
        std::vector<BenchEngine> engines;
        for (const int t : threadList) {
            BenchEngine e;
            e.label = "ort_t" + std::to_string(t);
            e.threads = t;
            e.net = std::make_unique<nosp::x125::CameraNet>();
            if (!e.net->Open(env, memInfo, spec.path, nodeCount, t, err)) {
                std::fprintf(stderr, "%s net arm %s: %s\n", kTag, spec.name.c_str(), err.c_str());
                return 2;
            }
            engines.push_back(std::move(e));
        }
        for (const std::string& w : spec.weights) {
            if (!nativeOk) break;
            BenchEngine e;
            e.mlp = std::make_unique<nosp::x125::NativeMlp>();
            if (!e.mlp->Load(w, nosp::x125::kCameraFeatureDim, nodeCount, err)) {
                std::fprintf(stderr, "%s net arm %s: %s\n", kTag, spec.name.c_str(), err.c_str());
                return 2;
            }
            const nosp::x125::WeightType t = e.mlp->OutputType();
            e.label = t == nosp::x125::WeightType::F16 ? "native_f16" : (t == nosp::x125::WeightType::I8 ? "native_i8" : "native_f32");
            engines.push_back(std::move(e));
        }
        for (BenchEngine& e : engines) e.ns.reserve(m);
        const float thr = nosp::x125::LogitThreshold(static_cast<double>(spec.tau));
        std::uint64_t refKeptTotal = 0;

        for (std::size_t i = 0; i < m; ++i) {
            const Vector3 eye = frames[i].pos;
            if (!nosp::x125::CameraFeatures(eye.x, eye.y, eye.z, a.target.x, a.target.y, a.target.z, a.unitRadius, feat.data())) {
                std::fprintf(stderr, "%s a bench camera lies at the rig centre\n", kTag);
                return 2;
            }
            std::copy(feat.begin(), feat.end(), reference.Features());
            reference.Run();
            static_cast<void>(nosp::x125::WalkTree(reference.Probs(), nodeCount, spec.tau, tree.left.data(), tree.right.data(),
                                                   tree.group.data(), tested.data(), refKept.data(), groupCount));
            for (const std::uint8_t k : refKept) refKeptTotal += k;
            for (BenchEngine& e : engines) {
                flushCaches(); // a live miss finds the weights cold: the draws of the frames since the last miss evicted them
                const auto t0 = Clock::now();
                std::size_t unitsNow = 0;
                if (e.mlp) {
                    if (!nosp::x125::CameraFeatures(eye.x, eye.y, eye.z, a.target.x, a.target.y, a.target.z, a.unitRadius,
                                                    e.mlp->Features())) {
                        return 2;
                    }
                    e.mlp->Hidden();
                    const nosp::x125::LazyCounts lc = nosp::x125::LazyWalk(*e.mlp, thr, nodeCount, tree.left.data(),
                                                                           tree.right.data(), tree.group.data(), tested.data(),
                                                                           kept.data(), groupCount);
                    unitsNow = lc.visited;
                    e.unsureTotal += lc.unsure;
                } else {
                    if (!nosp::x125::CameraFeatures(eye.x, eye.y, eye.z, a.target.x, a.target.y, a.target.z, a.unitRadius,
                                                    e.net->Features())) {
                        return 2;
                    }
                    e.net->Run();
                    unitsNow = nosp::x125::WalkTree(e.net->Probs(), nodeCount, spec.tau, tree.left.data(), tree.right.data(),
                                                    tree.group.data(), tested.data(), kept.data(), groupCount);
                }
                e.ns.push_back(NsSince(t0));
                e.unitsTotal += unitsNow;
                bool differs = false;
                for (std::size_t g = 0; g < groupCount; ++g) {
                    if (refKept[g] != 0 && kept[g] == 0) {
                        ++e.extraDrop;
                        differs = true;
                    } else if (refKept[g] == 0 && kept[g] != 0) {
                        ++e.extraKeep;
                        differs = true;
                    }
                }
                if (differs) ++e.framesDiffer;
            }
        }
        for (const BenchEngine& e : engines) {
            double mean = 0.0;
            for (const std::uint64_t v : e.ns) mean += static_cast<double>(v);
            mean = e.ns.empty() ? 0.0 : mean / static_cast<double>(e.ns.size());
            const double denom = m == 0 ? 1.0 : static_cast<double>(m);
            const std::uint64_t bytes = e.mlp ? e.mlp->OutputBytes()
                                              : static_cast<std::uint64_t>(nodeCount) * 256u * sizeof(float);
            std::snprintf(buf, sizeof buf, "%s,%s,%d,%zu,%.1f,%.1f,%.1f,%.3f,%.3f,%zu,%llu,%llu,%llu,%llu,%llu\n",
                          spec.name.c_str(), e.label.c_str(), e.threads, m, Percentile(e.ns, 0.5), Percentile(e.ns, 0.9), mean,
                          static_cast<double>(e.unitsTotal) / denom, static_cast<double>(e.unsureTotal) / denom, nodeCount,
                          static_cast<unsigned long long>(refKeptTotal), static_cast<unsigned long long>(e.framesDiffer),
                          static_cast<unsigned long long>(e.extraDrop), static_cast<unsigned long long>(e.extraKeep),
                          static_cast<unsigned long long>(bytes));
            csv += buf;
            std::fprintf(stderr, "%s bench %s %s: median %.1f us, p90 %.1f us, units %.0f of %zu, extra drop %llu, extra keep %llu\n",
                         kTag, spec.name.c_str(), e.label.c_str(), Percentile(e.ns, 0.5) / 1000.0, Percentile(e.ns, 0.9) / 1000.0,
                         static_cast<double>(e.unitsTotal) / denom, nodeCount, static_cast<unsigned long long>(e.extraDrop),
                         static_cast<unsigned long long>(e.extraKeep));
        }
    }
    std::snprintf(buf, sizeof buf, "# flush_sink=%llu\n", static_cast<unsigned long long>(flushSink));
    csv += buf;
    return WriteText(a.outPrefix + "_infer_bench.csv", csv) ? 0 : 1;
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

    // ---- rework 2026-11-16: the native network, the lazy walk, the budget and the lookup hint ----

    // Half floats: exact values, a subnormal and the sign.
    expect(nosp::x125::HalfToFloat(0x3C00u) == 1.0f && nosp::x125::HalfToFloat(0xC000u) == -2.0f &&
               nosp::x125::HalfToFloat(0x0001u) == std::ldexp(1.0f, -24) && nosp::x125::HalfToFloat(0x0000u) == 0.0f,
           "HalfToFloat: 1, -2, the smallest subnormal and zero");
    expect(std::fabs(nosp::x125::LogitThreshold(0.5)) < 1e-7f && std::isinf(nosp::x125::LogitThreshold(0.0)) &&
               std::fabs(nosp::x125::LogitThreshold(0.25) - std::log(1.0f / 3.0f)) < 1e-6f,
           "LogitThreshold: logit(0.5) = 0, logit(0) = -inf, logit(0.25) = log(1/3)");

    // A tiny network in the flow's file format: 5 -> 8 (ReLU, float32) -> 3 (sigmoid), the output layer in f32, f16 and int8.
    const auto put = [](std::vector<std::uint8_t>& b, const void* p, std::size_t n) {
        const auto* c = static_cast<const std::uint8_t*>(p);
        b.insert(b.end(), c, c + n);
    };
    const auto putU32 = [&put](std::vector<std::uint8_t>& b, std::uint32_t v) { put(b, &v, 4); };
    std::array<float, 40> w1{};
    std::array<float, 8> b1{};
    std::array<float, 24> w2{};
    std::array<float, 3> b2 = { 0.1f, -0.2f, 0.05f };
    for (std::size_t i = 0; i < w1.size(); ++i) w1[i] = 0.05f * static_cast<float>(static_cast<int>(i % 7) - 3);
    for (std::size_t i = 0; i < b1.size(); ++i) b1[i] = 0.01f * static_cast<float>(i);
    for (std::size_t i = 0; i < w2.size(); ++i) w2[i] = 0.3f * static_cast<float>(static_cast<int>(i % 5) - 2) + 0.0137f;
    const std::array<float, 5> x = { 0.6f, -0.8f, 0.0f, 0.7f, 1.0f };
    std::array<float, 8> h{};
    for (std::size_t o = 0; o < 8; ++o) {
        float z = b1[o];
        for (std::size_t i = 0; i < 5; ++i) z += w1[o * 5 + i] * x[i];
        h[o] = z > 0.0f ? z : 0.0f;
    }
    std::array<float, 3> exact{};
    for (std::size_t k = 0; k < 3; ++k) {
        float z = b2[k];
        for (std::size_t i = 0; i < 8; ++i) z += w2[k * 8 + i] * h[i];
        exact[k] = z;
    }
    const auto build = [&](std::uint32_t type) {
        std::vector<std::uint8_t> b;
        put(b, nosp::x125::kMlpMagic, 8);
        putU32(b, nosp::x125::kMlpVersion);
        putU32(b, 2);
        putU32(b, 5); putU32(b, 8); putU32(b, 0); putU32(b, 1);
        put(b, w1.data(), sizeof w1);
        put(b, b1.data(), sizeof b1);
        const std::array<float, 8> zero8{};
        put(b, zero8.data(), sizeof zero8);
        putU32(b, 8); putU32(b, 3); putU32(b, type); putU32(b, 2);
        std::array<float, 3> scale = { 1.0f, 1.0f, 1.0f };
        std::array<float, 3> rowErr{};
        if (type == 0) {
            put(b, w2.data(), sizeof w2);
        } else if (type == 1) {
            // round to half by truncating the mantissa (exact for these test values within 2^-11 relative): the stored error is
            // measured, so any rounding is covered by the margin
            for (std::size_t i = 0; i < w2.size(); ++i) {
                std::uint32_t bits = 0;
                std::memcpy(&bits, &w2[i], 4);
                const std::uint32_t sign = (bits >> 16) & 0x8000u;
                const int e = static_cast<int>((bits >> 23) & 0xFFu) - 127 + 15;
                const std::uint16_t hv = static_cast<std::uint16_t>(sign | (static_cast<std::uint32_t>(e) << 10) | ((bits >> 13) & 0x3FFu));
                put(b, &hv, 2);
                const std::size_t k = i / 8;
                rowErr[k] = std::max(rowErr[k], std::fabs(w2[i] - nosp::x125::HalfToFloat(hv)));
            }
        } else {
            for (std::size_t k = 0; k < 3; ++k) {
                float mx = 0.0f;
                for (std::size_t i = 0; i < 8; ++i) mx = std::max(mx, std::fabs(w2[k * 8 + i]));
                scale[k] = mx / 127.0f;
            }
            for (std::size_t i = 0; i < w2.size(); ++i) {
                const std::size_t k = i / 8;
                const auto q = static_cast<std::int8_t>(std::lround(w2[i] / scale[k]));
                put(b, &q, 1);
                rowErr[k] = std::max(rowErr[k], std::fabs(w2[i] - static_cast<float>(q) * scale[k]));
            }
        }
        put(b, b2.data(), sizeof b2);
        if (type == 2) put(b, scale.data(), sizeof scale);
        put(b, rowErr.data(), sizeof rowErr);
        return b;
    };
    for (std::uint32_t type = 0; type < 3; ++type) {
        const std::vector<std::uint8_t> bytes = build(type);
        nosp::x125::NativeMlp mlp;
        std::string mlpErr;
        const bool loaded = mlp.LoadFromBytes(bytes.data(), bytes.size(), 5, 3, mlpErr);
        expect(loaded, "NativeMlp reads the flow's weight format (f32, f16, i8 output layer)");
        if (!loaded) continue;
        std::copy(x.begin(), x.end(), mlp.Features());
        mlp.Hidden();
        bool within = true;
        for (std::size_t k = 0; k < 3; ++k) {
            const float z = mlp.Logit(k);
            if (std::fabs(z - exact[k]) > mlp.Margin(k, z)) within = false;
            if (type == 0 && std::fabs(z - exact[k]) > 1e-5f) within = false;
        }
        expect(within, "NativeMlp: every logit lies within its margin of the float32 logit (float32: equal)");
        nosp::x125::NativeMlp rejected; // the negative loads run on their own object, never on the network under test
        expect(!rejected.LoadFromBytes(bytes.data(), bytes.size(), 5, 4, mlpErr), "NativeMlp rejects a wrong output width");
        expect(!rejected.LoadFromBytes(bytes.data(), bytes.size() - 1, 5, 3, mlpErr), "NativeMlp rejects a truncated file");
        expect(rejected.Layers() == 0, "a rejected load leaves the network empty");
        expect(!mlp.LoadFromBytes(bytes.data(), bytes.size(), 5, 4, mlpErr) && mlp.Layers() == 2 && mlp.Outputs() == 3,
               "a rejected load leaves a loaded network unchanged (transactional)");

        // The lazy walk: a root (unit 0) with two leaves (units 1, 2 -> groups 0, 1). For every threshold, a group the exact
        // network keeps is never dropped (the margin is conservative), and float32 gives exactly the exact walk.
        const std::array<std::int32_t, 3> lzLeft = { 1, -1, -1 };
        const std::array<std::int32_t, 3> lzRight = { 2, -1, -1 };
        const std::array<std::int32_t, 3> lzGroup = { -1, 0, 1 };
        bool conservative = true;
        bool exactF32 = true;
        for (int step = -40; step <= 40; ++step) {
            const float thr = 0.05f * static_cast<float>(step);
            std::array<std::uint8_t, 3> lzTested{};
            std::array<std::uint8_t, 2> lzKept{};
            const nosp::x125::LazyCounts lc = nosp::x125::LazyWalk(mlp, thr, 3, lzLeft.data(), lzRight.data(), lzGroup.data(),
                                                                   lzTested.data(), lzKept.data(), 2);
            const bool rootOk = exact[0] >= thr;
            const std::array<bool, 2> want = { rootOk && exact[1] >= thr, rootOk && exact[2] >= thr };
            for (std::size_t g = 0; g < 2; ++g) {
                if (want[g] && lzKept[g] == 0) conservative = false;
                if (type == 0 && (lzKept[g] != 0) != want[g] && std::fabs(exact[g + 1] - thr) > 1e-4f) exactF32 = false;
            }
            if (lc.visited < 1 || lc.visited > 3) conservative = false;
        }
        expect(conservative, "LazyWalk never drops a group the float32 network keeps");
        expect(exactF32, "LazyWalk with a float32 output layer is idea 100's walk");
    }

    // The fallback budget: credit accrues per frame up to the cap; a miss runs at credit >= 0 and pays its cost.
    double credit = 0.0;
    credit = AccrueCredit(credit, 10.0, 30.0);
    expect(MissMayRun(credit) && credit == 10.0, "the first miss runs");
    credit -= 25.0;
    expect(!MissMayRun(credit), "a miss after a costly one falls back while the credit is negative");
    credit = AccrueCredit(AccrueCredit(credit, 10.0, 30.0), 10.0, 30.0);
    expect(MissMayRun(credit) && credit == 5.0, "the debt is paid by the following frames");
    for (int i = 0; i < 10; ++i) credit = AccrueCredit(credit, 10.0, 30.0);
    expect(credit == 30.0, "the credit is capped");

    // The lookup hint: the arm's last slot is tested first, and a stale hint falls back to the scan.
    nosp::x125::BallCache hinted(3, 1);
    hinted.Store(0, 0.0, 0.0, 0.0, 2.0, 1, 1);
    hinted.Store(1, 1.0, 0.0, 0.0, 2.0, 1, 1);
    expect(hinted.Find(0.5, 0.0, 0.0, 1) == 1, "Find tests the hinted slot first");
    expect(hinted.Find(0.5, 0.0, 0.0) == 0, "without a hint the first holding slot wins");
    expect(hinted.Find(-1.5, 0.0, 0.0, 1) == 0, "a hint whose ball misses falls back to the scan");
    expect(hinted.Find(9.0, 0.0, 0.0, 2) == -1 && hinted.Find(9.0, 0.0, 0.0, 7) == -1, "an unused or out-of-range hint is ignored");

    // The thread-list parser of --bench-threads, and the weight spec.
    std::vector<int> tl;
    expect(ParseThreadList("1,4,8", tl) && tl.size() == 3 && tl[2] == 8, "ParseThreadList reads 1,4,8");
    expect(!ParseThreadList("1,1", tl) && !ParseThreadList("0", tl) && !ParseThreadList("", tl), "ParseThreadList rejects bad lists");
    std::string wName;
    std::string wPath;
    expect(ParseWeightSpec("net_seed7=C:/w/x.bin", wName, wPath, err) && wName == "net_seed7" && wPath == "C:/w/x.bin",
           "--net-weights NAME=PATH keeps a drive-letter path");
    std::fprintf(stderr, "%s self-check: avx2_compiled=%d avx2_cpu=%d\n", kTag, nosp::x125::kAvx2Compiled ? 1 : 0,
                 nosp::x125::CpuHasAvx2FmaF16c() ? 1 : 0);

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
    if (args.benchInfer) return RunBench(args, tree, specs);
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
