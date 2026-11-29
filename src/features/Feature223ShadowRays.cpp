// Idea 223 (shadow rays with the learned surface on small statues) as a runnable own-scene feature. The logic is in
// ShadowRays223 (src/features/ShadowRays223.cpp, the core: no window, no drawing); this file owns the scene: three statues
// from winner 183's recorded inputs (armadillo, dragon_res1, Happy Buddha; a statue whose files are missing is skipped with
// its reason), three lights that orbit the statue, the statue drawn plainly and its surface points drawn as markers.
// The core runs the plain arm and the surface arm on every frame; B picks which arm's numbers and times are shown.
//   B: plain or surface arm   N: next statue   L: pause the lights   K: check on or off (wrong skips, reported only)
// The scoring and the shadow walks run on the CPU here (the answer is used by CPU code). The record ran both on the GPU.
#include "nosp/features/SceneFeature.hpp"

#include "nosp/features/DataRoot.hpp"
#include "nosp/features/ShadowRays223.hpp"
#include "nosp/render/MeshAsset.hpp"
#include "nosp/render/gl/GlApi.hpp"

#include "raylib.h"
#include "rlgl.h"

#include <algorithm>
#include <chrono>
#include <cmath>
#include <cstddef>
#include <cstdint>
#include <cstdio>
#include <memory>
#include <span>
#include <string>
#include <vector>

