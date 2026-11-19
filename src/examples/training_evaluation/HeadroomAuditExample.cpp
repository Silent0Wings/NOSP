// E08 -- nosp_ex_headroom_audit: the audit that runs BEFORE training.
//
// The view half of the example. Every number it draws comes from the model,
// which comes from `nosp::spatial::AuditHeadroom` -- the same function the
// `nosp_headroom_audit` CLI runs. The view computes nothing but percentages of
// the model's own ratios.
//
// The question (redesigned 2026-10-17 for readability): is there anything for a
// network to learn on this dataset? A network can at best pick, per view, the
// cheapest split cell ("oracle"). Training is worth it only if that beats the
// SAH tree AND one fixed split for every view ("best constant") by at least the
// threshold. The panel shows the four audit rows as bars of "% better than
// SAH", the two tests with their threshold, and the verdict -- naming the
// dataset, because the verdict is about THIS dataset, not the technique.
//
//   * level 1/2 "views": 100 views per step, the running rows growing to the
//     full audit (50 steps);
//   * level 2/2 "distance shells": the same audit on each real camera-distance
//     shell, with a strip of all 6 shells (green = worth training there).

#include "nosp/render/example/ExampleShell.hpp"
#include "nosp/render/example/OverlayLayout.hpp"
#include "nosp/render/example/models/HeadroomAuditModel.hpp"
#include "nosp/render/example/SceneDraw.hpp"

#include <algorithm>
#include <array>
#include <cmath>
#include <cstddef>
#include <cstdio>
#include <initializer_list>
#include <span>
#include <string>
#include <string_view>
#include <vector>

using nosp::render::example::ComputeHudLayout;
using nosp::render::example::ExampleShell;
using nosp::render::example::ExampleShellConfig;
using nosp::render::example::FitText;
using nosp::render::example::HeadroomAuditGeometry;
using nosp::render::example::HeadroomAuditLines;
using nosp::render::example::HeadroomAuditModel;
using nosp::render::example::HeadroomAuditOverlayRects;
using nosp::render::example::HeadroomAuditPanel;
using nosp::render::example::HudLayout;
using nosp::render::example::InvariantRegistry;
using nosp::render::example::IStepModel;
using nosp::render::example::IStepView;
using nosp::render::example::NamedRect;
using nosp::render::example::NarrationSink;
using nosp::render::example::Rect;
using nosp::render::example::StepPlayer;
using nosp::render::example::TextWidthUpperBound;
using nosp::render::example::kHeadroomAuditBarColumn;
using nosp::render::example::kHeadroomAuditColumns;
using nosp::render::example::kHeadroomAuditMaxShells;
using nosp::render::example::kHeadroomAuditRows;

