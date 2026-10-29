// E06 -- nosp_ex_collection_loop: the training dataset being written.
//
// The view half. For each of 8 camera poses the collector (1) shoots the ray
// grid, (2) measures the plain SAH cost, (3) scores every candidate plane and
// (4) writes one RECORD; this view shows that as a table filling in, row by row,
// with every record proven byte-identical to the file the real collector wrote.
//
//   * 3D: the bunny, the 8 cameras on their sphere (green = record written,
//     yellow = being collected, grey = not yet) with the current camera's
//     viewing pyramid, and -- once its planes are scored -- the winning plane in
//     green;
//   * the panel: what is happening now in words, the dataset table, and the
//     proof in plain words.
//
// Redesigned 2026-10-17: the owner found the old view (an 8x8 ray fan, a panel
// of hex CRCs and a strip of numbered squares) "very confusing ... nothing is
// readable". Every number still comes from the model and the real collector.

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
#include <string>
#include <string_view>
#include <vector>

using nosp::render::example::Box3;
using nosp::render::example::BuildTriangleModel;
using nosp::render::example::CollectionLoopGeometry;
using nosp::render::example::CollectionLoopLines;
using nosp::render::example::CollectionLoopModel;
using nosp::render::example::CollectionLoopOverlayRects;
using nosp::render::example::CollectionLoopTable;
using nosp::render::example::ComputeHudLayout;
using nosp::render::example::DrawPlaneQuad;
using nosp::render::example::ExampleShell;
using nosp::render::example::ExampleShellConfig;
using nosp::render::example::FitOrbitToBox;
using nosp::render::example::FitText;
using nosp::render::example::HandleMouseOrbit;
using nosp::render::example::HudLayout;
using nosp::render::example::InvariantRegistry;
using nosp::render::example::IStepModel;
using nosp::render::example::IStepView;
using nosp::render::example::kCollectionLoopColumns;
using nosp::render::example::kCollectionLoopTableRows;
using nosp::render::example::kExampleOverlayCapacity;
using nosp::render::example::NamedRect;
using nosp::render::example::NarrationSink;
using nosp::render::example::OrbitCameraState;
using nosp::render::example::Rect;
using nosp::render::example::StepPlayer;

namespace collection_loop_overlay = nosp::render::example::collection_loop_overlay;

