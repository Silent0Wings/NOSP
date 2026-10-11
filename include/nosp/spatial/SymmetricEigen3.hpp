#pragma once

// The ONE symmetric 3x3 eigen-solver (pca-frame-dedupe, 2026-10-15): moved
// verbatim from PCAOrientedIndex.cpp (whose behaviour is therefore unchanged
// by construction) and shared with ComputePcaFrame (SplitFamily.cpp), which
// until now carried a different copy without the scale-relative guards.

#include <algorithm>
#include <cmath>

namespace nosp::spatial::detail {

/// Hard cap on cyclic Jacobi sweeps. 3x3 converges quadratically and
/// normally exits via the tolerance long before this; the cap exists so the
/// iteration count is bounded a priori. Input is a pure function of the
/// scene, so the whole solve is deterministic — no randomness anywhere.
inline constexpr int kMaxJacobiSweeps = 8;

/// Self-contained symmetric 3x3 eigen-solver (todo `covariance-eigen-solver`):
/// cyclic Jacobi rotations, eigenvalues returned descending, eigenvectors as
/// the COLUMNS of evec (unit length, sign-canonical only insofar as the
/// rotations are — sign never matters to a median split).
///
/// Jacobi over the closed-form analytic solution on purpose: the rotation
/// form has no branch/trig/cbrt blowup paths, degrades gracefully when the
/// input carries NaNs, and its exit (fixed sweep cap + scale-relative
/// tolerance) is a pure function of the input matrix — deterministic
/// iteration, no randomness.
inline void SymmetricEigen3(double a[3][3], double eval[3], double evec[3][3]) noexcept {
    double v[3][3] = { { 1.0, 0.0, 0.0 }, { 0.0, 1.0, 0.0 }, { 0.0, 0.0, 1.0 } };

    double scale = 0.0;
    for (int r = 0; r < 3; ++r) {
        for (int c = 0; c < 3; ++c) scale = std::max(scale, std::abs(a[r][c]));
    }

    for (int sweep = 0; sweep < kMaxJacobiSweeps; ++sweep) {
        const double off = std::abs(a[0][1]) + std::abs(a[0][2]) + std::abs(a[1][2]);
        // Scale-relative exit: meaningful for the all-zero covariance of a
        // single/identical-points node (0 <= 0 holds), meaningless as an
        // absolute epsilon for wildly different scene scales.
        if (off <= 1e-15 * scale) break;

        static constexpr int kPairs[3][2] = { { 0, 1 }, { 0, 2 }, { 1, 2 } };
        for (const auto& pair : kPairs) {
            const int p = pair[0];
            const int q = pair[1];
            // Converged pair guard; also the escape hatch for the zero matrix
            // (scale == 0), where tau below would be 0/0.
            if (!(std::abs(a[p][q]) > 1e-16 * scale)) continue;

            const double tau = (a[q][q] - a[p][p]) / (2.0 * a[p][q]);
            const double mag = std::abs(tau);
            const double t = (tau >= 0.0 ? 1.0 : -1.0) / (mag + std::sqrt(mag * mag + 1.0));
            const double c = 1.0 / std::sqrt(t * t + 1.0);
            const double s = t * c;

            for (int i = 0; i < 3; ++i) {
                if (i == p || i == q) continue;
                const double aip = a[i][p];
                const double aiq = a[i][q];
                a[i][p] = a[p][i] = c * aip - s * aiq;
                a[i][q] = a[q][i] = s * aip + c * aiq;
            }
            const double apq = a[p][q];
            a[p][p] -= t * apq; // exact-zeroing identity: A'[p][q] becomes 0
            a[q][q] += t * apq;
            a[p][q] = a[q][p] = 0.0;

            for (int i = 0; i < 3; ++i) { // V <- V * J (columns rotate)
                const double vip = v[i][p];
                const double viq = v[i][q];
                v[i][p] = c * vip - s * viq;
                v[i][q] = s * vip + c * viq;
            }
        }
    }

    // Descending sort of the three eigenpairs. Insertion with a strict <
    // keeps exact ties in place, so the output is a pure function of the
    // input matrix (the fallback test compares eval[0] vs eval[1]).
    const double diag[3] = { a[0][0], a[1][1], a[2][2] };
    int order[3] = { 0, 1, 2 };
    for (int i = 1; i < 3; ++i) {
        const int key = order[i];
        int j = i;
        while (j > 0 && diag[order[j - 1]] < diag[key]) {
            order[j] = order[j - 1];
            --j;
        }
        order[j] = key;
    }
    for (int k = 0; k < 3; ++k) {
        eval[k] = diag[order[k]];
        for (int r = 0; r < 3; ++r) evec[r][k] = v[r][order[k]];
    }
}

} // namespace nosp::spatial::detail
