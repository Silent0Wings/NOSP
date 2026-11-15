// nosp_x111_instance_culling - idea 111 (per-instance culling of many copies of one mesh, extends idea 37).
// Plan: .ignore/implementation/plan_instance_culling.md, sections 3 and 4 (REDESIGNED 2026-11-13, owner round 51).
//
// Only the CPU cull pass is timed. Per view and per round, each arm culls the instance list on the CPU (the arm's rule),
// writes the kept transforms into a buffer reserved once, and the pass is repeated --batch times per timed sample. The
// instanced draw is not issued here: it is identical in both arms for the same kept set and lies outside the timed region
// (the owner's answer of 2026-11-13). The instances drawn and the tests run are written per arm, one row per view.
//
//   nosp_x111_instance_culling --self-check
//   nosp_x111_instance_culling --instances CSV --poses CSV --out PREFIX --near N --far F --aspect A
//                        --arm NAME=baseline | NAME=allsend | NAME=learned:PROBSNAME:TAULO:TAUHI  (one or more)
//                        [--probs NAME=PATH]...  [--warmup 5] [--repeats 20] [--batch 64] [--order-seed S] [--allow-battery]
//
// Inputs: --instances is a CSV with header x,y,z,scale,radius (one instance per row, full precision); --poses is a CSV with
// header view,ex,ey,ez,tx,ty,tz,fovy where view must equal the row index 0..V-1; --probs is a float32 file of V x I,
// row-major, one value per pose (row) and instance (column). Up is (0,1,0) and the matrices follow the Python reference
// (instance_culling_core: look_at, perspective, frustum_planes, sphere_visible), math convention, column vectors.
// Output: PREFIX_instancing.csv, a '#' header line then the columns view,arm,instances_drawn,tests_run,cull_ns_median,
// cull_ns_min. Exit codes: 0 ok, 1 run or write failure, 2 usage or input error, 3 not on AC power without --allow-battery.

#ifndef NOMINMAX
#define NOMINMAX
#endif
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

