// E07 -- nosp_ex_split_gallery: which kind of split plane is cheapest?
//
// The view half of the example. It draws what the model computed -- it never
// computes a cost itself.
//
// Level 1/2 "families" (redesigned 2026-10-17, the main view): one step per
// camera. The 3D view draws the best plane of each of the 5 split families
// (axis, view_depth, camera_frame, free_oriented, pca) in its own colour; the
// cheapest one is filled. The family table at the bottom of the scene column
// says, for this camera, how much cheaper each family's best plane is than the
// SAH tree (a bar per family), which family won, and -- over the cameras so
// far -- how often each family won and its average saving. The last camera's
// table ends with the verdict over all 16 cameras. A family without a valid
// plane is shown as unavailable, never with a substitute cost.
//
// Level 2/2 "candidates" (the detail): one step per camera; the camera's
// genuine candidates (153 axis + 19 view-depth) ranked by the cost the real
// evaluator produced, the view-depth forward slide, and a scrubber (',' / '.')
// that slides the selected candidate's plane through the mesh with the
// triangles tinted by side.

#include "nosp/render/example/ExampleShell.hpp"
#include "nosp/render/example/OverlayLayout.hpp"
#include "nosp/render/example/SceneDraw.hpp"
#include "nosp/render/example/models/SplitGalleryModel.hpp"

#include <algorithm>
#include <array>
#include <cmath>
#include <cstddef>
#include <cstdio>
#include <initializer_list>
#include <span>
#include <string_view>
#include <vector>

using nosp::render::example::ApplyOrbitCamera;
using nosp::render::example::Box3;
using nosp::render::example::BuildSideColoredModel;
using nosp::render::example::BuildTriangleModel;
using nosp::render::example::ComputeHudLayout;
using nosp::render::example::DrawChildBoxes;
using nosp::render::example::DrawFrustumWireframe;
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
using nosp::render::example::NamedRect;
using nosp::render::example::NarrationSink;
using nosp::render::example::OrbitCameraState;
using nosp::render::example::Plane3;
using nosp::render::example::Rect;
using nosp::render::example::SplitGalleryModel;
using nosp::render::example::SplitGalleryFamilyGeometry;
using nosp::render::example::SplitGalleryFamilyOverlayRects;
using nosp::render::example::SplitGalleryFamilyTable;
using nosp::render::example::SplitGalleryFamilyTableLines;
using nosp::render::example::SplitGalleryForwardSlideBox;
using nosp::render::example::SplitGalleryForwardSlideLines;
using nosp::render::example::SplitGalleryRankingBox;
using nosp::render::example::SplitGalleryRowsFit;
using nosp::render::example::SplitGalleryOverlayRects;
using nosp::render::example::SplitGalleryRankingLines;
using nosp::render::example::kSplitGalleryBarColumn;
using nosp::render::example::kSplitGalleryFamilyColumns;
using nosp::render::example::kSplitGalleryFamilyRows;
using nosp::render::example::kSplitGalleryOverlayCapacity;
using nosp::render::example::StepPlayer;
using nosp::render::example::TextWidthUpperBound;
using nosp::render::example::ToBoundingBox;

