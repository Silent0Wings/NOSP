// Idea 132 (bucket answer table): the CPU decision-timing tool. It times, per frame, the bucket table's per-frame path against
// the every-frame ONNX network (onnxruntime C++ API, CPU, batch 1). Plan: .ignore/implementation/plan_bucket_answer_table.md;
// flags and file contracts: playground/132_bucket_answer_table/README.md.
//
// STATUS: rework 2026-11-16 (owner request: native inference, phase timing, fallback), UNBUILT. The main session builds it
// (cpp/build_tool.bat) and checks:
//   - it compiles as C++17 with MSVC /W4 against external/onnxruntime/include (ORT C++ API: Ort::Env, Ort::Session,
//     Ort::SessionOptions::SetIntraOpNumThreads / SetInterOpNumThreads / SetGraphOptimizationLevel / SetExecutionMode /
//     AddConfigEntry, Ort::MemoryInfo::CreateCpu, Ort::Value::CreateTensor<float>, Session::GetInputTypeInfo, Session::Run
//     with pre-allocated outputs);
//   - --self-check prints "self-check OK" (keys, fine keys, decodes, features, the walk, the served rule, the file readers);
//   - a real run writes <prefix>_frames.csv, _summary.csv, _phases.csv and (served arms) _paths.csv.
//
// CONTRACT
//   --onnx <file> [--onnx-q <file>] --input <file> [--output <file>] --rows N --in-dim D --out-dim O [--features <file>]
//   --poses <file> [--decode argmax|threshold:<tau>|prob:<tau>|walk:<tau>]
//   [--cameras <file> --camera-features rx,ry,rz,unit_radius]   native features (idea 100's camera_features, in_dim 5)
//   [--tree <file>]                                              required by walk:<tau>
//   --arm name=SPEC (repeatable). SPEC:
//       every[@T] | every_b[@T]        fp32 network, T intra-op threads (default 1); every_b = a second session (A/A twin)
//       every_q[@T] | every_qb[@T]     the INT8 model of --onnx-q
//       table:<keys>                   column table: key -> column
//       masktable:<keys>               mask table: key -> resident mask row (needs --mask-rows, --mask-width)
//       served:<keys>                  THE PER-FRAME PATH: mask table + view cache + miss inference + fallback
//                                      (needs --mask-rows, --mask-width, --state, the native features and the walk)
//   [--mask-rows <file> --mask-width G] [--state <file>] [--served-net every@T|every_q@T] [--fine-per-side N=64]
//   [--miss-cost-ns X] [--miss-budget-ns X] [--cache-rows N=4096] [--spin 0|1 (=1)]
//   [--warmup N=5] [--repeats N=20] [--inner N=64] [--order-seed S=1] --out <prefix>      or      --self-check
//   Exit codes: 0 success, 1 error (file, ONNX or self-check failure), 2 usage.
//
// NATIVE INFERENCE. Each network arm owns one session: intra-op threads = T (recorded per arm in the summary), inter-op 1,
// sequential execution, graph optimisation ORT_ENABLE_ALL, allow_spinning = --spin. Shapes are fixed (batch 1): the model's
// input must be (1|-1, in_dim) and its output (1|-1, out_dim), checked at load. Input and output tensors are created ONCE
// per arm over arm-owned buffers (pre-allocated I/O); a frame writes its features into the input buffer and calls Run with
// the pre-allocated output. Sessions are warm before timing (--warmup sweeps). The thread count is chosen by the flow from a
// sweep of every@1, every@4, every@8 (and every_q@T when the INT8 model passed its held-out check), logged.
//
// PER-FRAME PATH (served arm; serve_core.serve_policy in Python is the same rule, the self-check runs the shared case):
//   key = cell x band (idea 73's keying, 288 keys);  fine = the same face at --fine-per-side cells x band (view cache key)
//   state[key] == 0 (sure)                    -> "table":    the bucket's resident mask row
//   else cache[fine] filled                   -> "cache":    the mask an earlier miss stored
//   else miss_cost <= budget and a slot free  -> "miss":     native features, Run, walk, pack; stored in the cache slot
//   else                                      -> "fallback": the bucket's row (any-view-keeps superset; late or no slot)
//   entry -1 = the constant row (last). The cache is reset (untimed) before every sweep: each sweep is a cold pass.
//   The miss decision reads no clock: miss_cost is the flow's measured miss cost (network arm phases + one host upload), so
//   the timed run and the Python simulation that writes the served masks take the same path on every frame.
//
// PHASE TIMING (steady_clock; never inside the timed loop). After the timed rounds, an untimed pass per arm times each phase
// over blocks of --inner frames (a phase loop over the block, its time / block size), so phases far below the clock's
// resolution (key, lookup) are still resolved: every arms: features, infer, decode (or walk), pack; table arms: key, lookup;
// served arms: key, lookup (miss work excluded), and features / infer / walk / pack per miss frame. Written to
// <prefix>_phases.csv: arm,phase,blocks,median_ns_per_frame,mean_ns_per_frame,total_ns. Served arms also write the path of
// every frame of that cold pass to <prefix>_paths.csv: arm,frame,path.
//
// TIMING. One timed query runs `inner` frames (frame (start + j) % rows) and divides its steady_clock time by inner. A round
// is ceil(rows / inner) queries, start = (q * inner) % rows; the round's per-frame ns is the mean over its queries. Arms run
// in a shuffled order per round (split_arm_order, the only randomness, seeded by --order-seed).
//
// Files:
//   --input     float32 rows x in_dim (precomputed features; used when no --cameras)
//   --poses     float64 rows x 4: dx, dy, dz (view direction, need not be unit), shell (0..5 as a double)
//   --cameras   float64 rows x 3: camera positions (native features)
//   --features  float32 rows x in_dim, size check only
//   keys file   int32 K, int32 in_key_count (288), K int32 entries (K = 289, constant last; -1 = constant)
//   --state     the keys-file layout, entries 0 (sure) / 1 (unsure), K = the served keys file's K
//   --tree      int32 magic 0x31333254, int32 N, int32 G, int32 left[N], right[N], group[N], uint8 removable[G]
//   --mask-rows uint8 K rows x G bytes (row r = drawn (1) / removed (0) of bucket r; constant row last)
//
// CELL FORMULA (playground/65_structure_bucket_table/scripts/table_core.py cell_index):
//   axis = argmax |d| (first maximum wins); negative = d[axis] < 0; u_axis = (axis + 1) % 3, v_axis = (axis + 2) % 3;
//   u = clip(floor((d[u_axis] / |d[axis]| + 1) * 0.5 * per_side), 0, per_side - 1), v likewise;
//   cell = (axis * 2 + negative) * per_side^2 + u * per_side + v;  key = cell * 3 + band (shell 0 -> 0, 1 -> 1, else 2).

#include <onnxruntime_cxx_api.h>

#include <algorithm>
#include <array>
#include <chrono>
#include <cmath>
#include <cstdint>
#include <cstdio>
#include <cstring>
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
constexpr int kDefaultFinePerSide = 64;
constexpr int kDefaultCacheRows = 4096;
constexpr std::int32_t kTreeMagic = 0x31333254;

using Clock = std::chrono::steady_clock;

volatile std::uint64_t g_sink = 0; // written after each query so the optimiser cannot drop the timed work

struct UsageError : std::runtime_error {
    using std::runtime_error::runtime_error;
};

std::uint64_t NowNs() {
    return static_cast<std::uint64_t>(
        std::chrono::duration_cast<std::chrono::nanoseconds>(Clock::now().time_since_epoch()).count());
}

// ---------------------------------------------------------------------------------------------------------------------
// Keys.
// ---------------------------------------------------------------------------------------------------------------------

int CellOfDirection(double dx, double dy, double dz, int per_side) {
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
        const double x = std::floor((d[a] / dominant + 1.0) * 0.5 * per_side);
        if (!(x >= 0.0)) return 0;
        if (x > static_cast<double>(per_side - 1)) return per_side - 1;
        return static_cast<int>(x);
    };
    const int u = patch(u_axis);
    const int v = patch(v_axis);
    return (axis * 2 + negative) * per_side * per_side + u * per_side + v;
}

