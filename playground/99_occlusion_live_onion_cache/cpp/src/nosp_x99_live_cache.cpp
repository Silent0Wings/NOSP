// nosp_x99_live_cache - idea 99 (occlusion live onion cache): GPU draw time of a camera path under three kinds of arm, all
// drawn from ONE shared vertex buffer: the full mesh (full and full_b, an A/A pair), the live exact back-face arm
// (backface_live), and the live network arm (--net-arm, one per seed), each behind its own onion cache of answers.
// Plan: .ignore/implementation/plan_occlusion_live_onion_cache.md, sections 3.1-3.3. Idea 97's tool, copied; the pick is
// replaced by the cache work of a camera, and the GPU query brackets one indexed draw. Geometry (topology, groups, back-face
// and group removal, ball veto): idea 79's sources, compiled by path, never copied.
//
//   nosp_x99_live_cache --self-check
//   nosp_x99_live_cache [--mesh OBJ] --target x,y,z --shell-distances a,b,c --directions N --max-group N --margin X
//                        --path CSV --out PREFIX --width 1024 --height 1024 --fovy F --warmup W --repeats R
//                        --order-seed S --unit-radius X --covering-radius-rad X [--live-radius-scale X] [--shell-ratio X]
//                        [--cache-directions N] [--reuse-angle-scale X] [--cache-slots N]
//                        [--arm NAME=backface_live]... [--net-arm NAME=ONNXPATH:TAU]... [--no-discrete] [--allow-battery]
//
// --path CSV needs a header line with the columns frame,path,x,y,z (any order): one camera position per row. The camera
// looks at --target with up (0,1,0) and --fovy. --shell-distances, --directions and --margin are idea 97's bucket flags: they
// are parsed and recorded in the header only, because the live ball replaces the buckets.
//
// Writes PREFIX_frames.csv (columns frame,path,arm,hit,kept_triangles,cpu_ns,gpu_ns_median,gpu_ns_min). Per frame and arm:
// hit is 1 when the onion cache answered; the full arms do no cache work (hit 0, cpu_ns 0). cpu_ns is the steady_clock time of
// the cache work in the frame's FIRST TIMED round: the lookup, and on a miss the features, inference, removal, index build and
// the glBufferSubData upload, timed to completion (a glFinish drains the queued draws before the clock starts and another ends it). gpu_ns_* are the median and
// minimum over the R timed rounds of GL_TIME_ELAPSED around one indexed glDrawElements. Exit codes: 0 ok, 1 write failure,
// 2 usage or input error, 3 not on AC power without --allow-battery.
//
// Rounds: each frame runs W warm-up rounds, then R timed rounds, every unit once per round in idea 80's order (one
// std::mt19937 stream seeded by --order-seed, redrawn until no unit is drawn twice in a row, including across rounds). The
// warm-up rounds of a live arm draw the range it last bound (the full mesh before its first miss) and do no cache work, so
// the first timed round is the frame's real lookup, not a hit by construction.
//
// --no-discrete only records the request in the header. The discrete-GPU exports are compiled in (NOSP_X99_DISCRETE_EXPORTS,
// set by CMake), and the driver reads them when the exe starts, so this binary cannot drop them at run time. The renderer
// line of the header is the record of which GPU drew.

#include "x79_contract.hpp"
#include "x99_features.hpp"
#include "x99_gl.hpp"
#include "x99_onion.hpp"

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

// Hybrid-graphics hints. NvOptimusEnablement and AmdPowerXpressRequestHighPerformance are read by the NVIDIA and AMD
// drivers when the exe starts (the same exports as idea 97). They are compiled in only when CMake sets
// NOSP_X99_DISCRETE_EXPORTS to 1, which is the default.
#if !defined(NOSP_X99_DISCRETE_EXPORTS)
#define NOSP_X99_DISCRETE_EXPORTS 0
#endif
#if NOSP_X99_DISCRETE_EXPORTS && defined(_WIN32)
extern "C" {
__declspec(dllexport) unsigned long NvOptimusEnablement = 1;
__declspec(dllexport) int AmdPowerXpressRequestHighPerformance = 1;
}
constexpr int kDiscreteExportsCompiled = 1;
#else
constexpr int kDiscreteExportsCompiled = 0;
#endif

