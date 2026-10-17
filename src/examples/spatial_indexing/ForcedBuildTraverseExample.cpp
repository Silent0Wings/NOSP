// E05 -- nosp_ex_forced_build_and_traverse: what a tree costs a camera, and
// whether a forced root plane changes it.
//
// The view half. Nothing is computed here: the trees, the rays, every per-ray
// cost, the walkthrough and the counters come from the model, which drives the
// real builder, the real traversal kernel and the real scorer.
//
//   * whole view (level 1): one pose's 64 x 64 rays revealed row by row -- the
//     current row drawn as rays, every revealed hit painted on the bunny by its
//     cost, and the heat map (the camera's image coloured by cost) filling in;
//   * SAH vs best (level 2): the same rays through the SAH tree and through the
//     tree with the pose's best root plane forced -- three heat maps (SAH | best
//     | difference) and the hits painted green where the best plane saves work,
//     red where it costs more;
//   * walk (level 3): pose 1's most expensive ray walked node by node -- the
//     path through the tree accumulates (green entered, red skipped);
//   * build (level 4): the forced tree revealed one depth at a time.
//
// Reworked 2026-10-17: the old demo showed one ray grazing an ear, which the
// owner rightly said "is not really showing anything substantial".

#include "nosp/render/example/ExampleShell.hpp"
#include "nosp/render/example/OverlayLayout.hpp"
#include "nosp/render/example/SceneDraw.hpp"
#include "nosp/render/example/models/ForcedBuildTraverseModel.hpp"

#include "rlgl.h" // rlDisableDepthTest: ray and hit markers drawn on top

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
using nosp::render::example::ForcedBuildTraverseHeat;
using nosp::render::example::ForcedBuildTraverseHeatGeometry;
using nosp::render::example::ForcedBuildTraverseLines;
using nosp::render::example::ForcedBuildTraverseModel;
using nosp::render::example::ForcedBuildTraverseOverlayRects;
using nosp::render::example::HandleMouseOrbit;
using nosp::render::example::HudLayout;
using nosp::render::example::Inset;
using nosp::render::example::InvariantRegistry;
using nosp::render::example::IStepModel;
using nosp::render::example::IStepView;
using nosp::render::example::kExampleOverlayCapacity;
using nosp::render::example::kForcedBuildTraverseMapCount;
using nosp::render::example::kForcedBuildTraverseRowCount;
using nosp::render::example::NamedRect;
using nosp::render::example::NarrationSink;
using nosp::render::example::OrbitCameraState;
using nosp::render::example::Rect;
using nosp::render::example::StepPlayer;

/// The rect names `OverlayLayout.hpp` declares for this view (a typo in a name
/// lookup becomes a compile error rather than an un-drawn overlay).
namespace forced_build_traverse_overlay = nosp::render::example::forced_build_traverse_overlay;

