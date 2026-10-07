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
#include "nosp/render/example/models/HeadroomAuditModel.hpp"

#include <algorithm>
#include <cmath>
#include <cstddef>
#include <cstdio>
#include <string>

using nosp::render::example::ExampleShell;
using nosp::render::example::ExampleShellConfig;
using nosp::render::example::HeadroomAuditModel;
using nosp::render::example::InvariantRegistry;
using nosp::render::example::IStepModel;
using nosp::render::example::IStepView;
using nosp::render::example::NarrationSink;
using nosp::render::example::StepPlayer;

namespace {

/// One labelled bar of C / C_SAH. The scale is chosen so 1.0 (SAH) sits in the
/// middle, with the 0.5 % the audit's verdict turns on clearly visible.
void DrawRatioBar(Rectangle area, const char* label, double value, double scaleMin,
                  double scaleMax, Color colour) {
    DrawText(label, static_cast<int>(area.x), static_cast<int>(area.y) - 14, 12,
             Color{ 205, 212, 226, 255 });

    const Rectangle track{ area.x, area.y, area.width, area.height };
    DrawRectangleRec(track, Color{ 18, 20, 26, 220 });
    DrawRectangleLinesEx(track, 1.0f, Color{ 70, 80, 100, 255 });

    const double span = scaleMax - scaleMin;
    if (span > 0.0 && std::isfinite(value)) {
        const double clamped = std::clamp(value, scaleMin, scaleMax);
        const float w = static_cast<float>((clamped - scaleMin) / span) * area.width;
        DrawRectangleRec(Rectangle{ area.x, area.y, w, area.height }, colour);
    }

    // The SAH reference at 1.0.
    if (scaleMin < 1.0 && scaleMax > 1.0) {
        const float x = area.x +
                        static_cast<float>((1.0 - scaleMin) / span) * area.width;
        DrawLine(static_cast<int>(x), static_cast<int>(area.y), static_cast<int>(x),
                 static_cast<int>(area.y + area.height), Color{ 255, 226, 120, 255 });
    }

    char valueText[64];
    std::snprintf(valueText, sizeof(valueText), "%.6f", value);
    DrawText(valueText, static_cast<int>(area.x + area.width + 8.0f),
             static_cast<int>(area.y + 2.0f), 13, Color{ 226, 232, 244, 255 });
}

class HeadroomAuditView final : public IStepView {
public:
    explicit HeadroomAuditView(HeadroomAuditModel& model) : model_(&model) {}

    void OnResize(int width, int height) override {
        width_ = (width > 0) ? width : 1;
        height_ = (height > 0) ? height : 1;
    }

