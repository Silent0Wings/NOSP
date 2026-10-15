// E07 -- nosp_ex_split_gallery: split families side by side.
//
// The view half of the example. It draws what the model computed -- it never
// computes a cost itself.
//
//   * "small multiples per family": the family gallery. `split-family-registry`
//     has not landed, so there is no family to draw: the panel states
//     "unavailable: split-family-registry" and NOTHING is drawn in a family's
//     place (no placeholder rows, no empty axes pretending to be data).
//   * "ranking bar": the current pose's genuine candidates (153 axis + 19
//     view-depth), ranked by the cost the real evaluator produced.
//   * "candidate scrubber": the selected candidate's plane slides through the
//     mesh; triangles are tinted by side; the scrubber is driven by the arrow
//     keys / the level-0 step.
//   * "forward-slide panel": the view-depth family's t sweep with its per-slide
//     cost, i.e. the split sliding forward from the camera.

#include "nosp/render/example/ExampleShell.hpp"
#include "nosp/render/example/OverlayLayout.hpp"
#include "nosp/render/example/SceneDraw.hpp"
#include "nosp/render/example/models/SplitGalleryModel.hpp"

#include <algorithm>
#include <array>
#include <cmath>
#include <cstddef>
#include <cstdio>
#include <span>
#include <vector>

using nosp::render::example::ApplyOrbitCamera;
using nosp::render::example::Box3;
using nosp::render::example::BuildSideColoredModel;
using nosp::render::example::BuildTriangleModel;
using nosp::render::example::ClampInto;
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
using nosp::render::example::SplitGalleryModel;
using nosp::render::example::SplitGalleryForwardSlideLines;
using nosp::render::example::SplitGalleryOverlayRects;
using nosp::render::example::SplitGalleryRankingLines;
using nosp::render::example::SplitGalleryUnavailableLines;
using nosp::render::example::StepPlayer;
using nosp::render::example::ToBoundingBox;