namespace {

using M = ForcedBuildTraverseModel;

/// The status panel's declared width (`e05.status`); the view needs it to fit its
/// rows, and the rect itself is declared in `ForcedBuildTraverseOverlayRects`.
constexpr float kStatusPanelWidth = 470.0f;
/// Breathing room the panel leaves on each side of its text.
constexpr float kStatusTextInset = 10.0f;
/// Room for one formatted line before it is fitted.
constexpr std::size_t kLineChars = 160;

/// Fixed scratch for every line the view draws: the raw formatted text and the
/// fitted copy that is both measured and drawn. Fixed-size, so the per-frame
/// path never allocates.
struct Line {
    std::array<char, kLineChars> raw{};
    std::array<char, kLineChars> fitted{};
};
struct OverlayText {
    std::array<Line, kForcedBuildTraverseRowCount> rows{};
    std::array<Color, kForcedBuildTraverseRowCount> colors{};
    Line title{};
    Line legend{};
    std::array<Line, kForcedBuildTraverseMapCount> labels{};
};

constexpr Color kOk{ 130, 235, 160, 255 };
constexpr Color kBad{ 255, 120, 120, 255 };
constexpr Color kPlain{ 214, 220, 232, 255 };
constexpr Color kInfo{ 150, 200, 255, 255 };
constexpr Color kDim{ 150, 156, 170, 255 };

/// Cost colour ramp: blue (cheap) -> yellow -> red (expensive), t in [0, 1].
Color HeatColor(float t) {
    t = std::clamp(t, 0.0f, 1.0f);
    const auto mix = [](unsigned char a, unsigned char b, float u) {
        return static_cast<unsigned char>(static_cast<float>(a) +
                                          (static_cast<float>(b) - static_cast<float>(a)) * u);
    };
    if (t < 0.5f) {
        const float u = t * 2.0f;
        return Color{ mix(40, 240, u), mix(70, 220, u), mix(170, 80, u), 255 };
    }
    const float u = (t - 0.5f) * 2.0f;
    return Color{ mix(240, 230, u), mix(220, 50, u), mix(80, 45, u), 255 };
}

/// Difference colour: green where the best plane is cheaper (d < 0), red where
/// it costs more (d > 0), dark grey where the ray costs the same. d in [-1, 1].
Color DeltaColor(float d) {
    d = std::clamp(d, -1.0f, 1.0f);
    if (d == 0.0f) return Color{ 46, 48, 58, 255 };
    const float u = 0.25f + 0.75f * std::fabs(d);
    const auto mix = [u](unsigned char a, unsigned char b) {
        return static_cast<unsigned char>(static_cast<float>(a) +
                                          (static_cast<float>(b) - static_cast<float>(a)) * u);
    };
    return (d < 0.0f) ? Color{ mix(46, 70), mix(48, 235), mix(58, 120), 255 }
                      : Color{ mix(46, 240), mix(48, 80), mix(58, 70), 255 };
}

/// "axis X t=0.36" / "view-depth t=0.425".
int DescribeBest(const M::PoseView& v, char* out, std::size_t n) {
    if (v.bestAxis >= 0) {
        return std::snprintf(out, n, "axis %c t=%.2f", "XYZ"[v.bestAxis % 3],
                             static_cast<double>(v.bestT));
    }
    return std::snprintf(out, n, "view-depth t=%.3f", static_cast<double>(v.bestT));
}

/// Format one line into `line` and fit it to `width` at `font`.
template <typename... Args>
std::string_view FitLine(Line& line, float width, int font, const char* format, Args... args) {
    std::snprintf(line.raw.data(), line.raw.size(), format, args...);
    return FitText(std::string_view(line.raw.data()), font, width,
                   std::span<char>(line.fitted.data(), line.fitted.size()));
}

/// Format and fit every line of the frame for the CURRENT model level. Split out
/// because a line's FITTED extent is overlay geometry: the rects are declared
/// from these strings, and Draw then draws exactly them. Rows stay <= 45 chars
/// (font 14 at the 10 px/char bound in the 450 px inside the status panel).
[[nodiscard]] ForcedBuildTraverseLines FitAllLines(const M& model, const HudLayout& layout,
                                                   float rowWidth, OverlayText& text) {
    ForcedBuildTraverseLines lines{};
    std::size_t i = 0;
    const auto row = [&](Color color, const char* format, auto... args) {
        if (i >= kForcedBuildTraverseRowCount) return;
        lines.rows[i] = FitLine(text.rows[i], rowWidth, 14, format, args...);
        text.colors[i] = color;
        ++i;
    };

    const std::uint32_t level = model.CurrentLevel();
    const M::PoseView& v = model.CurrentPoseView();
    char best[48];
    if (DescribeBest(v, best, sizeof(best)) < 0) best[0] = '\0';

    if (level == M::kLevelWholeView) {
        const bool equal = v.sahReady && v.sahCost == v.scorerSahCost;
        row(kInfo, "pose %zu/%zu, row %zu/%u of the image", model.CurrentPose() + 1, M::kPoseCount,
            model.RevealedRows(), M::kViewGrid);
        row(kPlain, "rays so far %zu, hits %zu", model.RevealedRows() * std::size_t{ M::kViewGrid },
            model.RevealedHits());
        row(kPlain, "SAH tree: box %llu + tri %llu",
            static_cast<unsigned long long>(model.RevealedBox()),
            static_cast<unsigned long long>(model.RevealedTri()));
        row(kPlain, "cost so far %.0f of %.0f",
            static_cast<double>(M::Cost(model.RevealedBox(), model.RevealedTri())),
            static_cast<double>(v.sahCost));
        row(equal ? kOk : kBad, "4096 rays sum %s scorer: %.1f", equal ? "==" : "!=",
            static_cast<double>(v.sahCost));
        row(kDim, "ray cost = box tests + 1.2 x tri tests");
    } else if (level == M::kLevelSahVsBest) {
        const double pct = (v.sahCost > 0.0f)
                               ? (double(v.sahCost) - double(v.bestCost)) / double(v.sahCost) * 100.0
                               : 0.0;
        const bool equal = v.bestReady && v.bestCost == v.scorerBestCost;
        row(kInfo, "pose %zu/%zu best: #%zu %s", model.CurrentPose() + 1, M::kPoseCount,
            v.bestIndex + 1, best);
        row(kPlain, "SAH %.0f -> best plane %.0f", static_cast<double>(v.sahCost),
            static_cast<double>(v.bestCost));
        row(pct > 0.0 ? kOk : kBad, "saving %.2f%% of SAH (E04's winner)", pct);
        row(kPlain, "rays cheaper %zu, costlier %zu", v.raysCheaper, v.raysCostlier);
        row(equal ? kOk : kBad, "best tree's rays sum %s scorer", equal ? "==" : "!=");
        row(kDim, "root plane only; deeper levels = SAH");
    } else if (level == M::kLevelPerTraversalStep && model.VisitCount() > 0) {
        const std::size_t vi = model.CurrentVisitIndex();
        const M::Visit& visit = model.VisitAt(vi);
        const std::span<const std::uint32_t> depths = model.NodeDepths();
        row(kInfo, "walk ray #%zu: pose 1's costliest ray", model.ChosenRayIndex() + 1);
        row(visit.boxPassed ? Color{ 255, 226, 120, 255 } : kBad,
            "visit %zu / %zu: depth %u, box %s", vi + 1, model.VisitCount(),
            visit.node < depths.size() ? depths[visit.node] : 0u,
            visit.boxPassed ? "entered" : "skipped");
        row(kPlain, "walk %u box + %u tri tests (kernel %u + %u)", model.WalkBoxTests(),
            model.WalkTriTests(), model.KernelBoxTests(), model.KernelTriTests());
        row(model.ParityNodesMatched() == model.ParityNodesTotal() ? kOk : kBad,
            "SAH parity: %zu/%zu nodes, %zu/%zu rays", model.ParityNodesMatched(),
            model.ParityNodesTotal(), model.RaysIdentical(), model.RaysCompared());
        row(model.SlotContractViolations() == 0 ? kOk : kBad,
            "near = lower side: %zu bad of %zu nodes", model.SlotContractViolations(),
            model.SlotContractNodesChecked());
        row(kDim, "BuildDefaultSAH+BuildWithSplit+TraverseRay");
    } else {
        row(kInfo, "sah root plane: axis %d d=%.6f",
            static_cast<int>(model.SahRootPlane().normal.x != 0.0f
                                 ? 0
                                 : (model.SahRootPlane().normal.y != 0.0f ? 1 : 2)),
            static_cast<double>(model.SahRootPlane().d));
        row(kPlain, "build level %zu / %zu, revealed %zu nodes", model.CurrentDepth() + 1,
            model.BuildLevelCount(), model.RevealedNodes());
        row(model.ParityNodesMatched() == model.ParityNodesTotal() ? kOk : kBad,
            "SAH parity: %zu/%zu nodes, %zu/%zu rays", model.ParityNodesMatched(),
            model.ParityNodesTotal(), model.RaysIdentical(), model.RaysCompared());
        row(model.SlotContractViolations() == 0 ? kOk : kBad,
            "near = lower side: %zu bad of %zu nodes", model.SlotContractViolations(),
            model.SlotContractNodesChecked());
        row(kPlain, "green = branching box, blue = leaf");
        row(kDim, "BuildDefaultSAH+BuildWithSplit+TraverseRay");
    }

    // The heat panel (levels whole-view and sah-vs-best).
    lines.mapCount = (level == M::kLevelWholeView) ? 1u : (level == M::kLevelSahVsBest ? 3u : 0u);
    const ForcedBuildTraverseHeatGeometry g = ForcedBuildTraverseHeat(layout, lines.mapCount);
    if (g.mapCount == 1) {
        lines.heatTitle = FitLine(text.title, g.textW, 12, "pose %zu/%zu: cost of each ray",
                                  model.CurrentPose() + 1, M::kPoseCount);
        lines.heatLegend = FitLine(text.legend, g.textW, 11, "blue cheap -> red costly (max %.0f)",
                                   static_cast<double>(v.sahMaxRayCost));
    } else if (g.mapCount == 3) {
        lines.heatTitle = FitLine(text.title, g.textW, 12, "pose %zu/%zu best: %s",
                                  model.CurrentPose() + 1, M::kPoseCount, best);
        lines.heatLegend =
            FitLine(text.legend, g.textW, 11, "green: best saves  red: costs more");
        // Short labels: a map is ~78 px wide at the 960 px minimum window. The
        // best plane's full description is in the title row and the status panel.
        lines.mapLabels[0] = FitLine(text.labels[0], g.maps[0].w, 11, "SAH");
        lines.mapLabels[1] = FitLine(text.labels[1], g.maps[1].w, 11, "best");
        lines.mapLabels[2] = FitLine(text.labels[2], g.maps[2].w, 11, "diff");
    }
    return lines;
}

/// Paint one 64 x 64 map into `area`, one cell per ray of the pose's grid
/// (row-major, row 0 = the image top). `colorOf(r)` gives ray r's colour;
/// rays past `revealed` are drawn dark.
template <typename ColorOf>
void DrawMap(const Rect& area, std::size_t revealed, ColorOf colorOf) {
    const float cell = area.w / static_cast<float>(M::kViewGrid);
    for (std::size_t r = 0; r < M::kViewRays; ++r) {
        const std::size_t row = r / M::kViewGrid;
        const std::size_t col = r % M::kViewGrid;
        const Rectangle c{ area.x + cell * static_cast<float>(col),
                           area.y + cell * static_cast<float>(row), cell + 0.5f, cell + 0.5f };
        DrawRectangleRec(c, r < revealed ? colorOf(r) : Color{ 24, 26, 34, 255 });
    }
    DrawRectangleLinesEx(Rectangle{ area.x, area.y, area.w, area.h }, 1.0f,
                         Color{ 80, 92, 112, 255 });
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
        // same fitted lines, so the rectangles the collision test checks are the
        // rectangles Draw draws.
        return ForcedBuildTraverseOverlayRects(FitOverlayLines(layout), layout, out);
    }