    void Draw(const IStepModel&, const StepPlayer&, const NarrationSink&,
              const InvariantRegistry&) override {
        if (!IsWindowReady()) return;

        const float left = 24.0f;
        float y = 120.0f;
        const float barWidth = static_cast<float>(width_) - 400.0f;
        const float barHeight = 22.0f;
        const float rowPitch = 62.0f;

        DrawText("headroom audit: C / C_SAH per row (1.000000 = SAH, lower is better)",
                 static_cast<int>(left), static_cast<int>(y) - 30, 15,
                 Color{ 150, 200, 255, 255 });

        // A window around 1.0 wide enough to show the audit's verdict margins.
        const double worstRow = std::max({ 1.0, model_->RunningOracleMean(),
                                           model_->RunningBestConstantMean(),
                                           model_->RunningSpatialMedianMean(),
                                           model_->RunningRandomMean() });
        const double scaleMin = std::min(0.98, model_->RunningOracleMean() - 0.005);
        const double scaleMax = std::max(1.05, worstRow + 0.005);

        DrawRatioBar(Rectangle{ left, y, barWidth, barHeight }, "oracle (per-view best cell)",
                     model_->RunningOracleMean(), scaleMin, scaleMax, Color{ 110, 220, 160, 235 });
        y += rowPitch;
        DrawRatioBar(Rectangle{ left, y, barWidth, barHeight }, "best constant cell",
                     model_->RunningBestConstantMean(), scaleMin, scaleMax,
                     Color{ 120, 190, 255, 235 });
        y += rowPitch;
        DrawRatioBar(Rectangle{ left, y, barWidth, barHeight },
                     "spatial median (largest-extent axis, t = 0.50)",
                     model_->RunningSpatialMedianMean(), scaleMin, scaleMax,
                     Color{ 200, 170, 250, 235 });
        y += rowPitch;
        DrawRatioBar(Rectangle{ left, y, barWidth, barHeight },
                     "random finite cell (production report value)", model_->RunningRandomMean(),
                     scaleMin, scaleMax, Color{ 250, 180, 130, 235 });
        y += rowPitch;

        const std::size_t total = model_->ViewCount();
        const std::size_t applied = model_->RunningN();
        const float progress =
            total == 0 ? 0.0f
                       : static_cast<float>(applied) / static_cast<float>(total);
        DrawRectangleRec(Rectangle{ left, y, barWidth, 14.0f }, Color{ 18, 20, 26, 220 });
        DrawRectangleRec(Rectangle{ left, y, barWidth * progress, 14.0f },
                         Color{ 90, 200, 220, 220 });
        char progressText[160];
        std::snprintf(progressText, sizeof(progressText), "views accumulated %zu / %zu",
                      applied, total);
        DrawText(progressText, static_cast<int>(left), static_cast<int>(y) + 18, 13,
                 Color{ 205, 212, 226, 255 });
        y += 52.0f;

        // The verdict line.
        char verdict[512];
        if (model_->AccumulationComplete()) {
            std::snprintf(verdict, sizeof(verdict), "VERDICT: %s -- %s",
                          model_->FullReport().learnable ? "LEARNABLE" : "NOTHING TO LEARN",
                          model_->VerdictReason().c_str());
            DrawText(verdict, static_cast<int>(left), static_cast<int>(y), 14,
                     Color{ 255, 226, 120, 255 });
        } else {
            std::snprintf(verdict, sizeof(verdict),
                          "running: oracle gain vs SAH %.4f %%   vs best constant %.4f %%   "
                          "(provisional %s)",
                          model_->RunningOracleGainVsSahPct(),
                          model_->RunningOracleGainVsConstPct(),
                          model_->RunningLearnable() ? "LEARNABLE" : "NOTHING TO LEARN");
            DrawText(verdict, static_cast<int>(left), static_cast<int>(y), 14,
                     Color{ 200, 214, 240, 255 });
        }
        y += 26.0f;

        // The ground-truth cross-check. The reference CSV is printed with %.6f,
        // so the raw agreement bound is the CSV's own 5e-7 printing quantum; the
        // values must be EQUAL at that printed precision.
        char csv[512];
        std::snprintf(csv, sizeof(csv),
                      "reference %s   raw |diff| %.3e (CSV prints 6 decimals: bound 5e-7)   "
                      "equal at printed precision: %s",
                      model_->CanonicalReference().status.c_str(), model_->CanonicalMaxAbsDiff(),
                      model_->CanonicalRoundedExact() ? "YES" : "NO");
        DrawText(csv, static_cast<int>(left), static_cast<int>(y), 13,
                 model_->CanonicalRoundedExact() ? Color{ 120, 220, 160, 255 }
                                                 : Color{ 255, 120, 120, 255 });
        y += 22.0f;

        // Level 1: the real camera-distance shells.
        if (model_->ShellCount() > 0) {
            DrawText("camera-distance shells (radius_sweep): oracle mean / verdict / max |diff|",
                     static_cast<int>(left), static_cast<int>(y), 13,
                     Color{ 150, 200, 255, 255 });
            y += 20.0f;
            for (std::size_t i = 0; i < model_->ShellCount(); ++i) {
                char line[256];
                std::snprintf(line, sizeof(line), "  %-5s  oracle %.6f  %-16s  raw %.3e  printed %s",
                              model_->ShellName(i).c_str(), model_->ShellReport(i).oracle.mean,
                              model_->ShellLearnable(i) ? "LEARNABLE" : "NOTHING TO LEARN",
                              model_->ShellMaxAbsDiff(i),
                              model_->ShellRoundedExact(i) ? "exact" : "DIFFERS");
                DrawText(line, static_cast<int>(left), static_cast<int>(y), 13,
                         Color{ 205, 212, 226, 255 });
                y += 18.0f;
            }
        }
    }

private:
    HeadroomAuditModel* model_ = nullptr;
    int width_ = 1280;
    int height_ = 720;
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
