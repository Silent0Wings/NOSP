// nosp_x107_clustered_depth_slices - idea 107 (learned depth slicing of the camera-aligned light clusters): the CPU time of
// the clustered binning of each view, single thread, for each arm of the plan (fixed logarithmic slices, a constant gamma,
// or the learned gamma). Plan: .ignore/implementation/plan_clustered_depth_slices.md, sections 3.5 and 4. The binning is in
// x107_binning. Only the arm-dependent binning is timed; the view transform of each view is prepared before the rounds.
//
//   nosp_x107_clustered_depth_slices --self-check
//   nosp_x107_clustered_depth_slices --poses CSV --lights CSV --plan CSV --view-rows FILE --out PREFIX
//                        --slices K --tiles-x X --tiles-y Y --capacity C --width W --height H
//                        --warmup W --repeats R --picks N --order-seed S [--no-discrete] [--allow-battery]
//
// Inputs: --poses is idea 95's poses.csv (a '#' comment line, then index,px,py,pz,tx,ty,tz,ux,uy,uz,fovy,...). --lights is
// a CSV with the header x,y,z,r. --plan is a CSV with the header view,arm,gamma,near,far (one row per view and arm, written
// by the flow). --view-rows is one pose index per line.
//
// Writes PREFIX_pick.csv: '# key=value' header lines (renderer, vendor, warmup, repeats, picks, order_seed, order, slices,
// tiles_x, tiles_y, capacity, lights, power, no_discrete, adjacent_same_arm), then the columns
// view,arm,light_tests,empty_clusters,overfull_clusters,occupied_clusters,active_lights,median_ns,min_ns (active_lights:
// the lights on the screen in front of the camera, the only ones binned). median_ns and min_ns are PER BINNING: the
// steady_clock time of N = --picks consecutive binnings divided by N.
// Exit codes: 0 ok, 1 write failure, 2 usage or input error, 3 not on AC power without --allow-battery.
//
// Round order (idea 80's rule): one std::mt19937 stream seeded by --order-seed; each round is drawn one pair at a time from
// the pairs whose arm differs from the arm before it, so no two adjacent pairs share an arm, across round boundaries and
// through the warm-up. A dead end redraws the round. adjacent_same_arm counts the adjacent equal arms actually timed and must
// be 0. The order is drawn before each round's timer starts. --no-discrete only records the request in the header (the
// exports are compiled in by CMake).

#include "x107_binning.hpp"

#include "PowerStatus.hpp"

#include "raylib.h"

#include <algorithm>
#include <chrono>
#include <cstddef>
#include <cstdint>
#include <cstdio>
#include <cstdlib>
#include <fstream>
#include <map>
#include <random>
#include <sstream>
#include <string>
#include <vector>

// glGetString is GL 1.1, exported by opengl32. Declared here, as idea 97 does, so <GL/gl.h> and the Windows headers stay out
// of this file (windows.h would define near and far as macros). Global scope: C linkage.
#if defined(_WIN32)
extern "C" __declspec(dllimport) const unsigned char* __stdcall glGetString(unsigned int name);
#else
extern "C" const unsigned char* glGetString(unsigned int name);
#endif

using nosp::x107::BinCounts;
using nosp::x107::Binner;
using nosp::x107::Light;
using nosp::x107::Pose;
using nosp::x107::PreparedView;
using nosp::x107::PrepareView;
using nosp::x107::Vec3;

// Hybrid-graphics hints, as idea 97's: read by the driver when the exe starts.
#if !defined(NOSP_X107_DISCRETE_EXPORTS)
#define NOSP_X107_DISCRETE_EXPORTS 0
#endif
#if NOSP_X107_DISCRETE_EXPORTS && defined(_WIN32)
extern "C" {
__declspec(dllexport) unsigned long NvOptimusEnablement = 1;
__declspec(dllexport) int AmdPowerXpressRequestHighPerformance = 1;
}
constexpr int kDiscreteExportsCompiled = 1;
#else
constexpr int kDiscreteExportsCompiled = 0;
#endif

