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
#include <cmath>
#include <cstddef>
#include <cstdio>
#include <span>

using nosp::render::example::BuildTriangleModel;
using nosp::render::example::ClampInto;
using nosp::render::example::ComputeHudLayout;
using nosp::render::example::DrawPlaneQuad;
using nosp::render::example::ExampleShell;
using nosp::render::example::ExampleShellConfig;
using nosp::render::example::FitOrbitToBox;
using nosp::render::example::FitText;
using nosp::render::example::ForcedBuildTraverseModel;
using nosp::render::example::ForcedBuildTraverseOverlayRects;
using nosp::render::example::HandleMouseOrbit;
using nosp::render::example::HudLayout;
using nosp::render::example::Inset;
using nosp::render::example::InvariantRegistry;
using nosp::render::example::IStepModel;
using nosp::render::example::IStepView;
using nosp::render::example::NamedRect;
using nosp::render::example::NarrationSink;
using nosp::render::example::OrbitCameraState;
using nosp::render::example::Rect;
using nosp::render::example::StepPlayer;

namespace {

void DrawStatusPanel(const ForcedBuildTraverseModel& model, Rectangle area) {
    DrawRectangleRec(area, Color{ 14, 16, 22, 225 });
    DrawRectangleLinesEx(area, 1.0f, Color{ 80, 92, 112, 255 });

    char line[200];
    char fitted[200];
    const float maxW = std::max(0.0f, area.width - 20.0f);
    int y = static_cast<int>(area.y) + 8;
    const auto row = [&](Color color, const char* format, auto... args) {
        std::snprintf(line, sizeof(line), format, args...);
        const std::string_view t =
            FitText(line, 14, maxW, std::span<char>(fitted, sizeof(fitted)));
        DrawText(t.data(), static_cast<int>(area.x) + 10, y, 14, color);
        y += 18;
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
    const std::string_view realPath =
        FitText("real path: BuildDefaultSAH / BuildWithSplit / TraverseRay<true>", 14, maxW,
                std::span<char>(fitted, sizeof(fitted)));
    DrawText(realPath.data(), static_cast<int>(area.x) + 10, y, 14, Color{ 150, 156, 170, 255 });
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
        return ForcedBuildTraverseOverlayRects(layout, out);
    }

    void Draw(const IStepModel&, const StepPlayer& player, const NarrationSink&,
              const InvariantRegistry&) override {
        if (!IsWindowReady()) return;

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

        const Rect scene = Inset(layout_.sceneRect, 8.0f);
        const Rect status = ClampInto(Rect{ scene.x, scene.y, 470.0f, 138.0f }, scene);
        DrawStatusPanel(*model_, Rectangle{ status.x, status.y, status.w, status.h });
    }

    void OnShutdown() override { meshModel_.Reset(); }

private:
    ForcedBuildTraverseModel* model_ = nullptr;
    nosp::render::ModelHandle meshModel_{};
    OrbitCameraState orbit_{};
    Camera3D camera_{};
    HudLayout layout_{};
    int width_ = 1280;
    int height_ = 720;
};

int main(int argc, char** argv) {
    ForcedBuildTraverseModel model;
    ForcedBuildTraverseView view(model);

    ExampleShellConfig config{};
    config.title = "NOSP E05 -- Forced-Root Build & Instrumented Traversal";
    config.exampleId = "forced_build_and_traverse";

    return ExampleShell::Run(argc, argv, model, view, config, &model);
}
