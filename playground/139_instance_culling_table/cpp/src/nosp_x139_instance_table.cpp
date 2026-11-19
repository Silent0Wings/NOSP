// nosp_x139_instance_table - idea 139 (idea 111's per-instance culling, made to earn its saving).
// Plan: .ignore/implementation/plan_instance_culling_table.md, sections 3 and 4 (2026-11-16, owner request).
//
// Only the CPU cull pass is timed, as idea 111. Each arm starts from the camera position: the arm's features, its lookup or
// inference, then the cull (the kept transforms written into a buffer reserved once). Per view and per round each arm's pass
// runs --batch times per timed sample. After the gated rounds of a view, a profile pass times each phase alone (features,
// lookup, infer, traverse) --profile-batch times per sample, --profile-repeats samples, median; the gated loop is untouched.
//
//   nosp_x139_instance_table --self-check
//   nosp_x139_instance_table --instances CSV --poses CSV --out PREFIX --near N --far F --aspect A --unit-radius U
//        --arm NAME=baseline | NAME=allsend | NAME=probs:PNAME:TAULO:TAUHI | NAME=table:TNAME | NAME=logistic:LNAME
//              | NAME=mlp:MNAME                                                                      (one or more)
//        [--probs PNAME=PATH] [--table TNAME=PATH] [--logistic LNAME=PATH] [--mlp MNAME=PATH]
//        [--warmup 5] [--repeats 20] [--batch 64] [--profile-batch 256] [--profile-repeats 9] [--order-seed S]
//        [--allow-battery]
//
// Arms:
//   baseline   sphere test of every instance (idea 111's baseline)
//   allsend    every instance kept, no test (reported)
//   probs      idea 111's arm: keep_prob read from a V x I float32 file (no inference on the timed path; reported)
//   table      camera cell (octahedral direction x shell) -> HIT: keep list written, test list sphere-tested; EMPTY, UNSURE
//              or out of the shells: the fallback tests every instance exactly. O(1) per view (no inference).
//   logistic   per-instance logistic model on the 5 camera features, I x 5 float32 multiply-adds, logits against logit
//              thresholds (no sigmoid), then the cull
//   mlp        idea 111's network as a hand-written float32 MLP (one thread, axpy layout, ReLU-zero skip), then the cull
// Inputs: --instances x,y,z,scale,radius; --poses view,ex,ey,ez,tx,ty,tz,fovy (view = row 0..V-1); the binary files of
// instance_table_core.py (X139TAB1, X139LOG1, X139MLP1), little-endian.
// Output: PREFIX_table.csv, a '#' header line then view,arm,instances_drawn,tests_run,path,key,cull_ns_median,cull_ns_min,
// features_ns,lookup_ns,infer_ns,traverse_ns. Exit codes: 0 ok, 1 run or write failure, 2 usage or input error, 3 not on AC
// power without --allow-battery.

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

#if defined(_WIN32)
extern "C" {
__declspec(dllexport) unsigned long NvOptimusEnablement = 1;
__declspec(dllexport) int AmdPowerXpressRequestHighPerformance = 1;
}
#endif

