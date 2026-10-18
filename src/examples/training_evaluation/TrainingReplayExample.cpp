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
//
// ONE SOURCE OF TRUTH (plan_hud_overlay_rects_single_source.md): this view no
// longer recomputes its overlay geometry while drawing. `RefreshOverlays` calls
// `TrainingReplayOverlayRects` -- the same pure function the collision test
// drives -- into a fixed member array, and every `Draw*` helper positions itself
// from those returned rectangles, looked up by name.
//
// Every overlay line is fitted with `FitText` against the width of the box it
// will be declared in, and the fitted string is passed to BOTH the declaration
// and `DrawText`. That is what fixes the E09 overflow: the "unavailable" reason
// used to be drawn at full length, running under the invariant column, while the
// declared box stayed narrow and the collision test still passed. Fitting is done
// in a second pass against the boxes the first pass published, so the fit width
// can never drift from the declared geometry.

#include "nosp/render/ViewpointRadar.hpp"
#include "nosp/render/example/ExampleShell.hpp"
#include "nosp/render/example/OverlayLayout.hpp"
#include "nosp/render/example/models/TrainingReplayModel.hpp"
#include "nosp/render/example/SceneDraw.hpp"

#include <algorithm>
#include <array>
#include <cmath>
#include <cstddef>
#include <cstdio>
#include <span>
#include <string>
#include <string_view>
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
using nosp::render::example::kTrainingReplayOverlayCapacity;
using nosp::render::example::NarrationSink;
using nosp::render::example::Rect;
using nosp::render::example::StepPlayer;
using nosp::render::example::TrainingReplayModel;
using nosp::render::example::TrainingReplayOverlayRects;
using nosp::render::example::TrainingReplayPanelLines;
using nosp::render::example::TrainingReplayProvenanceLines;

