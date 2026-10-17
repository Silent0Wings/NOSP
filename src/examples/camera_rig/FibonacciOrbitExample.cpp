// E02 -- `nosp_ex_fibonacci_orbit` (Camera & Rig, ORDER 200).
//
// Pipeline piece: ORBIT SAMPLING. The thin Raylib half: it draws the real pose
// sets the model obtained from `OrbitRig::Generate` -- the raw golden-angle
// spiral appearing one pose at a time, the annealed relaxation iteration by
// iteration together with the displacement the sampler applied and a growing
// minimum-spacing graph, and a camera tour of the final poses with an inset
// rendered through the tour pose's own camera.
//
// `multi-distance-orbit-sampling` has not landed, so this example draws an
// explicit "unavailable: multi-distance-orbit-sampling" panel and NO shell
// geometry of any kind (see FibonacciOrbitModel::MultiDistanceShellsAvailable).
//
// The draw loop allocates nothing: every buffer is a stack array or a member, the
// render texture is created once, and the mesh model is built once.

#include "nosp/render/example/ExampleShell.hpp"
#include "nosp/render/example/OverlayLayout.hpp"
#include "nosp/render/example/SceneDraw.hpp"
#include "nosp/render/example/models/FibonacciOrbitModel.hpp"

#include <algorithm>
#include <array>
#include <cmath>
#include <cstdio>
#include <span>
#include <string_view>

namespace {

using nosp::camera::OrbitPose;
using nosp::render::example::ApplyOrbitCamera;
using nosp::render::example::BuildTriangleModel;
using nosp::render::example::Box3;
using nosp::render::example::ComputeHudLayout;
using nosp::render::example::DrawFrustumWireframe;
using nosp::render::example::ExampleShell;
using nosp::render::example::ExampleShellConfig;
using nosp::render::example::FibonacciOrbitModel;
using nosp::render::example::FibonacciOrbitOverlayLines;
using nosp::render::example::FibonacciOrbitOverlayRects;
using nosp::render::example::FitOrbitToBox;
using nosp::render::example::FitText;
using nosp::render::example::HandleMouseOrbit;
using nosp::render::example::HudLayout;
using nosp::render::example::Inset;
using nosp::render::example::IStepModel;
using nosp::render::example::IStepView;
using nosp::render::example::kFibonacciOrbitGraphW;
using nosp::render::example::FibonacciOrbitTourInsetRect;
using nosp::render::example::kFibonacciOrbitUnavailableW;
using nosp::render::example::NamedRect;
using nosp::render::example::kExampleOverlayCapacity;
using nosp::render::example::OrbitCameraState;
using nosp::render::example::Rect;
using nosp::render::example::Vec3;
using namespace nosp::render::example::fibonacci_orbit_overlay;

constexpr int kInsetWidth = 512;
constexpr int kInsetHeight = 288;
constexpr std::size_t kGraphPoints = 64;

// The literal overlay lines. They still pass through `FitText` every frame --
// the SAME fitted string is declared and drawn -- so wording that outgrows its
// box ellipsises inside the box instead of leaking past it (golden rule 2).
// Plain language: what is missing and what the viewer sees instead.
constexpr std::string_view kUnavailableMessage =
    "not built yet: several camera distances (one sphere shown)";
constexpr std::string_view kSpacingTitleText =
    "min nearest-neighbour spacing (deg) vs relaxation iteration";
constexpr std::string_view kTourCaptionText = "view from the pink pose";

class FibonacciOrbitView final : public IStepView {
public:
    explicit FibonacciOrbitView(FibonacciOrbitModel& model) : model_(&model) {
        orbit_.yawRad = 0.9f;
        orbit_.pitchRad = 0.32f;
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
        // `RefreshOverlays` uses per frame (golden rule 1). The old override's
        // duplicate formatting of the level line is gone: the fitted member
        // strings are the single source for what is declared and drawn.
        return FibonacciOrbitOverlayRects(model_->CurrentLevel(), lines_, layout, out);
    }

