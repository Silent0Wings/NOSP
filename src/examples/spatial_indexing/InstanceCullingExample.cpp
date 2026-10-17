// InstanceCullingExample -- E11, `nosp_ex_instance_culling` (Spatial Indexing,
// ORDER 1100). The Raylib view plus `main` for InstanceCullingModel; the work
// and every claim live in the model, which is window-free and headless-verified
// by `--verify` and by tests/render/examples/test_instance_culling_model.cpp.
//
// HONESTY STRUCTURE OF THIS VIEW
// ------------------------------
// Two dependencies of this stage have not landed: `test-scene-generator` (no
// deterministic multi-instance scenes) and `neural-index-real-predictor` (the
// index still falls back to its dominant-axis heuristic). This view therefore
// draws NO placed bunny instances and NO network output: there is no branch that
// draws either, because `PlacedInstanceSceneAvailable()` and
// `RealPredictorAvailable()` are both false. What it does draw is real -- the
// mesh-derived instance boxes, the current view's real frustum, and the real
// NEAR/FAR sub-volume boxes the index publishes.
//
// The on-screen parity badge is the same number the invariant and `--verify`
// check: mismatches against `BruteForceIndex`, which must be 0.

#include "nosp/render/example/models/InstanceCullingModel.hpp"

#include "nosp/render/example/ExampleShell.hpp"
#include "nosp/render/example/OverlayLayout.hpp"
#include "nosp/render/example/SceneDraw.hpp"

#include <algorithm>
#include <array>
#include <cstdio>
#include <span>
#include <string_view>
#include <vector>

namespace {

using nosp::render::example::ApplyOrbitCamera;
using nosp::render::example::BadgeWidth;
using nosp::render::example::BuildTriangleModel;
using nosp::render::example::ComputeHudLayout;
using nosp::render::example::DrawChildBoxes;
using nosp::render::example::DrawFrustumWireframe;
using nosp::render::example::ExampleShell;
using nosp::render::example::ExampleShellConfig;
using nosp::render::example::FitOrbitToBox;
using nosp::render::example::FitText;
using nosp::render::example::HandleMouseOrbit;
using nosp::render::example::HudLayout;
using nosp::render::example::instance_culling_overlay::kHud;
using nosp::render::example::instance_culling_overlay::kLine1;
using nosp::render::example::instance_culling_overlay::kLine2;
using nosp::render::example::instance_culling_overlay::kLine3;
using nosp::render::example::instance_culling_overlay::kUnavailable;
using nosp::render::example::instance_culling_overlay::kUnavailableText;
using nosp::render::example::InstanceCullingLines;
using nosp::render::example::InstanceCullingModel;
using nosp::render::example::InstanceCullingOverlayRects;
using nosp::render::example::Inset;
using nosp::render::example::InvariantRegistry;
using nosp::render::example::IStepModel;
using nosp::render::example::IStepView;
using nosp::render::example::NamedRect;
using nosp::render::example::kExampleOverlayCapacity;
using nosp::render::example::NarrationSink;
using nosp::render::example::OrbitCameraState;
using nosp::render::example::Rect;
using nosp::render::example::StepPlayer;
using nosp::render::example::ToBox3;

/// At most this many instance boxes are submitted per frame: the full 4,968-box
/// set would be a 60k-line wireframe. The SUBMITTED SUBSET is a fixed stride, so
/// the picture is deterministic and the per-frame path allocates nothing.
constexpr std::size_t kMaxDrawnBoxes = 400;

class InstanceCullingView final : public IStepView {
public:
    explicit InstanceCullingView(InstanceCullingModel& model) : model_(&model) {
        orbit_.yawRad = 0.9f;
        orbit_.pitchRad = 0.4f;
        orbit_.fovyDeg = 45.0f;
        visibleScratch_.reserve(kMaxDrawnBoxes);
        culledScratch_.reserve(kMaxDrawnBoxes);
    }

    void OnResize(int width, int height) override {
        width_ = (width > 0) ? width : 1;
        height_ = (height > 0) ? height : 1;
        layout_ = ComputeHudLayout(static_cast<float>(width_), static_cast<float>(height_), false);
    }