namespace {

/// The three text rects of one panel, as declared this frame.
struct PanelTextRects {
    Rect title{};
    Rect detail{};
    Rect status{};
};

/// Draw a panel shell (fill + 1 px border) into `area`.
void DrawPanel(const Rect& area, Color fill, Color border, float borderWidth = 1.0f) {
    const Rectangle r{ area.x, area.y, area.w, area.h };
    DrawRectangleRec(r, fill);
    DrawRectangleLinesEx(r, borderWidth, border);
}

void DrawTextAt(std::string_view text, const Rect& r, int fontSize, Color colour) {
    DrawText(text.data(), static_cast<int>(r.x), static_cast<int>(r.y), fontSize, colour);
}

/// The growing curve of the monitored metric, one revealed epoch per step.
/// `area` and the three text rects come from the declared overlay geometry.
void DrawCurve(const TrainingReplayModel& model, const Rect& area, const PanelTextRects& text,
               std::string_view title, std::string_view maxLabel, std::string_view minLabel) {
    DrawPanel(area, Color{ 14, 16, 22, 225 }, Color{ 80, 92, 112, 255 });
    DrawTextAt(title, text.title, 13, Color{ 150, 200, 255, 255 });

    const std::size_t total = model.Epochs().size();
    const std::size_t revealed = model.RevealedEpochs();
    if (total == 0 || revealed == 0) return;

    const float x0 = area.x + 44.0f;
    const float y0 = area.y + 28.0f;
    const float w = area.w - 60.0f;
    const float h = area.h - 52.0f;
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
    DrawTextAt(maxLabel, text.detail, 11, Color{ 170, 178, 195, 255 });
    DrawTextAt(minLabel, text.status, 11, Color{ 170, 178, 195, 255 });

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
void DrawRadar(const TrainingReplayModel& model, const Rect& area, const Rect& titleRect,
               const Rect& legendRect, std::string_view title, std::string_view legend) {
    DrawPanel(area, Color{ 14, 16, 22, 225 }, Color{ 80, 92, 112, 255 });
    DrawTextAt(title, titleRect, 13, Color{ 150, 200, 255, 255 });

    const float radius = std::min(area.w, area.h) * 0.36f;
    const Vector2 centre{ area.x + area.w * 0.5f, area.y + area.h * 0.56f };
    DrawCircleLinesV(centre, radius, Color{ 70, 80, 100, 200 });
    DrawCircleLinesV(centre, radius * 0.5f, Color{ 70, 80, 100, 120 });
    DrawLine(static_cast<int>(centre.x - radius), static_cast<int>(centre.y),
             static_cast<int>(centre.x + radius), static_cast<int>(centre.y),
             Color{ 60, 68, 86, 160 });
    DrawLine(static_cast<int>(centre.x), static_cast<int>(centre.y - radius),
             static_cast<int>(centre.x), static_cast<int>(centre.y + radius),
             Color{ 60, 68, 86, 160 });

    const std::size_t revealed = model.RevealedHeldOut();
    for (std::size_t i = 0; i < revealed && i < model.HeldOut().size(); ++i) {
        const auto& view = model.HeldOut()[i];
        const Vector3 direction{ view.direction[0], view.direction[1], view.direction[2] };
        // The production projection: Lambert azimuthal equal-area onto the disc.
        const auto projected = ViewpointRadar::ProjectDirection(direction, view.predictedAxis, 1.0f);
        const Vector2 p{ centre.x + projected.u * radius, centre.y - projected.v * radius };
        const bool match = view.labelResolved && view.predictedAxis == view.labelAxis;
        DrawCircleV(p, match ? 2.6f : 3.2f,
                    match ? Color{ 110, 220, 160, 220 } : Color{ 255, 120, 120, 240 });
    }

    DrawTextAt(legend, legendRect, 12, Color{ 205, 212, 226, 255 });
}

/// The red "nothing is drawn, and here is why" panel.
void DrawUnavailablePanel(const Rect& area, const PanelTextRects& text, std::string_view title,
                          std::string_view detail, std::string_view status) {
    DrawPanel(area, Color{ 40, 22, 22, 230 }, Color{ 200, 110, 110, 255 });
    DrawTextAt(title, text.title, 14, Color{ 255, 150, 150, 255 });
    DrawTextAt(detail, text.detail, 12, Color{ 220, 190, 190, 255 });
    DrawTextAt(status, text.status, 12, Color{ 200, 208, 224, 255 });
}

class TrainingReplayView final : public IStepView {
public:
    explicit TrainingReplayView(TrainingReplayModel& model) : model_(&model) {}

    void OnResize(int width, int height) override {
        width_ = (width > 0) ? width : 1;
        height_ = (height > 0) ? height : 1;
        layout_ = ComputeHudLayout(static_cast<float>(width_), static_cast<float>(height_), false);
        RefreshOverlays();
    }

    void OnLayout(const HudLayout& layout) override {
        layout_ = layout;
        RefreshOverlays();
    }

    std::size_t OverlayRects(const IStepModel&, const HudLayout& layout,
                             std::span<NamedRect> out) const override {
        // The same call `RefreshOverlays` makes, so the collision test drives the
        // identical geometry the view draws.
        return Declare(layout, out, fitted_, fittedRadar_, provenance_);
    }

    void Draw(const IStepModel&, const StepPlayer&, const NarrationSink&,
              const InvariantRegistry&) override {
        if (!IsWindowReady()) return;

        // The model advances during the frame, so the overlay set is recomputed
        // once, here, before anything is drawn -- and then only read.
        RefreshOverlays();

        // This view is all HUD, laid out in logical pixels; scale it to the window.
        const nosp::render::example::HudScaleScope hudScale(layout_.scale);

        const bool curveAvailable = model_->EpochSeriesAvailable();
        const bool radarAvailable = model_->HeldOutAvailable();

        const Rect curveBox = Overlay(curveAvailable ? kCurve : kCurveUnavailable);
        const Rect radarBox = Overlay(radarAvailable ? kRadar : kRadarUnavailable);

        if (curveAvailable) {
            DrawCurve(*model_, curveBox,
                      PanelTextRects{ Overlay(kCurveTitle), Overlay(kCurveMax), Overlay(kCurveMin) },
                      fitted_.title, fitted_.detail, fitted_.status);
        } else {
            DrawUnavailablePanel(
                curveBox,
                PanelTextRects{ Overlay(kCurveTitle), Overlay(kCurveDetail), Overlay(kCurveStatus) },
                fitted_.title, fitted_.detail, fitted_.status);
        }

        if (radarAvailable) {
            DrawRadar(*model_, radarBox, Overlay(kRadarTitle), Overlay(kRadarLegend),
                      fittedRadar_.title, fittedRadar_.detail);
        } else {
            DrawUnavailablePanel(
                radarBox,
                PanelTextRects{ Overlay(kRadarTitle), Overlay(kRadarDetail), Overlay(kRadarStatus) },
                fittedRadar_.title, fittedRadar_.detail, fittedRadar_.status);
        }

        // --- provenance badge ------------------------------------------------
        // Only a dataset hash RECORDED by the run binds it (audit B4).
        const bool green = model_->Status() == TrainingReplayModel::ChainStatus::MatchRecorded;
        const Rect badge = Overlay(kProvenance);
        DrawPanel(badge, green ? Color{ 18, 40, 26, 235 } : Color{ 44, 18, 18, 235 },
                  green ? Color{ 110, 220, 160, 255 } : Color{ 255, 110, 110, 255 }, 2.0f);
        DrawTextAt(provenance_.chain, Overlay(kProvenanceChain), 16,
                   green ? Color{ 150, 255, 190, 255 } : Color{ 255, 150, 150, 255 });
        DrawTextAt(provenance_.reason, Overlay(kProvenanceReason), 12,
                   green ? Color{ 200, 240, 215, 255 } : Color{ 240, 200, 200, 255 });
        DrawTextAt(provenance_.shas, Overlay(kProvenanceShas), 11, Color{ 190, 200, 216, 255 });
    }

private:
    using OverlayLines = nosp::render::example::TrainingReplayPanelLines;

    /// Rebuild the declared overlay set for the current model state.
    ///
    /// Two passes over the SAME pure function. Pass 1 publishes the boxes (the
    /// text is empty, so nothing can overflow); pass 2 fits each line to the box
    /// pass 1 published and declares for real. Fitting against the declared width
    /// -- rather than a number repeated here -- is what keeps the drawn string and
    /// the checked rect identical. Both passes are pure arithmetic: no allocation.
    void RefreshOverlays() {
        FormatRawLines();

        std::array<NamedRect, kOverlayMax> probe{};
        Declare(layout_, probe, OverlayLines{}, OverlayLines{}, TrainingReplayProvenanceLines{});
        FitLines(probe);

        overlayCount_ = Declare(layout_, overlays_, fitted_, fittedRadar_, provenance_);
    }

    /// The shared declaration call: one geometry function, used by the frame, by
    /// the pass-1 probe and by the `OverlayRects` override.
    std::size_t Declare(const HudLayout& layout, std::span<NamedRect> out,
                        const OverlayLines& curve, const OverlayLines& radar,
                        const TrainingReplayProvenanceLines& provenance) const {
        return TrainingReplayOverlayRects(model_->EpochSeriesAvailable(), model_->HeldOutAvailable(),
                                          curve, radar, provenance, layout, out);
    }

    /// Format every overlay line into its fixed member buffer (not yet fitted).
    void FormatRawLines() {
        // Short lines: the two panels are ~290 px wide, and the long forms were
        // cut with "..." (owner's V-E09 run, 2026-10-17).
        std::snprintf(rawCurveTitle_, sizeof(rawCurveTitle_), "%s per epoch (%zu)",
                      model_->Monitor().empty() ? "val_expected_cost_ratio"
                                                : model_->Monitor().c_str(),
                      model_->Epochs().size());
        std::snprintf(rawCurveDetail_, sizeof(rawCurveDetail_), "this run has no metrics.csv");
        std::snprintf(rawCurveStatus_, sizeof(rawCurveStatus_),
                      "run status '%s', epochs_run %zu", model_->SummaryStatus().c_str(),
                      model_->SummaryEpochsRun());
        std::snprintf(rawCurveMax_, sizeof(rawCurveMax_), "%.4f", model_->CurveMax());
        std::snprintf(rawCurveMin_, sizeof(rawCurveMin_), "%.4f", model_->CurveMin());

        std::snprintf(rawRadarTitle_, sizeof(rawRadarTitle_), "predicted axis vs label");
        std::snprintf(rawRadarDetail_, sizeof(rawRadarDetail_), "%zu held-out views",
                      model_->HeldOut().size());
        std::snprintf(rawRadarStatus_, sizeof(rawRadarStatus_), "no predictions for this run");
        // The legend says what the dots mean and counts the dots ON SCREEN.
        const std::size_t shown = std::min(model_->RevealedHeldOut(), model_->HeldOut().size());
        std::size_t right = 0;
        for (std::size_t i = 0; i < shown; ++i) {
            const auto& view = model_->HeldOut()[i];
            if (view.labelResolved && view.predictedAxis == view.labelAxis) ++right;
        }
        if (shown == 0) {
            std::snprintf(rawRadarLegend_, sizeof(rawRadarLegend_), "after training: level 2");
        } else {
            std::snprintf(rawRadarLegend_, sizeof(rawRadarLegend_), "green right %zu, red wrong %zu", right,
                          shown - right);
        }

        std::snprintf(rawChain_, sizeof(rawChain_), "PROVENANCE %s   dataset -> run -> ONNX",
                      model_->StatusName());
        std::snprintf(rawShas_, sizeof(rawShas_), "dataset %.12s   run echo %.12s   onnx %.12s",
                      model_->DatasetSha256().empty() ? "(unresolved)"
                                                      : model_->DatasetSha256().c_str(),
                      model_->ConfigEchoSha256().empty() ? "(unresolved)"
                                                         : model_->ConfigEchoSha256().c_str(),
                      model_->OnnxSha256().empty() ? "(unresolved)"
                                                   : model_->OnnxSha256().c_str());
    }

    /// Fit each line to the box pass 1 declared, so the drawn string is exactly
    /// the string the collision test measures.
    void FitLines(std::span<const NamedRect> probe) {
        const bool curveAvailable = model_->EpochSeriesAvailable();
        const bool radarAvailable = model_->HeldOutAvailable();

        const Rect curveBox = Lookup(probe, curveAvailable ? kCurve : kCurveUnavailable);
        const Rect radarBox = Lookup(probe, radarAvailable ? kRadar : kRadarUnavailable);
        const Rect badge = Lookup(probe, kProvenance);

        // Text is inset 8 px from the panel edge (4 px on the curve's axis labels),
        // with the same 8 px kept clear on the right.
        const float curveW = FitWidth(curveBox, 8.0f);
        const float axisW = FitWidth(curveBox, 4.0f);
        const float radarW = FitWidth(radarBox, 8.0f);
        const float badgeW = FitWidth(badge, 10.0f);

        fitted_.title =
            curveAvailable
                ? FitText(rawCurveTitle_, 13, curveW, std::span<char>(fitCurveTitle_))
                : FitText(rawCurveTitle_, 14, curveW, std::span<char>(fitCurveTitle_));
        fitted_.detail = curveAvailable
                                   ? FitText(rawCurveMax_, 11, axisW, std::span<char>(fitCurveDetail_))
                                   : FitText(rawCurveDetail_, 12, curveW,
                                             std::span<char>(fitCurveDetail_));
        fitted_.status = curveAvailable
                                   ? FitText(rawCurveMin_, 11, axisW, std::span<char>(fitCurveStatus_))
                                   : FitText(rawCurveStatus_, 12, curveW,
                                             std::span<char>(fitCurveStatus_));

        fittedRadar_.title =
            radarAvailable
                ? FitText(rawRadarTitle_, 13, radarW, std::span<char>(fitRadarTitle_))
                : FitText(rawRadarTitle_, 14, radarW, std::span<char>(fitRadarTitle_));
        fittedRadar_.detail = radarAvailable
                                   ? FitText(rawRadarLegend_, 12, radarW,
                                             std::span<char>(fitRadarDetail_))
                                   : FitText(rawRadarDetail_, 12, radarW,
                                             std::span<char>(fitRadarDetail_));
        fittedRadar_.status = FitText(rawRadarStatus_, 12, radarW, std::span<char>(fitRadarStatus_));

        provenance_.chain = FitText(rawChain_, 16, badgeW, std::span<char>(fitChain_));
        provenance_.reason = FitText(model_->ChainReason(), 12, badgeW, std::span<char>(fitReason_));
        provenance_.shas = FitText(rawShas_, 11, badgeW, std::span<char>(fitShas_));
    }

    /// Fitting budget for a line inset `dx` from its box's left edge.
    static float FitWidth(const Rect& box, float dx) noexcept {
        return std::max(0.0f, box.w - dx - 8.0f);
    }

    static const Rect& Lookup(std::span<const NamedRect> rects, std::string_view name) noexcept {
        for (const NamedRect& r : rects) {
            if (r.name == name) return r.rect;
        }
        static const Rect kNone{};
        return kNone;
    }

    /// The declared rect for `name`, or a zero rect when this frame omits it.
    [[nodiscard]] const Rect& Overlay(std::string_view name) const noexcept {
        return Lookup(std::span<const NamedRect>(overlays_.data(), overlayCount_), name);
    }

    static constexpr std::size_t kOverlayMax = kTrainingReplayOverlayCapacity;

    // Declared rect names, mirroring the header's `training_replay_overlay`.
    static constexpr std::string_view kCurve = "e09.curve";
    static constexpr std::string_view kCurveUnavailable = "e09.curve-unavailable";
    static constexpr std::string_view kCurveTitle = "e09.curve.title";
    static constexpr std::string_view kCurveDetail = "e09.curve.detail";
    static constexpr std::string_view kCurveStatus = "e09.curve.status";
    static constexpr std::string_view kCurveMax = "e09.curve.max";
    static constexpr std::string_view kCurveMin = "e09.curve.min";
    static constexpr std::string_view kRadar = "e09.radar";
    static constexpr std::string_view kRadarUnavailable = "e09.radar-unavailable";
    static constexpr std::string_view kRadarTitle = "e09.radar.title";
    static constexpr std::string_view kRadarDetail = "e09.radar.detail";
    static constexpr std::string_view kRadarStatus = "e09.radar.status";
    static constexpr std::string_view kRadarLegend = "e09.radar.legend";
    static constexpr std::string_view kProvenance = "e09.provenance";
    static constexpr std::string_view kProvenanceChain = "e09.provenance.chain";
    static constexpr std::string_view kProvenanceReason = "e09.provenance.reason";
    static constexpr std::string_view kProvenanceShas = "e09.provenance.shas";

    TrainingReplayModel* model_ = nullptr;
    HudLayout layout_{};
    int width_ = 1280;
    int height_ = 720;

    std::array<NamedRect, kOverlayMax> overlays_{};
    std::size_t overlayCount_ = 0;

    // Raw (unfitted) text, formatted once per frame.
    char rawCurveTitle_[192]{};
    char rawCurveDetail_[256]{};
    char rawCurveStatus_[256]{};
    char rawCurveMax_[64]{};
    char rawCurveMin_[64]{};
    char rawRadarTitle_[192]{};
    char rawRadarDetail_[320]{};
    char rawRadarStatus_[256]{};
    char rawRadarLegend_[320]{};
    char rawChain_[256]{};
    char rawShas_[512]{};

    // Fitted storage. Fixed arrays: the per-frame path never allocates.
    char fitCurveTitle_[192]{};
    char fitCurveDetail_[256]{};
    char fitCurveStatus_[256]{};
    char fitRadarTitle_[192]{};
    char fitRadarDetail_[320]{};
    char fitRadarStatus_[256]{};
    char fitChain_[256]{};
    char fitReason_[256]{};
    char fitShas_[512]{};

    TrainingReplayPanelLines fitted_{};
    TrainingReplayPanelLines fittedRadar_{};
    TrainingReplayProvenanceLines provenance_{};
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
            model.SetRunDirectory(argument.substr(std::string("--run-dir=").length()));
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