namespace nosp::features {

namespace {

constexpr std::size_t kMaxPoints223 = 4096;       ///< surface points per statue (the core's maxPoints)
constexpr float kLightDistance223 = 2.5f;         ///< a light's distance from the statue centre, in half diagonals (not on record)
constexpr float kLightRadPerSecond223 = 0.35f;    ///< the lights' orbit speed (radians per second)
constexpr float kMarkerRel223 = 0.006f;           ///< a marker's half length, as a share of the half diagonal
constexpr std::size_t kPathFrames223 = 256;       ///< frames of a statue's own camera orbit
constexpr float kCameraDistance223 = 2.2f;        ///< the camera orbit's distance, in half diagonals
constexpr float kTwoPi223 = 6.28318530f;
constexpr Color kMeshColour223{ 200, 200, 205, 255 };   ///< the statue's diffuse colour
constexpr Color kFacingColour223{ 255, 150, 40, 255 };  ///< a marker of a point that faces at least one light
constexpr Color kShadowColour223{ 60, 90, 200, 255 };   ///< a marker of a point that faces a light and is in shadow
constexpr Color kOtherColour223{ 120, 130, 145, 140 };  ///< a marker of a point that faces no light

/// One statue's recorded inputs: its name, its OBJ mesh (repo-relative) and winner 183's atlas (repo-relative to 183's folder).
struct StatueSpec223 {
    const char* name;
    const char* meshRel;
    const char* atlasRel;
};
constexpr StatueSpec223 kStatues223[] = {
    { "armadillo", "external/3d/stanford/converted/armadillo.obj.txt", "06_train/armadillo/seed1337/atlas.x179f.bin" },
    { "dragon_res1", "external/3d/dragon_res1.obj.txt", "06_train/dragon_res1/seed1337/atlas.x179f.bin" },
    { "happy_buddha", "external/3d/stanford/converted/happy_buddha.obj.txt", "06_train/happy_buddha/seed1337/atlas.x179f.bin" },
};
constexpr std::size_t kStatueCount223 = sizeof kStatues223 / sizeof kStatues223[0];

/// The arm whose numbers and picture are shown. Both arms are computed by the core on every frame.
enum class ShadowArm223 : std::uint8_t { Plain = 0, Surface = 1 };

Vector3 Diff223(Vector3 a, Vector3 b) { return { a.x - b.x, a.y - b.y, a.z - b.z }; }
float Dot223(Vector3 a, Vector3 b) { return a.x * b.x + a.y * b.y + a.z * b.z; }
Vector3 Cross223(Vector3 a, Vector3 b) { return { a.y * b.z - a.z * b.y, a.z * b.x - a.x * b.z, a.x * b.y - a.y * b.x }; }

/// The unit vector of v, or the zero vector when v has no length.
Vector3 Unit223(Vector3 v) {
    const float len = std::sqrt(Dot223(v, v));
    return len > 0.0f ? Vector3{ v.x / len, v.y / len, v.z / len } : Vector3{};
}

/// Microseconds since t0 (steady clock).
double MicrosSince223(std::chrono::steady_clock::time_point t0) {
    return std::chrono::duration<double, std::micro>(std::chrono::steady_clock::now() - t0).count();
}

/// A number with no decimals, as text (for the panel rows).
std::string Whole223(double v) {
    char buf[32];
    std::snprintf(buf, sizeof buf, "%.0f", v);
    return buf;
}

/// One statue on the GPU and on the CPU: its core, its flat mesh for drawing, its surface points and their markers.
struct Statue223 {
    std::string name;
    std::unique_ptr<ShadowRays223> core;
    Mesh mesh{};                         ///< the statue as flat triangles on the GPU, freed by Unload
    bool meshUploaded = false;
    Vector3 centre{};
    std::uint64_t triangles = 0;
    std::vector<ShadowPoint223> points;  ///< the surface points (triangle centroids); normals face the camera each frame
    std::vector<Vector3> baseNormals;    ///< each point's normal as the mesh gives it (the camera-facing copy is made each frame)
    std::vector<std::uint8_t> faces;     ///< per point: 1 when it faces at least one light this frame (its marker's colour)
};

/// Loads one statue: its core (mesh, BVH, cells, atlas), its drawing mesh and its surface points. False with \p why set.
bool LoadStatue223(const StatueSpec223& spec, Statue223& out, std::string& why, const char* idea = "183") {
    const std::string meshPath = render::ResolveAssetPath(spec.meshRel);
    if (meshPath.empty()) {
        why = std::string("mesh file missing: ") + spec.meshRel;
        return false;
    }
    const std::string atlasPath = render::ResolveAssetPath(dataroot::ResolveIdeaPath(idea, spec.atlasRel));
    if (atlasPath.empty()) {
        why = std::string("atlas missing from winner 183's recorded run: ") + spec.atlasRel;
        return false;
    }
    auto core = std::make_unique<ShadowRays223>();
    std::string error;
    if (!core->Load(ShadowInputs223{ spec.name, meshPath, atlasPath }, kMaxPoints223, error)) {
        why = error;
        return false;
    }
    // The same OBJ again, for the drawing mesh and the surface points (the core keeps its own copy).
    const render::MeshLoadResult loaded = render::LoadObjMesh(meshPath);
    if (!loaded.ok || loaded.mesh.Empty()) {
        why = "mesh has no usable triangles";
        return false;
    }
    const auto& tris = loaded.mesh.triangles;
    const std::size_t count = tris.size();

    Vector3 lo{ 1e30f, 1e30f, 1e30f };
    Vector3 hi{ -1e30f, -1e30f, -1e30f };
    for (const auto& t : tris) {
        for (const Vector3& v : { t.v0, t.v1, t.v2 }) {
            lo = { std::min(lo.x, v.x), std::min(lo.y, v.y), std::min(lo.z, v.z) };
            hi = { std::max(hi.x, v.x), std::max(hi.y, v.y), std::max(hi.z, v.z) };
        }
    }

    out.points.clear();
    out.points.reserve(kMaxPoints223);
    out.baseNormals.clear();
    out.baseNormals.reserve(kMaxPoints223);
    const std::size_t stride = std::max<std::size_t>(1, count / kMaxPoints223); // every stride-th triangle, deterministic
    float* vertices = static_cast<float*>(MemAlloc(static_cast<unsigned int>(9 * count * sizeof(float))));
    float* normals = static_cast<float*>(MemAlloc(static_cast<unsigned int>(9 * count * sizeof(float))));
    for (std::size_t i = 0; i < count; ++i) {
        const auto& t = tris[i];
        const Vector3 v[3] = { t.v0, t.v1, t.v2 };
        const Vector3 n = Unit223(Cross223(Diff223(v[1], v[0]), Diff223(v[2], v[0])));
        for (std::size_t q = 0; q < 3; ++q) {
            vertices[9 * i + 3 * q + 0] = v[q].x;
            vertices[9 * i + 3 * q + 1] = v[q].y;
            vertices[9 * i + 3 * q + 2] = v[q].z;
            normals[9 * i + 3 * q + 0] = n.x;
            normals[9 * i + 3 * q + 1] = n.y;
            normals[9 * i + 3 * q + 2] = n.z;
        }
        if (i % stride == 0 && out.points.size() < kMaxPoints223) {
            const Vector3 c{ (v[0].x + v[1].x + v[2].x) / 3.0f, (v[0].y + v[1].y + v[2].y) / 3.0f, (v[0].z + v[1].z + v[2].z) / 3.0f };
            out.points.push_back(ShadowPoint223{ c, n, static_cast<std::uint32_t>(i) });
            out.baseNormals.push_back(n);
        }
    }
    Mesh mesh{};
    mesh.vertexCount = static_cast<int>(3 * count);
    mesh.triangleCount = static_cast<int>(count);
    mesh.vertices = vertices;
    mesh.normals = normals;
    UploadMesh(&mesh, false);

    out.name = spec.name;
    out.core = std::move(core);
    out.mesh = mesh;
    out.meshUploaded = true;
    out.centre = Vector3{ 0.5f * (lo.x + hi.x), 0.5f * (lo.y + hi.y), 0.5f * (lo.z + hi.z) };
    out.triangles = count;
    out.faces.assign(out.points.size(), 0);
    return true;
}

class ShadowRaysFeature223 final : public SceneFeature {
public:
    ~ShadowRaysFeature223() override { Unload(); }

