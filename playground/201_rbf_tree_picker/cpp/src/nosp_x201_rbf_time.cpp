// Idea 201: native timing of the radial basis tree picker, one pick per view, float32.
//
// Usage: nosp_x201_rbf_time --model rbf.bin --queries queries.bin --expect expect.csv --out PREFIX
//                           [--repeat N] [--top-m M]
//
// The model is written by scripts/rbf_core.py (write_rbf). The queries are idea 188's native_infer.py layout:
//   u32 n, u32 f (4), f32 feat[n*f], i32 shell[n], i32 table_index[n], f32 raw_dir[n*3], f32 raw_logr[n].
// The feat block is read but not compared: the native build recomputes the features from raw_dir (unit direction)
// and raw_logr (log radius), and that build is timed with the pick.
//
// Arms: rbf_full (every centre), rbf_top8 (the M centres with the largest log-weight; M = --top-m, default 8).
// Log-weight lw_k = -(angle/wa_k)^2 - ((logr - logr_k)/wr_k)^2 is computed for all K centres first.
//
// Timing: one untimed pass over the queries gives the picks; then 200 * repeat timed blocks of 256 consecutive pick
// calls (cycling over the queries), each block divided by 256. This matches idea 188's tool.
//
// Writes PREFIX_latency.csv (arm,queries,samples,p50_us,p95_us,mean_us) and PREFIX_picks.csv (arm,query,pick).
// Exit 0 when the run completes; the agreement of rbf_full with the expected picks (expect.csv: query,pick) is printed
// and checked by the flow (agreement minimum and ratio tolerance). Exit 1: usage or read error. The timed loop
// allocates nothing.

#define _CRT_SECURE_NO_WARNINGS
#include <algorithm>
#include <chrono>
#include <cmath>
#include <cstdint>
#include <cstdio>
#include <cstdlib>
#include <fstream>
#include <string>
#include <vector>

