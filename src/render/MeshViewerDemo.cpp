// nosp_mesh_viewer: general quick-look viewer for any repository mesh.
//
// Loads meshes through the shared CPU loader (render/MeshAsset: extension-
// agnostic, so `*.obj.txt` works) and never substitutes synthetic geometry: a
// mesh that cannot be loaded is an error (exit 2), not a fallback.
//
// Usage: nosp_mesh_viewer [--mesh NAME|PATH] [--list] [--smoke <frames>]
//   --mesh NAME   a catalog name (file stem, e.g. bunny, dragon,
//                 elongated_diagonal) or a path to an OBJ / OBJ.txt file.
//                 Default: bunny.
//   --list        print every mesh found in the catalog folders and exit.
//   --smoke N     run N frames, take the clean-exit path, print "SMOKE OK".
//
// Catalog folders (resolved by walking up from the working directory):
//   external/3d/, assets/models/  -- every *.obj and *.obj.txt file in them.
//
// Controls: drag = orbit, wheel = zoom, N / P = next / previous catalog mesh,
//           W = wireframe, B = bounding box, SPACE = pause auto-orbit, ESC = quit.
//
// The meshes carry no normals, so flat shading is baked into vertex colours
// from each triangle's face normal; the default shader then needs no lights.

#include "nosp/render/MeshAsset.hpp"

#include "raylib.h"
#include "raymath.h"

#include <algorithm>
#include <cmath>
#include <cstdio>
#include <cstdlib>
#include <cstring>
#include <filesystem>
#include <string>
#include <utility>
#include <vector>

