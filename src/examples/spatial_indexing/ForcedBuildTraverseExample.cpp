// E05 -- nosp_ex_forced_build_and_traverse: forced-root build + traversal.
//
// The view half. Nothing is computed here: the tree, the ray, the walkthrough and
// every counter come from the model, which drives the real builder and the real
// traversal kernel.
//
//   * per build level: the root plane, the child boxes appearing one level at a
//     time, the near slot highlighted;
//   * per traversal step of the chosen ray: the visited node's box, the near/far
//     ordering and the pruning against the closest hit so far.

#include "nosp/render/example/ExampleShell.hpp"
#include "nosp/render/example/OverlayLayout.hpp"
#include "nosp/render/example/SceneDraw.hpp"
#include "nosp/render/example/models/ForcedBuildTraverseModel.hpp"

#include <algorithm>
#include <array>
#include <cmath>
#include <cstddef>
#include <cstdio>
#include <span>
#include <string_view>

using nosp::render::example::BuildTriangleModel;
using nosp::render::example::ClampInto;
using nosp::render::example::ComputeHudLayout;
using nosp::render::example::DrawPlaneQuad;
using nosp::render::example::ExampleShell;
using nosp::render::example::ExampleShellConfig;
using nosp::render::example::FitOrbitToBox;
using nosp::render::example::FitText;
using nosp::render::example::ForcedBuildTraverseLines;
using nosp::render::example::ForcedBuildTraverseModel;
using nosp::render::example::ForcedBuildTraverseOverlayRects;
using nosp::render::example::HandleMouseOrbit;
using nosp::render::example::HudLayout;
using nosp::render::example::Inset;
using nosp::render::example::InvariantRegistry;
using nosp::render::example::IStepModel;
using nosp::render::example::IStepView;
using nosp::render::example::kForcedBuildTraverseRowCount;
using nosp::render::example::NamedRect;
using nosp::render::example::kExampleOverlayCapacity;
using nosp::render::example::NarrationSink;
using nosp::render::example::OrbitCameraState;
using nosp::render::example::Rect;
using nosp::render::example::StepPlayer;

/// The rect names `OverlayLayout.hpp` declares for this view (a typo in a name
/// lookup becomes a compile error rather than an un-drawn overlay).
namespace forced_build_traverse_overlay = nosp::render::example::forced_build_traverse_overlay;

namespace {

/// The status panel's declared width (`e05.status`); the view needs it to fit its
/// rows, and the rect itself is declared in `ForcedBuildTraverseOverlayRects`.
constexpr float kStatusPanelWidth = 470.0f;
/// Breathing room the panel leaves on each side of its text.
constexpr float kStatusTextInset = 10.0f;
/// Room for one formatted status row before it is fitted.
constexpr std::size_t kStatusRowChars = 160;

/// The fixed scratch of the six status rows: the raw formatted line, the fitted
/// copy that is both measured and drawn, and the row's colour. Fixed-size, so the
/// per-frame path never allocates.
struct StatusRows {
    std::array<std::array<char, kStatusRowChars>, kForcedBuildTraverseRowCount> raw{};
    std::array<std::array<char, kStatusRowChars>, kForcedBuildTraverseRowCount> fitted{};
    std::array<Color, kForcedBuildTraverseRowCount> colors{};
};

/// Format and fit the six status rows into `rows` and return the fitted views.
/// Split out of the draw helper because a row's FITTED extent is part of the
/// overlay geometry: the row rects are declared from these strings, and the panel
/// then draws exactly them. The colours are decided here too, next to the text
/// they belong to -- they are not geometry, but they follow the same model state.
[[nodiscard]] ForcedBuildTraverseLines FitStatusRows(const ForcedBuildTraverseModel& model,
                                                     float maxWidth, StatusRows& rows) {
    ForcedBuildTraverseLines lines{};
    std::size_t i = 0;
    const auto row = [&](Color color, const char* format, auto... args) {
        if (i >= kForcedBuildTraverseRowCount) return;
        std::snprintf(rows.raw[i].data(), rows.raw[i].size(), format, args...);
        lines.rows[i] = FitText(std::string_view(rows.raw[i].data()), 14, maxWidth,
                                std::span<char>(rows.fitted[i].data(), rows.fitted[i].size()));
        rows.colors[i] = color;
        ++i;
    };

    row(Color{ 150, 200, 255, 255 }, "sah root plane: axis %d d=%.6f",
        static_cast<int>(model.SahRootPlane().normal.x != 0.0f
                             ? 0
                             : (model.SahRootPlane().normal.y != 0.0f ? 1 : 2)),
        static_cast<double>(model.SahRootPlane().d));
    row(model.ParityNodesMatched() == model.ParityNodesTotal() ? Color{ 130, 235, 160, 255 }
                                                               : Color{ 255, 120, 120, 255 },
        "SAH-root parity: %zu/%zu nodes, %zu/%zu rays",
        model.ParityNodesMatched(), model.ParityNodesTotal(), model.RaysIdentical(),
        model.RaysCompared());
    row(model.SlotContractViolations() == 0 ? Color{ 130, 235, 160, 255 }
                                            : Color{ 255, 120, 120, 255 },
        "slot contract (near = lower side): %zu violations / %zu nodes",
        model.SlotContractViolations(), model.SlotContractNodesChecked());
    row(Color{ 214, 220, 232, 255 }, "build level %zu / %zu, revealed %zu nodes",
        model.CurrentDepth() + 1, model.BuildLevelCount(), model.RevealedNodes());
    row(Color{ 214, 220, 232, 255 }, "walk %u box + %u tri tests (kernel %u + %u)",
        model.WalkBoxTests(), model.WalkTriTests(), model.KernelBoxTests(),
        model.KernelTriTests());
    row(Color{ 150, 156, 170, 255 },
        "real path: BuildDefaultSAH / BuildWithSplit / TraverseRay<true>");
    return lines;
}

/// The panel chrome plus the six status rows. `panel` is the declared
/// `e05.status` rect and `rowRects` are the declared row rects, so the panel draws
/// exactly the geometry the collision test checks -- it never recomputes a row
/// position of its own.
void DrawStatusPanel(Rectangle panel, const ForcedBuildTraverseLines& lines,
                     std::span<const Rect> rowRects, std::span<const Color> colors) {
    DrawRectangleRec(panel, Color{ 14, 16, 22, 225 });
    DrawRectangleLinesEx(panel, 1.0f, Color{ 80, 92, 112, 255 });

    const std::size_t n = std::min({ lines.rows.size(), rowRects.size(), colors.size() });
    for (std::size_t i = 0; i < n; ++i) {
        DrawText(lines.rows[i].data(), static_cast<int>(rowRects[i].x),
                 static_cast<int>(rowRects[i].y), 14, colors[i]);
    }
}

} // namespace