    void Draw(const IStepModel&, const StepPlayer& player, const NarrationSink&,
              const InvariantRegistry&) override {
        if (!IsWindowReady()) return;
        RefreshOverlays();

        if (!meshModel_.Valid()) {
            meshModel_ = BuildTriangleModel(model_->Triangles(), Color{ 120, 136, 160, 120 });
            FitOrbitToBox(orbit_, model_->SplitBox(), 1.9f);
            nosp::render::example::ApplyOrbitCamera(orbit_, camera_);
        }
        if (HandleMouseOrbit(orbit_)) {
            userOrbited_ = true; // from now on the view stays where the user put it
            nosp::render::example::ApplyOrbitCamera(orbit_, camera_);
        }

        const std::uint32_t level = model_->CurrentLevel();
        const bool viewLevel = (level == M::kLevelWholeView || level == M::kLevelSahVsBest);
        if (viewLevel && !userOrbited_) FollowPoseCamera();

        BeginMode3D(camera_);
        DrawGrid(12, 0.25f);
        if (meshModel_.Valid()) {
            DrawModel(meshModel_.Get(), Vector3{ 0.0f, 0.0f, 0.0f }, 1.0f, WHITE);
        }
        if (viewLevel) {
            DrawViewLevel3D(level);
        } else {
            DrawTreeLevel3D(player);
        }
        EndMode3D();

        // HUD overlays are laid out in logical pixels; scale them to the window.
        const nosp::render::example::HudScaleScope hudScale(layout_.scale);
        DrawStatusPanel();
        if (overlayLines_.mapCount > 0) DrawHeatPanel(level);
    }

