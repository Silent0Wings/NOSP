// Winner 125 as a runnable feature (batch 2, owner 2026-11-21): the occlusion live cache rebuilt, on the nine tier meshes of
// idea 95 (idea 166's scene S40 holds them; only the meshes are used, its objects are not drawn).
//
// Per frame (the winner's live arm, copied from winning_ideas/125_occlusion_live_cache_rebuilt/cpp/src, cleaned):
//   Decide (CPU): the ball cache lookup (a camera inside a stored ball is a hit; the arm's last slot is tested first). A miss
//                 runs the tier's camera network once (native AVX2, weights as the winner picked per tier), walks the tree with
//                 the tier's tau to a per-cell keep mask (non-removable cells are always drawn), and writes the kept cells'
//                 index ranges into a cache slot. Nothing is rebuilt and nothing is written to the GPU on a miss.
//   Submit (GPU): one glMultiDrawElements over the slot's ranges (the live arm), timed with a GPU query. In the same frame, the
//                 whole mesh (the recorded baseline, OwnBaselineStats) and the constant mask (the winner's unearned ablation,
//                 no network, no cache) are drawn and timed too. The constant mask has no panel line of its own (one baseline
//                 pointer in the interface), so its live share is written into Limit().
//
// Own scene: the camera path of each tier is the winner's 8 paths x 240 frames (1920 frames) on that tier's mesh; the nine tiers
// run one after the other (CameraAt picks the tier by frame). Each tier's cache is emptied when the tier changes.
// Inputs (read only, the winner's run folder): 05_tree/<tier>/tree.csv, removable.bin, constant_mask.bin;
// 06_weights/<tier>/seed1337/weights_<engine>.bin (the weights exported from idea 136's node_net_seed1337.onnx); 07_paths/speed_0/
// <tier>/camera_paths.csv. Pins (target, unit radius, tau, engine) copied from 09_live run_frames headers and state.json.
// Optional diagnostic: the environment variable NOSP_LIVE125_DECISIONS=<file.csv> writes one row per Decide (frame, tier, hit,
// kept ranges, kept triangles, kept cells): the same-answers check reads it beside the winner's run_frames.csv.
#include "nosp/features/DataRoot.hpp"
#include "nosp/features/LiveCache125.hpp"
#include "nosp/features/PlainPipeline.hpp"
#include "nosp/features/SceneFeature.hpp"
#include "nosp/features/StoredTable168Io.hpp" // DebugLine168 and the shared debug helpers (winner 168 view)
#include "nosp/render/MeshAsset.hpp"
#include "nosp/render/gl/GlApi.hpp"
#include "nosp/scene/MeshGroups.hpp"
#include "nosp/spatial/DatasetProvenance.hpp"

#include <nlohmann/json.hpp>

#include "raymath.h"
#include "rlgl.h"

#include <algorithm>
#include <array>
#include <chrono>
#include <cmath>
#include <cstddef>
#include <cstdio>
#include <cstdlib>
#include <fstream>
#include <iterator>
#include <memory>
#include <string>
#include <vector>

#if defined(_WIN32)
#define NOSP_125_GL_CALL __stdcall
#else
#define NOSP_125_GL_CALL
#endif

