// Winner 169 as a runnable scene feature (plan_app_runnable_winners.md, step 5): the sun shadow table, t_sun arm only,
// for a fixed sun. The sun pass (tables, rows, depth-only sun map) is in SunShadow169.{hpp,cpp}, shared with 175.
//
// The picture: a ground plane at the scene's lowest floor receives the shadows (it is shaded, it casts nothing); the
// objects in the camera frustum are drawn with all their groups (as the plain pipeline). Shading: ambient 0.25 plus
// sun diffuse 0.75 times ONE shadow lookup (sampler2DShadow, constant bias), so a shadowed point is ambient only.
//
// The numbers: the panel's groups and triangles are t_sun's casters (the shadow pass is what the winner times); the
// GPU time is t_sun's sun pass; the CPU decide is its per-object lookup. The winner's baseline, shadow_all (every
// group of every object into a second sun map, not used for shading), is timed each frame too:
// BaselineStats() and SunShadowBaselineStats() give its numbers.
#include "nosp/features/SceneFeature.hpp"

#include "nosp/features/PlainPipeline.hpp"
#include "nosp/features/StoredTable168Io.hpp" // NearestToCentre168, ScreenOfWorld168, DrawDebugLabel168 (the shared debug helpers)
#include "nosp/features/SunShadow169.hpp"
#include "nosp/render/FrustumExtractor.hpp"
#include "raymath.h"
#include "rlgl.h"

#include <algorithm>
#include <chrono>
#include <cstdint>
#include <cstdio>
#include <cstring>

namespace nosp::features {

namespace {

// The camera pass. Per object: model matrix and tint from the instanced buffer (the sun pass's VAO); the sun's
// view-projection per frame.
constexpr const char* kVertexShader = R"(#version 430
layout(location = 0) in vec3 aPos;
layout(location = 1) in vec4 aM0;
layout(location = 2) in vec4 aM1;
layout(location = 3) in vec4 aM2;
layout(location = 4) in vec4 aM3;
layout(location = 5) in vec4 aTint;
uniform mat4 uVp;
uniform mat4 uSunVp;
out vec3 vWorld;
out vec4 vSun;
out vec3 vTint;
void main() {
    vec4 w = mat4(aM0, aM1, aM2, aM3) * vec4(aPos, 1.0);
    vWorld = w.xyz;
    vSun = uSunVp * w;
    vTint = aTint.rgb;
    gl_Position = uVp * w;
}
)";

constexpr const char* kFragmentShader = R"(#version 430
in vec3 vWorld;
in vec4 vSun;
in vec3 vTint;
uniform sampler2DShadow uSunMap;
uniform vec3 uSunDir;   // unit, towards the sun
uniform float uBias;    // constant depth bias, depth-buffer units
out vec4 fragColor;
void main() {
    vec3 n = normalize(cross(dFdx(vWorld), dFdy(vWorld)));
    float lit = 1.0;
    vec3 p = vSun.xyz / vSun.w * 0.5 + 0.5;
    if (all(greaterThanEqual(p.xy, vec2(0.0))) && all(lessThanEqual(p.xy, vec2(1.0))))
        lit = texture(uSunMap, vec3(p.xy, p.z - uBias));
    float lambert = abs(dot(n, uSunDir));
    fragColor = vec4(vTint * (0.25 + 0.75 * lambert * lit), 1.0);
}
)";

// The ground: a horizontal quad under the scene. Same light and the same shadow lookup; its normal is up.
constexpr const char* kGroundVertexShader = R"(#version 430
layout(location = 0) in vec3 aPos;
uniform mat4 uVp;
uniform mat4 uSunVp;
out vec3 vWorld;
out vec4 vSun;
void main() {
    vWorld = aPos;
    vSun = uSunVp * vec4(aPos, 1.0);
    gl_Position = uVp * vec4(aPos, 1.0);
}
)";

