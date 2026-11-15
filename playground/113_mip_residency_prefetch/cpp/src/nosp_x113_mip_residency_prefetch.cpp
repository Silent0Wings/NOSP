// nosp_x113_mip_residency_prefetch - idea 113 (texture mip residency predicted from the camera path): the synchronous mip
// upload stall per view of the mip levels a view needs and does not have resident, one arm per residency plan.
// Plan: .ignore/implementation/plan_mip_residency_prefetch.md, sections 3 and 4. Idea 92's power check and idea 97's GL
// entry-point declarations are the reference; nothing is copied from them.
//
//   nosp_x113_mip_residency_prefetch --self-check
//   nosp_x113_mip_residency_prefetch --view-rows FILE --textures N --mips M --base-side S --arm NAME=UPLOADS.csv
//                        [--arm NAME=UPLOADS.csv ...] --out PREFIX [--width 1024] [--height 1024]
//                        --warmup W --repeats R [--inner 64] --order-seed S [--allow-battery]
//
// UPLOADS.csv: a header line "view,tex,mip,side", then one row per mip upload that the arm's residency plan misses for
// that view. An upload is side*side*4 bytes (RGBA8). The tool decides nothing: it times the uploads each arm asks for.
// --view-rows lists the view numbers in replay order, one per line; a view with no rows is timed as an empty pass.
//
// Writes PREFIX_stall.csv (columns view,arm,uploads,bytes,stall_ns_median,stall_ns_min). One timed sample is one view's
// upload list replayed --inner times (at least 64, so a sample is long enough to time) followed by one glFinish; stall_ns is
// the steady_clock time of that sample, one per timed round. stall_ns_median is the upper middle sample for an even count.
// Exit codes: 0 ok, 1 write failure, 2 usage or input error, 3 not on AC power without --allow-battery.
//
// Round order: idea 80's rule, one std::mt19937 stream seeded by --order-seed, redrawn until no arm is timed twice in a row,
// including across rounds. Warm-up rounds are timed and discarded.

#include "PowerStatus.hpp"

#include "raylib.h"

#include <algorithm>
#include <chrono>
#include <cstddef>
#include <cstdint>
#include <cstdio>
#include <cstdlib>
#include <fstream>
#include <limits>
#include <numeric>
#include <random>
#include <sstream>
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

#if defined(_WIN32)
#define NOSP_X113_IMPORT __declspec(dllimport)
#define NOSP_X113_CALL __stdcall
#else
#define NOSP_X113_IMPORT
#define NOSP_X113_CALL
#endif

// OpenGL 1.1 entry points, exported by opengl32 (the same declarations as idea 97's x97_gl_timer.cpp, kept out of the GL
// headers). Global scope: they have C linkage.
extern "C" {
NOSP_X113_IMPORT void NOSP_X113_CALL glFinish(void);
NOSP_X113_IMPORT const unsigned char* NOSP_X113_CALL glGetString(unsigned int name);
NOSP_X113_IMPORT void NOSP_X113_CALL glGenTextures(int n, unsigned int* textures);
NOSP_X113_IMPORT void NOSP_X113_CALL glDeleteTextures(int n, const unsigned int* textures);
NOSP_X113_IMPORT void NOSP_X113_CALL glBindTexture(unsigned int target, unsigned int texture);
NOSP_X113_IMPORT void NOSP_X113_CALL glTexImage2D(unsigned int target, int level, int internalformat, int width, int height,
                                                  int border, unsigned int format, unsigned int type, const void* pixels);
NOSP_X113_IMPORT void NOSP_X113_CALL glTexSubImage2D(unsigned int target, int level, int xoffset, int yoffset, int width,
                                                     int height, unsigned int format, unsigned int type, const void* pixels);
}

