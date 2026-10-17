// E04 -- nosp_ex_candidate_sweep: candidate scoring for ONE pose.
//
// The view half of the example. It draws what the model computed -- it never
// computes a cost itself. Each step shows the candidate plane sliding through
// the bunny, triangles coloured by which side of the plane their centroid falls
// on, a red flash when the production degenerate-split guard rejected the
// candidate, the cost curve growing point by point against the SAH reference
// line, and the current best candidate marked.
//
// The 172 candidates are the split-family registry's DEFAULT families, axis
// (153) and view-depth (19); an invariant checks every plane bit-for-bit against
// `SplitFamilyRegistry::CreateDefault`. The registry's other families
// (camera_frame, free_oriented, pca) are shown in E07. (Until 2026-10-16 this
// example claimed the registry was "unavailable", long after it had landed.)

#include "nosp/render/example/ExampleShell.hpp"
#include "nosp/render/example/OverlayLayout.hpp"
#include "nosp/render/example/SceneDraw.hpp"
#include "nosp/render/example/models/CandidateSweepModel.hpp"

#include <algorithm>
#include <array>
#include <cmath>
#include <cstddef>
#include <cstdio>
#include <limits>
#include <span>
#include <string_view>
#include <vector>

using nosp::render::example::ApplyOrbitCamera;
using nosp::render::example::Box3;
using nosp::render::example::BuildSideColoredModel;
using nosp::render::example::BuildTriangleModel;
using nosp::render::example::CandidateSweepLines;
using nosp::render::example::CandidateSweepModel;
using nosp::render::example::CandidateSweepOverlayRects;
using nosp::render::example::ClampInto;
using nosp::render::example::kCandidateSweepResultW;
using nosp::render::example::ComputeHudLayout;
using nosp::render::example::DrawChildBoxes;
using nosp::render::example::DrawPlaneQuad;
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
using nosp::render::example::NamedRect;
using nosp::render::example::kExampleOverlayCapacity;
using nosp::render::example::NarrationSink;
using nosp::render::example::OrbitCameraState;
using nosp::render::example::Plane3;
using nosp::render::example::Rect;
using nosp::render::example::StepPlayer;
using nosp::render::example::ToBoundingBox;

/// The rect names `OverlayLayout.hpp` declares for this view. Aliased so the
/// draw path reads `candidate_sweep_overlay::kCostCurve` instead of a bare
/// string literal: a typo becomes a compile error, not an un-drawn overlay.
namespace candidate_sweep_overlay = nosp::render::example::candidate_sweep_overlay;

