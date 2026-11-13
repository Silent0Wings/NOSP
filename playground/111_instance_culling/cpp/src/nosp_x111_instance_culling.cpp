// nosp_x111_instance_culling - idea 111 (per-instance culling of many copies of one mesh, extends idea 37). DRAFT: not built,
// not run. Plan: .ignore/implementation/plan_instance_culling.md, sections 3 and 4.
//
// Per view and per round, each arm culls the instance list on the CPU (the arm's rule), writes the kept transforms into a
// buffer reserved once, and issues one instanced draw of them. The pass is timed per arm.
//
//   nosp_x111_instance_culling --self-check
//   nosp_x111_instance_culling [--mesh OBJ] --instances CSV --poses CSV --out PREFIX
//                        [--probs NAME=PATH]... [--arm NAME=baseline | NAME=allsend | NAME=learned:PROBSNAME:TAULO:TAUHI]...
//                        [--width 1024] [--height 1024] [--warmup 5] [--repeats 20] [--order-seed S]
//                        [--no-discrete] [--allow-battery]
//
// Inputs: --instances is a CSV with header x,y,z,scale,radius (one instance per row); --poses is a CSV with header
// view,ex,ey,ez,tx,ty,tz,fovy; --probs is a float32 file of views x I, row-major (one value per instance per view).
// Output: PREFIX_instancing.csv, columns view,arm,instances_drawn,draw_calls,gpu_ns_median,gpu_ns_min,cpu_ns_median.
// Exit codes: 0 ok, 1 write or run failure, 2 usage or input error, 3 not on AC power without --allow-battery.
//
// Frustum convention: the same as the Python reference (instance_culling_core.frustum_planes). Matrices are raylib's, whose
// fields m0,m4,m8,m12 are row 0 of the math matrix, so the clip row r of P @ V is {m[r], m[4+r], m[8+r], m[12+r]}.
//
// TODO(main session): the mesh is a unit cube until idea 92's OBJ loader is wired (the flag is parsed, not loaded).
// TODO(main session): gpu_ns is -1 until idea 92's GL_TIME_ELAPSED timer is wired; the flow reports -1 as INCOMPLETE.
// TODO(main session): the --labels mode (per-pose visibility labels for the threshold band) is not in this draft.

#include "raylib.h"
#include "raymath.h"

#include <windows.h>

#include <algorithm>
#include <chrono>
#include <cmath>
#include <cstdint>
#include <cstdio>
#include <cstdlib>
#include <cstring>
#include <random>
#include <string>
#include <vector>

#if defined(NOSP_X111_DISCRETE_EXPORTS) && NOSP_X111_DISCRETE_EXPORTS
// Hybrid graphics hints: the driver reads these when the exe starts, so they are compiled in, not switched at run time.
extern "C" {
__declspec(dllexport) DWORD NvOptimusEnablement = 0x00000001;
__declspec(dllexport) int AmdPowerXpressRequestHighPerformance = 1;
}
#endif

