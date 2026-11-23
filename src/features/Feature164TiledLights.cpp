// Winner 164 as a runnable own-scene feature (batch 2, unit U10; WORKER_BRIEF_batch2.md). The winner's tile light lists
// (idea 148's binned build) with a wide pose table (winning_ideas/164_tiled_lights_wide_pose_table/):
//   Decide (CPU): the view's pose key; a hit copies the cell's conservative lists (the table), a miss does the binned build.
//     The same frame also runs the binned build alone (the baseline, timed on its own). Times are the LIST BUILD, CPU.
//   Submit: the per-tile light loop (the shading stand-in, CPU), the hand-off upload (the grid to a shader buffer, the
//     indices to a vertex buffer; CPU calls), then the picture: the mesh, the lights as small coloured dots, and the tile
//     overlay coloured by the number of lights each tile holds (read from the uploaded grid on the GPU).
// Scene: the winner's mesh T100k_1 (idea 95's OBJ, one of the nine), its 128 lights and its 108 held-out views (the
// winner's timed path, in file order). The table (186,624 cells, about 413 MB) is not stored: it is built at Load from the
// winner's inputs (read only, sha256-checked against its pins) and reported (build time, memory).
// Same answers: NOSP_164_CHECK=1 at Load compares every path view's key, lists and hash with the winner's recorded run.
#include "nosp/features/SceneFeature.hpp"

#include "nosp/features/DataRoot.hpp"
#include "nosp/features/PlainPipeline.hpp"
#include "nosp/features/TiledLists164.hpp"
#include "nosp/render/MeshAsset.hpp"
#include "nosp/render/gl/GlApi.hpp"
#include "nosp/spatial/DatasetProvenance.hpp"
#include <nlohmann/json.hpp>
#include "raymath.h"
#include "rlgl.h"

#include <algorithm>
#include <chrono>
#include <cmath>
#include <cstdint>
#include <cstdio>
#include <cstdlib>
#include <cstring>
#include <filesystem>
#include <fstream>
#include <limits>
#include <sstream>
#include <string>
#include <vector>

namespace nosp::features {

namespace {

using Clock = std::chrono::steady_clock;
using tiled164::Light;
using tiled164::Lists;
using tiled164::Vec3;

constexpr double kMiB = 1024.0 * 1024.0;

// ---- the winner's inputs (read only; sha256 pins from winning_ideas/164.../configs/tiled_wide_pose_table.json) -------------

constexpr const char* kSceneDir = "playground/_output/106_tiled_light_lists/full/02_scene/T100k_1";
constexpr const char* kMeshFile = "playground/_output/95_occlusion_mesh_size_tiers/full/04_merge/T100k_1.obj";
constexpr const char* kMeshSha256 = "c16e05c943273d3f8de5d28b0d64d9d2a63f46c10e48511075fa9a96090244e2"; // the scene file's pin
constexpr const char* kRunLights =
    "playground/_output/164_tiled_lights_wide_pose_table/full/04_time/T100k_1/seed1337/run_lights.csv"; // the winner's record

struct PinnedFile {
    const char* name;
    const char* sha256;
};
constexpr PinnedFile kPinned[] = {
    { "lights.csv", "9d4c70ec731961f0b82b54a18fa454769b6448d34ab8b2d5e045c7453fe4bd07" },
    { "train_cameras.csv", "642e54ed4f7839f4eb00fca3afec40e791f0c88c2edb4d19439273c951c9f18e" },
    { "train_offsets.csv", "0f84a1367ffac9b2321a2212dcc6b686248fe079e33abc63fb6780eaf66f0810" },
    { "held_out_cameras.csv", "2fb5cd76128647e436ab8da633bd9358f6cbaab274e33366c38f881b4a8a5788" },
    { "held_out_offsets.csv", "81d35d4c41412170ceb6fbda1d0e86e0dfdc344e51781e84f2b8503d7770ebf6" },
};

// T100k_1's rig centre (in the mesh's own frame), region radius and field of view, from idea 140's recorded state
// (playground/_output/140_tiled_light_lists_counted/full/state.json, source stage): not in the CSV files.
constexpr double kRig[3] = { 1.04999995, 0.5, 0.490914166 };
constexpr double kRegionRadius = 1.2200975445104558;
constexpr double kFovy = 45.0;

// The winner's table and image settings (configs: image 1024 x 1024, tile 64; layout "table"; 128 lights).
constexpr std::uint32_t kWidth = 1024, kHeight = 1024, kTile = 64;
constexpr int kPerSide = 12, kBands = 6, kAngleCells = 6;
constexpr double kLogMargin = 0.02, kShiftMargin = 0.05;
constexpr int kSamples = 3;
constexpr double kMarginScale = 1.1, kAbsEps = 1e-3;
constexpr std::uint64_t kMaxBytes = 512ull * 1024ull * 1024ull; // the winner's max_mb 512

constexpr std::size_t kNoFrame = static_cast<std::size_t>(-1);
constexpr std::uint32_t kReportEvery = 120; ///< frames between the printed averages

// Light tints: eight colours cycled over the lights (the same in every run).
constexpr float kTints[8][3] = {
    { 1.00f, 0.85f, 0.30f }, { 0.35f, 0.90f, 1.00f }, { 0.55f, 1.00f, 0.45f }, { 1.00f, 0.50f, 0.70f },
    { 0.75f, 0.55f, 1.00f }, { 1.00f, 0.60f, 0.25f }, { 0.45f, 0.65f, 1.00f }, { 0.95f, 0.95f, 0.95f },
};

constexpr const char* kMeshVertexShader = R"(#version 430
layout(location = 0) in vec3 aPos;
uniform mat4 uVp;
out vec3 vWorld;
void main() {
    vWorld = aPos;
    gl_Position = uVp * vec4(aPos, 1.0);
}
)";

constexpr const char* kMeshFragmentShader = R"(#version 430
in vec3 vWorld;
uniform vec3 uEye;
out vec4 fragColor;
void main() {
    vec3 n = normalize(cross(dFdx(vWorld), dFdy(vWorld)));
    if (dot(n, uEye - vWorld) < 0.0) n = -n;
    const vec3 light = normalize(vec3(0.45, 0.8, 0.35));
    float d = max(dot(n, light), 0.0);
    fragColor = vec4(vec3(0.62, 0.64, 0.68) * (0.25 + 0.75 * d), 1.0);
}
)";

