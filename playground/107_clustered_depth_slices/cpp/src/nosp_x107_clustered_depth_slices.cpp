// nosp_x107_clustered_depth_slices - idea 107 (learned depth slicing of the camera-aligned light clusters): the CPU time of
// the clustered binning of each view, single thread, for each arm of the plan (fixed logarithmic slices, or the learned
// gamma). Plan: .ignore/implementation/plan_clustered_depth_slices.md, sections 3.5 and 4. The binning is in x107_binning.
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
// Writes PREFIX_pick.csv: '# key=value' header lines (renderer, vendor, warmup, repeats, picks, order_seed, slices, tiles_x,
// tiles_y, capacity, power, no_discrete), then the columns view,arm,light_tests,empty_clusters,overfull_clusters,median_ns,
// min_ns. median_ns and min_ns are PER BINNING: the steady_clock time of N = --picks consecutive binnings divided by N.
// Exit codes: 0 ok, 1 write failure, 2 usage or input error, 3 not on AC power without --allow-battery.
//
// Round order: one std::mt19937 stream seeded by --order-seed; each round shuffles the (view, arm) pairs, and a round is
// redrawn when its first pair is the last pair of the round before (no pair is timed twice in a row). Warm-up rounds are
// discarded. --no-discrete only records the request in the header (the exports are compiled in by CMake).

#include "x107_binning.hpp"

#include "PowerStatus.hpp"

#include "raylib.h"

#include <GL/gl.h>

#include <algorithm>
#include <chrono>
#include <cmath>
#include <cstdint>
#include <cstdio>
#include <cstdlib>
#include <fstream>
#include <map>
#include <random>
#include <sstream>
#include <string>
#include <vector>

using nosp::x107::BinCounts;
using nosp::x107::Binner;
using nosp::x107::Light;
using nosp::x107::Pose;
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

struct PlanRow {
    int view = 0;
    std::string arm;
    double gamma = 1.0;
    double near = 0.0;
    double far = 0.0;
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
        p.near = std::atof(r[cn].c_str());
        p.far = std::atof(r[cf].c_str());
        if (!(p.near > 0.0 && p.far > p.near && p.gamma > 0.0)) return false;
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

// One round's order: shuffled, and redrawn while its first pair is the last pair of the round before.
std::vector<PairKey> RoundOrder(std::mt19937& rng, std::vector<PairKey> pairs, const PairKey* previousLast) {
    for (int attempt = 0; attempt < 10000; ++attempt) {
        std::shuffle(pairs.begin(), pairs.end(), rng);
        if (previousLast == nullptr || pairs.empty() ||
            !(pairs.front().view == previousLast->view && pairs.front().arm == previousLast->arm)) {
            break;
        }
    }
    return pairs;
}

std::string RendererName() {
    const unsigned char* r = glGetString(GL_RENDERER);
    return r ? reinterpret_cast<const char*>(r) : "unknown";
}

std::string VendorName() {
    const unsigned char* v = glGetString(GL_VENDOR);
    return v ? reinterpret_cast<const char*>(v) : "unknown";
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
        renderer = RendererName();
        vendor = VendorName();
        CloseWindow();
    }

    // Pairs of (view, arm): the plan row of each pair gives its gamma, near and far.
    std::map<std::pair<int, std::string>, const PlanRow*> rowOf;
    for (const auto& p : plan) rowOf[{p.view, p.arm}] = &p;
    std::vector<PairKey> pairs;
    for (std::size_t v = 0; v < viewRows.size(); ++v) {
        for (std::size_t k = 0; k < arms.size(); ++k) {
            if (rowOf.find({viewRows[v], arms[k]}) == rowOf.end()) {
                std::fprintf(stderr, "%s the plan has no row for view %d arm %s\n", kTag, viewRows[v], arms[k].c_str());
                return 2;
            }
            pairs.push_back(PairKey{v, k});
        }
    }

    Binner binner;
    binner.Reserve(lights.size(), a.slices, a.tilesX, a.tilesY, a.capacity);
    const double aspect = static_cast<double>(a.width) / static_cast<double>(a.height);

    std::vector<std::vector<double>> samples(pairs.size());
    std::vector<BinCounts> lastCounts(pairs.size());
    std::mt19937 rng(a.orderSeed);
    const std::uint32_t rounds = a.warmup + a.repeats;
    const PairKey* previousLast = nullptr;
    PairKey last{};
    volatile std::uint64_t sink = 0;
    for (std::uint32_t round = 0; round < rounds; ++round) {
        const std::vector<PairKey> order = RoundOrder(rng, pairs, previousLast);
        for (const PairKey& key : order) {
            const int view = viewRows[key.view];
            const PlanRow& row = *rowOf[{view, arms[key.arm]}];
            const Pose& pose = poses[view];
            BinCounts counts{};
            const auto t0 = std::chrono::steady_clock::now();
            for (std::uint32_t i = 0; i < a.picks; ++i) {
                binner.Run(pose, lights.data(), lights.size(), row.near, row.far, row.gamma, aspect, counts);
                sink = sink + counts.tests;
            }
            const auto t1 = std::chrono::steady_clock::now();
            const std::size_t slot = key.view * arms.size() + key.arm;
            if (round >= a.warmup) {
                const double ns = std::chrono::duration<double, std::nano>(t1 - t0).count() / static_cast<double>(a.picks);
                samples[slot].push_back(ns);
                lastCounts[slot] = counts;
            }
            last = key;
        }
        previousLast = &last;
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
    out << "# order_seed=" << a.orderSeed << "\n# slices=" << a.slices << "\n# tiles_x=" << a.tilesX << "\n";
    out << "# tiles_y=" << a.tilesY << "\n# capacity=" << a.capacity << "\n# lights=" << lights.size() << "\n";
    out << "# power=" << acStatus << "\n# no_discrete=" << (a.noDiscrete ? 1 : 0) << "\n";
    out << "# discrete_exports_compiled=" << kDiscreteExportsCompiled << "\n";
    out << "view,arm,light_tests,empty_clusters,overfull_clusters,median_ns,min_ns\n";
    for (std::size_t v = 0; v < viewRows.size(); ++v) {
        for (std::size_t k = 0; k < arms.size(); ++k) {
            const std::size_t slot = v * arms.size() + k;
            std::vector<double> s = samples[slot];
            std::sort(s.begin(), s.end());
            const double median = s.empty() ? 0.0 : (s.size() % 2 ? s[s.size() / 2] : 0.5 * (s[s.size() / 2 - 1] + s[s.size() / 2]));
            const double minimum = s.empty() ? 0.0 : s.front();
            const BinCounts& c = lastCounts[slot];
            out << viewRows[v] << "," << arms[k] << "," << c.tests << "," << c.empty << "," << c.overfull << ","
                << median << "," << minimum << "\n";
        }
    }
    if (!out) {
        std::fprintf(stderr, "%s write failed for %s\n", kTag, outPath.c_str());
        return 1;
    }
    std::printf("%s wrote %s (%zu views, %zu arms, %u rounds)\n", kTag, outPath.c_str(), viewRows.size(), arms.size(), rounds);
    return 0;
}
