#pragma once

// Velocity-aware gating for the Onion operational layer (backlog entry
// onion-operational-inference-layer, sub-task velocity-gating; plan section 3.1).
//
// Everything here is header-only, noexcept and allocation free. Positions are
// OBJECT-space, divided by the model bounding radius R0 (see ObjectSpaceTransform),
// matching AnisotropicRadiusMap.

#include "nosp/neural/AnisotropicRadiusMap.hpp"

#include <algorithm>
#include <cmath>
#include <limits>

namespace nosp::neural {

/// p_obj = (M_obj^-1 * p_cam) / R0 for an affine model matrix (column-major 4x4,
/// translation in elements 12..14, the bottom row is assumed to be 0 0 0 1).
struct ObjectSpaceTransform {
    float inv[9] = {1, 0, 0, 0, 1, 0, 0, 0, 1}; ///< Row-major inverse of the upper 3x3.
    float t[3] = {0, 0, 0};                     ///< Model translation.
    float invR0 = 1.0f;
    bool valid = true; ///< False when the upper 3x3 is singular (identity is kept).

    [[nodiscard]] static ObjectSpaceTransform FromModelMatrix(const float m[16], float boundingRadius) noexcept {
        ObjectSpaceTransform o;
        // Column-major: a(row, col) = m[col*4 + row].
        const float a00 = m[0], a10 = m[1], a20 = m[2];
        const float a01 = m[4], a11 = m[5], a21 = m[6];
        const float a02 = m[8], a12 = m[9], a22 = m[10];
        const float c00 = a11 * a22 - a12 * a21;
        const float c01 = a12 * a20 - a10 * a22;
        const float c02 = a10 * a21 - a11 * a20;
        const float det = a00 * c00 + a01 * c01 + a02 * c02;
        o.t[0] = m[12]; o.t[1] = m[13]; o.t[2] = m[14];
        o.invR0 = boundingRadius > 0.0f ? 1.0f / boundingRadius : 1.0f;
        if (std::fabs(det) < 1e-12f) { o.valid = false; return o; }
        const float id = 1.0f / det;
        o.inv[0] = c00 * id;
        o.inv[1] = (a02 * a21 - a01 * a22) * id;
        o.inv[2] = (a01 * a12 - a02 * a11) * id;
        o.inv[3] = c01 * id;
        o.inv[4] = (a00 * a22 - a02 * a20) * id;
        o.inv[5] = (a02 * a10 - a00 * a12) * id;
        o.inv[6] = c02 * id;
        o.inv[7] = (a01 * a20 - a00 * a21) * id;
        o.inv[8] = (a00 * a11 - a01 * a10) * id;
        return o;
    }

    [[nodiscard]] Vec3f ToObject(const Vec3f& pc) const noexcept {
        const float x = pc[0] - t[0], y = pc[1] - t[1], z = pc[2] - t[2];
        return {(inv[0] * x + inv[1] * y + inv[2] * z) * invR0,
                (inv[3] * x + inv[4] * y + inv[5] * z) * invR0,
                (inv[6] * x + inv[7] * y + inv[8] * z) * invR0};
    }
};

/// Finite-difference velocity tracker. With blend == 1 (default) the estimate is the
/// last-two-sample difference, which is exact for constant-velocity motion; blend < 1
/// applies an exponential moving average (v = blend*v_new + (1-blend)*v_old).
class PoseTracker {
public:
    float blend = 1.0f;

