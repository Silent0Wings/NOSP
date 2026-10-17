// E01 -- `nosp_ex_mesh_asset` (Data Collection, ORDER 100).
//
// Pipeline piece: the MESH LOAD stage. This file is the thin Raylib half; all
// numbers come from MeshAssetModel, which drives the real MeshAsset code path.
// The view only draws what the model has revealed for the current step: the
// triangle soup, the AABB once the `bounds` stage is reached, and the bounding
// sphere once `bounding sphere` is reached -- plus the SHA-256 match badge.
//
// The draw loop allocates nothing: the GPU model is built once per load, the
// badge text goes into fixed member buffers, and no container is created per
// frame.

#include "nosp/render/example/ExampleShell.hpp"
#include "nosp/render/example/OverlayLayout.hpp"
#include "nosp/render/example/SceneDraw.hpp"
#include "nosp/render/example/models/MeshAssetModel.hpp"

#include <algorithm>
#include <array>
#include <cstdio>
#include <span>
#include <string_view>

namespace {

using nosp::render::example::ApplyOrbitCamera;
using nosp::render::example::BuildTriangleModel;
using nosp::render::example::ComputeHudLayout;
using nosp::render::example::ExampleShell;
using nosp::render::example::ExampleShellConfig;
using nosp::render::example::FitOrbitToBox;
using nosp::render::example::FitText;
using nosp::render::example::HandleMouseOrbit;
using nosp::render::example::HudLayout;
using nosp::render::example::Inset;
using nosp::render::example::IStepModel;
using nosp::render::example::IStepView;
using nosp::render::example::kMeshAssetBadgeW;
using nosp::render::example::MeshAssetBadgeLines;
using nosp::render::example::MeshAssetModel;
using nosp::render::example::MeshAssetOverlayRects;
using nosp::render::example::NamedRect;
using nosp::render::example::kExampleOverlayCapacity;
using nosp::render::example::OrbitCameraState;
using nosp::render::example::Rect;
using nosp::render::example::ToBox3;
using namespace nosp::render::example::mesh_asset_overlay;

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
        // Forwards to the SAME geometry function with the SAME arguments
        // `RefreshOverlays` uses per frame (golden rule 1).
        return MeshAssetOverlayRects(lines_, layout, out);
    }

    void Draw(const IStepModel&, const nosp::render::example::StepPlayer&,
              const nosp::render::example::NarrationSink&,
              const nosp::render::example::InvariantRegistry&) override {
        if (!IsWindowReady()) return;
        RefreshOverlays();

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

        // HUD overlays are laid out in logical pixels; scale them to the window.
        const nosp::render::example::HudScaleScope hudScale(layout_.scale);

        DrawBadge();
    }

    void OnShutdown() override { meshModel_.Reset(); }