namespace {

using M = CollectionLoopModel;
static_assert(M::kPoseCount == kCollectionLoopTableRows, "one table row per pose");

constexpr std::size_t kLineChars = 160;
constexpr std::size_t kCellChars = 32;

struct Line {
    std::array<char, kLineChars> raw{};
    std::array<char, kLineChars> fitted{};
};
struct Cell {
    std::array<char, kCellChars> raw{};
    std::array<char, kCellChars> fitted{};
};

/// Every string of one frame, fixed-size (the per-frame path never allocates).
struct OverlayText {
    Line progress{};
    Line result{};
    Line proof{};
    Line proof2{};
    std::array<Cell, kCollectionLoopColumns> header{};
    std::array<std::array<Cell, kCollectionLoopColumns>, kCollectionLoopTableRows> cells{};
    std::array<Color, kCollectionLoopTableRows> rowColor{};
    Color progressColor{};
    Color proofColor{};
    Color proof2Color{};
};

constexpr Color kText{ 220, 226, 238, 255 };
constexpr Color kDim{ 120, 126, 140, 255 };
constexpr Color kGood{ 130, 235, 160, 255 };
constexpr Color kBad{ 255, 120, 120, 255 };
constexpr Color kNow{ 255, 226, 120, 255 };

template <typename... Args>
std::string_view Fit(std::array<char, kLineChars>& raw, std::array<char, kLineChars>& fitted,
                     float width, int font, const char* format, Args... args) {
    std::snprintf(raw.data(), raw.size(), format, args...);
    return FitText(std::string_view(raw.data()), font, width,
                   std::span<char>(fitted.data(), fitted.size()));
}

template <typename... Args>
std::string_view FitCell(Cell& cell, float width, const char* format, Args... args) {
    std::snprintf(cell.raw.data(), cell.raw.size(), format, args...);
    return FitText(std::string_view(cell.raw.data()), 13, std::max(0.0f, width - 6.0f),
                   std::span<char>(cell.fitted.data(), cell.fitted.size()));
}

constexpr const char* kStepWords[M::kSubStepsPerPose] = {
    "shoot the 64x64 rays", "measure the plain SAH cost", "score every candidate plane",
    "write the record"
};

/// Format and fit every string of the frame. Split out because a string's
/// FITTED extent is overlay geometry: the rects are declared from these, and
/// Draw then draws exactly them.
[[nodiscard]] CollectionLoopLines FitAll(const M& model, const HudLayout& layout,
                                         OverlayText& t) {
    CollectionLoopLines lines{};
    const CollectionLoopGeometry g = CollectionLoopTable(layout);
    const std::size_t pose = model.PoseIndex();
    const std::size_t sub = std::min(model.SubStepIndex(), M::kSubStepsPerPose - 1);
    const bool allWritten = model.PosesCompleted() == M::kPoseCount;

    // What is happening now, in words.
    if (allWritten) {
        lines.progress = Fit(t.progress.raw, t.progress.fitted, g.textW, 14,
                             "done: all %zu records written to the dataset file", M::kPoseCount);
        t.progressColor = kGood;
    } else {
        lines.progress = Fit(t.progress.raw, t.progress.fitted, g.textW, 14,
                             "camera %zu of %zu, step %zu of 4: %s", pose + 1, M::kPoseCount,
                             sub + 1, kStepWords[sub]);
        t.progressColor = kNow;
    }

    // The results of the steps done so far for this camera.
    char sah[32] = "-";
    char valid[32] = "-";
    if (sub >= M::kSubSahBaseline) {
        std::snprintf(sah, sizeof(sah), "%.0f", static_cast<double>(model.PoseSahCost(pose)));
    }
    if (sub >= M::kSubCandidates) {
        std::snprintf(valid, sizeof(valid), "%zu/%zu", model.PoseValidCandidates(pose),
                      model.PoseScoredCandidates());
    }
    lines.result = Fit(t.result.raw, t.result.fitted, g.textW, 13,
                       "SAH %s | valid planes %s | record %s", sah, valid,
                       model.PoseWritten(pose) ? "written" : "not yet");

    // The table header.
    constexpr const char* kHeads[kCollectionLoopColumns] = { "#",    "camera", "SAH",  "best plane",
                                                             "cost", "saving", "dep", "file" };
    for (std::size_t c = 0; c < kCollectionLoopColumns; ++c) {
        lines.header[c] = FitCell(t.header[c], g.colW[c], "%s", kHeads[c]);
    }

    // One row per camera.
    for (std::size_t r = 0; r < kCollectionLoopTableRows; ++r) {
        auto& cells = t.cells[r];
        auto& out = lines.cells[r];
        const nosp::camera::OrbitPose& p = model.Pose(r);
        out[0] = FitCell(cells[0], g.colW[0], "%zu", r + 1);
        out[1] = FitCell(cells[1], g.colW[1], "%.0f/%.0f", static_cast<double>(p.azimuthDeg),
                         static_cast<double>(p.elevationDeg));
        if (const nosp::spatial::DatasetRecord* rec = model.LiveRecord(r)) {
            const double saving = static_cast<double>(rec->headroomPct);
            out[2] = FitCell(cells[2], g.colW[2], "%.0f", static_cast<double>(rec->sahCost));
            // "Y 0.22" (axis, offset t): "axis Y t=0.22" was cut to "axis Y t=..."
            out[3] = FitCell(cells[3], g.colW[3], "%c %.2f", "XYZ"[rec->bestAxis % 3],
                             static_cast<double>(rec->bestT));
            out[4] = FitCell(cells[4], g.colW[4], "%.0f", static_cast<double>(rec->bestCost));
            out[5] = FitCell(cells[5], g.colW[5], "%.1f%%", saving);
            // "dep" / "axi" / "tie" / "n/a": does the view-depth family beat the axis plane?
            const std::string_view depth = M::DepthVerdict(*rec);
            out[6] = FitCell(cells[6], g.colW[6], "%.*s", static_cast<int>(depth.size()), depth.data());
            out[7] = FitCell(cells[7], g.colW[7], "%s", model.PoseByteIdentical(r) ? "same" : "DIFF");
            t.rowColor[r] = model.PoseByteIdentical(r) ? kText : kBad;
        } else if (r == pose) {
            // Being collected: whatever this step has produced so far.
            int axis = 0;
            float bt = 0.0f;
            float bc = 0.0f;
            const bool best = model.PoseBest(r, axis, bt, bc);
            out[2] = (sub >= M::kSubSahBaseline)
                         ? FitCell(cells[2], g.colW[2], "%.0f",
                                   static_cast<double>(model.PoseSahCost(r)))
                         : FitCell(cells[2], g.colW[2], "...");
            out[3] = best ? FitCell(cells[3], g.colW[3], "%c %.2f", "XYZ"[axis % 3],
                                    static_cast<double>(bt))
                          : FitCell(cells[3], g.colW[3], "...");
            out[4] = best ? FitCell(cells[4], g.colW[4], "%.0f", static_cast<double>(bc))
                          : FitCell(cells[4], g.colW[4], "...");
            out[5] = FitCell(cells[5], g.colW[5], "...");
            out[6] = FitCell(cells[6], g.colW[6], "...");
            out[7] = FitCell(cells[7], g.colW[7], "...");
            t.rowColor[r] = kNow;
        } else {
            for (std::size_t c = 2; c < kCollectionLoopColumns; ++c) {
                out[c] = FitCell(cells[c], g.colW[c], "-");
            }
            t.rowColor[r] = kDim;
        }
    }

    // The proof, in plain words.
    const bool same = model.RecordsIdentical() == model.RecordsCompared();
    lines.proof = Fit(t.proof.raw, t.proof.fitted, g.textW, 13,
                      "records identical to the collector's file: %zu of %zu %s",
                      model.RecordsIdentical(), model.RecordsCompared(), same ? "(ok)" : "(DIFF)");
    t.proofColor = same ? kGood : kBad;
    if (allWritten) {
        const bool crc = model.CrcComplete() && model.CrcMatchesFile();
        lines.proof2 = Fit(t.proof2.raw, t.proof2.fitted, g.textW, 13,
                           crc ? "dataset complete: checksum matches the file (ok)"
                               : "dataset complete: checksum DIFFERS from the file");
        t.proof2Color = crc ? kGood : kBad;
    } else {
        lines.proof2 = Fit(t.proof2.raw, t.proof2.fitted, g.textW, 13,
                           "file checksum: checked once all %zu records are written",
                           M::kPoseCount);
        t.proof2Color = kDim;
    }
    return lines;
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
        return CollectionLoopOverlayRects(FitAll(*model_, layout, text_), layout, out);
    }

