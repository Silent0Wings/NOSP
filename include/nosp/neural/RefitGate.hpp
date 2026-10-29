#pragma once

// Refit gate of the oracle path test (plane-validity-radius-heatmap, sub-task `path-test`).
//
// Decides per frame whether the held plane is re-inferred. Three rules:
//   EveryFrame  infer on every frame (the upper bound; retention 1 by construction).
//   Fixed       the hand-picked hysteresis: infer when the camera moved more than
//               `fixedPositionR` * R from the last inferred pose or turned more than
//               `fixedAngleDeg` (defaults 0.05 R / 2.5 deg, the PredictionCache / controller
//               thresholds). With `fixedEveryFrames` = N > 0 the rule is a stride instead:
//               infer when N frames passed since the last inference, whatever the motion.
//   RadiusMap   RadiusMapGate over a measured `.nospvrm`: hold while the camera stays inside the
//               stored validity radius r* / look tolerance beta* of the last inferred pose,
//               fall back to the fixed thresholds outside the sampled band (counted).
//
// The first call always infers. Protocol per frame:
//   if (gate.ShouldInfer(cam, frame)) { infer(cam); gate.OnInferred(cam, frame); }
// Pure decision logic: no geometry, no allocation after construction; unit-testable on cameras alone.

#include "nosp/Core.hpp"
#include "nosp/neural/ValidityRadiusMap.hpp"

#include <algorithm>
#include <cmath>
#include <cstdint>
#include <optional>
#include <stdexcept>
#include <string_view>

namespace nosp::neural {

enum class RefitGateKind : std::uint8_t { EveryFrame, Fixed, RadiusMap };

[[nodiscard]] inline std::string_view RefitGateName(RefitGateKind k) noexcept {
    switch (k) {
        case RefitGateKind::EveryFrame: return "every-frame";
        case RefitGateKind::Fixed: return "fixed";
        case RefitGateKind::RadiusMap: return "radius-map";
    }
    return "?";
}

[[nodiscard]] inline bool ParseRefitGateKind(std::string_view name, RefitGateKind& out) noexcept {
    for (const RefitGateKind k : { RefitGateKind::EveryFrame, RefitGateKind::Fixed, RefitGateKind::RadiusMap }) {
        if (name == RefitGateName(k)) {
            out = k;
            return true;
        }
    }
    return false;
}

struct RefitGateConfig {
    RefitGateKind kind = RefitGateKind::EveryFrame;
    float sceneRadius = 1.0f;            ///< R for the Fixed rule (the RadiusMap rule uses the map's own R)
    float fixedPositionR = 0.05f;        ///< Fixed: displacement threshold, units of R
    float fixedAngleDeg = 2.5f;          ///< Fixed: look rotation threshold, degrees
    std::uint32_t fixedEveryFrames = 0;  ///< Fixed: > 0 replaces the pose thresholds by an N-frame stride
    const ValidityRadiusMap* map = nullptr; ///< RadiusMap: required; must outlive the gate
};

class RefitGate {
public:
    /// @throws std::invalid_argument for RadiusMap without a map, or a non-positive Fixed threshold.
    explicit RefitGate(const RefitGateConfig& cfg) : cfg_(cfg) {
        if (cfg_.kind == RefitGateKind::RadiusMap) {
            if (cfg_.map == nullptr) throw std::invalid_argument("RefitGate: radius-map needs a ValidityRadiusMap");
            FallbackThresholds fb;
            fb.positionDeltaR = cfg_.fixedPositionR;
            fb.angleDeg = cfg_.fixedAngleDeg;
            radiusGate_.emplace(*cfg_.map, fb);
        }
        if (cfg_.kind == RefitGateKind::Fixed && cfg_.fixedEveryFrames == 0 &&
            !(cfg_.fixedPositionR > 0.0f && cfg_.fixedAngleDeg > 0.0f && cfg_.sceneRadius > 0.0f)) {
            throw std::invalid_argument("RefitGate: fixed thresholds and scene radius must be positive");
        }
    }

    [[nodiscard]] bool ShouldInfer(const Camera3D& now, std::uint32_t frame) noexcept {
        bool infer = true;
        switch (cfg_.kind) {
            case RefitGateKind::EveryFrame:
                break;
            case RefitGateKind::Fixed:
                if (hasRef_) {
                    if (cfg_.fixedEveryFrames > 0) {
                        infer = frame - refFrame_ >= cfg_.fixedEveryFrames;
                    } else {
                        infer = Moved(now);
                    }
                }
                break;
            case RefitGateKind::RadiusMap:
                infer = radiusGate_->ShouldInfer(now); // counts its own inferences / skips / fallbacks
                break;
        }
        if (infer) ++inferences_; else ++skips_;
        return infer;
    }

    void OnInferred(const Camera3D& at, std::uint32_t frame) noexcept {
        ref_ = at;
        refFrame_ = frame;
        hasRef_ = true;
        if (radiusGate_) radiusGate_->OnInferred(at);
    }

    [[nodiscard]] std::uint64_t Inferences() const noexcept { return inferences_; }
    [[nodiscard]] std::uint64_t Skips() const noexcept { return skips_; }
    /// RadiusMap only: decisions taken with the fixed thresholds (pose outside the sampled band); 0 otherwise.
    [[nodiscard]] std::uint64_t Fallbacks() const noexcept { return radiusGate_ ? radiusGate_->Telemetry().fallbacks : 0u; }
    [[nodiscard]] const RefitGateConfig& Config() const noexcept { return cfg_; }

private:
    [[nodiscard]] bool Moved(const Camera3D& now) const noexcept {
        const float dx = now.position.x - ref_.position.x;
        const float dy = now.position.y - ref_.position.y;
        const float dz = now.position.z - ref_.position.z;
        const float deltaR = std::sqrt(dx * dx + dy * dy + dz * dz) / cfg_.sceneRadius;
        const Vector3 a = Vector3Normalize(Vector3Subtract(ref_.target, ref_.position));
        const Vector3 b = Vector3Normalize(Vector3Subtract(now.target, now.position));
        const float cosBeta = std::clamp(a.x * b.x + a.y * b.y + a.z * b.z, -1.0f, 1.0f);
        const float betaDeg = std::acos(cosBeta) * (180.0f / 3.14159265358979f);
        return deltaR > cfg_.fixedPositionR || betaDeg > cfg_.fixedAngleDeg;
    }

    RefitGateConfig cfg_;
    std::optional<RadiusMapGate> radiusGate_;
    Camera3D ref_{};
    std::uint32_t refFrame_ = 0;
    bool hasRef_ = false;
    std::uint64_t inferences_ = 0, skips_ = 0;
};

} // namespace nosp::neural
