// Playground idea 108 (adaptive froxel resolution per region from the camera position): the tool, as a STANDALONE project.
// Plan: .ignore/implementation/plan_adaptive_froxels.md, sections 3.2 and 3.4.
//
// This file holds the command line, the input readers, the arm parser and the self-check. The froxel passes (light
// injection, depth integration, the timed fog draw, the image error against the reference grid) are NOT written yet:
// TODO(main session) marks them below. Until they are, a --mode timing or --mode labels run checks its inputs and then exits
// with kExitError and a message, so nothing is measured by an unfinished pass.
//
// Exit codes (as idea 92): 0 PASS, 1 ERROR, 2 usage or a missing input, 3 no AC power (not checked here yet).

#include "x108_levels.hpp"

#include <charconv>
#include <cstdint>
#include <cstdio>
#include <fstream>
#include <iterator>
#include <stdexcept>
#include <string>
#include <string_view>
#include <system_error>
#include <vector>

namespace {

namespace x108 = nosp::x108;

constexpr int kExitPass = 0;
constexpr int kExitError = 1;
constexpr int kExitUsage = 2;

enum class Mode { None, Timing, Labels };
enum class ArmKind { Fixed, Reference, Learned };

struct Arm {
    std::string name;
    ArmKind kind = ArmKind::Fixed;
    std::string path;  // learned arms only: a uint8 (views, regions) file, row k for row k of --view-rows
};

struct Options {
    Mode mode = Mode::None;
    bool self_check = false;
    bool allow_battery = false;
    bool no_discrete = false;
    std::string mesh;
    std::string scene;
    std::string regions;
    std::string poses;
    std::string view_rows;
    std::string out;
    int width = 0;
    int height = 0;
    double fovy = 0.0;
    double eps = 0.002;
    int warmup = 5;
    int repeats = 20;
    unsigned long long order_seed = 0;
    std::vector<Arm> arms;
};

void PrintUsage() {
    std::fputs(
        "usage: nosp_x108_adaptive_froxels --self-check\n"
        "       nosp_x108_adaptive_froxels --mode timing|labels --mesh OBJ --scene JSON --regions BIN --poses CSV\n"
        "           --view-rows TXT --out PREFIX --width W --height H --fovy F [--warmup N] [--repeats N]\n"
        "           [--order-seed S] [--eps E] [--arm NAME=fixed|reference|learned:PATH]... [--allow-battery] [--no-discrete]\n",
        stderr);
}

// Parses NAME=KIND or NAME=learned:PATH. False with `error` set for an unknown kind or an empty name.
bool ParseArm(std::string_view text, Arm& arm, std::string& error) {
    const std::size_t eq = text.find('=');
    if (eq == std::string_view::npos || eq == 0) {
        error = "an arm must be NAME=KIND, got '" + std::string(text) + "'";
        return false;
    }
    arm.name = std::string(text.substr(0, eq));
    const std::string_view kind = text.substr(eq + 1);
    if (kind == "fixed") {
        arm.kind = ArmKind::Fixed;
    } else if (kind == "reference") {
        arm.kind = ArmKind::Reference;
    } else if (kind.starts_with("learned:") && kind.size() > 8) {
        arm.kind = ArmKind::Learned;
        arm.path = std::string(kind.substr(8));  // the rest, drive letters and colons included
    } else {
        error = "unknown arm kind '" + std::string(kind) + "' (fixed, reference or learned:PATH)";
        return false;
    }
    return true;
}

// Parses the argument list. False with `error` set on a bad or missing value.
bool ParseArgs(int argc, char** argv, Options& o, std::string& error) {
    auto value = [&](int& i, std::string& dst) -> bool {
        if (i + 1 >= argc) {
            error = std::string("missing value for ") + argv[i];
            return false;
        }
        dst = argv[++i];
        return true;
    };
    auto integer = [&](int& i, auto& dst) -> bool {
        std::string text;
        if (!value(i, text)) return false;
        const char* first = text.data();
        const char* last = text.data() + text.size();
        const auto [ptr, ec] = std::from_chars(first, last, dst);
        if (ec != std::errc{} || ptr != last) {
            error = std::string("not a number for ") + argv[i - 1] + ": " + text;
            return false;
        }
        return true;
    };
    for (int i = 1; i < argc; ++i) {
        const std::string_view a = argv[i];
        bool ok = true;
        if (a == "--self-check") {
            o.self_check = true;
        } else if (a == "--allow-battery") {
            o.allow_battery = true;
        } else if (a == "--no-discrete") {
            o.no_discrete = true;
        } else if (a == "--mode") {
            std::string m;
            ok = value(i, m);
            if (ok && m == "timing") o.mode = Mode::Timing;
            else if (ok && m == "labels") o.mode = Mode::Labels;
            else if (ok) { error = "mode must be timing or labels"; ok = false; }
        } else if (a == "--mesh") ok = value(i, o.mesh);
        else if (a == "--scene") ok = value(i, o.scene);
        else if (a == "--regions") ok = value(i, o.regions);
        else if (a == "--poses") ok = value(i, o.poses);
        else if (a == "--view-rows") ok = value(i, o.view_rows);
        else if (a == "--out") ok = value(i, o.out);
        else if (a == "--width") ok = integer(i, o.width);
        else if (a == "--height") ok = integer(i, o.height);
        else if (a == "--warmup") ok = integer(i, o.warmup);
        else if (a == "--repeats") ok = integer(i, o.repeats);
        else if (a == "--order-seed") ok = integer(i, o.order_seed);
        else if (a == "--fovy" || a == "--eps") {
            std::string text;
            ok = value(i, text);
            if (ok) {
                try {
                    const double v = std::stod(text);
                    if (a == "--fovy") o.fovy = v;
                    else o.eps = v;
                } catch (const std::exception&) {
                    error = "not a number for " + std::string(a) + ": " + text;
                    ok = false;
                }
            }
        } else if (a == "--arm") {
            std::string text;
            ok = value(i, text);
            Arm arm;
            if (ok && ParseArm(text, arm, error)) o.arms.push_back(std::move(arm));
            else ok = false;
        } else {
            error = "unknown argument " + std::string(a);
            return false;
        }
        if (!ok) return false;
    }
    return true;
}

bool FileExists(const std::string& path) {
    std::ifstream f(path, std::ios::binary);
    return f.good();
}

std::vector<unsigned char> ReadBytes(const std::string& path, std::string& error) {
    std::ifstream f(path, std::ios::binary);
    if (!f) {
        error = "cannot open " + path;
        return {};
    }
    return std::vector<unsigned char>(std::istreambuf_iterator<char>(f), std::istreambuf_iterator<char>());
}

// The view rows file: one integer per non-empty line (the same rows the flow writes with write_rows).
bool ReadViewRows(const std::string& path, std::vector<int>& rows, std::string& error) {
    std::ifstream f(path);
    if (!f) {
        error = "cannot open " + path;
        return false;
    }
    std::string line;
    while (std::getline(f, line)) {
        if (line.empty() || line.front() == '#') continue;
        int v = 0;
        const auto [ptr, ec] = std::from_chars(line.data(), line.data() + line.size(), v);
        if (ec != std::errc{} || v < 0) {
            error = "a view row is not a non-negative integer: " + line;
            return false;
        }
        rows.push_back(v);
    }
    if (rows.empty()) {
        error = "no view rows in " + path;
        return false;
    }
    return true;
}

// The regions file: int32 per group (little endian, as the flow writes it), each the region of that group. Returns the
// number of regions (max + 1), or -1 with `error` set.
int ReadRegions(const std::string& path, std::vector<std::int32_t>& of_group, std::string& error) {
    std::vector<unsigned char> raw = ReadBytes(path, error);
    if (raw.empty() || raw.size() % sizeof(std::int32_t) != 0) {
        if (error.empty()) error = path + " is not a whole number of int32 values";
        return -1;
    }
    of_group.resize(raw.size() / sizeof(std::int32_t));
    std::int32_t max_region = -1;
    for (std::size_t g = 0; g < of_group.size(); ++g) {
        std::int32_t v = 0;
        for (std::size_t b = 0; b < sizeof(v); ++b) {
            v |= static_cast<std::int32_t>(raw[g * sizeof(v) + b]) << (8 * b);
        }
        if (v < 0) {
            error = "a group has no region in " + path;
            return -1;
        }
        of_group[g] = v;
        if (v > max_region) max_region = v;
    }
    return max_region + 1;
}

int SelfCheck() {
    // The frozen grids of plan 3.2 and the Python core's froxel_dims: 80 x 45, 160 x 90, 320 x 180, depth 64 each.
    const x108::FroxelDims d0 = x108::FroxelDimsOf(0);
    const x108::FroxelDims d1 = x108::FroxelDimsOf(1);
    const x108::FroxelDims d2 = x108::FroxelDimsOf(2);
    const bool ok = d0.x == 80 && d0.y == 45 && d0.z == 64 && d1.x == 160 && d1.y == 90 && d1.z == 64 &&
                    d2.x == 320 && d2.y == 180 && d2.z == 64 && x108::FroxelCountOf(1) == 160LL * 90 * 64 &&
                    x108::kFixedLevel == 1 && x108::kReferenceLevel == 2;
    if (!ok) {
        std::fputs("self-check FAILED: the froxel levels differ from plan 3.2\n", stderr);
        return kExitError;
    }
    std::printf("self-check ok: levels 0, 1, 2 = 80x45x64, 160x90x64, 320x180x64 (fixed arm: level 1)\n");
    return kExitPass;
}

}  // namespace

