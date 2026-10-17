// E06 -- nosp_ex_collection_loop: the full per-pose collection loop.
//
// The view half. It shows the record's fields filling in one at a time, appended
// to the output with a running CRC, and in replay mode shows a parity badge per
// pose (live record vs the record the real collector wrote). Every number comes
// from the model.

#include "nosp/render/example/ExampleShell.hpp"
#include "nosp/render/example/OverlayLayout.hpp"
#include "nosp/render/example/SceneDraw.hpp"
#include "nosp/render/example/models/CollectionLoopModel.hpp"

#include <algorithm>
#include <array>
#include <cmath>
#include <cstddef>
#include <cstdio>
#include <span>
#include <string_view>

using nosp::render::example::BuildTriangleModel;
using nosp::render::example::ClampInto;
using nosp::render::example::CollectionLoopModel;
using nosp::render::example::CollectionLoopOverlayRects;
using nosp::render::example::CollectionLoopParityLines;
using nosp::render::example::CollectionLoopRecordLines;
using nosp::render::example::ComputeHudLayout;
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
using nosp::render::example::kCollectionLoopMaxParityCells;
using nosp::render::example::kCollectionLoopMaxRecordRows;
using nosp::render::example::NamedRect;
using nosp::render::example::kExampleOverlayCapacity;
using nosp::render::example::NarrationSink;
using nosp::render::example::OrbitCameraState;
using nosp::render::example::Rect;
using nosp::render::example::StepPlayer;

/// The rect names `OverlayLayout.hpp` declares for this view (a typo in a name
/// lookup becomes a compile error rather than an un-drawn overlay).
namespace collection_loop_overlay = nosp::render::example::collection_loop_overlay;