constexpr const char* kGroundFragmentShader = R"(#version 430
in vec3 vWorld;
in vec4 vSun;
uniform sampler2DShadow uSunMap;
uniform vec3 uSunDir;
uniform float uBias;
out vec4 fragColor;
void main() {
    float lit = 1.0;
    vec3 p = vSun.xyz / vSun.w * 0.5 + 0.5;
    if (all(greaterThanEqual(p.xy, vec2(0.0))) && all(lessThanEqual(p.xy, vec2(1.0))))
        lit = texture(uSunMap, vec3(p.xy, p.z - uBias));
    float lambert = abs(uSunDir.y);
    fragColor = vec4(vec3(0.62, 0.62, 0.66) * (0.25 + 0.75 * lambert * lit), 1.0);
}
)";

class SunShadowFeature final : public SceneFeature {
public:
    const char* Id() const noexcept override { return "169"; }
    const char* Title() const noexcept override { return "169 sun shadow table"; }
    const char* Summary() const noexcept override {
        return "Shadows from one sun: each object looks up its row for the sun direction and draws only the groups "
               "that cast; the ground and the objects are shaded with that shadow map.";
    }
    const char* Limit() const noexcept override { return "fixed sun only; shadow bias untuned"; }

    bool Load(const scene::WinnerScene& scene, std::string& error, const ProgressFn& progress) override {
        Unload();
        if (!shadow_.Load(scene, error, progress)) return false;
        if (progress) progress("camera pass: shaders", 0.98f);
        program_ = rlLoadShaderProgram(kVertexShader, kFragmentShader);
        groundProgram_ = rlLoadShaderProgram(kGroundVertexShader, kGroundFragmentShader);
        if (program_ == 0 || program_ == rlGetShaderIdDefault() || groundProgram_ == 0 ||
            groundProgram_ == rlGetShaderIdDefault()) {
            error = "the camera pass's shaders failed to build (see the log above)";
            Unload();
            return false;
        }
        vpLoc_ = rlGetLocationUniform(program_, "uVp");
        sunVpLoc_ = rlGetLocationUniform(program_, "uSunVp");
        sunDirLoc_ = rlGetLocationUniform(program_, "uSunDir");
        biasLoc_ = rlGetLocationUniform(program_, "uBias");
        sunMapLoc_ = rlGetLocationUniform(program_, "uSunMap");
        groundVpLoc_ = rlGetLocationUniform(groundProgram_, "uVp");
        groundSunVpLoc_ = rlGetLocationUniform(groundProgram_, "uSunVp");
        groundSunDirLoc_ = rlGetLocationUniform(groundProgram_, "uSunDir");
        groundBiasLoc_ = rlGetLocationUniform(groundProgram_, "uBias");
        groundSunMapLoc_ = rlGetLocationUniform(groundProgram_, "uSunMap");
        // The sun map is sampled from texture unit 1 (unit 0 stays free for raylib).
        const int unit = 1;
        rlEnableShader(program_);
        rlSetUniform(sunMapLoc_, &unit, RL_SHADER_UNIFORM_INT, 1);
        rlEnableShader(groundProgram_);
        rlSetUniform(groundSunMapLoc_, &unit, RL_SHADER_UNIFORM_INT, 1);
        rlDisableShader();

        // The ground quad: at the lowest floor of the scene, a margin wider than the scene's box.
        const Vector3 lo = shadow_.SceneLo(), hi = shadow_.SceneHi();
        const float margin = 0.05f * std::max({ hi.x - lo.x, hi.y - lo.y, hi.z - lo.z });
        const float x0 = lo.x - margin, x1 = hi.x + margin, z0 = lo.z - margin, z1 = hi.z + margin, y = lo.y;
        const float ground[18] = { x0, y, z0, x1, y, z0, x1, y, z1, x0, y, z0, x1, y, z1, x0, y, z1 };
        groundVao_ = rlLoadVertexArray();
        rlEnableVertexArray(groundVao_);
        groundVbo_ = rlLoadVertexBuffer(ground, sizeof(ground), false);
        rlSetVertexAttribute(0, 3, RL_FLOAT, false, 12, 0);
        rlEnableVertexAttribute(0);
        rlDisableVertexArray();

        const std::size_t objects = shadow_.Objects().size();
        commandBuffer_ = rlLoadShaderBuffer(static_cast<unsigned int>(objects * sizeof(sun169::DrawCommand)), nullptr,
                                            RL_DYNAMIC_DRAW);
        if (commandBuffer_ == 0 || groundVao_ == 0 || groundVbo_ == 0) {
            error = "GPU buffer creation failed";
            Unload();
            return false;
        }
        commands_.reserve(objects);
        kept_.reserve(objects);
        stats_ = FrameStats{};
        stats_.objectsTotal = objects;
        baselineStats_ = FrameStats{};
        baselineStats_.objectsTotal = objects;
        loaded_ = true;
        std::printf("[NOSP] 169 extra memory: %.1f MB\n", static_cast<double>(ExtraMemoryBytes()) / (1024.0 * 1024.0));
        return true;
    }