    void OnShutdown() override { meshModel_.Reset(); }

private:
    /// Levels 1-2: look from (near) the pose camera's side, until the user drags,
    /// so the painted hits are on the visible side of the bunny.
    void FollowPoseCamera() {
        const M::PoseView& v = model_->CurrentPoseView();
        if (!v.sahReady || followedPose_ == model_->CurrentPose()) return;
        followedPose_ = model_->CurrentPose();
        const auto box = model_->SplitBox();
        const float cx = 0.5f * (box.min.x + box.max.x);
        const float cy = 0.5f * (box.min.y + box.max.y);
        const float cz = 0.5f * (box.min.z + box.max.z);
        const float dx = v.camera.position.x - cx;
        const float dy = v.camera.position.y - cy;
        const float dz = v.camera.position.z - cz;
        const float len = std::sqrt(dx * dx + dy * dy + dz * dz);
        if (!(len > 0.0f)) return;
        // About 30 deg to the side of (and a little above) the pose camera:
        // straight behind it, the camera marker covered the middle of the scene
        // and the best plane was seen edge-on.
        orbit_.yawRad = std::atan2(dx, dz) + 0.55f;
        orbit_.pitchRad =
            nosp::render::example::ClampOrbitPitch(std::asin(dy / len) * 0.7f + 0.25f);
        nosp::render::example::ApplyOrbitCamera(orbit_, camera_);
    }

