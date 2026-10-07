// CompareBackendsExample -- E12, `nosp_ex_compare_backends` (Benchmark,
// ORDER 1200). The Raylib view plus `main` for CompareBackendsModel; the work
// and every claim live in the model, which is window-free and headless-verified
// by `--verify` and by tests/render/examples/test_compare_backends_model.cpp.
//
// HONESTY STRUCTURE OF THIS VIEW
// ------------------------------
// `comparison-harness` owns the scenario catalogue, and its implementation has
// not landed (its header is a set of dead declarations). This view therefore
// draws NO scenario list, NO scenario selector and NO aggregated harness report:
// `ScenarioCatalogueAvailable()` is false and there is no branch that draws one.
// What it does draw is real -- the shared view set, the real frustum handed to
// every backend, and the real parity/cost table those backends produced.
//
// The latency bars are wall-clock and therefore LIVE ONLY: they are never
// narrated and never written to the snapshot JSON, so the JSON stays
// byte-identical across runs (the framework's `snapshot_json_deterministic`).

#include "nosp/render/example/models/CompareBackendsModel.hpp"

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
using nosp::render::example::CompareBackendsModel;
using nosp::render::example::CompareBackendsOverlayRects;
using nosp::render::example::ComputeHudLayout;
using nosp::render::example::DrawChildBoxes;
using nosp::render::example::DrawFrustumWireframe;
using nosp::render::example::ExampleShell;
using nosp::render::example::ExampleShellConfig;
using nosp::render::example::FitOrbitToBox;
using nosp::render::example::FitText;
using nosp::render::example::HandleMouseOrbit;
using nosp::render::example::HudLayout;
using nosp::render::example::InvariantRegistry;
using nosp::render::example::IStepModel;
using nosp::render::example::IStepView;
using nosp::render::example::NamedRect;
using nosp::render::example::NarrationSink;
using nosp::render::example::OrbitCameraState;
using nosp::render::example::StepPlayer;
using nosp::render::example::ToBox3;

/// At most this many instance boxes are submitted per frame; fixed stride, so
/// the picture is deterministic and the per-frame path allocates nothing.
constexpr std::size_t kMaxDrawnBoxes = 300;

class CompareBackendsView final : public IStepView {
public:
    explicit CompareBackendsView(CompareBackendsModel& model) : model_(&model) {
        orbit_.yawRad = 0.9f;
        orbit_.pitchRad = 0.4f;
        orbit_.fovyDeg = 45.0f;
        displayScratch_.reserve(kMaxDrawnBoxes);
        visibleScratch_.reserve(kMaxDrawnBoxes);
        displayIds_.reserve(kMaxDrawnBoxes + 1);
    }

    void OnResize(int width, int height) override {
        width_ = (width > 0) ? width : 1;
        height_ = (height > 0) ? height : 1;
        layout_ = ComputeHudLayout(static_cast<float>(width_), static_cast<float>(height_), false);
    }

    void OnLayout(const HudLayout& layout) override { layout_ = layout; }

    std::size_t OverlayRects(const IStepModel&, const HudLayout& layout,
                             std::span<NamedRect> out) const override {
        const char* entry = model_->ScenarioEntry();
        char text[192];
        const bool shown = entry != nullptr && entry[0] != '\0' && !model_->ScenarioCatalogueAvailable();
        std::snprintf(text, sizeof(text), "unavailable: %s (no scenario catalogue)",
                      shown ? entry : "");
        return CompareBackendsOverlayRects(shown, text, layout, out);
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
                                          Color{ 120, 132, 156, 70 });

        DrawBoundingBox(model_->Bounds(), Color{ 80, 96, 120, 200 });

        // The oracle-visible instances for the current view, highlighted; the
        // rest of the submitted stride stays faint.
        visibleScratch_.clear();
        displayScratch_.clear();
        const std::vector<std::size_t>& visible = model_->OracleVisible();
        const std::span<const BoundingBox> boxes = model_->InstanceBoxes();
        for (const std::size_t id : displayIds_) {
            if (id >= boxes.size()) continue;
            displayScratch_.push_back(boxes[id]);
            const bool isVisible = std::binary_search(visible.begin(), visible.end(), id);
            if (isVisible) visibleScratch_.push_back(boxes[id]);
        }
        DrawChildBoxes(displayScratch_, Color{ 110, 118, 134, 70 });
        DrawChildBoxes(visibleScratch_, Color{ 120, 235, 150, 200 });

        // The shared view set and the ONE frustum the backends were fed.
        for (std::size_t i = 0; i < model_->ViewCount(); ++i) {
            const bool current = (i == model_->ViewIndex());
            DrawSphere(model_->ViewCameraAt(i).position, current ? 0.012f : 0.006f,
                       current ? Color{ 255, 226, 120, 255 } : Color{ 140, 150, 170, 180 });
        }
        DrawFrustumWireframe(model_->ViewCamera(), aspect, CompareBackendsModel::kNearDist,
                             CompareBackendsModel::kFarDist, Color{ 160, 200, 255, 220 });

        // NO scenario list and NO harness report exist here, and no branch draws
        // them: `ScenarioCatalogueAvailable()` is false.
        EndMode3D();

        DrawBackendTable();
        DrawUnavailableBadge();
    }

    void OnShutdown() override { meshModel_.Reset(); }

