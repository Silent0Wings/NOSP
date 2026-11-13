// Playground idea 112 (a material and state sort learned together with the draw order): the timing tool, a copy of idea
// 97's tool with the arms changed. Plan: .ignore/implementation/plan_state_sort_order.md, sections 3.5 and 4.
//
// Modes:
//   --mode time   per view of --view-rows: the draw set (idea 92's kept groups at the view's camera, radius 0), each arm's
//                 order (statesort, or learned:PATH keys), then N = --draws draws per GPU timer query with a shader and
//                 texture bind at each state switch; writes PREFIX_order.csv.
//   --mode depth  per pose of --poses: the closest-hit distance of every group (idea 100's labels style); writes
//                 PREFIX_depth.bin, float32 (poses, G), inf for a group no ray hits.
//
// Standalone: never add_subdirectory'd from the root CMakeLists.txt; built by cpp/build_tool.bat into build-variants/x112.
// The GL timer is idea 97's x97_gl_timer, compiled by path. Exit codes as idea 92: 0 ok, 1 error, 2 usage or environment,
// 3 no AC power (the flow asks for a re-run on AC).
//
// TODO(main session): the draw path (mesh load, kept-mesh build, the draw loop) and the depth mode are idea 92's and idea
// 97's code, not copied yet. Wire them by reading playground/92_gpu_draw_batched/cpp/src/nosp_x92_gpu_batched.cpp and
// playground/97_occlusion_pick_cost/cpp/src/nosp_x97_pick_cost.cpp (LoadMesh, BuildKeptMesh, RaylibWindow, GpuMesh, Run).
// Until then the timed and depth modes stop with exit 1 and say so; --self-check runs the pure checks only.

#include "x112_order.hpp"
#include "x97_gl_timer.hpp"  // idea 97's GL timer, compiled by path; GpuDrawTimer, GlFinish, GlString

#include <algorithm>
#include <cmath>
#include <cstddef>
#include <cstdint>
#include <cstdio>
#include <cstdlib>
#include <limits>
#include <span>
#include <string>
#include <vector>

