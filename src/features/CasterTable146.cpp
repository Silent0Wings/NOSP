// Winners 146 and 162 (batch 2): the decision code, ported from winning_ideas/146_*/cpp/src/x146_table.hpp and
// winning_ideas/162_*/cpp/src/x162_tuned.hpp (read only). See the header for what is kept and what is not.
#include "nosp/features/CasterTable146.hpp"

#include "nosp/render/MeshAsset.hpp" // ResolveAssetPath (the check's winner files)

#include <algorithm>
#include <cmath>
#include <cstdio>
#include <cstdlib>
#include <cstring>
#include <fstream>
#include <iterator>
#include <limits>
#include <sstream>

#if defined(_MSC_VER)
#include <immintrin.h>
#include <intrin.h>
#elif defined(__AVX2__)
#include <immintrin.h>
#endif

namespace nosp::features::caster146 {

namespace {

inline float Dot3(const float* a, const float* b) { return a[0] * b[0] + a[1] * b[1] + a[2] * b[2]; }

inline void Cross3(const float* a, const float* b, float* out) {
    out[0] = a[1] * b[2] - a[2] * b[1];
    out[1] = a[2] * b[0] - a[0] * b[2];
    out[2] = a[0] * b[1] - a[1] * b[0];
}

inline bool Normalise3(float* v) {
    const float len = std::sqrt(Dot3(v, v));
    if (!(len > 0.0f)) return false;
    v[0] /= len;
    v[1] /= len;
    v[2] /= len;
    return true;
}

// Appends group g to the range list, extending the last range when g follows the previous kept group.
inline void EmitGroup(const Scene& s, int g, int& prev, int* first, int* count, int& n) {
    if (n > 0 && g == prev + 1) {
        count[n - 1] += s.groupCount[g];
    } else {
        first[n] = s.groupFirst[g];
        count[n] = s.groupCount[g];
        ++n;
    }
    prev = g;
}

// The tuned kernels: the same six planes, plane-outer, branch free; the scalar one is the reference and the AVX2 one does the
// same operations in the same order (separate multiply and add, no fused multiply-add), so the two keep the same boxes.
void TestPlanesScalar(const Planes& p, const float* cx, const float* cy, const float* cz, const float* hx, const float* hy,
                      const float* hz, int n, std::uint8_t* keep) {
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
    if (n & 7) keep[chunks - 1] &= static_cast<std::uint8_t>((1u << (n & 7)) - 1u);
}

#if defined(_MSC_VER)
#define CASTER146_AVX2_KERNEL 1
// MSVC compiles AVX2 intrinsics in any translation unit; the CPU and OS support is checked by Avx2Usable before use.
void TestPlanesAvx2(const Planes& p, const float* cx, const float* cy, const float* cz, const float* hx, const float* hy,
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
            const int in = _mm256_movemask_ps(_mm256_cmp_ps(t, zero, _CMP_NLT_UQ));
            keep[c] &= static_cast<std::uint8_t>(in);
        }
    }
    if (n & 7) keep[chunks - 1] &= static_cast<std::uint8_t>((1u << (n & 7)) - 1u);
}
#endif

void TestPlanes(Kernel kernel, const Planes& p, const float* cx, const float* cy, const float* cz, const float* hx,
                const float* hy, const float* hz, int n, std::uint8_t* keep) {
#if defined(CASTER146_AVX2_KERNEL)
    if (kernel == Kernel::Avx2) {
        TestPlanesAvx2(p, cx, cy, cz, hx, hy, hz, n, keep);
        return;
    }
#else
    (void)kernel;
#endif
    TestPlanesScalar(p, cx, cy, cz, hx, hy, hz, n, keep);
}