namespace {

constexpr std::array<Color, kHeadroomAuditRows> kRowColors = {
    Color{ 110, 220, 160, 255 }, // oracle
    Color{ 120, 190, 255, 255 }, // best constant
    Color{ 200, 170, 250, 255 }, // spatial median
    Color{ 250, 180, 130, 255 }, // random
};
constexpr std::array<const char*, kHeadroomAuditRows> kRowNames = {
    "oracle", "best constant", "spatial median", "random"
};
constexpr std::array<const char*, kHeadroomAuditRows> kRowDescriptions = {
    "best split per view", "one fixed split for all views", "longest axis cut in half",
    "a random split per view"
};

const Color kGood{ 120, 220, 150, 255 };
const Color kBad{ 240, 130, 120, 255 };
const Color kText{ 214, 220, 232, 255 };
const Color kDim{ 150, 160, 178, 255 };

/// The first of `options` that fits `maxWidth` whole, else the last one fitted.
std::string_view FitFirst(std::initializer_list<std::string_view> options, int fontSize, float maxWidth,
                          std::span<char> out) {
    for (const std::string_view o : options) {
        if (TextWidthUpperBound(o, fontSize) <= maxWidth) return FitText(o, fontSize, maxWidth, out);
    }
    return FitText(*(options.end() - 1), fontSize, maxWidth, out);
}

/// "% better than the SAH tree" of a C / C_SAH ratio (positive = cheaper).
double BetterThanSahPct(double ratio) { return (1.0 - ratio) * 100.0; }

/// The four rows of the frame: the running rows on the views level, the
/// shell's own report on the shells level. `valid` is false while no view is in.
struct Rows {
    std::array<double, kHeadroomAuditRows> ratio{};
    bool valid = false;
    double gainVsSah = 0.0;
    double gainVsConst = 0.0;
    bool learnable = false;
};

Rows CurrentRows(const HeadroomAuditModel& m) {
    Rows r{};
    if (m.CurrentLevel() == HeadroomAuditModel::kLevelPerShell) {
        const auto& rep = m.ShellReport(m.CurrentShell());
        r.ratio = { rep.oracle.mean, rep.bestConstant.stats.mean, rep.spatialMedian.stats.mean, rep.random.mean };
        r.valid = rep.views > 0;
        r.gainVsSah = rep.oracleGainVsSahPct;
        r.gainVsConst = rep.oracleGainVsConstPct;
        r.learnable = rep.learnable;
        return r;
    }
    r.ratio = { m.RunningOracleMean(), m.RunningBestConstantMean(), m.RunningSpatialMedianMean(),
                m.RunningRandomMean() };
    r.valid = m.RunningN() > 0;
    r.gainVsSah = m.RunningOracleGainVsSahPct();
    r.gainVsConst = m.RunningOracleGainVsConstPct();
    r.learnable = m.RunningLearnable();
    return r;
}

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
        return HeadroomAuditOverlayRects(lines_, layout, out);
    }

    void Draw(const IStepModel&, const StepPlayer&, const NarrationSink&,
              const InvariantRegistry&) override {
        if (!IsWindowReady()) return;
        RefreshLines();

        // This view is all HUD, laid out in logical pixels; scale it to the window.
        const nosp::render::example::HudScaleScope hudScale(layout_.scale);
        const HeadroomAuditGeometry g = HeadroomAuditPanel(layout_);
        const Rows rows = CurrentRows(*model_);
        const double threshold = static_cast<double>(model_->Config().minHeadroomPct);

        DrawRectangleRec(Rectangle{ g.panel.x, g.panel.y, g.panel.w, g.panel.h }, Color{ 14, 16, 22, 235 });
        DrawRectangleLinesEx(Rectangle{ g.panel.x, g.panel.y, g.panel.w, g.panel.h }, 1.0f,
                             Color{ 80, 92, 112, 255 });
        DrawText(lines_.title.data(), static_cast<int>(g.textX), static_cast<int>(g.titleY), 15,
                 Color{ 150, 200, 255, 255 });
        DrawText(lines_.intro.data(), static_cast<int>(g.textX), static_cast<int>(g.introY), 12, kDim);
        DrawText(lines_.intro2.data(), static_cast<int>(g.textX), static_cast<int>(g.intro2Y), 12, kDim);

        // Header; the bar column's label is centred over the zero line.
        for (std::size_t c = 0; c < kHeadroomAuditColumns; ++c) {
            const std::string_view h = lines_.header[c];
            if (h.empty()) continue;
            float x = g.colX[c];
            if (c == kHeadroomAuditBarColumn) {
                x += std::max(0.0f, (g.colW[c] - static_cast<float>(MeasureText(h.data(), 12))) * 0.5f);
            }
            DrawText(h.data(), static_cast<int>(x), static_cast<int>(g.header.y + 3.0f), 12, kDim);
        }

        // The rows: the bar is "% better than SAH" from the middle zero line.
        const double range = BarRange(rows, threshold);
        const float barX = g.colX[kHeadroomAuditBarColumn];
        const float barW = g.colW[kHeadroomAuditBarColumn];
        const float zeroX = barX + barW * 0.5f;
        const float half = barW * 0.5f - 2.0f;
        const float thresholdX = zeroX + static_cast<float>(threshold / range) * half;
        for (std::size_t r = 0; r < kHeadroomAuditRows; ++r) {
            const Rect& row = g.rows[r];
            const Color c = kRowColors[r];
            DrawRectangleRec(Rectangle{ g.colX[0] + 2.0f, row.y + 6.0f, std::min(12.0f, g.colW[0]), 12.0f }, c);
            DrawText(lines_.names[r].data(), static_cast<int>(g.colX[1]), static_cast<int>(row.y + 2.0f), 13, kText);
            DrawText(lines_.descriptions[r].data(), static_cast<int>(g.colX[1]), static_cast<int>(row.y + 19.0f), 11,
                     kDim);
            DrawLine(static_cast<int>(zeroX), static_cast<int>(row.y + 2.0f), static_cast<int>(zeroX),
                     static_cast<int>(row.y + row.h - 2.0f), Color{ 120, 130, 150, 255 });
            if (r == 0) {
                // The bar the oracle must reach: a dashed mark at +threshold.
                for (float y = row.y + 2.0f; y < row.y + row.h - 2.0f; y += 6.0f) {
                    DrawLine(static_cast<int>(thresholdX), static_cast<int>(y), static_cast<int>(thresholdX),
                             static_cast<int>(std::min(y + 3.0f, row.y + row.h - 2.0f)), Color{ 255, 226, 120, 255 });
                }
            }
            if (rows.valid && std::isfinite(rows.ratio[r])) {
                const double pct = BetterThanSahPct(rows.ratio[r]);
                const float len = static_cast<float>(std::clamp(pct / range, -1.0, 1.0)) * half;
                const float x0 = (len >= 0.0f) ? zeroX : zeroX + len;
                DrawRectangleRec(Rectangle{ x0, row.y + 10.0f, std::fabs(len), 14.0f }, c);
                DrawText(lines_.values[r].data(), static_cast<int>(g.colX[3]), static_cast<int>(row.y + 10.0f), 13,
                         pct >= 0.0 ? kGood : kBad);
            } else {
                DrawText(lines_.values[r].data(), static_cast<int>(g.colX[3]), static_cast<int>(row.y + 10.0f), 13,
                         kDim);
            }
        }

        // Progress (views) or the shell strip (shells).
        DrawText(lines_.progress.data(), static_cast<int>(g.textX), static_cast<int>(g.progressY), 13, kText);
        if (lines_.shellCells == 0) {
            const Rect& b = g.progressBar;
            const float fill = model_->ViewCount() == 0
                                   ? 0.0f
                                   : static_cast<float>(model_->RunningN()) / static_cast<float>(model_->ViewCount());
            DrawRectangleRec(Rectangle{ b.x, b.y, b.w, b.h }, Color{ 30, 34, 44, 255 });
            DrawRectangleRec(Rectangle{ b.x, b.y, b.w * fill, b.h }, Color{ 90, 200, 220, 255 });
        } else {
            for (std::size_t i = 0; i < lines_.shellCells; ++i) {
                const Rect& cell = g.shells[i];
                const bool learnable = model_->ShellLearnable(i);
                DrawRectangleRec(Rectangle{ cell.x, cell.y, cell.w, cell.h },
                                 learnable ? Color{ 40, 110, 70, 255 } : Color{ 44, 48, 60, 255 });
                if (i == model_->CurrentShell()) {
                    DrawRectangleLinesEx(Rectangle{ cell.x, cell.y, cell.w, cell.h }, 2.0f,
                                         Color{ 255, 226, 120, 255 });
                }
                const std::string_view name = lines_.shellNames[i];
                const float tx =
                    cell.x + std::max(0.0f, (cell.w - static_cast<float>(MeasureText(name.data(), 12))) * 0.5f);
                DrawText(name.data(), static_cast<int>(tx), static_cast<int>(cell.y + 5.0f), 12, kText);
            }
        }

        // The two tests, the verdict and the proof.
        DrawText(lines_.testSah.data(), static_cast<int>(g.textX), static_cast<int>(g.testSahY), 13,
                 !rows.valid ? kDim : (rows.gainVsSah >= threshold ? kGood : kBad));
        DrawText(lines_.testConst.data(), static_cast<int>(g.textX), static_cast<int>(g.testConstY), 13,
                 !rows.valid ? kDim : (rows.gainVsConst >= threshold ? kGood : kBad));
        const bool settled = model_->CurrentLevel() == HeadroomAuditModel::kLevelPerShell ||
                           model_->AccumulationComplete();
        DrawText(lines_.verdict.data(), static_cast<int>(g.textX), static_cast<int>(g.verdictY), 14,
                 settled ? Color{ 255, 226, 120, 255 } : kText);
        DrawText(lines_.proof.data(), static_cast<int>(g.textX), static_cast<int>(g.proofY), 12,
                 ProofOk() ? kGood : kBad);
    }

