#pragma once

// Idea 162: the TUNED flat frustum test, shared by the tuned baseline and the table arm (the same code on both sides).
//
// Boxes are kept as structure-of-arrays: centre and half extent, six float arrays, padded to a multiple of 8. The test is
// plane-outer: for each of the six planes, every box is tested in one straight loop, branch-free. For a plane the positive
// vertex on each axis is centre + sign * half, where sign is +1 or -1 by the sign of the plane's normal on that axis; the sign
// is one value per plane, so the loop has no per-box choice. The result is one bit per box (8 boxes per byte, bit j of byte c
// = box 8c + j), and the kept groups are emitted in index order, so no sort is needed.
//
// Two kernels, the same float operations in the same order: TestPlanesScalar (the reference) and TestPlanesAvx2 (8 boxes per
// instruction, separate multiply and add, no fused multiply-add). Their keep bits must be equal on every input; the tool's
// self-check and its per-pose check prove it. The tuned loop has no data-dependent setting: nothing is tuned on held-out poses.
//
// The planes are idea 146's (x162_table.hpp MakePlanes), so the frustum is the same; only the box layout and the loop differ.
// Idea 146's AoS boxes (lo, hi) are converted once per mesh, so this test works on (centre, half) and is compared with the
// scalar kernel of the same representation, never with lo/hi by bit.

#include "x162_table.hpp"

#include <cstdint>
#include <vector>

#if defined(_MSC_VER)
#include <intrin.h>
#endif
#if defined(__AVX2__)
#include <immintrin.h>
#endif

