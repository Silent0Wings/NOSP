// InferenceRebuildExample -- E10, `nosp_ex_inference_rebuild` (Neural Runtime,
// ORDER 1000). The Raylib view plus `main` for InferenceRebuildModel; the work
// and every claim live in the model, which is window-free and headless-verified
// by `--verify` and by tests/render/examples/test_inference_rebuild_model.cpp.
//
// WHAT THE VIEW SHOWS (redesigned 2026-10-17 for readability)
// -----------------------------------------------------------
// The runtime loop a renderer runs every frame as the camera moves:
//   gate (moved enough?) -> cache (seen this view?) -> network (ask for a
//   split) -> stabilizer (different enough to rebuild?) -> rebuild.
// ONE timeline panel shows all 36 frames of the scripted path at once and
// fills in as they play: a row per event (camera moved enough, answer from
// cache, network asked, tree rebuilt, tree kept) under the six phase names, a
// cost strip (the live tree vs SAH on the same rays, per frame), and the
// verdict in words. The 3D view shows the bunny, the scripted camera, the tree
// and its split plane (yellow) -- plus, faint, the split the network proposed
// when the stabilizer kept the tree. Without a bound model (`--no-model`,
// missing, unbound) nothing neural is drawn and the badge says why.

#include "nosp/render/example/models/InferenceRebuildModel.hpp"

#include "nosp/render/example/ExampleShell.hpp"
#include "nosp/render/example/OverlayLayout.hpp"
#include "nosp/render/example/SceneDraw.hpp"

#include <algorithm>
#include <array>
#include <cmath>
#include <cstdio>
#include <initializer_list>
#include <span>
#include <string>
#include <string_view>
#include <vector>

namespace {

using nosp::render::example::ApplyOrbitCamera;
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
using nosp::render::example::InferenceRebuildLines;
using nosp::render::example::InferenceRebuildModel;
using nosp::render::example::InferenceRebuildOverlayRects;
using nosp::render::example::InferenceRebuildTimeline;
using nosp::render::example::InferenceRebuildTimelineGeometry;
using nosp::render::example::InvariantRegistry;
using nosp::render::example::IStepModel;
using nosp::render::example::IStepView;
using nosp::render::example::NamedRect;
using nosp::render::example::NarrationSink;
using nosp::render::example::OrbitCameraState;
using nosp::render::example::Plane3;
using nosp::render::example::Rect;
using nosp::render::example::StepPlayer;
using nosp::render::example::TextWidthUpperBound;
using nosp::render::example::ToBox3;
using nosp::render::example::Vec3;
using nosp::render::example::kInferenceRebuildFrames;
using nosp::render::example::kInferenceRebuildOverlayCount;
using nosp::render::example::kInferenceRebuildPhases;
using nosp::render::example::kInferenceRebuildRows;
namespace overlay = nosp::render::example::inference_rebuild_overlay;

/// How many of the real tree's nodes are drawn. Fixed and preallocated.
constexpr std::size_t kDrawnTreeNodes = 48;

/// Event rows, top to bottom, with their colours.
constexpr std::array<const char*, kInferenceRebuildRows> kRowLabels = {
    "camera moved", "from cache", "network asked", "tree rebuilt", "tree kept"
};
constexpr std::array<Color, kInferenceRebuildRows> kRowColors = {
    Color{ 120, 160, 220, 255 }, Color{ 110, 220, 160, 255 }, Color{ 200, 150, 250, 255 },
    Color{ 255, 226, 120, 255 }, Color{ 230, 150, 70, 255 },
};
constexpr std::array<const char*, kInferenceRebuildPhases> kPhaseNames = { "static", "slow orbit", "fast orbit",
                                                                         "jitter", "revisit", "teleport" };
constexpr std::array<const char*, kInferenceRebuildPhases> kPhaseShort = { "static", "slow", "fast",
                                                                         "jitter", "revisit", "jump" };

const Color kText{ 214, 220, 232, 255 };
const Color kDim{ 150, 160, 178, 255 };

/// The first of `options` that fits `maxWidth` whole, else the last one fitted.
std::string_view FitFirst(std::initializer_list<std::string_view> options, int fontSize, float maxWidth,
                          std::span<char> out) {
    for (const std::string_view o : options) {
        if (TextWidthUpperBound(o, fontSize) <= maxWidth) return FitText(o, fontSize, maxWidth, out);
    }
    return FitText(*(options.end() - 1), fontSize, maxWidth, out);
}

const char* AxisName(int axis) {
    static const char* const kAxis[3] = { "X", "Y", "Z" };
    return (axis >= 0 && axis < 3) ? kAxis[axis] : "-";
}

/// The text of one frame: fixed buffers plus the views of the fitted strings
/// that are BOTH declared and drawn. A plain stack object (no heap).
struct OverlayText {
    char titleRaw[160]{};
    char title[160]{};
    char legend[200]{};
    char rows[kInferenceRebuildRows][48]{};
    char phases[kInferenceRebuildPhases][32]{};
    char plot[48]{};
    char plot2[48]{};
    char verdictRaw[256]{};
    char verdictShort[160]{};
    char verdict[256]{};
    char verdict2Raw[256]{};
    char verdict2Short[160]{};
    char verdict2[256]{};
    char badgeRaw[200]{};
    char badge[200]{};
    InferenceRebuildLines lines{};
};

class InferenceRebuildView final : public IStepView {
public:
    explicit InferenceRebuildView(InferenceRebuildModel& model) : model_(&model) {
        orbit_.yawRad = 0.9f;
        orbit_.pitchRad = 0.35f;
        orbit_.fovyDeg = 45.0f;
        nodeBoxes_.reserve(kDrawnTreeNodes);
    }

