// nosp_collection_viewer -- collection-flow-viewer (replay mode): inspect every
// collected pose of a .nospds, across all its families, and prove the file equals
// a fresh evaluation.
//
//   nosp_collection_viewer --dataset P.nospds [--mesh OBJ] [--start I]
//                          [--verify-all [--max N]] [--smoke N [--smoke-shot PNG]]
//
// Window: the bunny side-coloured by the selected family's best plane at the
// collector's regenerated camera (frustum + optional ray grid), the 3x51 axis cost
// heatmap with the labeler's chosen cell outlined, every family's best (index, cost,
// cost / SAH, left / right counts), the camera-to-object slide curve when the
// sidecar holds view_depth camera_to_far, and a parity badge (P re-evaluates the
// pose through the collector's own path: MATCH or the first differing field).
// Keys: LEFT/RIGHT pose, SPACE autoplay, F family, R rays, P parity, S screenshot.
//
// --verify-all: headless, every record (or the first N) re-evaluated; exit 0 all
// MATCH, 1 any MISMATCH (each printed). --smoke N: draw N frames (checking parity
// of the first pose) and exit. Exit codes: 0 ok, 1 mismatch, 2 mesh missing / not
// the collected bytes / no window, 3 usage / I/O / unsupported provenance.

#include "nosp/camera/ViewpointMetricProfiler.hpp"
#include "nosp/render/MeshAsset.hpp"
#include "nosp/spatial/CollectionViewer.hpp"
#include "nosp/spatial/DatasetProvenance.hpp"

#include <raylib.h>

#include <algorithm>
#include <cmath>
#include <cstdio>
#include <cstdlib>
#include <string>
#include <vector>

namespace {

using nosp::spatial::CollectionViewerModel;
using nosp::spatial::ViewerParity;

constexpr int kW = 1400, kH = 820;

void Usage() {
    std::fprintf(stderr, "usage: nosp_collection_viewer --dataset P.nospds [--mesh OBJ] [--start I]\n"
                         "       [--verify-all [--max N]] [--smoke N [--smoke-shot PNG]]\n");
}

Color Heat(float x) { // x in [0, 1]: low cost = green, high = red
    x = std::clamp(x, 0.0f, 1.0f);
    return Color{ static_cast<unsigned char>(40 + 215 * x), static_cast<unsigned char>(200 - 150 * x), 70, 255 };
}

void DrawPlaneQuad(const nosp::spatial::SplitPlane& p, const BoundingBox& b, Color fill, Color edge) {
    const Vector3 n = p.normal;
    const float len = std::sqrt(n.x * n.x + n.y * n.y + n.z * n.z);
    if (!(len > 0.0f)) return;
    const Vector3 u0 = std::fabs(n.x) < 0.9f ? Vector3{ 1, 0, 0 } : Vector3{ 0, 1, 0 };
    Vector3 t1{ n.y * u0.z - n.z * u0.y, n.z * u0.x - n.x * u0.z, n.x * u0.y - n.y * u0.x };
    const float l1 = std::sqrt(t1.x * t1.x + t1.y * t1.y + t1.z * t1.z);
    t1 = { t1.x / l1, t1.y / l1, t1.z / l1 };
    const Vector3 nn{ n.x / len, n.y / len, n.z / len };
    const Vector3 t2{ nn.y * t1.z - nn.z * t1.y, nn.z * t1.x - nn.x * t1.z, nn.x * t1.y - nn.y * t1.x };
    const Vector3 c{ (b.min.x + b.max.x) * 0.5f, (b.min.y + b.max.y) * 0.5f, (b.min.z + b.max.z) * 0.5f };
    // Project the box centre onto the plane n.x = d (SplitPlane: h = n.x - d).
    const float h = (n.x * c.x + n.y * c.y + n.z * c.z - p.d) / (len * len);
    const Vector3 o{ c.x - n.x * h, c.y - n.y * h, c.z - n.z * h };
    const float dx = b.max.x - b.min.x, dy = b.max.y - b.min.y, dz = b.max.z - b.min.z;
    const float s = 0.6f * std::sqrt(dx * dx + dy * dy + dz * dz);
    Vector3 q[4];
    const float su[4] = { -s, s, s, -s }, sv[4] = { -s, -s, s, s };
    for (int k = 0; k < 4; ++k) {
        q[k] = { o.x + t1.x * su[k] + t2.x * sv[k], o.y + t1.y * su[k] + t2.y * sv[k], o.z + t1.z * su[k] + t2.z * sv[k] };
    }
    DrawTriangle3D(q[0], q[1], q[2], fill);
    DrawTriangle3D(q[0], q[2], q[3], fill);
    DrawTriangle3D(q[2], q[1], q[0], fill);
    DrawTriangle3D(q[3], q[2], q[0], fill);
    for (int k = 0; k < 4; ++k) DrawLine3D(q[k], q[(k + 1) % 4], edge);
}

int VerifyAll(CollectionViewerModel& m, std::uint32_t maxRecords) {
    const std::size_t n = maxRecords == 0 ? m.Count() : std::min<std::size_t>(maxRecords, m.Count());
    std::size_t matches = 0, mismatches = 0;
    std::string err;
    for (std::size_t i = 0; i < n; ++i) {
        if (!m.CheckParity(i, err)) {
            std::fprintf(stderr, "nosp_collection_viewer: record %zu: %s\n", i, err.c_str());
            return 3;
        }
        if (m.Parity(i) == ViewerParity::Match) {
            ++matches;
        } else {
            ++mismatches;
            std::printf("MISMATCH record %zu: %s\n", i, m.ParityDiff(i).c_str());
        }
    }
    std::printf("nosp_collection_viewer --verify-all: %zu records, %zu MATCH, %zu MISMATCH\n", n, matches, mismatches);
    return mismatches == 0 ? 0 : 1;
}

} // namespace