namespace {

// --- overlay geometry the view must know to FIT its text --------------------
// The rest lives in `CollectionLoopOverlayRects` (the single source of truth).
// These mirror the literals that function declares: a line has to be fitted to
// its box BEFORE the box can be declared, because TextExtent measures the string
// it is handed.

/// The record panel's declared width (`e06.record`).
constexpr float kRecordPanelWidth = 520.0f;
/// Breathing room a panel leaves on each side of its text.
constexpr float kPanelTextInset = 10.0f;
/// Room for one formatted record row before it is fitted.
constexpr std::size_t kRecordRowChars = 160;
/// The parity badge cell and the offset of its index inside it. These are the
/// numbers `CollectionLoopOverlayRects` places the declared digit rect with
/// (+5, +2), so the cell the view fills is recovered from the declared rect
/// instead of being computed a second time.
constexpr float kBadgeCellSize = 18.0f;
constexpr float kBadgeDigitDx = 5.0f;
constexpr float kBadgeDigitDy = 2.0f;
/// The 2 px ring drawn around the current pose's badge.
constexpr float kBadgeOutline = 2.0f;
/// The label column the badge cells start after (+60 in the declared strip).
constexpr float kParityLabelWidth = 60.0f;
/// The parity strip's label text (`e06.parity.label` is the rect name). It is a
/// constant because it must be fitted before its rect is declared.
constexpr std::string_view kParityLabelText = "parity";
/// Room for a one-line label or a small decimal index before it is fitted.
constexpr std::size_t kShortChars = 16;

/// The fixed per-frame storage of the E06 overlay text: one raw + one fitted
/// buffer per record row, the fitted views, each row's colour, and the parity
/// digits. Fixed-size and member-owned, so the per-frame path never allocates.
struct CollectionLoopOverlayStorage {
    std::array<std::array<char, kRecordRowChars>, kCollectionLoopMaxRecordRows> recordRaw{};
    std::array<std::array<char, kRecordRowChars>, kCollectionLoopMaxRecordRows> recordFitted{};
    std::array<std::string_view, kCollectionLoopMaxRecordRows> recordRows{};
    std::array<Color, kCollectionLoopMaxRecordRows> recordColors{};
    std::array<std::array<char, kShortChars>, kCollectionLoopMaxParityCells> digitRaw{};
    std::array<std::array<char, kShortChars>, kCollectionLoopMaxParityCells> digitFitted{};
    std::array<std::string_view, kCollectionLoopMaxParityCells> digits{};
};

/// The two line sets `CollectionLoopOverlayRects` declares from. Deliberately
/// small: the strings themselves stay in the view's fixed storage above, and
/// these spans point at it, so handing the sets around copies no buffers.
struct CollectionLoopLines {
    CollectionLoopRecordLines record{};
    CollectionLoopParityLines parity{};
};

/// The record panel: chrome from the declared `e06.record` rect, then one row per
/// declared row rect. `rows`, `rowRects` and `colors` all come from the view's
/// single overlay declaration, so the panel cannot draw a row the collision test
/// did not see.
void DrawRecordPanel(Rectangle panel, std::span<const std::string_view> rows,
                     std::span<const Rect> rowRects, std::span<const Color> colors) {
    DrawRectangleRec(panel, Color{ 14, 16, 22, 228 });
    DrawRectangleLinesEx(panel, 1.0f, Color{ 80, 92, 112, 255 });

    const std::size_t n = std::min({ rows.size(), rowRects.size(), colors.size() });
    for (std::size_t i = 0; i < n; ++i) {
        DrawText(rows[i].data(), static_cast<int>(rowRects[i].x),
                 static_cast<int>(rowRects[i].y), 14, colors[i]);
    }
}

/// One row of per-pose parity badges (the replay-mode badge strip). Each 18x18
/// cell is derived from the DECLARED digit rect by inverting the digit's +5/+2
/// offset, so the square that is filled and the digit that is measured are one
/// geometry rather than two copies that can drift.
void DrawParityBadges(const CollectionLoopModel& model, const Rect& labelRect,
                      std::string_view label, std::span<const std::string_view> digits,
                      std::span<const Rect> digitRects) {
    DrawText(label.data(), static_cast<int>(labelRect.x), static_cast<int>(labelRect.y), 13,
             Color{ 150, 200, 255, 255 });

    const std::size_t n = std::min(digits.size(), digitRects.size());
    for (std::size_t p = 0; p < n; ++p) {
        const Rect& text = digitRects[p];
        const Rectangle cell{ text.x - kBadgeDigitDx, text.y - kBadgeDigitDy, kBadgeCellSize,
                              kBadgeCellSize };
        Color fill = Color{ 40, 44, 54, 255 };
        if (model.PoseWritten(p)) { // written at THIS step, not merely cached
            fill = model.PoseByteIdentical(p) ? Color{ 60, 170, 100, 255 }
                                              : Color{ 190, 60, 60, 255 };
        }
        if (p == model.PoseIndex()) {
            DrawRectangleLinesEx(Rectangle{ cell.x - kBadgeOutline, cell.y - kBadgeOutline,
                                            cell.width + 2.0f * kBadgeOutline,
                                            cell.height + 2.0f * kBadgeOutline },
                                 2.0f, Color{ 255, 226, 120, 255 });
        }
        DrawRectangleRec(cell, fill);
        DrawText(digits[p].data(), static_cast<int>(text.x), static_cast<int>(text.y), 13,
                 Color{ 235, 240, 250, 255 });
    }
}

} // namespace

class CollectionLoopView final : public IStepView {
public:
    explicit CollectionLoopView(CollectionLoopModel& model) : model_(&model) {
        orbit_.yawRad = 0.9f;
        orbit_.pitchRad = 0.4f;
        orbit_.fovyDeg = 45.0f;
    }

    void OnResize(int width, int height) override {
        width_ = (width > 0) ? width : 1;
        height_ = (height > 0) ? height : 1;
        layout_ = ComputeHudLayout(static_cast<float>(width_), static_cast<float>(height_), false);
    }

    void OnLayout(const HudLayout& layout) override { layout_ = layout; }

    std::size_t OverlayRects(const IStepModel&, const HudLayout& layout,
                             std::span<NamedRect> out) const override {
        // The headless twin of the frame: the same declaration function with the
        // same fitted rows and digits, so the rectangles the collision test checks
        // are the rectangles Draw draws. Nothing here recomputes geometry.
        const CollectionLoopLines lines = FitOverlayLines(overlayStorage_);
        return CollectionLoopOverlayRects(lines.record, lines.parity, layout, out);
    }

