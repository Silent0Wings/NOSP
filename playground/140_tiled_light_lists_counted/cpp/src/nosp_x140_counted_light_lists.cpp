// nosp_x140_counted_light_lists - idea 140 (idea 106's learned tile light lists, with the inference counted): the CPU time
// per view of the tiled light list build, single thread, for idea 106's units (the exact build, its A/A twin, the learned
// build from the network's output, the two ablations) and for the COUNTED units, whose timed body is the whole per-view path:
// the view inputs, the inference (ONNX Runtime or the native MLP) or the table lookup, the fallback decision and the build.
// Plan: .ignore/implementation/plan_tiled_light_lists_counted.md, sections 3 and 4. Idea 106's tile frusta and culls
// (playground/106_tiled_light_lists/cpp/src/x106_tiles.cpp) are compiled by path; idea 106's tool is not changed.
//
//   nosp_x140_counted_light_lists --self-check
//   nosp_x140_counted_light_lists --mode threads --lights CSV --cameras CSV --offsets CSV --centre X,Y,Z --region-radius R
//       --out PREFIX --threads-list 1,4,8 --warmup W --repeats R --model ID=ort:PATH... [--allow-spinning]
//   nosp_x140_counted_light_lists --mode time --lights CSV --cameras CSV --offsets CSV --centre X,Y,Z --region-radius R
//       --out PREFIX --warmup W --repeats R --inner N --inner-counted M --profile-reps P --order-seed S [--range LO:HI]
//       [--dump-views D] [--model ID=ort:PATH:THREADS | ID=mlp:PATH]... [--arm SPEC]... [--allow-battery] [--allow-spinning]
//       [--width W] [--height H] [--tile T]
//
// Arms (each adds one timed unit; full and full_b are always there):
//   NAME=build:MODEL:ZTAU     idea 106's learned build: the model's logits (computed untimed, once per view) at or above
//                             ZTAU (a logit threshold) tested exactly. The gated units are of this kind (net_seedS).
//   NAME=counted:MODEL:ZTAU   the counted path: view inputs + inference + build. A view outside --range (log r of the eye
//                             about the light ball) or with no direction takes the exact build (path "exact").
//   NAME=table:PATH           the counted table path: view inputs + key + status lookup + the bitmask build; a miss (key
//                             -1), an unsure or an empty entry takes the exact build (path "exact").
//   NAME=probs:PATH:TAU       idea 106's ablations: float32 (views, tiles, lights) probabilities at or above TAU (build only).
//
// Outputs (time mode):
//   PREFIX_lights.csv   '#' header lines, then view,arm,tests,kept_pairs,lit_tiles,holes,list_hash,median_ns,min_ns,path,key
//                       (median_ns / min_ns PER CALL: a sample is --inner (build units) or --inner-counted (counted units)
//                       consecutive calls, divided by that count; tests, kept, holes, hash and path untimed, once per view).
//   PREFIX_phases_view.csv  the profile pass of the counted units, run after each view's gated rounds on the same inputs:
//                       view,arm,path,reps,features_ns,lookup_ns,infer_ns,traverse_ns,total_ns (mean ns per call).
//   PREFIX_dump_MODEL.bin   float32 (D, tiles, lights) logits of the first D views of every model (untimed), so the flow can
//                       check the C++ inference against Python's ONNX Runtime.
// Outputs (threads mode): PREFIX_threads.csv: model,threads,median_ns,min_ns,calls (per Run call, the inference only).
// Exit codes: 0 ok, 1 write failure, 2 usage or input error, 3 not on AC power without --allow-battery.

#include "x106_tiles.hpp"
#include "x140_infer.hpp"
#include "x140_table.hpp"

#include "x97_gl_timer.hpp" // GlString only, from idea 97's cpp/src (compiled by path)

#include "PowerStatus.hpp"

#include "raylib.h"

#include <algorithm>
#include <array>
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
#include <memory>
#include <numeric>
#include <random>
#include <set>
#include <span>
#include <stdexcept>
#include <string>
#include <utility>
#include <vector>

// Ask the hybrid laptop's drivers for the discrete GPU (the gate requires the RTX 3080 renderer), as idea 106's tool does.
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
using Clock = std::chrono::steady_clock;

