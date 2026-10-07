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

#include <cstdio>
#include <span>
#include <vector>

namespace {

using nosp::render::example::ApplyOrbitCamera;
using nosp::render::example::BuildTriangleModel;
using nosp::render::example::ComputeHudLayout;
using nosp::render::example::DrawChildBoxes;
using nosp::render::example::DrawFrustumWireframe;
using nosp::render::example::DrawRayFan;
using nosp::render::example::ExampleShell;
using nosp::render::example::ExampleShellConfig;
using nosp::render::example::FitOrbitToBox;
using nosp::render::example::HandleMouseOrbit;
using nosp::render::example::HudLayout;
using nosp::render::example::InferenceRebuildModel;
using nosp::render::example::InferenceRebuildOverlayRects;
using nosp::render::example::InvariantRegistry;
using nosp::render::example::IStepModel;
using nosp::render::example::IStepView;
using nosp::render::example::NamedRect;
using nosp::render::example::NarrationSink;
using nosp::render::example::OrbitCameraState;
using nosp::render::example::StepPlayer;
using nosp::render::example::ToBox3;

/// How many of the real tree's nodes are drawn. Fixed and preallocated: the
/// per-frame path never allocates.
constexpr std::size_t kDrawnTreeNodes = 48;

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
        const char* entry = model_->BlockingEntry();
        char text[192];
        const bool shown = entry != nullptr && entry[0] != '\0' && !model_->BoundModelAvailable();
        std::snprintf(text, sizeof(text), "unavailable: %s (no bound Model 1 ONNX)",
                      shown ? entry : "");
        return InferenceRebuildOverlayRects(shown, text, layout, out);
    }

    void Draw(const IStepModel&, const StepPlayer&, const NarrationSink&,
              const InvariantRegistry&) override {
        if (!IsWindowReady()) return;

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

        DrawPhaseBar();
        DrawUnavailableBadge();
    }

    void OnShutdown() override { meshModel_.Reset(); }

private:
    [[nodiscard]] std::vector<BoundingBox>& NodeBoxes() noexcept { return nodeBoxes_; }

    void DrawPhaseBar() {
        constexpr int kSegments = 6;
        const float margin = layout_.bottomRight.x + 4.0f;
        const float barTop = layout_.bottomRight.y + layout_.bottomRight.h - 52.0f;
        const float barHeight = 12.0f;
        const float barWidth = layout_.bottomRight.w - 8.0f;
        const float cell = barWidth / static_cast<float>(kSegments);

        DrawText("scripted path: static | slow orbit | fast orbit | jitter | revisit | teleport",
                 static_cast<int>(margin), static_cast<int>(barTop - 18.0f), 13,
                 Color{ 190, 196, 210, 255 });
        for (int i = 0; i < kSegments; ++i) {
            const bool current = (static_cast<std::size_t>(i) == model_->Phase());
            const Rectangle rect{ margin + cell * static_cast<float>(i), barTop, cell - 2.0f,
                                  barHeight };
            DrawRectangleRec(rect, current ? Color{ 60, 120, 190, 255 } : Color{ 40, 44, 54, 255 });
            DrawRectangleLinesEx(rect, 1.0f, Color{ 90, 100, 120, 255 });
        }

        char line[160];
        std::snprintf(line, sizeof(line),
                      "frame %zu / %zu   phase '%s' %zu/%zu   gate %s   refits %zu   cost %.1f",
                      model_->Frame(), InferenceRebuildModel::kFrameCount - 1,
                      model_->PhaseName(), model_->FrameInPhase(),
                      InferenceRebuildModel::kFramesPerPhase - 1,
                      model_->GateFired() ? "REFIT" : "hold", model_->RefitsPerformed(),
                      model_->CostSah());
        DrawText(line, static_cast<int>(margin), static_cast<int>(barTop + 20.0f), 14,
                 Color{ 226, 232, 244, 255 });
    }

    /// One screen-visible statement of the blocked stage. The narration panel
    /// carries the same slug; this badge exists so the honesty claim is visible
    /// even with the narration panel scrolled.
    void DrawUnavailableBadge() {
        const char* entry = model_->BlockingEntry();
        if (entry == nullptr || entry[0] == '\0') return;
        if (model_->BoundModelAvailable()) return;

        char text[192];
        std::snprintf(text, sizeof(text), "unavailable: %s (no bound Model 1 ONNX)", entry);
        const int fontSize = 14;
        const int textWidth = MeasureText(text, fontSize);
        const Rectangle area{ layout_.topBand.x + layout_.topBand.w - static_cast<float>(textWidth) - 28.0f,
                              layout_.topBand.y, static_cast<float>(textWidth) + 16.0f, 24.0f };
        DrawRectangleRec(area, Color{ 60, 26, 26, 225 });
        DrawRectangleLinesEx(area, 1.0f, Color{ 220, 120, 120, 255 });
        DrawText(text, static_cast<int>(area.x + 8.0f), static_cast<int>(area.y + 5.0f), fontSize,
                 Color{ 255, 190, 190, 255 });
    }

    InferenceRebuildModel* model_ = nullptr;
    nosp::render::ModelHandle meshModel_{};
    OrbitCameraState orbit_{};
    Camera3D camera_{};
    HudLayout layout_{};
    std::vector<BoundingBox> nodeBoxes_{};
    std::size_t drawnRefits_ = static_cast<std::size_t>(-1);
    int width_ = 1280;
    int height_ = 720;
};

} // namespace

int main(int argc, char** argv) {
    InferenceRebuildModel model;
    InferenceRebuildView view(model);

    ExampleShellConfig config{};
    config.title = "NOSP E10 -- Inference & Rebuild Runtime Loop";
    config.exampleId = "inference_rebuild";

    return ExampleShell::Run(argc, argv, model, view, config, &model);
}
