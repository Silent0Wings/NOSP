// nosp_split_gallery -- split-gallery-viewer: the bunny cut by every family of a
// collected dataset, side by side, for one pose at a time.
//
//   nosp_split_gallery --dataset P.nospds [--mesh OBJ] [--pose I]
//                      [--hier PATH.hier] [--export-png DIR [--poses a,b,..]] [--focus S]
//                      [--smoke N [--smoke-shot PNG]]
// --hier adds the labeler's depth-3 tree for each pose (same views as the dataset,
// refused otherwise): triangles coloured by the leaf region they reach, cost =
// ScoreTree of the resolved tree (nosp_pred_eval tree mode's own resolution).
//
// Gallery: one tile per family (axis + every .nospfam family), each the bunny
// side-coloured by that family's best plane at the collector's regenerated
// camera, with its cost, cost / SAH and rank; a ranking bar under the tiles.
// Focus (1..9 or ENTER on the best tile): the focused family large, with a
// candidate scrubber (LEFT/RIGHT walks CandidatesOf: plane k and its stored cost,
// "not scoreable" for +inf); for view_depth in camera_to_far mode the scrubber IS
// the camera-to-object slide, drawn on the cost-vs-distance curve. Every number is
// read from the dataset files (CollectionViewerModel); planes come from each
// family's own Generate. Keys: PAGE UP/DOWN pose, 1..9 focus, ESC/BACKSPACE back
// to the gallery (ESC in the gallery quits).
//
// --export-png DIR: for each pose (default 6 evenly spaced) write
// DIR/pose_<i>.png (the gallery) and DIR/pose_<i>.json (per-tile metadata:
// family, rank, index, cost, cost / SAH, left / right, plane), then exit.
// Exit codes: 0 ok, 2 mesh missing / not the collected bytes / no window,
// 3 usage / I/O / unsupported provenance.

#include "nosp/render/MeshAsset.hpp"
#include "nosp/render/example/SceneDraw.hpp"
#include "nosp/spatial/CollectionViewer.hpp"
#include "nosp/spatial/DatasetProvenance.hpp"

#include <raylib.h>
#include "rlgl.h" // rlDisableBackfaceCulling / rlEnableBackfaceCulling: the focus mesh is drawn two-sided

#include <algorithm>
#include <cmath>
#include <cstdio>
#include <cstdlib>
#include <filesystem>
#include <fstream>
#include <string>
#include <vector>

namespace {

using nosp::spatial::CollectionViewerModel;
using nosp::spatial::SplitReject;
using nosp::spatial::ViewerFamilyBest;
namespace ex = nosp::render::example;

constexpr int kW = 1500, kH = 860;
constexpr Color kLeft{ 235, 150, 80, 255 }, kRight{ 90, 150, 235, 255 };

void Usage() {
    std::fprintf(stderr, "usage: nosp_split_gallery --dataset P.nospds [--mesh OBJ] [--pose I]\n"
                         "       [--hier PATH.hier] [--export-png DIR [--poses a,b,..]] [--focus S]\n"
                         "       [--smoke N [--smoke-shot PNG]]\n");
}

Camera3D TileCamera(const BoundingBox& b, const Camera3D& pose) {
    const Vector3 c{ (b.min.x + b.max.x) * 0.5f, (b.min.y + b.max.y) * 0.5f, (b.min.z + b.max.z) * 0.5f };
    const float ext = std::max({ b.max.x - b.min.x, b.max.y - b.min.y, b.max.z - b.min.z });
    Vector3 d{ pose.position.x - c.x, pose.position.y - c.y, pose.position.z - c.z };
    const float l = std::max(1e-6f, std::sqrt(d.x * d.x + d.y * d.y + d.z * d.z));
    Camera3D cam{};
    cam.target = c;
    // Seen from the collector camera's direction, at a fixed framing distance.
    cam.position = { c.x + d.x / l * ext * 2.4f, c.y + d.y / l * ext * 2.4f + ext * 0.3f, c.z + d.z / l * ext * 2.4f };
    cam.up = { 0, 1, 0 };
    cam.fovy = 45.0f;
    cam.projection = CAMERA_PERSPECTIVE;
    return cam;
}

struct Tile {
    ViewerFamilyBest best;
    nosp::render::ModelHandle model;
    std::size_t rank = 0;
};

class Gallery {
public:
    Gallery(CollectionViewerModel& m, const BoundingBox& bounds) : m_(m), bounds_(bounds) {}
    ~Gallery() { ReleaseTextures(); }
    Gallery(const Gallery&) = delete;
    Gallery& operator=(const Gallery&) = delete;

