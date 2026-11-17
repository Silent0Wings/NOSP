// Idea 140: the keep-mask table, its key and the bitmask cull (declarations in x140_table.hpp).

#include "x140_table.hpp"

#include <algorithm>
#include <bit>
#include <cmath>
#include <cstring>
#include <fstream>
#include <iterator>

namespace nosp::x140 {

namespace {

template <typename T>
bool Take(std::span<const std::uint8_t> bytes, std::size_t& at, T& value) {
    if (at + sizeof(T) > bytes.size()) return false;
    std::memcpy(&value, bytes.data() + at, sizeof(T));
    at += sizeof(T);
    return true;
}

int Cell(double c, double dominant, int perSide) noexcept {
    const double x = std::floor((c / dominant + 1.0) * 0.5 * static_cast<double>(perSide));
    if (!(x >= 0.0)) return 0; // also NaN
    return x > static_cast<double>(perSide - 1) ? perSide - 1 : static_cast<int>(x);
}

} // namespace

int CubeCell(const double d[3], int perSide) noexcept {
    int axis = 0;
    double dominant = std::fabs(d[0]);
    for (int k = 1; k < 3; ++k) {
        if (std::fabs(d[k]) > dominant) { // strict: the first maximum wins, as numpy's argmax
            dominant = std::fabs(d[k]);
            axis = k;
        }
    }
    const int negative = d[axis] < 0.0 ? 1 : 0;
    if (!(dominant > 0.0)) return 0;
    const int u = Cell(d[(axis + 1) % 3], dominant, perSide);
    const int v = Cell(d[(axis + 2) % 3], dominant, perSide);
    return (axis * 2 + negative) * perSide * perSide + u * perSide + v;
}

int Band(double logr, double lo, double hi, int bands) noexcept {
    if (!std::isfinite(logr) || !(hi > lo) || logr < lo || logr > hi || bands < 1) return -1;
    const double x = std::floor((logr - lo) / (hi - lo) * static_cast<double>(bands));
    return x >= static_cast<double>(bands - 1) ? bands - 1 : static_cast<int>(x);
}

int TableKey(const double d[3], double logr, int perSide, int bands, double lo, double hi) noexcept {
    const int band = Band(logr, lo, hi, bands);
    if (band < 0) return -1;
    return CubeCell(d, perSide) * bands + band;
}

bool ParseTable(std::span<const std::uint8_t> bytes, KeepTable& out, std::string& err) {
    std::size_t at = 0;
    std::int32_t version = 0, perSide = 0, bands = 0, tiles = 0, lights = 0, entries = 0;
    double lo = 0.0, hi = 0.0;
    if (bytes.size() < 4 || std::memcmp(bytes.data(), "X140", 4) != 0) {
        err = "the table does not start with X140";
        return false;
    }
    at = 4;
    if (!(Take(bytes, at, version) && Take(bytes, at, perSide) && Take(bytes, at, bands) && Take(bytes, at, lo) &&
          Take(bytes, at, hi) && Take(bytes, at, tiles) && Take(bytes, at, lights) && Take(bytes, at, entries))) {
        err = "the table header is cut short";
        return false;
    }
    if (version != 1) {
        err = "table version " + std::to_string(version) + ", expected 1";
        return false;
    }
    if (perSide < 1 || bands < 1 || tiles < 1 || lights < 8 || lights % 8 != 0 || !(hi > lo) ||
        entries != 6 * perSide * perSide * bands) {
        err = "bad table fields (per_side, bands, tiles, lights a multiple of 8, lo < hi, K = 6 per_side^2 bands)";
        return false;
    }
    out.perSide = perSide;
    out.bands = bands;
    out.lo = lo;
    out.hi = hi;
    out.tiles = static_cast<std::size_t>(tiles);
    out.lights = static_cast<std::size_t>(lights);
    out.entries = static_cast<std::size_t>(entries);
    out.rowBytes = out.tiles * out.lights / 8;
    const std::size_t need = at + out.entries + out.entries * out.rowBytes;
    if (bytes.size() != need) {
        err = "the table has " + std::to_string(bytes.size()) + " bytes, expected " + std::to_string(need);
        return false;
    }
    out.status.assign(bytes.begin() + static_cast<std::ptrdiff_t>(at),
                      bytes.begin() + static_cast<std::ptrdiff_t>(at + out.entries));
    for (const std::uint8_t s : out.status) {
        if (s > 2) {
            err = "a table status is not 0, 1 or 2";
            return false;
        }
    }
    at += out.entries;
    out.masks.assign(bytes.begin() + static_cast<std::ptrdiff_t>(at), bytes.end());
    return true;
}

bool ReadTable(const std::string& path, KeepTable& out, std::string& err) {
    std::ifstream in(path, std::ios::binary);
    if (!in) {
        err = "cannot open table " + path;
        return false;
    }
    const std::vector<std::uint8_t> bytes((std::istreambuf_iterator<char>(in)), std::istreambuf_iterator<char>());
    if (!ParseTable(bytes, out, err)) {
        err = path + ": " + err;
        return false;
    }
    return true;
}

std::size_t CullBits(std::span<const nosp::x106::TileFrustum> frusta, nosp::x106::Vec3 eye,
                     std::span<const nosp::x106::Light> lights, const std::uint8_t* bits, std::span<std::uint32_t> out,
                     std::uint64_t& tests) noexcept {
    std::size_t kept = 0;
    const std::size_t count = lights.size();
    const std::size_t tileBytes = count / 8;
    for (std::size_t t = 0; t < frusta.size(); ++t) {
        const std::uint8_t* row = bits + t * tileBytes;
        for (std::size_t base = 0; base < count; base += 64) {
            const std::size_t take = std::min<std::size_t>(8, (count - base) / 8);
            std::uint64_t word = 0;
            std::memcpy(&word, row + base / 8, take); // little endian: bit k of the word is light base + k
            while (word != 0) {
                const std::size_t l = base + static_cast<std::size_t>(std::countr_zero(word));
                word &= word - 1;
                ++tests;
                if (nosp::x106::Inside(frusta[t], eye, lights[l])) out[kept++] = static_cast<std::uint32_t>(t * count + l);
            }
        }
    }
    return kept;
}

} // namespace nosp::x140