namespace {

constexpr const char* kTag = "[x107_binning]";
constexpr const char* kOrderRule = "idea80_no_adjacent_same_arm";

struct PlanRow {
    int view = 0;
    std::string arm;
    double gamma = 1.0;
    double zNear = 0.0;
    double zFar = 0.0;
};

struct Args {
    bool selfCheck = false;
    bool noDiscrete = false;
    bool allowBattery = false;
    std::string posesPath;
    std::string lightsPath;
    std::string planPath;
    std::string viewRowsPath;
    std::string outPrefix;
    std::uint32_t slices = 0;
    std::uint32_t tilesX = 0;
    std::uint32_t tilesY = 0;
    std::uint32_t capacity = 0;
    std::uint32_t width = 0;
    std::uint32_t height = 0;
    std::uint32_t warmup = 0;
    std::uint32_t repeats = 0;
    std::uint32_t picks = 0;
    std::uint32_t orderSeed = 0;
};

void Usage() {
    std::fprintf(stderr,
                 "usage: nosp_x107_clustered_depth_slices --self-check\n"
                 "       nosp_x107_clustered_depth_slices --poses CSV --lights CSV --plan CSV --view-rows FILE --out PREFIX\n"
                 "                        --slices K --tiles-x X --tiles-y Y --capacity C --width W --height H\n"
                 "                        --warmup W --repeats R --picks N --order-seed S [--no-discrete] [--allow-battery]\n"
                 "exit codes: 0 ok, 1 write failure, 2 usage or input error, 3 not on AC power without --allow-battery\n");
}

bool ParseU32(const std::string& s, std::uint32_t& out) {
    if (s.empty() || s[0] == '-' || s[0] == '+') return false;
    char* end = nullptr;
    const unsigned long long v = std::strtoull(s.c_str(), &end, 10);
    if (end == s.c_str() || *end != '\0' || v > 0xFFFFFFFFULL) return false;
    out = static_cast<std::uint32_t>(v);
    return true;
}

bool ParseArgs(int argc, char** argv, Args& a) {
    for (int i = 1; i < argc; ++i) {
        const std::string arg = argv[i];
        if (arg == "--self-check") { a.selfCheck = true; continue; }
        if (arg == "--no-discrete") { a.noDiscrete = true; continue; }
        if (arg == "--allow-battery") { a.allowBattery = true; continue; }
        if (i + 1 >= argc) {
            std::fprintf(stderr, "%s %s needs a value\n", kTag, arg.c_str());
            return false;
        }
        const std::string value = argv[++i];
        bool ok = true;
        if (arg == "--poses") a.posesPath = value;
        else if (arg == "--lights") a.lightsPath = value;
        else if (arg == "--plan") a.planPath = value;
        else if (arg == "--view-rows") a.viewRowsPath = value;
        else if (arg == "--out") a.outPrefix = value;
        else if (arg == "--slices") ok = ParseU32(value, a.slices);
        else if (arg == "--tiles-x") ok = ParseU32(value, a.tilesX);
        else if (arg == "--tiles-y") ok = ParseU32(value, a.tilesY);
        else if (arg == "--capacity") ok = ParseU32(value, a.capacity);
        else if (arg == "--width") ok = ParseU32(value, a.width);
        else if (arg == "--height") ok = ParseU32(value, a.height);
        else if (arg == "--warmup") ok = ParseU32(value, a.warmup);
        else if (arg == "--repeats") ok = ParseU32(value, a.repeats);
        else if (arg == "--picks") ok = ParseU32(value, a.picks);
        else if (arg == "--order-seed") ok = ParseU32(value, a.orderSeed);
        else {
            std::fprintf(stderr, "%s unknown flag %s\n", kTag, arg.c_str());
            return false;
        }
        if (!ok) {
            std::fprintf(stderr, "%s %s has a bad value %s\n", kTag, arg.c_str(), value.c_str());
            return false;
        }
    }
    return true;
}

// Splits one CSV line on commas (no quoting: every field is a number or a short name).
std::vector<std::string> Fields(const std::string& line) {
    std::vector<std::string> out;
    std::string cell;
    std::istringstream in(line);
    while (std::getline(in, cell, ',')) {
        while (!cell.empty() && (cell.back() == '\r' || cell.back() == ' ')) cell.pop_back();
        out.push_back(cell);
    }
    return out;
}

// Reads a CSV with a header line, skipping '#' lines. The header maps column names to indices.
bool ReadTable(const std::string& path, std::vector<std::string>& header, std::vector<std::vector<std::string>>& rows) {
    std::ifstream in(path);
    if (!in) return false;
    std::string line;
    bool haveHeader = false;
    while (std::getline(in, line)) {
        if (line.empty() || line[0] == '#') continue;
        if (!haveHeader) {
            header = Fields(line);
            haveHeader = true;
            continue;
        }
        rows.push_back(Fields(line));
    }
    return haveHeader;
}

int ColumnOf(const std::vector<std::string>& header, const char* name) {
    for (std::size_t i = 0; i < header.size(); ++i) {
        if (header[i] == name) return static_cast<int>(i);
    }
    return -1;
}

bool LoadPoses(const std::string& path, std::map<int, Pose>& poses) {
    std::vector<std::string> header;
    std::vector<std::vector<std::string>> rows;
    if (!ReadTable(path, header, rows)) return false;
    const char* names[] = {"index", "px", "py", "pz", "tx", "ty", "tz", "ux", "uy", "uz", "fovy"};
    int col[11];
    for (int k = 0; k < 11; ++k) {
        col[k] = ColumnOf(header, names[k]);
        if (col[k] < 0) return false;
    }
    for (const auto& r : rows) {
        const std::size_t need = static_cast<std::size_t>(*std::max_element(col, col + 11)) + 1;
        if (r.size() < need) return false;
        Pose p;
        const int index = std::atoi(r[col[0]].c_str());
        p.camera = Vec3{std::atof(r[col[1]].c_str()), std::atof(r[col[2]].c_str()), std::atof(r[col[3]].c_str())};
        p.target = Vec3{std::atof(r[col[4]].c_str()), std::atof(r[col[5]].c_str()), std::atof(r[col[6]].c_str())};
        p.up = Vec3{std::atof(r[col[7]].c_str()), std::atof(r[col[8]].c_str()), std::atof(r[col[9]].c_str())};
        p.fovyDeg = std::atof(r[col[10]].c_str());
        poses[index] = p;
    }
    return !poses.empty();
}

bool LoadLights(const std::string& path, std::vector<Light>& lights) {
    std::vector<std::string> header;
    std::vector<std::vector<std::string>> rows;
    if (!ReadTable(path, header, rows)) return false;
    const int cx = ColumnOf(header, "x"), cy = ColumnOf(header, "y"), cz = ColumnOf(header, "z"), cr = ColumnOf(header, "r");
    if (cx < 0 || cy < 0 || cz < 0 || cr < 0) return false;
    for (const auto& r : rows) {
        if (r.size() < 4) return false;
        lights.push_back(Light{std::atof(r[cx].c_str()), std::atof(r[cy].c_str()), std::atof(r[cz].c_str()),
                               std::atof(r[cr].c_str())});
    }
    return !lights.empty();
}

bool LoadPlan(const std::string& path, std::vector<PlanRow>& plan, std::vector<std::string>& arms) {
    std::vector<std::string> header;
    std::vector<std::vector<std::string>> rows;
    if (!ReadTable(path, header, rows)) return false;
    const int cv = ColumnOf(header, "view"), ca = ColumnOf(header, "arm"), cg = ColumnOf(header, "gamma");
    const int cn = ColumnOf(header, "near"), cf = ColumnOf(header, "far");
    if (cv < 0 || ca < 0 || cg < 0 || cn < 0 || cf < 0) return false;
    for (const auto& r : rows) {
        if (r.size() < 5) return false;
        PlanRow p;
        p.view = std::atoi(r[cv].c_str());
        p.arm = r[ca];
        p.gamma = std::atof(r[cg].c_str());
        p.zNear = std::atof(r[cn].c_str());
        p.zFar = std::atof(r[cf].c_str());
        if (!(p.zNear > 0.0 && p.zFar > p.zNear && p.gamma > 0.0)) return false;
        plan.push_back(p);
        if (std::find(arms.begin(), arms.end(), p.arm) == arms.end()) arms.push_back(p.arm);
    }
    return !plan.empty();
}

bool LoadViewRows(const std::string& path, std::vector<int>& views) {
    std::ifstream in(path);
    if (!in) return false;
    std::string line;
    while (std::getline(in, line)) {
        if (line.empty()) continue;
        views.push_back(std::atoi(line.c_str()));
    }
    return !views.empty();
}

struct PairKey {
    std::size_t view;  // index into the view list
    std::size_t arm;   // index into the arm list
};

// One round's order (idea 80's rule): drawn one pair at a time from the pairs whose arm differs from the arm before it, the
// previous round's last arm included. A dead end (only the previous arm is left) draws the round again.
bool RoundOrder(std::mt19937& rng, const std::vector<PairKey>& pairs, bool hasPrevious, std::size_t previousArm,
                std::vector<PairKey>& out) {
    for (int attempt = 0; attempt < 1000; ++attempt) {
        std::vector<PairKey> left = pairs;
        out.clear();
        bool havePrev = hasPrevious;
        std::size_t prev = previousArm;
        bool deadEnd = false;
        while (!left.empty()) {
            std::vector<std::size_t> eligible;
            for (std::size_t i = 0; i < left.size(); ++i) {
                if (!havePrev || left[i].arm != prev) eligible.push_back(i);
            }
            if (eligible.empty()) {
                deadEnd = true;
                break;
            }
            std::uniform_int_distribution<std::size_t> pick(0, eligible.size() - 1);
            const std::size_t i = eligible[pick(rng)];
            out.push_back(left[i]);
            prev = left[i].arm;
            havePrev = true;
            left.erase(left.begin() + static_cast<std::ptrdiff_t>(i));
        }
        if (!deadEnd) return true;
    }
    return false;
}

std::string GlText(unsigned int name) {
    const unsigned char* s = glGetString(name);
    return s ? reinterpret_cast<const char*>(s) : "unknown";
}

} // namespace

