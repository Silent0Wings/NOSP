// Winner 175 as a runnable scene feature (plan_app_runnable_winners.md, step 6): arm comb_a, one shaded frame.
//
// One frame, in two passes that share the GL context (idea 175's comb_a, as the winner's frame):
//   1. the sun's shadow pass: 169's caster table (sun169::SunShadowPass, seed 1337's sun) draws each object's row of
//      casters into the 4096 sun map (depth only);
//   2. the camera pass: 171's visibility cache (VisibilityCache171, drawn with this file's shaded program through
//      SubmitWith) draws the parts its cache keeps for each object, shaded with the sun map: diffuse 0.15 + 0.85 * lambert * lit, one
//      sampler2DShadow lookup, constant bias 0.0010 (untuned, the same for every arm).
// A ground plane under the scene receives the shadows (as 169's ground; it casts nothing) in both frames.
//
// The baseline, timed in the same frame (OwnBaselineStats): the plain shaded frame. Its camera pass draws every object
// in the camera frustum with all its groups (per-object frustum culling, as the plain pipeline), and its shadow pass
// draws all casters of every object into a second 4096 sun map. Its camera pass goes to an off-screen target, so the
// picture shown is the feature's own.
//
// Numbers: Stats() covers the whole frame: decide = both decides, gpuUs = both passes (the sun pass and the camera
// pass, each timed by its own GPU timer query, summed). groupsDrawn and trianglesDrawn are the camera pass's plus the
// casters' (both passes draw groups).
#include "nosp/features/SceneFeature.hpp"

#include "nosp/features/Combined175.hpp"
#include "nosp/features/PlainPipeline.hpp"
#include "nosp/features/StoredTable168Io.hpp" // NearestToCentre168, ScreenOfWorld168, DrawDebugLabel168 (shared debug helpers)
#include "nosp/features/SunShadow169.hpp"
#include "nosp/features/VisibilityCache171.hpp"
#include "nosp/render/FrustumExtractor.hpp"
#include "nosp/render/gl/GlApi.hpp"
#include "raymath.h"
#include "rlgl.h"

#include <algorithm>
#include <array>
#include <chrono>
#include <cstring>
#include <string>
#include <vector>

namespace nosp::features {

namespace {

constexpr int kInstanceFloats = 20; ///< the sun pass's instance record: model (16) and tint (4), as 169's buffer

// The shadow lookup and shading of the winner's shade program (misc.glsl SHADE_FRAG), shared by the baseline's camera
// pass. The cache's camera pass draws with the same shading (kCacheVertex / kCacheFragment below).
constexpr const char* kShadeFragment = R"(#version 430
in vec3 vWorld;
in vec4 vSun;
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
    fragColor = vec4(vec3(0.15 + 0.85 * lambert * lit), 1.0);
}
)";

// The baseline's camera pass: every kept object, its matrix from the instance record (baseInstance = object id).
constexpr const char* kBaseVertex = R"(#version 430
layout(location = 0) in vec3 aPos;
layout(location = 1) in vec4 aM0;
layout(location = 2) in vec4 aM1;
layout(location = 3) in vec4 aM2;
layout(location = 4) in vec4 aM3;
uniform mat4 uVp;
uniform mat4 uSunVp;
out vec3 vWorld;
out vec4 vSun;
void main() {
    vec4 w = mat4(aM0, aM1, aM2, aM3) * vec4(aPos, 1.0);
    vWorld = w.xyz;
    vSun = uSunVp * w;
    gl_Position = uVp * w;
}
)";

// The baseline's shadow pass: every object's whole mesh, depth only.
constexpr const char* kBaseDepthVertex = R"(#version 430
layout(location = 0) in vec3 aPos;
layout(location = 1) in vec4 aM0;
layout(location = 2) in vec4 aM1;
layout(location = 3) in vec4 aM2;
layout(location = 4) in vec4 aM3;
uniform mat4 uSunVp;
void main() {
    gl_Position = uSunVp * (mat4(aM0, aM1, aM2, aM3) * vec4(aPos, 1.0));
}
)";

constexpr const char* kDepthFragment = R"(#version 430
void main() {
}
)";

