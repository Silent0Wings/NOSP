// E03 -- `nosp_ex_camera_rays` (Camera & Rig, ORDER 300).
//
// Pipeline piece: RAY GENERATION. The thin Raylib half. It draws the profiled
// camera's basis (forward / right / up), its frustum, the M x M ray grid emitted
// row by row and ray by ray -- green for a hit, grey for a miss -- and a marker at
// every hit point. Every ray, hit and colour comes from CameraRaysModel, which
// runs the real GenerateRayGrid / TraceRaySet / BruteForceIndex path.
//
// The observer camera is independent of the profiled camera, so the user can
// orbit the scene while the ray grid stays exactly where the model put it.
//
// The draw loop allocates nothing: the ray/hit data is read through spans, the
// marker positions are computed into a stack Vector3, and the mesh model is built
// once.

#include "nosp/render/example/ExampleShell.hpp"
#include "nosp/render/example/OverlayLayout.hpp"
#include "nosp/render/example/SceneDraw.hpp"
#include "nosp/render/example/models/CameraRaysModel.hpp"

#include <algorithm>
#include <array>
#include <cstdio>
#include <span>
#include <string_view>

namespace {

using nosp::render::example::ApplyOrbitCamera;
using nosp::render::example::BuildTriangleModel;
using nosp::render::example::Box3;
using nosp::render::example::CameraRaysModel;
using nosp::render::example::CameraRaysOverlayLines;
using nosp::render::example::CameraRaysOverlayRects;
using nosp::render::example::ComputeHudLayout;
using nosp::render::example::DrawFrustumWireframe;
using nosp::render::example::ExampleShell;
using nosp::render::example::ExampleShellConfig;
using nosp::render::example::FitOrbitToBox;
using nosp::render::example::FitText;
using nosp::render::example::HandleMouseOrbit;
using nosp::render::example::HudLayout;
using nosp::render::example::Inset;
using nosp::render::example::IStepModel;
using nosp::render::example::IStepView;
using nosp::render::example::kCameraRaysOverlayW;
using nosp::render::example::NamedRect;
using nosp::render::example::kExampleOverlayCapacity;
using nosp::render::example::OrbitCameraState;
using nosp::render::example::Rect;
using nosp::render::example::ToVec3;
using nosp::render::example::ToVector3;
using nosp::render::example::Vec3;
using namespace nosp::render::example::camera_rays_overlay;

/// Draw an arrow from `origin` along `direction * length`, with a small head.
void DrawArrow(const Vec3& origin, const Vec3& direction, float length, Color color) {
    const Vec3 tip = origin + direction * length;
    DrawLine3D(ToVector3(origin), ToVector3(tip), color);
    const Vec3 head = direction * (length * 0.12f);
    DrawLine3D(ToVector3(tip), ToVector3(tip - head + Vec3{ head.y, head.z, head.x } * 0.5f), color);
    DrawLine3D(ToVector3(tip), ToVector3(tip - head - Vec3{ head.y, head.z, head.x } * 0.5f), color);
}

class CameraRaysView final : public IStepView {
public:
    explicit CameraRaysView(CameraRaysModel& model) : model_(&model) {
        orbit_.yawRad = 1.5f;
        orbit_.pitchRad = 0.35f;
        orbit_.fovyDeg = 45.0f;
    }

    void OnResize(int width, int height) override {
        width_ = (width > 0) ? width : 1;
        height_ = (height > 0) ? height : 1;
        layout_ = ComputeHudLayout(static_cast<float>(width_), static_cast<float>(height_), false);
    }

    void OnLayout(const HudLayout& layout) override { layout_ = layout; }

    std::size_t OverlayRects(const IStepModel&, const HudLayout& layout,
                             std::span<NamedRect> out) const override {
        // Forwards to the SAME geometry function with the SAME arguments
        // `RefreshOverlays` uses per frame (golden rule 1).
        return CameraRaysOverlayRects(lines_, layout, out);
    }