namespace {

// --- overlay geometry the view must know to FIT its lines --------------------
// The rest of the E04 geometry lives in `CandidateSweepOverlayRects` (the single
// source of truth); these three numbers are the only ones the draw path needs,
// because a line has to be fitted to its box BEFORE the box can be declared
// (TextExtent measures the fitted string).

/// The cost curve panel: 420 px wide and 150 px of plot body, which
/// `OverlayLayout.hpp` declares as the `e04.cost-curve` rect 420 x 166 -- the
/// extra 16 px are the label row on top of the plot.
constexpr float kCurveWidth = 420.0f;
constexpr float kCurveHeight = 150.0f;
constexpr float kCurveLabelRow = 16.0f;
/// Breathing room a panel leaves on each side of its text.
constexpr float kPanelTextInset = 8.0f;

// Pin the view's picture of the cost-curve panel against the literal the header
// declares, so growing one without the other is a compile error.
static_assert(kCurveHeight + kCurveLabelRow == 166.0f,
              "e04.cost-curve is declared 420x166 in OverlayLayout.hpp");
static_assert(kCurveLabelRow == nosp::render::example::kCandidateSweepLabelRow,
              "the section labels sit under the same label row");
// The cost curve's family sections (OverlayLayout.hpp) must be the model's layout.
static_assert(nosp::render::example::kCandidateSweepCandidates ==
              CandidateSweepModel::kCandidatesPerPose);
static_assert(nosp::render::example::kCandidateSweepSectionStart[1] ==
              CandidateSweepModel::kGridSteps + 1u);
static_assert(nosp::render::example::kCandidateSweepSectionStart[2] ==
              2u * (CandidateSweepModel::kGridSteps + 1u));
static_assert(nosp::render::example::kCandidateSweepSectionStart[3] ==
              CandidateSweepModel::kAxisCandidates);

// The banner literal is a constant rather than an inline literal because it must
// be FITTED before its rect is declared, and the drawn string has to be the
// fitted one.
constexpr std::string_view kGuardBanner =
    "guard rejected: +infinity (child below the 5% balance threshold)";

/// The vertical range of the cost curve: the smallest and largest finite cost
/// seen so far, widened to include the SAH reference so its line stays on
/// screen. The axis used to run from 0 to the maximum, which squeezed costs of
/// ~35.7k..39k into the top tenth of the plot and hid where the minimum was.
/// One function for the curve AND the label (the label's extent is part of the
/// overlay geometry, so it is known before the rect is declared); an
/// O(candidates) scan of a handful of floats, no allocation.
struct CostRange {
    float lo = 0.0f;
    float hi = 1.0f;
};

[[nodiscard]] CostRange CurveRange(const CandidateSweepModel& model) {
    const std::size_t applied = model.AppliedCandidates();
    CostRange r{ model.SahCost(), model.SahCost() };
    for (std::size_t c = 0; c < applied; ++c) {
        const float cost = model.CandidateCost(c);
        if (!std::isfinite(cost)) continue;
        r.lo = std::min(r.lo, cost);
        r.hi = std::max(r.hi, cost);
    }
    if (!std::isfinite(r.lo) || !std::isfinite(r.hi)) return CostRange{};
    if (r.hi - r.lo < 1e-3f * std::max(1.0f, std::fabs(r.hi))) {
        // A flat range (one point, or every cost equal): give it some height.
        const float pad = std::max(1.0f, 0.01f * std::fabs(r.hi));
        r.lo -= pad;
        r.hi += pad;
    }
    return r;
}

/// Draw the running cost curve against the SAH reference line. Pure drawing:
/// every number comes from the model, nothing is allocated, and the only text it
/// draws is the label the view already fitted and declared -- `labelRect` is the
/// declared `e04.cost-curve.label` rect and `area` is the declared panel less its
/// label row.
void DrawCostCurve(const CandidateSweepModel& model, Rectangle area, const Rect& labelRect,
                   std::string_view label) {
    DrawRectangleRec(area, Color{ 14, 16, 22, 220 });
    DrawRectangleLinesEx(area, 1.0f, Color{ 80, 92, 112, 255 });

    const std::size_t applied = model.AppliedCandidates();
    const std::size_t total = CandidateSweepModel::kCandidatesPerPose;
    if (applied == 0) return;

    const CostRange range = CurveRange(model);

    // The plot body leaves a 10 px strip at the bottom for the rejected marks,
    // so a rejected candidate is never confused with a low (good) cost.
    constexpr float kRejectStrip = 10.0f;
    const float x0 = area.x + 4.0f;
    const float y0 = area.y + 4.0f;
    const float w = area.width - 8.0f;
    const float h = std::max(1.0f, area.height - 8.0f - kRejectStrip);
    const float floorY = y0 + h + kRejectStrip * 0.5f;

    const auto xFor = [&](std::size_t index) {
        return x0 + static_cast<float>(index) / static_cast<float>(total - 1) * w;
    };
    const auto pointFor = [&](std::size_t index, float cost) {
        const float fy = std::clamp((cost - range.lo) / (range.hi - range.lo), 0.0f, 1.0f);
        return Vector2{ xFor(index), y0 + (1.0f - fy) * h };
    };

    // Faint dividers between the family sections (X | Y | Z | depth), halfway
    // between the last candidate of one family and the first of the next.
    for (std::size_t i = 1; i < nosp::render::example::kCandidateSweepSectionStart.size(); ++i) {
        const std::size_t start = nosp::render::example::kCandidateSweepSectionStart[i];
        const float x = 0.5f * (xFor(start - 1) + xFor(start));
        DrawLine(static_cast<int>(x), static_cast<int>(y0), static_cast<int>(x),
                 static_cast<int>(y0 + h + kRejectStrip), Color{ 90, 100, 120, 160 });
    }

    // SAH reference line (inside the range by construction).
    const float sahY = pointFor(0, model.SahCost()).y;
    DrawLine(static_cast<int>(x0), static_cast<int>(sahY), static_cast<int>(x0 + w),
             static_cast<int>(sahY), Color{ 255, 226, 120, 200 });

    // The curve, point by point, joining consecutive valid candidates only. A
    // rejected candidate (cost +infinity) is a short red tick in the bottom
    // strip and breaks the line, instead of a stroke down to the floor.
    Vector2 previous{};
    bool havePrevious = false;
    for (std::size_t c = 0; c < applied; ++c) {
        const float cost = model.CandidateCost(c);
        if (model.CandidateGuardRejected(c) || !std::isfinite(cost)) {
            const float x = xFor(c);
            DrawLineV(Vector2{ x, floorY - 4.0f }, Vector2{ x, floorY + 4.0f },
                      Color{ 240, 90, 90, 220 });
            havePrevious = false;
            continue;
        }
        const Vector2 p = pointFor(c, cost);
        if (havePrevious) DrawLineV(previous, p, Color{ 120, 200, 255, 230 });
        previous = p;
        havePrevious = true;
    }

    // Current best marker.
    if (model.BestSeenValid()) {
        const std::size_t best = model.BestSeenIndex();
        const float cost = model.CandidateCost(best);
        if (std::isfinite(cost)) {
            const Vector2 p = pointFor(best, cost);
            DrawCircleV(p, 4.0f, Color{ 120, 255, 160, 255 });
            DrawCircleLinesV(p, 6.0f, Color{ 40, 120, 70, 255 });
        }
    }

    // The label is the line the view fitted and declared as
    // `e04.cost-curve.label`; drawing it at that rect is what makes the declared
    // rectangle the drawn one. (It stays inside the `applied == 0` early-out, as
    // it always did: the panel is drawn, the curve and its label are not.)
    DrawText(label.data(), static_cast<int>(labelRect.x), static_cast<int>(labelRect.y), 12,
             Color{ 200, 208, 224, 255 });
}

class CandidateSweepView final : public IStepView {
public:
    explicit CandidateSweepView(CandidateSweepModel& model) : model_(&model) {
        orbit_.yawRad = 0.9f;
        orbit_.pitchRad = 0.32f;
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
        // The headless twin of the frame: the same declaration function, the same
        // fitted lines, the same guard flag and the layout the shell will hand to
        // `Draw`. Nothing here recomputes geometry -- that is the whole point.
        return CandidateSweepOverlayRects(GuardRejected(), FitOverlayLines(), layout, out);
    }

