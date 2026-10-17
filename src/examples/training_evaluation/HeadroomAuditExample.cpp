// E08 -- nosp_ex_headroom_audit: the audit that runs BEFORE training.
//
// The view half of the example. Every number it draws comes from the model,
// which comes from `nosp::spatial::AuditHeadroom` -- the same function the
// `nosp_headroom_audit` CLI runs. The view computes nothing.
//
//   * per-view bars: oracle / best constant / spatial median / random, each
//     C / C_SAH, with the SAH line at 1.0;
//   * the running means as views accumulate;
//   * the verdict line, which becomes the production verdict string once the
//     last view is in;
//   * at level 1, the real camera-distance shells with their own reference CSVs.

#include "nosp/render/example/ExampleShell.hpp"
#include "nosp/render/example/OverlayLayout.hpp"
#include "nosp/render/example/models/HeadroomAuditModel.hpp"
#include "nosp/render/example/SceneDraw.hpp"

#include <algorithm>
#include <array>
#include <cmath>
#include <cstddef>
#include <cstdio>
#include <span>
#include <string>

using nosp::render::example::ComputeHudLayout;
using nosp::render::example::ExampleShell;
using nosp::render::example::ExampleShellConfig;
using nosp::render::example::FitText;
using nosp::render::example::HeadroomAuditModel;
using nosp::render::example::HeadroomAuditBarLine;
using nosp::render::example::HeadroomAuditCsvLine;
using nosp::render::example::HeadroomAuditOverlayRects;
using nosp::render::example::HeadroomAuditProgressLine;
using nosp::render::example::HeadroomAuditShellLines;
using nosp::render::example::HeadroomAuditTitleLine;
using nosp::render::example::HeadroomAuditVerdictLine;
using nosp::render::example::HudLayout;
using nosp::render::example::InvariantRegistry;
using nosp::render::example::IStepModel;
using nosp::render::example::IStepView;
using nosp::render::example::NamedRect;
using nosp::render::example::kExampleOverlayCapacity;
using nosp::render::example::NarrationSink;
using nosp::render::example::StepPlayer;
using nosp::render::example::Rect;

namespace {

class HeadroomAuditView final : public IStepView {
public:
    explicit HeadroomAuditView(HeadroomAuditModel& model) : model_(&model) {}

    void OnResize(int width, int height) override {
        width_ = (width > 0) ? width : 1;
        height_ = (height > 0) ? height : 1;
        layout_ = ComputeHudLayout(static_cast<float>(width_), static_cast<float>(height_), false);
    }

    void OnLayout(const HudLayout& layout) override { layout_ = layout; }

    std::size_t OverlayRects(const IStepModel&, const HudLayout& layout,
                             std::span<NamedRect> out) const override {
        // Forward to the shared overlay rects function with the same arguments.
        return HeadroomAuditOverlayRects(titleLines_, barLines_, progressLines_,
                                         verdictLines_, csvLines_,
                                         model_->ShellCount() > 0 ? &shellLines_ : nullptr,
                                         layout, out);
    }