    void OnResize(int width, int height) override {
        width_ = (width > 0) ? width : 1;
        height_ = (height > 0) ? height : 1;
        layout_ = ComputeHudLayout(static_cast<float>(width_), static_cast<float>(height_), false);
    }

    void OnLayout(const HudLayout& layout) override { layout_ = layout; }

    std::size_t OverlayRects(const IStepModel&, const HudLayout& layout,
                             std::span<NamedRect> out) const override {
        OverlayText text;
        FitOverlayText(layout, text);
        return InferenceRebuildOverlayRects(text.lines, layout, out);
    }

    void Draw(const IStepModel&, const StepPlayer&, const NarrationSink&,
              const InvariantRegistry&) override {
        if (!IsWindowReady()) return;
        FitOverlayText(layout_, text_);

        if (!meshModel_.Valid()) {
            meshModel_ = BuildTriangleModel(model_->Triangles(), Color{ 150, 172, 205, 255 });
            // Frame the bunny AND the scripted camera's orbit, above the panel.
            const BoundingBox b = model_->Bounds();
            const Vector3 c{ (b.min.x + b.max.x) * 0.5f, (b.min.y + b.max.y) * 0.5f, (b.min.z + b.max.z) * 0.5f };
            const float r = model_->OrbitRadius();
            FitOrbitToBox(orbit_, ToBox3(BoundingBox{ Vector3{ c.x - r, c.y - r, c.z - r },
                                                      Vector3{ c.x + r, c.y + r, c.z + r } }),
                          0.8f);
            orbit_.target.y -= 0.35f * r; // lift the scene above the timeline panel
            ApplyOrbitCamera(orbit_, camera_);
        }
        if (HandleMouseOrbit(orbit_)) ApplyOrbitCamera(orbit_, camera_);

        // The tree's node boxes change only when a rebuild happened.
        if (model_->RefitsPerformed() != drawnRefits_) {
            drawnRefits_ = model_->RefitsPerformed();
            nodeBoxes_.clear();
            for (const nosp::spatial::BvhNode& node : model_->Controller().CurrentTree().nodes) {
                if (nodeBoxes_.size() >= kDrawnTreeNodes) break;
                nodeBoxes_.push_back(node.box);
            }
        }

        const Camera3D& scripted = model_->Camera();
        const float aspect = static_cast<float>(width_) / static_cast<float>(height_);
        const BoundingBox sceneBox = model_->Bounds();

        BeginMode3D(camera_);
        DrawGrid(12, 0.05f);
        if (meshModel_.Valid()) DrawModel(meshModel_.Get(), Vector3{ 0.0f, 0.0f, 0.0f }, 1.0f, WHITE);
        DrawBoundingBox(sceneBox, Color{ 90, 120, 160, 200 });
        if (!nodeBoxes_.empty()) DrawChildBoxes(nodeBoxes_, Color{ 90, 220, 150, 120 });

        // The scripted camera: eye (orange when the gate fired), look line and
        // a frustum that ends just past the mesh.
        DrawFrustumWireframe(scripted, aspect, InferenceRebuildModel::kNearDist, 1.4f * model_->OrbitRadius(),
                             Color{ 120, 160, 220, 200 });
        DrawLine3D(scripted.position, scripted.target, Color{ 255, 226, 120, 160 });
        DrawSphere(scripted.position, 0.012f,
                   model_->GateFired() ? Color{ 255, 140, 70, 255 } : Color{ 120, 220, 160, 255 });

        // Split planes, only with a bound model and only real ones.
        if (model_->BoundModelAvailable()) {
            const nosp::render::example::Box3 box = ToBox3(sceneBox);
            if (model_->SplitIsNeural()) {
                const nosp::spatial::SplitPlane& p = model_->NeuralRootPlane();
                DrawPlaneQuad(Plane3{ Vec3{ p.normal.x, p.normal.y, p.normal.z }, p.d }, box,
                              Color{ 255, 226, 120, 60 }, Color{ 255, 226, 120, 255 }, 3.0f);
            }
            if (model_->ProposedAxis() >= 0 && !model_->StabilizerAccepted()) {
                const nosp::spatial::SplitPlane p = nosp::spatial::SplitPlane::AxisAligned(
                    model_->ProposedAxis(), sceneBox, model_->ProposedOffset());
                DrawPlaneQuad(Plane3{ Vec3{ p.normal.x, p.normal.y, p.normal.z }, p.d }, box,
                              Color{ 230, 110, 220, 200 }, 1.5f);
            }
        }
        EndMode3D();

        // HUD overlays are laid out in logical pixels; scale them to the window.
        const nosp::render::example::HudScaleScope hudScale(layout_.scale);
        DrawTimeline();
        DrawBadge();
    }