namespace {

constexpr const char* kTag = "[x140_counted_light_lists]";
constexpr int kNoUnit = -3;
constexpr int kMaxOrderDraws = 10000;
constexpr std::uint32_t kMaxSide = 8192;

std::uint64_t Ns(Clock::time_point a, Clock::time_point b) noexcept {
    return static_cast<std::uint64_t>(std::chrono::duration_cast<std::chrono::nanoseconds>(b - a).count());
}

// ---- arguments -----------------------------------------------------------------------------------------

struct ModelArg {
    std::string id;
    bool ort = true;
    std::string path;
    int threads = 1;
};

enum class Kind { Exact, Probs, Build, Counted, Table };

struct ArmArg {
    std::string name;
    Kind kind = Kind::Exact;
    std::string model;  ///< build / counted
    std::string path;   ///< table / probs
    float z = 0.0f;     ///< build / counted: logit threshold; probs: tau
};

struct Args {
    bool selfCheck = false;
    bool allowBattery = false;
    bool allowSpinning = false;
    std::string mode = "time";
    std::string lightsPath, camerasPath, offsetsPath, outPrefix;
    double centre[3] = { 0.0, 0.0, 0.0 };
    double radius = 0.0;
    bool hasRange = false;
    double rangeLo = 0.0, rangeHi = 0.0;
    std::uint32_t width = 1024, height = 1024, tile = 64;
    std::uint32_t warmup = 0, repeats = 0, inner = 0, innerCounted = 0, profileReps = 0, orderSeed = 0, dumpViews = 0;
    std::vector<int> threadsList;
    std::set<std::string> given;
    std::vector<std::string> modelSpecs, armSpecs;
};

struct CameraRow {
    double eye[3] = { 0.0, 0.0, 0.0 };
    double target[3] = { 0.0, 0.0, 0.0 };
    float fovy = 0.0f;
};

void Usage() {
    std::fprintf(stderr,
                 "usage: nosp_x140_counted_light_lists --self-check\n"
                 "       nosp_x140_counted_light_lists --mode threads --lights CSV --cameras CSV --offsets CSV --centre X,Y,Z\n"
                 "              --region-radius R --out PREFIX --threads-list 1,4,8 --warmup W --repeats R --model ID=ort:PATH...\n"
                 "       nosp_x140_counted_light_lists --mode time --lights CSV --cameras CSV --offsets CSV --centre X,Y,Z\n"
                 "              --region-radius R --out PREFIX --warmup W --repeats R --inner N --inner-counted M\n"
                 "              --profile-reps P --order-seed S [--range LO:HI] [--dump-views D]\n"
                 "              [--model ID=ort:PATH:THREADS | ID=mlp:PATH]... [--arm NAME=build:MODEL:ZTAU |\n"
                 "              NAME=counted:MODEL:ZTAU | NAME=table:PATH | NAME=probs:PATH:TAU]... [--allow-battery]\n"
                 "              [--allow-spinning] [--width W] [--height H] [--tile T]\n"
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

bool ParseDouble(const std::string& s, double& out) {
    char* end = nullptr;
    const double v = std::strtod(s.c_str(), &end);
    if (s.empty() || end == s.c_str() || *end != '\0' || !std::isfinite(v)) return false;
    out = v;
    return true;
}

bool ParseFloat(const std::string& s, float& out) {
    char* end = nullptr;
    const float v = std::strtof(s.c_str(), &end);
    if (s.empty() || end == s.c_str() || *end != '\0' || !std::isfinite(v)) return false;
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

bool NameIsValid(const std::string& name) {
    return !name.empty() && name != "full" && name != "full_b" &&
           std::all_of(name.begin(), name.end(), [](char c) {
               return (c >= 'a' && c <= 'z') || (c >= 'A' && c <= 'Z') || (c >= '0' && c <= '9') || c == '_' ||
                      c == '-' || c == '.';
           });
}

bool SetArg(const std::string& flag, const std::string& v, Args& a) {
    if (flag == "--lights") { a.lightsPath = v; return true; }
    if (flag == "--cameras") { a.camerasPath = v; return true; }
    if (flag == "--offsets") { a.offsetsPath = v; return true; }
    if (flag == "--out") { a.outPrefix = v; return true; }
    if (flag == "--model") { a.modelSpecs.push_back(v); return true; }
    if (flag == "--arm") { a.armSpecs.push_back(v); return true; }
    if (flag == "--mode") {
        if (v != "time" && v != "threads") return Bad(flag, "time or threads");
        a.mode = v;
        return true;
    }
    if (flag == "--centre") {
        const std::vector<std::string> p = Split(v, ',');
        if (p.size() != 3 || !ParseDouble(p[0], a.centre[0]) || !ParseDouble(p[1], a.centre[1]) ||
            !ParseDouble(p[2], a.centre[2])) {
            return Bad(flag, "X,Y,Z");
        }
        return true;
    }
    if (flag == "--region-radius") {
        if (!ParseDouble(v, a.radius) || !(a.radius > 0.0)) return Bad(flag, "a positive number");
        return true;
    }
    if (flag == "--range") {
        const std::size_t colon = v.find(':');
        if (colon == std::string::npos || !ParseDouble(v.substr(0, colon), a.rangeLo) ||
            !ParseDouble(v.substr(colon + 1), a.rangeHi) || !(a.rangeHi > a.rangeLo)) {
            return Bad(flag, "LO:HI with LO < HI");
        }
        a.hasRange = true;
        return true;
    }
    if (flag == "--threads-list") {
        a.threadsList.clear();
        for (const std::string& s : Split(v, ',')) {
            std::uint32_t t = 0;
            if (!ParseU32(s, t) || t < 1 || t > 64) return Bad(flag, "a comma list of integers in 1..64");
            a.threadsList.push_back(static_cast<int>(t));
        }
        return true;
    }
    std::uint32_t u = 0;
    if (!ParseU32(v, u)) return Bad(flag, "a non-negative integer");
    if (flag == "--warmup") { a.warmup = u; return true; }
    if (flag == "--order-seed") { a.orderSeed = u; return true; }
    if (flag == "--dump-views") { a.dumpViews = u; return true; }
    if (u == 0) return Bad(flag, "an integer > 0");
    if (flag == "--repeats") a.repeats = u;
    else if (flag == "--inner") a.inner = u;
    else if (flag == "--inner-counted") a.innerCounted = u;
    else if (flag == "--profile-reps") a.profileReps = u;
    else if (flag == "--tile") a.tile = u;
    else if (flag == "--width" || flag == "--height") {
        if (u > kMaxSide) return Bad(flag, "an integer in 1..8192");
        (flag == "--width" ? a.width : a.height) = u;
    } else {
        return Bad(flag, "a known flag");
    }
    return true;
}

bool ParseArgs(int argc, char** argv, Args& a) {
    static const char* const kValueFlags[] = {
        "--lights", "--cameras", "--offsets", "--out", "--mode", "--model", "--arm", "--centre", "--region-radius", "--range",
        "--threads-list", "--width", "--height", "--tile", "--warmup", "--repeats", "--inner", "--inner-counted",
        "--profile-reps", "--order-seed", "--dump-views"};
    for (int i = 1; i < argc; ++i) {
        const std::string arg = argv[i];
        if (arg == "--help" || arg == "-h") return false;
        if (arg == "--self-check") { a.selfCheck = true; continue; }
        if (arg == "--allow-battery") { a.allowBattery = true; continue; }
        if (arg == "--allow-spinning") { a.allowSpinning = true; continue; }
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
    bool ok = Need(a, "--lights") && Need(a, "--cameras") && Need(a, "--offsets") && Need(a, "--out") &&
              Need(a, "--centre") && Need(a, "--region-radius");
    if (a.width % a.tile != 0 || a.height % a.tile != 0) {
        std::fprintf(stderr, "%s the image %ux%u is not a whole number of %u px tiles\n", kTag, a.width, a.height, a.tile);
        ok = false;
    }
    if (a.mode == "time") {
        ok = Need(a, "--warmup") && Need(a, "--repeats") && Need(a, "--inner") && Need(a, "--inner-counted") &&
             Need(a, "--profile-reps") && Need(a, "--order-seed") && ok;
    } else {
        ok = Need(a, "--threads-list") && Need(a, "--warmup") && Need(a, "--repeats") && ok;
        if (!a.armSpecs.empty()) {
            std::fprintf(stderr, "%s --arm is for --mode time only\n", kTag);
            ok = false;
        }
    }
    return ok;
}

/// ID=ort:PATH[:THREADS] or ID=mlp:PATH. The path may hold a drive letter: for ort the threads are after the last colon only
/// when that part is all digits.
bool ParseModelArg(const std::string& text, ModelArg& m, std::string& err) {
    const std::size_t eq = text.find('=');
    if (eq == std::string::npos || !NameIsValid(text.substr(0, eq))) {
        err = "--model needs ID=ort:PATH[:THREADS] or ID=mlp:PATH: " + text;
        return false;
    }
    m = ModelArg{};
    m.id = text.substr(0, eq);
    const std::string kind = text.substr(eq + 1);
    if (kind.rfind("mlp:", 0) == 0) {
        m.ort = false;
        m.path = kind.substr(4);
    } else if (kind.rfind("ort:", 0) == 0) {
        std::string rest = kind.substr(4);
        const std::size_t colon = rest.rfind(':');
        if (colon != std::string::npos && colon + 1 < rest.size() &&
            std::all_of(rest.begin() + static_cast<std::ptrdiff_t>(colon + 1), rest.end(),
                        [](char c) { return c >= '0' && c <= '9'; })) {
            std::uint32_t t = 0;
            if (!ParseU32(rest.substr(colon + 1), t) || t < 1 || t > 64) {
                err = "--model " + m.id + ": threads must be in 1..64";
                return false;
            }
            m.threads = static_cast<int>(t);
            rest = rest.substr(0, colon);
        }
        m.path = rest;
    } else {
        err = "--model " + m.id + ": unknown engine (ort or mlp)";
        return false;
    }
    if (m.path.empty()) {
        err = "--model " + m.id + " needs a path";
        return false;
    }
    return true;
}

/// NAME=build:MODEL:ZTAU, NAME=counted:MODEL:ZTAU, NAME=table:PATH, NAME=probs:PATH:TAU.
bool ParseArmArg(const std::string& text, ArmArg& spec, std::string& err) {
    const std::size_t eq = text.find('=');
    if (eq == std::string::npos || !NameIsValid(text.substr(0, eq))) {
        err = "--arm needs NAME=KIND:... (NAME: [A-Za-z0-9_.-]+, not full or full_b): " + text;
        return false;
    }
    spec = ArmArg{};
    spec.name = text.substr(0, eq);
    const std::string body = text.substr(eq + 1);
    const std::size_t first = body.find(':');
    if (first == std::string::npos) {
        err = "--arm " + spec.name + ": no kind";
        return false;
    }
    const std::string kind = body.substr(0, first);
    const std::string rest = body.substr(first + 1);
    if (kind == "table") {
        spec.kind = Kind::Table;
        spec.path = rest;
        if (spec.path.empty()) {
            err = "--arm " + spec.name + ": table needs a path";
            return false;
        }
        return true;
    }
    const std::size_t colon = rest.rfind(':');
    if (colon == std::string::npos || colon == 0) {
        err = "--arm " + spec.name + ": " + kind + " needs two fields";
        return false;
    }
    const std::string head = rest.substr(0, colon);
    if (!ParseFloat(rest.substr(colon + 1), spec.z)) {
        err = "--arm " + spec.name + ": the threshold is not a finite number";
        return false;
    }
    if (kind == "build" || kind == "counted") {
        spec.kind = kind == "build" ? Kind::Build : Kind::Counted;
        spec.model = head;
        return true;
    }
    if (kind == "probs") {
        spec.kind = Kind::Probs;
        spec.path = head;
        if (spec.z < 0.0f || spec.z > 1.0f) {
            err = "--arm " + spec.name + ": tau must be in [0, 1]";
            return false;
        }
        return true;
    }
    err = "--arm " + spec.name + ": unknown kind " + kind + " (build, counted, table, probs)";
    return false;
}

// ---- inputs --------------------------------------------------------------------------------------------

bool ReadRows(const std::string& path, const char* header, std::size_t width, std::vector<std::vector<double>>& out,
              std::string& err) {
    std::ifstream in(path);
    if (!in) {
        err = "cannot open " + path;
        return false;
    }
    std::string line;
    if (!std::getline(in, line) || Trim(line) != header) {
        err = path + " must start with the header " + header;
        return false;
    }
    while (std::getline(in, line)) {
        const std::string t = Trim(line);
        if (t.empty()) continue;
        const std::vector<std::string> parts = Split(t, ',');
        std::vector<double> row(width);
        bool ok = parts.size() == width;
        for (std::size_t i = 0; ok && i < width; ++i) ok = ParseDouble(parts[i], row[i]);
        if (!ok) {
            err = "bad row '" + t + "' in " + path;
            return false;
        }
        out.push_back(std::move(row));
    }
    if (out.empty()) {
        err = "no rows in " + path;
        return false;
    }
    return true;
}

bool ReadInputs(const Args& a, std::vector<Light>& lights, std::vector<CameraRow>& cams,
                std::vector<std::array<double, 3>>& offsets, std::string& err) {
    std::vector<std::vector<double>> rows;
    if (!ReadRows(a.lightsPath, "x,y,z,radius", 4, rows, err)) return false;
    for (const auto& r : rows) {
        if (!(r[3] > 0.0)) {
            err = "a light radius must be positive in " + a.lightsPath;
            return false;
        }
        lights.push_back(Light{ Vec3{ static_cast<float>(r[0]), static_cast<float>(r[1]), static_cast<float>(r[2]) },
                                static_cast<float>(r[3]) });
    }
    if (lights.size() % 8 != 0) {
        err = "the light count must be a multiple of 8 (the table rows are bytes)";
        return false;
    }
    rows.clear();
    if (!ReadRows(a.camerasPath, "px,py,pz,tx,ty,tz,fovy", 7, rows, err)) return false;
    for (const auto& r : rows) {
        if (!(r[6] > 0.0 && r[6] < 180.0)) {
            err = "a camera fovy is outside (0, 180) in " + a.camerasPath;
            return false;
        }
        CameraRow c;
        for (int k = 0; k < 3; ++k) {
            c.eye[k] = r[static_cast<std::size_t>(k)];
            c.target[k] = r[static_cast<std::size_t>(k) + 3];
        }
        c.fovy = static_cast<float>(r[6]);
        cams.push_back(c);
    }
    rows.clear();
    if (!ReadRows(a.offsetsPath, "dx,dy,dz", 3, rows, err)) return false;
    if (rows.size() != cams.size()) {
        err = "offsets " + a.offsetsPath + " have " + std::to_string(rows.size()) + " rows, the cameras " +
              std::to_string(cams.size());
        return false;
    }
    for (const auto& r : rows) offsets.push_back({ r[0], r[1], r[2] });
    return true;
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
    return true;
}

bool WriteBytes(const std::string& path, const void* data, std::size_t size) {
    std::FILE* f = std::fopen(path.c_str(), "wb");
    if (f == nullptr) {
        std::fprintf(stderr, "%s cannot write %s\n", kTag, path.c_str());
        return false;
    }
    const bool wrote = size == 0 || std::fwrite(data, 1, size, f) == size;
    const bool closed = std::fclose(f) == 0;
    if (!(wrote && closed)) {
        std::fprintf(stderr, "%s failed writing %s\n", kTag, path.c_str());
        return false;
    }
    return true;
}

bool WriteText(const std::string& path, const std::string& text) { return WriteBytes(path, text.data(), text.size()); }

void ShiftInto(std::vector<Light>& cur, std::span<const Light> base, const std::array<double, 3>& o) {
    cur.assign(base.begin(), base.end());
    for (Light& l : cur) {
        l.centre.x += static_cast<float>(o[0]);
        l.centre.y += static_cast<float>(o[1]);
        l.centre.z += static_cast<float>(o[2]);
    }
}

Vec3 ToVec(const double d[3]) { return Vec3{ static_cast<float>(d[0]), static_cast<float>(d[1]), static_cast<float>(d[2]) }; }

// ---- order (idea 80's rule, as idea 106's tool) ---------------------------------------------------------

void ShuffleIndices(std::mt19937& rng, std::vector<std::size_t>& order) {
    std::iota(order.begin(), order.end(), std::size_t{ 0 });
    for (std::size_t i = order.size(); i > 1; --i) std::swap(order[i - 1], order[rng() % i]);
}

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

/// Median and minimum PER CALL of samples that each hold \p count calls.
void Stats(const std::vector<std::uint64_t>& samples, std::uint32_t count, double& median, double& minimum) {
    median = 0.0;
    minimum = 0.0;
    if (samples.empty() || count == 0) return;
    std::vector<std::uint64_t> sorted = samples;
    std::sort(sorted.begin(), sorted.end());
    const std::size_t n = sorted.size();
    median = (n % 2 == 1) ? static_cast<double>(sorted[n / 2])
                          : (static_cast<double>(sorted[n / 2 - 1]) + static_cast<double>(sorted[n / 2])) / 2.0;
    minimum = static_cast<double>(sorted.front());
    median /= static_cast<double>(count);
    minimum /= static_cast<double>(count);
}

class RaylibWindow {
public:
    RaylibWindow(int width, int height) {
        SetConfigFlags(FLAG_WINDOW_HIDDEN);
        InitWindow(width, height, "nosp_x140_counted_light_lists");
    }
    ~RaylibWindow() {
        if (IsWindowReady()) CloseWindow();
    }
    RaylibWindow(const RaylibWindow&) = delete;
    RaylibWindow& operator=(const RaylibWindow&) = delete;
};

// ---- the engines behind one model id ----------------------------------------------------------------------

/// One model: an ONNX Runtime session or a native MLP, with the same two calls (SetView = features, Run = inference).
struct Engine {
    std::string id;
    std::unique_ptr<nosp::x140::OrtNet> ort;
    std::unique_ptr<nosp::x140::Mlp> mlp;
    void SetView(const double v[4]) noexcept { ort ? ort->SetView(v) : mlp->SetView(v); }
    void Run() { ort ? ort->Run() : mlp->Run(); }
    [[nodiscard]] const float* Logits() const noexcept { return ort ? ort->Logits() : mlp->Logits(); }
    [[nodiscard]] std::string Describe() const {
        if (ort) return "ort:" + std::to_string(ort->Threads());
        return std::string("mlp:") + (mlp->Simd() ? "avx2" : "scalar");
    }
};

// ---- the per-view state and the counted paths -------------------------------------------------------------

enum class Path { Exact, Model, Table, Probs };

const char* PathName(Path p) {
    switch (p) {
    case Path::Exact: return "exact";
    case Path::Model: return "model";
    case Path::Table: return "table";
    case Path::Probs: return "probs";
    }
    return "exact";
}

struct PhaseNs {
    std::uint64_t features = 0, lookup = 0, infer = 0, traverse = 0, total = 0;
};

/// Everything one view's units read: the frusta, the moved lights, the eye and the light ball centre.
struct ViewState {
    std::span<const TileFrustum> frusta;
    std::span<const Light> lights;
    Vec3 eyeF{};
    double eye[3] = { 0.0, 0.0, 0.0 };
    double ball[3] = { 0.0, 0.0, 0.0 };
};

struct RangeRule {
    bool has = false;
    double lo = 0.0, hi = 0.0;
};

/// The counted network path of one call: view inputs, the range rule, inference, the build. With \p ph, phase stamps are
/// taken (the profile pass only; the gated rounds pass nullptr).
std::size_t CountedNet(Engine& e, float z, const RangeRule& range, double radius, const ViewState& s,
                       std::span<std::uint32_t> list, std::uint64_t& tests, Path& path, PhaseNs* ph) {
    const Clock::time_point t0 = ph ? Clock::now() : Clock::time_point{};
    double view[4];
    const bool ok = nosp::x140::ViewFeatures(s.eye, s.ball, radius, view) &&
                    (!range.has || (view[3] >= range.lo && view[3] <= range.hi));
    if (!ok) {
        const Clock::time_point t1 = ph ? Clock::now() : Clock::time_point{};
        path = Path::Exact;
        const std::size_t kept = nosp::x106::CullBaseline(s.frusta, s.eyeF, s.lights, list, tests);
        if (ph) {
            const Clock::time_point t2 = Clock::now();
            ph->features += Ns(t0, t1);
            ph->traverse += Ns(t1, t2);
            ph->total += Ns(t0, t2);
        }
        return kept;
    }
    e.SetView(view);
    const Clock::time_point t1 = ph ? Clock::now() : Clock::time_point{};
    e.Run();
    const Clock::time_point t2 = ph ? Clock::now() : Clock::time_point{};
    path = Path::Model;
    const std::size_t pairs = s.frusta.size() * s.lights.size();
    const std::size_t kept =
        nosp::x106::CullLearned(s.frusta, s.eyeF, s.lights, std::span<const float>(e.Logits(), pairs), z, list, tests);
    if (ph) {
        const Clock::time_point t3 = Clock::now();
        ph->features += Ns(t0, t1);
        ph->infer += Ns(t1, t2);
        ph->traverse += Ns(t2, t3);
        ph->total += Ns(t0, t3);
    }
    return kept;
}

/// The counted table path of one call: view inputs, key and status lookup, the bitmask build or the exact fallback.
std::size_t CountedTable(const nosp::x140::KeepTable& tb, double radius, const ViewState& s, std::span<std::uint32_t> list,
                         std::uint64_t& tests, Path& path, int& key, PhaseNs* ph) {
    const Clock::time_point t0 = ph ? Clock::now() : Clock::time_point{};
    double view[4];
    const bool ok = nosp::x140::ViewFeatures(s.eye, s.ball, radius, view);
    const Clock::time_point t1 = ph ? Clock::now() : Clock::time_point{};
    key = ok ? nosp::x140::TableKey(view, view[3], tb.perSide, tb.bands, tb.lo, tb.hi) : -1;
    const bool hit = key >= 0 && tb.status[static_cast<std::size_t>(key)] ==
                                     static_cast<std::uint8_t>(nosp::x140::Status::Confident);
    const std::uint8_t* row = hit ? tb.Row(static_cast<std::size_t>(key)) : nullptr;
    const Clock::time_point t2 = ph ? Clock::now() : Clock::time_point{};
    std::size_t kept = 0;
    if (hit) {
        path = Path::Table;
        kept = nosp::x140::CullBits(s.frusta, s.eyeF, s.lights, row, list, tests);
    } else {
        path = Path::Exact;
        kept = nosp::x106::CullBaseline(s.frusta, s.eyeF, s.lights, list, tests);
    }
    if (ph) {
        const Clock::time_point t3 = Clock::now();
        ph->features += Ns(t0, t1);
        ph->lookup += Ns(t1, t2);
        ph->traverse += Ns(t2, t3);
        ph->total += Ns(t0, t3);
    }
    return kept;
}

// ---- the runs ---------------------------------------------------------------------------------------------

struct Unit {
    Kind kind = Kind::Exact;
    std::string name;
    std::size_t engine = 0; ///< build / counted
    std::size_t table = 0;  ///< table
    std::size_t probs = 0;  ///< probs
    float z = 0.0f;
};

struct UnitCount {
    std::uint64_t tests = 0;
    std::size_t kept = 0, holes = 0, lit = 0;
    std::uint64_t hash = 0;
    Path path = Path::Exact;
    int key = -1;
};

struct OutRow {
    std::uint32_t view = 0;
    std::string arm;
    UnitCount count;
    double median = 0.0, minimum = 0.0;
};

int PowerCheck(const Args& a, int& status) {
    status = nosp::tools::AcLineStatus();
    if (status != 1 && !a.allowBattery) {
        std::fprintf(stderr, "%s power: %s -- refusing to time (about 3x throttling); plug in or pass --allow-battery\n",
                     kTag, status == 0 ? "on battery" : "unknown");
        return 3;
    }
    return 0;
}

int RunThreads(const Args& a, std::size_t lightCount, const std::vector<CameraRow>& cams,
               const std::vector<std::array<double, 3>>& offsets, const std::vector<ModelArg>& models) {
    int power = 0;
    if (const int rc = PowerCheck(a, power); rc != 0) return rc;
    const std::vector<double> uv = nosp::x140::TileUV(a.width, a.height, a.tile);
    std::vector<std::array<double, 4>> views;
    for (std::size_t v = 0; v < cams.size(); ++v) {
        const double ball[3] = { a.centre[0] + offsets[v][0], a.centre[1] + offsets[v][1], a.centre[2] + offsets[v][2] };
        std::array<double, 4> f{};
        if (nosp::x140::ViewFeatures(cams[v].eye, ball, a.radius, f.data())) views.push_back(f);
    }
    if (views.empty()) {
        std::fprintf(stderr, "%s no camera row has a direction about its light ball\n", kTag);
        return 2;
    }
    Ort::Env env(ORT_LOGGING_LEVEL_WARNING, "nosp_x140_threads");
    std::string csv = "# nosp_x140_counted_light_lists threads v1\n";
    char buf[512];
    std::snprintf(buf, sizeof buf, "# warmup=%u repeats=%u allow_spinning=%d power_start=%d\n", a.warmup, a.repeats,
                  a.allowSpinning ? 1 : 0, power);
    csv += buf;
    csv += "model,threads,median_ns,min_ns,calls\n";
    volatile float sink = 0.0f;
    for (const ModelArg& m : models) {
        if (!m.ort) continue; // the native MLP is single thread
        for (const int threads : a.threadsList) {
            nosp::x140::OrtNet net(env, m.path, threads, a.allowSpinning, uv, lightCount);
            std::vector<std::uint64_t> samples;
            samples.reserve(a.repeats);
            for (std::uint32_t r = 0; r < a.warmup + a.repeats; ++r) {
                net.SetView(views[r % views.size()].data());
                const Clock::time_point t0 = Clock::now();
                net.Run();
                const Clock::time_point t1 = Clock::now();
                sink = sink + net.Logits()[0];
                if (r >= a.warmup) samples.push_back(Ns(t0, t1));
            }
            double median = 0.0, minimum = 0.0;
            Stats(samples, 1, median, minimum);
            std::snprintf(buf, sizeof buf, "%s,%d,%.3f,%.3f,%zu\n", m.id.c_str(), threads, median, minimum, samples.size());
            csv += buf;
            std::fprintf(stderr, "%s threads: %s x %d -> median %.1f us\n", kTag, m.id.c_str(), threads, median / 1000.0);
        }
    }
    if (!WriteText(a.outPrefix + "_threads.csv", csv)) return 1;
    std::fprintf(stderr, "%s threads done (sink %g)\n", kTag, static_cast<double>(sink));
    return 0;
}

int RunTime(const Args& a, std::span<const Light> lights, const std::vector<CameraRow>& cams,
            const std::vector<std::array<double, 3>>& offsets, const std::vector<ModelArg>& modelArgs,
            const std::vector<ArmArg>& armArgs) {
    const std::size_t across = nosp::x106::TilesAcross(a.width, a.tile);
    const std::size_t down = nosp::x106::TilesDown(a.height, a.tile);
    const std::size_t tiles = across * down;
    const std::size_t L = lights.size();
    const std::size_t pairs = tiles * L;
    const std::size_t views = cams.size();
    const float aspect = static_cast<float>(a.width) / static_cast<float>(a.height);
    const std::vector<double> uv = nosp::x140::TileUV(a.width, a.height, a.tile);

    // Models (sessions built once, before anything is timed), tables and probability files.
    Ort::Env env(ORT_LOGGING_LEVEL_WARNING, "nosp_x140_time");
    std::vector<Engine> engines;
    for (const ModelArg& m : modelArgs) {
        Engine e;
        e.id = m.id;
        if (m.ort) {
            e.ort = std::make_unique<nosp::x140::OrtNet>(env, m.path, m.threads, a.allowSpinning, uv, L);
        } else {
            std::vector<nosp::x140::DenseLayer> layers;
            std::string err;
            if (!nosp::x140::ReadMlp(m.path, layers, err)) {
                std::fprintf(stderr, "%s %s\n", kTag, err.c_str());
                return 2;
            }
            if (layers.back().out != L) {
                std::fprintf(stderr, "%s %s writes %zu outputs, there are %zu lights\n", kTag, m.id.c_str(), layers.back().out, L);
                return 2;
            }
            e.mlp = std::make_unique<nosp::x140::Mlp>(std::move(layers), uv, true);
        }
        engines.push_back(std::move(e));
    }
    const auto engineOf = [&engines](const std::string& id) -> std::size_t {
        for (std::size_t i = 0; i < engines.size(); ++i) {
            if (engines[i].id == id) return i;
        }
        throw std::runtime_error("no --model " + id);
    };

    std::vector<nosp::x140::KeepTable> tables;
    std::vector<std::vector<float>> probs;
    std::vector<Unit> units;
    units.push_back(Unit{ Kind::Exact, "full" });
    units.push_back(Unit{ Kind::Exact, "full_b" });
    for (const ArmArg& arm : armArgs) {
        Unit u;
        u.kind = arm.kind;
        u.name = arm.name;
        u.z = arm.z;
        std::string err;
        if (arm.kind == Kind::Build || arm.kind == Kind::Counted) {
            u.engine = engineOf(arm.model);
        } else if (arm.kind == Kind::Table) {
            nosp::x140::KeepTable tb;
            if (!nosp::x140::ReadTable(arm.path, tb, err)) {
                std::fprintf(stderr, "%s %s\n", kTag, err.c_str());
                return 2;
            }
            if (tb.tiles != tiles || tb.lights != L) {
                std::fprintf(stderr, "%s table %s is for %zu tiles x %zu lights\n", kTag, arm.path.c_str(), tb.tiles, tb.lights);
                return 2;
            }
            u.table = tables.size();
            tables.push_back(std::move(tb));
        } else if (arm.kind == Kind::Probs) {
            std::vector<float> p;
            if (!ReadProbs(arm.path, views * pairs, p, err)) {
                std::fprintf(stderr, "%s %s: %s\n", kTag, arm.name.c_str(), err.c_str());
                return 2;
            }
            u.probs = probs.size();
            probs.push_back(std::move(p));
        }
        units.push_back(u);
    }
    std::vector<int> keys(units.size());
    std::iota(keys.begin(), keys.end(), 0);
    const RangeRule range{ a.hasRange, a.rangeLo, a.rangeHi };

    int powerStart = 0;
    if (const int rc = PowerCheck(a, powerStart); rc != 0) return rc;
    RaylibWindow window(static_cast<int>(a.width), static_cast<int>(a.height));
    if (!IsWindowReady()) {
        std::fprintf(stderr, "%s cannot open the hidden window\n", kTag);
        return 2;
    }
    const std::string renderer = nosp::x97::GlString(nosp::x97::kGlRenderer);
    const std::string vendor = nosp::x97::GlString(nosp::x97::kGlVendor);
    std::fprintf(stderr, "%s renderer: %s\n", kTag, renderer.c_str());

    std::vector<TileFrustum> frusta(tiles);
    std::vector<std::uint32_t> list(pairs);
    std::vector<std::uint8_t> exactMask(pairs), armMask(pairs);
    std::vector<Light> cur(L);
    std::vector<std::vector<float>> logits(engines.size(), std::vector<float>(pairs, 0.0f)); // untimed, per view
    const std::uint32_t dumpViews = std::min<std::uint32_t>(a.dumpViews, static_cast<std::uint32_t>(views));
    std::vector<std::vector<float>> dumps(engines.size());
    for (auto& d : dumps) d.reserve(static_cast<std::size_t>(dumpViews) * pairs);
    std::vector<OutRow> rows;
    rows.reserve(views * units.size());
    std::string phaseCsv = "view,arm,path,reps,features_ns,lookup_ns,infer_ns,traverse_ns,total_ns\n";

    std::mt19937 orderRng(a.orderSeed);
    std::uint64_t adjacent = 0;
    volatile std::uint64_t sink = 0;
    int previous = kNoUnit;
    const Clock::time_point clock0 = Clock::now();
    char buf[640];

    for (std::size_t v = 0; v < views; ++v) {
        const CameraRow& c = cams[v];
        ShiftInto(cur, lights, offsets[v]);
        ViewState s;
        s.lights = std::span<const Light>(cur);
        for (int k = 0; k < 3; ++k) {
            s.eye[k] = c.eye[k];
            s.ball[k] = a.centre[k] + offsets[v][static_cast<std::size_t>(k)];
        }
        s.eyeF = ToVec(c.eye);
        const View view = nosp::x106::MakeView(s.eyeF, ToVec(c.target), c.fovy, aspect);
        nosp::x106::BuildFrusta(view, a.width, a.height, a.tile, frusta);
        s.frusta = std::span<const TileFrustum>(frusta);

        // Untimed: every model's logits of this view (the build units read them; the dumps record them).
        double vf[4] = { 0.0, 0.0, 0.0, 0.0 };
        const bool hasDirection = nosp::x140::ViewFeatures(s.eye, s.ball, a.radius, vf);
        for (std::size_t m = 0; m < engines.size(); ++m) {
            if (hasDirection) {
                engines[m].SetView(vf);
                engines[m].Run();
                std::memcpy(logits[m].data(), engines[m].Logits(), pairs * sizeof(float));
            } else {
                std::fill(logits[m].begin(), logits[m].end(), std::numeric_limits<float>::infinity()); // keep every pair
            }
            if (v < dumpViews) dumps[m].insert(dumps[m].end(), logits[m].begin(), logits[m].end());
        }

        // One call of unit u (the gated body). Writes the list; returns the kept count.
        const auto call = [&](const Unit& u, std::uint64_t& tests, Path& path, int& key, PhaseNs* ph) -> std::size_t {
            switch (u.kind) {
            case Kind::Exact:
                path = Path::Exact;
                return nosp::x106::CullBaseline(s.frusta, s.eyeF, s.lights, list, tests);
            case Kind::Probs:
                path = Path::Probs;
                return nosp::x106::CullLearned(s.frusta, s.eyeF, s.lights,
                                               std::span<const float>(probs[u.probs].data() + v * pairs, pairs), u.z, list,
                                               tests);
            case Kind::Build:
                path = Path::Model;
                return nosp::x106::CullLearned(s.frusta, s.eyeF, s.lights, std::span<const float>(logits[u.engine]), u.z,
                                               list, tests);
            case Kind::Counted:
                return CountedNet(engines[u.engine], u.z, range, a.radius, s, list, tests, path, ph);
            case Kind::Table:
                return CountedTable(tables[u.table], a.radius, s, list, tests, path, key, ph);
            }
            return 0;
        };

        // Untimed counts: the exact list first, then every unit's list, its holes, hash and path.
        std::vector<UnitCount> counts(units.size());
        for (std::size_t u = 0; u < units.size(); ++u) {
            UnitCount& k = counts[u];
            k.kept = call(units[u], k.tests, k.path, k.key, nullptr);
            const std::span<const std::uint32_t> keptList(list.data(), k.kept);
            nosp::x106::MarkPairs(keptList, u == 0 ? exactMask : armMask);
            k.hash = nosp::x106::ListHash(keptList);
            k.lit = nosp::x106::LitTiles(keptList, L);
            k.holes = u == 0 ? 0 : nosp::x106::CountHoles(exactMask, armMask);
        }

        // The gated rounds: idea 80's order rule, warm-up rounds dropped.
        std::vector<std::vector<std::uint64_t>> samples(units.size());
        for (auto& smp : samples) smp.reserve(a.repeats);
        std::vector<std::uint64_t> round(units.size(), 0);
        for (std::uint32_t r = 0; r < a.warmup + a.repeats; ++r) {
            const std::vector<std::size_t> order = DrawOrder(orderRng, keys, previous);
            for (std::size_t k = 0; k < units.size(); ++k) {
                const std::size_t u = order[k];
                if (keys[u] == previous) ++adjacent;
                previous = keys[u];
                const bool counted = units[u].kind == Kind::Counted || units[u].kind == Kind::Table;
                const std::uint32_t n = counted ? a.innerCounted : a.inner;
                const Clock::time_point t0 = Clock::now();
                for (std::uint32_t i = 0; i < n; ++i) {
                    std::uint64_t tests = 0;
                    Path path = Path::Exact;
                    int key = -1;
                    sink = sink ^ static_cast<std::uint64_t>(call(units[u], tests, path, key, nullptr));
                }
                round[u] = Ns(t0, Clock::now());
            }
            if (r >= a.warmup) {
                for (std::size_t u = 0; u < units.size(); ++u) samples[u].push_back(round[u]);
            }
        }

        // The profile pass of the counted units (after this view's gated rounds, same inputs): phase stamps per call.
        for (std::size_t u = 0; u < units.size(); ++u) {
            if (units[u].kind != Kind::Counted && units[u].kind != Kind::Table) continue;
            PhaseNs ph;
            Path path = Path::Exact;
            for (std::uint32_t i = 0; i < a.profileReps; ++i) {
                std::uint64_t tests = 0;
                int key = -1;
                sink = sink ^ static_cast<std::uint64_t>(call(units[u], tests, path, key, &ph));
            }
            const double reps = static_cast<double>(a.profileReps);
            std::snprintf(buf, sizeof buf, "%zu,%s,%s,%u,%.3f,%.3f,%.3f,%.3f,%.3f\n", v, units[u].name.c_str(),
                          PathName(path), a.profileReps, static_cast<double>(ph.features) / reps,
                          static_cast<double>(ph.lookup) / reps, static_cast<double>(ph.infer) / reps,
                          static_cast<double>(ph.traverse) / reps, static_cast<double>(ph.total) / reps);
            phaseCsv += buf;
        }

        for (std::size_t u = 0; u < units.size(); ++u) {
            OutRow d;
            d.view = static_cast<std::uint32_t>(v);
            d.arm = units[u].name;
            d.count = counts[u];
            const bool counted = units[u].kind == Kind::Counted || units[u].kind == Kind::Table;
            Stats(samples[u], counted ? a.innerCounted : a.inner, d.median, d.minimum);
            rows.push_back(std::move(d));
        }
    }

    const double seconds = std::chrono::duration<double>(Clock::now() - clock0).count();
    const int powerEnd = nosp::tools::AcLineStatus();
    if (powerEnd != 1 && !a.allowBattery) {
        std::fprintf(stderr, "%s power ended %s; the timings are not reported\n", kTag,
                     powerEnd == 0 ? "on battery" : "unknown");
        return 3;
    }

    std::string csv = "# nosp_x140_counted_light_lists v1\n";
    csv += "# renderer=" + renderer + "\n# vendor=" + vendor + "\n";
    std::snprintf(buf, sizeof buf, "# power_start=%d power_end=%d allow_battery=%d\n", powerStart, powerEnd,
                  a.allowBattery ? 1 : 0);
    csv += buf;
    std::snprintf(buf, sizeof buf, "# order_seed=%u\n# adjacent_same_unit=%llu\n", a.orderSeed,
                  static_cast<unsigned long long>(adjacent));
    csv += buf;
    // picks = the calls per build sample, picks_counted = the calls per counted sample (idea 106's key name kept).
    std::snprintf(buf, sizeof buf, "# warmup=%u repeats=%u picks=%u picks_counted=%u profile_reps=%u\n", a.warmup,
                  a.repeats, a.inner, a.innerCounted, a.profileReps);
    csv += buf;
    std::snprintf(buf, sizeof buf, "# width=%u height=%u tile=%u lights=%zu tiles=%zu\n", a.width, a.height, a.tile, L, tiles);
    csv += buf;
    std::snprintf(buf, sizeof buf, "# views=%zu units=%zu seconds=%.3f allow_spinning=%d\n", views, units.size(), seconds,
                  a.allowSpinning ? 1 : 0);
    csv += buf;
    if (a.hasRange) {
        std::snprintf(buf, sizeof buf, "# range_lo=%.9g range_hi=%.9g\n", a.rangeLo, a.rangeHi);
        csv += buf;
    }
    for (const Engine& e : engines) csv += "# model_" + e.id + "=" + e.Describe() + "\n";
    csv += "view,arm,tests,kept_pairs,lit_tiles,holes,list_hash,median_ns,min_ns,path,key\n";
    for (const OutRow& d : rows) {
        std::snprintf(buf, sizeof buf, "%u,%s,%llu,%zu,%zu,%zu,%016llx,%.3f,%.3f,%s,%d\n", d.view, d.arm.c_str(),
                      static_cast<unsigned long long>(d.count.tests), d.count.kept, d.count.lit, d.count.holes,
                      static_cast<unsigned long long>(d.count.hash), d.median, d.minimum, PathName(d.count.path),
                      d.count.key);
        csv += buf;
    }
    if (!WriteText(a.outPrefix + "_lights.csv", csv)) return 1;
    if (!WriteText(a.outPrefix + "_phases_view.csv", phaseCsv)) return 1;
    for (std::size_t m = 0; m < engines.size(); ++m) {
        if (dumpViews == 0) break;
        if (!WriteBytes(a.outPrefix + "_dump_" + engines[m].id + ".bin", dumps[m].data(), dumps[m].size() * sizeof(float))) {
            return 1;
        }
    }
    std::fprintf(stderr, "%s done: %zu views, %zu rows, renderer %s, adjacent %llu, sink %llu\n", kTag, views, rows.size(),
                 renderer.c_str(), static_cast<unsigned long long>(adjacent), static_cast<unsigned long long>(sink));
    return 0;
}

// ---- self-check (no window, no GL, no model file) ----------------------------------------------------------

std::vector<std::uint8_t> TableBytes(int perSide, int bands, double lo, double hi, std::int32_t tiles, std::int32_t lights,
                                     const std::vector<std::uint8_t>& status, const std::vector<std::uint8_t>& masks) {
    std::vector<std::uint8_t> b = { 'X', '1', '4', '0' };
    const auto put = [&b](const void* p, std::size_t n) {
        const auto* c = static_cast<const std::uint8_t*>(p);
        b.insert(b.end(), c, c + n);
    };
    const std::int32_t version = 1, ps = perSide, bd = bands, k = 6 * perSide * perSide * bands;
    put(&version, 4);
    put(&ps, 4);
    put(&bd, 4);
    put(&lo, 8);
    put(&hi, 8);
    put(&tiles, 4);
    put(&lights, 4);
    put(&k, 4);
    b.insert(b.end(), status.begin(), status.end());
    b.insert(b.end(), masks.begin(), masks.end());
    return b;
}

int RunToolSelfCheck() {
    int failures = 0;
    const auto expect = [&failures](bool ok, const char* what) {
        if (ok) return;
        ++failures;
        std::fprintf(stderr, "%s self-check FAILED: %s\n", kTag, what);
    };

    // Arguments: models and arms, including drive-letter paths.
    ModelArg m;
    std::string err;
    expect(ParseModelArg("a=ort:C:/m/x.onnx:4", m, err) && m.ort && m.path == "C:/m/x.onnx" && m.threads == 4,
           "ID=ort:PATH:THREADS keeps a drive-letter path");
    expect(ParseModelArg("b=ort:C:/m/x.onnx", m, err) && m.threads == 1 && m.path == "C:/m/x.onnx", "ort threads default 1");
    expect(ParseModelArg("c=mlp:C:/m/x.bin", m, err) && !m.ort && m.path == "C:/m/x.bin", "ID=mlp:PATH");
    expect(!ParseModelArg("d=gpu:x", m, err), "an unknown engine is rejected");
    expect(!ParseModelArg("full=ort:x", m, err), "a reserved id is rejected");
    ArmArg arm;
    expect(ParseArmArg("n=build:fp32:-1.5", arm, err) && arm.kind == Kind::Build && arm.model == "fp32" && arm.z == -1.5f,
           "NAME=build:MODEL:ZTAU");
    expect(ParseArmArg("n=counted:fp32:-3.4e38", arm, err) && arm.kind == Kind::Counted && arm.z < -1e38f,
           "a counted arm takes the keep-everything threshold");
    expect(ParseArmArg("t=table:C:/t/x.bin", arm, err) && arm.kind == Kind::Table && arm.path == "C:/t/x.bin",
           "NAME=table:PATH keeps a drive-letter path");
    expect(ParseArmArg("p=probs:C:/p.bin:0.25", arm, err) && arm.kind == Kind::Probs && arm.path == "C:/p.bin" &&
               arm.z == 0.25f,
           "NAME=probs:PATH:TAU");
    expect(!ParseArmArg("p=probs:C:/p.bin:1.5", arm, err), "a probability tau above 1 is rejected");
    expect(!ParseArmArg("q=other:x:1", arm, err), "an unknown arm kind is rejected");

    // The key: the same vectors as tests/test_counted.py (counted_core.cube_cell / table_key).
    const double d1[3] = { 1.0, 0.0, 0.0 }, d2[3] = { -0.2, 0.9, 0.3 }, d3[3] = { 0.3, -0.5, -0.8 };
    const double d4[3] = { 0.5, 0.5, 0.1 }, d5[3] = { -1.0, -1.0, 1.0 };
    expect(nosp::x140::CubeCell(d1, 4) == 10 && nosp::x140::CubeCell(d2, 4) == 41 && nosp::x140::CubeCell(d3, 4) == 88 &&
               nosp::x140::CubeCell(d4, 4) == 14 && nosp::x140::CubeCell(d5, 4) == 19,
           "cube cells with 4 per side match the Python vectors");
    expect(nosp::x140::CubeCell(d1, 6) == 21 && nosp::x140::CubeCell(d2, 6) == 98 && nosp::x140::CubeCell(d3, 6) == 205 &&
               nosp::x140::CubeCell(d4, 6) == 33 && nosp::x140::CubeCell(d5, 6) == 41,
           "cube cells with 6 per side match the Python vectors");
    expect(nosp::x140::Band(0.5, 0.0, 3.0, 3) == 0 && nosp::x140::Band(2.999, 0.0, 3.0, 3) == 2 &&
               nosp::x140::Band(3.0, 0.0, 3.0, 3) == 2 && nosp::x140::Band(1.0, 0.0, 3.0, 3) == 1,
           "bands split [lo, hi], hi in the last band");
    expect(nosp::x140::Band(-0.01, 0.0, 3.0, 3) == -1 && nosp::x140::Band(3.01, 0.0, 3.0, 3) == -1 &&
               nosp::x140::Band(std::nan(""), 0.0, 3.0, 3) == -1,
           "outside [lo, hi] or NaN is a miss");
    expect(nosp::x140::TableKey(d2, 1.5, 4, 3, 0.0, 3.0) == 41 * 3 + 1 && nosp::x140::TableKey(d2, 4.0, 4, 3, 0.0, 3.0) == -1,
           "key = cell * bands + band, a miss is -1");

    // View inputs: unit direction and log distance.
    const double eye[3] = { 3.0, 4.0, 0.0 }, centre[3] = { 0.0, 0.0, 0.0 };
    double vf[4];
    expect(nosp::x140::ViewFeatures(eye, centre, 5.0, vf) && std::fabs(vf[0] - 0.6) < 1e-12 &&
               std::fabs(vf[1] - 0.8) < 1e-12 && vf[2] == 0.0 && std::fabs(vf[3]) < 1e-12,
           "view inputs: unit(eye - centre), log(r / radius)");
    expect(!nosp::x140::ViewFeatures(centre, centre, 5.0, vf), "an eye at the centre has no direction");
    const std::vector<double> uv = nosp::x140::TileUV(1024, 1024, 64);
    expect(uv.size() == 512 && uv[0] == 32.0 / 1024.0 && uv[1] == 32.0 / 1024.0 && uv[2] == 96.0 / 1024.0 &&
               uv[2 * 16 + 1] == 96.0 / 1024.0,
           "tile centres are row-major u, v");

    // The table parser and the bitmask cull: a table whose only confident entry keeps light 0 of every tile equals the
    // learned cull with a keep-light-0 probability row.
    const View view = nosp::x106::MakeView(Vec3{ 0.0f, 0.0f, -5.0f }, Vec3{ 0.0f, 0.0f, 0.0f }, 60.0f, 1.0f);
    std::vector<TileFrustum> frusta(256);
    nosp::x106::BuildFrusta(view, 1024, 1024, 64, frusta);
    std::vector<Light> lights(8, Light{ Vec3{ 0.0f, 0.0f, 0.0f }, 0.05f });
    lights[1] = Light{ Vec3{ 100.0f, 0.0f, 0.0f }, 0.1f };
    lights[3] = Light{ Vec3{ 0.5f, 0.5f, 0.0f }, 0.2f };
    const std::size_t pairs = 256 * lights.size();
    const int ps = 1, bands = 1;
    const std::size_t entries = 6;
    std::vector<std::uint8_t> status(entries, 2);
    status[0] = 0;
    std::vector<std::uint8_t> masks(entries * pairs / 8, 0);
    std::vector<float> keepRow(pairs, 0.0f);
    for (std::size_t t = 0; t < 256; ++t) {
        masks[t] = 0x09; // lights 0 and 3 of entry 0 (one byte per tile with 8 lights)
        keepRow[t * 8 + 0] = 1.0f;
        keepRow[t * 8 + 3] = 1.0f;
    }
    nosp::x140::KeepTable tb;
    const std::vector<std::uint8_t> bytes = TableBytes(ps, bands, 0.0, 1.0, 256, 8, status, masks);
    expect(nosp::x140::ParseTable(bytes, tb, err) && tb.entries == entries && tb.rowBytes == 256 && tb.status[0] == 0,
           "ParseTable reads a written table");
    std::vector<std::uint8_t> cut(bytes.begin(), bytes.end() - 1);
    nosp::x140::KeepTable bad;
    expect(!nosp::x140::ParseTable(cut, bad, err), "ParseTable rejects a short file");
    std::vector<std::uint32_t> outA(pairs), outB(pairs);
    std::uint64_t testsA = 0, testsB = 0;
    const std::size_t keptA = nosp::x140::CullBits(frusta, view.eye, lights, tb.Row(0), outA, testsA);
    const std::size_t keptB = nosp::x106::CullLearned(frusta, view.eye, lights, keepRow, 0.5f, outB, testsB);
    expect(keptA == keptB && testsA == testsB && testsA == 512 && std::equal(outA.begin(), outA.begin() + keptA, outB.begin()),
           "CullBits equals the learned cull over the same keep set");

    // The counted table path: entry 0 is confident (face 0 = +x), any other face is empty and takes the exact build.
    ViewState s;
    std::vector<Light> cur = lights;
    s.frusta = frusta;
    s.lights = cur;
    s.eyeF = view.eye;
    s.eye[2] = -5.0;
    s.ball[0] = -2.0;
    s.ball[2] = -5.0; // eye - ball = (+2, 0, 0): face 0, log(2 / 2) = 0 inside [0, 1]
    Path path = Path::Exact;
    int key = -2;
    std::uint64_t tests = 0;
    PhaseNs ph;
    const std::size_t kt = CountedTable(tb, 2.0, s, outA, tests, path, key, &ph);
    expect(path == Path::Table && key == 0 && kt == keptA && ph.total >= ph.traverse, "a confident entry is served");
    s.ball[0] = 2.0; // eye - ball = (-2, 0, 0): face 1, empty
    tests = 0;
    std::uint64_t exactTests = 0;
    const std::size_t ke = CountedTable(tb, 2.0, s, outA, tests, path, key, nullptr);
    const std::size_t kx = nosp::x106::CullBaseline(frusta, view.eye, lights, outB, exactTests);
    expect(path == Path::Exact && ke == kx && tests == exactTests, "an empty entry takes the exact build");
    s.ball[0] = -20.0; // log(20 / 2) is outside [0, 1]: a miss
    (void)CountedTable(tb, 2.0, s, outA, tests, path, key, nullptr);
    expect(path == Path::Exact && key == -1, "a miss takes the exact build");

    // The native MLP: the folded first layer and the AVX2 path equal the plain forward of the full 7-input rows.
    std::vector<nosp::x140::DenseLayer> layers(3);
    const std::size_t dims[4] = { 7, 12, 8, 16 }; // 12 tests the padding to 8
    for (std::size_t k = 0; k < 3; ++k) {
        layers[k].in = dims[k];
        layers[k].out = dims[k + 1];
        layers[k].w.resize(dims[k] * dims[k + 1]);
        layers[k].b.resize(dims[k + 1]);
        for (std::size_t i = 0; i < layers[k].w.size(); ++i) layers[k].w[i] = 0.3f * std::sin(0.7f * static_cast<float>(i + 13 * k));
        for (std::size_t i = 0; i < layers[k].b.size(); ++i) layers[k].b[i] = 0.1f * std::cos(1.3f * static_cast<float>(i + k));
    }
    const std::vector<double> uv4 = nosp::x140::TileUV(128, 128, 64); // 4 tiles
    const double vv[4] = { 0.36, -0.48, 0.8, 1.25 };
    std::vector<float> rowsIn(4 * 7);
    nosp::x140::FillFeatures(vv, uv4, rowsIn);
    for (const bool simd : { false, true }) {
        nosp::x140::Mlp mlp(layers, uv4, simd);
        mlp.SetView(vv);
        mlp.Run();
        double worst = 0.0;
        for (std::size_t t = 0; t < 4; ++t) {
            std::vector<float> ref(16);
            nosp::x140::ReferenceForward(layers, std::span<const float>(rowsIn.data() + t * 7, 7), ref);
            for (std::size_t j = 0; j < 16; ++j) worst = std::max(worst, std::fabs(static_cast<double>(mlp.Logits()[t * 16 + j] - ref[j])));
        }
        expect(worst < 1e-4, simd ? "the AVX2 MLP equals the plain forward" : "the scalar MLP equals the plain forward");
    }
    // The MLP file parser: a one-layer file of 7 -> 8 reads back.
    {
        std::vector<std::uint8_t> f = { 'X', '1', '4', 'M' };
        const std::int32_t version = 1, count = 1, out = 8, in = 7;
        for (const std::int32_t x : { version, count, out, in }) {
            const auto* c = reinterpret_cast<const std::uint8_t*>(&x);
            f.insert(f.end(), c, c + 4);
        }
        const std::vector<float> wb(8 * 7 + 8, 0.5f);
        const auto* c = reinterpret_cast<const std::uint8_t*>(wb.data());
        f.insert(f.end(), c, c + wb.size() * sizeof(float));
        std::vector<nosp::x140::DenseLayer> parsed;
        expect(nosp::x140::ParseMlp(f, parsed, err) && parsed.size() == 1 && parsed[0].out == 8 && parsed[0].b[7] == 0.5f,
               "ParseMlp reads a written file");
        f.push_back(0);
        expect(!nosp::x140::ParseMlp(f, parsed, err), "ParseMlp rejects trailing bytes");
    }

    // The counted network path's range rule: in range the network runs; outside it the exact build runs.
    {
        // A one-layer 7 -> 8 net with zero weights (8 outputs = 8 lights): every logit is 0, and z = -3.4e38 keeps every
        // pair, so the network path's list is the exact list.
        Engine e;
        e.id = "m";
        std::vector<nosp::x140::DenseLayer> one(1);
        one[0].in = 7;
        one[0].out = 8;
        one[0].w.assign(56, 0.0f);
        one[0].b.assign(8, 0.0f);
        e.mlp = std::make_unique<nosp::x140::Mlp>(one, nosp::x140::TileUV(1024, 1024, 64), true);
        s.ball[0] = -2.0; // log(2 / 2) = 0
        RangeRule rr{ true, -0.5, 0.5 };
        tests = 0;
        PhaseNs p2;
        const std::size_t kin = CountedNet(e, -3.4e38f, rr, 2.0, s, outA, tests, path, &p2);
        expect(path == Path::Model && kin == kx && tests == exactTests && p2.total >= p2.infer,
               "in range, the network path runs (keep-everything threshold: the exact list)");
        rr.lo = 0.5;
        rr.hi = 1.0;
        tests = 0;
        const std::size_t kout = CountedNet(e, -3.4e38f, rr, 2.0, s, outA, tests, path, nullptr);
        expect(path == Path::Exact && kout == kx, "out of range, the exact build runs");
    }

    // Stats per call, and the order rule.
    double median = 0.0, minimum = 0.0;
    Stats(std::vector<std::uint64_t>{ 300, 100, 200 }, 100, median, minimum);
    expect(median == 2.0 && minimum == 1.0, "Stats divides by the calls per sample");
    std::mt19937 rng(20261113u);
    for (const std::vector<int>& ks : { std::vector<int>{ 0, 1 }, std::vector<int>{ 0, 1, 2, 3, 4 } }) {
        int previous = kNoUnit;
        bool apart = true;
        for (int r = 0; r < 5000; ++r) {
            const std::vector<std::size_t> order = DrawOrder(rng, ks, previous);
            for (const std::size_t k : order) {
                if (ks[k] == previous) apart = false;
                previous = ks[k];
            }
        }
        expect(apart, "no unit is timed twice in a row, across rounds too");
    }

    std::fprintf(stderr, "%s simd: %s\n", kTag, nosp::x140::CpuHasAvx2Fma() ? "avx2+fma" : "scalar");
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
        std::vector<std::array<double, 3>> offsets;
        if (!ReadInputs(args, lights, cams, offsets, err)) {
            std::fprintf(stderr, "%s %s\n", kTag, err.c_str());
            return 2;
        }
        std::vector<ModelArg> models;
        for (const std::string& text : args.modelSpecs) {
            ModelArg m;
            if (!ParseModelArg(text, m, err)) {
                std::fprintf(stderr, "%s %s\n", kTag, err.c_str());
                return 2;
            }
            for (const ModelArg& other : models) {
                if (other.id == m.id) {
                    std::fprintf(stderr, "%s duplicate model id %s\n", kTag, m.id.c_str());
                    return 2;
                }
            }
            models.push_back(std::move(m));
        }
        if (args.mode == "threads") return RunThreads(args, lights.size(), cams, offsets, models);
        std::vector<ArmArg> arms;
        std::set<std::string> names;
        for (const std::string& text : args.armSpecs) {
            ArmArg spec;
            if (!ParseArmArg(text, spec, err)) {
                std::fprintf(stderr, "%s %s\n", kTag, err.c_str());
                return 2;
            }
            if (!names.insert(spec.name).second) {
                std::fprintf(stderr, "%s duplicate arm name %s\n", kTag, spec.name.c_str());
                return 2;
            }
            arms.push_back(std::move(spec));
        }
        return RunTime(args, lights, cams, offsets, models, arms);
    } catch (const std::exception& e) {
        std::fprintf(stderr, "%s %s\n", kTag, e.what());
        return 2;
    }
}