class ForcedBuildTraverseView final : public IStepView {
public:
    explicit ForcedBuildTraverseView(ForcedBuildTraverseModel& model) : model_(&model) {
        orbit_.yawRad = 0.9f;
        orbit_.pitchRad = 0.35f;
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
        // same fitted rows, so the rectangles the collision test checks are the
        // rectangles Draw draws. Nothing here recomputes geometry.
        return ForcedBuildTraverseOverlayRects(FitOverlayLines(), layout, out);
    }

    void Draw(const IStepModel&, const StepPlayer& player, const NarrationSink&,
              const InvariantRegistry&) override {
        if (!IsWindowReady()) return;

        // Declare this frame's overlay rectangles ONCE, before anything is drawn.
        RefreshOverlays();

        if (!meshModel_.Valid()) {
            meshModel_ = BuildTriangleModel(model_->Triangles(), Color{ 120, 136, 160, 120 });
            FitOrbitToBox(orbit_, model_->SplitBox(), 1.9f);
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

        const nosp::spatial::FlatBVH& tree = model_->ForcedTree();
        const std::span<const std::uint32_t> depths = model_->NodeDepths();
        const std::size_t revealedDepth = model_->CurrentDepth();

        // The forced tree, revealed level by level: internal nodes in green,
        // leaves dimmer, the current visit highlighted.
        const std::size_t visitIndex = std::min(player.StepIndex(), model_->VisitCount() - 1);
        const ForcedBuildTraverseModel::Visit* current =
            (player.Level() == ForcedBuildTraverseModel::kLevelPerTraversalStep &&
             model_->VisitCount() > 0)
                ? &model_->VisitAt(visitIndex)
                : nullptr;

        for (std::size_t i = 0; i < tree.nodes.size(); ++i) {
            const std::uint32_t depth = (i < depths.size()) ? depths[i] : 0u;
            if (static_cast<std::size_t>(depth) > revealedDepth) continue;
            const nosp::spatial::BvhNode& node = tree.nodes[i];
            Color color = (node.count == 0) ? Color{ 90, 220, 150, 150 }
                                            : Color{ 120, 170, 230, 110 };
            if (current != nullptr && current->node == i) {
                color = current->boxPassed ? Color{ 255, 226, 120, 255 }
                                           : Color{ 200, 90, 90, 220 };
            }
            DrawBoundingBox(node.box, color);
        }

        // Near / far slot highlight for the current visit.
        if (current != nullptr && !current->leaf) {
            if (current->nearChild < tree.nodes.size()) {
                DrawBoundingBox(tree.nodes[current->nearChild].box,
                                Color{ 90, 255, 160, 255 });
            }
            if (current->farChild < tree.nodes.size()) {
                DrawBoundingBox(tree.nodes[current->farChild].box, Color{ 200, 120, 255, 200 });
            }
        }

        // The SAH root plane that was forced.
        if (model_->SahRootPlaneDerived()) {
            nosp::render::example::Plane3 plane{};
            plane.normal = nosp::render::example::Vec3{ model_->SahRootPlane().normal.x,
                                                        model_->SahRootPlane().normal.y,
                                                        model_->SahRootPlane().normal.z };
            plane.d = model_->SahRootPlane().d;
            DrawPlaneQuad(plane, model_->SplitBox(), Color{ 255, 226, 120, 200 }, 2.0f);
        }

        // The chosen ray and both hits.
        const Ray& ray = model_->ChosenRay();
        const float rayLength = 4.0f * nosp::render::example::BoxRadius(model_->SplitBox());
        const Vector3 rayEnd{ ray.position.x + ray.direction.x * rayLength,
                              ray.position.y + ray.direction.y * rayLength,
                              ray.position.z + ray.direction.z * rayLength };
        DrawLine3D(ray.position, rayEnd, Color{ 90, 200, 220, 220 });

        if (model_->WalkHitT() >= 0.0f) {
            const Vector3 hit{ ray.position.x + ray.direction.x * model_->WalkHitT(),
                               ray.position.y + ray.direction.y * model_->WalkHitT(),
                               ray.position.z + ray.direction.z * model_->WalkHitT() };
            DrawSphere(hit, 0.004f + 0.002f * nosp::render::example::BoxRadius(model_->SplitBox()),
                       Color{ 255, 226, 120, 255 });
        }
        if (model_->BruteForceHitT() >= 0.0f) {
            const Vector3 hit{ ray.position.x + ray.direction.x * model_->BruteForceHitT(),
                               ray.position.y + ray.direction.y * model_->BruteForceHitT(),
                               ray.position.z + ray.direction.z * model_->BruteForceHitT() };
            DrawSphere(hit, 0.007f + 0.002f * nosp::render::example::BoxRadius(model_->SplitBox()),
                       Color{ 90, 255, 160, 160 });
        }
        EndMode3D();

        // HUD overlays are laid out in logical pixels; scale them to the window.
        const nosp::render::example::HudScaleScope hudScale(layout_.scale);

        // The status panel: the declared `e05.status` rect for the chrome, and the
        // declared row rects for the six rows the view fitted. Drawing a row at
        // its declared rect is what ties the on-screen text to the headless claim.
        const Rect status = Overlay(forced_build_traverse_overlay::kStatus);
        std::array<Rect, kForcedBuildTraverseRowCount> rowRects{};
        for (std::size_t i = 0; i < kForcedBuildTraverseRowCount; ++i) {
            rowRects[i] = Overlay(forced_build_traverse_overlay::kRowNames[i]);
        }
        DrawStatusPanel(Rectangle{ status.x, status.y, status.w, status.h }, overlayLines_,
                        std::span<const Rect>(rowRects),
                        std::span<const Color>(statusRows_.colors));
    }

    void OnShutdown() override { meshModel_.Reset(); }

private:
    /// Fit every status row into the fixed member buffers and return the views
    /// that are both measured (for the declared rects) and drawn. Each row is
    /// fitted to the declared panel's width less its 10 px text inset on each
    /// side -- the same maxWidth the panel always used, now applied to the string
    /// that is actually drawn.
    ///
    /// Const (writing only `mutable` scratch) because `IStepView::OverlayRects` is
    /// const yet must declare the geometry the frame draws: both paths run this
    /// one function. No allocation: every buffer is a member.
    [[nodiscard]] ForcedBuildTraverseLines FitOverlayLines() const {
        // The panel is kStatusPanelWidth wide, or the scene column when that is
        // narrower -- the same clamp ClampInto applies when the rect is declared,
        // mirrored here because the fit needs the width the rect will end up with.
        const Rect scene = Inset(layout_.sceneRect, 8.0f);
        const float panelW = std::min(kStatusPanelWidth, std::max(0.0f, scene.w));
        return FitStatusRows(*model_, std::max(0.0f, panelW - 2.0f * kStatusTextInset),
                             statusRows_);
    }

    /// Fit this frame's rows, then declare the overlay rectangles ONCE. `Draw`
    /// calls this before it draws anything, so every `Overlay(name)` lookup below
    /// returns the rectangle the collision test will see.
    void RefreshOverlays() {
        overlayLines_ = FitOverlayLines();
        overlayCount_ = ForcedBuildTraverseOverlayRects(overlayLines_, layout_, overlays_);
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

    ForcedBuildTraverseModel* model_ = nullptr;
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

    /// The fitted rows (published here so `Draw` and the headless
    /// `OverlayRects` draw from one set of strings) and the buffers behind them.
    /// `mutable` because the const `OverlayRects` override has to fit the same
    /// rows to publish the same geometry; this is scratch, never observable state.
    mutable ForcedBuildTraverseLines overlayLines_{};
    mutable StatusRows statusRows_{};
};

int main(int argc, char** argv) {
    ForcedBuildTraverseModel model;
    ForcedBuildTraverseView view(model);

    ExampleShellConfig config{};
    config.title = "NOSP E05 -- Forced-Root Build & Instrumented Traversal";
    config.exampleId = "forced_build_and_traverse";

    return ExampleShell::Run(argc, argv, model, view, config, &model);
}