    const char* Id() const noexcept override { return "223"; }
    const char* Title() const noexcept override { return title_.c_str(); }
    const char* Summary() const noexcept override {
        return "Shadow rays are skipped where the learned surface says a cell is hidden from the light; those points are "
               "declared in shadow with no ray. The scoring and the rays run on the CPU here. The live numbers are illustrative.";
    }
    /// The recorded limit, with the record's GPU setup and the demo note.
    const char* Limit() const noexcept override {
        return "Recorded on the GPU: 5 of 5 statues up to 1.1 million triangles were faster than plain any-hit shadow rays "
               "(largest median over 3 seeds 0.8704 to 0.9695 of the plain time); this app is a CPU demo, and idea 216 failed at 2.5 million.";
    }

    bool OwnScene() const noexcept override { return true; }
    std::size_t OwnPathLength() const noexcept override { return loaded_ ? kPathFrames223 : 0; }
    bool CameraAt(std::size_t frame, Camera3D& out) const noexcept override {
        if (!loaded_ || frame >= kPathFrames223) return false;
        const Statue223& s = statues_[statue_];
        const float d = kCameraDistance223 * s.core->HalfDiagonal();
        const float a = kTwoPi223 * static_cast<float>(frame) / static_cast<float>(kPathFrames223);
        out.target = s.centre;
        out.up = Vector3{ 0.0f, 1.0f, 0.0f };
        out.fovy = 45.0f;
        out.projection = CAMERA_PERSPECTIVE;
        out.position = Vector3{ s.centre.x + d * std::cos(a), s.centre.y + 0.25f * d, s.centre.z + d * std::sin(a) };
        return true;
    }