// A light is a small square of corners from gl_VertexID, sized in NDC (uDot), instanced per light.
constexpr const char* kLightVertexShader = R"(#version 430
layout(location = 0) in vec4 aCentre; // xyz, radius (the radius is not drawn)
layout(location = 1) in vec3 aColour;
uniform mat4 uVp;
uniform vec3 uOffset;
uniform vec2 uDot;
out vec2 vCorner;
out vec3 vColour;
const vec2 kCorners[6] = vec2[6](vec2(-1.0, -1.0), vec2(1.0, -1.0), vec2(1.0, 1.0),
                                 vec2(-1.0, -1.0), vec2(1.0, 1.0), vec2(-1.0, 1.0));
void main() {
    vec2 c = kCorners[gl_VertexID % 6];
    vec4 clip = uVp * vec4(aCentre.xyz + uOffset, 1.0);
    clip.xy += c * uDot * clip.w;
    gl_Position = clip;
    vCorner = c;
    vColour = aColour;
}
)";

constexpr const char* kLightFragmentShader = R"(#version 430
in vec2 vCorner;
in vec3 vColour;
out vec4 fragColor;
void main() {
    if (dot(vCorner, vCorner) > 1.0) discard;
    fragColor = vec4(vColour, 1.0);
}
)";

// The tile overlay: a full-square quad; each fragment reads its tile's count (the grid the hand-off uploaded).
constexpr const char* kOverlayVertexShader = R"(#version 430
void main() {
    const vec2 p[6] = vec2[6](vec2(-1.0, -1.0), vec2(1.0, -1.0), vec2(1.0, 1.0),
                              vec2(-1.0, -1.0), vec2(1.0, 1.0), vec2(-1.0, 1.0));
    gl_Position = vec4(p[gl_VertexID], 0.0, 1.0);
}
)";

constexpr const char* kOverlayFragmentShader = R"(#version 430
layout(std430, binding = 1) readonly buffer Grid { uint grid[]; };
uniform vec2 uOrigin;
uniform float uSize;
uniform int uAcross;
uniform int uDown;
out vec4 fragColor;
void main() {
    vec2 local = (gl_FragCoord.xy - uOrigin) / uSize; // 0..1, y up
    if (any(lessThan(local, vec2(0.0))) || any(greaterThanEqual(local, vec2(1.0)))) discard;
    float fx = local.x * float(uAcross);
    float fy = (1.0 - local.y) * float(uDown); // row 0 at the top of the image, as the winner's tiles
    int i = int(fx), j = int(fy);
    uint n = grid[2 * (j * uAcross + i) + 1];
    float border = min(min(fract(fx), 1.0 - fract(fx)), min(fract(fy), 1.0 - fract(fy)));
    if (n == 0u) {
        fragColor = border < 0.04 ? vec4(1.0, 1.0, 1.0, 0.25) : vec4(0.0);
        return;
    }
    float t = clamp(float(n) / 32.0, 0.0, 1.0);
    vec3 col = mix(vec3(0.15, 0.35, 1.0), vec3(1.0, 0.25, 0.10), t);
    float a = border < 0.04 ? 0.85 : 0.40 + 0.20 * t;
    fragColor = vec4(col * (border < 0.04 ? 0.5 : 1.0), a);
}
)";

// The fixed inputs of one view: the eye and target (double, as the winner's CSV), the light set's ball and offset.
struct ViewSpec {
    double eye[3] = { 0.0, 0.0, 0.0 };
    double target[3] = { 0.0, 0.0, 0.0 };
    double ball[3] = { 0.0, 0.0, 0.0 };
    float fovy = 45.0f;
    Vec3 offset{}; ///< added to every light (float, as the winner adds it)
};

struct PathView {
    Vector3 eyeF{}, targetF{}; ///< the float camera (CameraAt)
    ViewSpec spec;
};

bool Trim(std::string& s) {
    const auto first = s.find_first_not_of(" \t\r\n");
    if (first == std::string::npos) {
        s.clear();
        return false;
    }
    const auto last = s.find_last_not_of(" \t\r\n");
    s = s.substr(first, last - first + 1);
    return true;
}

// Reads a CSV with a header and \p width numbers per row (flat, row-major). False with \p error on a missing or bad file.
bool ReadCsv(const std::string& dir, const std::string& name, const char* header, std::size_t width, std::vector<double>& values,
             std::size_t& rows, std::string& error) {
    const std::string relative = dir + "/" + name;
    const std::string path = render::ResolveAssetPath(relative);
    std::ifstream in(path);
    if (path.empty() || !in) {
        error = "missing input " + relative + " (the winner's scene inputs of idea 106, read only)";
        return false;
    }
    std::string line;
    std::getline(in, line);
    if (!Trim(line) || line != header) {
        error = relative + " must start with the header " + header;
        return false;
    }
    values.clear();
    rows = 0;
    while (std::getline(in, line)) {
        if (!Trim(line)) continue;
        std::istringstream row(line);
        std::string cell;
        std::size_t n = 0;
        while (std::getline(row, cell, ',')) {
            char* end = nullptr;
            const double v = std::strtod(cell.c_str(), &end);
            if (end == cell.c_str()) {
                error = "bad number in " + relative;
                return false;
            }
            values.push_back(v);
            ++n;
        }
        if (n != width) {
            error = "a row of " + relative + " has " + std::to_string(n) + " numbers, expected " + std::to_string(width);
            return false;
        }
        ++rows;
    }
    if (rows == 0) {
        error = "no rows in " + relative;
        return false;
    }
    return true;
}