int main(int argc, char** argv) {
    Args a;
    if (!ParseArgs(argc, argv, a)) {
        Usage();
        return 2;
    }
    if (a.selfCheck) {
        const bool ok = nosp::x107::SelfCheck();
        std::printf("%s self-check %s\n", kTag, ok ? "ok" : "FAILED");
        return ok ? 0 : 2;
    }
    if (a.posesPath.empty() || a.lightsPath.empty() || a.planPath.empty() || a.viewRowsPath.empty() || a.outPrefix.empty() ||
        a.slices < 1 || a.tilesX < 1 || a.tilesY < 1 || a.width < 1 || a.height < 1 || a.picks < 1 || a.repeats < 1) {
        std::fprintf(stderr, "%s missing or zero required argument\n", kTag);
        Usage();
        return 2;
    }

    // Inputs: every one is read and checked before any timing.
    std::map<int, Pose> poses;
    std::vector<Light> lights;
    std::vector<PlanRow> plan;
    std::vector<std::string> arms;
    std::vector<int> viewRows;
    if (!LoadPoses(a.posesPath, poses) || !LoadLights(a.lightsPath, lights) || !LoadPlan(a.planPath, plan, arms) ||
        !LoadViewRows(a.viewRowsPath, viewRows)) {
        std::fprintf(stderr, "%s could not read the poses, lights, plan or view rows\n", kTag);
        return 2;
    }
    if (arms.size() < 2) {
        std::fprintf(stderr, "%s the order rule needs at least two arms (the plan has %zu)\n", kTag, arms.size());
        return 2;
    }
    for (const int v : viewRows) {
        if (poses.find(v) == poses.end()) {
            std::fprintf(stderr, "%s view %d has no pose\n", kTag, v);
            return 2;
        }
    }
    if (plan.size() != viewRows.size() * arms.size()) {
        std::fprintf(stderr, "%s the plan has %zu rows, expected %zu (views x arms)\n", kTag, plan.size(),
                     viewRows.size() * arms.size());
        return 2;
    }

    const int acStatus = nosp::tools::AcLineStatus();
    if (acStatus != 1 && !a.allowBattery) {
        std::fprintf(stderr, "%s power: %d -- refusing to time (about 3x throttling); plug in or pass --allow-battery\n",
                     kTag, acStatus);
        return 3;
    }

    // The renderer name for the header: a hidden window and its GL context, then closed before any timing.
    std::string renderer = "unknown";
    std::string vendor = "unknown";
    SetConfigFlags(FLAG_WINDOW_HIDDEN);
    InitWindow(64, 64, "nosp_x107_clustered_depth_slices");
    if (IsWindowReady()) {
        renderer = GlText(0x1F01);  // GL_RENDERER
        vendor = GlText(0x1F00);    // GL_VENDOR
        CloseWindow();
    }

    // The plan row of each (view, arm) pair, looked up once here (not inside the timed loop).
    std::map<std::pair<int, std::string>, const PlanRow*> rowOf;
    for (const auto& p : plan) rowOf[{p.view, p.arm}] = &p;
    std::vector<PairKey> pairs;
    std::vector<const PlanRow*> rowOfSlot;  // index view * arms + arm
    for (std::size_t v = 0; v < viewRows.size(); ++v) {
        for (std::size_t k = 0; k < arms.size(); ++k) {
            const auto it = rowOf.find({viewRows[v], arms[k]});
            if (it == rowOf.end()) {
                std::fprintf(stderr, "%s the plan has no row for view %d arm %s\n", kTag, viewRows[v], arms[k].c_str());
                return 2;
            }
            pairs.push_back(PairKey{v, k});
            rowOfSlot.push_back(it->second);
        }
    }

    // The arm-independent part of every view, prepared once, outside the timed loop.
    const double aspect = static_cast<double>(a.width) / static_cast<double>(a.height);
    std::vector<PreparedView> prepared(viewRows.size());
    for (std::size_t v = 0; v < viewRows.size(); ++v) {
        PrepareView(poses[viewRows[v]], lights.data(), lights.size(), a.tilesX, a.tilesY, aspect, prepared[v]);
    }
    Binner binner;
    binner.Reserve(a.slices, a.tilesX, a.tilesY, a.capacity);

    std::vector<std::vector<double>> samples(pairs.size());
    std::vector<BinCounts> lastCounts(pairs.size());
    std::mt19937 rng(a.orderSeed);
    const std::uint32_t rounds = a.warmup + a.repeats;
    bool havePrevious = false;
    std::size_t previousArm = 0;
    std::uint64_t adjacentSameArm = 0;
    std::vector<PairKey> order;
    volatile std::uint64_t sink = 0;
    for (std::uint32_t round = 0; round < rounds; ++round) {
        if (!RoundOrder(rng, pairs, havePrevious, previousArm, order)) {
            std::fprintf(stderr, "%s the order rule drew no round in 1000 attempts\n", kTag);
            return 2;
        }
        for (const PairKey& key : order) {
            if (havePrevious && key.arm == previousArm) ++adjacentSameArm;
            havePrevious = true;
            previousArm = key.arm;
            const PlanRow& row = *rowOfSlot[key.view * arms.size() + key.arm];
            const PreparedView& view = prepared[key.view];
            const auto t0 = std::chrono::steady_clock::now();
            for (std::uint32_t i = 0; i < a.picks; ++i) {
                sink = sink + binner.Run(view, row.zNear, row.zFar, row.gamma);
            }
            const auto t1 = std::chrono::steady_clock::now();
            const std::size_t slot = key.view * arms.size() + key.arm;
            if (round >= a.warmup) {
                const double ns = std::chrono::duration<double, std::nano>(t1 - t0).count() / static_cast<double>(a.picks);
                samples[slot].push_back(ns);
                binner.Summarise(lastCounts[slot]);  // untimed: the counters of this arm's last binning
            }
        }
    }

    // Output: the header, then one row per (view, arm).
    const std::string outPath = a.outPrefix + "_pick.csv";
    std::ofstream out(outPath);
    if (!out) {
        std::fprintf(stderr, "%s cannot write %s\n", kTag, outPath.c_str());
        return 1;
    }
    out << "# renderer=" << renderer << "\n";
    out << "# vendor=" << vendor << "\n";
    out << "# warmup=" << a.warmup << "\n# repeats=" << a.repeats << "\n# picks=" << a.picks << "\n";
    out << "# order_seed=" << a.orderSeed << "\n# order=" << kOrderRule << "\n# slices=" << a.slices << "\n";
    out << "# tiles_x=" << a.tilesX << "\n# tiles_y=" << a.tilesY << "\n# capacity=" << a.capacity << "\n";
    out << "# lights=" << lights.size() << "\n# power=" << acStatus << "\n# no_discrete=" << (a.noDiscrete ? 1 : 0) << "\n";
    out << "# discrete_exports_compiled=" << kDiscreteExportsCompiled << "\n";
    out << "# adjacent_same_arm=" << adjacentSameArm << "\n";
    out << "view,arm,light_tests,empty_clusters,overfull_clusters,occupied_clusters,active_lights,median_ns,min_ns\n";
    for (std::size_t v = 0; v < viewRows.size(); ++v) {
        for (std::size_t k = 0; k < arms.size(); ++k) {
            const std::size_t slot = v * arms.size() + k;
            std::vector<double> s = samples[slot];
            std::sort(s.begin(), s.end());
            const double median = s.empty() ? 0.0 : (s.size() % 2 ? s[s.size() / 2] : 0.5 * (s[s.size() / 2 - 1] + s[s.size() / 2]));
            const double minimum = s.empty() ? 0.0 : s.front();
            const BinCounts& c = lastCounts[slot];
            out << viewRows[v] << "," << arms[k] << "," << c.tests << "," << c.empty << "," << c.overfull << ","
                << c.occupied << "," << prepared[v].Count() << "," << median << "," << minimum << "\n";
        }
    }
    if (!out) {
        std::fprintf(stderr, "%s write failed for %s\n", kTag, outPath.c_str());
        return 1;
    }
    std::printf("%s wrote %s (%zu views, %zu arms, %u rounds, adjacent same arm %llu)\n", kTag, outPath.c_str(), viewRows.size(),
                arms.size(), rounds, static_cast<unsigned long long>(adjacentSameArm));
    return 0;
}
