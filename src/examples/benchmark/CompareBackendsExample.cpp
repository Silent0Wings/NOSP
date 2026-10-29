// CompareBackendsExample -- E12, `nosp_ex_compare_backends` (Benchmark,
// ORDER 1200). The Raylib view plus `main` for CompareBackendsModel; the work
// and every claim live in the model, which is window-free and headless-verified
// by `--verify` and by tests/render/examples/test_compare_backends_model.cpp.
//
// HONESTY STRUCTURE OF THIS VIEW
// ------------------------------
// `comparison-harness` owns the scenario catalogue. Its headless runner now
// exists (src/benchmark/ComparisonHarness.cpp, RunComparison), but this view does not drive it yet. This view therefore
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
#include <array>
#include <cstdio>
#include <span>
#include <string_view>
#include <vector>

namespace {

using nosp::render::example::ApplyOrbitCamera;
using nosp::render::example::BadgeWidth;
using nosp::render::example::BuildTriangleModel;
using nosp::render::example::compare_backends_overlay::kCells;
using nosp::render::example::compare_backends_overlay::kFoot;
using nosp::render::example::compare_backends_overlay::kHead;
using nosp::render::example::compare_backends_overlay::kParity;
using nosp::render::example::compare_backends_overlay::kSummary;
using nosp::render::example::compare_backends_overlay::kUnavailable;
using nosp::render::example::compare_backends_overlay::kUnavailableText;
using nosp::render::example::CompareBackendsLines;
using nosp::render::example::CompareBackendsModel;
using nosp::render::example::CompareBackendsOverlayRects;
using nosp::render::example::CompareBackendsRow;
using nosp::render::example::CompareBackendsTable;
using nosp::render::example::ComputeCompareBackendsTable;
using nosp::render::example::ComputeHudLayout;
using nosp::render::example::DrawChildBoxes;
using nosp::render::example::DrawFrustumWireframe;
using nosp::render::example::ExampleShell;
using nosp::render::example::ExampleShellConfig;
using nosp::render::example::FitOrbitToBox;
using nosp::render::example::FitText;
using nosp::render::example::HandleMouseOrbit;
using nosp::render::example::HudLayout;
using nosp::render::example::Inset;
using nosp::render::example::InvariantRegistry;
using nosp::render::example::IStepModel;
using nosp::render::example::IStepView;
using nosp::render::example::kCompareBackendsBarNames;
using nosp::render::example::kCompareBackendsCellNames;
using nosp::render::example::kCompareBackendsColumnCount;
using nosp::render::example::kCompareBackendsFontSize;
using nosp::render::example::kCompareBackendsHeaderNames;
using nosp::render::example::kCompareBackendsHeaders;
using nosp::render::example::kCompareBackendsRowHeight;
using nosp::render::example::kCompareBackendsRowCount;
using nosp::render::example::kCompareBackendsSummaryFontSize;
using nosp::render::example::kCompareBackendsTextColumnCount;
using nosp::render::example::NamedRect;
using nosp::render::example::kCompareBackendsOverlayCapacity;
using nosp::render::example::NarrationSink;
using nosp::render::example::OrbitCameraState;
using nosp::render::example::Rect;
using nosp::render::example::StepPlayer;
using nosp::render::example::ToBox3;

/// At most this many instance boxes are submitted per frame; fixed stride, so
/// the picture is deterministic and the per-frame path allocates nothing.
constexpr std::size_t kMaxDrawnBoxes = 300;

// The table layout has one row per backend the model reports (plan Stage 1).
static_assert(CompareBackendsModel::kBackendCount <= kCompareBackendsRowCount,
              "E12 table layout must have a row for every backend");

// The overlay/layout geometry is nosp's Rect; Raylib draws take Rectangle.
[[nodiscard]] Rectangle ToRaylibRect(const nosp::render::example::Rect& r) {
    return Rectangle{ r.x, r.y, r.w, r.h };
}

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
        // The headless half of the SAME declaration the frame draws from. The
        // local storage is fixed-size stack memory, and this formats, fits and
        // forwards exactly what `RefreshOverlays` forwards for the same layout
        // and model state, so the rects the collision test checks are the drawn
        // ones -- text extents included, which this path used to leave out.
        FormattedTable table;
        OverlayText text;
        CompareBackendsTable columns;
        return DeclareOverlays(layout, table, text, columns, out);
    }

    void Draw(const IStepModel&, const StepPlayer&, const NarrationSink&,
              const InvariantRegistry&) override {
        if (!IsWindowReady()) return;

        // Declare this frame's overlay geometry FIRST: the two helpers below
        // paint only the rectangles this declares, looked up by name, so the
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

        // HUD overlays are laid out in logical pixels; scale them to the window.
        const nosp::render::example::HudScaleScope hudScale(layout_.scale);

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

    // The table's formatted text in fixed stack buffers (zero heap), shared by
    // Draw and OverlayRects: one formatter, so the rects OverlayRects declares
    // and the pixels Draw paints describe the same strings and the same
    // geometry (plan Stage 2). The string_views in `rows` point into `cell`
    // and stay valid for the duration of the call that consumes them.
    struct FormattedTable {
        char cell[kCompareBackendsRowCount][kCompareBackendsTextColumnCount][32]{};
        char summary[220]{};
        char parity[220]{};
        std::array<CompareBackendsRow, kCompareBackendsRowCount> rows{};
        /// Rows actually filled (== the model's backend count).
        std::size_t rowCount = 0;
        bool allExact = true;
    };

    void FormatTable(FormattedTable& table) const {
        constexpr std::size_t kCount = CompareBackendsModel::kBackendCount;
        table.rowCount = kCount;
        std::size_t maxMemory = 1;
        double maxMicros = 1.0;
        for (std::size_t b = 0; b < kCount; ++b) {
            maxMemory = std::max(maxMemory, model_->MemoryUsage(b));
            maxMicros = std::max(maxMicros, model_->MeanQueryMicros(b));
        }

        for (std::size_t b = 0; b < kCount; ++b) {
            std::snprintf(table.cell[b][0], sizeof(table.cell[b][0]), "%s",
                          CompareBackendsModel::ShortBackendName(b));
            std::snprintf(table.cell[b][1], sizeof(table.cell[b][1]), "%zu",
                          model_->BackendVisible(b).size());
            std::snprintf(table.cell[b][2], sizeof(table.cell[b][2]), "%zu",
                          model_->ViewMismatches(b));
            // Deterministic memory fill; LIVE latency fill (wall-clock, never
            // narrated, never written to the snapshot JSON).
            table.rows[b] = CompareBackendsRow{
                std::string_view{ table.cell[b][0] },
                std::string_view{ table.cell[b][1] },
                std::string_view{ table.cell[b][2] },
                static_cast<float>(model_->MemoryUsage(b)) / static_cast<float>(maxMemory),
                static_cast<float>(model_->MeanQueryMicros(b) / maxMicros),
            };
        }

        std::snprintf(table.summary, sizeof(table.summary),
                      "view %zu/%zu   instances %zu   oracle visible %zu   frustum fed %zu times",
                      model_->ViewIndex(), model_->ViewCount() - 1, model_->InstanceCount(),
                      model_->OracleVisible().size(), model_->FrustumUseCount(model_->ViewIndex()));
        table.allExact = true;
        for (std::size_t b = 1; b < kCount; ++b) {
            table.allExact = table.allExact && (model_->TotalMismatches(b) == 0);
        }
        std::snprintf(table.parity, sizeof(table.parity),
                      "oracle parity over every view so far: %s", table.allExact ? "EXACT" : "BROKEN");
    }

    /// The overlay text of one frame: fixed-size char buffers plus the views of
    /// the fitted strings that are BOTH declared and drawn. A plain stack object
    /// (no heap), so the headless `OverlayRects` path can hold one locally and
    /// the per-frame path one as a member.
    struct OverlayText {
        char headerFit[kCompareBackendsColumnCount][32]{};
        char cellFit[kCompareBackendsRowCount][kCompareBackendsTextColumnCount][32]{};
        char summaryFit[224]{};
        char parityFit[224]{};
        char badge[192]{};
        char badgeFit[192]{};
        /// The fitted cell strings, in the order the table draws them.
        std::string_view cell[kCompareBackendsRowCount][kCompareBackendsTextColumnCount]{};
        CompareBackendsLines lines{};
        bool badgeShown = false;
    };

    /// Format the table, derive the column layout, and fit every string to the
    /// width of the box it will be declared in.
    ///
    /// `columns` is the SAME pure layout the declaration computes
    /// (`ComputeCompareBackendsTable`, from the same slot and the same rows), so
    /// the widths used here are the widths the declared rects have. Fitting has
    /// to happen BEFORE the declaration measures the text, which is why it lives
    /// here; no rectangle is computed here -- the painted ones come from
    /// `Overlay(name)`.
    ///
    /// The fitted cells are written back into `table.rows`, so the declaration
    /// measures the strings that are actually drawn. Every line gets its OWN
    /// buffer: a shared one would be overwritten by the next `FitText`.
    void FitOverlayText(const HudLayout& layout, FormattedTable& table, OverlayText& text,
                        CompareBackendsTable& columns) const {
        FormatTable(table);

        const Rect slot = Inset(layout.sceneRect, 8.0f);
        columns = ComputeCompareBackendsTable(
            std::span<const CompareBackendsRow>{ table.rows.data(), table.rowCount }, slot);

        for (std::size_t c = 0; c < kCompareBackendsColumnCount; ++c) {
            text.lines.header[c] =
                FitText(kCompareBackendsHeaders[c], kCompareBackendsFontSize,
                        columns.columns[c].w,
                        std::span<char>(text.headerFit[c], sizeof(text.headerFit[c])));
        }

        for (std::size_t b = 0; b < table.rowCount; ++b) {
            for (std::size_t c = 0; c < kCompareBackendsTextColumnCount; ++c) {
                text.cell[b][c] =
                    FitText(table.cell[b][c], kCompareBackendsFontSize, columns.columns[c].w,
                            std::span<char>(text.cellFit[b][c], sizeof(text.cellFit[b][c])));
            }
            table.rows[b] = CompareBackendsRow{ text.cell[b][0], text.cell[b][1], text.cell[b][2],
                                                table.rows[b].memoryFill, table.rows[b].latencyFill };
        }

        // The two summary lines, fitted to the width of the box they are
        // declared in: the table band, which is the scene column inset by 8 px.
        text.lines.summary =
            FitText(table.summary, kCompareBackendsSummaryFontSize, slot.w,
                    std::span<char>(text.summaryFit, sizeof(text.summaryFit)));
        text.lines.parity =
            FitText(table.parity, kCompareBackendsSummaryFontSize, slot.w,
                    std::span<char>(text.parityFit, sizeof(text.parityFit)));

        // The badge exists only while the scenario catalogue is missing; when it
        // is there, the declaration skips it and the helper below draws nothing.
        const char* entry = model_->ScenarioEntry();
        text.badgeShown =
            entry != nullptr && entry[0] != '\0' && !model_->ScenarioCatalogueAvailable();
        std::snprintf(text.badge, sizeof(text.badge), "unavailable: %s (no scenario catalogue)",
                      text.badgeShown ? entry : "");
        const float badgeW = BadgeWidth(text.badge, 14, std::max(0.0f, layout.topBand.w - 8.0f));
        text.lines.badge = FitText(text.badge, 14, std::max(0.0f, badgeW - 16.0f),
                                   std::span<char>(text.badgeFit, sizeof(text.badgeFit)));
    }

    /// Fit and declare one frame's overlay geometry into `out`. Shared by the
    /// per-frame path and by the headless `OverlayRects` override, so both feed
    /// the one geometry function the header exposes.
    std::size_t DeclareOverlays(const HudLayout& layout, FormattedTable& table, OverlayText& text,
                                CompareBackendsTable& columns, std::span<NamedRect> out) const {
        FitOverlayText(layout, table, text, columns);
        return CompareBackendsOverlayRects(
            text.badgeShown, text.lines,
            std::span<const CompareBackendsRow>{ table.rows.data(), table.rowCount }, layout, out);
    }

    /// Declare this frame's overlay geometry ONCE into the fixed member array.
    /// This is the only place the view's overlay geometry is computed.
    void RefreshOverlays() {
        overlayCount_ = DeclareOverlays(layout_, formatted_, overlayText_, columns_, overlays_);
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

    /// Paint the table the frame declared. Every position -- each header column,
    /// each cell (the names left-aligned in their column, the numbers
    /// right-aligned to it, both decided by the DECLARATION) and each bar -- is
    /// looked up by name, and every string drawn is the fitted one the
    /// declaration measured: nothing here recomputes a column or a text extent.
    void DrawBackendTable() {
        for (std::size_t c = 0; c < kCompareBackendsColumnCount; ++c) {
            const Rect& head = Overlay(kCompareBackendsHeaderNames[c]);
            DrawText(overlayText_.lines.header[c].data(), static_cast<int>(head.x),
                     static_cast<int>(head.y), kCompareBackendsFontSize,
                     Color{ 190, 196, 210, 255 });
        }

        for (std::size_t b = 0; b < columns_.rowCount; ++b) {
            const bool parity = (b == 0) || (model_->ViewMismatches(b) == 0);
            const Color textColor = (b == 0) ? Color{ 200, 208, 224, 255 }
                                             : (parity ? Color{ 130, 240, 160, 255 }
                                                       : Color{ 255, 120, 120, 255 });
            for (std::size_t c = 0; c < kCompareBackendsTextColumnCount; ++c) {
                const Rect& cell = Overlay(kCompareBackendsCellNames[b][c]);
                DrawText(overlayText_.cell[b][c].data(), static_cast<int>(cell.x),
                         static_cast<int>(cell.y), kCompareBackendsFontSize, textColor);
            }

            // The bars are exactly the rects the SAME column layout declared for
            // the "memory" and "mean query" columns, which sit AFTER the numeric
            // columns -- so a bar can never paint over a digit.
            DrawRectangleRec(ToRaylibRect(Overlay(kCompareBackendsBarNames[b][0])),
                             Color{ 70, 110, 170, 220 });
            // LIVE latency bar: wall-clock, never narrated, never snapshotted.
            DrawRectangleRec(ToRaylibRect(Overlay(kCompareBackendsBarNames[b][1])),
                             Color{ 200, 160, 70, 220 });
        }

        const Rect& summary = Overlay(kSummary);
        DrawText(overlayText_.lines.summary.data(), static_cast<int>(summary.x),
                 static_cast<int>(summary.y), kCompareBackendsSummaryFontSize,
                 Color{ 226, 232, 244, 255 });
        const Rect& parityLine = Overlay(kParity);
        DrawText(overlayText_.lines.parity.data(), static_cast<int>(parityLine.x),
                 static_cast<int>(parityLine.y), kCompareBackendsSummaryFontSize,
                 formatted_.allExact ? Color{ 130, 240, 160, 255 } : Color{ 255, 120, 120, 255 });
    }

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

    CompareBackendsModel* model_ = nullptr;
    nosp::render::ModelHandle meshModel_{};
    OrbitCameraState orbit_{};
    Camera3D camera_{};
    HudLayout layout_{};
    /// The per-frame overlay state: the formatted table, the derived columns,
    /// the fitted strings and the declared rectangles. All fixed-size members --
    /// `Draw` allocates nothing (the scratch vectors above are reserved once).
    FormattedTable formatted_{};
    CompareBackendsTable columns_{};
    OverlayText overlayText_{};
    std::array<NamedRect, kCompareBackendsOverlayCapacity> overlays_{};
    std::size_t overlayCount_ = 0;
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