    /// Tile grid geometry for `n` tiles.
    struct Layout { int cols, rows, top, barH, tw, th; };
    [[nodiscard]] static Layout LayoutFor(int n) {
        Layout l{};
        l.cols = n <= 3 ? std::max(1, n) : 3;
        l.rows = (n + l.cols - 1) / l.cols;
        l.top = 40;
        l.barH = 150;
        l.tw = (kW - 16) / l.cols;
        l.th = (kH - l.top - l.barH - 16) / std::max(1, l.rows);
        return l;
    }

    /// Render every tile's 3D view into its own texture (call before BeginDrawing):
    /// a texture keeps the tile's own aspect ratio in the projection.
    void RenderTiles() {
        const Layout l = LayoutFor(TileCount());
        const int w = l.tw - 6, h = l.th - 6;
        if (tex_.size() != std::size_t(TileCount()) || texW_ != w || texH_ != h) {
            ReleaseTextures();
            for (int s = 0; s < TileCount(); ++s) tex_.push_back(LoadRenderTexture(w, h));
            texW_ = w;
            texH_ = h;
        }
        const Camera3D cam = TileCamera(bounds_, m_.Pose(pose_).camera);
        for (std::size_t s = 0; s < tiles_.size(); ++s) {
            const Tile& t = tiles_[s];
            BeginTextureMode(tex_[s]);
            ClearBackground(Color{ 30, 33, 40, 255 });
            BeginMode3D(cam);
            if (t.model.Valid()) DrawModel(t.model.Get(), Vector3{ 0, 0, 0 }, 1.0f, WHITE);
            if (t.best.valid) {
                ex::DrawPlaneQuad(ex::ToPlane3(t.best.plane), ex::ToBox3(bounds_), Color{ 255, 230, 120, 50 },
                                  Color{ 255, 230, 120, 255 });
            }
            EndMode3D();
            EndTextureMode();
        }
        if (HasSahTile()) {
            const auto& sr = m_.SahRootSplit();
            BeginTextureMode(tex_[tiles_.size()]); // the SAH tile follows the family tiles
            ClearBackground(Color{ 30, 33, 40, 255 });
            BeginMode3D(cam);
            if (sahModel_.Valid()) DrawModel(sahModel_.Get(), Vector3{ 0, 0, 0 }, 1.0f, WHITE);
            DrawBoundingBox(sr.leftBox, Color{ 255, 190, 120, 255 });
            DrawBoundingBox(sr.rightBox, Color{ 140, 190, 255, 255 });
            EndMode3D();
            EndTextureMode();
        }
        if (HasTreeTile()) {
            BeginTextureMode(tex_[std::size_t(TileCount() - 1)]);
            ClearBackground(Color{ 30, 33, 40, 255 });
            BeginMode3D(cam);
            if (treeModel_.Valid()) DrawModel(treeModel_.Get(), Vector3{ 0, 0, 0 }, 1.0f, WHITE);
            EndMode3D();
            EndTextureMode();
        }
    }

    [[nodiscard]] bool HasSahTile() const noexcept { return m_.SahRootSplit().valid; }
    [[nodiscard]] bool HasTreeTile() const noexcept { return tree_.valid; }
    [[nodiscard]] int TileCount() const noexcept {
        return int(tiles_.size()) + (HasSahTile() ? 1 : 0) + (HasTreeTile() ? 1 : 0);
    }
    [[nodiscard]] const nosp::spatial::CollectionViewerModel::TreeTile& Tree() const noexcept { return tree_; }