namespace {

/// "axis X" / "axis Y" / "axis Z" / "view-depth" (the ranking used to say just
/// "axis", not which one).
const char* CandidateKind(const nosp::render::example::SplitGalleryModel& model,
                          std::size_t candidate) {
    if (model.CandidateIsDepth(candidate)) return "view-depth";
    switch (model.CandidateAxis(candidate)) {
        case 0: return "axis X";
        case 1: return "axis Y";
        default: return "axis Z";
    }
}

constexpr std::size_t kRankingRows = 14;
constexpr std::size_t kDepthRows = 19;

/// One colour per family id (axis, view_depth, camera_frame, free_oriented,
/// pca): the plane in 3D, the swatch and the bar share it.
constexpr std::array<Color, SplitGalleryModel::kSplitFamilyCount> kFamilyColors = {
    Color{ 255, 226, 120, 255 }, Color{ 90, 210, 240, 255 }, Color{ 230, 110, 220, 255 },
    Color{ 100, 235, 140, 255 }, Color{ 255, 150, 70, 255 },
};

/// The first of `options` that fits `maxWidth` whole, else the last one
/// fitted (ellipsised): a long line at 1280 px, a short one at 960.
std::string_view FitFirst(std::initializer_list<std::string_view> options, int fontSize, float maxWidth,
                          std::span<char> out) {
    for (const std::string_view o : options) {
        if (TextWidthUpperBound(o, fontSize) <= maxWidth) return FitText(o, fontSize, maxWidth, out);
    }
    return FitText(*(options.end() - 1), fontSize, maxWidth, out);
}

Color WithAlpha(Color c, unsigned char a) {
    c.a = a;
    return c;
}

/// The bar scale of one camera: the largest |saving| of its valid tiles,
/// rounded up to 0.1 % (at least 0.1 %), so the longest bar nearly fills its
/// half of the column.
double BarRangePct(const SplitGalleryModel& model) {
    double r = 0.0;
    for (const auto& t : model.Tiles()) {
        if (t.valid) r = std::max(r, std::fabs(model.TileSavingPct(t)));
    }
    return std::max(0.1, std::ceil(r * 10.0) / 10.0);
}

/// The candidate ranking bar: the real costs of the current camera's candidates,
/// ascending. `scrub` is the selected candidate.
void DrawRankingBar(Rectangle area, const SplitGalleryRankingLines& lines,
                    std::span<const std::size_t> rowCandidates, std::size_t scrub) {
    DrawRectangleRec(area, Color{ 14, 16, 22, 225 });
    DrawRectangleLinesEx(area, 1.0f, Color{ 80, 92, 112, 255 });
    DrawText(lines.title.data(), static_cast<int>(area.x + 8.0f), static_cast<int>(area.y + 4.0f), 13,
             Color{ 150, 200, 255, 255 });
    for (std::size_t i = 0; i < lines.rows.size(); ++i) {
        const bool selected = rowCandidates[i] == scrub;
        DrawText(lines.rows[i].data(), static_cast<int>(area.x + 8.0f),
                 static_cast<int>(area.y + nosp::render::example::kSplitGalleryFirstRowY +
                                  nosp::render::example::kSplitGalleryRowPitch * static_cast<float>(i)),
                 12, selected ? Color{ 255, 226, 120, 255 } : Color{ 205, 212, 226, 255 });
    }
}

/// The forward-slide panel: the view-depth family's slider values and costs, so
/// the split can be watched sliding away from the camera.
void DrawForwardSlidePanel(Rectangle area, const SplitGalleryForwardSlideLines& lines,
                           std::span<const std::size_t> rowCandidates, std::size_t scrub) {
    DrawRectangleRec(area, Color{ 14, 16, 22, 225 });
    DrawRectangleLinesEx(area, 1.0f, Color{ 80, 92, 112, 255 });
    DrawText(lines.title.data(), static_cast<int>(area.x + 8.0f), static_cast<int>(area.y + 4.0f), 13,
             Color{ 150, 200, 255, 255 });
    for (std::size_t i = 0; i < lines.rows.size(); ++i) {
        const bool selected = rowCandidates[i] == scrub;
        DrawText(lines.rows[i].data(), static_cast<int>(area.x + 8.0f),
                 static_cast<int>(area.y + nosp::render::example::kSplitGalleryFirstRowY +
                                  nosp::render::example::kSplitGalleryRowPitch * static_cast<float>(i)),
                 12, selected ? Color{ 255, 226, 120, 255 } : Color{ 205, 212, 226, 255 });
    }
}

class SplitGalleryView final : public IStepView {
public:
    explicit SplitGalleryView(SplitGalleryModel& model) : model_(&model) {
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
        // Forward to the shared overlay rects function of the current level.
        if (FamiliesLevel()) return SplitGalleryFamilyOverlayRects(familyLines_, footerText_, layout, out);
        return SplitGalleryOverlayRects(rankingLines_, forwardSlideLines_, footerText_, layout, out);
    }