// The camera pass's draw of the cache's kept lists (the winner's shade program, misc.glsl SHADE_VERT / SHADE_FRAG): the
// model as a uniform, one lookup into the sun map (sampler2DShadow, constant bias), diffuse 0.15 + 0.85 * lambert * lit.
constexpr const char* kCacheVertex = R"GLSL(#version 430
layout(location = 0) in vec3 aPos;
uniform mat4 uVp;
uniform mat4 uModel;
uniform mat4 uSunVp;
out vec3 vWorld;
out vec4 vSun;
void main() {
    vec4 w = uModel * vec4(aPos, 1.0);
    vWorld = w.xyz;
    vSun = uSunVp * w;
    gl_Position = uVp * w;
}
)GLSL";

constexpr const char* kCacheFragment = R"GLSL(#version 430
in vec3 vWorld;
in vec4 vSun;
uniform sampler2DShadow uSunMap;
uniform vec3 uSunDir;   // unit, towards the sun
uniform float uBias;    // constant depth bias, depth-buffer units
out vec4 fragColor;
void main() {
    vec3 n = normalize(cross(dFdx(vWorld), dFdy(vWorld)));
    float lit = 1.0;
    vec3 p = vSun.xyz / vSun.w * 0.5 + 0.5;
    // Outside the sun map nothing shadows the point.
    if (all(greaterThanEqual(p.xy, vec2(0.0))) && all(lessThanEqual(p.xy, vec2(1.0))))
        lit = texture(uSunMap, vec3(p.xy, p.z - uBias));
    float lambert = abs(dot(n, uSunDir));
    fragColor = vec4(vec3(0.15 + 0.85 * lambert * lit), 1.0);
}
)GLSL";

// The ground: a horizontal quad under the scene. Same light and the same shadow lookup; its normal is up.
constexpr const char* kGroundVertex = R"(#version 430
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

constexpr const char* kGroundFragment = R"(#version 430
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
    fragColor = vec4(vec3(0.62) * (0.15 + 0.85 * lambert * lit), 1.0);
}
)";

double MicrosSince(std::chrono::steady_clock::time_point t0) {
    return std::chrono::duration<double, std::micro>(std::chrono::steady_clock::now() - t0).count();
}

/// A depth-only map of kShadowRes square: a framebuffer and its depth texture, compare mode set for the lookup.
bool CreateSunMap(unsigned& fbo, unsigned& tex) {
    fbo = rlLoadFramebuffer();
    tex = rlLoadTextureDepth(sun169::kShadowRes, sun169::kShadowRes, false);
    if (fbo == 0 || tex == 0) return false;
    rlFramebufferAttach(fbo, tex, RL_ATTACHMENT_DEPTH, RL_ATTACHMENT_TEXTURE2D, 0);
    if (!rlFramebufferComplete(fbo)) return false;
    rlActiveTextureSlot(1);
    rlEnableTexture(tex);
    render::gl::api.TexParameteri(render::gl::kTexture2D, render::gl::kCompareMode, render::gl::kCompareRefToTexture);
    render::gl::api.TexParameteri(render::gl::kTexture2D, render::gl::kCompareFunc, render::gl::kLequal);
    rlDisableTexture();
    rlActiveTextureSlot(0);
    return true;
}

/// The off-screen colour and depth target of the baseline's camera pass, at the window's size.
bool CreateColourTarget(unsigned& fbo, unsigned& colour, unsigned& depth, int width, int height) {
    fbo = rlLoadFramebuffer();
    colour = rlLoadTexture(nullptr, width, height, RL_PIXELFORMAT_UNCOMPRESSED_R8G8B8A8, 1);
    depth = rlLoadTextureDepth(width, height, false);
    if (fbo == 0 || colour == 0 || depth == 0) return false;
    rlFramebufferAttach(fbo, colour, RL_ATTACHMENT_COLOR_CHANNEL0, RL_ATTACHMENT_TEXTURE2D, 0);
    rlFramebufferAttach(fbo, depth, RL_ATTACHMENT_DEPTH, RL_ATTACHMENT_TEXTURE2D, 0);
    return rlFramebufferComplete(fbo);
}

class CombinedFeature final : public SceneFeature {
public:
    const char* Id() const noexcept override { return "175"; }
    const char* Title() const noexcept override { return "175 caches + sun table, one shaded frame"; }
    const char* Summary() const noexcept override {
        return "One frame: the sun's shadow pass draws only each object's casters from its sun table, and the camera pass "
               "draws only the parts its visibility cache keeps, shaded with that shadow map.";
    }
    const char* Limit() const noexcept override { return "fixed sun; the shadow bias is untuned (the same for every arm)"; }
    const char* OwnBaselineName() const noexcept override { return "plain shaded frame (frustum + all casters)"; }
    const FrameStats* OwnBaselineStats() const noexcept override { return &baseStats_; }