namespace nosp::x111 {

struct Instance {
    float x, y, z, scale, radius;
};

struct Plane {
    float n[3];
    float d;
};

enum class Kind { Baseline, AllSend, Learned };

struct Arm {
    std::string name;
    Kind kind = Kind::Baseline;
    std::string probsName;
    float tauLo = 0.0f;
    float tauHi = 0.0f;
};

struct Options {
    std::string mesh, instances, poses, out;
    std::vector<std::pair<std::string, std::string>> probs;
    std::vector<Arm> arms;
    int width = 1024, height = 1024;
    int warmup = 5, repeats = 20;
    unsigned orderSeed = 20261113u;
    bool noDiscrete = false, allowBattery = false;
};

struct Pose {
    int view;
    Vector3 eye, target;
    float fovy;
};

// -- small helpers ---------------------------------------------------------------------------------------------------------

static void Fail(int code, const char* what) {
    std::fprintf(stderr, "nosp_x111_instance_culling: %s\n", what);
    std::exit(code);
}

// Row r of a raylib matrix as (x, y, z, w), math convention (fields m[r], m[4+r], m[8+r], m[12+r]).
static void RowOf(const Matrix& m, int r, float out[4]) {
    const float* f = &m.m0;
    out[0] = f[r];
    out[1] = f[4 + r];
    out[2] = f[8 + r];
    out[3] = f[12 + r];
}

// Six planes from the clip matrix, the same rows as frustum_planes: r3 + r0, r3 - r0, r3 + r1, r3 - r1, r3 + r2, r3 - r2.
static void FrustumPlanes(const Matrix& clip, Plane out[6]) {
    float r0[4], r1[4], r2[4], r3[4];
    RowOf(clip, 0, r0);
    RowOf(clip, 1, r1);
    RowOf(clip, 2, r2);
    RowOf(clip, 3, r3);
    const float sign[6] = {1.0f, -1.0f, 1.0f, -1.0f, 1.0f, -1.0f};
    const float* rows[3] = {r0, r1, r2};
    for (int p = 0; p < 6; ++p) {
        const float* row = rows[p / 2];
        float a[4];
        for (int k = 0; k < 4; ++k) a[k] = r3[k] + sign[p] * row[k];
        const float len = std::sqrt(a[0] * a[0] + a[1] * a[1] + a[2] * a[2]);
        if (len == 0.0f) Fail(2, "degenerate frustum plane");
        out[p].n[0] = a[0] / len;
        out[p].n[1] = a[1] / len;
        out[p].n[2] = a[2] / len;
        out[p].d = a[3] / len;
    }
}

// The baseline test: the sphere is not wholly outside any plane.
static bool SphereVisible(const Plane planes[6], float cx, float cy, float cz, float r) {
    for (int p = 0; p < 6; ++p) {
        const float d = planes[p].n[0] * cx + planes[p].n[1] * cy + planes[p].n[2] * cz + planes[p].d;
        if (d < -r) return false;
    }
    return true;
}

// -- inputs ----------------------------------------------------------------------------------------------------------------

static std::vector<Instance> ReadInstances(const std::string& path) {
    FILE* f = std::fopen(path.c_str(), "r");
    if (!f) Fail(2, "cannot open --instances");
    std::vector<Instance> out;
    char line[512];
    bool header = true;
    while (std::fgets(line, sizeof line, f)) {
        if (header) { header = false; continue; }
        Instance in{};
        if (std::sscanf(line, "%f,%f,%f,%f,%f", &in.x, &in.y, &in.z, &in.scale, &in.radius) != 5) {
            std::fclose(f);
            Fail(2, "--instances row needs x,y,z,scale,radius");
        }
        out.push_back(in);
    }
    std::fclose(f);
    if (out.empty()) Fail(2, "--instances holds no rows");
    return out;
}

static std::vector<Pose> ReadPoses(const std::string& path) {
    FILE* f = std::fopen(path.c_str(), "r");
    if (!f) Fail(2, "cannot open --poses");
    std::vector<Pose> out;
    char line[512];
    bool header = true;
    while (std::fgets(line, sizeof line, f)) {
        if (header) { header = false; continue; }
        Pose p{};
        if (std::sscanf(line, "%d,%f,%f,%f,%f,%f,%f,%f", &p.view, &p.eye.x, &p.eye.y, &p.eye.z, &p.target.x, &p.target.y,
                        &p.target.z, &p.fovy) != 8) {
            std::fclose(f);
            Fail(2, "--poses row needs view,ex,ey,ez,tx,ty,tz,fovy");
        }
        out.push_back(p);
    }
    std::fclose(f);
    if (out.empty()) Fail(2, "--poses holds no rows");
    return out;
}

// Reads a float32 file of views x I. Its byte size must match exactly; anything else is an input error.
static std::vector<float> ReadProbs(const std::string& path, std::size_t views, std::size_t instances) {
    FILE* f = std::fopen(path.c_str(), "rb");
    if (!f) Fail(2, "cannot open a --probs file");
    std::vector<float> out(views * instances);
    const std::size_t got = std::fread(out.data(), sizeof(float), out.size(), f);
    const bool more = std::fgetc(f) != EOF;
    std::fclose(f);
    if (got != out.size() || more) Fail(2, "--probs size is not views x instances float32");
    return out;
}

// -- the cull (plan section 3): the arm's rule writes the kept transforms and returns how many tests ran ---------------------

struct CullResult {
    int drawn;
    int tests;
};

static CullResult Cull(const std::vector<Instance>& inst, const Plane planes[6], const float* keep, const Arm& arm,
                       Matrix* xf) {
    // xf is reserved to inst.size() before any timing; this loop writes by index, never grows the buffer.
    int drawn = 0;
    int tests = 0;
    const int n = static_cast<int>(inst.size());
    for (int i = 0; i < n; ++i) {
        const Instance& in = inst[i];
        bool keepIt;
        if (arm.kind == Kind::AllSend) {
            keepIt = true;
        } else if (arm.kind == Kind::Baseline) {
            ++tests;
            keepIt = SphereVisible(planes, in.x, in.y, in.z, in.radius);
        } else if (keep[i] >= arm.tauHi) {
            keepIt = true;
        } else if (keep[i] < arm.tauLo) {
            keepIt = false;
        } else {
            ++tests;
            keepIt = SphereVisible(planes, in.x, in.y, in.z, in.radius);
        }
        if (keepIt) {
            xf[drawn++] = MatrixScale(in.scale, in.scale, in.scale);
            xf[drawn - 1].m12 = in.x;
            xf[drawn - 1].m13 = in.y;
            xf[drawn - 1].m14 = in.z;
        }
    }
    return {drawn, tests};
}

// -- the self-check: the frustum planes against known points ---------------------------------------------------------------

static int SelfCheck() {
    const Matrix view = MatrixLookAt(Vector3{0.0f, 0.0f, 0.0f}, Vector3{0.0f, 0.0f, -1.0f}, Vector3{0.0f, 1.0f, 0.0f});
    const Matrix proj = MatrixPerspective(45.0f * DEG2RAD, 1.0f, 0.1f, 100.0f);
    const Matrix clip = MatrixMultiply(view, proj);  // raylib: MatrixMultiply(a, b) is b * a in math order, so this is P @ V
    Plane planes[6];
    FrustumPlanes(clip, planes);
    const bool inFront = SphereVisible(planes, 0.0f, 0.0f, -10.0f, 0.5f);
    const bool behind = SphereVisible(planes, 0.0f, 0.0f, 10.0f, 0.5f);
    const bool far = SphereVisible(planes, 0.0f, 0.0f, -200.0f, 0.5f);
    std::printf("self-check: in_front=%d behind=%d beyond_far=%d\n", inFront ? 1 : 0, behind ? 1 : 0, far ? 1 : 0);
    if (!inFront || behind || far) {
        std::printf("self-check: FAIL\n");
        return 1;
    }
    std::printf("self-check: OK\n");
    return 0;
}

// -- power and arguments ---------------------------------------------------------------------------------------------------

static bool OnAcPower() {
    SYSTEM_POWER_STATUS sps{};
    if (!GetSystemPowerStatus(&sps)) return false;
    return sps.ACLineStatus == 1;
}

static Arm ParseArm(const std::string& spec) {
    const std::size_t eq = spec.find('=');
    if (eq == std::string::npos) Fail(2, "--arm needs NAME=RULE");
    Arm a;
    a.name = spec.substr(0, eq);
    const std::string rule = spec.substr(eq + 1);
    if (rule == "baseline") {
        a.kind = Kind::Baseline;
    } else if (rule == "allsend") {
        a.kind = Kind::AllSend;
    } else if (rule.rfind("learned:", 0) == 0) {
        a.kind = Kind::Learned;
        const std::size_t p1 = rule.find(':', 8);
        const std::size_t p2 = (p1 == std::string::npos) ? std::string::npos : rule.find(':', p1 + 1);
        if (p2 == std::string::npos) Fail(2, "learned arm needs learned:PROBSNAME:TAULO:TAUHI");
        a.probsName = rule.substr(8, p1 - 8);
        a.tauLo = std::strtof(rule.substr(p1 + 1, p2 - p1 - 1).c_str(), nullptr);
        a.tauHi = std::strtof(rule.substr(p2 + 1).c_str(), nullptr);
        if (a.tauLo > a.tauHi) Fail(2, "learned arm needs TAULO <= TAUHI");
    } else {
        Fail(2, "--arm rule is baseline, allsend or learned:PROBSNAME:TAULO:TAUHI");
    }
    return a;
}

static Options ParseArgs(int argc, char** argv) {
    Options o;
    for (int i = 1; i < argc; ++i) {
        const std::string a = argv[i];
        auto next = [&](const char* flag) -> std::string {
            if (i + 1 >= argc) {
                std::fprintf(stderr, "nosp_x111_instance_culling: %s needs a value\n", flag);
                std::exit(2);
            }
            return argv[++i];
        };
        if (a == "--mesh") o.mesh = next("--mesh");
        else if (a == "--instances") o.instances = next("--instances");
        else if (a == "--poses") o.poses = next("--poses");
        else if (a == "--out") o.out = next("--out");
        else if (a == "--probs") {
            const std::string spec = next("--probs");
            const std::size_t eq = spec.find('=');
            if (eq == std::string::npos) Fail(2, "--probs needs NAME=PATH");
            o.probs.emplace_back(spec.substr(0, eq), spec.substr(eq + 1));
        } else if (a == "--arm") o.arms.push_back(ParseArm(next("--arm")));
        else if (a == "--width") o.width = std::atoi(next("--width").c_str());
        else if (a == "--height") o.height = std::atoi(next("--height").c_str());
        else if (a == "--warmup") o.warmup = std::atoi(next("--warmup").c_str());
        else if (a == "--repeats") o.repeats = std::atoi(next("--repeats").c_str());
        else if (a == "--order-seed") o.orderSeed = static_cast<unsigned>(std::strtoul(next("--order-seed").c_str(), nullptr, 10));
        else if (a == "--no-discrete") o.noDiscrete = true;
        else if (a == "--allow-battery") o.allowBattery = true;
        else Fail(2, ("unknown argument " + a).c_str());
    }
    if (o.instances.empty() || o.poses.empty() || o.out.empty() || o.arms.empty()) {
        Fail(2, "usage: --instances CSV --poses CSV --out PREFIX --arm NAME=RULE [--arm ...]");
    }
    if (o.repeats < 1 || o.warmup < 0) Fail(2, "--repeats must be at least 1 and --warmup at least 0");
    return o;
}

// -- timing ----------------------------------------------------------------------------------------------------------------

static double Median(std::vector<double> v) {
    std::sort(v.begin(), v.end());
    const std::size_t n = v.size();
    return n % 2 ? v[n / 2] : 0.5 * (v[n / 2 - 1] + v[n / 2]);
}

}  // namespace nosp::x111

