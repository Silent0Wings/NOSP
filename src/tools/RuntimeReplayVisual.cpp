#include "RuntimeReplayVisual.hpp"

#include "nosp/spatial/OptimalSliceEvaluator.hpp"

#include <raylib.h>

#include <algorithm>
#include <cmath>
#include <cstdio>

namespace nosp::tools {

namespace {

constexpr int kScreenW = 1280;
constexpr int kScreenH = 720;

/// Live split at frame `f`: the split of the last tree built at or before `f`
/// (a frame that builds a SAH tree, axis -1, clears it).
void LiveSplit(std::span<const nosp::neural::ReplayRow> rows, std::size_t f, int& axis, float& offset) {
    axis = -1;
    offset = 0.0f;
    for (std::size_t i = 0; i <= f && i < rows.size(); ++i) {
        if (rows[i].rebuildRan) {
            axis = rows[i].axis;
            offset = rows[i].offset;
        }
    }
}

void DrawSplitPlane(const BoundingBox& b, int axis, float t, Color fill, Color edge) {
    if (axis < 0 || axis > 2) return;
    const float lo[3] = { b.min.x, b.min.y, b.min.z };
    const float hi[3] = { b.max.x, b.max.y, b.max.z };
    const float d = lo[axis] + t * (hi[axis] - lo[axis]);
    const int u = (axis + 1) % 3, v = (axis + 2) % 3;
    Vector3 q[4];
    const float cu[4] = { lo[u], hi[u], hi[u], lo[u] };
    const float cv[4] = { lo[v], lo[v], hi[v], hi[v] };
    for (int k = 0; k < 4; ++k) {
        float p[3];
        p[axis] = d;
        p[u] = cu[k];
        p[v] = cv[k];
        q[k] = { p[0], p[1], p[2] };
    }
    DrawTriangle3D(q[0], q[1], q[2], fill);
    DrawTriangle3D(q[0], q[2], q[3], fill);
    DrawTriangle3D(q[2], q[1], q[0], fill);
    DrawTriangle3D(q[3], q[2], q[0], fill);
    for (int k = 0; k < 4; ++k) DrawLine3D(q[k], q[(k + 1) % 4], edge);
}

void DrawMeshShaded(std::span<const nosp::spatial::Triangle> tris) {
    const Vector3 light{ 0.4f, 0.8f, 0.45f };
    for (const auto& t : tris) {
        const Vector3 e1{ t.v1.x - t.v0.x, t.v1.y - t.v0.y, t.v1.z - t.v0.z };
        const Vector3 e2{ t.v2.x - t.v0.x, t.v2.y - t.v0.y, t.v2.z - t.v0.z };
        Vector3 n{ e1.y * e2.z - e1.z * e2.y, e1.z * e2.x - e1.x * e2.z, e1.x * e2.y - e1.y * e2.x };
        const float len = std::sqrt(n.x * n.x + n.y * n.y + n.z * n.z);
        const float lit = len > 0.0f ? std::fabs((n.x * light.x + n.y * light.y + n.z * light.z) / len) : 0.5f;
        const unsigned char c = static_cast<unsigned char>(70 + 150 * std::min(1.0f, lit));
        const Color col{ static_cast<unsigned char>(c * 0.75f), static_cast<unsigned char>(c * 0.85f), c, 255 };
        DrawTriangle3D(t.v0, t.v1, t.v2, col);
        DrawTriangle3D(t.v0, t.v2, t.v1, col);
    }
}

void Flag(int x, int y, const char* name, bool on, Color onColor) {
    DrawRectangle(x, y, 118, 22, on ? onColor : Color{ 50, 54, 62, 255 });
    DrawText(name, x + 8, y + 4, 14, on ? BLACK : Color{ 150, 150, 160, 255 });
}

} // namespace

int PlayReplayVisual(std::span<const nosp::spatial::Triangle> tris, std::span<const ReplayTrack> tracks,
                     const ReplayVisualOptions& options) {
    if (tracks.empty() || tris.empty()) return 0;
    const BoundingBox bounds = nosp::spatial::OptimalSliceEvaluator::ComputeSceneBounds(tris);
    const Vector3 c{ (bounds.min.x + bounds.max.x) * 0.5f, (bounds.min.y + bounds.max.y) * 0.5f,
                     (bounds.min.z + bounds.max.z) * 0.5f };
    const float ext = std::max({ bounds.max.x - bounds.min.x, bounds.max.y - bounds.min.y, bounds.max.z - bounds.min.z });

    SetConfigFlags(FLAG_MSAA_4X_HINT | FLAG_VSYNC_HINT);
    InitWindow(kScreenW, kScreenH, "NOSP runtime replay -- measured rows");
    if (!IsWindowReady()) {
        std::fprintf(stderr, "nosp_runtime_replay --visual: no window could be created\n");
        return 2;
    }
    SetTargetFPS(60);

    // Overview camera: fixed, far enough to show the bunny and the replay orbit.
    Camera3D overview{};
    overview.target = c;
    overview.position = { c.x + ext * 2.6f, c.y + ext * 1.6f, c.z + ext * 2.6f };
    overview.up = { 0.0f, 1.0f, 0.0f };
    overview.fovy = 45.0f;
    overview.projection = CAMERA_PERSPECTIVE;

    std::size_t track = 0, frame = 0;
    bool paused = false;
    int drawn = 0;
    double acc = 0.0;
    char line[256];
    while (!WindowShouldClose()) {
        const ReplayTrack& tr = tracks[track];
        const std::size_t n = tr.rows.size();
        if (IsKeyPressed(KEY_SPACE)) paused = !paused;
        if (IsKeyPressed(KEY_N)) { track = (track + 1) % tracks.size(); frame = 0; continue; }
        if (IsKeyPressed(KEY_RIGHT) && frame + 1 < n) ++frame;
        if (IsKeyPressed(KEY_LEFT) && frame > 0) --frame;
        if (!paused && options.smokeFrames <= 0) {
            acc += GetFrameTime() * double(tr.config.hz > 0.0f ? tr.config.hz : 60.0f);
            while (acc >= 1.0) { acc -= 1.0; frame = (frame + 1) % std::max<std::size_t>(1, n); }
        } else if (options.smokeFrames > 0) {
            frame = std::min<std::size_t>(std::size_t(drawn), n - 1);
        }
        const nosp::neural::ReplayRow& row = tr.rows[frame];
        int axis = -1;
        float offset = 0.0f;
        LiveSplit(tr.rows, frame, axis, offset);

        // Cumulative counters over frames 0..frame (the same fields Summarize counts).
        unsigned gates = 0, infer = 0, hits = 0, rebuilds = 0, suppressed = 0;
        double ratioSum = 0.0;
        for (std::size_t i = 0; i <= frame; ++i) {
            const auto& r = tr.rows[i];
            gates += r.gate;
            infer += r.inferenceRan;
            hits += r.cacheHit;
            rebuilds += r.rebuildRan;
            suppressed += (r.gate && !r.stabilizerAccepted);
            if (r.costSah > 0.0f) ratioSum += double(r.costTree) / double(r.costSah);
        }

        const Camera3D replayCam = nosp::neural::ReplayCamera(bounds, tr.config, std::uint32_t(frame));
        BeginDrawing();
        ClearBackground(Color{ 22, 24, 30, 255 });
        BeginMode3D(overview);
        DrawMeshShaded(tris);
        DrawBoundingBox(bounds, Color{ 90, 120, 160, 200 });
        DrawSplitPlane(bounds, axis, offset, Color{ 255, 200, 80, 70 }, Color{ 255, 200, 80, 255 });
        for (std::size_t i = 1; i <= frame; ++i) {
            const Camera3D a = nosp::neural::ReplayCamera(bounds, tr.config, std::uint32_t(i - 1));
            const Camera3D b = nosp::neural::ReplayCamera(bounds, tr.config, std::uint32_t(i));
            DrawLine3D(a.position, b.position, Color{ 120, 160, 220, 160 });
        }
        DrawLine3D(replayCam.position, replayCam.target, Color{ 255, 226, 120, 220 });
        DrawSphere(replayCam.position, ext * 0.02f, row.gate ? Color{ 255, 120, 90, 255 } : Color{ 120, 220, 160, 255 });
        EndMode3D();

        DrawRectangle(0, 0, kScreenW, 96, Color{ 12, 14, 18, 220 });
        std::snprintf(line, sizeof(line), "path %s (%zu/%zu)   frame %zu / %zu   %s   model %s",
                      std::string(nosp::neural::ReplayPathName(tr.config.path)).c_str(), track + 1, tracks.size(),
                      frame, n - 1, paused ? "PAUSED" : "playing", options.modelLabel.c_str());
        DrawText(line, 12, 8, 16, RAYWHITE);
        Flag(12, 34, "refit gate", row.gate, Color{ 255, 150, 110, 255 });
        Flag(136, 34, "cache hit", row.cacheHit, Color{ 120, 220, 160, 255 });
        Flag(260, 34, "inference", row.inferenceRan, Color{ 140, 180, 255, 255 });
        Flag(384, 34, "stab. accept", row.gate && row.stabilizerAccepted, Color{ 220, 200, 120, 255 });
        Flag(508, 34, "rebuild", row.rebuildRan, Color{ 255, 200, 80, 255 });
        std::snprintf(line, sizeof(line),
                      "so far: gate %u  inferences %u  cache hits %u  rebuilds %u  suppressed %u   "
                      "C/C_SAH now %.4f  mean %.4f   split %s t %.4f",
                      gates, infer, hits, rebuilds, suppressed,
                      row.costSah > 0.0f ? double(row.costTree) / double(row.costSah) : 0.0,
                      ratioSum / double(frame + 1), axis >= 0 ? (axis == 0 ? "X" : axis == 1 ? "Y" : "Z") : "SAH",
                      double(offset));
        DrawText(line, 12, 64, 14, Color{ 200, 205, 215, 255 });
        DrawText("SPACE pause  LEFT/RIGHT step  N next path  ESC quit   (every number is a measured ReplayRow)",
                 12, kScreenH - 22, 14, Color{ 150, 150, 160, 255 });
        EndDrawing();
        ++drawn;
        if (options.smokeFrames > 0 && drawn >= options.smokeFrames) break;
    }
    if (options.smokeFrames > 0 && !options.screenshot.empty()) TakeScreenshot(options.screenshot.c_str());
    CloseWindow();
    return 0;
}

} // namespace nosp::tools