    void SetPose(std::size_t i) {
        pose_ = i;
        tiles_.clear();
        const auto bests = m_.FamilyBests(i);
        const auto order = nosp::spatial::RankFamilyBests(bests);
        tiles_.resize(bests.size());
        for (std::size_t r = 0; r < order.size(); ++r) tiles_[order[r]].rank = r + 1;
        for (std::size_t s = 0; s < bests.size(); ++s) {
            tiles_[s].best = bests[s];
            if (bests[s].valid) {
                tiles_[s].model = ex::BuildSideColoredModel(m_.Triangles(), ex::ToPlane3(bests[s].plane), kLeft, kRight,
                                                            colors_);
            } else {
                tiles_[s].model = ex::BuildTriangleModel(m_.Triangles(), Color{ 150, 160, 180, 255 });
            }
        }
        // SAH-root tile: the baseline tree's root subtrees (left = orange, right = blue).
        const auto& sr = m_.SahRootSplit();
        if (sahModel_.Valid() == false && sr.valid) {
            std::vector<Color> cols(sr.inLeft.size());
            for (std::size_t k = 0; k < cols.size(); ++k) cols[k] = sr.inLeft[k] ? kLeft : kRight;
            sahModel_ = ex::BuildTriangleModel(m_.Triangles(), cols);
        }
        tree_ = {};
        treeModel_ = {};
        if (m_.HasHier()) {
            tree_ = m_.TreeAt(i);
            if (tree_.valid) {
                static const Color kPalette[15] = {
                    { 235, 150, 80, 255 }, { 90, 150, 235, 255 }, { 120, 210, 130, 255 }, { 230, 110, 160, 255 },
                    { 240, 210, 90, 255 }, { 150, 120, 230, 255 }, { 90, 210, 210, 255 }, { 220, 90, 80, 255 },
                    { 170, 200, 90, 255 }, { 200, 160, 120, 255 }, { 120, 160, 200, 255 }, { 210, 130, 220, 255 },
                    { 160, 160, 160, 255 }, { 250, 180, 140, 255 }, { 110, 130, 170, 255 } };
                std::vector<Color> cols(tree_.region.size());
                for (std::size_t k = 0; k < cols.size(); ++k) cols[k] = kPalette[tree_.region[k] % 15];
                treeModel_ = ex::BuildTriangleModel(m_.Triangles(), cols);
            }
        }
        focusCand_ = {};
        focusLoaded_ = false;
    }

