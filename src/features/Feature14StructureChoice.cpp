// Winner 14 as a runnable feature (batch 2, owner 2026-11-21): the per-view structure choice, own scene (the bunny).
//   Decide (CPU): the view's 64 x 64 ray grid through every counted structure (StructureChoice14, the winner's kernel);
//     the cheapest is the pick. The counted cost of the pick and of tinybvh alone (the best single structure) is FrameStats.
//   Submit (GPU): the bunny, drawn with the plain shading. The picture does not change with the choice: the choice is a
//     count of work, not a speed, so the timer covers only the bunny's draw.
//   Overlay (in the scene's texture, bottom right): the counted cost of every structure for this view, as a bar list
//     (percent of tinybvh alone), the pick, and the gain. The GUI panel does not show counted costs yet.
// The record (owner_decisions items 133, 138): the counted gain is in-sample and timed checks found no time gain.
#include "nosp/features/SceneFeature.hpp"

#include "nosp/features/PlainPipeline.hpp"
#include "nosp/features/StructureChoice14.hpp"
#include "nosp/render/gl/GlApi.hpp"
#include "raylib.h"
#include "rlgl.h"

#include <algorithm>
#include <chrono>
#include <cstdint>
#include <cstdio>
#include <string>
#include <vector>

namespace nosp::features {

namespace {

constexpr const char* kVertexShader = R"(#version 430
layout(location = 0) in vec3 aPos;
uniform mat4 uVp;
out vec3 vWorld;
void main() {
    vWorld = aPos;
    gl_Position = uVp * vec4(aPos, 1.0);
}
)";

// The plain pipeline's shading (lambert, flat normals from screen derivatives), one tint: the bunny.
constexpr const char* kFragmentShader = R"(#version 430
in vec3 vWorld;
uniform vec3 uEye;
out vec4 fragColor;
void main() {
    vec3 n = normalize(cross(dFdx(vWorld), dFdy(vWorld)));
    if (dot(n, uEye - vWorld) < 0.0) n = -n;
    const vec3 light = normalize(vec3(0.45, 0.8, 0.35));
    float d = max(dot(n, light), 0.0);
    fragColor = vec4(vec3(0.90, 0.62, 0.40) * (0.22 + 0.78 * d), 1.0);
}
)";

// The overlay's colours (the app's panel colours).
const Color kPickColor{ 255, 165, 0, 255 };   // ORANGE
const Color kBaseColor{ 140, 140, 140, 255 }; // gray
const Color kRowColor{ 200, 200, 200, 255 };  // light gray
const Color kBarColor{ 100, 160, 220, 255 };  // blue

constexpr double kBarCapPercent = 300.0; ///< bars stop at three times tinybvh's cost (bruteforce is far above)

class StructureChoiceFeature14 final : public SceneFeature {
public:
    const char* Id() const noexcept override { return "14"; }
    const char* Title() const noexcept override { return "14 per-view structure choice"; }
    const char* Summary() const noexcept override {
        return "Each view traces its ray grid through every structure with one counted kernel and keeps the cheapest; "
               "the picture is the bunny, the choice is a count of work, not a speed.";
    }
    const char* Limit() const noexcept override {
        return "Counted, not timed, and in-sample: the 5.7 % gain over tinybvh alone is chosen and scored on the same grid, "
               "and timed checks found no time gain.";
    }

    bool Load(const scene::WinnerScene& /*scene*/, std::string& error, const ProgressFn& progress) override {
        Unload();
        if (!render::gl::api.loaded) {
            error = "the OpenGL 4.3 helpers are not loaded (gl::Load)";
            return false;
        }
        if (progress) progress("structure choice: reading the bunny and the recorded poses", 0.0f);
        std::vector<spatial::Triangle> tris;
        if (!LoadBunnyTriangles14(tris, error)) return false;
        if (!LoadRecordedPoses14(poses_, error)) return false;

        if (progress) progress("structure choice: building the structures (once)", 0.3f);
        if (!core_.Build(tris, error)) return false;

        if (progress) progress("structure choice: GPU buffers", 0.9f);
        std::vector<float> positions;
        positions.reserve(tris.size() * 9);
        for (const spatial::Triangle& t : tris) {
            for (const Vector3& v : { t.v0, t.v1, t.v2 }) {
                positions.push_back(v.x);
                positions.push_back(v.y);
                positions.push_back(v.z);
            }
        }
        program_ = rlLoadShaderProgram(kVertexShader, kFragmentShader);
        if (program_ == 0 || program_ == rlGetShaderIdDefault()) {
            program_ = 0;
            error = "the bunny shader failed to build (see the log above)";
            Unload();
            return false;
        }
        vpLoc_ = rlGetLocationUniform(program_, "uVp");
        eyeLoc_ = rlGetLocationUniform(program_, "uEye");

        vao_ = rlLoadVertexArray();
        rlEnableVertexArray(vao_);
        positionVbo_ = rlLoadVertexBuffer(positions.data(), static_cast<int>(positions.size() * sizeof(float)), false);
        rlSetVertexAttribute(0, 3, RL_FLOAT, false, 12, 0);
        rlEnableVertexAttribute(0);
        rlDisableVertexArray();
        vertexCount_ = static_cast<int>(tris.size() * 3);
        positionBytes_ = positions.size() * sizeof(float);
        triangleCount_ = tris.size();
        if (vao_ == 0 || positionVbo_ == 0) {
            error = "GPU buffer creation failed";
            Unload();
            return false;
        }
        stats_ = FrameStats{};
        baseline_ = FrameStats{};
        stats_.objectsTotal = baseline_.objectsTotal = 1;
        if (progress) progress("structure choice: ready", 1.0f);
        loaded_ = true;
        std::printf("[NOSP] 14 extra memory: %.1f MB\n", static_cast<double>(ExtraMemoryBytes()) / (1024.0 * 1024.0));
        return true;
    }

