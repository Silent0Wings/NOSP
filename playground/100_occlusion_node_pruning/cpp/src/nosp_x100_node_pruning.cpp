// nosp_x100_node_pruning - idea 100 (a network that switches off tree nodes from the camera position). Two modes.
// Plan: .ignore/implementation/plan_occlusion_node_pruning.md, sections 3.2, 3.5 and 4. Idea 92's tool, copied and renamed.
// Geometry (buckets, groups, back-face and group removal, ball veto): idea 79's sources, compiled by path, never copied.
//
//   nosp_x100_node_pruning --self-check
//   nosp_x100_node_pruning [--mode draw] [--mesh OBJ] --target x,y,z --shell-distances a,b,c --directions N --max-group N
//                        --margin X --poses CSV --view-rows FILE --out PREFIX --width 1024 --height 1024 --fovy F
//                        --warmup W --repeats R --draws N --order-seed S
//                        --arm NAME=backface --arm NAME=net:MASKPATH --arm NAME=viewmask:MASKPATH --arm NAME=backface_point
//                        [--no-discrete] [--allow-battery]
//                        [--adaptive --adaptive-min-rounds M --adaptive-step S --adaptive-boot FILE --adaptive-dirs FILE
//                         --adaptive-num ARM[,ARM...] --adaptive-den ARM --adaptive-aa-half-width H --adaptive-margin X
//                         [--adaptive-level L] [--adaptive-futile-half-width F] [--adaptive-rewarm-gap-ms G]
//                         [--adaptive-resident-mb B]]
//   nosp_x100_node_pruning --mode labels [--mesh OBJ] --poses CSV --view-rows FILE --rays R --max-group N --out PREFIX
//
// Draw mode writes PREFIX_draw.csv (columns view,entry,arm,kept_triangles,median_ns,min_ns), PREFIX_upload.csv (columns
// entry,arm,kept_triangles,upload_ns) and PREFIX_cpu.csv. median_ns and min_ns are PER DRAW: the query time of the N = --draws
// consecutive DrawMesh calls, divided by N. Exit codes: 0 ok, 1 write failure, 2 usage or input error, 3 not on AC power
// without --allow-battery.
//
// The arms are full and full_b (two separate uploads of the full mesh: the A/A control), then each --arm. Every arm of a
// view resolves to one uploaded mesh. A mesh is drawn once per round, and arms that resolve to the same mesh share its
// time. Round order: idea 80's rule, one std::mt19937 stream seeded by --order-seed, redrawn until no two draws of one mesh
// are adjacent, including across rounds.
//
// Arm kinds. backface and net:MASKPATH are idea 92's (per bucket entry). viewmask:MASKPATH reads a (views x G) uint8 file,
// row k for the k-th row of --view-rows, 1 = remove the group; backface_point is exact back-face culling at the camera
// position with the ball veto. Both per-view arms are built and uploaded once per view, before its rounds, and freed after
// it; their draw rows report entry -2.
//
// Labels mode (plan section 3.2): for each row of --view-rows, R x R primary rays through the pose's camera, closest hit
// against the full mesh, and the group of every hit triangle marked visible. Writes PREFIX_visible.bin (uint8, views x G,
// row-major) and PREFIX_rows.txt (the rows in order).
//
// --adaptive (opt-in, owner decision 61 item 6; x100_adaptive.hpp): the views are timed in passes, the first with M timed
// rounds per view, each later one adding S, up to --repeats; after each pass the mesh stops early when its A/A half-width
// is at most H and the worst --adaptive-num arm over --adaptive-den has a bootstrap CI (the score stage's, over whole
// directions: --adaptive-boot holds the resamples, --adaptive-dirs each view's direction position) entirely below 1 - X
// or above 1 + X (clear), or entirely inside [1 - X, 1 + X] with a half-width at most F (futile, default 0.003; 0 is
// off). Each view's meshes are uploaded once, on its first visit, into the view's own buffers and kept resident for the
// later passes while they fit in B MB (default 6144, capped by the driver's free video memory minus 1024 MB); a view
// that does not fit is uploaded again on each pass, as before. A later pass runs a view's --warmup rounds again only
// when its buffers were uploaded again or more than G ms (default 1000) passed since the last GPU round; later passes
// only add timed rounds, and a view's median is over all of them. The header adds the adaptive settings, rounds_used,
// the stop reason, the residency and, per pass, whether warm-up ran. x100_adaptive.hpp has the rules.
// Without --adaptive the run is the single pass of the recorded runs, unchanged (output, draw order, upload order and
// both random streams), and the header has no adaptive line.
//
// --no-discrete only records the request in the header. The discrete-GPU exports are compiled in (NOSP_X100_DISCRETE_EXPORTS,
// set by CMake), and the driver reads them when the exe starts, so this binary cannot drop them at run time. The renderer
// line of the header is the record of which GPU drew.

#include "x79_contract.hpp"

#include "x100_adaptive.hpp"
#include "x100_gl_timer.hpp"

#include "PowerStatus.hpp"
#include "nosp/camera/OrbitRig.hpp"
#include "nosp/camera/ViewpointMetricProfiler.hpp"
#include "nosp/render/MeshAsset.hpp"
#include "nosp/spatial/CountedTree.hpp"
#include "nosp/spatial/DatasetProvenance.hpp"
#include "nosp/spatial/StructureExporters.hpp"

#include "raylib.h"
#include "rlgl.h"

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

// glGetIntegerv and glGetError are GL 1.1, exported by opengl32 (linked; declared as x100_gl_timer.cpp declares glFinish,
// so the Windows headers stay out). Used only by --adaptive, for the free video memory of GL_NVX_gpu_memory_info.
#if defined(_WIN32)
extern "C" __declspec(dllimport) void __stdcall glGetIntegerv(unsigned int pname, int* data);
extern "C" __declspec(dllimport) unsigned int __stdcall glGetError(void);
#else
extern "C" void glGetIntegerv(unsigned int pname, int* data);
extern "C" unsigned int glGetError(void);
#endif

// Hybrid-graphics hints. NvOptimusEnablement and AmdPowerXpressRequestHighPerformance are read by the NVIDIA and AMD
// drivers when the exe starts (the same exports as NeuralIndexDemo's NOSP_PREFER_DISCRETE_GPU build). They are compiled in
// only when CMake sets NOSP_X100_DISCRETE_EXPORTS to 1, which is the default.
#if !defined(NOSP_X100_DISCRETE_EXPORTS)
#define NOSP_X100_DISCRETE_EXPORTS 0
#endif
#if NOSP_X100_DISCRETE_EXPORTS && defined(_WIN32)
extern "C" {
__declspec(dllexport) unsigned long NvOptimusEnablement = 1;
__declspec(dllexport) int AmdPowerXpressRequestHighPerformance = 1;
}
constexpr int kDiscreteExportsCompiled = 1;
#else
constexpr int kDiscreteExportsCompiled = 0;
#endif

