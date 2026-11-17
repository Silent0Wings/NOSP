// Idea 132 (bucket answer table): the CPU decision-timing tool. It times, per frame, the bucket table lookup against the
// every-frame ONNX network (onnxruntime, CPU, batch 1). Plan: .ignore/implementation/plan_bucket_answer_table.md; flags and
// file contracts: playground/132_bucket_answer_table/README.md (section "Idea" and the "timed tool" note).
//
// STATUS: UNBUILT. Written in the code-only round (no compile, no run, no test); the masktable arm, the prob decode and the
// mask/CI timing inputs were added in the 2026-11-16 round (also unbuilt). The main session must verify when building:
//   - it compiles as C++17 with MSVC /W4 (the onnxruntime API used is ORT_API_VERSION 30 in external/onnxruntime/include:
//     Ort::Env, Ort::Session, Ort::SessionOptions, Ort::MemoryInfo::CreateCpu, Ort::Value::CreateTensor<float>,
//     Session::GetInputNameAllocated, Session::Run; the same calls as playground/126_free_view_predictive_masks/cpp/src/x126_net.cpp);
//   - --self-check prints "self-check OK";
//   - a real run writes <prefix>_frames.csv, <prefix>_summary.csv, <prefix>_phases.csv.
//
// CONTRACT (flags as the README gives them):
//   --onnx <file>  --input <file>  [--output <file>]  --rows N  --in-dim D  --out-dim O  [--features <file>]
//   --poses <file>  [--decode argmax|threshold:<tau>|prob:<tau>]
//   --arm name=every|name=every_b|name=table:<keys file>|name=masktable:<keys file>  (repeatable)
//   [--mask-rows <file> --mask-width G]  (required by a masktable arm: one row of G bytes per table entry)
//   [--warmup N=5] [--repeats N=20] [--inner N=64] [--order-seed S=1] --out <prefix>      or      --self-check
//   Exit codes: 0 success, 1 error (file, ONNX or self-check failure), 2 usage.
//   Added 2026-11-16 (unbuilt): the masktable arm (mask units of ideas 100 and 106) and the prob:<tau> decode (keep count of
//   outputs >= tau, for networks whose outputs are already probabilities). Both are timing-only; see the notes below.
//
// Files:
//   --input     float32 binary, rows x in_dim, row-major: the every-frame network's features.
//   --poses     float64 binary, rows x 4: dx, dy, dz (view direction, need not be unit) and shell (0..5 as a double).
//   --features  float32 binary, rows x in_dim. Checked for size only. The table key comes from --poses (as the README
//               says), so the lookup does not read these features.
//   --output    optional float32 dump of the every-frame network's raw output (rows x out_dim), for checking.
//   keys file   int32 K, then int32 in_key_count, then K int32 entries (answer column, or -1 for none). in_key_count must be
//               288 (6 faces x 4 x 4 cells x 3 bands) and K must be in_key_count + 1: the last entry is the constant
//               fallback, used when an entry is -1. (The header's "count K" is read as the entry count, in_key_count as the
//               key-space size; this is an interpretation, see the report of the code-only round.)
//
// CELL FORMULA (copied from playground/65_structure_bucket_table/scripts/table_core.py, function cell_index, lines 17-27,
// with per_side = 4 and FACES = 6; the cell x band key is idea 73's keying):
//   axis = argmax |d| (first maximum wins, as numpy);  negative = d[axis] < 0;
//   u_axis = (axis + 1) % 3,  v_axis = (axis + 2) % 3;  dominant = |d[axis]|;
//   u = clip(floor((d[u_axis] / dominant + 1) * 0.5 * per_side), 0, per_side - 1), v likewise with v_axis;
//   cell = (axis * 2 + negative) * per_side^2 + u * per_side + v.
//   key  = cell * 3 + band,  band = 0 if shell == 0, 1 if shell == 1, else 2.
//   Assumption: a zero direction (dominant == 0) maps to u = v = 0. numpy gives NaN there, which clips to 0 in practice.
//
// TIMING. One timed query runs `inner` frames (frame index (start + j) % rows) and divides its steady_clock time by inner.
// A round is one sweep over all rows in ceil(rows / inner) queries, with start = (q * inner) % rows; the round's per-frame ns
// is the mean over its queries. Per round the arms run in a shuffled order (split_arm_order, the only randomness, seeded by
// --order-seed). The timed path of an every arm is: input tensor, Run, output tensor, decode. The timed path of a table arm
// is: pose -> key, lookup. Phase clocks are NOT read in the timed loop; the phases CSV comes from a separate untimed pass
// over all rows per arm (ns_total is the sum over that pass).
// --warmup N is N untimed sweeps per arm. --decode threshold:<tau> keeps column i when sigmoid(out[i]) >= tau; the decode
// result is the count of kept columns, which only feeds the timing sink (no mask file is written by this tool).
// The table arm's answer is a column index, so it has no decode phase.
//
// MASK ARMS (masktable:<keys>). The keys file has the same layout as a column table, but its entries are ROW numbers of a
// mask table: --mask-rows is a uint8 file of K rows x G bytes (K = the keys file's K, the constant row last; G = --mask-width),
// row r = the keep (1) / remove (0) row of bucket r. The frame's decision is the row number: the key lookup, then one read of
// the row's first byte as a residency touch (the renderer would read the row itself; that read is not timed here, the same
// way the column arm does not time the consumer of its column index). A mask arm has no decode phase.