    void Draw(const IStepModel&, const StepPlayer& player, const NarrationSink&,
              const InvariantRegistry&) override {
        if (!IsWindowReady()) return;

        // Declare this frame's overlay rectangles ONCE, before anything is drawn.
        // Every overlay rect below is read back by name, so the rectangles the
        // collision test checks and the ones on screen are the same objects.
        RefreshOverlays();

        if (!meshModel_.Valid()) {
            meshModel_ = BuildTriangleModel(model_->Triangles(), Color{ 150, 172, 205, 255 });
            FitOrbitToBox(orbit_, model_->SplitBox(), 1.7f);
            ApplyOrbitCamera(orbit_, camera_);
        }
        if (HandleMouseOrbit(orbit_)) {
            ApplyOrbitCamera(orbit_, camera_);
        }

        // Rebuild the side-coloured mesh and the child boxes only when the step
        // changed: a rebuild per frame would allocate, which the framework's
        // no-per-frame-allocation rule forbids.
        if (model_->CandidateIndex() != lastIndex_ || model_->PoseIndex() != lastPose_ ||
            !sideModel_.Valid()) {
            lastIndex_ = model_->CandidateIndex();
            lastPose_ = model_->PoseIndex();
            currentPlane_ = model_->CandidatePlane3(lastIndex_);
            sideModel_ = BuildSideColoredModel(model_->Triangles(), currentPlane_,
                                              Color{ 120, 200, 255, 255 },
                                              Color{ 255, 170, 110, 255 }, colorScratch_);
        }

        const float aspect = static_cast<float>(width_) / static_cast<float>(height_);
        constexpr float kNear = 0.05f;
        constexpr float kFar = 20.0f;

        BeginMode3D(camera_);
        DrawGrid(12, 0.25f);
        if (sideModel_.Valid()) {
            DrawModel(sideModel_.Get(), Vector3{ 0.0f, 0.0f, 0.0f }, 1.0f, WHITE);
        } else if (meshModel_.Valid()) {
            DrawModel(meshModel_.Get(), Vector3{ 0.0f, 0.0f, 0.0f }, 1.0f, WHITE);
        }

        DrawPlaneQuad(currentPlane_, model_->SplitBox(), Color{ 255, 226, 120, 255 }, 2.0f);

        // The best split so far, in green: it jumps to each new best candidate,
        // so the viewer sees the winner forming while the yellow plane sweeps.
        // Drawn after (over) the yellow one, so when the current candidate IS
        // the best, the plane shows green.
        if (model_->BestSeenValid()) {
            DrawPlaneQuad(model_->CandidatePlane3(model_->BestSeenIndex()), model_->SplitBox(),
                          Color{ 90, 255, 140, 255 }, 3.0f);
        }

        // The two child boxes of the axis-aligned candidate (omitted for the
        // oriented view-depth family, whose children are not box-aligned planes).
        if (!model_->CandidateIsDepth(model_->CandidateIndex())) {
            const int axis = model_->CandidateAxis(model_->CandidateIndex());
            // Split the mesh box along the candidate's axis at the plane's
            // coordinate, read straight off the production plane.
            const float d = currentPlane_.d;
            Box3 lower = model_->SplitBox();
            Box3 upper = model_->SplitBox();
            switch (axis) {
                case 0:
                    lower.max.x = d;
                    upper.min.x = d;
                    break;
                case 1:
                    lower.max.y = d;
                    upper.min.y = d;
                    break;
                default:
                    lower.max.z = d;
                    upper.min.z = d;
                    break;
            }
            const BoundingBox boxes[2] = { ToBoundingBox(lower), ToBoundingBox(upper) };
            // Blue-grey, not green: green is reserved for the best plane so far.
            DrawChildBoxes(std::span<const BoundingBox>(boxes, 2), Color{ 140, 160, 200, 200 });
        }

        nosp::render::example::DrawFrustumWireframe(camera_, aspect, kNear, kFar,
                                                    Color{ 120, 140, 190, 140 });
        EndMode3D();

        // HUD overlays are laid out in logical pixels; scale them to the window.
        const nosp::render::example::HudScaleScope hudScale(layout_.scale);

        // Guard-rejection flash: a rejected candidate pulses red. The banner text
        // lives in the top band (free while no red invariant is showing). The
        // banner's rect is declared for the whole rejected state, so the pulse
        // only decides WHEN the text shows, never where.
        if (GuardRejected()) {
            const bool on = std::fmod(GetTime(), 0.6) < 0.3;
            if (on) {
                DrawRectangle(0, 0, static_cast<int>(layout_.width), static_cast<int>(layout_.height),
                              Color{ 220, 40, 40, 46 });
                const Rect bannerRect = Overlay(candidate_sweep_overlay::kGuardBannerText);
                DrawText(overlayLines_.banner.data(), static_cast<int>(bannerRect.x),
                         static_cast<int>(bannerRect.y), 18, Color{ 255, 120, 120, 255 });
            }
        }

        // The cost curve panel and its label: the panel's top kCurveLabelRow px are
        // the label row, and the body below them is the plotted area the curve is
        // drawn into. The old `area.y - 16` label placement is now the declared
        // `e04.cost-curve.label` rect.
        const Rect curve = Overlay(candidate_sweep_overlay::kCostCurve);
        const Rectangle curveArea{ curve.x, curve.y + kCurveLabelRow, curve.w,
                                   std::max(0.0f, curve.h - kCurveLabelRow) };
        DrawCostCurve(*model_, curveArea, Overlay(candidate_sweep_overlay::kCostCurveLabel),
                      overlayLines_.curveLabel);

        // The family section labels, at the rects declared for them.
        for (std::size_t i = 0; i < candidate_sweep_overlay::kCurveSection.size(); ++i) {
            const Rect r = Overlay(candidate_sweep_overlay::kCurveSection[i]);
            DrawText(nosp::render::example::kCandidateSweepSectionLabel[i].data(),
                     static_cast<int>(r.x), static_cast<int>(r.y), 11, Color{ 150, 160, 180, 220 });
        }

        // The result panel: best so far while the pose is being swept, the
        // WINNER (gold) once every candidate of the pose is scored.
        {
            const Rect box = Overlay(candidate_sweep_overlay::kResult);
            const bool done = PoseComplete();
            const Rectangle area{ box.x, box.y, box.w, box.h };
            DrawRectangleRec(area, Color{ 16, 30, 22, 235 });
            DrawRectangleLinesEx(area, done ? 2.0f : 1.0f,
                                 done ? Color{ 255, 210, 90, 255 } : Color{ 90, 200, 130, 255 });
            const Rect title = Overlay(candidate_sweep_overlay::kResultTitle);
            const Rect detail = Overlay(candidate_sweep_overlay::kResultDetail);
            DrawText(overlayLines_.resultTitle.data(), static_cast<int>(title.x),
                     static_cast<int>(title.y), 14,
                     done ? Color{ 255, 220, 110, 255 } : Color{ 130, 255, 170, 255 });
            DrawText(overlayLines_.resultDetail.data(), static_cast<int>(detail.x),
                     static_cast<int>(detail.y), 12, Color{ 210, 220, 214, 255 });
        }

        (void)player;
    }

