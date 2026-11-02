#pragma once
// Directional Scene Buckets (idea 34), Stage 1 Item 3: per-face camera/ray/frustum workloads.
#include "nosp/Core.hpp"
#include "nosp/camera/OrbitRig.hpp"
#include "nosp/dsb/DsbScene.hpp"
#include "nosp/math/Frustum.hpp"

#include <array>
#include <cstddef>
#include <cstdint>
#include <span>
#include <string>
#include <vector>

namespace nosp::dsb {

inline constexpr std::uint32_t kFaceCount = 6;   // +X,-X,+Y,-Y,+Z,-Z (ids 0..5)

/// Dominant axis of (cameraPos - centre); ties -> lower axis. Face id = 2*axis + (negative ? 1 : 0).
[[nodiscard]] std::uint8_t FaceOf(Vector3 cameraPos, Vector3 centre) noexcept;
/// Unit +/- axis of a face id.
[[nodiscard]] Vector3 FaceAxis(std::uint8_t face) noexcept;

struct PoseSetConfig {
    std::uint32_t directions = 256;
    std::array<float, 3> radiusScale{0.8f, 1.0f, 1.25f};
    std::uint32_t relaxSteps = 75;
    std::uint32_t seed = 1;
    std::uint32_t gridM = 32;
    // Culling view only (rays keep the full camera). The orbit camera frames the whole scene, so its own
    // frustum rejects almost nothing and C_cull would measure tree size. See MakeCullFrustum.
    float cullFovyScale = 1.0f / 3.0f;   // fovy multiplier
    float cullPanFrac = 0.5f;            // aim offset, in scene bounding-sphere radii
};

struct FaceWorkload {
    std::uint8_t face = 0;
    std::vector<camera::OrbitPose> poses;
    std::vector<Ray> rays;               // poses.size() * M * M, contiguous per pose (raylib Ray)
    std::vector<math::Frustum> frusta;   // one per pose, shared extraction
    std::uint32_t raysPerPose = 0;
    [[nodiscard]] std::span<const Ray> PoseRays(std::size_t i) const noexcept {
        return std::span<const Ray>(rays).subspan(i * raysPerPose, raysPerPose);
    }
};

/// Shared-extractor frustum of the culling view of one camera: fovy * cfg.cullFovyScale, aim panned in the image
/// plane by cfg.cullPanFrac * sceneRadius, at a golden-angle bearing from `poseIndex` (deterministic).
[[nodiscard]] math::Frustum MakeCullFrustum(const Camera3D& camera, std::uint32_t poseIndex, float sceneRadius,
                                            float farDist, const PoseSetConfig& cfg) noexcept;

/// Every face must receive >= 1 pose; an empty face is refused.
[[nodiscard]] bool BuildFaceWorkloads(const DsbScene& scene, const PoseSetConfig& cfg,
                                      std::array<FaceWorkload, kFaceCount>& out, std::string& err);

} // namespace nosp::dsb