    void Unload() override {
        casterDebug_.Unload();
        inset_.Unload();
        if (commandBuffer_ != 0) rlUnloadShaderBuffer(commandBuffer_);
        if (program_ != 0) rlUnloadShaderProgram(program_);
        if (groundProgram_ != 0) rlUnloadShaderProgram(groundProgram_);
        if (groundVbo_ != 0) rlUnloadVertexBuffer(groundVbo_);
        if (groundVao_ != 0) rlUnloadVertexArray(groundVao_);
        commandBuffer_ = program_ = groundProgram_ = groundVbo_ = groundVao_ = 0;
        commands_.clear();
        kept_.clear();
        shadow_.Unload();
        loaded_ = false;
    }

    /// The direction the feature takes is the one SceneFeature.hpp states: from the sun to the scene. The winner's sun
    /// is the direction towards the sun, so the sun pass gets the negation.
    void SetSun(Vector3 direction) override {
        shadow_.SetTowardsSun(Vector3{ -direction.x, -direction.y, -direction.z });
    }

    void Decide(const Camera3D& camera, float aspect) override {
        shadow_.Decide();
        const sun169::SunShadowPass::Stats& sun = shadow_.CasterStats();
        const sun169::SunShadowPass::Stats& all = shadow_.BaselineStats();
        viewProj_ = PlainPipeline::ViewProjection(camera, aspect);
        PlainPipeline::KeepObjects(shadow_.Objects(), render::FrustumFromViewProjection(viewProj_), kept_);
        commands_.clear();
        for (const std::uint32_t id : kept_) {
            const sun169::MeshRange& r = shadow_.Meshes()[shadow_.Objects()[id].mesh];
            commands_.push_back(sun169::DrawCommand{ r.indexCount, 1, r.firstIndex, r.baseVertex, id });
        }
        stats_.objectsKept = kept_.size();
        stats_.objectsTotal = shadow_.Objects().size();
        stats_.groupsDrawn = sun.casterGroups;
        stats_.trianglesDrawn = sun.casterTriangles;
        stats_.decideUs = sun.decideUs;
        baselineStats_.objectsKept = shadow_.Objects().size();
        baselineStats_.objectsTotal = shadow_.Objects().size();
        baselineStats_.groupsDrawn = all.casterGroups;
        baselineStats_.trianglesDrawn = all.casterTriangles;
        baselineStats_.decideUs = 0.0;
    }