private:
    void BuildDisplaySubset() {
        const std::span<const BoundingBox> boxes = model_->InstanceBoxes();
        if (boxes.empty()) return;
        const std::size_t stride = std::max<std::size_t>(1, boxes.size() / kMaxDrawnBoxes);
        displayIds_.clear();
        for (std::size_t i = 0; i < boxes.size(); i += stride) displayIds_.push_back(i);
    }

    void DrawBackendTable() {
        constexpr std::size_t kCount = CompareBackendsModel::kBackendCount;
        std::size_t maxMemory = 1;
        double maxMicros = 1.0;
        for (std::size_t b = 0; b < kCount; ++b) {
            maxMemory = std::max(maxMemory, model_->MemoryUsage(b));
            maxMicros = std::max(maxMicros, model_->MeanQueryMicros(b));
        }

        const float left = layout_.sceneRect.x + 8.0f;
        float top = layout_.sceneRect.y + 30.0f;
        const float rowHeight = 22.0f;
        const float barWidth = 90.0f;
        char line[220];
        char fitted[220];
        const float textMaxW = std::max(0.0f, layout_.sceneRect.w - 16.0f);

        DrawText("backend                visible  mismatches  memory        mean query",
                 static_cast<int>(left), static_cast<int>(top - 18.0f), 13,
                 Color{ 190, 196, 210, 255 });

        for (std::size_t b = 0; b < kCount; ++b) {
            const bool parity = (b == 0) || (model_->ViewMismatches(b) == 0);
            const Color textColor = (b == 0) ? Color{ 200, 208, 224, 255 }
                                             : (parity ? Color{ 130, 240, 160, 255 }
                                                       : Color{ 255, 120, 120, 255 });
            std::snprintf(line, sizeof(line), "%-18s %8zu %11zu", model_->ShortBackendName(b),
                          model_->BackendVisible(b).size(), model_->ViewMismatches(b));
            DrawText(line, static_cast<int>(left), static_cast<int>(top), 13, textColor);

            // Deterministic memory bar.
            const float memoryFraction =
                static_cast<float>(model_->MemoryUsage(b)) / static_cast<float>(maxMemory);
            DrawRectangleRec(Rectangle{ left + 200.0f, top + 1.0f, barWidth * memoryFraction, 11.0f },
                             Color{ 70, 110, 170, 220 });
            // LIVE latency bar: wall-clock, never narrated, never snapshotted.
            const float latencyFraction =
                static_cast<float>(model_->MeanQueryMicros(b) / maxMicros);
            DrawRectangleRec(Rectangle{ left + 300.0f, top + 1.0f, barWidth * latencyFraction, 11.0f },
                             Color{ 200, 160, 70, 220 });

            top += rowHeight;
        }

        std::snprintf(line, sizeof(line),
                      "view %zu/%zu   instances %zu   oracle visible %zu   frustum fed %zu times",
                      model_->ViewIndex(), model_->ViewCount() - 1, model_->InstanceCount(),
                      model_->OracleVisible().size(), model_->FrustumUseCount(model_->ViewIndex()));
        const std::string_view summary = FitText(line, 14, textMaxW,
                                                 std::span<char>(fitted, sizeof(fitted)));
        DrawText(summary.data(), static_cast<int>(left), static_cast<int>(top + 4.0f), 14,
                 Color{ 226, 232, 244, 255 });

        bool allExact = true;
        for (std::size_t b = 1; b < kCount; ++b) {
            allExact = allExact && (model_->TotalMismatches(b) == 0);
        }
        std::snprintf(line, sizeof(line), "oracle parity over every view so far: %s",
                      allExact ? "EXACT" : "BROKEN");
        const std::string_view parityText = FitText(line, 14, textMaxW,
                                                    std::span<char>(fitted, sizeof(fitted)));
        DrawText(parityText.data(), static_cast<int>(left), static_cast<int>(top + 24.0f), 14,
                 allExact ? Color{ 130, 240, 160, 255 } : Color{ 255, 120, 120, 255 });
    }

    void DrawUnavailableBadge() {
        const char* entry = model_->ScenarioEntry();
        if (entry == nullptr || entry[0] == '\0') return;
        if (model_->ScenarioCatalogueAvailable()) return;

        char text[192];
        std::snprintf(text, sizeof(text), "unavailable: %s (no scenario catalogue)", entry);
        const int fontSize = 14;
        const int textWidth = MeasureText(text, fontSize);
        const Rectangle area{ layout_.topBand.x + layout_.topBand.w - static_cast<float>(textWidth) - 28.0f,
                              layout_.topBand.y, static_cast<float>(textWidth) + 16.0f, 24.0f };
        DrawRectangleRec(area, Color{ 60, 26, 26, 225 });
        DrawRectangleLinesEx(area, 1.0f, Color{ 220, 120, 120, 255 });
        DrawText(text, static_cast<int>(area.x + 8.0f), static_cast<int>(area.y + 5.0f), fontSize,
                 Color{ 255, 190, 190, 255 });
    }

    CompareBackendsModel* model_ = nullptr;
    nosp::render::ModelHandle meshModel_{};
    OrbitCameraState orbit_{};
    Camera3D camera_{};
    HudLayout layout_{};
    std::vector<BoundingBox> displayScratch_{};
    std::vector<BoundingBox> visibleScratch_{};
    std::vector<std::size_t> displayIds_{};
    int width_ = 1280;
    int height_ = 720;
};

} // namespace

int main(int argc, char** argv) {
    CompareBackendsModel model;
    CompareBackendsView view(model);

    ExampleShellConfig config{};
    config.title = "NOSP E12 -- Backend Comparison (identical views, oracle parity)";
    config.exampleId = "compare_backends";

    return ExampleShell::Run(argc, argv, model, view, config, &model);
}