#include <onnxruntime_cxx_api.h>

#include <algorithm>
#include <array>
#include <chrono>
#include <cmath>
#include <cstdint>
#include <cstdio>
#include <filesystem>
#include <fstream>
#include <memory>
#include <numeric>
#include <random>
#include <stdexcept>
#include <string>
#include <system_error>
#include <vector>

namespace {

constexpr int kPerSide = 4;
constexpr int kFaces = 6;
constexpr int kBands = 3;
constexpr int kKeyCount = kFaces * kPerSide * kPerSide * kBands; // 288
constexpr int kDefaultWarmup = 5;
constexpr int kDefaultRepeats = 20;
constexpr int kDefaultInner = 64;

using Clock = std::chrono::steady_clock;

// Written after each query so the optimiser cannot drop the timed work.
volatile std::uint64_t g_sink = 0;

struct UsageError : std::runtime_error {
    using std::runtime_error::runtime_error;
};

std::uint64_t NowNs() {
    return static_cast<std::uint64_t>(
        std::chrono::duration_cast<std::chrono::nanoseconds>(Clock::now().time_since_epoch()).count());
}

// ---------------------------------------------------------------------------------------------------------------------
// Bucket key of a pose (the cell formula of table_core.py cell_index, see the header comment).
// ---------------------------------------------------------------------------------------------------------------------

int CellOfDirection(double dx, double dy, double dz) {
    const double d[3] = { dx, dy, dz };
    int axis = 0;
    for (int i = 1; i < 3; ++i) {
        if (std::fabs(d[i]) > std::fabs(d[axis])) axis = i; // strict: the first maximum wins, as numpy argmax
    }
    const int negative = d[axis] < 0.0 ? 1 : 0;
    const int u_axis = (axis + 1) % 3;
    const int v_axis = (axis + 2) % 3;
    const double dominant = std::fabs(d[axis]);
    const auto patch = [&](int a) -> int {
        if (dominant == 0.0) return 0;
        const double x = std::floor((d[a] / dominant + 1.0) * 0.5 * kPerSide);
        if (!(x >= 0.0)) return 0;
        if (x > static_cast<double>(kPerSide - 1)) return kPerSide - 1;
        return static_cast<int>(x);
    };
    const int u = patch(u_axis);
    const int v = patch(v_axis);
    return (axis * 2 + negative) * kPerSide * kPerSide + u * kPerSide + v;
}

int KeyOfPose(const std::array<double, 4>& pose) {
    const int cell = CellOfDirection(pose[0], pose[1], pose[2]);
    const double shell = pose[3];
    const int band = shell == 0.0 ? 0 : (shell == 1.0 ? 1 : 2);
    return cell * kBands + band;
}

// ---------------------------------------------------------------------------------------------------------------------
// Decode and table.
// ---------------------------------------------------------------------------------------------------------------------

int DecodeArgmax(const float* out, int dim) {
    int best = 0;
    for (int i = 1; i < dim; ++i) {
        if (out[i] > out[best]) best = i;
    }
    return best;
}

// Count of columns whose sigmoid is >= tau.
int DecodeThreshold(const float* out, int dim, double tau) {
    int kept = 0;
    for (int i = 0; i < dim; ++i) {
        const double s = 1.0 / (1.0 + std::exp(-static_cast<double>(out[i])));
        if (s >= tau) ++kept;
    }
    return kept;
}

// Count of outputs that are already probabilities and are >= tau (no sigmoid). Timing sink only, as DecodeThreshold.
int DecodeProb(const float* out, int dim, double tau) {
    int kept = 0;
    for (int i = 0; i < dim; ++i) {
        if (static_cast<double>(out[i]) >= tau) ++kept;
    }
    return kept;
}

struct KeyTable {
    int in_key_count = 0;
    std::vector<std::int32_t> entries; // size in_key_count + 1; the last entry is the constant fallback
};

int LookupKey(const KeyTable& t, int key) {
    const std::int32_t e = t.entries[static_cast<std::size_t>(key)];
    return e < 0 ? static_cast<int>(t.entries.back()) : static_cast<int>(e);
}

template <class T>
std::vector<T> ReadBinary(const std::string& path, std::size_t count, const char* what) {
    std::error_code ec;
    const std::uintmax_t size = std::filesystem::file_size(path, ec);
    if (ec) throw std::runtime_error(std::string("cannot read ") + what + " file " + path);
    const std::uintmax_t want = static_cast<std::uintmax_t>(count) * sizeof(T);
    if (size != want) {
        throw std::runtime_error(std::string(what) + " " + path + ": expected " + std::to_string(want) +
                                 " bytes, file has " + std::to_string(size));
    }
    std::vector<T> v(count);
    std::ifstream f(path, std::ios::binary);
    if (!f) throw std::runtime_error(std::string("cannot open ") + what + " " + path);
    if (count > 0) {
        f.read(reinterpret_cast<char*>(v.data()), static_cast<std::streamsize>(want));
        if (!f) throw std::runtime_error(std::string("short read of ") + what + " " + path);
    }
    return v;
}

KeyTable ReadKeyTable(const std::string& path, int out_dim) { // out_dim < 0: no upper bound (mask tables check their rows)
    std::ifstream f(path, std::ios::binary);
    if (!f) throw std::runtime_error("cannot open keys file " + path);
    std::int32_t k = 0;
    std::int32_t n = 0;
    f.read(reinterpret_cast<char*>(&k), sizeof(k));
    f.read(reinterpret_cast<char*>(&n), sizeof(n));
    if (!f) throw std::runtime_error("keys file " + path + " is shorter than its header");
    if (n != kKeyCount) {
        throw std::runtime_error("keys file " + path + ": in_key_count must be " + std::to_string(kKeyCount) +
                                 " (6 faces x 4 x 4 cells x 3 bands), got " + std::to_string(n));
    }
    if (k != n + 1) {
        throw std::runtime_error("keys file " + path + ": K must be in_key_count + 1 (constant fallback last), got " +
                                 std::to_string(k));
    }
    KeyTable t;
    t.in_key_count = n;
    t.entries.resize(static_cast<std::size_t>(k));
    f.read(reinterpret_cast<char*>(t.entries.data()), static_cast<std::streamsize>(t.entries.size() * sizeof(std::int32_t)));
    if (!f) throw std::runtime_error("keys file " + path + " is truncated");
    f.peek();
    if (!f.eof()) throw std::runtime_error("keys file " + path + " has trailing bytes");
    for (const std::int32_t e : t.entries) {
        if (e < -1 || (out_dim >= 0 && e >= out_dim)) {
            throw std::runtime_error("keys file " + path + ": entry " + std::to_string(e) + " is outside -1.." +
                                     std::to_string(out_dim - 1));
        }
    }
    if (t.entries.back() < 0) throw std::runtime_error("keys file " + path + ": the constant fallback (last entry) is -1");
    return t;
}

// ---------------------------------------------------------------------------------------------------------------------
// Options.
// ---------------------------------------------------------------------------------------------------------------------

struct ArmSpec {
    std::string name;
    bool is_table = false;
    bool is_mask = false;
    std::string keys_path;
};

struct Options {
    bool help = false;
    bool self_check = false;
    std::string onnx;
    std::string input;
    std::string output;
    std::string features;
    std::string poses;
    std::string out_prefix;
    std::string decode = "argmax";
    std::string mask_rows;
    std::vector<std::string> arm_args;
    long long rows = -1;
    long long in_dim = -1;
    long long out_dim = -1;
    long long mask_width = -1;
    int warmup = kDefaultWarmup;
    int repeats = kDefaultRepeats;
    int inner = kDefaultInner;
    unsigned long long order_seed = 1;
};

void PrintUsage(std::FILE* to) {
    std::fprintf(to,
                 "usage: nosp_x132_bucket_lookup.exe --onnx <file> --input <file> [--output <file>] --rows N --in-dim D\n"
                 "         --out-dim O [--features <file>] --poses <file> [--decode argmax|threshold:<tau>|prob:<tau>]\n"
                 "         --arm name=every|name=every_b|name=table:<keys file>|name=masktable:<keys file> [--arm ...]\n"
                 "         [--mask-rows <file> --mask-width G] [--warmup N] [--repeats N]\n"
                 "         [--inner N] [--order-seed S] --out <prefix>\n"
                 "       nosp_x132_bucket_lookup.exe --self-check\n");
}

Options ParseArgs(int argc, char** argv) {
    Options o;
    const auto next = [&](int& i, const char* flag) -> std::string {
        if (i + 1 >= argc) throw UsageError(std::string("missing value after ") + flag);
        return argv[++i];
    };
    const auto to_ll = [](const std::string& s, const char* flag) -> long long {
        try {
            std::size_t used = 0;
            const long long v = std::stoll(s, &used);
            if (used != s.size()) throw std::invalid_argument("trailing");
            return v;
        } catch (const std::exception&) {
            throw UsageError(std::string("bad integer for ") + flag + ": " + s);
        }
    };
    for (int i = 1; i < argc; ++i) {
        const std::string a = argv[i];
        if (a == "--help" || a == "-h") {
            o.help = true;
        } else if (a == "--self-check") {
            o.self_check = true;
        } else if (a == "--onnx") {
            o.onnx = next(i, "--onnx");
        } else if (a == "--input") {
            o.input = next(i, "--input");
        } else if (a == "--output") {
            o.output = next(i, "--output");
        } else if (a == "--features") {
            o.features = next(i, "--features");
        } else if (a == "--poses") {
            o.poses = next(i, "--poses");
        } else if (a == "--decode") {
            o.decode = next(i, "--decode");
        } else if (a == "--arm") {
            o.arm_args.push_back(next(i, "--arm"));
        } else if (a == "--rows") {
            o.rows = to_ll(next(i, "--rows"), "--rows");
        } else if (a == "--in-dim") {
            o.in_dim = to_ll(next(i, "--in-dim"), "--in-dim");
        } else if (a == "--out-dim") {
            o.out_dim = to_ll(next(i, "--out-dim"), "--out-dim");
        } else if (a == "--mask-rows") {
            o.mask_rows = next(i, "--mask-rows");
        } else if (a == "--mask-width") {
            o.mask_width = to_ll(next(i, "--mask-width"), "--mask-width");
        } else if (a == "--warmup") {
            o.warmup = static_cast<int>(to_ll(next(i, "--warmup"), "--warmup"));
        } else if (a == "--repeats") {
            o.repeats = static_cast<int>(to_ll(next(i, "--repeats"), "--repeats"));
        } else if (a == "--inner") {
            o.inner = static_cast<int>(to_ll(next(i, "--inner"), "--inner"));
        } else if (a == "--order-seed") {
            o.order_seed = static_cast<unsigned long long>(to_ll(next(i, "--order-seed"), "--order-seed"));
        } else if (a == "--out") {
            o.out_prefix = next(i, "--out");
        } else {
            throw UsageError("unknown argument " + a);
        }
    }
    return o;
}

ArmSpec ParseArm(const std::string& s) {
    const std::size_t eq = s.find('=');
    if (eq == std::string::npos || eq == 0) throw UsageError("bad --arm " + s + " (want name=every|name=table:<keys>)");
    ArmSpec spec;
    spec.name = s.substr(0, eq);
    const std::string rhs = s.substr(eq + 1);
    if (rhs == "every" || rhs == "every_b") {
        spec.is_table = false;
    } else if (rhs.rfind("table:", 0) == 0 && rhs.size() > 6) {
        spec.is_table = true;
        spec.keys_path = rhs.substr(6);
    } else if (rhs.rfind("masktable:", 0) == 0 && rhs.size() > 10) {
        spec.is_table = true;
        spec.is_mask = true;
        spec.keys_path = rhs.substr(10);
    } else {
        throw UsageError("bad --arm " + s + " (want name=every|name=every_b|name=table:<keys>|name=masktable:<keys>)");
    }
    return spec;
}

// ---------------------------------------------------------------------------------------------------------------------
// Arms, data and the per-frame step.
// ---------------------------------------------------------------------------------------------------------------------

enum class Decode { kArgmax, kThreshold, kProb };

struct Data {
    int rows = 0;
    int in_dim = 0;
    int out_dim = 0;
    Decode decode = Decode::kArgmax;
    double tau = 0.5;
    int mask_width = 0;                  // masktable arms: bytes per row
    std::vector<std::uint8_t> masks;     // masktable arms: K rows x mask_width bytes
    std::vector<float> input;                 // rows x in_dim
    std::vector<std::array<double, 4>> poses; // rows x (dx, dy, dz, shell)
};

struct Arm {
    std::string name;
    bool is_table = false;
    bool is_mask = false;                  // masktable arms: the lookup returns a row number
    std::unique_ptr<Ort::Session> session; // every arms only
    std::string input_name;
    std::string output_name;
    std::vector<float> out;                // every arms only: out_dim floats, the last network output
    KeyTable table;                        // table arms only
};

struct Phases {
    std::uint64_t key = 0;
    std::uint64_t lookup = 0;
    std::uint64_t infer = 0;
    std::uint64_t decode = 0;
};

struct QueryRow {
    int round = 0;
    std::size_t arm_index = 0;
    int frame = 0;
    double ns = 0.0;
};

void OpenSession(Arm& a, Ort::Env& env, const std::string& onnx, int out_dim) {
    Ort::SessionOptions options;
    options.SetIntraOpNumThreads(1);
    options.SetInterOpNumThreads(1);
    a.session = std::make_unique<Ort::Session>(env, std::filesystem::path(onnx).c_str(), options);
    if (a.session->GetInputCount() != 1 || a.session->GetOutputCount() != 1) {
        throw std::runtime_error("model " + onnx + " must have one input and one output");
    }
    Ort::AllocatorWithDefaultOptions allocator;
    a.input_name = a.session->GetInputNameAllocated(0, allocator).get();
    a.output_name = a.session->GetOutputNameAllocated(0, allocator).get();
    a.out.assign(static_cast<std::size_t>(out_dim), 0.0f);
}

// One frame of an arm. For an every arm: input tensor, Run, output tensor, decode. For a table arm: key, lookup.
// P = true reads the clock between phases into ph; P = false reads no clock.
template <bool P>
std::uint64_t Step(Arm& a, Ort::MemoryInfo& mem, Data& d, int frame, Phases& ph) {
    if (a.is_table) {
        std::uint64_t t0 = 0;
        if constexpr (P) t0 = NowNs();
        const int key = KeyOfPose(d.poses[static_cast<std::size_t>(frame)]);
        if constexpr (P) {
            const std::uint64_t t1 = NowNs();
            ph.key += t1 - t0;
            t0 = t1;
        }
        const int col = LookupKey(a.table, key);
        if (a.is_mask) {
            // The row number is the answer; touching the row's first byte checks that the row is resident (see the header).
            const std::uint8_t touched = d.masks[static_cast<std::size_t>(col) * static_cast<std::size_t>(d.mask_width)];
            if constexpr (P) ph.lookup += NowNs() - t0;
            return static_cast<std::uint64_t>(col) + touched;
        }
        if constexpr (P) ph.lookup += NowNs() - t0;
        return static_cast<std::uint64_t>(col);
    }

    std::uint64_t t0 = 0;
    if constexpr (P) t0 = NowNs();
    const std::array<std::int64_t, 2> in_shape{ 1, static_cast<std::int64_t>(d.in_dim) };
    const std::array<std::int64_t, 2> out_shape{ 1, static_cast<std::int64_t>(d.out_dim) };
    float* in_ptr = d.input.data() + static_cast<std::size_t>(frame) * static_cast<std::size_t>(d.in_dim);
    Ort::Value in = Ort::Value::CreateTensor<float>(mem, in_ptr, static_cast<std::size_t>(d.in_dim), in_shape.data(), in_shape.size());
    Ort::Value out = Ort::Value::CreateTensor<float>(mem, a.out.data(), a.out.size(), out_shape.data(), out_shape.size());
    const char* in_names[1] = { a.input_name.c_str() };
    const char* out_names[1] = { a.output_name.c_str() };
    a.session->Run(Ort::RunOptions{ nullptr }, in_names, &in, 1, out_names, &out, 1);
    if constexpr (P) {
        const std::uint64_t t1 = NowNs();
        ph.infer += t1 - t0;
        t0 = t1;
    }
    int answer = 0;
    switch (d.decode) {
        case Decode::kThreshold: answer = DecodeThreshold(a.out.data(), d.out_dim, d.tau); break;
        case Decode::kProb: answer = DecodeProb(a.out.data(), d.out_dim, d.tau); break;
        case Decode::kArgmax: answer = DecodeArgmax(a.out.data(), d.out_dim); break;
    }
    if constexpr (P) ph.decode += NowNs() - t0;
    return static_cast<std::uint64_t>(answer);
}

// Deterministic arm order for one round. Named split_* because it is the only randomness in the tool.
std::vector<std::size_t> split_arm_order(std::mt19937_64& rng, std::size_t arm_count) {
    std::vector<std::size_t> order(arm_count);
    std::iota(order.begin(), order.end(), std::size_t{ 0 });
    std::shuffle(order.begin(), order.end(), rng);
    return order;
}

// One sweep over all rows in queries of `inner` frames. Returns the mean per-frame ns over its queries. If log is set,
// each query is recorded.
double Sweep(Arm& a, std::size_t arm_index, Ort::MemoryInfo& mem, Data& d, int inner, int round,
             std::vector<QueryRow>* log) {
    const std::size_t rows = static_cast<std::size_t>(d.rows);
    const std::size_t step = static_cast<std::size_t>(inner);
    const std::size_t queries = (rows + step - 1) / step;
    double total = 0.0;
    std::uint64_t acc = 0;
    Phases unused;
    for (std::size_t q = 0; q < queries; ++q) {
        const std::size_t start = (q * step) % rows;
        const auto t0 = Clock::now();
        for (std::size_t j = 0; j < step; ++j) {
            const int frame = static_cast<int>((start + j) % rows);
            acc += Step<false>(a, mem, d, frame, unused);
        }
        const auto t1 = Clock::now();
        const double ns = std::chrono::duration<double, std::nano>(t1 - t0).count() / static_cast<double>(inner);
        total += ns;
        if (log != nullptr) {
            log->push_back(QueryRow{ round, arm_index, static_cast<int>(start), ns });
        }
    }
    g_sink = g_sink + acc;
    return total / static_cast<double>(queries);
}

double Median(std::vector<double> v) {
    if (v.empty()) return 0.0;
    std::sort(v.begin(), v.end());
    const std::size_t n = v.size();
    return (n % 2 == 1) ? v[n / 2] : 0.5 * (v[n / 2 - 1] + v[n / 2]);
}

// ---------------------------------------------------------------------------------------------------------------------
// Self check (synthetic data is allowed here only: it is a unit check, not a measurement).
// ---------------------------------------------------------------------------------------------------------------------

bool SelfCheck(std::string& why) {
    if (CellOfDirection(1.0, 0.0, 0.0) != 10) { why = "cell of +x is not 10"; return false; }
    if (CellOfDirection(-1.0, 0.0, 0.0) != 26) { why = "cell of -x is not 26"; return false; }
    if (KeyOfPose({ 1.0, 0.0, 0.0, 1.0 }) != 31) { why = "key of +x, shell 1 is not 31"; return false; }
    if (KeyOfPose({ 1.0, 0.0, 0.0, 0.0 }) != 30) { why = "key of +x, shell 0 is not 30"; return false; }
    if (KeyOfPose({ 1.0, 0.0, 0.0, 5.0 }) != 32) { why = "key of +x, shell 5 is not 32"; return false; }

    const float argmax_in[3] = { 0.1f, 0.9f, 0.3f };
    if (DecodeArgmax(argmax_in, 3) != 1) { why = "argmax does not pick the max column"; return false; }

    const float at_tau[1] = { 0.0f };
    if (DecodeThreshold(at_tau, 1, 0.5) != 1) { why = "threshold must keep sigmoid == tau (>= tau)"; return false; }
    const float below_tau[1] = { -1.0f };
    if (DecodeThreshold(below_tau, 1, 0.5) != 0) { why = "threshold keeps a value below tau"; return false; }

    const float prob_in[2] = { 0.2f, 0.9f };
    if (DecodeProb(prob_in, 2, 0.5) != 1) { why = "prob decode must count the outputs >= tau (no sigmoid)"; return false; }

    KeyTable t;
    t.in_key_count = kKeyCount;
    t.entries.resize(static_cast<std::size_t>(kKeyCount) + 1);
    for (int k = 0; k < kKeyCount; ++k) t.entries[static_cast<std::size_t>(k)] = static_cast<std::int32_t>(k % 7);
    t.entries[5] = -1;               // falls back to the constant
    t.entries.back() = 3;            // constant fallback
    for (int k = 0; k < kKeyCount; ++k) {
        const int expected = (k == 5) ? 3 : (k % 7);
        if (LookupKey(t, k) != expected) {
            why = "lookup does not return the table entry for key " + std::to_string(k);
            return false;
        }
    }
    return true;
}

int RunSelfCheck() {
    std::string why;
    if (SelfCheck(why)) {
        std::printf("self-check OK\n");
        return 0;
    }
    std::printf("self-check FAILED: %s\n", why.c_str());
    return 1;
}

// ---------------------------------------------------------------------------------------------------------------------
// Run.
// ---------------------------------------------------------------------------------------------------------------------

int RunTool(const Options& o) {
    if (o.input.empty()) throw UsageError("--input is required");
    if (o.poses.empty()) throw UsageError("--poses is required");
    if (o.out_prefix.empty()) throw UsageError("--out is required (or use --self-check)");
    if (o.rows <= 0) throw UsageError("--rows must be > 0");
    if (o.in_dim <= 0) throw UsageError("--in-dim must be > 0");
    if (o.out_dim <= 0) throw UsageError("--out-dim must be > 0");
    if (o.warmup < 0) throw UsageError("--warmup must be >= 0");
    if (o.repeats < 1) throw UsageError("--repeats must be >= 1");
    if (o.inner < 1) throw UsageError("--inner must be >= 1");
    if (o.arm_args.empty()) throw UsageError("at least one --arm is required");

    Data d;
    d.rows = static_cast<int>(o.rows);
    d.in_dim = static_cast<int>(o.in_dim);
    d.out_dim = static_cast<int>(o.out_dim);
    if (o.decode == "argmax") {
        d.decode = Decode::kArgmax;
    } else if (o.decode.rfind("threshold:", 0) == 0 || o.decode.rfind("prob:", 0) == 0) {
        d.decode = o.decode[0] == 't' ? Decode::kThreshold : Decode::kProb;
        try {
            d.tau = std::stod(o.decode.substr(o.decode[0] == 't' ? 10 : 5));
        } catch (const std::exception&) {
            throw UsageError("bad --decode " + o.decode);
        }
        if (!std::isfinite(d.tau)) throw UsageError("bad --decode " + o.decode);
    } else {
        throw UsageError("bad --decode " + o.decode + " (want argmax, threshold:<tau> or prob:<tau>)");
    }

    const std::size_t rows = static_cast<std::size_t>(d.rows);
    const std::size_t in_dim = static_cast<std::size_t>(d.in_dim);
    d.input = ReadBinary<float>(o.input, rows * in_dim, "input");
    if (!o.features.empty()) {
        (void)ReadBinary<float>(o.features, rows * in_dim, "features"); // size check only; see the header comment
    }
    const std::vector<double> raw_poses = ReadBinary<double>(o.poses, rows * 4, "poses");
    d.poses.resize(rows);
    for (std::size_t r = 0; r < rows; ++r) {
        d.poses[r] = { raw_poses[4 * r], raw_poses[4 * r + 1], raw_poses[4 * r + 2], raw_poses[4 * r + 3] };
    }

    // Arms. Names must be unique.
    std::vector<ArmSpec> specs;
    for (const std::string& s : o.arm_args) {
        ArmSpec spec = ParseArm(s);
        for (const ArmSpec& prior : specs) {
            if (prior.name == spec.name) throw UsageError("duplicate arm name " + spec.name);
        }
        specs.push_back(spec);
    }
    bool has_every = false;
    for (const ArmSpec& spec : specs) {
        if (!spec.is_table) has_every = true;
    }
    if (has_every && o.onnx.empty()) throw UsageError("--onnx is required for an every arm");
    if (!o.output.empty() && !has_every) throw UsageError("--output needs an every arm");
    bool has_mask = false;
    for (const ArmSpec& spec : specs) {
        if (spec.is_mask) has_mask = true;
    }
    if (has_mask && (o.mask_rows.empty() || o.mask_width < 1)) {
        throw UsageError("a masktable arm needs --mask-rows <file> and --mask-width G (G >= 1)");
    }
    if (!has_mask && (!o.mask_rows.empty() || o.mask_width >= 0)) {
        throw UsageError("--mask-rows and --mask-width need a masktable arm");
    }

    // Mask rows: one file for all masktable arms (they must share K, the keys file's entry count).
    if (has_mask) {
        d.mask_width = static_cast<int>(o.mask_width);
        std::size_t rows_k = 0;
        for (const ArmSpec& spec : specs) {
            if (!spec.is_mask) continue;
            const KeyTable kt = ReadKeyTable(spec.keys_path, -1);
            const std::size_t k = kt.entries.size();
            if (rows_k != 0 && k != rows_k) throw UsageError("masktable arms disagree on the number of rows");
            for (const std::int32_t e : kt.entries) {
                if (e >= static_cast<std::int32_t>(k)) throw UsageError("masktable " + spec.keys_path + ": entry past its rows");
            }
            rows_k = k;
        }
        const std::size_t width = static_cast<std::size_t>(d.mask_width);
        d.masks = ReadBinary<std::uint8_t>(o.mask_rows, rows_k * width, "mask rows");
    }

    Ort::Env env(ORT_LOGGING_LEVEL_WARNING, "nosp_x132_bucket_lookup");
    Ort::MemoryInfo mem = Ort::MemoryInfo::CreateCpu(OrtArenaAllocator, OrtMemTypeDefault);

    std::vector<Arm> arms;
    arms.reserve(specs.size());
    for (const ArmSpec& spec : specs) {
        Arm a;
        a.name = spec.name;
        a.is_table = spec.is_table;
        a.is_mask = spec.is_mask;
        if (spec.is_table) {
            a.table = ReadKeyTable(spec.keys_path, spec.is_mask ? -1 : d.out_dim);
        } else {
            OpenSession(a, env, o.onnx, d.out_dim);
        }
        arms.push_back(std::move(a));
    }

    // Warm-up: untimed sweeps, arms in fixed order.
    for (int r = 0; r < o.warmup; ++r) {
        for (std::size_t i = 0; i < arms.size(); ++i) {
            (void)Sweep(arms[i], i, mem, d, o.inner, -1, nullptr);
        }
    }

    // Timed rounds: a shuffled arm order per round.
    std::mt19937_64 rng(o.order_seed);
    std::vector<QueryRow> log;
    std::vector<std::vector<double>> round_ns(arms.size());
    for (int r = 0; r < o.repeats; ++r) {
        const std::vector<std::size_t> order = split_arm_order(rng, arms.size());
        for (const std::size_t i : order) {
            round_ns[i].push_back(Sweep(arms[i], i, mem, d, o.inner, r, &log));
        }
    }

    // Untimed phase pass: one sweep over all rows per arm, with the phase clocks on.
    std::vector<Phases> phases(arms.size());
    for (std::size_t i = 0; i < arms.size(); ++i) {
        for (int f = 0; f < d.rows; ++f) {
            (void)Step<true>(arms[i], mem, d, f, phases[i]);
        }
    }

    // Optional dump of the every-frame network's raw output (first every arm, frame order).
    if (!o.output.empty()) {
        std::size_t e = 0;
        while (arms[e].is_table) ++e;
        std::vector<float> dump;
        dump.reserve(rows * static_cast<std::size_t>(d.out_dim));
        Phases unused;
        for (int f = 0; f < d.rows; ++f) {
            (void)Step<false>(arms[e], mem, d, f, unused);
            dump.insert(dump.end(), arms[e].out.begin(), arms[e].out.end());
        }
        std::ofstream of(o.output, std::ios::binary);
        if (!of) throw std::runtime_error("cannot write " + o.output);
        of.write(reinterpret_cast<const char*>(dump.data()), static_cast<std::streamsize>(dump.size() * sizeof(float)));
        if (!of) throw std::runtime_error("short write to " + o.output);
    }

    // Files.
    {
        std::ofstream f(o.out_prefix + "_frames.csv");
        if (!f) throw std::runtime_error("cannot write " + o.out_prefix + "_frames.csv");
        f << "round,arm,frame,ns\n";
        for (const QueryRow& row : log) {
            char buf[64];
            std::snprintf(buf, sizeof(buf), "%.3f", row.ns);
            f << row.round << ',' << arms[row.arm_index].name << ',' << row.frame << ',' << buf << '\n';
        }
    }
    std::vector<double> medians(arms.size(), 0.0);
    {
        std::ofstream f(o.out_prefix + "_summary.csv");
        if (!f) throw std::runtime_error("cannot write " + o.out_prefix + "_summary.csv");
        f << "arm,rounds,median_ns,mean_ns,min_ns,max_ns\n";
        for (std::size_t i = 0; i < arms.size(); ++i) {
            const std::vector<double>& v = round_ns[i];
            double sum = 0.0;
            for (const double x : v) sum += x;
            const double mean = v.empty() ? 0.0 : sum / static_cast<double>(v.size());
            const double mn = v.empty() ? 0.0 : *std::min_element(v.begin(), v.end());
            const double mx = v.empty() ? 0.0 : *std::max_element(v.begin(), v.end());
            medians[i] = Median(v);
            char buf[160];
            std::snprintf(buf, sizeof(buf), "%s,%zu,%.3f,%.3f,%.3f,%.3f\n", arms[i].name.c_str(), v.size(), medians[i],
                          mean, mn, mx);
            f << buf;
        }
    }
    {
        std::ofstream f(o.out_prefix + "_phases.csv");
        if (!f) throw std::runtime_error("cannot write " + o.out_prefix + "_phases.csv");
        f << "arm,phase,ns_total\n";
        for (std::size_t i = 0; i < arms.size(); ++i) {
            if (arms[i].is_table) {
                f << arms[i].name << ",key," << phases[i].key << '\n';
                f << arms[i].name << ",lookup," << phases[i].lookup << '\n';
            } else {
                f << arms[i].name << ",infer," << phases[i].infer << '\n';
                f << arms[i].name << ",decode," << phases[i].decode << '\n';
            }
        }
    }

    for (std::size_t i = 0; i < arms.size(); ++i) {
        std::printf("arm=%s median_ns=%.3f\n", arms[i].name.c_str(), medians[i]);
    }
    return 0;
}

} // namespace

int main(int argc, char** argv) {
    try {
        const Options o = ParseArgs(argc, argv);
        if (o.help) {
            PrintUsage(stdout);
            return 0;
        }
        if (o.self_check) return RunSelfCheck();
        return RunTool(o);
    } catch (const UsageError& e) {
        std::fprintf(stderr, "nosp_x132_bucket_lookup: usage error: %s\n", e.what());
        PrintUsage(stderr);
        return 2;
    } catch (const Ort::Exception& e) {
        std::fprintf(stderr, "nosp_x132_bucket_lookup: onnxruntime error: %s\n", e.what());
        return 1;
    } catch (const std::exception& e) {
        std::fprintf(stderr, "nosp_x132_bucket_lookup: error: %s\n", e.what());
        return 1;
    }
}