    void Draw(const IStepModel&, const nosp::render::example::StepPlayer&,
              const nosp::render::example::NarrationSink&,
              const nosp::render::example::InvariantRegistry&) override {
        if (!IsWindowReady()) return;
        RefreshOverlays();

        if (!meshModel_.Valid() && !model_->Triangles().empty()) {
            meshModel_ = BuildTriangleModel(model_->Triangles(), Color{ 104, 112, 132, 255 });
            // Look at the whole scene: the bunny AND the camera that is orbiting it.
            const Camera3D& profiled = model_->Camera();
            const Vec3 a{ std::min(profiled.position.x, profiled.target.x) - 0.20f,
                          std::min(profiled.position.y, profiled.target.y) - 0.20f,
                          std::min(profiled.position.z, profiled.target.z) - 0.20f };
            const Vec3 b{ std::max(profiled.position.x, profiled.target.x) + 0.20f,
                          std::max(profiled.position.y, profiled.target.y) + 0.20f,
                          std::max(profiled.position.z, profiled.target.z) + 0.20f };
            FitOrbitToBox(orbit_, Box3{ a, b }, 1.15f);
            ApplyOrbitCamera(orbit_, camera_);
        }
        if (HandleMouseOrbit(orbit_)) {
            ApplyOrbitCamera(orbit_, camera_);
        }

        const Camera3D& profiled = model_->Camera();
        const std::span<const Ray> rays = model_->Rays();
        const std::size_t revealed = std::min(model_->RevealedRays(), rays.size());
        const Vec3 eye = ToVec3(profiled.position);
        const float rayLength = 0.5f;
        const float markerRadius = 0.006f;

        BeginMode3D(camera_);
        DrawGrid(16, 0.05f);
        if (meshModel_.Valid()) {
            DrawModel(meshModel_.Get(), Vector3{ 0.0f, 0.0f, 0.0f }, 1.0f, WHITE);
        }

        // The camera basis: forward, right, up.
        DrawArrow(eye, model_->Forward(), 0.12f, Color{ 120, 200, 255, 255 });
        DrawArrow(eye, model_->Right(), 0.09f, Color{ 255, 130, 130, 255 });
        DrawArrow(eye, model_->Up(), 0.09f, Color{ 130, 255, 150, 255 });

        // The frustum and the ray grid, emitted row by row.
        DrawFrustumWireframe(profiled, CameraRaysModel::kAspectRatio, CameraRaysModel::kNearPlane,
                             0.5f, Color{ 120, 140, 190, 190 });
        DrawSphere(profiled.position, 0.008f, Color{ 255, 230, 140, 255 });
        DrawSphere(profiled.target, 0.004f, Color{ 200, 200, 210, 200 });

        for (std::size_t i = 0; i < revealed; ++i) {
            const Ray& ray = rays[i];
            const bool hit = model_->IsHit(i);
            const Color color = hit ? Color{ 90, 230, 130, 220 } : Color{ 128, 134, 146, 150 };
            const Vec3 origin = ToVec3(ray.position);
            const Vec3 direction = ToVec3(ray.direction);
            DrawLine3D(ToVector3(origin), ToVector3(origin + direction * rayLength), color);
            if (hit) {
                DrawSphere(model_->HitPoint(i), markerRadius, Color{ 120, 255, 150, 255 });
            }
        }

        // The row currently being emitted at level 1, highlighted.
        if (model_->CurrentLevel() == CameraRaysModel::kLevelPerRow) {
            const std::size_t first = model_->CurrentRow() * CameraRaysModel::kGridResolution;
            const std::size_t last =
                std::min(first + CameraRaysModel::kGridResolution, rays.size());
            for (std::size_t i = first; i < last; ++i) {
                const Vec3 origin = ToVec3(rays[i].position);
                const Vec3 direction = ToVec3(rays[i].direction);
                DrawLine3D(ToVector3(origin), ToVector3(origin + direction * rayLength),
                           Color{ 255, 226, 120, 235 });
            }
        }
        EndMode3D();

        // HUD overlays are laid out in logical pixels; scale them to the window.
        const nosp::render::example::HudScaleScope hudScale(layout_.scale);

        DrawOverlay();
    }