    void Draw(const IStepModel&, const nosp::render::example::StepPlayer&,
              const nosp::render::example::NarrationSink&,
              const nosp::render::example::InvariantRegistry&) override {
        if (!IsWindowReady()) return;
        RefreshOverlays();

        if (!meshModel_.Valid() && !model_->Triangles().empty()) {
            meshModel_ = BuildTriangleModel(model_->Triangles(), Color{ 96, 104, 126, 255 });
            // The observer must see the whole orbit sphere, not just the bunny.
            const Vec3 center{ model_->Center().x, model_->Center().y, model_->Center().z };
            const float r = model_->Radius() * 1.05f;
            const Box3 sphereBox{ Vec3{ center.x - r, center.y - r, center.z - r },
                                  Vec3{ center.x + r, center.y + r, center.z + r } };
            FitOrbitToBox(orbit_, sphereBox, 1.35f);
            ApplyOrbitCamera(orbit_, camera_);
        }
        if (HandleMouseOrbit(orbit_)) {
            ApplyOrbitCamera(orbit_, camera_);
        }

        const std::uint32_t level = model_->CurrentLevel();
        const std::span<const OrbitPose> active = model_->ActivePoses();
        const float markerRadius = std::max(0.004f, model_->Radius() * 0.016f);

        BeginMode3D(camera_);
        DrawGrid(16, 0.05f);
        if (meshModel_.Valid()) {
            DrawModel(meshModel_.Get(), Vector3{ 0.0f, 0.0f, 0.0f }, 1.0f, WHITE);
        }

        // The orbit sphere the real sampler places its poses on.
        DrawSphereWires(model_->Center(), model_->Radius(), 16, 32, Color{ 70, 96, 130, 200 });
        DrawSphereWires(model_->Center(), model_->Radius() * 0.999f, 16, 32,
                        Color{ 40, 56, 78, 120 });

        // The raw golden-angle poses stay visible as the reference lattice.
        if (level != FibonacciOrbitModel::kLevelPerPose) {
            for (const OrbitPose& pose : model_->RawPoses()) {
                DrawSphere(pose.position, markerRadius * 0.55f, Color{ 150, 110, 90, 200 });
            }
        }

        // The current-step pose set.
        const Color activeColor = (level == FibonacciOrbitModel::kLevelPerPose)
                                      ? Color{ 255, 176, 96, 255 }
                                      : Color{ 120, 220, 255, 255 };
        for (const OrbitPose& pose : active) {
            DrawLine3D(model_->Center(), pose.position, Color{ 60, 90, 120, 130 });
            DrawSphere(pose.position, markerRadius, activeColor);
        }

        // Level 1: each pose's real path through relaxation iterations 0..k, from
        // its raw golden-angle seed (brown) to where it is now (cyan). One
        // iteration moves a pose only a few pixels, so drawing just the latest
        // step (as this used to) showed nothing; the path joins the sampler's
        // own per-iteration positions and scales nothing. Pose i is the same
        // pose at every iteration (the model's displacement stat relies on it,
        // and test_fibonacci_orbit_model checks it).
        if (level == FibonacciOrbitModel::kLevelPerRelaxIteration) {
            const std::size_t shown = model_->CurrentIteration();
            for (std::size_t k = 1; k <= shown; ++k) {
                const std::span<const OrbitPose> from = model_->IterationPoses(k - 1);
                const std::span<const OrbitPose> to = model_->IterationPoses(k);
                const std::size_t count = std::min(from.size(), to.size());
                for (std::size_t i = 0; i < count; ++i) {
                    DrawLine3D(from[i].position, to[i].position, Color{ 255, 226, 120, 235 });
                }
            }
        }

        // Level 2: the current tour pose, highlighted, with a frustum.
        if (level == FibonacciOrbitModel::kLevelPerPoseTour) {
            const Camera3D& tour = model_->TourCamera();
            // Large enough to find among 63 cyan poses (it was ~5x5 px), with a
            // wire ring around it.
            DrawSphere(tour.position, markerRadius * 3.0f, Color{ 255, 120, 160, 255 });
            DrawSphereWires(tour.position, markerRadius * 5.5f, 6, 12, Color{ 255, 120, 160, 200 });
            DrawLine3D(tour.position, tour.target, Color{ 255, 120, 160, 220 });
            DrawFrustumWireframe(tour, static_cast<float>(width_) / static_cast<float>(height_),
                                 0.01f, 1.2f, Color{ 255, 140, 170, 200 });
        }
        EndMode3D();

        // The inset renders to its own texture BEFORE the HUD scope opens:
        // BeginTextureMode/EndTextureMode reset the matrix the scope sets.
        if (level == FibonacciOrbitModel::kLevelPerPoseTour) RenderInset();

        // HUD overlays are laid out in logical pixels; scale them to the window.
        const nosp::render::example::HudScaleScope hudScale(layout_.scale);
        DrawOverlays(level);
    }

