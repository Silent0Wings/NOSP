// Idea 141 (calibrated selection with a fallback chain): the CPU decision-timing tool. It times, per view, each way of
// choosing a structure: the selector network through onnxruntime (one view per call, or one call over all views), a
// brute-force k-nearest vote, a direction x distance-band table lookup, and the constant answer. Ideas 142, 143 and 144
// call this tool by path. Plan: .ignore/implementation/plan_selection_calibrated_fallback.md. The file contracts are in
// playground/141_selection_calibrated_fallback/scripts/decision_timing.py (the Python side of every format below).
//
// STATUS: UNBUILT. Written 2026-11-16 (owner request) in a code-only round: no compile, no run. The main session must
// verify when building:
//   - it compiles as C++17 with MSVC /W4 (onnxruntime calls used: Ort::Env, Ort::SessionOptions with SetIntraOpNumThreads,
//     SetInterOpNumThreads, SetExecutionMode, SetGraphOptimizationLevel, AddFreeDimensionOverrideByName; Ort::Session;
//     Ort::MemoryInfo::CreateCpu; Ort::Value::CreateTensor<float>; Session::Run with pre-allocated outputs: the same
//     calls as playground/126_free_view_predictive_masks/cpp/src/x126_net.cpp, plus the three thread/shape options);
//   - --self-check prints "self-check OK";
//   - a real run writes <prefix>_summary.csv, <prefix>_phases.csv, <prefix>_frames.csv and, with --dump-answers,
//     <prefix>_answers_<arm>.i32.
//
// CONTRACT
//   --poses <file> --rows N                 float32, N x 4, row-major: dx, dy, dz (unit, target to eye), log radius
//   --arm name=net:<threads>                the network, one view per Run (batch 1), intra-op threads = <threads>
//   --arm name=netbatch:<threads>           the network, one Run over all N views; ns per view = time / N
//   --arm name=knn:<k>                      the k nearest of --knn-keys (squared distance over the 4 values), majority vote
//   --arm name=table                        the grid table lookup (--table); an entry of -1 gives --fallback
//   --arm name=single                       the constant answer --fallback (the timer's floor)
//   --onnx <file> --out-dim E [--in-name pose] [--out-name entrant_logits] [--temperature T]
//   --knn-keys <file> --knn-labels <file> --knn-rows M     float32 M x 4, int32 M
//   --table <file> --fallback <int>
//   [--warmup 5] [--repeats 20] [--inner 64] [--order-seed 1] [--dump-answers] --out <prefix>      or      --self-check
//   Exit codes: 0 success, 1 error (file, ONNX or self-check failure), 2 usage.
//
// TABLE FILE (little-endian): int32 per_side, int32 bands, int32 count (= 6 * per_side^2 * bands), bands - 1 float32
// log-radius edges (ascending), count int32 entries. key = cell * bands + band.
//   cell (idea 65's cell_index, playground/65_structure_bucket_table/scripts/table_core.py):
//     axis = argmax |d| (first maximum wins); negative = d[axis] < 0; u_axis = (axis + 1) % 3; v_axis = (axis + 2) % 3;
//     u = clip(floor((d[u_axis] / |d[axis]| + 1) * 0.5 * per_side), 0, per_side - 1), v likewise;
//     cell = (axis * 2 + negative) * per_side^2 + u * per_side + v.
//   band = the number of edges that are <= the view's log radius.
//   Every float32 read from a file is widened to double before the key is computed, as decision_timing.poses_from_f32
//   does, so the answers equal the Python lookup on the same file.
//
// NETWORK. Sessions are built once per thread count, before any timing (graph optimisation ORT_ENABLE_ALL, sequential
// execution, inter-op threads 1, the free dimension "batch" fixed to 1 or to N). The input and output tensors wrap
// buffers allocated once. The timed path of a net arm is: copy the view's 4 floats into the input buffer, Run, decode.
// The decode is the argmax of the logits; with --temperature it also computes the largest softmax(logits / T), the
// calibrated confidence (it feeds the sink only). The first Run of every session happens in the warm-up.
//
// TIMING. A round sweeps all N views once per arm, in chunks of --inner views; each chunk is timed with steady_clock and
// the round's ns per view is the chunk sum / N. Per round the arms run in a shuffled order (the only randomness, seeded
// by --order-seed). --warmup rounds per arm are not timed. The summary is the median, 10th and 90th percentile over the
// --repeats rounds. Phase clocks are not read in the timed loop: the phases CSV comes from one extra untimed-for-the-
// summary pass per arm (features: filling the input; lookup: key and entry, or the distance scan; infer: Run; decide:
// argmax, softmax or the vote).

#include <onnxruntime_cxx_api.h>

#include <algorithm>
#include <array>
#include <chrono>
#include <cmath>
#include <cstdint>
#include <cstdio>
#include <cstdlib>
#include <cstring>
#include <filesystem>
#include <fstream>
#include <memory>
#include <random>
#include <stdexcept>
#include <string>
#include <vector>

