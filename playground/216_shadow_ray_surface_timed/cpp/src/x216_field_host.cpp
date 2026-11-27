// Idea 216: the host side of winner 183's field. Every formula here is idea 179's (x179_field.hpp, included by path
// and called; nothing is copied). Built with /arch:AVX2, as idea 179's tool. See x216_field_host.hpp.
#include "x216_field_host.hpp"

#include "179_curved_occlusion_large_meshes/cpp/src/x179_field.hpp"

#include <fstream>
#include <iterator>
#include <stdexcept>

namespace nosp::x216 {

namespace x179 = nosp::x179;

struct FieldHost {
    x179::FieldModel m;
    FieldInfo info;
    std::vector<float> w;        // the weight row of the last light: [a, b0, w...]
    x179::ViewTerms terms;       // the view terms of the last light
    std::vector<float> decoded;  // the half table as float32 (CPU scorers only)
};

struct StoredHost {
    x179::MaskFile m;
};

namespace {

std::vector<char> ReadAll(const std::string& path) {
    std::ifstream in(path, std::ios::binary);
    if (!in) throw std::runtime_error("cannot open " + path);
    return std::vector<char>((std::istreambuf_iterator<char>(in)), std::istreambuf_iterator<char>());
}

}  // namespace

FieldHost* LoadField(const std::string& path) {
    auto* h = new FieldHost();
    try {
        h->m = x179::ParseField(ReadAll(path), path);
    } catch (...) {
        delete h;
        throw;
    }
    const x179::FieldModel& m = h->m;
    h->info.kind = m.kind;
    h->info.D = m.D;
    h->info.K = m.K;
    h->info.U = m.U;
    h->info.tau = m.tau;
    h->info.radius = m.radius;
    h->info.rhoMin = m.rhoMin;
    h->info.rhoMax = m.rhoMax;
    for (int i = 0; i < 3; ++i) h->info.centre[i] = m.centre[i];
    h->info.unitsCrc = m.unitsCrc;
    h->info.uniformTheta = m.D % 4 == 0 && m.D <= 256;
    h->info.hostMaths = m.kind == x179::kKindAtlas || m.kind == x179::kKindOneSet;
    h->w.assign(m.SetSize(), 0.0f);
    return h;
}

void FreeField(FieldHost* h) noexcept { delete h; }

const FieldInfo& InfoOf(const FieldHost* h) noexcept { return h->info; }

std::size_t ThetaSize(const FieldHost* h) noexcept { return h->m.ThetaSize(); }

std::uint32_t CentroidCrc(const float* xyz, std::size_t floats) { return x179::Crc32(xyz, floats * sizeof(float)); }

std::vector<std::uint32_t> HalfTable(const FieldHost* h, const std::vector<float>& xn) {
    return x179::BuildHalfTable(h->m, xn);
}

void SetCpuTable(FieldHost* h, const std::vector<std::uint32_t>& half) { h->decoded = x179::DecodeHalfTable(half); }

bool HostWeights(FieldHost* h, float x, float y, float z) noexcept {
    h->terms = x179::TermsOf(h->m.centre, h->m.radius, x, y, z);
    if (!x179::InsideShells(h->m, h->terms.rho)) return false;
    x179::WeightsFor(h->m, h->terms, h->w.data());
    return true;
}

void HostCoefficients(FieldHost* h, float* theta) noexcept { x179::Coefficients(h->m, h->w.data(), h->terms, theta); }

void ScoreCpuScalar(const FieldHost* h, const float* xn, std::size_t units, const float* theta, float* out) {
    if (h->decoded.size() != units * 2 * std::size_t{ h->m.D }) throw std::runtime_error("the CPU table is not set for these units");
    x179::ScoreUnitsScalar(h->decoded.data(), xn, units, h->m.D, theta, out);
}

void ScoreCpuAvx2(const FieldHost* h, const float* xn, std::size_t units, const float* theta, float* out) {
    if (h->decoded.size() != units * 2 * std::size_t{ h->m.D }) throw std::runtime_error("the CPU table is not set for these units");
    if (x179::CpuHasAvx2Fma()) x179::ScoreUnitsAvx2(h->decoded.data(), xn, units, h->m.D, theta, out);
    else x179::ScoreUnitsScalar(h->decoded.data(), xn, units, h->m.D, theta, out);
}

StoredHost* LoadStored(const std::string& path) {
    auto* s = new StoredHost();
    try {
        s->m = x179::ParseMask(ReadAll(path), path);
    } catch (...) {
        delete s;
        throw;
    }
    return s;
}

void FreeStored(StoredHost* s) noexcept { delete s; }
std::uint32_t StoredRows(const StoredHost* s) noexcept { return s->m.K; }
std::uint32_t StoredUnits(const StoredHost* s) noexcept { return s->m.U; }
std::uint32_t StoredWords(const StoredHost* s) noexcept { return s->m.words; }
const std::vector<std::uint32_t>& StoredBits(const StoredHost* s) noexcept { return s->m.bits; }

std::uint32_t NearestStoredRow(const StoredHost* s, float x, float y, float z) noexcept {
    const x179::ViewTerms t = x179::TermsOf(s->m.centre, s->m.radius, x, y, z);
    return x179::NearestMaskRow(s->m, t);
}

}  // namespace nosp::x216