    void Draw(const IStepModel&, const StepPlayer&, const NarrationSink&,
              const InvariantRegistry&) override {
        if (!IsWindowReady()) return;
        lines_ = FitAll(*model_, layout_, text_);
        overlayCount_ = CollectionLoopOverlayRects(lines_, layout_, overlays_);

        if (!meshModel_.Valid()) {
            meshModel_ = BuildTriangleModel(model_->Triangles(), Color{ 150, 172, 205, 200 });
            // Frame the whole camera sphere, not just the bunny: the cameras are
            // the subject of this stage.
            Box3 box = model_->SplitBox();
            for (std::size_t p = 0; p < model_->PoseCount(); ++p) {
                const Vector3 q = model_->Pose(p).position;
                box.min.x = std::min(box.min.x, q.x);
                box.min.y = std::min(box.min.y, q.y);
                box.min.z = std::min(box.min.z, q.z);
                box.max.x = std::max(box.max.x, q.x);
                box.max.y = std::max(box.max.y, q.y);
                box.max.z = std::max(box.max.z, q.z);
            }
            FitOrbitToBox(orbit_, box, 1.15f);
            nosp::render::example::ApplyOrbitCamera(orbit_, camera_);
        }
        if (HandleMouseOrbit(orbit_)) {
            nosp::render::example::ApplyOrbitCamera(orbit_, camera_);
        }

        Draw3D();

        const nosp::render::example::HudScaleScope hudScale(layout_.scale);
        DrawPanel();
    }

    void OnShutdown() override { meshModel_.Reset(); }

private:
    void Draw3D() {
        const float boxRadius = nosp::render::example::BoxRadius(model_->SplitBox());
        BeginMode3D(camera_);
        DrawGrid(12, 0.25f);
        if (meshModel_.Valid()) {
            DrawModel(meshModel_.Get(), Vector3{ 0.0f, 0.0f, 0.0f }, 1.0f, WHITE);
        }

        // The 8 cameras: green = record written, yellow = being collected,
        // grey = not reached yet. A faint line from each to the bunny.
        const std::size_t current = model_->PoseIndex();
        const Vector3 center{ 0.5f * (model_->SplitBox().min.x + model_->SplitBox().max.x),
                              0.5f * (model_->SplitBox().min.y + model_->SplitBox().max.y),
                              0.5f * (model_->SplitBox().min.z + model_->SplitBox().max.z) };
        for (std::size_t p = 0; p < model_->PoseCount(); ++p) {
            const Vector3 q = model_->Pose(p).position;
            Color color{ 110, 116, 130, 255 };
            float size = 0.06f;
            if (model_->PoseWritten(p)) color = Color{ 90, 230, 140, 255 };
            if (p == current && !model_->PoseWritten(p)) {
                color = Color{ 255, 226, 120, 255 };
                size = 0.09f;
            }
            DrawSphere(q, size * boxRadius, color);
            DrawLine3D(q, center, Color{ color.r, color.g, color.b, 60 });
        }

        // The current camera's viewing pyramid.
        nosp::render::example::DrawFrustumWireframe(model_->PoseCamera(current), 1.0f,
                                                    0.05f * boxRadius, 1.2f * boxRadius,
                                                    Color{ 255, 226, 120, 170 });

        // Once this camera's planes are scored: the winning plane, in green.
        int axis = 0;
        float t = 0.0f;
        float cost = 0.0f;
        if (model_->PoseBest(current, axis, t, cost)) {
            const auto plane = nosp::spatial::SplitPlane::AxisAligned(axis, model_->Bounds(), t);
            nosp::render::example::Plane3 p{};
            p.normal = nosp::render::example::Vec3{ plane.normal.x, plane.normal.y, plane.normal.z };
            p.d = plane.d;
            DrawPlaneQuad(p, model_->SplitBox(), Color{ 90, 255, 140, 255 }, 3.0f);
        }
        EndMode3D();
    }