namespace nosp::features {

namespace {

constexpr const char* kRoot = "playground/_output/125_occlusion_live_cache_rebuilt/full";
constexpr const char* kSceneName = "S40"; // idea 166's scene file: its nine meshes are the tier meshes (sha256 checked there)
constexpr std::size_t kCacheSlots = 512;  // the winner's cache_slots
constexpr std::size_t kFramesPerTier = 1920; // 8 paths x 240 frames (the winner's gate paths)
constexpr std::size_t kTiers = 9;
constexpr double kCoveringRad = 0.486214426; // the winner's covering_radius_rad
constexpr double kMargin = 0.01;             // the winner's margin
constexpr float kFovy = 45.0f;               // the winner's camera

// One tier: the rig (the camera target of its run), its unit radius, tau of seed 1337 (state.json, idea 136's networks), and the
// weight file the winner's engine pick used for that tier (GRADUATION.md, inference engine table: i8 or f16).
struct Tier {
    const char* name;
    float target[3];
    double unitRadius;
    double tau;
    std::uint32_t weightType; // 1 f16, 2 i8
    const char* weightFile;
    double covering = kCoveringRad; // idea 79's covering radius of the tier (a session's own, from its tier.json)
};

constexpr Tier kTierTable[kTiers] = {
    { "T100k_1", { 1.04999995f, 0.5f, 0.490914166f }, 3.79344463, 1.564621925354004e-05, 2, "weights_i8.bin" },
    { "T100k_2", { 0.925714493f, 0.5f, 0.799370766f }, 3.97075367, 0.008554279804229736, 2, "weights_i8.bin" },
    { "T100k_3", { 0.831250012f, 0.5f, 0.897623479f }, 3.97162175, 0.0022661983966827393, 1, "weights_f16.bin" },
    { "T250k_1", { 1.04999995f, 0.5f, 0.832540572f }, 4.29804564, 0.007939070463180542, 2, "weights_i8.bin" },
    { "T250k_2", { 1.51589644f, 0.5f, 1.36745358f }, 6.31632853, 0.005285471677780151, 2, "weights_i8.bin" },
    { "T250k_3", { 2.01646638f, 0.5f, 1.60000002f }, 7.88007641, 0.0030353665351867676, 2, "weights_i8.bin" },
    { "T500k_1", { 2.1500001f, 0.5f, 1.60000002f }, 8.19267368, 0.0020250678062438965, 2, "weights_i8.bin" },
    { "T500k_2", { 2.1500001f, 0.5f, 2.1500001f }, 9.25988674, 0.002525806427001953, 2, "weights_i8.bin" },
    { "T500k_3", { 2.1500001f, 0.5f, 2.02765393f }, 9.00720787, 0.007510483264923096, 1, "weights_f16.bin" },
};

// The tier's data on the GPU and in host arrays.
struct TierCase {
    const Tier* tier = nullptr;
    std::size_t sceneMesh = 0;
    std::vector<live125::GroupSpan> groups;
    std::vector<std::uint8_t> removable;    // 1 = removable cell
    std::vector<std::uint8_t> constantMask; // 1 = drawn by the constant arm
    std::vector<std::int32_t> left, right, group;
    live125::NativeMlp net;
    std::vector<float> cams; // 3 floats per frame: the eye
    std::uint32_t vao = 0, vbo = 0, ebo = 0;
    std::size_t indexCount = 0;
    std::size_t vertexFloats = 0;
    std::size_t triangles = 0;
    std::vector<int> constCounts;
    std::vector<const void*> constOffsets;
    int constRanges = 0;
    std::size_t constCells = 0;
    std::size_t constTriangles = 0;
};

using MultiDrawElementsFn = void(NOSP_125_GL_CALL*)(render::gl::GLenum, const render::gl::GLsizei*, render::gl::GLenum,
                                                    const void* const*, render::gl::GLsizei);

constexpr const char* kVertexShader = R"(#version 430
layout(location = 0) in vec3 aPos;
uniform mat4 uVp;
out vec3 vWorld;
void main() {
    vWorld = aPos;
    gl_Position = uVp * vec4(aPos, 1.0);
}
)";

constexpr const char* kFragmentShader = R"(#version 430
in vec3 vWorld;
uniform vec3 uEye;
out vec4 fragColor;
void main() {
    vec3 n = normalize(cross(dFdx(vWorld), dFdy(vWorld)));
    if (dot(n, uEye - vWorld) < 0.0) n = -n;
    const vec3 light = normalize(vec3(0.45, 0.8, 0.35));
    float d = max(dot(n, light), 0.0);
    fragColor = vec4(vec3(0.62, 0.74, 0.90) * (0.22 + 0.78 * d), 1.0);
}
)";

// The debug view's shaders (DrawDebug): one colour per draw from uColor; no light.
constexpr const char* kDebugVertex = R"(#version 430
layout(location = 0) in vec3 aPos;
uniform mat4 uVp;
void main() {
    gl_Position = uVp * vec4(aPos, 1.0);
}
)";

constexpr const char* kDebugFragment = R"(#version 430
uniform vec4 uColor;
out vec4 fragColor;
void main() {
    fragColor = uColor;
}
)";

constexpr float kPi = 3.14159265f;
constexpr int kFlashFrames = 15; // a miss lights the mesh for this many debug frames
constexpr std::array<float, 3> kGreen{ 0.20f, 0.90f, 0.35f };  // answered from the cache
constexpr std::array<float, 3> kOrange{ 1.00f, 0.55f, 0.10f }; // worked out fresh (the network ran)
const Color kFaintDot{ 150, 160, 176, 200 };
const Color kLitDot{ 255, 220, 40, 255 };
const Color kBallLine{ 120, 200, 255, 150 };

/// A small cross (three segments) at p, arms arm.
void AppendCross(std::vector<DebugLine168>& lines, Vector3 p, float arm, Color c) {
    lines.push_back(DebugLine168{ Vector3{ p.x - arm, p.y, p.z }, Vector3{ p.x + arm, p.y, p.z }, c });
    lines.push_back(DebugLine168{ Vector3{ p.x, p.y - arm, p.z }, Vector3{ p.x, p.y + arm, p.z }, c });
    lines.push_back(DebugLine168{ Vector3{ p.x, p.y, p.z - arm }, Vector3{ p.x, p.y, p.z + arm }, c });
}

/// A circle of radius radius about centre in the plane of the unit vectors u and v.
void AppendRing(std::vector<DebugLine168>& lines, Vector3 centre, Vector3 u, Vector3 v, float radius, Color c) {
    constexpr int kSegments = 36;
    Vector3 prev = Vector3Add(centre, Vector3Scale(u, radius));
    for (int s = 1; s <= kSegments; ++s) {
        const float t = 2.0f * kPi * static_cast<float>(s) / static_cast<float>(kSegments);
        const Vector3 next = Vector3Add(centre, Vector3Add(Vector3Scale(u, radius * std::cos(t)), Vector3Scale(v, radius * std::sin(t))));
        lines.push_back(DebugLine168{ prev, next, c });
        prev = next;
    }
}

/// A ball as three great circles about centre.
void AppendBall(std::vector<DebugLine168>& lines, Vector3 centre, float radius, Color c) {
    const Vector3 x{ 1.0f, 0.0f, 0.0f }, y{ 0.0f, 1.0f, 0.0f }, z{ 0.0f, 0.0f, 1.0f };
    AppendRing(lines, centre, x, y, radius, c);
    AppendRing(lines, centre, y, z, radius, c);
    AppendRing(lines, centre, z, x, radius, c);
}

constexpr const char* kLimitBefore = "Unearned: a constant mask (no network, no camera) is faster in the record; its live share shows here after the first frame.";

