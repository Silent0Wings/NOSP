// nosp_x127_onion_hysteresis: per-frame timing of the onion inference hysteresis (playground idea 127).
//
// Arms (name=spec, repeated):  every | every_b (recompute every frame, no check)
//                              envelope:<file>  (hysteresis: reuse while inside the envelope text file)
//                              fixed:<K>        (recompute every K frames)
//                              drift:<file>:<K> (envelope, and recompute once the anchor is K frames old)
// Each repeat runs every arm over every path, arms in a seeded order (--order-seed + repeat). Per frame: the decision
// check (looped --inner times and divided), and on a recompute the feature copy, one Session::Run into a preallocated
// output and the decode into a preallocated buffer. Not timed: file reads, session creation, warm-up repeats. One thread,
// one reused session, no allocation in the timed loop. The per-frame value is the median over the timed repeats.
//
// Inputs:  --onnx F --input-name N --output-name N --poses P.f64 --features F.f32 --paths P --frames T
//          --rows B --in-dim D --out-dim N --decode argmax|threshold:<tau> --arm name=spec ...
//          --warmup W --repeats R --inner I --order-seed S --note TEXT --out PREFIX
// Outputs: PREFIX_frames.csv (path,frame,arm,recompute,anchor,check_ns,infer_ns,out_hash),
//          PREFIX_phases.csv (arm totals: lookup, run, decode; recomputes).
// Exit: 0 ok, 1 error (message on stderr), 2 usage.
// Tree walk of idea 100 is NOT in either arm (the Python side compares answers from the reference file).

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
#include <random>
#include <sstream>
#include <string>
#include <vector>