    void DrawPanel() {
        namespace o = collection_loop_overlay;
        const CollectionLoopGeometry g = CollectionLoopTable(layout_);
        const Rect panel = Overlay(o::kPanel);
        DrawRectangleRec(Rectangle{ panel.x, panel.y, panel.w, panel.h }, Color{ 14, 16, 22, 235 });
        DrawRectangleLinesEx(Rectangle{ panel.x, panel.y, panel.w, panel.h }, 1.0f,
                             Color{ 80, 92, 112, 255 });

        const Rect progress = Overlay(o::kProgress);
        DrawText(lines_.progress.data(), static_cast<int>(progress.x), static_cast<int>(progress.y),
                 14, text_.progressColor);
        const Rect result = Overlay(o::kResult);
        DrawText(lines_.result.data(), static_cast<int>(result.x), static_cast<int>(result.y), 13,
                 kText);

        // Header row with a rule under it.
        const Rect header = Overlay(o::kHeader);
        for (std::size_t c = 0; c < kCollectionLoopColumns; ++c) {
            DrawText(lines_.header[c].data(), static_cast<int>(g.colX[c]),
                     static_cast<int>(header.y + 2.0f), 13, Color{ 150, 200, 255, 255 });
        }
        DrawLine(static_cast<int>(header.x), static_cast<int>(header.y + header.h - 1.0f),
                 static_cast<int>(header.x + header.w), static_cast<int>(header.y + header.h - 1.0f),
                 Color{ 80, 92, 112, 255 });

        // The rows; the one being collected is highlighted.
        const std::size_t current = model_->PoseIndex();
        for (std::size_t r = 0; r < kCollectionLoopTableRows; ++r) {
            const Rect row = Overlay(o::kRowNames[r]);
            if (r == current && !model_->PoseWritten(r)) {
                DrawRectangleRec(Rectangle{ row.x - 4.0f, row.y, row.w + 8.0f, row.h },
                                 Color{ 70, 62, 30, 200 });
            }
            for (std::size_t c = 0; c < kCollectionLoopColumns; ++c) {
                DrawText(lines_.cells[r][c].data(), static_cast<int>(g.colX[c]),
                         static_cast<int>(row.y + 2.0f), 13, text_.rowColor[r]);
            }
        }

        const Rect proof = Overlay(o::kProof);
        DrawText(lines_.proof.data(), static_cast<int>(proof.x), static_cast<int>(proof.y), 13,
                 text_.proofColor);
        const Rect proof2 = Overlay(o::kProof2);
        DrawText(lines_.proof2.data(), static_cast<int>(proof2.x), static_cast<int>(proof2.y), 13,
                 text_.proof2Color);
    }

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

    std::array<NamedRect, kExampleOverlayCapacity> overlays_{};
    std::size_t overlayCount_ = 0;
    CollectionLoopLines lines_{};
    /// `mutable`: the const `OverlayRects` fits the same strings to publish the
    /// same geometry; scratch, never observable state.
    mutable OverlayText text_{};
};

int main(int argc, char** argv) {
    CollectionLoopModel model;
    CollectionLoopView view(model);

    // `--dataset PATH` belongs to this example (the framework CLI rejects unknown
    // flags, so it is consumed here, as E09's --run-dir is): replay THIS .nospds
    // instead of the default. A missing / unreadable / CRC-bad file exits 2.
    std::vector<char*> forwarded;
    forwarded.reserve(static_cast<std::size_t>(argc));
    for (int i = 0; i < argc; ++i) {
        const std::string_view argument = argv[i];
        if (argument == "--dataset") {
            if (i + 1 >= argc) {
                std::fprintf(stderr, "collection_loop: --dataset needs a PATH\n");
                return ExampleShell::kExitBadCli;
            }
            model.SetDatasetOverride(argv[++i]);
            continue;
        }
        if (argument.rfind("--dataset=", 0) == 0) {
            model.SetDatasetOverride(std::string(argument.substr(std::string_view("--dataset=").size())));
            continue;
        }
        forwarded.push_back(argv[i]);
    }

    ExampleShellConfig config{};
    config.title = "NOSP E06 -- Writing the Training Dataset, One Camera at a Time";
    config.exampleId = "collection_loop";

    return ExampleShell::Run(static_cast<int>(forwarded.size()), forwarded.data(), model, view,
                             config, &model);
}