    void Unload() override {
        if (positionVbo_ != 0) rlUnloadVertexBuffer(positionVbo_);
        if (vao_ != 0) rlUnloadVertexArray(vao_);
        if (program_ != 0) rlUnloadShaderProgram(program_);
        positionVbo_ = vao_ = program_ = 0;
        core_ = StructureChoice14{};
        poses_.clear();
        positionBytes_ = 0;
        triangleCount_ = 0;
        loaded_ = false;
    }

    bool OwnScene() const noexcept override { return true; }
    std::size_t OwnPathLength() const noexcept override { return poses_.size() / kPathStride14; }
    bool CameraAt(std::size_t frame, Camera3D& out) const noexcept override {
        if (frame >= OwnPathLength()) return false;
        out = poses_[frame * kPathStride14].camera;
        return true;
    }

    const FrameStats* OwnBaselineStats() const noexcept override { return loaded_ ? &baseline_ : nullptr; }
    const char* OwnBaselineName() const noexcept override { return "tinybvh alone"; }

    /// The bytes this feature keeps beyond the scene: the exported structures, the ray grid and scratch (CPU), and the
    /// bunny's vertex buffer (GPU). The plain pipeline keeps none of these.
    std::size_t ExtraMemoryBytes() const noexcept override { return core_.MemoryUsage() + positionBytes_; }

    void Decide(const Camera3D& camera, float aspect) override {
        if (!loaded_) return;
        const auto t0 = std::chrono::steady_clock::now();
        viewProj_ = PlainPipeline::ViewProjection(camera, aspect);
        eye_ = camera.position;
        core_.Evaluate(camera);
        const double decideUs = std::chrono::duration<double, std::micro>(std::chrono::steady_clock::now() - t0).count();

        const spatial::StructureViewResult& r = core_.Result();
        const spatial::EntrantCost& pick = r.costs[r.winner];
        const spatial::EntrantCost& base = r.costs[kBaselineId14];
        const bool counted = pick.status == spatial::ExportStatus::Ok && base.status == spatial::ExportStatus::Ok;
        for (FrameStats* s : { &stats_, &baseline_ }) {
            s->decideUs = decideUs;
            s->objectsKept = 1;
            s->objectsTotal = 1;
            s->groupsDrawn = 1;
            s->trianglesDrawn = triangleCount_;
        }
        stats_.countedCost = counted ? pick.composite : -1.0;
        stats_.countedCostName = "traversal cost (counted, 64 x 64 rays, the chosen structure)";
        baseline_.countedCost = counted ? base.composite : -1.0;
        baseline_.countedCostName = "traversal cost (counted, 64 x 64 rays, tinybvh alone)";
    }

    void Submit() override {
        if (!loaded_) return;
        using namespace render::gl;
        rlDrawRenderBatchActive(); // raylib's own batch first, so the order of draws stays as written
        timer_.Begin();
        // Raylib's own state is restored after the draw: depth test stays on (its default), culling is off again.
        rlEnableDepthTest();
        rlEnableBackfaceCulling();
        rlEnableShader(program_);
        rlSetUniformMatrix(vpLoc_, viewProj_);
        const float eye[3] = { eye_.x, eye_.y, eye_.z };
        rlSetUniform(eyeLoc_, eye, RL_SHADER_UNIFORM_VEC3, 1);
        rlEnableVertexArray(vao_);
        rlDrawVertexArray(0, vertexCount_);
        rlDisableVertexArray();
        rlDisableShader();
        timer_.End();
        stats_.gpuUs = timer_.LastMicroseconds();

        // The overlay goes into this texture after the bunny (2D, raylib's batch; the texture is flipped by the GUI).
        // Its quads are flushed with depth test off, then the state is put back as raylib left it.
        rlDisableDepthTest();
        rlDisableBackfaceCulling();
        DrawOverlay();
        rlDrawRenderBatchActive();
        rlEnableDepthTest();
        rlDisableBackfaceCulling();
    }