    bool Load(const scene::WinnerScene& /*scene*/, std::string& error, const ProgressFn& progress) override {
        Unload();
        if (!render::gl::api.loaded) {
            error = "the OpenGL 4.3 helpers are not loaded (gl::Load)";
            return false;
        }
        if (dataroot::ActiveFor("223")) {
            // A 223 session (tools/sessions_sandbox/ideas/x223.py, the atlas training of winner 183 under this number):
            // its one mesh and its own atlas.
            const std::string m = dataroot::ActiveSession().meshName;
            const std::string meshRel = dataroot::ResolveMeshPath("223", "");
            const std::string atlasRel = "06_train/" + m + "/seed1337/atlas.x179f.bin";
            const StatueSpec223 spec{ m.c_str(), meshRel.c_str(), atlasRel.c_str() };
            Statue223 s;
            std::string why;
            if (LoadStatue223(spec, s, why, "223")) {
                statues_.push_back(std::move(s));
            } else {
                skipped_ = m + " (" + why + ")";
                std::printf("[NOSP] 223 session %s not loaded: %s\n", m.c_str(), why.c_str());
            }
        }
        for (std::size_t k = 0; k < kStatueCount223 && !dataroot::ActiveFor("223"); ++k) {
            const StatueSpec223& spec = kStatues223[k];
            if (progress) progress(std::string("223 ") + spec.name, 0.9f * static_cast<float>(k) / static_cast<float>(kStatueCount223));
            Statue223 s;
            std::string why;
            if (LoadStatue223(spec, s, why)) {
                statues_.push_back(std::move(s));
            } else {
                // A statue that fails is skipped; the others stay. The reason goes to the title and the console.
                if (!skipped_.empty()) skipped_ += "; ";
                skipped_ += std::string(spec.name) + " (" + why + ")";
                std::printf("[NOSP] 223 %s skipped: %s\n", spec.name, why.c_str());
            }
        }
        if (statues_.empty()) {
            error = "no statue loads: " + skipped_;
            Unload();
            return false;
        }
        material_ = LoadMaterialDefault();
        material_.maps[MATERIAL_MAP_DIFFUSE].color = kMeshColour223;
        statue_ = 0;
        arm_ = ShadowArm223::Surface;
        check_ = false;
        paused_ = false;
        time_ = 0.0f;
        ran_ = false;
        frameOk_ = false;
        stats_ = FrameStats{};
        baseStats_ = FrameStats{};
        loaded_ = true;
        UpdateTitle();
        std::printf("[NOSP] 223 extra memory: %.1f MB\n", static_cast<double>(ExtraMemoryBytes()) / (1024.0 * 1024.0));
        if (progress) progress("223 ready", 1.0f);
        return true;
    }

    void Unload() override {
        for (Statue223& s : statues_) {
            if (s.meshUploaded) UnloadMesh(s.mesh);
            s.meshUploaded = false;
        }
        statues_.clear();
        skipped_.clear();
        loaded_ = false;
    }

    std::size_t ExtraMemoryBytes() const noexcept override {
        std::size_t bytes = 0;
        for (const Statue223& s : statues_) {
            if (s.core) bytes += s.core->ExtraBytes();
            bytes += s.triangles * 9 * 2 * sizeof(float); // the drawing mesh on the GPU: positions and normals
            bytes += s.points.capacity() * sizeof(ShadowPoint223) + s.baseNormals.capacity() * sizeof(Vector3) + s.faces.capacity();
        }
        return bytes;
    }