bool ReadLines(const std::string& path, std::vector<std::string>& lines) {
    std::ifstream in(path);
    if (!in) return false;
    std::string line;
    while (std::getline(in, line)) {
        if (!line.empty() && line.back() == '\r') line.pop_back();
        lines.push_back(line);
    }
    return true;
}

bool ReadBytesFile(const std::string& path, std::vector<std::uint8_t>& out) {
    std::ifstream in(path, std::ios::binary);
    if (!in) return false;
    out.assign(std::istreambuf_iterator<char>(in), std::istreambuf_iterator<char>());
    return true;
}

// The repo-relative input, resolved from the working directory upward; empty when missing.
std::string Input(const std::string& rel) { return render::ResolveAssetPath(rel); }

bool EndsWith(const std::string& s, const std::string& suffix) {
    return s.size() >= suffix.size() && s.compare(s.size() - suffix.size(), suffix.size(), suffix) == 0;
}

class LiveCache125Feature final : public SceneFeature {
public:
    LiveCache125Feature() { limit_ = kLimitBefore; }
    ~LiveCache125Feature() override { Unload(); }

    const char* Id() const noexcept override { return "125"; }
    const char* Title() const noexcept override { return "125 occlusion live cache"; }
    const char* Summary() const noexcept override {
        return "Each camera position keeps the parts it draws in a cache of nearby positions; a new position runs a small "
               "network on the CPU for the parts to draw.";
    }
    const char* Limit() const noexcept override { return limit_.c_str(); }

    bool OwnScene() const noexcept override { return true; }
    std::size_t OwnPathLength() const noexcept override {
        return (dataroot::ActiveFor("125") ? std::size_t{ 1 } : kTiers) * kFramesPerTier;
    }

    bool CameraAt(std::size_t frame, Camera3D& out) const noexcept override {
        if (frame >= OwnPathLength() || !loadedPaths_) return false;
        const std::size_t k = frame / kFramesPerTier;
        const std::size_t i = frame % kFramesPerTier;
        if (k >= tiers_.size()) return false;
        requested_ = k;
        frameIndex_ = i;
        const TierCase& t = tiers_[k];
        out.position = Vector3{ t.cams[3 * i], t.cams[3 * i + 1], t.cams[3 * i + 2] };
        out.target = Vector3{ t.tier->target[0], t.tier->target[1], t.tier->target[2] };
        out.up = Vector3{ 0.0f, 1.0f, 0.0f };
        out.fovy = kFovy;
        out.projection = CAMERA_PERSPECTIVE;
        return true;
    }

    bool Load(const scene::WinnerScene& /*scene*/, std::string& error, const ProgressFn& progress) override {
        Unload();
        if (!render::gl::api.loaded) {
            error = "the OpenGL 4.3 helpers are not loaded (gl::Load)";
            return false;
        }
        if (!live125::CpuHasAvx2FmaF16c()) {
            error = "winner 125 needs a CPU with AVX2, FMA and F16C (its native network)";
            return false;
        }
        multiDraw_ = reinterpret_cast<MultiDrawElementsFn>(rlGetProcAddress("glMultiDrawElements"));
        if (multiDraw_ == nullptr) {
            error = "glMultiDrawElements is not available from the driver";
            return false;
        }

        // The recorded run: the nine tier meshes of idea 166's scene S40. A session (interactive mode): its one mesh.
        const bool session = dataroot::ActiveFor("125");
        scene::WinnerScene nine;
        tiers_.clear();
        if (session) {
            progress("your session: the mesh and its tier file", 0.0f);
            if (!LoadSessionTier(error)) return false;
            tiers_.resize(1);
            tiers_[0].tier = &sessionTier_;
            tiers_[0].sceneMesh = 0;
            progress("your session: tree, network, paths", 0.5f);
            if (!LoadTierHost(sessionMesh_, tiers_[0], error)) return false;
        } else {
            progress("nine tier meshes (idea 166's scene S40, meshes only)", 0.0f);
            if (!scene::LoadWinnerScene(kSceneName, nine, error)) {
                error = std::string("scene ") + kSceneName + ": " + error;
                return false;
            }
            if (nine.meshes.size() != kTiers) {
                error = "scene S40 must hold the nine tier meshes, it holds " + std::to_string(nine.meshes.size());
                return false;
            }
            tiers_.resize(kTiers);
            for (std::size_t k = 0; k < kTiers; ++k) {
                const Tier& tier = kTierTable[k];
                std::size_t found = nine.meshes.size();
                for (std::size_t j = 0; j < nine.file.meshPaths.size(); ++j) {
                    if (EndsWith(nine.file.meshPaths[j], std::string(tier.name) + ".obj")) found = j;
                }
                if (found >= nine.meshes.size()) {
                    error = std::string("scene S40 has no mesh named ") + tier.name + ".obj";
                    return false;
                }
                tiers_[k].tier = &tier;
                tiers_[k].sceneMesh = found;
                const float fraction = 0.1f + 0.8f * static_cast<float>(k) / static_cast<float>(kTiers);
                progress(std::string("tier ") + tier.name + " (tree, network, paths)", fraction);
                if (!LoadTierHost(nine.meshes[found], tiers_[k], error)) return false;
            }
        }

        std::size_t maxGroups = 0;
        std::size_t maxNodes = 0;
        for (const TierCase& t : tiers_) {
            maxGroups = std::max(maxGroups, t.groups.size());
            maxNodes = std::max(maxNodes, t.left.size());
        }
        cache_ = std::make_unique<live125::BallCache>(kCacheSlots, maxGroups);
        keptGroup_.assign(maxGroups, 0);
        mask_.assign(maxGroups, 0);
        tested_.assign(maxNodes, 0);
        loadedPaths_ = true;

        program_ = rlLoadShaderProgram(kVertexShader, kFragmentShader);
        if (program_ == 0 || program_ == rlGetShaderIdDefault()) {
            program_ = 0;
            error = "the shader of winner 125 failed to build (see the log above)";
            Unload();
            return false;
        }
        vpLoc_ = rlGetLocationUniform(program_, "uVp");
        eyeLoc_ = rlGetLocationUniform(program_, "uEye");

        progress("tier meshes on the GPU", 0.95f);
        for (TierCase& t : tiers_) {
            if (!UploadTier(session ? sessionMesh_ : nine.meshes[t.sceneMesh], t, error)) {
                Unload();
                return false;
            }
        }

        extraBytes_ = cache_->Bytes() + (keptGroup_.size() + mask_.size() + tested_.size()) + 1024;
        for (const TierCase& t : tiers_) {
            extraBytes_ += t.left.size() * 3 * sizeof(std::int32_t) + t.removable.size() + t.constantMask.size() +
                           t.net.Bytes() + t.cams.size() * sizeof(float) + t.groups.size() * sizeof(live125::GroupSpan) +
                           t.constCounts.size() * (sizeof(int) + sizeof(const void*));
            extraBytes_ += t.indexCount * sizeof(std::uint32_t) + t.vertexFloats * sizeof(float); // the tier's own GPU copy
        }

        if (const char* path = std::getenv("NOSP_LIVE125_DECISIONS")) {
            log_.open(path);
            if (!log_) {
                error = std::string("cannot write the decisions log ") + path;
                Unload();
                return false;
            }
            log_ << "frame,tier,hit,kept_ranges,kept_triangles,kept_cells\n";
        }

        stats_ = FrameStats{};
        stats_.objectsTotal = 1;
        baseStats_ = FrameStats{};
        baseStats_.objectsTotal = 1;
        baseStats_.objectsKept = 1;
        loaded_ = true;
        SwitchTo(0);
        return true;
    }