namespace {

namespace fs = std::filesystem;
using nosp::render::MeshData;

constexpr const char* kCatalogDirs[] = { "external/3d", "assets/models" };
constexpr const char* kDefaultMesh = "bunny";
constexpr int kScreenWidth = 1280;
constexpr int kScreenHeight = 800;

struct CatalogEntry {
    std::string name; ///< File stem without .obj / .obj.txt
    std::string path; ///< Resolved path on disk
};

/// "dragon.obj.txt" -> "dragon", "beam.obj" -> "beam", anything else -> "".
std::string MeshStem(const std::string& filename) {
    for (const char* ext : { ".obj.txt", ".obj" }) {
        const std::size_t n = std::strlen(ext);
        if (filename.size() > n && filename.compare(filename.size() - n, n, ext) == 0) {
            return filename.substr(0, filename.size() - n);
        }
    }
    return {};
}

/// Directory counterpart of `ResolveAssetPath` (which matches regular files
/// only): walk up from the working directory until \p relativeDir exists.
std::string ResolveAssetDir(const char* relativeDir) {
    std::error_code ec;
    fs::path dir = fs::current_path(ec);
    if (ec) return {};
    for (;;) {
        const fs::path candidate = dir / relativeDir;
        if (fs::is_directory(candidate, ec)) return candidate.string();
        const fs::path parent = dir.parent_path();
        if (parent.empty() || parent == dir) return {};
        dir = parent;
    }
}

std::vector<CatalogEntry> DiscoverCatalog() {
    std::vector<CatalogEntry> entries;
    for (const char* dir : kCatalogDirs) {
        const std::string resolved = ResolveAssetDir(dir);
        if (resolved.empty()) continue;
        std::error_code ec;
        for (const auto& item : fs::directory_iterator(resolved, ec)) {
            if (!item.is_regular_file(ec)) continue;
            const std::string stem = MeshStem(item.path().filename().string());
            if (!stem.empty()) entries.push_back({ stem, item.path().generic_string() });
        }
    }
    std::sort(entries.begin(), entries.end(),
              [](const CatalogEntry& a, const CatalogEntry& b) { return a.name < b.name; });
    return entries;
}

/// Catalog name first, then a literal path. Returns -1 when neither matches;
/// a literal path is appended to the catalog so N / P can still cycle from it.
int ResolveMesh(const std::string& spec, std::vector<CatalogEntry>& catalog) {
    for (std::size_t i = 0; i < catalog.size(); ++i) {
        if (catalog[i].name == spec) return static_cast<int>(i);
    }
    std::error_code ec;
    if (fs::is_regular_file(spec, ec)) {
        const fs::path p(spec);
        std::string stem = MeshStem(p.filename().string());
        catalog.push_back({ stem.empty() ? p.filename().string() : stem, p.generic_string() });
        return static_cast<int>(catalog.size()) - 1;
    }
    return -1;
}

/// Owns the GPU copy of one mesh (strict RAII: UnloadModel in the destructor).
class GpuMesh {
public:
    GpuMesh() = default;
    explicit GpuMesh(const MeshData& mesh) {
        const int tris = static_cast<int>(mesh.TriangleCount());
        if (tris == 0) return;
        Mesh m{};
        m.triangleCount = tris;
        m.vertexCount = tris * 3;
        m.vertices = static_cast<float*>(MemAlloc(static_cast<unsigned>(m.vertexCount) * 3u * sizeof(float)));
        m.normals = static_cast<float*>(MemAlloc(static_cast<unsigned>(m.vertexCount) * 3u * sizeof(float)));
        m.colors = static_cast<unsigned char*>(MemAlloc(static_cast<unsigned>(m.vertexCount) * 4u));

        const Vector3 key = Vector3Normalize({ 0.5f, 1.0f, 0.7f });
        const Vector3 fill = Vector3Normalize({ -0.6f, 0.2f, -0.5f });
        for (int t = 0; t < tris; ++t) {
            const auto& tri = mesh.triangles[static_cast<std::size_t>(t)];
            const Vector3 p[3] = { tri.v0, tri.v1, tri.v2 };
            const Vector3 n = Vector3Normalize(
                Vector3CrossProduct(Vector3Subtract(p[1], p[0]), Vector3Subtract(p[2], p[0])));
            // abs() on the key light: scanned meshes have mixed winding, and a
            // one-sided term would paint half the surface black.
            const float shade = std::min(1.0f, 0.18f + 0.65f * std::fabs(Vector3DotProduct(n, key)) +
                                                   0.25f * std::max(0.0f, Vector3DotProduct(n, fill)));
            for (int k = 0; k < 3; ++k) {
                const int i = 3 * t + k;
                m.vertices[3 * i + 0] = p[k].x;
                m.vertices[3 * i + 1] = p[k].y;
                m.vertices[3 * i + 2] = p[k].z;
                m.normals[3 * i + 0] = n.x;
                m.normals[3 * i + 1] = n.y;
                m.normals[3 * i + 2] = n.z;
                m.colors[4 * i + 0] = static_cast<unsigned char>(20.0f + 90.0f * shade);
                m.colors[4 * i + 1] = static_cast<unsigned char>(20.0f + 200.0f * shade);
                m.colors[4 * i + 2] = static_cast<unsigned char>(20.0f + 150.0f * shade);
                m.colors[4 * i + 3] = 255;
            }
        }
        UploadMesh(&m, false);
        model_ = LoadModelFromMesh(m);
        loaded_ = true;
    }
    ~GpuMesh() { Release(); }
    GpuMesh(const GpuMesh&) = delete;
    GpuMesh& operator=(const GpuMesh&) = delete;
    GpuMesh(GpuMesh&& other) noexcept : model_(other.model_), loaded_(std::exchange(other.loaded_, false)) {}
    GpuMesh& operator=(GpuMesh&& other) noexcept {
        if (this != &other) {
            Release();
            model_ = other.model_;
            loaded_ = std::exchange(other.loaded_, false);
        }
        return *this;
    }
    [[nodiscard]] bool Loaded() const noexcept { return loaded_; }
    [[nodiscard]] const Model& Get() const noexcept { return model_; }

private:
    void Release() noexcept {
        if (loaded_) UnloadModel(model_);
        loaded_ = false;
    }
    Model model_{};
    bool loaded_ = false;
};

struct ViewedMesh {
    std::string name, path;
    std::size_t vertices = 0, triangles = 0, rejectedFaces = 0;
    float originalRadius = 0.0f;
    BoundingBox bounds{}; ///< Normalized frame (unit bounding sphere)
    GpuMesh gpu;
};

/// Load through the shared CPU loader, normalize to the unit sphere, upload.
/// Returns false (and prints why) when the file is missing or has no geometry.
bool LoadViewedMesh(const CatalogEntry& entry, ViewedMesh& out) {
    nosp::render::MeshLoadResult load = nosp::render::LoadObjMesh(entry.path);
    if (!load.ok) {
        std::fprintf(stderr, "[mesh_viewer] cannot read %s\n", entry.path.c_str());
        return false;
    }
    if (load.mesh.Empty()) {
        std::fprintf(stderr, "[mesh_viewer] %s parsed to zero triangles\n", entry.path.c_str());
        return false;
    }
    const float radius = load.mesh.BoundingRadius();
    (void)nosp::render::NormalizeToUnitSphere(load.mesh);

    out.name = entry.name;
    out.path = entry.path;
    out.vertices = load.mesh.VertexCount();
    out.triangles = load.mesh.TriangleCount();
    out.rejectedFaces = load.mesh.stats.rejectedFaces;
    out.originalRadius = radius;
    out.bounds = load.mesh.bounds;
    out.gpu = GpuMesh(load.mesh);
    std::printf("[mesh_viewer] %s: %zu vertices, %zu triangles, %zu rejected faces, R = %.4f (%s)\n",
                out.name.c_str(), out.vertices, out.triangles, out.rejectedFaces,
                static_cast<double>(radius), out.path.c_str());
    return true;
}

} // namespace