    void Draw(const IStepModel&, const StepPlayer& player, const NarrationSink&,
              const InvariantRegistry&) override {
        if (!IsWindowReady()) return;

        RefreshOverlays();

        if (!meshModel_.Valid()) {
            meshModel_ = BuildTriangleModel(model_->Triangles(), Color{ 150, 172, 205, 255 });
            // Smaller and above the middle: the panels cover the bottom of the
            // window, and a low winning plane used to sit behind the table.
            FitOrbitToBox(orbit_, model_->SceneBox(), 2.3f);
            orbit_.target.y -= 0.12f * orbit_.distance;
            ApplyOrbitCamera(orbit_, camera_);
        }

        // The scrubber (level 2): ',' and '.' walk the ranking, so the user can
        // slide any candidate of the current camera without leaving the step.
        // `[` and `]` stay with the framework (they switch the step level).
        if (!FamiliesLevel() && player.StepCount() > 0) {
            if (IsKeyPressed(KEY_COMMA)) ScrubBy(-1);
            if (IsKeyPressed(KEY_PERIOD)) ScrubBy(+1);
        }

        if (HandleMouseOrbit(orbit_)) {
            ApplyOrbitCamera(orbit_, camera_);
        }

        const std::size_t scrub = model_->ScrubIndex();
        if (!FamiliesLevel() && (scrub != lastScrub_ || model_->PoseIndex() != lastScrubPose_ ||
                                 !sideModel_.Valid())) {
            lastScrub_ = scrub;
            lastScrubPose_ = model_->PoseIndex();
            currentPlane_ = model_->CandidatePlane3(scrub);
            sideModel_ = BuildSideColoredModel(model_->Triangles(), currentPlane_,
                                              Color{ 120, 200, 255, 255 },
                                              Color{ 255, 170, 110, 255 }, colorScratch_);
        }

        const float aspect = static_cast<float>(width_) / static_cast<float>(height_);
        constexpr float kNear = 0.05f;
        constexpr float kFar = 20.0f;
        const Box3 box = model_->SceneBox();

        BeginMode3D(camera_);
        DrawGrid(12, 0.25f);
        if (FamiliesLevel()) {
            if (meshModel_.Valid()) DrawModel(meshModel_.Get(), Vector3{ 0.0f, 0.0f, 0.0f }, 1.0f, WHITE);
            // Every family's best plane in its colour; the cheapest one filled.
            const std::size_t winner = WinnerTile();
            for (const auto& t : model_->Tiles()) {
                if (!t.valid || !t.planeOk || t.familyId == winner) continue;
                DrawPlaneQuad(SplitGalleryModel::TilePlane3(t), box, kFamilyColors[t.familyId], 2.0f);
            }
            if (winner < model_->Tiles().size() && model_->Tiles()[winner].planeOk) {
                const Color c = kFamilyColors[winner];
                DrawPlaneQuad(SplitGalleryModel::TilePlane3(model_->Tiles()[winner]), box, WithAlpha(c, 70),
                              c, 4.0f);
            }
        } else {
            if (sideModel_.Valid()) {
                DrawModel(sideModel_.Get(), Vector3{ 0.0f, 0.0f, 0.0f }, 1.0f, WHITE);
            } else if (meshModel_.Valid()) {
                DrawModel(meshModel_.Get(), Vector3{ 0.0f, 0.0f, 0.0f }, 1.0f, WHITE);
            }
            DrawPlaneQuad(currentPlane_, box, Color{ 255, 226, 120, 255 }, 2.0f);

            // The two children of the selected candidate, when it is axis-aligned.
            if (!model_->CandidateIsDepth(scrub)) {
                const int axis = model_->CandidateAxis(scrub);
                const float d = currentPlane_.d;
                Box3 lower = box;
                Box3 upper = box;
                switch (axis) {
                    case 0: lower.max.x = d; upper.min.x = d; break;
                    case 1: lower.max.y = d; upper.min.y = d; break;
                    default: lower.max.z = d; upper.min.z = d; break;
                }
                const BoundingBox children[2] = { ToBoundingBox(lower), ToBoundingBox(upper) };
                DrawChildBoxes(std::span<const BoundingBox>(children, 2),
                               Color{ 90, 220, 150, 255 });
            }
        }

        // The camera the step is about: a marker at its position and its
        // frustum, reaching just past the mesh (a 20-unit frustum ran its
        // edges across the whole window).
        const Camera3D& pose = model_->PoseCamera();
        const float dx = pose.target.x - pose.position.x;
        const float dy = pose.target.y - pose.position.y;
        const float dz = pose.target.z - pose.position.z;
        const float toTarget = std::sqrt(dx * dx + dy * dy + dz * dz);
        const float frustumFar = (toTarget > kNear) ? 1.5f * toTarget : kFar;
        DrawSphere(pose.position, 0.03f * toTarget, Color{ 120, 220, 190, 255 });
        DrawFrustumWireframe(pose, aspect, kNear, frustumFar, Color{ 120, 220, 190, 170 });
        EndMode3D();

        // HUD overlays are laid out in logical pixels; scale them to the window.
        const nosp::render::example::HudScaleScope hudScale(layout_.scale);

        if (FamiliesLevel()) {
            DrawFamilyTable();
        } else {
            const Rect& ranking = Overlay("e07.ranking");
            DrawRankingBar(Rectangle{ ranking.x, ranking.y, ranking.w, ranking.h }, rankingLines_,
                           std::span<const std::size_t>(rankingRowCandidates_.data(), rankingLines_.rows.size()),
                           scrub);
            const Rect& forward = Overlay("e07.forward-slide");
            DrawForwardSlidePanel(Rectangle{ forward.x, forward.y, forward.w, forward.h }, forwardSlideLines_,
                                  std::span<const std::size_t>(slideRowCandidates_.data(),
                                                               forwardSlideLines_.rows.size()),
                                  scrub);
        }

        const Rect& footer = Overlay("e07.footer");
        DrawText(footerText_.data(), static_cast<int>(footer.x),
                 static_cast<int>(footer.y), 13,
                 Color{ 200, 208, 224, 255 });
    }

