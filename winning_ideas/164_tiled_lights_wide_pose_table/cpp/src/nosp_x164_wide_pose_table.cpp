// Idea 164 (idea 148 with a wide pose table): the CPU timing tool.
// Plan: .ignore/implementation/plan_tiled_lights_wide_pose_table.md. Standalone target, build-variants/x164.
//
//   --self-check   no window, no GL, no file: the binned build against the brute-force build on random lights (AVX2 and
//                  scalar), the list formats, the pose key round trip, a filled table that must miss no pair on random poses
//                  of its cells, POLE cells included (views straight above and below the ball, and near them), the table
//                  file round trip, the draw order rule.
//   --mode fill    part B's table for one light set: every cell of the pose key, conservative lists (see x164_table.hpp).
//   --mode time    per held-out view, in interleaved rounds (idea 80's order rule): the units
//                    brute      idea 106's per-tile test of every light, then the lists (optional, --skip-brute)
//                    binned     the boundary planes of the view, then the binned build (the gate's baseline)
//                    binned_b   the same again (the A/A control)
//                    oracle     the finished lists copied out (the lower bound: only writing the answer)
//                    plain      no tiling: every tile's loop over ALL lights; no build, no lookup, no hand-off upload
//                               (the lists are fixed and prepared once, untimed; the tiled counterpart of the whole mesh)
//                    table_NAME the pose key, then that table's cell lists; on a miss the binned build (--table NAME=FILE,
//                               repeatable: the method is the table named wide, the others are reported)
//                  Every unit then runs the per-tile light loop (ShadeTiles: for each tile, the sum of a per-light weight
//                  over its list; the same code, the same weights, in every arm) and ends with the hand-off: the tile grid
//                  and the index list go to two GL buffers (glBufferSubData through rlgl) unless --upload none. A profile
//                  pass splits each unit into lookup, build (shading included), upload, and times single calls with the
//                  table cell evicted from the cache first (cold). The binned list is compared with the brute-force list on
//                  every view (any difference is an error).
//
// Compiled by path, never copied: idea 106's x106_tiles (tile frusta, CullBaseline, list hash), idea 97's GlString,
// src/tools/PowerStatusWin.cpp. Linked in place: raylib (hidden window, renderer string, hand-off buffers through rlgl).
// Exit codes: 0 ok, 1 write failure or a failed check, 2 usage or input error, 3 not on AC power, 5 the table is too large.

#include "x164_table.hpp"

#include "x106_tiles.hpp"
#include "x97_gl_timer.hpp" // GlString only

#include "PowerStatus.hpp"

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
#include <cstring>
#include <exception>
#include <fstream>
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

// Hybrid-graphics hints, as idea 146's tool: the NVIDIA and AMD drivers read these when the exe starts, so the
// OpenGL context is the discrete GPU (the RTX 3080) and not the integrated one.
#if defined(NOSP_X164_DISCRETE_EXPORTS) && NOSP_X164_DISCRETE_EXPORTS && defined(_WIN32)
extern "C" {
__declspec(dllexport) unsigned long NvOptimusEnablement = 1;
__declspec(dllexport) int AmdPowerXpressRequestHighPerformance = 1;
}
#endif