    void Draw(const IStepModel&, const StepPlayer&, const NarrationSink&,
              const InvariantRegistry&) override {
        if (!IsWindowReady()) return;

        RefreshOverlays();

        // This view is all HUD, laid out in logical pixels; scale it to the window.
        const nosp::render::example::HudScaleScope hudScale(layout_.scale);

        const float left = layout_.sceneRect.x + 8.0f;
        float y = layout_.sceneRect.y + 40.0f;
        const float barWidth = std::max(10.0f, layout_.sceneRect.w - 90.0f);
        const float barHeight = 22.0f;
        const float rowPitch = 62.0f;
        static_cast<void>(left);
        static_cast<void>(y);
        static_cast<void>(barWidth);
        static_cast<void>(barHeight);
        static_cast<void>(rowPitch);

        // The title box: encloses the text drawn at y.
        const Rect& titleBox = Overlay("e08.title");
        DrawText(titleLines_.text.data(), static_cast<int>(titleBox.x),
                 static_cast<int>(titleBox.y), 15, Color{ 150, 200, 255, 255 });
        y = titleBox.y + 30.0f;

        // A window around 1.0 wide enough to show the audit's verdict margins.
        const double worstRow = std::max({ 1.0, model_->RunningOracleMean(),
                                           model_->RunningBestConstantMean(),
                                           model_->RunningSpatialMedianMean(),
                                           model_->RunningRandomMean() });
        const double scaleMin = std::min(0.98, model_->RunningOracleMean() - 0.005);
        const double scaleMax = std::max(1.05, worstRow + 0.005);

        // Draw each bar from the declared rects.
        for (std::size_t i = 0; i < 4; ++i) {
            const std::string_view barName = barNames_[i];
            const Rect& barBox = Overlay(barName);
            if (barBox.w <= 0.0f) continue;

            // The label is above the bar track.
            const Rect& labelBox = Overlay(barLabelNames_[i]);
            DrawText(barLines_[i].label.data(), static_cast<int>(labelBox.x),
                     static_cast<int>(labelBox.y), 12, Color{ 205, 212, 226, 255 });

            // The bar track.
            const Rect& trackBox = Overlay(barTrackNames_[i]);
            const Rectangle track{ trackBox.x, trackBox.y, trackBox.w, trackBox.h };
            DrawRectangleRec(track, Color{ 18, 20, 26, 220 });
            DrawRectangleLinesEx(track, 1.0f, Color{ 70, 80, 100, 255 });

            // The fill.
            const double value = (i == 0) ? model_->RunningOracleMean()
                                : (i == 1) ? model_->RunningBestConstantMean()
                                : (i == 2) ? model_->RunningSpatialMedianMean()
                                           : model_->RunningRandomMean();
            if (scaleMin < scaleMax && std::isfinite(value)) {
                const double clamped = std::clamp(value, scaleMin, scaleMax);
                const float w = static_cast<float>((clamped - scaleMin) / (scaleMax - scaleMin)) * trackBox.w;
                const Color colour = (i == 0) ? Color{ 110, 220, 160, 235 }
                                    : (i == 1) ? Color{ 120, 190, 255, 235 }
                                    : (i == 2) ? Color{ 200, 170, 250, 235 }
                                               : Color{ 250, 180, 130, 235 };
                DrawRectangleRec(Rectangle{ trackBox.x, trackBox.y, w, trackBox.h }, colour);
            }

            // The SAH reference at 1.0.
            if (scaleMin < 1.0 && scaleMax > 1.0) {
                const float x = trackBox.x +
                                static_cast<float>((1.0 - scaleMin) / (scaleMax - scaleMin)) * trackBox.w;
                DrawLine(static_cast<int>(x), static_cast<int>(trackBox.y), static_cast<int>(x),
                         static_cast<int>(trackBox.y + trackBox.h), Color{ 255, 226, 120, 255 });
            }

            // The value text to the right of the bar.
            const Rect& valueBox = Overlay(barValueNames_[i]);
            DrawText(barLines_[i].value.data(), static_cast<int>(valueBox.x),
                     static_cast<int>(valueBox.y), 13, Color{ 226, 232, 244, 255 });

            y += rowPitch;
        }

        // Progress box: the bar and its text.
        const Rect& progressBox = Overlay("e08.progress");
        DrawRectangleRec(Rectangle{ progressBox.x, progressBox.y, progressBox.w, 14.0f },
                         Color{ 18, 20, 26, 220 });
        DrawRectangleRec(Rectangle{ progressBox.x, progressBox.y,
                                    progressBox.w * progressLines_.fill, 14.0f },
                         Color{ 90, 200, 220, 220 });
        const Rect& progressTextBox = Overlay("e08.progress.text");
        DrawText(progressLines_.text.data(), static_cast<int>(progressTextBox.x),
                 static_cast<int>(progressTextBox.y), 13, Color{ 205, 212, 226, 255 });
        y += 52.0f;

        // The verdict line.
        const Rect& verdictBox = Overlay("e08.verdict");
        DrawText(verdictLines_.text.data(), static_cast<int>(verdictBox.x),
                 static_cast<int>(verdictBox.y), 14,
                 model_->AccumulationComplete() ? Color{ 255, 226, 120, 255 }
                                                : Color{ 200, 214, 240, 255 });
        y += 26.0f;

        // The ground-truth cross-check.
        const Rect& csvBox = Overlay("e08.csv");
        DrawText(csvLines_.text.data(), static_cast<int>(csvBox.x),
                 static_cast<int>(csvBox.y), 13,
                 model_->CanonicalRoundedExact() ? Color{ 120, 220, 160, 255 }
                                                 : Color{ 255, 120, 120, 255 });
        y += 22.0f;

        // Level 1: the real camera-distance shells.
        if (model_->ShellCount() > 0) {
            const Rect& shellBox = Overlay("e08.shells");
            if (shellBox.w > 0.0f) {
                DrawText(shellLines_.title.data(), static_cast<int>(shellBox.x),
                         static_cast<int>(shellBox.y), 13, Color{ 150, 200, 255, 255 });
                y = shellBox.y + 20.0f;
                for (std::size_t i = 0; i < shellLines_.rows.size(); ++i) {
                    const std::string_view rowName = shellRowNames_[i];
                    const Rect& rowBox = Overlay(rowName);
                    DrawText(shellLines_.rows[i].data(), static_cast<int>(rowBox.x),
                             static_cast<int>(rowBox.y), 13, Color{ 205, 212, 226, 255 });
                    y += 18.0f;
                }
            }
        }
    }

private:
    void RefreshOverlays() {
        // Format and fit the title.
        const float textMaxW = std::max(0.0f, layout_.sceneRect.w - 16.0f);
        titleLines_.text =
            FitText("headroom audit: C / C_SAH per row (1.000000 = SAH, lower is better)",
                    15, textMaxW, std::span<char>(titleBuf_, sizeof(titleBuf_)));

        // Format and fit the bar labels and values.
        const char* labels[4] = {
            "oracle (per-view best cell)", "best constant cell",
            "spatial median (largest-extent axis, t = 0.50)",
            "random finite cell (production report value)"
        };
        const double values[4] = {
            model_->RunningOracleMean(), model_->RunningBestConstantMean(),
            model_->RunningSpatialMedianMean(), model_->RunningRandomMean()
        };
        for (std::size_t i = 0; i < 4; ++i) {
            barLines_[i].label = FitText(labels[i], 12, textMaxW,
                                         std::span<char>(labelBufs_[i], sizeof(labelBufs_[i])));
            std::snprintf(valueBufs_[i], sizeof(valueBufs_[i]), "%.6f", values[i]);
            barLines_[i].value = FitText(valueBufs_[i], 13, textMaxW,
                                         std::span<char>(valueBufs_[i], sizeof(valueBufs_[i])));
        }

        // Format and fit the progress text.
        char progressBuf[160];
        const std::size_t total = model_->ViewCount();
        const std::size_t applied = model_->RunningN();
        progressLines_.fill = total == 0 ? 0.0f
                                          : static_cast<float>(applied) / static_cast<float>(total);
        std::snprintf(progressBuf, sizeof(progressBuf), "views accumulated %zu / %zu", applied, total);
        progressLines_.text = FitText(progressBuf, 13, textMaxW,
                                      std::span<char>(progressBuf_, sizeof(progressBuf_)));

        // Format and fit the verdict text.
        char verdictBuf[512];
        if (model_->AccumulationComplete()) {
            std::snprintf(verdictBuf, sizeof(verdictBuf), "VERDICT: %s -- %s",
                          model_->FullReport().learnable ? "LEARNABLE" : "NOTHING TO LEARN",
                          model_->VerdictReason().c_str());
        } else {
            std::snprintf(verdictBuf, sizeof(verdictBuf),
                          "running: oracle gain vs SAH %.4f %%   vs best constant %.4f %%   "
                          "(provisional %s)",
                          model_->RunningOracleGainVsSahPct(),
                          model_->RunningOracleGainVsConstPct(),
                          model_->RunningLearnable() ? "LEARNABLE" : "NOTHING TO LEARN");
        }
        verdictLines_.text = FitText(verdictBuf, 14, textMaxW,
                                     std::span<char>(verdictBuf_, sizeof(verdictBuf_)));

        // Format and fit the CSV cross-check text.
        char csvBuf[512];
        std::snprintf(csvBuf, sizeof(csvBuf),
                      "reference %s   raw |diff| %.3e (CSV prints 6 decimals: bound 5e-7)   "
                      "equal at printed precision: %s",
                      model_->CanonicalReference().status.c_str(), model_->CanonicalMaxAbsDiff(),
                      model_->CanonicalRoundedExact() ? "YES" : "NO");
        csvLines_.text = FitText(csvBuf, 13, textMaxW,
                                 std::span<char>(csvBuf_, sizeof(csvBuf_)));

        // Format and fit the shell rows (optional).
        if (model_->ShellCount() > 0) {
            char shellTitleBuf[128];
            shellLines_.title =
                FitText("camera-distance shells (radius_sweep): oracle mean / verdict / max |diff|",
                        13, textMaxW, std::span<char>(shellTitleBuf, sizeof(shellTitleBuf)));
            const std::size_t count = std::min(model_->ShellCount(),
                                               static_cast<std::size_t>(6));
            for (std::size_t i = 0; i < count; ++i) {
                char lineBuf[256];
                std::snprintf(lineBuf, sizeof(lineBuf),
                              "  %-5s  oracle %.6f  %-16s  raw %.3e  printed %s",
                              model_->ShellName(i).c_str(), model_->ShellReport(i).oracle.mean,
                              model_->ShellLearnable(i) ? "LEARNABLE" : "NOTHING TO LEARN",
                              model_->ShellMaxAbsDiff(i),
                              model_->ShellRoundedExact(i) ? "exact" : "DIFFERS");
                shellRowViews_[i] = FitText(lineBuf, 13, textMaxW,
                                            std::span<char>(shellRowBufs_[i], sizeof(shellRowBufs_[i])));
            }
            shellRowsSpan_ = std::span<const std::string_view>(&shellRowViews_[0], count);
            shellLines_.rows = shellRowsSpan_;
        }

        // Call the overlay rects function ONCE per frame.
        overlayCount_ = HeadroomAuditOverlayRects(titleLines_, barLines_, progressLines_,
                                                   verdictLines_, csvLines_,
                                                   model_->ShellCount() > 0 ? &shellLines_ : nullptr,
                                                   layout_, overlays_);
    }

