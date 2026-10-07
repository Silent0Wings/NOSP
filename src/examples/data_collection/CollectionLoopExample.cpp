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
#include <cmath>
#include <cstddef>
#include <cstdio>
#include <span>

using nosp::render::example::BuildTriangleModel;
using nosp::render::example::ClampInto;
using nosp::render::example::CollectionLoopModel;
using nosp::render::example::CollectionLoopOverlayRects;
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
using nosp::render::example::NamedRect;
using nosp::render::example::NarrationSink;
using nosp::render::example::OrbitCameraState;
using nosp::render::example::Rect;
using nosp::render::example::StepPlayer;

namespace {

void DrawRecordPanel(const CollectionLoopModel& model, Rectangle area) {
    DrawRectangleRec(area, Color{ 14, 16, 22, 228 });
    DrawRectangleLinesEx(area, 1.0f, Color{ 80, 92, 112, 255 });

    char line[220];
    char fitted[220];
    const float maxW = std::max(0.0f, area.width - 20.0f);
    int y = static_cast<int>(area.y) + 8;
    const auto row = [&](Color color, const char* format, auto... args) {
        std::snprintf(line, sizeof(line), format, args...);
        const std::string_view t =
            FitText(line, 14, maxW, std::span<char>(fitted, sizeof(fitted)));
        DrawText(t.data(), static_cast<int>(area.x) + 10, y, 14, color);
        y += 18;
    };

    row(Color{ 150, 200, 255, 255 }, "pose %zu/%zu   sub-step %zu/%zu",
        model.PoseIndex() + 1, model.PoseCount(), model.SubStepIndex() + 1,
        CollectionLoopModel::kSubStepsPerPose);
    row(Color{ 214, 220, 232, 255 }, "rays          %zu", model.CurrentRayCount());
    row(Color{ 214, 220, 232, 255 }, "sah baseline  %.3f",
        static_cast<double>(model.PoseSahCost(model.PoseIndex())));
    row(Color{ 214, 220, 232, 255 }, "candidates    %zu / %zu valid",
        model.PoseValidCandidates(model.PoseIndex()), model.PoseCandidateCount());

    if (const nosp::spatial::DatasetRecord* live = model.LiveRecord(model.PoseIndex())) {
        row(Color{ 214, 220, 232, 255 }, "record axis %u  t %.4f  best %.4f", live->bestAxis,
            static_cast<double>(live->bestT), static_cast<double>(live->bestCost));
        row(Color{ 214, 220, 232, 255 }, "record sah %.4f  headroom %.2f%%  nearTie %u",
            static_cast<double>(live->sahCost), static_cast<double>(live->headroomPct),
            static_cast<unsigned>(live->nearTie));
    } else {
        row(Color{ 150, 156, 170, 255 }, "record        (fields not written yet)");
    }

    row(model.RecordsIdentical() == model.RecordsCompared() ? Color{ 130, 235, 160, 255 }
                                                            : Color{ 255, 120, 120, 255 },
        "live == collector: %zu/%zu byte-identical", model.RecordsIdentical(),
        model.RecordsCompared());
    row(model.CrcComplete() && model.CrcMatchesFile() ? Color{ 130, 235, 160, 255 }
                                                      : Color{ 214, 220, 232, 255 },
        "running CRC 0x%08X   file 0x%08X", model.RunningCrc(), model.FilePayloadCrc());
    row(Color{ 214, 220, 232, 255 }, "pose reconstruction error %.3g",
        static_cast<double>(model.MaxReconstructionError()));
    row(Color{ 150, 156, 170, 255 }, "%s", model.ReplayDatasetStatus().c_str());
    row(Color{ 150, 156, 170, 255 }, "written by BatchDataCollector::Collect -> %s",
        model.OutputPath().c_str());
}

/// One row of per-pose parity badges (the replay-mode badge strip).
void DrawParityBadges(const CollectionLoopModel& model, float x, float y) {
    DrawText("parity", static_cast<int>(x), static_cast<int>(y), 13,
             Color{ 150, 200, 255, 255 });
    const float size = 18.0f;
    for (std::size_t p = 0; p < model.PoseCount(); ++p) {
        const Rectangle cell{ x + 60.0f + static_cast<float>(p) * (size + 4.0f), y, size, size };
        Color fill = Color{ 40, 44, 54, 255 };
        if (model.PoseAssembled(p)) {
            fill = model.PoseByteIdentical(p) ? Color{ 60, 170, 100, 255 }
                                              : Color{ 190, 60, 60, 255 };
        }
        if (p == model.PoseIndex()) {
            DrawRectangleLinesEx(Rectangle{ cell.x - 2.0f, cell.y - 2.0f, cell.width + 4.0f,
                                            cell.height + 4.0f },
                                 2.0f, Color{ 255, 226, 120, 255 });
        }
        DrawRectangleRec(cell, fill);
        char index[8];
        std::snprintf(index, sizeof(index), "%zu", p);
        DrawText(index, static_cast<int>(cell.x + 5.0f), static_cast<int>(cell.y + 2.0f), 13,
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
        return CollectionLoopOverlayRects(model_->PoseCount(), layout, out);
    }

    void Draw(const IStepModel&, const StepPlayer&, const NarrationSink&,
              const InvariantRegistry&) override {
        if (!IsWindowReady()) return;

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

        // The current pose's rays: drawn sparsely (every 64th of the 64x64 grid)
        // so the fan stays readable.
        const Ray* rays = model_->CurrentRays().data();
        const std::size_t rayCount = model_->CurrentRays().size();
        const float rayLength = 3.0f * nosp::render::example::BoxRadius(model_->SplitBox());
        const Color rayColor{ 90, 200, 220, 70 };
        for (std::size_t r = 0; r < rayCount; r += 64) {
            const Ray& ray = rays[r];
            DrawLine3D(ray.position,
                       Vector3{ ray.position.x + ray.direction.x * rayLength,
                                ray.position.y + ray.direction.y * rayLength,
                                ray.position.z + ray.direction.z * rayLength },
                       rayColor);
        }
        EndMode3D();

        const Rect scene = Inset(layout_.sceneRect, 8.0f);
        const Rect record = ClampInto(Rect{ scene.x, scene.y, 520.0f, 208.0f }, scene);
        DrawRecordPanel(*model_, Rectangle{ record.x, record.y, record.w, record.h });
        DrawParityBadges(*model_, layout_.bottomCentre.x + 4.0f, layout_.bottomCentre.y + 6.0f);
    }

    void OnShutdown() override { meshModel_.Reset(); }

private:
    CollectionLoopModel* model_ = nullptr;
    nosp::render::ModelHandle meshModel_{};
    OrbitCameraState orbit_{};
    Camera3D camera_{};
    HudLayout layout_{};
    int width_ = 1280;
    int height_ = 720;
};

int main(int argc, char** argv) {
    CollectionLoopModel model;
    CollectionLoopView view(model);

    ExampleShellConfig config{};
    config.title = "NOSP E06 -- Collection Loop (live vs BatchDataCollector)";
    config.exampleId = "collection_loop";

    return ExampleShell::Run(argc, argv, model, view, config, &model);
}
