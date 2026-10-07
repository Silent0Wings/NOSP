// E09 -- nosp_ex_training_replay: training + export replay.
//
// The view half of the example. Everything it draws comes from the model, which
// reads the run directory's real files. The view computes nothing, and it draws
// an explicit "unavailable" panel instead of a curve when a run has no per-epoch
// series.
//
//   * loss / accuracy curves growing: the revealed rows of the run's real
//     `metrics.csv`, one epoch per step;
//   * predictions against labels on the Lambert viewpoint radar: the real
//     exported `m2_predictions_*.csv` rows projected with the production
//     `ViewpointRadar::ProjectDirection`, coloured by whether the predicted
//     split axis matches the dataset's ground-truth label;
//   * a provenance badge chaining dataset -> run -> ONNX, red when the chain
//     does not resolve.

#include "nosp/render/ViewpointRadar.hpp"
#include "nosp/render/example/ExampleShell.hpp"
#include "nosp/render/example/OverlayLayout.hpp"
#include "nosp/render/example/models/TrainingReplayModel.hpp"

#include <algorithm>
#include <cmath>
#include <cstddef>
#include <cstdio>
#include <span>
#include <string>
#include <vector>

using nosp::render::ViewpointRadar;
using nosp::render::example::ComputeHudLayout;
using nosp::render::example::ExampleShell;
using nosp::render::example::ExampleShellConfig;
using nosp::render::example::FitText;
using nosp::render::example::HudLayout;
using nosp::render::example::InvariantRegistry;
using nosp::render::example::IStepModel;
using nosp::render::example::IStepView;
using nosp::render::example::NamedRect;
using nosp::render::example::NarrationSink;
using nosp::render::example::StepPlayer;
using nosp::render::example::TrainingReplayModel;
using nosp::render::example::TrainingReplayOverlayRects;

namespace {

/// The growing curve of the monitored metric, one revealed epoch per step.
void DrawCurve(const TrainingReplayModel& model, Rectangle area) {
    DrawRectangleRec(area, Color{ 14, 16, 22, 225 });
    DrawRectangleLinesEx(area, 1.0f, Color{ 80, 92, 112, 255 });

    char title[192];
    std::snprintf(title, sizeof(title), "%s over %zu epochs (metrics.csv)",
                  model.Monitor().empty() ? "val_expected_cost_ratio" : model.Monitor().c_str(),
                  model.Epochs().size());
    DrawText(title, static_cast<int>(area.x + 8.0f), static_cast<int>(area.y + 5.0f), 13,
             Color{ 150, 200, 255, 255 });

    const std::size_t total = model.Epochs().size();
    const std::size_t revealed = model.RevealedEpochs();
    if (total == 0 || revealed == 0) return;

    const float x0 = area.x + 44.0f;
    const float y0 = area.y + 28.0f;
    const float w = area.width - 60.0f;
    const float h = area.height - 52.0f;
    const double minValue = model.CurveMin();
    const double maxValue = model.CurveMax();
    const double span = (maxValue - minValue) > 0.0 ? (maxValue - minValue) : 1.0;

    const auto pointAt = [&](std::size_t index, double value) {
        const float fx = (total <= 1) ? 0.0f
                                      : static_cast<float>(index) / static_cast<float>(total - 1);
        const float fy = static_cast<float>((value - minValue) / span);
        return Vector2{ x0 + fx * w, y0 + (1.0f - fy) * h };
    };

    // Axis frame.
    DrawLine(static_cast<int>(x0), static_cast<int>(y0), static_cast<int>(x0),
             static_cast<int>(y0 + h), Color{ 70, 80, 100, 255 });
    DrawLine(static_cast<int>(x0), static_cast<int>(y0 + h), static_cast<int>(x0 + w),
             static_cast<int>(y0 + h), Color{ 70, 80, 100, 255 });
    char range[96];
    std::snprintf(range, sizeof(range), "%.6f", maxValue);
    DrawText(range, static_cast<int>(area.x + 4.0f), static_cast<int>(y0 - 4.0f), 11,
             Color{ 170, 178, 195, 255 });
    std::snprintf(range, sizeof(range), "%.6f", minValue);
    DrawText(range, static_cast<int>(area.x + 4.0f), static_cast<int>(y0 + h - 8.0f), 11,
             Color{ 170, 178, 195, 255 });

    // The revealed polyline.
    Vector2 previous{};
    bool havePrevious = false;
    for (std::size_t i = 0; i < revealed; ++i) {
        const Vector2 p = pointAt(i, model.MonitorValue(model.Epochs()[i]));
        if (havePrevious) {
            DrawLineV(previous, p, Color{ 120, 200, 255, 235 });
        }
        previous = p;
        havePrevious = true;
    }
    DrawCircleV(previous, 3.5f, Color{ 255, 226, 120, 255 });
}

/// The Lambert viewpoint radar: held-out views, coloured by prediction vs label.
void DrawRadar(const TrainingReplayModel& model, Rectangle area) {
    DrawRectangleRec(area, Color{ 14, 16, 22, 225 });
    DrawRectangleLinesEx(area, 1.0f, Color{ 80, 92, 112, 255 });
    DrawText("Lambert viewpoint radar (predictions vs labels)", static_cast<int>(area.x + 8.0f),
             static_cast<int>(area.y + 5.0f), 13, Color{ 150, 200, 255, 255 });

    const float radius = std::min(area.width, area.height) * 0.36f;
    const Vector2 centre{ area.x + area.width * 0.5f, area.y + area.height * 0.56f };
    DrawCircleLinesV(centre, radius, Color{ 70, 80, 100, 200 });
    DrawCircleLinesV(centre, radius * 0.5f, Color{ 70, 80, 100, 120 });
    DrawLine(static_cast<int>(centre.x - radius), static_cast<int>(centre.y),
             static_cast<int>(centre.x + radius), static_cast<int>(centre.y),
             Color{ 60, 68, 86, 160 });
    DrawLine(static_cast<int>(centre.x), static_cast<int>(centre.y - radius),
             static_cast<int>(centre.x), static_cast<int>(centre.y + radius),
             Color{ 60, 68, 86, 160 });

    const std::size_t revealed = model.RevealedHeldOut();
    std::size_t shown = 0;
    for (std::size_t i = 0; i < revealed && i < model.HeldOut().size(); ++i) {
        const auto& view = model.HeldOut()[i];
        const Vector3 direction{ view.direction[0], view.direction[1], view.direction[2] };
        // The production projection: Lambert azimuthal equal-area onto the disc.
        const auto projected = ViewpointRadar::ProjectDirection(direction, view.predictedAxis, 1.0f);
        const Vector2 p{ centre.x + projected.u * radius, centre.y - projected.v * radius };
        const bool match = view.labelResolved && view.predictedAxis == view.labelAxis;
        DrawCircleV(p, match ? 2.6f : 3.2f,
                    match ? Color{ 110, 220, 160, 220 } : Color{ 255, 120, 120, 240 });
        ++shown;
    }

    char legend[256];
    std::snprintf(legend, sizeof(legend),
                  "%zu / %zu held-out views shown   axis matches %zu / %zu", shown,
                  model.HeldOut().size(), model.HeldOutAxisMatches(), model.HeldOut().size());
    DrawText(legend, static_cast<int>(area.x + 8.0f), static_cast<int>(area.y + area.height - 22.0f),
             12, Color{ 205, 212, 226, 255 });
}

class TrainingReplayView final : public IStepView {
public:
    explicit TrainingReplayView(TrainingReplayModel& model) : model_(&model) {}