    /// Levels 1-2 in 3D: the pose camera's frustum, the hits painted by cost (or
    /// by the best plane's saving), and at level 1 the current row's rays.
    void DrawViewLevel3D(std::uint32_t level) {
        const M::PoseView& v = model_->CurrentPoseView();
        if (!v.sahReady) return;
        const float boxRadius = nosp::render::example::BoxRadius(model_->SplitBox());
        const float dot = 0.012f * boxRadius;
        nosp::render::example::DrawFrustumWireframe(v.camera, 1.0f, 0.05f * boxRadius,
                                                    3.0f * boxRadius,
                                                    Color{ 120, 160, 220, 160 });
        DrawSphere(v.camera.position, 0.025f * boxRadius, Color{ 120, 160, 220, 255 });

        const bool compare = (level == M::kLevelSahVsBest) && v.bestReady;
        const std::size_t revealed =
            compare ? M::kViewRays : std::min(model_->RevealedRows() * M::kViewGrid, v.rays.size());
        const float sahMax = std::max(v.sahMaxRayCost, 1.0f);
        for (std::size_t r = 0; r < revealed; ++r) {
            const M::RayCost& c = v.sah[r];
            if (c.t < 0.0f) continue;
            const Ray& ray = v.rays[r];
            const Vector3 hit{ ray.position.x + ray.direction.x * c.t,
                               ray.position.y + ray.direction.y * c.t,
                               ray.position.z + ray.direction.z * c.t };
            Color color;
            if (compare) {
                const float delta = M::RayCostOf(v.best[r]) - M::RayCostOf(c);
                color = DeltaColor(v.maxAbsDelta > 0.0f ? delta / v.maxAbsDelta : 0.0f);
            } else {
                color = HeatColor(M::RayCostOf(c) / sahMax);
            }
            DrawCube(hit, dot, dot, dot, color);
        }

        if (!compare) {
            // The row being revealed, as rays: to the hit, or a short stub on a miss.
            const std::size_t row = model_->RevealedRows() - 1;
            for (std::size_t col = 0; col < M::kViewGrid; ++col) {
                const std::size_t r = row * M::kViewGrid + col;
                if (r >= v.rays.size()) break;
                const Ray& ray = v.rays[r];
                const float t = (v.sah[r].t >= 0.0f) ? v.sah[r].t : 1.5f * boxRadius;
                const Vector3 end{ ray.position.x + ray.direction.x * t,
                                   ray.position.y + ray.direction.y * t,
                                   ray.position.z + ray.direction.z * t };
                Color color = HeatColor(M::RayCostOf(v.sah[r]) / sahMax);
                if (v.sah[r].t < 0.0f) color.a = 90;
                DrawLine3D(ray.position, end, color);
            }
        } else {
            // The two root planes: SAH's (yellow) and the best one (green).
            DrawRootPlane(model_->SahRootPlane(), Color{ 255, 226, 120, 200 });
            DrawRootPlane(v.bestPlane, Color{ 90, 255, 140, 255 });
        }
    }