    void DrawGallery() {
        const auto& rec = m_.Record(pose_);
        const int n = int(tiles_.size());
        const Layout l = LayoutFor(TileCount());
        const int cols = l.cols, top = l.top, barH = l.barH, tw = l.tw, th = l.th;
        char line[200];
        for (int s = 0; s < n; ++s) {
            const int x = 8 + (s % cols) * tw, y = top + (s / cols) * th;
            const Tile& t = tiles_[std::size_t(s)];
            if (std::size_t(s) < tex_.size()) {
                const RenderTexture2D& rt = tex_[std::size_t(s)];
                // Render textures are stored bottom-up: flip vertically when drawing.
                DrawTextureRec(rt.texture, Rectangle{ 0, 0, float(rt.texture.width), -float(rt.texture.height) },
                               Vector2{ float(x), float(y) }, WHITE);
            }
            DrawRectangleLines(x, y, tw - 6, th - 6, t.rank == 1 ? Color{ 255, 230, 120, 255 } : Color{ 70, 75, 90, 255 });
            if (t.best.valid) {
                std::snprintf(line, sizeof(line), "%d  %s   rank %zu   #%u", s + 1, t.best.name.c_str(), t.rank,
                              t.best.index);
                DrawText(line, x + 6, y + 6, 14, RAYWHITE);
                std::snprintf(line, sizeof(line), "cost %.1f   C/SAH %.4f   L/R %u/%u", double(t.best.cost),
                              rec.sahCost > 0.0f ? double(t.best.cost) / double(rec.sahCost) : 0.0, t.best.leftCount,
                              t.best.rightCount);
                DrawText(line, x + 6, y + 24, 14, Color{ 200, 205, 215, 255 });
            } else {
                std::snprintf(line, sizeof(line), "%d  %s   unavailable", s + 1, t.best.name.c_str());
                DrawText(line, x + 6, y + 6, 14, RAYWHITE);
                DrawText("no finite candidate at this pose", x + 6, y + 24, 14, Color{ 200, 205, 215, 255 });
            }
        }
        if (HasSahTile()) {
            const int s = n;
            const int x = 8 + (s % cols) * tw, y = top + (s / cols) * th;
            const RenderTexture2D& rt = tex_[tiles_.size()];
            DrawTextureRec(rt.texture, Rectangle{ 0, 0, float(rt.texture.width), -float(rt.texture.height) },
                           Vector2{ float(x), float(y) }, WHITE);
            DrawRectangleLines(x, y, tw - 6, th - 6, Color{ 160, 160, 170, 255 });
            const auto& sr = m_.SahRootSplit();
            DrawText("SAH root (the baseline, C/SAH = 1)", x + 6, y + 6, 14, RAYWHITE);
            std::snprintf(line, sizeof(line), "cost %.1f   axis %c   L/R %u/%u", double(rec.sahCost),
                          "XYZ"[sr.axis % 3], sr.leftCount, sr.rightCount);
            DrawText(line, x + 6, y + 24, 14, Color{ 200, 205, 215, 255 });
            DrawText("centroid-bin partition: root subtrees + their boxes", x + 6, y + 42, 12, Color{ 180, 185, 195, 255 });
        }
        if (HasTreeTile()) {
            const int s = TileCount() - 1;
            const int x = 8 + (s % cols) * tw, y = top + (s / cols) * th;
            const RenderTexture2D& rt = tex_[std::size_t(s)];
            DrawTextureRec(rt.texture, Rectangle{ 0, 0, float(rt.texture.width), -float(rt.texture.height) },
                           Vector2{ float(x), float(y) }, WHITE);
            DrawRectangleLines(x, y, tw - 6, th - 6, Color{ 160, 160, 170, 255 });
            DrawText("label tree, depth 3 (labeler, .hier)", x + 6, y + 6, 14, RAYWHITE);
            std::snprintf(line, sizeof(line), "cost %.1f   C/SAH %.4f   regions %u", double(tree_.cost),
                          rec.sahCost > 0.0f ? double(tree_.cost) / double(rec.sahCost) : 0.0, tree_.regions);
            DrawText(line, x + 6, y + 24, 14, Color{ 200, 205, 215, 255 });
            static const char* kFam[5] = { "axis", "view_depth", "camera_frame", "free_oriented", "pca" };
            std::string fams = "nodes:";
            for (int f : tree_.familyId) {
                fams += " ";
                fams += f >= 0 && f < 5 ? kFam[f] : "-";
            }
            DrawText(fams.c_str(), x + 6, y + 42, 12, Color{ 180, 185, 195, 255 });
            std::snprintf(line, sizeof(line), "forced %u   refused %u (SAH below a refused node)", tree_.forcedNodes,
                          tree_.refusedNodes);
            DrawText(line, x + 6, y + 58, 12, Color{ 180, 185, 195, 255 });
        }
        // Ranking bar: cost / SAH per tile, best first; the SAH line at 1.0.
        const int by = kH - barH - 4;
        DrawRectangle(8, by, kW - 16, barH - 8, Color{ 12, 14, 18, 230 });
        DrawText("ranking (cost / SAH, best first; white line = SAH)", 16, by + 6, 14, Color{ 200, 205, 215, 255 });
        float lo = 1.0f, hi = 1.0f;
        for (const Tile& t : tiles_) {
            if (t.best.valid && rec.sahCost > 0.0f) {
                lo = std::min(lo, t.best.cost / rec.sahCost);
                hi = std::max(hi, t.best.cost / rec.sahCost);
            }
        }
        lo -= 0.01f;
        hi += 0.01f;
        const int bx = 200, bw = kW - 240;
        auto X = [&](float v) { return bx + int(float(bw) * (v - lo) / std::max(1e-6f, hi - lo)); };
        const auto order = nosp::spatial::RankFamilyBests([&] {
            std::vector<ViewerFamilyBest> b;
            for (const Tile& t : tiles_) b.push_back(t.best);
            return b;
        }());
        for (std::size_t r = 0; r < order.size(); ++r) {
            const Tile& t = tiles_[order[r]];
            const int yy = by + 26 + int(r) * 18;
            DrawText(t.best.name.c_str(), 16, yy, 14, Color{ 190, 195, 205, 255 });
            if (t.best.valid && rec.sahCost > 0.0f) {
                const float v = t.best.cost / rec.sahCost;
                DrawRectangle(bx, yy + 2, std::max(1, X(v) - bx), 12,
                              v < 1.0f ? Color{ 90, 210, 120, 255 } : Color{ 235, 110, 90, 255 });
                std::snprintf(line, sizeof(line), "%.4f", double(v));
                DrawText(line, X(v) + 6, yy, 14, RAYWHITE);
            }
        }
        DrawLine(X(1.0f), by + 24, X(1.0f), by + barH - 12, WHITE);
    }

