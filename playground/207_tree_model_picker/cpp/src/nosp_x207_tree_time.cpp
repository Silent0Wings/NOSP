// Idea 207: native timing of the tree-model picker, one pick per view, float32, single thread.
//
// Usage: nosp_x207_tree_time --arm rf_pick|rf_cost|gbt_pick|gbt_rerank --model F --queries F --out PREFIX
//                            [--repeat N] [--table F]      (--table is required for gbt_rerank)
//
// Model: the flat binary of scripts/tree_core.py (write_flat): magic "NX207TRE", u32 kind, trees, nodes, payload rows,
// payload width, features, outputs; then i32 root[T], i32 tree_class[T], i16 feature[N], f32 threshold[N], i32 left[N],
// i32 right[N], f32 payload[rows*width], i32 out_plane[M]. A leaf has feature -1, left = payload row.
// Stored-view table (gbt_rerank only): magic "NX207RRK", u32 stored rows, planes, i32 fixed plane, f32 dir[rows*3],
// f32 logr[rows], i32 label plane[rows], i32 axis[planes], f32 offset[planes].
// Queries: idea 188's native layout: u32 n, u32 f (4), f32 feat[n*f], i32 shell[n], i32 table[n], f32 raw_dir[n*3],
// f32 raw_logr[n]. Only raw_dir and raw_logr are used; the features are recomputed here.
//
// The view features and the walk are the same as tree_core.tree_features and leaf_rows. The re-rank arm searches the
// 8 nearest stored views (squared chord plus squared log-radius gap, ties to the lower index), de-duplicates their
// labels, adds the fixed plane, builds 15 pair features and picks the lowest summed prediction (ties to the lower slot).
//
// Timing: one untimed pass gives the picks. Then 200 * repeat timed blocks of 256 consecutive calls (cycling over the
// queries); each block divided by 256. The FEATURE BUILD is timed the same way (build-only calls, for re-rank the
// stored-view search and the pair features are part of the build); the full pick is timed too; the model evaluation is
// reported as the difference of the two p50s by the flow. The timed loops allocate nothing.
// Writes PREFIX_latency.csv (arm,queries,samples,build_p50_us,build_p95_us,p50_us,p95_us,mean_us) and PREFIX_picks.csv
// (arm,query,pick). Exit 0 when the run completes; 1 on usage or read error.

#define _CRT_SECURE_NO_WARNINGS
#include <algorithm>
#include <array>
#include <chrono>
#include <cmath>
#include <cstdint>
#include <cstdio>
#include <cstdlib>
#include <cstring>
#include <string>
#include <vector>