    void OnShutdown() override {
        sideModel_.Reset();
        meshModel_.Reset();
    }

private:
    /// The model's verdict on the current candidate -- the one flag that decides
    /// whether the guard banner exists. One accessor so the declaration and the
    /// drawing can never disagree about it.
    [[nodiscard]] bool GuardRejected() const {
        return model_->CandidateGuardRejected(model_->CandidateIndex());
    }

    /// Format and fit every overlay line into the fixed member buffers and return
    /// the views that are both measured (for the declared rects) and drawn. The
    /// cost-curve label is dynamic, so it is formatted here; every line is fitted
    /// with `FitText` to the width its own box allows, which is what keeps the
    /// declared text rect inside that box.
    ///
    /// Const (writing only `mutable` scratch) because `IStepView::OverlayRects` is
    /// const yet must declare the geometry the frame draws: both paths run this
    /// one function, so there is no second place for the text or the extents to
    /// drift. No allocation: every buffer is a member.
    [[nodiscard]] CandidateSweepLines FitOverlayLines() const {
        CandidateSweepLines lines{};

        // The banner is fitted to the band `e04.guard-banner` is declared in (the
        // topBand inset 4 px on each side).
        lines.banner = FitText(kGuardBanner, 18, std::max(0.0f, layout_.topBand.w - 8.0f),
                               std::span<char>(bannerBuf_.data(), bannerBuf_.size()));

        // The curve label shares the panel's top row, so it is fitted to the
        // panel's width less the 8 px inset a panel keeps on each side. The panel
        // is kCurveWidth wide or the slot width when that is narrower -- the same
        // clamp `ClampInto` applies in CandidateSweepOverlayRects, mirrored here
        // because the fit needs the width the rect will end up with.
        const Rect br = Inset(layout_.bottomRight, 4.0f);
        const float curveW = std::min(kCurveWidth, std::max(0.0f, br.w));
        const int written = std::snprintf(
            curveLabelRaw_.data(), curveLabelRaw_.size(),
            // <= ~40 chars: at the 9 px/char bound (font 12) it fits the 404 px
            // inside the 420 px panel without an ellipsis.
            "%zu/%zu scored  best %.0f  SAH %.0f",
            model_->AppliedCandidates(), CandidateSweepModel::kCandidatesPerPose,
            model_->BestSeenValid()
                ? static_cast<double>(model_->CandidateCost(model_->BestSeenIndex()))
                : static_cast<double>(CurveRange(*model_).lo),
            static_cast<double>(model_->SahCost()));
        if (written < 0) curveLabelRaw_[0] = '\0'; // never hand a broken C string on
        lines.curveLabel =
            FitText(std::string_view(curveLabelRaw_.data()), 12,
                    std::max(0.0f, curveW - 2.0f * kPanelTextInset),
                    std::span<char>(curveLabelBuf_.data(), curveLabelBuf_.size()));

        // The result panel, fitted to its clamped width (the same clamp
        // CandidateSweepOverlayRects applies).
        const Rect scene = Inset(layout_.sceneRect, 8.0f);
        const float resultTextW =
            std::max(0.0f, std::min(kCandidateSweepResultW, scene.w) - 2.0f * kPanelTextInset);
        FormatResult();
        lines.resultTitle =
            FitText(std::string_view(resultTitleRaw_.data()), 14, resultTextW,
                    std::span<char>(resultTitleBuf_.data(), resultTitleBuf_.size()));
        lines.resultDetail =
            FitText(std::string_view(resultDetailRaw_.data()), 12, resultTextW,
                    std::span<char>(resultDetailBuf_.data(), resultDetailBuf_.size()));
        return lines;
    }