    void DrawFocus(std::size_t slot) {
        if (!focusLoaded_ || focusSlot_ != slot) {
            focusCand_ = m_.CandidatesOf(pose_, slot);
            focusSlot_ = slot;
            focusLoaded_ = true;
            focusModelBuilt_ = false;
            const Tile& t = tiles_[slot];
            scrub_ = t.best.valid ? t.best.index : 0;
            slideDist_.clear();
            (void)m_.SlideCurve(pose_, &slideDist_);
        }
        if (focusCand_.planes.empty()) return;
        if (IsKeyPressed(KEY_RIGHT) || IsKeyDown(KEY_RIGHT)) scrub_ = std::min(scrub_ + 1, focusCand_.planes.size() - 1);
        if ((IsKeyPressed(KEY_LEFT) || IsKeyDown(KEY_LEFT)) && scrub_ > 0) --scrub_;
        const auto& rec = m_.Record(pose_);
        const bool slide = slideDist_.size() == focusCand_.costs.size() && focusCand_.name == "view_depth";
        const nosp::spatial::SplitPlane& p = focusCand_.planes[scrub_];
        const float cost = focusCand_.costs[scrub_];
        const Camera3D cam = TileCamera(bounds_, m_.Pose(pose_).camera);
        if (!focusModelBuilt_ || focusModelScrub_ != scrub_) {
            focusModel_ = ex::BuildSideColoredModel(m_.Triangles(), ex::ToPlane3(p), kLeft, kRight, focusColors_);
            focusModelScrub_ = scrub_;
            focusModelBuilt_ = true;
        }
        BeginMode3D(cam);
        // Both faces, as the legacy per-triangle loop drew them (it emitted each
        // triangle in both windings); raylib culls back faces by default.
        rlDisableBackfaceCulling();
        if (focusModel_.Valid()) DrawModel(focusModel_.Get(), Vector3{ 0.0f, 0.0f, 0.0f }, 1.0f, WHITE);
        rlEnableBackfaceCulling();
        ex::DrawPlaneQuad(ex::ToPlane3(p), ex::ToBox3(bounds_), Color{ 255, 230, 120, 60 }, Color{ 255, 230, 120, 255 });
        EndMode3D();
        char line[220];
        const Tile& t = tiles_[slot];
        std::snprintf(line, sizeof(line), "focus: %s   candidate %zu / %zu   %s   (best #%u, cost %.1f)",
                      focusCand_.name.c_str(), scrub_, focusCand_.planes.size() - 1,
                      std::isfinite(cost) ? "" : nosp::spatial::CandidateReasonLabel(focusCand_.reasons[scrub_], slide),
                      t.best.index,
                      double(t.best.cost));
        DrawText(line, 12, 44, 16, RAYWHITE);
        if (std::isfinite(cost)) {
            std::snprintf(line, sizeof(line), "cost %.1f   C/SAH %.4f", double(cost),
                          rec.sahCost > 0.0f ? double(cost) / double(rec.sahCost) : 0.0);
            DrawText(line, 12, 66, 16, Color{ 255, 230, 120, 255 });
        }
        // Cost strip of every candidate (scoreable ones as dots), the scrub cursor, the SAH line.
        const int sx = 12, sy = kH - 170, sw = kW - 24, sh = 140;
        DrawRectangle(sx, sy, sw, sh, Color{ 12, 14, 18, 230 });
        DrawText(slide ? "camera-to-object slide: cost vs camera distance (bottom row: blue = camera side empty, "
                         "red = far side empty, grey = under the guard)"
                       : "candidate costs in the family's order (bottom row: not scoreable, coloured by reason)",
                 sx + 6, sy + 4, 14, Color{ 200, 205, 215, 255 });
        float clo = rec.sahCost, chi = rec.sahCost;
        for (float v : focusCand_.costs) if (std::isfinite(v)) { clo = std::min(clo, v); chi = std::max(chi, v); }
        const std::size_t nC = focusCand_.costs.size();
        const float dmax = slide ? std::max(1e-6f, slideDist_.back()) : 1.0f;
        auto X = [&](std::size_t k) {
            const float f = slide ? slideDist_[k] / dmax : float(k) / float(std::max<std::size_t>(1, nC - 1));
            return sx + 10 + int(float(sw - 20) * f);
        };
        auto Y = [&](float v) { return sy + sh - 10 - int(float(sh - 34) * (v - clo) / std::max(1e-6f, chi - clo)); };
        DrawLine(sx + 10, Y(rec.sahCost), sx + sw - 10, Y(rec.sahCost), Color{ 160, 160, 170, 200 });
        for (std::size_t k = 0; k < nC; ++k) {
            if (std::isfinite(focusCand_.costs[k])) DrawCircle(X(k), Y(focusCand_.costs[k]), 2.0f, Color{ 255, 200, 80, 255 });
            else {
                const SplitReject r = focusCand_.reasons[k];
                const Color rc = r == SplitReject::LeftEmpty    ? Color{ 90, 150, 235, 255 }
                               : r == SplitReject::RightEmpty   ? Color{ 235, 90, 80, 255 }
                                                                : Color{ 120, 120, 130, 255 };
                DrawCircle(X(k), sy + sh - 8, 2.0f, rc);
            }
        }
        DrawLine(X(scrub_), sy + 22, X(scrub_), sy + sh - 4, WHITE);
    }