    void Unload() override {
        if (log_.is_open()) log_.close();
        for (TierCase& t : tiers_) {
            if (t.ebo != 0) rlUnloadVertexBuffer(t.ebo);
            if (t.vbo != 0) rlUnloadVertexBuffer(t.vbo);
            if (t.vao != 0) rlUnloadVertexArray(t.vao);
        }
        if (program_ != 0) rlUnloadShaderProgram(program_);
        if (debugProgram_ != 0) rlUnloadShaderProgram(debugProgram_);
        debugProgram_ = 0;
        tiers_.clear();
        cache_.reset();
        keptGroup_.clear();
        mask_.clear();
        tested_.clear();
        program_ = 0;
        loaded_ = false;
        loadedPaths_ = false;
        extraBytes_ = 0;
    }

    std::size_t ExtraMemoryBytes() const noexcept override { return extraBytes_; }

    void Decide(const Camera3D& camera, float aspect) override {
        if (!loaded_) return;
        const auto t0 = std::chrono::steady_clock::now();
        if (requested_ != active_) SwitchTo(requested_);
        TierCase& t = tiers_[active_];
        viewProj_ = PlainPipeline::ViewProjection(camera, aspect);
        eye_ = camera.position;
        const double ex = eye_.x;
        const double ey = eye_.y;
        const double ez = eye_.z;

        int slot = cache_->Find(ex, ey, ez, lastSlot_);
        const bool hit = slot >= 0;
        if (!hit) slot = Miss(t, ex, ey, ez);
        lastSlot_ = slot;
        lastHit_ = hit;

        drawCounts_ = cache_->CountsOf(slot);
        drawOffsets_ = cache_->OffsetsOf(slot);
        drawRanges_ = cache_->RangesOf(slot);
        stats_.decideUs = std::chrono::duration<double, std::micro>(std::chrono::steady_clock::now() - t0).count();
        stats_.objectsKept = 1;
        stats_.objectsTotal = 1;
        stats_.groupsDrawn = cache_->KeptCellsOf(slot);
        stats_.trianglesDrawn = cache_->KeptTrianglesOf(slot);
        if (log_.is_open()) {
            log_ << frameIndex_ << ',' << active_ << ',' << (hit ? 1 : 0) << ',' << drawRanges_ << ',' << stats_.trianglesDrawn << ','
                 << stats_.groupsDrawn << '\n';
        }
    }

    void Submit() override {
        if (!loaded_) return;
        const TierCase& t = tiers_[active_];
        const int fullCount[1] = { static_cast<int>(t.indexCount) };
        const void* const fullOffset[1] = { nullptr };
        rlDrawRenderBatchActive(); // raylib's own batch first, so the order of draws stays as written
        rlEnableDepthTest();
        rlEnableBackfaceCulling();
        rlEnableShader(program_);
        rlSetUniformMatrix(vpLoc_, viewProj_);
        const float eye[3] = { eye_.x, eye_.y, eye_.z };
        rlSetUniform(eyeLoc_, eye, RL_SHADER_UNIFORM_VEC3, 1);
        rlEnableVertexArray(t.vao);

        liveTimer_.Begin();
        Draw(drawCounts_, drawOffsets_, drawRanges_);
        liveTimer_.End();

        baseTimer_.Begin();
        Draw(fullCount, fullOffset, 1);
        baseTimer_.End();

        constTimer_.Begin();
        Draw(t.constCounts.data(), t.constOffsets.data(), t.constRanges);
        constTimer_.End();

        rlDisableVertexArray();
        rlDisableShader();

        stats_.gpuUs = liveTimer_.LastMicroseconds();
        baseStats_.gpuUs = baseTimer_.LastMicroseconds();
        constUs_ = constTimer_.LastMicroseconds();
        baseStats_.groupsDrawn = t.groups.size();
        baseStats_.trianglesDrawn = t.triangles;
        RefreshLimit();
        if (debugOn_) DrawDebug(); // after the timed spans: the debug view is never timed
    }