    bool Load(const scene::WinnerScene& scene, std::string& error, const ProgressFn& progress) override {
        Unload();
        if (!render::gl::api.loaded) {
            error = "the OpenGL 4.3 helpers are not loaded (gl::Load)";
            return false;
        }
        if (!sun_.Load(scene, error, progress)) return false;
        if (!cache_.Load(scene, error, progress)) {
            Unload();
            return false;
        }
        if (progress) progress("baseline: shaders and maps", 0.97f);
        baseDepthProgram_ = rlLoadShaderProgram(kBaseDepthVertex, kDepthFragment);
        baseProgram_ = rlLoadShaderProgram(kBaseVertex, kShadeFragment);
        groundProgram_ = rlLoadShaderProgram(kGroundVertex, kGroundFragment);
        cacheProgram_ = rlLoadShaderProgram(kCacheVertex, kCacheFragment);
        for (const unsigned program : { baseDepthProgram_, baseProgram_, groundProgram_, cacheProgram_ }) {
            if (program == 0 || program == rlGetShaderIdDefault()) {
                error = "a shader of feature 175 failed to build (see the log above)";
                Unload();
                return false;
            }
        }
        cacheVp_ = rlGetLocationUniform(cacheProgram_, "uVp");
        cacheModel_ = rlGetLocationUniform(cacheProgram_, "uModel");
        cacheSunVp_ = rlGetLocationUniform(cacheProgram_, "uSunVp");
        cacheSunDir_ = rlGetLocationUniform(cacheProgram_, "uSunDir");
        cacheBias_ = rlGetLocationUniform(cacheProgram_, "uBias");
        cacheSunMap_ = rlGetLocationUniform(cacheProgram_, "uSunMap");
        baseDepthSunVp_ = rlGetLocationUniform(baseDepthProgram_, "uSunVp");
        baseVp_ = rlGetLocationUniform(baseProgram_, "uVp");
        baseSunVp_ = rlGetLocationUniform(baseProgram_, "uSunVp");
        baseSunDir_ = rlGetLocationUniform(baseProgram_, "uSunDir");
        baseBias_ = rlGetLocationUniform(baseProgram_, "uBias");
        baseSunMap_ = rlGetLocationUniform(baseProgram_, "uSunMap");
        groundVp_ = rlGetLocationUniform(groundProgram_, "uVp");
        groundSunVp_ = rlGetLocationUniform(groundProgram_, "uSunVp");
        groundSunDir_ = rlGetLocationUniform(groundProgram_, "uSunDir");
        groundBias_ = rlGetLocationUniform(groundProgram_, "uBias");
        groundSunMap_ = rlGetLocationUniform(groundProgram_, "uSunMap");
        // The sun maps are sampled from texture unit 1 (unit 0 stays free for raylib).
        const int unit = 1;
        for (const auto& [program, loc] : { std::pair{ baseProgram_, baseSunMap_ }, std::pair{ groundProgram_, groundSunMap_ },
                                            std::pair{ cacheProgram_, cacheSunMap_ } }) {
            rlEnableShader(program);
            rlSetUniform(loc, &unit, RL_SHADER_UNIFORM_INT, 1);
        }
        rlDisableShader();

        // The baseline's own sun map (every caster), and its off-screen camera target at the window's size.
        if (!CreateSunMap(baseSunFbo_, baseSunTex_)) {
            error = "the baseline's sun map could not be created";
            Unload();
            return false;
        }
        const int width = rlGetFramebufferWidth(), height = rlGetFramebufferHeight();
        if (!CreateColourTarget(baseColFbo_, baseColTex_, baseDepthTex_, width, height)) {
            error = "the baseline's camera target could not be created";
            Unload();
            return false;
        }
        width_ = width;
        height_ = height;

        // The ground quad: at the lowest floor of the scene, a margin wider than the scene's box.
        const Vector3 lo = sun_.SceneLo(), hi = sun_.SceneHi();
        const float margin = 0.05f * std::max({ hi.x - lo.x, hi.y - lo.y, hi.z - lo.z });
        const float x0 = lo.x - margin, x1 = hi.x + margin, z0 = lo.z - margin, z1 = hi.z + margin, y = lo.y;
        const float ground[18] = { x0, y, z0, x1, y, z0, x1, y, z1, x0, y, z0, x1, y, z1, x0, y, z1 };
        groundVao_ = rlLoadVertexArray();
        rlEnableVertexArray(groundVao_);
        groundVbo_ = rlLoadVertexBuffer(ground, sizeof(ground), false);
        rlSetVertexAttribute(0, 3, RL_FLOAT, false, 12, 0);
        rlEnableVertexAttribute(0);
        rlDisableVertexArray();

        // The baseline's commands. Shadow: every object, all its groups (one whole-mesh command each, baseInstance = id).
        const auto& objects = sun_.Objects();
        std::vector<sun169::DrawCommand> shadowCommands;
        shadowCommands.reserve(objects.size());
        for (std::uint32_t k = 0; k < objects.size(); ++k) {
            const sun169::MeshRange& r = sun_.Meshes()[objects[k].mesh];
            shadowCommands.push_back(sun169::DrawCommand{ r.indexCount, 1, r.firstIndex, r.baseVertex, k });
            baseCasterGroups_ += scene.meshes[objects[k].mesh].groupCount;
            baseCasterTriangles_ += r.indexCount / 3;
        }
        baseShadowCommands_ = rlLoadShaderBuffer(static_cast<unsigned int>(shadowCommands.size() * sizeof(sun169::DrawCommand)),
                                                 shadowCommands.data(), RL_STATIC_DRAW);
        baseCameraCommands_ = rlLoadShaderBuffer(static_cast<unsigned int>(objects.size() * sizeof(sun169::DrawCommand)),
                                                 nullptr, RL_DYNAMIC_DRAW);
        for (const scene::SceneMesh& m : scene.meshes) {
            geometryBytes_ += (m.grouped.positions.size() + m.grouped.indices.size()) * sizeof(float);
        }
        commands_.reserve(objects.size());
        baseKept_.reserve(objects.size());

        if (groundVao_ == 0 || groundVbo_ == 0 || baseShadowCommands_ == 0 || baseCameraCommands_ == 0) {
            error = "GPU buffer creation failed";
            Unload();
            return false;
        }
        stats_ = FrameStats{};
        stats_.objectsTotal = objects.size();
        baseStats_ = FrameStats{};
        baseStats_.objectsTotal = objects.size();
        loaded_ = true;
        return true;
    }