namespace {

constexpr int kFaces = 6;
constexpr int kPoseDim = 4;

using Clock = std::chrono::steady_clock;

double ElapsedNs(Clock::time_point a, Clock::time_point b) {
    return static_cast<double>(std::chrono::duration_cast<std::chrono::nanoseconds>(b - a).count());
}

// ---- files -----------------------------------------------------------------------------------------------------------

template <typename T>
std::vector<T> ReadBinary(const std::string& path, std::size_t count, const char* what) {
    std::ifstream in(std::filesystem::path(path), std::ios::binary | std::ios::ate);
    if (!in) throw std::runtime_error(std::string("cannot open ") + what + ": " + path);
    const std::streamoff size = in.tellg();
    if (size != static_cast<std::streamoff>(count * sizeof(T))) {
        throw std::runtime_error(std::string(what) + " " + path + ": " + std::to_string(static_cast<long long>(size)) +
                                 " bytes, expected " + std::to_string(count * sizeof(T)));
    }
    std::vector<T> data(count);
    in.seekg(0);
    in.read(reinterpret_cast<char*>(data.data()), size);
    if (!in) throw std::runtime_error(std::string("short read of ") + what + ": " + path);
    return data;
}

// ---- the grid table --------------------------------------------------------------------------------------------------

struct GridTable {
    int perSide = 0;
    int bands = 0;
    std::vector<float> edges;
    std::vector<std::int32_t> entries;
};

int CellIndex(const double d[3], int perSide) {
    int axis = 0;
    double dominant = std::fabs(d[0]);
    for (int a = 1; a < 3; ++a) {
        if (std::fabs(d[a]) > dominant) {  // strict: the first maximum wins, as numpy's argmax
            dominant = std::fabs(d[a]);
            axis = a;
        }
    }
    const int negative = d[axis] < 0.0 ? 1 : 0;
    const int uAxis = (axis + 1) % 3;
    const int vAxis = (axis + 2) % 3;
    auto coordinate = [&](int other) {
        if (!(dominant > 0.0)) return 0;  // a zero direction: numpy gives NaN, which clips to 0
        const double scaled = std::floor((d[other] / dominant + 1.0) * 0.5 * static_cast<double>(perSide));
        if (!(scaled > 0.0)) return 0;
        if (scaled > static_cast<double>(perSide - 1)) return perSide - 1;
        return static_cast<int>(scaled);
    };
    return (axis * 2 + negative) * perSide * perSide + coordinate(uAxis) * perSide + coordinate(vAxis);
}

int BandIndex(double logRadius, const std::vector<float>& edges) {
    int band = 0;
    for (float edge : edges) {
        if (static_cast<double>(edge) <= logRadius) ++band;  // np.searchsorted(edges, x, side="right")
    }
    return band;
}

int TableKey(const GridTable& table, const float* pose) {
    const double d[3] = { static_cast<double>(pose[0]), static_cast<double>(pose[1]), static_cast<double>(pose[2]) };
    return CellIndex(d, table.perSide) * table.bands + BandIndex(static_cast<double>(pose[3]), table.edges);
}

int TableAnswer(const GridTable& table, const float* pose, int fallback) {
    const std::int32_t entry = table.entries[static_cast<std::size_t>(TableKey(table, pose))];
    return entry >= 0 ? static_cast<int>(entry) : fallback;
}

GridTable LoadTable(const std::string& path) {
    std::ifstream in(std::filesystem::path(path), std::ios::binary | std::ios::ate);
    if (!in) throw std::runtime_error("cannot open table: " + path);
    const std::streamoff size = in.tellg();
    in.seekg(0);
    std::int32_t head[3] = { 0, 0, 0 };
    in.read(reinterpret_cast<char*>(head), sizeof(head));
    if (!in) throw std::runtime_error("table too short: " + path);
    GridTable table;
    table.perSide = head[0];
    table.bands = head[1];
    if (table.perSide < 1 || table.bands < 1 || head[2] != kFaces * table.perSide * table.perSide * table.bands) {
        throw std::runtime_error("table header is not per_side, bands, 6 * per_side^2 * bands: " + path);
    }
    const std::streamoff expected = static_cast<std::streamoff>(sizeof(head)) +
                                    static_cast<std::streamoff>(4) * (table.bands - 1) +
                                    static_cast<std::streamoff>(4) * head[2];
    if (size != expected) throw std::runtime_error("table size does not match its header: " + path);
    table.edges.resize(static_cast<std::size_t>(table.bands - 1));
    table.entries.resize(static_cast<std::size_t>(head[2]));
    if (!table.edges.empty()) {
        in.read(reinterpret_cast<char*>(table.edges.data()), static_cast<std::streamsize>(table.edges.size() * 4));
    }
    in.read(reinterpret_cast<char*>(table.entries.data()), static_cast<std::streamsize>(table.entries.size() * 4));
    if (!in) throw std::runtime_error("short read of table: " + path);
    for (std::size_t i = 1; i < table.edges.size(); ++i) {
        if (!(table.edges[i] > table.edges[i - 1])) throw std::runtime_error("table edges are not ascending: " + path);
    }
    for (std::int32_t entry : table.entries) {
        if (entry < -1) throw std::runtime_error("a table entry is below -1: " + path);
    }
    return table;
}

// ---- the k-nearest vote ----------------------------------------------------------------------------------------------

struct Knn {
    std::vector<float> keys;          // rows x 4
    std::vector<std::int32_t> labels; // rows
    int rows = 0;
};

// The k nearest keys of `query` (squared distance in double, summed in index order; an equal distance keeps the lower
// row), nearest first, written to `rows` (size k).
void KnnNearest(const Knn& index, const float* query, int k, std::vector<double>& dist, std::vector<int>& rows) {
    dist.assign(static_cast<std::size_t>(k), 0.0);
    rows.assign(static_cast<std::size_t>(k), -1);
    int held = 0;
    const double q[4] = { static_cast<double>(query[0]), static_cast<double>(query[1]), static_cast<double>(query[2]),
                          static_cast<double>(query[3]) };
    for (int r = 0; r < index.rows; ++r) {
        const float* key = &index.keys[static_cast<std::size_t>(r) * kPoseDim];
        double d2 = 0.0;
        for (int c = 0; c < kPoseDim; ++c) {
            const double diff = q[c] - static_cast<double>(key[c]);
            d2 += diff * diff;
        }
        if (held == k && !(d2 < dist[static_cast<std::size_t>(k - 1)])) continue;
        int at = held < k ? held : k - 1;
        while (at > 0 && d2 < dist[static_cast<std::size_t>(at - 1)]) {  // strict: an equal distance stays behind
            dist[static_cast<std::size_t>(at)] = dist[static_cast<std::size_t>(at - 1)];
            rows[static_cast<std::size_t>(at)] = rows[static_cast<std::size_t>(at - 1)];
            --at;
        }
        dist[static_cast<std::size_t>(at)] = d2;
        rows[static_cast<std::size_t>(at)] = r;
        if (held < k) ++held;
    }
}

// Majority vote of the neighbours' labels; a tie goes to the label whose first voter is nearest.
int KnnVote(const Knn& index, const std::vector<int>& rows) {
    int best = -1;
    int bestCount = 0;
    for (std::size_t i = 0; i < rows.size(); ++i) {
        const std::int32_t label = index.labels[static_cast<std::size_t>(rows[i])];
        int count = 0;
        for (std::size_t j = 0; j < rows.size(); ++j) {
            if (index.labels[static_cast<std::size_t>(rows[j])] == label) ++count;
        }
        if (count > bestCount) {  // strict: the first (nearest) label keeps a tie
            bestCount = count;
            best = static_cast<int>(label);
        }
    }
    return best;
}

// ---- the network -----------------------------------------------------------------------------------------------------

int ArgMax(const float* values, int count) {
    int best = 0;
    for (int i = 1; i < count; ++i) {
        if (values[i] > values[best]) best = i;  // strict: the first maximum wins, as numpy's argmax
    }
    return best;
}

// The largest softmax(logits / T): the calibrated confidence of the pick.
double TopProbability(const float* logits, int count, double temperature) {
    double top = static_cast<double>(logits[0]);
    for (int i = 1; i < count; ++i) top = std::max(top, static_cast<double>(logits[i]));
    double sum = 0.0;
    for (int i = 0; i < count; ++i) sum += std::exp((static_cast<double>(logits[i]) - top) / temperature);
    return 1.0 / sum;
}

class Net {
public:
    Net(Ort::Env& env, const std::string& onnx, const std::string& inName, const std::string& outName, int threads,
        std::int64_t batch, int outDim)
        : memory_(Ort::MemoryInfo::CreateCpu(OrtArenaAllocator, OrtMemTypeDefault)),
          inName_(inName), outName_(outName), batch_(batch), outDim_(outDim),
          input_(static_cast<std::size_t>(batch) * kPoseDim, 0.0f),
          output_(static_cast<std::size_t>(batch) * static_cast<std::size_t>(outDim), 0.0f) {
        Ort::SessionOptions options;
        options.SetIntraOpNumThreads(threads);
        options.SetInterOpNumThreads(1);
        options.SetExecutionMode(ExecutionMode::ORT_SEQUENTIAL);
        options.SetGraphOptimizationLevel(GraphOptimizationLevel::ORT_ENABLE_ALL);
        options.AddFreeDimensionOverrideByName("batch", batch);  // fixed shapes: idea 46 exports a free "batch" axis
        session_ = std::make_unique<Ort::Session>(env, std::filesystem::path(onnx).c_str(), options);
        const std::array<std::int64_t, 2> inShape = { batch, kPoseDim };
        const std::array<std::int64_t, 2> outShape = { batch, outDim };
        inTensor_ = Ort::Value::CreateTensor<float>(memory_, input_.data(), input_.size(), inShape.data(), inShape.size());
        outTensor_ = Ort::Value::CreateTensor<float>(memory_, output_.data(), output_.size(), outShape.data(),
                                                     outShape.size());
    }

