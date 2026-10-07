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
#include <cstdio>
#include <span>
#include <vector>

namespace {

using nosp::render::example::ApplyOrbitCamera;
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
using nosp::render::example::InstanceCullingModel;
using nosp::render::example::InstanceCullingOverlayRects;
using nosp::render::example::InvariantRegistry;
using nosp::render::example::IStepModel;
using nosp::render::example::IStepView;
using nosp::render::example::NamedRect;
using nosp::render::example::NarrationSink;
using nosp::render::example::OrbitCameraState;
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
        char l1[220];
        char l2[220];
        char l3[220];
        char badge[220];
        const std::size_t visible = model_->OracleVisible().size();
        std::snprintf(l1, sizeof(l1),
                      "instances %zu   visible %zu   culled %zu   axis mismatches %zu   "
                      "view-depth mismatches %zu",
                      model_->InstanceCount(), visible, model_->InstanceCount() - visible,
                      model_->AxisMismatches(), model_->DepthMismatches());
        std::snprintf(l2, sizeof(l2),
                      "view %zu/%zu   sub-volume %s   frustum corners outside planes %zu",
                      model_->ViewIndex(), InstanceCullingModel::kViewCount - 1,
                      model_->SubVolumeAccepted() ? "accepted" : "rejected",
                      model_->FrustumCornerFailures());
        const bool parity = (model_->AxisMismatches() == 0) && (model_->DepthMismatches() == 0);
        std::snprintf(l3, sizeof(l3), "oracle parity (BruteForceIndex): %s  [%zu / %zu views]",
                      parity ? "EXACT" : "BROKEN", model_->TotalAxisMismatches(),
                      model_->TotalDepthMismatches());
        std::snprintf(badge, sizeof(badge), "unavailable: %s   unavailable: %s",
                      model_->SceneEntry(), model_->PredictorEntry());
        const bool badgeShown =
            model_->SceneEntry()[0] != '\0' || model_->PredictorEntry()[0] != '\0';
        return InstanceCullingOverlayRects(l1, l2, l3, badgeShown, badge, layout, out);
    }

    void Draw(const IStepModel&, const StepPlayer&, const NarrationSink&,
              const InvariantRegistry&) override {
        if (!IsWindowReady()) return;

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

    void DrawHud() {
        const HudLayout& L = layout_;
        const float maxW = std::max(0.0f, L.bottomRight.w - 8.0f);
        char line[220];
        char fitted[220];

        const std::size_t visible = model_->OracleVisible().size();
        std::snprintf(line, sizeof(line),
                      "instances %zu   visible %zu   culled %zu   axis mismatches %zu   "
                      "view-depth mismatches %zu",
                      model_->InstanceCount(), visible, model_->InstanceCount() - visible,
                      model_->AxisMismatches(), model_->DepthMismatches());
        const std::string_view l1 = FitText(line, 15, maxW, std::span<char>(fitted, sizeof(fitted)));
        DrawText(l1.data(), static_cast<int>(L.bottomRight.x + 4.0f),
                 static_cast<int>(L.bottomRight.y + 4.0f), 15, Color{ 226, 232, 244, 255 });

        std::snprintf(line, sizeof(line),
                      "view %zu/%zu   sub-volume %s   frustum corners outside planes %zu",
                      model_->ViewIndex(), InstanceCullingModel::kViewCount - 1,
                      model_->SubVolumeAccepted() ? "accepted" : "rejected",
                      model_->FrustumCornerFailures());
        const std::string_view l2 = FitText(line, 15, maxW, std::span<char>(fitted, sizeof(fitted)));
        DrawText(l2.data(), static_cast<int>(L.bottomRight.x + 4.0f),
                 static_cast<int>(L.bottomRight.y + 26.0f), 15, Color{ 200, 208, 224, 255 });

        const bool parity = (model_->AxisMismatches() == 0) && (model_->DepthMismatches() == 0);
        std::snprintf(line, sizeof(line), "oracle parity (BruteForceIndex): %s  [%zu / %zu views]",
                      parity ? "EXACT" : "BROKEN", model_->TotalAxisMismatches(),
                      model_->TotalDepthMismatches());
        const std::string_view l3 = FitText(line, 15, maxW, std::span<char>(fitted, sizeof(fitted)));
        DrawText(l3.data(), static_cast<int>(L.bottomRight.x + 4.0f),
                 static_cast<int>(L.bottomRight.y + 48.0f), 15,
                 parity ? Color{ 130, 240, 160, 255 } : Color{ 255, 120, 120, 255 });

        // The two blocked dependencies, named on screen as well as in the
        // narration panel.
        std::snprintf(line, sizeof(line), "unavailable: %s   unavailable: %s",
                      model_->SceneEntry(), model_->PredictorEntry());
        const int textWidth = MeasureText(line, 13);
        const Rectangle area{ L.topBand.x + L.topBand.w - static_cast<float>(textWidth) - 28.0f,
                              L.topBand.y, static_cast<float>(textWidth) + 16.0f, 22.0f };
        DrawRectangleRec(area, Color{ 60, 26, 26, 225 });
        DrawRectangleLinesEx(area, 1.0f, Color{ 220, 120, 120, 255 });
        DrawText(line, static_cast<int>(area.x + 8.0f), static_cast<int>(area.y + 4.0f), 13,
                 Color{ 255, 190, 190, 255 });
    }

    InstanceCullingModel* model_ = nullptr;
    nosp::render::ModelHandle meshModel_{};
    OrbitCameraState orbit_{};
    Camera3D camera_{};
    HudLayout layout_{};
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
