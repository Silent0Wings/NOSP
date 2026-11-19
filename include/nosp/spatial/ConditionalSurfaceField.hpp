#pragma once

// ConditionalSurfaceField — the RFF kernel-SVM surface f(x, p) of
// plan_svm_curved_occlusion_split.md §4.3.
//
//   x~ = (x - c) / R_b        omega = (p - c) / |p - c|        rho = log(|p - c| / R_b)
//   eta(x~, omega) = x~ . omega            (nearness: larger = closer to the camera)
//   f(x, p) = a * eta + b0 + sum_k w_k cos(g_k . x~ + h_k . omega + s_k rho + phi_k)
//   front(u) <=> f(x_u, p) >= tau
//
// The field depends only on the camera POSITION. Whether a point is occluded
// from an eye at p does not depend on the camera's rotation, so the quaternion
// is ignored by construction (§4.2).
//
// EXACT FACTORISATION. With A_jk = g_k . x~_j (static per unit j) and
// u_k(p) = h_k . omega + s_k rho + phi_k:
//   w_k cos(A_jk + u_k) = cos(A_jk) alpha_k - sin(A_jk) beta_k,
//   alpha_k = w_k cos u_k,  beta_k = w_k sin u_k.
// The per-frame SURFACE COEFFICIENTS are
//   theta(p) = [a, b0, alpha_0..alpha_{D-1}, beta_0..beta_{D-1}]   (2D + 2 floats),
// and every unit is evaluated by one GEMV against the static [Cos | Sin]
// matrix built at construction.
//
// RFF PARAMETERS ARE LOADED, NOT RE-SAMPLED. The trainer
// (tools/training/train_svm_surface.py) draws g, h, s and phi from its seed and
// writes them into the `.nospfield` file, and this class reads them back. That
// is a deviation from plan §4.5 ("C++ builds it from the RFF seed"): two libm
// implementations could disagree in the last bit, and a stored matrix cannot.
// The seed is still recorded in the file.
//
// `.nospfield` v1 (little-endian; Python mirror in train_svm_surface.py):
//   char[8] "NOSPFLD1", u32 version 1, u32 D, u32 weightSets K,
//   f32 sigmaX, sigmaOmega, sigmaRho, u64 rffSeed, f32 tau,
//   f32[3] frame centre, f32 frame radius,
//   f32[D][3] G, f32[D][3] H, f32[D] S, f32[D] Phi,
//   K x { f32 a, f32 b0, f32[D] w },
//   u32 crc32 (zlib.crc32 over every preceding byte).
// K = 1 for a conditional field; K = V (one set per view, in view order) for
// the per-view fits of the G1c audit.
//
// Zero allocation in CoefficientsFor / EvaluateUnits / EvaluatePoint.

#include "nosp/Core.hpp"

#include <cstddef>
#include <cstdint>
#include <filesystem>
#include <span>
#include <string>
#include <vector>

namespace nosp::spatial {

struct FieldFrame {
    Vector3 center{ 0.0f, 0.0f, 0.0f }; ///< c
    float radius = 1.0f;                ///< R_b
};

struct FieldParams {
    std::uint32_t D = 0;
    float sigmaX = 0.15f;
    float sigmaOmega = 0.35f;
    float sigmaRho = 0.5f;
    std::uint64_t rffSeed = 0;
    float tau = 0.0f;
    FieldFrame frame{};
    std::vector<float> G;   ///< D x 3, row-major
    std::vector<float> H;   ///< D x 3
    std::vector<float> S;   ///< D
    std::vector<float> Phi; ///< D
    /// K weight sets, each [a, b0, w_0..w_{D-1}] (D + 2 floats), concatenated.
    std::vector<float> weights;

    [[nodiscard]] std::size_t WeightSetSize() const noexcept { return std::size_t(D) + 2; }
    [[nodiscard]] std::size_t WeightSetCount() const noexcept {
        return D == 0 ? 0 : weights.size() / WeightSetSize();
    }
    [[nodiscard]] std::span<const float> WeightSet(std::size_t k) const noexcept {
        return std::span<const float>(weights).subspan(k * WeightSetSize(), WeightSetSize());
    }
};

[[nodiscard]] bool LoadFieldFile(const std::filesystem::path& path, FieldParams& out,
                                 std::string* err = nullptr);
[[nodiscard]] bool SaveFieldFile(const std::filesystem::path& path, const FieldParams& p,
                                 std::string* err = nullptr);

class ConditionalSurfaceField {
public:
    /// Builds the static [Cos | Sin] matrix for `unitPoints` (world space).
    /// Load time; allocates N x 2D floats. More points (for example BVH node
    /// centres for U2 / U4) can be evaluated with EvaluatePoint, or by
    /// constructing a second field over those points.
    ConditionalSurfaceField(const FieldParams& params, std::span<const Vector3> unitPoints);

    [[nodiscard]] const FieldParams& Params() const noexcept { return params_; }
    [[nodiscard]] std::size_t UnitCount() const noexcept { return unitCount_; }
    [[nodiscard]] std::size_t CoeffCount() const noexcept { return 2 * std::size_t(params_.D) + 2; }
    [[nodiscard]] std::span<const Vector3> UnitPoints() const noexcept { return points_; }

    /// theta(p) for weight set 0 (the conditional field). Zero allocation.
    void Coefficients(Vector3 eye, std::span<float> theta) const noexcept;

    /// theta(p) for an explicit weight set [a, b0, w...] (D + 2 floats).
    void CoefficientsFor(std::span<const float> weightSet, Vector3 eye,
                         std::span<float> theta) const noexcept;

    /// f_j for every unit (fOut.size() == UnitCount()). One GEMV. Zero alloc.
    void EvaluateUnits(std::span<const float> theta, Vector3 eye,
                       std::span<float> fOut) const noexcept;

    /// f at an arbitrary world point x (node centres etc.). O(D). Zero alloc.
    [[nodiscard]] float EvaluatePoint(std::span<const float> theta, Vector3 eye,
                                      Vector3 x) const noexcept;

    /// Direct evaluation in double (no factorisation): the parity reference.
    [[nodiscard]] double EvaluateDirect(std::span<const float> weightSet, Vector3 eye,
                                        Vector3 x) const noexcept;

    /// Pose-independent Lipschitz bound of f in x~ units (§4.6):
    /// |a| + sum_k |w_k| * |g_k|. Multiply by 1/R_b for world units.
    [[nodiscard]] float LipschitzX(std::span<const float> weightSet) const noexcept;
    [[nodiscard]] float LipschitzX() const noexcept { return LipschitzX(params_.WeightSet(0)); }

    /// Normalised position x~ of a world point.
    [[nodiscard]] Vector3 Normalize(Vector3 x) const noexcept;

private:
    FieldParams params_;
    std::size_t unitCount_ = 0;
    std::vector<Vector3> points_;   ///< world-space unit points
    std::vector<Vector3> pointsN_;  ///< normalised x~
    std::vector<float> cosSin_;     ///< N x 2D: [cos A_j0..cos A_j(D-1), sin A_j0..]
};

} // namespace nosp::spatial