    void OnShutdown() override {
        meshModel_.Reset();
        if (insetLoaded_) {
            UnloadRenderTexture(inset_);
            insetLoaded_ = false;
        }
    }

private:
    /// Renders the tour pose's own camera into the inset render texture.
    void RenderInset() {
        if (!insetLoaded_) {
            inset_ = LoadRenderTexture(kInsetWidth, kInsetHeight);
            insetLoaded_ = (inset_.texture.id != 0);
            if (!insetLoaded_) return;
        }
        const Camera3D& tour = model_->TourCamera();
        BeginTextureMode(inset_);
        ClearBackground(Color{ 12, 14, 20, 255 });
        BeginMode3D(tour);
        if (meshModel_.Valid()) {
            DrawModel(meshModel_.Get(), Vector3{ 0.0f, 0.0f, 0.0f }, 1.0f, WHITE);
        }
        DrawSphereWires(model_->Center(), model_->Radius(), 8, 16, Color{ 60, 90, 130, 160 });
        EndMode3D();
        EndTextureMode();
    }

    /// Format every overlay line into fixed member buffers, fit each to the
    /// width of the box it is declared into, then declare the overlay rects
    /// ONCE per frame. Zero allocation: fixed `char` buffers and `string_view`
    /// members only.
    void RefreshOverlays() {
        // A clamped box is `min(natural, slot.w)` wide, so each fit budget
        // below mirrors the inner text width `FibonacciOrbitOverlayRects`
        // declares for that box -- `TextExtent` does NOT clamp, and the
        // declaration runs once per frame, AFTER this fit. Fitting to anything
        // wider would declare a text rect outside its parent box.
        const float sceneW = Inset(layout_.sceneRect, 8.0f).w;
        const float graphTextW =
            std::max(0.0f, std::min(kFibonacciOrbitGraphW, sceneW) - 4.0f - 4.0f);
        const float tourTextW =
            std::max(0.0f, FibonacciOrbitTourInsetRect(layout_).w - 4.0f - 4.0f);

        // The fixed banner box is never clamped (600 px < topBand, which is at
        // least 944 px at the 960 px minimum window), so its budget is a plain
        // constant: 6 px margins. The 58-char message needs 580 of its 588 px.
        lines_.unavailable =
            FitText(kUnavailableMessage, 13, kFibonacciOrbitUnavailableW - 6.0f - 6.0f,
                    std::span<char>(messageBuf_, sizeof(messageBuf_)));
        lines_.spacingTitle = FitText(kSpacingTitleText, 11, graphTextW,
                                      std::span<char>(graphTitleBuf_, sizeof(graphTitleBuf_)));
        lines_.tourCaption = FitText(kTourCaptionText, 12, tourTextW,
                                     std::span<char>(tourCaptionBuf_, sizeof(tourCaptionBuf_)));

        char raw[256];
        const std::string_view levelName = model_->LevelName(model_->CurrentLevel());
        std::snprintf(raw, sizeof(raw), "level '%.*s'  R %.4f  poses %zu  relaxSeed %llu",
                      static_cast<int>(levelName.size()), levelName.data(),
                      static_cast<double>(model_->Radius()), model_->ActivePoses().size(),
                      static_cast<unsigned long long>(model_->RelaxSeed()));
        lines_.levelReadout =
            FitText(raw, 13, std::max(0.0f, layout_.bottomCentre.w - 8.0f),
                    std::span<char>(readoutBuf_, sizeof(readoutBuf_)));

        std::snprintf(raw, sizeof(raw), "shown %.4f  raw %.4f  relaxed %.4f",
                      model_->CurrentMinSpacingDeg(), model_->RawMinSpacingDeg(),
                      model_->RelaxedMinSpacingDeg());
        lines_.spacingLabel = FitText(raw, 11, graphTextW,
                                      std::span<char>(graphLabelBuf_, sizeof(graphLabelBuf_)));

        overlayCount_ =
            FibonacciOrbitOverlayRects(model_->CurrentLevel(), lines_, layout_, overlays_);
    }