// sha256 of a file against its pin. False with \p error when the file is missing or different.
bool CheckSha256(const std::string& relative, const char* pin, std::string& error) {
    const std::string path = render::ResolveAssetPath(relative);
    if (path.empty()) {
        error = "missing input " + relative;
        return false;
    }
    std::string hex, err;
    if (!spatial::ComputeFileSha256Hex(std::filesystem::path(path), hex, &err)) {
        error = "cannot read " + relative + ": " + err;
        return false;
    }
    if (hex != pin) {
        error = relative + " differs from the winner's pin (sha256 " + hex + ")";
        return false;
    }
    return true;
}

// The winner's recorded run rows of T100k_1 seed 1337 (run_lights.csv), for the same-answers check.
struct WinnerRow {
    std::size_t view = 0;
    std::string arm, path;
    std::size_t keptPairs = 0;
    std::uint64_t hash = 0;
    long long key = -1;
};

bool ReadWinnerRows(std::vector<WinnerRow>& out, std::string& error) {
    const std::string path = render::ResolveAssetPath(kRunLights);
    std::ifstream in(path);
    if (path.empty() || !in) {
        error = std::string("missing the winner's recorded run ") + kRunLights;
        return false;
    }
    std::string line;
    while (std::getline(in, line)) {
        if (line.empty() || line[0] == '#' || line.rfind("view,", 0) == 0) continue;
        std::vector<std::string> f;
        std::istringstream row(line);
        std::string cell;
        while (std::getline(row, cell, ',')) f.push_back(cell);
        if (f.size() < 12) continue;
        WinnerRow r;
        r.view = static_cast<std::size_t>(std::strtoull(f[0].c_str(), nullptr, 10));
        r.arm = f[1];
        r.keptPairs = static_cast<std::size_t>(std::strtoull(f[2].c_str(), nullptr, 10));
        r.hash = std::strtoull(f[6].c_str(), nullptr, 16);
        r.path = f[9];
        r.key = std::strtoll(f[10].c_str(), nullptr, 10);
        out.push_back(r);
    }
    if (out.empty()) {
        error = "the winner's recorded run has no rows";
        return false;
    }
    return true;
}

class TiledLights164 final : public SceneFeature {
public:
    const char* Id() const noexcept override { return "164"; }
    const char* Title() const noexcept override { return "164 tiled lights, wide pose table"; }
    const char* Summary() const noexcept override {
        return "Each view looks up its camera pose in a table of tile light lists, or builds the lists, then hands them to the GPU.";
    }
    const char* Limit() const noexcept override {
        return "Its lists hold 3.6 to 3.8 times the exact light-tile pairs (unearned); the time is the list build on the CPU, not a frame speed.";
    }

    bool OwnScene() const noexcept override { return true; }
    std::size_t OwnPathLength() const noexcept override { return path_.size(); }
    bool CameraAt(std::size_t frame, Camera3D& out) const noexcept override {
        if (frame >= path_.size()) return false;
        out = Camera3D{};
        out.position = path_[frame].eyeF;
        out.target = path_[frame].targetF;
        out.up = Vector3{ 0.0f, 1.0f, 0.0f };
        out.fovy = static_cast<float>(kFovy);
        out.projection = CAMERA_PERSPECTIVE;
        return true;
    }

    const FrameStats* OwnBaselineStats() const noexcept override { return loaded_ ? &baseStats_ : nullptr; }
    const char* OwnBaselineName() const noexcept override { return "binned build, same frame"; }