    const FrameStats& Stats() const noexcept override { return stats_; }

    const FrameStats* OwnBaselineStats() const noexcept override { return &baseStats_; }
    const char* OwnBaselineName() const noexcept override { return "whole mesh, same frames"; }

    void SetDebugView(bool on) override { debugOn_ = on; }
    const char* DebugLegend() const noexcept override {
        return "Green means the picture came from the cache this frame and orange means the network ran (it flashes at the "
               "moment of a miss); magenta ghosts are the parts the cache skips, and the balls are the cached camera positions.";
    }

private:
    /// DEBUG VIEW: the live list tinted (green from the cache, orange when the network ran), the parts the list skips as
    /// magenta ghosts (CPU only: the complement of the list's ranges, no read-back), the cached balls and the camera, and
    /// the label at the rig. Leaves the state Submit leaves.
    void DrawDebug() {
        if (!loaded_ || !EnsureDebugProgram()) return;
        const TierCase& t = tiers_[active_];
        if (!lastHit_) flash_ = kFlashFrames;
        // A miss flashes: more opaque while the flash lasts; the colour stays saturated.
        const float f = static_cast<float>(flash_) / static_cast<float>(kFlashFrames);
        const std::array<float, 3>& base = lastHit_ ? kGreen : kOrange;
        float fill[4]{ base[0], base[1], base[2], (lastHit_ ? 0.30f : 0.42f) + 0.25f * f };
        float edge[4]{ base[0], base[1], base[2], 0.95f };
        const float ghostFill[4] = { 1.0f, 0.35f, 0.85f, 0.30f }; // translucent magenta
        const float ghostEdge[4] = { 0.45f, 0.92f, 1.0f, 0.95f }; // light blue edges
        if (flash_ > 0) --flash_;

        rlDrawRenderBatchActive();
        rlEnableColorBlend();
        rlSetBlendMode(RL_BLEND_ALPHA);
        rlEnableDepthTest();
        rlDisableDepthMask();
        rlEnableBackfaceCulling();
        rlEnableShader(debugProgram_);
        rlSetUniformMatrix(debugVp_, viewProj_);
        rlEnableVertexArray(t.vao);

        ComplementOf(t);
        DebugPasses(ghostFill, ghostEdge, ghostCounts_.data(), ghostOffsets_.data(), static_cast<int>(ghostCounts_.size()));
        DebugPasses(fill, edge, drawCounts_, drawOffsets_, drawRanges_);

        rlDisableVertexArray();
        rlDisableShader();
        rlEnableDepthMask();

        // The balls: the live one (its camera's answer) in colour, the other filled slots faint; the camera in yellow.
        lines_.clear();
        const float arm = 0.02f * static_cast<float>(t.tier->unitRadius);
        const std::size_t slots = cache_->Slots();
        for (std::size_t s = 0; s < slots; ++s) {
            const live125::BallCache::BallView b = cache_->BallOf(static_cast<int>(s));
            if (!b.used || static_cast<int>(s) == lastSlot_) continue;
            AppendCross(lines_, Vector3{ static_cast<float>(b.x), static_cast<float>(b.y), static_cast<float>(b.z) }, arm, kFaintDot);
        }
        const live125::BallCache::BallView live = cache_->BallOf(lastSlot_);
        if (live.used) {
            const Vector3 c{ static_cast<float>(live.x), static_cast<float>(live.y), static_cast<float>(live.z) };
            AppendBall(lines_, c, static_cast<float>(live.radius), kBallLine);
            AppendCross(lines_, c, arm, kLitDot);
        }
        AppendCross(lines_, eye_, 2.0f * arm, kLitDot);
        DrawDebugLines168(lines_, viewProj_);

        const std::string slotText = std::to_string(lastSlot_) + " of " + std::to_string(slots);
        const std::string text = lastHit_ ? "cache: hit (ball " + slotText + ")" : "miss: network ran (ball " + slotText + " filled)";
        Vector2 at{};
        const Vector3 rig{ t.tier->target[0], t.tier->target[1], t.tier->target[2] };
        if (ScreenOfWorld168(viewProj_, rig, at)) DrawDebugLabel168(at, text);
        rlEnableDepthTest();
        rlEnableDepthMask();
        rlEnableBackfaceCulling();
        rlEnableColorBlend();
        rlSetBlendMode(RL_BLEND_ALPHA);
    }

    bool EnsureDebugProgram() {
        if (debugProgram_ != 0) return true;
        debugProgram_ = rlLoadShaderProgram(kDebugVertex, kDebugFragment);
        if (debugProgram_ == 0 || debugProgram_ == rlGetShaderIdDefault()) {
            debugProgram_ = 0;
            return false;
        }
        debugVp_ = rlGetLocationUniform(debugProgram_, "uVp");
        debugColour_ = rlGetLocationUniform(debugProgram_, "uColor");
        return true;
    }