    [[nodiscard]] const Rect& Overlay(std::string_view name) const {
        for (std::size_t i = 0; i < overlayCount_; ++i) {
            if (overlays_[i].name == name) return overlays_[i].rect;
        }
        static const Rect kNone{};
        return kNone;
    }

    HeadroomAuditModel* model_ = nullptr;
    HudLayout layout_{};
    int width_ = 1280;
    int height_ = 720;

    // Fixed overlay storage: zero per-frame heap allocation.
    std::array<NamedRect, kExampleOverlayCapacity> overlays_{};
    std::size_t overlayCount_ = 0;

    // Pre-fitted text lines for the overlay rects function.
    HeadroomAuditTitleLine titleLines_{};
    HeadroomAuditBarLine barLines_[4]{};
    HeadroomAuditProgressLine progressLines_{};
    HeadroomAuditVerdictLine verdictLines_{};
    HeadroomAuditCsvLine csvLines_{};
    HeadroomAuditShellLines shellLines_{};

    // Fixed buffers for the fitted strings.
    char titleBuf_[200]{};
    char labelBufs_[4][128]{};
    char valueBufs_[4][64]{};
    char progressBuf_[160]{};
    char verdictBuf_[512]{};
    char csvBuf_[512]{};
    std::string_view shellRowViews_[6]{};
    char shellRowBufs_[6][256]{};
    std::span<const std::string_view> shellRowsSpan_{};