    void OnShutdown() override { meshModel_.Reset(); }

private:
    void FitOverlayText(const HudLayout& layout, OverlayText& t) const {
        const InferenceRebuildTimelineGeometry g = InferenceRebuildTimeline(layout);
        const auto& history = model_->History();
        const bool model = model_->BoundModelAvailable();

        std::snprintf(t.titleRaw, sizeof(t.titleRaw), "what the runtime did, frame by frame (%zu of %zu)",
                      model_->AppliedFrames(), InferenceRebuildModel::kFrameCount);
        t.lines.title = FitFirst({ t.titleRaw, "runtime, frame by frame" }, 14, g.textW, t.title);
        t.lines.legend = FitFirst({ model ? "each column = one frame; a filled cell = that step happened"
                                          : "no model: only the gate and SAH rebuilds can happen",
                                    "1 column = 1 frame" },
                                  12, g.textW, t.legend);
        for (std::size_t r = 0; r < kInferenceRebuildRows; ++r) {
            t.lines.rowLabels[r] = FitText(kRowLabels[r], 12, std::max(0.0f, g.labelW - 6.0f), t.rows[r]);
        }
        const float phaseW = g.cellW * 6.0f;
        for (std::size_t p = 0; p < kInferenceRebuildPhases; ++p) {
            t.lines.phaseNames[p] =
                FitFirst({ kPhaseNames[p], kPhaseShort[p] }, 11, std::max(0.0f, phaseW - 4.0f), t.phases[p]);
        }
        t.lines.plotLabel = FitText("tree vs SAH", 12, std::max(0.0f, g.labelW - 6.0f), t.plot);
        t.lines.plotLabel2 = FitFirst({ "down = cheaper", "down=cheap" }, 11, std::max(0.0f, g.labelW - 6.0f), t.plot2);

        // Totals over the frames applied so far.
        std::size_t frames = 0, gates = 0, hits = 0, asked = 0, rebuilt = 0, kept = 0;
        float lo = 1.0f, hi = 0.0f;
        int axis = -1;
        bool oneAxis = true;
        for (const auto& f : history) {
            if (!f.applied) continue;
            ++frames;
            gates += f.gate;
            hits += f.cacheHit;
            asked += f.inference;
            rebuilt += f.rebuilt;
            kept += f.kept;
            if (f.proposedAxis >= 0) {
                lo = std::min(lo, f.proposedOffset);
                hi = std::max(hi, f.proposedOffset);
                if (axis < 0) axis = f.proposedAxis;
                if (f.proposedAxis != axis) oneAxis = false;
            }
        }
        const double mean = model_->MeanCostRatio();
        if (!model) {
            std::snprintf(t.verdictRaw, sizeof(t.verdictRaw),
                          "%zu frames: the camera moved enough %zu times -> %zu SAH rebuilds (no network)", frames,
                          gates, rebuilt);
            std::snprintf(t.verdictShort, sizeof(t.verdictShort), "%zu gates -> %zu SAH rebuilds", gates, rebuilt);
            std::snprintf(t.verdict2Raw, sizeof(t.verdict2Raw), "no model: %s", model_->ModelStatus().c_str());
            std::snprintf(t.verdict2Short, sizeof(t.verdict2Short), "no model");
        } else {
            std::snprintf(t.verdictRaw, sizeof(t.verdictRaw), "network asked %zu, cache %zu -> rebuilt %zu, kept %zu",
                          asked, hits, rebuilt, kept);
            std::snprintf(t.verdictShort, sizeof(t.verdictShort), "asked %zu, cache %zu, rebuilt %zu, kept %zu", asked,
                          hits, rebuilt, kept);
            if (axis >= 0 && oneAxis) {
                std::snprintf(t.verdict2Raw, sizeof(t.verdict2Raw), "answer always %s @ %.2f-%.2f -> tree %.1f%% %s SAH",
                              AxisName(axis), static_cast<double>(lo), static_cast<double>(hi),
                              std::fabs(mean - 1.0) * 100.0, mean <= 1.0 ? "cheaper than" : "dearer than");
            } else {
                std::snprintf(t.verdict2Raw, sizeof(t.verdict2Raw), "tree vs SAH (mean over the frames): %.3f (%s %.1f%%)",
                              mean, mean <= 1.0 ? "cheaper by" : "dearer by", std::fabs(mean - 1.0) * 100.0);
            }
            std::snprintf(t.verdict2Short, sizeof(t.verdict2Short), "tree vs SAH %.3f", mean);
        }
        t.lines.verdict = FitFirst({ t.verdictRaw, t.verdictShort }, 13, g.textW, t.verdict);
        t.lines.verdict2 = FitFirst({ t.verdict2Raw, t.verdict2Short }, 13, g.textW, t.verdict2);

        if (model) {
            const std::string_view path = model_->ModelPath();
            const std::size_t slash = path.find_last_of("/\\");
            const std::string_view file = (slash == std::string_view::npos) ? path : path.substr(slash + 1);
            std::snprintf(t.badgeRaw, sizeof(t.badgeRaw), "bound Model 1: %.*s (dataset %.8s...)",
                          static_cast<int>(file.size()), file.data(), model_->ModelDatasetStamp().c_str());
        } else {
            std::snprintf(t.badgeRaw, sizeof(t.badgeRaw), "no model: %s", model_->ModelStatus().c_str());
        }
        const float badgeW =
            nosp::render::example::BadgeWidth(t.badgeRaw, 14, std::max(0.0f, layout.topBand.w - 8.0f));
        t.lines.badge = FitText(t.badgeRaw, 14, std::max(0.0f, badgeW - 16.0f), t.badge);
    }