    /// Every candidate of the current pose has been scored.
    [[nodiscard]] bool PoseComplete() const {
        return model_->AppliedCandidates() >= CandidateSweepModel::kCandidatesPerPose;
    }

    /// "axis X  t = 0.62" / "view-depth  t = 0.715": what the candidate is, in words.
    [[nodiscard]] static int DescribeCandidate(const CandidateSweepModel& m, std::size_t i,
                                               char* out, std::size_t n) {
        if (m.CandidateIsDepth(i)) {
            return std::snprintf(out, n, "view-depth  t = %.3f",
                                 static_cast<double>(m.CandidateOffset(i)));
        }
        static constexpr char kAxis[3] = { 'X', 'Y', 'Z' };
        const int axis = std::clamp(m.CandidateAxis(i), 0, 2);
        return std::snprintf(out, n, "axis %c  t = %.2f", kAxis[axis],
                             static_cast<double>(m.CandidateOffset(i)));
    }

    /// Title + detail of the result panel into the raw member buffers. Both stay
    /// within the panel at the font bounds (title <= 40 chars at 10 px, detail
    /// <= 44 at 9 px), so nothing is cut at 1280x720.
    void FormatResult() const {
        if (!model_->BestSeenValid()) {
            std::snprintf(resultTitleRaw_.data(), resultTitleRaw_.size(), "best so far: none yet");
            std::snprintf(resultDetailRaw_.data(), resultDetailRaw_.size(),
                          "every candidate so far was rejected (+inf)");
            return;
        }
        const std::size_t best = model_->BestSeenIndex();
        char what[48];
        if (DescribeCandidate(*model_, best, what, sizeof(what)) < 0) what[0] = '\0';
        if (PoseComplete()) {
            std::snprintf(resultTitleRaw_.data(), resultTitleRaw_.size(), "WINNER %zu/%zu: %s",
                          model_->PoseIndex() + 1, model_->PoseCount(), what);
        } else {
            std::snprintf(resultTitleRaw_.data(), resultTitleRaw_.size(), "best so far: %s", what);
        }
        const double cost = static_cast<double>(model_->CandidateCost(best));
        const double sah = static_cast<double>(model_->SahCost());
        const double pct = (sah > 0.0) ? (sah - cost) / sah * 100.0 : 0.0;
        std::snprintf(resultDetailRaw_.data(), resultDetailRaw_.size(),
                      "cost %.0f = %.1f%% %s SAH %.0f  (#%zu)", cost, pct >= 0.0 ? pct : -pct,
                      pct >= 0.0 ? "below" : "above", sah, best + 1);
    }