    void OnShutdown() override {
        sideModel_.Reset();
        meshModel_.Reset();
    }

private:
    [[nodiscard]] bool FamiliesLevel() const noexcept {
        return model_->CurrentLevel() == SplitGalleryModel::kLevelFamilies;
    }

    /// The cheapest valid tile of this camera (ties: the lower family id, as
    /// the model ranks them), or the tile count when none is valid.
    [[nodiscard]] std::size_t WinnerTile() const noexcept {
        const auto ranking = model_->TileRanking();
        const auto tiles = model_->Tiles();
        if (ranking.empty() || !tiles[ranking[0]].valid) return tiles.size();
        return ranking[0];
    }

    /// The family table (level 1), drawn at the geometry it was declared with.
    void DrawFamilyTable() const {
        const SplitGalleryFamilyGeometry g = SplitGalleryFamilyTable(layout_);
        const auto tiles = model_->Tiles();
        const std::size_t winner = WinnerTile();
        const Color text{ 214, 220, 232, 255 };
        const Color dim{ 150, 160, 178, 255 };

        DrawRectangleRec(Rectangle{ g.panel.x, g.panel.y, g.panel.w, g.panel.h }, Color{ 14, 16, 22, 235 });
        DrawRectangleLinesEx(Rectangle{ g.panel.x, g.panel.y, g.panel.w, g.panel.h }, 1.0f,
                             Color{ 80, 92, 112, 255 });
        DrawText(familyLines_.title.data(), static_cast<int>(g.textX), static_cast<int>(g.titleY), 14,
                 Color{ 150, 200, 255, 255 });
        DrawText(familyLines_.legend.data(), static_cast<int>(g.textX), static_cast<int>(g.legendY), 12, dim);
        DrawText(familyLines_.legend2.data(), static_cast<int>(g.textX), static_cast<int>(g.legend2Y), 12, dim);

        // Header: the bar column's label is centred over its zero line.
        for (std::size_t c = 0; c < kSplitGalleryFamilyColumns; ++c) {
            const std::string_view h = familyLines_.header[c];
            if (h.empty()) continue;
            float x = g.colX[c];
            if (c == kSplitGalleryBarColumn) {
                x += std::max(0.0f, (g.colW[c] - static_cast<float>(MeasureText(h.data(), 12))) * 0.5f);
            }
            DrawText(h.data(), static_cast<int>(x), static_cast<int>(g.header.y + 3.0f), 12, dim);
        }
        DrawLine(static_cast<int>(g.header.x), static_cast<int>(g.header.y + g.header.h - 1.0f),
                 static_cast<int>(g.header.x + g.header.w), static_cast<int>(g.header.y + g.header.h - 1.0f),
                 Color{ 60, 70, 88, 255 });

        const double range = BarRangePct(*model_);
        const float barX = g.colX[kSplitGalleryBarColumn];
        const float barW = g.colW[kSplitGalleryBarColumn];
        const float zeroX = barX + barW * 0.5f;
        for (std::size_t r = 0; r < kSplitGalleryFamilyRows && r < tiles.size(); ++r) {
            const auto& t = tiles[r];
            const Rect& row = g.rows[r];
            const Color fc = kFamilyColors[r];
            if (r == winner) {
                DrawRectangleRec(Rectangle{ row.x, row.y, row.w, row.h }, WithAlpha(fc, 40));
            }
            // Swatch: the plane's colour in the 3D view.
            DrawRectangleRec(Rectangle{ g.colX[0] + 2.0f, row.y + 4.0f, std::min(12.0f, g.colW[0]), 12.0f },
                             t.valid ? fc : WithAlpha(fc, 80));
            const int ty = static_cast<int>(row.y + 3.0f);
            DrawText(familyLines_.cells[r][1].data(), static_cast<int>(g.colX[1]), ty, 13, t.valid ? text : dim);
            // Bar from the zero line: right = cheaper than SAH, left = dearer.
            DrawLine(static_cast<int>(zeroX), static_cast<int>(row.y + 1.0f), static_cast<int>(zeroX),
                     static_cast<int>(row.y + row.h - 1.0f), Color{ 120, 130, 150, 255 });
            if (t.valid) {
                const double s = model_->TileSavingPct(t);
                const float len = static_cast<float>(std::clamp(s / range, -1.0, 1.0)) * (barW * 0.5f - 2.0f);
                const float x0 = (len >= 0.0f) ? zeroX : zeroX + len;
                DrawRectangleRec(Rectangle{ x0, row.y + 5.0f, std::fabs(len), 10.0f }, fc);
            }
            const Color savingColor = !t.valid ? dim
                                      : (model_->TileSavingPct(t) >= 0.0) ? Color{ 140, 230, 150, 255 }
                                                                          : Color{ 240, 140, 130, 255 };
            DrawText(familyLines_.cells[r][3].data(), static_cast<int>(g.colX[3]), ty, 13, savingColor);
            DrawText(familyLines_.cells[r][4].data(), static_cast<int>(g.colX[4]), ty, 13, text);
            DrawText(familyLines_.cells[r][5].data(), static_cast<int>(g.colX[5]), ty, 13, text);
            DrawText(familyLines_.cells[r][6].data(), static_cast<int>(g.colX[6]), ty, 13, text);
        }

        const Color winColor = (winner < kFamilyColors.size()) ? kFamilyColors[winner] : text;
        DrawText(familyLines_.winner.data(), static_cast<int>(g.textX), static_cast<int>(g.winnerY), 13, winColor);
        const bool last = model_->PoseIndex() + 1 == model_->PoseCount();
        const Color verdict = last ? Color{ 255, 236, 160, 255 } : text;
        DrawText(familyLines_.conclusion.data(), static_cast<int>(g.textX), static_cast<int>(g.conclusionY), 13,
                 verdict);
        DrawText(familyLines_.conclusion2.data(), static_cast<int>(g.textX), static_cast<int>(g.conclusion2Y), 13,
                 verdict);
    }