    /// The groups the live list does not draw, as index runs (ghostCounts_, ghostOffsets_): CPU only, from the list's ranges.
    void ComplementOf(const TierCase& t) {
        drawnRanges_.clear();
        for (int i = 0; i < drawRanges_; ++i) {
            const auto begin = static_cast<std::uint32_t>(reinterpret_cast<std::uintptr_t>(drawOffsets_[i]) / sizeof(std::uint32_t));
            drawnRanges_.emplace_back(begin, begin + static_cast<std::uint32_t>(drawCounts_[i]));
        }
        std::sort(drawnRanges_.begin(), drawnRanges_.end());
        ghostCounts_.clear();
        ghostOffsets_.clear();
        std::uint32_t runEnd = 0;
        bool open = false;
        for (const live125::GroupSpan& g : t.groups) {
            // Drawn when the last range that starts at or before the group's first index reaches past it.
            const auto it = std::upper_bound(drawnRanges_.begin(), drawnRanges_.end(), g.firstIndex,
                                             [](std::uint32_t v, const std::pair<std::uint32_t, std::uint32_t>& r) { return v < r.first; });
            if (it != drawnRanges_.begin() && g.firstIndex < (it - 1)->second) {
                open = false;
                continue;
            }
            if (open && g.firstIndex == runEnd) {
                ghostCounts_.back() += static_cast<int>(g.indexCount);
            } else {
                ghostCounts_.push_back(static_cast<int>(g.indexCount));
                ghostOffsets_.push_back(reinterpret_cast<const void*>(static_cast<std::uintptr_t>(g.firstIndex) * sizeof(std::uint32_t)));
            }
            runEnd = g.firstIndex + g.indexCount;
            open = true;
        }
    }

    /// One translucent fill pass and one wire pass of the given index runs, each in its colour.
    void DebugPasses(const float fill[4], const float edge[4], const int* counts, const void* const* offsets, int ranges) {
        if (ranges <= 0) return;
        for (const bool wire : { false, true }) {
            rlSetUniform(debugColour_, wire ? edge : fill, RL_SHADER_UNIFORM_VEC4, 1);
            if (wire) rlEnableWireMode();
            multiDraw_(render::gl::kTriangles, counts, render::gl::kUnsignedInt, offsets, ranges);
            rlDrawRenderBatchActive();
            if (wire) rlDisableWireMode();
        }
    }

    // The arm's miss: the network, the walk and the mask, written into a free (or the least recently used) slot.
    int Miss(TierCase& t, double ex, double ey, double ez) {
        const int s = cache_->Victim();
        const double rx = t.tier->target[0];
        const double ry = t.tier->target[1];
        const double rz = t.tier->target[2];
        const double dx = ex - rx;
        const double dy = ey - ry;
        const double dz = ez - rz;
        const double radius = live125::BallRadius(std::sqrt(dx * dx + dy * dy + dz * dz), t.tier->covering, kMargin);
        const std::size_t groups = t.groups.size();
        const std::size_t nodes = t.left.size();
        if (!live125::CameraFeatures(ex, ey, ez, rx, ry, rz, t.tier->unitRadius, t.net.Features())) {
            // The camera is at the rig centre (no direction): every cell is drawn, so nothing is hidden by mistake.
            std::fill(mask_.begin(), mask_.begin() + static_cast<std::ptrdiff_t>(groups), std::uint8_t{ 1 });
        } else {
            t.net.Hidden();
            const float thr = live125::LogitThreshold(t.tier->tau);
            live125::LazyWalk(t.net, thr, nodes, t.left.data(), t.right.data(), t.group.data(), tested_.data(), keptGroup_.data(),
                              groups);
            for (std::size_t g = 0; g < groups; ++g) {
                mask_[g] = (keptGroup_[g] != 0 || t.removable[g] == 0) ? 1 : 0;
            }
        }
        std::size_t cells = 0;
        std::size_t tris = 0;
        const int n = live125::FillRanges(mask_.data(), t.groups.data(), groups, cache_->Counts(s), cache_->Offsets(s), cells, tris);
        cache_->Store(s, ex, ey, ez, radius, n, cells, tris);
        return s;
    }

    // A new tier: its cache is empty, the arm draws its first miss.
    void SwitchTo(std::size_t k) {
        active_ = k;
        requested_ = k;
        if (cache_) cache_->Clear();
        lastSlot_ = -1;
    }

    void Draw(const int* counts, const void* const* offsets, int ranges) {
        if (ranges <= 0) return;
        multiDraw_(render::gl::kTriangles, counts, render::gl::kUnsignedInt, offsets, ranges);
    }

    void RefreshLimit() {
        const double base = baseStats_.gpuUs;
        if (base > 0.0 && constUs_ > 0.0 && stats_.gpuUs > 0.0) {
            char buf[256];
            std::snprintf(buf, sizeof buf,
                          "Unearned: a constant mask is faster (here %.0f %% of the whole mesh's draw; this live arm's draw %.0f %%).",
                          100.0 * constUs_ / base, 100.0 * stats_.gpuUs / base);
            limit_ = buf;
        } else {
            limit_ = kLimitBefore;
        }
    }

