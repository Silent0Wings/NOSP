// InferenceRebuildExample -- E10, `nosp_ex_inference_rebuild` (Neural Runtime,
// ORDER 1000). The Raylib view plus `main` for InferenceRebuildModel; the work
// and every claim live in the model, which is window-free and headless-verified
// by `--verify` and by tests/render/examples/test_inference_rebuild_model.cpp.
//
// HONESTY STRUCTURE OF THIS VIEW
// ------------------------------
// The pipeline stage this example covers needs a BOUND Model 1 ONNX, which has
// not landed (`runtime-inference-replay-runner`). The model therefore reports
// `BoundModelAvailable() == false` and `NeuralTreeAvailable() == false`, and the
// view has NO branch that draws a stand-in: there is no axis/offset/depth
// gizmo, no synthetic prediction overlay and no "example" neural tree. The
// unavailable half is stated in words -- in the narration panel the shell draws,
// and in the on-screen badge below -- exactly as the plan requires.
//
// What IS drawn is real: the loaded bunny, the scripted camera's real frustum
// and ray fan, and the real SAH baseline tree the controller actually built.

#include "nosp/render/example/models/InferenceRebuildModel.hpp"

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
using nosp::render::example::DrawRayFan;
using nosp::render::example::ExampleShell;
using nosp::render::example::ExampleShellConfig;
using nosp::render::example::FitOrbitToBox;
using nosp::render::example::FitText;
using nosp::render::example::HandleMouseOrbit;
using nosp::render::example::HudLayout;
using nosp::render::example::inference_rebuild_overlay::kPhaseBar;
using nosp::render::example::inference_rebuild_overlay::kPhaseCaption;
using nosp::render::example::inference_rebuild_overlay::kPhaseFrame;
using nosp::render::example::inference_rebuild_overlay::kUnavailable;
using nosp::render::example::inference_rebuild_overlay::kUnavailableText;
using nosp::render::example::InferenceRebuildLines;
using nosp::render::example::InferenceRebuildModel;
using nosp::render::example::InferenceRebuildOverlayRects;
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

/// How many of the real tree's nodes are drawn. Fixed and preallocated: the
/// per-frame path never allocates.
constexpr std::size_t kDrawnTreeNodes = 48;

/// The phase bar's caption: the six scripted phases, in order. Literal-backed so
/// `.data()` is NUL-terminated for Raylib's DrawText.
constexpr std::string_view kPhaseCaptionText =
    "scripted path: static | slow orbit | fast orbit | jitter | revisit | teleport";

class InferenceRebuildView final : public IStepView {
public:
    explicit InferenceRebuildView(InferenceRebuildModel& model) : model_(&model) {
        orbit_.yawRad = 0.9f;
        orbit_.pitchRad = 0.35f;
        orbit_.fovyDeg = 45.0f;
        nodeBoxes_.reserve(kDrawnTreeNodes);
    }

    void OnResize(int width, int height) override {
        width_ = (width > 0) ? width : 1;
        height_ = (height > 0) ? height : 1;
        layout_ = ComputeHudLayout(static_cast<float>(width_), static_cast<float>(height_), false);
    }

    void OnLayout(const HudLayout& layout) override { layout_ = layout; }

    std::size_t OverlayRects(const IStepModel&, const HudLayout& layout,
                             std::span<NamedRect> out) const override {
        // The headless half of the SAME declaration the frame draws from: the
        // local storage is fixed-size stack memory, and this fits and forwards
        // exactly what `RefreshOverlays` forwards for the same layout and model
        // state, so the rects the collision test checks are the drawn ones.
        OverlayText text;
        FitOverlayText(layout, text);
        return InferenceRebuildOverlayRects(text.badgeShown, text.lines, layout, out);
    }