    void OnResize(int width, int height) override {
        width_ = (width > 0) ? width : 1;
        height_ = (height > 0) ? height : 1;
        layout_ = ComputeHudLayout(static_cast<float>(width_), static_cast<float>(height_), false);
    }

    void OnLayout(const HudLayout& layout) override { layout_ = layout; }

    std::size_t OverlayRects(const IStepModel&, const HudLayout& layout,
                             std::span<NamedRect> out) const override {
        return TrainingReplayOverlayRects(model_->EpochSeriesAvailable(),
                                          model_->HeldOutAvailable(), layout, out);
    }

    void Draw(const IStepModel&, const StepPlayer&, const NarrationSink&,
              const InvariantRegistry&) override {
        if (!IsWindowReady()) return;

        const HudLayout& L = layout_;
        const float halfWidth = std::max(10.0f, (L.sceneRect.w - 24.0f) * 0.5f);
        const float top = L.sceneRect.y + 8.0f;
        const float badgeH = 62.0f;
        const float panelH = std::max(10.0f, L.sceneRect.h - badgeH - 24.0f);
        const float left = L.sceneRect.x + 8.0f;
        const float right = L.sceneRect.x + 16.0f + halfWidth;

        if (model_->EpochSeriesAvailable()) {
            DrawCurve(*model_, Rectangle{ left, top, halfWidth, panelH });
        } else {
            DrawRectangleRec(Rectangle{ left, top, halfWidth, 110.0f },
                             Color{ 40, 22, 22, 230 });
            DrawRectangleLinesEx(Rectangle{ left, top, halfWidth, 110.0f }, 1.0f,
                                 Color{ 200, 110, 110, 255 });
            DrawText(TrainingReplayModel::kEpochUnavailable, static_cast<int>(left + 8.0f),
                     static_cast<int>(top + 8.0f), 14, Color{ 255, 150, 150, 255 });
            DrawText("no curve is drawn: the run has no per-epoch metrics",
                     static_cast<int>(left + 8.0f), static_cast<int>(top + 30.0f), 12,
                     Color{ 220, 190, 190, 255 });
            char status[256];
            std::snprintf(status, sizeof(status), "run status '%s', epochs_run %zu",
                          model_->SummaryStatus().c_str(), model_->SummaryEpochsRun());
            DrawText(status, static_cast<int>(left + 8.0f), static_cast<int>(top + 50.0f), 12,
                     Color{ 200, 208, 224, 255 });
        }

        if (model_->HeldOutAvailable()) {
            DrawRadar(*model_, Rectangle{ right, top, halfWidth, panelH });
        } else {
            const Rectangle panel{ right, top, halfWidth, 110.0f };
            DrawRectangleRec(panel, Color{ 40, 22, 22, 230 });
            DrawRectangleLinesEx(panel, 1.0f, Color{ 200, 110, 110, 255 });
            DrawText(TrainingReplayModel::kHeldOutUnavailable, static_cast<int>(panel.x + 8.0f),
                     static_cast<int>(panel.y + 8.0f), 14, Color{ 255, 150, 150, 255 });
            DrawText("no predictions are drawn: no exported CSV names this run's checkpoint",
                     static_cast<int>(panel.x + 8.0f), static_cast<int>(panel.y + 30.0f), 12,
                     Color{ 220, 190, 190, 255 });
        }

        // --- provenance badge ------------------------------------------------
        // Only a dataset hash RECORDED by the run binds it (audit B4).
        const bool green = model_->Status() == TrainingReplayModel::ChainStatus::MatchRecorded;
        const Rectangle badge{ L.sceneRect.x, L.sceneRect.y + L.sceneRect.h - badgeH,
                               L.sceneRect.w, badgeH };
        DrawRectangleRec(badge, green ? Color{ 18, 40, 26, 235 } : Color{ 44, 18, 18, 235 });
        DrawRectangleLinesEx(badge, 2.0f,
                             green ? Color{ 110, 220, 160, 255 } : Color{ 255, 110, 110, 255 });
        char fitBuf[512];
        const float textMaxW = std::max(0.0f, badge.width - 20.0f);
        const auto drawFitted = [&](const char* text, float x, float y, int size, Color c) {
            const std::string_view fitted =
                FitText(text, size, textMaxW, std::span<char>(fitBuf, sizeof(fitBuf)));
            DrawText(fitted.data(), static_cast<int>(x), static_cast<int>(y), size, c);
        };
        char chain[256];
        std::snprintf(chain, sizeof(chain), "PROVENANCE %s   dataset -> run -> ONNX",
                      model_->StatusName());
        drawFitted(chain, badge.x + 10.0f, badge.y + 6.0f, 16,
                   green ? Color{ 150, 255, 190, 255 } : Color{ 255, 150, 150, 255 });
        drawFitted(model_->ChainReason().c_str(), badge.x + 10.0f, badge.y + 28.0f, 12,
                   green ? Color{ 200, 240, 215, 255 } : Color{ 240, 200, 200, 255 });
        char shas[512];
        std::snprintf(shas, sizeof(shas), "dataset %.12s   run echo %.12s   onnx %.12s",
                      model_->DatasetSha256().empty() ? "(unresolved)" : model_->DatasetSha256().c_str(),
                      model_->ConfigEchoSha256().empty() ? "(unresolved)"
                                                          : model_->ConfigEchoSha256().c_str(),
                      model_->OnnxSha256().empty() ? "(unresolved)" : model_->OnnxSha256().c_str());
        drawFitted(shas, badge.x + 10.0f, badge.y + 44.0f, 11, Color{ 190, 200, 216, 255 });
    }

private:
    TrainingReplayModel* model_ = nullptr;
    HudLayout layout_{};
    int width_ = 1280;
    int height_ = 720;
};

} // namespace

int main(int argc, char** argv) {
    TrainingReplayModel model;
    TrainingReplayView view(model);

    // `--run-dir PATH` belongs to this example: the framework's CLI contract is
    // frozen and rejects unknown flags, so the example consumes the flag here and
    // passes the rest through unchanged.
    std::vector<char*> forwarded;
    forwarded.reserve(static_cast<std::size_t>(argc));
    for (int i = 0; i < argc; ++i) {
        const std::string argument = argv[i];
        if (argument == "--run-dir") {
            if (i + 1 < argc) {
                model.SetRunDirectory(argv[++i]);
            }
            continue;
        }
        if (argument.rfind("--run-dir=", 0) == 0) {
            model.SetRunDirectory(argument.substr(std::string("--run-dir=").size()));
            continue;
        }
        forwarded.push_back(argv[i]);
    }

    ExampleShellConfig config{};
    config.title = "NOSP E09 -- Training Replay (epochs, held-out views, provenance)";
    config.exampleId = "training_replay";

    return ExampleShell::Run(static_cast<int>(forwarded.size()), forwarded.data(), model, view,
                             config, &model);
}