    /// A session's tier: its mesh (the session's mesh.obj, checked against the hash of session.json, grouped at max 64 as the
    /// winner's meshes are) and its rig, unit radius, tau, covering radius and weight file from 05_tree/<mesh>/tier.json.
    bool LoadSessionTier(std::string& error) {
        const dataroot::Session& ses = dataroot::ActiveSession();
        std::string sha, shaErr;
        const std::string want = dataroot::ExpectedMeshSha256("125", "");
        if (!spatial::ComputeFileSha256Hex(ses.meshPath, sha, &shaErr) || (!want.empty() && sha != want)) {
            error = "your session's mesh does not match its session.json hash: " + ses.meshPath;
            return false;
        }
        const std::string tierPath = dataroot::ResolveIdeaPath("125", "05_tree/" + ses.meshName + "/tier.json");
        nlohmann::json j;
        try {
            std::ifstream f(tierPath);
            if (!f) {
                error = "missing input: " + tierPath;
                return false;
            }
            j = nlohmann::json::parse(f);
            const auto& target = j.at("target");
            sessionName_ = ses.meshName;
            sessionWeights_ = j.at("weights").get<std::string>();
            sessionTier_ = Tier{ sessionName_.c_str(),
                                 { target.at(0).get<float>(), target.at(1).get<float>(), target.at(2).get<float>() },
                                 j.at("unit_radius").get<double>(), j.at("tau").get<double>(),
                                 j.at("weight_type").get<std::uint32_t>(), sessionWeights_.c_str(),
                                 j.at("covering_radius_rad").get<double>() };
        } catch (const std::exception& e) {
            error = tierPath + ": " + e.what();
            return false;
        }
        render::MeshLoadResult loaded = render::LoadObjMesh(ses.meshPath);
        if (!loaded.ok || loaded.mesh.Empty()) {
            error = "no usable triangles in " + ses.meshPath;
            return false;
        }
        const scene::Topology topo = scene::AnalyseTopology(loaded.mesh.triangles);
        const scene::Groups groups = scene::BuildGroups(loaded.mesh.triangles, topo, scene::kWinnerMaxGroup);
        sessionMesh_ = scene::SceneMesh{};
        sessionMesh_.path = ses.meshPath;
        sessionMesh_.groupCount = groups.desc.size();
        sessionMesh_.grouped = scene::BuildGroupedMesh(loaded.mesh.triangles, groups.groupOf, groups.desc.size());
        return true;
    }

    // Host data of one tier: the tree, the cell flags, the constant mask's ranges, the network, the camera path.
    bool LoadTierHost(const scene::SceneMesh& mesh, TierCase& t, std::string& error) {
        const Tier& tier = *t.tier;
        const std::size_t groupCount = mesh.groupCount;
        if (mesh.grouped.groupFirst.size() != groupCount || mesh.grouped.groupCount.size() != groupCount) {
            error = std::string(tier.name) + ": the mesh's group table does not match its group count";
            return false;
        }
        t.groups.resize(groupCount);
        for (std::size_t g = 0; g < groupCount; ++g) {
            t.groups[g].firstIndex = mesh.grouped.groupFirst[g];
            t.groups[g].indexCount = mesh.grouped.groupCount[g];
        }
        t.triangles = mesh.grouped.TriangleCount();
        t.indexCount = mesh.grouped.indices.size();
        t.vertexFloats = mesh.grouped.positions.size();

        // The recorded run's files, or the same relative names inside the session folder (DataRoot).
        const auto in = [&tier](const std::string& rel) {
            return Input(dataroot::ResolveIdeaPath("125", rel, std::string(kRoot) + "/" + rel));
        };
        const std::string treePath = in(std::string("05_tree/") + tier.name + "/tree.csv");
        const std::string removablePath = in(std::string("05_tree/") + tier.name + "/removable.bin");
        const std::string constantPath = in(std::string("05_tree/") + tier.name + "/constant_mask.bin");
        const std::string weightPath = in(std::string("06_weights/") + tier.name + "/seed1337/" + tier.weightFile);
        const std::string pathCsv = in(std::string("07_paths/speed_0/") + tier.name + "/camera_paths.csv");
        for (const std::string* p : { &treePath, &removablePath, &constantPath, &weightPath, &pathCsv }) {
            if (p->empty()) {
                error = std::string(tier.name) + ": a winner 125 input is missing under " + kRoot + " (run folder, read only)";
                return false;
            }
        }

        // The tree: "left,right,group" per node, node 0 the root; a leaf has left < 0 and a group.
        std::vector<std::string> lines;
        if (!ReadLines(treePath, lines) || lines.size() < 2) {
            error = std::string(tier.name) + ": cannot read " + treePath;
            return false;
        }
        const std::size_t nodes = lines.size() - 1;
        t.left.resize(nodes);
        t.right.resize(nodes);
        t.group.resize(nodes);
        for (std::size_t k = 0; k < nodes; ++k) {
            long long l = 0, r = 0, g = 0;
            if (std::sscanf(lines[k + 1].c_str(), "%lld,%lld,%lld", &l, &r, &g) != 3) {
                error = std::string(tier.name) + ": bad tree line " + std::to_string(k + 2);
                return false;
            }
            t.left[k] = static_cast<std::int32_t>(l);
            t.right[k] = static_cast<std::int32_t>(r);
            t.group[k] = static_cast<std::int32_t>(g);
            const bool leaf = l < 0;
            if (!leaf && (l >= static_cast<long long>(nodes) || r >= static_cast<long long>(nodes))) {
                error = std::string(tier.name) + ": tree node " + std::to_string(k) + " has a child out of range";
                return false;
            }
            if (leaf && (g < 0 || g >= static_cast<long long>(groupCount))) {
                error = std::string(tier.name) + ": tree leaf " + std::to_string(k) + " names a group out of range";
                return false;
            }
        }

        if (!ReadBytesFile(removablePath, t.removable) || t.removable.size() != groupCount) {
            error = std::string(tier.name) + ": removable.bin must hold one byte per group (" + std::to_string(groupCount) + ")";
            return false;
        }
        if (!ReadBytesFile(constantPath, t.constantMask) || t.constantMask.size() != groupCount) {
            error = std::string(tier.name) + ": constant_mask.bin must hold one byte per group (" + std::to_string(groupCount) + ")";
            return false;
        }
        t.constCounts.assign(groupCount, 0);
        t.constOffsets.assign(groupCount, nullptr);
        t.constRanges = live125::FillRanges(t.constantMask.data(), t.groups.data(), groupCount, t.constCounts.data(),
                                            t.constOffsets.data(), t.constCells, t.constTriangles);

        if (!t.net.Load(weightPath, live125::kFeatureDim, nodes, error)) {
            error = std::string(tier.name) + ": " + error;
            return false;
        }
        if (t.net.OutputType() != tier.weightType) {
            error = std::string(tier.name) + ": the weight file's output type is not the winner's engine pick";
            return false;
        }

        std::vector<std::string> path;
        if (!ReadLines(pathCsv, path) || path.size() != kFramesPerTier + 1) {
            error = std::string(tier.name) + ": camera_paths.csv must hold " + std::to_string(kFramesPerTier) + " frames";
            return false;
        }
        t.cams.resize(3 * kFramesPerTier);
        for (std::size_t i = 0; i < kFramesPerTier; ++i) {
            long long frame = 0, pathId = 0;
            double x = 0.0, y = 0.0, z = 0.0;
            // The file's frame column restarts at 0 for each of its 8 paths; rows are read in file order, as the winner does.
            if (std::sscanf(path[i + 1].c_str(), "%lld,%lld,%lf,%lf,%lf", &frame, &pathId, &x, &y, &z) != 5) {
                error = std::string(tier.name) + ": bad camera path line " + std::to_string(i + 2);
                return false;
            }
            t.cams[3 * i] = static_cast<float>(x);
            t.cams[3 * i + 1] = static_cast<float>(y);
            t.cams[3 * i + 2] = static_cast<float>(z);
        }
        return true;
    }

