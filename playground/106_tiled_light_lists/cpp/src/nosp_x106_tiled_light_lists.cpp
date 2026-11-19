// nosp_x106_tiled_light_lists - idea 106 (a learned light list per screen tile from the camera position): CPU time of the
// per-view light list build, single thread. Plan: .ignore/implementation/plan_tiled_light_lists.md, sections 3 and 4.
// Idea 97's tool pattern (round order, statistics, power check, renderer header); the culling is x106_tiles (this folder).
//
//   nosp_x106_tiled_light_lists --self-check
//   nosp_x106_tiled_light_lists --lights CSV --cameras CSV --offsets CSV --out PREFIX --mode labels [--width W] [--height H] [--tile T]
//   nosp_x106_tiled_light_lists --lights CSV --cameras CSV --offsets CSV --out PREFIX --mode time --warmup W --repeats R --inner N
//                               --order-seed S [--width W] [--height H] [--tile T] [--arm NAME=learned:PROBPATH:TAU]...
//                               [--allow-battery]
//
// offsets: CSV header dx,dy,dz, one row per camera row. Before each view the lights are moved by its offset (the light
//         ball's centre per view); the move is untimed and the frusta do not change.
// labels: PREFIX_labels.bin, uint8 (V, tiles, lights), 1 = the light is in the tile's exact list (every camera row).
// time:   PREFIX_lights.csv, columns view,arm,tests,kept_pairs,lit_tiles,holes,list_hash,median_ns,min_ns. lit_tiles counts
//         the tiles with a kept pair of the exact list. median_ns and min_ns are
//         PER BUILD: the steady_clock time of the N = --inner consecutive builds, divided by N. kept_pairs counts the kept
//         (tile, light) pairs; list_hash is the 16-digit hex ListHash of the kept list (untimed). Units: full (exact
//         baseline), full_b (the same baseline timed again, the A/A control), then one per --arm (learned list). The frusta
//         are built once per view, outside the timed part. Round order: idea 80's rule (see DrawOrder).
// Exit codes: 0 ok, 1 write failure, 2 usage or input error, 3 not on AC power without --allow-battery.
//
// The renderer line of the header is the record of which GPU the run used (the window is only for that string).

#include "x106_tiles.hpp"

#include "x97_gl_timer.hpp" // GlString only, from idea 97's cpp/src (compiled by path)

#include "PowerStatus.hpp"

#include "raylib.h"

#include <algorithm>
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
#include <numeric>
#include <random>
#include <set>
#include <span>
#include <stdexcept>
#include <string>
#include <utility>
#include <vector>

// Main session fix 2026-11-14: ask the hybrid laptop's drivers for the discrete GPU (the gate requires the RTX 3080 renderer;
// without these exports the quick run of idea 106 drew on the integrated AMD GPU).
#if defined(_WIN32)
extern "C" {
__declspec(dllexport) unsigned long NvOptimusEnablement = 1;
__declspec(dllexport) int AmdPowerXpressRequestHighPerformance = 1;
}
#endif

using nosp::x106::Light;
using nosp::x106::TileFrustum;
using nosp::x106::Vec3;
using nosp::x106::View;