    void Submit() override {
        if (!loaded_) return;
        using namespace render::gl;
        const sun169::debug::CallerState caller = sun169::debug::SaveCaller();
        rlDrawRenderBatchActive(); // raylib's own batch first, so the order of draws stays as written
        shadow_.RenderShadowMap();          // t_sun's sun map (the one the picture uses)
        shadow_.RenderBaselineShadowMap();  // shadow_all's map (the baseline; not used for shading)
        stats_.gpuUs = shadow_.CasterStats().gpuUs;
        baselineStats_.gpuUs = shadow_.BaselineStats().gpuUs;

        const Vector3 towardsSun = shadow_.TowardsSun();
        const float sunDir[3] = { towardsSun.x, towardsSun.y, towardsSun.z };
        const float bias = sun169::kShadowBias;
        const Matrix sunVp = sun169::ToMatrix(shadow_.SunVp());

        rlEnableDepthTest();
        rlEnableBackfaceCulling();
        rlActiveTextureSlot(1);
        rlEnableTexture(shadow_.DepthTexture());

        // The ground first: it casts nothing and is shaded with the same lookup.
        rlEnableShader(groundProgram_);
        rlSetUniformMatrix(groundVpLoc_, viewProj_);
        rlSetUniformMatrix(groundSunVpLoc_, sunVp);
        rlSetUniform(groundSunDirLoc_, sunDir, RL_SHADER_UNIFORM_VEC3, 1);
        rlSetUniform(groundBiasLoc_, &bias, RL_SHADER_UNIFORM_FLOAT, 1);
        rlDisableBackfaceCulling(); // the quad's winding is not chosen for the camera
        rlEnableVertexArray(groundVao_);
        rlDrawVertexArray(0, 6);
        rlDisableVertexArray();
        rlDisableShader();
        rlEnableBackfaceCulling();

        if (!commands_.empty()) {
            rlUpdateShaderBuffer(commandBuffer_, commands_.data(),
                                 static_cast<unsigned int>(commands_.size() * sizeof(sun169::DrawCommand)), 0);
            rlEnableShader(program_);
            rlSetUniformMatrix(vpLoc_, viewProj_);
            rlSetUniformMatrix(sunVpLoc_, sunVp);
            rlSetUniform(sunDirLoc_, sunDir, RL_SHADER_UNIFORM_VEC3, 1);
            rlSetUniform(biasLoc_, &bias, RL_SHADER_UNIFORM_FLOAT, 1);
            rlEnableVertexArray(shadow_.Vao());
            api.BindBuffer(kIndirectBuffer, commandBuffer_);
            api.MultiDrawElementsIndirect(kTriangles, kUnsignedInt, nullptr, static_cast<GLsizei>(commands_.size()),
                                          static_cast<GLsizei>(sizeof(sun169::DrawCommand)));
            api.BindBuffer(kIndirectBuffer, 0);
            rlDisableVertexArray();
            rlDisableShader();
        }

        rlActiveTextureSlot(1);
        rlDisableTexture();
        rlActiveTextureSlot(0);

        if (debugOn_) { // after the timed spans: the debug view is never timed
            DrawDebug(caller);
            sun169::debug::RestoreCaller(caller);
        }
    }