    // Stable name arrays for the Overlay() lookups.
    static constexpr std::string_view barNames_[4] = {
        "e08.bar-oracle", "e08.bar-best-constant", "e08.bar-spatial-median", "e08.bar-random"
    };
    static constexpr std::string_view barLabelNames_[4] = {
        "e08.bar-oracle.label", "e08.bar-best-constant.label",
        "e08.bar-spatial-median.label", "e08.bar-random.label"
    };
    static constexpr std::string_view barTrackNames_[4] = {
        "e08.bar-oracle.track", "e08.bar-best-constant.track",
        "e08.bar-spatial-median.track", "e08.bar-random.track"
    };
    static constexpr std::string_view barValueNames_[4] = {
        "e08.bar-oracle.value", "e08.bar-best-constant.value",
        "e08.bar-spatial-median.value", "e08.bar-random.value"
    };
    static constexpr std::string_view shellRowNames_[6] = {
        "e08.shells.r0", "e08.shells.r1", "e08.shells.r2",
        "e08.shells.r3", "e08.shells.r4", "e08.shells.r5"
    };
};

} // namespace

int main(int argc, char** argv) {
    HeadroomAuditModel model;
    HeadroomAuditView view(model);

    ExampleShellConfig config{};
    config.title = "NOSP E08 -- Headroom Audit (before training)";
    config.exampleId = "headroom_audit";

    return ExampleShell::Run(argc, argv, model, view, config, &model);
}