namespace {

constexpr const char* kTag = "[x106_tiled_light_lists]";
constexpr int kNoUnit = -3;          // no unit was timed before this round
constexpr int kMaxOrderDraws = 10000;
constexpr std::uint32_t kMaxSide = 8192;

// ---- arguments -----------------------------------------------------------------------------------------

struct ArmArg {
    std::string name;
    std::string probPath;     ///< float32 (views, tiles, lights), camera CSV row order
    float tau = 0.0f;         ///< the learned list keeps the pairs with probability at or above tau
    std::vector<float> probs; ///< read at start-up, not timed
};

struct Args {
    bool selfCheck = false;
    bool allowBattery = false;
    std::string mode = "time";
    std::string lightsPath;
    std::string camerasPath;
    std::string offsetsPath;
    std::string outPrefix;
    std::uint32_t width = 1024;
    std::uint32_t height = 1024;
    std::uint32_t tile = 64;
    std::uint32_t warmup = 0;
    std::uint32_t repeats = 0;
    std::uint32_t inner = 0; ///< builds per timed sample (required in time mode, >= 1)
    std::uint32_t orderSeed = 0;
    std::set<std::string> given;
    std::vector<std::string> armSpecs;
};

struct CameraRow {
    Vec3 eye{};
    Vec3 target{};
    float fovy = 0.0f;
};

void Usage() {
    std::fprintf(stderr,
                 "usage: nosp_x106_tiled_light_lists --self-check\n"
                 "       nosp_x106_tiled_light_lists --lights CSV --cameras CSV --offsets CSV --out PREFIX --mode labels\n"
                 "                        [--width W] [--height H] [--tile T]\n"
                 "       nosp_x106_tiled_light_lists --lights CSV --cameras CSV --offsets CSV --out PREFIX --mode time --warmup W\n"
                 "                        --repeats R --inner N --order-seed S [--width W] [--height H] [--tile T]\n"
                 "                        [--arm NAME=learned:PROBPATH:TAU]... [--allow-battery]\n"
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

bool SetArg(const std::string& flag, const std::string& v, Args& a) {
    if (flag == "--lights") { a.lightsPath = v; return true; }
    if (flag == "--cameras") { a.camerasPath = v; return true; }
    if (flag == "--offsets") { a.offsetsPath = v; return true; }
    if (flag == "--out") { a.outPrefix = v; return true; }
    if (flag == "--mode") {
        if (v != "time" && v != "labels") return Bad(flag, "time or labels");
        a.mode = v;
        return true;
    }
    if (flag == "--arm") { a.armSpecs.push_back(v); return true; }

    std::uint32_t u = 0;
    if (!ParseU32(v, u)) return Bad(flag, "a non-negative integer");
    if (flag == "--warmup") { a.warmup = u; return true; }
    if (flag == "--order-seed") { a.orderSeed = u; return true; }
    if (u == 0) return Bad(flag, "an integer > 0");
    if (flag == "--repeats") a.repeats = u;
    else if (flag == "--inner") a.inner = u;
    else if (flag == "--tile") a.tile = u;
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
        "--lights", "--cameras", "--offsets", "--out", "--mode", "--arm", "--width", "--height", "--tile", "--warmup", "--repeats",
        "--inner", "--order-seed"};
    for (int i = 1; i < argc; ++i) {
        const std::string arg = argv[i];
        if (arg == "--help" || arg == "-h") return false;
        if (arg == "--self-check") { a.selfCheck = true; continue; }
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
    bool ok = Need(a, "--lights") && Need(a, "--cameras") && Need(a, "--offsets") && Need(a, "--out");
    if (a.width % a.tile != 0 || a.height % a.tile != 0) {
        std::fprintf(stderr, "%s the image %ux%u is not a whole number of %u px tiles\n", kTag, a.width, a.height, a.tile);
        ok = false;
    }
    if (a.mode == "time") {
        ok = Need(a, "--warmup") && Need(a, "--repeats") && Need(a, "--inner") && Need(a, "--order-seed") && ok;
    } else if (!a.armSpecs.empty()) {
        std::fprintf(stderr, "%s --arm is for --mode time only\n", kTag);
        ok = false;
    }
    return ok;
}

// NAME=learned:PROBPATH:TAU. NAME is [A-Za-z0-9_.-]+ and not one of the reserved units (full, full_b).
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
        err = "--arm needs NAME=learned:PROBPATH:TAU (NAME: [A-Za-z0-9_.-]+, not full or full_b): " + text;
        return false;
    }
    spec = ArmArg{};
    spec.name = text.substr(0, eq);
    const std::string kind = text.substr(eq + 1);
    const std::string prefix = "learned:";
    if (kind.rfind(prefix, 0) != 0) {
        err = "--arm " + spec.name + ": unknown kind (use learned:PROBPATH:TAU)";
        return false;
    }
    const std::string rest = kind.substr(prefix.size());
    const std::size_t colon = rest.rfind(':'); // the path may hold a drive letter, so the tau is after the last colon
    if (colon == std::string::npos || colon == 0) {
        err = "--arm " + spec.name + " needs a path and a tau: learned:PROBPATH:TAU";
        return false;
    }
    spec.probPath = rest.substr(0, colon);
    if (!ParseFloat(rest.substr(colon + 1), spec.tau) || spec.tau < 0.0f || spec.tau > 1.0f) {
        err = "--arm " + spec.name + ": tau must be a number in [0, 1]";
        return false;
    }
    return true;
}

// ---- inputs --------------------------------------------------------------------------------------------

bool ReadLights(const std::string& path, std::vector<Light>& out, std::string& err) {
    std::ifstream in(path);
    if (!in) {
        err = "cannot open lights " + path;
        return false;
    }
    std::string line;
    if (!std::getline(in, line) || Trim(line) != "x,y,z,radius") {
        err = "lights " + path + " must start with the header x,y,z,radius";
        return false;
    }
    while (std::getline(in, line)) {
        const std::string t = Trim(line);
        if (t.empty()) continue;
        const std::vector<std::string> parts = Split(t, ',');
        float c[4] = {};
        if (parts.size() != 4) {
            err = "bad light row '" + t + "' in " + path;
            return false;
        }
        for (std::size_t i = 0; i < 4; ++i) {
            if (!ParseFloat(parts[i], c[i])) {
                err = "bad light row '" + t + "' in " + path;
                return false;
            }
        }
        if (!(c[3] > 0.0f)) {
            err = "a light radius must be positive in " + path;
            return false;
        }
        out.push_back(Light{ Vec3{ c[0], c[1], c[2] }, c[3] });
    }
    if (out.empty()) {
        err = "no lights in " + path;
        return false;
    }
    return true;
}

bool ReadCameras(const std::string& path, std::vector<CameraRow>& out, std::string& err) {
    std::ifstream in(path);
    if (!in) {
        err = "cannot open cameras " + path;
        return false;
    }
    std::string line;
    if (!std::getline(in, line) || Trim(line) != "px,py,pz,tx,ty,tz,fovy") {
        err = "cameras " + path + " must start with the header px,py,pz,tx,ty,tz,fovy";
        return false;
    }
    while (std::getline(in, line)) {
        const std::string t = Trim(line);
        if (t.empty()) continue;
        const std::vector<std::string> parts = Split(t, ',');
        float c[7] = {};
        bool ok = parts.size() == 7;
        for (std::size_t i = 0; ok && i < 7; ++i) ok = ParseFloat(parts[i], c[i]);
        if (!ok || !(c[6] > 0.0f && c[6] < 180.0f)) {
            err = "bad camera row '" + t + "' in " + path;
            return false;
        }
        out.push_back(CameraRow{ Vec3{ c[0], c[1], c[2] }, Vec3{ c[3], c[4], c[5] }, c[6] });
    }
    if (out.empty()) {
        err = "no cameras in " + path;
        return false;
    }
    return true;
}

bool ReadOffsets(const std::string& path, std::size_t count, std::vector<Vec3>& out, std::string& err) {
    std::ifstream in(path);
    if (!in) {
        err = "cannot open offsets " + path;
        return false;
    }
    std::string line;
    if (!std::getline(in, line) || Trim(line) != "dx,dy,dz") {
        err = "offsets " + path + " must start with the header dx,dy,dz";
        return false;
    }
    while (std::getline(in, line)) {
        const std::string t = Trim(line);
        if (t.empty()) continue;
        const std::vector<std::string> parts = Split(t, ',');
        float c[3] = {};
        bool ok = parts.size() == 3;
        for (std::size_t i = 0; ok && i < 3; ++i) ok = ParseFloat(parts[i], c[i]);
        if (!ok) {
            err = "bad offset row '" + t + "' in " + path;
            return false;
        }
        out.push_back(Vec3{ c[0], c[1], c[2] });
    }
    if (out.size() != count) {
        err = "offsets " + path + " have " + std::to_string(out.size()) + " rows, the cameras " + std::to_string(count);
        return false;
    }
    return true;
}

/// The lights of one view: the base lights moved by the view's offset (untimed, into a buffer reserved once).
void ShiftInto(std::vector<Light>& cur, std::span<const Light> base, const Vec3& o) {
    cur.assign(base.begin(), base.end());
    for (Light& l : cur) {
        l.centre.x += o.x;
        l.centre.y += o.y;
        l.centre.z += o.z;
    }
}

bool ReadProbs(const std::string& path, std::size_t expectedFloats, std::vector<float>& out, std::string& err) {
    std::ifstream in(path, std::ios::binary);
    if (!in) {
        err = "cannot open probabilities " + path;
        return false;
    }
    const std::string bytes((std::istreambuf_iterator<char>(in)), std::istreambuf_iterator<char>());
    if (bytes.size() != expectedFloats * sizeof(float)) {
        err = "probabilities " + path + " have " + std::to_string(bytes.size()) + " bytes, expected " +
              std::to_string(expectedFloats * sizeof(float));
        return false;
    }
    out.resize(expectedFloats);
    std::memcpy(out.data(), bytes.data(), bytes.size());
    for (const float p : out) {
        if (!(p >= 0.0f && p <= 1.0f)) {
            err = "probabilities " + path + " hold a value outside [0, 1]";
            return false;
        }
    }
    return true;
}

bool WriteBytes(const std::string& path, const void* data, std::size_t size) {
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

bool WriteText(const std::string& path, const std::string& text) { return WriteBytes(path, text.data(), text.size()); }

// ---- order (idea 80's rule, copied from idea 97) --------------------------------------------------------

/// Fills \p order with 0..n-1 in a random order (Fisher-Yates).
void ShuffleIndices(std::mt19937& rng, std::vector<std::size_t>& order) {
    std::iota(order.begin(), order.end(), std::size_t{ 0 });
    for (std::size_t i = order.size(); i > 1; --i) std::swap(order[i - 1], order[rng() % i]);
}

/// One round's draw order: a shuffle, redrawn until no two draws of one key are adjacent, counting the unit timed last
/// before the round. \p keys holds each unit's key; \p previous is that last key, or kNoUnit when there is none.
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

/// Median and minimum of the timed samples of one unit, in nanoseconds PER BUILD: each sample is the total time of
/// \p count builds, so both statistics are divided by \p count. Allocates, so it runs outside the timed rounds.
void Stats(const std::vector<std::uint64_t>& samples, std::uint32_t count, double& median, double& minimum) {
    median = 0.0;
    minimum = 0.0;
    if (samples.empty()) return;
    std::vector<std::uint64_t> sorted = samples;
    std::sort(sorted.begin(), sorted.end());
    const std::size_t n = sorted.size();
    median = (n % 2 == 1) ? static_cast<double>(sorted[n / 2])
                          : (static_cast<double>(sorted[n / 2 - 1]) + static_cast<double>(sorted[n / 2])) / 2.0;
    minimum = static_cast<double>(sorted.front());
    const auto per = static_cast<double>(count);
    median /= per;
    minimum /= per;
}

// ---- window (only for the renderer string) ----------------------------------------------------------------

/// Hidden window with a current GL context. Its destructor is the last resource released.
class RaylibWindow {
public:
    RaylibWindow(int width, int height) {
        SetConfigFlags(FLAG_WINDOW_HIDDEN);
        InitWindow(width, height, "nosp_x106_tiled_light_lists");
    }
    ~RaylibWindow() {
        if (IsWindowReady()) CloseWindow();
    }
    RaylibWindow(const RaylibWindow&) = delete;
    RaylibWindow& operator=(const RaylibWindow&) = delete;
};

// ---- the runs ---------------------------------------------------------------------------------------------

/// One unit of a view: the exact baseline (full, full_b) or one learned arm.
struct Unit {
    bool learned = false;
    std::size_t arm = 0; ///< index into the arms, learned units only
    std::string name;
};

struct UnitCount {
    std::uint64_t tests = 0;
    std::size_t kept = 0;
    std::size_t holes = 0;
    std::uint64_t hash = 0; ///< ListHash of the kept list
    std::size_t lit = 0;    ///< tiles with a kept pair
};

struct OutRow {
    std::uint32_t view = 0;
    std::string arm;
    UnitCount count;
    double median = 0.0;
    double minimum = 0.0;
};

int RunLabels(const Args& a, std::span<const Light> lights, const std::vector<CameraRow>& cams,
              const std::vector<Vec3>& offsets) {
    const std::size_t across = nosp::x106::TilesAcross(a.width, a.tile);
    const std::size_t down = nosp::x106::TilesDown(a.height, a.tile);
    const std::size_t tiles = across * down;
    const std::size_t pairs = tiles * lights.size();
    const float aspect = static_cast<float>(a.width) / static_cast<float>(a.height);
    std::vector<TileFrustum> frusta(tiles);
    std::vector<std::uint32_t> list(pairs);
    std::vector<std::uint8_t> mask(pairs);
    std::string bytes;
    bytes.reserve(pairs * cams.size());
    std::vector<Light> cur(lights.size());
    for (std::size_t v = 0; v < cams.size(); ++v) {
        const CameraRow& c = cams[v];
        ShiftInto(cur, lights, offsets[v]);
        const std::span<const Light> curLights(cur);
        const View view = nosp::x106::MakeView(c.eye, c.target, c.fovy, aspect);
        nosp::x106::BuildFrusta(view, a.width, a.height, a.tile, frusta);
        std::uint64_t tests = 0;
        const std::size_t kept = nosp::x106::CullBaseline(frusta, c.eye, curLights, list, tests);
        nosp::x106::MarkPairs(std::span<const std::uint32_t>(list.data(), kept), mask);
        bytes.append(reinterpret_cast<const char*>(mask.data()), mask.size());
    }
    if (!WriteBytes(a.outPrefix + "_labels.bin", bytes.data(), bytes.size())) return 1;
    std::fprintf(stderr, "%s labels: %zu views, %zu tiles, %zu lights\n", kTag, cams.size(), tiles, lights.size());
    return 0;
}

int RunTime(const Args& a, std::span<const Light> lights, const std::vector<CameraRow>& cams, std::vector<ArmArg>& arms,
            const std::vector<Vec3>& offsets) {
    const std::size_t across = nosp::x106::TilesAcross(a.width, a.tile);
    const std::size_t down = nosp::x106::TilesDown(a.height, a.tile);
    const std::size_t tiles = across * down;
    const std::size_t pairs = tiles * lights.size();
    const std::size_t views = cams.size();
    const float aspect = static_cast<float>(a.width) / static_cast<float>(a.height);

    for (ArmArg& arm : arms) {
        std::string err;
        if (!ReadProbs(arm.probPath, views * pairs, arm.probs, err)) {
            std::fprintf(stderr, "%s %s: %s\n", kTag, arm.name.c_str(), err.c_str());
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

    RaylibWindow window(static_cast<int>(a.width), static_cast<int>(a.height));
    if (!IsWindowReady()) {
        std::fprintf(stderr, "%s cannot open the hidden window\n", kTag);
        return 2;
    }
    const std::string renderer = nosp::x97::GlString(nosp::x97::kGlRenderer);
    const std::string vendor = nosp::x97::GlString(nosp::x97::kGlVendor);
    std::fprintf(stderr, "%s renderer: %s\n", kTag, renderer.c_str());

    std::vector<Unit> units;
    units.push_back(Unit{ false, 0, "full" });
    units.push_back(Unit{ false, 0, "full_b" });
    for (std::size_t k = 0; k < arms.size(); ++k) units.push_back(Unit{ true, k, arms[k].name });
    std::vector<int> keys(units.size());
    for (std::size_t i = 0; i < units.size(); ++i) keys[i] = static_cast<int>(i);

    std::vector<TileFrustum> frusta(tiles);
    std::vector<std::uint32_t> list(pairs);
    std::vector<std::uint8_t> exactMask(pairs);
    std::vector<std::uint8_t> armMask(pairs);
    std::vector<OutRow> rows;
    rows.reserve(views * units.size());
    std::vector<Light> cur(lights.size());

    std::mt19937 orderRng(a.orderSeed);
    std::uint64_t adjacent = 0;
    volatile std::uint64_t sink = 0; // written by every build, so the culls cannot be optimised away
    int previous = kNoUnit;          // the order rule carries across views
    const auto clock0 = std::chrono::steady_clock::now();

    for (std::size_t v = 0; v < views; ++v) {
        const CameraRow& c = cams[v];
        ShiftInto(cur, lights, offsets[v]);
        const std::span<const Light> curLights(cur);
        const View view = nosp::x106::MakeView(c.eye, c.target, c.fovy, aspect);
        nosp::x106::BuildFrusta(view, a.width, a.height, a.tile, frusta);
        std::span<const TileFrustum> fr(frusta);

        // Untimed: the counts of every unit and the holes of each learned arm against the exact list.
        std::vector<UnitCount> counts(units.size());
        {
            std::uint64_t tests = 0;
            const std::size_t kept = nosp::x106::CullBaseline(fr, c.eye, curLights, list, tests);
            nosp::x106::MarkPairs(std::span<const std::uint32_t>(list.data(), kept), exactMask);
            const std::span<const std::uint32_t> keptList(list.data(), kept);
            counts[0] = UnitCount{ tests, kept, 0, nosp::x106::ListHash(keptList), nosp::x106::LitTiles(keptList, lights.size()) };
            counts[1] = counts[0];
        }
        for (std::size_t k = 0; k < arms.size(); ++k) {
            const std::span<const float> probs(arms[k].probs.data() + v * pairs, pairs);
            std::uint64_t tests = 0;
            const std::size_t kept = nosp::x106::CullLearned(fr, c.eye, curLights, probs, arms[k].tau, list, tests);
            nosp::x106::MarkPairs(std::span<const std::uint32_t>(list.data(), kept), armMask);
            const std::span<const std::uint32_t> keptList(list.data(), kept);
            counts[2 + k] = UnitCount{ tests, kept, nosp::x106::CountHoles(exactMask, armMask),
                                       nosp::x106::ListHash(keptList), nosp::x106::LitTiles(keptList, lights.size()) };
        }

        std::vector<std::vector<std::uint64_t>> samples(units.size());
        for (auto& s : samples) s.reserve(a.repeats);
        const std::uint32_t rounds = a.warmup + a.repeats;
        for (std::uint32_t r = 0; r < rounds; ++r) {
            const std::vector<std::size_t> order = DrawOrder(orderRng, keys, previous);
            std::vector<std::uint64_t> round(units.size(), 0);
            for (std::size_t k = 0; k < units.size(); ++k) {
                const std::size_t u = order[k];
                if (keys[u] == previous) ++adjacent; // DrawOrder keeps this at 0
                previous = keys[u];
                const std::span<const float> probs =
                    units[u].learned ? std::span<const float>(arms[units[u].arm].probs.data() + v * pairs, pairs)
                                     : std::span<const float>();
                const float tau = units[u].learned ? arms[units[u].arm].tau : 0.0f;
                const auto t0 = std::chrono::steady_clock::now();
                for (std::uint32_t i = 0; i < a.inner; ++i) {
                    std::uint64_t tests = 0;
                    const std::size_t kept = units[u].learned
                                                 ? nosp::x106::CullLearned(fr, c.eye, curLights, probs, tau, list, tests)
                                                 : nosp::x106::CullBaseline(fr, c.eye, curLights, list, tests);
                    sink = sink ^ static_cast<std::uint64_t>(kept);
                }
                const auto t1 = std::chrono::steady_clock::now();
                round[u] = static_cast<std::uint64_t>(
                    std::chrono::duration_cast<std::chrono::nanoseconds>(t1 - t0).count());
            }
            if (r >= a.warmup) {
                for (std::size_t u = 0; u < units.size(); ++u) samples[u].push_back(round[u]);
            }
        }

        for (std::size_t u = 0; u < units.size(); ++u) {
            OutRow d;
            d.view = static_cast<std::uint32_t>(v);
            d.arm = units[u].name;
            d.count = counts[u];
            Stats(samples[u], a.inner, d.median, d.minimum);
            rows.push_back(std::move(d));
        }
    }

    const double seconds = std::chrono::duration<double>(std::chrono::steady_clock::now() - clock0).count();
    const int powerEnd = nosp::tools::AcLineStatus();
    if (powerEnd != 1 && !a.allowBattery) {
        std::fprintf(stderr, "%s power ended %s; the timings are not reported\n", kTag,
                     powerEnd == 0 ? "on battery" : "unknown");
        return 3;
    }

    std::string csv = "# nosp_x106_tiled_light_lists v1\n";
    char buf[512];
    csv += "# renderer=" + renderer + "\n# vendor=" + vendor + "\n";
    std::snprintf(buf, sizeof buf, "# power_start=%d power_end=%d allow_battery=%d\n", powerStart, powerEnd,
                  a.allowBattery ? 1 : 0);
    csv += buf;
    std::snprintf(buf, sizeof buf, "# order_seed=%u\n# adjacent_same_unit=%llu\n", a.orderSeed,
                  static_cast<unsigned long long>(adjacent));
    csv += buf;
    // picks = the builds per timed sample (the key name is kept for the flow's header check).
    std::snprintf(buf, sizeof buf, "# warmup=%u repeats=%u picks=%u\n", a.warmup, a.repeats, a.inner);
    csv += buf;
    std::snprintf(buf, sizeof buf, "# width=%u height=%u tile=%u lights=%zu tiles=%zu\n", a.width, a.height, a.tile,
                  lights.size(), tiles);
    csv += buf;
    std::snprintf(buf, sizeof buf, "# views=%zu arms=%zu seconds=%.3f\n", views, arms.size(), seconds);
    csv += buf;
    csv += "view,arm,tests,kept_pairs,lit_tiles,holes,list_hash,median_ns,min_ns\n";
    for (const OutRow& d : rows) {
        std::snprintf(buf, sizeof buf, "%u,%s,%llu,%zu,%zu,%zu,%016llx,%.3f,%.3f\n", d.view, d.arm.c_str(),
                      static_cast<unsigned long long>(d.count.tests), d.count.kept, d.count.lit, d.count.holes,
                      static_cast<unsigned long long>(d.count.hash), d.median, d.minimum);
        csv += buf;
    }
    if (!WriteText(a.outPrefix + "_lights.csv", csv)) return 1;
    std::fprintf(stderr, "%s done: %zu views, %zu rows, renderer %s, adjacent %llu, sink %llu\n", kTag, views, rows.size(),
                 renderer.c_str(), static_cast<unsigned long long>(adjacent), static_cast<unsigned long long>(sink));
    return 0;
}

// ---- self-check (no window, no GL) ----------------------------------------------------------------------

int RunToolSelfCheck() {
    int failures = 0;
    const auto expect = [&failures](bool ok, const char* what) {
        if (ok) return;
        ++failures;
        std::fprintf(stderr, "%s self-check FAILED: %s\n", kTag, what);
    };

    // The arm parser: accepted forms, and the rejected ones, including a drive-letter probability path.
    ArmArg spec;
    std::string err;
    expect(ParseArmArg("a=learned:C:/tmp/p.bin:0.25", spec, err) && spec.name == "a" && spec.probPath == "C:/tmp/p.bin" &&
               spec.tau == 0.25f,
           "NAME=learned:PATH:TAU keeps a drive-letter path");
    expect(!ParseArmArg("=learned:p.bin:0.5", spec, err), "an empty name is rejected");
    expect(!ParseArmArg("b=other:p.bin:0.5", spec, err), "an unknown kind is rejected");
    expect(!ParseArmArg("full=learned:p.bin:0.5", spec, err), "the reserved name full is rejected");
    expect(!ParseArmArg("c=learned::0.5", spec, err), "a learned arm without a path is rejected");
    expect(!ParseArmArg("d=learned:p.bin:1.5", spec, err), "a tau above 1 is rejected");

    // Tile grid: 1024 x 1024 with 64 px tiles is 16 x 16.
    expect(nosp::x106::TilesAcross(1024, 64) == 16 && nosp::x106::TilesDown(1024, 64) == 16, "16 x 16 tiles");

    // A camera at z = -5 looking at the origin with a 60 degree field: a light at the origin is seen, a light far to the
    // side (about 87 degrees off axis) is seen by no tile, and a light behind the eye is seen by no tile.
    const View view = nosp::x106::MakeView(Vec3{ 0.0f, 0.0f, -5.0f }, Vec3{ 0.0f, 0.0f, 0.0f }, 60.0f, 1.0f);
    std::vector<TileFrustum> frusta(256);
    nosp::x106::BuildFrusta(view, 1024, 1024, 64, frusta);
    const std::vector<Light> lights = { Light{ Vec3{ 0.0f, 0.0f, 0.0f }, 0.01f},
                                        Light{ Vec3{ 100.0f, 0.0f, 0.0f }, 0.1f},
                                        Light{ Vec3{ 0.0f, 0.0f, -20.0f }, 0.1f} };
    std::vector<std::uint32_t> out(256 * lights.size());
    std::uint64_t tests = 0;
    const std::size_t kept = nosp::x106::CullBaseline(frusta, view.eye, lights, out, tests);
    bool seen[3] = { false, false, false };
    for (std::size_t i = 0; i < kept; ++i) seen[out[i] % lights.size()] = true;
    expect(seen[0] && !seen[1] && !seen[2], "only the light at the origin is in some tile's list");
    expect(tests == 256 * lights.size(), "the baseline tests every (tile, light) pair");

    // The learned list: probabilities below tau are never tested; probabilities at or above tau give the baseline's list.
    const std::vector<float> low(256 * lights.size(), 0.4f);
    const std::vector<float> high(256 * lights.size(), 0.6f);
    tests = 0;
    expect(nosp::x106::CullLearned(frusta, view.eye, lights, low, 0.5f, out, tests) == 0 && tests == 0,
           "a learned list below tau tests nothing");
    tests = 0;
    const std::size_t same = nosp::x106::CullLearned(frusta, view.eye, lights, high, 0.5f, out, tests);
    expect(same == kept && tests == 256 * lights.size(), "a learned list at or above tau equals the baseline");

    // The list hash: equal for equal lists, different for a changed list, and the empty list hashes apart from a one-pair list.
    expect(nosp::x106::ListHash(std::span<const std::uint32_t>(out.data(), kept)) ==
               nosp::x106::ListHash(std::span<const std::uint32_t>(out.data(), kept)),
           "ListHash is equal for the same list");
    expect(nosp::x106::ListHash(std::span<const std::uint32_t>(out.data(), kept)) !=
               nosp::x106::ListHash(std::span<const std::uint32_t>(out.data(), kept - 1)),
           "ListHash differs when a pair is dropped");
    expect(nosp::x106::ListHash(std::span<const std::uint32_t>()) !=
               nosp::x106::ListHash(std::span<const std::uint32_t>(out.data(), 1)),
           "the empty list hashes apart from a one-pair list");

    // Lit tiles: pairs 0, 1 (tile 0) and 12 (tile 3) with 4 lights light two tiles; the empty list lights none.
    const std::vector<std::uint32_t> litList = { 0u, 1u, 12u };
    expect(nosp::x106::LitTiles(std::span<const std::uint32_t>(litList), 4) == 2, "LitTiles counts the changes of tile");
    expect(nosp::x106::LitTiles(std::span<const std::uint32_t>(), 4) == 0, "LitTiles of the empty list is 0");

    // Holes: the exact pairs that a learned list with no pairs skips.
    std::vector<std::uint8_t> exact(256 * lights.size());
    std::vector<std::uint8_t> none(256 * lights.size());
    nosp::x106::MarkPairs(std::span<const std::uint32_t>(out.data(), kept), exact);
    nosp::x106::MarkPairs(std::span<const std::uint32_t>(), none);
    expect(nosp::x106::CountHoles(exact, none) == kept, "every exact pair is a hole of an empty learned list");
    expect(nosp::x106::CountHoles(exact, exact) == 0, "no hole when the learned list equals the exact list");

    // Stats: samples are total ns of count builds, so median and minimum are per build.
    double median = 0.0;
    double minimum = 0.0;
    Stats(std::vector<std::uint64_t>{ 300, 100, 200 }, 100, median, minimum);
    expect(median == 2.0 && minimum == 1.0, "Stats on {300,100,200} with count 100 gives median 2.0 and minimum 1.0");

    // The order rule over many rounds, for distinct and repeated keys.
    std::mt19937 rng(20261113u);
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
        expect(allPermutations, "every round is a permutation of the units");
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

        std::string err;
        std::vector<Light> lights;
        std::vector<CameraRow> cams;
        if (!ReadLights(args.lightsPath, lights, err) || !ReadCameras(args.camerasPath, cams, err)) {
            std::fprintf(stderr, "%s %s\n", kTag, err.c_str());
            return 2;
        }
        std::vector<Vec3> offsets;
        if (!ReadOffsets(args.offsetsPath, cams.size(), offsets, err)) {
            std::fprintf(stderr, "%s %s\n", kTag, err.c_str());
            return 2;
        }
        if (args.mode == "labels") return RunLabels(args, lights, cams, offsets);

        std::vector<ArmArg> arms;
        for (const std::string& text : args.armSpecs) {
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
            arms.push_back(std::move(spec));
        }
        return RunTime(args, lights, cams, arms, offsets);
    } catch (const std::exception& e) {
        std::fprintf(stderr, "%s %s\n", kTag, e.what());
        return 2;
    }
}