namespace {

constexpr const char* kTag = "[x100_node_pruning]";
constexpr int kNoUnit = -3;          // no draw was timed before this round
constexpr int kPerViewEntry = -2;    // draw and upload rows of a per-view arm (viewmask, backface_point)
constexpr int kMaxOrderDraws = 10000;
constexpr std::uint32_t kMaxSide = 8192;
constexpr unsigned int kGlNvxCurrentAvailableVidmem = 0x9049; // GL_GPU_MEMORY_INFO_CURRENT_AVAILABLE_VIDMEM_NVX, in KB

/// Free video memory in MB from GL_NVX_gpu_memory_info, or -1 when the driver does not report it (the GL error the
/// query raises then is cleared). Needs a current context.
std::int64_t FreeVidmemMb() noexcept {
    for (int i = 0; i < 16 && glGetError() != 0; ++i) {} // earlier errors, bounded
    int kb = -1;
    glGetIntegerv(kGlNvxCurrentAvailableVidmem, &kb);
    const bool ok = glGetError() == 0 && kb > 0;
    return ok ? static_cast<std::int64_t>(kb) / 1024 : -1;
}

// ---- arguments -----------------------------------------------------------------------------------------

struct ArmArg {
    enum class Kind { Backface, Net, ViewMask, BackfacePoint };
    std::string name;
    Kind kind = Kind::Backface;
    std::string maskPath;                  ///< Net and ViewMask
    std::vector<std::uint8_t> removeGroup; ///< Net: entries x groups; ViewMask: views x groups; row-major, 1 = remove
};

/// True for the arms whose kept mesh depends on the view, built per view (ViewMask, BackfacePoint).
bool IsPerView(const ArmArg& arm) noexcept {
    return arm.kind == ArmArg::Kind::ViewMask || arm.kind == ArmArg::Kind::BackfacePoint;
}

struct Args {
    bool selfCheck = false;
    bool noDiscrete = false;
    bool allowBattery = false;
    std::set<std::string> given; ///< every value flag that appeared, for the required-argument checks
    std::string mode = "draw";   ///< draw | labels
    std::string meshPath;
    Vector3 target{};
    std::vector<float> shells;
    std::uint32_t directions = 0;
    std::uint32_t maxGroup = 0;
    float margin = 0.0f;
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
    std::uint32_t rays = 0;  ///< labels: R x R primary rays per pose, 16..128
    std::vector<std::string> armSpecs;
    // --adaptive (x100_adaptive.hpp); off by default
    bool adaptive = false;
    std::uint32_t adaptiveMinRounds = 0;
    std::uint32_t adaptiveStep = 0;
    std::string adaptiveBoot;
    std::string adaptiveDirs;
    std::vector<std::string> adaptiveNum;
    std::string adaptiveDen;
    float adaptiveAaHalfWidth = 0.0f;
    float adaptiveMargin = 0.0f;
    float adaptiveLevel = 0.95f;
    float adaptiveFutileHalfWidth = static_cast<float>(nosp::x100::kDefaultFutileHalfWidth);
    std::uint32_t adaptiveRewarmGapMs = nosp::x100::kDefaultRewarmGapMs;
    std::uint32_t adaptiveResidentMb = nosp::x100::kDefaultResidentMb;
};

void Usage() {
    std::fprintf(stderr,
                 "usage: nosp_x100_node_pruning --self-check\n"
                 "       nosp_x100_node_pruning [--mode draw] [--mesh OBJ] --target x,y,z --shell-distances a,b,c\n"
                 "                        --directions N --max-group N --margin X --poses CSV --view-rows FILE --out PREFIX\n"
                 "                        [--width W] [--height H] --fovy F --warmup W --repeats R --draws N --order-seed S\n"
                 "                        [--arm NAME=backface | --arm NAME=net:MASKPATH | --arm NAME=viewmask:MASKPATH |\n"
                 "                         --arm NAME=backface_point]... [--no-discrete] [--allow-battery]\n"
                 "                        [--adaptive --adaptive-min-rounds M --adaptive-step S --adaptive-boot FILE\n"
                 "                         --adaptive-dirs FILE --adaptive-num ARM[,ARM] --adaptive-den ARM\n"
                 "                         --adaptive-aa-half-width H --adaptive-margin X [--adaptive-level L]\n"
                 "                         [--adaptive-futile-half-width F] [--adaptive-rewarm-gap-ms G]\n"
                 "                         [--adaptive-resident-mb B]]\n"
                 "       nosp_x100_node_pruning --mode labels [--mesh OBJ] --poses CSV --view-rows FILE --rays R\n"
                 "                        --max-group N --out PREFIX\n"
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
    if (flag == "--mode") {
        a.mode = v;
        return true;
    }
    if (flag == "--mesh") { a.meshPath = v; return true; }
    if (flag == "--poses") { a.posesPath = v; return true; }
    if (flag == "--view-rows") { a.viewRowsPath = v; return true; }
    if (flag == "--out") { a.outPrefix = v; return true; }
    if (flag == "--arm") { a.armSpecs.push_back(v); return true; }
    if (flag == "--adaptive-boot") { a.adaptiveBoot = v; return true; }
    if (flag == "--adaptive-dirs") { a.adaptiveDirs = v; return true; }
    if (flag == "--adaptive-den") { a.adaptiveDen = v; return true; }
    if (flag == "--adaptive-num") {
        a.adaptiveNum.clear();
        for (const std::string& part : Split(v, ',')) {
            if (part.empty()) return Bad(flag, "a comma-separated list of arm names");
            a.adaptiveNum.push_back(part);
        }
        return true;
    }
    if (flag == "--adaptive-aa-half-width" || flag == "--adaptive-margin" || flag == "--adaptive-futile-half-width") {
        float f = 0.0f;
        if (!ParseFloat(v, f) || f < 0.0f || f >= 1.0f) return Bad(flag, "a finite value in [0, 1)");
        if (flag == "--adaptive-margin") a.adaptiveMargin = f;
        else if (flag == "--adaptive-futile-half-width") a.adaptiveFutileHalfWidth = f;
        else a.adaptiveAaHalfWidth = f;
        return true;
    }
    if (flag == "--adaptive-level") {
        float f = 0.0f;
        if (!ParseFloat(v, f) || !(f > 0.0f) || !(f < 1.0f)) return Bad(flag, "a value in (0, 1)");
        a.adaptiveLevel = f;
        return true;
    }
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

    std::uint32_t u = 0;
    if (!ParseU32(v, u)) return Bad(flag, "a non-negative integer");
    if (flag == "--warmup") { a.warmup = u; return true; }
    if (flag == "--order-seed") { a.orderSeed = u; return true; }
    if (flag == "--adaptive-rewarm-gap-ms") { a.adaptiveRewarmGapMs = u; return true; }  // 0: re-warm after any gap
    if (flag == "--adaptive-resident-mb") { a.adaptiveResidentMb = u; return true; }     // 0: nothing resident
    if (u == 0) return Bad(flag, "an integer > 0");
    if (flag == "--directions") a.directions = u;
    else if (flag == "--max-group") a.maxGroup = u;
    else if (flag == "--repeats") a.repeats = u;
    else if (flag == "--draws") a.draws = u;
    else if (flag == "--adaptive-min-rounds") a.adaptiveMinRounds = u;
    else if (flag == "--adaptive-step") a.adaptiveStep = u;
    else if (flag == "--rays") {
        if (u < 16 || u > 128) return Bad(flag, "an integer in 16..128");
        a.rays = u;
    }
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
        "--mode", "--mesh", "--target", "--shell-distances", "--directions", "--max-group", "--margin", "--poses",
        "--view-rows", "--out", "--width", "--height", "--fovy", "--warmup", "--repeats", "--draws", "--order-seed",
        "--rays", "--arm", "--adaptive-min-rounds", "--adaptive-step", "--adaptive-boot", "--adaptive-dirs",
        "--adaptive-num", "--adaptive-den", "--adaptive-aa-half-width", "--adaptive-margin", "--adaptive-level",
        "--adaptive-futile-half-width", "--adaptive-rewarm-gap-ms", "--adaptive-resident-mb"};
    for (int i = 1; i < argc; ++i) {
        const std::string arg = argv[i];
        if (arg == "--help" || arg == "-h") return false;
        if (arg == "--self-check") { a.selfCheck = true; continue; }
        if (arg == "--no-discrete") { a.noDiscrete = true; continue; }
        if (arg == "--allow-battery") { a.allowBattery = true; continue; }
        if (arg == "--adaptive") { a.adaptive = true; continue; }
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
    if (a.mode == "labels") {
        for (const char* f : {"--poses", "--view-rows", "--rays", "--max-group", "--out"}) {
            ok = Need(a, f) && ok;
        }
        if (!a.armSpecs.empty()) {
            std::fprintf(stderr, "%s --arm is for --mode draw only\n", kTag);
            ok = false;
        }
        if (a.adaptive) {
            std::fprintf(stderr, "%s --adaptive is for --mode draw only\n", kTag);
            ok = false;
        }
        return ok;
    }
    if (a.adaptive) {
        for (const char* f : {"--adaptive-min-rounds", "--adaptive-step", "--adaptive-boot", "--adaptive-dirs",
                              "--adaptive-num", "--adaptive-den", "--adaptive-aa-half-width", "--adaptive-margin"}) {
            ok = Need(a, f) && ok;
        }
    } else {
        for (const char* f : {"--adaptive-min-rounds", "--adaptive-step", "--adaptive-boot", "--adaptive-dirs",
                              "--adaptive-num", "--adaptive-den", "--adaptive-aa-half-width", "--adaptive-margin",
                              "--adaptive-level", "--adaptive-futile-half-width", "--adaptive-rewarm-gap-ms",
                              "--adaptive-resident-mb"}) {
            if (a.given.count(f) != 0) {
                std::fprintf(stderr, "%s %s needs --adaptive\n", kTag, f);
                ok = false;
            }
        }
    }
    for (const char* f : {"--target", "--shell-distances", "--directions", "--max-group", "--margin", "--poses",
                          "--view-rows", "--out", "--fovy", "--warmup", "--repeats", "--draws", "--order-seed"}) {
        ok = Need(a, f) && ok;
    }
    return ok;
}

// NAME=backface | NAME=backface_point | NAME=net:MASKPATH | NAME=viewmask:MASKPATH. NAME is [A-Za-z0-9_.-]+ and not one
// of the two reserved arms (full, full_b).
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
        err = "--arm needs NAME=backface, NAME=backface_point, NAME=net:MASKPATH or NAME=viewmask:MASKPATH (NAME: "
              "[A-Za-z0-9_.-]+, not full or full_b): " + text;
        return false;
    }
    spec = ArmArg{};
    spec.name = text.substr(0, eq);
    const std::string kind = text.substr(eq + 1);
    if (kind == "backface") {
        spec.kind = ArmArg::Kind::Backface;
        return true;
    }
    if (kind == "backface_point") {
        spec.kind = ArmArg::Kind::BackfacePoint;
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
    if (kind.rfind("viewmask:", 0) == 0) {
        spec.maskPath = kind.substr(std::string("viewmask:").size());
        if (spec.maskPath.empty()) {
            err = "--arm " + spec.name + " viewmask needs a mask path";
            return false;
        }
        spec.kind = ArmArg::Kind::ViewMask;
        return true;
    }
    err = "--arm " + spec.name + ": unknown kind (use backface, backface_point, net:MASKPATH or viewmask:MASKPATH)";
    return false;
}

// A mask is one byte per row x group, row-major, each 0 or 1 (1 = remove the group), as idea 79 writes it.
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

// ---- the removal plan (CPU only, before any window) ----------------------------------------------------

/// One kept mesh that can be uploaded: the full mesh (slots 0 and 1), one arm's kept triangles of one entry, or one
/// per-view arm's kept triangles of one view (entry -2, built in the view loop).
struct Slot {
    std::string label;                 ///< the arm that first asked for this mesh
    std::int32_t entry = -1;           ///< bucket entry, -1 for the two full meshes, kPerViewEntry for a per-view slot
    std::size_t kept = 0;              ///< triangles drawn
    std::vector<std::uint8_t> removed; ///< per triangle, 1 = removed; empty for the full meshes
};

struct Plan {
    std::vector<Slot> slots;                       ///< slot 0 = full, slot 1 = full_b
    std::vector<std::vector<std::size_t>> armSlot; ///< per entry, per user arm: the slot it draws (0 for per-view arms)
};

/// Per entry and bucket arm: MarkBackfaceRemoval, then for a net arm AddGroupRemoval with that entry's mask row, then
/// ApplyBallVeto, as idea 79's BuildEntries. An entry that removes nothing or everything draws the full mesh (slot 0).
/// Identical masks within one entry share one slot. Per-view arms are skipped here (slot 0 for now): BuildViewSlots
/// fills them for each view.
void BuildPlan(std::span<const Triangle> tris, const Topology& topo, const Groups& groups, const Bucket& bucket,
               const std::vector<ArmArg>& arms, Plan& plan) {
    const std::size_t triCount = tris.size();
    const std::size_t entryCount = bucket.entries.size();
    const std::size_t groupCount = groups.desc.size();

    plan.slots.clear();
    plan.slots.push_back(Slot{ "full", -1, triCount, {} });
    plan.slots.push_back(Slot{ "full_b", -1, triCount, {} });
    plan.armSlot.assign(entryCount, std::vector<std::size_t>(arms.size(), 0));

    std::vector<std::vector<std::uint8_t>> masks(arms.size());
    for (std::size_t e = 0; e < entryCount; ++e) {
        const BucketEntry& be = bucket.entries[e];
        for (std::size_t a = 0; a < arms.size(); ++a) {
            const ArmArg& arm = arms[a];
            if (IsPerView(arm)) {
                plan.armSlot[e][a] = 0;
                continue;
            }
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

/// The per-view arms of camera row \p row (the k-th row of --view-rows): MarkBackfaceRemoval at the camera position with
/// radius 0, then for a viewmask arm AddGroupRemoval with that row of its mask (the union: the group step must come after
/// the back-face step, because MarkBackfaceRemoval overwrites every entry), then ApplyBallVeto at the camera position with
/// radius 0. Sets armSlot[a] to firstSlot + j for the j-th slot this view adds to viewSlots (identical masks share one
/// slot), or to 0 when the mask removes nothing or everything. viewSlots and mask are caller-owned, reserved once.
/// Confirmed by the main session: this order (back-face, then the group union, then the veto) is the contract's and idea
/// 92's BuildPlan; plan section 3.5 lists the steps in a different order, but the set of removed triangles is the same.
void BuildViewSlots(std::span<const Triangle> tris, const Topology& topo, const Groups& groups,
                    const std::vector<ArmArg>& arms, std::size_t row, const Camera3D& camera, std::size_t firstSlot,
                    std::vector<std::size_t>& armSlot, std::vector<Slot>& viewSlots, std::vector<std::uint8_t>& mask) {
    const std::size_t triCount = tris.size();
    const std::size_t groupCount = groups.desc.size();
    viewSlots.clear();
    for (std::size_t a = 0; a < arms.size(); ++a) {
        const ArmArg& arm = arms[a];
        if (!IsPerView(arm)) continue;
        mask.assign(triCount, 0);
        MarkBackfaceRemoval(tris, topo.closedTriangle, camera.position, 0.0f, mask);
        if (arm.kind == ArmArg::Kind::ViewMask) {
            AddGroupRemoval(groups, std::span<const std::uint8_t>(arm.removeGroup).subspan(row * groupCount, groupCount),
                            mask);
        }
        ApplyBallVeto(topo, camera.position, 0.0f, mask);
        const auto removed = static_cast<std::size_t>(std::count(mask.begin(), mask.end(), std::uint8_t{ 1 }));
        if (removed == 0 || removed == triCount) {
            armSlot[a] = 0;
            continue;
        }
        std::size_t slot = 0; // firstSlot >= 2, so 0 means "not found"
        for (std::size_t j = 0; j < viewSlots.size() && slot == 0; ++j) {
            if (viewSlots[j].removed == mask) slot = firstSlot + j;
        }
        if (slot == 0) {
            viewSlots.push_back(Slot{ arm.name, kPerViewEntry, triCount - removed, mask });
            slot = firstSlot + viewSlots.size() - 1;
        }
        armSlot[a] = slot;
    }
}

/// The kept triangles of \p slot as a raylib mesh: non-indexed, three vertices per triangle, normals per face, white.
/// Built in CPU memory only; the caller uploads it. Its arrays belong to the mesh until UnloadMesh.
Mesh BuildKeptMesh(std::span<const Triangle> tris, const Slot& slot) {
    const std::size_t vertexCount = slot.kept * 3;
    Mesh m{};
    m.triangleCount = static_cast<int>(slot.kept);
    m.vertexCount = static_cast<int>(vertexCount);
    m.vertices = static_cast<float*>(MemAlloc(static_cast<unsigned>(vertexCount * 3 * sizeof(float))));
    m.normals = static_cast<float*>(MemAlloc(static_cast<unsigned>(vertexCount * 3 * sizeof(float))));
    m.colors = static_cast<unsigned char*>(MemAlloc(static_cast<unsigned>(vertexCount * 4)));

    std::size_t v = 0;
    for (std::size_t t = 0; t < tris.size(); ++t) {
        if (!slot.removed.empty() && slot.removed[t] != 0) continue;
        const Vector3 p[3] = { tris[t].v0, tris[t].v1, tris[t].v2 };
        const Vector3 n = Vector3Normalize(Vector3CrossProduct(Vector3Subtract(p[1], p[0]), Vector3Subtract(p[2], p[0])));
        for (int k = 0; k < 3; ++k, ++v) {
            m.vertices[3 * v + 0] = p[k].x;
            m.vertices[3 * v + 1] = p[k].y;
            m.vertices[3 * v + 2] = p[k].z;
            m.normals[3 * v + 0] = n.x;
            m.normals[3 * v + 1] = n.y;
            m.normals[3 * v + 2] = n.z;
            m.colors[4 * v + 0] = 255;
            m.colors[4 * v + 1] = 255;
            m.colors[4 * v + 2] = 255;
            m.colors[4 * v + 3] = 255;
        }
    }
    return m;
}

// ---- raylib and GL owners (created after the plan, destroyed before CloseWindow) -----------------------

/// Hidden window with a current GL context. Its destructor is the last resource released.
class RaylibWindow {
public:
    RaylibWindow(int width, int height) {
        SetConfigFlags(FLAG_WINDOW_HIDDEN);
        InitWindow(width, height, "nosp_x100_node_pruning");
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

/// The GPU copy of one kept mesh (strict RAII: UnloadMesh while the window is alive). Lazily loaded by the caller.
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
    /// Unloads the GPU copy now (a per-view mesh is freed after its view).
    void Free() noexcept { Release(); }
    [[nodiscard]] bool Loaded() const noexcept { return loaded_; }
    [[nodiscard]] const Mesh& Get() const noexcept { return mesh_; }
    /// Frees the CPU arrays of an uploaded mesh and keeps its GPU buffers (only the --adaptive resident copies, which
    /// would otherwise hold a second copy of every resident view in RAM). Safe for DrawMesh on the OpenGL 3.3 path:
    /// raylib's rmodels.c (6.5-dev) draws from vaoId/vboId and reads only mesh.indices there (null here, as before), and
    /// UnloadMesh frees null arrays as no-ops.
    void DropCpuCopy() noexcept {
        if (!loaded_) return;
        MemFree(mesh_.vertices);
        MemFree(mesh_.normals);
        MemFree(mesh_.colors);
        mesh_.vertices = nullptr;
        mesh_.normals = nullptr;
        mesh_.colors = nullptr;
    }

private:
    void Release() noexcept {
        if (loaded_ && IsWindowReady()) UnloadMesh(mesh_);
        loaded_ = false;
    }
    Mesh mesh_{};
    bool loaded_ = false;
};

// ---- order (idea 80's rule, copied) --------------------------------------------------------------------

/// Fills \p order with 0..n-1 in a random order (Fisher-Yates).
void ShuffleIndices(std::mt19937& rng, std::vector<std::size_t>& order) {
    std::iota(order.begin(), order.end(), std::size_t{ 0 });
    for (std::size_t i = order.size(); i > 1; --i) std::swap(order[i - 1], order[rng() % i]);
}

/// One round's draw order: a shuffle, redrawn until no two draws of one mesh are adjacent, counting the draw timed last
/// before the round. \p keys holds each draw's mesh; \p previous is that last mesh, or kNoUnit when there is none.
std::vector<std::size_t> DrawOrder(std::mt19937& rng, std::span<const int> keys, int previous) {
    const std::size_t n = keys.size();
    std::vector<std::size_t> order(n);
    for (int attempt = 0; attempt < kMaxOrderDraws; ++attempt) {
        ShuffleIndices(rng, order);
        bool ok = keys[order[0]] != previous;
        for (std::size_t k = 1; ok && k < n; ++k) ok = keys[order[k]] != keys[order[k - 1]];
        if (ok) return order;
    }
    throw std::runtime_error("no draw order keeps the draws of one mesh apart");
}

// ---- the timed draw ------------------------------------------------------------------------------------

/// \p draws consecutive DrawMesh calls of \p mesh (default material, identity transform) inside ONE timer query, into the
/// offscreen target. The batch is flushed before the query begins and after the last draw, so the query brackets the
/// draws alone; the clear is before it.
/// Returns the CPU time spent submitting the draws (steady_clock from the query's begin to its end), reported only: when
/// it is close to the GPU query time, the GPU was waiting on submission and the query measures the CPU (audit S1).
std::uint64_t DrawUnit(RenderTexture2D target, const Camera3D& camera, const Mesh& mesh, const Material& material,
                       nosp::x100::GpuDrawTimer& timer, std::size_t slot, std::uint32_t draws) {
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
    double median = 0.0;  ///< ns per draw
    double minimum = 0.0; ///< ns per draw
    double cpuMedian = 0.0; ///< CPU submission ns per draw (steady_clock around the query), reported only
};

struct UploadRow {
    std::int32_t entry = -1;
    std::string arm;
    std::size_t kept = 0;
    std::uint64_t uploadNs = 0;
};

/// Builds the kept mesh of \p slot, then times its upload (UploadMesh plus glFinish, the CPU fill excluded).
UploadRow UploadSlot(std::span<const Triangle> tris, const Slot& slot, GpuMesh& gpu) {
    Mesh m = BuildKeptMesh(tris, slot);
    nosp::x100::GlFinish();
    const auto t0 = std::chrono::steady_clock::now();
    UploadMesh(&m, false);
    nosp::x100::GlFinish();
    const auto t1 = std::chrono::steady_clock::now();
    gpu.Set(m);
    UploadRow row;
    row.entry = slot.entry;
    row.arm = slot.label;
    row.kept = slot.kept;
    row.uploadNs = static_cast<std::uint64_t>(std::chrono::duration_cast<std::chrono::nanoseconds>(t1 - t0).count());
    return row;
}

// ---- the run (draw mode) -------------------------------------------------------------------------------

int Run(const Args& a, std::span<const Triangle> tris) {
    const std::size_t triCount = tris.size();
    const Topology topo = AnalyseTopology(tris);
    const Groups groups = BuildGroups(tris, topo, a.maxGroup);
    const Bucket bucket = BuildBucket(a.target, a.shells, a.directions, a.margin);
    const std::size_t entryCount = bucket.entries.size();
    const std::size_t groupCount = groups.desc.size();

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
    // The draw camera is the pose's own camera (as idea 79's PrepareViews); --fovy must name the same field of view.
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
        // A net mask has one row per entry; a viewmask has one row per view row.
        if (spec.kind == ArmArg::Kind::Net &&
            !ReadMaskFile(spec.maskPath, entryCount * groupCount, spec.removeGroup, err)) {
            std::fprintf(stderr, "%s %s\n", kTag, err.c_str());
            return 2;
        }
        if (spec.kind == ArmArg::Kind::ViewMask &&
            !ReadMaskFile(spec.maskPath, rows.size() * groupCount, spec.removeGroup, err)) {
            std::fprintf(stderr, "%s %s\n", kTag, err.c_str());
            return 2;
        }
        arms.push_back(std::move(spec));
    }

    // --adaptive inputs (x100_adaptive.hpp), checked before any timing: the numerator and denominator arms must be
    // drawn arms, the direction positions cover every view, and the resamples cover the same directions.
    nosp::x100::BootDraws boot;
    std::vector<std::int32_t> dirPos;
    if (a.adaptive) {
        const auto drawn = [&arms](const std::string& name) {
            if (name == "full" || name == "full_b") return true;
            return std::any_of(arms.begin(), arms.end(), [&name](const ArmArg& x) { return x.name == name; });
        };
        for (const std::string& name : a.adaptiveNum) {
            if (!drawn(name)) {
                std::fprintf(stderr, "%s --adaptive-num %s is not a drawn arm\n", kTag, name.c_str());
                return 2;
            }
        }
        if (!drawn(a.adaptiveDen)) {
            std::fprintf(stderr, "%s --adaptive-den %s is not a drawn arm\n", kTag, a.adaptiveDen.c_str());
            return 2;
        }
        if (!nosp::x100::ReadBootDraws(a.adaptiveBoot, boot, err) ||
            !nosp::x100::ReadDirPositions(a.adaptiveDirs, rows.size(), boot.directions, dirPos, err)) {
            std::fprintf(stderr, "%s %s\n", kTag, err.c_str());
            return 2;
        }
    }

    Plan plan;
    BuildPlan(tris, topo, groups, bucket, arms, plan);
    const std::size_t base = plan.slots.size(); // per-view slots are numbered from here, in each view
    std::fprintf(stderr, "%s %zu triangles, %zu groups, %zu entries, %zu arms, %zu meshes per entry at most\n", kTag,
                 triCount, groupCount, entryCount, arms.size(), plan.slots.size());

    // Power: a laptop on battery throttles about 3x, so the timing refuses to run unless --allow-battery.
    const int powerStart = nosp::tools::AcLineStatus();
    if (powerStart != 1 && !a.allowBattery) {
        std::fprintf(stderr, "%s power: %s -- refusing to time (about 3x throttling); plug in or pass --allow-battery\n",
                     kTag, powerStart == 0 ? "on battery" : "unknown");
        return 3;
    }
    if (a.noDiscrete && kDiscreteExportsCompiled != 0) {
        std::fprintf(stderr, "%s note: --no-discrete only records the request; this exe still exports the discrete-GPU "
                             "hints (build with NOSP_X100_DISCRETE_EXPORTS=OFF for a binary without them)\n", kTag);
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
    nosp::x100::GpuDrawTimer timer;
    // Two full arms plus one slot per user arm is the most draws a view can make.
    if (!timer.Init(2 + arms.size(), err)) {
        std::fprintf(stderr, "%s %s\n", kTag, err.c_str());
        return 2;
    }
    const std::string renderer = nosp::x100::GlString(nosp::x100::kGlRenderer);
    const std::string vendor = nosp::x100::GlString(nosp::x100::kGlVendor);
    std::fprintf(stderr, "%s renderer: %s\n", kTag, renderer.c_str());

    const Material material = LoadMaterialDefault(); // raylib's default shader: owned by raylib, not unloaded here
    // One GPU slot per plan slot, then one per user arm for the per-view meshes of the current view.
    std::vector<GpuMesh> gpu(base + arms.size());
    std::vector<Slot> viewSlots;
    viewSlots.reserve(arms.size());
    std::vector<std::uint8_t> viewMask;
    viewMask.reserve(triCount);
    const auto slotOf = [&plan, &viewSlots, base](std::size_t s) -> const Slot& {
        return s < base ? plan.slots[s] : viewSlots[s - base];
    };
    std::vector<DrawRow> drawRows;
    std::vector<UploadRow> uploadRows;
    drawRows.reserve(rows.size() * (arms.size() + 2));

    std::mt19937 orderRng(a.orderSeed);
    std::mt19937 uploadRng(a.orderSeed ^ 0x9E3779B9u);  // the per-view upload order, apart from the draw order
    std::uint64_t adjacent = 0;
    const auto clock0 = std::chrono::steady_clock::now();

    // What a view keeps across passes: its distinct meshes (units), every timed sample of each unit, and the slot, kept
    // triangles and entry column of each report row (taken on the first visit, while its per-view slots are the
    // current ones). Without --adaptive there is one pass with every timed round, as in the recorded runs.
    struct ViewState {
        std::vector<std::size_t> units;
        std::vector<std::vector<std::uint64_t>> samples;
        std::vector<std::vector<std::uint64_t>> cpuSamples;
        std::vector<std::size_t> reportSlot;      ///< full, full_b, then each user arm
        std::vector<std::size_t> reportKept;
        std::vector<std::int32_t> reportEntry;
    };
    std::vector<ViewState> states(rows.size());

    // --adaptive residency (x100_adaptive.hpp): a resident view owns one GPU copy per unit (resident[r][k] for unit k),
    // uploaded on its first visit and kept for every later pass. Views are taken greedily in view order while their
    // bytes fit the budget; the others use `gpu` and are uploaded again on every visit, as before. Without --adaptive
    // nothing is resident and `resident` stays empty. Declared after the window, so it is released before CloseWindow.
    std::vector<std::vector<GpuMesh>> resident(rows.size());
    std::vector<bool> isResident(rows.size(), false);
    std::vector<bool> slotUploaded(base, false); // a shared slot (< base) was uploaded once: its later uploads are unreported
    std::uint64_t residentBytes = 0;
    const std::int64_t vidmemFreeMb = a.adaptive ? FreeVidmemMb() : -1;
    const std::uint64_t residentBudget =
        a.adaptive ? nosp::x100::ResidentBudgetBytes(a.adaptiveResidentMb, vidmemFreeMb) : 0;
    if (a.adaptive) {
        std::fprintf(stderr, "%s adaptive residency budget %.1f MB (--adaptive-resident-mb %u, free video memory %lld MB)\n",
                     kTag, static_cast<double>(residentBudget) / (1024.0 * 1024.0), a.adaptiveResidentMb,
                     static_cast<long long>(vidmemFreeMb));
    }
    // When the GPU last finished a round (warm-up or timed), for the re-warm gap of a later pass; adaptive only.
    bool gpuRan = false;
    auto lastGpuEnd = std::chrono::steady_clock::now();

    // What one visit did, for the per-pass record of the header.
    struct VisitInfo {
        bool warmed = false;   ///< the --warmup rounds ran
        bool uploaded = false; ///< the view's meshes were uploaded on this visit
        double gapMs = 0.0;    ///< ms since the last GPU round when this visit's rounds began (0 when none ran yet)
    };

    // One visit of view r. On its first visit, and on every visit of a view that is not resident: build its per-view
    // slots and upload every mesh it draws (untimed, shuffled). A later visit of a resident view builds and uploads
    // nothing and draws its own buffers again. Then --warmup rounds when NeedsWarmup says so (always on the first visit,
    // so the single pass without --adaptive is the recorded runs' one), then `timedRounds` timed rounds appended to the
    // view's samples. The shared per-view meshes (`gpu`) are freed at the end.
    const auto visit = [&](std::size_t r, std::uint32_t timedRounds, bool firstVisit) -> VisitInfo {
        ViewState& st = states[r];
        const std::uint32_t row = rows[r];
        const Camera3D& camera = poses[row].camera;
        VisitInfo info;
        const bool reuse = !firstVisit && isResident[r];
        if (!reuse) {
            const std::int32_t e = FindEntry(bucket, camera.position);
            // A view in no ball draws the full mesh for every bucket arm (slot 0), as idea 79's fallback.
            std::vector<std::size_t> armSlot(arms.size(), 0);
            if (e >= 0) armSlot = plan.armSlot[static_cast<std::size_t>(e)];
            BuildViewSlots(tris, topo, groups, arms, r, camera, base, armSlot, viewSlots, viewMask);

            // Units: the distinct meshes this view draws, full first.
            std::vector<std::size_t> units{ 0, 1 };
            for (const std::size_t s : armSlot) {
                if (std::find(units.begin(), units.end(), s) == units.end()) units.push_back(s);
            }
            if (firstVisit) {
                st.units = units;
                st.samples.assign(units.size(), {});
                for (auto& s : st.samples) s.reserve(a.repeats);
                st.cpuSamples.assign(units.size(), {});
                for (auto& s : st.cpuSamples) s.reserve(a.repeats);
                // Report rows: the two full arms, then each user arm. An arm that drew the full mesh (slot 0) reports
                // entry -1, a per-view arm reports entry -2, and a bucket arm reports the view's entry.
                st.reportSlot = { 0, 1 };
                st.reportEntry = { -1, -1 };
                for (std::size_t ai = 0; ai < arms.size(); ++ai) {
                    const std::size_t slot = armSlot[ai];
                    std::int32_t entryColumn = -1;
                    if (slot != 0) entryColumn = slot >= base ? kPerViewEntry : e;
                    st.reportSlot.push_back(slot);
                    st.reportEntry.push_back(entryColumn);
                }
                st.reportKept.clear();
                for (const std::size_t slot : st.reportSlot) st.reportKept.push_back(slotOf(slot).kept);
                // Residency is decided once, here, from the kept triangles of every unit of the view.
                if (a.adaptive) {
                    std::uint64_t viewBytes = 0;
                    for (const std::size_t s : units) viewBytes += slotOf(s).kept * nosp::x100::kBytesPerKeptTriangle;
                    if (nosp::x100::TakeResident(viewBytes, residentBudget, residentBytes)) {
                        isResident[r] = true;
                        resident[r] = std::vector<GpuMesh>(units.size());
                    }
                }
            } else if (units != st.units) {
                throw std::runtime_error("a view's meshes changed between adaptive passes");
            }
            // Fresh uploads per view (the first full run's A/A control read about 0.3 % apart on 9 meshes with each mesh
            // uploaded once): every mesh this view draws is uploaded again, untimed, in an order shuffled from its own
            // stream, so no arm keeps a lucky or unlucky buffer placement across views. The upload report keeps the
            // first upload of each shared slot and every per-view mesh (always new: the shared per-view meshes are freed
            // after each view, and a resident view's copies are its own), on the view's first visit only.
            // A resident view uploads into its own copies and drops their CPU arrays; the others use `gpu`, as before.
            std::vector<std::size_t> uploadOrder(units.size());
            ShuffleIndices(uploadRng, uploadOrder);
            for (const std::size_t k : uploadOrder) {
                const std::size_t s = units[k];
                const bool first = s >= base || !slotUploaded[s];
                GpuMesh& dst = isResident[r] ? resident[r][k] : gpu[s];
                UploadRow up = UploadSlot(tris, slotOf(s), dst);
                if (s < base) slotUploaded[s] = true;
                if (isResident[r]) dst.DropCpuCopy();
                if (first && firstVisit) uploadRows.push_back(std::move(up));
            }
            info.uploaded = true;
        }

        const std::vector<std::size_t>& units = st.units;
        const auto meshOf = [&](std::size_t k) -> const Mesh& {
            return isResident[r] ? resident[r][k].Get() : gpu[units[k]].Get();
        };
        std::vector<int> keys(units.size());
        for (std::size_t i = 0; i < units.size(); ++i) keys[i] = static_cast<int>(units[i]);
        std::vector<std::uint64_t> cpuRound(units.size(), 0);

        if (a.adaptive && gpuRan) {
            info.gapMs = std::chrono::duration<double, std::milli>(std::chrono::steady_clock::now() - lastGpuEnd).count();
        }
        info.warmed = nosp::x100::NeedsWarmup(firstVisit, reuse, info.gapMs, static_cast<double>(a.adaptiveRewarmGapMs));
        const std::uint32_t warmRounds = info.warmed ? a.warmup : 0;

        int previous = kNoUnit;
        const std::uint32_t rounds = warmRounds + timedRounds;
        for (std::uint32_t rd = 0; rd < rounds; ++rd) {
            const std::vector<std::size_t> order = DrawOrder(orderRng, keys, previous);
            for (std::size_t k = 0; k < units.size(); ++k) {
                const std::size_t u = order[k];
                if (keys[u] == previous) ++adjacent; // DrawOrder keeps this at 0
                previous = keys[u];
                cpuRound[u] = DrawUnit(target.Get(), camera, meshOf(u), material, timer, k, a.draws);
            }
            nosp::x100::GlFinish();
            if (a.adaptive) {
                lastGpuEnd = std::chrono::steady_clock::now();
                gpuRan = true;
            }
            if (rd >= warmRounds) {
                for (std::size_t k = 0; k < units.size(); ++k) st.samples[order[k]].push_back(timer.Elapsed(k));
                for (std::size_t u = 0; u < units.size(); ++u) st.cpuSamples[u].push_back(cpuRound[u]);
            }
        }

        // The shared per-view meshes of this view are released before the next view builds its own (a resident view
        // used none of them; its own copies stay).
        if (!reuse) {
            for (std::size_t j = 0; j < viewSlots.size(); ++j) gpu[base + j].Free();
        }
        return info;
    };

    const auto unitIndex = [](const ViewState& st, std::size_t slot) {
        return static_cast<std::size_t>(std::find(st.units.begin(), st.units.end(), slot) - st.units.begin());
    };
    // Median ns per draw of one report arm on every view, from the samples so far (outside any timed round).
    const auto armMedians = [&](const std::string& name) {
        std::size_t col = 0;
        if (name == "full_b") col = 1;
        for (std::size_t ai = 0; ai < arms.size(); ++ai) {
            if (arms[ai].name == name) col = 2 + ai;
        }
        std::vector<double> out(states.size(), 0.0);
        for (std::size_t r = 0; r < states.size(); ++r) {
            double med = 0.0;
            double mn = 0.0;
            Stats(states[r].samples[unitIndex(states[r], states[r].reportSlot[col])], a.draws, med, mn);
            out[r] = med;
        }
        return out;
    };

    const std::vector<std::uint32_t> schedule =
        a.adaptive ? nosp::x100::AdaptiveSchedule(a.adaptiveMinRounds, a.adaptiveStep, a.repeats)
                   : std::vector<std::uint32_t>{ a.repeats };
    std::uint32_t roundsDone = 0;
    std::uint32_t passes = 0;
    bool stoppedEarly = false;
    nosp::x100::AdaptiveDecision lastDecision;
    // Per pass (adaptive record): the cumulative timed rounds, the views whose warm-up ran, the views uploaded on that
    // pass, and the largest gap a visit saw since the previous GPU round.
    std::vector<std::uint32_t> passRounds;
    std::vector<std::size_t> passWarmed;
    std::vector<std::size_t> passUploaded;
    std::vector<double> passMaxGapMs;
    for (const std::uint32_t targetRounds : schedule) {
        const bool firstPass = passes == 0;
        std::size_t warmed = 0;
        std::size_t uploaded = 0;
        double maxGap = 0.0;
        for (std::size_t r = 0; r < rows.size(); ++r) {
            const VisitInfo vi = visit(r, targetRounds - roundsDone, firstPass);
            warmed += vi.warmed ? 1 : 0;
            uploaded += vi.uploaded ? 1 : 0;
            maxGap = std::max(maxGap, vi.gapMs);
        }
        roundsDone = targetRounds;
        ++passes;
        if (!a.adaptive) break;
        passRounds.push_back(roundsDone);
        passWarmed.push_back(warmed);
        passUploaded.push_back(uploaded);
        passMaxGapMs.push_back(maxGap);
        std::vector<std::vector<double>> num;
        for (const std::string& name : a.adaptiveNum) num.push_back(armMedians(name));
        lastDecision = nosp::x100::AdaptiveDecide(armMedians("full"), armMedians("full_b"), num,
                                                  armMedians(a.adaptiveDen), dirPos, boot,
                                                  static_cast<double>(a.adaptiveLevel),
                                                  static_cast<double>(a.adaptiveAaHalfWidth),
                                                  static_cast<double>(a.adaptiveMargin), roundsDone,
                                                  a.adaptiveMinRounds,
                                                  static_cast<double>(a.adaptiveFutileHalfWidth));
        std::fprintf(stderr,
                     "%s adaptive pass %u: %u timed rounds per view, A/A half-width %.5f, ratio CI [%.5f, %.5f], "
                     "%zu views warmed, %zu uploaded, largest gap %.1f ms%s%s\n",
                     kTag, passes, roundsDone, lastDecision.aa.halfWidth, lastDecision.ratio.lower,
                     lastDecision.ratio.upper, warmed, uploaded, maxGap, lastDecision.stop ? ", stop: " : "",
                     lastDecision.stop ? lastDecision.Reason() : "");
        if (lastDecision.stop) {
            stoppedEarly = roundsDone < a.repeats;
            break;
        }
    }
    const std::size_t residentViews =
        static_cast<std::size_t>(std::count(isResident.begin(), isResident.end(), true));

    for (std::size_t r = 0; r < rows.size(); ++r) {
        const ViewState& st = states[r];
        for (std::size_t col = 0; col < st.reportSlot.size(); ++col) {
            DrawRow d;
            d.view = rows[r];
            d.entry = st.reportEntry[col];
            d.arm = col == 0 ? std::string("full") : col == 1 ? std::string("full_b") : arms[col - 2].name;
            d.kept = st.reportKept[col];
            const std::size_t u = unitIndex(st, st.reportSlot[col]);
            Stats(st.samples[u], a.draws, d.median, d.minimum);
            double cpuMin = 0.0;
            Stats(st.cpuSamples[u], a.draws, d.cpuMedian, cpuMin);
            drawRows.push_back(std::move(d));
        }
    }

    const double seconds = std::chrono::duration<double>(std::chrono::steady_clock::now() - clock0).count();
    const int powerEnd = nosp::tools::AcLineStatus();
    if (powerEnd != 1 && !a.allowBattery) {
        std::fprintf(stderr, "%s power ended %s; the timings are not reported\n", kTag,
                     powerEnd == 0 ? "on battery" : "unknown");
        return 3;
    }

    std::string drawCsv = "# nosp_x100_node_pruning v1\n";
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
    if (a.adaptive) {
        // repeats above stays the maximum; rounds_used is what every view of this mesh was timed with.
        std::snprintf(buf, sizeof buf,
                      "# adaptive=1 adaptive_min_rounds=%u adaptive_step=%u adaptive_aa_half_width_max=%.9g "
                      "adaptive_margin=%.9g adaptive_level=%.9g adaptive_resamples=%u adaptive_directions=%u\n",
                      a.adaptiveMinRounds, a.adaptiveStep, static_cast<double>(a.adaptiveAaHalfWidth),
                      static_cast<double>(a.adaptiveMargin), static_cast<double>(a.adaptiveLevel), boot.resamples,
                      boot.directions);
        drawCsv += buf;
        std::string numList;
        for (const std::string& n : a.adaptiveNum) numList += (numList.empty() ? "" : ",") + n;
        drawCsv += "# adaptive_num=" + numList + " adaptive_den=" + a.adaptiveDen + "\n";
        std::snprintf(buf, sizeof buf,
                      "# rounds_used=%u adaptive_passes=%u adaptive_stopped_early=%d adaptive_aa_half_width=%.9g "
                      "adaptive_ci_lower=%.9g adaptive_ci_upper=%.9g adaptive_stopped_futile=%d adaptive_stop_reason=%s\n",
                      roundsDone, passes, stoppedEarly ? 1 : 0, lastDecision.aa.halfWidth, lastDecision.ratio.lower,
                      lastDecision.ratio.upper, lastDecision.stop && !lastDecision.ratioClear ? 1 : 0,
                      lastDecision.Reason());
        drawCsv += buf;
        // The pass costs (x100_adaptive.hpp): futility limit, re-warm rule, residency, and per pass (comma lists, one
        // value per pass) the cumulative timed rounds, whether any view warmed up, how many did, how many were
        // uploaded, and the largest gap since the previous GPU round.
        std::snprintf(buf, sizeof buf,
                      "# adaptive_futile_half_width_max=%.9g adaptive_rewarm_gap_ms=%u adaptive_resident_mb_max=%u "
                      "adaptive_vidmem_free_mb=%lld adaptive_resident_budget_mb=%.1f adaptive_resident_views=%zu "
                      "adaptive_resident_mb=%.1f\n",
                      static_cast<double>(a.adaptiveFutileHalfWidth), a.adaptiveRewarmGapMs, a.adaptiveResidentMb,
                      static_cast<long long>(vidmemFreeMb), static_cast<double>(residentBudget) / (1024.0 * 1024.0),
                      residentViews, static_cast<double>(residentBytes) / (1024.0 * 1024.0));
        drawCsv += buf;
        std::string passLists[5];
        for (std::size_t p = 0; p < passRounds.size(); ++p) {
            const char* sep = p == 0 ? "" : ",";
            char gap[32];
            std::snprintf(gap, sizeof gap, "%.1f", passMaxGapMs[p]);
            passLists[0] += sep + std::to_string(passRounds[p]);
            passLists[1] += sep + std::to_string(passWarmed[p] > 0 ? 1 : 0);
            passLists[2] += sep + std::to_string(passWarmed[p]);
            passLists[3] += sep + std::to_string(passUploaded[p]);
            passLists[4] += sep + std::string(gap);
        }
        drawCsv += "# adaptive_pass_rounds=" + passLists[0] + " adaptive_pass_warmup=" + passLists[1] +
                   " adaptive_pass_warmed_views=" + passLists[2] + " adaptive_pass_uploaded_views=" + passLists[3] +
                   " adaptive_pass_max_gap_ms=" + passLists[4] + "\n";
    }
    std::snprintf(buf, sizeof buf, "# triangles=%zu entries=%zu groups=%zu arms=%zu views=%zu seconds=%.3f\n",
                  triCount, entryCount, groupCount, arms.size(), rows.size(), seconds);
    drawCsv += buf;
    drawCsv += "view,entry,arm,kept_triangles,median_ns,min_ns\n";
    for (const DrawRow& d : drawRows) {
        std::snprintf(buf, sizeof buf, "%u,%d,%s,%zu,%.3f,%.3f\n", d.view, d.entry, d.arm.c_str(), d.kept, d.median,
                      d.minimum);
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
                 rows.size(), drawRows.size(), uploadRows.size(), renderer.c_str(),
                 static_cast<unsigned long long>(adjacent));
    return 0;
}

// ---- the run (labels mode, plan section 3.2) -----------------------------------------------------------

/// For each row of --view-rows, in order: R x R primary rays through the pose's camera (the pose's fovy, aspect 1, as
/// idea 79's cost grid), the closest hit against the full mesh (TraverseCountedTree<false> on idea 79's full tree, the
/// call x79_labels.cpp makes), and the group of every hit triangle marked visible. Single thread, everything pre-allocated.
int RunLabels(const Args& a, std::span<const Triangle> tris) {
    const std::size_t triCount = tris.size();
    const Topology topo = AnalyseTopology(tris);
    const Groups groups = BuildGroups(tris, topo, a.maxGroup);
    const std::size_t groupCount = groups.desc.size();

    std::vector<BoundingBox> boxes;
    nosp::spatial::ComputeTriangleBounds(tris, boxes);
    const std::vector<std::uint8_t> keepAll(triCount, std::uint8_t{ 0 });
    CountedTree full;
    std::string why;
    if (!BuildKeptTree(boxes, tris, keepAll, TreeParams{}, full, why)) {
        std::fprintf(stderr, "%s full tree failed: %s\n", kTag, why.c_str());
        return 2;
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

    nosp::spatial::CountedScratch scratch;
    scratch.Reserve(full);
    if (!scratch.IsReservedFor(full)) {
        std::fprintf(stderr, "%s traversal scratch is not reserved for the full tree\n", kTag);
        return 2;
    }
    std::vector<Ray> rayGrid;
    rayGrid.reserve(static_cast<std::size_t>(a.rays) * a.rays);
    std::vector<std::uint8_t> visible(rows.size() * groupCount, std::uint8_t{ 0 }); // views x G, row-major

    for (std::size_t r = 0; r < rows.size(); ++r) {
        // Aimed at the mesh's bounding disc around the pose's target, as idea 79's labels (x79_labels.cpp, audit S2).
        Camera3D camera = poses[rows[r]].camera;
        camera.fovy = TightFovy(camera.position, camera.target, MeshRadiusAround(tris, camera.target), camera.fovy);
        nosp::camera::ViewpointMetricProfiler::GenerateRayGrid(camera, a.rays, 1.0f, rayGrid, 0u);
        for (const Ray& ray : rayGrid) {
            const nosp::spatial::RayHit hit = nosp::spatial::TraverseCountedTree<false>(full, tris, ray, scratch);
            if (hit.t < 0.0f) continue;
            if (static_cast<std::size_t>(hit.prim) >= triCount) {
                throw std::runtime_error("labels: hit primitive is outside the triangles");
            }
            visible[r * groupCount + groups.groupOf[hit.prim]] = 1;
        }
    }

    std::string rowsText;
    char buf[32];
    for (const std::uint32_t row : rows) {
        std::snprintf(buf, sizeof buf, "%u\n", row);
        rowsText += buf;
    }
    if (!WriteRaw(a.outPrefix + "_visible.bin", visible.data(), visible.size())) return 1;
    if (!WriteText(a.outPrefix + "_rows.txt", rowsText)) return 1;
    const auto marks = static_cast<std::size_t>(std::count(visible.begin(), visible.end(), std::uint8_t{ 1 }));
    std::fprintf(stderr, "%s labels: %zu groups, %zu views, %zu rays per view, %zu visible marks\n", kTag, groupCount,
                 rows.size(), static_cast<std::size_t>(a.rays) * a.rays, marks);
    return 0;
}

// ---- self-check (no window, no GL) ---------------------------------------------------------------------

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
    expect(ParseArmArg("a=backface", spec, err) && spec.name == "a" && spec.kind == ArmArg::Kind::Backface,
           "NAME=backface is parsed");
    expect(ParseArmArg("b=net:C:/tmp/x.mask", spec, err) && spec.name == "b" && spec.kind == ArmArg::Kind::Net &&
               spec.maskPath == "C:/tmp/x.mask",
           "NAME=net:MASKPATH keeps a drive-letter path");
    expect(ParseArmArg("e=backface_point", spec, err) && spec.name == "e" && spec.kind == ArmArg::Kind::BackfacePoint,
           "NAME=backface_point is parsed");
    expect(ParseArmArg("f=viewmask:C:/tmp/v.bin", spec, err) && spec.name == "f" && spec.kind == ArmArg::Kind::ViewMask &&
               spec.maskPath == "C:/tmp/v.bin",
           "NAME=viewmask:MASKPATH keeps a drive-letter path");
    expect(!ParseArmArg("=backface", spec, err), "an empty name is rejected");
    expect(!ParseArmArg("c=net:", spec, err), "a net arm without a path is rejected");
    expect(!ParseArmArg("g=viewmask:", spec, err), "a viewmask arm without a path is rejected");
    expect(!ParseArmArg("d=other", spec, err), "an unknown kind is rejected");
    expect(!ParseArmArg("h=backface_points", spec, err), "a near-miss kind is rejected");
    expect(!ParseArmArg("full=backface", spec, err), "the reserved name full is rejected");
    expect(!ParseArmArg("full_b=backface", spec, err), "the reserved name full_b is rejected");
    expect(!ParseArmArg("bad name=backface", spec, err), "a name with a space is rejected");
    expect(!ParseArmArg("noequals", spec, err), "a missing = is rejected");

    // Mask reading on a tiny in-memory case: 2 entries x 2 groups.
    std::vector<std::uint8_t> out;
    expect(ParseMaskBytes(std::string("\x01\x00\x01\x00", 4), 4, out, err) &&
               out == std::vector<std::uint8_t>({ 1, 0, 1, 0 }),
           "a 2 x 2 mask is read row-major");
    expect(!ParseMaskBytes(std::string("\x01\x00\x01", 3), 4, out, err), "a short mask is rejected");
    expect(!ParseMaskBytes(std::string("\x01\x02\x01\x00", 4), 4, out, err), "a mask byte other than 0 or 1 is rejected");

    // A viewmask file of 2 views x 3 groups: six bytes, row-major, so row 1 is bytes 3..5.
    expect(ParseMaskBytes(std::string("\x01\x00\x00\x00\x01\x01", 6), 6, out, err) &&
               out == std::vector<std::uint8_t>({ 1, 0, 0, 0, 1, 1 }) && out[1 * 3 + 1] == 1 && out[0 * 3 + 1] == 0,
           "a 2 x 3 viewmask is read row-major");
    expect(!ParseMaskBytes(std::string("\x01\x00\x00\x00\x01", 5), 6, out, err), "a viewmask with a missing byte is rejected");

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
        expect(allApart, "no two draws of one mesh are adjacent, across rounds too");
    }

    // The adaptive stop (x100_adaptive.hpp): the pass schedule, numpy's linear percentile, and the rule on a tiny case.
    {
        using nosp::x100::AdaptiveSchedule;
        expect(AdaptiveSchedule(8, 4, 20) == std::vector<std::uint32_t>({ 8, 12, 16, 20 }), "schedule 8 + 4 up to 20");
        expect(AdaptiveSchedule(8, 5, 20) == std::vector<std::uint32_t>({ 8, 13, 18, 20 }), "the last pass is the maximum");
        expect(AdaptiveSchedule(8, 4, 3) == std::vector<std::uint32_t>({ 3 }), "a maximum below the minimum is one pass");
        expect(std::fabs(nosp::x100::PercentileLinear({ 1.0, 2.0, 3.0, 4.0 }, 25.0) - 1.75) < 1e-12,
               "percentile 25 of 1..4 is 1.75");
        expect(std::fabs(nosp::x100::PercentileLinear({ 4.0, 1.0, 3.0, 2.0 }, 97.5) - 3.925) < 1e-12,
               "percentile 97.5 of 1..4 is 3.925");
        // 4 views on 2 directions, 3 resamples: {0,1}, {0,0}, {1,1}.
        nosp::x100::BootDraws b;
        b.resamples = 3;
        b.directions = 2;
        b.pos = { 0, 1, 0, 0, 1, 1 };
        const std::vector<std::int32_t> dp = { 0, 0, 1, 1 };
        const std::vector<double> full = { 100, 100, 100, 100 };
        const std::vector<double> fullB = { 100, 100, 100, 100 };
        const std::vector<double> den = { 100, 100, 100, 100 };
        const std::vector<double> num = { 80, 80, 80, 80 };
        auto d = nosp::x100::AdaptiveDecide(full, fullB, { num }, den, dp, b, 0.95, 0.005, 0.01, 8, 8);
        expect(d.stop && d.aaOk && d.ratioClear && std::fabs(d.ratio.point - 0.8) < 1e-12, "a clear win with a tight A/A stops");
        d = nosp::x100::AdaptiveDecide(full, fullB, { num }, den, dp, b, 0.95, 0.005, 0.01, 7, 8);
        expect(!d.stop, "never before the minimum");
        const std::vector<double> noisyB = { 90, 90, 110, 110 };
        d = nosp::x100::AdaptiveDecide(full, noisyB, { num }, den, dp, b, 0.95, 0.005, 0.01, 8, 8);
        expect(!d.stop && !d.aaOk && d.ratioClear, "a wide A/A never stops");
        const std::vector<double> even = { 99.5, 99.5, 100.5, 100.5 };
        d = nosp::x100::AdaptiveDecide(full, fullB, { even }, den, dp, b, 0.95, 0.005, 0.01, 8, 8);
        expect(!d.stop && d.aaOk && !d.ratioClear && !d.futile,
               "a ratio within the margin of 1 but wider than the futility limit never stops");
        expect(std::string(d.Reason()) == "none", "no stop reads reason none");
        d = nosp::x100::AdaptiveDecide(full, fullB, { num }, den, dp, b, 0.95, 0.005, 0.01, 8, 8);
        expect(std::string(d.Reason()) == "clear" && !d.futile, "a clear stop reads reason clear");

        // The futility stop: the ratio CI [0.9981, 1.0019] (half-width 0.0019) lies inside [0.99, 1.01].
        const std::vector<double> flat = { 99.8, 99.8, 100.2, 100.2 };
        d = nosp::x100::AdaptiveDecide(full, fullB, { flat }, den, dp, b, 0.95, 0.005, 0.01, 8, 8, 0.003);
        expect(d.stop && d.futile && !d.ratioClear && std::string(d.Reason()) == "futile",
               "a tight CI inside the margin band stops as futile");
        d = nosp::x100::AdaptiveDecide(full, fullB, { flat }, den, dp, b, 0.95, 0.005, 0.01, 8, 8);
        expect(d.stop && d.futile, "the futility stop is on by default (0.003)");
        d = nosp::x100::AdaptiveDecide(full, fullB, { flat }, den, dp, b, 0.95, 0.005, 0.01, 8, 8, 0.0);
        expect(!d.stop && !d.futile, "a futility limit of 0 switches the futility stop off");
        d = nosp::x100::AdaptiveDecide(full, fullB, { flat }, den, dp, b, 0.95, 0.005, 0.01, 8, 8, 0.001);
        expect(!d.stop && !d.futile, "a CI wider than the futility limit is not futile");
        d = nosp::x100::AdaptiveDecide(full, fullB, { flat }, den, dp, b, 0.95, 0.005, 0.01, 7, 8, 0.003);
        expect(!d.stop && d.futile, "the futility stop keeps the minimum round count");
        d = nosp::x100::AdaptiveDecide(full, noisyB, { flat }, den, dp, b, 0.95, 0.005, 0.01, 8, 8, 0.003);
        expect(!d.stop && d.futile && !d.aaOk, "the futility stop needs a tight A/A too");
        // Resample ratios 0.986, 0.984, 0.988: CI [0.9841, 0.9879], entirely below 0.99, half-width 0.0019 (under the
        // futility limit too, so a wrong futile test would show here).
        const std::vector<double> below = { 98.4, 98.4, 98.8, 98.8 };
        d = nosp::x100::AdaptiveDecide(full, fullB, { below }, den, dp, b, 0.95, 0.005, 0.01, 8, 8, 0.003);
        expect(d.stop && d.ratioClear && !d.futile && std::string(d.Reason()) == "clear",
               "a CI below the band is clear, never futile");
        // Resample ratios 0.99, 0.988, 0.992: CI [0.9881, 0.9919] straddles 0.99: neither clear nor futile.
        const std::vector<double> straddle = { 98.8, 98.8, 99.2, 99.2 };
        d = nosp::x100::AdaptiveDecide(full, fullB, { straddle }, den, dp, b, 0.95, 0.005, 0.01, 8, 8, 0.003);
        expect(!d.stop && !d.ratioClear && !d.futile, "a CI straddling the band edge neither stops nor is futile");

        // The warm-up rule: always on a first visit or after a re-upload; on a resident later visit only after a gap.
        using nosp::x100::NeedsWarmup;
        expect(NeedsWarmup(true, false, 0.0, 1000.0) && NeedsWarmup(true, true, 0.0, 1000.0), "a first visit warms up");
        expect(NeedsWarmup(false, false, 0.0, 1000.0), "a view uploaded again warms up");
        expect(!NeedsWarmup(false, true, 12.0, 1000.0), "a resident view right after the previous round skips warm-up");
        expect(!NeedsWarmup(false, true, 1000.0, 1000.0), "a gap equal to the limit skips warm-up");
        expect(NeedsWarmup(false, true, 1000.5, 1000.0), "a gap above the limit (a stall or pause) warms up again");
        expect(NeedsWarmup(false, true, std::numeric_limits<double>::quiet_NaN(), 1000.0), "an unknown gap warms up");

        // The residency budget and the greedy take in view order.
        using nosp::x100::ResidentBudgetBytes;
        constexpr std::uint64_t kMb = 1024ull * 1024ull;
        expect(ResidentBudgetBytes(6144, -1) == 6144 * kMb, "no free-memory report: the flag's budget");
        expect(ResidentBudgetBytes(6144, 16000) == 6144 * kMb, "plenty of free memory: the flag's budget");
        expect(ResidentBudgetBytes(6144, 3048) == 2024 * kMb, "little free memory: free minus the 1024 MB reserve");
        expect(ResidentBudgetBytes(6144, 900) == 0, "free memory under the reserve: nothing resident");
        expect(ResidentBudgetBytes(0, 16000) == 0, "--adaptive-resident-mb 0: nothing resident");
        std::uint64_t used = 0;
        const bool t1 = nosp::x100::TakeResident(60, 100, used);
        const bool t2 = nosp::x100::TakeResident(50, 100, used);
        const bool t3 = nosp::x100::TakeResident(40, 100, used);
        const bool t4 = nosp::x100::TakeResident(1, 100, used);
        expect(t1 && !t2 && t3 && !t4 && used == 100, "views are taken greedily while they fit, up to the budget exactly");
        std::uint64_t none = 0;
        expect(!nosp::x100::TakeResident(1, 0, none) && none == 0, "a zero budget takes nothing");
        expect(nosp::x100::kBytesPerKeptTriangle == 84, "84 bytes per kept triangle, as config bytes_per_triangle");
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
        return args.mode == "labels" ? RunLabels(args, tris) : Run(args, tris);
    } catch (const std::exception& e) {
        std::fprintf(stderr, "%s %s\n", kTag, e.what());
        return 2;
    }
}