    /// The rect `RefreshOverlays` declared for `name` this frame, or a shared
    /// zero rect when the name is absent (e.g. the tour inset outside level 2).
    [[nodiscard]] const Rect& Overlay(std::string_view name) const {
        for (std::size_t i = 0; i < overlayCount_; ++i) {
            if (overlays_[i].name == name) return overlays_[i].rect;
        }
        static const Rect kNone{};
        return kNone;
    }

    void DrawOverlays(std::uint32_t level) {
        // Every overlay rect below comes from this frame's declaration -- the
        // collision test checks exactly the rectangles that are drawn here.

        // 1. The honest "unavailable" panel for the shell feature that has not
        //    landed. No stand-in geometry is drawn anywhere in this file.
        if (!FibonacciOrbitModel::MultiDistanceShellsAvailable()) {
            const Rect& box = Overlay(kUnavailable);
            const Rectangle area{ box.x, box.y, box.w, box.h };
            DrawRectangleRec(area, Color{ 48, 20, 24, 225 });
            DrawRectangleLinesEx(area, 1.0f, Color{ 220, 110, 110, 255 });
            const Rect& text = Overlay(kUnavailableText);
            DrawText(lines_.unavailable.data(), static_cast<int>(text.x),
                     static_cast<int>(text.y), 13, Color{ 255, 168, 160, 255 });
        }

        // 2. Minimum-spacing graph: one real OrbitRig::ComputeSamplingStats point
        //    per relaxation iteration, with the raw golden-angle level marked.
        DrawSpacingGraph(level);

        // 3. The tour inset, drawn at the DECLARED rect (8 px into the scene
        //    column, clamped, 420x236). The old code drew the raw sceneRect at
        //    a 240 px tall dst -- the declared-vs-drawn drift this plan fixes.
        if (level == FibonacciOrbitModel::kLevelPerPoseTour) {
            // RenderInset() already ran in Draw, outside the HUD scale scope.
            if (insetLoaded_) {
                const Rect& dst = Overlay(kTourInset);
                const Rectangle src{ 0.0f, 0.0f, static_cast<float>(kInsetWidth),
                                     -static_cast<float>(kInsetHeight) };
                const Rectangle target{ dst.x, dst.y, dst.w, dst.h };
                DrawTexturePro(inset_.texture, src, target, Vector2{ 0.0f, 0.0f }, 0.0f, WHITE);
                DrawRectangleLinesEx(target, 1.0f, Color{ 255, 140, 170, 255 });
                const Rect& caption = Overlay(kTourCaption);
                DrawText(lines_.tourCaption.data(), static_cast<int>(caption.x),
                         static_cast<int>(caption.y), 12, Color{ 255, 200, 214, 235 });
            }
        }

        // 4. Level readout in the bottom centre band, fitted to the slot.
        const Rect& readout = Overlay(kLevelReadout);
        DrawText(lines_.levelReadout.data(), static_cast<int>(readout.x),
                 static_cast<int>(readout.y), 13, Color{ 200, 208, 224, 235 });
    }