namespace {

constexpr const char* kTag = "[x113_mip_residency]";
constexpr std::size_t kNoArm = std::numeric_limits<std::size_t>::max(); // no arm was timed before this round
constexpr unsigned int kGlTexture2D = 0x0DE1;
constexpr unsigned int kGlRgba = 0x1908;
constexpr unsigned int kGlRgba8 = 0x8058;
constexpr unsigned int kGlUnsignedByte = 0x1401;
constexpr unsigned int kGlVendor = 0x1F00;
constexpr unsigned int kGlRenderer = 0x1F01;
constexpr std::uint64_t kBytesPerTexel = 4;
constexpr std::uint32_t kMinInner = 64; // replays per timed sample: a sample must be long enough to time

struct Upload {
    std::uint32_t tex = 0;
    std::uint32_t mip = 0;
    std::uint32_t side = 0;
};

struct Arm {
    std::string name;
    std::vector<std::vector<Upload>> perView; // one list per entry of the view rows, in that order
};

struct Args {
    bool selfCheck = false;
    bool allowBattery = false;
    bool haveSeed = false;
    std::string viewRows;
    std::string out;
    std::vector<std::pair<std::string, std::string>> arms; // name, uploads path
    std::uint32_t textures = 0;
    std::uint32_t mips = 0;
    std::uint32_t baseSide = 0;
    std::uint32_t width = 1024;
    std::uint32_t height = 1024;
    std::uint32_t warmup = 5;
    std::uint32_t repeats = 20;
    std::uint32_t inner = kMinInner;
    std::uint32_t orderSeed = 0;
};

void PrintUsage() {
    std::fprintf(stderr,
                 "usage: nosp_x113_mip_residency_prefetch --self-check\n"
                 "       nosp_x113_mip_residency_prefetch --view-rows FILE --textures N --mips M --base-side S\n"
                 "                 --arm NAME=UPLOADS.csv [--arm ...] --out PREFIX [--width 1024] [--height 1024]\n"
                 "                 --warmup W --repeats R [--inner 64] --order-seed S [--allow-battery]\n"
                 "exit codes: 0 ok, 1 write failure, 2 usage or input error, 3 not on AC power without --allow-battery\n");
}

bool ToU32(const std::string& text, std::uint32_t& out) {
    if (text.empty() || text.find_first_not_of("0123456789") != std::string::npos) return false;
    const unsigned long value = std::strtoul(text.c_str(), nullptr, 10);
    if (value > std::numeric_limits<std::uint32_t>::max()) return false;
    out = static_cast<std::uint32_t>(value);
    return true;
}

bool ReadWholeFile(const std::string& path, std::string& text) {
    std::ifstream in(path, std::ios::binary);
    if (!in) return false;
    std::ostringstream buffer;
    buffer << in.rdbuf();
    text = buffer.str();
    return true;
}

// Splits "a,b,c,d" into exactly `count` unsigned decimal fields; false on anything else.
bool ParseFields(const std::string& line, std::uint32_t* out, std::size_t count) {
    std::size_t pos = 0;
    for (std::size_t i = 0; i < count; ++i) {
        const std::size_t comma = line.find(',', pos);
        const std::string token = line.substr(pos, comma == std::string::npos ? std::string::npos : comma - pos);
        if (!ToU32(token, out[i])) return false;
        if (comma == std::string::npos) return i + 1 == count;
        pos = comma + 1;
    }
    return false; // more fields than `count`
}

bool ReadViewRows(const std::string& text, std::vector<std::uint32_t>& views, std::string& error) {
    std::istringstream in(text);
    std::string line;
    while (std::getline(in, line)) {
        if (!line.empty() && line.back() == '\r') line.pop_back();
        if (line.empty() || line[0] == '#') continue;
        std::uint32_t view = 0;
        if (!ToU32(line, view)) {
            error = "a view row is not a whole number: " + line;
            return false;
        }
        views.push_back(view);
    }
    if (views.empty()) {
        error = "the view rows file lists no views";
        return false;
    }
    return true;
}

// Groups the uploads of one arm by view. Refuses a view that is not in the view rows, a texture or mip out of range, and a
// side that is not base_side >> mip. perView gets one list per entry of `views`, in that order.
bool ParseUploads(const std::string& text, const std::vector<std::uint32_t>& views, std::uint32_t textures, std::uint32_t mips,
                  std::uint32_t baseSide, std::vector<std::vector<Upload>>& perView, std::string& error) {
    perView.assign(views.size(), std::vector<Upload>());
    std::istringstream in(text);
    std::string line;
    bool header = false;
    while (std::getline(in, line)) {
        if (!line.empty() && line.back() == '\r') line.pop_back();
        if (line.empty() || line[0] == '#') continue;
        if (!header) {
            if (line != "view,tex,mip,side") {
                error = "the uploads header must be view,tex,mip,side";
                return false;
            }
            header = true;
            continue;
        }
        std::uint32_t f[4] = {0, 0, 0, 0};
        if (!ParseFields(line, f, 4)) {
            error = "a row is not view,tex,mip,side: " + line;
            return false;
        }
        const auto it = std::find(views.begin(), views.end(), f[0]);
        if (it == views.end()) {
            error = "a row names a view that is not in the view rows: " + line;
            return false;
        }
        if (f[1] >= textures || f[2] >= mips) {
            error = "a row names a texture or mip out of range: " + line;
            return false;
        }
        if (f[3] != (baseSide >> f[2])) {
            error = "a row's side is not base_side >> mip: " + line;
            return false;
        }
        perView[static_cast<std::size_t>(it - views.begin())].push_back(Upload{f[1], f[2], f[3]});
    }
    if (!header) {
        error = "the uploads file has no header";
        return false;
    }
    return true;
}

std::uint64_t UploadBytes(const std::vector<Upload>& uploads) {
    std::uint64_t total = 0;
    for (const Upload& u : uploads) total += static_cast<std::uint64_t>(u.side) * u.side * kBytesPerTexel;
    return total;
}

// One round's arm order: a permutation of the arms, redrawn while its first arm is the one timed last in the round before.
std::vector<std::size_t> RoundOrder(std::size_t count, std::mt19937& rng, std::size_t& last) {
    std::vector<std::size_t> order(count);
    std::iota(order.begin(), order.end(), std::size_t{0});
    for (int tries = 0; tries < 1000; ++tries) {
        std::shuffle(order.begin(), order.end(), rng);
        if (count < 2 || last == kNoArm || order.front() != last) break;
    }
    last = order.back();
    return order;
}

std::uint64_t MedianOf(std::vector<std::uint64_t> samples) {
    if (samples.empty()) return 0;
    std::sort(samples.begin(), samples.end());
    return samples[samples.size() / 2];
}

std::uint64_t MinOf(const std::vector<std::uint64_t>& samples) {
    return samples.empty() ? 0 : *std::min_element(samples.begin(), samples.end());
}

std::string GlString(unsigned int name) {
    const unsigned char* s = glGetString(name);
    return s != nullptr ? std::string(reinterpret_cast<const char*>(s)) : std::string("unknown");
}

// ---- self-check (no window, no GL) ----------------------------------------------------------------------------------

int RunSelfCheck() {
    int failures = 0;
    auto check = [&failures](bool ok, const char* what) {
        if (!ok) {
            ++failures;
            std::fprintf(stderr, "%s self-check FAILED: %s\n", kTag, what);
        }
    };

    const std::vector<std::uint32_t> views{4, 9};
    const std::string good = "view,tex,mip,side\n4,0,0,512\n4,3,2,128\n9,1,1,256\n";
    std::vector<std::vector<Upload>> perView;
    std::string error;
    check(ParseUploads(good, views, 64, 8, 512, perView, error), "a valid uploads file parses");
    check(perView.size() == 2 && perView[0].size() == 2 && perView[1].size() == 1, "uploads group by view");
    check(UploadBytes(perView[0]) == 512ull * 512ull * 4ull + 128ull * 128ull * 4ull, "bytes are side * side * 4");
    check(!ParseUploads("view,tex,mip,side\n4,0,0,256\n", views, 64, 8, 512, perView, error), "a side that is not base >> mip is refused");
    check(!ParseUploads("view,tex,mip,side\n5,0,0,512\n", views, 64, 8, 512, perView, error), "a view outside the view rows is refused");
    check(!ParseUploads("view,tex,mip,side\n4,64,0,512\n", views, 64, 8, 512, perView, error), "a texture out of range is refused");
    check(!ParseUploads("tex,view,mip,side\n4,0,0,512\n", views, 64, 8, 512, perView, error), "a wrong header is refused");

    std::mt19937 rng(20261313u);
    std::size_t last = kNoArm;
    bool permutation = true;
    bool repeated = false;
    for (int round = 0; round < 50; ++round) {
        const std::size_t before = last; // the arm timed last in the previous round
        const std::vector<std::size_t> order = RoundOrder(3, rng, last);
        std::vector<std::size_t> sorted = order;
        std::sort(sorted.begin(), sorted.end());
        if (sorted != std::vector<std::size_t>{0, 1, 2}) permutation = false;
        if (before != kNoArm && order.front() == before) repeated = true;
    }
    check(permutation, "each round is a permutation of the arms");
    check(!repeated, "no arm is timed twice in a row across rounds");

    const std::vector<std::uint64_t> samples{5, 1, 3, 7};
    check(MedianOf(samples) == 5 && MinOf(samples) == 1, "upper middle median and minimum");

    if (failures == 0) std::fprintf(stderr, "%s self-check ok\n", kTag);
    return failures == 0 ? 0 : 1;
}

// ---- argument parsing -----------------------------------------------------------------------------------------------

bool ParseArgs(int argc, char** argv, Args& a, std::string& error) {
    for (int i = 1; i < argc; ++i) {
        const std::string arg = argv[i];
        if (arg == "--self-check") {
            a.selfCheck = true;
            continue;
        }
        if (arg == "--allow-battery") {
            a.allowBattery = true;
            continue;
        }
        if (i + 1 >= argc) {
            error = arg + " needs a value";
            return false;
        }
        const std::string value = argv[++i];
        std::uint32_t n = 0;
        if (arg == "--view-rows") {
            a.viewRows = value;
        } else if (arg == "--out") {
            a.out = value;
        } else if (arg == "--arm") {
            const std::size_t eq = value.find('=');
            if (eq == std::string::npos || eq == 0 || eq + 1 == value.size()) {
                error = "--arm wants NAME=UPLOADS.csv";
                return false;
            }
            a.arms.emplace_back(value.substr(0, eq), value.substr(eq + 1));
        } else if (arg == "--textures" || arg == "--mips" || arg == "--base-side" || arg == "--width" || arg == "--height" ||
                   arg == "--warmup" || arg == "--repeats" || arg == "--inner" || arg == "--order-seed") {
            if (!ToU32(value, n)) {
                error = arg + " wants a whole number";
                return false;
            }
            if (arg == "--textures") a.textures = n;
            else if (arg == "--mips") a.mips = n;
            else if (arg == "--base-side") a.baseSide = n;
            else if (arg == "--width") a.width = n;
            else if (arg == "--height") a.height = n;
            else if (arg == "--warmup") a.warmup = n;
            else if (arg == "--repeats") a.repeats = n;
            else if (arg == "--inner") a.inner = n;
            else {
                a.orderSeed = n;
                a.haveSeed = true;
            }
        } else {
            error = "unknown argument " + arg;
            return false;
        }
    }
    if (a.selfCheck) return true;
    if (a.viewRows.empty() || a.out.empty() || a.arms.empty()) {
        error = "--view-rows, --out and at least one --arm are required";
        return false;
    }
    if (a.textures == 0 || a.mips == 0 || a.baseSide == 0) {
        error = "--textures, --mips and --base-side must be positive";
        return false;
    }
    if ((a.baseSide >> (a.mips - 1)) == 0) {
        error = "--base-side is too small for --mips levels";
        return false;
    }
    if (a.repeats == 0 || a.width == 0 || a.height == 0) {
        error = "--repeats, --width and --height must be positive";
        return false;
    }
    if (a.inner < kMinInner) {
        error = "--inner must be at least 64 (one timed sample replays the uploads that many times)";
        return false;
    }
    if (!a.haveSeed) {
        error = "--order-seed is required";
        return false;
    }
    return true;
}

// ---- the timed run --------------------------------------------------------------------------------------------------

int RunTool(const Args& a) {
    std::string text, error;
    if (!ReadWholeFile(a.viewRows, text)) {
        std::fprintf(stderr, "%s cannot read %s\n", kTag, a.viewRows.c_str());
        return 2;
    }
    std::vector<std::uint32_t> views;
    if (!ReadViewRows(text, views, error)) {
        std::fprintf(stderr, "%s %s\n", kTag, error.c_str());
        return 2;
    }

    std::vector<Arm> arms;
    arms.reserve(a.arms.size());
    for (const auto& [name, path] : a.arms) {
        Arm arm;
        arm.name = name;
        std::string uploads;
        if (!ReadWholeFile(path, uploads)) {
            std::fprintf(stderr, "%s cannot read %s\n", kTag, path.c_str());
            return 2;
        }
        if (!ParseUploads(uploads, views, a.textures, a.mips, a.baseSide, arm.perView, error)) {
            std::fprintf(stderr, "%s %s: %s\n", kTag, path.c_str(), error.c_str());
            return 2;
        }
        arms.push_back(std::move(arm));
    }

    // Power: a laptop on battery throttles, so the timing refuses to run unless --allow-battery.
    const int powerStart = nosp::tools::AcLineStatus();
    if (powerStart != 1 && !a.allowBattery) {
        std::fprintf(stderr, "%s not on AC power (%s); plug in or pass --allow-battery\n", kTag,
                     powerStart == 0 ? "on battery" : "unknown");
        return 3;
    }

    SetConfigFlags(FLAG_WINDOW_HIDDEN);
    InitWindow(static_cast<int>(a.width), static_cast<int>(a.height), "nosp_x113_mip_residency_prefetch");
    if (!IsWindowReady()) {
        std::fprintf(stderr, "%s no window or GL context\n", kTag);
        return 1;
    }
    const std::string renderer = GlString(kGlRenderer);
    const std::string vendor = GlString(kGlVendor);

    // The texture pool: every texture allocated with all its mip levels, once, before any timing.
    std::vector<unsigned int> ids(a.textures, 0u);
    glGenTextures(static_cast<int>(a.textures), ids.data());
    for (std::uint32_t t = 0; t < a.textures; ++t) {
        glBindTexture(kGlTexture2D, ids[t]);
        for (std::uint32_t m = 0; m < a.mips; ++m) {
            const int side = static_cast<int>(a.baseSide >> m);
            glTexImage2D(kGlTexture2D, static_cast<int>(m), static_cast<int>(kGlRgba8), side, side, 0, kGlRgba,
                         kGlUnsignedByte, nullptr);
        }
    }
    // The source pixels: one base-size image, read by every upload (a mip of side s reads its first s * s * 4 bytes).
    const std::size_t hostBytes = static_cast<std::size_t>(a.baseSide) * a.baseSide * kBytesPerTexel;
    std::vector<std::uint8_t> host(hostBytes);
    for (std::size_t i = 0; i < hostBytes; ++i) host[i] = static_cast<std::uint8_t>(i * 31u + 7u);

    // Samples are sized before the loop: arm by view by timed round.
    std::vector<std::vector<std::vector<std::uint64_t>>> samples(
        arms.size(), std::vector<std::vector<std::uint64_t>>(views.size(), std::vector<std::uint64_t>(a.repeats, 0)));

    std::mt19937 rng(a.orderSeed);
    std::size_t last = kNoArm;
    const std::uint32_t rounds = a.warmup + a.repeats;
    for (std::uint32_t r = 0; r < rounds; ++r) {
        const std::vector<std::size_t> order = RoundOrder(arms.size(), rng, last);
        for (const std::size_t k : order) {
            const Arm& arm = arms[k];
            for (std::size_t v = 0; v < views.size(); ++v) {
                const auto t0 = std::chrono::steady_clock::now();
                for (std::uint32_t rep = 0; rep < a.inner; ++rep) {
                    for (const Upload& u : arm.perView[v]) {
                        glBindTexture(kGlTexture2D, ids[u.tex]);
                        glTexSubImage2D(kGlTexture2D, static_cast<int>(u.mip), 0, 0, static_cast<int>(u.side),
                                        static_cast<int>(u.side), kGlRgba, kGlUnsignedByte, host.data());
                    }
                }
                glFinish();
                const auto t1 = std::chrono::steady_clock::now();
                if (r >= a.warmup) {
                    samples[k][v][r - a.warmup] = static_cast<std::uint64_t>(
                        std::chrono::duration_cast<std::chrono::nanoseconds>(t1 - t0).count());
                }
            }
        }
    }

    const int powerEnd = nosp::tools::AcLineStatus();
    if (powerEnd != 1 && !a.allowBattery) {
        std::fprintf(stderr, "%s power ended %s; the timings are not reported\n", kTag,
                     powerEnd == 0 ? "on battery" : "unknown");
        glDeleteTextures(static_cast<int>(a.textures), ids.data());
        CloseWindow();
        return 3;
    }

    // One key per header line, so the flow can read every value with a split on the first '='.
    std::string csv = "# nosp_x113_mip_residency_prefetch v1\n";
    char buf[512];
    csv += "# renderer=" + renderer + "\n";
    csv += "# vendor=" + vendor + "\n";
    std::snprintf(buf, sizeof buf, "# power_start=%d\n# power_end=%d\n# allow_battery=%d\n", powerStart, powerEnd,
                  a.allowBattery ? 1 : 0);
    csv += buf;
    std::snprintf(buf, sizeof buf, "# order_seed=%u\n# warmup=%u\n# repeats=%u\n# inner=%u\n", a.orderSeed, a.warmup,
                  a.repeats, a.inner);
    csv += buf;
    std::snprintf(buf, sizeof buf, "# width=%u\n# height=%u\n# textures=%u\n# mips=%u\n# base_side=%u\n", a.width, a.height,
                  a.textures, a.mips, a.baseSide);
    csv += buf;
    csv += "view,arm,uploads,bytes,stall_ns_median,stall_ns_min\n";
    for (std::size_t k = 0; k < arms.size(); ++k) {
        for (std::size_t v = 0; v < views.size(); ++v) {
            const std::vector<Upload>& uploads = arms[k].perView[v];
            const std::vector<std::uint64_t>& s = samples[k][v];
            std::snprintf(buf, sizeof buf, "%u,%s,%llu,%llu,%llu,%llu\n", static_cast<unsigned int>(views[v]),
                          arms[k].name.c_str(), static_cast<unsigned long long>(uploads.size()),
                          static_cast<unsigned long long>(UploadBytes(uploads)),
                          static_cast<unsigned long long>(MedianOf(s)), static_cast<unsigned long long>(MinOf(s)));
            csv += buf;
        }
    }

    glDeleteTextures(static_cast<int>(a.textures), ids.data());
    CloseWindow();

    const std::string path = a.out + "_stall.csv";
    std::ofstream out(path, std::ios::binary);
    if (!out) {
        std::fprintf(stderr, "%s cannot write %s\n", kTag, path.c_str());
        return 1;
    }
    out << csv;
    if (!out) {
        std::fprintf(stderr, "%s write failed for %s\n", kTag, path.c_str());
        return 1;
    }
    std::fprintf(stderr, "%s wrote %s (%zu arms, %zu views, %u timed rounds)\n", kTag, path.c_str(), arms.size(),
                 views.size(), a.repeats);
    return 0;
}

} // namespace

int main(int argc, char** argv) {
    Args a;
    std::string error;
    if (!ParseArgs(argc, argv, a, error)) {
        std::fprintf(stderr, "%s %s\n", kTag, error.c_str());
        PrintUsage();
        return 2;
    }
    if (a.selfCheck) return RunSelfCheck();
    return RunTool(a);
}
