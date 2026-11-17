// nosp_x127_onion_hysteresis: per-frame timing of the onion inference hysteresis (playground idea 127).
//
// Arms (name=spec, repeated):  every | every_b (recompute every frame, no check)
//                              envelope:<file>  (hysteresis: reuse while inside the envelope text file)
//                              fixed:<K>        (recompute every K frames)
//                              drift:<file>:<K> (envelope, and recompute once the anchor is K frames old)
// Each repeat runs every arm over every path, arms in a seeded order (--order-seed + repeat). Per frame: the decision
// check (looped --inner times and divided), and on a recompute the feature copy, one Session::Run into a preallocated
// output, the decode into a preallocated buffer and (with --tree) idea 100's tree walk. Not timed: file reads, session
// creation, warm-up repeats. One reused session, --threads intra-op threads (picked by measurement in the flow and written to
// the CSV header), inter-op 1, every graph optimisation, fixed shapes, no allocation in the timed loop. The per-frame value
// is the median over the timed repeats.
//
// 2026-11-16 (owner request, performance rework): the check is O(1). A recompute caches the anchor's constants (its bin's
// r^2 and cos(beta), read from the envelope file); a frame then costs 3 differences, 6 products and two compares (no sqrt,
// acos or atan2 on the per-frame path; the bin's atan2 runs once per recompute, only on a miss). Phases are timed apart
// (check, feature copy, run, decode, walk) and every recompute carries its reason (first frame, envelope miss, drift budget,
// fixed schedule, every frame), so the flow reports the fallback shares.
//
// Inputs:  --onnx F --input-name N --output-name N --poses P.f64 --features F.f32 --paths P --frames T
//          --rows B --in-dim D --out-dim N --decode argmax|threshold:<tau> [--tree T.bin] [--threads N] --arm name=spec ...
//          --warmup W --repeats R --inner I --order-seed S --note TEXT --out PREFIX
// Outputs: PREFIX_frames.csv (path,frame,arm,recompute,anchor,check_ns,infer_ns,out_hash,feat_ns,run_ns,decode_ns,walk_ns,
//          reason), PREFIX_phases.csv (arm totals per phase, recomputes by reason).
// infer_ns (the gated inference of a recompute) = run + decode, as before the rework; feat_ns and walk_ns are reported apart.
// With --tree the served answer (out_hash) is idea 100's drawn mask (walk kept, or not removable), the reference's answer.
// Exit: 0 ok, 1 error (message on stderr), 2 usage.

#include <onnxruntime_cxx_api.h>

#include <algorithm>
#include <chrono>
#include <cmath>
#include <cstdint>
#include <cstdio>
#include <cstdlib>
#include <cstring>
#include <fstream>
#include <iostream>
#include <iterator>
#include <random>
#include <sstream>
#include <string>
#include <vector>