    void Unload() override {
        casterDebug_.Unload();
        inset_.Unload();
        cache_.Unload();
        sun_.Unload();
        for (const unsigned program : { baseDepthProgram_, baseProgram_, groundProgram_, cacheProgram_ }) {
            if (program != 0) rlUnloadShaderProgram(program);
        }
        if (baseShadowCommands_ != 0) rlUnloadShaderBuffer(baseShadowCommands_);
        if (baseCameraCommands_ != 0) rlUnloadShaderBuffer(baseCameraCommands_);
        if (groundVbo_ != 0) rlUnloadVertexBuffer(groundVbo_);
        if (groundVao_ != 0) rlUnloadVertexArray(groundVao_);
        if (baseSunFbo_ != 0) rlUnloadFramebuffer(baseSunFbo_);
        if (baseSunTex_ != 0) rlUnloadTexture(baseSunTex_);
        if (baseColFbo_ != 0) rlUnloadFramebuffer(baseColFbo_);
        if (baseColTex_ != 0) rlUnloadTexture(baseColTex_);
        if (baseDepthTex_ != 0) rlUnloadTexture(baseDepthTex_);
        baseDepthProgram_ = baseProgram_ = groundProgram_ = cacheProgram_ = 0;
        baseShadowCommands_ = baseCameraCommands_ = groundVbo_ = groundVao_ = 0;
        baseSunFbo_ = baseSunTex_ = baseColFbo_ = baseColTex_ = baseDepthTex_ = 0;
        commands_.clear();
        baseKept_.clear();
        baseCasterGroups_ = 0;
        baseCasterTriangles_ = 0;
        geometryBytes_ = 0;
        loaded_ = false;
    }

    /// The direction the feature takes is from the sun to the scene (SceneFeature.hpp); the sun pass gets the negation.
    void SetSun(Vector3 direction) override { sun_.SetTowardsSun(Vector3{ -direction.x, -direction.y, -direction.z }); }