    void RefreshFamilyLines() {
        const SplitGalleryFamilyGeometry g = SplitGalleryFamilyTable(layout_);
        const auto tiles = model_->Tiles();
        const auto& sb = model_->Scoreboard();
        const std::size_t cam = model_->PoseIndex() + 1;
        const std::size_t cams = model_->PoseCount();
        const bool last = cam == cams;
        char raw[200];
        char shortRaw[200];

        const double height = std::fabs(static_cast<double>(model_->PoseElevationDeg()));
        const char* side = model_->PoseElevationDeg() >= 0.0f ? "above" : "below";
        std::snprintf(raw, sizeof(raw), "camera %zu/%zu, %.0f deg %s: which cut is cheapest?", cam, cams, height,
                      side);
        std::snprintf(shortRaw, sizeof(shortRaw), "camera %zu/%zu, %.0f deg %s the mesh", cam, cams, height, side);
        familyLines_.title = FitFirst({ raw, shortRaw }, 14, g.textW, std::span<char>(titleBuf_));
        familyLines_.legend = FitFirst({ "bars = this camera: best plane vs the SAH tree", "bars: best plane vs SAH tree" },
                                       12, g.textW, std::span<char>(legendBuf_));
        std::snprintf(raw, sizeof(raw), "wins, ties, avg = cameras 1..%zu; colours = planes in 3D", cam);
        std::snprintf(shortRaw, sizeof(shortRaw), "wins/ties/avg: cameras 1..%zu; colour = 3D plane", cam);
        familyLines_.legend2 = FitFirst({ raw, shortRaw }, 12, g.textW, std::span<char>(legend2Buf_));

        static constexpr std::array<const char*, kSplitGalleryFamilyColumns> kHeader = {
            "", "family", "dearer | cheaper", "saving", "wins", "tie", "avg"
        };
        for (std::size_t c = 0; c < kSplitGalleryFamilyColumns; ++c) {
            familyLines_.header[c] =
                (c == kSplitGalleryBarColumn)
                    ? FitFirst({ kHeader[c], "- | +" }, 12, g.colW[c], std::span<char>(headerBufs_[c]))
                    : FitText(kHeader[c], 12, g.colW[c], std::span<char>(headerBufs_[c]));
        }

        for (std::size_t r = 0; r < kSplitGalleryFamilyRows; ++r) {
            auto& cells = familyLines_.cells[r];
            cells = {};
            if (r >= tiles.size()) continue;
            const auto& t = tiles[r];
            cells[1] = FitText(t.name, 13, g.colW[1], std::span<char>(cellBufs_[r][1]));
            if (t.valid) {
                std::snprintf(raw, sizeof(raw), "%+.2f%%", model_->TileSavingPct(t));
            } else {
                std::snprintf(raw, sizeof(raw), "n/a");
            }
            cells[3] = FitText(raw, 13, g.colW[3], std::span<char>(cellBufs_[r][3]));
            std::snprintf(raw, sizeof(raw), "%zu", sb.wins[r]);
            cells[4] = FitText(raw, 13, g.colW[4], std::span<char>(cellBufs_[r][4]));
            // Cameras where this family shares the cheapest cost (no win).
            std::snprintf(raw, sizeof(raw), "%zu", sb.ties[r]);
            cells[5] = FitText(raw, 13, g.colW[5], std::span<char>(cellBufs_[r][5]));
            std::snprintf(raw, sizeof(raw), "%+.1f%%", sb.meanSavingPct[r]);
            cells[6] = FitText(raw, 13, g.colW[6], std::span<char>(cellBufs_[r][6]));
        }

        // This camera's winner, in words (a tie is named, not hidden).
        const std::size_t winner = WinnerTile();
        const auto ranking = model_->TileRanking();
        if (winner >= tiles.size()) {
            std::snprintf(raw, sizeof(raw), "no family produced a valid plane here");
            std::snprintf(shortRaw, sizeof(shortRaw), "no valid plane here");
        } else {
            const auto& w = tiles[winner];
            const double s = model_->TileSavingPct(w);
            const char* dir = (s >= 0.0) ? "below" : "above";
            if (ranking.size() > 1 && tiles[ranking[1]].valid && tiles[ranking[1]].cost == w.cost) {
                std::snprintf(raw, sizeof(raw), "tie: %s = %s, %.2f%% %s SAH", w.name.c_str(),
                              tiles[ranking[1]].name.c_str(), std::fabs(s), dir);
                std::snprintf(shortRaw, sizeof(shortRaw), "tie: %s = %s", w.name.c_str(),
                              tiles[ranking[1]].name.c_str());
            } else {
                std::snprintf(raw, sizeof(raw), "winner: %s, %.2f%% %s SAH", w.name.c_str(),
                              std::fabs(s), dir);
                std::snprintf(shortRaw, sizeof(shortRaw), "winner: %s, %+.2f%%", w.name.c_str(), s);
            }
        }
        familyLines_.winner = FitFirst({ raw, shortRaw }, 13, g.textW, std::span<char>(winnerBuf_));

        // The running conclusion; on the last camera, the verdict.
        std::size_t lead = 0;
        for (std::size_t i = 1; i < tiles.size() && i < sb.wins.size(); ++i) {
            if (sb.wins[i] > sb.wins[lead]) lead = i;
        }
        std::size_t best = 0;
        std::size_t next = tiles.size();
        for (std::size_t i = 0; i < tiles.size() && i < sb.meanSavingPct.size(); ++i) {
            if (sb.meanSavingPct[i] > sb.meanSavingPct[best]) best = i;
        }
        for (std::size_t i = 0; i < tiles.size() && i < sb.meanSavingPct.size(); ++i) {
            if (i != best && (next >= tiles.size() || sb.meanSavingPct[i] > sb.meanSavingPct[next])) next = i;
        }
        if (tiles.empty() || sb.cameras == 0) {
            familyLines_.conclusion = {};
            familyLines_.conclusion2 = {};
        } else {
            // The result belongs to THIS mesh and these cameras only: the line
            // names the mesh instead of claiming a general verdict.
            std::string_view mesh = model_->MeshFile();
            mesh = mesh.substr(0, mesh.find('.'));
            const int meshLen = static_cast<int>(std::min<std::size_t>(mesh.size(), 40));
            const char* when = last ? "on" : "so far on";
            if (sb.tiedCameras == sb.cameras) {
                // Every camera is a tie: no family is the cheapest alone, so the
                // line names no winner and no lead.
                std::snprintf(raw, sizeof(raw), "%s %.*s: all %zu cameras tie, no family cheapest alone", when,
                              meshLen, mesh.data(), sb.cameras);
                std::snprintf(shortRaw, sizeof(shortRaw), "%.*s: all %zu cameras tie", meshLen, mesh.data(),
                              sb.cameras);
            } else {
                std::snprintf(raw, sizeof(raw), "%s %.*s: %s cheapest on %zu of %zu cameras (%zu tied)", when,
                              meshLen, mesh.data(), tiles[lead].name.c_str(), sb.wins[lead], sb.cameras,
                              sb.tiedCameras);
                std::snprintf(shortRaw, sizeof(shortRaw), "%.*s: %s best on %zu/%zu (%zu tied)", meshLen,
                              mesh.data(), tiles[lead].name.c_str(), sb.wins[lead], sb.cameras, sb.tiedCameras);
            }
            familyLines_.conclusion = FitFirst({ raw, shortRaw }, 13, g.textW, std::span<char>(conclusionBuf_));
            if (next < tiles.size()) {
                std::snprintf(raw, sizeof(raw), "best avg: %s %+.2f%%, 2nd %s %+.2f%%",
                              tiles[best].name.c_str(), sb.meanSavingPct[best], tiles[next].name.c_str(),
                              sb.meanSavingPct[next]);
            } else {
                std::snprintf(raw, sizeof(raw), "best avg: %s %+.2f%%", tiles[best].name.c_str(),
                              sb.meanSavingPct[best]);
            }
            std::snprintf(shortRaw, sizeof(shortRaw), "best avg: %s %+.2f%%", tiles[best].name.c_str(),
                          sb.meanSavingPct[best]);
            familyLines_.conclusion2 = FitFirst({ raw, shortRaw }, 13, g.textW, std::span<char>(conclusion2Buf_));
        }
    }