    void DrawRootPlane(const nosp::spatial::SplitPlane& p, Color color) {
        nosp::render::example::Plane3 plane{};
        plane.normal = nosp::render::example::Vec3{ p.normal.x, p.normal.y, p.normal.z };
        plane.d = p.d;
        DrawPlaneQuad(plane, model_->SplitBox(), color, 2.0f);
    }

    /// Levels 3-4 in 3D: the walk's path or the tree revealed by depth, the root
    /// plane, and the walk ray with both hits.
    void DrawTreeLevel3D(const StepPlayer& player) {
        const nosp::spatial::FlatBVH& tree = model_->ForcedTree();
        const std::span<const std::uint32_t> depths = model_->NodeDepths();
        const std::size_t revealedDepth = model_->CurrentDepth();
        const std::size_t visitIndex = model_->CurrentVisitIndex();
        const M::Visit* current = (player.Level() == M::kLevelPerTraversalStep &&
                                   model_->VisitCount() > 0)
                                      ? &model_->VisitAt(visitIndex)
                                      : nullptr;

        if (current != nullptr) {
            // The walk's PATH, every box visited so far -- green where the ray
            // entered, red where the box test pruned it; the current visit bold.
            for (std::size_t vi = 0; vi < visitIndex; ++vi) {
                const M::Visit& visit = model_->VisitAt(vi);
                if (visit.node >= tree.nodes.size()) continue;
                DrawBoundingBox(tree.nodes[visit.node].box,
                                visit.boxPassed ? Color{ 90, 220, 150, 170 }
                                                : Color{ 200, 90, 90, 150 });
            }
            if (current->node < tree.nodes.size()) {
                DrawBoundingBox(tree.nodes[current->node].box,
                                current->boxPassed ? Color{ 255, 226, 120, 255 }
                                                   : Color{ 255, 90, 90, 255 });
            }
            if (!current->leaf) {
                if (current->nearChild < tree.nodes.size()) {
                    DrawBoundingBox(tree.nodes[current->nearChild].box, Color{ 90, 255, 160, 255 });
                }
                if (current->farChild < tree.nodes.size()) {
                    DrawBoundingBox(tree.nodes[current->farChild].box, Color{ 200, 120, 255, 200 });
                }
            }
        } else {
            for (std::size_t i = 0; i < tree.nodes.size(); ++i) {
                const std::uint32_t depth = (i < depths.size()) ? depths[i] : 0u;
                if (static_cast<std::size_t>(depth) > revealedDepth) continue;
                const nosp::spatial::BvhNode& node = tree.nodes[i];
                DrawBoundingBox(node.box, (node.count == 0) ? Color{ 90, 220, 150, 150 }
                                                            : Color{ 120, 170, 230, 110 });
            }
        }

        if (model_->SahRootPlaneDerived()) {
            DrawRootPlane(model_->SahRootPlane(), Color{ 255, 226, 120, 200 });
        }

        // The walk ray and both hits, drawn ON TOP (depth test off): the hit can
        // be on the far side of the bunny. The ray ends at the walk's hit.
        const Ray& ray = model_->ChosenRay();
        const float boxRadius = nosp::render::example::BoxRadius(model_->SplitBox());
        const float rayLength =
            (model_->WalkHitT() >= 0.0f) ? model_->WalkHitT() : 4.0f * boxRadius;
        const Vector3 rayEnd{ ray.position.x + ray.direction.x * rayLength,
                              ray.position.y + ray.direction.y * rayLength,
                              ray.position.z + ray.direction.z * rayLength };
        rlDrawRenderBatchActive();
        rlDisableDepthTest();
        DrawCylinderEx(ray.position, rayEnd, 0.008f * boxRadius, 0.008f * boxRadius, 6,
                       Color{ 90, 220, 240, 255 });
        // The answers appear once the walk has finished (walk level) or always
        // (build level, where the walk is not being stepped).
        const bool walkDone = (current == nullptr) || (visitIndex + 1 >= model_->VisitCount());
        if (walkDone && model_->WalkHitT() >= 0.0f) {
            const Vector3 hit{ ray.position.x + ray.direction.x * model_->WalkHitT(),
                               ray.position.y + ray.direction.y * model_->WalkHitT(),
                               ray.position.z + ray.direction.z * model_->WalkHitT() };
            DrawSphere(hit, 0.07f * boxRadius, Color{ 255, 240, 80, 255 }); // the walk's hit
        }
        if (walkDone && model_->BruteForceHitT() >= 0.0f) {
            const Vector3 hit{ ray.position.x + ray.direction.x * model_->BruteForceHitT(),
                               ray.position.y + ray.direction.y * model_->BruteForceHitT(),
                               ray.position.z + ray.direction.z * model_->BruteForceHitT() };
            // Brute force: a green ring. Agreement = the yellow ball inside it.
            DrawSphereWires(hit, 0.12f * boxRadius, 8, 12, Color{ 90, 255, 160, 255 });
        }
        rlDrawRenderBatchActive();
        rlEnableDepthTest();
    }