    void Decide(const Camera3D& camera, float /*aspect*/) override {
        if (!loaded_) return;
        if (IsKeyPressed(KEY_B)) {
            arm_ = arm_ == ShadowArm223::Plain ? ShadowArm223::Surface : ShadowArm223::Plain;
            UpdateTitle();
        }
        if (IsKeyPressed(KEY_N)) {
            statue_ = (statue_ + 1) % statues_.size();
            UpdateTitle();
        }
        if (IsKeyPressed(KEY_L)) paused_ = !paused_;
        if (IsKeyPressed(KEY_K)) check_ = !check_;
        if (!paused_) time_ = std::fmod(time_ + GetFrameTime(), kTwoPi223 / kLightRadPerSecond223);

        Statue223& s = statues_[statue_];
        ShadowRays223& core = *s.core;
        const float dist = kLightDistance223 * core.HalfDiagonal();
        for (std::size_t l = 0; l < kShadowLightsPerFrame223; ++l) {
            const float a = kLightRadPerSecond223 * time_ + kTwoPi223 * static_cast<float>(l) / static_cast<float>(kShadowLightsPerFrame223);
            lights_[l] = Vector3{ s.centre.x + dist * std::cos(a), s.centre.y + 0.4f * dist, s.centre.z + dist * std::sin(a) };
        }
        // Each point's normal faces the camera (the core's facing test reads it).
        for (std::size_t i = 0; i < s.points.size(); ++i) {
            const Vector3 n = s.baseNormals[i];
            const bool flip = Dot223(n, Diff223(camera.position, s.points[i].position)) < 0.0f;
            s.points[i].normal = flip ? Vector3{ -n.x, -n.y, -n.z } : n;
        }

        // One arm per frame: only the shown arm is walked. Both arms run on a refresh frame (every kBaselineEvery223
        // frames, and on the first frame) so the plain baseline of the panel stays current, and while the check is on.
        const bool refresh = check_ || !haveBoth_ || (frameNo_ % kBaselineEvery223 == 0);
        ++frameNo_;
        const ShadowArms223 arms = refresh ? ShadowArms223::Both
                                           : (arm_ == ShadowArm223::Surface ? ShadowArms223::SurfaceOnly : ShadowArms223::PlainOnly);
        const auto t0 = std::chrono::steady_clock::now();
        CellScorer223* scorer = core.CpuScorer();
        frameOk_ = scorer != nullptr &&
                   core.RunFrame(std::span<const Vector3>(lights_, kShadowLightsPerFrame223), std::span<const ShadowPoint223>(s.points),
                                 *scorer, check_, frame_,
                                 arms);
        camera_ = camera;
        ran_ = true;
        if (!frameOk_) return;

        // A marker's state from the shown arm's own answers: 0 faces no light, 1 lit by at least one light, 2 faces a light
        // but is in shadow from every light it faces.
        {
            const std::span<const std::uint8_t> facing = core.Facing();
            const std::span<const std::uint8_t> ans = arm_ == ShadowArm223::Surface ? core.SurfaceAnswers() : core.PlainAnswers();
            const std::size_t P = s.points.size();
            for (std::size_t i = 0; i < P; ++i) {
                std::uint8_t state = 0;
                for (std::size_t l = 0; l < kShadowLightsPerFrame223; ++l) {
                    const std::size_t at = l * P + i;
                    if (at >= facing.size() || !facing[at]) continue;
                    if (!ans[at]) { state = 1; break; }
                    state = 2;
                }
                s.faces[i] = state;
            }
        }

        const ShadowCounts223& c = frame_.counts;
        const ShadowTimes223& tm = frame_.times;
        const bool surface = arm_ == ShadowArm223::Surface;
        // Each arm's numbers are kept from the last frame that walked it.
        if (arms != ShadowArms223::SurfaceOnly) {
            plainRays_ = c.raysPlain;
            plainUs_ = tm.plainTraceUs;
        }
        if (arms != ShadowArms223::PlainOnly) {
            surfaceRays_ = c.raysSurface;
            raysSkipped_ = c.skipped;
            cellsKept_ = c.cellsKept;
            scoringUs_ = tm.scoringUs;
            surfaceUs_ = tm.surfaceTraceUs;
        }
        if (arms == ShadowArms223::Both) haveBoth_ = true;
        stats_ = FrameStats{};
        stats_.objectsTotal = static_cast<std::size_t>(c.points);
        stats_.objectsKept = static_cast<std::size_t>(surface ? surfaceRays_ : plainRays_);
        stats_.groupsDrawn = static_cast<std::size_t>(cellsKept_);
        stats_.trianglesDrawn = s.triangles;
        stats_.decideUs = surface ? scoringUs_ + surfaceUs_ : plainUs_;
        baseStats_ = FrameStats{};
        baseStats_.objectsTotal = static_cast<std::size_t>(c.points);
        baseStats_.objectsKept = static_cast<std::size_t>(plainRays_);
        baseStats_.trianglesDrawn = s.triangles;
        baseStats_.decideUs = plainUs_;
    }

    void Submit() override {
        if (!loaded_) return;
        rlDrawRenderBatchActive(); // raylib's own batch first, so the order of draws stays as written
        const Statue223& s = statues_[statue_];
        BeginMode3D(camera_); // an own-scene feature sets its own 3D matrices (as feature 205 does)
        if (s.meshUploaded) DrawMesh(s.mesh, material_, MatrixIdentity());
        // The surface points as small crosses, one batch.
        const float h = kMarkerRel223 * s.core->HalfDiagonal();
        rlBegin(RL_LINES);
        for (std::size_t i = 0; i < s.points.size(); ++i) {
            const Vector3 p = s.points[i].position;
            const Color c = s.faces[i] == 1 ? kFacingColour223 : (s.faces[i] == 2 ? kShadowColour223 : kOtherColour223);
            rlColor4ub(c.r, c.g, c.b, c.a);
            rlVertex3f(p.x - h, p.y, p.z);
            rlVertex3f(p.x + h, p.y, p.z);
            rlVertex3f(p.x, p.y - h, p.z);
            rlVertex3f(p.x, p.y + h, p.z);
            rlVertex3f(p.x, p.y, p.z - h);
            rlVertex3f(p.x, p.y, p.z + h);
        }
        rlEnd();
        EndMode3D();
    }