    void Draw(const IStepModel&, const StepPlayer&, const NarrationSink&,
              const InvariantRegistry&) override {
        if (!IsWindowReady()) return;

        // Declare this frame's overlay rectangles ONCE, before anything is drawn.
        RefreshOverlays();

        if (!meshModel_.Valid()) {
            meshModel_ = BuildTriangleModel(model_->Triangles(), Color{ 150, 172, 205, 140 });
            FitOrbitToBox(orbit_, model_->SplitBox(), 1.8f);
            nosp::render::example::ApplyOrbitCamera(orbit_, camera_);
        }
        if (HandleMouseOrbit(orbit_)) {
            nosp::render::example::ApplyOrbitCamera(orbit_, camera_);
        }

        BeginMode3D(camera_);
        DrawGrid(12, 0.25f);
        if (meshModel_.Valid()) {
            DrawModel(meshModel_.Get(), Vector3{ 0.0f, 0.0f, 0.0f }, 1.0f, WHITE);
        }

        // The orbit: every camera pose as a marker, the current one highlighted.
        const float marker = 0.006f + 0.004f * nosp::render::example::BoxRadius(model_->SplitBox());
        for (std::size_t p = 0; p < model_->PoseCount(); ++p) {
            const nosp::camera::OrbitPose& pose = model_->Pose(p);
            const Color color = (p == model_->PoseIndex()) ? Color{ 255, 226, 120, 255 }
                                                          : Color{ 120, 200, 255, 160 };
            DrawSphere(pose.position, marker, color);
        }

        // The current pose's rays, drawn sparsely so the fan stays readable:
        // every 8th row AND every 8th column of the row-major grid (an 8x8
        // sample spread over the whole image). A flat stride of 64 would pick
        // column 0 of every row -- the image's left edge, one plane
        // (e06-ray-fan-single-column).
        const Ray* rays = model_->CurrentRays().data();
        const std::size_t rayCount = model_->CurrentRays().size();
        const std::size_t grid = CollectionLoopModel::kRayGrid;
        const std::size_t step = 8;
        const float rayLength = 3.0f * nosp::render::example::BoxRadius(model_->SplitBox());
        const Color rayColor{ 90, 200, 220, 70 };
        for (std::size_t r = 0; r < rayCount; ++r) {
            const std::size_t row = r / grid;
            const std::size_t col = r % grid;
            if (row % step != step / 2 || col % step != step / 2) continue;
            const Ray& ray = rays[r];
            DrawLine3D(ray.position,
                       Vector3{ ray.position.x + ray.direction.x * rayLength,
                                ray.position.y + ray.direction.y * rayLength,
                                ray.position.z + ray.direction.z * rayLength },
                       rayColor);
        }
        EndMode3D();

        // HUD overlays are laid out in logical pixels; scale them to the window.
        const nosp::render::example::HudScaleScope hudScale(layout_.scale);

        // The record panel and the parity strip: the chrome comes from the
        // declared boxes and every line from the rect declared for it, so the
        // headless collision test and this frame describe one geometry.
        const Rect record = Overlay(collection_loop_overlay::kRecord);
        std::array<Rect, kCollectionLoopMaxRecordRows> recordRowRects{};
        for (std::size_t i = 0; i < overlayLines_.record.rows.size(); ++i) {
            recordRowRects[i] = Overlay(collection_loop_overlay::kRecordRowNames[i]);
        }
        DrawRecordPanel(Rectangle{ record.x, record.y, record.w, record.h },
                        overlayLines_.record.rows,
                        std::span<const Rect>(recordRowRects.data(),
                                              overlayLines_.record.rows.size()),
                        std::span<const Color>(overlayStorage_.recordColors.data(),
                                               overlayLines_.record.rows.size()));

        std::array<Rect, kCollectionLoopMaxParityCells> parityCellRects{};
        for (std::size_t p = 0; p < overlayLines_.parity.digits.size(); ++p) {
            parityCellRects[p] = Overlay(collection_loop_overlay::kParityCellNames[p]);
        }
        DrawParityBadges(*model_, Overlay(collection_loop_overlay::kParityLabel),
                         overlayLines_.parity.label, overlayLines_.parity.digits,
                         std::span<const Rect>(parityCellRects.data(),
                                               overlayLines_.parity.digits.size()));
    }