namespace nosp::x139 {

struct Instance {
    double x, y, z, scale, radius;
};
struct Plane {
    double n[3];
    double d;
};
struct Xf {
    double x, y, z, scale;
};
struct Pose {
    int view;
    double eye[3], target[3], fovy;
};

enum PathCode : int { kHit = 0, kEmpty = 1, kUnsure = 2, kOut = 3, kNone = -1 };

static const char* PathName(int p) {
    switch (p) {
        case kHit: return "hit";
        case kEmpty: return "empty";
        case kUnsure: return "unsure";
        case kOut: return "out";
        default: return "none";
    }
}

static void Fail(int code, const std::string& what) {
    std::fprintf(stderr, "nosp_x139_instance_table: %s\n", what.c_str());
    std::exit(code);
}

// -- frustum (the Python reference of idea 111: look_at, perspective, frustum_planes, sphere_visible) ------------------------

using Mat4 = double[4][4];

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

static void FrustumPlanes(const Mat4& clip, Plane out[6]) {
    const double* rows[6] = {clip[0], clip[0], clip[1], clip[1], clip[2], clip[2]};
    const double sign[6] = {1.0, -1.0, 1.0, -1.0, 1.0, -1.0};
    for (int p = 0; p < 6; ++p) {
        double a[4];
        for (int k = 0; k < 4; ++k) a[k] = clip[3][k] + sign[p] * rows[p][k];
        const double len = std::sqrt(a[0] * a[0] + a[1] * a[1] + a[2] * a[2]);
        if (len == 0.0) Fail(2, "degenerate frustum plane");
        out[p].n[0] = a[0] / len;
        out[p].n[1] = a[1] / len;
        out[p].n[2] = a[2] / len;
        out[p].d = a[3] / len;
    }
}

static inline bool SphereVisible(const Plane planes[6], const Instance& in) {
    for (int p = 0; p < 6; ++p) {
        const double d = planes[p].n[0] * in.x + planes[p].n[1] * in.y + planes[p].n[2] * in.z + planes[p].d;
        if (d < -in.radius) return false;
    }
    return true;
}

// -- models read from the core's binary files --------------------------------------------------------------------------

struct Table {
    std::string name;
    int n = 0, shells = 0, instances = 0;
    std::vector<double> edges;  // S + 1, in unit radii
    std::vector<uint8_t> path;  // per key
    std::vector<uint32_t> keepOff, testOff;
    std::vector<uint16_t> keepIds, testIds;
};

struct Logistic {
    std::string name;
    int instances = 0, features = 0;
    std::vector<float> w;  // features rows of instances (structure of arrays)
    float zlo = 0.0f, zhi = 0.0f;
};

struct Mlp {
    std::string name;
    std::vector<int> dims;
    std::vector<std::vector<float>> wt;  // per layer: in rows of out (axpy layout)
    std::vector<std::vector<float>> b;
    float zlo = 0.0f, zhi = 0.0f;
};

static std::vector<unsigned char> ReadAll(const std::string& path, const char* what) {
    FILE* f = std::fopen(path.c_str(), "rb");
    if (!f) Fail(2, std::string("cannot open ") + what + " " + path);
    std::vector<unsigned char> out;
    unsigned char buf[65536];
    std::size_t got;
    while ((got = std::fread(buf, 1, sizeof buf, f)) > 0) out.insert(out.end(), buf, buf + got);
    std::fclose(f);
    return out;
}

struct Reader {
    const std::vector<unsigned char>& raw;
    std::size_t pos = 0;
    const char* what;
    void Need(std::size_t n) {
        if (pos + n > raw.size()) Fail(2, std::string(what) + " is truncated");
    }
    template <class T>
    T One() {
        Need(sizeof(T));
        T v;
        std::memcpy(&v, raw.data() + pos, sizeof(T));
        pos += sizeof(T);
        return v;
    }
    template <class T>
    void Many(std::vector<T>& v, std::size_t n) {
        Need(n * sizeof(T));
        v.resize(n);
        if (n) std::memcpy(v.data(), raw.data() + pos, n * sizeof(T));
        pos += n * sizeof(T);
    }
    void Magic(const char* m) {
        Need(8);
        if (std::memcmp(raw.data() + pos, m, 8) != 0) Fail(2, std::string(what) + " has the wrong magic");
        pos += 8;
    }
    void End() {
        if (pos != raw.size()) Fail(2, std::string(what) + " has trailing bytes");
    }
};

static Table ReadTable(const std::string& name, const std::string& path, int instances) {
    const auto raw = ReadAll(path, "--table");
    Reader r{raw, 0, "--table file"};
    r.Magic("X139TAB1");
    Table t;
    t.name = name;
    t.n = r.One<int32_t>();
    t.shells = r.One<int32_t>();
    t.instances = r.One<int32_t>();
    if (t.n < 1 || t.shells < 1 || t.instances != instances) Fail(2, "--table header does not match the instances");
    const std::size_t keys = static_cast<std::size_t>(t.n) * t.n * t.shells;
    r.Many(t.edges, static_cast<std::size_t>(t.shells) + 1);
    r.Many(t.path, keys);
    r.Many(t.keepOff, keys + 1);
    r.Many(t.testOff, keys + 1);
    r.Many(t.keepIds, t.keepOff.back());
    r.Many(t.testIds, t.testOff.back());
    r.End();
    for (uint16_t id : t.keepIds)
        if (id >= instances) Fail(2, "--table keep id out of range");
    for (uint16_t id : t.testIds)
        if (id >= instances) Fail(2, "--table test id out of range");
    for (std::size_t k = 0; k < keys; ++k)
        if (t.keepOff[k] > t.keepOff[k + 1] || t.testOff[k] > t.testOff[k + 1] || t.path[k] > kUnsure)
            Fail(2, "--table offsets or paths are malformed");
    return t;
}

static Logistic ReadLogistic(const std::string& name, const std::string& path, int instances) {
    const auto raw = ReadAll(path, "--logistic");
    Reader r{raw, 0, "--logistic file"};
    r.Magic("X139LOG1");
    Logistic m;
    m.name = name;
    m.instances = r.One<int32_t>();
    m.features = r.One<int32_t>();
    if (m.instances != instances || m.features != 5) Fail(2, "--logistic header does not match (I, 5)");
    r.Many(m.w, static_cast<std::size_t>(m.features) * m.instances);
    m.zlo = r.One<float>();
    m.zhi = r.One<float>();
    r.End();
    return m;
}

static Mlp ReadMlp(const std::string& name, const std::string& path, int instances) {
    const auto raw = ReadAll(path, "--mlp");
    Reader r{raw, 0, "--mlp file"};
    r.Magic("X139MLP1");
    Mlp m;
    m.name = name;
    const int layers = r.One<int32_t>();
    if (layers < 1 || layers > 16) Fail(2, "--mlp layer count out of range");
    std::vector<int32_t> dims;
    r.Many(dims, static_cast<std::size_t>(layers) + 1);
    m.dims.assign(dims.begin(), dims.end());
    if (m.dims.front() != 5 || m.dims.back() != instances) Fail(2, "--mlp dims do not match (5 -> I)");
    m.wt.resize(layers);
    m.b.resize(layers);
    for (int k = 0; k < layers; ++k) {
        if (m.dims[k] < 1 || m.dims[k + 1] < 1) Fail(2, "--mlp has an empty layer");
        r.Many(m.wt[k], static_cast<std::size_t>(m.dims[k]) * m.dims[k + 1]);
        r.Many(m.b[k], static_cast<std::size_t>(m.dims[k + 1]));
    }
    m.zlo = r.One<float>();
    m.zhi = r.One<float>();
    r.End();
    return m;
}

// -- arms ---------------------------------------------------------------------------------------------------------------

enum class Kind { Baseline, AllSend, Probs, Table, Logistic, Mlp };

struct Arm {
    std::string name;
    Kind kind = Kind::Baseline;
    std::string model;  // the probs / table / logistic / mlp name
    int index = -1;
    float tauLo = 0.0f, tauHi = 0.0f;  // probs arm only
};

struct CullResult {
    int drawn;
    int tests;
    int path;
    int key;
    double checksum;
};

struct Scratch {
    std::vector<float> z;                  // I logits
    std::vector<std::vector<float>> hidden;  // MLP activations
};

// Camera features shared by the table, logistic and mlp arms (the eye relative to the pose target, as camera_features).
struct Feat {
    double u[3];
    double rUnits;
    int key;   // table arms: cell * S + shell, or -1
    int path;  // table arms: the key's path, set by the lookup
    float f[5];
};

// The table's features phase: direction cell (octahedral, z fold) and shell, the float64 ops of instance_table_core.
static inline void TableFeatures(const Pose& pose, double unitRadius, const Table& t, Feat& out) {
    const double dx = pose.eye[0] - pose.target[0];
    const double dy = pose.eye[1] - pose.target[1];
    const double dz = pose.eye[2] - pose.target[2];
    const double r = std::sqrt((dx * dx + dy * dy) + dz * dz);
    const double ux = dx / r, uy = dy / r, uz = dz / r;
    const double rUnits = r / unitRadius;
    int shell = -1;
    if (rUnits >= t.edges[0] && rUnits < t.edges[static_cast<std::size_t>(t.shells)]) {
        shell = 0;
        while (shell + 1 < t.shells && rUnits >= t.edges[static_cast<std::size_t>(shell) + 1]) ++shell;
    }
    if (shell < 0) {
        out.key = -1;
        return;
    }
    const double ax = std::fabs(ux), ay = std::fabs(uy), az = std::fabs(uz);
    const double l1 = (ax + ay) + az;
    double px = ux / l1, py = uy / l1;
    const double pz = uz / l1;
    if (pz < 0.0) {
        const double fx = (1.0 - std::fabs(py)) * (px >= 0.0 ? 1.0 : -1.0);
        const double fy = (1.0 - std::fabs(px)) * (py >= 0.0 ? 1.0 : -1.0);
        px = fx;
        py = fy;
    }
    const double s = px * 0.5 + 0.5, tt = py * 0.5 + 0.5;
    int i = static_cast<int>(std::floor(s * t.n));
    int j = static_cast<int>(std::floor(tt * t.n));
    i = std::min(i, t.n - 1);
    j = std::min(j, t.n - 1);
    out.key = (i + t.n * j) * t.shells + shell;
}

static inline void TableLookup(const Table& t, Feat& f) {
    f.path = (f.key < 0) ? kOut : static_cast<int>(t.path[static_cast<std::size_t>(f.key)]);
}

// The 5 camera features of idea 100's camera_features: unit direction (3), log(r / unit radius), 1.
static inline void CameraFeatures(const Pose& pose, double unitRadius, Feat& out) {
    const double dx = pose.eye[0] - pose.target[0];
    const double dy = pose.eye[1] - pose.target[1];
    const double dz = pose.eye[2] - pose.target[2];
    const double r = std::sqrt(dx * dx + dy * dy + dz * dz);
    out.f[0] = static_cast<float>(dx / r);
    out.f[1] = static_cast<float>(dy / r);
    out.f[2] = static_cast<float>(dz / r);
    out.f[3] = static_cast<float>(std::log(r / unitRadius));
    out.f[4] = 1.0f;
}

static inline void LogisticInfer(const Logistic& m, const float f[5], float* z) {
    const int n = m.instances;
    const float* w0 = m.w.data();
    const float* w1 = w0 + n;
    const float* w2 = w1 + n;
    const float* w3 = w2 + n;
    const float* w4 = w3 + n;
    const float f0 = f[0], f1 = f[1], f2 = f[2], f3 = f[3], f4 = f[4];
    for (int i = 0; i < n; ++i) {
        float acc = 0.0f;
        acc = acc + w0[i] * f0;
        acc = acc + w1[i] * f1;
        acc = acc + w2[i] * f2;
        acc = acc + w3[i] * f3;
        acc = acc + w4[i] * f4;
        z[i] = acc;
    }
}

static inline void MlpInfer(const Mlp& m, const float f[5], Scratch& s, float* z) {
    const int layers = static_cast<int>(m.wt.size());
    const float* in = f;
    for (int k = 0; k < layers; ++k) {
        const int nin = m.dims[static_cast<std::size_t>(k)];
        const int nout = m.dims[static_cast<std::size_t>(k) + 1];
        float* out = (k == layers - 1) ? z : s.hidden[static_cast<std::size_t>(k)].data();
        std::memcpy(out, m.b[static_cast<std::size_t>(k)].data(), sizeof(float) * static_cast<std::size_t>(nout));
        const float* w = m.wt[static_cast<std::size_t>(k)].data();
        for (int i = 0; i < nin; ++i) {
            const float xi = in[i];
            if (xi == 0.0f) continue;  // ReLU zeros cost nothing
            const float* row = w + static_cast<std::size_t>(i) * nout;
            for (int j = 0; j < nout; ++j) out[j] += xi * row[j];
        }
        if (k != layers - 1)
            for (int j = 0; j < nout; ++j) out[j] = out[j] > 0.0f ? out[j] : 0.0f;
        in = out;
    }
}

static inline void Keep(const Instance& in, Xf* xf, int& drawn, double& checksum) {
    xf[drawn].x = in.x;
    xf[drawn].y = in.y;
    xf[drawn].z = in.z;
    xf[drawn].scale = in.scale;
    checksum += in.x + in.y + in.z + in.scale;
    ++drawn;
}

static CullResult CullAll(const std::vector<Instance>& inst, const Plane planes[6], Xf* xf) {
    int drawn = 0;
    double checksum = 0.0;
    const int n = static_cast<int>(inst.size());
    for (int i = 0; i < n; ++i)
        if (SphereVisible(planes, inst[static_cast<std::size_t>(i)])) Keep(inst[static_cast<std::size_t>(i)], xf, drawn, checksum);
    return {drawn, n, kNone, -1, checksum};
}

static CullResult CullAllSend(const std::vector<Instance>& inst, Xf* xf) {
    int drawn = 0;
    double checksum = 0.0;
    for (const Instance& in : inst) Keep(in, xf, drawn, checksum);
    return {drawn, 0, kNone, -1, checksum};
}

// keep >= hi kept, keep < lo dropped, else tested (idea 111's rule, on probabilities or on logits).
static CullResult CullBand(const std::vector<Instance>& inst, const Plane planes[6], const float* keep, float lo, float hi,
                           Xf* xf) {
    int drawn = 0, tests = 0;
    double checksum = 0.0;
    const int n = static_cast<int>(inst.size());
    for (int i = 0; i < n; ++i) {
        const Instance& in = inst[static_cast<std::size_t>(i)];
        if (keep[i] >= hi) {
            Keep(in, xf, drawn, checksum);
        } else if (keep[i] < lo) {
            continue;
        } else {
            ++tests;
            if (SphereVisible(planes, in)) Keep(in, xf, drawn, checksum);
        }
    }
    return {drawn, tests, kNone, -1, checksum};
}

// The table's traverse: on a HIT the keep list is written and the test list sphere-tested; otherwise the fallback.
static CullResult CullTable(const std::vector<Instance>& inst, const Plane planes[6], const Table& t, const Feat& f, Xf* xf) {
    if (f.path != kHit) {
        CullResult r = CullAll(inst, planes, xf);
        r.path = f.path;
        r.key = f.key;
        return r;
    }
    int drawn = 0, tests = 0;
    double checksum = 0.0;
    const std::size_t k = static_cast<std::size_t>(f.key);
    for (uint32_t q = t.keepOff[k]; q < t.keepOff[k + 1]; ++q) Keep(inst[t.keepIds[q]], xf, drawn, checksum);
    for (uint32_t q = t.testOff[k]; q < t.testOff[k + 1]; ++q) {
        ++tests;
        const Instance& in = inst[t.testIds[q]];
        if (SphereVisible(planes, in)) Keep(in, xf, drawn, checksum);
    }
    return {drawn, tests, kHit, f.key, checksum};
}

struct Models {
    std::vector<std::pair<std::string, std::vector<float>>> probs;
    std::vector<Table> tables;
    std::vector<Logistic> logistics;
    std::vector<Mlp> mlps;
};

struct ViewCtx {
    const std::vector<Instance>* inst;
    const Plane* planes;
    const Pose* pose;
    std::size_t viewIndex;
    std::size_t instances;
    double unitRadius;
};

// One full pass of an arm (the gated, timed unit): features, lookup or inference, traverse.
static CullResult FullPass(const Arm& arm, const Models& m, const ViewCtx& v, Scratch& s, Xf* xf) {
    switch (arm.kind) {
        case Kind::Baseline: return CullAll(*v.inst, v.planes, xf);
        case Kind::AllSend: return CullAllSend(*v.inst, xf);
        case Kind::Probs: {
            const float* keep = m.probs[static_cast<std::size_t>(arm.index)].second.data() + v.viewIndex * v.instances;
            return CullBand(*v.inst, v.planes, keep, arm.tauLo, arm.tauHi, xf);
        }
        case Kind::Table: {
            const Table& t = m.tables[static_cast<std::size_t>(arm.index)];
            Feat f{};
            TableFeatures(*v.pose, v.unitRadius, t, f);
            TableLookup(t, f);
            return CullTable(*v.inst, v.planes, t, f, xf);
        }
        case Kind::Logistic: {
            const Logistic& lg = m.logistics[static_cast<std::size_t>(arm.index)];
            Feat f{};
            CameraFeatures(*v.pose, v.unitRadius, f);
            LogisticInfer(lg, f.f, s.z.data());
            return CullBand(*v.inst, v.planes, s.z.data(), lg.zlo, lg.zhi, xf);
        }
        case Kind::Mlp: {
            const Mlp& mp = m.mlps[static_cast<std::size_t>(arm.index)];
            Feat f{};
            CameraFeatures(*v.pose, v.unitRadius, f);
            MlpInfer(mp, f.f, s, s.z.data());
            return CullBand(*v.inst, v.planes, s.z.data(), mp.zlo, mp.zhi, xf);
        }
    }
    return {0, 0, kNone, -1, 0.0};
}

// -- the profile pass: each phase alone, batched, after the gated rounds -------------------------------------------------

struct PhaseNs {
    double features = 0.0, lookup = 0.0, infer = 0.0, traverse = 0.0;
};

static double Median(std::vector<double> v) {
    std::sort(v.begin(), v.end());
    const std::size_t n = v.size();
    return n % 2 ? v[n / 2] : 0.5 * (v[n / 2 - 1] + v[n / 2]);
}

template <class F>
static double TimePhase(int batch, int repeats, volatile double& sink, F&& body) {
    std::vector<double> ns;
    ns.reserve(static_cast<std::size_t>(repeats));
    for (int r = 0; r < repeats; ++r) {
        const auto t0 = std::chrono::steady_clock::now();
        double acc = 0.0;
        for (int b = 0; b < batch; ++b) acc += body();
        const auto t1 = std::chrono::steady_clock::now();
        sink = sink + acc;
        ns.push_back(std::chrono::duration<double, std::nano>(t1 - t0).count() / batch);
    }
    return Median(ns);
}

static PhaseNs Profile(const Arm& arm, const Models& m, const ViewCtx& v, Scratch& s, Xf* xf, int batch, int repeats,
                       volatile double& sink) {
    PhaseNs out;
    switch (arm.kind) {
        case Kind::Baseline:
            out.traverse = TimePhase(batch, repeats, sink, [&] { return CullAll(*v.inst, v.planes, xf).checksum; });
            break;
        case Kind::AllSend:
            out.traverse = TimePhase(batch, repeats, sink, [&] { return CullAllSend(*v.inst, xf).checksum; });
            break;
        case Kind::Probs: {
            const float* keep = m.probs[static_cast<std::size_t>(arm.index)].second.data() + v.viewIndex * v.instances;
            out.traverse = TimePhase(batch, repeats, sink,
                                     [&] { return CullBand(*v.inst, v.planes, keep, arm.tauLo, arm.tauHi, xf).checksum; });
            break;
        }
        case Kind::Table: {
            const Table& t = m.tables[static_cast<std::size_t>(arm.index)];
            Feat f{};
            out.features = TimePhase(batch, repeats, sink, [&] {
                TableFeatures(*v.pose, v.unitRadius, t, f);
                return static_cast<double>(f.key);
            });
            out.lookup = TimePhase(batch, repeats, sink, [&] {
                TableLookup(t, f);
                return static_cast<double>(f.path);
            });
            out.traverse = TimePhase(batch, repeats, sink, [&] { return CullTable(*v.inst, v.planes, t, f, xf).checksum; });
            break;
        }
        case Kind::Logistic:
        case Kind::Mlp: {
            Feat f{};
            out.features = TimePhase(batch, repeats, sink, [&] {
                CameraFeatures(*v.pose, v.unitRadius, f);
                return static_cast<double>(f.f[3]);
            });
            float lo, hi;
            if (arm.kind == Kind::Logistic) {
                const Logistic& lg = m.logistics[static_cast<std::size_t>(arm.index)];
                lo = lg.zlo;
                hi = lg.zhi;
                out.infer = TimePhase(batch, repeats, sink, [&] {
                    LogisticInfer(lg, f.f, s.z.data());
                    return static_cast<double>(s.z[0]);
                });
            } else {
                const Mlp& mp = m.mlps[static_cast<std::size_t>(arm.index)];
                lo = mp.zlo;
                hi = mp.zhi;
                // The MLP is about 0.4 M multiply-adds: a smaller batch keeps the profile short, the median is per pass.
                out.infer = TimePhase(std::max(4, batch / 32), repeats, sink, [&] {
                    MlpInfer(mp, f.f, s, s.z.data());
                    return static_cast<double>(s.z[0]);
                });
            }
            out.traverse = TimePhase(batch, repeats, sink,
                                     [&] { return CullBand(*v.inst, v.planes, s.z.data(), lo, hi, xf).checksum; });
            break;
        }
    }
    return out;
}

// -- self-check -----------------------------------------------------------------------------------------------------------

static int SelfCheck() {
    int bad = 0;
    // 1. Frustum planes against known points (idea 111's check).
    const double eye[3] = {0.0, 0.0, 0.0};
    const double target[3] = {0.0, 0.0, -1.0};
    Mat4 view{}, proj{}, clip{};
    LookAt(eye, target, view);
    Perspective(45.0, 1.0, 0.1, 100.0, proj);
    Multiply(proj, view, clip);
    Plane planes[6];
    FrustumPlanes(clip, planes);
    auto vis = [&](double x, double y, double z, double r) { return SphereVisible(planes, Instance{x, y, z, 1.0, r}); };
    const bool frustumOk = vis(0, 0, -10, 0.5) && !vis(0, 0, 10, 0.5) && !vis(0, 0, -200, 0.5) && !vis(50, 0, -10, 0.5);
    std::printf("self-check: frustum %s\n", frustumOk ? "ok" : "FAIL");
    bad += frustumOk ? 0 : 1;

    // 2. Table path: a 2 x 2 x 2 table; key of a camera on +x at shell 1, HIT lists, EMPTY fallback, out of range.
    Table t;
    t.n = 2;
    t.shells = 2;
    t.instances = 4;
    t.edges = {0.5, 1.5, 3.0};
    const std::size_t keys = 8;
    t.path.assign(keys, static_cast<uint8_t>(kHit));
    t.keepOff.assign(keys + 1, 0);
    t.testOff.assign(keys + 1, 0);
    // +x direction: l1 = 1, px = 1, py = 0 -> s = 1 (cell i = 1), t = 0.5 (j = 1): cell 3, shell 1 -> key 7.
    t.keepIds = {0};
    t.testIds = {1, 2};
    t.keepOff[8] = 1;
    t.testOff[8] = 2;
    for (std::size_t k = 0; k < 8; ++k) {
        t.keepOff[k] = 0;
        t.testOff[k] = 0;
    }
    std::vector<Instance> inst = {{0, 0, -10, 1, 0.5}, {0, 0, -10, 1, 0.5}, {0, 0, 10, 1, 0.5}, {0, 0, -10, 1, 0.5}};
    std::vector<Xf> xf(inst.size());
    Pose pose{0, {2.0, 0.0, 0.0}, {0.0, 0.0, 0.0}, 45.0};
    Feat f{};
    TableFeatures(pose, 1.0, t, f);
    TableLookup(t, f);
    const CullResult hit = CullTable(inst, planes, t, f, xf.data());
    const bool keyOk = f.key == 7 && f.path == kHit && hit.drawn == 2 && hit.tests == 2;
    t.path[7] = static_cast<uint8_t>(kEmpty);
    TableLookup(t, f);
    const CullResult fb = CullTable(inst, planes, t, f, xf.data());
    const bool fallbackOk = f.path == kEmpty && fb.tests == 4 && fb.drawn == 3;
    Pose outside{0, {5.0, 0.0, 0.0}, {0.0, 0.0, 0.0}, 45.0};
    Feat g{};
    TableFeatures(outside, 1.0, t, g);
    TableLookup(t, g);
    const bool outOk = g.key == -1 && g.path == kOut;
    std::printf("self-check: table key=%d hit=%s fallback=%s out=%s\n", f.key, keyOk ? "ok" : "FAIL", fallbackOk ? "ok" : "FAIL",
                outOk ? "ok" : "FAIL");
    bad += (keyOk && fallbackOk && outOk) ? 0 : 1;

    // 3. Logistic: w = (1, 0, 0, 0, -0.5) on a +x camera gives z = 0.5 for every instance.
    Logistic lg;
    lg.instances = 4;
    lg.features = 5;
    lg.w.assign(20, 0.0f);
    for (int i = 0; i < 4; ++i) {
        lg.w[static_cast<std::size_t>(i)] = 1.0f;
        lg.w[static_cast<std::size_t>(16 + i)] = -0.5f;
    }
    Feat h{};
    CameraFeatures(pose, 1.0, h);
    std::vector<float> z(4);
    LogisticInfer(lg, h.f, z.data());
    const bool logOk = std::fabs(z[0] - 0.5f) < 1e-6f && std::fabs(z[3] - 0.5f) < 1e-6f &&
                       std::fabs(h.f[3] - static_cast<float>(std::log(2.0))) < 1e-6f;
    std::printf("self-check: logistic %s\n", logOk ? "ok" : "FAIL");
    bad += logOk ? 0 : 1;

    // 4. MLP: 5 -> 2 (ReLU) -> 4 with known weights.
    Mlp mp;
    mp.dims = {5, 2, 4};
    mp.wt = {std::vector<float>(10, 0.0f), std::vector<float>(8, 0.0f)};
    mp.b = {std::vector<float>{0.0f, -1.0f}, std::vector<float>{0.0f, 1.0f, 2.0f, 3.0f}};
    mp.wt[0][0 * 2 + 0] = 2.0f;  // h0 = 2 x0 ; h1 = relu(-1) = 0
    for (int j = 0; j < 4; ++j) mp.wt[1][0 * 4 + static_cast<std::size_t>(j)] = 1.0f;  // out_j = h0 + b_j
    Scratch s;
    s.z.assign(4, 0.0f);
    s.hidden = {std::vector<float>(2)};
    MlpInfer(mp, h.f, s, s.z.data());
    const bool mlpOk = std::fabs(s.z[0] - 2.0f) < 1e-6f && std::fabs(s.z[3] - 5.0f) < 1e-6f;
    std::printf("self-check: mlp %s\n", mlpOk ? "ok" : "FAIL");
    bad += mlpOk ? 0 : 1;

    std::printf("self-check: %s\n", bad ? "FAIL" : "OK");
    return bad ? 1 : 0;
}

// -- inputs and arguments ------------------------------------------------------------------------------------------------

static std::vector<Instance> ReadInstances(const std::string& path) {
    FILE* f = std::fopen(path.c_str(), "r");
    if (!f) Fail(2, "cannot open --instances");
    std::vector<Instance> out;
    char line[512];
    bool header = true;
    while (std::fgets(line, sizeof line, f)) {
        if (header) {
            header = false;
            continue;
        }
        Instance in{};
        if (std::sscanf(line, "%lf,%lf,%lf,%lf,%lf", &in.x, &in.y, &in.z, &in.scale, &in.radius) != 5) {
            std::fclose(f);
            Fail(2, "--instances row needs x,y,z,scale,radius");
        }
        out.push_back(in);
    }
    std::fclose(f);
    if (out.empty() || out.size() > 65535) Fail(2, "--instances must hold 1..65535 rows");
    return out;
}

static std::vector<Pose> ReadPoses(const std::string& path) {
    FILE* f = std::fopen(path.c_str(), "r");
    if (!f) Fail(2, "cannot open --poses");
    std::vector<Pose> out;
    char line[512];
    bool header = true;
    while (std::fgets(line, sizeof line, f)) {
        if (header) {
            header = false;
            continue;
        }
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
    for (std::size_t i = 0; i < out.size(); ++i)
        if (out[i].view != static_cast<int>(i)) Fail(2, "--poses view ids must be 0..V-1 in order");
    return out;
}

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
        ERROR_SUCCESS)
        return "unknown";
    std::string out = "unknown";
    if (RegQueryValueExA(key, "ProcessorNameString", nullptr, nullptr, reinterpret_cast<LPBYTE>(buf), &size) == ERROR_SUCCESS) {
        out = buf;
        std::replace(out.begin(), out.end(), ' ', '_');
    }
    RegCloseKey(key);
    return out;
}