    void DrawSpacingGraph(std::uint32_t level) {
        // The panel box and both text lines come from the declaration; only the
        // plot geometry below is an offset INSIDE the declared rect.
        const Rect& box = Overlay(kSpacingGraph);
        const Rectangle area{ box.x, box.y, box.w, box.h };
        DrawRectangleRec(area, Color{ 14, 17, 23, 215 });
        DrawRectangleLinesEx(area, 1.0f, Color{ 70, 80, 100, 255 });

        const Rect& title = Overlay(kSpacingTitle);
        DrawText(lines_.spacingTitle.data(), static_cast<int>(title.x), static_cast<int>(title.y),
                 11, Color{ 150, 200, 255, 255 });

        const std::span<const double> values = model_->IterationMinSpacing();
        if (values.size() < 2) return;

        double maxValue = model_->RawMinSpacingDeg();
        for (const double value : values) maxValue = std::max(maxValue, value);
        if (!(maxValue > 0.0)) return;
        const double scale = 1.06 * maxValue;

        const float plotX = box.x + 6.0f;
        const float plotY = box.y + 18.0f;
        const float plotW = box.w - 12.0f;
        const float plotH = box.h - 24.0f;

        std::array<Vector2, kGraphPoints> points{};
        const std::size_t shown = std::min(values.size(), kGraphPoints);
        for (std::size_t i = 0; i < shown; ++i) {
            const float tx = static_cast<float>(i) / static_cast<float>(shown - 1);
            const float ty = static_cast<float>(values[i] / scale);
            points[i] = Vector2{ plotX + tx * plotW, plotY + (1.0f - ty) * plotH };
        }
        for (std::size_t i = 1; i < shown; ++i) {
            DrawLineEx(points[i - 1], points[i], 1.6f, Color{ 120, 220, 255, 235 });
        }

        // The raw golden-angle spacing: the relaxation must stay above it.
        const float rawY = plotY +
                           (1.0f - static_cast<float>(model_->RawMinSpacingDeg() / scale)) * plotH;
        for (float x = plotX; x < plotX + plotW; x += 8.0f) {
            DrawLineEx(Vector2{ x, rawY }, Vector2{ std::min(x + 4.0f, plotX + plotW), rawY },
                       1.0f, Color{ 255, 150, 110, 200 });
        }

        if (level == FibonacciOrbitModel::kLevelPerRelaxIteration) {
            const std::size_t current =
                std::min<std::size_t>(model_->CurrentIteration(), shown - 1);
            DrawCircleV(points[current], 3.0f, Color{ 255, 226, 120, 255 });
        }

        // Still drawn only when the plot is (the old early-return behaviour),
        // but positioned from the declared label rect, never from literals.
        const Rect& label = Overlay(kSpacingLabel);
        DrawText(lines_.spacingLabel.data(), static_cast<int>(label.x), static_cast<int>(label.y),
                 11, Color{ 200, 208, 224, 235 });
    }

    FibonacciOrbitModel* model_ = nullptr;
    nosp::render::ModelHandle meshModel_{};
    RenderTexture2D inset_{};
    bool insetLoaded_ = false;
    OrbitCameraState orbit_{};
    Camera3D camera_{};
    HudLayout layout_{};
    int width_ = 1280;
    int height_ = 720;

    // -- per-frame overlay state: fixed buffers only, zero allocation ----------
    FibonacciOrbitOverlayLines lines_{};
    char messageBuf_[256]{};
    char graphTitleBuf_[256]{};
    char graphLabelBuf_[256]{};
    char tourCaptionBuf_[256]{};
    char readoutBuf_[256]{};
    std::array<NamedRect, kExampleOverlayCapacity> overlays_{};
    std::size_t overlayCount_ = 0;
};

} // namespace

int main(int argc, char** argv) {
    FibonacciOrbitModel model;
    FibonacciOrbitView view(model);

    ExampleShellConfig config{};
    config.title = "E02 Fibonacci Orbit - golden-angle seed, annealed relaxation, camera tour";
    config.exampleId = "e02_fibonacci_orbit";

    return ExampleShell::Run(argc, argv, model, view, config, &model);
}