    void DrawTimeline() const {
        const InferenceRebuildTimelineGeometry g = InferenceRebuildTimeline(layout_);
        const auto& history = model_->History();
        const std::size_t current = model_->Frame();

        DrawRectangleRec(Rectangle{ g.panel.x, g.panel.y, g.panel.w, g.panel.h }, Color{ 14, 16, 22, 235 });
        DrawRectangleLinesEx(Rectangle{ g.panel.x, g.panel.y, g.panel.w, g.panel.h }, 1.0f, Color{ 80, 92, 112, 255 });
        DrawText(text_.lines.title.data(), static_cast<int>(g.textX), static_cast<int>(g.titleY), 14,
                 Color{ 150, 200, 255, 255 });
        DrawText(text_.lines.legend.data(), static_cast<int>(g.textX), static_cast<int>(g.legendY), 12, kDim);

        // Phase header: six segments of six frames; the current one highlighted.
        const float phaseW = g.cellW * 6.0f;
        for (std::size_t p = 0; p < kInferenceRebuildPhases; ++p) {
            const float x = g.header.x + phaseW * static_cast<float>(p);
            const bool here = model_->Phase() == p;
            DrawRectangleRec(Rectangle{ x + 1.0f, g.header.y, phaseW - 2.0f, g.header.h },
                             here ? Color{ 50, 90, 140, 255 } : Color{ 34, 38, 48, 255 });
            const std::string_view name = text_.lines.phaseNames[p];
            const float tx = x + std::max(0.0f, (phaseW - static_cast<float>(MeasureText(name.data(), 11))) * 0.5f);
            DrawText(name.data(), static_cast<int>(tx), static_cast<int>(g.header.y + 3.0f), 11,
                     here ? kText : kDim);
        }

        // Event rows: a filled cell where that step happened on that frame.
        for (std::size_t r = 0; r < kInferenceRebuildRows; ++r) {
            const Rect& row = g.rows[r];
            DrawText(text_.lines.rowLabels[r].data(), static_cast<int>(row.x), static_cast<int>(row.y + 2.0f), 12,
                     kRowColors[r]);
            for (std::size_t f = 0; f < kInferenceRebuildFrames; ++f) {
                const auto& rec = history[f];
                const float x = g.gridX + g.cellW * static_cast<float>(f);
                const bool on = rec.applied && (r == 0   ? rec.gate
                                                : r == 1 ? rec.cacheHit
                                                : r == 2 ? rec.inference
                                                : r == 3 ? rec.rebuilt
                                                         : rec.kept);
                const Rectangle cell{ x + 1.0f, row.y + 2.0f, std::max(1.0f, g.cellW - 2.0f), row.h - 4.0f };
                DrawRectangleRec(cell, on ? kRowColors[r] : (rec.applied ? Color{ 38, 42, 52, 255 }
                                                                         : Color{ 24, 27, 34, 255 }));
            }
        }

        // Cost strip: per frame, the live tree vs SAH on the same rays, as a bar
        // from the 1.0 line (down = cheaper, green; up = dearer, red).
        const Rect& plot = g.plot;
        DrawText(text_.lines.plotLabel.data(), static_cast<int>(g.textX), static_cast<int>(g.plotLabelY), 12, kText);
        DrawText(text_.lines.plotLabel2.data(), static_cast<int>(g.textX), static_cast<int>(g.plotLegendY), 11, kDim);
        double range = 0.02;
        for (const auto& rec : history) {
            if (rec.applied) range = std::max(range, std::fabs(rec.costRatio - 1.0));
        }
        const float mid = plot.y + plot.h * 0.5f;
        const float half = plot.h * 0.5f - 2.0f;
        DrawLine(static_cast<int>(g.gridX), static_cast<int>(mid), static_cast<int>(plot.x + plot.w),
                 static_cast<int>(mid), Color{ 150, 160, 178, 255 });
        for (std::size_t f = 0; f < kInferenceRebuildFrames; ++f) {
            const auto& rec = history[f];
            if (!rec.applied) continue;
            const float len = static_cast<float>((rec.costRatio - 1.0) / range) * half;
            const float x = g.gridX + g.cellW * static_cast<float>(f);
            const float top = (len >= 0.0f) ? mid - len : mid;
            DrawRectangleRec(Rectangle{ x + 1.0f, top, std::max(1.0f, g.cellW - 2.0f), std::fabs(len) },
                             len > 0.0f ? Color{ 230, 120, 110, 255 } : Color{ 110, 210, 140, 255 });
        }

        // The current frame: an outline through the whole grid.
        if (current < kInferenceRebuildFrames && history[current].applied) {
            const float x = g.gridX + g.cellW * static_cast<float>(current);
            DrawRectangleLinesEx(Rectangle{ x, g.header.y, g.cellW, plot.y + plot.h - g.header.y }, 1.0f,
                                 Color{ 255, 255, 255, 200 });
        }

        const bool done = model_->AppliedFrames() == InferenceRebuildModel::kFrameCount;
        DrawText(text_.lines.verdict.data(), static_cast<int>(g.textX), static_cast<int>(g.verdictY), 13,
                 done ? Color{ 255, 226, 120, 255 } : kText);
        DrawText(text_.lines.verdict2.data(), static_cast<int>(g.textX), static_cast<int>(g.verdict2Y), 13,
                 done ? Color{ 255, 226, 120, 255 } : kText);
    }