    bool Load(const scene::WinnerScene& /*scene*/, std::string& error, const ProgressFn& progress) override {
        Unload();
        if (!render::gl::api.loaded) {
            error = "the OpenGL 4.3 helpers are not loaded (gl::Load)";
            return false;
        }
        const auto report = [&](const char* label, float fraction) {
            if (progress) progress(label, fraction);
        };
        const auto t0 = Clock::now();

        // 1. The inputs: sha256-checked (the recorded run) or the session's own files, then read.
        report("164: checking the winner's inputs", 0.0f);
        session_ = dataroot::ActiveFor("164");
        const std::string dir = session_ ? dataroot::ResolveIdeaPath("164", "01_scene") : std::string(kSceneDir);
        std::string meshRel = kMeshFile;
        rig_[0] = kRig[0];
        rig_[1] = kRig[1];
        rig_[2] = kRig[2];
        regionRadius_ = kRegionRadius;
        if (session_) {
            // the session's rig centre and region radius (what idea 140's recorded state holds for T100k_1) and its mesh
            std::ifstream in(render::ResolveAssetPath(dir + "/scene.json"));
            const nlohmann::json j = in ? nlohmann::json::parse(in, nullptr, false) : nlohmann::json();
            if (!j.is_object() || !j.contains("rig_centre") || !j.contains("region_radius")) {
                error = "the session has no usable " + dir + "/scene.json";
                return false;
            }
            for (int k = 0; k < 3; ++k) rig_[k] = j.at("rig_centre").at(static_cast<std::size_t>(k)).get<double>();
            regionRadius_ = j.at("region_radius").get<double>();
            meshRel = dataroot::ResolveMeshPath("164", kMeshFile);
        } else {
            for (const PinnedFile& p : kPinned) {
                if (!CheckSha256(dir + "/" + p.name, p.sha256, error)) return false;
            }
            if (!CheckSha256(kMeshFile, kMeshSha256, error)) return false;
        }
        std::vector<double> lightRows, trainCams, trainOffs, heldCams, heldOffs;
        std::size_t lightCount = 0, trainCount = 0, heldCount = 0, rows = 0;
        if (!ReadCsv(dir, "lights.csv", "x,y,z,radius", 4, lightRows, lightCount, error)) return false;
        if (!ReadCsv(dir, "train_cameras.csv", "px,py,pz,tx,ty,tz,fovy", 7, trainCams, trainCount, error)) return false;
        if (!ReadCsv(dir, "train_offsets.csv", "dx,dy,dz", 3, trainOffs, rows, error)) return false;
        if (rows != trainCount) {
            error = "the training cameras and offsets differ in number";
            return false;
        }
        if (!ReadCsv(dir, "held_out_cameras.csv", "px,py,pz,tx,ty,tz,fovy", 7, heldCams, heldCount, error)) return false;
        if (!ReadCsv(dir, "held_out_offsets.csv", "dx,dy,dz", 3, heldOffs, rows, error)) return false;
        if (rows != heldCount) {
            error = "the held-out cameras and offsets differ in number";
            return false;
        }
        if (lightCount == 0 || lightCount > 65535) {
            error = "the light set must hold 1 to 65535 lights";
            return false;
        }

        // 2. The mesh (idea 95's T100k_1, identity transform, as the winner's scene).
        report(session_ ? "164: reading your mesh" : "164: reading the mesh T100k_1", 0.04f);
        const render::MeshLoadResult mesh = render::LoadObjMesh(render::ResolveAssetPath(meshRel));
        if (!mesh.ok || mesh.mesh.Empty()) {
            error = "cannot read the mesh " + meshRel;
            return false;
        }
        std::vector<float> meshPositions;
        meshPositions.reserve(mesh.mesh.triangles.size() * 9);
        for (const spatial::Triangle& t : mesh.mesh.triangles) {
            for (const Vector3& v : { t.v0, t.v1, t.v2 }) {
                meshPositions.push_back(v.x);
                meshPositions.push_back(v.y);
                meshPositions.push_back(v.z);
            }
        }
        meshTriangles_ = mesh.mesh.triangles.size();
        meshVertices_ = static_cast<int>(meshPositions.size() / 3);

        // 3. The path views and the lights of each view (the winner's: base lights + the view's offset; ball = rig + offset).
        path_.clear();
        path_.reserve(heldCount);
        for (std::size_t v = 0; v < heldCount; ++v) {
            const double* c = heldCams.data() + 7 * v;
            const double* o = heldOffs.data() + 3 * v;
            PathView pv;
            for (int k = 0; k < 3; ++k) {
                pv.spec.eye[k] = c[k];
                pv.spec.target[k] = c[3 + k];
                pv.spec.ball[k] = rig_[k] + o[k];
            }
            pv.spec.fovy = static_cast<float>(c[6]);
            pv.spec.offset = Vec3{ static_cast<float>(o[0]), static_cast<float>(o[1]), static_cast<float>(o[2]) };
            pv.eyeF = Vector3{ static_cast<float>(c[0]), static_cast<float>(c[1]), static_cast<float>(c[2]) };
            pv.targetF = Vector3{ static_cast<float>(c[3]), static_cast<float>(c[4]), static_cast<float>(c[5]) };
            if (std::fabs(pv.spec.fovy - kFovy) > 1e-6) {
                error = "the held-out views are not all at the table's field of view (45 degrees)";
                return false;
            }
            path_.push_back(pv);
        }

        base_.resize(lightCount);
        for (std::size_t l = 0; l < lightCount; ++l) {
            const double* r = lightRows.data() + 4 * l;
            base_[l] = Light{ Vec3{ static_cast<float>(r[0]), static_cast<float>(r[1]), static_cast<float>(r[2]) },
                              static_cast<float>(r[3]) };
        }

        // 4. The table's ranges from the training views (the winner's view_ranges), then the table (its fill is the winner's).
        report("164: the table's ranges", 0.06f);
        std::vector<tiled164::ViewCamera> cams(trainCount);
        std::vector<double> balls(trainCount * 3);
        for (std::size_t v = 0; v < trainCount; ++v) {
            const double* c = trainCams.data() + 7 * v;
            const double* o = trainOffs.data() + 3 * v;
            for (int k = 0; k < 3; ++k) {
                cams[v].eye[k] = c[k];
                cams[v].target[k] = c[3 + k];
                balls[3 * v + k] = rig_[k] + o[k];
            }
        }
        tiled164::ViewRanges ranges;
        if (!tiled164::ComputeViewRanges(cams, balls, regionRadius_, kLogMargin, kShiftMargin, ranges)) {
            error = "no training view has a direction about its light ball";
            return false;
        }
        tiled164::PoseSpec spec;
        spec.perSide = kPerSide;
        spec.bands = kBands;
        spec.angleCells = kAngleCells;
        spec.lo = ranges.lo;
        spec.hi = ranges.hi;
        spec.amax = ranges.amax;
        spec.fovy = kFovy;
        spec.radius = regionRadius_;
        if (!spec.Valid()) {
            error = "the table settings are not valid";
            return false;
        }

        // The lights relative to the rig centre (the table's frame), as the winner's fill mode reads them.
        std::vector<Light> rel(lightCount);
        for (std::size_t l = 0; l < lightCount; ++l) {
            const double* r = lightRows.data() + 4 * l;
            rel[l] = Light{ Vec3{ static_cast<float>(r[0] - rig_[0]), static_cast<float>(r[1] - rig_[1]),
                                  static_cast<float>(r[2] - rig_[2]) },
                            static_cast<float>(r[3]) };
        }
        tiled164::FillOptions options;
        options.samples = kSamples;
        options.marginScale = kMarginScale;
        options.absEps = kAbsEps;
        options.maxBytes = kMaxBytes;
        options.width = kWidth;
        options.height = kHeight;
        options.tile = kTile;
        tiled164::FillStats fill;
        const bool simd = tiled164::CpuHasAvx2();
        const auto fillStart = Clock::now();
        const bool filled = tiled164::FillTable(
            spec, rel, options, table_, fill, simd, [&](std::size_t done, std::size_t cells) {
                const std::size_t step = cells / 40 + 1;
                if (done % step == 0 || done == cells) {
                    report("164: building the wide pose table (cells)", 0.08f + 0.85f * static_cast<float>(done) / static_cast<float>(cells));
                }
            });
        tableSeconds_ = std::chrono::duration<double>(Clock::now() - fillStart).count();
        if (!filled) {
            error = "the table passes its memory limit of 512 MB";
            Unload();
            return false;
        }
        std::printf("[NOSP] 164 table: %zu cells, %zu filled (%zu degenerate), %zu light-tile pairs, %.1f MB, built in %.1f s "
                    "(AVX2 %d, ranges lo %.6f hi %.6f amax %.6f)\n",
                    fill.cells, fill.filled, fill.skippedDegenerate, static_cast<std::size_t>(fill.pairs),
                    static_cast<double>(table_.Bytes()) / kMiB, tableSeconds_, simd ? 1 : 0, spec.lo, spec.hi, spec.amax);

        // 5. Work memory and the GPU objects.
        report("164: GPU buffers", 0.95f);
        lists_.Resize(table_.tiles, lightCount);
        exact_.Resize(table_.tiles, lightCount);
        scratch_.Prepare(lightCount, kWidth / kTile, kHeight / kTile);
        cur_.assign(lightCount, Light{});
        att_.assign(lightCount, 0.0f);
        tileAcc_.assign(table_.tiles, 0.0f);
        if (!CreateGpu(meshPositions, lightCount, error)) {
            Unload();
            return false;
        }

        stats_ = FrameStats{};
        stats_.objectsTotal = 1;
        stats_.trianglesDrawn = meshTriangles_;
        stats_.countedCostName = kCountedName;
        baseStats_ = stats_;
        baseStats_.countedCostName = kCountedName;
        loaded_ = true;
        const double loadMs = std::chrono::duration<double, std::milli>(Clock::now() - t0).count();
        std::printf("[NOSP] 164 loaded in %.1f s (table %.1f s); extra memory %.1f MB\n", loadMs / 1000.0, tableSeconds_,
                    static_cast<double>(ExtraMemoryBytes()) / kMiB);
        report("164: ready", 1.0f);

        if (const char* check = std::getenv("NOSP_164_CHECK"); check != nullptr && check[0] == '1') {
            CheckSameAnswers();
        }
        return true;
    }