    /// Fit this frame's lines, then declare the overlay rectangles ONCE. `Draw`
    /// calls this before it draws anything, so every `Overlay(name)` lookup below
    /// returns the rectangle the collision test will see.
    void RefreshOverlays() {
        overlayLines_ = FitOverlayLines();
        overlayCount_ = CandidateSweepOverlayRects(GuardRejected(), overlayLines_, layout_,
                                                  overlays_);
    }

    /// The rectangle declared under `name` this frame. A name that was not
    /// declared (a conditional overlay, e.g. the banner with no rejection) returns
    /// a zero rect, which draws nothing visible.
    [[nodiscard]] const Rect& Overlay(std::string_view name) const {
        for (std::size_t i = 0; i < overlayCount_; ++i) {
            if (overlays_[i].name == name) return overlays_[i].rect;
        }
        static const Rect kNone{};
        return kNone;
    }

    CandidateSweepModel* model_ = nullptr;
    nosp::render::ModelHandle meshModel_{};
    nosp::render::ModelHandle sideModel_{};
    std::vector<Color> colorScratch_{};
    OrbitCameraState orbit_{};
    Camera3D camera_{};
    Plane3 currentPlane_{};
    HudLayout layout_{};
    std::size_t lastIndex_ = static_cast<std::size_t>(-1);
    std::size_t lastPose_ = static_cast<std::size_t>(-1);
    int width_ = 1280;
    int height_ = 720;