int BandOfShell(double shell) { return shell == 0.0 ? 0 : (shell == 1.0 ? 1 : 2); }

int KeyOfPose(const std::array<double, 4>& p) {
    return CellOfDirection(p[0], p[1], p[2], kPerSide) * kBands + BandOfShell(p[3]);
}

int FineKeyOfPose(const std::array<double, 4>& p, int per_side) {
    return CellOfDirection(p[0], p[1], p[2], per_side) * kBands + BandOfShell(p[3]);
}

// ---------------------------------------------------------------------------------------------------------------------
// Decodes, features, the walk.
// ---------------------------------------------------------------------------------------------------------------------

int DecodeArgmax(const float* out, int dim) {
    int best = 0;
    for (int i = 1; i < dim; ++i) {
        if (out[i] > out[best]) best = i;
    }
    return best;
}

int DecodeThreshold(const float* out, int dim, double tau) { // count of columns whose sigmoid is >= tau
    int kept = 0;
    for (int i = 0; i < dim; ++i) {
        const double s = 1.0 / (1.0 + std::exp(-static_cast<double>(out[i])));
        if (s >= tau) ++kept;
    }
    return kept;
}

int DecodeProb(const float* out, int dim, double tau) { // count of outputs (already probabilities) >= tau
    int kept = 0;
    for (int i = 0; i < dim; ++i) {
        if (static_cast<double>(out[i]) >= tau) ++kept;
    }
    return kept;
}

// idea 100's camera_features: unit(camera - rig) (3), log(|camera - rig| / unit_radius), 1.
void CameraFeatures(const double* cam, const double* rig, double unit_radius, float* f) {
    const double dx = cam[0] - rig[0];
    const double dy = cam[1] - rig[1];
    const double dz = cam[2] - rig[2];
    const double r = std::sqrt(dx * dx + dy * dy + dz * dz);
    const double inv = r > 0.0 ? 1.0 / r : 0.0;
    f[0] = static_cast<float>(dx * inv);
    f[1] = static_cast<float>(dy * inv);
    f[2] = static_cast<float>(dz * inv);
    f[3] = static_cast<float>(std::log(r / unit_radius));
    f[4] = 1.0f;
}

struct Tree {
    int nodes = 0;
    int groups = 0;
    std::vector<std::int32_t> left, right, group;
    std::vector<std::uint8_t> not_removable; // 1 = always drawn
};

// idea 100's walk_batch for one view, into mask (G bytes, 1 = draw): mask starts as ~removable, a kept leaf sets its group.
// tested is N bytes of scratch. Returns the drawn group count.
int Walk(const Tree& t, const float* p, double tau, std::uint8_t* tested, std::uint8_t* mask) {
    std::memset(tested, 0, static_cast<std::size_t>(t.nodes));
    std::memcpy(mask, t.not_removable.data(), static_cast<std::size_t>(t.groups));
    tested[0] = 1;
    for (int k = 0; k < t.nodes; ++k) {
        if (!tested[k] || !(static_cast<double>(p[k]) >= tau)) continue;
        const std::int32_t l = t.left[static_cast<std::size_t>(k)];
        if (l < 0) {
            mask[t.group[static_cast<std::size_t>(k)]] = 1;
        } else {
            tested[l] = 1;
            tested[t.right[static_cast<std::size_t>(k)]] = 1;
        }
    }
    int drawn = 0;
    for (int g = 0; g < t.groups; ++g) drawn += mask[g];
    return drawn;
}

// The drawn groups as an id list (what a multi-draw of fixed group ranges consumes). Returns the count.
int Pack(const std::uint8_t* mask, int groups, std::int32_t* ids) {
    int n = 0;
    for (int g = 0; g < groups; ++g) {
        ids[n] = g;
        n += mask[g];
    }
    return n;
}

// ---------------------------------------------------------------------------------------------------------------------
// Tables and the served rule.
// ---------------------------------------------------------------------------------------------------------------------

struct KeyTable {
    int in_key_count = 0;
    std::vector<std::int32_t> entries; // in_key_count + 1; the last entry is the constant fallback
};

int LookupKey(const KeyTable& t, int key) {
    const std::int32_t e = t.entries[static_cast<std::size_t>(key)];
    return e < 0 ? static_cast<int>(t.entries.back()) : static_cast<int>(e);
}

enum class Path : std::uint8_t { kTable = 0, kCache = 1, kMiss = 2, kFallback = 3 };

const char* PathName(Path p) {
    switch (p) {
        case Path::kTable: return "table";
        case Path::kCache: return "cache";
        case Path::kMiss: return "miss";
        case Path::kFallback: return "fallback";
    }
    return "?";
}

struct ServeCache {
    std::vector<std::int32_t> slot_of_fine; // fine key -> pool slot, -1 = empty
    std::vector<std::int32_t> touched;      // fine keys filled since the last reset
    int used = 0;
    int capacity = 0;
    void Init(int fine_keys, int cap) {
        slot_of_fine.assign(static_cast<std::size_t>(fine_keys), -1);
        touched.clear();
        touched.reserve(static_cast<std::size_t>(cap));
        used = 0;
        capacity = cap;
    }
    void Reset() {
        for (const std::int32_t f : touched) slot_of_fine[static_cast<std::size_t>(f)] = -1;
        touched.clear();
        used = 0;
    }
};

struct Decision {
    Path path = Path::kTable;
    int row = 0;  // table / fallback: the mask row
    int slot = 0; // cache: the pool slot; miss: the slot to fill
};

// The served rule for one frame (no clock, no network: the caller runs the miss work into `slot`).
Decision Serve(const KeyTable& table, const std::vector<std::int32_t>& state, ServeCache& cache, int key, int fine,
               double miss_cost_ns, double budget_ns) {
    Decision d;
    d.row = LookupKey(table, key);
    if (state[static_cast<std::size_t>(key)] == 0) {
        d.path = Path::kTable;
        return d;
    }
    const std::int32_t s = cache.slot_of_fine[static_cast<std::size_t>(fine)];
    if (s >= 0) {
        d.path = Path::kCache;
        d.slot = s;
        return d;
    }
    if (miss_cost_ns <= budget_ns && cache.used < cache.capacity) {
        d.path = Path::kMiss;
        d.slot = cache.used++;
        cache.slot_of_fine[static_cast<std::size_t>(fine)] = d.slot;
        cache.touched.push_back(fine);
        return d;
    }
    d.path = Path::kFallback;
    return d;
}

// ---------------------------------------------------------------------------------------------------------------------
// File readers.
// ---------------------------------------------------------------------------------------------------------------------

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

std::vector<std::int32_t> ReadEntries(const std::string& path, const char* what) {
    std::error_code ec;
    const std::uintmax_t size = std::filesystem::file_size(path, ec);
    if (ec || size < 8 || size % 4 != 0) throw std::runtime_error(std::string("cannot read ") + what + " " + path);
    std::vector<std::int32_t> raw = ReadBinary<std::int32_t>(path, static_cast<std::size_t>(size / 4), what);
    const std::int32_t k = raw[0];
    const std::int32_t n = raw[1];
    if (n != kKeyCount) {
        throw std::runtime_error(std::string(what) + " " + path + ": in_key_count must be " + std::to_string(kKeyCount) +
                                 ", got " + std::to_string(n));
    }
    if (k != n + 1 || raw.size() != static_cast<std::size_t>(k) + 2) {
        throw std::runtime_error(std::string(what) + " " + path + ": K must be in_key_count + 1 and match the file size");
    }
    return std::vector<std::int32_t>(raw.begin() + 2, raw.end());
}

KeyTable ReadKeyTable(const std::string& path, int out_dim) { // out_dim < 0: no upper bound (mask tables check rows)
    KeyTable t;
    t.in_key_count = kKeyCount;
    t.entries = ReadEntries(path, "keys file");
    for (const std::int32_t e : t.entries) {
        if (e < -1 || (out_dim >= 0 && e >= out_dim)) {
            throw std::runtime_error("keys file " + path + ": entry " + std::to_string(e) + " is out of range");
        }
    }
    if (t.entries.back() < 0) throw std::runtime_error("keys file " + path + ": the constant fallback (last entry) is -1");
    return t;
}