namespace {

using nosp::x112::ArmSpec;

struct Args {
    std::string mode = "time";
    std::string mesh;
    std::string poses;
    std::string viewRows;
    std::string out;
    std::string state;
    std::uint32_t width = 1280;
    std::uint32_t height = 720;
    float fovy = 45.0f;
    std::uint32_t warmup = 5;
    std::uint32_t repeats = 20;
    std::uint32_t orderSeed = 0;
    std::uint32_t draws = 512;
    std::uint32_t rays = 128;
    std::vector<ArmSpec> arms;
    bool selfCheck = false;
    bool allowBattery = false;
    bool noDiscrete = false;
};

void Usage() {
    std::fprintf(stderr,
                 "usage: nosp_x112_state_sort_order --self-check\n"
                 "       nosp_x112_state_sort_order --mode time --mesh OBJ --state BIN --view-rows FILE --poses CSV\n"
                 "           --fovy F --width W --height H --warmup W --repeats R --order-seed S --draws N\n"
                 "           --arm NAME=statesort --arm NAME=learned:KEYS.bin ... --out PREFIX [--allow-battery]\n"
                 "       nosp_x112_state_sort_order --mode depth --mesh OBJ --state BIN --poses CSV --rays N --fovy F --out PREFIX\n");
}

bool ParseU32(const std::string& s, std::uint32_t& out) {
    char* end = nullptr;
    const unsigned long v = std::strtoul(s.c_str(), &end, 10);
    if (end == s.c_str() || *end != '\0' || v > 0xFFFFFFFFul) return false;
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

bool ParseArgs(int argc, char** argv, Args& a) {
    for (int i = 1; i < argc; ++i) {
        const std::string flag = argv[i];
        if (flag == "--self-check") { a.selfCheck = true; continue; }
        if (flag == "--allow-battery") { a.allowBattery = true; continue; }
        if (flag == "--no-discrete") { a.noDiscrete = true; continue; }
        if (i + 1 >= argc) {
            std::fprintf(stderr, "nosp_x112: %s needs a value\n", flag.c_str());
            return false;
        }
        const std::string v = argv[++i];
        bool ok = true;
        std::string err;
        if (flag == "--mode") { a.mode = v; }
        else if (flag == "--mesh") { a.mesh = v; }
        else if (flag == "--poses") { a.poses = v; }
        else if (flag == "--view-rows") { a.viewRows = v; }
        else if (flag == "--out") { a.out = v; }
        else if (flag == "--state") { a.state = v; }
        else if (flag == "--fovy") { ok = ParseFloat(v, a.fovy); }
        else if (flag == "--width") { ok = ParseU32(v, a.width); }
        else if (flag == "--height") { ok = ParseU32(v, a.height); }
        else if (flag == "--warmup") { ok = ParseU32(v, a.warmup); }
        else if (flag == "--repeats") { ok = ParseU32(v, a.repeats); }
        else if (flag == "--order-seed") { ok = ParseU32(v, a.orderSeed); }
        else if (flag == "--draws") { ok = ParseU32(v, a.draws); }
        else if (flag == "--rays") { ok = ParseU32(v, a.rays); }
        else if (flag == "--arm") {
            ArmSpec spec;
            ok = nosp::x112::ParseArmSpec(v, spec, err);
            if (ok) a.arms.push_back(spec);
        } else {
            std::fprintf(stderr, "nosp_x112: unknown flag %s\n", flag.c_str());
            return false;
        }
        if (!ok) {
            std::fprintf(stderr, "nosp_x112: bad value for %s%s%s\n", flag.c_str(), err.empty() ? "" : ": ", err.c_str());
            return false;
        }
    }
    return true;
}

bool ValidateArgs(const Args& a) {
    if (a.mode != "time" && a.mode != "depth") {
        std::fprintf(stderr, "nosp_x112: --mode must be time or depth\n");
        return false;
    }
    if (a.mesh.empty() || a.state.empty() || a.poses.empty() || a.out.empty()) {
        std::fprintf(stderr, "nosp_x112: --mesh, --state, --poses and --out are required\n");
        return false;
    }
    if (a.mode == "time") {
        if (a.viewRows.empty() || a.arms.empty()) {
            std::fprintf(stderr, "nosp_x112: --mode time needs --view-rows and at least one --arm\n");
            return false;
        }
        if (a.draws == 0 || a.repeats == 0) {
            std::fprintf(stderr, "nosp_x112: --draws and --repeats must be at least 1\n");
            return false;
        }
    }
    return true;
}

/// The pure checks: the baseline order, the learned order, the switch count and the arm parser on a hand case.
/// Exit 0 when all hold, 1 otherwise. No window, no GPU.
int RunSelfCheck() {
    using nosp::x112::CountSwitches;
    using nosp::x112::LearnedOrder;
    using nosp::x112::ParseArmSpec;
    using nosp::x112::StateSortOrder;

    const std::vector<std::uint32_t> drawSet{0, 1, 2, 3};
    const std::vector<std::int32_t> shader{1, 0, 1, 0};
    const std::vector<std::int32_t> texture{0, 0, 1, 0};
    const std::vector<float> distance{0.5f, 0.2f, 0.1f, 0.9f};
    std::vector<std::uint32_t> order;
    order.reserve(drawSet.size());

    StateSortOrder(drawSet, shader, texture, distance, order);
    // Shader 0 first: groups 1 (tex 0, dist 0.2) and 3 (tex 0, dist 0.9); then shader 1: group 0 (tex 0) and 2 (tex 1).
    const std::vector<std::uint32_t> wantState{1, 3, 0, 2};
    if (order != wantState) {
        std::fprintf(stderr, "self-check: state sort order is wrong\n");
        return 1;
    }
    if (CountSwitches(order, shader, texture) != 2) {
        std::fprintf(stderr, "self-check: state switches of the state sort should be 2\n");
        return 1;
    }
    const std::vector<float> keys{0.9f, 0.1f, 0.5f, 0.1f};
    LearnedOrder(drawSet, keys, order);
    const std::vector<std::uint32_t> wantLearned{1, 3, 2, 0};  // ties (0.1) by index
    if (order != wantLearned) {
        std::fprintf(stderr, "self-check: learned order is wrong\n");
        return 1;
    }
    ArmSpec spec;
    std::string err;
    if (!ParseArmSpec("net=learned:keys.bin", spec, err) || !spec.learned || spec.keysPath != "keys.bin") {
        std::fprintf(stderr, "self-check: learned arm did not parse\n");
        return 1;
    }
    if (ParseArmSpec("net=bogus", spec, err)) {
        std::fprintf(stderr, "self-check: a bad arm kind was accepted\n");
        return 1;
    }
    std::printf("self-check ok (state sort, learned order, switches, arm parser)\n");
    return 0;
}

/// Mode time: TODO(main session), see the header comment. Returns 1 until the draw path is wired.
int RunTimed(const Args& a) {
    (void)a;
    std::fprintf(stderr, "nosp_x112: --mode time is not wired yet (TODO(main session): the draw path from idea 92 and 97)\n");
    return 1;
}

/// Mode depth: TODO(main session), see the header comment. Returns 1 until the closest-hit path is wired.
int RunDepth(const Args& a) {
    (void)a;
    std::fprintf(stderr, "nosp_x112: --mode depth is not wired yet (TODO(main session): the closest-hit labels of idea 100)\n");
    return 1;
}

}  // namespace

int main(int argc, char** argv) {
    Args a;
    if (!ParseArgs(argc, argv, a)) {
        Usage();
        return 2;
    }
    if (a.selfCheck) return RunSelfCheck();
    if (!ValidateArgs(a)) {
        Usage();
        return 2;
    }
    return a.mode == "depth" ? RunDepth(a) : RunTimed(a);
}
