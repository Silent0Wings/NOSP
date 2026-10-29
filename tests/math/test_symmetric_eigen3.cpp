// core-geometry-math `covariance-3x3` (+ degenerate cases): property tests for
// the ONE symmetric 3x3 eigen-solver, nosp::spatial::detail::SymmetricEigen3
// (include/nosp/spatial/SymmetricEigen3.hpp), which PCAOrientedIndex,
// SplitFamily (ComputePcaFrame) and MeshDescriptor share. It had no direct test.
//
//   - random symmetric matrices: A == V diag(eval) V^T, V orthonormal,
//     eigenvalues descending, A v_k == eval_k v_k;
//   - repeated eigenvalues: identity, diag(2, 2, 1), all-zero matrix;
//   - covariance of coplanar points: smallest eigenvalue ~ 0, its eigenvector
//     is the plane normal; of colinear points: two eigenvalues ~ 0 and the
//     leading eigenvector is the line direction;
//   - NaN input: the solve returns (bounded sweeps), no hang.
//
// Tolerances are relative to the matrix scale (max |a_ij|), in double.

#include "nosp/spatial/SymmetricEigen3.hpp"

#include <algorithm>
#include <cmath>
#include <cstdio>
#include <limits>
#include <random>

namespace {

int g_failures = 0;
int g_checks = 0;

#define CHECK(cond)                                                              \
    do {                                                                         \
        ++g_checks;                                                              \
        if (!(cond)) {                                                           \
            ++g_failures;                                                        \
            std::fprintf(stderr, "FAIL %s:%d: %s\n", __FILE__, __LINE__, #cond); \
        }                                                                        \
    } while (0)

using nosp::spatial::detail::SymmetricEigen3;

struct Solved {
    double a[3][3];     // input (kept, the solver overwrites its argument)
    double eval[3];
    double evec[3][3];  // eigenvectors are the COLUMNS
};

Solved Solve(const double in[3][3]) {
    Solved s{};
    double work[3][3];
    for (int r = 0; r < 3; ++r) {
        for (int c = 0; c < 3; ++c) {
            s.a[r][c] = in[r][c];
            work[r][c] = in[r][c];
        }
    }
    SymmetricEigen3(work, s.eval, s.evec);
    return s;
}

double Scale(const double a[3][3]) {
    double m = 0.0;
    for (int r = 0; r < 3; ++r) {
        for (int c = 0; c < 3; ++c) m = std::max(m, std::abs(a[r][c]));
    }
    return m;
}

/// Descending order, orthonormal columns, A v = lambda v and A = V L V^T.
void CheckDecomposition(const Solved& s, double tol) {
    const double scale = std::max(Scale(s.a), 1e-300);
    CHECK(s.eval[0] >= s.eval[1] && s.eval[1] >= s.eval[2]);
    for (int i = 0; i < 3; ++i) {
        for (int j = 0; j < 3; ++j) {
            double dot = 0.0;
            for (int r = 0; r < 3; ++r) dot += s.evec[r][i] * s.evec[r][j];
            CHECK(std::abs(dot - (i == j ? 1.0 : 0.0)) < 1e-12);
        }
    }
    for (int k = 0; k < 3; ++k) {
        for (int r = 0; r < 3; ++r) {
            double av = 0.0;
            for (int c = 0; c < 3; ++c) av += s.a[r][c] * s.evec[c][k];
            CHECK(std::abs(av - s.eval[k] * s.evec[r][k]) < tol * scale);
        }
    }
    for (int r = 0; r < 3; ++r) {
        for (int c = 0; c < 3; ++c) {
            double rec = 0.0;
            for (int k = 0; k < 3; ++k) rec += s.evec[r][k] * s.eval[k] * s.evec[c][k];
            CHECK(std::abs(rec - s.a[r][c]) < tol * scale);
        }
    }
}

void TestRandomSymmetric() {
    std::mt19937 rng(20261028u);
    std::uniform_real_distribution<double> u(-1.0, 1.0);
    std::uniform_int_distribution<int> e(-6, 6);
    for (int n = 0; n < 2000; ++n) {
        const double mag = std::pow(10.0, e(rng)); // scene scales from 1e-6 to 1e6
        double a[3][3];
        for (int r = 0; r < 3; ++r) {
            for (int c = r; c < 3; ++c) a[r][c] = a[c][r] = mag * u(rng);
        }
        CheckDecomposition(Solve(a), 1e-10);
    }
}

void TestRepeatedEigenvalues() {
    const double id[3][3] = { { 1, 0, 0 }, { 0, 1, 0 }, { 0, 0, 1 } };
    const Solved i = Solve(id);
    CHECK(i.eval[0] == 1.0 && i.eval[1] == 1.0 && i.eval[2] == 1.0);
    CheckDecomposition(i, 1e-12);

    const double d[3][3] = { { 2, 0, 0 }, { 0, 1, 0 }, { 0, 0, 2 } };
    const Solved s = Solve(d);
    CHECK(s.eval[0] == 2.0 && s.eval[1] == 2.0 && s.eval[2] == 1.0);
    CHECK(std::abs(std::abs(s.evec[1][2]) - 1.0) < 1e-12); // the 1-eigenvector is +-Y
    CheckDecomposition(s, 1e-12);

    // Rotated diag(5, 5, 1): a 2-D eigenspace with off-diagonal input.
    const double c = std::cos(0.7), sn = std::sin(0.7);
    const double r[3][3] = { { c, -sn, 0 }, { sn, c, 0 }, { 0, 0, 1 } };
    const double lam[3] = { 5.0, 1.0, 5.0 };
    double a[3][3] = {};
    for (int p = 0; p < 3; ++p) {
        for (int q = 0; q < 3; ++q) {
            for (int k = 0; k < 3; ++k) a[p][q] += r[p][k] * lam[k] * r[q][k];
        }
    }
    const Solved t = Solve(a);
    CHECK(std::abs(t.eval[0] - 5.0) < 1e-12 && std::abs(t.eval[1] - 5.0) < 1e-12);
    CHECK(std::abs(t.eval[2] - 1.0) < 1e-12);
    CheckDecomposition(t, 1e-12);

    const double z[3][3] = {};
    const Solved zs = Solve(z);
    CHECK(zs.eval[0] == 0.0 && zs.eval[1] == 0.0 && zs.eval[2] == 0.0);
    CheckDecomposition(zs, 1e-12);
}

/// Centroid covariance, accumulated the way the callers do (double, 1/N).
void Covariance(const double (*pts)[3], int n, double cov[3][3]) {
    double mean[3] = {};
    for (int i = 0; i < n; ++i) {
        for (int k = 0; k < 3; ++k) mean[k] += pts[i][k] / n;
    }
    for (int r = 0; r < 3; ++r) {
        for (int c = 0; c < 3; ++c) {
            cov[r][c] = 0.0;
            for (int i = 0; i < n; ++i) cov[r][c] += (pts[i][r] - mean[r]) * (pts[i][c] - mean[c]) / n;
        }
    }
}

void TestCoplanarAndColinear() {
    std::mt19937 rng(7u);
    std::uniform_real_distribution<double> u(-3.0, 3.0);
    // Plane spanned by e1, e2 (unit, orthogonal) through an offset point.
    const double e1[3] = { 0.6, 0.8, 0.0 };
    const double e2[3] = { 0.0, 0.0, 1.0 };
    const double normal[3] = { 0.8, -0.6, 0.0 };
    double plane[200][3];
    for (auto& p : plane) {
        const double s = u(rng), t = u(rng);
        for (int k = 0; k < 3; ++k) p[k] = 10.0 + s * e1[k] + t * e2[k];
    }
    double cov[3][3];
    Covariance(plane, 200, cov);
    const Solved sp = Solve(cov);
    CHECK(std::abs(sp.eval[2]) < 1e-12 * sp.eval[0]);
    double dn = 0.0;
    for (int k = 0; k < 3; ++k) dn += sp.evec[k][2] * normal[k];
    CHECK(std::abs(std::abs(dn) - 1.0) < 1e-9);
    CheckDecomposition(sp, 1e-10);

    const double dir[3] = { 2.0 / 3.0, 1.0 / 3.0, 2.0 / 3.0 };
    double line[100][3];
    for (auto& p : line) {
        const double s = u(rng);
        for (int k = 0; k < 3; ++k) p[k] = -4.0 + s * dir[k];
    }
    Covariance(line, 100, cov);
    const Solved sl = Solve(cov);
    CHECK(std::abs(sl.eval[1]) < 1e-12 * sl.eval[0]);
    CHECK(std::abs(sl.eval[2]) < 1e-12 * sl.eval[0]);
    double dd = 0.0;
    for (int k = 0; k < 3; ++k) dd += sl.evec[k][0] * dir[k];
    CHECK(std::abs(std::abs(dd) - 1.0) < 1e-9);
    CheckDecomposition(sl, 1e-10);

    // All points identical: covariance is zero up to the rounding of the
    // accumulated mean (sum of p / n), so the eigenvalues are ~1e-30, not 0;
    // the exact all-zero matrix is covered in TestRepeatedEigenvalues.
    double same[10][3];
    for (auto& p : same) { p[0] = 1.5; p[1] = -2.0; p[2] = 0.25; }
    Covariance(same, 10, cov);
    const Solved ss = Solve(cov);
    CHECK(std::abs(ss.eval[0]) < 1e-24 && std::abs(ss.eval[1]) < 1e-24 && std::abs(ss.eval[2]) < 1e-24);
    CheckDecomposition(ss, 1e-12);
}

void TestNanInputTerminates() {
    const double nan = std::numeric_limits<double>::quiet_NaN();
    const double a[3][3] = { { 1, nan, 0 }, { nan, 2, 0 }, { 0, 0, 3 } };
    const Solved s = Solve(a); // must return: the sweep count is capped
    (void)s;
    CHECK(true);
}

} // namespace

int main() {
    TestRandomSymmetric();
    TestRepeatedEigenvalues();
    TestCoplanarAndColinear();
    TestNanInputTerminates();

    if (g_failures == 0) {
        std::printf("PASS: %d checks\n", g_checks);
        return 0;
    }
    std::fprintf(stderr, "FAILED: %d of %d checks\n", g_failures, g_checks);
    return 1;
}