std::vector<std::int32_t> ReadState(const std::string& path) {
    std::vector<std::int32_t> s = ReadEntries(path, "state file");
    for (const std::int32_t v : s) {
        if (v != 0 && v != 1) throw std::runtime_error("state file " + path + ": entries must be 0 (sure) or 1 (unsure)");
    }
    if (s.back() != 0) throw std::runtime_error("state file " + path + ": the constant row must be sure (0)");
    return s;
}

Tree ReadTree(const std::string& path) {
    std::error_code ec;
    const std::uintmax_t size = std::filesystem::file_size(path, ec);
    if (ec || size < 12) throw std::runtime_error("cannot read tree file " + path);
    std::ifstream f(path, std::ios::binary);
    std::int32_t head[3] = { 0, 0, 0 };
    f.read(reinterpret_cast<char*>(head), sizeof(head));
    if (!f || head[0] != kTreeMagic || head[1] < 1 || head[2] < 1) throw std::runtime_error("bad tree file header " + path);
    Tree t;
    t.nodes = head[1];
    t.groups = head[2];
    const std::uintmax_t want = 12u + 12u * static_cast<std::uintmax_t>(t.nodes) + static_cast<std::uintmax_t>(t.groups);
    if (size != want) throw std::runtime_error("tree file " + path + " size does not match its header");
    const std::size_t n = static_cast<std::size_t>(t.nodes);
    t.left.resize(n);
    t.right.resize(n);
    t.group.resize(n);
    f.read(reinterpret_cast<char*>(t.left.data()), static_cast<std::streamsize>(n * 4));
    f.read(reinterpret_cast<char*>(t.right.data()), static_cast<std::streamsize>(n * 4));
    f.read(reinterpret_cast<char*>(t.group.data()), static_cast<std::streamsize>(n * 4));
    std::vector<std::uint8_t> removable(static_cast<std::size_t>(t.groups));
    f.read(reinterpret_cast<char*>(removable.data()), static_cast<std::streamsize>(removable.size()));
    if (!f) throw std::runtime_error("short read of tree file " + path);
    for (std::size_t k = 0; k < n; ++k) {
        const bool leaf = t.left[k] < 0;
        if (leaf != (t.right[k] < 0)) throw std::runtime_error("tree file: a node has one child");
        if (leaf) {
            if (t.group[k] < 0 || t.group[k] >= t.groups) throw std::runtime_error("tree file: leaf group out of range");
        } else if (t.left[k] <= static_cast<std::int32_t>(k) || t.right[k] <= static_cast<std::int32_t>(k) ||
                   t.left[k] >= t.nodes || t.right[k] >= t.nodes) {
            throw std::runtime_error("tree file: children must follow their parent (breadth-first)");
        }
    }
    t.not_removable.resize(removable.size());
    for (std::size_t g = 0; g < removable.size(); ++g) t.not_removable[g] = removable[g] ? 0 : 1;
    return t;
}

// ---------------------------------------------------------------------------------------------------------------------
// Options.
// ---------------------------------------------------------------------------------------------------------------------

enum class ArmKind { kEvery, kTable, kMaskTable, kServed };

struct NetSpec {
    bool quant = false; // every_q / every_qb: the INT8 model
    int threads = 1;
};

struct ArmSpec {
    std::string name;
    ArmKind kind = ArmKind::kEvery;
    NetSpec net;
    std::string keys_path;
};

struct Options {
    bool help = false;
    bool self_check = false;
    std::string onnx, onnx_q, input, output, features, poses, cameras, camera_features, tree, out_prefix, mask_rows,
        state, served_net = "every@1";
    std::string decode = "argmax";
    std::vector<std::string> arm_args;
    long long rows = -1, in_dim = -1, out_dim = -1, mask_width = -1;
    int warmup = kDefaultWarmup, repeats = kDefaultRepeats, inner = kDefaultInner;
    int fine_per_side = kDefaultFinePerSide, cache_rows = kDefaultCacheRows, spin = 1;
    double miss_cost_ns = -1.0, miss_budget_ns = -1.0;
    unsigned long long order_seed = 1;
};

void PrintUsage(std::FILE* to) {
    std::fprintf(to,
                 "usage: nosp_x132_bucket_lookup.exe --onnx <file> [--onnx-q <file>] --input <file> [--output <file>]\n"
                 "         --rows N --in-dim D --out-dim O [--features <file>] --poses <file>\n"
                 "         [--decode argmax|threshold:<tau>|prob:<tau>|walk:<tau>] [--tree <file>]\n"
                 "         [--cameras <file> --camera-features rx,ry,rz,unit_radius]\n"
                 "         --arm name=every[@T]|every_b[@T]|every_q[@T]|every_qb[@T]|table:<keys>|masktable:<keys>|served:<keys>\n"
                 "         [--mask-rows <file> --mask-width G] [--state <file>] [--served-net every@T|every_q@T]\n"
                 "         [--fine-per-side N] [--miss-cost-ns X] [--miss-budget-ns X] [--cache-rows N] [--spin 0|1]\n"
                 "         [--warmup N] [--repeats N] [--inner N] [--order-seed S] --out <prefix>\n"
                 "       nosp_x132_bucket_lookup.exe --self-check\n");
}

long long ToLL(const std::string& s, const char* flag) {
    try {
        std::size_t used = 0;
        const long long v = std::stoll(s, &used);
        if (used != s.size()) throw std::invalid_argument("trailing");
        return v;
    } catch (const std::exception&) {
        throw UsageError(std::string("bad integer for ") + flag + ": " + s);
    }
}

double ToD(const std::string& s, const char* flag) {
    try {
        std::size_t used = 0;
        const double v = std::stod(s, &used);
        if (used != s.size() || !std::isfinite(v)) throw std::invalid_argument("bad");
        return v;
    } catch (const std::exception&) {
        throw UsageError(std::string("bad number for ") + flag + ": " + s);
    }
}

Options ParseArgs(int argc, char** argv) {
    Options o;
    const auto next = [&](int& i, const char* flag) -> std::string {
        if (i + 1 >= argc) throw UsageError(std::string("missing value after ") + flag);
        return argv[++i];
    };
    for (int i = 1; i < argc; ++i) {
        const std::string a = argv[i];
        if (a == "--help" || a == "-h") o.help = true;
        else if (a == "--self-check") o.self_check = true;
        else if (a == "--onnx") o.onnx = next(i, "--onnx");
        else if (a == "--onnx-q") o.onnx_q = next(i, "--onnx-q");
        else if (a == "--input") o.input = next(i, "--input");
        else if (a == "--output") o.output = next(i, "--output");
        else if (a == "--features") o.features = next(i, "--features");
        else if (a == "--poses") o.poses = next(i, "--poses");
        else if (a == "--cameras") o.cameras = next(i, "--cameras");
        else if (a == "--camera-features") o.camera_features = next(i, "--camera-features");
        else if (a == "--tree") o.tree = next(i, "--tree");
        else if (a == "--decode") o.decode = next(i, "--decode");
        else if (a == "--arm") o.arm_args.push_back(next(i, "--arm"));
        else if (a == "--rows") o.rows = ToLL(next(i, "--rows"), "--rows");
        else if (a == "--in-dim") o.in_dim = ToLL(next(i, "--in-dim"), "--in-dim");
        else if (a == "--out-dim") o.out_dim = ToLL(next(i, "--out-dim"), "--out-dim");
        else if (a == "--mask-rows") o.mask_rows = next(i, "--mask-rows");
        else if (a == "--mask-width") o.mask_width = ToLL(next(i, "--mask-width"), "--mask-width");
        else if (a == "--state") o.state = next(i, "--state");
        else if (a == "--served-net") o.served_net = next(i, "--served-net");
        else if (a == "--fine-per-side") o.fine_per_side = static_cast<int>(ToLL(next(i, "--fine-per-side"), "--fine-per-side"));
        else if (a == "--cache-rows") o.cache_rows = static_cast<int>(ToLL(next(i, "--cache-rows"), "--cache-rows"));
        else if (a == "--miss-cost-ns") o.miss_cost_ns = ToD(next(i, "--miss-cost-ns"), "--miss-cost-ns");
        else if (a == "--miss-budget-ns") o.miss_budget_ns = ToD(next(i, "--miss-budget-ns"), "--miss-budget-ns");
        else if (a == "--spin") o.spin = static_cast<int>(ToLL(next(i, "--spin"), "--spin"));
        else if (a == "--warmup") o.warmup = static_cast<int>(ToLL(next(i, "--warmup"), "--warmup"));
        else if (a == "--repeats") o.repeats = static_cast<int>(ToLL(next(i, "--repeats"), "--repeats"));
        else if (a == "--inner") o.inner = static_cast<int>(ToLL(next(i, "--inner"), "--inner"));
        else if (a == "--order-seed") o.order_seed = static_cast<unsigned long long>(ToLL(next(i, "--order-seed"), "--order-seed"));
        else if (a == "--out") o.out_prefix = next(i, "--out");
        else throw UsageError("unknown argument " + a);
    }
    return o;
}