    void RefreshCandidateLines() {
        // Format and fit the ranking panel's title and rows: to the box the
        // declaration uses, and only as many rows as that box holds.
        const Rect rankBox = SplitGalleryRankingBox(layout_);
        const float rankW = std::max(0.0f, rankBox.w - 16.0f);
        const std::size_t rankFit = std::min(kRankingRows, SplitGalleryRowsFit(rankBox.h));
        rankingLines_.title =
            FitText("candidates, cheapest first", 13, rankW,
                    std::span<char>(rankTitleBuf_, sizeof(rankTitleBuf_)));
        std::size_t row = 0;
        for (std::size_t rank = 0; rank < model_->RankingSize() && row < rankFit; ++rank) {
            const std::size_t candidate = model_->RankedCandidate(rank);
            const float cost = model_->CandidateCost(candidate);
            if (!std::isfinite(cost)) break; // rejected candidates are listed last
            // The scrubbed row is drawn highlighted (no "<- scrub" suffix: it
            // pushed the cost off the row).
            std::snprintf(rankRowRawBufs_[row], sizeof(rankRowRawBufs_[row]),
                          "%2zu. #%-3zu %-10s t=%.3f %8.1f", rank + 1, candidate + 1,
                          CandidateKind(*model_, candidate),
                          static_cast<double>(model_->CandidateOffsetT(candidate)),
                          static_cast<double>(cost));
            rankingRowViews_[row] =
                FitText(rankRowRawBufs_[row], 12, rankW,
                        std::span<char>(rankRowBufs_[row], sizeof(rankRowBufs_[row])));
            rankingRowCandidates_[row] = candidate;
            ++row;
        }
        rankingLines_.rows = std::span<const std::string_view>(&rankingRowViews_[0], row);

        // Format and fit the forward-slide panel's title and rows, the same way.
        const Rect slideBox = SplitGalleryForwardSlideBox(layout_);
        const float slideW = std::max(0.0f, slideBox.w - 16.0f);
        forwardSlideLines_.title =
            FitText("view-depth forward slide", 13, slideW,
                    std::span<char>(slideTitleBuf_, sizeof(slideTitleBuf_)));
        const std::size_t slideRows =
            std::min({ kDepthRows, nosp::render::example::kSplitGalleryMaxDepthRows,
                       SplitGalleryRowsFit(slideBox.h) });
        const std::size_t first = SplitGalleryModel::kAxisCandidates;
        const std::size_t last = first + SplitGalleryModel::kDepthCandidates;
        std::size_t slideRow = 0;
        for (std::size_t i = 0; i < slideRows; ++i) {
            const std::size_t candidate = first + i;
            if (candidate >= last) break;
            const float cost = model_->CandidateCost(candidate);
            if (std::isfinite(cost)) {
                std::snprintf(slideRowRawBufs_[slideRow], sizeof(slideRowRawBufs_[slideRow]),
                              "slide %2zu t=%.3f cost %8.1f", i + 1,
                              static_cast<double>(model_->CandidateOffsetT(candidate)),
                              static_cast<double>(cost));
            } else {
                std::snprintf(slideRowRawBufs_[slideRow], sizeof(slideRowRawBufs_[slideRow]),
                              "slide %2zu t=%.3f rejected (+inf)", i + 1,
                              static_cast<double>(model_->CandidateOffsetT(candidate)));
            }
            forwardSlideRowViews_[slideRow] =
                FitText(slideRowRawBufs_[slideRow], 12, slideW,
                        std::span<char>(slideRowBufs_[slideRow], sizeof(slideRowBufs_[slideRow])));
            slideRowCandidates_[slideRow] = candidate;
            ++slideRow;
        }
        forwardSlideLines_.rows = std::span<const std::string_view>(&forwardSlideRowViews_[0], slideRow);
    }