    void DrawBadge() const {
        Rect badge{};
        Rect text{};
        std::array<NamedRect, kInferenceRebuildOverlayCount> rects{};
        const std::size_t n = InferenceRebuildOverlayRects(text_.lines, layout_, rects);
        for (std::size_t i = 0; i < n; ++i) {
            if (rects[i].name == overlay::kBadge) badge = rects[i].rect;
            if (rects[i].name == overlay::kBadgeText) text = rects[i].rect;
        }
        const bool good = model_->BoundModelAvailable();
        DrawRectangleRec(Rectangle{ badge.x, badge.y, badge.w, badge.h },
                         good ? Color{ 20, 52, 34, 225 } : Color{ 60, 26, 26, 225 });
        DrawRectangleLinesEx(Rectangle{ badge.x, badge.y, badge.w, badge.h }, 1.0f,
                             good ? Color{ 110, 220, 160, 255 } : Color{ 220, 120, 120, 255 });
        DrawText(text_.lines.badge.data(), static_cast<int>(text.x), static_cast<int>(text.y), 14,
                 good ? Color{ 190, 255, 215, 255 } : Color{ 255, 190, 190, 255 });
    }

    InferenceRebuildModel* model_ = nullptr;
    nosp::render::ModelHandle meshModel_{};
    OrbitCameraState orbit_{};
    Camera3D camera_{};
    HudLayout layout_{};
    OverlayText text_{};
    std::vector<BoundingBox> nodeBoxes_{};
    std::size_t drawnRefits_ = static_cast<std::size_t>(-1);
    int width_ = 1280;
    int height_ = 720;
};

} // namespace