// every[@T], every_b[@T], every_q[@T], every_qb[@T]. Returns false when s is not a network spec.
bool ParseNetSpec(const std::string& s, NetSpec& out) {
    const std::size_t at = s.find('@');
    const std::string base = s.substr(0, at);
    if (base != "every" && base != "every_b" && base != "every_q" && base != "every_qb") return false;
    out.quant = base == "every_q" || base == "every_qb";
    out.threads = 1;
    if (at != std::string::npos) {
        const long long t = ToLL(s.substr(at + 1), "--arm threads");
        if (t < 1 || t > 64) throw UsageError("thread count must be 1..64 in " + s);
        out.threads = static_cast<int>(t);
    }
    return true;
}

ArmSpec ParseArm(const std::string& s) {
    const std::size_t eq = s.find('=');
    if (eq == std::string::npos || eq == 0) throw UsageError("bad --arm " + s);
    ArmSpec spec;
    spec.name = s.substr(0, eq);
    const std::string rhs = s.substr(eq + 1);
    if (ParseNetSpec(rhs, spec.net)) {
        spec.kind = ArmKind::kEvery;
    } else if (rhs.rfind("table:", 0) == 0 && rhs.size() > 6) {
        spec.kind = ArmKind::kTable;
        spec.keys_path = rhs.substr(6);
    } else if (rhs.rfind("masktable:", 0) == 0 && rhs.size() > 10) {
        spec.kind = ArmKind::kMaskTable;
        spec.keys_path = rhs.substr(10);
    } else if (rhs.rfind("served:", 0) == 0 && rhs.size() > 7) {
        spec.kind = ArmKind::kServed;
        spec.keys_path = rhs.substr(7);
    } else {
        throw UsageError("bad --arm " + s);
    }
    return spec;
}

// ---------------------------------------------------------------------------------------------------------------------
// Data, networks, arms.
// ---------------------------------------------------------------------------------------------------------------------

enum class Decode { kArgmax, kThreshold, kProb, kWalk };

struct Data {
    int rows = 0, in_dim = 0, out_dim = 0;
    Decode decode = Decode::kArgmax;
    double tau = 0.5;
    std::vector<float> input;                 // rows x in_dim
    std::vector<std::array<double, 4>> poses; // rows x (dx, dy, dz, shell)
    bool native_features = false;
    std::vector<double> cameras; // rows x 3
    double rig[3] = { 0.0, 0.0, 0.0 };
    double unit_radius = 1.0;
    Tree tree;                           // walk decode
    int mask_width = 0;                  // mask arms: bytes per row
    std::vector<std::uint8_t> masks;     // mask arms: K rows x mask_width
    std::vector<std::int32_t> state;     // served arms
    int fine_per_side = kDefaultFinePerSide;
    int cache_rows = kDefaultCacheRows;
    double miss_cost_ns = 0.0, budget_ns = 0.0;
};

struct Net {
    NetSpec spec;
    std::unique_ptr<Ort::Session> session;
    std::string input_name, output_name;
    std::vector<float> in_buf, out_buf;
    std::unique_ptr<Ort::Value> in, out; // created once over in_buf / out_buf
    std::vector<std::uint8_t> tested, mask;
    std::vector<std::int32_t> packed;
};

void CheckShape(const std::vector<std::int64_t>& shape, int dim, const char* what, const std::string& onnx) {
    if (shape.size() != 2 || !(shape[0] == 1 || shape[0] == -1) || !(shape[1] == dim || shape[1] == -1)) {
        throw std::runtime_error("model " + onnx + ": the " + what + " must be (1, " + std::to_string(dim) +
                                 ") for the fixed batch-1 shape");
    }
}

void OpenNet(Net& n, Ort::Env& env, Ort::MemoryInfo& mem, const std::string& onnx, const NetSpec& spec, const Data& d,
             int spin) {
    n.spec = spec;
    Ort::SessionOptions options;
    options.SetIntraOpNumThreads(spec.threads);
    options.SetInterOpNumThreads(1);
    options.SetExecutionMode(ExecutionMode::ORT_SEQUENTIAL);
    options.SetGraphOptimizationLevel(GraphOptimizationLevel::ORT_ENABLE_ALL);
    options.AddConfigEntry("session.intra_op.allow_spinning", spin ? "1" : "0");
    n.session = std::make_unique<Ort::Session>(env, std::filesystem::path(onnx).c_str(), options);
    if (n.session->GetInputCount() != 1 || n.session->GetOutputCount() != 1) {
        throw std::runtime_error("model " + onnx + " must have one input and one output");
    }
    CheckShape(n.session->GetInputTypeInfo(0).GetTensorTypeAndShapeInfo().GetShape(), d.in_dim, "input", onnx);
    CheckShape(n.session->GetOutputTypeInfo(0).GetTensorTypeAndShapeInfo().GetShape(), d.out_dim, "output", onnx);
    Ort::AllocatorWithDefaultOptions allocator;
    n.input_name = n.session->GetInputNameAllocated(0, allocator).get();
    n.output_name = n.session->GetOutputNameAllocated(0, allocator).get();
    n.in_buf.assign(static_cast<std::size_t>(d.in_dim), 0.0f);
    n.out_buf.assign(static_cast<std::size_t>(d.out_dim), 0.0f);
    const std::array<std::int64_t, 2> in_shape{ 1, static_cast<std::int64_t>(d.in_dim) };
    const std::array<std::int64_t, 2> out_shape{ 1, static_cast<std::int64_t>(d.out_dim) };
    n.in = std::make_unique<Ort::Value>(Ort::Value::CreateTensor<float>(mem, n.in_buf.data(), n.in_buf.size(),
                                                                        in_shape.data(), in_shape.size()));
    n.out = std::make_unique<Ort::Value>(Ort::Value::CreateTensor<float>(mem, n.out_buf.data(), n.out_buf.size(),
                                                                         out_shape.data(), out_shape.size()));
    if (d.decode == Decode::kWalk) {
        n.tested.assign(static_cast<std::size_t>(d.tree.nodes), 0);
        n.mask.assign(static_cast<std::size_t>(d.tree.groups), 0);
        n.packed.assign(static_cast<std::size_t>(d.tree.groups), 0);
    }
}

void NetFeatures(Net& n, const Data& d, int frame, float* dst) {
    if (d.native_features) {
        CameraFeatures(&d.cameras[static_cast<std::size_t>(frame) * 3], d.rig, d.unit_radius, dst);
    } else {
        std::memcpy(dst, d.input.data() + static_cast<std::size_t>(frame) * static_cast<std::size_t>(d.in_dim),
                    static_cast<std::size_t>(d.in_dim) * sizeof(float));
    }
    (void)n;
}

void NetInfer(Net& n) {
    const char* in_names[1] = { n.input_name.c_str() };
    const char* out_names[1] = { n.output_name.c_str() };
    n.session->Run(Ort::RunOptions{ nullptr }, in_names, n.in.get(), 1, out_names, n.out.get(), 1);
}