int main(int argc, char** argv) {
    Options o;
    if (argc < 2) {
        PrintUsage();
        return kExitUsage;
    }
    std::string error;
    if (!ParseArgs(argc, argv, o, error)) {
        std::fprintf(stderr, "nosp_x108: %s\n", error.c_str());
        PrintUsage();
        return kExitUsage;
    }
    if (o.self_check) return SelfCheck();
    if (o.mode == Mode::None) {
        PrintUsage();
        return kExitUsage;
    }
    if (o.mesh.empty() || o.scene.empty() || o.regions.empty() || o.poses.empty() || o.view_rows.empty() || o.out.empty()) {
        std::fputs("nosp_x108: --mesh, --scene, --regions, --poses, --view-rows and --out are required\n", stderr);
        return kExitUsage;
    }
    for (const std::string* path : {&o.mesh, &o.scene, &o.regions, &o.poses, &o.view_rows}) {
        if (!FileExists(*path)) {
            std::fprintf(stderr, "nosp_x108: missing input %s\n", path->c_str());
            return kExitUsage;
        }
    }
    if (o.mode == Mode::Timing && o.arms.empty()) {
        std::fputs("nosp_x108: timing needs at least one --arm\n", stderr);
        return kExitUsage;
    }

    std::vector<int> views;
    if (!ReadViewRows(o.view_rows, views, error)) {
        std::fprintf(stderr, "nosp_x108: %s\n", error.c_str());
        return kExitError;
    }
    std::vector<std::int32_t> of_group;
    const int region_count = ReadRegions(o.regions, of_group, error);
    if (region_count < 1) {
        std::fprintf(stderr, "nosp_x108: %s\n", error.c_str());
        return kExitError;
    }
    // A learned arm is one level per (view row, region); the file must hold exactly that many bytes, each a valid level.
    for (const Arm& arm : o.arms) {
        if (arm.kind != ArmKind::Learned) continue;
        if (!FileExists(arm.path)) {
            std::fprintf(stderr, "nosp_x108: arm %s: missing levels file %s\n", arm.name.c_str(), arm.path.c_str());
            return kExitUsage;
        }
        const std::vector<unsigned char> levels = ReadBytes(arm.path, error);
        const std::size_t want = views.size() * static_cast<std::size_t>(region_count);
        if (levels.size() != want) {
            std::fprintf(stderr, "nosp_x108: arm %s: %zu level bytes, expected %zu (views x regions)\n", arm.name.c_str(),
                         levels.size(), want);
            return kExitError;
        }
        for (unsigned char l : levels) {
            if (l >= x108::kLevels) {
                std::fprintf(stderr, "nosp_x108: arm %s: level %u is not 0, 1 or 2\n", arm.name.c_str(), static_cast<unsigned>(l));
                return kExitError;
            }
        }
    }

    // TODO(main session): the froxel passes of plan 3.4, in this order.
    //   1. Load the mesh (--mesh) and the scene JSON (--scene: lights and fog boxes), and upload them as idea 92's tool does.
    //   2. Per view row: the camera from --poses (the row's pose), the view-space froxel grid of each region's level
    //      (x96 or x108 dims from FroxelDimsOf), then light injection and the depth integration into the fog volume.
    //   3. Timing mode: the N = 64 passes per GL_TIME_ELAPSED query (x97_gl_timer.hpp, compiled by path), warm-up and
    //      repeats, idea 80's order rule with --order-seed, one row per (view, arm) in PREFIX_timing.csv (columns as
    //      nosp::x108 TIMING_COLUMNS in the Python core: view,arm,froxels,gpu_ns_median,gpu_ns_min,cpu_ns_median,
    //      image_error_mean), and the '# key=value' header lines (renderer, order_seed, warmup, repeats, passes_per_query).
    //   4. Labels mode: per row and region, the mean absolute transmittance error of levels 0, 1 and 2 against the
    //      reference level, written to PREFIX_error.bin as float32 (views, regions, 3) and PREFIX_labels_header.txt.
    //   5. The image error of every timed arm against the reference level, into image_error_mean.
    std::fprintf(stderr,
                 "nosp_x108: %zu view rows, %d regions, %zu arms; the froxel passes are not written yet (TODO(main session), "
                 "plan 3.4)\n",
                 views.size(), region_count, o.arms.size());
    return kExitError;
}