    void Decide(const Camera3D& camera, float aspect) override {
        if (!loaded_) return;
        sun_.Decide();
        sunDecideUs_ = sun_.CasterStats().decideUs;

        const auto t0 = std::chrono::steady_clock::now();
        cache_.Decide(camera, aspect);
        cacheDecideUs_ = MicrosSince(t0);

        // The baseline's camera: per-object frustum culling, every group of a kept object.
        const auto t1 = std::chrono::steady_clock::now();
        viewProj_ = PlainPipeline::ViewProjection(camera, aspect);
        PlainPipeline::KeepObjects(sun_.Objects(), render::FrustumFromViewProjection(viewProj_), baseKept_);
        commands_.clear();
        std::size_t keptGroups = 0;
        std::uint64_t keptTriangles = 0;
        for (const std::uint32_t id : baseKept_) {
            const scene::SceneObject& o = sun_.Objects()[id];
            const sun169::MeshRange& r = sun_.Meshes()[o.mesh];
            commands_.push_back(sun169::DrawCommand{ r.indexCount, 1, r.firstIndex, r.baseVertex, id });
            keptGroups += sun_.Scene()->meshes[o.mesh].groupCount;
            keptTriangles += r.indexCount / 3;
        }
        const double baseDecideUs = MicrosSince(t1);

        const std::size_t objects = sun_.Objects().size();
        stats_.objectsTotal = objects;
        stats_.objectsKept = cache_.Kept().size();
        stats_.decideUs = sunDecideUs_ + cacheDecideUs_;
        baseStats_.objectsTotal = objects;
        baseStats_.objectsKept = baseKept_.size();
        baseStats_.groupsDrawn = keptGroups + baseCasterGroups_;
        baseStats_.trianglesDrawn = keptTriangles + baseCasterTriangles_;
        baseStats_.decideUs = baseDecideUs;
    }

    void Submit() override {
        if (!loaded_) return;
        using namespace render::gl;
        const sun169::debug::CallerState caller = sun169::debug::SaveCaller();
        rlDrawRenderBatchActive(); // raylib's own batch first, so the order of draws stays as written

        // The combined frame. 1: the sun pass (169's casters into the sun map; timed inside the sun pass).
        sun_.RenderShadowMap();

        // 2: the camera pass (ground, then the cache's kept parts), timed by its own query.
        const Matrix sunVp = sun169::ToMatrix(sun_.SunVp());
        const float bias = sun169::kShadowBias;
        const float sunDir[3] = { sun_.TowardsSun().x, sun_.TowardsSun().y, sun_.TowardsSun().z };
        cameraTimer_.Begin();
        rlEnableDepthTest();
        rlEnableBackfaceCulling();
        DrawGround(sun_.DepthTexture(), viewProj_, sunVp);
        rlActiveTextureSlot(1);
        rlEnableTexture(sun_.DepthTexture());
        cache_.SubmitWith(VisibilityCache171::DrawProgram{ cacheProgram_, cacheVp_, cacheModel_ }, [&] {
            rlSetUniformMatrix(cacheSunVp_, sunVp);
            rlSetUniform(cacheSunDir_, sunDir, RL_SHADER_UNIFORM_VEC3, 1);
            rlSetUniform(cacheBias_, &bias, RL_SHADER_UNIFORM_FLOAT, 1);
        });
        rlActiveTextureSlot(1);
        rlDisableTexture();
        rlActiveTextureSlot(0);
        cameraTimer_.End();
        // The panel's counts: a few frames back (the GPU has finished them, so the read does not stall the frame).
        const VisibilityFrameCounts counts = cache_.ReadBackLagged();
        camGroups_ = counts.groupsDrawn;
        camTriangles_ = counts.trianglesDrawn;
        stats_.groupsDrawn = static_cast<std::size_t>(counts.groupsDrawn) + sun_.CasterStats().casterGroups;
        stats_.trianglesDrawn = counts.trianglesDrawn + sun_.CasterStats().casterTriangles;
        stats_.gpuUs = Sum(sun_.CasterStats().gpuUs, cameraTimer_.LastMicroseconds());

        // The baseline frame: all casters into its own sun map, then the plain camera pass into the off-screen target.
        baseShadowTimer_.Begin();
        RenderBaselineShadow(sunVp);
        baseShadowTimer_.End();
        baseCameraTimer_.Begin();
        RenderBaselineCamera(sunVp, bias);
        baseCameraTimer_.End();
        baseStats_.gpuUs = Sum(baseShadowTimer_.LastMicroseconds(), baseCameraTimer_.LastMicroseconds());

        // Back to what the caller bound (the window, or the GUI's render texture), with the debug view drawn there first.
        if (debugOn_) DrawDebug(caller); // after the timed spans: the debug view is never timed
        sun169::debug::RestoreCaller(caller);
        rlActiveTextureSlot(0);
    }