    void Update(const Vec3f& p, double tSec) noexcept {
        if (have_) {
            const double dt = tSec - t_;
            if (dt > 0.0) {
                for (int i = 0; i < 3; ++i) {
                    const float vn = static_cast<float>((static_cast<double>(p[static_cast<std::size_t>(i)]) -
                                                         static_cast<double>(p_[static_cast<std::size_t>(i)])) / dt);
                    v_[static_cast<std::size_t>(i)] = haveV_ ? blend * vn + (1.0f - blend) * v_[static_cast<std::size_t>(i)] : vn;
                }
                haveV_ = true;
            }
        }
        p_ = p;
        t_ = tSec;
        have_ = true;
    }
    [[nodiscard]] const Vec3f& position() const noexcept { return p_; }
    [[nodiscard]] const Vec3f& velocity() const noexcept { return v_; }
    [[nodiscard]] bool hasVelocity() const noexcept { return haveV_; }
    /// p + v * dt.
    [[nodiscard]] Vec3f Extrapolate(double dt) const noexcept {
        return {p_[0] + v_[0] * static_cast<float>(dt), p_[1] + v_[1] * static_cast<float>(dt),
                p_[2] + v_[2] * static_cast<float>(dt)};
    }

private:
    Vec3f p_{0, 0, 0};
    Vec3f v_{0, 0, 0};
    double t_ = 0.0;
    bool have_ = false;
    bool haveV_ = false;
};

enum class GateAction {
    Hold,                ///< Inside the radius with margin: keep the held plane (Tier 0).
    DispatchSpeculative, ///< Inside, but will exit soon: start inference for the future pose now.
    InferNow,            ///< Outside (margin <= 0) or fallback mode: infer immediately.
};

struct VelocityGateConfig {
    float speculativeFraction = 0.8f; ///< Dispatch when travelled >= 80 % of the radius.
    float epsSpeed = 1.0e-6f;         ///< Minimum outward speed for a finite t_exit.
    float latencyFactor = 1.5f;       ///< Also dispatch when t_exit < factor * inferLatency.
    float inferLatencySec = 0.0f;     ///< 0 disables the latency rule.
};

struct GateResult {
    GateAction action = GateAction::InferNow;
    float radius = 0.0f;   ///< Map radius at the current pose, r*(x).
    float distance = 0.0f; ///< ||x - heldAnchor||.
    float margin = 0.0f;   ///< radius - distance.
    float outwardSpeed = 0.0f;
    float tExit = std::numeric_limits<float>::infinity();
    Vec3f futurePose{0, 0, 0}; ///< x + v * inferLatencySec (valid when the latency is set).
};

/// Pure decision. `heldAnchor` is the object-space pose at which the held plane was
/// inferred; the margin is  m = r*(x) - ||x - heldAnchor||  (plan 3.1).
[[nodiscard]] inline GateResult EvaluateVelocityGate(const AnisotropicRadiusMap& map, const Vec3f& heldAnchor,
                                                     const Vec3f& x, const Vec3f& v,
                                                     const VelocityGateConfig& cfg = {}) noexcept {
    GateResult g;
    g.radius = map.RadiusAt(x);
    const float dx = x[0] - heldAnchor[0], dy = x[1] - heldAnchor[1], dz = x[2] - heldAnchor[2];
    g.distance = std::sqrt(dx * dx + dy * dy + dz * dz);
    g.margin = g.radius - g.distance;
    g.futurePose = {x[0] + v[0] * cfg.inferLatencySec, x[1] + v[1] * cfg.inferLatencySec,
                    x[2] + v[2] * cfg.inferLatencySec};
    if (map.fallbackActive() || !(g.margin > 0.0f)) {
        g.action = GateAction::InferNow;
        return g;
    }
    if (g.distance > 1e-12f) {
        g.outwardSpeed = std::max(0.0f, (v[0] * dx + v[1] * dy + v[2] * dz) / g.distance);
    }
    if (g.outwardSpeed > cfg.epsSpeed) {
        g.tExit = g.margin / g.outwardSpeed;
        const bool near = g.distance >= cfg.speculativeFraction * g.radius;
        const bool soon = cfg.inferLatencySec > 0.0f && g.tExit < cfg.latencyFactor * cfg.inferLatencySec;
        g.action = (near || soon) ? GateAction::DispatchSpeculative : GateAction::Hold;
    } else {
        g.action = GateAction::Hold;
    }
    return g;
}

} // namespace nosp::neural