// Emits the kept boxes in list order as merged ranges (lowest bit first, so the groups come out ascending).
int EmitKeep(const Scene& s, const std::uint8_t* keep, const int* ids, int n, int* first, int* count) {
    int out = 0, prev = -2;
    const int chunks = (n + 7) / 8;
    for (int c = 0; c < chunks; ++c) {
        unsigned w = keep[c];
        while (w != 0u) {
            unsigned long bit = 0;
            _BitScanForward(&bit, w);
            const int i = 8 * c + static_cast<int>(bit);
            const int g = ids ? ids[i] : i;
            EmitGroup(s, g, prev, first, count, out);
            w &= w - 1u;
        }
    }
    return out;
}

} // namespace

// ---- meshes and frusta -------------------------------------------------------------------------------------------------

bool BuildCasterMesh(const std::vector<float>& corners, const std::vector<std::int32_t>& groupOf, CasterMesh& out,
                     std::string& error) {
    const std::size_t tris = groupOf.size();
    int groups = 0;
    for (std::int32_t g : groupOf) {
        if (g < 0) {
            error = "the group map holds a negative group index";
            return false;
        }
        groups = std::max(groups, static_cast<int>(g) + 1);
    }
    if (corners.size() != tris * 9) {
        error = "the group map has " + std::to_string(tris) + " entries, the mesh " + std::to_string(corners.size() / 9) +
                " triangles";
        return false;
    }
    out.groups = groups;
    out.triangles = static_cast<int>(tris);
    out.groupFirst.assign(static_cast<std::size_t>(groups), 0);
    out.groupCount.assign(static_cast<std::size_t>(groups), 0);
    for (std::int32_t g : groupOf) out.groupCount[static_cast<std::size_t>(g)] += 3;
    int at = 0;
    for (int g = 0; g < groups; ++g) {
        out.groupFirst[static_cast<std::size_t>(g)] = at;
        at += out.groupCount[static_cast<std::size_t>(g)];
    }
    out.vertices.assign(tris * 9, 0.0f);
    out.boxes.assign(static_cast<std::size_t>(groups) * 6, 0.0f);
    for (int g = 0; g < groups; ++g) {
        for (int k = 0; k < 3; ++k) {
            out.boxes[6 * static_cast<std::size_t>(g) + k] = 1e30f;
            out.boxes[6 * static_cast<std::size_t>(g) + 3 + k] = -1e30f;
        }
    }
    std::vector<int> cursor(out.groupFirst);
    for (std::size_t t = 0; t < tris; ++t) {
        const std::size_t g = static_cast<std::size_t>(groupOf[t]);
        const float* src = corners.data() + 9 * t;
        std::copy(src, src + 9, out.vertices.begin() + 3 * static_cast<std::ptrdiff_t>(cursor[g]));
        cursor[g] += 3;
        for (int c = 0; c < 3; ++c) {
            for (int k = 0; k < 3; ++k) {
                const float v = src[3 * c + k];
                out.boxes[6 * g + k] = std::min(out.boxes[6 * g + k], v);
                out.boxes[6 * g + 3 + k] = std::max(out.boxes[6 * g + 3 + k], v);
            }
        }
    }
    return true;
}

bool MakeFrustum(const float* eye, const float* target, float fovyDeg, float nearD, float farD, Frustum& out) {
    float fwd[3] = {target[0] - eye[0], target[1] - eye[1], target[2] - eye[2]};
    if (!Normalise3(fwd)) return false;
    float ref[3] = {0.0f, 1.0f, 0.0f};
    if (std::fabs(fwd[1]) > 0.99f) {
        ref[0] = 0.0f;
        ref[1] = 0.0f;
        ref[2] = 1.0f;
    }
    float right[3];
    Cross3(fwd, ref, right);
    if (!Normalise3(right)) return false;
    float up[3];
    Cross3(right, fwd, up);
    for (int i = 0; i < 3; ++i) {
        out.eye[i] = eye[i];
        out.target[i] = target[i];
        out.worldUp[i] = ref[i];
        out.fwd[i] = fwd[i];
        out.right[i] = right[i];
        out.up[i] = up[i];
    }
    out.t = std::tan(0.5f * fovyDeg * kDegToRad);
    out.nearD = nearD;
    out.farD = farD;
    return true;
}