namespace {

constexpr const char* kTag = "[x99_live_cache]";
constexpr int kNoUnit = -3;          // no unit was drawn before this round
constexpr int kMaxOrderDraws = 10000;
constexpr std::uint32_t kMaxSide = 8192;
constexpr std::size_t kFeat = nosp::x99::kFeatureDim;
constexpr std::size_t kFirstLiveUnit = 2; // units 0 and 1 are full and full_b; live and net arms follow
constexpr double kPi = 3.14159265358979323846;
constexpr const char* kInputName = "features";     // idea 79's ONNX export: input "features" (batch, 10)
constexpr const char* kOutputName = "visible_prob"; // and output "visible_prob" (batch)
const char* const kInputNames[1] = { kInputName };
const char* const kOutputNames[1] = { kOutputName };

// ---- arguments -----------------------------------------------------------------------------------------

/// One --arm (backface_live) or --net-arm (ONNX seed with its threshold tau).
struct LiveArmSpec {
    std::string name;
    bool net = false;
    std::string onnxPath; ///< net only
    float tau = 0.0f;     ///< net only
};

struct Args {
    bool selfCheck = false;
    bool noDiscrete = false;
    bool allowBattery = false;
    std::set<std::string> given; ///< every value flag that appeared, for the required-argument checks
    std::string meshPath;
    Vector3 target{};
    std::vector<float> shells;
    std::uint32_t directions = 0;
    std::uint32_t maxGroup = 0;
    float margin = 0.0f;
    std::string pathCsv;
    std::string outPrefix;
    std::uint32_t width = 1024;
    std::uint32_t height = 1024;
    float fovy = 0.0f;
    std::uint32_t warmup = 0;
    std::uint32_t repeats = 0;
    std::uint32_t draws = 0; ///< N draws of the arm's range inside one timer query (idea 92's lesson: one draw is too short to time)
    std::uint32_t orderSeed = 0;
    double unitRadius = 0.0;
    double coveringRadiusRad = 0.0;
    double liveRadiusScale = 1.0;
    double shellRatio = 1.25;
    std::uint32_t cacheDirections = 256;
    double reuseAngleScale = 0.5;
    std::uint32_t cacheSlots = 512;
    std::vector<std::string> armSpecs;    ///< --arm, in order
    std::vector<std::string> netArmSpecs; ///< --net-arm, in order
};

void Usage() {
    std::fprintf(stderr,
                 "usage: nosp_x99_live_cache --self-check\n"
                 "       nosp_x99_live_cache [--mesh OBJ] --target x,y,z --shell-distances a,b,c --directions N\n"
                 "                        --max-group N --margin X --path CSV --out PREFIX [--width W] [--height H]\n"
                 "                        --fovy F --warmup W --repeats R --draws N --order-seed S --unit-radius X\n"
                 "                        --covering-radius-rad X [--live-radius-scale X] [--shell-ratio X]\n"
                 "                        [--cache-directions N] [--reuse-angle-scale X] [--cache-slots N]\n"
                 "                        [--arm NAME=backface_live]... [--net-arm NAME=ONNXPATH:TAU]...\n"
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
    if (flag == "--path") { a.pathCsv = v; return true; }
    if (flag == "--out") { a.outPrefix = v; return true; }
    if (flag == "--arm") { a.armSpecs.push_back(v); return true; }
    if (flag == "--net-arm") { a.netArmSpecs.push_back(v); return true; }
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
    if (flag == "--unit-radius" || flag == "--covering-radius-rad" || flag == "--live-radius-scale" ||
        flag == "--shell-ratio" || flag == "--reuse-angle-scale") {
        double d = 0.0;
        if (!ParseDouble(v, d)) return Bad(flag, "a finite number");
        if (flag == "--unit-radius") {
            if (!(d > 0.0)) return Bad(flag, "a value > 0");
            a.unitRadius = d;
        } else if (flag == "--covering-radius-rad") {
            if (!(d > 0.0 && d < kPi)) return Bad(flag, "a value in (0, pi)");
            a.coveringRadiusRad = d;
        } else if (flag == "--live-radius-scale") {
            if (!(d > 0.0)) return Bad(flag, "a value > 0");
            a.liveRadiusScale = d;
        } else if (flag == "--shell-ratio") {
            if (!(d > 1.0)) return Bad(flag, "a value > 1");
            a.shellRatio = d;
        } else {
            if (!(d > 0.0 && d <= 1.0)) return Bad(flag, "a value in (0, 1]");
            a.reuseAngleScale = d;
        }
        return true;
    }

    std::uint32_t u = 0;
    if (!ParseU32(v, u)) return Bad(flag, "a non-negative integer");
    if (flag == "--warmup") { a.warmup = u; return true; }
    if (flag == "--order-seed") { a.orderSeed = u; return true; }
    if (u == 0) return Bad(flag, "an integer > 0");
    if (flag == "--directions") a.directions = u;
    else if (flag == "--max-group") a.maxGroup = u;
    else if (flag == "--repeats") a.repeats = u;
    else if (flag == "--draws") a.draws = u;
    else if (flag == "--cache-directions") a.cacheDirections = u;
    else if (flag == "--cache-slots") a.cacheSlots = u;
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
        "--mesh", "--target", "--shell-distances", "--directions", "--max-group", "--margin", "--path", "--out",
        "--width", "--height", "--fovy", "--warmup", "--repeats", "--draws", "--order-seed", "--arm", "--net-arm",
        "--unit-radius", "--covering-radius-rad", "--live-radius-scale", "--shell-ratio", "--cache-directions",
        "--reuse-angle-scale", "--cache-slots"};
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
    for (const char* f : {"--target", "--shell-distances", "--directions", "--max-group", "--margin", "--path", "--out",
                          "--fovy", "--warmup", "--repeats", "--draws", "--order-seed", "--unit-radius", "--covering-radius-rad"}) {
        ok = Need(a, f) && ok;
    }
    return ok;
}

// A name is [A-Za-z0-9_.-]+ and not one of the two reserved units (full, full_b).
bool NameIsValid(const std::string& name) {
    return !name.empty() && name != "full" && name != "full_b" &&
           std::all_of(name.begin(), name.end(), [](char c) {
               return (c >= 'a' && c <= 'z') || (c >= 'A' && c <= 'Z') || (c >= '0' && c <= '9') || c == '_' ||
                      c == '-' || c == '.';
           });
}

// NAME=backface_live
bool ParseLiveSpec(const std::string& text, LiveArmSpec& spec, std::string& err) {
    const std::size_t eq = text.find('=');
    if (eq == std::string::npos || !NameIsValid(text.substr(0, eq))) {
        err = "--arm needs NAME=backface_live (NAME: [A-Za-z0-9_.-]+, not full or full_b): " + text;
        return false;
    }
    if (text.substr(eq + 1) != "backface_live") {
        err = "--arm needs NAME=backface_live: " + text;
        return false;
    }
    spec = LiveArmSpec{};
    spec.name = text.substr(0, eq);
    spec.net = false;
    return true;
}

// NAME=ONNXPATH:TAU. The tau is read after the LAST colon, so a drive-letter path (C:/...) is kept whole.
bool ParseNetSpec(const std::string& text, LiveArmSpec& spec, std::string& err) {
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
    spec = LiveArmSpec{};
    spec.name = text.substr(0, eq);
    spec.net = true;
    spec.onnxPath = rest.substr(0, colon);
    spec.tau = tau;
    return true;
}

bool BuildSpecs(const Args& a, std::vector<LiveArmSpec>& specs) {
    for (const std::string& text : a.armSpecs) {
        LiveArmSpec s;
        std::string err;
        if (!ParseLiveSpec(text, s, err)) {
            std::fprintf(stderr, "%s %s\n", kTag, err.c_str());
            return false;
        }
        specs.push_back(s);
    }
    for (const std::string& text : a.netArmSpecs) {
        LiveArmSpec s;
        std::string err;
        if (!ParseNetSpec(text, s, err)) {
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

// ---- order (idea 80's rule, as idea 97; the storage is the caller's, so the frame loop allocates nothing) ----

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
    throw std::runtime_error("no draw order keeps the draws of one mesh apart");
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

// ---- raylib and GL owners (created after the inputs, destroyed before CloseWindow) ---------------------

/// Hidden window with a current GL context. Its destructor is the last resource released.
class RaylibWindow {
public:
    RaylibWindow(int width, int height) {
        SetConfigFlags(FLAG_WINDOW_HIDDEN);
        InitWindow(width, height, "nosp_x99_live_cache");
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
    OffscreenTarget(int width, int height) : tex_(LoadRenderTexture(width, height)) {}
    ~OffscreenTarget() {
        if (IsWindowReady()) UnloadRenderTexture(tex_);
    }
    OffscreenTarget(const OffscreenTarget&) = delete;
    OffscreenTarget& operator=(const OffscreenTarget&) = delete;

    [[nodiscard]] RenderTexture2D Get() const noexcept { return tex_; }

private:
    RenderTexture2D tex_{};
};

// ---- the live state ------------------------------------------------------------------------------------

/// Scratch memory of the miss path, sized once at start (zero allocation in the loop). The ONNX tensors are bound to
/// features and probs, so these vectors must never be resized after the arms are opened.
struct Scratch {
    std::vector<float> features;           ///< G x kFeat: the network input
    std::vector<float> probs;              ///< G: the network output (visible_prob)
    std::vector<std::uint8_t> removeGroup; ///< G: 1 = remove the group
    std::vector<std::uint8_t> mask;        ///< T: 1 = removed triangle
    std::vector<std::uint32_t> kept;       ///< 3T: the kept index list of one miss
};

/// Read-only inputs of the miss path, plus the scratch. Built once in Run.
struct Context {
    std::span<const Triangle> tris{};
    Topology topo;
    Groups groups;
    nosp::x99::GroupStats stats;
    Vector3 rig{};
    double unitRadius = 1.0;
    double coveringRad = 0.0;
    float liveScale = 1.0f;
    double margin = 0.0;   ///< idea 79's ball margin (--margin)
    int maxGroup = 1;
    Scratch scratch;
};

/// One live arm: its onion cache, its slots' index lists in ONE element buffer (slot s at element s * maxIndices), and for a
/// net arm one ONNX session (RAII: Ort::Session releases the model) with its tensors bound to Scratch.
struct LiveArm {
    LiveArm(std::string armName, bool isNet, float tauValue, Vector3 rig, double unitRadius, double shellRatio,
            std::uint32_t cacheDirections, double reuseAngleRad, std::uint32_t slots, std::uint32_t maxIndices)
        : name(std::move(armName)),
          net(isNet),
          tau(tauValue),
          cache(rig, unitRadius, shellRatio, cacheDirections, reuseAngleRad, slots, maxIndices),
          keptTris(slots, 0) {}

    std::string name;
    bool net = false;
    float tau = 0.0f;
    nosp::x99::OnionCache cache;
    std::vector<std::uint32_t> keptTris;   ///< per slot: triangles in the slot's index list
    nosp::x99::GpuIndexBuffer indices;     ///< the slots' index lists
    std::unique_ptr<Ort::Session> session; ///< net only: one per seed
    Ort::Value input{ nullptr };           ///< net only: bound to Scratch::features
    Ort::Value output{ nullptr };          ///< net only: bound to Scratch::probs
};

/// The index range a unit draws: its buffer, the first element and the number of indices.
struct Bound {
    const nosp::x99::GpuIndexBuffer* buffer = nullptr;
    std::size_t first = 0;
    std::uint32_t count = 0;
};

/// The uniforms and attribute constants of raylib's default shader, read once after the window opens.
struct ShaderRefs {
    unsigned int program = 0;
    int mvpLoc = -1;
    int colorLoc = -1;
    nosp::x99::GlBufferApi api{};
};

/// One row of the output, pre-sized per frame and unit.
struct FrameRow {
    std::uint32_t frame = 0;
    std::uint32_t path = 0;
    std::size_t unit = 0;
    std::uint8_t hit = 0;
    std::uint32_t kept = 0;
    std::uint64_t cpuNs = 0;
    double gpuMedian = 0.0;
    double gpuMin = 0.0;
};

/// Opens one seed's ONNX model into \p arm and binds its tensors to the scratch buffers. Throws on a bad model: the names must
/// be idea 79's "features" in and "visible_prob" out. Session and tensors are RAII (Ort owns them; the arm owns them).
void OpenNetModel(LiveArm& arm, const std::string& onnxPath, Ort::Env& env, Ort::MemoryInfo& memInfo, Scratch& s,
                  std::size_t groupCount) {
    Ort::SessionOptions options;
    options.SetIntraOpNumThreads(1);
    options.SetInterOpNumThreads(1);
    arm.session = std::make_unique<Ort::Session>(env, std::filesystem::path(onnxPath).c_str(), options);
    if (arm.session->GetInputCount() != 1 || arm.session->GetOutputCount() != 1) {
        throw std::runtime_error("model " + onnxPath + " must have one input and one output");
    }
    Ort::AllocatorWithDefaultOptions allocator;
    const Ort::AllocatedStringPtr inName = arm.session->GetInputNameAllocated(0, allocator);
    const Ort::AllocatedStringPtr outName = arm.session->GetOutputNameAllocated(0, allocator);
    if (std::string(inName.get()) != kInputName || std::string(outName.get()) != kOutputName) {
        throw std::runtime_error("model " + onnxPath + " must map features to visible_prob");
    }
    const std::array<std::int64_t, 2> inShape = { static_cast<std::int64_t>(groupCount), static_cast<std::int64_t>(kFeat) };
    const std::array<std::int64_t, 1> outShape = { static_cast<std::int64_t>(groupCount) };
    arm.input = Ort::Value::CreateTensor<float>(memInfo, s.features.data(), s.features.size(), inShape.data(),
                                                inShape.size());
    arm.output = Ort::Value::CreateTensor<float>(memInfo, s.probs.data(), s.probs.size(), outShape.data(),
                                                 outShape.size());
}

/// Computes the kept triangles of \p arm for the camera \p eye and its ball (centre eye, radius ballRadius) into
/// c.scratch.kept, three indices per kept triangle, and returns their count. A net arm first runs the network: a group is
/// removed when its probability is below tau, which is idea 79's rule (bucket_core.mask_from_probs: (probs < tau) & removable,
/// the train stage of run_flow.py); a NaN probability is never removed. Then, as idea 92's BuildPlan: MarkBackfaceRemoval,
/// AddGroupRemoval (net only), ApplyBallVeto. A mask that removes nothing or everything keeps every triangle (idea 79's fallback).
std::uint32_t BuildKept(Context& c, LiveArm& arm, Vector3 eye, float ballRadius) {
    const std::size_t triCount = c.tris.size();
    const std::span<std::uint8_t> mask(c.scratch.mask);
    const std::span<std::uint8_t> removeGroup(c.scratch.removeGroup);
    std::fill(mask.begin(), mask.end(), std::uint8_t{ 0 });
    if (arm.net) {
        nosp::x99::LiveFeatures(c.stats, eye, ballRadius, c.rig, c.unitRadius, c.maxGroup,
                                std::span<float>(c.scratch.features));
        arm.session->Run(Ort::RunOptions{ nullptr }, kInputNames, &arm.input, 1, kOutputNames, &arm.output, 1);
        for (std::size_t g = 0; g < removeGroup.size(); ++g) {
            removeGroup[g] = static_cast<std::uint8_t>(c.scratch.probs[g] < arm.tau ? 1 : 0);
        }
    }
    MarkBackfaceRemoval(c.tris, c.topo.closedTriangle, eye, ballRadius, mask);
    if (arm.net) AddGroupRemoval(c.groups, removeGroup, mask);
    ApplyBallVeto(c.topo, eye, ballRadius, mask);

    const auto removed = static_cast<std::size_t>(std::count(mask.begin(), mask.end(), std::uint8_t{ 1 }));
    const bool drawAll = removed == 0 || removed == triCount;
    std::size_t n = 0;
    for (std::size_t t = 0; t < triCount; ++t) {
        if (!drawAll && mask[t] != 0) continue;
        const auto base = static_cast<std::uint32_t>(3 * t);
        c.scratch.kept[n] = base;
        c.scratch.kept[n + 1] = base + 1;
        c.scratch.kept[n + 2] = base + 2;
        n += 3;
    }
    return static_cast<std::uint32_t>(n / 3);
}

/// The cache work of one live arm for one camera: Cell and Find, and on a miss the whole kept-mesh build and its upload into
/// the slot Insert returned. Sets \p bound to that slot's index range. Returns true on a hit. The caller times it. Allocates
/// nothing: the index list is built in Scratch and uploaded from there.
bool CacheLookup(Context& c, LiveArm& arm, Vector3 eye, std::size_t maxIndices, Bound& bound) {
    const nosp::x99::CellKey key = arm.cache.Cell(eye);
    std::int32_t slot = arm.cache.Find(key, eye);
    const bool hit = slot >= 0;
    if (hit) {
        arm.cache.Touch(slot);
    } else {
        const float radius = nosp::x99::LiveBallRadius(eye, c.rig, c.coveringRad, c.margin, c.liveScale);
        slot = arm.cache.Insert(key, eye, radius);
        if (slot < 0) throw std::runtime_error("onion cache returned no slot");
        const auto s = static_cast<std::size_t>(slot);
        const std::uint32_t kept = BuildKept(c, arm, eye, radius);
        arm.indices.Upload(s * maxIndices, std::span<const std::uint32_t>(c.scratch.kept.data(), 3 * std::size_t{ kept }));
        arm.keptTris[s] = kept;
    }
    const auto s = static_cast<std::size_t>(slot);
    bound = Bound{ &arm.indices, s * maxIndices, 3 * arm.keptTris[s] };
    return hit;
}

/// One GL_TIME_ELAPSED query around \p draws consecutive glDrawElements of \p bound (the caller divides by draws), into the offscreen target, as idea 92's DrawUnit: begin
/// texture mode, clear, camera, flush, the query around the draw, end. The shader, its matrix and the colour are set before
/// the query begins. Allocates nothing.
void DrawBound(RenderTexture2D target, const Camera3D& camera, const Bound& bound, const ShaderRefs& sh,
               nosp::x99::GpuDrawTimer& timer, std::size_t query, std::uint32_t draws) {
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
    timer.Begin(query);
    for (std::uint32_t d = 0; d < draws; ++d) bound.buffer->Draw(bound.first, bound.count);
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

// ---- the run -------------------------------------------------------------------------------------------

int Run(const Args& a, std::span<const Triangle> tris, const std::vector<LiveArmSpec>& specs) {
    const std::size_t triCount = tris.size();
    const std::size_t maxIndices = 3 * triCount;

    Context ctx;
    ctx.tris = tris;
    ctx.topo = AnalyseTopology(tris);
    ctx.groups = BuildGroups(tris, ctx.topo, a.maxGroup);
    ctx.stats = nosp::x99::MakeGroupStats(ctx.groups);
    const std::size_t groupCount = ctx.groups.desc.size();
    ctx.rig = a.target;
    ctx.unitRadius = a.unitRadius;
    ctx.coveringRad = a.coveringRadiusRad;
    ctx.liveScale = static_cast<float>(a.liveRadiusScale);
    ctx.margin = static_cast<double>(a.margin);
    ctx.maxGroup = static_cast<int>(a.maxGroup);
    ctx.scratch.features.assign(groupCount * kFeat, 0.0f);
    ctx.scratch.probs.assign(groupCount, 0.0f);
    ctx.scratch.removeGroup.assign(groupCount, 0);
    ctx.scratch.mask.assign(triCount, 0);
    ctx.scratch.kept.assign(maxIndices, 0);

    std::string err;
    std::vector<PathFrame> frames;
    if (!ReadPathCsv(a.pathCsv, frames, err)) {
        std::fprintf(stderr, "%s %s\n", kTag, err.c_str());
        return 2;
    }
    for (const LiveArmSpec& s : specs) {
        if (s.net && !std::filesystem::exists(s.onnxPath)) {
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
                             "hints (build with NOSP_X99_DISCRETE_EXPORTS=OFF for a binary without them)\n", kTag);
    }

    RaylibWindow window(static_cast<int>(a.width), static_cast<int>(a.height));
    if (!IsWindowReady()) {
        std::fprintf(stderr, "%s cannot open the hidden window\n", kTag);
        return 2;
    }
    const std::string renderer = nosp::x99::GlString(nosp::x99::kGlRenderer);
    const std::string vendor = nosp::x99::GlString(nosp::x99::kGlVendor);
    std::fprintf(stderr, "%s renderer: %s\n", kTag, renderer.c_str());

    ShaderRefs sh;
    if (!nosp::x99::LoadGlBufferApi(sh.api, err)) {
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

    const std::size_t unitCount = kFirstLiveUnit + specs.size();
    nosp::x99::GpuDrawTimer timer;
    if (!timer.Init(unitCount, err)) {
        std::fprintf(stderr, "%s %s\n", kTag, err.c_str());
        return 2;
    }
    OffscreenTarget target(static_cast<int>(a.width), static_cast<int>(a.height));

    // One vertex buffer per upload of the full mesh: vboA is shared by the full arm and every live arm, vboB is the second
    // upload that full_b draws (the A/A control). Positions only, three per triangle, so triangle t is vertices 3t..3t+2.
    std::vector<float> positions(9 * triCount);
    for (std::size_t t = 0; t < triCount; ++t) {
        const Vector3 p[3] = { tris[t].v0, tris[t].v1, tris[t].v2 };
        for (std::size_t k = 0; k < 3; ++k) {
            positions[9 * t + 3 * k + 0] = p[k].x;
            positions[9 * t + 3 * k + 1] = p[k].y;
            positions[9 * t + 3 * k + 2] = p[k].z;
        }
    }
    nosp::x99::GpuVertexBuffer vboA;
    nosp::x99::GpuVertexBuffer vboB;
    if (!vboA.Create(sh.api, positions.data(), positions.size(), err) ||
        !vboB.Create(sh.api, positions.data(), positions.size(), err)) {
        std::fprintf(stderr, "%s %s\n", kTag, err.c_str());
        return 2;
    }
    std::vector<std::uint32_t> identity(maxIndices);
    std::iota(identity.begin(), identity.end(), std::uint32_t{ 0 });
    nosp::x99::GpuIndexBuffer fullA; // the full arm: every triangle, one upload
    nosp::x99::GpuIndexBuffer fullB; // full_b: every triangle, a second upload
    if (!fullA.Create(sh.api, vboA, maxIndices, identity.data(), false, err) ||
        !fullB.Create(sh.api, vboB, maxIndices, identity.data(), false, err)) {
        std::fprintf(stderr, "%s %s\n", kTag, err.c_str());
        return 2;
    }

    Ort::Env env(ORT_LOGGING_LEVEL_WARNING, "nosp_x99_live_cache");
    Ort::MemoryInfo memInfo = Ort::MemoryInfo::CreateCpu(OrtArenaAllocator, OrtMemTypeDefault);

    // Live arms: the cache, the pooled index buffer (cache-slots x maxIndices, GPU memory per arm: slots x 3T x 4 bytes).
    const double reuseAngle = a.reuseAngleScale * std::sqrt(4.0 * kPi / static_cast<double>(a.cacheDirections));
    const auto slots = a.cacheSlots;
    const auto maxIdx32 = static_cast<std::uint32_t>(maxIndices);
    std::vector<std::unique_ptr<LiveArm>> arms;
    arms.reserve(specs.size());
    for (const LiveArmSpec& s : specs) {
        auto arm = std::make_unique<LiveArm>(s.name, s.net, s.tau, a.target, a.unitRadius, a.shellRatio,
                                             a.cacheDirections, reuseAngle, slots, maxIdx32);
        if (!arm->indices.Create(sh.api, vboA, static_cast<std::size_t>(slots) * maxIndices, nullptr, true, err)) {
            std::fprintf(stderr, "%s arm %s: %s\n", kTag, s.name.c_str(), err.c_str());
            return 2;
        }
        if (s.net) {
            try {
                OpenNetModel(*arm, s.onnxPath, env, memInfo, ctx.scratch, groupCount);
            } catch (const std::exception& e) {
                std::fprintf(stderr, "%s net arm %s: %s\n", kTag, s.name.c_str(), e.what());
                return 2;
            }
        }
        arms.push_back(std::move(arm));
    }
    const double poolMb = static_cast<double>(specs.size()) * static_cast<double>(slots) *
                          static_cast<double>(maxIndices) * sizeof(std::uint32_t) / (1024.0 * 1024.0);
    std::fprintf(stderr, "%s %zu triangles, %zu groups, %zu frames, %zu live arms, index pools %.1f MB\n", kTag,
                 triCount, groupCount, frames.size(), specs.size(), poolMb);

    // Units: full, full_b, then the live and net arms in --arm, --net-arm order.
    std::vector<std::string> names;
    names.reserve(unitCount);
    names.push_back("full");
    names.push_back("full_b");
    for (const auto& arm : arms) names.push_back(arm->name);

    const auto fullCount = static_cast<std::uint32_t>(triCount);
    std::vector<Bound> bound(unitCount, Bound{ &fullA, 0, static_cast<std::uint32_t>(maxIndices) });
    bound[1] = Bound{ &fullB, 0, static_cast<std::uint32_t>(maxIndices) };
    std::vector<std::uint8_t> hit(unitCount, 0);
    std::vector<std::uint64_t> cpuNs(unitCount, 0);
    std::vector<std::uint32_t> keptTris(unitCount, fullCount);
    std::vector<int> keys(unitCount);
    std::iota(keys.begin(), keys.end(), 0);
    std::vector<std::size_t> order(unitCount);

    const auto repeats = static_cast<std::size_t>(a.repeats);
    const std::uint32_t rounds = a.warmup + a.repeats;
    std::vector<std::uint64_t> gpu(unitCount * repeats, 0);
    std::vector<FrameRow> rows(frames.size() * unitCount);

    std::mt19937 orderRng(a.orderSeed);
    std::uint64_t adjacent = 0;
    volatile std::int32_t sink = 0; // written by every cache lookup, so the work cannot be optimised away
    // The order rule carries across frames (audit S2): the first unit of a frame never repeats the last of the previous.
    int previous = kNoUnit;
    const auto clock0 = std::chrono::steady_clock::now();

    for (std::size_t f = 0; f < frames.size(); ++f) {
        const PathFrame& pf = frames[f];
        const Camera3D camera = MakeCamera(pf.pos, a.target, a.fovy);
        std::fill(hit.begin(), hit.end(), std::uint8_t{ 0 });
        std::fill(cpuNs.begin(), cpuNs.end(), std::uint64_t{ 0 });

        for (std::uint32_t r = 0; r < rounds; ++r) {
            DrawOrderInto(orderRng, keys, previous, order);
            for (std::size_t k = 0; k < unitCount; ++k) {
                const std::size_t u = order[k];
                if (keys[u] == previous) ++adjacent; // DrawOrderInto keeps this at 0
                previous = keys[u];
                if (u >= kFirstLiveUnit && r == a.warmup) {
                    // The first timed round: the frame's real cache work, timed.
                    LiveArm& arm = *arms[u - kFirstLiveUnit];
                    // The queued draws are drained first (untimed), so the finish after the lookup waits only for this
                    // frame's index upload: the cache work is timed to completion, not to submission (main session).
                    nosp::x99::GlFinish();
                    const auto t0 = std::chrono::steady_clock::now();
                    const bool h = CacheLookup(ctx, arm, pf.pos, maxIndices, bound[u]);
                    if (!h) nosp::x99::GlFinish(); // a miss uploaded indices: wait for them (audit S1)
                    const auto t1 = std::chrono::steady_clock::now();
                    hit[u] = static_cast<std::uint8_t>(h ? 1 : 0);
                    cpuNs[u] = static_cast<std::uint64_t>(
                        std::chrono::duration_cast<std::chrono::nanoseconds>(t1 - t0).count());
                    keptTris[u] = static_cast<std::uint32_t>(bound[u].count / 3);
                    sink = sink ^ static_cast<std::int32_t>(bound[u].first);
                }
                DrawBound(target.Get(), camera, bound[u], sh, timer, u, a.draws);
            }
            nosp::x99::GlFinish();
            if (r >= a.warmup) {
                for (std::size_t u = 0; u < unitCount; ++u) gpu[u * repeats + (r - a.warmup)] = timer.Elapsed(u) / a.draws; // ns per draw
            }
        }

        for (std::size_t u = 0; u < unitCount; ++u) {
            FrameRow& row = rows[f * unitCount + u];
            row.frame = pf.frame;
            row.path = pf.path;
            row.unit = u;
            row.hit = hit[u];
            row.kept = keptTris[u];
            row.cpuNs = cpuNs[u];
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

    std::string csv = "# nosp_x99_live_cache v1\n";
    char buf[768];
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
                  "# triangles=%zu groups=%zu live_arms=%zu cache_slots=%u max_indices_per_slot=%zu seconds=%.3f\n",
                  triCount, groupCount, specs.size(), slots, maxIndices, seconds);
    csv += buf;
    std::snprintf(buf, sizeof buf,
                  "# shell_ratio=%.9g cache_directions=%u reuse_angle_scale=%.9g reuse_angle_rad=%.9g unit_radius=%.9g "
                  "covering_radius_rad=%.9g live_radius_scale=%.9g\n",
                  a.shellRatio, a.cacheDirections, a.reuseAngleScale, reuseAngle, a.unitRadius, a.coveringRadiusRad,
                  a.liveRadiusScale);
    csv += buf;
    std::snprintf(buf, sizeof buf, "# bucket flags (recorded only, the live ball does not use them): directions=%u "
                                   "margin=%.9g shell_distances=%zu\n", a.directions, static_cast<double>(a.margin),
                  a.shells.size());
    csv += buf;
    csv += "# arm_names=";
    for (std::size_t u = 0; u < names.size(); ++u) csv += (u == 0 ? "" : ",") + names[u];
    csv += "\n";
    std::snprintf(buf, sizeof buf, "# sink=%d\n", static_cast<int>(sink));
    csv += buf;
    csv += "# cpu_ns: steady_clock of the first timed round's cache work (upload waited for on a miss).\n"
           "# gpu_ns: GL_TIME_ELAPSED of one glDrawElements; median and minimum over the timed rounds.\n";
    csv += "frame,path,arm,hit,kept_triangles,cpu_ns,gpu_ns_median,gpu_ns_min\n";
    for (const FrameRow& row : rows) {
        std::snprintf(buf, sizeof buf, "%u,%u,%s,%u,%u,%llu,%.3f,%.3f\n", row.frame, row.path,
                      names[row.unit].c_str(), static_cast<unsigned>(row.hit), row.kept,
                      static_cast<unsigned long long>(row.cpuNs), row.gpuMedian, row.gpuMin);
        csv += buf;
    }

    if (!WriteText(a.outPrefix + "_frames.csv", csv)) return 1;
    std::fprintf(stderr, "%s done: %zu frames, %zu rows, renderer %s, adjacent %llu\n", kTag, frames.size(), rows.size(),
                 renderer.c_str(), static_cast<unsigned long long>(adjacent));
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

    // The arm parsers: accepted forms, and the rejected ones, including a drive-letter model path.
    LiveArmSpec spec;
    std::string err;
    expect(ParseLiveSpec("a=backface_live", spec, err) && spec.name == "a" && !spec.net,
           "NAME=backface_live is parsed");
    expect(!ParseLiveSpec("a=backface", spec, err), "--arm with another kind is rejected");
    expect(!ParseLiveSpec("full=backface_live", spec, err), "the reserved name full is rejected");
    expect(!ParseLiveSpec("full_b=backface_live", spec, err), "the reserved name full_b is rejected");
    expect(!ParseLiveSpec("bad name=backface_live", spec, err), "a name with a space is rejected");
    expect(!ParseLiveSpec("noequals", spec, err), "a missing = is rejected");
    expect(ParseNetSpec("b=C:/tmp/x.onnx:0.25", spec, err) && spec.net && spec.name == "b" &&
               spec.onnxPath == "C:/tmp/x.onnx" && spec.tau == 0.25f,
           "NAME=ONNXPATH:TAU keeps a drive-letter path and reads the tau after the last colon");
    expect(!ParseNetSpec("c=x.onnx", spec, err), "a net arm without a tau is rejected");
    expect(!ParseNetSpec("d=x.onnx:abc", spec, err), "a net arm with a non-number tau is rejected");
    expect(!ParseNetSpec("e=:0.5", spec, err), "a net arm without a path is rejected");
    expect(!ParseNetSpec("f=x.onnx:", spec, err), "a net arm with an empty tau is rejected");

    // Stats: the median and minimum of a sample set, in place.
    std::array<std::uint64_t, 3> odd = { 300, 100, 200 };
    double median = 0.0;
    double minimum = 0.0;
    MedianMin(odd, median, minimum);
    expect(median == 200.0 && minimum == 100.0, "MedianMin on {300,100,200} gives median 200 and minimum 100");
    std::array<std::uint64_t, 4> even = { 4, 1, 3, 2 };
    MedianMin(even, median, minimum);
    expect(median == 2.5 && minimum == 1.0, "MedianMin on {4,1,3,2} gives median 2.5 and minimum 1");

    // The order rule over many rounds, for distinct and repeated keys: each round is a permutation, no two draws of one
    // unit are adjacent, including across rounds, and the first draw of a round never repeats the last of the previous.
    std::mt19937 rng(20261118u);
    for (const std::vector<int>& keys : { std::vector<int>{ 0, 1 }, std::vector<int>{ 0, 1, 2 },
                                          std::vector<int>{ 0, 1, 2, 3, 4 }, std::vector<int>{ 7, 7, 8, 9 } }) {
        const std::size_t n = keys.size();
        constexpr int kRounds = 20000;
        std::vector<std::size_t> order(n);
        int previous = kNoUnit;
        bool allPermutations = true;
        bool allApart = true;
        bool drew = true;
        try {
            for (int r = 0; r < kRounds; ++r) {
                DrawOrderInto(rng, keys, previous, order);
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
        expect(allApart, "no two draws of one unit are adjacent, across rounds too");
    }

    // The two engine-side checks of this idea: the feature port and the onion cache.
    std::string featErr;
    expect(nosp::x99::FeaturesSelfCheck(featErr), ("features: " + featErr).c_str());
    std::string onionErr;
    expect(nosp::x99::OnionSelfCheck(onionErr), ("onion cache: " + onionErr).c_str());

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
        std::vector<LiveArmSpec> specs;
        if (!BuildSpecs(args, specs)) return 2;
        nosp::render::MeshLoadResult mesh;
        if (!LoadMesh(args.meshPath, mesh)) return 2;
        return Run(args, std::span<const Triangle>{ mesh.mesh.triangles }, specs);
    } catch (const std::exception& e) {
        std::fprintf(stderr, "%s %s\n", kTag, e.what());
        return 2;
    }
}