    // The tier's mesh on the GPU: one vertex buffer and one element buffer in the winner's group order (indices as the scene's
    // grouped layout), and a vertex array. Positions only: the mesh is drawn with raylib's identity transform and this shader.
    bool UploadTier(const scene::SceneMesh& mesh, TierCase& t, std::string& error) {
        if (mesh.grouped.positions.empty() || mesh.grouped.indices.empty()) {
            error = std::string(t.tier->name) + ": the mesh has no triangles";
            return false;
        }
        t.vao = rlLoadVertexArray();
        rlEnableVertexArray(t.vao);
        t.vbo = rlLoadVertexBuffer(mesh.grouped.positions.data(), static_cast<int>(mesh.grouped.positions.size() * sizeof(float)),
                                   false);
        rlSetVertexAttribute(0, 3, RL_FLOAT, false, 12, 0);
        rlEnableVertexAttribute(0);
        t.ebo = rlLoadVertexBufferElement(mesh.grouped.indices.data(),
                                          static_cast<int>(mesh.grouped.indices.size() * sizeof(std::uint32_t)), false);
        rlDisableVertexArray();
        render::gl::api.BindBuffer(render::gl::kElementBuffer, 0);
        if (t.vao == 0 || t.vbo == 0 || t.ebo == 0) {
            error = std::string(t.tier->name) + ": GPU buffer creation failed";
            return false;
        }
        return true;
    }

    std::vector<TierCase> tiers_;
    Tier sessionTier_{};          // the session's tier (interactive mode); its strings live in the two members below
    std::string sessionName_, sessionWeights_;
    scene::SceneMesh sessionMesh_;
    std::unique_ptr<live125::BallCache> cache_;
    std::vector<std::uint8_t> keptGroup_, mask_, tested_;
    std::size_t active_ = 0;
    mutable std::size_t requested_ = 0; ///< the tier of the last CameraAt (it is const, so mutable)
    mutable std::size_t frameIndex_ = 0; ///< the tier's frame of the last CameraAt (for the decisions log)
    int lastSlot_ = -1;

    const int* drawCounts_ = nullptr;
    const void* const* drawOffsets_ = nullptr;
    int drawRanges_ = 0;

    // DEBUG VIEW (key G): off by default; the buffers are used only while it is on.
    bool debugOn_ = false;
    bool lastHit_ = false; ///< this frame's cache answer
    int flash_ = 0;        ///< debug frames left of the miss flash
    unsigned int debugProgram_ = 0;
    int debugVp_ = -1, debugColour_ = -1;
    std::vector<int> ghostCounts_;
    std::vector<const void*> ghostOffsets_;
    std::vector<std::pair<std::uint32_t, std::uint32_t>> drawnRanges_;
    std::vector<DebugLine168> lines_;

    MultiDrawElementsFn multiDraw_ = nullptr;
    Matrix viewProj_{};
    Vector3 eye_{};
    unsigned int program_ = 0;
    int vpLoc_ = -1;
    int eyeLoc_ = -1;

    render::gl::GpuTimer liveTimer_, baseTimer_, constTimer_;
    double constUs_ = -1.0;
    FrameStats stats_{};
    FrameStats baseStats_{};
    std::string limit_;
    std::size_t extraBytes_ = 0;
    bool loaded_ = false;
    bool loadedPaths_ = false;
    std::ofstream log_;
};

} // namespace

std::unique_ptr<SceneFeature> MakeLiveCache125() { return std::make_unique<LiveCache125Feature>(); }

} // namespace nosp::features
