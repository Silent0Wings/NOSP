#include "nosp/neural/PoseTensorEncoder.hpp"

#include "nosp/camera/CameraQuaternion.hpp"

#include <algorithm>
#include <cmath>

namespace nosp::neural {

namespace {

constexpr double kPi = 3.14159265358979323846;

} // namespace

void PoseTensorEncoder::Encode(const Camera3D& camera,
                               const BoundingSphere& bounds,
                               std::span<float> outTensor,
                               bool includeFourier) {
    if (outTensor.size() < kBaseFeatureDim) return;

    const double rBound = (bounds.radius > 1e-6f) ? double(bounds.radius) : 1e-6;

    // 1. Relative position & radius
    const double dx = double(camera.position.x) - double(bounds.center.x);
    const double dy = double(camera.position.y) - double(bounds.center.y);
    const double dz = double(camera.position.z) - double(bounds.center.z);
    const double r = std::sqrt(dx * dx + dy * dy + dz * dz);

    // 2. Normalized unit direction vector u
    double ux = 0.0;
    double uy = 0.0;
    double uz = 1.0;
    if (r > 1e-7) {
        ux = dx / r;
        uy = dy / r;
        uz = dz / r;
    }

    // 3. Position normalized by bounding sphere radius
    const double pHatX = dx / rBound;
    const double pHatY = dy / rBound;
    const double pHatZ = dz / rBound;
    const double rNorm = r / rBound;

    // 4. Spherical angles: azimuth theta, elevation phi
    const double theta = std::atan2(uz, ux); // [-pi, pi]
    const double clampedUy = std::max(-1.0, std::min(1.0, uy));
    const double phi = std::asin(clampedUy); // [-pi/2, pi/2]

    // 5. Trigonometric encodings
    const double sinTheta = std::sin(theta);
    const double cosTheta = std::cos(theta);
    const double sinPhi = std::sin(phi);
    const double cosPhi = std::cos(phi);

    // 6. FOV in radians
    const double fovRad = double(camera.fovy) * (kPi / 180.0);

    outTensor[0]  = float(pHatX);
    outTensor[1]  = float(pHatY);
    outTensor[2]  = float(pHatZ);
    outTensor[3]  = float(ux);
    outTensor[4]  = float(uy);
    outTensor[5]  = float(uz);
    outTensor[6]  = float(rNorm);
    outTensor[7]  = float(sinTheta);
    outTensor[8]  = float(cosTheta);
    outTensor[9]  = float(sinPhi);
    outTensor[10] = float(cosPhi);
    outTensor[11] = float(fovRad);

    // 7. Fourier positional harmonics
    if (includeFourier && outTensor.size() >= kFourierFeatureDim) {
        const double alphaTheta = theta / kPi;       // [-1, 1]
        const double alphaPhi = (2.0 * phi) / kPi;   // [-1, 1]

        for (std::size_t k = 0; k < kFourierBands; ++k) {
            const double freq = double(1 << k); // 2^k
            const std::size_t offset = kBaseFeatureDim + k * 4;
            outTensor[offset + 0] = float(std::sin(freq * kPi * alphaTheta));
            outTensor[offset + 1] = float(std::cos(freq * kPi * alphaTheta));
            outTensor[offset + 2] = float(std::sin(freq * kPi * alphaPhi));
            outTensor[offset + 3] = float(std::cos(freq * kPi * alphaPhi));
        }
    }
}

std::array<float, PoseTensorEncoder::kBaseFeatureDim> PoseTensorEncoder::EncodeBase(
    const Camera3D& camera,
    const BoundingSphere& bounds) {
    std::array<float, kBaseFeatureDim> arr{};
    Encode(camera, bounds, arr, false);
    return arr;
}

std::array<float, PoseTensorEncoder::kFourierFeatureDim> PoseTensorEncoder::EncodeFourier(
    const Camera3D& camera,
    const BoundingSphere& bounds) {
    std::array<float, kFourierFeatureDim> arr{};
    Encode(camera, bounds, arr, true);
    return arr;
}

void PoseTensorEncoder::EncodePose7(const Camera3D& camera, const std::array<double, 3>& center, double radius,
                                    std::span<float> out) noexcept {
    if (out.size() < kPose7FeatureDim) return;
    // The record the collector writes (float fields), then normalize_poses'
    // double arithmetic: p_hat in double, canonical unit quaternion in double.
    const CameraPoseRecord rec =
        nosp::camera::MakePoseRecordWith(camera, 0, nosp::camera::PoseQuatConvention::DirectionYawPitch);
    const double r = radius;
    out[0] = static_cast<float>((double(rec.posX) - center[0]) / r);
    out[1] = static_cast<float>((double(rec.posY) - center[1]) / r);
    out[2] = static_cast<float>((double(rec.posZ) - center[2]) / r);
    double q[4] = { rec.rotW, rec.rotX, rec.rotY, rec.rotZ };
    double n = std::sqrt(q[0] * q[0] + q[1] * q[1] + q[2] * q[2] + q[3] * q[3]);
    if (!(n > 1e-12)) {
        q[0] = 1.0; q[1] = q[2] = q[3] = 0.0;
        n = 1.0;
    }
    const double sign = (q[0] / n < 0.0) ? -1.0 : 1.0;
    for (int k = 0; k < 4; ++k) out[3 + k] = static_cast<float>(sign * q[k] / n);
}

} // namespace nosp::neural
