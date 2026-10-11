#include "nosp/spatial/ConditionalSurfaceField.hpp"

#include "nosp/spatial/DatasetSchema.hpp" // ComputeCRC32

#include <cmath>
#include <cstring>
#include <fstream>
#include <iterator>

namespace nosp::spatial {

namespace {

constexpr char kFieldMagic[8] = { 'N', 'O', 'S', 'P', 'F', 'L', 'D', '1' };
constexpr std::uint32_t kFieldVersion = 1;

struct Writer {
    std::vector<std::uint8_t> bytes;
    void Raw(const void* p, std::size_t n) {
        const auto* b = static_cast<const std::uint8_t*>(p);
        bytes.insert(bytes.end(), b, b + n);
    }
    template <typename T>
    void Put(const T& v) { Raw(&v, sizeof(T)); }
    void Floats(const std::vector<float>& v) { Raw(v.data(), v.size() * sizeof(float)); }
};

struct Reader {
    const std::vector<std::uint8_t>& bytes;
    std::size_t pos = 0;
    bool ok = true;
    void Raw(void* p, std::size_t n) {
        if (!ok || pos + n > bytes.size()) {
            ok = false;
            return;
        }
        std::memcpy(p, bytes.data() + pos, n);
        pos += n;
    }
    template <typename T>
    void Get(T& v) { Raw(&v, sizeof(T)); }
    void Floats(std::vector<float>& v, std::size_t n) {
        v.resize(n);
        Raw(v.data(), n * sizeof(float));
    }
};

void SetErr(std::string* err, const std::string& msg) {
    if (err) *err = msg;
}

/// omega and rho of a camera position; a camera at the centre falls back to
/// omega = +Z, rho = 0 (no meaningful direction exists there).
void ViewTerms(const FieldFrame& fr, Vector3 eye, double omega[3], double& rho) noexcept {
    const double dx = double(eye.x) - fr.center.x;
    const double dy = double(eye.y) - fr.center.y;
    const double dz = double(eye.z) - fr.center.z;
    const double len = std::sqrt(dx * dx + dy * dy + dz * dz);
    if (!(len > 1e-12)) {
        omega[0] = 0.0;
        omega[1] = 0.0;
        omega[2] = 1.0;
        rho = 0.0;
        return;
    }
    omega[0] = dx / len;
    omega[1] = dy / len;
    omega[2] = dz / len;
    rho = std::log(len / double(fr.radius));
}

} // namespace

bool SaveFieldFile(const std::filesystem::path& path, const FieldParams& p, std::string* err) {
    const std::size_t D = p.D;
    if (D == 0 || p.G.size() != 3 * D || p.H.size() != 3 * D || p.S.size() != D ||
        p.Phi.size() != D || p.weights.empty() || p.weights.size() % (D + 2) != 0) {
        SetErr(err, "SaveFieldFile: inconsistent FieldParams sizes");
        return false;
    }
    Writer w;
    w.Raw(kFieldMagic, 8);
    w.Put(kFieldVersion);
    w.Put(p.D);
    w.Put(static_cast<std::uint32_t>(p.WeightSetCount()));
    w.Put(p.sigmaX);
    w.Put(p.sigmaOmega);
    w.Put(p.sigmaRho);
    w.Put(p.rffSeed);
    w.Put(p.tau);
    w.Put(p.frame.center.x);
    w.Put(p.frame.center.y);
    w.Put(p.frame.center.z);
    w.Put(p.frame.radius);
    w.Floats(p.G);
    w.Floats(p.H);
    w.Floats(p.S);
    w.Floats(p.Phi);
    w.Floats(p.weights);
    const std::uint32_t crc = ComputeCRC32(w.bytes.data(), w.bytes.size());
    w.Put(crc);
    std::ofstream out(path, std::ios::binary | std::ios::trunc);
    if (!out) {
        SetErr(err, "SaveFieldFile: cannot open " + path.string());
        return false;
    }
    out.write(reinterpret_cast<const char*>(w.bytes.data()), std::streamsize(w.bytes.size()));
    if (!out) {
        SetErr(err, "SaveFieldFile: write failed for " + path.string());
        return false;
    }
    return true;
}

bool LoadFieldFile(const std::filesystem::path& path, FieldParams& out, std::string* err) {
    std::ifstream in(path, std::ios::binary);
    if (!in) {
        SetErr(err, "LoadFieldFile: cannot open " + path.string());
        return false;
    }
    std::vector<std::uint8_t> bytes((std::istreambuf_iterator<char>(in)), std::istreambuf_iterator<char>());
    if (bytes.size() < 8 + 4 * 3 + 4) {
        SetErr(err, "LoadFieldFile: file too short");
        return false;
    }
    std::uint32_t storedCrc = 0;
    std::memcpy(&storedCrc, bytes.data() + bytes.size() - 4, 4);
    if (ComputeCRC32(bytes.data(), bytes.size() - 4) != storedCrc) {
        SetErr(err, "LoadFieldFile: CRC mismatch");
        return false;
    }
    Reader r{ bytes };
    char magic[8];
    r.Raw(magic, 8);
    if (std::memcmp(magic, kFieldMagic, 8) != 0) {
        SetErr(err, "LoadFieldFile: bad magic");
        return false;
    }
    std::uint32_t version = 0, K = 0;
    FieldParams p;
    r.Get(version);
    r.Get(p.D);
    r.Get(K);
    if (version != kFieldVersion || p.D == 0 || K == 0) {
        SetErr(err, "LoadFieldFile: unsupported version or empty field");
        return false;
    }
    r.Get(p.sigmaX);
    r.Get(p.sigmaOmega);
    r.Get(p.sigmaRho);
    r.Get(p.rffSeed);
    r.Get(p.tau);
    r.Get(p.frame.center.x);
    r.Get(p.frame.center.y);
    r.Get(p.frame.center.z);
    r.Get(p.frame.radius);
    const std::size_t D = p.D;
    const std::size_t expected = r.pos + (3 * D + 3 * D + D + D + std::size_t(K) * (D + 2)) * 4 + 4;
    if (expected != bytes.size()) {
        SetErr(err, "LoadFieldFile: size mismatch");
        return false;
    }
    r.Floats(p.G, 3 * D);
    r.Floats(p.H, 3 * D);
    r.Floats(p.S, D);
    r.Floats(p.Phi, D);
    r.Floats(p.weights, std::size_t(K) * (D + 2));
    if (!r.ok || !(p.frame.radius > 0.0f)) {
        SetErr(err, "LoadFieldFile: truncated or invalid frame");
        return false;
    }
    out = std::move(p);
    return true;
}

ConditionalSurfaceField::ConditionalSurfaceField(const FieldParams& params,
                                                 std::span<const Vector3> unitPoints)
    : params_(params), unitCount_(unitPoints.size()), points_(unitPoints.begin(), unitPoints.end()) {
    const std::size_t D = params_.D;
    pointsN_.resize(unitCount_);
    cosSin_.assign(unitCount_ * 2 * D, 0.0f);
    for (std::size_t j = 0; j < unitCount_; ++j) {
        const Vector3 xn = Normalize(points_[j]);
        pointsN_[j] = xn;
        float* row = cosSin_.data() + j * 2 * D;
        for (std::size_t k = 0; k < D; ++k) {
            const double A = double(params_.G[3 * k]) * xn.x + double(params_.G[3 * k + 1]) * xn.y +
                             double(params_.G[3 * k + 2]) * xn.z;
            row[k] = static_cast<float>(std::cos(A));
            row[D + k] = static_cast<float>(std::sin(A));
        }
    }
}

Vector3 ConditionalSurfaceField::Normalize(Vector3 x) const noexcept {
    const float inv = 1.0f / params_.frame.radius;
    return { (x.x - params_.frame.center.x) * inv, (x.y - params_.frame.center.y) * inv,
             (x.z - params_.frame.center.z) * inv };
}

void ConditionalSurfaceField::Coefficients(Vector3 eye, std::span<float> theta) const noexcept {
    if (params_.WeightSetCount() == 0) return;
    CoefficientsFor(params_.WeightSet(0), eye, theta);
}

void ConditionalSurfaceField::CoefficientsFor(std::span<const float> ws, Vector3 eye,
                                              std::span<float> theta) const noexcept {
    const std::size_t D = params_.D;
    if (ws.size() < D + 2 || theta.size() < 2 * D + 2) return;
    double omega[3];
    double rho = 0.0;
    ViewTerms(params_.frame, eye, omega, rho);
    theta[0] = ws[0];
    theta[1] = ws[1];
    for (std::size_t k = 0; k < D; ++k) {
        const double u = double(params_.H[3 * k]) * omega[0] + double(params_.H[3 * k + 1]) * omega[1] +
                         double(params_.H[3 * k + 2]) * omega[2] + double(params_.S[k]) * rho +
                         double(params_.Phi[k]);
        const double w = ws[2 + k];
        theta[2 + k] = static_cast<float>(w * std::cos(u));
        theta[2 + D + k] = static_cast<float>(w * std::sin(u));
    }
}

void ConditionalSurfaceField::EvaluateUnits(std::span<const float> theta, Vector3 eye,
                                            std::span<float> fOut) const noexcept {
    const std::size_t D = params_.D;
    if (theta.size() < 2 * D + 2 || fOut.size() < unitCount_) return;
    double omega[3];
    double rho = 0.0;
    ViewTerms(params_.frame, eye, omega, rho);
    const float a = theta[0];
    const float b0 = theta[1];
    const float* alpha = theta.data() + 2;
    const float* beta = theta.data() + 2 + D;
    const float ox = float(omega[0]), oy = float(omega[1]), oz = float(omega[2]);
    for (std::size_t j = 0; j < unitCount_; ++j) {
        const Vector3& xn = pointsN_[j];
        const float* c = cosSin_.data() + j * 2 * D;
        const float* s = c + D;
        float acc = 0.0f;
        for (std::size_t k = 0; k < D; ++k) acc += c[k] * alpha[k] - s[k] * beta[k];
        fOut[j] = a * (xn.x * ox + xn.y * oy + xn.z * oz) + b0 + acc;
    }
}

float ConditionalSurfaceField::EvaluatePoint(std::span<const float> theta, Vector3 eye,
                                             Vector3 x) const noexcept {
    const std::size_t D = params_.D;
    if (theta.size() < 2 * D + 2) return 0.0f;
    double omega[3];
    double rho = 0.0;
    ViewTerms(params_.frame, eye, omega, rho);
    const Vector3 xn = Normalize(x);
    double acc = 0.0;
    for (std::size_t k = 0; k < D; ++k) {
        const double A = double(params_.G[3 * k]) * xn.x + double(params_.G[3 * k + 1]) * xn.y +
                         double(params_.G[3 * k + 2]) * xn.z;
        acc += std::cos(A) * theta[2 + k] - std::sin(A) * theta[2 + D + k];
    }
    const double eta = xn.x * omega[0] + xn.y * omega[1] + xn.z * omega[2];
    return static_cast<float>(double(theta[0]) * eta + theta[1] + acc);
}

double ConditionalSurfaceField::EvaluateDirect(std::span<const float> ws, Vector3 eye,
                                               Vector3 x) const noexcept {
    const std::size_t D = params_.D;
    if (ws.size() < D + 2) return 0.0;
    double omega[3];
    double rho = 0.0;
    ViewTerms(params_.frame, eye, omega, rho);
    const double inv = 1.0 / double(params_.frame.radius);
    const double xn[3] = { (double(x.x) - params_.frame.center.x) * inv,
                           (double(x.y) - params_.frame.center.y) * inv,
                           (double(x.z) - params_.frame.center.z) * inv };
    double acc = 0.0;
    for (std::size_t k = 0; k < D; ++k) {
        const double arg = double(params_.G[3 * k]) * xn[0] + double(params_.G[3 * k + 1]) * xn[1] +
                           double(params_.G[3 * k + 2]) * xn[2] + double(params_.H[3 * k]) * omega[0] +
                           double(params_.H[3 * k + 1]) * omega[1] + double(params_.H[3 * k + 2]) * omega[2] +
                           double(params_.S[k]) * rho + double(params_.Phi[k]);
        acc += double(ws[2 + k]) * std::cos(arg);
    }
    const double eta = xn[0] * omega[0] + xn[1] * omega[1] + xn[2] * omega[2];
    return double(ws[0]) * eta + double(ws[1]) + acc;
}

float ConditionalSurfaceField::LipschitzX(std::span<const float> ws) const noexcept {
    const std::size_t D = params_.D;
    if (ws.size() < D + 2) return 0.0f;
    double L = std::abs(double(ws[0]));
    for (std::size_t k = 0; k < D; ++k) {
        const double gx = params_.G[3 * k], gy = params_.G[3 * k + 1], gz = params_.G[3 * k + 2];
        L += std::abs(double(ws[2 + k])) * std::sqrt(gx * gx + gy * gy + gz * gz);
    }
    return static_cast<float>(L);
}

} // namespace nosp::spatial