    void OnLayout(const HudLayout& layout) override { layout_ = layout; }

    std::size_t OverlayRects(const IStepModel&, const HudLayout& layout,
                             std::span<NamedRect> out) const override {
        // The headless half of the SAME declaration the frame draws from. The
        // local storage is fixed-size stack memory, and this fits and forwards
        // exactly what `RefreshOverlays` forwards for the same layout and model
        // state, so the rects the collision test checks are the drawn ones.
        OverlayText text;
        FitOverlayText(layout, text);
        return InstanceCullingOverlayRects(text.badgeShown, text.lines, layout, out);
    }

    void Draw(const IStepModel&, const StepPlayer&, const NarrationSink&,
              const InvariantRegistry&) override {
        if (!IsWindowReady()) return;

        // Declare this frame's overlay geometry FIRST: the HUD helper below
        // paints only the rectangles this declares, looked up by name, so the
        // rectangles the collision test checks are the ones on screen.
        RefreshOverlays();

        if (!meshModel_.Valid()) {
            meshModel_ = BuildTriangleModel(model_->Triangles(), Color{ 120, 132, 156, 255 });
            FitOrbitToBox(orbit_, ToBox3(model_->Bounds()), 1.8f);
            ApplyOrbitCamera(orbit_, camera_);
            BuildDisplaySubset();
        }
        if (HandleMouseOrbit(orbit_)) ApplyOrbitCamera(orbit_, camera_);

        const float aspect = static_cast<float>(width_) / static_cast<float>(height_);

        BeginMode3D(camera_);
        DrawGrid(12, 0.05f);
        if (meshModel_.Valid()) DrawModel(meshModel_.Get(), Vector3{ 0.0f, 0.0f, 0.0f }, 1.0f,
                                          Color{ 120, 132, 156, 90 });

        GroupByVisibility();

        const BoundingBox sceneBox = model_->Bounds();
        DrawBoundingBox(sceneBox, Color{ 80, 96, 120, 200 });
        DrawChildBoxes(culledScratch_, Color{ 120, 90, 90, 90 });
        DrawChildBoxes(visibleScratch_, Color{ 120, 235, 150, 200 });

        // The real published child boxes of both partitions.
        const std::array<BoundingBox, 2> axisBoxes{ model_->LeftBounds(), model_->RightBounds() };
        DrawChildBoxes(std::span<const BoundingBox>(axisBoxes.data(), axisBoxes.size()),
                       Color{ 150, 190, 255, 160 });
        const std::array<BoundingBox, 2> depthBoxes{ model_->NearBounds(), model_->FarBounds() };
        DrawChildBoxes(std::span<const BoundingBox>(depthBoxes.data(), depthBoxes.size()),
                       Color{ 255, 200, 120, 200 });

        // The sub-volume being tested at this step, highlighted.
        const BoundingBox tested = model_->TestedSubVolume();
        DrawBoundingBox(tested, model_->SubVolumeAccepted() ? Color{ 150, 255, 190, 255 }
                                                            : Color{ 255, 130, 110, 255 });

        // The full shared view set: every pose the backends were asked about.
        for (std::size_t i = 0; i < InstanceCullingModel::kViewCount; ++i) {
            const bool current = (i == model_->ViewIndex());
            DrawSphere(model_->CameraAt(i).position, current ? 0.012f : 0.006f,
                       current ? Color{ 255, 226, 120, 255 } : Color{ 140, 150, 170, 180 });
        }
        DrawFrustumWireframe(model_->ViewCamera(), aspect, InstanceCullingModel::kNearDist,
                             InstanceCullingModel::kFarDist, Color{ 160, 200, 255, 220 });

        // NO placed-instance scene and NO predictor output exist here, and no
        // branch draws them: both availability flags are false, so an
        // else-branch would be the substitution the plan forbids.
        EndMode3D();

        // HUD overlays are laid out in logical pixels; scale them to the window.
        const nosp::render::example::HudScaleScope hudScale(layout_.scale);

        DrawHud();
    }