namespace {

constexpr std::uint32_t kNearest = 8;
constexpr std::uint32_t kMaxCand = 10;  // 8 proposals, the table's pick, the best fixed plane
constexpr std::uint32_t kViewF = 8;
constexpr std::uint32_t kPairF = 16;    // 8 view, 3 axis, offset, angle, gap, rank, is-the-table's-pick
constexpr std::size_t kBlock = 256;
constexpr float kInf = 3.4e38f;

struct Forest {
    std::uint32_t kind = 0, T = 0, N = 0, L = 0, C = 0, F = 0, M = 0;
    std::vector<std::int32_t> root, tree_class, left, right, out_plane;
    std::vector<std::int16_t> feature;
    std::vector<float> threshold, payload;
};

struct Table {
    std::uint32_t n = 0, planes = 0;
    std::int32_t fixed = -1;
    std::vector<float> dir, logr, offset;
    std::vector<std::int32_t> label, axis;
};

struct Queries {
    std::uint32_t n = 0;
    std::vector<float> raw_dir, raw_logr;
    std::vector<std::int32_t> tpick;  // the table's own pick per query (re-rank arm), read from --table-picks
};

bool load_picks(const std::string& path, Queries& q) {
    std::FILE* fh = std::fopen(path.c_str(), "rb");
    if (!fh) return false;
    q.tpick.resize(q.n);
    const bool ok = std::fread(q.tpick.data(), sizeof(std::int32_t), q.n, fh) == q.n;
    std::fclose(fh);
    return ok;
}

template <typename T>
bool read_vec(std::FILE* fh, std::vector<T>& v, std::size_t count) {
    v.resize(count);
    return count == 0 || std::fread(v.data(), sizeof(T), count, fh) == count;
}

bool read_u32s(std::FILE* fh, std::uint32_t* out, int count) {
    return std::fread(out, sizeof(std::uint32_t), static_cast<std::size_t>(count), fh) ==
           static_cast<std::size_t>(count);
}

bool load_forest(const std::string& path, Forest& m) {
    std::FILE* fh = std::fopen(path.c_str(), "rb");
    if (!fh) return false;
    char magic[8];
    bool ok = std::fread(magic, 1, 8, fh) == 8 && std::memcmp(magic, "NX207TRE", 8) == 0;
    std::uint32_t h[7] = {0, 0, 0, 0, 0, 0, 0};
    ok = ok && read_u32s(fh, h, 7);
    if (ok) {
        m.kind = h[0];
        m.T = h[1];
        m.N = h[2];
        m.L = h[3];
        m.C = h[4];
        m.F = h[5];
        m.M = h[6];
        ok = m.kind <= 3 && m.T > 0 && m.C > 0;
    }
    ok = ok && read_vec(fh, m.root, m.T) && read_vec(fh, m.tree_class, m.T) && read_vec(fh, m.feature, m.N) &&
         read_vec(fh, m.threshold, m.N) && read_vec(fh, m.left, m.N) && read_vec(fh, m.right, m.N) &&
         read_vec(fh, m.payload, static_cast<std::size_t>(m.L) * m.C) && read_vec(fh, m.out_plane, m.M);
    std::fclose(fh);
    return ok;
}

bool load_table(const std::string& path, Table& tb) {
    std::FILE* fh = std::fopen(path.c_str(), "rb");
    if (!fh) return false;
    char magic[8];
    bool ok = std::fread(magic, 1, 8, fh) == 8 && std::memcmp(magic, "NX207RRK", 8) == 0;
    std::uint32_t h[2] = {0, 0};
    std::int32_t fixed = -1;
    ok = ok && read_u32s(fh, h, 2) && std::fread(&fixed, sizeof(fixed), 1, fh) == 1;
    if (ok) {
        tb.n = h[0];
        tb.planes = h[1];
        tb.fixed = fixed;
        ok = tb.n >= 1;
    }
    ok = ok && read_vec(fh, tb.dir, 3 * static_cast<std::size_t>(tb.n)) && read_vec(fh, tb.logr, tb.n) &&
         read_vec(fh, tb.label, tb.n) && read_vec(fh, tb.axis, tb.planes) && read_vec(fh, tb.offset, tb.planes);
    std::fclose(fh);
    return ok;
}

bool load_queries(const std::string& path, Queries& q) {
    std::FILE* fh = std::fopen(path.c_str(), "rb");
    if (!fh) return false;
    std::uint32_t h[2] = {0, 0};
    bool ok = read_u32s(fh, h, 2) && h[1] == 4 && h[0] > 0;
    if (ok) {
        q.n = h[0];
        const std::size_t n = q.n;
        std::vector<float> feat;
        std::vector<std::int32_t> shell, table;
        ok = read_vec(fh, feat, 4 * n) && read_vec(fh, shell, n) && read_vec(fh, table, n) &&
             read_vec(fh, q.raw_dir, 3 * n) && read_vec(fh, q.raw_logr, n);
    }
    std::fclose(fh);
    return ok;
}

// Scratch space, allocated once before any timing.
struct Work {
    std::vector<float> acc;
    std::array<float, kNearest> bestd{};
    std::array<float, kNearest> bestdot{};
    std::array<std::int32_t, kNearest> bestj{};
    std::array<std::int32_t, kMaxCand> cand{};
    std::array<float, kMaxCand> ang{};
    std::array<float, kMaxCand> gap{};
    explicit Work(const Forest& m) : acc(m.M > 0 ? m.M : 1, 0.0f) {}
};

// tree_core.tree_features for one view: x, y, z, log radius, azimuth, elevation, sin azimuth, cos azimuth.
// Computed in double, then cast to float, as tree_features does.
inline void view_features(const float* d, float lr, float* out) {
    const double dx = d[0], dy = d[1], dz = d[2];
    const double norm = std::sqrt(dx * dx + dy * dy + dz * dz);
    const double inv = norm > 1e-12 ? 1.0 / norm : 0.0;
    const double x = dx * inv;
    const double y = dy * inv;
    const double z = dz * inv;
    const double az = std::atan2(z, x);
    const double el = std::asin(std::min(1.0, std::max(-1.0, y)));
    out[0] = static_cast<float>(x);
    out[1] = static_cast<float>(y);
    out[2] = static_cast<float>(z);
    out[3] = lr;
    out[4] = static_cast<float>(az);
    out[5] = static_cast<float>(el);
    out[6] = static_cast<float>(std::sin(az));
    out[7] = static_cast<float>(std::cos(az));
}

inline float angle_deg_from_dot(float dot) {
    const float chord = std::sqrt(std::max(2.0f - 2.0f * dot, 1e-12f));
    return 57.29577951308232f * 2.0f * std::asin(std::min(chord * 0.5f, 1.0f));
}

inline std::int32_t leaf_row(const Forest& m, std::uint32_t t, const float* x) {
    std::int32_t node = m.root[t];
    while (m.feature[node] >= 0) {
        node = (x[m.feature[node]] <= m.threshold[node]) ? m.left[node] : m.right[node];
    }
    return m.left[node];
}

// Classifier and regressor arms: accumulate the leaf payloads, then argmax (classifiers) or argmin (regressor).
std::int32_t pick_forest(const Forest& m, Work& w, const float* x) {
    float* acc = w.acc.data();
    const std::size_t M = m.M;
    if (m.kind == 2) {  // gbt_pick: raw class scores
        std::fill(acc, acc + M, 0.0f);
        for (std::uint32_t t = 0; t < m.T; ++t) {
            acc[m.tree_class[t]] += m.payload[static_cast<std::size_t>(leaf_row(m, t, x))];
        }
        std::size_t best = 0;
        for (std::size_t c = 1; c < M; ++c) {
            if (acc[c] > acc[best]) best = c;
        }
        return m.out_plane[best];
    }
    std::fill(acc, acc + M, 0.0f);  // rf_pick (vote fractions, argmax) and rf_cost (mean cost, argmin)
    for (std::uint32_t t = 0; t < m.T; ++t) {
        const float* p = &m.payload[static_cast<std::size_t>(leaf_row(m, t, x)) * m.C];
        for (std::size_t c = 0; c < M; ++c) acc[c] += p[c];
    }
    std::size_t best = 0;
    for (std::size_t c = 1; c < M; ++c) {
        if (m.kind == 0 ? acc[c] > acc[best] : acc[c] < acc[best]) best = c;
    }
    return m.out_plane[best];
}

// Re-rank arm. evaluate = false stops after the pair features (build-only timing); the return value is then a sink.
std::int32_t pick_rerank(const Forest& m, const Table& tb, Work& w, const float* vf, const float* qdir, float qlr,
                         std::int32_t tpick, bool evaluate) {
    const std::size_t n = tb.n;
    const std::size_t nn = std::min<std::size_t>(kNearest, n);
    for (std::size_t k = 0; k < kNearest; ++k) {
        w.bestd[k] = kInf;
        w.bestj[k] = -1;
        w.bestdot[k] = 0.0f;
    }
    for (std::size_t j = 0; j < n; ++j) {
        const float* sd = &tb.dir[3 * j];
        const float dot = qdir[0] * sd[0] + qdir[1] * sd[1] + qdir[2] * sd[2];
        const float dl = qlr - tb.logr[j];
        const float d2 = (2.0f - 2.0f * dot) + dl * dl;
        if (!(d2 < w.bestd[kNearest - 1])) continue;
        std::size_t pos = kNearest - 1;
        while (pos > 0 && d2 < w.bestd[pos - 1]) {
            w.bestd[pos] = w.bestd[pos - 1];
            w.bestj[pos] = w.bestj[pos - 1];
            w.bestdot[pos] = w.bestdot[pos - 1];
            --pos;
        }
        w.bestd[pos] = d2;
        w.bestj[pos] = static_cast<std::int32_t>(j);
        w.bestdot[pos] = dot;
    }
    std::size_t cnt = 0;
    for (std::size_t k = 0; k < nn; ++k) {
        const std::int32_t p = tb.label[static_cast<std::size_t>(w.bestj[k])];
        bool seen = false;
        for (std::size_t c = 0; c < cnt; ++c) seen = seen || (w.cand[c] == p);
        if (seen) continue;
        const std::size_t j = static_cast<std::size_t>(w.bestj[k]);
        w.cand[cnt] = p;
        w.ang[cnt] = angle_deg_from_dot(w.bestdot[k]);
        w.gap[cnt] = std::fabs(qlr - tb.logr[j]);
        ++cnt;
    }
    if (tpick >= 0) {  // the table's own pick, after the proposals (as propose_candidates does)
        bool tseen = false;
        for (std::size_t c = 0; c < cnt; ++c) tseen = tseen || (w.cand[c] == tpick);
        if (!tseen) {
            const std::size_t j = static_cast<std::size_t>(w.bestj[0]);
            w.cand[cnt] = tpick;
            w.ang[cnt] = angle_deg_from_dot(w.bestdot[0]);
            w.gap[cnt] = std::fabs(qlr - tb.logr[j]);
            ++cnt;
        }
    }
    bool fixed_seen = false;
    for (std::size_t c = 0; c < cnt; ++c) fixed_seen = fixed_seen || (w.cand[c] == tb.fixed);
    if (!fixed_seen) {
        const std::size_t j = static_cast<std::size_t>(w.bestj[0]);
        w.cand[cnt] = tb.fixed;
        w.ang[cnt] = angle_deg_from_dot(w.bestdot[0]);
        w.gap[cnt] = std::fabs(qlr - tb.logr[j]);
        ++cnt;
    }
    float px[kPairF];
    for (std::size_t k = 0; k < kViewF; ++k) px[k] = vf[k];
    float best_score = kInf;
    std::int32_t best_plane = w.cand[0];
    float sink = 0.0f;
    for (std::size_t c = 0; c < cnt; ++c) {
        const std::int32_t p = w.cand[c];
        const std::int32_t a = tb.axis[static_cast<std::size_t>(p)];
        px[8] = a == 0 ? 1.0f : 0.0f;
        px[9] = a == 1 ? 1.0f : 0.0f;
        px[10] = a == 2 ? 1.0f : 0.0f;
        px[11] = tb.offset[static_cast<std::size_t>(p)];
        px[12] = w.ang[c];
        px[13] = w.gap[c];
        px[14] = static_cast<float>(c);
        px[15] = p == tpick ? 1.0f : 0.0f;
        if (!evaluate) {
            sink += px[11] + px[12] + px[13];
            continue;
        }
        float score = 0.0f;
        for (std::uint32_t t = 0; t < m.T; ++t) score += m.payload[static_cast<std::size_t>(leaf_row(m, t, px))];
        if (score < best_score) {
            best_score = score;
            best_plane = p;
        }
    }
    if (!evaluate) return static_cast<std::int32_t>(sink) + static_cast<std::int32_t>(cnt);
    return best_plane;
}

std::int32_t run_pick(bool rerank, const Forest& m, const Table* tb, Work& w, const Queries& q, std::size_t i,
                      bool evaluate) {
    const float* d = &q.raw_dir[3 * i];
    const float lr = q.raw_logr[i];
    float vf[kViewF];
    view_features(d, lr, vf);
    if (rerank) {
        const float u[3] = {vf[0], vf[1], vf[2]};  // unit direction, the same one the stored dots use
        return pick_rerank(m, *tb, w, vf, u, lr, q.tpick[i], evaluate);
    }
    if (!evaluate) return static_cast<std::int32_t>(vf[0] * 1000.0f + vf[4] * 100.0f);
    return pick_forest(m, w, vf);
}

double percentile(std::vector<double> v, double p) {
    std::sort(v.begin(), v.end());
    std::size_t idx = static_cast<std::size_t>(std::ceil(p * static_cast<double>(v.size())));
    idx = idx == 0 ? 0 : std::min(idx - 1, v.size() - 1);
    return v[idx];
}

}  // namespace