namespace {

constexpr int kBins = 16;
constexpr double kPi = 3.14159265358979323846;

enum Reason : uint8_t { kReuse = 0, kFirst = 1, kMiss = 2, kDrift = 3, kFixed = 4, kEvery = 5 };
constexpr int kReasons = 6;
const char* const kReasonNames[kReasons] = {"reuse", "first_frame", "envelope_miss", "drift_budget", "fixed_schedule",
                                             "every_frame"};

struct Arm {
    std::string name;
    std::string kind;  // every | envelope | fixed | drift
    std::string file;  // envelope file (envelope, drift)
    int k = 0;         // fixed interval or drift budget
    std::vector<double> r, beta, r2, cosb;
};

struct Tree {
    std::vector<int32_t> left, right, group;
    std::vector<uint8_t> removable;
};

struct Options {
    std::string onnx, input_name, output_name, poses, features, out_prefix, decode, note, tree;
    int paths = 0, frames = 0, rows = 1, in_dim = 1, out_dim = 1;
    int warmup = 5, repeats = 20, inner = 64, threads = 1;
    unsigned order_seed = 1;
    double tau = 0.0;
    bool threshold = false;
    bool self_check = false;
    std::vector<Arm> arms;
};

[[noreturn]] void usage(const char* msg) {
    std::cerr << "nosp_x127_onion_hysteresis: " << msg << "\n";
    std::exit(2);
}

[[noreturn]] void fail(const std::string& msg) {
    std::cerr << "nosp_x127_onion_hysteresis: " << msg << "\n";
    std::exit(1);
}

// Direction bin of a view direction: the yaw sector, as scripts/onion_hysteresis_core.py direction_bin. Runs once per
// recompute (the anchor's bin), never per frame.
int yaw_bin(const double* d) {
    double theta = std::atan2(d[2], d[0]);
    if (theta < 0.0) theta += 2.0 * kPi;
    int k = static_cast<int>(theta * kBins / (2.0 * kPi));
    return std::min(k, kBins - 1);
}

// The constants a recompute caches (core AnchorConstants): the anchor pose, its bin's r^2 and cos(beta).
struct AnchorState {
    double pose[6] = {0, 0, 0, 1, 0, 0};
    double r2 = 0.0;
    double cosb = 1.0;
};

inline void set_anchor(AnchorState& s, const Arm& env, const double* pose) {
    std::memcpy(s.pose, pose, 6 * sizeof(double));
    const int k = yaw_bin(pose + 3);
    s.r2 = env.r2[k];
    s.cosb = env.cosb[k];
}

// The O(1) hysteresis test (core reuses_fast): squared distance <= r^2, clamped view cosine >= cos(beta).
inline bool reuses_fast(const AnchorState& s, const double* pose) {
    const double dx = pose[0] - s.pose[0];
    const double dy = pose[1] - s.pose[1];
    const double dz = pose[2] - s.pose[2];
    if (!(dx * dx + dy * dy + dz * dz <= s.r2)) return false;
    double dot = s.pose[3] * pose[3] + s.pose[4] * pose[4] + s.pose[5] * pose[5];
    dot = std::max(-1.0, std::min(1.0, dot));
    return dot >= s.cosb;
}

// The original test (core reuses: sqrt and acos, the bin per frame); --self-check compares the two.
bool reuses_reference(const Arm& env, const double* anchor, const double* pose) {
    const int k = yaw_bin(anchor + 3);
    const double dx = pose[0] - anchor[0];
    const double dy = pose[1] - anchor[1];
    const double dz = pose[2] - anchor[2];
    const double dist = std::sqrt(dx * dx + dy * dy + dz * dz);
    double dot = anchor[3] * pose[3] + anchor[4] * pose[4] + anchor[5] * pose[5];
    dot = std::max(-1.0, std::min(1.0, dot));
    const double ang = std::acos(dot);
    return dist <= env.r[k] && ang <= env.beta[k];
}

std::vector<uint8_t> read_bytes(const std::string& path) {
    std::ifstream in(path, std::ios::binary);
    if (!in) fail("cannot open " + path);
    return std::vector<uint8_t>(std::istreambuf_iterator<char>(in), std::istreambuf_iterator<char>());
}

std::vector<double> read_doubles(const std::string& path) {
    const std::vector<uint8_t> b = read_bytes(path);
    std::vector<double> out(b.size() / sizeof(double));
    if (!out.empty()) std::memcpy(out.data(), b.data(), out.size() * sizeof(double));
    return out;
}

std::vector<float> read_floats(const std::string& path) {
    const std::vector<uint8_t> b = read_bytes(path);
    std::vector<float> out(b.size() / sizeof(float));
    if (!out.empty()) std::memcpy(out.data(), b.data(), out.size() * sizeof(float));
    return out;
}

// Tree file (magic "X127TRE1", core pack_tree): u32 N, u32 G; i32 left[N]; i32 right[N]; i32 group[N]; u8 removable[G].
Tree read_tree(const std::string& path) {
    const std::vector<uint8_t> b = read_bytes(path);
    if (b.size() < 16 || std::memcmp(b.data(), "X127TRE1", 8) != 0) fail("tree file " + path + ": bad magic");
    uint32_t n = 0, g = 0;
    std::memcpy(&n, b.data() + 8, 4);
    std::memcpy(&g, b.data() + 12, 4);
    const size_t want = 16 + static_cast<size_t>(n) * 12 + g;
    if (b.size() != want) fail("tree file " + path + ": wrong size");
    Tree t;
    t.left.resize(n);
    t.right.resize(n);
    t.group.resize(n);
    t.removable.resize(g);
    size_t off = 16;
    std::memcpy(t.left.data(), b.data() + off, n * 4u);
    off += n * 4u;
    std::memcpy(t.right.data(), b.data() + off, n * 4u);
    off += n * 4u;
    std::memcpy(t.group.data(), b.data() + off, n * 4u);
    off += n * 4u;
    if (g) std::memcpy(t.removable.data(), b.data() + off, g);
    return t;
}

// The walk on the thresholded node bits (idea 100's walk_batch rule), then the drawn mask: kept, or not removable.
// kept and stack are preallocated by the caller.
void walk_drawn(const Tree& t, const uint8_t* keep_bits, uint8_t* drawn, std::vector<uint8_t>& kept,
                std::vector<int32_t>& stack) {
    std::fill(kept.begin(), kept.end(), uint8_t{0});
    size_t top = 0;
    stack[top++] = 0;
    while (top > 0) {
        const int32_t n = stack[--top];
        if (!keep_bits[n]) continue;
        if (t.left[n] < 0) {
            kept[static_cast<size_t>(t.group[n])] = 1;
        } else {
            stack[top++] = t.left[n];
            stack[top++] = t.right[n];
        }
    }
    for (size_t g = 0; g < kept.size(); ++g) drawn[g] = (kept[g] || !t.removable[g]) ? 1 : 0;
}

// Envelope text (core Envelope.to_text): 'bins 16', then one 'r beta r2 cosb' line per bin.
void read_envelope(const std::string& path, Arm& arm) {
    std::ifstream in(path);
    if (!in) fail("cannot open envelope " + path);
    std::string word;
    int bins = 0;
    in >> word >> bins;
    if (word != "bins" || bins != kBins) fail("envelope " + path + " is not a 16-bin file");
    arm.r.assign(kBins, 0.0);
    arm.beta.assign(kBins, 0.0);
    arm.r2.assign(kBins, 0.0);
    arm.cosb.assign(kBins, 1.0);
    for (int k = 0; k < kBins; ++k) {
        if (!(in >> arm.r[k] >> arm.beta[k] >> arm.r2[k] >> arm.cosb[k])) fail("envelope " + path + " is short");
    }
}

Arm parse_arm(const std::string& text) {
    const size_t eq = text.find('=');
    if (eq == std::string::npos) usage("--arm needs name=spec");
    Arm arm;
    arm.name = text.substr(0, eq);
    const std::string spec = text.substr(eq + 1);
    if (spec == "every" || spec == "every_b") {
        arm.kind = "every";
    } else if (spec.rfind("envelope:", 0) == 0) {
        arm.kind = "envelope";
        arm.file = spec.substr(9);
        read_envelope(arm.file, arm);
    } else if (spec.rfind("fixed:", 0) == 0) {
        arm.kind = "fixed";
        arm.k = std::stoi(spec.substr(6));
        if (arm.k < 1) usage("fixed K must be at least 1");
    } else if (spec.rfind("drift:", 0) == 0) {
        arm.kind = "drift";
        const std::string rest = spec.substr(6);
        const size_t colon = rest.rfind(':');
        if (colon == std::string::npos) usage("drift needs drift:<file>:<K>");
        arm.file = rest.substr(0, colon);
        arm.k = std::stoi(rest.substr(colon + 1));
        read_envelope(arm.file, arm);
    } else {
        usage("unknown arm spec");
    }
    return arm;
}

Options parse(int argc, char** argv) {
    Options o;
    for (int i = 1; i < argc; ++i) {
        const std::string a = argv[i];
        auto next = [&]() -> std::string {
            if (i + 1 >= argc) usage(("missing value after " + a).c_str());
            return argv[++i];
        };
        if (a == "--self-check") o.self_check = true;
        else if (a == "--onnx") o.onnx = next();
        else if (a == "--input-name") o.input_name = next();
        else if (a == "--output-name") o.output_name = next();
        else if (a == "--poses") o.poses = next();
        else if (a == "--features") o.features = next();
        else if (a == "--paths") o.paths = std::stoi(next());
        else if (a == "--frames") o.frames = std::stoi(next());
        else if (a == "--rows") o.rows = std::stoi(next());
        else if (a == "--in-dim") o.in_dim = std::stoi(next());
        else if (a == "--out-dim") o.out_dim = std::stoi(next());
        else if (a == "--decode") {
            o.decode = next();
            if (o.decode == "argmax") o.threshold = false;
            else if (o.decode.rfind("threshold:", 0) == 0) {
                o.threshold = true;
                o.tau = std::stod(o.decode.substr(10));
            } else usage("--decode is argmax or threshold:<tau>");
        }
        else if (a == "--tree") o.tree = next();
        else if (a == "--threads") o.threads = std::stoi(next());
        else if (a == "--arm") o.arms.push_back(parse_arm(next()));
        else if (a == "--warmup") o.warmup = std::stoi(next());
        else if (a == "--repeats") o.repeats = std::stoi(next());
        else if (a == "--inner") o.inner = std::stoi(next());
        else if (a == "--order-seed") o.order_seed = static_cast<unsigned>(std::stoul(next()));
        else if (a == "--note") o.note = next();
        else if (a == "--out") o.out_prefix = next();
        else usage(("unknown option " + a).c_str());
    }
    return o;
}

uint64_t fnv1a(const uint8_t* p, size_t n) {
    uint64_t h = 1469598103934665603ULL;
    for (size_t i = 0; i < n; ++i) {
        h ^= p[i];
        h *= 1099511628211ULL;
    }
    return h;
}

double ns_between(std::chrono::steady_clock::time_point a, std::chrono::steady_clock::time_point b) {
    return std::chrono::duration<double, std::nano>(b - a).count();
}

double median(std::vector<double> v) {
    if (v.empty()) return 0.0;
    std::sort(v.begin(), v.end());
    const size_t n = v.size();
    return n % 2 ? v[n / 2] : 0.5 * (v[n / 2 - 1] + v[n / 2]);
}

void fill_constants(Arm& env) {
    env.r2.resize(kBins);
    env.cosb.resize(kBins);
    for (int k = 0; k < kBins; ++k) {
        env.r2[k] = env.r[k] * env.r[k];
        env.cosb[k] = std::cos(env.beta[k]);
    }
}

int run_self_check() {
    Arm env;
    env.r.assign(kBins, 0.5);
    env.beta.assign(kBins, 0.3);
    fill_constants(env);
    const double anchor[6] = {0, 0, 0, 1, 0, 0};
    const double near_pose[6] = {0.1, 0, 0, 1, 0, 0};
    const double turned[6] = {0, 0, 0, 0, 0, 1};
    if (yaw_bin(anchor + 3) != 0) fail("self-check: yaw bin of +x is not 0");
    AnchorState s;
    set_anchor(s, env, anchor);
    if (!reuses_fast(s, near_pose) || !reuses_reference(env, anchor, near_pose)) fail("self-check: near pose not reused");
    if (reuses_fast(s, turned) || reuses_reference(env, anchor, turned)) fail("self-check: turned pose reused");

    // Fast against reference on random anchor / pose pairs with random envelopes, and the cost of each per frame.
    std::mt19937_64 rng(20261116ULL);
    std::uniform_real_distribution<double> u(-1.0, 1.0), ur(0.0, 1.0), ub(0.0, 0.6);
    for (int k = 0; k < kBins; ++k) {
        env.r[k] = ur(rng);
        env.beta[k] = ub(rng);
    }
    fill_constants(env);
    const int n = 200000;
    std::vector<double> anchors(static_cast<size_t>(n) * 6), poses(static_cast<size_t>(n) * 6);
    for (int i = 0; i < n; ++i) {
        double* a = &anchors[static_cast<size_t>(i) * 6];
        double* p = &poses[static_cast<size_t>(i) * 6];
        for (int j = 0; j < 3; ++j) a[j] = 3.0 * u(rng);
        for (int j = 0; j < 3; ++j) p[j] = a[j] + 0.6 * u(rng);
        double na = 0.0, np = 0.0;
        for (int j = 3; j < 6; ++j) {
            a[j] = u(rng);
            na += a[j] * a[j];
        }
        for (int j = 3; j < 6; ++j) {
            p[j] = a[j] / std::sqrt(na) + 0.4 * u(rng);
            np += p[j] * p[j];
        }
        for (int j = 3; j < 6; ++j) {
            a[j] /= std::sqrt(na);
            p[j] /= std::sqrt(np);
        }
    }
    int differ = 0, reused = 0;
    std::vector<AnchorState> states(static_cast<size_t>(n));
    for (int i = 0; i < n; ++i) set_anchor(states[static_cast<size_t>(i)], env, &anchors[static_cast<size_t>(i) * 6]);
    for (int i = 0; i < n; ++i) {
        const bool f = reuses_fast(states[static_cast<size_t>(i)], &poses[static_cast<size_t>(i) * 6]);
        const bool r = reuses_reference(env, &anchors[static_cast<size_t>(i) * 6], &poses[static_cast<size_t>(i) * 6]);
        differ += f != r ? 1 : 0;
        reused += f ? 1 : 0;
    }
    volatile int sink = 0;
    const auto t0 = std::chrono::steady_clock::now();
    for (int i = 0; i < n; ++i) sink = sink + (reuses_fast(states[static_cast<size_t>(i)], &poses[static_cast<size_t>(i) * 6]) ? 1 : 0);
    const auto t1 = std::chrono::steady_clock::now();
    for (int i = 0; i < n; ++i)
        sink = sink + (reuses_reference(env, &anchors[static_cast<size_t>(i) * 6], &poses[static_cast<size_t>(i) * 6]) ? 1 : 0);
    const auto t2 = std::chrono::steady_clock::now();
    std::cout << "self-check reuse test: " << n << " pairs, differ " << differ << ", reused " << reused << "; fast "
              << ns_between(t0, t1) / n << " ns, reference " << ns_between(t1, t2) / n << " ns per frame\n";
    if (differ != 0 || reused < n / 100 || reused > n - n / 100) fail("self-check: fast and reference reuse tests disagree");

    // Tree walk: root 0 -> leaves 1 (group 0, removable) and 2 (group 1, not removable).
    Tree t;
    t.left = {1, -1, -1};
    t.right = {2, -1, -1};
    t.group = {-1, 0, 1};
    t.removable = {1, 0};
    std::vector<uint8_t> kept(2), drawn(2);
    std::vector<int32_t> stack(5);
    const uint8_t all[3] = {1, 1, 0};
    walk_drawn(t, all, drawn.data(), kept, stack);
    if (!(drawn[0] == 1 && drawn[1] == 1)) fail("self-check: tree walk keeps the removable leaf wrongly");
    const uint8_t drop[3] = {1, 0, 0};
    walk_drawn(t, drop, drawn.data(), kept, stack);
    if (!(drawn[0] == 0 && drawn[1] == 1)) fail("self-check: tree walk drawn mask is wrong");
    std::cout << "self-check ok\n";
    return 0;
}

}  // namespace