namespace nosp::x111 {

struct Instance {
    double x, y, z, scale, radius;
};

struct Plane {
    double n[3];
    double d;
};

// A kept transform: what a draw would consume. Written by the cull, so its cost is part of the timed pass.
struct Xf {
    double x, y, z, scale;
};

enum class Kind { Baseline, AllSend, Learned };

struct Arm {
    std::string name;
    Kind kind = Kind::Baseline;
    std::string probsName;
    int probsIndex = -1;
    float tauLo = 0.0f;
    float tauHi = 0.0f;
};

struct Options {
    std::string instances, poses, out;
    std::vector<std::pair<std::string, std::string>> probs;
    std::vector<Arm> arms;
    double zNear = 0.1, zFar = 500.0, aspect = 1.0;
    int warmup = 5, repeats = 20, batch = 64;
    unsigned orderSeed = 20261113u;
    bool allowBattery = false;
};

struct Pose {
    int view;
    double eye[3], target[3], fovy;
};

struct CullResult {
    int drawn;
    int tests;
    double checksum;  // sum of the kept transforms, folded into the sink so the writes are observable
};

// -- small helpers ---------------------------------------------------------------------------------------------------------

static void Fail(int code, const std::string& what) {
    std::fprintf(stderr, "nosp_x111_instance_culling: %s\n", what.c_str());
    std::exit(code);
}

using Mat4 = double[4][4];  // row-major, math convention: m[row][col]

static void Multiply(const Mat4& a, const Mat4& b, Mat4& out) {
    Mat4 t{};
    for (int r = 0; r < 4; ++r)
        for (int c = 0; c < 4; ++c) {
            double s = 0.0;
            for (int k = 0; k < 4; ++k) s += a[r][k] * b[k][c];
            t[r][c] = s;
        }
    std::memcpy(out, t, sizeof(Mat4));
}

static void Normalise(double v[3]) {
    const double len = std::sqrt(v[0] * v[0] + v[1] * v[1] + v[2] * v[2]);
    if (len == 0.0) Fail(2, "zero-length vector in the camera");
    v[0] /= len;
    v[1] /= len;
    v[2] /= len;
}

static void Cross(const double a[3], const double b[3], double out[3]) {
    out[0] = a[1] * b[2] - a[2] * b[1];
    out[1] = a[2] * b[0] - a[0] * b[2];
    out[2] = a[0] * b[1] - a[1] * b[0];
}

// The view matrix of the Python reference: rows are the camera axes s, u, -f; the last column carries -R eye.
static void LookAt(const double eye[3], const double target[3], Mat4& m) {
    const double up[3] = {0.0, 1.0, 0.0};
    double f[3] = {target[0] - eye[0], target[1] - eye[1], target[2] - eye[2]};
    Normalise(f);
    double s[3];
    Cross(f, up, s);
    Normalise(s);
    double u[3];
    Cross(s, f, u);
    for (int r = 0; r < 4; ++r)
        for (int c = 0; c < 4; ++c) m[r][c] = (r == c) ? 1.0 : 0.0;
    for (int c = 0; c < 3; ++c) {
        m[0][c] = s[c];
        m[1][c] = u[c];
        m[2][c] = -f[c];
    }
    m[0][3] = -(s[0] * eye[0] + s[1] * eye[1] + s[2] * eye[2]);
    m[1][3] = -(u[0] * eye[0] + u[1] * eye[1] + u[2] * eye[2]);
    m[2][3] = (f[0] * eye[0] + f[1] * eye[1] + f[2] * eye[2]);
}

// The projection matrix of the Python reference (OpenGL depth range).
static void Perspective(double fovyDeg, double aspect, double zNear, double zFar, Mat4& m) {
    const double kPi = 3.14159265358979323846;
    const double t = 1.0 / std::tan(fovyDeg * kPi / 180.0 / 2.0);
    for (int r = 0; r < 4; ++r)
        for (int c = 0; c < 4; ++c) m[r][c] = 0.0;
    m[0][0] = t / aspect;
    m[1][1] = t;
    m[2][2] = (zFar + zNear) / (zNear - zFar);
    m[2][3] = 2.0 * zFar * zNear / (zNear - zFar);
    m[3][2] = -1.0;
}

// Six planes from the clip matrix, the same rows as frustum_planes: r3 + r0, r3 - r0, r3 + r1, r3 - r1, r3 + r2, r3 - r2.
static void FrustumPlanes(const Mat4& clip, Plane out[6]) {
    const double* r0 = clip[0];
    const double* r1 = clip[1];
    const double* r2 = clip[2];
    const double* r3 = clip[3];
    const double* rows[6] = {r0, r0, r1, r1, r2, r2};
    const double sign[6] = {1.0, -1.0, 1.0, -1.0, 1.0, -1.0};
    for (int p = 0; p < 6; ++p) {
        double a[4];
        for (int k = 0; k < 4; ++k) a[k] = r3[k] + sign[p] * rows[p][k];
        const double len = std::sqrt(a[0] * a[0] + a[1] * a[1] + a[2] * a[2]);
        if (len == 0.0) Fail(2, "degenerate frustum plane");
        out[p].n[0] = a[0] / len;
        out[p].n[1] = a[1] / len;
        out[p].n[2] = a[2] / len;
        out[p].d = a[3] / len;
    }
}

// The baseline test: the sphere is not wholly outside any plane.
static bool SphereVisible(const Plane planes[6], double cx, double cy, double cz, double r) {
    for (int p = 0; p < 6; ++p) {
        const double d = planes[p].n[0] * cx + planes[p].n[1] * cy + planes[p].n[2] * cz + planes[p].d;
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
        if (std::sscanf(line, "%lf,%lf,%lf,%lf,%lf", &in.x, &in.y, &in.z, &in.scale, &in.radius) != 5) {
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
        if (std::sscanf(line, "%d,%lf,%lf,%lf,%lf,%lf,%lf,%lf", &p.view, &p.eye[0], &p.eye[1], &p.eye[2], &p.target[0],
                        &p.target[1], &p.target[2], &p.fovy) != 8) {
            std::fclose(f);
            Fail(2, "--poses row needs view,ex,ey,ez,tx,ty,tz,fovy");
        }
        out.push_back(p);
    }
    std::fclose(f);
    if (out.empty()) Fail(2, "--poses holds no rows");
    for (std::size_t i = 0; i < out.size(); ++i) {
        if (out[i].view != static_cast<int>(i)) Fail(2, "--poses view ids must be 0..V-1 in order");
    }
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

// -- the cull: the arm's rule writes the kept transforms and returns how many instances were kept and how many were tested --

static CullResult Cull(const std::vector<Instance>& inst, const Plane planes[6], const float* keep, const Arm& arm, Xf* xf) {
    // xf is reserved to inst.size() before any timing; this loop writes by index and never grows the buffer.
    int drawn = 0;
    int tests = 0;
    double checksum = 0.0;
    const int n = static_cast<int>(inst.size());
    for (int i = 0; i < n; ++i) {
        const Instance& in = inst[static_cast<std::size_t>(i)];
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
            xf[drawn].x = in.x;
            xf[drawn].y = in.y;
            xf[drawn].z = in.z;
            xf[drawn].scale = in.scale;
            checksum += in.x + in.y + in.z + in.scale;
            ++drawn;
        }
    }
    return {drawn, tests, checksum};
}

// -- the self-check: the frustum planes against known points ---------------------------------------------------------------

static int SelfCheck() {
    const double eye[3] = {0.0, 0.0, 0.0};
    const double target[3] = {0.0, 0.0, -1.0};
    Mat4 view{}, proj{}, clip{};
    LookAt(eye, target, view);
    Perspective(45.0, 1.0, 0.1, 100.0, proj);
    Multiply(proj, view, clip);  // P @ V, math order
    Plane planes[6];
    FrustumPlanes(clip, planes);
    const bool inFront = SphereVisible(planes, 0.0, 0.0, -10.0, 0.5);
    const bool behind = SphereVisible(planes, 0.0, 0.0, 10.0, 0.5);
    const bool beyondFar = SphereVisible(planes, 0.0, 0.0, -200.0, 0.5);
    const bool aside = SphereVisible(planes, 50.0, 0.0, -10.0, 0.5);
    std::printf("self-check: in_front=%d behind=%d beyond_far=%d aside=%d\n", inFront ? 1 : 0, behind ? 1 : 0,
                beyondFar ? 1 : 0, aside ? 1 : 0);
    if (!inFront || behind || beyondFar || aside) {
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

static std::string CpuName() {
    HKEY key = nullptr;
    char buf[256] = {0};
    DWORD size = sizeof buf;
    if (RegOpenKeyExA(HKEY_LOCAL_MACHINE, "HARDWARE\\DESCRIPTION\\System\\CentralProcessor\\0", 0, KEY_READ, &key) !=
        ERROR_SUCCESS) {
        return "unknown";
    }
    std::string out = "unknown";
    if (RegQueryValueExA(key, "ProcessorNameString", nullptr, nullptr, reinterpret_cast<LPBYTE>(buf), &size) == ERROR_SUCCESS) {
        out = buf;
        std::replace(out.begin(), out.end(), ' ', '_');
    }
    RegCloseKey(key);
    return out;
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
            if (i + 1 >= argc) Fail(2, std::string(flag) + " needs a value");
            return argv[++i];
        };
        if (a == "--instances") o.instances = next("--instances");
        else if (a == "--poses") o.poses = next("--poses");
        else if (a == "--out") o.out = next("--out");
        else if (a == "--probs") {
            const std::string spec = next("--probs");
            const std::size_t eq = spec.find('=');
            if (eq == std::string::npos) Fail(2, "--probs needs NAME=PATH");
            o.probs.emplace_back(spec.substr(0, eq), spec.substr(eq + 1));
        } else if (a == "--arm") o.arms.push_back(ParseArm(next("--arm")));
        else if (a == "--near") o.zNear = std::atof(next("--near").c_str());
        else if (a == "--far") o.zFar = std::atof(next("--far").c_str());
        else if (a == "--aspect") o.aspect = std::atof(next("--aspect").c_str());
        else if (a == "--warmup") o.warmup = std::atoi(next("--warmup").c_str());
        else if (a == "--repeats") o.repeats = std::atoi(next("--repeats").c_str());
        else if (a == "--batch") o.batch = std::atoi(next("--batch").c_str());
        else if (a == "--order-seed") o.orderSeed = static_cast<unsigned>(std::strtoul(next("--order-seed").c_str(), nullptr, 10));
        else if (a == "--allow-battery") o.allowBattery = true;
        else Fail(2, "unknown argument " + a);
    }
    if (o.instances.empty() || o.poses.empty() || o.out.empty() || o.arms.empty()) {
        Fail(2, "usage: --instances CSV --poses CSV --out PREFIX --near N --far F --aspect A --arm NAME=RULE [--arm ...]");
    }
    if (o.repeats < 1 || o.warmup < 0) Fail(2, "--repeats must be at least 1 and --warmup at least 0");
    if (o.batch < 64) Fail(2, "--batch must be at least 64 (enough work per timed sample)");
    if (!(o.zNear > 0.0 && o.zFar > o.zNear && o.aspect > 0.0)) Fail(2, "--near, --far and --aspect must be a valid frustum");
    return o;
}

static double Median(std::vector<double> v) {
    std::sort(v.begin(), v.end());
    const std::size_t n = v.size();
    return n % 2 ? v[n / 2] : 0.5 * (v[n / 2 - 1] + v[n / 2]);
}

}  // namespace nosp::x111

using namespace nosp::x111;

int main(int argc, char** argv) {
    if (argc == 2 && std::strcmp(argv[1], "--self-check") == 0) return SelfCheck();

    Options opt = ParseArgs(argc, argv);
    const bool ac = OnAcPower();
    if (!ac && !opt.allowBattery) {
        std::fprintf(stderr, "nosp_x111_instance_culling: not on AC power; plug in or pass --allow-battery\n");
        return 3;
    }

    const std::vector<Instance> inst = ReadInstances(opt.instances);
    const std::vector<Pose> poses = ReadPoses(opt.poses);
    const std::size_t I = inst.size();
    const std::size_t V = poses.size();

    // Probability files: one per NAME, read once, before any timing. Each learned arm names its file.
    std::vector<std::pair<std::string, std::vector<float>>> probs;
    for (const auto& [name, path] : opt.probs) probs.emplace_back(name, ReadProbs(path, V, I));
    for (Arm& a : opt.arms) {
        if (a.kind != Kind::Learned) continue;
        for (std::size_t k = 0; k < probs.size(); ++k) {
            if (probs[k].first == a.probsName) a.probsIndex = static_cast<int>(k);
        }
        if (a.probsIndex < 0) Fail(2, "learned arm names a --probs NAME that was not given");
    }

    // Reserved once: the kept-transform buffer, the per-round order and the per-arm samples.
    std::vector<Xf> xf(I);
    const int arms = static_cast<int>(opt.arms.size());
    std::mt19937 order(opt.orderSeed);
    std::vector<int> roundOrder(static_cast<std::size_t>(arms));
    for (int i = 0; i < arms; ++i) roundOrder[static_cast<std::size_t>(i)] = i;
    int previousLast = -1;  // the arm timed last in the previous round: no arm is timed twice in a row, across rounds

    struct Row {
        int view;
        std::string arm;
        int drawn;
        int tests;
        double medianNs;
        double minNs;
    };
    std::vector<Row> rows;
    volatile double sink = 0.0;  // keeps the kept transforms observable so the timed loop is not optimised away

    for (std::size_t pi = 0; pi < V; ++pi) {
        const Pose& pose = poses[pi];
        Mat4 view{}, proj{}, clip{};
        LookAt(pose.eye, pose.target, view);
        Perspective(pose.fovy, opt.aspect, opt.zNear, opt.zFar, proj);
        Multiply(proj, view, clip);
        Plane planes[6];
        FrustumPlanes(clip, planes);

        std::vector<std::vector<double>> ns(static_cast<std::size_t>(arms));
        std::vector<CullResult> last(static_cast<std::size_t>(arms), CullResult{-1, -1, 0.0});
        for (int round = -opt.warmup; round < opt.repeats; ++round) {
            std::shuffle(roundOrder.begin(), roundOrder.end(), order);
            for (int attempt = 0; attempt < 100 && arms > 1; ++attempt) {
                if (roundOrder[0] != previousLast) break;
                std::shuffle(roundOrder.begin(), roundOrder.end(), order);
            }
            previousLast = roundOrder[static_cast<std::size_t>(arms - 1)];
            for (int k = 0; k < arms; ++k) {
                const int a = roundOrder[static_cast<std::size_t>(k)];
                const Arm& arm = opt.arms[static_cast<std::size_t>(a)];
                const float* keep = nullptr;
                if (arm.kind == Kind::Learned) keep = probs[static_cast<std::size_t>(arm.probsIndex)].second.data() + pi * I;

                CullResult r{0, 0, 0.0};
                const auto t0 = std::chrono::steady_clock::now();
                for (int b = 0; b < opt.batch; ++b) {
                    r = Cull(inst, planes, keep, arm, xf.data());
                    sink = sink + r.checksum;
                }
                const auto t1 = std::chrono::steady_clock::now();
                if (round >= 0) {
                    ns[static_cast<std::size_t>(a)].push_back(std::chrono::duration<double, std::nano>(t1 - t0).count() / opt.batch);
                }
                CullResult& prev = last[static_cast<std::size_t>(a)];
                if (prev.drawn >= 0 && (prev.drawn != r.drawn || prev.tests != r.tests)) {
                    Fail(1, "the cull changed between rounds of the same view (nondeterministic input)");
                }
                prev = r;
            }
        }
        for (int a = 0; a < arms; ++a) {
            const auto& s = ns[static_cast<std::size_t>(a)];
            if (s.empty()) Fail(1, "no timed samples were taken");
            const double mn = *std::min_element(s.begin(), s.end());
            rows.push_back(Row{static_cast<int>(pi), opt.arms[static_cast<std::size_t>(a)].name,
                               last[static_cast<std::size_t>(a)].drawn, last[static_cast<std::size_t>(a)].tests, Median(s), mn});
        }
    }

    const std::string path = opt.out + "_instancing.csv";
    FILE* f = std::fopen(path.c_str(), "w");
    if (!f) Fail(1, "cannot write the output CSV");
    std::fprintf(f, "# ac_power=%d cpu=%s order_seed=%u warmup=%d repeats=%d batch=%d near=%.9g far=%.9g aspect=%.9g "
                    "instances=%zu views=%zu\n",
                 ac ? 1 : 0, CpuName().c_str(), opt.orderSeed, opt.warmup, opt.repeats, opt.batch, opt.zNear, opt.zFar,
                 opt.aspect, I, V);
    std::fprintf(f, "view,arm,instances_drawn,tests_run,cull_ns_median,cull_ns_min\n");
    for (const Row& r : rows) {
        std::fprintf(f, "%d,%s,%d,%d,%.1f,%.1f\n", r.view, r.arm.c_str(), r.drawn, r.tests, r.medianNs, r.minNs);
    }
    std::fclose(f);
    std::printf("wrote %s (%zu rows)\n", path.c_str(), rows.size());
    return 0;
}