namespace {

constexpr const char* kTag = "[nosp_x164_wide_pose_table]";
constexpr int kNoUnit = -1;
constexpr int kMaxOrderDraws = 100000;

using nosp::x106::Light;
using nosp::x106::TileFrustum;
using nosp::x106::Vec3;
using nosp::x106::View;
using nosp::x164::Lists;
using nosp::x164::Planes;
using nosp::x164::PoseSpec;
using nosp::x164::PoseTable;
using nosp::x164::Scratch;
using Clock = std::chrono::steady_clock;

std::uint64_t Ns(Clock::time_point a, Clock::time_point b) noexcept {
    return static_cast<std::uint64_t>(std::chrono::duration_cast<std::chrono::nanoseconds>(b - a).count());
}

// ---- arguments ---------------------------------------------------------------------------------------------------------

struct Args {
    bool selfCheck = false;
    std::string mode;
    std::string lightsPath, camerasPath, offsetsPath, outPath;
    std::vector<std::pair<std::string, std::string>> tables; ///< (NAME, file)
    double centre[3] = { 0.0, 0.0, 0.0 };
    bool hasCentre = false;
    double radius = 0.0;
    std::uint32_t width = 1024, height = 1024, tile = 64;
    std::uint32_t warmup = 5, repeats = 20, inner = 64, profileReps = 8, orderSeed = 1;
    bool uploadGl = true, allowBattery = false, skipBrute = false, noSimd = false;
    bool hasRange = false;
    double rangeLo = 0.0, rangeHi = 0.0;
    // fill
    double fovy = 0.0, lo = 0.0, hi = 0.0, amax = 0.0, marginScale = 1.1, absEps = 1e-3, capY = 1.0;
    std::uint32_t perSide = 0, bands = 0, angleCells = 0, samples = 3, maxMb = 0;
};

struct CameraRow {
    double eye[3] = { 0.0, 0.0, 0.0 };
    double target[3] = { 0.0, 0.0, 0.0 };
    float fovy = 45.0f;
};

void Usage() {
    std::fprintf(stderr,
                 "usage: nosp_x164_wide_pose_table --self-check\n"
                 "       nosp_x164_wide_pose_table --mode fill --lights CSV --centre X,Y,Z --region-radius R --fovy DEG\n"
                 "              --per-side N --bands N --angle-cells N --lo LOGR --hi LOGR --amax A --out TABLE\n"
                 "              [--samples 3] [--margin-scale 1.1] [--abs-eps 0.001] [--cap-y 1] [--max-mb 0]\n"
                 "              [--width W] [--height H] [--tile T] [--no-simd]\n"
                 "       nosp_x164_wide_pose_table --mode time --lights CSV --cameras CSV --offsets CSV --centre X,Y,Z\n"
                 "              --region-radius R --out PREFIX --warmup W --repeats R --inner N --profile-reps P\n"
                 "              --order-seed S [--upload gl|none] [--table NAME=TABLE]... [--range LO:HI]\n"
                 "              [--skip-brute] [--allow-battery] [--no-simd] [--width W] [--height H] [--tile T]\n"
                 "exit codes: 0 ok, 1 write failure or failed check, 2 usage or input error, 3 not on AC power, 5 table too large\n");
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
    return !name.empty() && std::all_of(name.begin(), name.end(), [](char c) {
        return (c >= 'a' && c <= 'z') || (c >= 'A' && c <= 'Z') || (c >= '0' && c <= '9') || c == '_';
    });
}

bool SetArg(const std::string& flag, const std::string& v, Args& a) {
    if (flag == "--lights") { a.lightsPath = v; return true; }
    if (flag == "--cameras") { a.camerasPath = v; return true; }
    if (flag == "--offsets") { a.offsetsPath = v; return true; }
    if (flag == "--out") { a.outPath = v; return true; }
    if (flag == "--table") {
        const std::size_t eq = v.find('=');
        if (eq == std::string::npos || !NameIsValid(v.substr(0, eq)) || eq + 1 >= v.size()) return Bad(flag, "NAME=TABLE");
        a.tables.emplace_back(v.substr(0, eq), v.substr(eq + 1));
        return true;
    }
    if (flag == "--mode") {
        if (v != "time" && v != "fill") return Bad(flag, "time or fill");
        a.mode = v;
        return true;
    }
    if (flag == "--upload") {
        if (v != "gl" && v != "none") return Bad(flag, "gl or none");
        a.uploadGl = v == "gl";
        return true;
    }
    if (flag == "--centre") {
        const std::vector<std::string> p = Split(v, ',');
        if (p.size() != 3 || !ParseDouble(p[0], a.centre[0]) || !ParseDouble(p[1], a.centre[1]) ||
            !ParseDouble(p[2], a.centre[2])) {
            return Bad(flag, "X,Y,Z");
        }
        a.hasCentre = true;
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
    const auto real = [&](double& out, bool positive) {
        if (!ParseDouble(v, out) || (positive && !(out > 0.0))) return Bad(flag, positive ? "a positive number" : "a number");
        return true;
    };
    if (flag == "--region-radius") return real(a.radius, true);
    if (flag == "--fovy") return real(a.fovy, true);
    if (flag == "--lo") return real(a.lo, false);
    if (flag == "--hi") return real(a.hi, false);
    if (flag == "--amax") return real(a.amax, true);
    if (flag == "--margin-scale") return real(a.marginScale, true);
    if (flag == "--abs-eps") return real(a.absEps, false);
    if (flag == "--cap-y") return real(a.capY, false);
    std::uint32_t u = 0;
    if (!ParseU32(v, u)) return Bad(flag, "a non-negative integer");
    if (flag == "--warmup") { a.warmup = u; return true; }
    if (flag == "--order-seed") { a.orderSeed = u; return true; }
    if (flag == "--max-mb") { a.maxMb = u; return true; }
    if (u == 0) return Bad(flag, "an integer > 0");
    if (flag == "--repeats") a.repeats = u;
    else if (flag == "--inner") a.inner = u;
    else if (flag == "--profile-reps") a.profileReps = u;
    else if (flag == "--width") a.width = u;
    else if (flag == "--height") a.height = u;
    else if (flag == "--tile") a.tile = u;
    else if (flag == "--per-side") a.perSide = u;
    else if (flag == "--bands") a.bands = u;
    else if (flag == "--angle-cells") a.angleCells = u;
    else if (flag == "--samples") a.samples = u;
    else {
        std::fprintf(stderr, "%s unknown flag %s\n", kTag, flag.c_str());
        return false;
    }
    return true;
}

bool ParseArgs(int argc, char** argv, Args& a) {
    for (int i = 1; i < argc; ++i) {
        const std::string flag = argv[i];
        if (flag == "--self-check") { a.selfCheck = true; continue; }
        if (flag == "--allow-battery") { a.allowBattery = true; continue; }
        if (flag == "--skip-brute") { a.skipBrute = true; continue; }
        if (flag == "--no-simd") { a.noSimd = true; continue; }
        if (i + 1 >= argc) {
            std::fprintf(stderr, "%s %s needs a value\n", kTag, flag.c_str());
            return false;
        }
        if (!SetArg(flag, argv[++i], a)) return false;
    }
    return true;
}

bool ValidateArgs(const Args& a) {
    if (a.selfCheck) return true;
    const auto need = [](bool ok, const char* what) {
        if (!ok) std::fprintf(stderr, "%s missing or bad %s\n", kTag, what);
        return ok;
    };
    bool ok = need(!a.mode.empty(), "--mode") && need(!a.lightsPath.empty(), "--lights") && need(a.hasCentre, "--centre") &&
              need(a.radius > 0.0, "--region-radius") && need(!a.outPath.empty(), "--out") &&
              need(a.tile > 0 && a.width % a.tile == 0 && a.height % a.tile == 0, "--width/--height/--tile (whole tiles)");
    if (!ok) return false;
    if (a.mode == "fill") {
        return need(a.fovy > 0.0 && a.fovy < 180.0, "--fovy") && need(a.perSide > 0, "--per-side") &&
               need(a.bands > 0, "--bands") && need(a.angleCells > 0, "--angle-cells") && need(a.hi > a.lo, "--lo/--hi") &&
               need(a.amax > 0.0, "--amax") && need(a.samples >= 2 && a.samples <= 5, "--samples (2..5)");
    }
    return need(!a.camerasPath.empty(), "--cameras") && need(!a.offsetsPath.empty(), "--offsets");
}

// ---- inputs (idea 106's files, as idea 140's tool reads them) --------------------------------------------------------------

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

bool ReadLights(const Args& a, std::vector<std::array<double, 4>>& lights, std::string& err) {
    std::vector<std::vector<double>> rows;
    if (!ReadRows(a.lightsPath, "x,y,z,radius", 4, rows, err)) return false;
    for (const auto& r : rows) {
        if (!(r[3] > 0.0)) {
            err = "a light radius must be positive in " + a.lightsPath;
            return false;
        }
        lights.push_back({ r[0], r[1], r[2], r[3] });
    }
    if (lights.size() > 65535) {
        err = "more than 65535 lights (the index list is uint16)";
        return false;
    }
    return true;
}

bool ReadViews(const Args& a, std::vector<CameraRow>& cams, std::vector<std::array<double, 3>>& offsets, std::string& err) {
    std::vector<std::vector<double>> rows;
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

Vec3 ToVec(const double d[3]) { return Vec3{ static_cast<float>(d[0]), static_cast<float>(d[1]), static_cast<float>(d[2]) }; }

// ---- order (idea 80's rule, as idea 106's and idea 140's tools) -----------------------------------------------------------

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

/// The draw order with the A/A pair (the control arms pa and pb) as one block: the two members sit side by side, and
/// their order alternates from round to round (pa first when paFirst). Each control arm then follows the other half
/// of the rounds, so a cache carry-over from one to the other cancels. The other units are shuffled around the block,
/// with DrawOrder's rule across rounds (no unit twice in a row, `previous` included).
std::vector<std::size_t> PairedDrawOrder(std::mt19937& rng, std::span<const int> keys, int previous, std::size_t pa,
                                         std::size_t pb, bool paFirst) {
    const std::size_t n = keys.size();
    const std::size_t block = n;  // the sentinel for the block in the unit list
    std::vector<std::size_t> units;
    for (int attempt = 0; attempt < kMaxOrderDraws; ++attempt) {
        units.clear();
        for (std::size_t e = 0; e < n; ++e) {
            if (e != pa && e != pb) units.push_back(e);
        }
        units.push_back(block);
        std::shuffle(units.begin(), units.end(), rng);
        std::vector<std::size_t> order;
        order.reserve(n);
        for (const std::size_t u : units) {
            if (u != block) {
                order.push_back(u);
            } else {
                order.push_back(paFirst ? pa : pb);
                order.push_back(paFirst ? pb : pa);
            }
        }
        bool ok = keys[order[0]] != previous;
        for (std::size_t k = 1; ok && k < n; ++k) ok = keys[order[k]] != keys[order[k - 1]];
        if (ok) return order;
    }
    throw std::runtime_error("no paired draw order keeps the draws of one unit apart");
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
        InitWindow(width, height, "nosp_x164_wide_pose_table");
    }
    ~RaylibWindow() {
        if (IsWindowReady()) CloseWindow();
    }
    RaylibWindow(const RaylibWindow&) = delete;
    RaylibWindow& operator=(const RaylibWindow&) = delete;
};

// ---- list comparisons (untimed) --------------------------------------------------------------------------------------------

/// Pairs of \p a that are not in \p b; both are increasing pair lists.
std::size_t CountMissing(std::span<const std::uint32_t> a, std::span<const std::uint32_t> b) noexcept {
    std::size_t missing = 0, j = 0;
    for (const std::uint32_t p : a) {
        while (j < b.size() && b[j] < p) ++j;
        if (j == b.size() || b[j] != p) ++missing;
    }
    return missing;
}

bool GridIsConsistent(const Lists& lists, std::size_t lights) noexcept {
    std::uint32_t at = 0;
    for (std::size_t t = 0; t < lists.Tiles(); ++t) {
        if (lists.grid[2 * t] != at) return false;
        const std::uint32_t n = lists.grid[2 * t + 1];
        for (std::uint32_t k = 0; k < n; ++k) {
            if (lists.idx[at + k] >= lights || (k > 0 && lists.idx[at + k] <= lists.idx[at + k - 1])) return false;
        }
        at += n;
    }
    return at == lists.count;
}

// ---- the fill mode ---------------------------------------------------------------------------------------------------------

int RunFill(const Args& a, const std::vector<std::array<double, 4>>& rows) {
    std::vector<Light> rel;
    for (const auto& r : rows) {
        rel.push_back(Light{ Vec3{ static_cast<float>(r[0] - a.centre[0]), static_cast<float>(r[1] - a.centre[1]),
                                   static_cast<float>(r[2] - a.centre[2]) },
                             static_cast<float>(r[3]) });
    }
    PoseSpec spec;
    spec.perSide = static_cast<int>(a.perSide);
    spec.bands = static_cast<int>(a.bands);
    spec.angleCells = static_cast<int>(a.angleCells);
    spec.lo = a.lo;
    spec.hi = a.hi;
    spec.amax = a.amax;
    spec.fovy = a.fovy;
    spec.radius = a.radius;
    if (!spec.Valid() || spec.Cells() > static_cast<std::size_t>(std::numeric_limits<int>::max())) {
        std::fprintf(stderr, "%s the table settings are not valid (or ask for more than 2^31 cells)\n", kTag);
        return 2;
    }
    nosp::x164::FillOptions o;
    o.samples = static_cast<int>(a.samples);
    o.marginScale = a.marginScale;
    o.absEps = a.absEps;
    o.capY = a.capY;
    o.maxBytes = static_cast<std::uint64_t>(a.maxMb) * 1024ull * 1024ull;
    o.width = a.width;
    o.height = a.height;
    o.tile = a.tile;
    PoseTable table;
    nosp::x164::FillStats st;
    const bool simd = !a.noSimd && nosp::x164::CpuHasAvx2();
    const Clock::time_point t0 = Clock::now();
    const bool ok = nosp::x164::FillTable(spec, rel, o, table, st, simd);
    const double seconds = std::chrono::duration<double>(Clock::now() - t0).count();
    std::vector<std::uint8_t> bytes;
    if (ok) bytes = nosp::x164::SerialiseTable(table);
    char buf[1024];
    std::snprintf(buf, sizeof buf,
                  "cells=%zu\nfilled=%zu\nskipped_cap=%zu\nskipped_degenerate=%zu\npairs=%llu\nbytes=%zu\ndelta_max=%.9g\n"
                  "delta_mean=%.9g\nseconds=%.3f\ntoo_large=%d\ntiles=%zu\nlights=%zu\nsimd=%d\n",
                  st.cells, st.filled, st.skippedCap, st.skippedDegenerate, static_cast<unsigned long long>(st.pairs), bytes.size(),
                  st.deltaMax,
                  st.filled > 0 ? st.deltaSum / (static_cast<double>(st.filled) * static_cast<double>(rel.size())) : 0.0,
                  seconds, st.tooLarge ? 1 : 0, table.tiles, table.lights, simd ? 1 : 0);
    if (!WriteText(a.outPath + ".stats", buf)) return 1;
    if (!ok) {
        std::fprintf(stderr, "%s the table passes --max-mb %u after %zu of %zu cells; nothing written\n", kTag, a.maxMb,
                     st.filled + st.skippedCap + st.skippedDegenerate, st.cells);
        return 5;
    }
    if (!WriteBytes(a.outPath, bytes.data(), bytes.size())) return 1;
    std::fprintf(stderr, "%s fill done: %zu cells, %zu filled, %.1f MB, %.1f s\n", kTag, st.cells, st.filled,
                 static_cast<double>(bytes.size()) / 1048576.0, seconds);
    return 0;
}

// ---- the time mode ---------------------------------------------------------------------------------------------------------

enum class Kind { Brute, Binned, Oracle, Plain, Table };
enum class Path { Brute, Binned, Oracle, Plain, Table };

const char* PathName(Path p) {
    switch (p) {
    case Path::Brute: return "brute";
    case Path::Binned: return "binned";
    case Path::Oracle: return "oracle";
    case Path::Plain: return "plain";
    case Path::Table: return "table";
    }
    return "binned";
}

struct Unit {
    Kind kind = Kind::Binned;
    std::string name;
    std::size_t table = 0;
};

struct PhaseNs {
    std::uint64_t lookup = 0, build = 0, upload = 0, total = 0;
};

struct OutRow {
    std::size_t view = 0;
    std::string arm;
    std::size_t kept = 0, lit = 0, missed = 0, extra = 0, bytes = 0;
    std::uint64_t hash = 0;
    Path path = Path::Binned;
    int key = -1;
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

int RunTime(const Args& a, const std::vector<std::array<double, 4>>& lightRows, const std::vector<CameraRow>& cams,
            const std::vector<std::array<double, 3>>& offsets) {
    const std::size_t across = a.width / a.tile, down = a.height / a.tile, tiles = across * down;
    const std::size_t L = lightRows.size();
    const std::size_t pairs = tiles * L;
    const std::size_t views = cams.size();
    const float aspect = static_cast<float>(a.width) / static_cast<float>(a.height);
    const bool simd = !a.noSimd && nosp::x164::CpuHasAvx2();

    struct NamedTable {
        std::string name;
        PoseTable table;
    };
    std::vector<NamedTable> tables(a.tables.size());
    for (std::size_t k = 0; k < a.tables.size(); ++k) {
        tables[k].name = a.tables[k].first;
        std::string err;
        if (!nosp::x164::ReadTable(a.tables[k].second, tables[k].table, err)) {
            std::fprintf(stderr, "%s %s\n", kTag, err.c_str());
            return 2;
        }
        const PoseTable& tb = tables[k].table;
        if (tb.tiles != tiles || tb.lights != L || std::fabs(tb.spec.radius - a.radius) > 1e-9 * a.radius) {
            std::fprintf(stderr, "%s table %s is for %zu tiles x %zu lights and region radius %.9g\n", kTag,
                         a.tables[k].second.c_str(), tb.tiles, tb.lights, tb.spec.radius);
            return 2;
        }
    }

    std::vector<Unit> units;
    if (!a.skipBrute) units.push_back(Unit{ Kind::Brute, "brute" });
    units.push_back(Unit{ Kind::Binned, "binned" });
    units.push_back(Unit{ Kind::Binned, "binned_b" });
    units.push_back(Unit{ Kind::Oracle, "oracle" });
    units.push_back(Unit{ Kind::Plain, "plain" });
    for (std::size_t k = 0; k < tables.size(); ++k) units.push_back(Unit{ Kind::Table, "table_" + tables[k].name, k });
    std::vector<int> keys(units.size());
    std::iota(keys.begin(), keys.end(), 0);
    std::size_t controlA = 0, controlB = 0;  // the A/A pair: binned and binned_b
    for (std::size_t u = 0; u < units.size(); ++u) {
        if (units[u].name == "binned") controlA = u;
        if (units[u].name == "binned_b") controlB = u;
    }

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
    unsigned int gridBuffer = 0, indexBuffer = 0;
    if (a.uploadGl) {
        gridBuffer = rlLoadVertexBuffer(nullptr, static_cast<int>(tiles * 2 * sizeof(std::uint32_t)), true);
        indexBuffer = rlLoadVertexBuffer(nullptr, static_cast<int>(pairs * sizeof(std::uint16_t)), true);
        if (gridBuffer == 0 || indexBuffer == 0) {
            std::fprintf(stderr, "%s cannot create the hand-off buffers\n", kTag);
            return 2;
        }
    }

    // The plain arm's lists: every tile holds every light. Built once, untimed; the plain arm uses them with no build,
    // no lookup and no hand-off upload (the whole-scene loop, the tiled counterpart of drawing the whole mesh).
    Lists full;
    full.Resize(tiles, L);
    for (std::size_t t = 0; t < tiles; ++t) {
        full.grid[2 * t] = static_cast<std::uint32_t>(t * L);
        full.grid[2 * t + 1] = static_cast<std::uint32_t>(L);
        for (std::size_t l = 0; l < L; ++l) full.idx[t * L + l] = static_cast<std::uint16_t>(l);
    }
    full.count = tiles * L;

    std::vector<Light> base(L), cur(L);
    for (std::size_t l = 0; l < L; ++l) {
        base[l] = Light{ Vec3{ static_cast<float>(lightRows[l][0]), static_cast<float>(lightRows[l][1]),
                               static_cast<float>(lightRows[l][2]) },
                         static_cast<float>(lightRows[l][3]) };
    }
    Planes planesRef, planesWork;
    std::vector<TileFrustum> frusta(tiles), frusta106(tiles);
    Scratch scratch;
    scratch.Prepare(L, across, down);
    Lists exact, out;
    exact.Resize(tiles, L);
    out.Resize(tiles, L);
    std::vector<std::uint32_t> pairList(pairs), pairs106(pairs), exactPairs, unitPairs;
    std::vector<OutRow> rows;
    std::vector<float> att(L), tileAcc(tiles);
    volatile float shadeSink = 0.0f;
    rows.reserve(views * units.size());
    std::string phaseCsv = "view,arm,path,reps,lookup_ns,build_ns,upload_ns,total_ns,single_ns,cold_ns\n";

    std::mt19937 orderRng(a.orderSeed);
    std::uint64_t adjacent = 0, diff106 = 0, tests = 0;
    volatile std::uint64_t sink = 0;
    int previous = kNoUnit;
    const Clock::time_point clock0 = Clock::now();
    char buf[640];

    for (std::size_t v = 0; v < views; ++v) {
        const CameraRow& c = cams[v];
        for (std::size_t l = 0; l < L; ++l) {
            cur[l] = base[l];
            cur[l].centre.x += static_cast<float>(offsets[v][0]);
            cur[l].centre.y += static_cast<float>(offsets[v][1]);
            cur[l].centre.z += static_cast<float>(offsets[v][2]);
        }
        const double ball[3] = { a.centre[0] + offsets[v][0], a.centre[1] + offsets[v][1], a.centre[2] + offsets[v][2] };
        const Vec3 eye = ToVec(c.eye);
        const View view = nosp::x106::MakeView(eye, ToVec(c.target), c.fovy, aspect);
        const std::span<const Light> lights(cur);
        // The per-light weight of the shading stand-in: computed once per view, untimed, the same for every arm.
        for (std::size_t l = 0; l < L; ++l) {
            const float dx = cur[l].centre.x - eye.x, dy = cur[l].centre.y - eye.y, dz = cur[l].centre.z - eye.z;
            att[l] = cur[l].radius / (1.0f + dx * dx + dy * dy + dz * dz);
        }

        // Untimed: the exact lists (binned), the brute-force list of the same planes (must be the same pairs), and idea
        // 106's own frusta (their normals differ in the last bit; the differing pairs are counted, reported).
        nosp::x164::BuildPlanes(view, a.width, a.height, a.tile, planesRef);
        nosp::x164::MaterialiseFrusta(planesRef, frusta);
        nosp::x164::BinnedLists(planesRef, eye, lights, scratch, exact, simd);
        nosp::x164::ListsToPairs(exact, L, exactPairs);
        const std::size_t bruteKept = nosp::x106::CullBaseline(frusta, eye, lights, pairList, tests);
        if (bruteKept != exactPairs.size() || !std::equal(exactPairs.begin(), exactPairs.end(), pairList.begin())) {
            std::fprintf(stderr, "%s view %zu: the binned list (%zu pairs) differs from the brute-force list (%zu pairs)\n",
                         kTag, v, exactPairs.size(), bruteKept);
            return 1;
        }
        nosp::x106::BuildFrusta(view, a.width, a.height, a.tile, frusta106);
        const std::size_t kept106 = nosp::x106::CullBaseline(frusta106, eye, lights, pairs106, tests);
        const std::span<const std::uint32_t> list106(pairs106.data(), kept106);
        diff106 += CountMissing(exactPairs, list106) + CountMissing(list106, exactPairs);

        // One call of unit u (the gated body): the lists into `out` (the plain arm: `full`, no build), then the hand-off.
        // `last` is the list the call left in place (for the untimed counts).
        const Lists* last = &out;
        const auto call = [&](const Unit& u, Path& path, int& key, PhaseNs* ph) -> std::size_t {
            const Clock::time_point t0 = ph ? Clock::now() : Clock::time_point{};
            Clock::time_point t1 = t0;
            std::size_t kept = 0;
            last = &out;
            switch (u.kind) {
            case Kind::Brute: {
                std::uint64_t n = 0;
                const std::size_t k = nosp::x106::CullBaseline(frusta, eye, lights, pairList, n);
                kept = nosp::x164::PairsToLists(std::span<const std::uint32_t>(pairList.data(), k), L, out);
                path = Path::Brute;
                break;
            }
            case Kind::Binned:
                nosp::x164::BuildPlanes(view, a.width, a.height, a.tile, planesWork);
                kept = nosp::x164::BinnedLists(planesWork, eye, lights, scratch, out, simd);
                path = Path::Binned;
                break;
            case Kind::Oracle:
                kept = nosp::x164::CopyLists(exact, out);
                path = Path::Oracle;
                break;
            case Kind::Plain:
                last = &full;
                kept = full.count;
                path = Path::Plain;
                break;
            case Kind::Table: {
                const PoseTable& table = tables[u.table].table;
                key = nosp::x164::PoseKey(table.spec, c.eye, c.target, ball, static_cast<double>(c.fovy));
                const bool hit = key >= 0 && table.Filled(static_cast<std::size_t>(key));
                if (ph) t1 = Clock::now();
                if (hit) {
                    kept = nosp::x164::TableLists(table, static_cast<std::size_t>(key), out);
                    path = Path::Table;
                } else {
                    nosp::x164::BuildPlanes(view, a.width, a.height, a.tile, planesWork);
                    kept = nosp::x164::BinnedLists(planesWork, eye, lights, scratch, out, simd);
                    path = Path::Binned;
                }
                break;
            }
            }
            // The per-tile light loop (the same code in every arm): what a longer list costs downstream.
            shadeSink = nosp::x164::ShadeTiles(*last, att.data(), tileAcc.data());
            const Clock::time_point t2 = ph ? Clock::now() : Clock::time_point{};
            if (a.uploadGl && u.kind != Kind::Plain) {
                rlUpdateVertexBuffer(gridBuffer, out.grid.data(), static_cast<int>(tiles * 2 * sizeof(std::uint32_t)), 0);
                rlUpdateVertexBuffer(indexBuffer, out.idx.data(), static_cast<int>(kept * sizeof(std::uint16_t)), 0);
            }
            if (ph) {
                const Clock::time_point t3 = Clock::now();
                ph->lookup += Ns(t0, t1);
                ph->build += Ns(t1, t2);
                ph->upload += Ns(t2, t3);
                ph->total += Ns(t0, t3);
            }
            return kept;
        };

        // Untimed counts of every unit's lists against the exact lists.
        std::vector<OutRow> viewRows(units.size());
        for (std::size_t u = 0; u < units.size(); ++u) {
            OutRow& d = viewRows[u];
            d.view = v;
            d.arm = units[u].name;
            d.kept = call(units[u], d.path, d.key, nullptr);
            if (!GridIsConsistent(*last, L)) {
                std::fprintf(stderr, "%s view %zu unit %s: the lists are not a consistent grid\n", kTag, v, d.arm.c_str());
                return 1;
            }
            nosp::x164::ListsToPairs(*last, L, unitPairs);
            d.missed = CountMissing(exactPairs, unitPairs);
            d.extra = CountMissing(unitPairs, exactPairs);
            d.hash = nosp::x106::ListHash(unitPairs);
            d.lit = nosp::x106::LitTiles(unitPairs, L);
            d.bytes = last->Bytes();
            const bool exactUnit = units[u].kind == Kind::Brute || units[u].kind == Kind::Binned || units[u].kind == Kind::Oracle;
            if (exactUnit && (d.missed != 0 || d.extra != 0)) {
                std::fprintf(stderr, "%s view %zu unit %s: %zu missed and %zu extra pairs against the exact lists\n", kTag, v,
                             d.arm.c_str(), d.missed, d.extra);
                return 1;
            }
        }

        // The gated rounds: idea 80's order rule, the two control arms as one alternating block, warm-up rounds dropped.
        std::vector<std::vector<std::uint64_t>> samples(units.size());
        for (auto& smp : samples) smp.reserve(a.repeats);
        std::vector<std::uint64_t> round(units.size(), 0);
        for (std::uint32_t r = 0; r < a.warmup + a.repeats; ++r) {
            const std::vector<std::size_t> order = PairedDrawOrder(orderRng, keys, previous, controlA, controlB, (r & 1u) == 0);
            for (std::size_t k = 0; k < units.size(); ++k) {
                const std::size_t u = order[k];
                if (keys[u] == previous) ++adjacent;
                previous = keys[u];
                const Clock::time_point t0 = Clock::now();
                for (std::uint32_t i = 0; i < a.inner; ++i) {
                    Path path = Path::Binned;
                    int key = -1;
                    sink = sink ^ static_cast<std::uint64_t>(call(units[u], path, key, nullptr));
                }
                round[u] = Ns(t0, Clock::now());
            }
            if (r >= a.warmup) {
                for (std::size_t u = 0; u < units.size(); ++u) samples[u].push_back(round[u]);
            }
        }

        // The profile pass (after this view's gated rounds, same inputs): phase stamps per call, then single calls, then
        // single calls with the table cell evicted from the cache before each one (cold; table units on a hit only).
        for (std::size_t u = 0; u < units.size(); ++u) {
            PhaseNs ph;
            Path path = Path::Binned;
            int key = -1;
            for (std::uint32_t i = 0; i < a.profileReps; ++i) sink = sink ^ static_cast<std::uint64_t>(call(units[u], path, key, &ph));
            std::uint64_t single = 0, cold = 0;
            for (std::uint32_t i = 0; i < a.profileReps; ++i) {
                const Clock::time_point t0 = Clock::now();
                sink = sink ^ static_cast<std::uint64_t>(call(units[u], path, key, nullptr));
                single += Ns(t0, Clock::now());
            }
            const bool tableHit = path == Path::Table && key >= 0;
            const PoseTable* cellTable = units[u].kind == Kind::Table ? &tables[units[u].table].table : nullptr;
            for (std::uint32_t i = 0; i < a.profileReps; ++i) {
                if (tableHit && cellTable != nullptr) nosp::x164::FlushCell(*cellTable, static_cast<std::size_t>(key));
                const Clock::time_point t0 = Clock::now();
                sink = sink ^ static_cast<std::uint64_t>(call(units[u], path, key, nullptr));
                cold += Ns(t0, Clock::now());
            }
            const double reps = static_cast<double>(a.profileReps);
            std::snprintf(buf, sizeof buf, "%zu,%s,%s,%u,%.3f,%.3f,%.3f,%.3f,%.3f,%.3f\n", v, units[u].name.c_str(),
                          PathName(path), a.profileReps, static_cast<double>(ph.lookup) / reps,
                          static_cast<double>(ph.build) / reps, static_cast<double>(ph.upload) / reps,
                          static_cast<double>(ph.total) / reps, static_cast<double>(single) / reps,
                          static_cast<double>(cold) / reps);
            phaseCsv += buf;
        }

        for (std::size_t u = 0; u < units.size(); ++u) {
            Stats(samples[u], a.inner, viewRows[u].median, viewRows[u].minimum);
            rows.push_back(viewRows[u]);
        }
    }

    const double seconds = std::chrono::duration<double>(Clock::now() - clock0).count();
    if (a.uploadGl) {
        rlUnloadVertexBuffer(gridBuffer);
        rlUnloadVertexBuffer(indexBuffer);
    }
    const int powerEnd = nosp::tools::AcLineStatus();
    if (powerEnd != 1 && !a.allowBattery) {
        std::fprintf(stderr, "%s power ended %s; the timings are not reported\n", kTag,
                     powerEnd == 0 ? "on battery" : "unknown");
        return 3;
    }

    std::string csv = "# nosp_x164_wide_pose_table v1\n";
    csv += "# renderer=" + renderer + "\n# vendor=" + vendor + "\n";
    std::snprintf(buf, sizeof buf, "# power_start=%d power_end=%d allow_battery=%d\n", powerStart, powerEnd,
                  a.allowBattery ? 1 : 0);
    csv += buf;
    std::snprintf(buf, sizeof buf, "# order_seed=%u\n# adjacent_same_unit=%llu\n", a.orderSeed,
                  static_cast<unsigned long long>(adjacent));
    csv += buf;
    std::snprintf(buf, sizeof buf, "# warmup=%u repeats=%u picks=%u profile_reps=%u upload=%s simd=%s\n", a.warmup, a.repeats,
                  a.inner, a.profileReps, a.uploadGl ? "gl" : "none", simd ? "avx2" : "scalar");
    csv += buf;
    std::snprintf(buf, sizeof buf, "# width=%u height=%u tile=%u lights=%zu tiles=%zu\n", a.width, a.height, a.tile, L, tiles);
    csv += buf;
    std::snprintf(buf, sizeof buf, "# views=%zu units=%zu seconds=%.3f x106_diff_pairs=%llu shade_sink=%.3f\n", views,
                  units.size(), seconds, static_cast<unsigned long long>(diff106), static_cast<double>(shadeSink));
    csv += buf;
    for (const NamedTable& nt : tables) {
        std::snprintf(buf, sizeof buf, "# table=%s bytes=%zu cells=%zu per_side=%d bands=%d angle_cells=%d\n", nt.name.c_str(),
                      nt.table.Bytes(), nt.table.spec.Cells(), nt.table.spec.perSide, nt.table.spec.bands,
                      nt.table.spec.angleCells);
        csv += buf;
    }
    csv += "view,arm,kept_pairs,lit_tiles,missed,extra,list_hash,median_ns,min_ns,path,key,bytes\n";
    for (const OutRow& d : rows) {
        std::snprintf(buf, sizeof buf, "%zu,%s,%zu,%zu,%zu,%zu,%016llx,%.3f,%.3f,%s,%d,%zu\n", d.view, d.arm.c_str(), d.kept,
                      d.lit, d.missed, d.extra, static_cast<unsigned long long>(d.hash), d.median, d.minimum,
                      PathName(d.path), d.key, d.bytes);
        csv += buf;
    }
    if (!WriteText(a.outPath + "_lights.csv", csv)) return 1;
    if (!WriteText(a.outPath + "_phases_view.csv", phaseCsv)) return 1;
    std::fprintf(stderr, "%s done: %zu views, %zu rows, renderer %s, adjacent %llu, x106 diff pairs %llu, sink %llu\n", kTag,
                 views, rows.size(), renderer.c_str(), static_cast<unsigned long long>(adjacent),
                 static_cast<unsigned long long>(diff106), static_cast<unsigned long long>(sink));
    return 0;
}

// ---- self-check (no window, no GL, no file) --------------------------------------------------------------------------------

int RunToolSelfCheck() {
    int failures = 0;
    const auto expect = [&failures](bool ok, const char* what) {
        if (ok) return;
        ++failures;
        std::fprintf(stderr, "%s self-check FAILED: %s\n", kTag, what);
    };
    const bool avx = nosp::x164::CpuHasAvx2();
    std::mt19937 rng(20261117u);
    const auto uniform = [&rng](double lo, double hi) {
        return lo + (hi - lo) * (static_cast<double>(rng() >> 8) / 16777216.0);
    };

    std::string err;

    // 1. The binned build equals the brute-force build (idea 106's CullBaseline on the same planes), pair for pair, on
    //    random lights: far, near, behind the eye, around the eye, large and tiny; AVX2 and scalar; two grids.
    const std::uint32_t grids[2][3] = { { 1024, 1024, 64 }, { 640, 384, 32 } };
    std::uint64_t pairsSeen = 0, keptSeen = 0, diff106 = 0;
    bool same = true, scalarSame = true, gridOk = true, oracleOk = true;
    for (int g = 0; g < 2; ++g) {
        const std::uint32_t w = grids[g][0], h = grids[g][1], tile = grids[g][2];
        const std::size_t across = w / tile, down = h / tile, tiles = across * down;
        for (const std::size_t L : { std::size_t{ 128 }, std::size_t{ 37 }, std::size_t{ 200 } }) {
            Planes planes;
            std::vector<TileFrustum> frusta(tiles), frusta106(tiles);
            Scratch scratch;
            scratch.Prepare(L, across, down);
            Lists a, b, copy;
            a.Resize(tiles, L);
            b.Resize(tiles, L);
            copy.Resize(tiles, L);
            std::vector<Light> lights(L);
            std::vector<std::uint32_t> brute(tiles * L), brute106(tiles * L), pa, pb;
            for (int trial = 0; trial < 60; ++trial) {
                const Vec3 eye{ static_cast<float>(uniform(-5.0, 5.0)), static_cast<float>(uniform(-5.0, 5.0)),
                                static_cast<float>(uniform(-5.0, 5.0)) };
                const Vec3 target{ static_cast<float>(uniform(-1.0, 1.0)), static_cast<float>(uniform(-1.0, 1.0)),
                                   static_cast<float>(uniform(-1.0, 1.0)) };
                const View view = nosp::x106::MakeView(eye, target, static_cast<float>(uniform(20.0, 100.0)),
                                                       static_cast<float>(w) / static_cast<float>(h));
                const double spread = trial % 3 == 0 ? 12.0 : (trial % 3 == 1 ? 3.0 : 0.5);
                for (Light& l : lights) {
                    l.centre = Vec3{ static_cast<float>(uniform(-spread, spread)), static_cast<float>(uniform(-spread, spread)),
                                     static_cast<float>(uniform(-spread, spread)) };
                    l.radius = static_cast<float>(trial % 4 == 0 ? uniform(0.5, 6.0) : uniform(0.001, 0.4));
                }
                nosp::x164::BuildPlanes(view, w, h, tile, planes);
                nosp::x164::MaterialiseFrusta(planes, frusta);
                const std::size_t ka = nosp::x164::BinnedLists(planes, eye, lights, scratch, a, avx);
                const std::size_t kb = nosp::x164::BinnedLists(planes, eye, lights, scratch, b, false);
                std::uint64_t tests = 0;
                const std::size_t kr = nosp::x106::CullBaseline(frusta, eye, lights, brute, tests);
                nosp::x164::ListsToPairs(a, L, pa);
                nosp::x164::ListsToPairs(b, L, pb);
                same = same && ka == kr && std::equal(pa.begin(), pa.end(), brute.begin());
                scalarSame = scalarSame && kb == kr && pa == pb;
                gridOk = gridOk && GridIsConsistent(a, L) && GridIsConsistent(b, L);
                nosp::x164::PairsToLists(std::span<const std::uint32_t>(brute.data(), kr), L, copy);
                oracleOk = oracleOk && copy.count == a.count && copy.grid == a.grid &&
                           std::equal(copy.idx.begin(), copy.idx.begin() + static_cast<std::ptrdiff_t>(copy.count), a.idx.begin());
                nosp::x164::CopyLists(a, copy);
                oracleOk = oracleOk && copy.count == a.count && copy.grid == a.grid;
                nosp::x106::BuildFrusta(view, w, h, tile, frusta106);
                const std::size_t k6 = nosp::x106::CullBaseline(frusta106, eye, lights, brute106, tests);
                const std::span<const std::uint32_t> l6(brute106.data(), k6);
                diff106 += CountMissing(pa, l6) + CountMissing(l6, pa);
                pairsSeen += tiles * L;
                keptSeen += kr;
            }
        }
    }
    expect(same, "the binned lists equal the brute-force lists of the same planes on random lights");
    expect(scalarSame, "the scalar binned build equals the AVX2 one");
    expect(gridOk, "every list is a consistent grid (offsets, counts, increasing indices)");
    expect(oracleOk, "PairsToLists and CopyLists reproduce the lists");
    expect(keptSeen > pairsSeen / 100 && keptSeen < pairsSeen, "the random scenes keep some pairs and drop some");
    expect(diff106 * 2000 < pairsSeen, "idea 106's own frusta give the same pairs up to last-bit ties (under 0.05 %)");
    std::fprintf(stderr, "%s self-check: %llu pairs tested, %llu kept, %llu differ from idea 106's own frusta\n", kTag,
                 static_cast<unsigned long long>(pairsSeen), static_cast<unsigned long long>(keptSeen),
                 static_cast<unsigned long long>(diff106));

    // 2. The pose table: fill, key round trip, no missed pair on random poses of its cells, file round trip.
    {
        const std::uint32_t w = 1024, h = 1024, tile = 64;
        const std::size_t across = w / tile, down = h / tile, tiles = across * down, L = 64;
        PoseSpec spec;
        spec.perSide = 4;
        spec.bands = 2;
        spec.angleCells = 3;
        spec.lo = std::log(6.0);
        spec.hi = std::log(9.0);
        spec.amax = 0.55;
        spec.fovy = 45.0;
        spec.radius = 1.0;
        std::vector<Light> lights(L);
        for (Light& l : lights) {
            double p[3];
            do {
                for (double& x : p) x = uniform(-1.0, 1.0);
            } while (p[0] * p[0] + p[1] * p[1] + p[2] * p[2] > 1.0);
            l.centre = Vec3{ static_cast<float>(p[0]), static_cast<float>(p[1]), static_cast<float>(p[2]) };
            l.radius = static_cast<float>(uniform(0.05, 0.15));
        }
        nosp::x164::FillOptions o;
        o.samples = 3;
        o.width = w;
        o.height = h;
        o.tile = tile;
        o.capY = 1.0; // no cap: the pole cells are filled too
        PoseTable table;
        nosp::x164::FillStats st;
        expect(nosp::x164::FillTable(spec, lights, o, table, st, avx), "the table fills");
        expect(st.cells == spec.Cells() && st.filled > st.cells / 2 && st.skippedCap == 0 &&
                   st.filled + st.skippedCap + st.skippedDegenerate == st.cells,
               "every cell is filled or skipped as degenerate (no cap, no pole skip)");
        {
            nosp::x164::FillOptions below = o;
            below.capY = -2.0; // every direction is above this cap
            PoseTable empty;
            nosp::x164::FillStats stCap;
            expect(nosp::x164::FillTable(spec, lights, below, empty, stCap, avx) && stCap.filled == 0 &&
                       stCap.skippedCap + stCap.skippedDegenerate == stCap.cells && stCap.skippedCap > 0 && empty.blob.empty(),
                   "cells whose every direction is above the cap stay empty");
        }
        const std::vector<std::uint8_t> bytes = nosp::x164::SerialiseTable(table);
        PoseTable back;
        expect(nosp::x164::ParseTable(bytes, back, err) && back.offsets == table.offsets && back.blob == table.blob &&
                   back.spec.perSide == 4 && back.spec.amax == 0.55 && back.tiles == tiles && back.lights == L,
               "the table file round trip");
        std::vector<std::uint8_t> cut(bytes.begin(), bytes.end() - 1);
        expect(!nosp::x164::ParseTable(cut, back, err), "a cut table file is rejected");
        nosp::x164::FillOptions small = o;
        small.maxBytes = 4096;
        PoseTable none;
        nosp::x164::FillStats st2;
        expect(!nosp::x164::FillTable(spec, lights, small, none, st2, avx) && st2.tooLarge, "a table over the byte limit stops");

        Planes planes;
        Scratch scratch;
        scratch.Prepare(L, across, down);
        Lists exact, fromTable;
        exact.Resize(tiles, L);
        fromTable.Resize(tiles, L);
        std::vector<std::uint32_t> pe, pt;
        std::uint64_t missed = 0, exactPairs = 0, tablePairs = 0;
        int keyMismatch = 0, poses = 0;
        const double zero[3] = { 0.0, 0.0, 0.0 };
        while (poses < 4000) {
            const std::size_t key = rng() % spec.Cells();
            if (!table.Filled(key)) continue;
            double frac[5], e[3], f[3];
            for (double& x : frac) x = uniform(0.001, 0.999);
            if (!nosp::x164::PoseFromCell(spec, key, frac, e, f)) continue;
            ++poses;
            const double target[3] = { e[0] + 3.0 * f[0], e[1] + 3.0 * f[1], e[2] + 3.0 * f[2] };
            if (nosp::x164::PoseKey(spec, e, target, zero, 45.0) != static_cast<int>(key)) ++keyMismatch;
            const Vec3 eye = ToVec(e);
            const View view = nosp::x106::MakeView(eye, ToVec(target), 45.0f, 1.0f);
            nosp::x164::BuildPlanes(view, w, h, tile, planes);
            nosp::x164::BinnedLists(planes, eye, lights, scratch, exact, avx);
            nosp::x164::TableLists(table, key, fromTable);
            nosp::x164::ListsToPairs(exact, L, pe);
            nosp::x164::ListsToPairs(fromTable, L, pt);
            missed += CountMissing(pe, pt);
            exactPairs += pe.size();
            tablePairs += pt.size();
            if (!GridIsConsistent(fromTable, L)) ++keyMismatch;
        }
        expect(keyMismatch == 0, "a pose built from a cell has that cell's key, and its lists are a consistent grid");
        expect(missed == 0, "the table misses no pair on random poses of its cells (conservative)");
        expect(tablePairs >= exactPairs && exactPairs > 0, "the table lists hold the exact lists");
        const double eyeOut[3] = { 0.0, 0.0, 20.0 }, eyePole[3] = { 0.0, -7.0, 0.0 }, eyeIn[3] = { 0.0, 0.0, 7.0 };
        const double side[3] = { 30.0, 0.0, 7.0 };
        expect(nosp::x164::PoseKey(spec, eyeOut, zero, zero, 45.0) == -1, "a view outside the distance range is a miss");
        expect(nosp::x164::PoseKey(spec, eyePole, zero, zero, 45.0) >= 0, "a view straight below the ball is a hit (no pole is special)");
        expect(nosp::x164::PoseKey(spec, eyeIn, zero, zero, 45.0) >= 0, "a view at the ball centre in range is a hit");
        expect(nosp::x164::PoseKey(spec, eyeIn, zero, zero, 60.0) == -1, "another field of view is a miss");
        expect(nosp::x164::PoseKey(spec, eyeIn, side, zero, 45.0) == -1, "a view axis far off the ball is a miss");

        // Pole cells (the top and bottom cube faces): every cell of the faces is filled, and the poses of these cells, and
        // views straight above and below the ball (and just off them), keep every exact pair.
        {
            const std::size_t ps = static_cast<std::size_t>(spec.perSide);
            const std::size_t na = static_cast<std::size_t>(spec.angleCells);
            const std::size_t perCube = static_cast<std::size_t>(spec.bands) * na * na;
            std::size_t poleCells = 0, poleFilled = 0;
            for (std::size_t cube = 2 * ps * ps; cube < 4 * ps * ps; ++cube) {
                for (std::size_t r = 0; r < perCube; ++r) {
                    ++poleCells;
                    if (table.Filled(cube * perCube + r)) ++poleFilled;
                }
            }
            std::uint64_t poleMissed = 0, poleExact = 0;
            int poleTested = 0;
            for (std::size_t guard = 0; poleTested < 1500 && guard < 400000; ++guard) {
                const std::size_t cube = 2 * ps * ps + rng() % (2 * ps * ps);
                const std::size_t key = cube * perCube + rng() % perCube;
                if (!table.Filled(key)) continue;
                double frac[5], e[3], f[3];
                for (double& x : frac) x = (rng() % 4 == 0) ? static_cast<double>(rng() & 1u) : uniform(0.0, 1.0);
                if (!nosp::x164::PoseFromCell(spec, key, frac, e, f)) continue;
                ++poleTested;
                const double target[3] = { e[0] + 3.0 * f[0], e[1] + 3.0 * f[1], e[2] + 3.0 * f[2] };
                const Vec3 eye = ToVec(e);
                const View view = nosp::x106::MakeView(eye, ToVec(target), 45.0f, 1.0f);
                nosp::x164::BuildPlanes(view, w, h, tile, planes);
                nosp::x164::BinnedLists(planes, eye, lights, scratch, exact, avx);
                nosp::x164::TableLists(table, key, fromTable);
                nosp::x164::ListsToPairs(exact, L, pe);
                nosp::x164::ListsToPairs(fromTable, L, pt);
                poleMissed += CountMissing(pe, pt);
                poleExact += pe.size();
            }
            // A view just above or below the ball is either a hit (then it must keep every exact pair) or a miss (the binned
            // build serves it). A cell whose centre or lattice holds an exactly vertical view axis has no camera basis and
            // is not filled (skipped_degenerate), so such a view is a miss by design.
            const double poleEyes[4][3] = { { 1e-3, 7.0, 0.0 }, { 0.0, -7.0, 1e-3 }, { 0.2, -7.0, 0.1 }, { 0.02, 7.0, -0.01 } };
            int poleViews = 0, poleMisses = 0;
            for (const auto& pv : poleEyes) {
                const int key = nosp::x164::PoseKey(spec, pv, zero, zero, 45.0);
                if (key < 0 || !table.Filled(static_cast<std::size_t>(key))) {
                    ++poleMisses;
                    continue;
                }
                ++poleViews;
                const Vec3 eye = ToVec(pv);
                const View view = nosp::x106::MakeView(eye, ToVec(zero), 45.0f, 1.0f);
                nosp::x164::BuildPlanes(view, w, h, tile, planes);
                nosp::x164::BinnedLists(planes, eye, lights, scratch, exact, avx);
                nosp::x164::TableLists(table, static_cast<std::size_t>(key), fromTable);
                nosp::x164::ListsToPairs(exact, L, pe);
                nosp::x164::ListsToPairs(fromTable, L, pt);
                poleMissed += CountMissing(pe, pt);
                poleExact += pe.size();
            }
            expect(poleFilled * 10 >= poleCells * 9, "at least 90 % of the pole-face cells are filled");
            expect(poleTested > 100 && poleExact > 0 && poleMissed == 0 && poleViews + poleMisses == 4,
                   "pole cells and views just above or below the ball miss no exact pair when they hit (conservative at the pole)");
            std::fprintf(stderr,
                         "%s self-check pole: %zu of %zu pole-face cells filled, %d pole poses, %d pole views hit, %d missed, %llu exact pairs, %llu missed\n",
                         kTag, poleFilled, poleCells, poleTested, poleViews, poleMisses, static_cast<unsigned long long>(poleExact),
                         static_cast<unsigned long long>(poleMissed));
        }
        {
            std::vector<float> weight(L), per(tiles);
            for (float& x : weight) x = static_cast<float>(uniform(0.0, 1.0));
            const float total = nosp::x164::ShadeTiles(exact, weight.data(), per.data());
            bool tilesOk = true;
            double want = 0.0;
            for (std::size_t tt = 0; tt < tiles; ++tt) {
                double acc = 0.0;
                for (std::uint32_t k = 0; k < exact.grid[2 * tt + 1]; ++k) acc += weight[exact.idx[exact.grid[2 * tt] + k]];
                tilesOk = tilesOk && std::fabs(acc - per[tt]) <= 1e-3 * std::max(1.0, std::fabs(acc));
                want += acc;
            }
            expect(tilesOk && std::fabs(want - total) <= 1e-3 * std::max(1.0, want), "the per-tile light loop sums each tile's list");
        }
        std::fprintf(stderr, "%s self-check table: %zu cells, %zu filled, %.2f MB, lists %.2f x the exact pairs, growth mean %.3f R\n",
                     kTag, st.cells, st.filled, static_cast<double>(table.Bytes()) / 1048576.0,
                     static_cast<double>(tablePairs) / static_cast<double>(exactPairs),
                     st.deltaSum / (static_cast<double>(st.filled) * static_cast<double>(L)));

    }

    // 4. The draw order rule.
    {
        std::mt19937 orderRng(7u);
        const std::vector<int> keys = { 0, 1, 2, 3, 4 };
        int previous = kNoUnit;
        bool apart = true;
        for (int round = 0; round < 200; ++round) {
            const std::vector<std::size_t> order = DrawOrder(orderRng, keys, previous);
            for (const std::size_t u : order) {
                apart = apart && keys[u] != previous;
                previous = keys[u];
            }
        }
        expect(apart, "no unit is timed twice in a row, across rounds too");
    }

    // 4b. The paired draw order: the control pair side by side in every round, alternating which one goes first.
    {
        std::mt19937 pairRng(11u);
        const std::vector<int> keys = { 0, 1, 2, 3, 4 };
        int previous = kNoUnit;
        bool blocked = true, apart = true;
        for (int round = 0; round < 200; ++round) {
            const bool paFirst = (round & 1) == 0;
            const std::vector<std::size_t> order = PairedDrawOrder(pairRng, keys, previous, 1, 2, paFirst);
            std::size_t at1 = 0, at2 = 0;
            for (std::size_t k = 0; k < order.size(); ++k) {
                if (order[k] == 1) at1 = k;
                if (order[k] == 2) at2 = k;
                apart = apart && keys[order[k]] != previous;
                previous = keys[order[k]];
            }
            blocked = blocked && (at1 + 1 == at2 || at2 + 1 == at1) && ((at1 < at2) == paFirst);
        }
        expect(blocked, "the control pair is side by side in every round, its order alternating");
        expect(apart, "the paired order keeps every unit apart from itself, across rounds too");
    }

    std::fprintf(stderr, "%s simd: %s\n", kTag, avx ? "avx2" : "scalar");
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
        std::vector<std::array<double, 4>> lights;
        if (!ReadLights(args, lights, err)) {
            std::fprintf(stderr, "%s %s\n", kTag, err.c_str());
            return 2;
        }
        if (args.mode == "fill") return RunFill(args, lights);
        std::vector<CameraRow> cams;
        std::vector<std::array<double, 3>> offsets;
        if (!ReadViews(args, cams, offsets, err)) {
            std::fprintf(stderr, "%s %s\n", kTag, err.c_str());
            return 2;
        }
        return RunTime(args, lights, cams, offsets);
    } catch (const std::exception& e) {
        std::fprintf(stderr, "%s error: %s\n", kTag, e.what());
        return 1;
    }
}