private:
    /// Format every overlay line into fixed member buffers, fit each to the
    /// badge's inner text width, then declare the overlay rects ONCE per frame.
    /// Zero allocation: fixed `char` buffers and `string_view` members only.
    void RefreshOverlays() {
        // The declared badge box is `ClampInto({..., kMeshAssetBadgeW, ...},
        // Inset(bottomRight, 4))`, so its width is `min(kMeshAssetBadgeW,
        // slot.w)`. The fit budget mirrors that width minus the line's 10 px
        // left and right margins, because `TextExtent` does NOT clamp: an
        // unfitted line would be DECLARED wider than its parent box, and the
        // declaration runs once per frame, after this fit.
        const float boxW = std::min(kMeshAssetBadgeW, Inset(layout_.bottomRight, 4.0f).w);
        const float textW = std::max(0.0f, boxW - 20.0f);

        const bool match = model_->Sha256MatchesPin();
        const char* identity = match ? "SHA-256 MATCHES kBunnyAssetSha256"
                                     : (model_->CanonicalBunny() ? "SHA-256 MISMATCH"
                                                                 : "SHA-256: non-canonical --mesh");
        lines_.identity =
            FitText(identity, 15, textW, std::span<char>(identityBuf_, sizeof(identityBuf_)));

        char raw[256];
        std::snprintf(raw, sizeof(raw), "stage %u/%zu  %s",
                      static_cast<unsigned>(static_cast<std::uint32_t>(model_->CurrentStage()) + 1),
                      MeshAssetModel::kStageCount,
                      MeshAssetModel::StageName(model_->CurrentStage()).data());
        lines_.stage = FitText(raw, 13, textW, std::span<char>(stageBuf_, sizeof(stageBuf_)));

        std::snprintf(raw, sizeof(raw), "sha256 %s", model_->Sha256Hex().c_str());
        lines_.hash = FitText(raw, 12, textW, std::span<char>(hashBuf_, sizeof(hashBuf_)));

        std::snprintf(raw, sizeof(raw), "%zu vertices / %zu triangles  %zu bytes",
                      model_->VertexCount(), model_->TriangleCount(), model_->FileByteCount());
        lines_.counts = FitText(raw, 13, textW, std::span<char>(countsBuf_, sizeof(countsBuf_)));

        std::snprintf(raw, sizeof(raw), "radius %.6f", static_cast<double>(model_->SphereRadius()));
        lines_.radius = FitText(raw, 13, textW, std::span<char>(radiusBuf_, sizeof(radiusBuf_)));

        overlayCount_ = MeshAssetOverlayRects(lines_, layout_, overlays_);
    }

    /// The rect `RefreshOverlays` declared for `name` this frame, or a shared
    /// zero rect when the name is absent (e.g. before the first frame).
    [[nodiscard]] const Rect& Overlay(std::string_view name) const {
        for (std::size_t i = 0; i < overlayCount_; ++i) {
            if (overlays_[i].name == name) return overlays_[i].rect;
        }
        static const Rect kNone{};
        return kNone;
    }

    void DrawBadge() const {
        // Every rect below comes from this frame's declaration -- the collision
        // test checks exactly the rectangles that are drawn here.
        const Rect& badgeBox = Overlay(kBadge);
        const Rectangle area{ badgeBox.x, badgeBox.y, badgeBox.w, badgeBox.h };
        DrawRectangleRec(area, Color{ 16, 19, 25, 225 });
        DrawRectangleLinesEx(area, 1.0f, Color{ 74, 84, 104, 255 });

        const bool match = model_->Sha256MatchesPin();
        const Color badge = match ? Color{ 96, 224, 148, 255 } : Color{ 250, 132, 118, 255 };
        const Rect& identity = Overlay(kBadgeIdentity);
        DrawText(lines_.identity.data(), static_cast<int>(identity.x), static_cast<int>(identity.y),
                 15, badge);

        const Rect& stage = Overlay(kBadgeStage);
        DrawText(lines_.stage.data(), static_cast<int>(stage.x), static_cast<int>(stage.y), 13,
                 Color{ 214, 220, 232, 255 });

        const Rect& hash = Overlay(kBadgeHash);
        DrawText(lines_.hash.data(), static_cast<int>(hash.x), static_cast<int>(hash.y), 12,
                 Color{ 160, 196, 226, 255 });

        const Rect& counts = Overlay(kBadgeCounts);
        DrawText(lines_.counts.data(), static_cast<int>(counts.x), static_cast<int>(counts.y), 13,
                 Color{ 214, 220, 232, 255 });

        const Rect& radius = Overlay(kBadgeRadius);
        DrawText(lines_.radius.data(), static_cast<int>(radius.x), static_cast<int>(radius.y), 13,
                 Color{ 214, 220, 232, 255 });
    }

    MeshAssetModel* model_ = nullptr;
    nosp::render::ModelHandle meshModel_{};
    OrbitCameraState orbit_{};
    Camera3D camera_{};
    HudLayout layout_{};
    int width_ = 1280;
    int height_ = 720;

    // -- per-frame overlay state: fixed buffers only, zero allocation ----------
    MeshAssetBadgeLines lines_{};
    char identityBuf_[256]{};
    char stageBuf_[256]{};
    char hashBuf_[256]{};
    char countsBuf_[256]{};
    char radiusBuf_[256]{};
    std::array<NamedRect, kExampleOverlayCapacity> overlays_{};
    std::size_t overlayCount_ = 0;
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