int main(int argc, char** argv) {
    std::string arm, model_path, queries_path, table_path, picks_path, out_prefix;
    std::size_t repeat = 3;
    for (int i = 1; i < argc; ++i) {
        const std::string a = argv[i];
        const bool has_value = i + 1 < argc;
        if (a == "--arm" && has_value) arm = argv[++i];
        else if (a == "--model" && has_value) model_path = argv[++i];
        else if (a == "--queries" && has_value) queries_path = argv[++i];
        else if (a == "--table" && has_value) table_path = argv[++i];
        else if (a == "--table-picks" && has_value) picks_path = argv[++i];
        else if (a == "--out" && has_value) out_prefix = argv[++i];
        else if (a == "--repeat" && has_value) repeat = std::strtoul(argv[++i], nullptr, 10);
        else {
            std::fprintf(stderr, "usage: nosp_x207_tree_time --arm A --model F --queries F --out PREFIX [--repeat N] "
                                 "[--table F]\n");
            return 1;
        }
    }
    const bool known_arm = arm == "rf_pick" || arm == "rf_cost" || arm == "gbt_pick" || arm == "gbt_rerank";
    if (!known_arm || model_path.empty() || queries_path.empty() || out_prefix.empty() || repeat == 0) {
        std::fprintf(stderr, "nosp_x207_tree_time: missing or unknown argument\n");
        return 1;
    }
    Forest m;
    if (!load_forest(model_path, m)) {
        std::fprintf(stderr, "nosp_x207_tree_time: cannot read model %s\n", model_path.c_str());
        return 1;
    }
    const bool rerank = arm == "gbt_rerank";
    if ((m.kind == 3) != rerank) {
        std::fprintf(stderr, "nosp_x207_tree_time: model kind %u does not match arm %s\n", m.kind, arm.c_str());
        return 1;
    }
    Table tb;
    if (rerank && (table_path.empty() || !load_table(table_path, tb))) {
        std::fprintf(stderr, "nosp_x207_tree_time: gbt_rerank needs a readable --table\n");
        return 1;
    }
    Queries q;
    if (!load_queries(queries_path, q)) {
        std::fprintf(stderr, "nosp_x207_tree_time: cannot read 4-column queries %s\n", queries_path.c_str());
        return 1;
    }
    if (rerank && (picks_path.empty() || !load_picks(picks_path, q))) {
        std::fprintf(stderr, "nosp_x207_tree_time: gbt_rerank needs a readable --table-picks of %u entries\n", q.n);
        return 1;
    }

    Work w(m);
    const Table* tbp = rerank ? &tb : nullptr;
    const std::size_t n = q.n;
    const std::size_t blocks = 200 * repeat;
    std::vector<std::int32_t> picks(n, -1);
    for (std::size_t i = 0; i < n; ++i) picks[i] = run_pick(rerank, m, tbp, w, q, i, true);  // untimed pass

    volatile std::int32_t sink = 0;
    std::vector<double> build_us, full_us;
    build_us.reserve(blocks);
    full_us.reserve(blocks);
    std::size_t qi = 0;
    for (int pass = 0; pass < 2; ++pass) {  // pass 0 builds the build-only samples, pass 1 the full pick
        const bool evaluate = pass == 1;
        std::vector<double>& out = evaluate ? full_us : build_us;
        for (std::size_t bl = 0; bl < blocks; ++bl) {
            const auto t0 = std::chrono::steady_clock::now();
            for (std::size_t c = 0; c < kBlock; ++c) {
                sink = run_pick(rerank, m, tbp, w, q, qi, evaluate);
                if (++qi == n) qi = 0;
            }
            const auto t1 = std::chrono::steady_clock::now();
            out.push_back(std::chrono::duration<double, std::micro>(t1 - t0).count() / static_cast<double>(kBlock));
        }
    }

    const std::string lat_path = out_prefix + "_latency.csv";
    const std::string pick_path = out_prefix + "_picks.csv";
    std::FILE* lat = std::fopen(lat_path.c_str(), "w");
    std::FILE* pk = std::fopen(pick_path.c_str(), "w");
    if (!lat || !pk) {
        std::fprintf(stderr, "nosp_x207_tree_time: cannot write %s\n", out_prefix.c_str());
        return 1;
    }
    double sum = 0.0;
    for (double v : full_us) sum += v;
    std::fprintf(lat, "arm,queries,samples,build_p50_us,build_p95_us,p50_us,p95_us,mean_us\n");
    std::fprintf(lat, "%s,%zu,%zu,%.6f,%.6f,%.6f,%.6f,%.6f\n", arm.c_str(), n, full_us.size(),
                 percentile(build_us, 0.50), percentile(build_us, 0.95), percentile(full_us, 0.50),
                 percentile(full_us, 0.95), sum / static_cast<double>(full_us.size()));
    std::fprintf(pk, "arm,query,pick\n");
    for (std::size_t i = 0; i < n; ++i) std::fprintf(pk, "%s,%zu,%d\n", arm.c_str(), i, picks[i]);
    std::fclose(lat);
    std::fclose(pk);
    std::printf("nosp_x207_tree_time: arm %s kind %u trees %u nodes %u queries %zu blocks %zu; p50 %.3f us "
                "(build %.3f us) (sink %d)\n", arm.c_str(), m.kind, m.T, m.N, n, blocks, percentile(full_us, 0.5),
                percentile(build_us, 0.5), static_cast<int>(sink));
    return 0;
}