    void Unload() override {
        if (gridSsbo_ != 0) rlUnloadShaderBuffer(gridSsbo_);
        if (idxVbo_ != 0) rlUnloadVertexBuffer(idxVbo_);
        if (lightVbo_ != 0) rlUnloadVertexBuffer(lightVbo_);
        if (meshVbo_ != 0) rlUnloadVertexBuffer(meshVbo_);
        if (lightVao_ != 0) rlUnloadVertexArray(lightVao_);
        if (meshVao_ != 0) rlUnloadVertexArray(meshVao_);
        if (emptyVao_ != 0) rlUnloadVertexArray(emptyVao_);
        if (meshProgram_ != 0) rlUnloadShaderProgram(meshProgram_);
        if (lightProgram_ != 0) rlUnloadShaderProgram(lightProgram_);
        if (overlayProgram_ != 0) rlUnloadShaderProgram(overlayProgram_);
        gridSsbo_ = idxVbo_ = lightVbo_ = meshVbo_ = lightVao_ = meshVao_ = emptyVao_ = 0;
        meshProgram_ = lightProgram_ = overlayProgram_ = 0;
        table_ = tiled164::PoseTable{};
        path_.clear();
        base_.clear();
        cur_.clear();
        att_.clear();
        tileAcc_.clear();
        lists_ = Lists{};
        exact_ = Lists{};
        meshTriangles_ = 0;
        meshVertices_ = 0;
        loaded_ = false;
    }

    /// The bytes this feature keeps beyond the scene: the table (CPU), the lists (CPU and the GPU hand-off buffers as
    /// allocated), the baseline's lists and the shading arrays. The mesh and the lights are the scene's own.
    std::size_t ExtraMemoryBytes() const noexcept override {
        if (!loaded_) return 0;
        return table_.Bytes() + (lists_.grid.capacity() + lists_.idx.capacity() * 2 + exact_.grid.capacity() +
                                 exact_.idx.capacity() * 2) * 4 +
               table_.tiles * 2 * 4 + table_.tiles * table_.lights * 2 /* the index buffer */ +
               att_.capacity() * sizeof(float) + tileAcc_.capacity() * sizeof(float);
    }

    void Decide(const Camera3D& camera, float /*aspect*/) override {
        if (!loaded_) return;
        // The image is square, as the winner's (1024 x 1024): the view uses aspect 1 and is drawn in a centred square.
        viewProj_ = PlainPipeline::ViewProjection(camera, 1.0f);
        const ViewSpec view = ViewOf(camera);
        const Vec3 eye{ static_cast<float>(view.eye[0]), static_cast<float>(view.eye[1]), static_cast<float>(view.eye[2]) };
        const Vec3 target{ static_cast<float>(view.target[0]), static_cast<float>(view.target[1]),
                           static_cast<float>(view.target[2]) };
        eye_ = Vector3{ eye.x, eye.y, eye.z };
        for (std::size_t l = 0; l < base_.size(); ++l) {
            cur_[l] = base_[l];
            cur_[l].centre.x += view.offset.x;
            cur_[l].centre.y += view.offset.y;
            cur_[l].centre.z += view.offset.z;
        }

        // The chosen method: the pose key, then the cell's lists (hit) or the binned build (miss). Timed.
        bool hit = false;
        const double chosenUs = ChooseLists(view, eye, target, lists_, hit);
        // The baseline in the same frame: the binned build alone. Timed on its own.
        const double binnedUs = BinnedBuild(view, eye, target, exact_);
        // Untimed: the per-light weights of the shading stand-in (the same for every path).
        for (std::size_t l = 0; l < cur_.size(); ++l) {
            const float dx = cur_[l].centre.x - eye.x, dy = cur_[l].centre.y - eye.y, dz = cur_[l].centre.z - eye.z;
            att_[l] = cur_[l].radius / (1.0f + dx * dx + dy * dy + dz * dz);
        }
        stats_.decideUs = chosenUs;
        stats_.objectsKept = 1;
        stats_.objectsTotal = 1;
        stats_.groupsDrawn = 0;
        stats_.trianglesDrawn = meshTriangles_;
        stats_.countedCost = static_cast<double>(lists_.count);
        stats_.countedCostName = kCountedName;
        baseStats_.decideUs = binnedUs;
        baseStats_.objectsKept = 1;
        baseStats_.objectsTotal = 1;
        baseStats_.groupsDrawn = 0;
        baseStats_.trianglesDrawn = meshTriangles_;
        baseStats_.countedCost = static_cast<double>(exact_.count);
        baseStats_.countedCostName = kCountedName;

        sumChosenUs_ += chosenUs;
        sumBinnedUs_ += binnedUs;
        hits_ += hit ? 1 : 0;
        ++frames_;
    }

