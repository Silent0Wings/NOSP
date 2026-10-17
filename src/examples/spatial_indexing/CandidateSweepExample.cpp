// E04 -- nosp_ex_candidate_sweep: candidate scoring for ONE pose.
//
// The view half of the example. It draws what the model computed -- it never
// computes a cost itself. Each step shows the candidate plane sliding through
// the bunny, triangles coloured by which side of the plane their centroid falls
// on, a red flash when the production degenerate-split guard rejected the
// candidate, the cost curve growing point by point against the SAH reference
// line, and the current best candidate marked.
//
// `split-family-registry` has not landed, so the example states
// "unavailable: split-family-registry" and draws NO substitute family.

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
/// The unavailable panel's declared width (`e04.unavailable`).
constexpr float kUnavailableWidth = 420.0f;
/// Breathing room a panel leaves on each side of its text.
constexpr float kPanelTextInset = 8.0f;

// Pin the view's picture of the cost-curve panel against the literal the header
// declares, so growing one without the other is a compile error.
static_assert(kCurveHeight + kCurveLabelRow == 166.0f,
              "e04.cost-curve is declared 420x166 in OverlayLayout.hpp");

// The three overlay literals. They are constants rather than inline literals in
// the draw helpers because each one must be FITTED before its rect is declared,
// and the drawn string has to be the fitted one.
constexpr std::string_view kGuardBanner =
    "guard rejected: +infinity (child below the 5% balance threshold)";
constexpr std::string_view kUnavailableTitle = "unavailable: split-family-registry";
constexpr std::string_view kUnavailableDetail = "no substitute family is drawn or scored";

/// The vertical scale of the cost curve: the largest finite cost seen so far,
/// never below the SAH reference, so the SAH line stays on screen. One function
/// for the curve AND for the label, because the label's measured extent is part
/// of the overlay geometry and must therefore be known before the label's rect is
/// declared (an O(candidates) scan of a handful of floats, no allocation).
[[nodiscard]] float CurveScale(const CandidateSweepModel& model) {
    const std::size_t applied = model.AppliedCandidates();
    float maxCost = std::max(model.SahCost(), 0.0f);
    for (std::size_t c = 0; c < applied; ++c) {
        const float cost = model.CandidateCost(c);
        if (std::isfinite(cost) && cost > maxCost) maxCost = cost;
    }
    return (maxCost > 0.0f) ? maxCost : 1.0f;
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

    const float maxCost = CurveScale(model);

    const float x0 = area.x + 4.0f;
    const float y0 = area.y + 4.0f;
    const float w = area.width - 8.0f;
    const float h = area.height - 8.0f;

    const auto pointFor = [&](std::size_t index, float cost) {
        const float fx = static_cast<float>(index) / static_cast<float>(total - 1);
        const float fy = std::clamp(cost / maxCost, 0.0f, 1.0f);
        return Vector2{ x0 + fx * w, y0 + (1.0f - fy) * h };
    };

    // SAH reference line.
    const float sahY = y0 + (1.0f - std::clamp(model.SahCost() / maxCost, 0.0f, 1.0f)) * h;
    DrawLine(static_cast<int>(x0), static_cast<int>(sahY), static_cast<int>(x0 + w),
             static_cast<int>(sahY), Color{ 255, 226, 120, 200 });

    // The curve, point by point. Rejected candidates are drawn on the floor in
    // red, because their cost is +infinity.
    Vector2 previous{};
    bool havePrevious = false;
    for (std::size_t c = 0; c < applied; ++c) {
        const float cost = model.CandidateCost(c);
        const bool rejected = model.CandidateGuardRejected(c);
        Vector2 p{};
        if (rejected || !std::isfinite(cost)) {
            const float fx = static_cast<float>(c) / static_cast<float>(total - 1);
            p = Vector2{ x0 + fx * w, y0 + h - 4.0f };
        } else {
            p = pointFor(c, cost);
        }
        if (havePrevious) {
            const Color line = rejected ? Color{ 240, 90, 90, 180 } : Color{ 120, 200, 255, 230 };
            DrawLineV(previous, p, line);
        }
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

/// The honest dependency panel: the family registry has not landed, so no
/// substitute family is drawn in its place. Both lines are the strings the view
/// fitted to the declared `e04.unavailable` box and drew at the rects it
/// declared for them.
void DrawUnavailablePanel(Rectangle area, const Rect& titleRect, std::string_view title,
                          const Rect& detailRect, std::string_view detail) {
    DrawRectangleRec(area, Color{ 40, 22, 22, 230 });
    DrawRectangleLinesEx(area, 1.0f, Color{ 200, 110, 110, 255 });
    DrawText(title.data(), static_cast<int>(titleRect.x), static_cast<int>(titleRect.y), 14,
             Color{ 255, 150, 150, 255 });
    DrawText(detail.data(), static_cast<int>(detailRect.x), static_cast<int>(detailRect.y), 12,
             Color{ 220, 190, 190, 255 });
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
            DrawChildBoxes(std::span<const BoundingBox>(boxes, 2), Color{ 90, 220, 150, 255 });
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

        const Rect unavailable = Overlay(candidate_sweep_overlay::kUnavailable);
        DrawUnavailablePanel(
            Rectangle{ unavailable.x, unavailable.y, unavailable.w, unavailable.h },
            Overlay(candidate_sweep_overlay::kUnavailableTitle), overlayLines_.unavailableTitle,
            Overlay(candidate_sweep_overlay::kUnavailableDetail),
            overlayLines_.unavailableDetail);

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
            "cost curve: %zu/%zu candidates   max %.1f   SAH %.1f", model_->AppliedCandidates(),
            CandidateSweepModel::kCandidatesPerPose, static_cast<double>(CurveScale(*model_)),
            static_cast<double>(model_->SahCost()));
        if (written < 0) curveLabelRaw_[0] = '\0'; // never hand a broken C string on
        lines.curveLabel =
            FitText(std::string_view(curveLabelRaw_.data()), 12,
                    std::max(0.0f, curveW - 2.0f * kPanelTextInset),
                    std::span<char>(curveLabelBuf_.data(), curveLabelBuf_.size()));

        const Rect scene = Inset(layout_.sceneRect, 8.0f);
        const float panelW = std::min(kUnavailableWidth, std::max(0.0f, scene.w));
        const float panelMaxW = std::max(0.0f, panelW - 2.0f * kPanelTextInset);
        lines.unavailableTitle =
            FitText(kUnavailableTitle, 14, panelMaxW,
                    std::span<char>(unavailableTitleBuf_.data(), unavailableTitleBuf_.size()));
        lines.unavailableDetail =
            FitText(kUnavailableDetail, 12, panelMaxW,
                    std::span<char>(unavailableDetailBuf_.data(), unavailableDetailBuf_.size()));
        return lines;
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
    mutable std::array<char, 256> curveLabelBuf_{};
    mutable std::array<char, 96> unavailableTitleBuf_{};
    mutable std::array<char, 96> unavailableDetailBuf_{};
    mutable CandidateSweepLines overlayLines_{};
};

} // namespace

int main(int argc, char** argv) {
    CandidateSweepModel model;
    CandidateSweepView view(model);

    ExampleShellConfig config{};
    config.title = "NOSP E04 -- Candidate Sweep (split-family-registry unavailable)";
    config.exampleId = "candidate_sweep";

    return ExampleShell::Run(argc, argv, model, view, config, &model);
}