namespace {

constexpr int kBins = 16;
constexpr double kPi = 3.14159265358979323846;

struct Arm {
    std::string name;
    std::string kind;  // every | envelope | fixed | drift
    std::string file;  // envelope file (envelope, drift)
    int k = 0;         // fixed interval or drift budget
    std::vector<double> r, beta;
};

struct Options {
    std::string onnx, input_name, output_name, poses, features, out_prefix, decode, note;
    int paths = 0, frames = 0, rows = 1, in_dim = 1, out_dim = 1;
    int warmup = 5, repeats = 20, inner = 64;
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

// Direction bin of a view direction: the yaw sector, as scripts/onion_hysteresis_core.py direction_bin.
int yaw_bin(const double* d) {
    double theta = std::atan2(d[2], d[0]);
    if (theta < 0.0) theta += 2.0 * kPi;
    int k = static_cast<int>(theta * kBins / (2.0 * kPi));
    return std::min(k, kBins - 1);
}

// The hysteresis test for one frame (the same as core reuses()).
bool reuses(const Arm& env, const double* anchor, const double* pose) {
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

std::vector<double> read_doubles(const std::string& path) {
    std::ifstream in(path, std::ios::binary);
    if (!in) fail("cannot open " + path);
    in.seekg(0, std::ios::end);
    const std::streamsize bytes = in.tellg();
    in.seekg(0, std::ios::beg);
    std::vector<double> out(static_cast<size_t>(bytes) / sizeof(double));
    in.read(reinterpret_cast<char*>(out.data()), bytes);
    if (!in) fail("short read " + path);
    return out;
}

std::vector<float> read_floats(const std::string& path) {
    std::ifstream in(path, std::ios::binary);
    if (!in) fail("cannot open " + path);
    in.seekg(0, std::ios::end);
    const std::streamsize bytes = in.tellg();
    in.seekg(0, std::ios::beg);
    std::vector<float> out(static_cast<size_t>(bytes) / sizeof(float));
    in.read(reinterpret_cast<char*>(out.data()), bytes);
    if (!in) fail("short read " + path);
    return out;
}

// Envelope text: 'bins 16', then one 'r beta' line per bin (scripts/onion_hysteresis_core.py Envelope.to_text).
void read_envelope(const std::string& path, Arm& arm) {
    std::ifstream in(path);
    if (!in) fail("cannot open envelope " + path);
    std::string word;
    int bins = 0;
    in >> word >> bins;
    if (word != "bins" || bins != kBins) fail("envelope " + path + " is not a 16-bin file");
    arm.r.assign(kBins, 0.0);
    arm.beta.assign(kBins, 0.0);
    for (int k = 0; k < kBins; ++k) {
        if (!(in >> arm.r[k] >> arm.beta[k])) fail("envelope " + path + " is short");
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
    return static_cast<double>(std::chrono::duration_cast<std::chrono::nanoseconds>(b - a).count());
}

double median(std::vector<double> v) {
    if (v.empty()) return 0.0;
    std::sort(v.begin(), v.end());
    const size_t n = v.size();
    return n % 2 ? v[n / 2] : 0.5 * (v[n / 2 - 1] + v[n / 2]);
}

int run_self_check() {
    Arm env;
    env.r.assign(kBins, 0.5);
    env.beta.assign(kBins, 0.3);
    const double anchor[6] = {0, 0, 0, 1, 0, 0};
    const double near_pose[6] = {0.1, 0, 0, 1, 0, 0};
    const double turned[6] = {0, 0, 0, 0, 0, 1};
    if (yaw_bin(anchor + 3) != 0) fail("self-check: yaw bin of +x is not 0");
    if (!reuses(env, anchor, near_pose)) fail("self-check: near pose not reused");
    if (reuses(env, anchor, turned)) fail("self-check: turned pose reused");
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
    if (o.repeats < 1 || o.inner < 1) usage("--repeats and --inner must be at least 1");

    const std::vector<double> poses = read_doubles(o.poses);
    const std::vector<float> feats = read_floats(o.features);
    const size_t frame_stride = static_cast<size_t>(o.rows) * o.in_dim;
    if (poses.size() != static_cast<size_t>(o.paths) * o.frames * 6) fail("poses file has the wrong size");
    if (feats.size() != static_cast<size_t>(o.paths) * o.frames * frame_stride) fail("features file has the wrong size");

    Ort::Env env(ORT_LOGGING_LEVEL_WARNING, "nosp_x127");
    Ort::SessionOptions so;
    so.SetIntraOpNumThreads(1);
    so.SetInterOpNumThreads(1);
    so.SetGraphOptimizationLevel(GraphOptimizationLevel::ORT_ENABLE_ALL);
    const std::wstring wonnx(o.onnx.begin(), o.onnx.end());
    Ort::Session session(env, wonnx.c_str(), so);

    // Preallocated buffers: the bound input, the bound output and the decoded answer.
    Ort::MemoryInfo mem = Ort::MemoryInfo::CreateCpu(OrtArenaAllocator, OrtMemTypeDefault);
    std::vector<float> inbuf(static_cast<size_t>(o.rows) * o.in_dim, 0.0f);
    std::vector<float> outbuf(static_cast<size_t>(o.rows) * o.out_dim, 0.0f);
    std::vector<uint8_t> decoded(o.threshold ? outbuf.size() : 1, 0);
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
    // Per cell and repeat: check, run, decode time; recompute flag; served-answer hash.
    std::vector<std::vector<double>> check_t(cells), run_t(cells), dec_t(cells);
    std::vector<uint8_t> recomp(cells, 0);
    std::vector<uint64_t> hash(cells, 0), anchor_of(cells, 0);
    auto cell = [&](size_t a, size_t p, size_t t) { return (a * paths + p) * frames + t; };

    const int total_repeats = o.warmup + o.repeats;
    volatile uint64_t sink = 0;
    for (int rep = 0; rep < total_repeats; ++rep) {
        const bool timed = rep >= o.warmup;
        std::vector<size_t> order(arm_count);
        for (size_t a = 0; a < arm_count; ++a) order[a] = a;
        std::mt19937 rng(o.order_seed + static_cast<unsigned>(rep));
        std::shuffle(order.begin(), order.end(), rng);

        for (size_t a : order) {
            const Arm& arm = o.arms[a];
            for (size_t p = 0; p < paths; ++p) {
                const double* P = poses.data() + p * frames * 6;
                const float* F = feats.data() + p * frames * frame_stride;
                size_t cur = 0;
                uint64_t served = 0;
                for (size_t t = 0; t < frames; ++t) {
                    const size_t c = cell(a, p, t);
                    const double* pose = P + t * 6;
                    // 1. decision check, looped and divided
                    bool need = false;
                    double check_ns = 0.0;
                    if (arm.kind == "every") {
                        need = true;
                    } else {
                        const auto c0 = std::chrono::steady_clock::now();
                        for (int i = 0; i < o.inner; ++i) {
                            bool n;
                            if (arm.kind == "fixed") {
                                n = (t % static_cast<size_t>(arm.k)) == 0;
                            } else {
                                n = !reuses(arm, P + cur * 6, pose);
                                if (arm.kind == "drift" && t - cur >= static_cast<size_t>(arm.k)) n = true;
                            }
                            sink = sink + (n ? 1u : 0u);
                            need = n;
                        }
                        const auto c1 = std::chrono::steady_clock::now();
                        check_ns = ns_between(c0, c1) / o.inner;
                    }
                    if (t == 0) need = true;
                    // 2. recompute: copy the frame's feature rows, run, decode (only on a recompute)
                    double run_ns = 0.0, dec_ns = 0.0;
                    if (need) {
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
                        run_ns = ns_between(r0, r1);
                        dec_ns = ns_between(r1, d1);
                        served = fnv1a(decoded.data(), o.threshold ? decoded.size() : 1);
                        cur = t;
                    }
                    if (timed) {
                        check_t[c].push_back(check_ns);
                        run_t[c].push_back(run_ns);
                        dec_t[c].push_back(dec_ns);
                        recomp[c] = need ? 1 : 0;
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
       << " in_dim=" << o.in_dim << " out_dim=" << o.out_dim << " decode=" << o.decode << " warmup=" << o.warmup
       << " repeats=" << o.repeats << " inner=" << o.inner << " order_seed=" << o.order_seed << " note=" << o.note << "\n";
    fo << "path,frame,arm,recompute,anchor,check_ns,infer_ns,out_hash\n";

    const std::string phases_path = o.out_prefix + "_phases.csv";
    std::ofstream po(phases_path);
    if (!po) fail("cannot write " + phases_path);
    po << "# nosp_x127_onion_hysteresis phases (sums of per-frame medians); note=" << o.note << "\n";
    po << "arm,lookup_ns,run_ns,decode_ns,recomputes\n";

    for (size_t a = 0; a < arm_count; ++a) {
        double lookup = 0.0, run = 0.0, dec = 0.0;
        size_t recomputes = 0;
        for (size_t p = 0; p < paths; ++p) {
            for (size_t t = 0; t < frames; ++t) {
                const size_t c = cell(a, p, t);
                const double chk = median(check_t[c]);
                const double rn = median(run_t[c]);
                const double dc = median(dec_t[c]);
                const bool rc = recomp[c] != 0;
                lookup += chk;
                run += rn;
                dec += dc;
                recomputes += rc ? 1 : 0;
                fo << p << "," << t << "," << o.arms[a].name << "," << (rc ? 1 : 0) << "," << anchor_of[c] << ","
                   << chk << "," << (rn + dc) << "," << std::hex << hash[c] << std::dec << "\n";
            }
        }
        po << o.arms[a].name << "," << lookup << "," << run << "," << dec << "," << recomputes << "\n";
    }
    return 0;
}