private:
    /// The bar scale: the largest |% vs SAH| of the rows and the threshold,
    /// rounded up to 0.5 %.
    static double BarRange(const Rows& rows, double threshold) {
        double r = std::max(0.5, threshold);
        if (rows.valid) {
            for (const double ratio : rows.ratio) {
                if (std::isfinite(ratio)) r = std::max(r, std::fabs(BetterThanSahPct(ratio)));
            }
        }
        return std::ceil(r * 2.0) / 2.0;
    }

    [[nodiscard]] bool ProofOk() const {
        if (model_->CurrentLevel() == HeadroomAuditModel::kLevelPerShell) {
            return model_->ShellRoundedExact(model_->CurrentShell()) &&
                   model_->ShellCsvByteIdentical(model_->CurrentShell());
        }
        return model_->CanonicalRoundedExact() && model_->CanonicalCsvByteIdentical();
    }

    void RefreshLines() {
        const HeadroomAuditGeometry g = HeadroomAuditPanel(layout_);
        const Rows rows = CurrentRows(*model_);
        const bool shells = model_->CurrentLevel() == HeadroomAuditModel::kLevelPerShell;
        const double threshold = static_cast<double>(model_->Config().minHeadroomPct);
        const std::string dataset = model_->DatasetName();
        char raw[256];
        char shortRaw[256];

        if (shells) {
            const std::string& shell = model_->ShellName(model_->CurrentShell());
            std::snprintf(raw, sizeof(raw), "camera distance %s: anything to learn?", shell.c_str());
            std::snprintf(shortRaw, sizeof(shortRaw), "distance %s: anything to learn?", shell.c_str());
            lines_.title = FitFirst({ raw, shortRaw }, 15, g.textW, titleBuf_);
            std::snprintf(raw, sizeof(raw), "the same audit on %zu views taken at %s the usual camera distance",
                          model_->ShellReport(model_->CurrentShell()).views, shell.c_str());
            std::snprintf(shortRaw, sizeof(shortRaw), "same audit, %zu views at %s distance",
                          model_->ShellReport(model_->CurrentShell()).views, shell.c_str());
            lines_.intro = FitFirst({ raw, shortRaw }, 12, g.textW, introBuf_);
        } else {
            lines_.title = FitFirst({ "Before training: is there anything to learn?", "Anything to learn?" }, 15,
                                    g.textW, titleBuf_);
            // The long form is 72 chars (~720 px at font 12); the panel's text
            // column is at most 660 px, so the short form shows at every size.
            lines_.intro = FitFirst({ "best possible network = each view's cheapest of 153 axis planes (oracle)",
                                      "best network = cheapest axis plane (oracle)" },
                                    12, g.textW, introBuf_);
        }
        std::snprintf(raw, sizeof(raw), "worth training only if it beats SAH AND one fixed split by >= %.0f%%",
                      threshold);
        std::snprintf(shortRaw, sizeof(shortRaw), "needs >= %.0f%% over SAH and fixed split", threshold);
        lines_.intro2 = FitFirst({ raw, shortRaw }, 12, g.textW, intro2Buf_);

        static constexpr std::array<const char*, kHeadroomAuditColumns> kHeader = {
            "", "row", "worse | better than SAH", "vs SAH"
        };
        for (std::size_t c = 0; c < kHeadroomAuditColumns; ++c) {
            lines_.header[c] = (c == kHeadroomAuditBarColumn)
                                   ? FitFirst({ kHeader[c], "- | +" }, 12, g.colW[c], headerBufs_[c])
                                   : FitText(kHeader[c], 12, g.colW[c], headerBufs_[c]);
        }
        for (std::size_t r = 0; r < kHeadroomAuditRows; ++r) {
            lines_.names[r] = FitText(kRowNames[r], 13, g.colW[1], nameBufs_[r]);
            lines_.descriptions[r] = FitText(kRowDescriptions[r], 11, g.colW[1], descBufs_[r]);
            if (rows.valid && std::isfinite(rows.ratio[r])) {
                std::snprintf(raw, sizeof(raw), "%+.2f%%", BetterThanSahPct(rows.ratio[r]));
            } else {
                std::snprintf(raw, sizeof(raw), "--");
            }
            lines_.values[r] = FitText(raw, 13, g.colW[3], valueBufs_[r]);
        }

        if (shells) {
            lines_.shellCells = std::min(model_->ShellCount(), kHeadroomAuditMaxShells);
            lines_.progress = FitFirst({ "camera distance (green = worth training there):", "green = worth training" },
                                       13, g.textW, progressBuf_);
            for (std::size_t i = 0; i < lines_.shellCells; ++i) {
                lines_.shellNames[i] = FitText(model_->ShellName(i), 12, g.shells[i].w, shellBufs_[i]);
            }
        } else {
            lines_.shellCells = 0;
            std::snprintf(raw, sizeof(raw), "views audited: %zu / %zu", model_->RunningN(), model_->ViewCount());
            lines_.progress = FitText(raw, 13, g.textW, progressBuf_);
        }

        // The two tests that decide.
        if (rows.valid) {
            std::snprintf(raw, sizeof(raw), "oracle beats SAH by %.2f%%  (needs %.2f%%)  %s", rows.gainVsSah,
                          threshold, rows.gainVsSah >= threshold ? "YES" : "NO");
            std::snprintf(shortRaw, sizeof(shortRaw), "vs SAH %+.2f%% (need %.0f%%) %s", rows.gainVsSah, threshold,
                          rows.gainVsSah >= threshold ? "YES" : "NO");
        } else {
            std::snprintf(raw, sizeof(raw), "oracle vs SAH: no views yet");
            std::snprintf(shortRaw, sizeof(shortRaw), "vs SAH: no views yet");
        }
        lines_.testSah = FitFirst({ raw, shortRaw }, 13, g.textW, testSahBuf_);
        if (rows.valid) {
            std::snprintf(raw, sizeof(raw), "oracle beats one fixed split by %.2f%%  (needs %.2f%%)  %s",
                          rows.gainVsConst, threshold, rows.gainVsConst >= threshold ? "YES" : "NO");
            std::snprintf(shortRaw, sizeof(shortRaw), "vs fixed %+.2f%% (need %.0f%%) %s", rows.gainVsConst,
                          threshold, rows.gainVsConst >= threshold ? "YES" : "NO");
        } else {
            std::snprintf(raw, sizeof(raw), "oracle vs one fixed split: no views yet");
            std::snprintf(shortRaw, sizeof(shortRaw), "vs fixed: no views yet");
        }
        lines_.testConst = FitFirst({ raw, shortRaw }, 13, g.textW, testConstBuf_);

        // The verdict names what it is about.
        const char* word = rows.learnable ? "LEARNABLE" : "NOTHING TO LEARN";
        if (shells) {
            std::snprintf(raw, sizeof(raw), "at %s distance: %s", model_->ShellName(model_->CurrentShell()).c_str(),
                          word);
            lines_.verdict = FitText(raw, 14, g.textW, verdictBuf_);
        } else if (model_->AccumulationComplete()) {
            std::snprintf(raw, sizeof(raw), "on %s: %s", dataset.c_str(), word);
            std::snprintf(shortRaw, sizeof(shortRaw), "result: %s", word);
            lines_.verdict = FitFirst({ raw, shortRaw }, 14, g.textW, verdictBuf_);
        } else {
            std::snprintf(raw, sizeof(raw), "so far (%zu views): %s", model_->RunningN(), word);
            std::snprintf(shortRaw, sizeof(shortRaw), "so far: %s", word);
            lines_.verdict = FitFirst({ raw, shortRaw }, 14, g.textW, verdictBuf_);
        }

        const bool ok = ProofOk();
        lines_.proof = FitFirst({ ok ? "same numbers as the nosp_headroom_audit tool's CSV: yes (byte-identical)"
                                     : "differs from the nosp_headroom_audit tool's CSV",
                                  ok ? "matches the audit tool's CSV" : "differs from the tool's CSV" },
                                12, g.textW, proofBuf_);
    }

    HeadroomAuditModel* model_ = nullptr;
    HudLayout layout_{};
    int width_ = 1280;
    int height_ = 720;

    HeadroomAuditLines lines_{};
    std::array<char, 160> titleBuf_{};
    std::array<char, 160> introBuf_{};
    std::array<char, 160> intro2Buf_{};
    std::array<std::array<char, 64>, kHeadroomAuditColumns> headerBufs_{};
    std::array<std::array<char, 64>, kHeadroomAuditRows> nameBufs_{};
    std::array<std::array<char, 64>, kHeadroomAuditRows> descBufs_{};
    std::array<std::array<char, 32>, kHeadroomAuditRows> valueBufs_{};
    std::array<char, 160> progressBuf_{};
    std::array<std::array<char, 32>, kHeadroomAuditMaxShells> shellBufs_{};
    std::array<char, 160> testSahBuf_{};
    std::array<char, 160> testConstBuf_{};
    std::array<char, 160> verdictBuf_{};
    std::array<char, 160> proofBuf_{};
};

} // namespace