// Decode of out (one row): a count for argmax / threshold / prob; for walk, fills n.mask and returns the drawn count.
int NetDecode(Net& n, const Data& d, const float* out) {
    switch (d.decode) {
        case Decode::kThreshold: return DecodeThreshold(out, d.out_dim, d.tau);
        case Decode::kProb: return DecodeProb(out, d.out_dim, d.tau);
        case Decode::kWalk: return Walk(d.tree, out, d.tau, n.tested.data(), n.mask.data());
        case Decode::kArgmax: return DecodeArgmax(out, d.out_dim);
    }
    return 0;
}

int NetPack(Net& n, const Data& d) {
    if (d.decode != Decode::kWalk) return 0;
    return Pack(n.mask.data(), d.tree.groups, n.packed.data());
}

// One every-frame network frame: features, Run, decode (walk), pack.
std::uint64_t NetFrame(Net& n, const Data& d, int frame) {
    NetFeatures(n, d, frame, n.in_buf.data());
    NetInfer(n);
    const int a = NetDecode(n, d, n.out_buf.data());
    const int b = NetPack(n, d);
    return static_cast<std::uint64_t>(a) + static_cast<std::uint64_t>(b);
}

struct Arm {
    std::string name;
    ArmKind kind = ArmKind::kEvery;
    Net net;          // every and served arms
    KeyTable table;   // table, masktable, served arms
    ServeCache cache; // served arms
    std::vector<std::uint8_t> pool; // served arms: cache_rows x mask_width
    std::vector<std::uint8_t> last_paths;
};

const char* KindName(ArmKind k) {
    switch (k) {
        case ArmKind::kEvery: return "every";
        case ArmKind::kTable: return "table";
        case ArmKind::kMaskTable: return "masktable";
        case ArmKind::kServed: return "served";
    }
    return "?";
}

// One served frame; path_out gets the path. The miss work fills the cache slot with the network's walk mask.
std::uint64_t ServedFrame(Arm& a, const Data& d, int frame, Path* path_out) {
    const std::array<double, 4>& pose = d.poses[static_cast<std::size_t>(frame)];
    const int key = KeyOfPose(pose);
    const int fine = FineKeyOfPose(pose, d.fine_per_side);
    const Decision dec = Serve(a.table, d.state, a.cache, key, fine, d.miss_cost_ns, d.budget_ns);
    if (path_out) *path_out = dec.path;
    const std::size_t w = static_cast<std::size_t>(d.mask_width);
    switch (dec.path) {
        case Path::kTable:
        case Path::kFallback:
            return static_cast<std::uint64_t>(dec.row) + d.masks[static_cast<std::size_t>(dec.row) * w];
        case Path::kCache:
            return 1000000u + static_cast<std::uint64_t>(dec.slot) + a.pool[static_cast<std::size_t>(dec.slot) * w];
        case Path::kMiss: {
            const std::uint64_t s = NetFrame(a.net, d, frame);
            std::memcpy(&a.pool[static_cast<std::size_t>(dec.slot) * w], a.net.mask.data(), w);
            return 2000000u + s;
        }
    }
    return 0;
}

std::uint64_t TableFrame(const Arm& a, const Data& d, int frame) {
    const int key = KeyOfPose(d.poses[static_cast<std::size_t>(frame)]);
    const int col = LookupKey(a.table, key);
    if (a.kind == ArmKind::kMaskTable) {
        // the row number is the answer; one read of the row checks residency (the renderer reads the row itself)
        return static_cast<std::uint64_t>(col) +
               d.masks[static_cast<std::size_t>(col) * static_cast<std::size_t>(d.mask_width)];
    }
    return static_cast<std::uint64_t>(col);
}

std::uint64_t Step(Arm& a, const Data& d, int frame) {
    switch (a.kind) {
        case ArmKind::kEvery: return NetFrame(a.net, d, frame);
        case ArmKind::kTable:
        case ArmKind::kMaskTable: return TableFrame(a, d, frame);
        case ArmKind::kServed: return ServedFrame(a, d, frame, nullptr);
    }
    return 0;
}

std::vector<std::size_t> split_arm_order(std::mt19937_64& rng, std::size_t arm_count) { // the only randomness
    std::vector<std::size_t> order(arm_count);
    std::iota(order.begin(), order.end(), std::size_t{ 0 });
    std::shuffle(order.begin(), order.end(), rng);
    return order;
}

struct QueryRow {
    int round = 0;
    std::size_t arm_index = 0;
    int frame = 0;
    double ns = 0.0;
};