int main(int argc, char** argv) {
    std::string meshSpec = kDefaultMesh;
    bool listOnly = false;
    int smokeFrames = 0;
    for (int i = 1; i < argc; ++i) {
        if (std::strcmp(argv[i], "--mesh") == 0 && i + 1 < argc) {
            meshSpec = argv[++i];
        } else if (std::strcmp(argv[i], "--list") == 0) {
            listOnly = true;
        } else if (std::strcmp(argv[i], "--smoke") == 0 && i + 1 < argc) {
            const long v = std::strtol(argv[++i], nullptr, 10);
            smokeFrames = (v > 0) ? static_cast<int>(v) : 1;
        } else {
            std::fprintf(stderr,
                         "usage: nosp_mesh_viewer [--mesh NAME|PATH] [--list] [--smoke <frames>]\n");
            return 2;
        }
    }

    std::vector<CatalogEntry> catalog = DiscoverCatalog();
    if (listOnly) {
        for (const CatalogEntry& e : catalog) std::printf("%-24s %s\n", e.name.c_str(), e.path.c_str());
        return 0;
    }
    int current = ResolveMesh(meshSpec, catalog);
    if (current < 0) {
        std::fprintf(stderr, "[mesh_viewer] no mesh named or found at '%s'. Known meshes:\n",
                     meshSpec.c_str());
        for (const CatalogEntry& e : catalog) std::fprintf(stderr, "  %s\n", e.name.c_str());
        return 2;
    }

    SetTraceLogLevel(LOG_WARNING);
    InitWindow(kScreenWidth, kScreenHeight, "NOSP mesh viewer");
    SetTargetFPS(60);

    int exitCode = 0;
    {
        ViewedMesh viewed;
        if (!LoadViewedMesh(catalog[static_cast<std::size_t>(current)], viewed)) {
            exitCode = 2;
        } else {
            Camera3D cam{};
            cam.target = { 0.0f, 0.0f, 0.0f };
            cam.up = { 0.0f, 1.0f, 0.0f };
            cam.fovy = 45.0f;
            cam.projection = CAMERA_PERSPECTIVE;
            float yaw = 0.8f, pitch = 0.35f, dist = 3.1f;
            bool wire = false, showBox = true, paused = false;
            int frame = 0;

            while (!WindowShouldClose()) {
                if (smokeFrames > 0 && frame++ >= smokeFrames) break;

                // Mesh cycling. A failed load keeps the current mesh on screen.
                const int step = IsKeyPressed(KEY_N) ? 1 : (IsKeyPressed(KEY_P) ? -1 : 0);
                if (step != 0 && catalog.size() > 1) {
                    const int n = static_cast<int>(catalog.size());
                    const int next = ((current + step) % n + n) % n;
                    ViewedMesh candidate;
                    if (LoadViewedMesh(catalog[static_cast<std::size_t>(next)], candidate)) {
                        viewed = std::move(candidate);
                        current = next;
                    }
                }
                if (IsKeyPressed(KEY_W)) wire = !wire;
                if (IsKeyPressed(KEY_B)) showBox = !showBox;
                if (IsKeyPressed(KEY_SPACE)) paused = !paused;
                dist = Clamp(dist - GetMouseWheelMove() * 0.2f, 1.2f, 10.0f);
                if (IsMouseButtonDown(MOUSE_BUTTON_LEFT)) {
                    const Vector2 d = GetMouseDelta();
                    yaw -= d.x * 0.01f;
                    pitch = Clamp(pitch + d.y * 0.01f, -1.4f, 1.4f);
                } else if (!paused) {
                    yaw += 0.4f * GetFrameTime();
                }
                cam.position = { dist * std::cos(pitch) * std::cos(yaw), dist * std::sin(pitch),
                                 dist * std::cos(pitch) * std::sin(yaw) };

                BeginDrawing();
                ClearBackground({ 24, 26, 32, 255 });
                BeginMode3D(cam);
                DrawGrid(10, 0.25f);
                if (wire) {
                    DrawModelWires(viewed.gpu.Get(), { 0, 0, 0 }, 1.0f, { 120, 230, 180, 255 });
                } else {
                    DrawModel(viewed.gpu.Get(), { 0, 0, 0 }, 1.0f, WHITE);
                }
                if (showBox) DrawBoundingBox(viewed.bounds, { 230, 180, 80, 255 });
                EndMode3D();
                DrawText(TextFormat("%s  |  %zu vertices  %zu triangles  |  R = %.4f (shown at unit radius)  [%d/%d]",
                                    viewed.name.c_str(), viewed.vertices, viewed.triangles,
                                    static_cast<double>(viewed.originalRadius), current + 1,
                                    static_cast<int>(catalog.size())),
                         16, 14, 20, RAYWHITE);
                DrawText("drag: orbit  wheel: zoom  N/P: next/prev mesh  W: wireframe  B: box  SPACE: pause  ESC: quit",
                         16, 40, 18, GRAY);
                DrawFPS(kScreenWidth - 100, 14);
                EndDrawing();
            }
        }
        // `viewed` (and its GPU model) is destroyed here, before CloseWindow.
    }
    CloseWindow();
    if (exitCode == 0 && smokeFrames > 0) std::printf("SMOKE OK\n");
    return exitCode;
}