    // --- overlay state: fixed buffers, declared once per frame ---------------
    /// This frame's overlay rectangles, filled by `RefreshOverlays`.
    std::array<NamedRect, kExampleOverlayCapacity> overlays_{};
    std::size_t overlayCount_ = 0;

    /// The fitted overlay strings and the buffers that hold them. `mutable`
    /// because the const `OverlayRects` override has to fit the same lines to
    /// publish the same geometry; they are scratch, never observable state.
    mutable std::array<char, 128> bannerBuf_{};
    mutable std::array<char, 256> curveLabelRaw_{};
    mutable std::array<char, 96> resultTitleRaw_{};
    mutable std::array<char, 96> resultDetailRaw_{};
    mutable std::array<char, 96> resultTitleBuf_{};
    mutable std::array<char, 96> resultDetailBuf_{};
    mutable std::array<char, 256> curveLabelBuf_{};
    mutable CandidateSweepLines overlayLines_{};
};

} // namespace

int main(int argc, char** argv) {
    CandidateSweepModel model;
    CandidateSweepView view(model);

    ExampleShellConfig config{};
    config.title = "NOSP E04 -- Candidate Sweep (axis + view-depth families)";
    config.exampleId = "candidate_sweep";

    return ExampleShell::Run(argc, argv, model, view, config, &model);
}
