// Idea 164: boundary planes, the binned build, the hand-off lists and the pose table (declarations in x164_table.hpp).
// No /arch flag and no FMA: the AVX2 path uses mul and add intrinsics only, so its sums are the scalar path's and idea
// 106's (x106_tiles.cpp, Dot = (x*x + y*y) + z*z), bit for bit.

#include "x164_table.hpp"

#include <algorithm>
#include <cmath>
#include <cstring>
#include <fstream>
#include <iterator>

#if defined(_MSC_VER)
#include <intrin.h>
#pragma fp_contract(off)
#endif
#include <immintrin.h>

namespace nosp::x164 {

namespace {

constexpr float kPi = 3.14159265358979323846f;

Vec3 Sub(Vec3 a, Vec3 b) noexcept { return Vec3{ a.x - b.x, a.y - b.y, a.z - b.z }; }
Vec3 Scale(Vec3 a, float s) noexcept { return Vec3{ a.x * s, a.y * s, a.z * s }; }
float Dot(Vec3 a, Vec3 b) noexcept { return a.x * b.x + a.y * b.y + a.z * b.z; }
Vec3 Normalize(Vec3 a) noexcept {
    const float len = std::sqrt(Dot(a, a));
    return len > 0.0f ? Scale(a, 1.0f / len) : a;
}

unsigned LowestBit(std::uint64_t bits) noexcept {
#if defined(_MSC_VER)
    unsigned long at = 0;
    _BitScanForward64(&at, bits);
    return static_cast<unsigned>(at);
#else
    return static_cast<unsigned>(__builtin_ctzll(bits));
#endif
}

// One plane against every light: bit l of ge is n . d_l >= -r_l, bit l of le is n . d_l <= r_l.
void PlaneBitsScalar(float nx, float ny, float nz, const Scratch& s, std::uint8_t* ge, std::uint8_t* le) noexcept {
    for (std::size_t c = 0; c < s.padded / 8; ++c) {
        unsigned g = 0, l = 0;
        for (unsigned k = 0; k < 8; ++k) {
            const std::size_t i = c * 8 + k;
            const float sum = (nx * s.dx[i] + ny * s.dy[i]) + nz * s.dz[i];
            if (sum >= s.nr[i]) g |= 1u << k;
            if (sum <= s.r[i]) l |= 1u << k;
        }
        ge[c] = static_cast<std::uint8_t>(g);
        le[c] = static_cast<std::uint8_t>(l);
    }
}

void PlaneBitsAvx(float nx, float ny, float nz, const Scratch& s, std::uint8_t* ge, std::uint8_t* le) noexcept {
    const __m256 vx = _mm256_set1_ps(nx), vy = _mm256_set1_ps(ny), vz = _mm256_set1_ps(nz);
    const float* dx = s.dx.data();
    const float* dy = s.dy.data();
    const float* dz = s.dz.data();
    const float* r = s.r.data();
    const float* nr = s.nr.data();
    for (std::size_t c = 0; c < s.padded / 8; ++c) {
        const __m256 sum = _mm256_add_ps(_mm256_add_ps(_mm256_mul_ps(vx, _mm256_loadu_ps(dx + c * 8)),
                                                       _mm256_mul_ps(vy, _mm256_loadu_ps(dy + c * 8))),
                                         _mm256_mul_ps(vz, _mm256_loadu_ps(dz + c * 8)));
        ge[c] = static_cast<std::uint8_t>(_mm256_movemask_ps(_mm256_cmp_ps(sum, _mm256_loadu_ps(nr + c * 8), _CMP_GE_OQ)));
        le[c] = static_cast<std::uint8_t>(_mm256_movemask_ps(_mm256_cmp_ps(sum, _mm256_loadu_ps(r + c * 8), _CMP_LE_OQ)));
    }
}

// The kept sets of every slab between consecutive planes: out[i] = ge[i] & le[i + 1].
void SlabSets(const std::vector<float>* n, std::size_t slabs, Scratch& s, std::uint64_t* out, bool simd) noexcept {
    for (std::size_t p = 0; p <= slabs; ++p) {
        auto* ge = reinterpret_cast<std::uint8_t*>(s.ge.data() + p * s.words);
        auto* le = reinterpret_cast<std::uint8_t*>(s.le.data() + p * s.words);
        if (simd) PlaneBitsAvx(n[0][p], n[1][p], n[2][p], s, ge, le);
        else PlaneBitsScalar(n[0][p], n[1][p], n[2][p], s, ge, le);
    }
    for (std::size_t i = 0; i < slabs; ++i) {
        for (std::size_t w = 0; w < s.words; ++w) {
            out[i * s.words + w] = s.ge[i * s.words + w] & s.le[(i + 1) * s.words + w];
        }
    }
}

double Norm3(const double v[3]) noexcept { return std::sqrt(v[0] * v[0] + v[1] * v[1] + v[2] * v[2]); }
double Dot3(const double a[3], const double b[3]) noexcept { return a[0] * b[0] + a[1] * b[1] + a[2] * b[2]; }

// The cube face of a unit direction: the axis of its largest component (the first one on a tie, as CubeCell reads it).
int DominantAxis(const double u[3]) noexcept {
    int axis = 0;
    if (std::fabs(u[1]) > std::fabs(u[0])) axis = 1;
    if (std::fabs(u[2]) > std::fabs(u[axis])) axis = 2;
    return axis;
}

// The cube-map cell of a unit direction: 6 faces x perSide x perSide cells (an index in [0, 6 perSide^2)). A pole is an
// ordinary point of the top and bottom faces, so no cell is special.
int CubeCell(const double u[3], int perSide) noexcept {
    const int axis = DominantAxis(u);
    const double dominant = std::fabs(u[axis]);
    if (!(dominant > 0.0)) return 0;
    const auto cell = [&](double c) {
        const double x = std::floor((c / dominant + 1.0) * 0.5 * perSide);
        return static_cast<int>(std::min(std::max(x, 0.0), static_cast<double>(perSide - 1)));
    };
    const int negative = u[axis] < 0.0 ? 1 : 0;
    return (axis * 2 + negative) * perSide * perSide + cell(u[(axis + 1) % 3]) * perSide + cell(u[(axis + 2) % 3]);
}

// The tangent frame about u of the cube face \p axis: t1 = unit(the face's first world axis minus its component along u),
// t2 = u x t1. Inside a face |u[axis]| is the largest component, so the projection never vanishes (its squared length is at
// least 1/2), and the frame is continuous over the face: a cube cell lies in one face, so its lattice and every view
// that falls in it use one frame. The world up is not used, so the poles are ordinary points (the x148 frame built from
// the world up was undefined there, and its pole cells were skipped).
bool Tangents(const double u[3], int axis, double t1[3], double t2[3]) noexcept {
    const int a1 = (axis + 1) % 3;
    double v[3] = { 0.0, 0.0, 0.0 };
    v[a1] = 1.0;
    const double along = u[a1];
    for (int k = 0; k < 3; ++k) v[k] -= along * u[k];
    const double n = Norm3(v);
    if (!(n > 1e-9)) return false;
    for (int k = 0; k < 3; ++k) t1[k] = v[k] / n;
    t2[0] = u[1] * t1[2] - u[2] * t1[1];
    t2[1] = u[2] * t1[0] - u[0] * t1[2];
    t2[2] = u[0] * t1[1] - u[1] * t1[0];
    return true;
}

// idea 106's MakeView basis for a unit view axis f: right = unit(f x worldUp), up = right x f.
bool Basis(const double f[3], double right[3], double up[3]) noexcept {
    const double h2 = f[0] * f[0] + f[2] * f[2];
    if (!(h2 > 1e-12)) return false;
    const double h = std::sqrt(h2);
    right[0] = -f[2] / h;
    right[1] = 0.0;
    right[2] = f[0] / h;
    up[0] = right[1] * f[2] - right[2] * f[1];
    up[1] = right[2] * f[0] - right[0] * f[2];
    up[2] = right[0] * f[1] - right[1] * f[0];
    return true;
}

template <typename T>
void Put(std::vector<std::uint8_t>& out, const T& value) {
    const auto* p = reinterpret_cast<const std::uint8_t*>(&value);
    out.insert(out.end(), p, p + sizeof(T));
}

template <typename T>
bool Take(std::span<const std::uint8_t> bytes, std::size_t& at, T& value) {
    if (at + sizeof(T) > bytes.size()) return false;
    std::memcpy(&value, bytes.data() + at, sizeof(T));
    at += sizeof(T);
    return true;
}

} // namespace

void BuildPlanes(const View& view, std::uint32_t width, std::uint32_t height, std::uint32_t tile, Planes& out) {
    out.across = width / tile;
    out.down = height / tile;
    for (auto& v : out.x) v.assign(Pad8(out.across + 1), 0.0f);
    for (auto& v : out.y) v.assign(Pad8(out.down + 1), 0.0f);
    const float t = static_cast<float>(tile);
    for (std::size_t i = 0; i <= out.across; ++i) {
        const float ndc = 2.0f * (static_cast<float>(i) * t) / static_cast<float>(width) - 1.0f;
        const Vec3 n = Normalize(Sub(view.right, Scale(view.forward, ndc * view.tanHalfX)));
        out.x[0][i] = n.x;
        out.x[1][i] = n.y;
        out.x[2][i] = n.z;
    }
    for (std::size_t j = 0; j <= out.down; ++j) {
        const float ndc = 1.0f - 2.0f * (static_cast<float>(j) * t) / static_cast<float>(height);
        const Vec3 n = Normalize(Sub(Scale(view.forward, ndc * view.tanHalfY), view.up));
        out.y[0][j] = n.x;
        out.y[1][j] = n.y;
        out.y[2][j] = n.z;
    }
}

void MaterialiseFrusta(const Planes& p, std::span<TileFrustum> out) noexcept {
    for (std::size_t j = 0; j < p.down; ++j) {
        for (std::size_t i = 0; i < p.across; ++i) {
            TileFrustum& f = out[j * p.across + i];
            f.normal[0] = Vec3{ p.y[0][j], p.y[1][j], p.y[2][j] };
            f.normal[1] = Vec3{ -p.x[0][i + 1], -p.x[1][i + 1], -p.x[2][i + 1] };
            f.normal[2] = Vec3{ -p.y[0][j + 1], -p.y[1][j + 1], -p.y[2][j + 1] };
            f.normal[3] = Vec3{ p.x[0][i], p.x[1][i], p.x[2][i] };
        }
    }
}

void Lists::Resize(std::size_t tiles, std::size_t lights) {
    grid.assign(tiles * 2, 0);
    idx.assign(tiles * lights, 0);
    count = 0;
}

void Scratch::Prepare(std::size_t lightCount, std::size_t across, std::size_t down) {
    lights = lightCount;
    padded = Pad8(lightCount);
    words = (padded + 63) / 64;
    dx.assign(padded, 0.0f);
    dy.assign(padded, 0.0f);
    dz.assign(padded, 0.0f);
    r.assign(padded, -1.0f); // a padding light passes no plane: 0 >= 1 is false
    nr.assign(padded, 1.0f);
    const std::size_t planes = std::max(across, down) + 1;
    ge.assign(planes * words, 0);
    le.assign(planes * words, 0);
    col.assign(across * words, 0);
    row.assign(down * words, 0);
}

bool CpuHasAvx2() noexcept {
#if defined(_MSC_VER)
    int info[4] = {};
    __cpuid(info, 0);
    if (info[0] < 7) return false;
    __cpuid(info, 1);
    const bool osxsave = (info[2] & (1 << 27)) != 0;
    const bool avx = (info[2] & (1 << 28)) != 0;
    if (!(osxsave && avx)) return false;
    if ((_xgetbv(0) & 0x6) != 0x6) return false; // the OS saves the ymm registers
    __cpuidex(info, 7, 0);
    return (info[1] & (1 << 5)) != 0;
#else
    return false;
#endif
}

std::size_t BinnedLists(const Planes& planes, Vec3 eye, std::span<const Light> lights, Scratch& s, Lists& out,
                        bool simd) noexcept {
    const std::size_t count = lights.size();
    for (std::size_t l = 0; l < count; ++l) {
        const Light& light = lights[l];
        s.dx[l] = light.centre.x - eye.x;
        s.dy[l] = light.centre.y - eye.y;
        s.dz[l] = light.centre.z - eye.z;
        s.r[l] = light.radius;
        s.nr[l] = -light.radius;
    }
    SlabSets(planes.x, planes.across, s, s.col.data(), simd);
    SlabSets(planes.y, planes.down, s, s.row.data(), simd);
    if (simd) _mm256_zeroupper();

    std::uint32_t kept = 0;
    std::uint32_t* grid = out.grid.data();
    std::uint16_t* idx = out.idx.data();
    const std::size_t words = s.words;
    for (std::size_t j = 0; j < planes.down; ++j) {
        const std::uint64_t* row = s.row.data() + j * words;
        for (std::size_t i = 0; i < planes.across; ++i) {
            const std::uint64_t* col = s.col.data() + i * words;
            const std::uint32_t start = kept;
            for (std::size_t w = 0; w < words; ++w) {
                std::uint64_t bits = row[w] & col[w];
                while (bits != 0) {
                    idx[kept++] = static_cast<std::uint16_t>(w * 64 + LowestBit(bits));
                    bits &= bits - 1;
                }
            }
            grid[0] = start;
            grid[1] = kept - start;
            grid += 2;
        }
    }
    out.count = kept;
    return kept;
}

std::size_t PairsToLists(std::span<const std::uint32_t> pairs, std::size_t lights, Lists& out) noexcept {
    const std::size_t tiles = out.Tiles();
    std::size_t at = 0;
    for (std::size_t t = 0; t < tiles; ++t) {
        const std::size_t start = at;
        const std::size_t end = (t + 1) * lights;
        while (at < pairs.size() && pairs[at] < end) {
            out.idx[at] = static_cast<std::uint16_t>(pairs[at] - t * lights);
            ++at;
        }
        out.grid[2 * t] = static_cast<std::uint32_t>(start);
        out.grid[2 * t + 1] = static_cast<std::uint32_t>(at - start);
    }
    out.count = at;
    return at;
}

void ListsToPairs(const Lists& lists, std::size_t lights, std::vector<std::uint32_t>& pairs) {
    pairs.clear();
    for (std::size_t t = 0; t < lists.Tiles(); ++t) {
        const std::uint32_t start = lists.grid[2 * t], n = lists.grid[2 * t + 1];
        for (std::uint32_t k = 0; k < n; ++k) pairs.push_back(static_cast<std::uint32_t>(t * lights + lists.idx[start + k]));
    }
}

float ShadeTiles(const Lists& lists, const float* att, float* out) noexcept {
    const std::size_t tiles = lists.Tiles();
    float total = 0.0f;
    for (std::size_t t = 0; t < tiles; ++t) {
        const std::uint32_t n = lists.grid[2 * t + 1];
        const std::uint16_t* idx = lists.idx.data() + lists.grid[2 * t];
        float acc = 0.0f;
        for (std::uint32_t k = 0; k < n; ++k) acc += att[idx[k]];
        out[t] = acc;
        total += acc;
    }
    return total;
}

std::size_t CopyLists(const Lists& ready, Lists& out) noexcept {
    std::memcpy(out.grid.data(), ready.grid.data(), ready.grid.size() * sizeof(std::uint32_t));
    std::memcpy(out.idx.data(), ready.idx.data(), ready.count * sizeof(std::uint16_t));
    out.count = ready.count;
    return ready.count;
}

// ---- the pose table ---------------------------------------------------------------------------------------------------

int PoseKey(const PoseSpec& spec, const double eye[3], const double target[3], const double ball[3], double fovy) noexcept {
    if (std::fabs(fovy - spec.fovy) > 1e-6) return -1;
    const double e[3] = { eye[0] - ball[0], eye[1] - ball[1], eye[2] - ball[2] };
    const double rho = Norm3(e);
    if (!(rho > 0.0)) return -1;
    const double u[3] = { e[0] / rho, e[1] / rho, e[2] / rho };
    const double logr = std::log(rho / spec.radius);
    if (!(logr >= spec.lo && logr <= spec.hi)) return -1;
    const int band = std::min(spec.bands - 1, static_cast<int>(std::floor((logr - spec.lo) / (spec.hi - spec.lo) * spec.bands)));
    double t1[3], t2[3];
    if (!Tangents(u, DominantAxis(u), t1, t2)) return -1;
    const double fv[3] = { target[0] - eye[0], target[1] - eye[1], target[2] - eye[2] };
    const double fn = Norm3(fv);
    if (!(fn > 0.0)) return -1;
    const double den = -Dot3(fv, u) / fn;
    if (!(den > 1e-6)) return -1;
    const double scale = rho / spec.radius / (den * fn);
    const double a = Dot3(fv, t1) * scale;
    const double b = Dot3(fv, t2) * scale;
    if (!(a >= -spec.amax && a <= spec.amax && b >= -spec.amax && b <= spec.amax)) return -1;
    const int na = spec.angleCells;
    const int ia = std::min(na - 1, static_cast<int>(std::floor((a + spec.amax) / (2.0 * spec.amax) * na)));
    const int ib = std::min(na - 1, static_cast<int>(std::floor((b + spec.amax) / (2.0 * spec.amax) * na)));
    return ((CubeCell(u, spec.perSide) * spec.bands + band) * na + ia) * na + ib;
}

bool PoseFromCell(const PoseSpec& spec, std::size_t key, const double frac[5], double e[3], double f[3]) noexcept {
    const std::size_t na = static_cast<std::size_t>(spec.angleCells);
    const std::size_t ps = static_cast<std::size_t>(spec.perSide);
    const std::size_t ib = key % na;
    key /= na;
    const std::size_t ia = key % na;
    key /= na;
    const std::size_t band = key % static_cast<std::size_t>(spec.bands);
    const std::size_t cube = key / static_cast<std::size_t>(spec.bands);
    const std::size_t face = cube / (ps * ps), rem = cube % (ps * ps);
    const std::size_t axis = face / 2;
    double d[3] = { 0.0, 0.0, 0.0 };
    d[axis] = (face % 2) != 0 ? -1.0 : 1.0;
    d[(axis + 1) % 3] = -1.0 + 2.0 * (static_cast<double>(rem / ps) + frac[0]) / static_cast<double>(ps);
    d[(axis + 2) % 3] = -1.0 + 2.0 * (static_cast<double>(rem % ps) + frac[1]) / static_cast<double>(ps);
    const double dn = Norm3(d);
    const double u[3] = { d[0] / dn, d[1] / dn, d[2] / dn };
    const double logr = spec.lo + (static_cast<double>(band) + frac[2]) * (spec.hi - spec.lo) / spec.bands;
    const double rho = spec.radius * std::exp(logr);
    const double cellWidth = 2.0 * spec.amax / spec.angleCells;
    const double alpha = (-spec.amax + (static_cast<double>(ia) + frac[3]) * cellWidth) * spec.radius / rho;
    const double beta = (-spec.amax + (static_cast<double>(ib) + frac[4]) * cellWidth) * spec.radius / rho;
    double t1[3], t2[3];
    if (!Tangents(u, static_cast<int>(axis), t1, t2)) return false;
    double fv[3];
    for (int k = 0; k < 3; ++k) {
        fv[k] = -u[k] + alpha * t1[k] + beta * t2[k];
        e[k] = rho * u[k];
    }
    const double fn = Norm3(fv);
    for (int k = 0; k < 3; ++k) f[k] = fv[k] / fn;
    return f[0] * f[0] + f[2] * f[2] > 1e-12;
}

bool CameraSpace(const double e[3], const double f[3], const double q[3], double out[3]) noexcept {
    double right[3], up[3];
    if (!Basis(f, right, up)) return false;
    const double d[3] = { q[0] - e[0], q[1] - e[1], q[2] - e[2] };
    out[0] = Dot3(right, d);
    out[1] = Dot3(up, d);
    out[2] = Dot3(f, d);
    return true;
}

std::size_t TableLists(const PoseTable& table, std::size_t key, Lists& out) noexcept {
    const std::uint8_t* p = table.blob.data() + table.offsets[key];
    const std::size_t tiles = table.tiles;
    std::uint32_t at = 0;
    std::uint32_t* grid = out.grid.data();
    for (std::size_t t = 0; t < tiles; ++t) {
        std::uint16_t n;
        std::memcpy(&n, p + 2 * t, sizeof n);
        grid[2 * t] = at;
        grid[2 * t + 1] = n;
        at += n;
    }
    std::memcpy(out.idx.data(), p + 2 * tiles, static_cast<std::size_t>(at) * 2);
    out.count = at;
    return at;
}

void FlushCell(const PoseTable& table, std::size_t key) noexcept {
    const std::uint8_t* p = table.blob.data() + table.offsets[key];
    const std::uint8_t* end = table.blob.data() + table.offsets[key + 1];
    for (; p < end; p += 64) _mm_clflush(p);
    if (end > table.blob.data()) _mm_clflush(end - 1);
    _mm_clflush(&table.offsets[key]);
    _mm_clflush(&table.offsets[key + 1]);
    _mm_mfence();
}

std::vector<std::uint8_t> SerialiseTable(const PoseTable& t) {
    std::vector<std::uint8_t> out;
    out.reserve(96 + t.Bytes());
    out.insert(out.end(), { 'X', '1', '6', '4' });
    Put(out, std::int32_t{ 1 });
    Put(out, static_cast<std::int32_t>(t.spec.perSide));
    Put(out, static_cast<std::int32_t>(t.spec.bands));
    Put(out, static_cast<std::int32_t>(t.spec.angleCells));
    Put(out, static_cast<std::int32_t>(t.tiles));
    Put(out, static_cast<std::int32_t>(t.lights));
    Put(out, std::int32_t{ 0 });
    Put(out, t.spec.lo);
    Put(out, t.spec.hi);
    Put(out, t.spec.amax);
    Put(out, t.spec.fovy);
    Put(out, t.spec.radius);
    Put(out, static_cast<std::uint64_t>(t.spec.Cells()));
    Put(out, static_cast<std::uint64_t>(t.blob.size()));
    const auto* off = reinterpret_cast<const std::uint8_t*>(t.offsets.data());
    out.insert(out.end(), off, off + t.offsets.size() * 8);
    out.insert(out.end(), t.blob.begin(), t.blob.end());
    return out;
}

bool ParseTable(std::span<const std::uint8_t> bytes, PoseTable& t, std::string& err) {
    std::size_t at = 4;
    std::int32_t version = 0, perSide = 0, bands = 0, angleCells = 0, tiles = 0, lights = 0, zero = 0;
    std::uint64_t cells = 0, blobBytes = 0;
    if (bytes.size() < 4 || std::memcmp(bytes.data(), "X164", 4) != 0) {
        err = "not an X164 table (bad magic)";
        return false;
    }
    if (!Take(bytes, at, version) || !Take(bytes, at, perSide) || !Take(bytes, at, bands) || !Take(bytes, at, angleCells) ||
        !Take(bytes, at, tiles) || !Take(bytes, at, lights) || !Take(bytes, at, zero) || !Take(bytes, at, t.spec.lo) ||
        !Take(bytes, at, t.spec.hi) || !Take(bytes, at, t.spec.amax) || !Take(bytes, at, t.spec.fovy) ||
        !Take(bytes, at, t.spec.radius) || !Take(bytes, at, cells) || !Take(bytes, at, blobBytes)) {
        err = "the table header is cut short";
        return false;
    }
    t.spec.perSide = perSide;
    t.spec.bands = bands;
    t.spec.angleCells = angleCells;
    if (version != 1 || tiles < 1 || lights < 1 || lights > 65535 || !t.spec.Valid() || cells != t.spec.Cells()) {
        err = "the table header is not a valid version 1 header";
        return false;
    }
    if (bytes.size() - at != (cells + 1) * 8 + blobBytes) {
        err = "the table has " + std::to_string(bytes.size()) + " bytes, its header asks for " +
              std::to_string(at + (cells + 1) * 8 + blobBytes);
        return false;
    }
    t.tiles = static_cast<std::size_t>(tiles);
    t.lights = static_cast<std::size_t>(lights);
    t.offsets.resize(cells + 1);
    std::memcpy(t.offsets.data(), bytes.data() + at, (cells + 1) * 8);
    at += (cells + 1) * 8;
    t.blob.assign(bytes.begin() + static_cast<std::ptrdiff_t>(at), bytes.end());
    if (t.offsets.front() != 0 || t.offsets.back() != blobBytes) {
        err = "the table offsets do not span its blob";
        return false;
    }
    for (std::size_t k = 0; k < cells; ++k) {
        const std::uint64_t a = t.offsets[k], b = t.offsets[k + 1];
        if (b < a) {
            err = "the table offsets decrease";
            return false;
        }
        if (b == a) continue;
        if (b - a < 2 * t.tiles) {
            err = "a table cell is shorter than its counts";
            return false;
        }
        std::uint64_t pairs = 0;
        for (std::size_t tile = 0; tile < t.tiles; ++tile) {
            std::uint16_t n;
            std::memcpy(&n, t.blob.data() + a + 2 * tile, sizeof n);
            pairs += n;
        }
        if (b - a != 2 * t.tiles + 2 * pairs || pairs > t.tiles * t.lights) {
            err = "a table cell's counts do not match its length";
            return false;
        }
    }
    return true;
}

bool ReadTable(const std::string& path, PoseTable& table, std::string& err) {
    std::ifstream in(path, std::ios::binary);
    if (!in) {
        err = "cannot open table " + path;
        return false;
    }
    const std::vector<char> raw((std::istreambuf_iterator<char>(in)), std::istreambuf_iterator<char>());
    if (!ParseTable(std::span<const std::uint8_t>(reinterpret_cast<const std::uint8_t*>(raw.data()), raw.size()), table, err)) {
        err = path + ": " + err;
        return false;
    }
    return true;
}

bool FillTable(const PoseSpec& spec, std::span<const Light> lights, const FillOptions& o, PoseTable& table,
               FillStats& stats, bool simd) {
    const std::size_t count = lights.size();
    const std::size_t across = o.width / o.tile, down = o.height / o.tile, tiles = across * down;
    const std::size_t cells = spec.Cells();
    table.spec = spec;
    table.tiles = tiles;
    table.lights = count;
    table.offsets.assign(cells + 1, 0);
    table.blob.clear();
    stats = FillStats{};
    stats.cells = cells;

    View cam;
    cam.forward = Vec3{ 0.0f, 0.0f, 1.0f };
    cam.right = Vec3{ 1.0f, 0.0f, 0.0f };
    cam.up = Vec3{ 0.0f, 1.0f, 0.0f };
    cam.tanHalfY = std::tan(static_cast<float>(spec.fovy) * kPi / 360.0f);
    cam.tanHalfX = cam.tanHalfY * (static_cast<float>(o.width) / static_cast<float>(o.height));
    Planes planes;
    BuildPlanes(cam, o.width, o.height, o.tile, planes);
    Scratch scratch;
    scratch.Prepare(count, across, down);
    Lists lists;
    lists.Resize(tiles, count);

    const int n = std::max(2, o.samples);
    std::size_t lattice = 1;
    for (int k = 0; k < 5; ++k) lattice *= static_cast<std::size_t>(n);
    struct Pose {
        double e[3], f[3], right[3], up[3], k;
    };
    std::vector<Pose> poses(lattice);
    std::vector<double> centre(count * 3), delta(count);
    std::vector<Light> grown(count);
    const double half[5] = { 0.5, 0.5, 0.5, 0.5, 0.5 };

    for (std::size_t key = 0; key < cells; ++key) {
        table.offsets[key + 1] = table.blob.size();
        Pose c{};
        if (!PoseFromCell(spec, key, half, c.e, c.f) || !Basis(c.f, c.right, c.up)) {
            ++stats.skippedDegenerate;
            continue;
        }
        const double rhoC = Norm3(c.e);
        bool ok = true, aboveCap = true;
        for (std::size_t s = 0; s < lattice && ok; ++s) {
            double frac[5];
            std::size_t code = s;
            for (int k = 0; k < 5; ++k) {
                frac[k] = static_cast<double>(code % static_cast<std::size_t>(n)) / static_cast<double>(n - 1);
                code /= static_cast<std::size_t>(n);
            }
            Pose& p = poses[s];
            ok = PoseFromCell(spec, key, frac, p.e, p.f) && Basis(p.f, p.right, p.up);
            if (!ok) break;
            const double rho = Norm3(p.e);
            p.k = rhoC / rho;
            if (p.e[1] / rho <= o.capY) aboveCap = false;
        }
        if (!ok) {
            ++stats.skippedDegenerate;
            continue;
        }
        if (aboveCap) {
            ++stats.skippedCap;
            continue;
        }
        for (std::size_t l = 0; l < count; ++l) {
            const double q[3] = { lights[l].centre.x, lights[l].centre.y, lights[l].centre.z };
            const double d[3] = { q[0] - c.e[0], q[1] - c.e[1], q[2] - c.e[2] };
            centre[3 * l] = Dot3(c.right, d);
            centre[3 * l + 1] = Dot3(c.up, d);
            centre[3 * l + 2] = Dot3(c.f, d);
            delta[l] = 0.0;
        }
        for (std::size_t s = 0; s < lattice; ++s) {
            const Pose& p = poses[s];
            for (std::size_t l = 0; l < count; ++l) {
                const double d[3] = { lights[l].centre.x - p.e[0], lights[l].centre.y - p.e[1], lights[l].centre.z - p.e[2] };
                const double v[3] = { p.k * Dot3(p.right, d) - centre[3 * l], p.k * Dot3(p.up, d) - centre[3 * l + 1],
                                      p.k * Dot3(p.f, d) - centre[3 * l + 2] };
                const double grow = Norm3(v) + std::max(0.0, (p.k - 1.0) * static_cast<double>(lights[l].radius));
                if (grow > delta[l]) delta[l] = grow;
            }
        }
        for (std::size_t l = 0; l < count; ++l) {
            const double add = o.marginScale * delta[l] + o.absEps * spec.radius;
            stats.deltaSum += add / spec.radius;
            stats.deltaMax = std::max(stats.deltaMax, add / spec.radius);
            grown[l].centre = Vec3{ static_cast<float>(centre[3 * l]), static_cast<float>(centre[3 * l + 1]),
                                    static_cast<float>(centre[3 * l + 2]) };
            grown[l].radius = static_cast<float>(static_cast<double>(lights[l].radius) + add);
        }
        const std::size_t kept = BinnedLists(planes, Vec3{}, grown, scratch, lists, simd);
        const std::size_t at = table.blob.size();
        table.blob.resize(at + 2 * tiles + 2 * kept);
        std::uint8_t* out = table.blob.data() + at;
        for (std::size_t t = 0; t < tiles; ++t) {
            const auto c16 = static_cast<std::uint16_t>(lists.grid[2 * t + 1]);
            std::memcpy(out + 2 * t, &c16, sizeof c16);
        }
        std::memcpy(out + 2 * tiles, lists.idx.data(), 2 * kept);
        table.offsets[key + 1] = table.blob.size();
        ++stats.filled;
        stats.pairs += kept;
        if (o.maxBytes != 0 && table.Bytes() > o.maxBytes) {
            stats.tooLarge = true;
            return false;
        }
    }
    return true;
}

} // namespace nosp::x164