void MakePlanes(const Frustum& f, Planes& out) {
    const float planes[6][4] = {
        {1.0f, 0.0f, f.t, 0.0f},  {-1.0f, 0.0f, f.t, 0.0f},     {0.0f, 1.0f, f.t, 0.0f},
        {0.0f, -1.0f, f.t, 0.0f}, {0.0f, 0.0f, 1.0f, -f.nearD}, {0.0f, 0.0f, -1.0f, f.farD},
    };
    for (int k = 0; k < 6; ++k) {
        const float* p = planes[k];
        for (int i = 0; i < 3; ++i) {
            out.n[k][i] = p[0] * f.right[i] + p[1] * f.up[i] + p[2] * f.fwd[i];
            out.sel[k][i] = static_cast<std::uint8_t>(out.n[k][i] >= 0.0f ? 3 + i : i);
        }
        out.d[k] = p[3] - Dot3(out.n[k], f.eye);
    }
}

// ---- the table -----------------------------------------------------------------------------------------------------------

bool ParseTable(const std::vector<std::uint8_t>& bytes, Table& t, std::string& error) {
    std::size_t at = 0;
    auto take = [&](void* out, std::size_t size) {
        if (at + size > bytes.size()) return false;
        std::memcpy(out, bytes.data() + at, size);
        at += size;
        return true;
    };
    static constexpr char kMagic[8] = {'X', '1', '4', '6', 'T', 'B', 'L', '1'};
    char magic[8];
    std::uint32_t head[4];
    if (!take(magic, 8) || std::memcmp(magic, kMagic, 8) != 0) {
        error = "not an X146TBL1 table";
        return false;
    }
    if (!take(head, sizeof head) || !take(t.rig, sizeof t.rig) || !take(&t.radius, sizeof t.radius)) {
        error = "the table header is cut short";
        return false;
    }
    t.groups = head[0];
    t.dirBins = head[1];
    t.shellBins = head[2];
    if (t.groups == 0 || t.dirBins == 0 || t.shellBins == 0 || t.dirBins > 4096 || t.shellBins > 4096 || !(t.radius > 0.0f)) {
        error = "the table header holds a zero or absurd size or radius";
        return false;
    }
    const std::size_t cells = static_cast<std::size_t>(t.shellBins) * t.dirBins * t.dirBins;
    t.edges.assign(t.shellBins + 1, 0.0f);
    t.poses.assign(cells, 0u);
    t.offsets.assign(cells + 1, 0u);
    if (!take(t.edges.data(), t.edges.size() * 4) || !take(t.poses.data(), cells * 4) ||
        !take(t.offsets.data(), (cells + 1) * 4)) {
        error = "the table arrays are cut short";
        return false;
    }
    for (std::size_t i = 0; i + 1 < t.edges.size(); ++i) {
        if (!(t.edges[i] > 0.0f) || !(t.edges[i + 1] > t.edges[i])) {
            error = "the shell edges are not positive and ascending";
            return false;
        }
    }
    if (t.offsets[0] != 0) {
        error = "the first offset is not 0";
        return false;
    }
    for (std::size_t c = 0; c < cells; ++c) {
        if (t.offsets[c + 1] < t.offsets[c]) {
            error = "the offsets fall";
            return false;
        }
    }
    t.indices.assign(t.offsets[cells], 0u);
    if (!take(t.indices.data(), t.indices.size() * 4) || at != bytes.size()) {
        error = "the index array does not fill the rest of the file";
        return false;
    }
    for (std::size_t c = 0; c < cells; ++c) {
        for (std::uint32_t i = t.offsets[c]; i < t.offsets[c + 1]; ++i) {
            if (t.indices[i] >= t.groups || (i > t.offsets[c] && t.indices[i] <= t.indices[i - 1])) {
                error = "a cell's indices are not ascending group indices";
                return false;
            }
        }
    }
    return true;
}