    void OnShutdown() override { meshModel_.Reset(); }

private:
    /// Format and fit every overlay line for this frame: the record rows (whose
    /// set is MODEL-DEPENDENT -- a live record appends two rows, the "fields not
    /// written yet" placeholder is one) and the parity digits. Each line is fitted
    /// to the width its own declared box allows, so a long dataset path
    /// ellipsises inside the panel instead of running out of it, and the fitted
    /// string is the one that is drawn.
    ///
    /// Const (writing only the caller's fixed storage, which the view holds in a
    /// `mutable` member) because `IStepView::OverlayRects` is const yet must
    /// declare the geometry the frame draws: both paths run this one function.
    /// No allocation: every buffer is fixed-size.
    [[nodiscard]] CollectionLoopLines FitOverlayLines(
        CollectionLoopOverlayStorage& storage) const {
        CollectionLoopLines lines{};

        // The record panel is kRecordPanelWidth wide, or the scene column when
        // that is narrower -- the same clamp ClampInto applies when the rect is
        // declared, mirrored here because the fit needs the width the rect will
        // end up with.
        const Rect scene = Inset(layout_.sceneRect, 8.0f);
        const float panelW = std::min(kRecordPanelWidth, std::max(0.0f, scene.w));
        const float rowMaxW = std::max(0.0f, panelW - 2.0f * kPanelTextInset);

        std::size_t row = 0;
        const auto add = [&](Color color, const char* format, auto... args) {
            if (row >= kCollectionLoopMaxRecordRows) return;
            std::snprintf(storage.recordRaw[row].data(), storage.recordRaw[row].size(), format,
                          args...);
            storage.recordRows[row] =
                FitText(std::string_view(storage.recordRaw[row].data()), 14, rowMaxW,
                        std::span<char>(storage.recordFitted[row].data(),
                                        storage.recordFitted[row].size()));
            storage.recordColors[row] = color;
            ++row;
        };

        add(Color{ 150, 200, 255, 255 }, "pose %zu/%zu   sub-step %zu/%zu",
            model_->PoseIndex() + 1, model_->PoseCount(), model_->SubStepIndex() + 1,
            CollectionLoopModel::kSubStepsPerPose);
        add(Color{ 214, 220, 232, 255 }, "rays          %zu", model_->CurrentRayCount());
        add(Color{ 214, 220, 232, 255 }, "sah baseline  %.3f",
            static_cast<double>(model_->PoseSahCost(model_->PoseIndex())));
        add(Color{ 214, 220, 232, 255 }, "candidates    %zu / %zu valid",
            model_->PoseValidCandidates(model_->PoseIndex()), model_->PoseCandidateCount());

        if (const nosp::spatial::DatasetRecord* live = model_->LiveRecord(model_->PoseIndex())) {
            add(Color{ 214, 220, 232, 255 }, "record axis %u  t %.4f  best %.4f", live->bestAxis,
                static_cast<double>(live->bestT), static_cast<double>(live->bestCost));
            add(Color{ 214, 220, 232, 255 }, "record sah %.4f  headroom %.2f%%  nearTie %u",
                static_cast<double>(live->sahCost), static_cast<double>(live->headroomPct),
                static_cast<unsigned>(live->nearTie));
        } else {
            add(Color{ 150, 156, 170, 255 }, "record        (fields not written yet)");
        }

        add(model_->RecordsIdentical() == model_->RecordsCompared() ? Color{ 130, 235, 160, 255 }
                                                                   : Color{ 255, 120, 120, 255 },
            "live == collector: %zu/%zu byte-identical", model_->RecordsIdentical(),
            model_->RecordsCompared());
        add(model_->CrcComplete() && model_->CrcMatchesFile() ? Color{ 130, 235, 160, 255 }
                                                              : Color{ 214, 220, 232, 255 },
            "running CRC 0x%08X   file 0x%08X", model_->RunningCrc(), model_->FilePayloadCrc());
        add(Color{ 214, 220, 232, 255 }, "pose reconstruction error %.3g",
            static_cast<double>(model_->MaxReconstructionError()));
        add(Color{ 150, 156, 170, 255 }, "%s", model_->ReplayDatasetStatus().c_str());
        // Short: "written by BatchDataCollector::Collect -> <path>" ended in "..."
        // (the producer is named in the pipeline strip's function line).
        add(Color{ 150, 156, 170, 255 }, "file: %s", model_->OutputPath().c_str());

        // Only the rows that were actually produced are published, so the panel
        // declares -- and draws -- exactly those.
        lines.record.rows = std::span<const std::string_view>(storage.recordRows.data(), row);

        // The parity strip: the label owns the 60 px column the badge cells start
        // after, and each digit is fitted to the inside of its 18x18 cell (5 px of
        // it are the offset the declared digit rect uses).
        lines.parity.label =
            FitText(kParityLabelText, 13, kParityLabelWidth,
                    std::span<char>(parityLabelBuf_.data(), parityLabelBuf_.size()));
        const std::size_t poses = std::min(model_->PoseCount(), kCollectionLoopMaxParityCells);
        for (std::size_t p = 0; p < poses; ++p) {
            // 1-based like "pose k/8" in the panel (cell "3" used to mark pose 4).
            std::snprintf(storage.digitRaw[p].data(), storage.digitRaw[p].size(), "%zu", p + 1);
            storage.digits[p] = FitText(std::string_view(storage.digitRaw[p].data()), 13,
                                        kBadgeCellSize - kBadgeDigitDx,
                                        std::span<char>(storage.digitFitted[p].data(),
                                                        storage.digitFitted[p].size()));
        }
        lines.parity.digits = std::span<const std::string_view>(storage.digits.data(), poses);
        return lines;
    }