    void Draw(const IStepModel&, const StepPlayer&, const NarrationSink&,
              const InvariantRegistry&) override {
        if (!IsWindowReady()) return;

        // Declare this frame's overlay geometry FIRST. Everything the two
        // overlay helpers below paint is looked up from that declaration by
        // name, so the rectangles the collision test checks and the rectangles
        // on screen are the same ones by construction.
        RefreshOverlays();

        if (!meshModel_.Valid()) {
            meshModel_ = BuildTriangleModel(model_->Triangles(), Color{ 150, 172, 205, 255 });
            FitOrbitToBox(orbit_, ToBox3(model_->Bounds()), 1.7f);
            ApplyOrbitCamera(orbit_, camera_);
        }
        if (HandleMouseOrbit(orbit_)) ApplyOrbitCamera(orbit_, camera_);

        // The tree's node boxes change only when a rebuild happened, so the
        // scratch is refilled per REBUILD, never per frame.
        if (model_->RefitsPerformed() != drawnRefits_) {
            drawnRefits_ = model_->RefitsPerformed();
            NodeBoxes().clear();
            const nosp::spatial::FlatBVH& tree = model_->Controller().CurrentTree();
            for (const nosp::spatial::BvhNode& node : tree.nodes) {
                if (NodeBoxes().size() >= kDrawnTreeNodes) break;
                NodeBoxes().push_back(node.box);
            }
        }

        const Camera3D& scripted = model_->Camera();
        const float aspect = static_cast<float>(width_) / static_cast<float>(height_);

        BeginMode3D(camera_);
        DrawGrid(12, 0.05f);
        if (meshModel_.Valid()) DrawModel(meshModel_.Get(), Vector3{ 0.0f, 0.0f, 0.0f }, 1.0f, WHITE);

        // Scene bounds and the real tree the controller built (the SAH baseline,
        // today). Drawing the live tree is not a stand-in: it is the tree.
        const BoundingBox sceneBox = model_->Bounds();
        DrawBoundingBox(sceneBox, Color{ 90, 120, 160, 200 });
        if (!NodeBoxes().empty()) {
            DrawChildBoxes(NodeBoxes(), Color{ 90, 220, 150, 150 });
        }

        // The scripted camera of this frame: its frustum, its ray fan and a
        // marker from the eye to the look-at point.
        DrawFrustumWireframe(scripted, aspect, InferenceRebuildModel::kNearDist,
                             InferenceRebuildModel::kFarDist, Color{ 120, 160, 220, 200 });
        DrawRayFan(scripted, aspect, InferenceRebuildModel::kNearDist, 6,
                   Color{ 90, 200, 220, 60 });
        DrawLine3D(scripted.position, scripted.target, Color{ 255, 226, 120, 220 });
        DrawSphere(scripted.position, 0.01f,
                   model_->GateFired() ? Color{ 255, 120, 90, 255 } : Color{ 120, 220, 160, 255 });

        // NO neural-tree / prediction overlay exists here, and no branch draws
        // one: `NeuralTreeAvailable()` is false because there is no bound Model 1
        // ONNX. Adding an else-branch would be the substitution the plan forbids.
        EndMode3D();

        // HUD overlays are laid out in logical pixels; scale them to the window.
        const nosp::render::example::HudScaleScope hudScale(layout_.scale);

        DrawPhaseBar();
        DrawUnavailableBadge();
    }

    void OnShutdown() override { meshModel_.Reset(); }

private:
    [[nodiscard]] std::vector<BoundingBox>& NodeBoxes() noexcept { return nodeBoxes_; }

    /// The overlay text of one frame: fixed-size char buffers plus the views of
    /// the fitted strings that are BOTH declared and drawn. A plain stack object
    /// (no heap), so the headless `OverlayRects` path can hold one locally and
    /// the per-frame path one as a member.
    struct OverlayText {
        char captionFit[96]{};
        char frame[192]{};
        char frameFit[192]{};
        char badge[192]{};
        char badgeFit[192]{};
        InferenceRebuildLines lines{};
        bool badgeShown = false;
    };

    /// Format every overlay line and fit it to the width of the box it will be
    /// declared in. The fit widths are those boxes' widths -- the phase bar is
    /// the bottom-right slot inset by 4 px, the badge is `BadgeWidth` of its own
    /// text -- and they are needed here because the text has to be fitted BEFORE
    /// the declaration measures it. No rectangle is computed here: the ones that
    /// are painted come from `Overlay(name)`.
    void FitOverlayText(const HudLayout& layout, OverlayText& text) const {
        const float barW = Inset(layout.bottomRight, 4.0f).w;
        text.lines.caption = FitText(kPhaseCaptionText, 13, barW,
                                     std::span<char>(text.captionFit, sizeof(text.captionFit)));

        std::snprintf(text.frame, sizeof(text.frame),
                      "frame %zu / %zu   phase '%s' %zu/%zu   gate %s   refits %zu   cost %.1f",
                      model_->Frame(), InferenceRebuildModel::kFrameCount - 1,
                      model_->PhaseName(), model_->FrameInPhase(),
                      InferenceRebuildModel::kFramesPerPhase - 1,
                      model_->GateFired() ? "REFIT" : "hold", model_->RefitsPerformed(),
                      model_->CostSah());
        text.lines.frame = FitText(text.frame, 14, barW,
                                   std::span<char>(text.frameFit, sizeof(text.frameFit)));

        // The badge exists only while the stage is blocked; when it does not, the
        // declaration skips it and the helper below draws nothing at all.
        const char* entry = model_->BlockingEntry();
        text.badgeShown = entry != nullptr && entry[0] != '\0' && !model_->BoundModelAvailable();
        std::snprintf(text.badge, sizeof(text.badge), "unavailable: %s (no bound Model 1 ONNX)",
                      text.badgeShown ? entry : "");
        const float badgeW = BadgeWidth(text.badge, 14, std::max(0.0f, layout.topBand.w - 8.0f));
        text.lines.badge = FitText(text.badge, 14, std::max(0.0f, badgeW - 16.0f),
                                   std::span<char>(text.badgeFit, sizeof(text.badgeFit)));
    }

    /// Declare this frame's overlay geometry: format and fit the text once, then
    /// call `InferenceRebuildOverlayRects` ONCE into the fixed member array. This
    /// is the only place the view's overlay geometry is computed.
    void RefreshOverlays() {
        FitOverlayText(layout_, overlayText_);
        overlayCount_ = InferenceRebuildOverlayRects(overlayText_.badgeShown, overlayText_.lines,
                                                    layout_, overlays_);
    }

