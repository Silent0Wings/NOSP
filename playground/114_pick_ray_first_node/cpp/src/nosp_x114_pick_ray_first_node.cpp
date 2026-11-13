// nosp_x114_pick_ray_first_node - idea 114 (mouse picking that tests the likely-hit tree node first): the CPU time per ray of
// the mouse pick, single thread. Each arm is either the standard near-first walk of the tree (kind bvh) or the same walk after
// the view's hinted leaves are tested first (kind hint:PATH). Both return the exact closest hit.
// Plan: .ignore/implementation/plan_pick_ray_first_node.md, sections 3.4 and 3.5. Geometry: x114_bvh (own code); the tree is
// idea 100's, written by the flow; the mesh is idea 96's OBJ, read by the engine loader.
//
//   nosp_x114_pick_ray_first_node --self-check
//   nosp_x114_pick_ray_first_node --mesh OBJ --tree FILE --poses CSV --view-rows FILE --pixels FILE --out PREFIX
//                        --width W --height H --fovy F --warmup W --repeats R --order-seed S
//                        --arm NAME=bvh --arm NAME=hint:PATH [--arm ...] [--no-discrete] [--allow-battery]
//
// Writes PREFIX_pick.csv: `#` header lines, then the columns view,arm,rays,hits,tri_tests,box_tests,median_ns,min_ns,
// hit_checksum. median_ns and min_ns are PER RAY: the steady_clock time of one round over all the view's rays, divided by the
// ray count. hit_checksum is the sum over rays of (triangle index + 1, 0 for a miss), read only to compare arms.
// Exit codes: 0 ok, 1 write failure, 2 usage or input error, 3 not on AC power without --allow-battery.
//
// Round order: idea 80's rule, one std::mt19937 stream seeded by --order-seed, redrawn until no arm is timed twice in a row,
// including across rounds and views. --no-discrete only records the request; the discrete-GPU exports are compiled in
// (NOSP_X114_DISCRETE_EXPORTS, set by CMake) and the driver reads them when the exe starts.

#include "x79_contract.hpp"

#include "x114_bvh.hpp"
#include "x114_gl_info.hpp"

#include "PowerStatus.hpp"
#include "nosp/camera/OrbitRig.hpp"
#include "nosp/render/MeshAsset.hpp"
#include "nosp/spatial/DatasetProvenance.hpp"

#include "raylib.h"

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

using nosp::x79::Triangle;
using namespace nosp::x114;

// Hybrid-graphics hints, as idea 97's tool: read by the NVIDIA and AMD drivers when the exe starts.
#if !defined(NOSP_X114_DISCRETE_EXPORTS)
#define NOSP_X114_DISCRETE_EXPORTS 0
#endif
#if NOSP_X114_DISCRETE_EXPORTS && defined(_WIN32)
extern "C" {
__declspec(dllexport) unsigned long NvOptimusEnablement = 1;
__declspec(dllexport) int AmdPowerXpressRequestHighPerformance = 1;
}
constexpr int kDiscreteExportsCompiled = 1;
#else
constexpr int kDiscreteExportsCompiled = 0;
#endif