    void Submit() override {
        if (!loaded_) return;
        using namespace render::gl;
        rlDrawRenderBatchActive(); // raylib's own batch first, so the order of draws stays as written

        // The hand-off: the per-tile light loop (CPU), then the lists to the GPU (grid to the shader buffer, indices to
        // the vertex buffer). Timed on the CPU.
        const auto h0 = Clock::now();
        tiled164::ShadeTiles(lists_, att_.data(), tileAcc_.data());
        const std::size_t tiles = table_.tiles;
        rlUpdateShaderBuffer(gridSsbo_, lists_.grid.data(), static_cast<unsigned int>(tiles * 2 * sizeof(std::uint32_t)), 0);
        if (lists_.count > 0) {
            rlUpdateVertexBuffer(idxVbo_, lists_.idx.data(), static_cast<int>(lists_.count * sizeof(std::uint16_t)), 0);
        }
        sumHandOffUs_ += std::chrono::duration<double, std::micro>(Clock::now() - h0).count();

        // The picture: the square of the texture, centred. The mesh, the lights, then the tile overlay.
        const int w = rlGetFramebufferWidth(), h = rlGetFramebufferHeight();
        const int side = std::max(1, std::min(w, h));
        const int x0 = (w - side) / 2, y0 = (h - side) / 2;
        rlViewport(x0, y0, side, side);
        rlEnableDepthTest();
        rlEnableDepthMask();
        rlDisableBackfaceCulling();
        rlEnableShader(meshProgram_);
        rlSetUniformMatrix(meshVpLoc_, viewProj_);
        const float eye[3] = { eye_.x, eye_.y, eye_.z };
        rlSetUniform(meshEyeLoc_, eye, RL_SHADER_UNIFORM_VEC3, 1);
        rlEnableVertexArray(meshVao_);
        rlDrawVertexArray(0, meshVertices_);
        rlDisableVertexArray();
        rlDisableShader();

        rlEnableShader(lightProgram_);
        rlSetUniformMatrix(lightVpLoc_, viewProj_);
        const float zero[3] = { 0.0f, 0.0f, 0.0f };
        rlSetUniform(lightOffsetLoc_, zero, RL_SHADER_UNIFORM_VEC3, 1);
        const float dot[2] = { 9.0f * 2.0f / static_cast<float>(side), 9.0f * 2.0f / static_cast<float>(side) };
        rlSetUniform(lightDotLoc_, dot, RL_SHADER_UNIFORM_VEC2, 1);
        rlEnableVertexArray(lightVao_);
        rlDrawVertexArrayInstanced(0, 6, static_cast<int>(base_.size()));
        rlDisableVertexArray();
        rlDisableShader();

        rlDisableDepthTest();
        rlEnableColorBlend();
        rlSetBlendMode(RL_BLEND_ALPHA);
        rlEnableShader(overlayProgram_);
        const float origin[2] = { static_cast<float>(x0), static_cast<float>(y0) };
        rlSetUniform(overlayOriginLoc_, origin, RL_SHADER_UNIFORM_VEC2, 1);
        const float sideF = static_cast<float>(side);
        rlSetUniform(overlaySizeLoc_, &sideF, RL_SHADER_UNIFORM_FLOAT, 1);
        const int across = static_cast<int>(kWidth / kTile), down = static_cast<int>(kHeight / kTile);
        rlSetUniform(overlayAcrossLoc_, &across, RL_SHADER_UNIFORM_INT, 1);
        rlSetUniform(overlayDownLoc_, &down, RL_SHADER_UNIFORM_INT, 1);
        rlBindShaderBuffer(gridSsbo_, 1);
        rlEnableVertexArray(emptyVao_);
        rlDrawVertexArray(0, 6);
        rlDisableVertexArray();
        rlDisableShader();
        rlViewport(0, 0, w, h);

        if (frames_ > 0 && frames_ % kReportEvery == 0) {
            const double n = static_cast<double>(kReportEvery);
            std::printf("[NOSP] 164 over the last %u frames: list build %.1f us (table hit on %.0f %%), binned build %.1f us, "
                        "per-tile loop + hand-off %.1f us, lists %.0f pairs\n",
                        kReportEvery, sumChosenUs_ / n, 100.0 * static_cast<double>(hits_) / n, sumBinnedUs_ / n,
                        sumHandOffUs_ / n, static_cast<double>(lists_.count));
            sumChosenUs_ = sumBinnedUs_ = sumHandOffUs_ = 0.0;
            hits_ = 0;
            frames_ = 0;
        }
    }

    const FrameStats& Stats() const noexcept override { return stats_; }

private:
    static constexpr const char* kCountedName = "light-tile pairs in the lists (counted, this view)";

    // The frame of the held-out path whose camera this is (its eye and target, exactly), or kNoFrame for a free camera.
    std::size_t FrameOf(const Camera3D& c) {
        const auto same = [&](std::size_t f) {
            return path_[f].eyeF.x == c.position.x && path_[f].eyeF.y == c.position.y && path_[f].eyeF.z == c.position.z &&
                   path_[f].targetF.x == c.target.x && path_[f].targetF.y == c.target.y && path_[f].targetF.z == c.target.z;
        };
        if (hint_ < path_.size() && same(hint_)) return hint_;
        for (std::size_t f = 0; f < path_.size(); ++f) {
            if (same(f)) {
                hint_ = f;
                return f;
            }
        }
        return kNoFrame;
    }