// One sweep over all rows in queries of `inner` frames; the served cache is reset first (untimed: a cold pass).
double Sweep(Arm& a, std::size_t arm_index, const Data& d, int inner, int round, std::vector<QueryRow>* log) {
    if (a.kind == ArmKind::kServed) a.cache.Reset();
    const std::size_t rows = static_cast<std::size_t>(d.rows);
    const std::size_t step = static_cast<std::size_t>(inner);
    const std::size_t queries = (rows + step - 1) / step;
    double total = 0.0;
    std::uint64_t acc = 0;
    for (std::size_t q = 0; q < queries; ++q) {
        const std::size_t start = (q * step) % rows;
        const auto t0 = Clock::now();
        for (std::size_t j = 0; j < step; ++j) {
            acc += Step(a, d, static_cast<int>((start + j) % rows));
        }
        const auto t1 = Clock::now();
        const double ns = std::chrono::duration<double, std::nano>(t1 - t0).count() / static_cast<double>(inner);
        total += ns;
        if (log != nullptr) log->push_back(QueryRow{ round, arm_index, static_cast<int>(start), ns });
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
// Phase pass (untimed; after the timed rounds).
// ---------------------------------------------------------------------------------------------------------------------

struct PhaseSamples {
    std::vector<std::string> names;
    std::vector<std::vector<double>> per_frame_ns; // one sample per block (or per miss frame)
    std::vector<double> total_ns;
    void Add(const std::string& phase, double block_ns, double frames) {
        std::size_t i = 0;
        while (i < names.size() && names[i] != phase) ++i;
        if (i == names.size()) {
            names.push_back(phase);
            per_frame_ns.emplace_back();
            total_ns.push_back(0.0);
        }
        if (frames > 0.0) per_frame_ns[i].push_back(block_ns / frames);
        total_ns[i] += block_ns;
    }
};

double Elapsed(const Clock::time_point& a, const Clock::time_point& b) {
    return std::chrono::duration<double, std::nano>(b - a).count();
}

PhaseSamples PhasePass(Arm& a, Data& d, int inner) {
    PhaseSamples ph;
    const int rows = d.rows;
    std::uint64_t acc = 0;
    if (a.kind == ArmKind::kEvery) {
        Net& n = a.net;
        const std::size_t in = static_cast<std::size_t>(d.in_dim);
        const std::size_t out = static_cast<std::size_t>(d.out_dim);
        std::vector<float> fbuf(static_cast<std::size_t>(inner) * in);
        std::vector<float> obuf(static_cast<std::size_t>(inner) * out);
        for (int b0 = 0; b0 < rows; b0 += inner) {
            const int m = std::min(inner, rows - b0);
            auto t0 = Clock::now();
            for (int j = 0; j < m; ++j) NetFeatures(n, d, b0 + j, &fbuf[static_cast<std::size_t>(j) * in]);
            auto t1 = Clock::now();
            ph.Add("features", Elapsed(t0, t1), m);
            t0 = Clock::now();
            for (int j = 0; j < m; ++j) {
                std::memcpy(n.in_buf.data(), &fbuf[static_cast<std::size_t>(j) * in], in * sizeof(float));
                NetInfer(n);
                std::memcpy(&obuf[static_cast<std::size_t>(j) * out], n.out_buf.data(), out * sizeof(float));
            }
            t1 = Clock::now();
            ph.Add("infer", Elapsed(t0, t1), m);
            const bool walk = d.decode == Decode::kWalk;
            t0 = Clock::now();
            for (int j = 0; j < m; ++j) {
                acc += static_cast<std::uint64_t>(NetDecode(n, d, &obuf[static_cast<std::size_t>(j) * out]));
            }
            t1 = Clock::now();
            ph.Add(walk ? "walk" : "decode", Elapsed(t0, t1), m);
            if (walk) { // the pack of a drawn mask (the last walk's; its cost does not depend on which mask it is)
                t0 = Clock::now();
                for (int j = 0; j < m; ++j) acc += static_cast<std::uint64_t>(NetPack(n, d));
                t1 = Clock::now();
                ph.Add("pack", Elapsed(t0, t1), m);
            }
        }
    } else if (a.kind == ArmKind::kTable || a.kind == ArmKind::kMaskTable) {
        std::vector<int> keys(static_cast<std::size_t>(inner));
        for (int b0 = 0; b0 < rows; b0 += inner) {
            const int m = std::min(inner, rows - b0);
            auto t0 = Clock::now();
            for (int j = 0; j < m; ++j) keys[static_cast<std::size_t>(j)] = KeyOfPose(d.poses[static_cast<std::size_t>(b0 + j)]);
            auto t1 = Clock::now();
            ph.Add("key", Elapsed(t0, t1), m);
            t0 = Clock::now();
            for (int j = 0; j < m; ++j) {
                const int col = LookupKey(a.table, keys[static_cast<std::size_t>(j)]);
                acc += static_cast<std::uint64_t>(col);
                if (a.kind == ArmKind::kMaskTable) {
                    acc += d.masks[static_cast<std::size_t>(col) * static_cast<std::size_t>(d.mask_width)];
                }
            }
            t1 = Clock::now();
            ph.Add("lookup", Elapsed(t0, t1), m);
        }
    } else { // served: one cold pass in frame order, every frame's path recorded
        a.cache.Reset();
        a.last_paths.assign(static_cast<std::size_t>(rows), 0);
        std::vector<int> keys(static_cast<std::size_t>(inner)), fines(static_cast<std::size_t>(inner));
        const std::size_t w = static_cast<std::size_t>(d.mask_width);
        Net& n = a.net;
        for (int b0 = 0; b0 < rows; b0 += inner) {
            const int m = std::min(inner, rows - b0);
            auto t0 = Clock::now();
            for (int j = 0; j < m; ++j) {
                const std::array<double, 4>& pose = d.poses[static_cast<std::size_t>(b0 + j)];
                keys[static_cast<std::size_t>(j)] = KeyOfPose(pose);
                fines[static_cast<std::size_t>(j)] = FineKeyOfPose(pose, d.fine_per_side);
            }
            auto t1 = Clock::now();
            ph.Add("key", Elapsed(t0, t1), m);
            double miss_ns = 0.0;
            t0 = Clock::now();
            for (int j = 0; j < m; ++j) {
                const Decision dec = Serve(a.table, d.state, a.cache, keys[static_cast<std::size_t>(j)],
                                           fines[static_cast<std::size_t>(j)], d.miss_cost_ns, d.budget_ns);
                a.last_paths[static_cast<std::size_t>(b0 + j)] = static_cast<std::uint8_t>(dec.path);
                if (dec.path == Path::kMiss) {
                    const auto m0 = Clock::now();
                    NetFeatures(n, d, b0 + j, n.in_buf.data());
                    const auto m1 = Clock::now();
                    NetInfer(n);
                    const auto m2 = Clock::now();
                    acc += static_cast<std::uint64_t>(NetDecode(n, d, n.out_buf.data()));
                    const auto m3 = Clock::now();
                    acc += static_cast<std::uint64_t>(NetPack(n, d));
                    std::memcpy(&a.pool[static_cast<std::size_t>(dec.slot) * w], n.mask.data(), w);
                    const auto m4 = Clock::now();
                    ph.Add("features", Elapsed(m0, m1), 1.0);
                    ph.Add("infer", Elapsed(m1, m2), 1.0);
                    ph.Add("walk", Elapsed(m2, m3), 1.0);
                    ph.Add("pack", Elapsed(m3, m4), 1.0);
                    miss_ns += Elapsed(m0, m4);
                } else if (dec.path == Path::kCache) {
                    acc += a.pool[static_cast<std::size_t>(dec.slot) * w];
                } else {
                    acc += d.masks[static_cast<std::size_t>(dec.row) * w];
                }
            }
            t1 = Clock::now();
            ph.Add("lookup", std::max(0.0, Elapsed(t0, t1) - miss_ns), m);
        }
        for (const char* p : { "features", "infer", "walk", "pack" }) ph.Add(p, 0.0, 0.0); // rows even with no miss
    }
    g_sink = g_sink + acc;
    return ph;
}

// ---------------------------------------------------------------------------------------------------------------------
// Self check (synthetic data is allowed here only: a unit check, not a measurement).
// ---------------------------------------------------------------------------------------------------------------------

bool SelfCheck(std::string& why) {
    if (CellOfDirection(1.0, 0.0, 0.0, kPerSide) != 10) { why = "cell of +x is not 10"; return false; }
    if (CellOfDirection(-1.0, 0.0, 0.0, kPerSide) != 26) { why = "cell of -x is not 26"; return false; }
    if (KeyOfPose({ 1.0, 0.0, 0.0, 1.0 }) != 31) { why = "key of +x, shell 1 is not 31"; return false; }
    if (KeyOfPose({ 1.0, 0.0, 0.0, 0.0 }) != 30) { why = "key of +x, shell 0 is not 30"; return false; }
    if (KeyOfPose({ 1.0, 0.0, 0.0, 5.0 }) != 32) { why = "key of +x, shell 5 is not 32"; return false; }
    if (FineKeyOfPose({ 1.0, 0.0, 0.0, 2.0 }, 64) != 6242) { why = "fine key of +x, shell 2 is not 6242"; return false; }

    const float argmax_in[3] = { 0.1f, 0.9f, 0.3f };
    if (DecodeArgmax(argmax_in, 3) != 1) { why = "argmax does not pick the max column"; return false; }
    const float at_tau[1] = { 0.0f };
    if (DecodeThreshold(at_tau, 1, 0.5) != 1) { why = "threshold must keep sigmoid == tau (>= tau)"; return false; }
    const float below_tau[1] = { -1.0f };
    if (DecodeThreshold(below_tau, 1, 0.5) != 0) { why = "threshold keeps a value below tau"; return false; }
    const float prob_in[2] = { 0.2f, 0.9f };
    if (DecodeProb(prob_in, 2, 0.5) != 1) { why = "prob decode must count the outputs >= tau (no sigmoid)"; return false; }

    // Features: camera (4, 0, 3) around rig 0 with unit radius 5 -> (0.8, 0, 0.6, log 1 = 0, 1).
    {
        const double cam[3] = { 4.0, 0.0, 3.0 };
        const double rig[3] = { 0.0, 0.0, 0.0 };
        float f[5];
        CameraFeatures(cam, rig, 5.0, f);
        if (std::fabs(f[0] - 0.8f) > 1e-6f || f[1] != 0.0f || std::fabs(f[2] - 0.6f) > 1e-6f || std::fabs(f[3]) > 1e-6f ||
            f[4] != 1.0f) {
            why = "camera features of (4, 0, 3), radius 5 are not (0.8, 0, 0.6, 0, 1)";
            return false;
        }
    }

    // Walk: node 0 -> (1, 2), node 1 leaf g0, node 2 -> (3, 4), node 3 leaf g1, node 4 leaf g2; g2 not removable.
    // p = (0.9, 0.2, 0.8, 0.9, 0.1), tau 0.5 -> drawn (0, 1, 1); the same case is in the Python tests.
    {
        Tree t;
        t.nodes = 5;
        t.groups = 3;
        t.left = { 1, -1, 3, -1, -1 };
        t.right = { 2, -1, 4, -1, -1 };
        t.group = { -1, 0, -1, 1, 2 };
        t.not_removable = { 0, 0, 1 };
        const float p[5] = { 0.9f, 0.2f, 0.8f, 0.9f, 0.1f };
        std::uint8_t tested[5];
        std::uint8_t mask[3];
        const int drawn = Walk(t, p, 0.5, tested, mask);
        if (drawn != 2 || mask[0] != 0 || mask[1] != 1 || mask[2] != 1) { why = "walk of the 5-node case is not (0,1,1)"; return false; }
        const float none[5] = { 0.1f, 0.9f, 0.9f, 0.9f, 0.9f };
        if (Walk(t, none, 0.5, tested, mask) != 1 || mask[2] != 1) { why = "a dropped root must keep only the non-removable"; return false; }
        std::int32_t ids[3];
        mask[0] = 1; mask[1] = 0; mask[2] = 1;
        if (Pack(mask, 3, ids) != 2 || ids[0] != 0 || ids[1] != 2) { why = "pack of (1,0,1) is not [0,2]"; return false; }
    }

    // Lookup with the constant fallback.
    KeyTable t;
    t.in_key_count = kKeyCount;
    t.entries.resize(static_cast<std::size_t>(kKeyCount) + 1);
    for (int k = 0; k < kKeyCount; ++k) t.entries[static_cast<std::size_t>(k)] = static_cast<std::int32_t>(k % 7);
    t.entries[5] = -1;
    t.entries.back() = 3;
    for (int k = 0; k < kKeyCount; ++k) {
        if (LookupKey(t, k) != ((k == 5) ? 3 : (k % 7))) { why = "lookup is wrong for key " + std::to_string(k); return false; }
    }

    // Served rule, the shared case (serve_core tests): keys (0, 1, 1, 2, 1), fine (10, 20, 20, 30, 21),
    // entries (0, 1, -1 | constant 2), states (0, 1, 1 | 0), one cache slot.
    {
        KeyTable st;
        st.in_key_count = 3;
        st.entries = { 0, 1, -1, 2 };
        const std::vector<std::int32_t> state = { 0, 1, 1, 0 };
        const int keys[5] = { 0, 1, 1, 2, 1 };
        const int fine[5] = { 10, 20, 20, 30, 21 };
        const Path want_a[5] = { Path::kTable, Path::kMiss, Path::kCache, Path::kFallback, Path::kFallback };
        const int rows_a[5] = { 0, -1, -1, 2, 1 };
        ServeCache c;
        c.Init(64, 1);
        for (int f = 0; f < 5; ++f) {
            const Decision dec = Serve(st, state, c, keys[f], fine[f], 100.0, 1000.0);
            if (dec.path != want_a[f] || (rows_a[f] >= 0 && dec.row != rows_a[f])) {
                why = "served rule (budget ok) is wrong at frame " + std::to_string(f);
                return false;
            }
        }
        c.Reset();
        if (c.used != 0 || c.slot_of_fine[20] != -1) { why = "cache reset left a slot"; return false; }
        const Path want_b[5] = { Path::kTable, Path::kFallback, Path::kFallback, Path::kFallback, Path::kFallback };
        for (int f = 0; f < 5; ++f) {
            if (Serve(st, state, c, keys[f], fine[f], 100.0, 50.0).path != want_b[f]) {
                why = "served rule (miss over budget) must fall back at frame " + std::to_string(f);
                return false;
            }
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

void ParseDecode(const std::string& s, Data& d) {
    if (s == "argmax") {
        d.decode = Decode::kArgmax;
        return;
    }
    const std::size_t c = s.find(':');
    if (c == std::string::npos) throw UsageError("bad --decode " + s);
    const std::string kind = s.substr(0, c);
    if (kind == "threshold") d.decode = Decode::kThreshold;
    else if (kind == "prob") d.decode = Decode::kProb;
    else if (kind == "walk") d.decode = Decode::kWalk;
    else throw UsageError("bad --decode " + s + " (want argmax, threshold:<tau>, prob:<tau> or walk:<tau>)");
    d.tau = ToD(s.substr(c + 1), "--decode");
}

int RunTool(const Options& o) {
    if (o.input.empty()) throw UsageError("--input is required");
    if (o.poses.empty()) throw UsageError("--poses is required");
    if (o.out_prefix.empty()) throw UsageError("--out is required (or use --self-check)");
    if (o.rows <= 0 || o.in_dim <= 0 || o.out_dim <= 0) throw UsageError("--rows, --in-dim and --out-dim must be > 0");
    if (o.warmup < 0 || o.repeats < 1 || o.inner < 1) throw UsageError("--warmup >= 0, --repeats >= 1, --inner >= 1");
    if (o.arm_args.empty()) throw UsageError("at least one --arm is required");
    if (o.fine_per_side < 1 || o.fine_per_side > 1024) throw UsageError("--fine-per-side must be 1..1024");
    if (o.cache_rows < 0) throw UsageError("--cache-rows must be >= 0");

    Data d;
    d.rows = static_cast<int>(o.rows);
    d.in_dim = static_cast<int>(o.in_dim);
    d.out_dim = static_cast<int>(o.out_dim);
    ParseDecode(o.decode, d);
    const std::size_t rows = static_cast<std::size_t>(d.rows);
    d.input = ReadBinary<float>(o.input, rows * static_cast<std::size_t>(d.in_dim), "input");
    if (!o.features.empty()) (void)ReadBinary<float>(o.features, rows * static_cast<std::size_t>(d.in_dim), "features");
    const std::vector<double> raw_poses = ReadBinary<double>(o.poses, rows * 4, "poses");
    d.poses.resize(rows);
    for (std::size_t r = 0; r < rows; ++r) {
        d.poses[r] = { raw_poses[4 * r], raw_poses[4 * r + 1], raw_poses[4 * r + 2], raw_poses[4 * r + 3] };
    }
    if (o.cameras.empty() != o.camera_features.empty()) throw UsageError("--cameras and --camera-features go together");
    if (!o.cameras.empty()) {
        if (d.in_dim != 5) throw UsageError("native camera features are 5 wide (--in-dim 5)");
        d.cameras = ReadBinary<double>(o.cameras, rows * 3, "cameras");
        std::vector<double> v;
        std::size_t pos = 0;
        const std::string& s = o.camera_features;
        while (pos <= s.size()) {
            const std::size_t comma = s.find(',', pos);
            v.push_back(ToD(s.substr(pos, comma == std::string::npos ? std::string::npos : comma - pos), "--camera-features"));
            if (comma == std::string::npos) break;
            pos = comma + 1;
        }
        if (v.size() != 4 || !(v[3] > 0.0)) throw UsageError("--camera-features wants rx,ry,rz,unit_radius (radius > 0)");
        d.rig[0] = v[0];
        d.rig[1] = v[1];
        d.rig[2] = v[2];
        d.unit_radius = v[3];
        d.native_features = true;
    }
    if (d.decode == Decode::kWalk) {
        if (o.tree.empty()) throw UsageError("--decode walk:<tau> needs --tree");
        d.tree = ReadTree(o.tree);
        if (d.tree.nodes != d.out_dim) throw UsageError("the tree's node count must equal --out-dim");
    }

    std::vector<ArmSpec> specs;
    for (const std::string& s : o.arm_args) {
        ArmSpec spec = ParseArm(s);
        for (const ArmSpec& prior : specs) {
            if (prior.name == spec.name) throw UsageError("duplicate arm name " + spec.name);
        }
        specs.push_back(spec);
    }
    bool has_every = false, has_mask = false, has_served = false, needs_q = false;
    for (const ArmSpec& spec : specs) {
        if (spec.kind == ArmKind::kEvery) {
            has_every = true;
            needs_q = needs_q || spec.net.quant;
        }
        if (spec.kind == ArmKind::kMaskTable || spec.kind == ArmKind::kServed) has_mask = true;
        if (spec.kind == ArmKind::kServed) has_served = true;
    }
    NetSpec served_net;
    if (has_served) {
        const std::string base = o.served_net.substr(0, o.served_net.find('@'));
        if (!ParseNetSpec(o.served_net, served_net) || (base != "every" && base != "every_q")) {
            throw UsageError("--served-net must be every@T or every_q@T");
        }
        needs_q = needs_q || served_net.quant;
        if (d.decode != Decode::kWalk || !d.native_features) {
            throw UsageError("a served arm needs --decode walk:<tau>, --tree and the native camera features");
        }
        if (o.state.empty() || !(o.miss_cost_ns >= 0.0) || !(o.miss_budget_ns >= 0.0)) {
            throw UsageError("a served arm needs --state, --miss-cost-ns and --miss-budget-ns");
        }
    }
    if ((has_every || has_served) && o.onnx.empty()) throw UsageError("--onnx is required for a network arm");
    if (needs_q && o.onnx_q.empty()) throw UsageError("an every_q arm needs --onnx-q");
    if (!o.output.empty() && !has_every) throw UsageError("--output needs an every arm");
    if (has_mask && (o.mask_rows.empty() || o.mask_width < 1)) {
        throw UsageError("a mask arm needs --mask-rows <file> and --mask-width G (G >= 1)");
    }
    if (!has_mask && (!o.mask_rows.empty() || o.mask_width >= 0)) throw UsageError("--mask-rows needs a mask arm");
    if (has_served && static_cast<long long>(d.tree.groups) != o.mask_width) throw UsageError("--mask-width must equal the tree's group count");

    if (has_mask) {
        d.mask_width = static_cast<int>(o.mask_width);
        std::size_t rows_k = 0;
        for (const ArmSpec& spec : specs) {
            if (spec.kind != ArmKind::kMaskTable && spec.kind != ArmKind::kServed) continue;
            const KeyTable kt = ReadKeyTable(spec.keys_path, -1);
            const std::size_t k = kt.entries.size();
            if (rows_k != 0 && k != rows_k) throw UsageError("mask arms disagree on the number of rows");
            for (const std::int32_t e : kt.entries) {
                if (e >= static_cast<std::int32_t>(k)) throw UsageError("mask table " + spec.keys_path + ": entry past its rows");
            }
            rows_k = k;
        }
        d.masks = ReadBinary<std::uint8_t>(o.mask_rows, rows_k * static_cast<std::size_t>(d.mask_width), "mask rows");
    }
    if (has_served) {
        d.state = ReadState(o.state);
        d.fine_per_side = o.fine_per_side;
        d.cache_rows = o.cache_rows;
        d.miss_cost_ns = o.miss_cost_ns;
        d.budget_ns = o.miss_budget_ns;
    }

    Ort::Env env(ORT_LOGGING_LEVEL_WARNING, "nosp_x132_bucket_lookup");
    Ort::MemoryInfo mem = Ort::MemoryInfo::CreateCpu(OrtArenaAllocator, OrtMemTypeDefault);
    const int fine_keys = kFaces * o.fine_per_side * o.fine_per_side * kBands;

    std::vector<Arm> arms;
    arms.reserve(specs.size());
    for (const ArmSpec& spec : specs) {
        Arm a;
        a.name = spec.name;
        a.kind = spec.kind;
        if (spec.kind == ArmKind::kEvery) {
            OpenNet(a.net, env, mem, spec.net.quant ? o.onnx_q : o.onnx, spec.net, d, o.spin);
        } else {
            a.table = ReadKeyTable(spec.keys_path, spec.kind == ArmKind::kTable ? d.out_dim : -1);
        }
        if (spec.kind == ArmKind::kServed) {
            if (a.table.entries.size() != d.state.size()) throw UsageError("--state must have the served keys file's K");
            OpenNet(a.net, env, mem, served_net.quant ? o.onnx_q : o.onnx, served_net, d, o.spin);
            a.cache.Init(fine_keys, d.cache_rows);
            a.pool.assign(static_cast<std::size_t>(d.cache_rows) * static_cast<std::size_t>(d.mask_width), 0);
        }
        arms.push_back(std::move(a));
    }

    for (int r = 0; r < o.warmup; ++r) { // warm sessions: untimed sweeps, arms in fixed order
        for (std::size_t i = 0; i < arms.size(); ++i) (void)Sweep(arms[i], i, d, o.inner, -1, nullptr);
    }

    std::mt19937_64 rng(o.order_seed);
    std::vector<QueryRow> log;
    std::vector<std::vector<double>> round_ns(arms.size());
    for (int r = 0; r < o.repeats; ++r) {
        const std::vector<std::size_t> order = split_arm_order(rng, arms.size());
        for (const std::size_t i : order) round_ns[i].push_back(Sweep(arms[i], i, d, o.inner, r, &log));
    }

    std::vector<PhaseSamples> phases;
    phases.reserve(arms.size());
    for (Arm& a : arms) phases.push_back(PhasePass(a, d, o.inner));

    if (!o.output.empty()) { // raw output of the first every arm, frame order
        std::size_t e = 0;
        while (arms[e].kind != ArmKind::kEvery) ++e;
        std::vector<float> dump;
        dump.reserve(rows * static_cast<std::size_t>(d.out_dim));
        for (int f = 0; f < d.rows; ++f) {
            (void)NetFrame(arms[e].net, d, f);
            dump.insert(dump.end(), arms[e].net.out_buf.begin(), arms[e].net.out_buf.end());
        }
        std::ofstream of(o.output, std::ios::binary);
        if (!of) throw std::runtime_error("cannot write " + o.output);
        of.write(reinterpret_cast<const char*>(dump.data()), static_cast<std::streamsize>(dump.size() * sizeof(float)));
        if (!of) throw std::runtime_error("short write to " + o.output);
    }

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
        f << "# ort graph_optimization=ENABLE_ALL inter_op_threads=1 execution=sequential allow_spinning=" << o.spin
          << " io=preallocated batch=1 decode=" << o.decode << " native_features=" << (d.native_features ? 1 : 0)
          << " fine_per_side=" << d.fine_per_side << " cache_rows=" << d.cache_rows << " miss_cost_ns=" << d.miss_cost_ns
          << " miss_budget_ns=" << d.budget_ns << '\n';
        f << "arm,kind,threads,quant,rounds,median_ns,mean_ns,min_ns,max_ns\n";
        for (std::size_t i = 0; i < arms.size(); ++i) {
            const std::vector<double>& v = round_ns[i];
            double sum = 0.0;
            for (const double x : v) sum += x;
            const double mean = v.empty() ? 0.0 : sum / static_cast<double>(v.size());
            const double mn = v.empty() ? 0.0 : *std::min_element(v.begin(), v.end());
            const double mx = v.empty() ? 0.0 : *std::max_element(v.begin(), v.end());
            medians[i] = Median(v);
            const bool net = arms[i].kind == ArmKind::kEvery || arms[i].kind == ArmKind::kServed;
            char buf[256];
            std::snprintf(buf, sizeof(buf), "%s,%s,%d,%s,%zu,%.3f,%.3f,%.3f,%.3f\n", arms[i].name.c_str(),
                          KindName(arms[i].kind), net ? arms[i].net.spec.threads : 0,
                          net ? (arms[i].net.spec.quant ? "int8" : "fp32") : "none", v.size(), medians[i], mean, mn, mx);
            f << buf;
        }
    }
    {
        std::ofstream f(o.out_prefix + "_phases.csv");
        if (!f) throw std::runtime_error("cannot write " + o.out_prefix + "_phases.csv");
        f << "arm,phase,blocks,median_ns_per_frame,mean_ns_per_frame,total_ns\n";
        for (std::size_t i = 0; i < arms.size(); ++i) {
            const PhaseSamples& p = phases[i];
            for (std::size_t k = 0; k < p.names.size(); ++k) {
                const std::vector<double>& v = p.per_frame_ns[k];
                double sum = 0.0;
                for (const double x : v) sum += x;
                char buf[256];
                std::snprintf(buf, sizeof(buf), "%s,%s,%zu,%.3f,%.3f,%.1f\n", arms[i].name.c_str(), p.names[k].c_str(),
                              v.size(), Median(v), v.empty() ? 0.0 : sum / static_cast<double>(v.size()), p.total_ns[k]);
                f << buf;
            }
        }
    }
    if (has_served) {
        std::ofstream f(o.out_prefix + "_paths.csv");
        if (!f) throw std::runtime_error("cannot write " + o.out_prefix + "_paths.csv");
        f << "arm,frame,path\n";
        for (const Arm& a : arms) {
            if (a.kind != ArmKind::kServed) continue;
            for (std::size_t fr = 0; fr < a.last_paths.size(); ++fr) {
                f << a.name << ',' << fr << ',' << PathName(static_cast<Path>(a.last_paths[fr])) << '\n';
            }
        }
    }
    for (std::size_t i = 0; i < arms.size(); ++i) std::printf("arm=%s median_ns=%.3f\n", arms[i].name.c_str(), medians[i]);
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