namespace {

constexpr const char* kTag = "[x114_pick_ray_first_node]";
constexpr int kNoUnit = -3;          // no arm was timed before this round
constexpr int kMaxOrderDraws = 10000;
constexpr std::uint32_t kMaxSide = 8192;
constexpr float kPi = 3.14159265358979f;

struct Ray {
    Vector3 o{};
    Vector3 d{};
};

struct Pixel {
    std::uint32_t x = 0;
    std::uint32_t y = 0;
};

/// One user arm: the standard walk (bvh) or the walk after the hinted leaves (hint, one row of k group ids per view).
struct ArmArg {
    enum class Kind { Bvh, Hint };
    std::string name;
    Kind kind = Kind::Bvh;
    std::string hintPath;
    std::vector<std::int32_t> hints; ///< Hint only: views x k, row-major, -1 padded
    std::size_t k = 0;               ///< Hint only: entries per view
};

struct Args {
    bool selfCheck = false;
    bool noDiscrete = false;
    bool allowBattery = false;
    std::set<std::string> given; ///< every value flag that appeared, for the required-argument checks
    std::string meshPath;
    std::string treePath;
    std::string posesPath;
    std::string viewRowsPath;
    std::string pixelsPath;
    std::string outPrefix;
    std::uint32_t width = 0;
    std::uint32_t height = 0;
    float fovy = 0.0f;
    std::uint32_t warmup = 0;
    std::uint32_t repeats = 0;
    std::uint32_t orderSeed = 0;
    std::vector<std::string> armSpecs;
};

void Usage() {
    std::fprintf(stderr,
                 "usage: nosp_x114_pick_ray_first_node --self-check\n"
                 "       nosp_x114_pick_ray_first_node --mesh OBJ --tree FILE --poses CSV --view-rows FILE --pixels FILE\n"
                 "                        --out PREFIX --width W --height H --fovy F --warmup W --repeats R --order-seed S\n"
                 "                        --arm NAME=bvh | --arm NAME=hint:PATH  [--arm ...] [--no-discrete] [--allow-battery]\n"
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

std::string Trim(const std::string& s) {
    const std::size_t b = s.find_first_not_of(" \t\r\n");
    if (b == std::string::npos) return {};
    const std::size_t e = s.find_last_not_of(" \t\r\n");
    return s.substr(b, e - b + 1);
}

bool SetArg(const std::string& flag, const std::string& v, Args& a) {
    if (flag == "--mesh") { a.meshPath = v; return true; }
    if (flag == "--tree") { a.treePath = v; return true; }
    if (flag == "--poses") { a.posesPath = v; return true; }
    if (flag == "--view-rows") { a.viewRowsPath = v; return true; }
    if (flag == "--pixels") { a.pixelsPath = v; return true; }
    if (flag == "--out") { a.outPrefix = v; return true; }
    if (flag == "--arm") { a.armSpecs.push_back(v); return true; }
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
    if (u == 0) return Bad(flag, "an integer > 0");
    if (flag == "--repeats") a.repeats = u;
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
        "--mesh", "--tree", "--poses", "--view-rows", "--pixels", "--out", "--width", "--height", "--fovy", "--warmup",
        "--repeats", "--order-seed", "--arm"};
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
    for (const char* f : {"--mesh", "--tree", "--poses", "--view-rows", "--pixels", "--out", "--width", "--height", "--fovy",
                          "--warmup", "--repeats", "--order-seed"}) {
        ok = Need(a, f) && ok;
    }
    if (a.armSpecs.empty()) {
        std::fprintf(stderr, "%s at least one --arm is required\n", kTag);
        ok = false;
    }
    return ok;
}

// NAME=bvh | NAME=hint:PATH. NAME is [A-Za-z0-9_.-]+.
bool NameIsValid(const std::string& name) {
    return !name.empty() && std::all_of(name.begin(), name.end(), [](char c) {
        return (c >= 'a' && c <= 'z') || (c >= 'A' && c <= 'Z') || (c >= '0' && c <= '9') || c == '_' || c == '-' || c == '.';
    });
}

bool ParseArmArg(const std::string& text, ArmArg& spec, std::string& err) {
    const std::size_t eq = text.find('=');
    if (eq == std::string::npos || !NameIsValid(text.substr(0, eq))) {
        err = "--arm needs NAME=bvh or NAME=hint:PATH (NAME: [A-Za-z0-9_.-]+): " + text;
        return false;
    }
    spec = ArmArg{};
    spec.name = text.substr(0, eq);
    const std::string kind = text.substr(eq + 1);
    if (kind == "bvh") {
        spec.kind = ArmArg::Kind::Bvh;
        return true;
    }
    if (kind.rfind("hint:", 0) == 0) {
        spec.hintPath = kind.substr(std::string("hint:").size());
        if (spec.hintPath.empty()) {
            err = "--arm " + spec.name + " hint needs a hint path";
            return false;
        }
        spec.kind = ArmArg::Kind::Hint;
        return true;
    }
    err = "--arm " + spec.name + ": unknown kind (use bvh or hint:PATH)";
    return false;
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

/// Reads the pixel file (one `x,y` line per ray). False with \p err for a bad line or a pixel outside the image.
bool ReadPixels(const std::string& path, std::uint32_t width, std::uint32_t height, std::vector<Pixel>& out, std::string& err) {
    std::ifstream in(path);
    if (!in) {
        err = "cannot open pixels " + path;
        return false;
    }
    std::string line;
    while (std::getline(in, line)) {
        const std::string t = Trim(line);
        if (t.empty()) continue;
        const std::size_t comma = t.find(',');
        std::uint32_t x = 0;
        std::uint32_t y = 0;
        if (comma == std::string::npos || !ParseU32(t.substr(0, comma), x) || !ParseU32(t.substr(comma + 1), y) ||
            x >= width || y >= height) {
            err = "bad or out-of-image pixel '" + t + "' in " + path;
            return false;
        }
        out.push_back(Pixel{ x, y });
    }
    if (out.empty()) {
        err = "no pixels in " + path;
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

// ---- rays and timing -----------------------------------------------------------------------------------------------

/// The pixel rays of one camera, built before any timing: the pinhole model of the pose's camera (fovy in degrees, the
/// target and up vectors of the pose). Pixel centres are used. The reserved capacity is the pixel count.
void BuildRays(const Camera3D& cam, std::span<const Pixel> pixels, std::uint32_t width, std::uint32_t height,
               std::vector<Ray>& rays) {
    rays.clear();
    const Vector3 fwd = Vector3Normalize(Vector3Subtract(cam.target, cam.position));
    const Vector3 right = Vector3Normalize(Vector3CrossProduct(fwd, cam.up));
    const Vector3 upv = Vector3CrossProduct(right, fwd);
    const float tanHalf = std::tan(cam.fovy * (kPi / 360.0f));
    const float aspect = static_cast<float>(width) / static_cast<float>(height);
    for (const Pixel& p : pixels) {
        const float sx = (2.0f * (static_cast<float>(p.x) + 0.5f) / static_cast<float>(width) - 1.0f) * tanHalf * aspect;
        const float sy = (1.0f - 2.0f * (static_cast<float>(p.y) + 0.5f) / static_cast<float>(height)) * tanHalf;
        const Vector3 dir = Vector3Add(fwd, Vector3Add(Vector3Scale(right, sx), Vector3Scale(upv, sy)));
        rays.push_back(Ray{ cam.position, Vector3Normalize(dir) });
    }
}

/// What one round of an arm found: hits, the checksum of the hit triangles and the test counts (the last round is reported).
struct Outcome {
    std::uint64_t hits = 0;
    std::uint64_t checksum = 0;
    RayStats stats{};
};

/// CPU time of one round: every ray of the view through ClosestHit, with the arm's hinted groups (empty for bvh). Returns ns.
std::uint64_t TimeRays(std::span<const Triangle> tris, const Tree& tree, std::span<const Ray> rays,
                       std::span<const std::int32_t> hinted, Outcome& out, volatile std::int32_t& sink) {
    out = Outcome{};
    const auto t0 = std::chrono::steady_clock::now();
    for (const Ray& r : rays) {
        float t = 0.0f;
        const std::int32_t hit = ClosestHit(tris, tree, r.o, r.d, hinted, out.stats, t);
        if (hit >= 0) ++out.hits;
        out.checksum += static_cast<std::uint64_t>(static_cast<std::int64_t>(hit) + 1);
        sink = sink ^ hit; // written by every ray, so the walk cannot be optimised away
    }
    const auto t1 = std::chrono::steady_clock::now();
    return static_cast<std::uint64_t>(std::chrono::duration_cast<std::chrono::nanoseconds>(t1 - t0).count());
}

/// Median and minimum of the samples, in ns PER RAY (each sample is the total of \p count rays). Allocates; runs outside the
/// timed rounds.
void Stats(const std::vector<std::uint64_t>& samples, std::size_t count, double& median, double& minimum) {
    median = 0.0;
    minimum = 0.0;
    if (samples.empty() || count == 0) return;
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

/// Fills \p order with 0..n-1 in a random order (Fisher-Yates).
void ShuffleIndices(std::mt19937& rng, std::vector<std::size_t>& order) {
    std::iota(order.begin(), order.end(), std::size_t{ 0 });
    for (std::size_t i = order.size(); i > 1; --i) std::swap(order[i - 1], order[rng() % i]);
}

/// One round's order: a shuffle, redrawn until no two draws of one key are adjacent, counting the arm timed last before the
/// round. \p keys holds each arm's key; \p previous is that last key, or kNoUnit when there is none.
std::vector<std::size_t> DrawOrder(std::mt19937& rng, std::span<const int> keys, int previous) {
    const std::size_t n = keys.size();
    std::vector<std::size_t> order(n);
    for (int attempt = 0; attempt < kMaxOrderDraws; ++attempt) {
        ShuffleIndices(rng, order);
        bool ok = keys[order[0]] != previous;
        for (std::size_t k = 1; ok && k < n; ++k) ok = keys[order[k]] != keys[order[k - 1]];
        if (ok) return order;
    }
    throw std::runtime_error("no draw order keeps the draws of one arm apart");
}

/// Hidden window with a current GL context (the renderer report needs one). Its destructor is the last resource released.
class RaylibWindow {
public:
    RaylibWindow(int width, int height) {
        SetConfigFlags(FLAG_WINDOW_HIDDEN);
        InitWindow(width, height, "nosp_x114_pick_ray_first_node");
    }
    ~RaylibWindow() {
        if (IsWindowReady()) CloseWindow();
    }
    RaylibWindow(const RaylibWindow&) = delete;
    RaylibWindow& operator=(const RaylibWindow&) = delete;
};

struct PickRow {
    std::uint32_t view = 0;
    std::string arm;
    std::size_t rays = 0;
    Outcome outcome{};
    double median = 0.0;  ///< ns per ray
    double minimum = 0.0; ///< ns per ray
};

// ---- the run -------------------------------------------------------------------------------------------------------

int Run(const Args& a, std::span<const Triangle> tris) {
    std::string err;
    Tree tree;
    if (!LoadTree(a.treePath, tris, tree, err)) {
        std::fprintf(stderr, "%s tree %s: %s\n", kTag, a.treePath.c_str(), err.c_str());
        return 2;
    }
    const std::size_t groupCount = tree.offsets.size() - 1;

    std::vector<Pixel> pixels;
    if (!ReadPixels(a.pixelsPath, a.width, a.height, pixels, err)) {
        std::fprintf(stderr, "%s %s\n", kTag, err.c_str());
        return 2;
    }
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
    // The pick's camera is the pose's own camera (as idea 79's PrepareViews); --fovy must name the same field of view.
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
        if (spec.kind == ArmArg::Kind::Hint) {
            if (!ReadHints(spec.hintPath, rows.size(), spec.hints, spec.k, err)) {
                std::fprintf(stderr, "%s arm %s: %s\n", kTag, spec.name.c_str(), err.c_str());
                return 2;
            }
            for (const std::int32_t g : spec.hints) {
                if (g < -1 || g >= static_cast<std::int32_t>(groupCount)) {
                    std::fprintf(stderr, "%s arm %s: hint group %d is outside the %zu groups\n", kTag, spec.name.c_str(), g,
                                 groupCount);
                    return 2;
                }
            }
        }
        arms.push_back(std::move(spec));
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
                             "hints\n", kTag);
    }

    RaylibWindow window(static_cast<int>(a.width), static_cast<int>(a.height));
    if (!IsWindowReady()) {
        std::fprintf(stderr, "%s cannot open the hidden window\n", kTag);
        return 2;
    }
    const std::string renderer = GlRendererText();
    const std::string vendor = GlVendorText();
    std::fprintf(stderr, "%s renderer: %s\n", kTag, renderer.c_str());
    std::fprintf(stderr, "%s %zu triangles, %zu groups, %zu views, %zu pixels, %zu arms\n", kTag, tris.size(), groupCount,
                 rows.size(), pixels.size(), arms.size());

    std::mt19937 orderRng(a.orderSeed);
    std::uint64_t adjacent = 0;
    volatile std::int32_t sink = 0;
    // The order rule carries across views: the first arm of a view never repeats the last of the previous view.
    int previous = kNoUnit;
    std::vector<Ray> rays;
    rays.reserve(pixels.size());
    std::vector<PickRow> pickRows;
    pickRows.reserve(rows.size() * arms.size());
    const auto clock0 = std::chrono::steady_clock::now();

    for (std::size_t i = 0; i < rows.size(); ++i) {
        const std::uint32_t row = rows[i];
        BuildRays(poses[row].camera, pixels, a.width, a.height, rays);

        std::vector<int> keys(arms.size());
        for (std::size_t u = 0; u < arms.size(); ++u) keys[u] = static_cast<int>(u);
        std::vector<std::vector<std::uint64_t>> samples(arms.size());
        for (auto& s : samples) s.reserve(a.repeats);
        std::vector<Outcome> outcomes(arms.size());

        const std::uint32_t rounds = a.warmup + a.repeats;
        for (std::uint32_t r = 0; r < rounds; ++r) {
            const std::vector<std::size_t> order = DrawOrder(orderRng, keys, previous);
            std::vector<std::uint64_t> round(arms.size(), 0);
            for (std::size_t k = 0; k < arms.size(); ++k) {
                const std::size_t u = order[k];
                if (keys[u] == previous) ++adjacent; // DrawOrder keeps this at 0
                previous = keys[u];
                std::span<const std::int32_t> hinted{};
                if (arms[u].kind == ArmArg::Kind::Hint) {
                    hinted = std::span<const std::int32_t>(arms[u].hints.data() + i * arms[u].k, arms[u].k);
                }
                round[u] = TimeRays(tris, tree, rays, hinted, outcomes[u], sink);
            }
            if (r >= a.warmup) {
                for (std::size_t u = 0; u < arms.size(); ++u) samples[u].push_back(round[u]);
            }
        }

        for (std::size_t u = 0; u < arms.size(); ++u) {
            PickRow d;
            d.view = row;
            d.arm = arms[u].name;
            d.rays = rays.size();
            d.outcome = outcomes[u];
            Stats(samples[u], rays.size(), d.median, d.minimum);
            pickRows.push_back(std::move(d));
        }
    }

    const double seconds = std::chrono::duration<double>(std::chrono::steady_clock::now() - clock0).count();
    const int powerEnd = nosp::tools::AcLineStatus();
    if (powerEnd != 1 && !a.allowBattery) {
        std::fprintf(stderr, "%s power ended %s; the timings are not reported\n", kTag,
                     powerEnd == 0 ? "on battery" : "unknown");
        return 3;
    }

    std::string pickCsv = "# nosp_x114_pick_ray_first_node v1\n";
    char buf[512];
    pickCsv += "# renderer=" + renderer + "\n# vendor=" + vendor + "\n";
    std::snprintf(buf, sizeof buf, "# discrete_requested=%d discrete_exports_compiled=%d\n", a.noDiscrete ? 0 : 1,
                  kDiscreteExportsCompiled);
    pickCsv += buf;
    std::snprintf(buf, sizeof buf, "# power_start=%d power_end=%d allow_battery=%d\n", powerStart, powerEnd,
                  a.allowBattery ? 1 : 0);
    pickCsv += buf;
    std::snprintf(buf, sizeof buf, "# order_seed=%u\n# adjacent_same_arm=%llu\n", a.orderSeed,
                  static_cast<unsigned long long>(adjacent));
    pickCsv += buf;
    std::snprintf(buf, sizeof buf, "# warmup=%u repeats=%u rays=%zu\n", a.warmup, a.repeats, pixels.size());
    pickCsv += buf;
    std::snprintf(buf, sizeof buf, "# width=%u height=%u fovy=%.9g\n", a.width, a.height, static_cast<double>(a.fovy));
    pickCsv += buf;
    std::snprintf(buf, sizeof buf, "# triangles=%zu groups=%zu views=%zu arms=%zu seconds=%.3f\n", tris.size(), groupCount,
                  rows.size(), arms.size(), seconds);
    pickCsv += buf;
    std::snprintf(buf, sizeof buf, "# sink=%d\n", static_cast<int>(sink));
    pickCsv += buf;
    pickCsv += "view,arm,rays,hits,tri_tests,box_tests,median_ns,min_ns,hit_checksum\n";
    for (const PickRow& d : pickRows) {
        std::snprintf(buf, sizeof buf, "%u,%s,%zu,%llu,%llu,%llu,%.3f,%.3f,%llu\n", d.view, d.arm.c_str(), d.rays,
                      static_cast<unsigned long long>(d.outcome.hits),
                      static_cast<unsigned long long>(d.outcome.stats.triTests),
                      static_cast<unsigned long long>(d.outcome.stats.boxTests), d.median, d.minimum,
                      static_cast<unsigned long long>(d.outcome.checksum));
        pickCsv += buf;
    }
    if (!WriteText(a.outPrefix + "_pick.csv", pickCsv)) return 1;
    std::fprintf(stderr, "%s done: %zu views, %zu rows, renderer %s, adjacent %llu\n", kTag, rows.size(), pickRows.size(),
                 renderer.c_str(), static_cast<unsigned long long>(adjacent));
    return 0;
}

// ---- self-check (no window, no GL) ---------------------------------------------------------------------------------

int RunToolSelfCheck() {
    int failures = 0;
    const auto expect = [&failures](bool ok, const char* what) {
        if (ok) return;
        ++failures;
        std::fprintf(stderr, "%s self-check FAILED: %s\n", kTag, what);
    };

    // The arm parser: accepted forms and the rejected ones.
    ArmArg spec;
    std::string err;
    expect(ParseArmArg("a=bvh", spec, err) && spec.name == "a" && spec.kind == ArmArg::Kind::Bvh, "NAME=bvh is parsed");
    expect(ParseArmArg("b=hint:C:/tmp/x.bin", spec, err) && spec.kind == ArmArg::Kind::Hint && spec.hintPath == "C:/tmp/x.bin",
           "NAME=hint:PATH keeps a drive-letter path");
    expect(!ParseArmArg("=bvh", spec, err), "an empty name is rejected");
    expect(!ParseArmArg("c=hint:", spec, err), "a hint arm without a path is rejected");
    expect(!ParseArmArg("d=other", spec, err), "an unknown kind is rejected");
    expect(!ParseArmArg("bad name=bvh", spec, err), "a name with a space is rejected");
    expect(!ParseArmArg("noequals", spec, err), "a missing = is rejected");

    // Stats: samples are total ns of count rays, so median and minimum are per ray.
    double median = 0.0;
    double minimum = 0.0;
    Stats(std::vector<std::uint64_t>{ 300, 100, 200 }, 100, median, minimum);
    expect(median == 2.0 && minimum == 1.0, "Stats on {300,100,200} with count 100 gives median 2.0 and minimum 1.0");

    // The order rule over many rounds: each round is a permutation, no two draws of one arm are adjacent, across rounds too.
    std::mt19937 rng(20261314u);
    for (const std::vector<int>& keys : { std::vector<int>{ 0, 1 }, std::vector<int>{ 0, 1, 2 }, std::vector<int>{ 7, 7, 8 } }) {
        const std::size_t n = keys.size();
        int previous = kNoUnit;
        bool allPermutations = true;
        bool allApart = true;
        bool drew = true;
        try {
            for (int r = 0; r < 5000; ++r) {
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
        expect(allPermutations, "every round is a permutation of the arms");
        expect(allApart, "no two draws of one arm are adjacent");
    }

    // A two-triangle scene with a three-node tree: group 0 is a far triangle (z = 5), group 1 a near one (z = 3). A ray from
    // the origin along +z hits the near triangle at t = 3, with or without the hint of group 0; a ray along -z misses.
    // TODO(main session): the brace initialiser of Triangle assumes an aggregate with v0, v1, v2 first; confirm in x79_contract.hpp.
    const std::vector<Triangle> scene = {
        Triangle{ Vector3{ -10.0f, -10.0f, 5.0f }, Vector3{ 10.0f, -10.0f, 5.0f }, Vector3{ 0.0f, 10.0f, 5.0f } },
        Triangle{ Vector3{ -1.0f, -1.0f, 3.0f }, Vector3{ 1.0f, -1.0f, 3.0f }, Vector3{ 0.0f, 1.0f, 3.0f } },
    };
    Tree tree;
    tree.left = { 1, -1, -1 };
    tree.right = { 2, -1, -1 };
    tree.group = { -1, 0, 1 };
    tree.offsets = { 0, 1, 2 };
    tree.tris = { 0, 1 };
    std::string treeErr;
    expect(FinishTree(scene, tree, treeErr), "a small tree is accepted");
    const std::int32_t hinted0[1] = { 0 };
    RayStats stats;
    float t = 0.0f;
    const std::int32_t walk = ClosestHit(scene, tree, Vector3{ 0.0f, 0.0f, 0.0f }, Vector3{ 0.0f, 0.0f, 1.0f },
                                         std::span<const std::int32_t>{}, stats, t);
    expect(walk == 1 && std::fabs(t - 3.0f) < 1.0e-4f, "the standard walk finds the near triangle at t = 3");
    RayStats hintStats;
    float th = 0.0f;
    const std::int32_t hinted = ClosestHit(scene, tree, Vector3{ 0.0f, 0.0f, 0.0f }, Vector3{ 0.0f, 0.0f, 1.0f },
                                           std::span<const std::int32_t>(hinted0, 1), hintStats, th);
    expect(hinted == walk && std::fabs(th - t) < 1.0e-6f, "the hinted pick gives the same exact hit");
    RayStats missStats;
    float tm = 0.0f;
    const std::int32_t miss = ClosestHit(scene, tree, Vector3{ 0.0f, 0.0f, 0.0f }, Vector3{ 0.0f, 0.0f, -1.0f },
                                         std::span<const std::int32_t>(hinted0, 1), missStats, tm);
    expect(miss == -1, "a ray away from the scene misses");

    // The reader rejects a tree whose child id points backwards.
    Tree bad = tree;
    bad.left[0] = 0;
    std::string badErr;
    expect(!FinishTree(scene, bad, badErr), "a child id that is not after its parent is rejected");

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
        nosp::render::MeshLoadResult mesh = nosp::render::LoadObjMesh(args.meshPath);
        if (!mesh.ok || mesh.mesh.Empty()) {
            std::fprintf(stderr, "%s mesh has no usable triangles: %s\n", kTag, args.meshPath.c_str());
            return 2;
        }
        return Run(args, std::span<const Triangle>{ mesh.mesh.triangles });
    } catch (const std::exception& e) {
        std::fprintf(stderr, "%s %s\n", kTag, e.what());
        return 2;
    }
}