    void RefreshOverlays() {
        if (FamiliesLevel()) {
            RefreshFamilyLines();
            std::snprintf(footerRawBuf_, sizeof(footerRawBuf_),
                          "camera %zu/%zu   5 kinds of cut compared   ']' = this camera's raw candidate list",
                          model_->PoseIndex() + 1, model_->PoseCount());
        } else {
            RefreshCandidateLines();
            std::snprintf(footerRawBuf_, sizeof(footerRawBuf_),
                          "camera %zu/%zu   candidate #%zu   ',' / '.' scrub   '[' = family comparison",
                          model_->PoseIndex() + 1, model_->PoseCount(), model_->ScrubIndex() + 1);
        }
        const float maxW = std::max(0.0f, layout_.topBand.w - 8.0f);
        footerText_ = FitText(footerRawBuf_, 13, maxW, std::span<char>(footerBuf_, sizeof(footerBuf_)));

        // Call the overlay rects function ONCE per frame.
        overlayCount_ = OverlayRects(*model_, layout_, overlays_);
    }

    [[nodiscard]] const Rect& Overlay(std::string_view name) const {
        for (std::size_t i = 0; i < overlayCount_; ++i) {
            if (overlays_[i].name == name) return overlays_[i].rect;
        }
        static const Rect kNone{};
        return kNone;
    }