int main(int argc, char** argv) {
    Options o = parse(argc, argv);
    if (o.self_check) return run_self_check();
    if (o.onnx.empty() || o.poses.empty() || o.features.empty() || o.out_prefix.empty()) usage("--onnx, --poses, --features, --out are required");
    if (o.arms.empty()) usage("at least one --arm");
    if (o.paths < 1 || o.frames < 2) usage("--paths and --frames (>= 2) are required");
    if (o.repeats < 1 || o.inner < 1 || o.threads < 1) usage("--repeats, --inner and --threads must be at least 1");

    const std::vector<double> poses = read_doubles(o.poses);
    const std::vector<float> feats = read_floats(o.features);
    const size_t frame_stride = static_cast<size_t>(o.rows) * o.in_dim;
    if (poses.size() != static_cast<size_t>(o.paths) * o.frames * 6) fail("poses file has the wrong size");
    if (feats.size() != static_cast<size_t>(o.paths) * o.frames * frame_stride) fail("features file has the wrong size");
    Tree tree;
    const bool walk = !o.tree.empty();
    if (walk) {
        if (!o.threshold) usage("--tree needs --decode threshold:<tau>");
        tree = read_tree(o.tree);
        if (static_cast<int>(tree.left.size()) != o.rows * o.out_dim) fail("tree nodes differ from rows x out-dim");
    }

    Ort::Env env(ORT_LOGGING_LEVEL_WARNING, "nosp_x127");
    Ort::SessionOptions so;
    so.SetIntraOpNumThreads(o.threads);
    so.SetInterOpNumThreads(1);
    so.SetGraphOptimizationLevel(GraphOptimizationLevel::ORT_ENABLE_ALL);
    const std::wstring wonnx(o.onnx.begin(), o.onnx.end());
    Ort::Session session(env, wonnx.c_str(), so);

    // Preallocated buffers: the bound input, the bound output, the decoded answer, the walk's kept mask, stack and answer.
    Ort::MemoryInfo mem = Ort::MemoryInfo::CreateCpu(OrtArenaAllocator, OrtMemTypeDefault);
    std::vector<float> inbuf(static_cast<size_t>(o.rows) * o.in_dim, 0.0f);
    std::vector<float> outbuf(static_cast<size_t>(o.rows) * o.out_dim, 0.0f);
    std::vector<uint8_t> decoded(o.threshold ? outbuf.size() : 1, 0);
    std::vector<uint8_t> kept(walk ? tree.removable.size() : 0, 0), drawn(walk ? tree.removable.size() : 0, 0);
    std::vector<int32_t> stack(walk ? tree.left.size() + 2 : 0, 0);
    const std::vector<int64_t> in_shape{o.rows, o.in_dim};
    const std::vector<int64_t> out_shape{o.rows, o.out_dim};
    Ort::Value in_val = Ort::Value::CreateTensor<float>(mem, inbuf.data(), inbuf.size(), in_shape.data(), in_shape.size());
    Ort::Value out_val = Ort::Value::CreateTensor<float>(mem, outbuf.data(), outbuf.size(), out_shape.data(), out_shape.size());
    const char* in_names[] = {o.input_name.c_str()};
    const char* out_names[] = {o.output_name.c_str()};
    Ort::RunOptions run_opts;

    const size_t arm_count = o.arms.size();
    const size_t frames = static_cast<size_t>(o.frames);
    const size_t paths = static_cast<size_t>(o.paths);
    const size_t cells = arm_count * paths * frames;
    // Per cell and repeat: check, feature copy, run, decode, walk time; recompute flag and reason; served-answer hash.
    std::vector<std::vector<double>> check_t(cells), feat_t(cells), run_t(cells), dec_t(cells), walk_t(cells);
    for (auto* v : {&check_t, &feat_t, &run_t, &dec_t, &walk_t})
        for (auto& per : *v) per.reserve(static_cast<size_t>(o.repeats));
    std::vector<uint8_t> recomp(cells, 0), reason(cells, 0);
    std::vector<uint64_t> hash(cells, 0), anchor_of(cells, 0);
    auto cell = [&](size_t a, size_t p, size_t t) { return (a * paths + p) * frames + t; };

    const int total_repeats = o.warmup + o.repeats;
    volatile uint64_t sink = 0;
    std::vector<size_t> order(arm_count);
    for (int rep = 0; rep < total_repeats; ++rep) {
        const bool timed = rep >= o.warmup;
        for (size_t a = 0; a < arm_count; ++a) order[a] = a;
        std::mt19937 rng(o.order_seed + static_cast<unsigned>(rep));
        std::shuffle(order.begin(), order.end(), rng);

        for (size_t a : order) {
            const Arm& arm = o.arms[a];
            const bool has_env = arm.kind == "envelope" || arm.kind == "drift";
            for (size_t p = 0; p < paths; ++p) {
                const double* P = poses.data() + p * frames * 6;
                const float* F = feats.data() + p * frames * frame_stride;
                size_t cur = 0;
                uint64_t served = 0;
                AnchorState st;
                if (has_env) set_anchor(st, arm, P);  // frame 0 recomputes; its constants are cached before the loop
                for (size_t t = 0; t < frames; ++t) {
                    const size_t c = cell(a, p, t);
                    const double* pose = P + t * 6;
                    // 1. decision check, looped and divided; the pose is read through a volatile pointer so the
                    //    loop-invariant test is not hoisted out of the timed loop
                    bool need = false;
                    uint8_t why = kReuse;
                    double check_ns = 0.0;
                    if (arm.kind == "every") {
                        need = true;
                        why = kEvery;
                    } else {
                        const double* volatile pv = pose;
                        const auto c0 = std::chrono::steady_clock::now();
                        for (int i = 0; i < o.inner; ++i) {
                            bool n;
                            if (arm.kind == "fixed") {
                                n = (t % static_cast<size_t>(arm.k)) == 0;
                            } else {
                                n = !reuses_fast(st, pv);
                                if (arm.kind == "drift" && t - cur >= static_cast<size_t>(arm.k)) n = true;
                            }
                            sink = sink + (n ? 1u : 0u);
                            need = n;
                        }
                        const auto c1 = std::chrono::steady_clock::now();
                        check_ns = ns_between(c0, c1) / o.inner;
                        if (need) {
                            if (arm.kind == "fixed") why = kFixed;
                            else if (arm.kind == "drift" && t - cur >= static_cast<size_t>(arm.k)) why = kDrift;
                            else why = kMiss;
                        }
                    }
                    if (t == 0) {
                        need = true;
                        if (arm.kind != "every") why = kFirst;
                    }
                    // 2. recompute (only on a miss): copy the frame's feature rows, run, decode, walk; cache the anchor
                    double feat_ns = 0.0, run_ns = 0.0, dec_ns = 0.0, walk_ns = 0.0;
                    if (need) {
                        const auto f0 = std::chrono::steady_clock::now();
                        std::memcpy(inbuf.data(), F + t * frame_stride, frame_stride * sizeof(float));
                        const auto r0 = std::chrono::steady_clock::now();
                        session.Run(run_opts, in_names, &in_val, 1, out_names, &out_val, 1);
                        const auto r1 = std::chrono::steady_clock::now();
                        if (o.threshold) {
                            const float tau = static_cast<float>(o.tau);
                            for (size_t i = 0; i < outbuf.size(); ++i) decoded[i] = outbuf[i] >= tau ? 1 : 0;
                        } else {
                            size_t best = 0;
                            for (size_t i = 1; i < outbuf.size(); ++i) {
                                if (outbuf[i] > outbuf[best]) best = i;
                            }
                            decoded[0] = static_cast<uint8_t>(best);
                        }
                        const auto d1 = std::chrono::steady_clock::now();
                        if (walk) walk_drawn(tree, decoded.data(), drawn.data(), kept, stack);
                        const auto w1 = std::chrono::steady_clock::now();
                        feat_ns = ns_between(f0, r0);
                        run_ns = ns_between(r0, r1);
                        dec_ns = ns_between(r1, d1);
                        walk_ns = walk ? ns_between(d1, w1) : 0.0;
                        served = walk ? fnv1a(drawn.data(), drawn.size()) : fnv1a(decoded.data(), o.threshold ? decoded.size() : 1);
                        cur = t;
                        if (has_env) set_anchor(st, arm, pose);
                    }
                    if (timed) {
                        check_t[c].push_back(check_ns);
                        feat_t[c].push_back(feat_ns);
                        run_t[c].push_back(run_ns);
                        dec_t[c].push_back(dec_ns);
                        walk_t[c].push_back(walk_ns);
                        recomp[c] = need ? 1 : 0;
                        reason[c] = need ? why : static_cast<uint8_t>(kReuse);
                        hash[c] = served;
                        anchor_of[c] = cur;
                    }
                }
            }
        }
    }
    (void)sink;

    // Write the frames and the per-arm phase totals (medians over the timed repeats, per frame).
    const std::string frames_path = o.out_prefix + "_frames.csv";
    std::ofstream fo(frames_path);
    if (!fo) fail("cannot write " + frames_path);
    fo << "# nosp_x127_onion_hysteresis frames; ORT " << Ort::GetVersionString() << "; rows=" << o.rows
       << " in_dim=" << o.in_dim << " out_dim=" << o.out_dim << " decode=" << o.decode << " tree=" << (walk ? 1 : 0)
       << " warmup=" << o.warmup << " repeats=" << o.repeats << " inner=" << o.inner << " order_seed=" << o.order_seed
       << " threads=" << o.threads << " check=o1_v2 note=" << o.note << "\n";
    fo << "path,frame,arm,recompute,anchor,check_ns,infer_ns,out_hash,feat_ns,run_ns,decode_ns,walk_ns,reason\n";

    const std::string phases_path = o.out_prefix + "_phases.csv";
    std::ofstream po(phases_path);
    if (!po) fail("cannot write " + phases_path);
    po << "# nosp_x127_onion_hysteresis phases (sums of per-frame medians); threads=" << o.threads << " note=" << o.note << "\n";
    po << "arm,lookup_ns,feat_ns,run_ns,decode_ns,walk_ns,recomputes,frames";
    for (int r = 0; r < kReasons; ++r) po << ",n_" << kReasonNames[r];
    po << ",threads\n";

    for (size_t a = 0; a < arm_count; ++a) {
        double lookup = 0.0, featsum = 0.0, run = 0.0, dec = 0.0, walksum = 0.0;
        size_t recomputes = 0;
        size_t by_reason[kReasons] = {0, 0, 0, 0, 0, 0};
        for (size_t p = 0; p < paths; ++p) {
            for (size_t t = 0; t < frames; ++t) {
                const size_t c = cell(a, p, t);
                const double chk = median(check_t[c]);
                const double fe = median(feat_t[c]);
                const double rn = median(run_t[c]);
                const double dc = median(dec_t[c]);
                const double wk = median(walk_t[c]);
                const bool rc = recomp[c] != 0;
                lookup += chk;
                featsum += fe;
                run += rn;
                dec += dc;
                walksum += wk;
                recomputes += rc ? 1 : 0;
                by_reason[reason[c] < kReasons ? reason[c] : 0] += 1;
                char hex[17];
                std::snprintf(hex, sizeof(hex), "%016llx", static_cast<unsigned long long>(hash[c]));
                fo << p << "," << t << "," << o.arms[a].name << "," << (rc ? 1 : 0) << "," << anchor_of[c] << "," << chk
                   << "," << (rn + dc) << "," << hex << "," << fe << "," << rn << "," << dc << "," << wk << ","
                   << static_cast<int>(reason[c]) << "\n";
            }
        }
        po << o.arms[a].name << "," << lookup << "," << featsum << "," << run << "," << dec << "," << walksum << ","
           << recomputes << "," << paths * frames;
        for (int r = 0; r < kReasons; ++r) po << "," << by_reason[r];
        po << "," << o.threads << "\n";
    }
    return 0;
}