namespace {

struct Model {
    uint32_t K = 0;
    uint32_t P = 0;
    std::vector<int32_t> plane_ids;  // P
    std::vector<float> dir;          // K * 3, unit
    std::vector<float> logr;         // K
    std::vector<float> wa;           // K, radians
    std::vector<float> wr;           // K
    std::vector<float> cost;         // K * P, cost / SAH
};

struct Queries {
    uint32_t n = 0;
    uint32_t f = 0;
    std::vector<float> feat;           // n * f (read, not compared)
    std::vector<int32_t> shell;        // n
    std::vector<int32_t> table_index;  // n
    std::vector<float> raw_dir;        // n * 3
    std::vector<float> raw_logr;       // n
};

template <typename T>
bool read_block(std::FILE* fh, std::vector<T>& v, std::size_t count) {
    v.resize(count);
    return count == 0 || std::fread(v.data(), sizeof(T), count, fh) == count;
}

bool read_u32(std::FILE* fh, uint32_t& x) {
    return std::fread(&x, sizeof(x), 1, fh) == 1;
}

bool load_model(const std::string& path, Model& m) {
    std::FILE* fh = std::fopen(path.c_str(), "rb");
    if (!fh) return false;
    bool ok = read_u32(fh, m.K) && read_u32(fh, m.P) && m.K > 0 && m.P > 0;
    const std::size_t K = m.K;
    const std::size_t P = m.P;
    ok = ok && read_block(fh, m.plane_ids, P) && read_block(fh, m.dir, 3 * K) && read_block(fh, m.logr, K) &&
         read_block(fh, m.wa, K) && read_block(fh, m.wr, K) && read_block(fh, m.cost, K * P);
    std::fclose(fh);
    return ok;
}

bool load_queries(const std::string& path, Queries& q) {
    std::FILE* fh = std::fopen(path.c_str(), "rb");
    if (!fh) return false;
    bool ok = read_u32(fh, q.n) && read_u32(fh, q.f);
    const std::size_t n = q.n;
    ok = ok && read_block(fh, q.feat, n * q.f) && read_block(fh, q.shell, n) && read_block(fh, q.table_index, n) &&
         read_block(fh, q.raw_dir, 3 * n) && read_block(fh, q.raw_logr, n);
    std::fclose(fh);
    return ok && n > 0;
}

// Scratch space, allocated once before any timing.
struct Work {
    std::vector<float> lw;
    std::vector<float> y;
    std::vector<uint32_t> order;
    explicit Work(const Model& m) : lw(m.K), y(m.P), order(m.K) {}
};

// One pick: the native feature build (unit direction, log radius), the log-weights of all centres, the top-m centres
// by log-weight (top_m == 0 or >= K uses all), the blend, argmin. Ties go to the lowest plane index (lowest plane id).
int32_t pick_one(const Model& m, Work& w, const float* raw_dir, float logr, std::size_t top_m) {
    const std::size_t K = m.K;
    const std::size_t P = m.P;
    const float nx = raw_dir[0];
    const float ny = raw_dir[1];
    const float nz = raw_dir[2];
    const float norm = std::sqrt(nx * nx + ny * ny + nz * nz);
    const float inv = norm > 1e-12f ? 1.0f / norm : 0.0f;
    const float x = nx * inv;
    const float y = ny * inv;
    const float z = nz * inv;
    for (std::size_t k = 0; k < K; ++k) {
        const float* d = &m.dir[3 * k];
        const float dot = x * d[0] + y * d[1] + z * d[2];
        const float chord = std::sqrt(std::max(2.0f - 2.0f * dot, 1e-12f));
        const float ang = 2.0f * std::asin(std::min(chord * 0.5f, 1.0f));
        const float r = (logr - m.logr[k]) / m.wr[k];
        const float a = ang / m.wa[k];
        w.lw[k] = -(a * a + r * r);
        w.order[k] = static_cast<uint32_t>(k);
    }
    std::size_t use = K;
    if (top_m > 0 && top_m < K) {
        std::nth_element(w.order.begin(), w.order.begin() + static_cast<std::ptrdiff_t>(top_m - 1), w.order.end(),
                         [&w](uint32_t a, uint32_t b) { return w.lw[a] > w.lw[b]; });
        use = top_m;
    }
    float mx = -3.4e38f;
    for (std::size_t j = 0; j < use; ++j) mx = std::max(mx, w.lw[w.order[j]]);
    std::fill(w.y.begin(), w.y.end(), 0.0f);
    float total = 0.0f;
    for (std::size_t j = 0; j < use; ++j) {
        const std::size_t k = w.order[j];
        const float wt = std::exp(w.lw[k] - mx);
        total += wt;
        const float* c = &m.cost[k * P];
        for (std::size_t p = 0; p < P; ++p) w.y[p] += wt * c[p];
    }
    std::size_t best = 0;
    for (std::size_t p = 0; p < P; ++p) {
        w.y[p] /= total;
        if (w.y[p] < w.y[best]) best = p;
    }
    return m.plane_ids[best];
}

double percentile(std::vector<double> v, double p) {
    std::sort(v.begin(), v.end());
    std::size_t idx = static_cast<std::size_t>(std::ceil(p * static_cast<double>(v.size())));
    idx = idx == 0 ? 0 : std::min(idx - 1, v.size() - 1);
    return v[idx];
}

bool read_expect(const std::string& path, std::size_t n, std::vector<int32_t>& expect) {
    std::ifstream in(path);
    if (!in) return false;
    expect.assign(n, -1);
    std::string line;
    std::getline(in, line);  // header
    while (std::getline(in, line)) {
        unsigned long q = 0;
        int p = 0;
        if (std::sscanf(line.c_str(), "%lu,%d", &q, &p) != 2) continue;
        if (q < n) expect[q] = p;
    }
    for (int32_t e : expect) {
        if (e < 0) return false;
    }
    return true;
}

}  // namespace