    [[nodiscard]] const std::vector<Tile>& Tiles() const noexcept { return tiles_; }

    void ReleaseTextures() {
        for (RenderTexture2D& t : tex_) UnloadRenderTexture(t);
        tex_.clear();
    }
    [[nodiscard]] std::size_t PoseIndex() const noexcept { return pose_; }

private:
    CollectionViewerModel& m_;
    BoundingBox bounds_;
    std::size_t pose_ = 0;
    std::vector<Tile> tiles_;
    std::vector<Color> colors_;
    std::vector<RenderTexture2D> tex_;
    nosp::render::ModelHandle sahModel_;
    nosp::spatial::CollectionViewerModel::TreeTile tree_;
    nosp::render::ModelHandle treeModel_;
    int texW_ = 0, texH_ = 0;
    CollectionViewerModel::FamilyCandidates focusCand_;
    std::vector<float> slideDist_;
    std::size_t focusSlot_ = 0, scrub_ = 0;
    bool focusLoaded_ = false;
    // Focus mesh: the side-coloured bunny for the scrubbed candidate, rebuilt
    // when the scrubber moves or the focus reloads (pose / family change).
    nosp::render::ModelHandle focusModel_;
    std::vector<Color> focusColors_;
    std::size_t focusModelScrub_ = 0;
    bool focusModelBuilt_ = false;
};

std::string TileJson(const CollectionViewerModel& m, std::size_t pose, const std::vector<Tile>& tiles,
                     const CollectionViewerModel::TreeTile* tree) {
    std::string out = "{\n  \"pose\": " + std::to_string(pose) + ",\n  \"sah_cost\": ";
    char buf[256];
    std::snprintf(buf, sizeof(buf), "%.9g", double(m.Record(pose).sahCost));
    out += buf;
    out += ",\n  \"tiles\": [\n";
    for (std::size_t s = 0; s < tiles.size(); ++s) {
        const ViewerFamilyBest& b = tiles[s].best;
        std::snprintf(buf, sizeof(buf),
                      "    {\"family\": \"%s\", \"family_id\": %u, \"rank\": %zu, \"valid\": %s, \"index\": %u, "
                      "\"cost\": %.9g, \"cost_over_sah\": %.9g, \"left\": %u, \"right\": %u, "
                      "\"plane\": [%.9g, %.9g, %.9g, %.9g]}%s\n",
                      b.name.c_str(), unsigned(b.familyId), tiles[s].rank, b.valid ? "true" : "false", b.index,
                      b.valid ? double(b.cost) : 0.0,
                      b.valid && m.Record(pose).sahCost > 0.0f ? double(b.cost) / double(m.Record(pose).sahCost) : 0.0,
                      b.leftCount, b.rightCount, double(b.plane.normal.x), double(b.plane.normal.y),
                      double(b.plane.normal.z), double(b.plane.d), s + 1 < tiles.size() ? "," : "");
        out += buf;
    }
    out += "  ],\n";
    const auto& sr = m.SahRootSplit();
    std::snprintf(buf, sizeof(buf), "  \"sah_root\": {\"valid\": %s, \"axis\": %u, \"left\": %u, \"right\": %u}",
                  sr.valid ? "true" : "false", unsigned(sr.axis), sr.leftCount, sr.rightCount);
    out += buf;
    if (tree != nullptr && tree->valid) {
        std::snprintf(buf, sizeof(buf), ",\n  \"label_tree\": {\"cost\": %.9g, \"cost_over_sah\": %.9g, \"regions\": %u, "
                      "\"forced\": %u, \"refused\": %u}",
                      double(tree->cost),
                      m.Record(pose).sahCost > 0.0f ? double(tree->cost) / double(m.Record(pose).sahCost) : 0.0,
                      tree->regions, tree->forcedNodes, tree->refusedNodes);
        out += buf;
    }
    out += "\n}\n";
    return out;
}

} // namespace

