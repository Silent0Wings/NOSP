// Idea 131 - onion anchor gating: the replay tool. CPU only, one ONNX Runtime session on one thread, arms interleaved by a
// seeded order, no allocation in the timed loops. It times the decision of each arm per frame (lookup and envelope test, and
// the network's inference on a miss, with its decode) and writes the served answer's hash, which the Python side checks
// against the every-frame answers.
//
// Inputs (binary, little-endian, written by scripts/run_flow.py):
//   --features F   frames x rows x in_dim float32: the network's feature rows for each frame (path-major)
//   --poses P      frames x 6 float64: position (x, y, z) and view direction (x, y, z) of each frame
//   --env E        an envelope file (magic "X131ENV1"), used by the anchors / anchors_iso / nearest arms, see ReadEnvelope
//   --tree T       a tree file (magic "X131TRE1") for --decode tree:<tau>, see ReadTree
// Arms: --arm name=every | name=anchors:<env> | name=nearest:<env> | name=fixed:<K>. The file of an arm is named after the colon.
// Decode: argmax (rows must be 1) | threshold:<tau> (answer = out >= tau, rows*out_dim bytes) | tree:<tau> with --tree.
// Outputs: <out>_frames.csv (settings header, then one row per frame and arm) and <out>_phases.csv.
// --self-check checks the engine's ConformalLowerBound (src/neural/AnisotropicRadiusMap.cpp, compiled by path) and FNV-1a.
#include <onnxruntime_cxx_api.h>

#include "nosp/neural/AnisotropicRadiusMap.hpp"

#include <algorithm>
#include <array>
#include <chrono>
#include <cmath>
#include <cstdint>
#include <cstdio>
#include <cstring>
#include <fstream>
#include <iterator>
#include <limits>
#include <map>
#include <memory>
#include <optional>
#include <random>
#include <span>
#include <stdexcept>
#include <string>
#include <vector>