int main(int argc, char** argv) {
    std::string dataset, meshArg, shot;
    bool verifyAll = false;
    std::uint32_t maxRecords = 0;
    long start = 0;
    int smoke = -1;
    for (int i = 1; i < argc; ++i) {
        const std::string a = argv[i];
        auto next = [&]() -> const char* { return i + 1 < argc ? argv[++i] : nullptr; };
        const char* v = nullptr;
        if (a == "--dataset" && (v = next())) dataset = v;
        else if (a == "--mesh" && (v = next())) meshArg = v;
        else if (a == "--max" && (v = next())) maxRecords = std::uint32_t(std::strtoul(v, nullptr, 10));
        else if (a == "--start" && (v = next())) start = std::strtol(v, nullptr, 10);
        else if (a == "--smoke" && (v = next())) smoke = int(std::strtol(v, nullptr, 10));
        else if (a == "--smoke-shot" && (v = next())) shot = v;
        else if (a == "--verify-all") verifyAll = true;
        else { Usage(); return 3; }
    }
    if (dataset.empty() || (smoke != -1 && smoke <= 0) || (!shot.empty() && smoke <= 0)) {
        Usage();
        return 3;
    }
    nosp::spatial::DatasetProvenance prov;
    std::string err;
    if (!nosp::spatial::ReadProvenance(nosp::spatial::ProvenancePathFor(dataset), prov, &err)) {
        std::fprintf(stderr, "nosp_collection_viewer: provenance: %s\n", err.c_str());
        return 3;
    }
    const std::string meshPath = meshArg.empty() ? prov.meshPath : meshArg;
    std::string sha;
    if (meshPath.empty() || !nosp::spatial::ComputeFileSha256Hex(meshPath, sha, &err) || sha != prov.meshSha256) {
        std::fprintf(stderr, "nosp_collection_viewer: mesh '%s' missing or not the collected bytes\n", meshPath.c_str());
        return 2;
    }
    const nosp::render::MeshLoadResult mesh = nosp::render::LoadObjMesh(meshPath);
    if (!mesh.ok) {
        std::fprintf(stderr, "nosp_collection_viewer: cannot load %s\n", meshPath.c_str());
        return 2;
    }
    CollectionViewerModel model;
    if (model.Load(dataset, mesh.mesh.triangles, err) != nosp::spatial::DatasetVerifyStatus::Ok) {
        std::fprintf(stderr, "nosp_collection_viewer: %s\n", err.c_str());
        return 3;
    }
    if (model.Count() == 0) {
        std::fprintf(stderr, "nosp_collection_viewer: dataset has no records\n");
        return 3;
    }
    if (verifyAll) return VerifyAll(model, maxRecords);

    SetConfigFlags(FLAG_MSAA_4X_HINT | FLAG_VSYNC_HINT);
    InitWindow(kW, kH, "NOSP collection viewer -- replay of a collected dataset");
    if (!IsWindowReady()) {
        std::fprintf(stderr, "nosp_collection_viewer: no window could be created\n");
        return 2;
    }
    SetTargetFPS(60);
    const auto& tris = model.Triangles();
    const BoundingBox b = prov.sceneBounds;
    const Vector3 c{ (b.min.x + b.max.x) * 0.5f, (b.min.y + b.max.y) * 0.5f, (b.min.z + b.max.z) * 0.5f };
    const float ext = std::max({ b.max.x - b.min.x, b.max.y - b.min.y, b.max.z - b.min.z });
    std::size_t cur = std::size_t(std::clamp<long>(start, 0, long(model.Count()) - 1));
    std::size_t famSel = 0;
    bool autoplay = false, showRays = false;
    double acc = 0.0;
    int frames = 0;
    std::vector<nosp::spatial::ViewerFamilyBest> bests = model.FamilyBests(cur);
    std::size_t bestsFor = cur;
    std::vector<Ray> rays;
    char line[256];
    if (smoke > 0 && !model.CheckParity(cur, err)) std::fprintf(stderr, "parity: %s\n", err.c_str());

    while (!WindowShouldClose()) {
        if (IsKeyPressed(KEY_RIGHT)) cur = (cur + 1) % model.Count();
        if (IsKeyPressed(KEY_LEFT)) cur = (cur + model.Count() - 1) % model.Count();
        if (IsKeyPressed(KEY_SPACE)) autoplay = !autoplay;
        if (IsKeyPressed(KEY_R)) showRays = !showRays;
        if (IsKeyPressed(KEY_F)) famSel = (famSel + 1) % std::max<std::size_t>(1, bests.size());
        if (IsKeyPressed(KEY_P) && !model.CheckParity(cur, err)) std::fprintf(stderr, "parity: %s\n", err.c_str());
        if (autoplay) {
            acc += GetFrameTime();
            if (acc > 0.6) { acc = 0.0; cur = (cur + 1) % model.Count(); }
        }
        if (bestsFor != cur) { bests = model.FamilyBests(cur); bestsFor = cur; }
        const auto& rec = model.Record(cur);
        const Camera3D& pc = model.Pose(cur).camera;
        const auto& sel = bests[std::min(famSel, bests.size() - 1)];

        // Overview: behind and above the pose camera, so the camera and the bunny are both in view.
        Camera3D view{};
        view.target = c;
        const Vector3 dir{ pc.position.x - c.x, pc.position.y - c.y, pc.position.z - c.z };
        const float dl = std::max(1e-6f, std::sqrt(dir.x * dir.x + dir.y * dir.y + dir.z * dir.z));
        // Capped so the bunny stays readable at the outer shells (the pose camera may then be off-screen;
        // its look line still points at it).
        const float dist = std::clamp(dl * 1.6f, ext * 3.2f, ext * 4.5f);
        view.position = { c.x + dir.x / dl * dist + ext * 0.6f, c.y + dir.y / dl * dist + ext * 0.9f,
                          c.z + dir.z / dl * dist + ext * 0.6f };
        view.up = { 0, 1, 0 };
        view.fovy = 45.0f;
        view.projection = CAMERA_PERSPECTIVE;

        BeginDrawing();
        ClearBackground(Color{ 22, 24, 30, 255 });
        BeginMode3D(view);
        for (const auto& t : tris) {
            const Vector3 cen{ (t.v0.x + t.v1.x + t.v2.x) / 3, (t.v0.y + t.v1.y + t.v2.y) / 3, (t.v0.z + t.v1.z + t.v2.z) / 3 };
            const float h = sel.valid ? sel.plane.normal.x * cen.x + sel.plane.normal.y * cen.y +
                                            sel.plane.normal.z * cen.z - sel.plane.d
                                      : 0.0f;
            const Color col = !sel.valid ? Color{ 150, 160, 180, 255 }
                                         : (h >= 0.0f ? Color{ 235, 150, 80, 255 } : Color{ 90, 150, 235, 255 });
            DrawTriangle3D(t.v0, t.v1, t.v2, col);
            DrawTriangle3D(t.v0, t.v2, t.v1, col);
        }
        DrawBoundingBox(b, Color{ 90, 120, 160, 200 });
        if (sel.valid) DrawPlaneQuad(sel.plane, b, Color{ 255, 230, 120, 60 }, Color{ 255, 230, 120, 255 });
        DrawSphere(pc.position, ext * 0.025f, Color{ 255, 226, 120, 255 });
        DrawLine3D(pc.position, pc.target, Color{ 255, 226, 120, 200 });
        if (showRays) {
            nosp::camera::ViewpointMetricProfiler::GenerateRayGrid(pc, 16, prov.aspectRatio, rays, 0);
            for (const Ray& r : rays) {
                const float L = dl * 1.3f;
                DrawLine3D(r.position, Vector3{ r.position.x + r.direction.x * L, r.position.y + r.direction.y * L,
                                                r.position.z + r.direction.z * L },
                           Color{ 120, 200, 230, 50 });
            }
        }
        EndMode3D();

        // Header.
        DrawRectangle(0, 0, kW, 30, Color{ 12, 14, 18, 230 });
        std::snprintf(line, sizeof(line), "pose %zu / %zu   radius %.3f   %s   family [%s]   rays %s", cur,
                      model.Count() - 1, double(model.Pose(cur).radius), autoplay ? "autoplay" : "paused",
                      sel.name.c_str(), showRays ? "on" : "off");
        DrawText(line, 12, 8, 16, RAYWHITE);
        // Parity badge.
        const ViewerParity par = model.Parity(cur);
        const Color pcol = par == ViewerParity::Match ? Color{ 90, 210, 120, 255 }
                         : par == ViewerParity::Mismatch ? Color{ 235, 80, 70, 255 } : Color{ 90, 90, 100, 255 };
        std::snprintf(line, sizeof(line), "%s", par == ViewerParity::Match ? "MATCH (fresh evaluation)"
                                              : par == ViewerParity::Mismatch ? ("MISMATCH: " + model.ParityDiff(cur)).c_str()
                                                                              : "parity unchecked (P)");
        DrawRectangle(kW - 330, 4, 320, 22, pcol);
        DrawText(line, kW - 322, 8, 14, BLACK);

        // Family table.
        DrawRectangle(8, 38, 520, 26 + 18 * int(bests.size()), Color{ 12, 14, 18, 210 });
        std::snprintf(line, sizeof(line), "record: best axis %u t %.4f  cost %.1f  SAH %.1f  headroom %.2f %%",
                      rec.bestAxis, double(rec.bestT), double(rec.bestCost), double(rec.sahCost), double(rec.headroomPct));
        DrawText(line, 14, 44, 14, Color{ 220, 220, 230, 255 });
        for (std::size_t f = 0; f < bests.size(); ++f) {
            const auto& fb = bests[f];
            if (fb.valid) {
                std::snprintf(line, sizeof(line), "%c %-14s #%-4u cost %9.1f  C/SAH %.4f  L/R %u/%u",
                              f == famSel ? '>' : ' ', fb.name.c_str(), fb.index, double(fb.cost),
                              rec.sahCost > 0.0f ? double(fb.cost) / double(rec.sahCost) : 0.0, fb.leftCount,
                              fb.rightCount);
            } else {
                std::snprintf(line, sizeof(line), "%c %-14s no finite candidate", f == famSel ? '>' : ' ', fb.name.c_str());
            }
            DrawText(line, 14, 62 + 18 * int(f), 14, f == famSel ? Color{ 255, 230, 120, 255 } : Color{ 190, 195, 205, 255 });
        }

        // Axis heatmap 3 x 51 with the argmin outlined.
        const int hx = 8, hy = kH - 120, cw = 9, ch = 22;
        float lo = INFINITY, hi = -INFINITY;
        for (float v : rec.costVector) if (std::isfinite(v)) { lo = std::min(lo, v); hi = std::max(hi, v); }
        DrawText("axis cost heatmap (X / Y / Z rows, t left to right; outlined: the labeler's choice)", hx, hy - 18, 14,
                 Color{ 190, 195, 205, 255 });
        const int am = model.LabelerAxisIndex(cur);
        for (int k = 0; k < int(nosp::spatial::kCandidateCount); ++k) {
            const int row = k / 51, col = k % 51;
            const float v = rec.costVector[k];
            const Color cc = std::isfinite(v) ? Heat(hi > lo ? (v - lo) / (hi - lo) : 0.0f) : Color{ 50, 50, 56, 255 };
            DrawRectangle(hx + col * cw, hy + row * ch, cw - 1, ch - 2, cc);
            if (k == am) DrawRectangleLines(hx + col * cw - 1, hy + row * ch - 1, cw + 1, ch, WHITE);
        }

        // Slide curve (view_depth camera_to_far), cost vs camera distance with the SAH line.
        std::vector<float> dists;
        const std::vector<float> curve = model.SlideCurve(cur, &dists);
        if (!curve.empty()) {
            const int px = kW - 470, py = kH - 200, pw = 450, ph = 160;
            DrawRectangle(px, py, pw, ph, Color{ 12, 14, 18, 210 });
            DrawText("view_depth slide: cost vs camera distance (grey = one-sided)", px + 6, py + 4, 12, RAYWHITE);
            float clo = rec.sahCost, chi = rec.sahCost;
            for (float v : curve) if (std::isfinite(v)) { clo = std::min(clo, v); chi = std::max(chi, v); }
            // x spans the scoreable stations (plus a margin); one-sided stations before them
            // are drawn at the left edge in grey.
            float dmin = dists.empty() ? 0.0f : dists.back(), dmax = dists.empty() ? 1.0f : dists.back();
            for (std::size_t k = 0; k < curve.size() && k < dists.size(); ++k) if (std::isfinite(curve[k])) dmin = std::min(dmin, dists[k]);
            dmin = std::max(0.0f, dmin - 0.1f * (dmax - dmin));
            auto X = [&](float d) { return px + 8 + int((pw - 16) * std::clamp((d - dmin) / std::max(1e-6f, dmax - dmin), 0.0f, 1.0f)); };
            auto Y = [&](float v) { return py + ph - 10 - int((ph - 30) * ((v - clo) / std::max(1e-6f, chi - clo))); };
            DrawLine(px + 8, Y(rec.sahCost), px + pw - 8, Y(rec.sahCost), Color{ 160, 160, 170, 200 });
            for (std::size_t k = 0; k < curve.size() && k < dists.size(); ++k) {
                if (std::isfinite(curve[k])) DrawCircle(X(dists[k]), Y(curve[k]), 2.5f, Color{ 255, 200, 80, 255 });
                else DrawCircle(X(dists[k]), py + ph - 10, 2.0f, Color{ 90, 90, 100, 255 });
            }
        }
        DrawText("LEFT/RIGHT pose  SPACE autoplay  F family  R rays  P parity  S screenshot  ESC quit", 540, kH - 22, 14,
                 Color{ 150, 150, 160, 255 });
        EndDrawing();
        if (IsKeyPressed(KEY_S)) {
            std::snprintf(line, sizeof(line), "collection_viewer_pose%zu.png", cur);
            TakeScreenshot(line);
        }
        if (smoke > 0 && ++frames >= smoke) break;
    }
    if (smoke > 0 && !shot.empty()) TakeScreenshot(shot.c_str());
    CloseWindow();
    return 0;
}