namespace nosp::x162 {

// The mesh's boxes in structure-of-arrays form. Arrays are sized `padded` (a multiple of 8, zero beyond `count`).
struct BoxSoA {
    int count = 0;
    int padded = 0;
    std::vector<float> cx, cy, cz, hx, hy, hz;
};

// The keep bytes and the gathered list of one decision (scratch reused across frames; sized once).
struct TunedScratch {
    BoxSoA list;            // the table arm's gathered boxes
    std::vector<int> ids;   // the group index of each gathered box
    std::vector<std::uint8_t> keep; // one byte per 8 boxes
};

enum class Kernel { Scalar, Avx2 };

inline int PaddedCount(int n) { return (n + 7) & ~7; }

// Idea 146's six-float boxes (lo x y z, hi x y z) -> centre and half extent. Inverted boxes keep a negative half extent;
// the test then behaves as the reference test on the same numbers (the self-check covers them).
inline void BuildBoxSoA(const float* boxes, int count, BoxSoA& out) {
    out.count = count;
    out.padded = PaddedCount(count);
    const auto size = static_cast<std::size_t>(out.padded);
    out.cx.assign(size, 0.0f);
    out.cy.assign(size, 0.0f);
    out.cz.assign(size, 0.0f);
    out.hx.assign(size, 0.0f);
    out.hy.assign(size, 0.0f);
    out.hz.assign(size, 0.0f);
    for (int g = 0; g < count; ++g) {
        const float* b = boxes + 6 * g;
        const auto i = static_cast<std::size_t>(g);
        out.cx[i] = 0.5f * (b[0] + b[3]);
        out.cy[i] = 0.5f * (b[1] + b[4]);
        out.cz[i] = 0.5f * (b[2] + b[5]);
        out.hx[i] = 0.5f * (b[3] - b[0]);
        out.hy[i] = 0.5f * (b[4] - b[1]);
        out.hz[i] = 0.5f * (b[5] - b[2]);
    }
}

// Scratch for `n` boxes: the keep bytes sized for the chunks, the gathered arrays sized to the padded count.
inline void SizeScratch(TunedScratch& sc, int n) {
    const int padded = PaddedCount(n < 1 ? 1 : n);
    sc.keep.assign(static_cast<std::size_t>(padded / 8), 0xFFu);
    sc.ids.assign(static_cast<std::size_t>(padded), 0);
    sc.list.count = 0;
    sc.list.padded = padded;
    const auto size = static_cast<std::size_t>(padded);
    sc.list.cx.assign(size, 0.0f);
    sc.list.cy.assign(size, 0.0f);
    sc.list.cz.assign(size, 0.0f);
    sc.list.hx.assign(size, 0.0f);
    sc.list.hy.assign(size, 0.0f);
    sc.list.hz.assign(size, 0.0f);
}

// Clears the keep bytes of the chunks holding n boxes to "all kept" and masks the bits past n out of the last chunk.
inline void FinishKeep(std::uint8_t* keep, int n) {
    const int chunks = (n + 7) / 8;
    const int rest = n & 7;
    if (rest != 0) keep[chunks - 1] &= static_cast<std::uint8_t>((1u << rest) - 1u);
}

// Reference kernel: plane-outer, one box at a time, the same operations as the AVX2 kernel.
inline void TestPlanesScalar(const Planes& p, const float* cx, const float* cy, const float* cz, const float* hx,
                             const float* hy, const float* hz, int n, std::uint8_t* keep) {
    const int chunks = (n + 7) / 8;
    for (int c = 0; c < chunks; ++c) keep[c] = 0xFFu;
    for (int k = 0; k < 6; ++k) {
        const float nx = p.n[k][0], ny = p.n[k][1], nz = p.n[k][2], d = p.d[k];
        const float sx = nx >= 0.0f ? 1.0f : -1.0f, sy = ny >= 0.0f ? 1.0f : -1.0f, sz = nz >= 0.0f ? 1.0f : -1.0f;
        for (int i = 0; i < n; ++i) {
            const float px = cx[i] + sx * hx[i];
            const float py = cy[i] + sy * hy[i];
            const float pz = cz[i] + sz * hz[i];
            const float t = ((nx * px + ny * py) + nz * pz) + d;
            const std::uint8_t in = (t < 0.0f) ? 0u : 1u;
            keep[i >> 3] &= static_cast<std::uint8_t>(~((in ^ 1u) << (i & 7)));
        }
    }
    FinishKeep(keep, n);
}

#if defined(__AVX2__)
// AVX2 kernel: the same six planes, eight boxes per step. Multiply and add are separate instructions (no FMA), in the
// reference's order, so every lane equals the scalar result.
inline void TestPlanesAvx2(const Planes& p, const float* cx, const float* cy, const float* cz, const float* hx, const float* hy,
                           const float* hz, int n, std::uint8_t* keep) {
    const int chunks = (n + 7) / 8;
    for (int c = 0; c < chunks; ++c) keep[c] = 0xFFu;
    const __m256 zero = _mm256_setzero_ps();
    for (int k = 0; k < 6; ++k) {
        const float nx = p.n[k][0], ny = p.n[k][1], nz = p.n[k][2], d = p.d[k];
        const __m256 vnx = _mm256_set1_ps(nx), vny = _mm256_set1_ps(ny), vnz = _mm256_set1_ps(nz), vd = _mm256_set1_ps(d);
        const __m256 vsx = _mm256_set1_ps(nx >= 0.0f ? 1.0f : -1.0f);
        const __m256 vsy = _mm256_set1_ps(ny >= 0.0f ? 1.0f : -1.0f);
        const __m256 vsz = _mm256_set1_ps(nz >= 0.0f ? 1.0f : -1.0f);
        for (int c = 0; c < chunks; ++c) {
            const int i = 8 * c;
            const __m256 px = _mm256_add_ps(_mm256_loadu_ps(cx + i), _mm256_mul_ps(vsx, _mm256_loadu_ps(hx + i)));
            const __m256 py = _mm256_add_ps(_mm256_loadu_ps(cy + i), _mm256_mul_ps(vsy, _mm256_loadu_ps(hy + i)));
            const __m256 pz = _mm256_add_ps(_mm256_loadu_ps(cz + i), _mm256_mul_ps(vsz, _mm256_loadu_ps(hz + i)));
            __m256 t = _mm256_add_ps(_mm256_mul_ps(vnx, px), _mm256_mul_ps(vny, py));
            t = _mm256_add_ps(t, _mm256_mul_ps(vnz, pz));
            t = _mm256_add_ps(t, vd);
            // not (t < 0): true for every lane that is inside this plane (NaN counts as inside, as in the scalar kernel)
            const int in = _mm256_movemask_ps(_mm256_cmp_ps(t, zero, _CMP_NLT_UQ));
            keep[c] &= static_cast<std::uint8_t>(in);
        }
    }
    FinishKeep(keep, n);
}
#endif

// Whether the AVX2 kernel exists in this build and the processor and OS run it (cpuid and XGETBV).
inline bool Avx2Usable() {
#if defined(__AVX2__)
#if defined(_MSC_VER)
    int info[4] = {0, 0, 0, 0};
    __cpuid(info, 1);
    const bool osxsave = (info[2] & (1 << 27)) != 0, avx = (info[2] & (1 << 28)) != 0;
    if (!osxsave || !avx) return false;
    const unsigned long long xcr0 = _xgetbv(0);
    if ((xcr0 & 6ull) != 6ull) return false;
    __cpuidex(info, 7, 0);
    return (info[1] & (1 << 5)) != 0;
#else
    return false;
#endif
#else
    return false;
#endif
}

// The lowest set bit of a non-zero byte.
inline int LowestBit(unsigned w) {
#if defined(_MSC_VER)
    unsigned long r = 0;
    _BitScanForward(&r, w);
    return static_cast<int>(r);
#else
    return __builtin_ctz(w);
#endif
}

// Emits the kept boxes in list order as merged ranges. `ids` maps a list position to its group; null means the position is
// the group. The bit words are read lowest bit first, so the groups come out ascending.
inline int EmitKeep(const Scene& s, const std::uint8_t* keep, const int* ids, int n, int* first, int* count) {
    int out = 0, prev = -2;
    const int chunks = (n + 7) / 8;
    for (int c = 0; c < chunks; ++c) {
        unsigned w = keep[c];
        while (w != 0u) {
            const int i = 8 * c + LowestBit(w);
            const int g = ids ? ids[i] : i;
            EmitGroup(s, g, prev, first, count, out);
            w &= w - 1u;
        }
    }
    return out;
}

inline void TestPlanes(Kernel kernel, const Planes& p, const float* cx, const float* cy, const float* cz, const float* hx,
                       const float* hy, const float* hz, int n, std::uint8_t* keep) {
#if defined(__AVX2__)
    if (kernel == Kernel::Avx2) {
        TestPlanesAvx2(p, cx, cy, cz, hx, hy, hz, n, keep);
        return;
    }
#endif
    TestPlanesScalar(p, cx, cy, cz, hx, hy, hz, n, keep);
}

// The tuned baseline's whole decision: planes, the test over every box, the merged ranges (no sort).
inline int PickFrustumTuned(const Scene& s, const BoxSoA& soa, TunedScratch& sc, Kernel kernel, const float* eye, int* first,
                            int* count) {
    Frustum f;
    if (!MakeFrustum(eye, s.rig, s.fovyDeg, s.nearD, s.farD, f)) return 0;
    Planes p;
    MakePlanes(f, p);
    TestPlanes(kernel, p, soa.cx.data(), soa.cy.data(), soa.cz.data(), soa.hx.data(), soa.hy.data(), soa.hz.data(), soa.count,
               sc.keep.data());
    return EmitKeep(s, sc.keep.data(), nullptr, soa.count, first, count);
}

// The table arm's whole decision: planes, the lookup, the cell's groups gathered into the SoA scratch, the same test on
// them, merged ranges. A miss (cell -1 or an empty cell) runs PickFrustumTuned's test over every group.
inline int PickTableTuned(const Scene& s, const Table& t, const BoxSoA& soa, TunedScratch& sc, Kernel kernel, const float* eye,
                          int* first, int* count, int& cell, bool& hit) {
    Frustum f;
    cell = -1;
    hit = false;
    if (!MakeFrustum(eye, s.rig, s.fovyDeg, s.nearD, s.farD, f)) return 0;
    Planes p;
    MakePlanes(f, p);
    cell = CellOf(t, eye);
    if (cell >= 0 && t.poses[static_cast<std::size_t>(cell)] != 0) {
        hit = true;
        const std::uint32_t begin = t.offsets[static_cast<std::size_t>(cell)];
        const int m = static_cast<int>(t.offsets[static_cast<std::size_t>(cell) + 1] - begin);
        for (int i = 0; i < m; ++i) {
            const auto g = static_cast<std::size_t>(t.indices[begin + static_cast<std::uint32_t>(i)]);
            sc.list.cx[static_cast<std::size_t>(i)] = soa.cx[g];
            sc.list.cy[static_cast<std::size_t>(i)] = soa.cy[g];
            sc.list.cz[static_cast<std::size_t>(i)] = soa.cz[g];
            sc.list.hx[static_cast<std::size_t>(i)] = soa.hx[g];
            sc.list.hy[static_cast<std::size_t>(i)] = soa.hy[g];
            sc.list.hz[static_cast<std::size_t>(i)] = soa.hz[g];
            sc.ids[static_cast<std::size_t>(i)] = static_cast<int>(g);
        }
        TestPlanes(kernel, p, sc.list.cx.data(), sc.list.cy.data(), sc.list.cz.data(), sc.list.hx.data(), sc.list.hy.data(),
                   sc.list.hz.data(), m, sc.keep.data());
        return EmitKeep(s, sc.keep.data(), sc.ids.data(), m, first, count);
    }
    TestPlanes(kernel, p, soa.cx.data(), soa.cy.data(), soa.cz.data(), soa.hx.data(), soa.hy.data(), soa.hz.data(), soa.count,
               sc.keep.data());
    return EmitKeep(s, sc.keep.data(), nullptr, soa.count, first, count);
}

} // namespace nosp::x162