struct Options {
    std::string instances, poses, out;
    std::vector<std::pair<std::string, std::string>> probs, tables, logistics, mlps;
    std::vector<Arm> arms;
    double zNear = 0.1, zFar = 500.0, aspect = 1.0, unitRadius = 0.0;
    int warmup = 5, repeats = 20, batch = 64, profileBatch = 256, profileRepeats = 9;
    unsigned orderSeed = 20261113u;
    bool allowBattery = false;
};

static Arm ParseArm(const std::string& spec) {
    const std::size_t eq = spec.find('=');
    if (eq == std::string::npos) Fail(2, "--arm needs NAME=RULE");
    Arm a;
    a.name = spec.substr(0, eq);
    const std::string rule = spec.substr(eq + 1);
    auto after = [&](const char* prefix) { return rule.substr(std::strlen(prefix)); };
    if (rule == "baseline") {
        a.kind = Kind::Baseline;
    } else if (rule == "allsend") {
        a.kind = Kind::AllSend;
    } else if (rule.rfind("probs:", 0) == 0) {
        a.kind = Kind::Probs;
        const std::string rest = after("probs:");
        const std::size_t p1 = rest.find(':');
        const std::size_t p2 = (p1 == std::string::npos) ? std::string::npos : rest.find(':', p1 + 1);
        if (p2 == std::string::npos) Fail(2, "probs arm needs probs:PNAME:TAULO:TAUHI");
        a.model = rest.substr(0, p1);
        a.tauLo = std::strtof(rest.substr(p1 + 1, p2 - p1 - 1).c_str(), nullptr);
        a.tauHi = std::strtof(rest.substr(p2 + 1).c_str(), nullptr);
        if (a.tauLo > a.tauHi) Fail(2, "probs arm needs TAULO <= TAUHI");
    } else if (rule.rfind("table:", 0) == 0) {
        a.kind = Kind::Table;
        a.model = after("table:");
    } else if (rule.rfind("logistic:", 0) == 0) {
        a.kind = Kind::Logistic;
        a.model = after("logistic:");
    } else if (rule.rfind("mlp:", 0) == 0) {
        a.kind = Kind::Mlp;
        a.model = after("mlp:");
    } else {
        Fail(2, "--arm rule is baseline, allsend, probs:..., table:NAME, logistic:NAME or mlp:NAME");
    }
    if (a.name.empty() || a.name.find(',') != std::string::npos) Fail(2, "--arm NAME must be non-empty without commas");
    return a;
}

