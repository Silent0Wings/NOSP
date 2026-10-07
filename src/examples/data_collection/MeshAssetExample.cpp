// E01 -- `nosp_ex_mesh_asset` (Data Collection, ORDER 100).
//
// Pipeline piece: the MESH LOAD stage. This file is the thin Raylib half; all
// numbers come from MeshAssetModel, which drives the real MeshAsset code path.
// The view only draws what the model has revealed for the current step: the
// triangle soup, the AABB once the `bounds` stage is reached, and the bounding
// sphere once `bounding sphere` is reached -- plus the SHA-256 match badge.
//
// The draw loop allocates nothing: the GPU model is built once per load, the
// badge text goes into stack buffers, and no container is created per frame.

#include "nosp/render/example/ExampleShell.hpp"
#include "nosp/render/example/OverlayLayout.hpp"
#include "nosp/render/example/SceneDraw.hpp"
#include "nosp/render/example/models/MeshAssetModel.hpp"

#include <array>
#include <cstdio>
#include <span>

namespace {

using nosp::render::example::ApplyOrbitCamera;
using nosp::render::example::BuildTriangleModel;
using nosp::render::example::ComputeHudLayout;
using nosp::render::example::ExampleShell;
using nosp::render::example::ExampleShellConfig;
using nosp::render::example::FitOrbitToBox;
using nosp::render::example::HandleMouseOrbit;
using nosp::render::example::HudLayout;
using nosp::render::example::IStepModel;
using nosp::render::example::IStepView;
using nosp::render::example::MeshAssetModel;
using nosp::render::example::MeshAssetOverlayRects;
using nosp::render::example::NamedRect;
using nosp::render::example::OrbitCameraState;
using nosp::render::example::ToBox3;

class MeshAssetView final : public IStepView {
public:
    explicit MeshAssetView(MeshAssetModel& model) : model_(&model) {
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
        return MeshAssetOverlayRects(layout, out);
    }

    void Draw(const IStepModel&, const nosp::render::example::StepPlayer&,
              const nosp::render::example::NarrationSink&,
              const nosp::render::example::InvariantRegistry&) override {
        if (!IsWindowReady()) return;

        if (!meshModel_.Valid() && !model_->Triangles().empty()) {
            meshModel_ = BuildTriangleModel(model_->Triangles(), Color{ 168, 186, 214, 255 });
            FitOrbitToBox(orbit_, ToBox3(model_->Bounds()), 2.1f);
            ApplyOrbitCamera(orbit_, camera_);
        }
        if (HandleMouseOrbit(orbit_)) {
            ApplyOrbitCamera(orbit_, camera_);
        }

        const MeshAssetModel::Stage stage = model_->CurrentStage();
        const auto reached = [stage](MeshAssetModel::Stage wanted) {
            return static_cast<std::uint32_t>(stage) >= static_cast<std::uint32_t>(wanted);
        };

        BeginMode3D(camera_);
        DrawGrid(16, 0.05f);
        if (meshModel_.Valid()) {
            DrawModel(meshModel_.Get(), Vector3{ 0.0f, 0.0f, 0.0f }, 1.0f, WHITE);
        }
        if (reached(MeshAssetModel::Stage::Bounds)) {
            DrawBoundingBox(model_->Bounds(), Color{ 110, 220, 160, 255 });
        }
        if (reached(MeshAssetModel::Stage::BoundingSphere)) {
            DrawSphereWires(model_->SphereCenter(), model_->SphereRadius(), 12, 24,
                            Color{ 255, 206, 112, 220 });
        }
        EndMode3D();

        DrawBadge();
    }

    void OnShutdown() override { meshModel_.Reset(); }

private:
    void DrawBadge() const {
        const float panelWidth = 336.0f;
        const float panelHeight = 108.0f;
        const Rectangle area{ layout_.bottomRight.x + layout_.bottomRight.w - panelWidth - 4.0f,
                              layout_.bottomRight.y + 4.0f, panelWidth, panelHeight };
        DrawRectangleRec(area, Color{ 16, 19, 25, 225 });
        DrawRectangleLinesEx(area, 1.0f, Color{ 74, 84, 104, 255 });

        const bool match = model_->Sha256MatchesPin();
        const Color badge = match ? Color{ 96, 224, 148, 255 } : Color{ 250, 132, 118, 255 };
        const char* badgeText = match ? "SHA-256 MATCHES kBunnyAssetSha256"
                                      : (model_->CanonicalBunny() ? "SHA-256 MISMATCH"
                                                                  : "SHA-256: non-canonical --mesh");
        DrawText(badgeText, static_cast<int>(area.x + 10.0f), static_cast<int>(area.y + 8.0f), 15,
                 badge);

        char line[256];
        std::snprintf(line, sizeof(line), "stage %u/%zu  %s",
                      static_cast<unsigned>(static_cast<std::uint32_t>(model_->CurrentStage()) + 1),
                      MeshAssetModel::kStageCount,
                      MeshAssetModel::StageName(model_->CurrentStage()).data());
        DrawText(line, static_cast<int>(area.x + 10.0f), static_cast<int>(area.y + 30.0f), 13,
                 Color{ 214, 220, 232, 255 });

        std::snprintf(line, sizeof(line), "sha256 %s", model_->Sha256Hex().c_str());
        DrawText(line, static_cast<int>(area.x + 10.0f), static_cast<int>(area.y + 48.0f), 12,
                 Color{ 160, 196, 226, 255 });

        std::snprintf(line, sizeof(line), "%zu vertices / %zu triangles  %zu bytes",
                      model_->VertexCount(), model_->TriangleCount(), model_->FileByteCount());
        DrawText(line, static_cast<int>(area.x + 10.0f), static_cast<int>(area.y + 66.0f), 13,
                 Color{ 214, 220, 232, 255 });

        std::snprintf(line, sizeof(line), "radius %.6f", static_cast<double>(model_->SphereRadius()));
        DrawText(line, static_cast<int>(area.x + 10.0f), static_cast<int>(area.y + 84.0f), 13,
                 Color{ 214, 220, 232, 255 });
    }

    MeshAssetModel* model_ = nullptr;
    nosp::render::ModelHandle meshModel_{};
    OrbitCameraState orbit_{};
    Camera3D camera_{};
    HudLayout layout_{};
    int width_ = 1280;
    int height_ = 720;
};

} // namespace

int main(int argc, char** argv) {
    MeshAssetModel model;
    MeshAssetView view(model);

    ExampleShellConfig config{};
    config.title = "E01 Mesh Asset - staged load, SHA-256 identity, AABB, bounding sphere";
    config.exampleId = "e01_mesh_asset";

    return ExampleShell::Run(argc, argv, model, view, config, &model);
}