int main(int argc, char** argv) {
    InferenceRebuildModel model;
    InferenceRebuildView view(model);

    // `--model PATH` / `--no-model` belong to this example (the framework CLI
    // rejects unknown flags, so they are consumed here, as E09's --run-dir is).
    // Default: the documented runtime model, found by walking up from the
    // working directory; when it is absent the gate-only loop runs and says so.
    std::string modelPath = nosp::render::ResolveAssetPath(InferenceRebuildModel::kDefaultModelPath);
    if (modelPath.empty()) modelPath = InferenceRebuildModel::kDefaultModelPath; // reported as missing
    std::vector<char*> forwarded;
    forwarded.reserve(static_cast<std::size_t>(argc));
    for (int i = 0; i < argc; ++i) {
        const std::string_view argument = argv[i];
        if (argument == "--model" && i + 1 < argc) {
            modelPath = argv[++i];
            continue;
        }
        if (argument == "--no-model") {
            modelPath.clear();
            continue;
        }
        forwarded.push_back(argv[i]);
    }
    model.SetModelPath(modelPath);

    ExampleShellConfig config{};
    config.title = "NOSP E10 -- Inference & Rebuild Runtime Loop";
    config.exampleId = "inference_rebuild";

    return ExampleShell::Run(static_cast<int>(forwarded.size()), forwarded.data(), model, view, config,
                             &model);
}