    // The fixed inputs of a camera: its path frame's double eye, target and ball, or (free camera) the camera's own eye and
    // target with the rig centre as the ball and no offset.
    ViewSpec ViewOf(const Camera3D& c) {
        const std::size_t f = FrameOf(c);
        if (f != kNoFrame) return path_[f].spec;
        ViewSpec v;
        v.eye[0] = c.position.x;
        v.eye[1] = c.position.y;
        v.eye[2] = c.position.z;
        v.target[0] = c.target.x;
        v.target[1] = c.target.y;
        v.target[2] = c.target.z;
        for (int k = 0; k < 3; ++k) v.ball[k] = rig_[k];
        v.fovy = c.fovy;
        return v;
    }

    // The binned build of the view alone (boundary planes, then the binned build). Returns its CPU time in microseconds.
    double BinnedBuild(const ViewSpec& v, Vec3 eye, Vec3 target, Lists& out) {
        const auto t0 = Clock::now();
        const tiled164::View view = tiled164::MakeView(eye, target, v.fovy, 1.0f);
        tiled164::BuildPlanes(view, kWidth, kHeight, kTile, planes_);
        tiled164::BinnedLists(planes_, eye, cur_, scratch_, out, tiled164::CpuHasAvx2());
        return std::chrono::duration<double, std::micro>(Clock::now() - t0).count();
    }

    // The chosen method: the pose key, then the cell's lists (a hit) or the binned build (a miss). Returns the CPU time.
    double ChooseLists(const ViewSpec& v, Vec3 eye, Vec3 target, Lists& out, bool& hit) {
        const auto t0 = Clock::now();
        const int key = tiled164::PoseKey(table_.spec, v.eye, v.target, v.ball, static_cast<double>(v.fovy));
        hit = key >= 0 && table_.Filled(static_cast<std::size_t>(key));
        if (hit) {
            tiled164::TableLists(table_, static_cast<std::size_t>(key), out);
        } else {
            const tiled164::View view = tiled164::MakeView(eye, target, v.fovy, 1.0f);
            tiled164::BuildPlanes(view, kWidth, kHeight, kTile, planes_);
            tiled164::BinnedLists(planes_, eye, cur_, scratch_, out, tiled164::CpuHasAvx2());
        }
        lastKey_ = key;
        return std::chrono::duration<double, std::micro>(Clock::now() - t0).count();
    }

    bool CreateGpu(const std::vector<float>& meshPositions, std::size_t lightCount, std::string& error) {
        meshProgram_ = rlLoadShaderProgram(kMeshVertexShader, kMeshFragmentShader);
        lightProgram_ = rlLoadShaderProgram(kLightVertexShader, kLightFragmentShader);
        overlayProgram_ = rlLoadShaderProgram(kOverlayVertexShader, kOverlayFragmentShader);
        if (meshProgram_ == 0 || lightProgram_ == 0 || overlayProgram_ == 0) {
            error = "a 164 shader failed to build (see the log above)";
            return false;
        }
        meshVpLoc_ = rlGetLocationUniform(meshProgram_, "uVp");
        meshEyeLoc_ = rlGetLocationUniform(meshProgram_, "uEye");
        lightVpLoc_ = rlGetLocationUniform(lightProgram_, "uVp");
        lightOffsetLoc_ = rlGetLocationUniform(lightProgram_, "uOffset");
        lightDotLoc_ = rlGetLocationUniform(lightProgram_, "uDot");
        overlayOriginLoc_ = rlGetLocationUniform(overlayProgram_, "uOrigin");
        overlaySizeLoc_ = rlGetLocationUniform(overlayProgram_, "uSize");
        overlayAcrossLoc_ = rlGetLocationUniform(overlayProgram_, "uAcross");
        overlayDownLoc_ = rlGetLocationUniform(overlayProgram_, "uDown");

        // The mesh: positions only (the shader's normal comes from the screen derivatives, as the other features').
        meshVao_ = rlLoadVertexArray();
        rlEnableVertexArray(meshVao_);
        meshVbo_ = rlLoadVertexBuffer(meshPositions.data(), static_cast<int>(meshPositions.size() * sizeof(float)), false);
        rlSetVertexAttribute(0, 3, RL_FLOAT, false, 12, 0);
        rlEnableVertexAttribute(0);
        rlDisableVertexArray();

        // The lights: per light xyz + radius, and a colour, one instance each.
        std::vector<float> lightData(lightCount * 7);
        for (std::size_t l = 0; l < lightCount; ++l) {
            float* d = lightData.data() + 7 * l;
            d[0] = base_[l].centre.x;
            d[1] = base_[l].centre.y;
            d[2] = base_[l].centre.z;
            d[3] = base_[l].radius;
            const float* tint = kTints[l % 8];
            d[4] = tint[0];
            d[5] = tint[1];
            d[6] = tint[2];
        }
        lightVao_ = rlLoadVertexArray();
        rlEnableVertexArray(lightVao_);
        lightVbo_ = rlLoadVertexBuffer(lightData.data(), static_cast<int>(lightData.size() * sizeof(float)), false);
        rlSetVertexAttribute(0, 4, RL_FLOAT, false, 28, 0);
        rlEnableVertexAttribute(0);
        rlSetVertexAttributeDivisor(0, 1);
        rlSetVertexAttribute(1, 3, RL_FLOAT, false, 28, 16);
        rlEnableVertexAttribute(1);
        rlSetVertexAttributeDivisor(1, 1);
        rlDisableVertexArray();

        // The overlay's empty vertex array (its vertices come from gl_VertexID), and the hand-off buffers.
        emptyVao_ = rlLoadVertexArray();
        const std::size_t tiles = table_.tiles;
        gridSsbo_ = rlLoadShaderBuffer(static_cast<unsigned int>(tiles * 2 * sizeof(std::uint32_t)), nullptr, RL_DYNAMIC_DRAW);
        idxVbo_ = rlLoadVertexBuffer(nullptr, static_cast<int>(tiles * lightCount * sizeof(std::uint16_t)), true);
        if (meshVao_ == 0 || meshVbo_ == 0 || lightVao_ == 0 || lightVbo_ == 0 || emptyVao_ == 0 || gridSsbo_ == 0 ||
            idxVbo_ == 0) {
            error = "164 GPU buffer creation failed";
            return false;
        }
        return true;
    }