static std::pair<std::string, std::string> NamePath(const std::string& spec, const char* flag) {
    const std::size_t eq = spec.find('=');
    if (eq == std::string::npos) Fail(2, std::string(flag) + " needs NAME=PATH");
    return {spec.substr(0, eq), spec.substr(eq + 1)};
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
        else if (a == "--probs") o.probs.push_back(NamePath(next("--probs"), "--probs"));
        else if (a == "--table") o.tables.push_back(NamePath(next("--table"), "--table"));
        else if (a == "--logistic") o.logistics.push_back(NamePath(next("--logistic"), "--logistic"));
        else if (a == "--mlp") o.mlps.push_back(NamePath(next("--mlp"), "--mlp"));
        else if (a == "--arm") o.arms.push_back(ParseArm(next("--arm")));
        else if (a == "--near") o.zNear = std::atof(next("--near").c_str());
        else if (a == "--far") o.zFar = std::atof(next("--far").c_str());
        else if (a == "--aspect") o.aspect = std::atof(next("--aspect").c_str());
        else if (a == "--unit-radius") o.unitRadius = std::atof(next("--unit-radius").c_str());
        else if (a == "--warmup") o.warmup = std::atoi(next("--warmup").c_str());
        else if (a == "--repeats") o.repeats = std::atoi(next("--repeats").c_str());
        else if (a == "--batch") o.batch = std::atoi(next("--batch").c_str());
        else if (a == "--profile-batch") o.profileBatch = std::atoi(next("--profile-batch").c_str());
        else if (a == "--profile-repeats") o.profileRepeats = std::atoi(next("--profile-repeats").c_str());
        else if (a == "--order-seed") o.orderSeed = static_cast<unsigned>(std::strtoul(next("--order-seed").c_str(), nullptr, 10));
        else if (a == "--allow-battery") o.allowBattery = true;
        else Fail(2, "unknown argument " + a);
    }
    if (o.instances.empty() || o.poses.empty() || o.out.empty() || o.arms.empty())
        Fail(2, "usage: --instances CSV --poses CSV --out PREFIX --unit-radius U --arm NAME=RULE [--arm ...]");
    if (o.repeats < 1 || o.warmup < 0) Fail(2, "--repeats must be at least 1 and --warmup at least 0");
    if (o.batch < 64) Fail(2, "--batch must be at least 64 (enough work per timed sample)");
    if (o.profileBatch < 64 || o.profileRepeats < 1) Fail(2, "--profile-batch at least 64, --profile-repeats at least 1");
    if (!(o.zNear > 0.0 && o.zFar > o.zNear && o.aspect > 0.0)) Fail(2, "--near, --far and --aspect must be a valid frustum");
    if (!(o.unitRadius > 0.0)) Fail(2, "--unit-radius must be positive");
    return o;
}