    const FrameStats& Stats() const noexcept override { return stats_; }
    void SetDebugView(bool on) override { debugOn_ = on; }
    const char* DebugLegend() const noexcept override {
        return "yellow-orange shows the sun table's kept casters, magenta ghosts the groups it skips, and green or orange "
               "objects were answered from the cache or worked out fresh; the inset is the sun's shadow map.";
    }

    CombinedParts175 Parts() const noexcept {
        CombinedParts175 p;
        p.sunGroups = sun_.CasterStats().casterGroups;
        p.sunTriangles = sun_.CasterStats().casterTriangles;
        p.camKept = cache_.Kept().size();
        p.camGroups = camGroups_;
        p.camTriangles = camTriangles_;
        return p;
    }

    std::size_t ExtraMemoryBytes() const noexcept override {
        if (!loaded_) return 0;
        const std::size_t objects = sun_.Objects().size();
        const sun169::SunRowSet& rows = sun_.Rows();
        std::size_t bytes = cache_.ExtraBytes();
        // The sun pass: its rows on the CPU and the command buffer on the GPU, its instance records, its sun map.
        bytes += rows.meshes.capacity() * sizeof(sun169::MeshRange) + rows.commands.size() * sizeof(sun169::DrawCommand);
        bytes += (rows.groupBegin.size() + rows.groupFirst.size() + rows.groupCount.size() + rows.rowBase.size() +
                  rows.rowCount.size() + rows.rowGroups.size()) * sizeof(std::uint32_t) + rows.rowTris.size() * sizeof(std::uint64_t);
        bytes += objects * kInstanceFloats * sizeof(float);
        bytes += static_cast<std::size_t>(sun169::kShadowRes) * sun169::kShadowRes * 4; // the combined sun map (depth)
        // The shared geometry of the sun pass and the cache's per-mesh draws (one copy each).
        bytes += 2 * geometryBytes_;
        // The baseline: its sun map, its command lists, its off-screen colour and depth.
        bytes += static_cast<std::size_t>(sun169::kShadowRes) * sun169::kShadowRes * 4;
        bytes += 2 * objects * sizeof(sun169::DrawCommand);
        bytes += static_cast<std::size_t>(width_) * height_ * (4 + 4);
        return bytes;
    }

private:
    static double Sum(double a, double b) noexcept { return a < 0.0 || b < 0.0 ? -1.0 : a + b; }

    /// The cache's colour of object \p k: green when answered from the cache, orange when the network ran this frame.
    std::array<float, 4> CacheColour(std::uint32_t k, bool wire) const {
        const bool miss = cache_.DecisionOf(k).miss;
        const std::array<float, 3> base = miss ? std::array<float, 3>{ 1.00f, 0.55f, 0.10f } : std::array<float, 3>{ 0.20f, 0.90f, 0.35f };
        return { base[0], base[1], base[2], wire ? 0.95f : (miss ? 0.42f : 0.30f) };
    }