    // Same answers (NOSP_164_CHECK=1): every held-out view, through the same code as Decide, against the winner's recorded
    // rows of its own run (run_lights.csv, seed 1337): the path (table hit or binned), the key, the list's pair count and its hash.
    void CheckSameAnswers() {
        if (session_) {
            std::printf("[NOSP] 164 same answers: a session has no recorded run of the winner to compare with\n");
            return;
        }
        std::vector<WinnerRow> rows;
        std::string error;
        if (!ReadWinnerRows(rows, error)) {
            std::printf("[NOSP] 164 same answers: %s\n", error.c_str());
            return;
        }
        std::size_t views = 0, hitsMine = 0, hitsWinner = 0, keyDiff = 0, listDiff = 0, baseDiff = 0, hitDiff = 0;
        std::vector<std::uint32_t> pairs;
        for (std::size_t v = 0; v < path_.size(); ++v) {
            const PathView& pv = path_[v];
            const Vec3 eye{ static_cast<float>(pv.spec.eye[0]), static_cast<float>(pv.spec.eye[1]),
                            static_cast<float>(pv.spec.eye[2]) };
            const Vec3 target{ static_cast<float>(pv.spec.target[0]), static_cast<float>(pv.spec.target[1]),
                               static_cast<float>(pv.spec.target[2]) };
            for (std::size_t l = 0; l < base_.size(); ++l) {
                cur_[l] = base_[l];
                cur_[l].centre.x += pv.spec.offset.x;
                cur_[l].centre.y += pv.spec.offset.y;
                cur_[l].centre.z += pv.spec.offset.z;
            }
            bool hit = false;
            ChooseLists(pv.spec, eye, target, lists_, hit);
            const long long mineKey = lastKey_;
            tiled164::ListsToPairs(lists_, base_.size(), pairs);
            const std::uint64_t mineHash = tiled164::ListHash(pairs);
            const std::size_t mineCount = lists_.count;
            BinnedBuild(pv.spec, eye, target, exact_);
            tiled164::ListsToPairs(exact_, base_.size(), pairs);
            const std::uint64_t binHash = tiled164::ListHash(pairs);
            const std::size_t binCount = exact_.count;

            const WinnerRow* tw = nullptr;
            const WinnerRow* bn = nullptr;
            for (const WinnerRow& r : rows) {
                if (r.view != v) continue;
                if (r.arm == "table_wide") tw = &r;
                if (r.arm == "binned") bn = &r;
            }
            if (tw == nullptr || bn == nullptr) continue;
            ++views;
            hitsMine += hit ? 1 : 0;
            hitsWinner += tw->path == "table" ? 1 : 0;
            if (hit != (tw->path == "table")) ++hitDiff;
            if (hit && mineKey != tw->key) ++keyDiff;
            if (mineCount != tw->keptPairs || mineHash != tw->hash) ++listDiff;
            if (binCount != bn->keptPairs || binHash != bn->hash) ++baseDiff;
        }
        std::printf("[NOSP] 164 same answers, %zu views (T100k_1, seed 1337, run_lights.csv): table hits mine %zu, winner %zu, "
                    "hit differences %zu, hit key differences %zu, list pair/hash differences %zu, binned baseline differences %zu\n",
                    views, hitsMine, hitsWinner, hitDiff, keyDiff, listDiff, baseDiff);
    }

    // ---- state ----
    tiled164::PoseTable table_;
    double tableSeconds_ = 0.0;
    std::vector<PathView> path_;
    bool session_ = false;         ///< a session of interactive mode is active: its own scene files, rig and mesh
    double rig_[3] = { 0.0, 0.0, 0.0 };
    double regionRadius_ = 0.0;
    std::vector<Light> base_, cur_;
    std::vector<float> att_, tileAcc_;
    Lists lists_, exact_;
    tiled164::Planes planes_;
    tiled164::Scratch scratch_;
    std::size_t hint_ = 0;
    long long lastKey_ = -1;
    Matrix viewProj_{};
    Vector3 eye_{};
    std::size_t meshTriangles_ = 0;
    int meshVertices_ = 0;
    FrameStats stats_{}, baseStats_{};
    bool loaded_ = false;

    unsigned int meshProgram_ = 0, lightProgram_ = 0, overlayProgram_ = 0;
    unsigned int meshVao_ = 0, meshVbo_ = 0, lightVao_ = 0, lightVbo_ = 0, emptyVao_ = 0, idxVbo_ = 0, gridSsbo_ = 0;
    int meshVpLoc_ = -1, meshEyeLoc_ = -1, lightVpLoc_ = -1, lightOffsetLoc_ = -1, lightDotLoc_ = -1;
    int overlayOriginLoc_ = -1, overlaySizeLoc_ = -1, overlayAcrossLoc_ = -1, overlayDownLoc_ = -1;

    // Running sums for the printed averages (every kReportEvery frames).
    double sumChosenUs_ = 0.0, sumBinnedUs_ = 0.0, sumHandOffUs_ = 0.0;
    std::uint32_t hits_ = 0, frames_ = 0;
};

} // namespace

std::unique_ptr<SceneFeature> MakeTiledLights164() { return std::make_unique<TiledLights164>(); }

} // namespace nosp::features