    /// Fit this frame's lines, then declare the overlay rectangles ONCE. `Draw`
    /// calls this before it draws anything, so every `Overlay(name)` lookup below
    /// returns the rectangle the collision test will see.
    void RefreshOverlays() {
        overlayLines_ = FitOverlayLines(overlayStorage_);
        overlayCount_ = CollectionLoopOverlayRects(overlayLines_.record, overlayLines_.parity,
                                                   layout_, overlays_);
    }

    /// The rectangle declared under `name` this frame; a name that was not
    /// declared returns a zero rect, which draws nothing visible.
    [[nodiscard]] const Rect& Overlay(std::string_view name) const {
        for (std::size_t i = 0; i < overlayCount_; ++i) {
            if (overlays_[i].name == name) return overlays_[i].rect;
        }
        static const Rect kNone{};
        return kNone;
    }

    CollectionLoopModel* model_ = nullptr;
    nosp::render::ModelHandle meshModel_{};
    OrbitCameraState orbit_{};
    Camera3D camera_{};
    HudLayout layout_{};
    int width_ = 1280;
    int height_ = 720;

    // --- overlay state: fixed buffers, declared once per frame ---------------
    /// This frame's overlay rectangles, filled by `RefreshOverlays`.
    std::array<NamedRect, kExampleOverlayCapacity> overlays_{};
    std::size_t overlayCount_ = 0;

    /// The published line sets and the fixed storage behind them. `mutable`
    /// because the const `OverlayRects` override has to fit the same lines to
    /// publish the same geometry; this is scratch, never observable state.
    CollectionLoopLines overlayLines_{};
    mutable CollectionLoopOverlayStorage overlayStorage_{};
    mutable std::array<char, kShortChars> parityLabelBuf_{};
};

int main(int argc, char** argv) {
    CollectionLoopModel model;
    CollectionLoopView view(model);

    ExampleShellConfig config{};
    config.title = "NOSP E06 -- Collection Loop (live vs BatchDataCollector)";
    config.exampleId = "collection_loop";

    return ExampleShell::Run(argc, argv, model, view, config, &model);
}