namespace {

constexpr std::size_t kRankingRows = 14;
constexpr std::size_t kDepthRows = 19;

/// The honest dependency panel: `split-family-registry` has not landed, so the
/// family gallery is empty and no substitute is drawn.
void DrawUnavailablePanel(Rectangle area) {
    DrawRectangleRec(area, Color{ 40, 22, 22, 230 });
    DrawRectangleLinesEx(area, 1.0f, Color{ 200, 110, 110, 255 });
    DrawText("unavailable: split-family-registry", static_cast<int>(area.x + 8.0f),
             static_cast<int>(area.y + 6.0f), 14, Color{ 255, 150, 150, 255 });
    DrawText("family gallery: 0 families registered", static_cast<int>(area.x + 8.0f),
             static_cast<int>(area.y + 24.0f), 12, Color{ 220, 190, 190, 255 });
    DrawText("no substitute family is drawn or scored", static_cast<int>(area.x + 8.0f),
             static_cast<int>(area.y + 40.0f), 12, Color{ 220, 190, 190, 255 });
}

/// The candidate ranking bar: the real costs of the current pose's candidates,
/// ascending. `scrub` is the selected candidate.
void DrawRankingBar(const SplitGalleryModel& model, Rectangle area, std::size_t scrub) {
    DrawRectangleRec(area, Color{ 14, 16, 22, 225 });
    DrawRectangleLinesEx(area, 1.0f, Color{ 80, 92, 112, 255 });
    DrawText("candidate ranking (cost, ascending)", static_cast<int>(area.x + 8.0f),
             static_cast<int>(area.y + 4.0f), 13, Color{ 150, 200, 255, 255 });

    const float rowHeight = 15.0f;
    // Cap the rows to the (possibly clamped) panel height so a short slot shows
    // fewer rows instead of spilling into the shell chrome.
    const std::size_t maxRows = (area.height > 28.0f)
                                    ? static_cast<std::size_t>((area.height - 28.0f) / rowHeight)
                                    : 0;
    std::size_t row = 0;
    char line[160];
    for (std::size_t rank = 0;
         rank < model.RankingSize() && row < kRankingRows && row < maxRows; ++rank) {
        const std::size_t candidate = model.RankedCandidate(rank);
        const float cost = model.CandidateCost(candidate);
        if (!std::isfinite(cost)) break; // rejected candidates are listed last
        const bool selected = candidate == scrub;
        std::snprintf(line, sizeof(line), "%2zu. #%3zu %-10s t=%.3f  %10.1f%s", rank + 1,
                      candidate,
                      model.CandidateIsDepth(candidate) ? "view-depth" : "axis",
                      static_cast<double>(model.CandidateOffsetT(candidate)),
                      static_cast<double>(cost), selected ? "  <- scrub" : "");
        DrawText(line, static_cast<int>(area.x + 8.0f),
                 static_cast<int>(area.y + 20.0f + static_cast<float>(row) * rowHeight), 12,
                 selected ? Color{ 255, 226, 120, 255 } : Color{ 205, 212, 226, 255 });
        ++row;
    }
}

/// The forward-slide panel: the view-depth family's slider values and costs, so
/// the split can be watched sliding away from the camera.
void DrawForwardSlidePanel(const SplitGalleryModel& model, std::size_t scrub, Rectangle area) {
    DrawRectangleRec(area, Color{ 14, 16, 22, 225 });
    DrawRectangleLinesEx(area, 1.0f, Color{ 80, 92, 112, 255 });
    DrawText("view-depth forward slide", static_cast<int>(area.x + 8.0f),
             static_cast<int>(area.y + 4.0f), 13, Color{ 150, 200, 255, 255 });

    char line[160];
    const std::size_t rows = std::min<std::size_t>(kDepthRows, 8);
    const std::size_t first = SplitGalleryModel::kAxisCandidates;
    const std::size_t last = first + SplitGalleryModel::kDepthCandidates;
    for (std::size_t row = 0; row < rows; ++row) {
        const std::size_t candidate = first + row;
        if (candidate >= last) break;
        const float cost = model.CandidateCost(candidate);
        const bool selected = candidate == scrub;
        if (std::isfinite(cost)) {
            std::snprintf(line, sizeof(line), "slide %2zu  t=%.3f  cost %10.1f%s", row,
                          static_cast<double>(model.CandidateOffsetT(candidate)),
                          static_cast<double>(cost), selected ? "  <- scrub" : "");
        } else {
            std::snprintf(line, sizeof(line), "slide %2zu  t=%.3f  rejected (+inf)%s", row,
                          static_cast<double>(model.CandidateOffsetT(candidate)),
                          selected ? "  <- scrub" : "");
        }
        DrawText(line, static_cast<int>(area.x + 8.0f),
                 static_cast<int>(area.y + 20.0f + static_cast<float>(row) * 15.0f), 12,
                 selected ? Color{ 255, 226, 120, 255 } : Color{ 205, 212, 226, 255 });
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
        // Forward to the shared overlay rects function with the same arguments.
        return SplitGalleryOverlayRects(unavailableLines_, rankingLines_, forwardSlideLines_,
                                        footerText_, layout, out);
    }

    void Draw(const IStepModel&, const StepPlayer& player, const NarrationSink&,
              const InvariantRegistry&) override {
        if (!IsWindowReady()) return;

        RefreshOverlays();

        if (!meshModel_.Valid()) {
            meshModel_ = BuildTriangleModel(model_->Triangles(), Color{ 150, 172, 205, 255 });
            FitOrbitToBox(orbit_, model_->SceneBox(), 1.7f);
            ApplyOrbitCamera(orbit_, camera_);
        }

        // The scrubber: ',' and '.' walk the ranking, so the user can slide any
        // candidate of the current pose without leaving the step. `[` and `]`
        // stay with the framework (they switch the step level).
        if (player.StepCount() > 0) {
            if (IsKeyPressed(KEY_COMMA)) ScrubBy(-1);
            if (IsKeyPressed(KEY_PERIOD)) ScrubBy(+1);
        }

        if (HandleMouseOrbit(orbit_)) {
            ApplyOrbitCamera(orbit_, camera_);
        }

        const std::size_t scrub = model_->ScrubIndex();
        if (scrub != lastScrub_ || !sideModel_.Valid()) {
            lastScrub_ = scrub;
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

        // The pose the gallery is stepping through, drawn as a frustum.
        DrawFrustumWireframe(model_->PoseCamera(), aspect, kNear, kFar,
                             Color{ 120, 220, 190, 170 });
        EndMode3D();

        // The gallery: unavailable, and nothing drawn in a family's place. The
        // fixed-size panels are clamped into their slots exactly as OverlayRects
        // declares, so the drawn pixels match the collision test.
        const Rect& unavailable = Overlay("e07.unavailable");
        DrawUnavailablePanel(Rectangle{ unavailable.x, unavailable.y, unavailable.w, unavailable.h });

        const Rect& ranking = Overlay("e07.ranking");
        DrawRankingBar(*model_, Rectangle{ ranking.x, ranking.y, ranking.w, ranking.h }, scrub);

        const Rect& forward = Overlay("e07.forward-slide");
        DrawForwardSlidePanel(*model_, scrub,
                              Rectangle{ forward.x, forward.y, forward.w, forward.h });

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
    void RefreshOverlays() {
        // Format and fit the unavailable panel's three literal text lines.
        const float unavailW = std::max(0.0f, 430.0f - 16.0f);
        unavailableLines_.title =
            FitText("unavailable: split-family-registry", 14, unavailW,
                    std::span<char>(unavailTitleBuf_, sizeof(unavailTitleBuf_)));
        unavailableLines_.detail1 =
            FitText("family gallery: 0 families registered", 12, unavailW,
                    std::span<char>(unavailDetail1Buf_, sizeof(unavailDetail1Buf_)));
        unavailableLines_.detail2 =
            FitText("no substitute family is drawn or scored", 12, unavailW,
                    std::span<char>(unavailDetail2Buf_, sizeof(unavailDetail2Buf_)));

        // Format and fit the ranking panel's title and rows.
        const float rankW = std::max(0.0f, 322.0f - 16.0f);
        rankingLines_.title =
            FitText("candidate ranking (cost, ascending)", 13, rankW,
                    std::span<char>(rankTitleBuf_, sizeof(rankTitleBuf_)));
        std::size_t row = 0;
        for (std::size_t rank = 0; rank < model_->RankingSize() && row < kRankingRows; ++rank) {
            const std::size_t candidate = model_->RankedCandidate(rank);
            const float cost = model_->CandidateCost(candidate);
            if (!std::isfinite(cost)) break;
            const bool selected = candidate == model_->ScrubIndex();
            std::snprintf(rankRowRawBufs_[row], sizeof(rankRowRawBufs_[row]),
                          "%2zu. #%3zu %-10s t=%.3f  %10.1f%s", rank + 1, candidate,
                          model_->CandidateIsDepth(candidate) ? "view-depth" : "axis",
                          static_cast<double>(model_->CandidateOffsetT(candidate)),
                          static_cast<double>(cost), selected ? "  <- scrub" : "");
            rankingRowViews_[row] =
                FitText(rankRowRawBufs_[row], 12, rankW,
                        std::span<char>(rankRowBufs_[row], sizeof(rankRowBufs_[row])));
            ++row;
        }
        rankingRowsSpan_ = std::span<const std::string_view>(&rankingRowViews_[0], row);
        rankingLines_.rows = rankingRowsSpan_;

        // Format and fit the forward-slide panel's title and rows.
        const float slideW = std::max(0.0f, 322.0f - 16.0f);
        forwardSlideLines_.title =
            FitText("view-depth forward slide", 13, slideW,
                    std::span<char>(slideTitleBuf_, sizeof(slideTitleBuf_)));
        const std::size_t slideRows = std::min<std::size_t>(kDepthRows, 8);
        const std::size_t first = SplitGalleryModel::kAxisCandidates;
        const std::size_t last = first + SplitGalleryModel::kDepthCandidates;
        std::size_t slideRow = 0;
        for (std::size_t i = 0; i < slideRows; ++i) {
            const std::size_t candidate = first + i;
            if (candidate >= last) break;
            const float cost = model_->CandidateCost(candidate);
            const bool selected = candidate == model_->ScrubIndex();
            if (std::isfinite(cost)) {
                std::snprintf(slideRowRawBufs_[slideRow], sizeof(slideRowRawBufs_[slideRow]),
                              "slide %2zu  t=%.3f  cost %10.1f%s", i,
                              static_cast<double>(model_->CandidateOffsetT(candidate)),
                              static_cast<double>(cost), selected ? "  <- scrub" : "");
            } else {
                std::snprintf(slideRowRawBufs_[slideRow], sizeof(slideRowRawBufs_[slideRow]),
                              "slide %2zu  t=%.3f  rejected (+inf)%s", i,
                              static_cast<double>(model_->CandidateOffsetT(candidate)),
                              selected ? "  <- scrub" : "");
            }
            forwardSlideRowViews_[slideRow] =
                FitText(slideRowRawBufs_[slideRow], 12, slideW,
                        std::span<char>(slideRowBufs_[slideRow], sizeof(slideRowBufs_[slideRow])));
            ++slideRow;
        }
        forwardSlideRowsSpan_ = std::span<const std::string_view>(&forwardSlideRowViews_[0], slideRow);
        forwardSlideLines_.rows = forwardSlideRowsSpan_;

        // Format and fit the footer text.
        std::snprintf(footerRawBuf_, sizeof(footerRawBuf_),
                      "pose %zu/%zu   candidate #%zu   ',' / '.' scrub",
                      model_->PoseIndex() + 1, model_->PoseCount(), model_->ScrubIndex());
        const float maxW = std::max(0.0f, layout_.topBand.w - 8.0f);
        footerText_ = FitText(footerRawBuf_, 13, maxW, std::span<char>(footerBuf_, sizeof(footerBuf_)));

        // Call the overlay rects function ONCE per frame.
        overlayCount_ = SplitGalleryOverlayRects(unavailableLines_, rankingLines_,
                                                  forwardSlideLines_, footerText_,
                                                  layout_, overlays_);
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
    int width_ = 1280;
    int height_ = 720;

    // Fixed overlay storage: zero per-frame heap allocation.
    std::array<NamedRect, kExampleOverlayCapacity> overlays_{};
    std::size_t overlayCount_ = 0;

    // Pre-fitted text lines for the overlay rects function.
    SplitGalleryUnavailableLines unavailableLines_{};
    SplitGalleryRankingLines rankingLines_{};
    SplitGalleryForwardSlideLines forwardSlideLines_{};
    std::string_view footerText_{};

    // Fixed buffers for the fitted strings.
    char footerRawBuf_[200]{};
    char footerBuf_[200]{};
    char unavailTitleBuf_[64]{};
    char unavailDetail1Buf_[64]{};
    char unavailDetail2Buf_[64]{};
    char rankTitleBuf_[64]{};
    char slideTitleBuf_[64]{};
    std::string_view rankingRowViews_[kRankingRows]{};
    std::string_view forwardSlideRowViews_[kDepthRows]{};
    char rankRowRawBufs_[kRankingRows][160]{};
    char rankRowBufs_[kRankingRows][160]{};
    char slideRowRawBufs_[kDepthRows][160]{};
    char slideRowBufs_[kDepthRows][160]{};
    std::span<const std::string_view> rankingRowsSpan_{};
    std::span<const std::string_view> forwardSlideRowsSpan_{};
};

} // namespace

int main(int argc, char** argv) {
    SplitGalleryModel model;
    SplitGalleryView view(model);

    ExampleShellConfig config{};
    config.title = "NOSP E07 -- Split Gallery (split-family-registry unavailable)";
    config.exampleId = "split_gallery";

    return ExampleShell::Run(argc, argv, model, view, config, &model);
}