    void DrawStatusPanel() {
        const Rect panel = Overlay(forced_build_traverse_overlay::kStatus);
        DrawRectangleRec(Rectangle{ panel.x, panel.y, panel.w, panel.h }, Color{ 14, 16, 22, 225 });
        DrawRectangleLinesEx(Rectangle{ panel.x, panel.y, panel.w, panel.h }, 1.0f,
                             Color{ 80, 92, 112, 255 });
        for (std::size_t i = 0; i < kForcedBuildTraverseRowCount; ++i) {
            const Rect r = Overlay(forced_build_traverse_overlay::kRowNames[i]);
            DrawText(overlayLines_.rows[i].data(), static_cast<int>(r.x), static_cast<int>(r.y),
                     14, text_.colors[i]);
        }
    }

    void DrawHeatPanel(std::uint32_t level) {
        namespace o = forced_build_traverse_overlay;
        const M::PoseView& v = model_->CurrentPoseView();
        const Rect panel = Overlay(o::kHeat);
        DrawRectangleRec(Rectangle{ panel.x, panel.y, panel.w, panel.h }, Color{ 14, 16, 22, 235 });
        DrawRectangleLinesEx(Rectangle{ panel.x, panel.y, panel.w, panel.h }, 1.0f,
                             Color{ 80, 92, 112, 255 });
        const Rect title = Overlay(o::kHeatTitle);
        DrawText(overlayLines_.heatTitle.data(), static_cast<int>(title.x),
                 static_cast<int>(title.y), 12, Color{ 200, 210, 230, 255 });
        const Rect legend = Overlay(o::kHeatLegend);
        DrawText(overlayLines_.heatLegend.data(), static_cast<int>(legend.x),
                 static_cast<int>(legend.y), 11, Color{ 170, 178, 196, 255 });
        if (!v.sahReady) return;

        if (level == M::kLevelWholeView) {
            const float sahMax = std::max(v.sahMaxRayCost, 1.0f);
            const std::size_t revealed = model_->RevealedRows() * M::kViewGrid;
            DrawMap(Overlay(o::kMaps[0]), revealed,
                    [&](std::size_t r) { return HeatColor(M::RayCostOf(v.sah[r]) / sahMax); });
            return;
        }
        if (!v.bestReady) return;
        // SAH and best share ONE scale, so the two maps are comparable.
        float shared = std::max(v.sahMaxRayCost, 1.0f);
        for (const M::RayCost& c : v.best) shared = std::max(shared, M::RayCostOf(c));
        DrawMap(Overlay(o::kMaps[0]), M::kViewRays,
                [&](std::size_t r) { return HeatColor(M::RayCostOf(v.sah[r]) / shared); });
        DrawMap(Overlay(o::kMaps[1]), M::kViewRays,
                [&](std::size_t r) { return HeatColor(M::RayCostOf(v.best[r]) / shared); });
        DrawMap(Overlay(o::kMaps[2]), M::kViewRays, [&](std::size_t r) {
            const float delta = M::RayCostOf(v.best[r]) - M::RayCostOf(v.sah[r]);
            return DeltaColor(v.maxAbsDelta > 0.0f ? delta / v.maxAbsDelta : 0.0f);
        });
        for (std::size_t i = 0; i < kForcedBuildTraverseMapCount; ++i) {
            const Rect label = Overlay(o::kMapLabels[i]);
            DrawText(overlayLines_.mapLabels[i].data(), static_cast<int>(label.x),
                     static_cast<int>(label.y), 11, Color{ 200, 210, 230, 255 });
        }
    }

