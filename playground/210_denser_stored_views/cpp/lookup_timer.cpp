// Idea 210: the stored-view table lookup of idea 76 (fit_predict) in native code, one view at a time, timed on the CPU.
//
// The lookup scans the stored rows once (columns, so the compiler can use wide instructions), keeps the k nearest in a
// small sorted list, and under the same-shell rule visits only the rows of the query's shell.
// The table is prepared once by scripts/native_lookup.py (unit directions, log radius, shell ids, cost/SAH ratios, the
// pooled constants) and written as one little-endian file. This tool reads it, answers every query view with the same
// rule as idea 76's fit_predict (k nearest stored views, ties by position; inverse-distance weights; shrink by lam
// towards the pooled constant; lowest value wins, ties to the lowest plane id), and times the per-view lookup.
//
//   nosp_x210_lookup.exe <input.bin> <output.txt>
//
// Output: line 1 "picks p0 p1 ...", line 2 "median_ns_per_view X", line 3 "min_ns_per_view X", line 4 "repeats R".
// The warm-up pass is not timed. Exit 0 on success, 1 on a bad file.
#include <algorithm>
#include <chrono>
#include <cmath>
#include <cstdint>
#include <cstdio>
#include <limits>
#include <vector>

namespace {

const double kEps = 1e-9;  // idea 76's EPS

template <typename T>
bool ReadVec(std::FILE* f, std::vector<T>& v, std::size_t n) {
    v.resize(n);
    return n == 0 || std::fread(v.data(), sizeof(T), n, f) == n;
}

struct Table {
    std::int64_t n = 0, q = 0, planes = 0, k = 0, same_shell = 0, repeats = 0;
    double beta = 0.0, lam = 0.0;
    std::vector<double> fd, fl, ratio, cnst, qd, ql;
    std::vector<std::int64_t> shell_f, shell_q;
    std::vector<std::uint8_t> finite;
    // prepared once after the read (the store's own layout): direction columns, finite flags as 0.0 / 1.0, the constant
    // with 0 in place of +inf, and the stored rows of each shell
    std::vector<double> fx, fy, fz, finite_d, cnst_safe, cnst_ok;
    std::vector<std::vector<std::int32_t>> shell_rows;
};

struct Scratch {
    std::vector<double> d2, wsum, wv, best_d;
    std::vector<std::int32_t> best_j;
};

void Prepare(Table& t) {
    const std::size_t n = static_cast<std::size_t>(t.n), p = static_cast<std::size_t>(t.planes);
    t.fx.resize(n); t.fy.resize(n); t.fz.resize(n);
    for (std::size_t j = 0; j < n; ++j) {
        t.fx[j] = t.fd[3 * j]; t.fy[j] = t.fd[3 * j + 1]; t.fz[j] = t.fd[3 * j + 2];
    }
    t.finite_d.resize(n * p);
    for (std::size_t i = 0; i < n * p; ++i) t.finite_d[i] = t.finite[i] ? 1.0 : 0.0;
    t.cnst_safe.resize(p); t.cnst_ok.resize(p);
    for (std::size_t c = 0; c < p; ++c) {
        const bool ok = std::isfinite(t.cnst[c]);
        t.cnst_ok[c] = ok ? 1.0 : 0.0;
        t.cnst_safe[c] = ok ? t.cnst[c] : 0.0;
    }
    if (t.same_shell) {
        std::int64_t top = 0;
        for (std::size_t j = 0; j < n; ++j) top = std::max(top, t.shell_f[j]);
        t.shell_rows.assign(static_cast<std::size_t>(top) + 1, {});
        for (std::size_t j = 0; j < n; ++j)
            if (t.shell_f[j] >= 0) t.shell_rows[static_cast<std::size_t>(t.shell_f[j])].push_back(static_cast<std::int32_t>(j));
    }
}

// Keeps the kk nearest rows seen so far, nearest first; a row at an equal distance stays behind the earlier one (ties by
// position, as the stable sort of idea 76).
inline void Offer(Scratch& s, std::int64_t kk, std::int64_t& have, double d, std::int32_t j) {
    if (have == kk && !(d < s.best_d[kk - 1])) return;
    std::int64_t at = have < kk ? have : kk - 1;
    while (at > 0 && d < s.best_d[at - 1]) {
        s.best_d[at] = s.best_d[at - 1];
        s.best_j[at] = s.best_j[at - 1];
        --at;
    }
    s.best_d[at] = d;
    s.best_j[at] = j;
    if (have < kk) ++have;
}

int Lookup(const Table& t, std::int64_t qi, Scratch& s, int const_pick) {
    const double qx = t.qd[3 * qi], qy = t.qd[3 * qi + 1], qz = t.qd[3 * qi + 2];
    const double ql = t.ql[qi];
    const double w2 = t.beta * t.beta;
    const double inf = std::numeric_limits<double>::infinity();
    const std::int64_t kk = std::min(t.k, t.n);
    std::int64_t have = 0;
    if (t.same_shell) {
        // only the rows of the query's shell can carry weight: a row of another shell has distance inf and weight 0
        const std::int64_t sh = t.shell_q[qi];
        if (sh >= 0 && sh < static_cast<std::int64_t>(t.shell_rows.size())) {
            for (const std::int32_t j : t.shell_rows[static_cast<std::size_t>(sh)]) {
                const double a = qx - t.fx[j], b = qy - t.fy[j], c = qz - t.fz[j], l = ql - t.fl[j];
                double d = a * a + b * b + c * c;
                d = d + w2 * (l * l);
                Offer(s, kk, have, d, j);
            }
        }
    } else {
        const std::int64_t n = t.n;
        const double* fx = t.fx.data();
        const double* fy = t.fy.data();
        const double* fz = t.fz.data();
        const double* fl = t.fl.data();
        double* d2 = s.d2.data();
        for (std::int64_t j = 0; j < n; ++j) {
            const double a = qx - fx[j], b = qy - fy[j], c = qz - fz[j], l = ql - fl[j];
            const double d = a * a + b * b + c * c;
            d2[j] = d + w2 * (l * l);
        }
        for (std::int64_t j = 0; j < n; ++j) Offer(s, kk, have, d2[j], static_cast<std::int32_t>(j));
    }
    const std::int64_t planes = t.planes;
    double* wsum = s.wsum.data();
    double* wv = s.wv.data();
    for (std::int64_t c = 0; c < planes; ++c) { wsum[c] = 0.0; wv[c] = 0.0; }
    for (std::int64_t r = 0; r < have; ++r) {
        const double d = s.best_d[r];
        if (!std::isfinite(d)) continue;
        const double w = 1.0 / (std::sqrt(d) + kEps);
        const double* ratio = &t.ratio[static_cast<std::size_t>(s.best_j[r]) * static_cast<std::size_t>(planes)];
        const double* fin = &t.finite_d[static_cast<std::size_t>(s.best_j[r]) * static_cast<std::size_t>(planes)];
        for (std::int64_t c = 0; c < planes; ++c) {   // ratio is 0 where the cost is not finite
            wsum[c] += w * fin[c];
            wv[c] += w * ratio[c];
        }
    }
    int best = -1;
    double best_value = inf;
    if (t.lam > 0.0) {
        const double lam = t.lam;
        for (std::int64_t c = 0; c < planes; ++c) {
            if (!(wsum[c] > 0.0 || t.cnst_ok[c] != 0.0)) continue;
            const double value = (wv[c] + lam * t.cnst_safe[c]) / (wsum[c] + lam);
            if (value < best_value) { best_value = value; best = static_cast<int>(c); }
        }
    } else {
        for (std::int64_t c = 0; c < planes; ++c) {
            if (!(wsum[c] > 0.0)) continue;
            const double value = wv[c] / wsum[c];
            if (value < best_value) { best_value = value; best = static_cast<int>(c); }
        }
    }
    return best >= 0 ? best : const_pick;
}

}  // namespace