int CellOf(const Table& t, const float* eye) {
    const float dx = eye[0] - t.rig[0], dy = eye[1] - t.rig[1], dz = eye[2] - t.rig[2];
    const float r = std::sqrt(dx * dx + dy * dy + dz * dz);
    if (!(r > 0.0f)) return -1;
    const float ratio = r / t.radius;
    if (!(ratio >= t.edges.front()) || !(ratio < t.edges.back())) return -1;
    std::uint32_t shell = 0;
    while (shell + 1 < t.shellBins && ratio >= t.edges[shell + 1]) ++shell;
    const float inv = 1.0f / (std::fabs(dx) + std::fabs(dy) + std::fabs(dz));
    float px = dx * inv, py = dy * inv;
    if (dz < 0.0f) {
        const float qx = (1.0f - std::fabs(py)) * (px >= 0.0f ? 1.0f : -1.0f);
        const float qy = (1.0f - std::fabs(px)) * (py >= 0.0f ? 1.0f : -1.0f);
        px = qx;
        py = qy;
    }
    const int n = static_cast<int>(t.dirBins);
    int iu = static_cast<int>((px * 0.5f + 0.5f) * static_cast<float>(n));
    int iv = static_cast<int>((py * 0.5f + 0.5f) * static_cast<float>(n));
    iu = iu < 0 ? 0 : (iu >= n ? n - 1 : iu);
    iv = iv < 0 ? 0 : (iv >= n ? n - 1 : iv);
    return (static_cast<int>(shell) * n + iv) * n + iu;
}

// ---- decisions -----------------------------------------------------------------------------------------------------------

int PickFrustum(const Scene& s, const float* eye, int* first, int* count) {
    Frustum f;
    if (!MakeFrustum(eye, s.rig, s.fovyDeg, s.nearD, s.farD, f)) return 0;
    Planes p;
    MakePlanes(f, p);
    int n = 0, prev = -2;
    for (int g = 0; g < s.groups; ++g) {
        if (BoxInside(p, s.boxes + 6 * g)) EmitGroup(s, g, prev, first, count, n);
    }
    return n;
}

int PickFrustumTuned(const Scene& s, const BoxSoA& soa, TunedScratch& sc, Kernel kernel, const float* eye, int* first,
                     int* count) {
    Frustum f;
    if (!MakeFrustum(eye, s.rig, s.fovyDeg, s.nearD, s.farD, f)) return 0;
    Planes p;
    MakePlanes(f, p);
    TestPlanes(kernel, p, soa.cx.data(), soa.cy.data(), soa.cz.data(), soa.hx.data(), soa.hy.data(), soa.hz.data(), soa.count,
               sc.keep.data());
    return EmitKeep(s, sc.keep.data(), nullptr, soa.count, first, count);
}

int PickTable(const Scene& s, const Table& t, const float* eye, int* first, int* count, int& cell, bool& hit) {
    Frustum f;
    cell = -1;
    hit = false;
    if (!MakeFrustum(eye, s.rig, s.fovyDeg, s.nearD, s.farD, f)) return 0;
    Planes p;
    MakePlanes(f, p);
    cell = CellOf(t, eye);
    int n = 0, prev = -2;
    if (cell >= 0 && t.poses[static_cast<std::size_t>(cell)] != 0) {
        hit = true;
        const std::uint32_t* it = t.indices.data() + t.offsets[static_cast<std::size_t>(cell)];
        const std::uint32_t* end = t.indices.data() + t.offsets[static_cast<std::size_t>(cell) + 1];
        for (; it != end; ++it) {
            const int g = static_cast<int>(*it);
            if (BoxInside(p, s.boxes + 6 * g)) EmitGroup(s, g, prev, first, count, n);
        }
        return n;
    }
    for (int g = 0; g < s.groups; ++g) {
        if (BoxInside(p, s.boxes + 6 * g)) EmitGroup(s, g, prev, first, count, n);
    }
    return n;
}

