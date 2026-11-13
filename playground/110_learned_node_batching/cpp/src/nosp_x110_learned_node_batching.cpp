// nosp_x110_learned_node_batching - idea 110 (learned batching of tree nodes per camera region): GPU time of one draw call per
// batch, single query per timed unit. Plan: .ignore/implementation/plan_learned_node_batching.md, sections 3.3 and 3.4.
// Idea 92's tool, copied, with the removal rows replaced by a batch table (x110_batches.hpp).
//
//   nosp_x110_learned_node_batching --self-check
//   nosp_x110_learned_node_batching [--mesh OBJ] --target x,y,z --shell-distances a,b,c --directions N --max-group N
//       --margin X --poses CSV --view-rows FILE --out PREFIX --width 1024 --height 1024 --fovy F --warmup W
//       --repeats R --order-seed S --views V --groups G --arm NAME=batches:PATH ... [--no-discrete] [--allow-battery]
//
// Writes PREFIX_draw.csv (columns view,arm,draw_calls,kept_triangles,gpu_ns_median,gpu_ns_min,cpu_ns_median).
// Exit codes: 0 ok, 1 write failure, 2 usage or input error, 3 not on AC power without --allow-battery.
//
// STATUS: built only, not wired. TODO(main session): the mesh upload, the per-view draw (one glDrawElements or rlgl draw per
// BatchRun, from idea 92's nosp_x92_gpu_batched.cpp and idea 79's x79 sources), the GPU timer (idea 97's x97_gl_timer, by path)
// and the AC-power check (idea 97's PowerStatus use) are not written yet. RunTimed exits 2 until they are.

#include "x110_batches.hpp"

#include <algorithm>
#include <cmath>
#include <cstdint>
#include <cstdio>
#include <cstdlib>
#include <iterator>
#include <limits>
#include <map>
#include <set>
#include <string>
#include <vector>

namespace {

using nosp::x110::BatchRun;
using nosp::x110::BatchTable;

constexpr const char* kTag = "[x110_learned_node_batching]";
constexpr std::uint32_t kMaxSide = 8192;

struct ArmArg {
    std::string name;
    std::string batchPath;
};

struct Args {
    bool selfCheck = false;
    bool noDiscrete = false;
    bool allowBattery = false;
    std::map<std::string, std::string> values;  ///< every value flag, as given
    std::vector<ArmArg> arms;
};

void Usage() {
    std::fprintf(stderr,
                 "usage: nosp_x110_learned_node_batching --self-check\n"
                 "       nosp_x110_learned_node_batching [--mesh OBJ] --target x,y,z --shell-distances a,b,c --directions N\n"
                 "                        --max-group N --margin X --poses CSV --view-rows FILE --out PREFIX\n"
                 "                        [--width W] [--height H] --fovy F --warmup W --repeats R --order-seed S\n"
                 "                        --views V --groups G --arm NAME=batches:PATH ... [--no-discrete] [--allow-battery]\n"
                 "exit codes: 0 ok, 1 write failure, 2 usage or input error, 3 not on AC power without --allow-battery\n");
}

bool ParseU32(const std::string& s, std::uint32_t& out) {
    if (s.empty() || s[0] == '-' || s[0] == '+') return false;
    char* end = nullptr;
    const unsigned long long v = std::strtoull(s.c_str(), &end, 10);
    if (end == s.c_str() || *end != '\0' || v > std::numeric_limits<std::uint32_t>::max()) return false;
    out = static_cast<std::uint32_t>(v);
    return true;
}

bool ParseArgs(int argc, char** argv, Args& a) {
    static const char* const kValueFlags[] = {
        "--mesh", "--target", "--shell-distances", "--directions", "--max-group", "--margin", "--poses", "--view-rows",
        "--out", "--width", "--height", "--fovy", "--warmup", "--repeats", "--order-seed", "--views", "--groups", "--arm"};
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
        if (arg == "--arm") {
            const std::size_t eq = v.find('=');
            const std::string kind = "batches:";
            if (eq == std::string::npos || v.compare(eq + 1, kind.size(), kind) != 0) {
                std::fprintf(stderr, "%s --arm needs NAME=batches:PATH, got %s\n", kTag, v.c_str());
                return false;
            }
            a.arms.push_back(ArmArg{v.substr(0, eq), v.substr(eq + 1 + kind.size())});
            continue;
        }
        if (arg == "--views" || arg == "--groups" || arg == "--directions" || arg == "--max-group" || arg == "--repeats" ||
            arg == "--width" || arg == "--height") {
            std::uint32_t u = 0;
            if (!ParseU32(v, u) || u == 0 || (arg.find("width") != std::string::npos && u > kMaxSide) ||
                (arg.find("height") != std::string::npos && u > kMaxSide)) {
                std::fprintf(stderr, "%s %s needs a positive integer\n", kTag, arg.c_str());
                return false;
            }
        }
        a.values[arg] = v;
    }
    return true;
}