    const FrameStats& Stats() const noexcept override { return stats_; }
    void SetDebugView(bool on) override { debugOn_ = on; }
    const char* DebugLegend() const noexcept override {
        return "yellow-orange shows the groups the sun table keeps (drawn into the shadow map), magenta ghosts are the groups "
               "it skips, and the inset is the shadow map itself.";
    }
    /// The baseline the GUI compares with is shadow_all (every caster into the sun map), shadow pass against shadow pass.
    const FrameStats* OwnBaselineStats() const noexcept override { return &baselineStats_; }
    const char* OwnBaselineName() const noexcept override { return "all casters (shadow pass)"; }
    /// The sun pass's rows, maps and command buffers (SunShadowPass::ExtraBytes) and this feature's own lists.
    std::size_t ExtraMemoryBytes() const noexcept override {
        return shadow_.ExtraBytes() + commands_.capacity() * sizeof(sun169::DrawCommand) + kept_.capacity() * sizeof(std::uint32_t);
    }
    /// shadow_all's numbers (the winner's baseline): every group of every object, and its GPU time.
    const FrameStats& BaselineStats() const noexcept { return baselineStats_; }

private:
    /// DEBUG VIEW: the kept objects' casters (warm) and skipped groups (ghosts), the sun direction from the scene's centre,
    /// the label of the object nearest the centre, and the shadow map inset. Built on the first frame it is on.
    void DrawDebug(const sun169::debug::CallerState& caller) {
        if (!casterDebug_.Loaded() && !casterDebug_.Load(shadow_)) return;
        casterDebug_.Draw(shadow_, kept_, viewProj_);

        const Vector3 lo = shadow_.SceneLo(), hi = shadow_.SceneHi();
        const Vector3 centre{ 0.5f * (lo.x + hi.x), 0.5f * (lo.y + hi.y), 0.5f * (lo.z + hi.z) };
        const float extent = std::max({ hi.x - lo.x, hi.y - lo.y, hi.z - lo.z });
        sun169::debug::DrawDirectionArrow(centre, shadow_.TowardsSun(), 0.6f * extent, viewProj_, "sun");

        // The kept object nearest the screen centre: how many of its groups its row casts.
        const std::string label = "sun's shadow map: " + std::to_string(shadow_.CasterStats().casterGroups) +
                                  " casters kept of " + std::to_string(shadow_.BaselineStats().casterGroups);
        inset_.Draw(shadow_.DepthTexture(), caller, label, 0.0f, 1.0f);

        // The label last, so the inset does not cover it.
        worldRigs_.clear();
        for (const std::uint32_t id : kept_) {
            const Matrix& m = shadow_.Objects()[id].model;
            worldRigs_.push_back(Vector3{ m.m12, m.m13, m.m14 });
        }
        std::size_t pick = 0;
        Vector2 at{};
        if (NearestToCentre168(viewProj_, worldRigs_, pick) && ScreenOfWorld168(viewProj_, worldRigs_[pick], at)) {
            const std::uint32_t id = kept_[pick];
            const scene::SceneObject& o = shadow_.Objects()[id];
            const std::size_t row = static_cast<std::size_t>(o.mesh) * sun169::kOctaCells + shadow_.CellOfObject()[id];
            const std::string text = "this object: " + std::to_string(shadow_.Rows().rowGroups[row]) + " of " +
                                     std::to_string(shadow_.Scene()->meshes[o.mesh].groupCount) +
                                     " groups cast into the sun map";
            DrawDebugLabel168(at, text);
        }
    }

    sun169::SunShadowPass shadow_;
    sun169::debug::CasterDebug casterDebug_;
    sun169::debug::Inset inset_;
    bool debugOn_ = false; ///< G: the debug view (SetDebugView)
    std::vector<Vector3> worldRigs_;
    std::vector<sun169::DrawCommand> commands_;
    std::vector<std::uint32_t> kept_;
    Matrix viewProj_{};
    FrameStats stats_{};
    FrameStats baselineStats_{};
    unsigned program_ = 0, commandBuffer_ = 0;
    unsigned groundProgram_ = 0, groundVao_ = 0, groundVbo_ = 0;
    int vpLoc_ = -1, sunVpLoc_ = -1, sunDirLoc_ = -1, biasLoc_ = -1, sunMapLoc_ = -1;
    int groundVpLoc_ = -1, groundSunVpLoc_ = -1, groundSunDirLoc_ = -1, groundBiasLoc_ = -1, groundSunMapLoc_ = -1;
    bool loaded_ = false;
};

} // namespace

std::unique_ptr<SceneFeature> MakeSunShadowTable169() { return std::make_unique<SunShadowFeature>(); }

const FrameStats* SunShadowBaselineStats(const SceneFeature& feature) {
    const auto* sunFeature = dynamic_cast<const SunShadowFeature*>(&feature);
    return sunFeature != nullptr ? &sunFeature->BaselineStats() : nullptr;
}

} // namespace nosp::features