int PickTableTuned(const Scene& s, const Table& t, const BoxSoA& soa, TunedScratch& sc, Kernel kernel, const float* eye,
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
            const auto at = static_cast<std::size_t>(i);
            sc.list.cx[at] = soa.cx[g];
            sc.list.cy[at] = soa.cy[g];
            sc.list.cz[at] = soa.cz[g];
            sc.list.hx[at] = soa.hx[g];
            sc.list.hy[at] = soa.hy[g];
            sc.list.hz[at] = soa.hz[g];
            sc.ids[at] = static_cast<int>(g);
        }
        TestPlanes(kernel, p, sc.list.cx.data(), sc.list.cy.data(), sc.list.cz.data(), sc.list.hx.data(), sc.list.hy.data(),
                   sc.list.hz.data(), m, sc.keep.data());
        return EmitKeep(s, sc.keep.data(), sc.ids.data(), m, first, count);
    }
    TestPlanes(kernel, p, soa.cx.data(), soa.cy.data(), soa.cz.data(), soa.hx.data(), soa.hy.data(), soa.hz.data(), soa.count,
               sc.keep.data());
    return EmitKeep(s, sc.keep.data(), nullptr, soa.count, first, count);
}

bool RangesToMask(const Scene& s, const int* first, const int* count, int n, std::uint8_t* keep) {
    for (int g = 0; g < s.groups; ++g) keep[g] = 0;
    int g = 0;
    for (int r = 0; r < n; ++r) {
        while (g < s.groups && s.groupFirst[g] != first[r]) ++g;
        int left = count[r];
        while (left > 0 && g < s.groups) {
            keep[g] = 1;
            left -= s.groupCount[g];
            ++g;
        }
        if (left != 0) return false;
    }
    return true;
}

BoxSoA MakeBoxSoA(const float* boxes, int count) {
    BoxSoA out;
    out.count = count;
    out.padded = (count + 7) & ~7;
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
    return out;
}