// Self-check: a 2 x 4 table with one hidden entry per view and two batch ids in view 0.
int SelfCheck() {
    BatchTable t;
    const std::int32_t values[8] = {0, 0, 1, -1,   // view 0: groups 0, 1 in batch 0; group 2 in batch 1; group 3 hidden
                                    2, -1, 2, 2};  // view 1: groups 0, 2, 3 in batch 2
    if (!t.Assign(2, 4, values)) {
        std::fprintf(stderr, "%s self-check: the table was refused\n", kTag);
        return 1;
    }
    std::vector<std::uint32_t> order;
    std::vector<BatchRun> runs;
    order.reserve(4);
    runs.reserve(4);
    const std::uint32_t tri[4] = {10, 20, 30, 40};
    const std::size_t calls0 = t.BuildRuns(0, order, runs);
    const bool ok0 = calls0 == 2 && order.size() == 3 && order[0] == 0 && order[1] == 1 && order[2] == 2 &&
                     runs[0].count == 2 && runs[0].id == 0 && runs[1].first == 2 && runs[1].id == 1 &&
                     t.KeptTriangles(0, tri) == 60;
    const std::size_t calls1 = t.BuildRuns(1, order, runs);
    const bool ok1 = calls1 == 1 && order.size() == 3 && order[2] == 3 && runs[0].count == 3 && runs[0].id == 2;
    const bool outside = t.BuildRuns(9, order, runs) == 0 && order.empty();
    const std::int32_t bad[8] = {0, -2, 0, 0, 0, 0, 0, 0};
    const bool refused = !t.Assign(2, 4, bad);
    if (!(ok0 && ok1 && outside && refused)) {
        std::fprintf(stderr, "%s self-check: FAILED (view0 %d, view1 %d, outside %d, refused %d)\n", kTag, ok0, ok1, outside,
                     refused);
        return 1;
    }
    std::printf("%s self-check: ok (2 views, 4 groups, runs and kept triangles as expected)\n", kTag);
    return 0;
}

// TODO(main session): the timed run. Loads each arm's batch table (BatchTable::Load with --views and --groups), then the
// mesh, the view rows and the GPU timer, and writes PREFIX_draw.csv. Until it is wired this exits 2 without writing a CSV.
int RunTimed(const Args& a) {
    for (const ArmArg& arm : a.arms) {
        BatchTable table;
        std::string error;
        const std::uint32_t views = static_cast<std::uint32_t>(std::stoul(a.values.at("--views")));
        const std::uint32_t groups = static_cast<std::uint32_t>(std::stoul(a.values.at("--groups")));
        if (!table.Load(arm.batchPath, views, groups, error)) {
            std::fprintf(stderr, "%s arm %s: %s\n", kTag, arm.name.c_str(), error.c_str());
            return 2;
        }
    }
    std::fprintf(stderr, "%s the timed draw is not wired yet (TODO(main session)); no %s written\n", kTag,
                 "PREFIX_draw.csv");
    return 2;
}

}  // namespace

int main(int argc, char** argv) {
    Args a;
    if (!ParseArgs(argc, argv, a)) {
        Usage();
        return 2;
    }
    if (a.selfCheck) return SelfCheck();
    for (const char* required : {"--views", "--groups", "--out", "--poses", "--view-rows", "--warmup", "--repeats",
                                 "--order-seed", "--fovy"}) {
        if (a.values.find(required) == a.values.end()) {
            std::fprintf(stderr, "%s %s is required\n", kTag, required);
            Usage();
            return 2;
        }
    }
    if (a.arms.empty()) {
        std::fprintf(stderr, "%s at least one --arm NAME=batches:PATH is required\n", kTag);
        return 2;
    }
    return RunTimed(a);
}