int main(int argc, char** argv) {
    std::string dataset, meshArg, exportDir, posesArg, shot, hierArg;
    long poseArg = 0, focusArg = -1;
    int smoke = -1;
    for (int i = 1; i < argc; ++i) {
        const std::string a = argv[i];
        auto next = [&]() -> const char* { return i + 1 < argc ? argv[++i] : nullptr; };
        const char* v = nullptr;
        if (a == "--dataset" && (v = next())) dataset = v;
        else if (a == "--mesh" && (v = next())) meshArg = v;
        else if (a == "--pose" && (v = next())) poseArg = std::strtol(v, nullptr, 10);
        else if (a == "--export-png" && (v = next())) exportDir = v;
        else if (a == "--poses" && (v = next())) posesArg = v;
        else if (a == "--smoke" && (v = next())) smoke = int(std::strtol(v, nullptr, 10));
        else if (a == "--smoke-shot" && (v = next())) shot = v;
        else if (a == "--focus" && (v = next())) focusArg = std::strtol(v, nullptr, 10);
        else if (a == "--hier" && (v = next())) hierArg = v;
        else { Usage(); return 3; }
    }
    if (dataset.empty() || (smoke != -1 && smoke <= 0) || (!posesArg.empty() && exportDir.empty()) ||
        (!shot.empty() && smoke <= 0)) {
        Usage();
        return 3;
    }
    nosp::spatial::DatasetProvenance prov;
    std::string err;
    if (!nosp::spatial::ReadProvenance(nosp::spatial::ProvenancePathFor(dataset), prov, &err)) {
        std::fprintf(stderr, "nosp_split_gallery: provenance: %s\n", err.c_str());
        return 3;
    }
    const std::string meshPath = meshArg.empty() ? prov.meshPath : meshArg;
    std::string sha;
    if (meshPath.empty() || !nosp::spatial::ComputeFileSha256Hex(meshPath, sha, &err) || sha != prov.meshSha256) {
        std::fprintf(stderr, "nosp_split_gallery: mesh '%s' missing or not the collected bytes\n", meshPath.c_str());
        return 2;
    }
    const nosp::render::MeshLoadResult mesh = nosp::render::LoadObjMesh(meshPath);
    if (!mesh.ok) {
        std::fprintf(stderr, "nosp_split_gallery: cannot load %s\n", meshPath.c_str());
        return 2;
    }
    CollectionViewerModel model;
    if (model.Load(dataset, mesh.mesh.triangles, err) != nosp::spatial::DatasetVerifyStatus::Ok || model.Count() == 0) {
        std::fprintf(stderr, "nosp_split_gallery: %s\n", err.empty() ? "dataset has no records" : err.c_str());
        return 3;
    }
    if (!hierArg.empty() && !model.LoadHier(hierArg, err)) {
        std::fprintf(stderr, "nosp_split_gallery: --hier: %s\n", err.c_str());
        return 3;
    }
    std::vector<std::size_t> exportPoses;
    if (!exportDir.empty()) {
        if (posesArg.empty()) {
            for (int k = 0; k < 6; ++k) exportPoses.push_back(std::size_t(k) * (model.Count() - 1) / 5);
        } else {
            std::size_t s = 0;
            while (s <= posesArg.size()) {
                const std::size_t c = posesArg.find(',', s);
                const std::string tok = posesArg.substr(s, c == std::string::npos ? std::string::npos : c - s);
                char* end = nullptr;
                const unsigned long p = std::strtoul(tok.c_str(), &end, 10);
                if (tok.empty() || *end != '\0' || p >= model.Count()) {
                    std::fprintf(stderr, "nosp_split_gallery: bad --poses entry '%s'\n", tok.c_str());
                    return 3;
                }
                exportPoses.push_back(std::size_t(p));
                if (c == std::string::npos) break;
                s = c + 1;
            }
        }
        std::error_code ec;
        std::filesystem::create_directories(exportDir, ec);
        if (ec) {
            std::fprintf(stderr, "nosp_split_gallery: cannot create %s\n", exportDir.c_str());
            return 3;
        }
    }

    SetConfigFlags(FLAG_MSAA_4X_HINT | FLAG_VSYNC_HINT);
    InitWindow(kW, kH, "NOSP split gallery -- every family at one collected pose");
    if (!IsWindowReady()) {
        std::fprintf(stderr, "nosp_split_gallery: no window could be created\n");
        return 2;
    }
    SetTargetFPS(60);
    SetExitKey(KEY_NULL);
    Gallery g(model, prov.sceneBounds);
    std::size_t pose = std::size_t(std::clamp<long>(poseArg, 0, long(model.Count()) - 1));
    g.SetPose(pose);
    long focus = (focusArg >= 0 && std::size_t(focusArg) < g.Tiles().size()) ? focusArg : -1;
    int frames = 0;
    std::size_t exportAt = 0;
    int exportFrame = 0;
    char line[200];
    while (!WindowShouldClose()) {
        if (!exportPoses.empty()) {
            if (exportFrame == 0) { pose = exportPoses[exportAt]; g.SetPose(pose); }
        } else {
            if (IsKeyPressed(KEY_PAGE_DOWN)) { pose = (pose + 1) % model.Count(); g.SetPose(pose); }
            if (IsKeyPressed(KEY_PAGE_UP)) { pose = (pose + model.Count() - 1) % model.Count(); g.SetPose(pose); }
            for (int k = 0; k < 9; ++k) {
                if (IsKeyPressed(KEY_ONE + k) && std::size_t(k) < g.Tiles().size()) focus = k;
            }
            if (IsKeyPressed(KEY_ENTER)) {
                for (std::size_t s = 0; s < g.Tiles().size(); ++s) if (g.Tiles()[s].rank == 1) focus = long(s);
            }
            if (IsKeyPressed(KEY_BACKSPACE)) focus = -1;
            if (IsKeyPressed(KEY_ESCAPE)) {
                if (focus >= 0) focus = -1;
                else break;
            }
        }
        if (focus < 0) g.RenderTiles();
        BeginDrawing();
        ClearBackground(Color{ 22, 24, 30, 255 });
        if (focus >= 0) g.DrawFocus(std::size_t(focus));
        else g.DrawGallery();
        DrawRectangle(0, 0, kW, 32, Color{ 12, 14, 18, 230 });
        std::snprintf(line, sizeof(line), "pose %zu / %zu   radius %.3f   SAH %.1f   %s", pose, model.Count() - 1,
                      double(model.Pose(pose).radius), double(model.Record(pose).sahCost),
                      focus >= 0 ? "LEFT/RIGHT scrub   BACKSPACE/ESC gallery"
                                 : "PAGE UP/DOWN pose   1..9 focus   ENTER focus best   ESC quit");
        DrawText(line, 12, 8, 16, RAYWHITE);
        EndDrawing();
        if (!exportPoses.empty()) {
            // Two frames per pose: the first uploads the tile models, the second is captured.
            if (++exportFrame == 2) {
                const std::string stem = (std::filesystem::path(exportDir) / ("pose_" + std::to_string(pose))).string();
                TakeScreenshot((stem + ".png").c_str());
                std::ofstream js(stem + ".json", std::ios::binary);
                js << TileJson(model, pose, g.Tiles(), &g.Tree());
                if (!js) {
                    std::fprintf(stderr, "nosp_split_gallery: cannot write %s.json\n", stem.c_str());
                    g.ReleaseTextures();
                    CloseWindow();
                    return 3;
                }
                exportFrame = 0;
                if (++exportAt == exportPoses.size()) break;
            }
            continue;
        }
        if (smoke > 0 && ++frames >= smoke) break;
    }
    if (smoke > 0 && !shot.empty()) TakeScreenshot(shot.c_str());
    g.ReleaseTextures();
    CloseWindow();
    if (!exportPoses.empty()) {
        std::printf("nosp_split_gallery: %zu poses exported to %s\n", exportPoses.size(), exportDir.c_str());
    }
    return 0;
}