using namespace nosp::x111;

int main(int argc, char** argv) {
    if (argc == 2 && std::strcmp(argv[1], "--self-check") == 0) return SelfCheck();

    const Options opt = ParseArgs(argc, argv);
    const bool ac = OnAcPower();
    if (!ac && !opt.allowBattery) {
        std::fprintf(stderr, "nosp_x111_instance_culling: not on AC power; plug in or pass --allow-battery\n");
        return 3;
    }

    const std::vector<Instance> inst = ReadInstances(opt.instances);
    const std::vector<Pose> poses = ReadPoses(opt.poses);
    const std::size_t I = inst.size();

    // Probability files: one per NAME, read once, before any timing.
    std::vector<std::pair<std::string, std::vector<float>>> probs;
    for (const auto& [name, path] : opt.probs) probs.emplace_back(name, ReadProbs(path, poses.size(), I));
    for (const Arm& a : opt.arms) {
        if (a.kind != Kind::Learned) continue;
        const bool found = std::any_of(probs.begin(), probs.end(), [&](const auto& p) { return p.first == a.probsName; });
        if (!found) Fail(2, "learned arm names a --probs NAME that was not given");
    }

    SetConfigFlags(FLAG_WINDOW_HIDDEN);
    InitWindow(opt.width, opt.height, "nosp_x111_instance_culling");
    if (!IsWindowReady()) Fail(1, "no OpenGL window");

    // The mesh: a unit cube until the OBJ loader is wired (TODO(main session), see the header).
    Mesh mesh = GenMeshCube(1.0f, 1.0f, 1.0f);
    Material material = LoadMaterialDefault();

    // Reserved once: the kept-transform buffer and the per-round order.
    std::vector<Matrix> xf(I);
    const int arms = static_cast<int>(opt.arms.size());
    std::mt19937 order(opt.orderSeed);
    std::vector<int> roundOrder(arms);
    for (int i = 0; i < arms; ++i) roundOrder[i] = i;

    struct Row {
        int view;
        std::string arm;
        int drawn;
        int calls;
        double cpuMedian;
    };
    std::vector<Row> rows;
    std::vector<double> cpuTimes;
    cpuTimes.reserve(static_cast<std::size_t>(opt.repeats));

    // Per view: warm-up rounds, then timed rounds. Each round visits every arm once in an order with no arm twice in a row.
    for (const Pose& pose : poses) {
        if (pose.view < 0) Fail(2, "view ids must be non-negative");
        const Matrix view = MatrixLookAt(pose.eye, pose.target, Vector3{0.0f, 1.0f, 0.0f});
        const Matrix proj = MatrixPerspective(pose.fovy * DEG2RAD, static_cast<float>(opt.width) / opt.height, 0.1f, 500.0f);
        const Matrix clip = MatrixMultiply(view, proj);
        Plane planes[6];
        FrustumPlanes(clip, planes);

        std::vector<std::vector<double>> cpu(arms);
        std::vector<CullResult> last(arms, CullResult{0, 0});
        int previousLast = -1;  // the arm timed last in the previous round; no arm is timed twice in a row, across rounds
        for (int round = -opt.warmup; round < opt.repeats; ++round) {
            std::shuffle(roundOrder.begin(), roundOrder.end(), order);
            for (int attempt = 0; attempt < 100 && arms > 1; ++attempt) {
                if (roundOrder[0] != previousLast) break;
                std::shuffle(roundOrder.begin(), roundOrder.end(), order);
            }
            previousLast = roundOrder[arms - 1];
            for (int k = 0; k < arms; ++k) {
                const int a = roundOrder[k];
                const Arm& arm = opt.arms[a];
                const float* keep = nullptr;
                if (arm.kind == Kind::Learned) {
                    for (const auto& p : probs) {
                        if (p.first == arm.probsName) keep = p.second.data() + static_cast<std::size_t>(pose.view) * I;
                    }
                }
                const auto t0 = std::chrono::steady_clock::now();
                const CullResult r = Cull(inst, planes, keep, arm, xf.data());
                if (r.drawn > 0) DrawMeshInstanced(mesh, material, xf.data(), r.drawn);
                const auto t1 = std::chrono::steady_clock::now();
                if (round >= 0) cpu[a].push_back(std::chrono::duration<double, std::nano>(t1 - t0).count());
                last[a] = r;
            }
        }
        for (int a = 0; a < arms; ++a) {
            // TODO(main session): gpu_ns is -1 until the GL timer is wired; the CSV then keeps the -1 and check_csv rejects it.
            rows.push_back(Row{pose.view, opt.arms[a].name, last[a].drawn, 1, Median(cpu[a])});
        }
    }

    UnloadMesh(mesh);
    CloseWindow();

    const std::string path = opt.out + "_instancing.csv";
    FILE* f = std::fopen(path.c_str(), "w");
    if (!f) Fail(1, "cannot write the output CSV");
    std::fprintf(f, "# renderer=TODO_renderer_from_glGetString ac_power=%d discrete_exports=%d order_seed=%u warmup=%d repeats=%d\n",
                 ac ? 1 : 0, opt.noDiscrete ? 0 : 1, opt.orderSeed, opt.warmup, opt.repeats);
    std::fprintf(f, "view,arm,instances_drawn,draw_calls,gpu_ns_median,gpu_ns_min,cpu_ns_median\n");
    for (const Row& r : rows) {
        std::fprintf(f, "%d,%s,%d,%d,-1,-1,%.1f\n", r.view, r.arm.c_str(), r.drawn, r.calls, r.cpuMedian);
    }
    std::fclose(f);
    std::printf("wrote %s (%zu rows)\n", path.c_str(), rows.size());
    return 0;
}
