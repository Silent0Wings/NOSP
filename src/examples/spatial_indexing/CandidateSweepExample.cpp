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
#include <cmath>
#include <cstddef>
#include <cstdio>
#include <limits>
#include <span>
#include <vector>

using nosp::render::example::ApplyOrbitCamera;
using nosp::render::example::Box3;
using nosp::render::example::BuildSideColoredModel;
using nosp::render::example::BuildTriangleModel;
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
using nosp::render::example::NarrationSink;
using nosp::render::example::OrbitCameraState;
using nosp::render::example::Plane3;
using nosp::render::example::Rect;
using nosp::render::example::StepPlayer;
using nosp::render::example::ToBoundingBox;

namespace {

constexpr float kCurveHeight = 150.0f;
constexpr float kCurveWidth = 420.0f;

/// Draw the running cost curve against the SAH reference line. Pure drawing:
/// every number comes from the model, and nothing is allocated per frame.
void DrawCostCurve(const CandidateSweepModel& model, Rectangle area) {
    DrawRectangleRec(area, Color{ 14, 16, 22, 220 });
    DrawRectangleLinesEx(area, 1.0f, Color{ 80, 92, 112, 255 });

    const std::size_t applied = model.AppliedCandidates();
    const std::size_t total = CandidateSweepModel::kCandidatesPerPose;
    if (applied == 0) return;

    // Vertical scale: the largest finite cost seen so far, never below the SAH
    // reference, so the SAH line stays on screen.
    float maxCost = std::max(model.SahCost(), 0.0f);
    for (std::size_t c = 0; c < applied; ++c) {
        const float cost = model.CandidateCost(c);
        if (std::isfinite(cost) && cost > maxCost) maxCost = cost;
    }
    if (!(maxCost > 0.0f)) maxCost = 1.0f;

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

    char label[160];
    std::snprintf(label, sizeof(label), "cost curve: %zu/%zu candidates   max %.1f   SAH %.1f",
                  applied, total, static_cast<double>(maxCost), static_cast<double>(model.SahCost()));
    DrawText(label, static_cast<int>(area.x), static_cast<int>(area.y - 16.0f), 12,
             Color{ 200, 208, 224, 255 });
}

/// The honest dependency panel: the family registry has not landed, so no
/// substitute family is drawn in its place.
void DrawUnavailablePanel(Rectangle area) {
    DrawRectangleRec(area, Color{ 40, 22, 22, 230 });
    DrawRectangleLinesEx(area, 1.0f, Color{ 200, 110, 110, 255 });
    DrawText("unavailable: split-family-registry", static_cast<int>(area.x + 8.0f),
             static_cast<int>(area.y + 6.0f), 14, Color{ 255, 150, 150, 255 });
    DrawText("no substitute family is drawn or scored", static_cast<int>(area.x + 8.0f),
             static_cast<int>(area.y + 24.0f), 12, Color{ 220, 190, 190, 255 });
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
        const bool rejected = model_->CandidateGuardRejected(model_->CandidateIndex());
        const char* banner =
            "guard rejected: +infinity (child below the 5% balance threshold)";
        return CandidateSweepOverlayRects(rejected, banner, layout, out);
    }

    void Draw(const IStepModel&, const StepPlayer& player, const NarrationSink&,
              const InvariantRegistry&) override {
        if (!IsWindowReady()) return;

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

        // Guard-rejection flash: a rejected candidate pulses red. The banner text
        // lives in the top band (free while no red invariant is showing).
        if (model_->CandidateGuardRejected(model_->CandidateIndex())) {
            const bool on = std::fmod(GetTime(), 0.6) < 0.3;
            if (on) {
                DrawRectangle(0, 0, width_, height_, Color{ 220, 40, 40, 46 });
                const char* banner =
                    "guard rejected: +infinity (child below the 5% balance threshold)";
                char fitted[256];
                const float maxW = std::max(0.0f, layout_.topBand.w - 8.0f);
                const std::string_view text =
                    FitText(banner, 18, maxW, std::span<char>(fitted, sizeof(fitted)));
                DrawText(text.data(), static_cast<int>(layout_.topBand.x + 4.0f),
                         static_cast<int>(layout_.topBand.y), 18, Color{ 255, 120, 120, 255 });
            }
        }

        const Rect br = Inset(layout_.bottomRight, 4.0f);
        const Rect curve = ClampInto(Rect{ br.x + br.w - kCurveWidth, br.y, kCurveWidth,
                                           kCurveHeight + 16.0f },
                                     br);
        const Rectangle curveArea{ curve.x, curve.y + 16.0f, curve.w, curve.h - 16.0f };
        DrawCostCurve(*model_, curveArea);

        const Rect scene = Inset(layout_.sceneRect, 8.0f);
        const Rect unavailable = ClampInto(Rect{ scene.x, scene.y, 420.0f, 44.0f }, scene);
        DrawUnavailablePanel(
            Rectangle{ unavailable.x, unavailable.y, unavailable.w, unavailable.h });

        (void)player;
    }

    void OnShutdown() override {
        sideModel_.Reset();
        meshModel_.Reset();
    }

private:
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