int main(int argc, char** argv) {
    if (argc != 3) {
        std::fprintf(stderr, "usage: nosp_x210_lookup <input.bin> <output.txt>\n");
        return 1;
    }
    std::FILE* f = std::fopen(argv[1], "rb");
    if (!f) {
        std::fprintf(stderr, "cannot open %s\n", argv[1]);
        return 1;
    }
    Table t;
    std::int64_t head[6];
    double par[2];
    bool ok = std::fread(head, sizeof(std::int64_t), 6, f) == 6 && std::fread(par, sizeof(double), 2, f) == 2;
    if (ok) {
        t.n = head[0]; t.q = head[1]; t.planes = head[2]; t.k = head[3]; t.same_shell = head[4]; t.repeats = head[5];
        t.beta = par[0]; t.lam = par[1];
        ok = t.n > 0 && t.q > 0 && t.planes > 0 && t.k > 0 && t.repeats > 0 && t.n < (1 << 30);
    }
    const std::size_t n = static_cast<std::size_t>(t.n), q = static_cast<std::size_t>(t.q), p = static_cast<std::size_t>(t.planes);
    ok = ok && ReadVec(f, t.fd, 3 * n) && ReadVec(f, t.fl, n) && ReadVec(f, t.shell_f, n) && ReadVec(f, t.ratio, n * p) &&
         ReadVec(f, t.finite, n * p) && ReadVec(f, t.cnst, p) && ReadVec(f, t.qd, 3 * q) && ReadVec(f, t.ql, q) &&
         ReadVec(f, t.shell_q, q);
    std::fclose(f);
    if (!ok) {
        std::fprintf(stderr, "bad input file %s\n", argv[1]);
        return 1;
    }
    int const_pick = 0;
    for (std::size_t c = 1; c < p; ++c)
        if (t.cnst[c] < t.cnst[const_pick]) const_pick = static_cast<int>(c);

    Prepare(t);
    Scratch s;
    const std::size_t kk = static_cast<std::size_t>(std::min(t.k, t.n));
    s.d2.resize(n); s.wsum.resize(p); s.wv.resize(p); s.best_d.resize(kk); s.best_j.resize(kk);
    std::vector<int> picks(q);
    for (std::size_t i = 0; i < q; ++i) picks[i] = Lookup(t, static_cast<std::int64_t>(i), s, const_pick);  // warm-up, untimed

    std::vector<double> ns(static_cast<std::size_t>(t.repeats));
    std::int64_t sink = 0;
    for (std::size_t r = 0; r < ns.size(); ++r) {
        const auto t0 = std::chrono::steady_clock::now();
        for (std::size_t i = 0; i < q; ++i) sink += Lookup(t, static_cast<std::int64_t>(i), s, const_pick);
        const auto t1 = std::chrono::steady_clock::now();
        ns[r] = std::chrono::duration<double, std::nano>(t1 - t0).count() / static_cast<double>(q);
    }
    std::sort(ns.begin(), ns.end());
    const std::size_t m = ns.size() / 2;
    const double median = ns.size() % 2 ? ns[m] : 0.5 * (ns[m - 1] + ns[m]);

    std::FILE* o = std::fopen(argv[2], "w");
    if (!o) {
        std::fprintf(stderr, "cannot write %s\n", argv[2]);
        return 1;
    }
    std::fprintf(o, "picks");
    for (int v : picks) std::fprintf(o, " %d", v);
    std::fprintf(o, "\nmedian_ns_per_view %.3f\nmin_ns_per_view %.3f\nrepeats %lld\nsink %lld\n", median, ns.front(),
                 static_cast<long long>(t.repeats), static_cast<long long>(sink));
    std::fclose(o);
    return 0;
}