    /// The rectangle this frame's declaration gave `name`, or a shared zero rect
    /// when the overlay is not part of this frame's state (an absent badge). A
    /// zero rect paints nothing, so looking up an absent name is harmless -- but
    /// the text drawers guard on the same flag that gated the declaration,
    /// because `DrawText` has no zero-size.
    [[nodiscard]] const Rect& Overlay(std::string_view name) const {
        for (std::size_t i = 0; i < overlayCount_; ++i) {
            if (overlays_[i].name == name) return overlays_[i].rect;
        }
        static const Rect kNone{};
        return kNone;
    }

    void DrawPhaseBar() {
        constexpr int kSegments = 6;
        // Offsets INSIDE the declared bar: the caption row the declaration put at
        // its top, then the 12 px segment row and the frame line below it. The
        // box itself, and the two text rects, come from the declaration.
        constexpr float kStripTop = 18.0f;
        constexpr float kStripHeight = 12.0f;
        const Rect& bar = Overlay(kPhaseBar);
        const Rect& caption = Overlay(kPhaseCaption);
        const Rect& frame = Overlay(kPhaseFrame);

        DrawText(overlayText_.lines.caption.data(), static_cast<int>(caption.x),
                 static_cast<int>(caption.y), 13, Color{ 190, 196, 210, 255 });

        const float cell = bar.w / static_cast<float>(kSegments);
        for (int i = 0; i < kSegments; ++i) {
            const bool current = (static_cast<std::size_t>(i) == model_->Phase());
            const Rectangle rect{ bar.x + cell * static_cast<float>(i), bar.y + kStripTop,
                                  cell - 2.0f, kStripHeight };
            DrawRectangleRec(rect, current ? Color{ 60, 120, 190, 255 } : Color{ 40, 44, 54, 255 });
            DrawRectangleLinesEx(rect, 1.0f, Color{ 90, 100, 120, 255 });
        }

        DrawText(overlayText_.lines.frame.data(), static_cast<int>(frame.x),
                 static_cast<int>(frame.y), 14, Color{ 226, 232, 244, 255 });
    }

    /// One screen-visible statement of the blocked stage. The narration panel
    /// carries the same slug; this badge exists so the honesty claim is visible
    /// even with the narration panel scrolled.
    void DrawUnavailableBadge() {
        if (!overlayText_.badgeShown) return; // the declaration skipped it too

        const Rect& badge = Overlay(kUnavailable);
        const Rect& text = Overlay(kUnavailableText);
        const Rectangle area{ badge.x, badge.y, badge.w, badge.h };
        DrawRectangleRec(area, Color{ 60, 26, 26, 225 });
        DrawRectangleLinesEx(area, 1.0f, Color{ 220, 120, 120, 255 });
        DrawText(overlayText_.lines.badge.data(), static_cast<int>(text.x),
                 static_cast<int>(text.y), 14, Color{ 255, 190, 190, 255 });
    }

    InferenceRebuildModel* model_ = nullptr;
    nosp::render::ModelHandle meshModel_{};
    OrbitCameraState orbit_{};
    Camera3D camera_{};
    HudLayout layout_{};
    /// The per-frame overlay state: the fitted strings, the declared rectangles
    /// and their count. All fixed-size members -- `Draw` allocates nothing.
    OverlayText overlayText_{};
    std::array<NamedRect, kExampleOverlayCapacity> overlays_{};
    std::size_t overlayCount_ = 0;
    std::vector<BoundingBox> nodeBoxes_{};
    std::size_t drawnRefits_ = static_cast<std::size_t>(-1);
    int width_ = 1280;
    int height_ = 720;
};

} // namespace

int main(int argc, char** argv) {
    InferenceRebuildModel model;
    InferenceRebuildView view(model);

    // `--model PATH` / `--no-model` belong to this example (the framework CLI
    // rejects unknown flags, so they are consumed here, as E09's --run-dir is).
    // Default: the documented runtime model, found by walking up from the
    // working directory; when it is absent the gate-only loop runs and says so.
    std::string modelPath = nosp::render::ResolveAssetPath(InferenceRebuildModel::kDefaultModelPath);
    if (modelPath.empty()) modelPath = InferenceRebuildModel::kDefaultModelPath; // reported as missing
    std::vector<char*> forwarded;
    forwarded.reserve(static_cast<std::size_t>(argc));
    for (int i = 0; i < argc; ++i) {
        const std::string_view argument = argv[i];
        if (argument == "--model" && i + 1 < argc) {
            modelPath = argv[++i];
            continue;
        }
        if (argument == "--no-model") {
            modelPath.clear();
            continue;
        }
        forwarded.push_back(argv[i]);
    }
    model.SetModelPath(modelPath);

    ExampleShellConfig config{};
    config.title = "NOSP E10 -- Inference & Rebuild Runtime Loop";
    config.exampleId = "inference_rebuild";

    return ExampleShell::Run(static_cast<int>(forwarded.size()), forwarded.data(), model, view, config,
                             &model);
}