int main(int argc, char** argv) {
    HeadroomAuditModel model;
    HeadroomAuditView view(model);

    // `--dataset PATH` / `--audit-csv PATH` belong to this example (the framework
    // CLI rejects unknown flags, so they are consumed here, as E09's --run-dir
    // is): audit THIS dataset against THIS nosp_headroom_audit CSV instead of the
    // checked-in bunny files. A missing / unreadable / corrupt file exits 2.
    std::vector<char*> forwarded;
    forwarded.reserve(static_cast<std::size_t>(argc));
    for (int i = 0; i < argc; ++i) {
        const std::string_view argument = argv[i];
        const bool isDataset = argument == "--dataset";
        const bool isCsv = argument == "--audit-csv";
        if (isDataset || isCsv) {
            if (i + 1 >= argc) {
                std::fprintf(stderr, "headroom_audit: %s needs a PATH\n", isDataset ? "--dataset" : "--audit-csv");
                return ExampleShell::kExitBadCli;
            }
            if (isDataset) model.SetDatasetOverride(argv[++i]);
            else model.SetAuditCsvOverride(argv[++i]);
            continue;
        }
        if (argument.rfind("--dataset=", 0) == 0) {
            model.SetDatasetOverride(std::string(argument.substr(std::string_view("--dataset=").size())));
            continue;
        }
        if (argument.rfind("--audit-csv=", 0) == 0) {
            model.SetAuditCsvOverride(std::string(argument.substr(std::string_view("--audit-csv=").size())));
            continue;
        }
        forwarded.push_back(argv[i]);
    }

    ExampleShellConfig config{};
    config.title = "NOSP E08 -- Headroom Audit (before training)";
    config.exampleId = "headroom_audit";

    return ExampleShell::Run(static_cast<int>(forwarded.size()), forwarded.data(), model, view,
                             config, &model);
}