    /// Fit every line into the fixed member buffers for `layout`. Const (writing
    /// only `mutable` scratch) because `IStepView::OverlayRects` is const yet
    /// must declare the geometry the frame draws: both paths run this one
    /// function. No allocation: every buffer is a member.
    [[nodiscard]] ForcedBuildTraverseLines FitOverlayLines(const HudLayout& layout) const {
        // The status panel is kStatusPanelWidth wide, or the scene column when
        // that is narrower (the clamp ClampInto applies when the rect is declared).
        const Rect scene = Inset(layout.sceneRect, 8.0f);
        const float panelW = std::min(kStatusPanelWidth, std::max(0.0f, scene.w));
        return FitAllLines(*model_, layout, std::max(0.0f, panelW - 2.0f * kStatusTextInset),
                           text_);
    }

    /// Fit this frame's lines, then declare the overlay rectangles ONCE.
    void RefreshOverlays() {
        overlayLines_ = FitOverlayLines(layout_);
        overlayCount_ = ForcedBuildTraverseOverlayRects(overlayLines_, layout_, overlays_);
    }

    /// The rectangle declared under `name` this frame; an undeclared name
    /// returns a zero rect, which draws nothing visible.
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
    bool userOrbited_ = false;
    std::size_t followedPose_ = static_cast<std::size_t>(-1);

    std::array<NamedRect, kExampleOverlayCapacity> overlays_{};
    std::size_t overlayCount_ = 0;
    /// `mutable`: the const `OverlayRects` override fits the same lines to publish
    /// the same geometry; this is scratch, never observable state.
    mutable ForcedBuildTraverseLines overlayLines_{};
    mutable OverlayText text_{};
};

int main(int argc, char** argv) {
    ForcedBuildTraverseModel model;
    ForcedBuildTraverseView view(model);

    ExampleShellConfig config{};
    config.title = "NOSP E05 -- What a Tree Costs a Camera: SAH vs Best Plane";
    config.exampleId = "forced_build_and_traverse";

    return ExampleShell::Run(argc, argv, model, view, config, &model);
}