    float* Input() { return input_.data(); }
    const float* Output() const { return output_.data(); }
    std::int64_t Batch() const { return batch_; }
    int OutDim() const { return outDim_; }

    void Run() {
        const char* inNames[] = { inName_.c_str() };
        const char* outNames[] = { outName_.c_str() };
        session_->Run(Ort::RunOptions{ nullptr }, inNames, &inTensor_, 1, outNames, &outTensor_, 1);
    }

private:
    Ort::MemoryInfo memory_;
    std::string inName_;
    std::string outName_;
    std::int64_t batch_;
    int outDim_;
    std::vector<float> input_;
    std::vector<float> output_;
    std::unique_ptr<Ort::Session> session_;
    Ort::Value inTensor_{ nullptr };
    Ort::Value outTensor_{ nullptr };
};

// ---- arms ------------------------------------------------------------------------------------------------------------

enum class Kind { Net, NetBatch, Knn, Table, Single };

struct Arm {
    std::string name;
    Kind kind = Kind::Single;
    int value = 0;  // threads (net, netbatch) or k (knn)
    std::unique_ptr<Net> net;
    std::vector<std::int32_t> answers;
    std::vector<double> roundNs;  // ns per view, one per timed round
    double phase[4] = { 0.0, 0.0, 0.0, 0.0 };  // features, lookup, infer, decide (ns, one pass over all rows)
};

const char* KindName(Kind kind) {
    switch (kind) {
        case Kind::Net: return "net";
        case Kind::NetBatch: return "netbatch";
        case Kind::Knn: return "knn";
        case Kind::Table: return "table";
        default: return "single";
    }
}

// "name=kind[:value]". Returns false on a malformed spec.
bool ParseArm(const std::string& text, Arm& arm) {
    const std::size_t eq = text.find('=');
    if (eq == std::string::npos || eq == 0 || eq + 1 >= text.size()) return false;
    arm.name = text.substr(0, eq);
    for (char c : arm.name) {
        const bool ok = (c >= 'a' && c <= 'z') || (c >= 'A' && c <= 'Z') || (c >= '0' && c <= '9') || c == '_' || c == '-';
        if (!ok) return false;  // the name becomes part of a file name
    }
    const std::string spec = text.substr(eq + 1);
    const std::size_t colon = spec.find(':');
    const std::string kind = spec.substr(0, colon);
    const std::string value = colon == std::string::npos ? std::string() : spec.substr(colon + 1);
    if (kind == "net") arm.kind = Kind::Net;
    else if (kind == "netbatch") arm.kind = Kind::NetBatch;
    else if (kind == "knn") arm.kind = Kind::Knn;
    else if (kind == "table") arm.kind = Kind::Table;
    else if (kind == "single") arm.kind = Kind::Single;
    else return false;
    const bool needsValue = arm.kind == Kind::Net || arm.kind == Kind::NetBatch || arm.kind == Kind::Knn;
    if (needsValue != !value.empty()) return false;
    if (needsValue) {
        char* end = nullptr;
        const long parsed = std::strtol(value.c_str(), &end, 10);
        if (end == value.c_str() || *end != '\0' || parsed < 1 || parsed > 1000000) return false;
        arm.value = static_cast<int>(parsed);
    }
    return true;
}

struct Inputs {
    std::vector<float> poses;  // rows x 4
    int rows = 0;
    const GridTable* table = nullptr;
    const Knn* knn = nullptr;
    int fallback = 0;
    bool hasTemperature = false;
    double temperature = 1.0;
};

double g_sink = 0.0;  // keeps the decode results alive

// One sweep of `arm` over the views [begin, end). With `phase` set, each phase is clocked (the profile pass).
void Sweep(Arm& arm, const Inputs& in, int begin, int end, bool phase, std::vector<double>& dist, std::vector<int>& near) {
    switch (arm.kind) {
        case Kind::Single:
            for (int i = begin; i < end; ++i) arm.answers[static_cast<std::size_t>(i)] = in.fallback;
            break;
        case Kind::Table: {
            const Clock::time_point t0 = phase ? Clock::now() : Clock::time_point();
            for (int i = begin; i < end; ++i) {
                arm.answers[static_cast<std::size_t>(i)] =
                    TableAnswer(*in.table, &in.poses[static_cast<std::size_t>(i) * kPoseDim], in.fallback);
            }
            if (phase) arm.phase[1] += ElapsedNs(t0, Clock::now());
            break;
        }
        case Kind::Knn:
            for (int i = begin; i < end; ++i) {
                const Clock::time_point t0 = phase ? Clock::now() : Clock::time_point();
                KnnNearest(*in.knn, &in.poses[static_cast<std::size_t>(i) * kPoseDim], arm.value, dist, near);
                const Clock::time_point t1 = phase ? Clock::now() : Clock::time_point();
                arm.answers[static_cast<std::size_t>(i)] = KnnVote(*in.knn, near);
                if (phase) {
                    arm.phase[1] += ElapsedNs(t0, t1);
                    arm.phase[3] += ElapsedNs(t1, Clock::now());
                }
            }
            break;
        case Kind::Net:
            for (int i = begin; i < end; ++i) {
                const Clock::time_point t0 = phase ? Clock::now() : Clock::time_point();
                std::memcpy(arm.net->Input(), &in.poses[static_cast<std::size_t>(i) * kPoseDim], kPoseDim * sizeof(float));
                const Clock::time_point t1 = phase ? Clock::now() : Clock::time_point();
                arm.net->Run();
                const Clock::time_point t2 = phase ? Clock::now() : Clock::time_point();
                arm.answers[static_cast<std::size_t>(i)] = ArgMax(arm.net->Output(), arm.net->OutDim());
                if (in.hasTemperature) g_sink += TopProbability(arm.net->Output(), arm.net->OutDim(), in.temperature);
                if (phase) {
                    arm.phase[0] += ElapsedNs(t0, t1);
                    arm.phase[2] += ElapsedNs(t1, t2);
                    arm.phase[3] += ElapsedNs(t2, Clock::now());
                }
            }
            break;
        case Kind::NetBatch: {
            // One Run over every view: `begin` and `end` are ignored, the caller sweeps the whole range once.
            const Clock::time_point t0 = phase ? Clock::now() : Clock::time_point();
            std::memcpy(arm.net->Input(), in.poses.data(), in.poses.size() * sizeof(float));
            const Clock::time_point t1 = phase ? Clock::now() : Clock::time_point();
            arm.net->Run();
            const Clock::time_point t2 = phase ? Clock::now() : Clock::time_point();
            for (int i = 0; i < in.rows; ++i) {
                const float* logits = arm.net->Output() + static_cast<std::size_t>(i) * static_cast<std::size_t>(arm.net->OutDim());
                arm.answers[static_cast<std::size_t>(i)] = ArgMax(logits, arm.net->OutDim());
                if (in.hasTemperature) g_sink += TopProbability(logits, arm.net->OutDim(), in.temperature);
            }
            if (phase) {
                arm.phase[0] += ElapsedNs(t0, t1);
                arm.phase[2] += ElapsedNs(t1, t2);
                arm.phase[3] += ElapsedNs(t2, Clock::now());
            }
            break;
        }
    }
}

// One round of one arm: ns per view. A warm-up round is the same call with its value discarded.
double Round(Arm& arm, const Inputs& in, int inner, std::vector<double>& dist, std::vector<int>& near) {
    double total = 0.0;
    if (arm.kind == Kind::NetBatch) {
        const Clock::time_point t0 = Clock::now();
        Sweep(arm, in, 0, in.rows, false, dist, near);
        total = ElapsedNs(t0, Clock::now());
    } else {
        for (int begin = 0; begin < in.rows; begin += inner) {
            const int end = std::min(in.rows, begin + inner);
            const Clock::time_point t0 = Clock::now();
            Sweep(arm, in, begin, end, false, dist, near);
            total += ElapsedNs(t0, Clock::now());
        }
    }
    return total / static_cast<double>(in.rows);
}

// Linear-interpolated percentile of a copy of `values` (numpy's default method), q in [0, 100].
double Percentile(std::vector<double> values, double q) {
    if (values.empty()) return 0.0;
    std::sort(values.begin(), values.end());
    const double position = q / 100.0 * static_cast<double>(values.size() - 1);
    const std::size_t low = static_cast<std::size_t>(std::floor(position));
    const std::size_t high = std::min(values.size() - 1, low + 1);
    const double part = position - static_cast<double>(low);
    return values[low] + (values[high] - values[low]) * part;
}

// Fisher-Yates with a fixed generator, so an order seed gives the same arm order on every platform.
void ShuffleOrder(std::vector<int>& order, std::mt19937_64& rng) {
    for (std::size_t i = order.size(); i > 1; --i) {
        const std::size_t j = static_cast<std::size_t>(rng() % i);
        std::swap(order[i - 1], order[j]);
    }
}

// ---- self-check ------------------------------------------------------------------------------------------------------

int SelfCheck() {
    int failures = 0;
    auto expect = [&](bool ok, const char* what) {
        if (!ok) {
            std::fprintf(stderr, "self-check FAILED: %s\n", what);
            ++failures;
        }
    };
    // Cells, per_side 4 (values worked from idea 65's formula).
    const double px[3] = { 1.0, 0.0, 0.0 };
    const double nx[3] = { -1.0, 0.0, 0.0 };
    const double py[3] = { 0.0, 1.0, 0.0 };
    const double nz[3] = { 0.5, 0.5, -0.9 };
    const double tie[3] = { 1.0, 1.0, 0.0 };
    const double zero[3] = { 0.0, 0.0, 0.0 };
    expect(CellIndex(px, 4) == 10, "cell of +x");
    expect(CellIndex(nx, 4) == 26, "cell of -x");
    expect(CellIndex(py, 4) == 42, "cell of +y");
    expect(CellIndex(nz, 4) == 95, "cell of (0.5, 0.5, -0.9)");
    expect(CellIndex(tie, 4) == 14, "cell of (1, 1, 0): first maximum wins, u clips to 3");
    expect(CellIndex(zero, 4) == 0, "cell of the zero direction");
    expect(CellIndex(px, 1) == 0 && CellIndex(nz, 1) == 5, "cells with one cell per face");
    // Bands.
    const std::vector<float> edges = { -0.25f, 1.0f };
    expect(BandIndex(-1.0, edges) == 0, "band below the first edge");
    expect(BandIndex(0.0, edges) == 1, "band between the edges");
    expect(BandIndex(1.0, edges) == 2, "band on an edge goes up");
    expect(BandIndex(2.0, edges) == 2, "band above the last edge");
    expect(BandIndex(5.0, std::vector<float>()) == 0, "a table with one band");
    // Table lookup with the fallback.
    GridTable table;
    table.perSide = 4;
    table.bands = 3;
    table.edges = edges;
    table.entries.assign(static_cast<std::size_t>(kFaces * 16 * 3), -1);
    table.entries[static_cast<std::size_t>(10 * 3 + 1)] = 2;
    const float hit[4] = { 1.0f, 0.0f, 0.0f, 0.0f };
    const float miss[4] = { 1.0f, 0.0f, 0.0f, 2.0f };
    expect(TableKey(table, hit) == 31, "key of +x in the middle band");
    expect(TableAnswer(table, hit, 7) == 2, "table hit");
    expect(TableAnswer(table, miss, 7) == 7, "table entry -1 gives the fallback");
    // The k-nearest vote.
    Knn knn;
    knn.rows = 5;
    knn.keys = { 0.0f, 0.0f, 0.0f, 0.0f,  1.0f, 0.0f, 0.0f, 0.0f,  0.0f, 1.0f, 0.0f, 0.0f,  5.0f, 5.0f, 5.0f, 5.0f,
                 1.0f, 0.0f, 0.0f, 0.0f };
    knn.labels = { 3, 1, 1, 2, 0 };
    std::vector<double> dist;
    std::vector<int> near;
    const float query[4] = { 0.1f, 0.0f, 0.0f, 0.0f };
    KnnNearest(knn, query, 3, dist, near);
    expect(near.size() == 3 && near[0] == 0 && near[1] == 1 && near[2] == 4, "3 nearest: an equal distance keeps the lower row");
    expect(KnnVote(knn, near) == 3, "vote: a three-way tie goes to the nearest label");
    KnnNearest(knn, query, 4, dist, near);
    expect(near[3] == 2 && KnnVote(knn, near) == 1, "vote: two votes beat one");
    KnnNearest(knn, query, 1, dist, near);
    expect(near[0] == 0 && KnnVote(knn, near) == 3, "k = 1 is the nearest key's label");
    // Decode.
    const float logits[4] = { 0.5f, 2.0f, 2.0f, -1.0f };
    expect(ArgMax(logits, 4) == 1, "argmax keeps the first maximum");
    const float flat[2] = { 1.0f, 1.0f };
    expect(std::fabs(TopProbability(flat, 2, 1.0) - 0.5) < 1e-12, "softmax of equal logits");
    const float sharp[2] = { 0.0f, 1.0f };
    expect(TopProbability(sharp, 2, 0.5) > TopProbability(sharp, 2, 2.0), "a lower temperature sharpens the confidence");
    // Arm specs.
    Arm arm;
    expect(ParseArm("a=net:4", arm) && arm.kind == Kind::Net && arm.value == 4, "arm net:4");
    expect(ParseArm("b=netbatch:1", arm) && arm.kind == Kind::NetBatch, "arm netbatch:1");
    expect(ParseArm("c=knn:5", arm) && arm.kind == Kind::Knn && arm.value == 5, "arm knn:5");
    expect(ParseArm("d=table", arm) && arm.kind == Kind::Table, "arm table");
    expect(ParseArm("e=single", arm) && arm.kind == Kind::Single, "arm single");
    expect(!ParseArm("net:4", arm) && !ParseArm("x=net", arm) && !ParseArm("x=table:2", arm) && !ParseArm("x=knn:0", arm) &&
           !ParseArm("x/y=table", arm) && !ParseArm("x=other", arm), "malformed arm specs are refused");
    // Percentiles.
    expect(std::fabs(Percentile({ 3.0, 1.0, 2.0 }, 50.0) - 2.0) < 1e-12, "median of three");
    expect(std::fabs(Percentile({ 1.0, 2.0, 3.0, 4.0 }, 50.0) - 2.5) < 1e-12, "median of four");
    expect(std::fabs(Percentile({ 0.0, 10.0 }, 10.0) - 1.0) < 1e-12, "10th percentile");
    // A sweep of the table, knn and single arms over two views (no network: a model file is needed for that path, so the
    // net arms are covered only by a real run and its answer parity check in the flow).
    Inputs in;
    in.poses = { 1.0f, 0.0f, 0.0f, 0.0f,  1.0f, 0.0f, 0.0f, 2.0f };
    in.rows = 2;
    in.table = &table;
    in.knn = &knn;
    in.fallback = 7;
    Arm tableArm;
    tableArm.kind = Kind::Table;
    tableArm.answers.assign(2, -9);
    Sweep(tableArm, in, 0, 2, true, dist, near);
    expect(tableArm.answers[0] == 2 && tableArm.answers[1] == 7, "table sweep answers");
    Arm singleArm;
    singleArm.answers.assign(2, -9);
    expect(Round(singleArm, in, 64, dist, near) >= 0.0 && singleArm.answers[0] == 7 && singleArm.answers[1] == 7,
           "single sweep answers");
    Arm knnArm;
    knnArm.kind = Kind::Knn;
    knnArm.value = 1;
    knnArm.answers.assign(2, -9);
    Sweep(knnArm, in, 0, 2, false, dist, near);
    expect(knnArm.answers[0] == 1 && knnArm.answers[1] == 1, "knn sweep answers (nearest key is row 1)");
    if (failures == 0) {
        std::printf("self-check OK\n");
        return 0;
    }
    return 1;
}

// ---- main ------------------------------------------------------------------------------------------------------------

struct Args {
    std::string poses, onnx, knnKeys, knnLabels, table, out;
    std::string inName = "pose";
    std::string outName = "entrant_logits";
    std::vector<std::string> arms;
    int rows = 0, outDim = 0, knnRows = 0, fallback = -1;
    int warmup = 5, repeats = 20, inner = 64;
    std::uint64_t orderSeed = 1;
    bool hasTemperature = false, hasFallback = false, dumpAnswers = false, selfCheck = false;
    double temperature = 1.0;
};

int Usage(const char* why) {
    std::fprintf(stderr, "nosp_x141_decision_timing: %s\n", why);
    std::fprintf(stderr,
                 "usage: --poses F --rows N --arm name=net:T|netbatch:T|knn:K|table|single ... [--onnx F --out-dim E "
                 "[--in-name S] [--out-name S] [--temperature T]] [--knn-keys F --knn-labels F --knn-rows M] "
                 "[--table F] [--fallback I] [--warmup 5] [--repeats 20] [--inner 64] [--order-seed 1] [--dump-answers] "
                 "--out PREFIX | --self-check\n");
    return 2;
}

bool ParseInt(const char* text, int& out) {
    char* end = nullptr;
    const long value = std::strtol(text, &end, 10);
    if (end == text || *end != '\0') return false;
    out = static_cast<int>(value);
    return true;
}

int Main(int argc, char** argv) {
    Args args;
    for (int i = 1; i < argc; ++i) {
        const std::string flag = argv[i];
        if (flag == "--self-check") { args.selfCheck = true; continue; }
        if (flag == "--dump-answers") { args.dumpAnswers = true; continue; }
        if (i + 1 >= argc) return Usage(("missing value of " + flag).c_str());
        const char* value = argv[++i];
        bool ok = true;
        if (flag == "--poses") args.poses = value;
        else if (flag == "--rows") ok = ParseInt(value, args.rows);
        else if (flag == "--arm") args.arms.emplace_back(value);
        else if (flag == "--onnx") args.onnx = value;
        else if (flag == "--in-name") args.inName = value;
        else if (flag == "--out-name") args.outName = value;
        else if (flag == "--out-dim") ok = ParseInt(value, args.outDim);
        else if (flag == "--temperature") {
            char* end = nullptr;
            args.temperature = std::strtod(value, &end);
            ok = end != value && *end == '\0' && args.temperature > 0.0 && std::isfinite(args.temperature);
            args.hasTemperature = true;
        }
        else if (flag == "--knn-keys") args.knnKeys = value;
        else if (flag == "--knn-labels") args.knnLabels = value;
        else if (flag == "--knn-rows") ok = ParseInt(value, args.knnRows);
        else if (flag == "--table") args.table = value;
        else if (flag == "--fallback") { ok = ParseInt(value, args.fallback); args.hasFallback = true; }
        else if (flag == "--warmup") ok = ParseInt(value, args.warmup);
        else if (flag == "--repeats") ok = ParseInt(value, args.repeats);
        else if (flag == "--inner") ok = ParseInt(value, args.inner);
        else if (flag == "--order-seed") {
            char* end = nullptr;
            args.orderSeed = std::strtoull(value, &end, 10);
            ok = end != value && *end == '\0';
        }
        else if (flag == "--out") args.out = value;
        else return Usage(("unknown flag " + flag).c_str());
        if (!ok) return Usage(("bad value of " + flag).c_str());
    }
    if (args.selfCheck) return SelfCheck();
    if (args.poses.empty() || args.rows < 1 || args.arms.empty() || args.out.empty()) {
        return Usage("--poses, --rows, --arm and --out are required");
    }
    if (args.warmup < 0 || args.repeats < 1 || args.inner < 1) return Usage("--warmup >= 0, --repeats >= 1, --inner >= 1");

    std::vector<Arm> arms(args.arms.size());
    bool needNet = false, needKnn = false, needTable = false, needFallback = false;
    for (std::size_t a = 0; a < args.arms.size(); ++a) {
        if (!ParseArm(args.arms[a], arms[a])) return Usage(("bad --arm " + args.arms[a]).c_str());
        for (std::size_t b = 0; b < a; ++b) {
            if (arms[b].name == arms[a].name) return Usage(("arm name used twice: " + arms[a].name).c_str());
        }
        needNet = needNet || arms[a].kind == Kind::Net || arms[a].kind == Kind::NetBatch;
        needKnn = needKnn || arms[a].kind == Kind::Knn;
        needTable = needTable || arms[a].kind == Kind::Table;
        needFallback = needFallback || arms[a].kind == Kind::Table || arms[a].kind == Kind::Single;
    }
    if (needNet && (args.onnx.empty() || args.outDim < 1)) return Usage("a net arm needs --onnx and --out-dim");
    if (needKnn && (args.knnKeys.empty() || args.knnLabels.empty() || args.knnRows < 1)) {
        return Usage("a knn arm needs --knn-keys, --knn-labels and --knn-rows");
    }
    if (needTable && args.table.empty()) return Usage("a table arm needs --table");
    if (needFallback && (!args.hasFallback || args.fallback < 0)) return Usage("a table or single arm needs --fallback >= 0");

    Inputs in;
    in.rows = args.rows;
    in.poses = ReadBinary<float>(args.poses, static_cast<std::size_t>(args.rows) * kPoseDim, "pose file");
    in.fallback = args.fallback;
    in.hasTemperature = args.hasTemperature;
    in.temperature = args.temperature;
    GridTable table;
    Knn knn;
    if (needTable) {
        table = LoadTable(args.table);
        in.table = &table;
    }
    if (needKnn) {
        knn.rows = args.knnRows;
        knn.keys = ReadBinary<float>(args.knnKeys, static_cast<std::size_t>(args.knnRows) * kPoseDim, "kNN key file");
        knn.labels = ReadBinary<std::int32_t>(args.knnLabels, static_cast<std::size_t>(args.knnRows), "kNN label file");
        for (std::int32_t label : knn.labels) {
            if (label < 0) throw std::runtime_error("a kNN label is negative");
        }
        for (const Arm& arm : arms) {
            if (arm.kind == Kind::Knn && arm.value > knn.rows) throw std::runtime_error("k is larger than the kNN index");
        }
        in.knn = &knn;
    }

    // Sessions are built here, once, before any timing.
    Ort::Env env(ORT_LOGGING_LEVEL_WARNING, "nosp_x141");
    for (Arm& arm : arms) {
        arm.answers.assign(static_cast<std::size_t>(args.rows), -1);
        if (arm.kind == Kind::Net) {
            arm.net = std::make_unique<Net>(env, args.onnx, args.inName, args.outName, arm.value, 1, args.outDim);
        } else if (arm.kind == Kind::NetBatch) {
            arm.net = std::make_unique<Net>(env, args.onnx, args.inName, args.outName, arm.value, args.rows, args.outDim);
        }
    }

    std::vector<double> dist;
    std::vector<int> near;
    for (Arm& arm : arms) {
        for (int w = 0; w < args.warmup; ++w) (void)Round(arm, in, args.inner, dist, near);
    }
    std::mt19937_64 rng(args.orderSeed);
    std::vector<int> order(arms.size());
    std::ofstream frames(std::filesystem::path(args.out + "_frames.csv"));
    if (!frames) throw std::runtime_error("cannot write " + args.out + "_frames.csv");
    frames << "round,position,arm,ns_per_view\n";
    for (int r = 0; r < args.repeats; ++r) {
        for (std::size_t a = 0; a < order.size(); ++a) order[a] = static_cast<int>(a);
        ShuffleOrder(order, rng);
        for (std::size_t position = 0; position < order.size(); ++position) {
            Arm& arm = arms[static_cast<std::size_t>(order[position])];
            const double ns = Round(arm, in, args.inner, dist, near);
            arm.roundNs.push_back(ns);
            frames << r << ',' << position << ',' << arm.name << ',' << ns << '\n';
        }
    }
    // The profile pass: one sweep per arm with the phase clocks on. It is not part of any summary value.
    for (Arm& arm : arms) Sweep(arm, in, 0, in.rows, true, dist, near);

    std::ofstream summary(std::filesystem::path(args.out + "_summary.csv"));
    if (!summary) throw std::runtime_error("cannot write " + args.out + "_summary.csv");
    summary << "arm,kind,threads,rows,rounds,median_ns_per_view,p10_ns_per_view,p90_ns_per_view\n";
    std::ofstream phases(std::filesystem::path(args.out + "_phases.csv"));
    if (!phases) throw std::runtime_error("cannot write " + args.out + "_phases.csv");
    phases << "arm,kind,threads,rows,features_ns,lookup_ns,infer_ns,decide_ns\n";
    for (const Arm& arm : arms) {
        const int threads = (arm.kind == Kind::Net || arm.kind == Kind::NetBatch) ? arm.value : 1;
        summary << arm.name << ',' << KindName(arm.kind) << ',' << threads << ',' << args.rows << ',' << arm.roundNs.size()
                << ',' << Percentile(arm.roundNs, 50.0) << ',' << Percentile(arm.roundNs, 10.0) << ','
                << Percentile(arm.roundNs, 90.0) << '\n';
        phases << arm.name << ',' << KindName(arm.kind) << ',' << threads << ',' << args.rows << ',' << arm.phase[0] << ','
               << arm.phase[1] << ',' << arm.phase[2] << ',' << arm.phase[3] << '\n';
        if (args.dumpAnswers) {
            std::ofstream answers(std::filesystem::path(args.out + "_answers_" + arm.name + ".i32"), std::ios::binary);
            if (!answers) throw std::runtime_error("cannot write the answers of arm " + arm.name);
            answers.write(reinterpret_cast<const char*>(arm.answers.data()),
                          static_cast<std::streamsize>(arm.answers.size() * sizeof(std::int32_t)));
        }
    }
    std::printf("nosp_x141_decision_timing: %zu arms, %d views, %d rounds (sink %.3f)\n", arms.size(), args.rows,
                args.repeats, g_sink);
    return 0;
}

}  // namespace

int main(int argc, char** argv) {
    try {
        return Main(argc, argv);
    } catch (const Ort::Exception& e) {
        std::fprintf(stderr, "nosp_x141_decision_timing: onnxruntime: %s\n", e.what());
    } catch (const std::exception& e) {
        std::fprintf(stderr, "nosp_x141_decision_timing: %s\n", e.what());
    }
    return 1;
}