    /// DEBUG VIEW: the sun table's casters of the camera's kept objects (warm and ghosts), the cache's tint of those objects,
    /// the sun's arrow from the scene's centre, the label of the object nearest the centre, and the sun's map as an inset.
    void DrawDebug(const sun169::debug::CallerState& caller) {
        if (!cache_.Loaded()) return;
        if (!casterDebug_.Loaded() && !casterDebug_.Load(sun_)) return;
        const std::vector<std::uint32_t>& kept = cache_.Kept();
        // The cache's tint first (per object, its wire edges are dense), the sun's casters on top (per group).
        (void)cache_.DrawDebugLists([this](std::uint32_t k, bool wire) { return CacheColour(k, wire); });
        casterDebug_.Draw(sun_, kept, viewProj_);

        const Vector3 lo = sun_.SceneLo(), hi = sun_.SceneHi();
        const Vector3 centre{ 0.5f * (lo.x + hi.x), 0.5f * (lo.y + hi.y), 0.5f * (lo.z + hi.z) };
        const float extent = std::max({ hi.x - lo.x, hi.y - lo.y, hi.z - lo.z });
        sun169::debug::DrawDirectionArrow(centre, sun_.TowardsSun(), 0.6f * extent, viewProj_, "sun");

        const std::string label = "sun's shadow map: " + std::to_string(sun_.CasterStats().casterGroups) +
                                  " casters kept of " + std::to_string(sun_.BaselineStats().casterGroups);
        inset_.Draw(sun_.DepthTexture(), caller, label, 0.0f, 1.0f);

        // The label last, so the inset does not cover it.
        worldRigs_.clear();
        for (const std::uint32_t id : kept) {
            const Matrix& m = sun_.Objects()[id].model;
            worldRigs_.push_back(Vector3{ m.m12, m.m13, m.m14 });
        }
        std::size_t pick = 0;
        Vector2 at{};
        if (NearestToCentre168(viewProj_, worldRigs_, pick) && ScreenOfWorld168(viewProj_, worldRigs_[pick], at)) {
            const std::uint32_t id = kept[pick];
            const scene::SceneObject& o = sun_.Objects()[id];
            const std::size_t row = static_cast<std::size_t>(o.mesh) * sun169::kOctaCells + sun_.CellOfObject()[id];
            const std::string text = "this object: casts " + std::to_string(sun_.Rows().rowGroups[row]) + " of " +
                                     std::to_string(sun_.Scene()->meshes[o.mesh].groupCount) + " groups; camera: " +
                                     (cache_.DecisionOf(id).miss ? std::string("cache miss, network ran") : std::string("cache hit"));
            DrawDebugLabel168(at, text);
        }
    }

    sun169::debug::CasterDebug casterDebug_;
    sun169::debug::Inset inset_;
    bool debugOn_ = false; ///< G: the debug view (SetDebugView)
    std::vector<Vector3> worldRigs_;

    /// The ground in the camera pass, with the given sun map.
    void DrawGround(unsigned sunTex, const Matrix& vp, const Matrix& sunVp) {
        const float sunDir[3] = { sun_.TowardsSun().x, sun_.TowardsSun().y, sun_.TowardsSun().z };
        const float bias = sun169::kShadowBias;
        rlActiveTextureSlot(1);
        rlEnableTexture(sunTex);
        rlEnableShader(groundProgram_);
        rlSetUniformMatrix(groundVp_, vp);
        rlSetUniformMatrix(groundSunVp_, sunVp);
        rlSetUniform(groundSunDir_, sunDir, RL_SHADER_UNIFORM_VEC3, 1);
        rlSetUniform(groundBias_, &bias, RL_SHADER_UNIFORM_FLOAT, 1);
        rlDisableBackfaceCulling(); // the quad's winding is not chosen for the camera
        rlEnableVertexArray(groundVao_);
        rlDrawVertexArray(0, 6);
        rlDisableVertexArray();
        rlDisableShader();
        rlEnableBackfaceCulling();
        rlActiveTextureSlot(1);
        rlDisableTexture();
        rlActiveTextureSlot(0);
    }

    /// The baseline's shadow pass: every caster of every object into its own sun map.
    void RenderBaselineShadow(const Matrix& sunVp) {
        using namespace render::gl;
        rlEnableFramebuffer(baseSunFbo_);
        rlViewport(0, 0, sun169::kShadowRes, sun169::kShadowRes);
        rlEnableDepthTest();
        rlEnableDepthMask();
        rlEnableBackfaceCulling();
        rlClearScreenBuffers();
        rlEnableShader(baseDepthProgram_);
        rlSetUniformMatrix(baseDepthSunVp_, sunVp);
        rlEnableVertexArray(sun_.Vao());
        api.BindBuffer(kIndirectBuffer, baseShadowCommands_);
        api.MultiDrawElementsIndirect(kTriangles, kUnsignedInt, nullptr, static_cast<GLsizei>(sun_.Objects().size()),
                                      static_cast<GLsizei>(sizeof(sun169::DrawCommand)));
        api.BindBuffer(kIndirectBuffer, 0);
        rlDisableVertexArray();
        rlDisableShader();
        rlEnableFramebuffer(0);
        rlViewport(0, 0, rlGetFramebufferWidth(), rlGetFramebufferHeight());
    }