void ResizeScratch(TunedScratch& sc, int n) {
    const int padded = ((n < 1 ? 1 : n) + 7) & ~7;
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

bool Avx2Usable() {
#if defined(CASTER146_AVX2_KERNEL)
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
}

// ---- inputs of the check ---------------------------------------------------------------------------------------------------

bool ReadHeldoutEyes(const std::string& path, std::vector<float>& eyes, std::string& error) {
    std::ifstream in(path);
    if (!in) {
        error = "cannot open " + path;
        return false;
    }
    eyes.clear();
    std::string line;
    std::getline(in, line); // the column line
    while (std::getline(in, line)) {
        if (!line.empty() && line.back() == '\r') line.pop_back();
        if (line.empty()) continue;
        std::vector<std::string> f;
        std::istringstream row(line);
        std::string cell;
        while (std::getline(row, cell, ',')) f.push_back(cell);
        if (f.size() != 7) {
            error = "a light row in " + path + " has " + std::to_string(f.size()) + " fields, expected 7";
            return false;
        }
        for (int k = 4; k < 7; ++k) eyes.push_back(std::strtof(f[static_cast<std::size_t>(k)].c_str(), nullptr));
    }
    return !eyes.empty();
}

namespace {

bool ReadFileBytes(const std::string& path, std::vector<std::uint8_t>& out) {
    std::ifstream in(path, std::ios::binary);
    if (!in) return false;
    out.assign(std::istreambuf_iterator<char>(in), std::istreambuf_iterator<char>());
    return true;
}

// Compares one arm's decisions over all poses with a winner's recorded keep rows. Returns the mismatching entries.
long long CompareArm(const char* label, const std::string& meshName, const std::vector<std::uint8_t>& rows, int poses,
                     int groups, const std::vector<std::uint8_t>& mine) {
    long long bad = 0;
    for (int p = 0; p < poses; ++p) {
        for (int g = 0; g < groups; ++g) {
            const std::size_t at = static_cast<std::size_t>(p) * static_cast<std::size_t>(groups) + static_cast<std::size_t>(g);
            if ((rows[at] != 0) != (mine[at] != 0)) ++bad;
        }
    }
    std::printf("[NOSP] 146 check %-6s %-14s poses %d groups %d differing entries %lld\n", meshName.c_str(), label, poses, groups,
                bad);
    return bad;
}

} // namespace

long long SameAnswersCheck146(const std::vector<CheckMesh>& meshes, Kernel kernel) {
    long long total = 0;
    for (const CheckMesh& m : meshes) {
        const int groups = m.mesh->groups;
        const int poses = static_cast<int>(m.eyes->size() / 3);
        const std::size_t cells = static_cast<std::size_t>(poses) * static_cast<std::size_t>(groups);
        std::vector<std::uint8_t> flatRows, tableRows;
        if (!ReadFileBytes(m.keepDir + "/run_keep_frustum.bin", flatRows) || flatRows.size() != cells ||
            !ReadFileBytes(m.keepDir + "/run_keep_table_seed4242.bin", tableRows) || tableRows.size() != cells) {
            std::printf("[NOSP] 146 check %s: the recorded keep rows are missing or not %d x %d bytes in %s\n", m.name.c_str(),
                        poses, groups, m.keepDir.c_str());
            total += 1;
            continue;
        }
        const Scene scene = [&] {
            Scene s;
            s.groups = groups;
            s.boxes = m.mesh->boxes.data();
            s.groupFirst = m.mesh->groupFirst.data();
            s.groupCount = m.mesh->groupCount.data();
            for (int i = 0; i < 3; ++i) s.rig[i] = m.table->rig[i];
            s.fovyDeg = 30.0f;
            s.nearD = 0.05f * m.table->radius;
            s.farD = 20.0f * m.table->radius;
            return s;
        }();
        std::vector<int> first(static_cast<std::size_t>(groups) + 1), count(static_cast<std::size_t>(groups) + 1);
        std::vector<std::uint8_t> keep(static_cast<std::size_t>(groups) + 8);
        TunedScratch sc;
        ResizeScratch(sc, m.soa->count);
        std::vector<std::uint8_t> scalarFlat(cells, 0), tunedFlat(cells, 0), scalarTable(cells, 0), tunedTable(cells, 0);
        for (int p = 0; p < poses; ++p) {
            const float* eye = m.eyes->data() + 3 * static_cast<std::size_t>(p);
            const std::size_t base = static_cast<std::size_t>(p) * static_cast<std::size_t>(groups);
            int cell = -1;
            bool hit = false;
            int n = PickFrustum(scene, eye, first.data(), count.data());
            if (!RangesToMask(scene, first.data(), count.data(), n, keep.data())) total += 1;
            std::copy(keep.begin(), keep.begin() + groups, scalarFlat.begin() + static_cast<std::ptrdiff_t>(base));
            n = PickFrustumTuned(scene, *m.soa, sc, kernel, eye, first.data(), count.data());
            if (!RangesToMask(scene, first.data(), count.data(), n, keep.data())) total += 1;
            std::copy(keep.begin(), keep.begin() + groups, tunedFlat.begin() + static_cast<std::ptrdiff_t>(base));
            n = PickTable(scene, *m.table, eye, first.data(), count.data(), cell, hit);
            if (!RangesToMask(scene, first.data(), count.data(), n, keep.data())) total += 1;
            std::copy(keep.begin(), keep.begin() + groups, scalarTable.begin() + static_cast<std::ptrdiff_t>(base));
            n = PickTableTuned(scene, *m.table, *m.soa, sc, kernel, eye, first.data(), count.data(), cell, hit);
            if (!RangesToMask(scene, first.data(), count.data(), n, keep.data())) total += 1;
            std::copy(keep.begin(), keep.begin() + groups, tunedTable.begin() + static_cast<std::ptrdiff_t>(base));
        }
        total += CompareArm("scalar flat", m.name, flatRows, poses, groups, scalarFlat);
        total += CompareArm("tuned flat", m.name, flatRows, poses, groups, tunedFlat);
        total += CompareArm("scalar table", m.name, tableRows, poses, groups, scalarTable);
        total += CompareArm("tuned table", m.name, tableRows, poses, groups, tunedTable);
    }
    return total;
}

} // namespace nosp::features::caster146