    void ScrubBy(int delta) {
        const std::size_t size = model_->RankingSize();
        if (size == 0) return;
        std::size_t rank = 0;
        const std::size_t current = model_->ScrubIndex();
        for (std::size_t r = 0; r < size; ++r) {
            if (model_->RankedCandidate(r) == current) {
                rank = r;
                break;
            }
        }
        const std::size_t next =
            (delta > 0) ? std::min(rank + 1, size - 1) : (rank == 0 ? 0 : rank - 1);
        model_->SetScrubIndex(model_->RankedCandidate(next));
    }

    SplitGalleryModel* model_ = nullptr;
    nosp::render::ModelHandle meshModel_{};
    nosp::render::ModelHandle sideModel_{};
    std::vector<Color> colorScratch_{};
    OrbitCameraState orbit_{};
    Camera3D camera_{};
    Plane3 currentPlane_{};
    HudLayout layout_{};
    std::size_t lastScrub_ = static_cast<std::size_t>(-1);
    std::size_t lastScrubPose_ = static_cast<std::size_t>(-1);
    int width_ = 1280;
    int height_ = 720;

    // Fixed overlay storage: zero per-frame heap allocation.
    std::array<NamedRect, kSplitGalleryOverlayCapacity> overlays_{};
    std::size_t overlayCount_ = 0;

    // Pre-fitted text for the overlay rects functions.
    SplitGalleryFamilyTableLines familyLines_{};
    SplitGalleryRankingLines rankingLines_{};
    SplitGalleryForwardSlideLines forwardSlideLines_{};
    std::string_view footerText_{};

    // Fixed buffers for the fitted strings.
    char footerRawBuf_[200]{};
    char footerBuf_[200]{};
    std::array<char, 160> titleBuf_{};
    std::array<char, 160> legendBuf_{};
    std::array<char, 160> legend2Buf_{};
    std::array<std::array<char, 48>, kSplitGalleryFamilyColumns> headerBufs_{};
    std::array<std::array<std::array<char, 48>, kSplitGalleryFamilyColumns>, kSplitGalleryFamilyRows> cellBufs_{};
    std::array<char, 160> winnerBuf_{};
    std::array<char, 160> conclusionBuf_{};
    std::array<char, 160> conclusion2Buf_{};
    char rankTitleBuf_[64]{};
    char slideTitleBuf_[64]{};
    std::string_view rankingRowViews_[kRankingRows]{};
    std::string_view forwardSlideRowViews_[kDepthRows]{};
    std::array<std::size_t, kRankingRows> rankingRowCandidates_{};
    std::array<std::size_t, kDepthRows> slideRowCandidates_{};
    char rankRowRawBufs_[kRankingRows][160]{};
    char rankRowBufs_[kRankingRows][160]{};
    char slideRowRawBufs_[kDepthRows][160]{};
    char slideRowBufs_[kDepthRows][160]{};
};

} // namespace

int main(int argc, char** argv) {
    SplitGalleryModel model;
    SplitGalleryView view(model);

    ExampleShellConfig config{};
    config.title = "NOSP E07 -- Split Gallery";
    config.exampleId = "split_gallery";

    return ExampleShell::Run(argc, argv, model, view, config, &model);
}