template <class T>
static int FindByName(const std::vector<T>& v, const std::string& name) {
    for (std::size_t k = 0; k < v.size(); ++k)
        if (v[k].name == name) return static_cast<int>(k);
    return -1;
}

}  // namespace nosp::x139

using namespace nosp::x139;

int main(int argc, char** argv) {
    if (argc == 2 && std::strcmp(argv[1], "--self-check") == 0) return SelfCheck();

    Options opt = ParseArgs(argc, argv);
    const bool ac = OnAcPower();
    if (!ac && !opt.allowBattery) {
        std::fprintf(stderr, "nosp_x139_instance_table: not on AC power; plug in or pass --allow-battery\n");
        return 3;
    }

    const std::vector<Instance> inst = ReadInstances(opt.instances);
    const std::vector<Pose> poses = ReadPoses(opt.poses);
    const std::size_t I = inst.size();
    const std::size_t V = poses.size();

    // Every model is read once, before any timing.
    Models models;
    for (const auto& [name, path] : opt.probs) models.probs.emplace_back(name, ReadProbs(path, V, I));
    for (const auto& [name, path] : opt.tables) models.tables.push_back(ReadTable(name, path, static_cast<int>(I)));
    for (const auto& [name, path] : opt.logistics) models.logistics.push_back(ReadLogistic(name, path, static_cast<int>(I)));
    for (const auto& [name, path] : opt.mlps) models.mlps.push_back(ReadMlp(name, path, static_cast<int>(I)));
    std::size_t maxHidden = 0;
    for (const Mlp& m : models.mlps)
        for (std::size_t k = 1; k + 1 < m.dims.size(); ++k) maxHidden = std::max(maxHidden, static_cast<std::size_t>(m.dims[k]));
    for (Arm& a : opt.arms) {
        switch (a.kind) {
            case Kind::Probs:
                for (std::size_t k = 0; k < models.probs.size(); ++k)
                    if (models.probs[k].first == a.model) a.index = static_cast<int>(k);
                break;
            case Kind::Table: a.index = FindByName(models.tables, a.model); break;
            case Kind::Logistic: a.index = FindByName(models.logistics, a.model); break;
            case Kind::Mlp: a.index = FindByName(models.mlps, a.model); break;
            default: a.index = 0; break;
        }
        if (a.index < 0) Fail(2, "arm " + a.name + " names a model that was not given");
    }

    // Reserved once: kept transforms, logits, MLP activations, round order, samples.
    std::vector<Xf> xf(I);
    Scratch scratch;
    scratch.z.assign(I, 0.0f);
    for (int k = 0; k < 15; ++k) scratch.hidden.emplace_back(std::max<std::size_t>(maxHidden, 1));
    const int arms = static_cast<int>(opt.arms.size());
    std::mt19937 order(opt.orderSeed);
    std::vector<int> roundOrder(static_cast<std::size_t>(arms));
    for (int i = 0; i < arms; ++i) roundOrder[static_cast<std::size_t>(i)] = i;
    int previousLast = -1;

    struct Row {
        int view;
        std::string arm;
        CullResult r;
        double medianNs, minNs;
        PhaseNs phase;
    };
    std::vector<Row> rows;
    rows.reserve(V * static_cast<std::size_t>(arms));
    volatile double sink = 0.0;

    for (std::size_t pi = 0; pi < V; ++pi) {
        const Pose& pose = poses[pi];
        Mat4 view{}, proj{}, clip{};
        LookAt(pose.eye, pose.target, view);
        Perspective(pose.fovy, opt.aspect, opt.zNear, opt.zFar, proj);
        Multiply(proj, view, clip);
        Plane planes[6];
        FrustumPlanes(clip, planes);
        const ViewCtx vc{&inst, planes, &pose, pi, I, opt.unitRadius};

        std::vector<std::vector<double>> ns(static_cast<std::size_t>(arms));
        std::vector<CullResult> last(static_cast<std::size_t>(arms), CullResult{-1, -1, kNone, -1, 0.0});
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
                CullResult r{0, 0, kNone, -1, 0.0};
                const auto t0 = std::chrono::steady_clock::now();
                for (int b = 0; b < opt.batch; ++b) {
                    r = FullPass(arm, models, vc, scratch, xf.data());
                    sink = sink + r.checksum;
                }
                const auto t1 = std::chrono::steady_clock::now();
                if (round >= 0)
                    ns[static_cast<std::size_t>(a)].push_back(std::chrono::duration<double, std::nano>(t1 - t0).count() /
                                                              opt.batch);
                CullResult& prev = last[static_cast<std::size_t>(a)];
                if (prev.drawn >= 0 && (prev.drawn != r.drawn || prev.tests != r.tests || prev.key != r.key))
                    Fail(1, "the cull changed between rounds of the same view (nondeterministic input)");
                prev = r;
            }
        }
        for (int a = 0; a < arms; ++a) {
            const auto& s = ns[static_cast<std::size_t>(a)];
            if (s.empty()) Fail(1, "no timed samples were taken");
            const Arm& arm = opt.arms[static_cast<std::size_t>(a)];
            const PhaseNs ph = Profile(arm, models, vc, scratch, xf.data(), opt.profileBatch, opt.profileRepeats, sink);
            rows.push_back(Row{static_cast<int>(pi), arm.name, last[static_cast<std::size_t>(a)], Median(s),
                               *std::min_element(s.begin(), s.end()), ph});
        }
    }

    const std::string path = opt.out + "_table.csv";
    FILE* f = std::fopen(path.c_str(), "w");
    if (!f) Fail(1, "cannot write the output CSV");
    std::fprintf(f, "# ac_power=%d cpu=%s order_seed=%u warmup=%d repeats=%d batch=%d profile_batch=%d profile_repeats=%d "
                    "threads=1 near=%.9g far=%.9g aspect=%.9g instances=%zu views=%zu unit_radius=%.9g\n",
                 ac ? 1 : 0, CpuName().c_str(), opt.orderSeed, opt.warmup, opt.repeats, opt.batch, opt.profileBatch,
                 opt.profileRepeats, opt.zNear, opt.zFar, opt.aspect, I, V, opt.unitRadius);
    std::fprintf(f, "view,arm,instances_drawn,tests_run,path,key,cull_ns_median,cull_ns_min,features_ns,lookup_ns,infer_ns,"
                    "traverse_ns\n");
    for (const Row& r : rows) {
        std::fprintf(f, "%d,%s,%d,%d,%s,%d,%.1f,%.1f,%.1f,%.1f,%.1f,%.1f\n", r.view, r.arm.c_str(), r.r.drawn, r.r.tests,
                     PathName(r.r.path), r.r.key, r.medianNs, r.minNs, r.phase.features, r.phase.lookup, r.phase.infer,
                     r.phase.traverse);
    }
    std::fclose(f);
    std::printf("wrote %s (%zu rows)\n", path.c_str(), rows.size());
    return 0;
}