    /// The baseline's camera pass: the kept objects, every group, shaded with the baseline's sun map, off-screen.
    void RenderBaselineCamera(const Matrix& sunVp, float bias) {
        using namespace render::gl;
        rlEnableFramebuffer(baseColFbo_);
        rlViewport(0, 0, width_, height_);
        rlEnableDepthTest();
        rlEnableBackfaceCulling();
        rlClearScreenBuffers();
        DrawGround(baseSunTex_, viewProj_, sunVp);
        if (!commands_.empty()) {
            rlUpdateShaderBuffer(baseCameraCommands_, commands_.data(),
                                 static_cast<unsigned int>(commands_.size() * sizeof(sun169::DrawCommand)), 0);
            const float sunDir[3] = { sun_.TowardsSun().x, sun_.TowardsSun().y, sun_.TowardsSun().z };
            rlActiveTextureSlot(1);
            rlEnableTexture(baseSunTex_);
            rlEnableShader(baseProgram_);
            rlSetUniformMatrix(baseVp_, viewProj_);
            rlSetUniformMatrix(baseSunVp_, sunVp);
            rlSetUniform(baseSunDir_, sunDir, RL_SHADER_UNIFORM_VEC3, 1);
            rlSetUniform(baseBias_, &bias, RL_SHADER_UNIFORM_FLOAT, 1);
            rlEnableVertexArray(sun_.Vao());
            api.BindBuffer(kIndirectBuffer, baseCameraCommands_);
            api.MultiDrawElementsIndirect(kTriangles, kUnsignedInt, nullptr, static_cast<GLsizei>(commands_.size()),
                                          static_cast<GLsizei>(sizeof(sun169::DrawCommand)));
            api.BindBuffer(kIndirectBuffer, 0);
            rlDisableVertexArray();
            rlDisableShader();
            rlActiveTextureSlot(1);
            rlDisableTexture();
            rlActiveTextureSlot(0);
        }
        rlEnableFramebuffer(0);
        rlViewport(0, 0, rlGetFramebufferWidth(), rlGetFramebufferHeight());
    }

    sun169::SunShadowPass sun_;     // the combined sun pass (169's casters), the scene's objects and the sun
    VisibilityCache171 cache_;      // the combined camera pass (171's cache, drawn shaded)
    render::gl::GpuTimer cameraTimer_, baseShadowTimer_, baseCameraTimer_;
    FrameStats stats_{};
    FrameStats baseStats_{};
    Matrix viewProj_{};
    std::vector<std::uint32_t> baseKept_;
    std::vector<sun169::DrawCommand> commands_;
    double sunDecideUs_ = 0.0, cacheDecideUs_ = 0.0;
    std::size_t baseCasterGroups_ = 0;
    std::uint64_t baseCasterTriangles_ = 0;
    std::size_t geometryBytes_ = 0;
    std::uint64_t camGroups_ = 0, camTriangles_ = 0; ///< the camera pass's parts of the last Submit (read back)
    int width_ = 0, height_ = 0;

    unsigned baseDepthProgram_ = 0, baseProgram_ = 0, groundProgram_ = 0, cacheProgram_ = 0;
    int cacheVp_ = -1, cacheModel_ = -1, cacheSunVp_ = -1, cacheSunDir_ = -1, cacheBias_ = -1, cacheSunMap_ = -1;
    unsigned baseShadowCommands_ = 0, baseCameraCommands_ = 0, groundVao_ = 0, groundVbo_ = 0;
    unsigned baseSunFbo_ = 0, baseSunTex_ = 0, baseColFbo_ = 0, baseColTex_ = 0, baseDepthTex_ = 0;
    int baseDepthSunVp_ = -1, baseVp_ = -1, baseSunVp_ = -1, baseSunDir_ = -1, baseBias_ = -1, baseSunMap_ = -1;
    int groundVp_ = -1, groundSunVp_ = -1, groundSunDir_ = -1, groundBias_ = -1, groundSunMap_ = -1;
    bool loaded_ = false;
};

} // namespace

std::unique_ptr<SceneFeature> MakeCombined175() { return std::make_unique<CombinedFeature>(); }

bool CombinedPartsOf(const SceneFeature& feature, CombinedParts175& out) {
    const auto* combined = dynamic_cast<const CombinedFeature*>(&feature);
    if (combined == nullptr) return false;
    out = combined->Parts();
    return true;
}

} // namespace nosp::features