    void OnShutdown() override { meshModel_.Reset(); }

private:
    void BuildDisplaySubset() {
        const std::span<const BoundingBox> boxes = model_->InstanceBoxes();
        if (boxes.empty()) return;
        const std::size_t stride = std::max<std::size_t>(1, boxes.size() / kMaxDrawnBoxes);
        displayIds_.reserve(boxes.size() / stride + 1);
        for (std::size_t i = 0; i < boxes.size(); i += stride) displayIds_.push_back(i);
    }

    void GroupByVisibility() {
        visibleScratch_.clear();
        culledScratch_.clear();
        const std::span<const BoundingBox> boxes = model_->InstanceBoxes();
        const std::vector<std::size_t>& visible = model_->OracleVisible();
        for (const std::size_t id : displayIds_) {
            if (id >= boxes.size()) continue;
            const bool isVisible = std::binary_search(visible.begin(), visible.end(), id);
            (isVisible ? visibleScratch_ : culledScratch_).push_back(boxes[id]);
        }
    }

    /// The overlay text of one frame: fixed-size char buffers plus the views of
    /// the fitted strings that are BOTH declared and drawn. A plain stack object
    /// (no heap), so the headless `OverlayRects` path can hold one locally and
    /// the per-frame path one as a member.
    struct OverlayText {
        char line1[220]{};
        char line1Fit[220]{};
        char line2[220]{};
        char line2Fit[220]{};
        char line3[220]{};
        char line3Fit[220]{};
        char badge[220]{};
        char badgeFit[220]{};
        InstanceCullingLines lines{};
        bool badgeShown = false;
    };

    /// Format every overlay line and fit it to the width of the box it will be
    /// declared in -- the bottom-right slot inset by 4 px for the three readout
    /// lines, `BadgeWidth` of its own text for the badge. Fitting has to happen
    /// BEFORE the declaration measures the text, which is why the widths live
    /// here; no rectangle is computed here, the painted ones come from
    /// `Overlay(name)`. Each line gets its OWN buffer: the old code fitted all
    /// three through one `fitted` array, so a stored view stayed valid only
    /// until the next line was fitted.
    void FitOverlayText(const HudLayout& layout, OverlayText& text) const {
        const float hudW = Inset(layout.bottomRight, 4.0f).w;
        const std::size_t visible = model_->OracleVisible().size();

        std::snprintf(text.line1, sizeof(text.line1),
                      "instances %zu   visible %zu   culled %zu   axis mismatches %zu   "
                      "view-depth mismatches %zu",
                      model_->InstanceCount(), visible, model_->InstanceCount() - visible,
                      model_->AxisMismatches(), model_->DepthMismatches());
        text.lines.line1 = FitText(text.line1, 15, hudW,
                                   std::span<char>(text.line1Fit, sizeof(text.line1Fit)));

        std::snprintf(text.line2, sizeof(text.line2),
                      "view %zu/%zu   sub-volume %s   frustum corners outside planes %zu",
                      model_->ViewIndex(), InstanceCullingModel::kViewCount - 1,
                      model_->SubVolumeAccepted() ? "accepted" : "rejected",
                      model_->FrustumCornerFailures());
        text.lines.line2 = FitText(text.line2, 15, hudW,
                                   std::span<char>(text.line2Fit, sizeof(text.line2Fit)));

        const bool parity = (model_->AxisMismatches() == 0) && (model_->DepthMismatches() == 0);
        std::snprintf(text.line3, sizeof(text.line3),
                      "oracle parity (BruteForceIndex): %s  [%zu / %zu views]",
                      parity ? "EXACT" : "BROKEN", model_->TotalAxisMismatches(),
                      model_->TotalDepthMismatches());
        text.lines.line3 = FitText(text.line3, 15, hudW,
                                   std::span<char>(text.line3Fit, sizeof(text.line3Fit)));

        // The badge names both blocked dependencies, and is declared only while at
        // least one of them is unresolved; when neither is, nothing is drawn.
        text.badgeShown = model_->SceneEntry()[0] != '\0' || model_->PredictorEntry()[0] != '\0';
        std::snprintf(text.badge, sizeof(text.badge), "unavailable: %s   unavailable: %s",
                      model_->SceneEntry(), model_->PredictorEntry());
        const float badgeW = BadgeWidth(text.badge, 13, std::max(0.0f, layout.topBand.w - 8.0f));
        text.lines.badge = FitText(text.badge, 13, std::max(0.0f, badgeW - 16.0f),
                                   std::span<char>(text.badgeFit, sizeof(text.badgeFit)));
    }