    const FrameStats& Stats() const noexcept override { return stats_; }

    const char* KeysHelp() const noexcept override { return "B: plain or surface arm   N: next statue   L: pause the lights   K: check on or off"; }

    const FrameStats* OwnBaselineStats() const noexcept override { return loaded_ ? &baseStats_ : nullptr; }
    const char* OwnBaselineName() const noexcept override { return "plain any-hit shadow rays (every facing point walks)"; }

    /// The live counts of the last frame, as panel rows (shown, not recorded in the winner's record).
    void LiveRows(std::vector<std::string>& rows) const override {
        if (!loaded_) return;
        if (!ran_) {
            rows.push_back("counting...");
            return;
        }
        if (!frameOk_) {
            rows.push_back("frame refused: a point, a light or a triangle is out of range");
            return;
        }
        const bool surface = arm_ == ShadowArm223::Surface;
        const ShadowCounts223& c = frame_.counts;
        rows.push_back(std::string("arm shown: ") +
                       (surface ? "surface (hidden cells get no ray)" : "plain any-hit (every facing point walks)"));
        rows.push_back("rays traced: " + std::to_string(surface ? surfaceRays_ : plainRays_) + " of " + std::to_string(c.facing) +
                       " facing points");
        rows.push_back(surface ? "rays skipped (hidden cells, no ray): " + std::to_string(raysSkipped_)
                               : std::string("rays skipped: not used by the plain arm"));
        rows.push_back(c.checked ? "wrong skips: " + std::to_string(c.wrongSkips) + " (check on; reported only)"
                                 : std::string("wrong skips: not checked (K turns the check on)"));
        rows.push_back("microseconds: scoring " + Whole223(scoringUs_) + ", plain walks " + Whole223(plainUs_) +
                       ", surface walks " + Whole223(surfaceUs_));
        rows.push_back("one arm is walked per frame; the other arm's numbers are from its last refresh (every 30 frames)");
        rows.push_back(paused_ ? std::string("lights: paused (L resumes)") : std::string("lights: moving (L pauses)"));
        if (!skipped_.empty()) rows.push_back("statues not loaded: " + skipped_);
    }

private:
    /// The title: "223 shadow rays: <statue>, <arm>".
    void UpdateTitle() {
        std::string text = "223 shadow rays: ";
        text += statues_.empty() ? std::string("(not loaded)") : statues_[statue_].name;
        text += arm_ == ShadowArm223::Surface ? ", surface arm" : ", plain arm";
        title_ = text;
    }

    std::vector<Statue223> statues_; ///< the statues that loaded
    std::string skipped_;            ///< the statues that did not load, with their reasons
    std::size_t statue_ = 0;         ///< the shown statue
    ShadowArm223 arm_ = ShadowArm223::Surface;
    bool loaded_ = false;
    bool check_ = false;             ///< the wrong-skip check (reported only)
    bool paused_ = false;
    bool ran_ = false;               ///< a frame has run since Load
    bool frameOk_ = false;           ///< the last frame's RunFrame returned true
    float time_ = 0.0f;              ///< seconds of light motion (wrapped at one orbit)
    Vector3 lights_[kShadowLightsPerFrame223]{};
    ShadowFrame223 frame_{};
    static constexpr unsigned kBaselineEvery223 = 30; ///< frames between two refreshes of the arm that is not shown
    unsigned frameNo_ = 0;           ///< frames since Load
    bool haveBoth_ = false;          ///< both arms have been walked at least once since Load
    std::uint64_t plainRays_ = 0, surfaceRays_ = 0, raysSkipped_ = 0, cellsKept_ = 0; ///< each arm's counts from its last walk
    double plainUs_ = 0.0, scoringUs_ = 0.0, surfaceUs_ = 0.0;                    ///< each arm's times from its last walk
    FrameStats stats_{};
    FrameStats baseStats_{};
    Camera3D camera_{};              ///< the frame's camera, kept by Decide for Submit
    Material material_{};            ///< raylib's default material with the statue's colour; nothing to free beyond raylib's own
    std::string title_ = "223 shadow rays (small statues)";
};

} // namespace

std::unique_ptr<SceneFeature> MakeShadowRays223() { return std::make_unique<ShadowRaysFeature223>(); }

} // namespace nosp::features