namespace {

constexpr int kBins = 16;
constexpr int kDirs = 32;
constexpr double kPi = 3.14159265358979323846;
constexpr std::uint64_t kFnvOffset = 0xcbf29ce484222325ULL;
constexpr std::uint64_t kFnvPrime = 0x100000001b3ULL;

std::uint64_t Fnv1a(const std::uint8_t* p, std::size_t n) {
    std::uint64_t h = kFnvOffset;
    for (std::size_t i = 0; i < n; ++i) {
        h ^= p[i];
        h *= kFnvPrime;
    }
    return h;
}

std::vector<std::uint8_t> ReadBytes(const std::string& path) {
    std::ifstream f(path, std::ios::binary);
    if (!f) throw std::runtime_error("cannot open " + path);
    return std::vector<std::uint8_t>(std::istreambuf_iterator<char>(f), std::istreambuf_iterator<char>());
}

class Cursor {
public:
    explicit Cursor(const std::vector<std::uint8_t>& b) : b_(b) {}
    template <typename T>
    void Take(std::size_t n, std::vector<T>& out) {
        const std::size_t bytes = n * sizeof(T);
        if (off_ + bytes > b_.size()) throw std::runtime_error("file is shorter than its header says");
        out.resize(n);
        if (bytes) std::memcpy(out.data(), b_.data() + off_, bytes);
        off_ += bytes;
    }
    void Magic(const char* m) {
        const std::size_t n = std::strlen(m);
        if (b_.size() < off_ + n || std::memcmp(b_.data() + off_, m, n) != 0) throw std::runtime_error("bad magic");
        off_ += n;
    }
private:
    const std::vector<std::uint8_t>& b_;
    std::size_t off_ = 0;
};

// Envelope file, written by scripts/run_flow.py (struct layout, little-endian):
//   char[8] "X131ENV1"; u32 A (anchors), u32 S (shells), u32 32 (directions), u32 16 (bins);
//   f64 centre[3], f64 r0; f64 shells[S]; f64 dirs[32][3]; f64 apos[A][3]; f64 aview[A][3];
//   f64 r[A][16]; f64 beta[A][16]; u8 cal[A][16]; u64 hash[A] (FNV-1a of the anchor's stored answer).
struct Envelope {
    std::uint32_t A = 0;
    double centre[3] = {0, 0, 0};
    double r0 = 1.0;
    std::vector<double> shells, dirs, apos, aview, r, beta;
    std::vector<std::uint8_t> cal;
    std::vector<std::uint64_t> hash;
};

Envelope ReadEnvelope(const std::string& path) {
    const auto bytes = ReadBytes(path);
    Cursor c(bytes);
    c.Magic("X131ENV1");
    std::vector<std::uint32_t> hdr;
    c.Take(4, hdr);
    if (hdr[2] != kDirs || hdr[3] != kBins) throw std::runtime_error("envelope file: directions or bins differ");
    Envelope e;
    e.A = hdr[0];
    std::vector<double> head;
    c.Take(4, head);
    std::memcpy(e.centre, head.data(), 3 * sizeof(double));
    e.r0 = head[3];
    c.Take(hdr[1], e.shells);
    c.Take(kDirs * 3, e.dirs);
    c.Take(e.A * 3, e.apos);
    c.Take(e.A * 3, e.aview);
    c.Take(e.A * kBins, e.r);
    c.Take(e.A * kBins, e.beta);
    c.Take(e.A * kBins, e.cal);
    c.Take(e.A, e.hash);
    if (!(e.r0 > 0.0)) throw std::runtime_error("envelope file: R0 must be positive");
    return e;
}

// Tree file (magic "X131TRE1"): u32 N (nodes), u32 G (groups); i32 left[N]; i32 right[N]; i32 group[N]; u8 removable[G].
struct Tree {
    std::vector<std::int32_t> left, right, group;
    std::vector<std::uint8_t> removable;
};

Tree ReadTree(const std::string& path) {
    const auto bytes = ReadBytes(path);
    Cursor c(bytes);
    c.Magic("X131TRE1");
    std::vector<std::uint32_t> hdr;
    c.Take(2, hdr);
    Tree t;
    c.Take(hdr[0], t.left);
    c.Take(hdr[0], t.right);
    c.Take(hdr[0], t.group);
    c.Take(hdr[1], t.removable);
    return t;
}

// Azimuth bin of a displacement, the Python core's azimuth_bin.
int AzimuthBin(const double* d) {
    const double az = std::atan2(d[2], d[0]);
    int b = static_cast<int>(std::floor((az + kPi) / (2.0 * kPi) * kBins)) % kBins;
    return b < 0 ? b + kBins : b;
}

// The anchor of a pose: the shell nearest in log distance, then the direction cell nearest in angle (first on ties).
int Locate(const Envelope& e, const double* p) {
    const double v0 = p[0] - e.centre[0], v1 = p[1] - e.centre[1], v2 = p[2] - e.centre[2];
    const double d = std::sqrt(v0 * v0 + v1 * v1 + v2 * v2);
    if (!(d > 0.0)) return -1;
    const std::size_t shells = e.shells.size();
    std::size_t shell = 0;
    double best = std::numeric_limits<double>::infinity();
    const double ld = std::log(d / e.r0);
    for (std::size_t s = 0; s < shells; ++s) {
        const double diff = std::fabs(std::log(e.shells[s]) - ld);
        if (diff < best) {
            best = diff;
            shell = s;
        }
    }
    int cell = 0;
    double bestDot = -std::numeric_limits<double>::infinity();
    for (int k = 0; k < kDirs; ++k) {
        const double dot = (v0 * e.dirs[k * 3] + v1 * e.dirs[k * 3 + 1] + v2 * e.dirs[k * 3 + 2]) / d;
        if (dot > bestDot) {
            bestDot = dot;
            cell = k;
        }
    }
    return static_cast<int>(shell) * kDirs + cell;
}

// The envelope test of one pose against its anchor (the Python core's decide + serves, inclusive bounds).
bool Serves(const Envelope& e, int a, const double* p, const double* v) {
    const double* ap = &e.apos[static_cast<std::size_t>(a) * 3];
    const double* av = &e.aview[static_cast<std::size_t>(a) * 3];
    const double disp[3] = {p[0] - ap[0], p[1] - ap[1], p[2] - ap[2]};
    const double dist = std::sqrt(disp[0] * disp[0] + disp[1] * disp[1] + disp[2] * disp[2]) / e.r0;
    const double nv = std::sqrt(v[0] * v[0] + v[1] * v[1] + v[2] * v[2]);
    const double na = std::sqrt(av[0] * av[0] + av[1] * av[1] + av[2] * av[2]);
    double c = (v[0] * av[0] + v[1] * av[1] + v[2] * av[2]) / std::max(nv * na, 1e-12);
    c = std::min(1.0, std::max(-1.0, c));
    const double angle = std::acos(c) * 180.0 / kPi;
    const int bin = AzimuthBin(disp);
    const std::size_t idx = static_cast<std::size_t>(a) * kBins + static_cast<std::size_t>(bin);
    return e.cal[idx] != 0 && dist <= e.r[idx] && angle <= e.beta[idx];
}

enum class Decode { Argmax, Threshold, Tree };

struct Decoder {
    Decode kind = Decode::Argmax;
    float tau = 0.0f;
    int rows = 1;
    int outDim = 0;
    int width = 1;
    const Tree* tree = nullptr;
};

// Writes the answer bytes of one frame (width bytes) from the network outputs (rows * outDim floats).
void DecodeInto(const Decoder& d, const float* out, std::uint8_t* answer, std::vector<std::uint8_t>& kept) {
    if (d.kind == Decode::Argmax) {
        int best = 0;
        for (int i = 1; i < d.outDim; ++i)
            if (out[i] > out[best]) best = i;
        answer[0] = static_cast<std::uint8_t>(best);
        return;
    }
    if (d.kind == Decode::Threshold) {
        for (int i = 0; i < d.width; ++i) answer[i] = out[i] >= d.tau ? 1 : 0;
        return;
    }
    // Tree: a node with output < tau drops its subtree; a leaf with output >= tau keeps its group; groups that are removable
    // are not kept.
    const Tree& t = *d.tree;
    std::fill(kept.begin(), kept.end(), std::uint8_t{0});
    std::vector<std::int32_t> stack;
    stack.push_back(0);
    while (!stack.empty()) {
        const std::int32_t n = stack.back();
        stack.pop_back();
        if (out[n] < d.tau) continue;
        if (t.left[n] < 0) {
            kept[static_cast<std::size_t>(t.group[n])] = 1;
        } else {
            stack.push_back(t.left[n]);
            stack.push_back(t.right[n]);
        }
    }
    for (int g = 0; g < d.width; ++g) answer[g] = (kept[g] && !t.removable[g]) ? 1 : 0;
}

struct Arm {
    std::string name;
    std::string kind;          // every | anchors | nearest | fixed
    int fixedK = 0;
    std::optional<Envelope> env;
};

struct Series {
    std::vector<std::vector<double>> check, infer;    // per frame, one value per recorded repeat
    std::vector<int> anchor, hit, recompute;           // per frame, from the first recorded repeat
    std::vector<std::uint64_t> hash;
};

double Median(std::vector<double> v) {
    if (v.empty()) return 0.0;
    std::sort(v.begin(), v.end());
    const std::size_t m = v.size() / 2;
    return v.size() % 2 ? v[m] : 0.5 * (v[m - 1] + v[m]);
}

std::map<std::string, std::string> ParseArgs(int argc, char** argv, std::vector<std::string>& arms) {
    std::map<std::string, std::string> kv;
    for (int i = 1; i < argc; ++i) {
        const std::string a = argv[i];
        if (a == "--self-check") {
            kv["self-check"] = "1";
            continue;
        }
        if (a.rfind("--", 0) != 0 || i + 1 >= argc) throw std::runtime_error("bad argument " + a);
        if (a == "--arm") arms.push_back(argv[++i]);
        else kv[a.substr(2)] = argv[++i];
    }
    return kv;
}

int SelfCheck() {
    // Engine rule: n = 40, alpha 0.03 -> k = 40, the smallest radius; n = 20 -> k = 21 > n, not ok.
    std::vector<float> radii(40);
    for (int i = 0; i < 40; ++i) radii[static_cast<std::size_t>(i)] = static_cast<float>(i + 1);
    const nosp::neural::ConformalResult a = nosp::neural::ConformalLowerBound(std::span<const float>(radii), 0.03);
    const nosp::neural::ConformalResult b =
        nosp::neural::ConformalLowerBound(std::span<const float>(radii.data(), 20), 0.03);
    const std::uint64_t fnvA = Fnv1a(reinterpret_cast<const std::uint8_t*>("a"), 1);
    const bool ok = a.ok && a.k == 40 && std::fabs(a.bound - 1.0f) < 1e-6f && !b.ok && fnvA == 0xaf63dc4c8601ec8cULL;
    std::printf("self-check conformal n40 k=%zu bound=%g ok=%d; n20 ok=%d; fnv(a)=%016llx -> %s\n", a.k,
                static_cast<double>(a.bound), a.ok ? 1 : 0, b.ok ? 1 : 0, static_cast<unsigned long long>(fnvA),
                ok ? "OK" : "FAILED");
    return ok ? 0 : 1;
}

}  // namespace