    /// Declare this frame's overlay geometry: format and fit the text once, then
    /// call `InstanceCullingOverlayRects` ONCE into the fixed member array. This
    /// is the only place the view's overlay geometry is computed.
    void RefreshOverlays() {
        FitOverlayText(layout_, overlayText_);
        overlayCount_ = InstanceCullingOverlayRects(overlayText_.badgeShown, overlayText_.lines,
                                                    layout_, overlays_);
    }

    /// The rectangle this frame's declaration gave `name`, or a shared zero rect
    /// when the overlay is not part of this frame's state. A zero rect paints
    /// nothing, so looking up an absent name is harmless -- but the text drawers
    /// guard on the same flag that gated the declaration, because `DrawText` has
    /// no zero-size.
    [[nodiscard]] const Rect& Overlay(std::string_view name) const {
        for (std::size_t i = 0; i < overlayCount_; ++i) {
            if (overlays_[i].name == name) return overlays_[i].rect;
        }
        static const Rect kNone{};
        return kNone;
    }

    /// Paint the three readout lines and the blocked-dependency badge. Every
    /// position comes from the declaration: nothing here recomputes the slot.
    void DrawHud() {
        const Rect& l1 = Overlay(kLine1);
        const Rect& l2 = Overlay(kLine2);
        const Rect& l3 = Overlay(kLine3);

        DrawText(overlayText_.lines.line1.data(), static_cast<int>(l1.x), static_cast<int>(l1.y),
                 15, Color{ 226, 232, 244, 255 });
        DrawText(overlayText_.lines.line2.data(), static_cast<int>(l2.x), static_cast<int>(l2.y),
                 15, Color{ 200, 208, 224, 255 });
        // The parity line is the same number the invariant and `--verify` check:
        // green only while it is EXACT.
        const bool parity = (model_->AxisMismatches() == 0) && (model_->DepthMismatches() == 0);
        DrawText(overlayText_.lines.line3.data(), static_cast<int>(l3.x), static_cast<int>(l3.y),
                 15, parity ? Color{ 130, 240, 160, 255 } : Color{ 255, 120, 120, 255 });

        // The two blocked dependencies, named on screen as well as in the
        // narration panel.
        if (!overlayText_.badgeShown) return; // the declaration skipped it too
        const Rect& badge = Overlay(kUnavailable);
        const Rect& badgeText = Overlay(kUnavailableText);
        const Rectangle area{ badge.x, badge.y, badge.w, badge.h };
        DrawRectangleRec(area, Color{ 60, 26, 26, 225 });
        DrawRectangleLinesEx(area, 1.0f, Color{ 220, 120, 120, 255 });
        DrawText(overlayText_.lines.badge.data(), static_cast<int>(badgeText.x),
                 static_cast<int>(badgeText.y), 13, Color{ 255, 190, 190, 255 });
    }

    InstanceCullingModel* model_ = nullptr;
    nosp::render::ModelHandle meshModel_{};
    OrbitCameraState orbit_{};
    Camera3D camera_{};
    HudLayout layout_{};
    /// The per-frame overlay state: the fitted strings, the declared rectangles
    /// and their count. All fixed-size members -- `Draw` allocates nothing.
    OverlayText overlayText_{};
    std::array<NamedRect, kExampleOverlayCapacity> overlays_{};
    std::size_t overlayCount_ = 0;
    std::vector<std::size_t> displayIds_{};
    std::vector<BoundingBox> visibleScratch_{};
    std::vector<BoundingBox> culledScratch_{};
    int width_ = 1280;
    int height_ = 720;
};

} // namespace

int main(int argc, char** argv) {
    InstanceCullingModel model;
    InstanceCullingView view(model);

    ExampleShellConfig config{};
    config.title = "NOSP E11 -- Instance Culling (frustum vs oracle)";
    config.exampleId = "instance_culling";

    return ExampleShell::Run(argc, argv, model, view, config, &model);
}