int main(int argc, char** argv) {
    std::string model_path, queries_path, expect_path, out_prefix;
    std::size_t repeat = 3;
    std::size_t top_m = 8;
    for (int i = 1; i < argc; ++i) {
        const std::string a = argv[i];
        const bool has_value = i + 1 < argc;
        if (a == "--model" && has_value) model_path = argv[++i];
        else if (a == "--queries" && has_value) queries_path = argv[++i];
        else if (a == "--expect" && has_value) expect_path = argv[++i];
        else if (a == "--out" && has_value) out_prefix = argv[++i];
        else if (a == "--repeat" && has_value) repeat = std::strtoul(argv[++i], nullptr, 10);
        else if (a == "--top-m" && has_value) top_m = std::strtoul(argv[++i], nullptr, 10);
        else {
            std::fprintf(stderr, "usage: nosp_x201_rbf_time --model F --queries F --expect F --out PREFIX [--repeat N] "
                                 "[--top-m M]\n");
            return 1;
        }
    }
    if (model_path.empty() || queries_path.empty() || expect_path.empty() || out_prefix.empty() || repeat == 0) {
        std::fprintf(stderr, "nosp_x201_rbf_time: missing argument\n");
        return 1;
    }
    Model m;
    if (!load_model(model_path, m)) {
        std::fprintf(stderr, "nosp_x201_rbf_time: cannot read model %s\n", model_path.c_str());
        return 1;
    }
    Queries q;
    if (!load_queries(queries_path, q) || q.f != 4) {
        std::fprintf(stderr, "nosp_x201_rbf_time: cannot read 4-column queries %s\n", queries_path.c_str());
        return 1;
    }
    std::vector<int32_t> expect;
    if (!read_expect(expect_path, q.n, expect)) {
        std::fprintf(stderr, "nosp_x201_rbf_time: cannot read expected picks %s\n", expect_path.c_str());
        return 1;
    }

    Work w(m);
    const std::size_t n = q.n;
    constexpr std::size_t kBlock = 256;  // pick calls per timed block (idea 188's tool times blocks too)
    const std::size_t blocks = 200 * repeat;
    struct Arm {
        const char* name;
        std::size_t top;
        std::vector<int32_t> picks;
        std::vector<double> us;  // one sample per block, microseconds per call
    };
    Arm arms[2] = {{"rbf_full", 0, {}, {}}, {"rbf_top8", top_m, {}, {}}};
    volatile int32_t sink = 0;
    for (Arm& arm : arms) {
        arm.picks.assign(n, -1);
        for (std::size_t i = 0; i < n; ++i) {  // untimed pass: the picks, and the warm-up
            arm.picks[i] = pick_one(m, w, &q.raw_dir[3 * i], q.raw_logr[i], arm.top);
        }
        arm.us.reserve(blocks);
        std::size_t qi = 0;
        for (std::size_t bl = 0; bl < blocks; ++bl) {
            const auto t0 = std::chrono::steady_clock::now();
            for (std::size_t c = 0; c < kBlock; ++c) {
                sink = pick_one(m, w, &q.raw_dir[3 * qi], q.raw_logr[qi], arm.top);
                if (++qi == n) qi = 0;
            }
            const auto t1 = std::chrono::steady_clock::now();
            arm.us.push_back(std::chrono::duration<double, std::micro>(t1 - t0).count() / static_cast<double>(kBlock));
        }
    }

    const std::string lat_path = out_prefix + "_latency.csv";
    const std::string pick_path = out_prefix + "_picks.csv";
    std::FILE* lat = std::fopen(lat_path.c_str(), "w");
    std::FILE* pk = std::fopen(pick_path.c_str(), "w");
    if (!lat || !pk) {
        std::fprintf(stderr, "nosp_x201_rbf_time: cannot write %s\n", out_prefix.c_str());
        return 1;
    }
    std::fprintf(lat, "arm,queries,samples,p50_us,p95_us,mean_us\n");
    std::fprintf(pk, "arm,query,pick\n");
    for (const Arm& arm : arms) {
        double sum = 0.0;
        for (double v : arm.us) sum += v;
        std::fprintf(lat, "%s,%zu,%zu,%.6f,%.6f,%.6f\n", arm.name, n, arm.us.size(), percentile(arm.us, 0.50),
                     percentile(arm.us, 0.95), sum / static_cast<double>(arm.us.size()));
        for (std::size_t i = 0; i < n; ++i) std::fprintf(pk, "%s,%zu,%d\n", arm.name, i, arm.picks[i]);
    }
    std::fclose(lat);
    std::fclose(pk);

    std::size_t mismatch = 0;
    for (std::size_t i = 0; i < n; ++i) {
        if (arms[0].picks[i] != expect[i]) ++mismatch;
    }
    const double share = static_cast<double>(n - mismatch) / static_cast<double>(n);
    std::printf("nosp_x201_rbf_time: K=%u P=%u queries=%zu blocks=%zu; rbf_full mismatches vs expected: %zu; "
                "agreement share %.6f (sink %d)\n", m.K, m.P, n, blocks, mismatch, share, static_cast<int>(sink));
    return 0;
}