    void OnShutdown() override { meshModel_.Reset(); }

private:
    /// Format the four stats lines into fixed member buffers, fit each to the
    /// panel's inner text width, then declare the overlay rects ONCE per frame.
    /// Zero allocation: fixed `char` buffers and `string_view` members only.
    void RefreshOverlays() {
        // The declared panel is `ClampInto({..., kCameraRaysOverlayW, ...},
        // Inset(sceneRect, 8))`, so its width is `min(kCameraRaysOverlayW,
        // slot.w)`. The fit budget mirrors that width minus the lines' 8 px
        // left and right margins, because `TextExtent` does NOT clamp: an
        // unfitted line would be DECLARED wider than its parent box, and the
        // declaration runs once per frame, after this fit.
        const float textW = std::max(
            0.0f, std::min(kCameraRaysOverlayW, Inset(layout_.sceneRect, 8.0f).w) - 8.0f - 8.0f);

        const std::size_t revealed = std::min(model_->RevealedRays(), model_->Rays().size());
        const std::size_t shownHits = model_->RevealedHitCount();

        char raw[256];
        std::snprintf(raw, sizeof(raw), "M x M = %u x %u = %zu rays   revealed %zu (row %zu)",
                      CameraRaysModel::kGridResolution, CameraRaysModel::kGridResolution,
                      model_->Rays().size(), revealed, model_->CurrentRow());
        lines_.rays = FitText(raw, 13, textW, std::span<char>(raysBuf_, sizeof(raysBuf_)));

        std::snprintf(raw, sizeof(raw), "revealed hits %zu   total hits %zu / misses %zu",
                      shownHits, model_->HitCount(), model_->MissCount());
        lines_.hits = FitText(raw, 13, textW, std::span<char>(hitsBuf_, sizeof(hitsBuf_)));

        std::snprintf(raw, sizeof(raw),
                      "hit set == brute-force oracle: %s   == camera-origin rays: %s",
                      model_->HitSetMatchesOracle() ? "yes" : "NO",
                      model_->HitSetMatchesCameraOrigin() ? "yes" : "NO");
        lines_.parity = FitText(raw, 13, textW, std::span<char>(parityBuf_, sizeof(parityBuf_)));

        std::snprintf(raw, sizeof(raw), "BVH %zu nodes   cost %.1f   oracle-visible triangles %zu",
                      model_->BvhNodeCount(), model_->Metrics().primaryCost,
                      model_->VisibleTriangles().size());
        lines_.bvh = FitText(raw, 13, textW, std::span<char>(bvhBuf_, sizeof(bvhBuf_)));

        overlayCount_ = CameraRaysOverlayRects(lines_, layout_, overlays_);
    }

    /// The rect `RefreshOverlays` declared for `name` this frame, or a shared
    /// zero rect when the name is absent (e.g. before the first frame).
    [[nodiscard]] const Rect& Overlay(std::string_view name) const {
        for (std::size_t i = 0; i < overlayCount_; ++i) {
            if (overlays_[i].name == name) return overlays_[i].rect;
        }
        static const Rect kNone{};
        return kNone;
    }

    void DrawOverlay() const {
        // Every rect below comes from this frame's declaration -- the collision
        // test checks exactly the rectangles that are drawn here. The panel is
        // 72 px tall (not the natural 68) so its own fourth line fits inside it.
        const Rect& box = Overlay(kOverlay);
        const Rectangle area{ box.x, box.y, box.w, box.h };
        DrawRectangleRec(area, Color{ 14, 17, 23, 220 });
        DrawRectangleLinesEx(area, 1.0f, Color{ 70, 80, 100, 255 });

        const Rect& rays = Overlay(kOverlayRays);
        DrawText(lines_.rays.data(), static_cast<int>(rays.x), static_cast<int>(rays.y), 13,
                 Color{ 214, 220, 232, 255 });

        const Rect& hits = Overlay(kOverlayHits);
        DrawText(lines_.hits.data(), static_cast<int>(hits.x), static_cast<int>(hits.y), 13,
                 Color{ 120, 235, 150, 255 });

        const Rect& parity = Overlay(kOverlayParity);
        DrawText(lines_.parity.data(), static_cast<int>(parity.x), static_cast<int>(parity.y), 13,
                 model_->HitSetMatchesOracle() ? Color{ 190, 230, 200, 255 }
                                               : Color{ 255, 120, 120, 255 });

        const Rect& bvh = Overlay(kOverlayBvh);
        DrawText(lines_.bvh.data(), static_cast<int>(bvh.x), static_cast<int>(bvh.y), 13,
                 Color{ 170, 190, 215, 235 });
    }

    CameraRaysModel* model_ = nullptr;
    nosp::render::ModelHandle meshModel_{};
    OrbitCameraState orbit_{};
    Camera3D camera_{};
    HudLayout layout_{};
    int width_ = 1280;
    int height_ = 720;

    // -- per-frame overlay state: fixed buffers only, zero allocation ----------
    CameraRaysOverlayLines lines_{};
    char raysBuf_[256]{};
    char hitsBuf_[256]{};
    char parityBuf_[256]{};
    char bvhBuf_[256]{};
    std::array<NamedRect, kExampleOverlayCapacity> overlays_{};
    std::size_t overlayCount_ = 0;
};

} // namespace

int main(int argc, char** argv) {
    CameraRaysModel model;
    CameraRaysView view(model);

    ExampleShellConfig config{};
    config.title = "E03 Camera Rays - M x M grid, frustum, green hits, BruteForceIndex parity";
    config.exampleId = "e03_camera_rays";

    return ExampleShell::Run(argc, argv, model, view, config, &model);
}