    const FrameStats& Stats() const noexcept override { return stats_; }

private:
    /// The per-structure bar list and the pick, in the bottom-right corner of the texture being drawn.
    void DrawOverlay() const {
        const spatial::StructureViewResult& r = core_.Result();
        const spatial::EntrantCost& base = r.costs[kBaselineId14];
        if (base.status != spatial::ExportStatus::Ok || base.composite <= 0.0) return;
        const int texW = rlGetFramebufferWidth(); // the texture being drawn (BeginTextureMode sets it)
        const int texH = rlGetFramebufferHeight();

        std::vector<std::uint16_t> ids;
        for (std::uint16_t id = 0; id < static_cast<std::uint16_t>(spatial::kEntrantCount); ++id) {
            if (r.costs[id].status == spatial::ExportStatus::Ok) ids.push_back(id);
        }
        const int rowH = 22;
        const int boxW = 460;
        const int boxH = 30 + rowH * static_cast<int>(ids.size()) + 56;
        const int x0 = std::max(10, texW - boxW - 20);
        const int y0 = std::max(10, texH - boxH - 60);
        DrawRectangle(x0, y0, std::min(boxW, texW - x0 - 10), boxH, Color{ 0, 0, 0, 170 });

        int y = y0 + 8;
        DrawText("Counted cost per structure, this view (work, not time)", x0 + 10, y, 16, RAYWHITE);
        y += 26;
        const int nameX = x0 + 10, barX = x0 + 150, barW = 170, valueX = x0 + 335;
        for (std::uint16_t id : ids) {
            const spatial::EntrantCost& c = r.costs[id];
            const double percent = 100.0 * c.composite / base.composite;
            const double fill = std::min(percent, kBarCapPercent) / kBarCapPercent;
            const bool isPick = id == r.winner;
            const Color textColor = isPick ? kPickColor : (id == kBaselineId14 ? kBaseColor : kRowColor);
            DrawText(std::string(spatial::EntrantName(id)).c_str(), nameX, y + 2, 15, textColor);
            DrawRectangle(barX, y + 4, barW, 12, Color{ 60, 60, 60, 255 });
            DrawRectangle(barX, y + 4, static_cast<int>(barW * fill), 12, isPick ? kPickColor : kBarColor);
            DrawText(TextFormat("%.0f %%", percent), valueX, y + 2, 15, textColor);
            y += rowH;
        }
        y += 4;
        // Every structure at the same cost: no ray of the grid meets a triangle (the bunny is smaller than the ray spacing
        // from far away), so the pick is the lowest id by the tie rule. Said plainly, not as a gain.
        bool allSame = true;
        for (std::uint16_t id : ids) allSame = allSame && r.costs[id].composite == base.composite;
        if (allSame) {
            DrawText("Tie: every structure costs the same here (no ray meets the bunny).", x0 + 10, y, 16, kPickColor);
        } else {
            const double gain = 100.0 * (1.0 - r.costs[r.winner].composite / base.composite);
            DrawText(TextFormat("Picked: %s, %.2f %% below tinybvh alone", std::string(spatial::EntrantName(r.winner)).c_str(), gain),
                     x0 + 10, y, 16, kPickColor);
        }
        y += 22;
        DrawText("In-sample on the winner's views. Bars are capped at 300 %.", x0 + 10, y, 14, kRowColor);
    }

    StructureChoice14 core_;
    std::vector<camera::OrbitPose> poses_;
    FrameStats stats_{};
    FrameStats baseline_{};
    Matrix viewProj_{};
    Vector3 eye_{};
    render::gl::GpuTimer timer_;

    unsigned int program_ = 0, vao_ = 0, positionVbo_ = 0;
    int vpLoc_ = -1, eyeLoc_ = -1;
    int vertexCount_ = 0;
    std::size_t positionBytes_ = 0;
    std::size_t triangleCount_ = 0;
    bool loaded_ = false;
};

} // namespace

std::unique_ptr<SceneFeature> MakeStructureChoice14() { return std::make_unique<StructureChoiceFeature14>(); }

} // namespace nosp::features