int main(int argc, char** argv) {
    try {
        std::vector<std::string> armSpecs;
        const auto args = ParseArgs(argc, argv, armSpecs);
        if (args.count("self-check")) return SelfCheck();
        auto need = [&](const char* k) -> std::string {
            const auto it = args.find(k);
            if (it == args.end()) throw std::runtime_error(std::string("missing --") + k);
            return it->second;
        };
        const std::string onnxPath = need("onnx");
        const int rows = std::stoi(need("rows"));
        const int inDim = std::stoi(need("in-dim"));
        const int outDim = std::stoi(need("out-dim"));
        const int pathFrames = std::stoi(need("path-frames"));
        const int warmup = std::stoi(need("warmup"));
        const int repeats = std::stoi(need("repeats"));
        const int inner = std::stoi(need("inner"));
        const std::uint32_t orderSeed = static_cast<std::uint32_t>(std::stoul(need("order-seed")));
        const std::string outPrefix = need("out");
        const std::string decodeArg = need("decode");

        // Features and poses.
        const auto featBytes = ReadBytes(need("features"));
        std::vector<float> feats;
        Cursor fc(featBytes);
        fc.Take(featBytes.size() / sizeof(float), feats);
        const auto poseBytes = ReadBytes(need("poses"));
        std::vector<double> poses;
        Cursor pc(poseBytes);
        pc.Take(poseBytes.size() / sizeof(double), poses);
        const int frames = static_cast<int>(poses.size() / 6);
        if (frames <= 0 || static_cast<int>(feats.size()) != frames * rows * inDim)
            throw std::runtime_error("features and poses disagree on the frame count");

        // Decoder.
        std::optional<Tree> tree;
        Decoder dec;
        dec.rows = rows;
        dec.outDim = outDim;
        if (decodeArg == "argmax") {
            if (rows != 1) throw std::runtime_error("argmax needs one row per pose");
            dec.kind = Decode::Argmax;
            dec.width = 1;
        } else if (decodeArg.rfind("threshold:", 0) == 0) {
            dec.kind = Decode::Threshold;
            dec.tau = std::stof(decodeArg.substr(10));
            dec.width = rows * outDim;
        } else if (decodeArg.rfind("tree:", 0) == 0) {
            if (rows != 1) throw std::runtime_error("tree needs one row per pose");
            dec.kind = Decode::Tree;
            dec.tau = std::stof(decodeArg.substr(5));
            tree = ReadTree(need("tree"));
            dec.tree = &*tree;
            dec.width = static_cast<int>(tree->removable.size());
        } else {
            throw std::runtime_error("unknown decode " + decodeArg);
        }

        // Arms.
        std::vector<Arm> arms;
        for (const std::string& spec : armSpecs) {
            const auto eq = spec.find('=');
            if (eq == std::string::npos) throw std::runtime_error("arm needs name=kind: " + spec);
            Arm arm;
            arm.name = spec.substr(0, eq);
            const std::string rest = spec.substr(eq + 1);
            const auto colon = rest.find(':');
            arm.kind = rest.substr(0, colon);
            const std::string param = colon == std::string::npos ? "" : rest.substr(colon + 1);
            if (arm.kind == "every") {
            } else if (arm.kind == "anchors" || arm.kind == "nearest") {
                arm.env = ReadEnvelope(param);
            } else if (arm.kind == "fixed") {
                arm.fixedK = std::stoi(param);
                if (arm.fixedK <= 0) throw std::runtime_error("fixed needs K >= 1");
            } else {
                throw std::runtime_error("unknown arm kind " + arm.kind);
            }
            arms.push_back(std::move(arm));
        }
        if (arms.empty()) throw std::runtime_error("no arms");

        // Session: one thread, one session.
        Ort::Env env(ORT_LOGGING_LEVEL_WARNING, "x131");
        Ort::SessionOptions so;
        so.SetIntraOpNumThreads(1);
        so.SetInterOpNumThreads(1);
        so.SetGraphOptimizationLevel(GraphOptimizationLevel::ORT_ENABLE_ALL);
        Ort::Session session(env, std::wstring(onnxPath.begin(), onnxPath.end()).c_str(), so);
        Ort::AllocatorWithDefaultOptions alloc;
        const auto inName = session.GetInputNameAllocated(0, alloc);
        const auto outName = session.GetOutputNameAllocated(0, alloc);
        const char* inNames[] = {inName.get()};
        const char* outNames[] = {outName.get()};
        Ort::MemoryInfo mem = Ort::MemoryInfo::CreateCpu(OrtArenaAllocator, OrtMemTypeDefault);

        // Preallocated buffers: the input tensor, the bound output tensor, the answer and the kept mask.
        std::vector<float> inBuf(static_cast<std::size_t>(rows) * inDim, 0.0f);
        std::vector<float> outBuf(static_cast<std::size_t>(rows) * outDim, 0.0f);
        std::vector<std::uint8_t> answer(static_cast<std::size_t>(dec.width), 0);
        std::vector<std::uint8_t> kept(static_cast<std::size_t>(dec.width), 0);
        const std::array<std::int64_t, 2> inShape{rows, inDim};
        const std::array<std::int64_t, 2> outShape{rows, outDim};
        // The tensors wrap the preallocated buffers once; the loop only refills inBuf and reads outBuf.
        Ort::Value inTensor = Ort::Value::CreateTensor<float>(mem, inBuf.data(), inBuf.size(), inShape.data(), inShape.size());
        Ort::Value outTensor =
            Ort::Value::CreateTensor<float>(mem, outBuf.data(), outBuf.size(), outShape.data(), outShape.size());

        const std::size_t nArms = arms.size();
        std::vector<Series> series(nArms);
        for (auto& s : series) {
            s.check.assign(static_cast<std::size_t>(frames), {});
            s.infer.assign(static_cast<std::size_t>(frames), {});
            s.anchor.assign(static_cast<std::size_t>(frames), -1);
            s.hit.assign(static_cast<std::size_t>(frames), 0);
            s.recompute.assign(static_cast<std::size_t>(frames), 0);
            s.hash.assign(static_cast<std::size_t>(frames), 0);
        }
        volatile int sink = 0;
        using Clock = std::chrono::steady_clock;

        const int totalRounds = warmup + repeats;
        for (int round = 0; round < totalRounds; ++round) {
            const bool record = round >= warmup;
            // Seeded arm order for this round; frames run in order, arms interleaved in that order.
            std::vector<std::size_t> order(nArms);
            for (std::size_t i = 0; i < nArms; ++i) order[i] = i;
            std::mt19937 rng(orderSeed + static_cast<std::uint32_t>(round));
            std::shuffle(order.begin(), order.end(), rng);
            std::vector<std::uint64_t> fixedLast(nArms, 0);

            for (int f = 0; f < frames; ++f) {
                const double* p = &poses[static_cast<std::size_t>(f) * 6];
                const float* frow = &feats[static_cast<std::size_t>(f) * rows * inDim];
                for (const std::size_t ai : order) {
                    const Arm& arm = arms[ai];
                    Series& s = series[ai];
                    const std::size_t fi = static_cast<std::size_t>(f);
                    int anchor = -1;
                    int hit = 0;
                    int recompute = 1;
                    double checkNs = 0.0;
                    if (arm.kind == "anchors" || arm.kind == "nearest") {
                        const Envelope& e = *arm.env;
                        auto t0 = Clock::now();
                        for (int k = 0; k < inner; ++k) {
                            const int a = Locate(e, p);
                            anchor = a;
                            const bool h = arm.kind == "nearest" ? a >= 0 : (a >= 0 && Serves(e, a, p, p + 3));
                            sink = sink + (h ? 1 : 0);
                        }
                        checkNs = std::chrono::duration<double, std::nano>(Clock::now() - t0).count() / inner;
                        // nearest serves the located anchor without the envelope test; no anchor means no answer to serve.
                        if (anchor >= 0)
                            hit = (arm.kind == "nearest" || Serves(e, anchor, p, p + 3)) ? 1 : 0;
                        recompute = hit ? 0 : 1;
                    } else if (arm.kind == "fixed") {
                        recompute = (f % arm.fixedK == 0) ? 1 : 0;
                    }

                    std::uint64_t served = 0;
                    double inferNs = 0.0;
                    if (recompute) {
                        std::copy(frow, frow + static_cast<std::size_t>(rows) * inDim, inBuf.begin());
                        auto t1 = Clock::now();
                        session.Run(Ort::RunOptions{nullptr}, inNames, &inTensor, 1, outNames, &outTensor, 1);
                        DecodeInto(dec, outBuf.data(), answer.data(), kept);
                        inferNs = std::chrono::duration<double, std::nano>(Clock::now() - t1).count();
                        served = Fnv1a(answer.data(), answer.size());
                        if (arm.kind == "fixed") fixedLast[ai] = served;
                    } else if (arm.kind == "anchors" || arm.kind == "nearest") {
                        served = arm.env->hash[static_cast<std::size_t>(anchor)];
                    } else {
                        served = fixedLast[ai];
                    }

                    if (record) {
                        s.check[fi].push_back(checkNs);
                        s.infer[fi].push_back(inferNs);
                        if (round == warmup) {
                            s.anchor[fi] = anchor;
                            s.hit[fi] = hit;
                            s.recompute[fi] = recompute;
                            s.hash[fi] = served;
                        }
                    }
                }
            }
        }

        // Outputs.
        {
            std::ofstream fr(outPrefix + "_frames.csv");
            if (!fr) throw std::runtime_error("cannot write " + outPrefix + "_frames.csv");
            fr << "# tool=nosp_x131_onion_anchor rows=" << rows << " in_dim=" << inDim << " out_dim=" << outDim
               << " decode=" << decodeArg << " frames=" << frames << " path_frames=" << pathFrames << " warmup=" << warmup
               << " repeats=" << repeats << " inner=" << inner << " order_seed=" << orderSeed << " threads=1\n";
            fr << "path,frame,arm,recompute,anchor,hit,check_ns,infer_ns,out_hash\n";
            for (std::size_t ai = 0; ai < nArms; ++ai) {
                for (int f = 0; f < frames; ++f) {
                    const std::size_t fi = static_cast<std::size_t>(f);
                    const Series& s = series[ai];
                    char hex[17];
                    std::snprintf(hex, sizeof(hex), "%016llx", static_cast<unsigned long long>(s.hash[fi]));
                    fr << f / pathFrames << ',' << f % pathFrames << ',' << arms[ai].name << ',' << s.recompute[fi] << ','
                       << s.anchor[fi] << ',' << s.hit[fi] << ',' << Median(s.check[fi]) << ',' << Median(s.infer[fi]) << ','
                       << hex << '\n';
                }
            }
        }
        {
            std::ofstream ph(outPrefix + "_phases.csv");
            if (!ph) throw std::runtime_error("cannot write " + outPrefix + "_phases.csv");
            ph << "arm,frames,recomputed,check_ns_sum,infer_ns_sum\n";
            for (std::size_t ai = 0; ai < nArms; ++ai) {
                double check = 0.0, infer = 0.0;
                int recomputed = 0;
                for (int f = 0; f < frames; ++f) {
                    const std::size_t fi = static_cast<std::size_t>(f);
                    check += Median(series[ai].check[fi]);
                    infer += Median(series[ai].infer[fi]);
                    recomputed += series[ai].recompute[fi];
                }
                ph << arms[ai].name << ',' << frames << ',' << recomputed << ',' << check << ',' << infer << '\n';
            }
        }
        std::printf("x131 replay: %d frames, %zu arms, %d warmup + %d repeats, done\n", frames, nArms, warmup, repeats);
        return 0;
    } catch (const std::exception& e) {
        std::fprintf(stderr, "x131: %s\n", e.what());
        return 1;
    }
}
