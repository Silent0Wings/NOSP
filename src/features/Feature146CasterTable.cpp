// Winner 146 as a runnable feature, with winner 162's tuned baseline (batch 2, owner 2026-11-21). An OWN SCENE: the nine tier
// meshes of idea 95 (T100k, T250k, T500k; three each), one at a time. Each mesh has its path: the 128 held-out light poses of
// idea 109 (64 directions on two distance shells). The light moves along the path; the camera looks at the mesh from a fixed
// direction; the ground takes the shadows.
//
// Per frame, for the light pose:
//   Decide (CPU): 146's table arm (the chosen method): the cell's groups tested against the light frustum; plus 162's tuned
//                 flat test (OwnBaselineStats, live) and 146's scalar flat test (live decide time, see ScalarBaselineStats).
//   Submit (GPU): the chosen ranges drawn depth-only into the light's shadow map (one glMultiDrawArrays), the tuned ranges
//                 into a second map (the baseline's GPU time; the same groups as the scalar test's, checked by the same
//                 answers check); then the mesh and the ground are shaded with the chosen map.
// The path frame is a pair (mesh, pose): frame f is mesh f / 128, pose f % 128. CameraAt(f) gives the camera of that mesh; the
// Decide call advances the light with the same counter, so the GUI keeps the light and the camera in step.
//
// Recorded (owner_decisions.md item 136, item 146): 146 PASS: 48.7 to 54.7 % faster than the scalar flat test (a weak
// baseline); 162 PASS: 32.7, 38.7 and 46.3 % faster than the tuned AVX2 flat test, by tier.
#include "nosp/features/SceneFeature.hpp"

#include "nosp/features/CasterTable146.hpp"
#include "nosp/features/DataRoot.hpp"
#include "nosp/features/PlainPipeline.hpp"
#include "nosp/features/StoredTable168Io.hpp" // kGhostFragment168, ScreenOfWorld168, DrawDebugLabel168 (shared debug helpers)
#include "nosp/features/SunShadow169.hpp"     // the shared debug view: SaveCaller, DrawTinted, DrawDirectionArrow, Inset
#include "nosp/render/MeshAsset.hpp"
#include "nosp/render/gl/GlApi.hpp"
#include "nosp/spatial/DatasetProvenance.hpp"
#include "raymath.h"
#include "rlgl.h"

#include <algorithm>
#include <chrono>
#include <cmath>
#include <cstdint>
#include <cstdio>
#include <cstdlib>
#include <cstring>
#include <fstream>
#include <iterator>
#include <string>
#include <utility>
#include <vector>

namespace nosp::features {

namespace {

using caster146::BoxSoA;
using caster146::CasterMesh;
using caster146::Kernel;
using caster146::Scene;
using caster146::Table;
using caster146::TunedScratch;

constexpr std::size_t kMeshCount = 9;
constexpr std::size_t kPoses = 128; // 64 held-out directions on the two shells
constexpr int kShadowRes = 1024;    // the winners' map_size
constexpr float kFovyDeg = 30.0f;   // the light's field of view (idea 109's)
constexpr float kBias = 0.002f;     // constant depth bias, untuned
constexpr float kCameraDistance = 3.4f; // in mesh radii
constexpr unsigned kTriangles = 0x0004;

struct MeshSpec {
    const char* name;
};
constexpr MeshSpec kMeshes[kMeshCount] = { { "T100k_1" }, { "T100k_2" }, { "T100k_3" }, { "T250k_1" }, { "T250k_2" },
                                           { "T250k_3" }, { "T500k_1" }, { "T500k_2" }, { "T500k_3" } };

// The inputs, all read from where the winners read them (read only). Relative to the repository root.
constexpr const char* kObjDir = "playground/_output/95_occlusion_mesh_size_tiers/full/04_merge";
constexpr const char* kGroupDir = "playground/_output/109_shadow_caster_culling/full/03_tree";
constexpr const char* kLightDir = "playground/_output/109_shadow_caster_culling/full/04_poses";
constexpr const char* kTableDir = "playground/_output/146_shadow_caster_table_frustum/full/07_table";
constexpr const char* kKeepDir = "winning_ideas/_output/146_shadow_caster_table_frustum/full/08_draw";

// The same files inside a session folder (tools/sessions/ideas/x146.py): one mesh, its groups, light poses and table.
constexpr const char* kSessionGroups = "02_groups/groups_group_of.bin";
constexpr const char* kSessionLights = "03_poses/heldout_lights.csv";
constexpr const char* kSessionTable = "05_table/table_seed4242.bin";

// The camera pass: the mesh (lit by the chosen map) and the ground (a quad under the mesh, the same lookup).
constexpr const char* kMeshVs = R"(#version 430
layout(location = 0) in vec3 aPos;
uniform mat4 uVp;
uniform mat4 uLightVp;
out vec3 vWorld;
out vec4 vLight;
void main() {
    vWorld = aPos;
    vLight = uLightVp * vec4(aPos, 1.0);
    gl_Position = uVp * vec4(aPos, 1.0);
}
)";

constexpr const char* kMeshFs = R"(#version 430
in vec3 vWorld;
in vec4 vLight;
uniform sampler2D uMap; // the light's depth map, compared here (no shadow sampler: its compare mode is not relied on)
uniform vec3 uLightDir; // unit, from the scene towards the light
uniform float uBias;
out vec4 fragColor;
void main() {
    vec3 n = normalize(cross(dFdx(vWorld), dFdy(vWorld)));
    float lit = 1.0;
    vec3 p = vLight.xyz / vLight.w * 0.5 + 0.5;
    if (all(greaterThanEqual(p.xy, vec2(0.0))) && all(lessThanEqual(p.xy, vec2(1.0))))
        lit = (p.z - uBias <= texture(uMap, p.xy).r) ? 1.0 : 0.0;
    float lambert = abs(dot(n, uLightDir));
    fragColor = vec4(vec3(0.72, 0.70, 0.66) * (0.25 + 0.75 * lambert * lit), 1.0);
}
)";

constexpr const char* kGroundVs = R"(#version 430
layout(location = 0) in vec3 aUnit; // x and z in 0..1
uniform mat4 uVp;
uniform mat4 uLightVp;
uniform vec3 uLo;
uniform vec3 uHi;
out vec3 vWorld;
out vec4 vLight;
void main() {
    vec3 w = vec3(mix(uLo.x, uHi.x, aUnit.x), uLo.y, mix(uLo.z, uHi.z, aUnit.z));
    vWorld = w;
    vLight = uLightVp * vec4(w, 1.0);
    gl_Position = uVp * vec4(w, 1.0);
}
)";

constexpr const char* kGroundFs = R"(#version 430
in vec3 vWorld;
in vec4 vLight;
uniform sampler2D uMap;
uniform vec3 uLightDir;
uniform float uBias;
out vec4 fragColor;
void main() {
    float lit = 1.0;
    vec3 p = vLight.xyz / vLight.w * 0.5 + 0.5;
    if (all(greaterThanEqual(p.xy, vec2(0.0))) && all(lessThanEqual(p.xy, vec2(1.0))))
        lit = (p.z - uBias <= texture(uMap, p.xy).r) ? 1.0 : 0.0;
    float lambert = abs(uLightDir.y);
    fragColor = vec4(vec3(0.62, 0.62, 0.66) * (0.25 + 0.75 * lambert * lit), 1.0);
}
)";

// Debug (NOSP_146_SHOW_DEPTH set): the chosen map itself, as grey (the depth value read with a plain sampler).
constexpr const char* kMeshFsDepth = R"(#version 430
in vec3 vWorld;
in vec4 vLight;
uniform sampler2D uMap;
out vec4 fragColor;
void main() {
    vec3 p = vLight.xyz / vLight.w * 0.5 + 0.5;
    float d = texture(uMap, p.xy).r;
    // grey 0.5 = the same depth; white = this point is behind what the light sees (shadowed)
    fragColor = vec4(vec3(clamp((p.z - d) * 200.0 + 0.5, 0.0, 1.0)), 1.0);
}
)";

// DEBUG VIEW: the mesh's positions with the view-projection only (the ghost shader's colour comes from its uniform).
constexpr const char* kDebugVs = R"(#version 430
layout(location = 0) in vec3 aPos;
uniform mat4 uVp;
void main() {
    gl_Position = uVp * vec4(aPos, 1.0);
}
)";

// The depth-only pass: one matrix, no colour.
constexpr const char* kDepthVs = R"(#version 430
layout(location = 0) in vec3 aPos;
uniform mat4 uVp;
void main() {
    gl_Position = uVp * vec4(aPos, 1.0);
}
)";

constexpr const char* kDepthFs = R"(#version 430
void main() {
}
)";

// glMultiDrawArrays, from the driver (rlgl does not expose it).
using MultiDrawArraysFn = void (*)(unsigned int, const int*, const int*, int);
MultiDrawArraysFn gMultiDrawArrays = nullptr;

// Groups of a range list (groups whose first vertex lies in a range); groupFirst is ascending.
int GroupsInRanges(const CasterMesh& m, const int* first, const int* count, int n) {
    int groups = 0;
    const int* begin = m.groupFirst.data();
    const int* end = begin + m.groups;
    for (int r = 0; r < n; ++r) {
        const int* lo = std::lower_bound(begin, end, first[r]);
        const int* hi = std::lower_bound(begin, end, first[r] + count[r]);
        groups += static_cast<int>(hi - lo);
    }
    return groups;
}

long long TrianglesInRanges(const int* count, int n) {
    long long vertices = 0;
    for (int r = 0; r < n; ++r) vertices += count[r];
    return vertices / 3;
}

bool ReadBytes(const std::string& path, std::vector<std::uint8_t>& out) {
    std::ifstream in(path, std::ios::binary);
    if (!in) return false;
    out.assign(std::istreambuf_iterator<char>(in), std::istreambuf_iterator<char>());
    return true;
}

bool CompileProgram(unsigned& program, const char* vs, const char* fs, const char* what, std::string& error) {
    program = rlLoadShaderProgram(vs, fs);
    if (program == 0 || program == rlGetShaderIdDefault()) {
        error = std::string("the ") + what + " shader failed to build (see the log above)";
        return false;
    }
    return true;
}

bool CreateDepthMap(unsigned& fbo, unsigned& tex) {
    fbo = rlLoadFramebuffer();
    tex = rlLoadTextureDepth(kShadowRes, kShadowRes, false);
    if (fbo == 0 || tex == 0) return false;
    rlFramebufferAttach(fbo, tex, RL_ATTACHMENT_DEPTH, RL_ATTACHMENT_TEXTURE2D, 0);
    if (!rlFramebufferComplete(fbo)) return false;
    // A comparison sampler: the lookup returns the lit fraction (sampler2DShadow).
    rlEnableTexture(tex);
    render::gl::api.TexParameteri(render::gl::kTexture2D, render::gl::kCompareMode, render::gl::kCompareRefToTexture);
    render::gl::api.TexParameteri(render::gl::kTexture2D, render::gl::kCompareFunc, render::gl::kLequal);
    rlDisableTexture();
    return true;
}

// The light's view and projection, as the winners' shadow pass (the frustum's basis, aspect 1).
Matrix LightViewProjection(const float* eye, const float* rig, float nearD, float farD) {
    caster146::Frustum f;
    if (!caster146::MakeFrustum(eye, rig, kFovyDeg, nearD, farD, f)) return MatrixIdentity();
    const Vector3 e{ f.eye[0], f.eye[1], f.eye[2] };
    const Vector3 t{ f.target[0], f.target[1], f.target[2] };
    const Vector3 up{ f.worldUp[0], f.worldUp[1], f.worldUp[2] };
    return MatrixMultiply(MatrixLookAt(e, t, up), MatrixPerspective(kFovyDeg * DEG2RAD, 1.0, nearD, farD));
}

class CasterTableFeature final : public SceneFeature {
public:
    const char* Id() const noexcept override { return "146"; }
    const char* Title() const noexcept override { return "146 + 162 shadow-caster table, one light"; }
    const char* Summary() const noexcept override {
        return "Shadows from one moving light: a table over light poses lists the groups that can cast, and only those "
               "are tested against the light frustum and drawn in one multi-draw.";
    }
    const char* Limit() const noexcept override {
        return "Recorded: 48.7 to 54.7 % faster than a scalar flat frustum test (a weak baseline), and 32.7, 38.7 and 46.3 % "
               "faster than the tuned AVX2 flat test (the baseline shown live).";
    }

    bool OwnScene() const noexcept override { return true; }
    std::size_t OwnPathLength() const noexcept override { return meshes_.size() * kPoses; }

    bool CameraAt(std::size_t frame, Camera3D& out) const noexcept override {
        if (meshes_.empty() || frame >= meshes_.size() * kPoses) return false;
        const MeshRun& run = meshes_[frame / kPoses];
        const Vector3 target{ run.rig[0], run.rig[1], run.rig[2] };
        const Vector3 dir = Vector3Normalize(Vector3{ 0.45f, 0.80f, 0.55f }); // from above, so the ground shadow shows
        out = Camera3D{};
        out.position = Vector3Add(target, Vector3Scale(dir, kCameraDistance * run.radius));
        out.target = target;
        out.up = Vector3{ 0.0f, 1.0f, 0.0f };
        out.fovy = PlainPipeline::kFovyDeg;
        out.projection = CAMERA_PERSPECTIVE;
        return true;
    }

    bool Load(const scene::WinnerScene& /*scene*/, std::string& error, const ProgressFn& progress) override {
        Unload();
        if (!render::gl::api.loaded) {
            error = "the OpenGL 4.3 helpers are not loaded (the window must be open first)";
            return false;
        }
        if (!LoadMultiDraw(error)) return false;

        std::vector<std::uint8_t> raw;
        // With a session active the scene is the session's one mesh; otherwise the winners' nine merged meshes.
        const bool session = dataroot::ActiveFor("146");
        const std::size_t meshCount = session ? 1 : kMeshCount;
        meshes_.assign(meshCount, MeshRun{});
        for (std::size_t m = 0; m < meshCount; ++m) {
            const std::string name = session ? dataroot::ActiveSession().meshName : std::string(kMeshes[m].name);
            if (progress) progress("146: mesh " + std::to_string(m + 1) + " of " + std::to_string(meshCount) + " (" + name + ")",
                                   0.9f * static_cast<float>(m) / static_cast<float>(meshCount));
            MeshRun& run = meshes_[m];
            run.name = name;

            std::string objPath = render::ResolveAssetPath(std::string(kObjDir) + "/" + name + ".obj");
            if (session) {
                // A session's mesh is checked against the hash its session.json recorded.
                objPath = dataroot::ActiveSession().meshPath;
                std::string sha, shaErr;
                const std::string want = dataroot::ExpectedMeshSha256("146", "");
                if (!spatial::ComputeFileSha256Hex(objPath, sha, &shaErr) || (!want.empty() && sha != want))
                    return Fail(error, "your session's mesh does not match its session.json hash: " + objPath);
            }
            const std::string groupPath = render::ResolveAssetPath(
                dataroot::ResolveIdeaPath("146", kSessionGroups, std::string(kGroupDir) + "/" + name + "/groups_group_of.bin"));
            const std::string tablePath = render::ResolveAssetPath(
                dataroot::ResolveIdeaPath("146", kSessionTable, std::string(kTableDir) + "/" + name + "/table_seed4242.bin"));
            const std::string lightPath = render::ResolveAssetPath(
                dataroot::ResolveIdeaPath("146", kSessionLights, std::string(kLightDir) + "/" + name + "/heldout_lights.csv"));
            if (!ReadBytes(tablePath, raw)) return Fail(error, "missing input " + tablePath);
            if (!caster146::ParseTable(raw, run.table, error)) return Fail(error, tablePath + ": " + error);

            nosp::render::MeshLoadResult loaded = nosp::render::LoadObjMesh(objPath);
            if (!loaded.ok || loaded.mesh.Empty()) return Fail(error, "no usable triangles in " + objPath);
            std::vector<float> corners;
            corners.reserve(loaded.mesh.triangles.size() * 9);
            for (const auto& t : loaded.mesh.triangles) {
                const float v[9] = { t.v0.x, t.v0.y, t.v0.z, t.v1.x, t.v1.y, t.v1.z, t.v2.x, t.v2.y, t.v2.z };
                corners.insert(corners.end(), v, v + 9);
            }
            if (!ReadBytes(groupPath, raw) || raw.size() % 4 != 0) return Fail(error, "missing input " + groupPath);
            std::vector<std::int32_t> groupOf(raw.size() / 4);
            std::memcpy(groupOf.data(), raw.data(), raw.size());
            if (!caster146::BuildCasterMesh(corners, groupOf, run.mesh, error)) return Fail(error, groupPath + ": " + error);
            if (static_cast<std::uint32_t>(run.mesh.groups) != run.table.groups) {
                return Fail(error, tablePath + " is for " + std::to_string(run.table.groups) + " groups, the mesh has " +
                                       std::to_string(run.mesh.groups));
            }
            if (!ReadEyes(lightPath, run.eyes, error)) return false;
            if (run.eyes.size() != 3 * kPoses) return Fail(error, lightPath + " must hold 128 held-out poses");

            // The bounds of the mesh (the ground and the camera), its rig and radius (from the table).
            for (int k = 0; k < 3; ++k) {
                run.lo[k] = 1e30f;
                run.hi[k] = -1e30f;
            }
            for (std::size_t i = 0; i < corners.size(); i += 3) {
                for (int k = 0; k < 3; ++k) {
                    run.lo[k] = std::min(run.lo[k], corners[i + static_cast<std::size_t>(k)]);
                    run.hi[k] = std::max(run.hi[k], corners[i + static_cast<std::size_t>(k)]);
                }
            }
            for (int k = 0; k < 3; ++k) run.rig[k] = run.table.rig[k];
            run.radius = run.table.radius;
            run.nearD = 0.05f * run.radius;
            run.farD = 20.0f * run.radius;
            run.soa = caster146::MakeBoxSoA(run.mesh.boxes.data(), run.mesh.groups);

            // The GPU copy: the triangles in group order, one vertex buffer; the vertex list stays on the CPU only as the
            // group boxes and ranges.
            run.vao = rlLoadVertexArray();
            rlEnableVertexArray(run.vao);
            run.vbo = rlLoadVertexBuffer(run.mesh.vertices.data(), static_cast<int>(run.mesh.vertices.size() * sizeof(float)), false);
            rlSetVertexAttribute(0, 3, RL_FLOAT, false, 12, 0);
            rlEnableVertexAttribute(0);
            rlDisableVertexArray();
            run.vertexCount = static_cast<int>(run.mesh.vertices.size() / 3);
            if (run.vao == 0 || run.vbo == 0) return Fail(error, "GPU buffer creation failed for " + name);
            run.mesh.vertices.clear();
            run.mesh.vertices.shrink_to_fit();
        }
        if (progress) progress("146: shaders and shadow maps", 0.95f);

        if (!CompileProgram(depthProgram_, kDepthVs, kDepthFs, "depth", error)) return false;
        const bool showDepth = std::getenv("NOSP_146_SHOW_DEPTH") != nullptr;
        if (!CompileProgram(program_, kMeshVs, showDepth ? kMeshFsDepth : kMeshFs, "camera", error)) return false;
        if (!CompileProgram(groundProgram_, kGroundVs, showDepth ? kMeshFsDepth : kGroundFs, "ground", error)) return false;
        depthVpLoc_ = rlGetLocationUniform(depthProgram_, "uVp");
        vpLoc_ = rlGetLocationUniform(program_, "uVp");
        lightVpLoc_ = rlGetLocationUniform(program_, "uLightVp");
        lightDirLoc_ = rlGetLocationUniform(program_, "uLightDir");
        biasLoc_ = rlGetLocationUniform(program_, "uBias");
        mapLoc_ = rlGetLocationUniform(program_, "uMap");
        groundVpLoc_ = rlGetLocationUniform(groundProgram_, "uVp");
        groundLightVpLoc_ = rlGetLocationUniform(groundProgram_, "uLightVp");
        groundLoLoc_ = rlGetLocationUniform(groundProgram_, "uLo");
        groundHiLoc_ = rlGetLocationUniform(groundProgram_, "uHi");
        groundLightDirLoc_ = rlGetLocationUniform(groundProgram_, "uLightDir");
        groundBiasLoc_ = rlGetLocationUniform(groundProgram_, "uBias");
        groundMapLoc_ = rlGetLocationUniform(groundProgram_, "uMap");
        const int unit = 1; // unit 0 stays free for raylib
        rlEnableShader(program_);
        rlSetUniform(mapLoc_, &unit, RL_SHADER_UNIFORM_INT, 1);
        rlEnableShader(groundProgram_);
        rlSetUniform(groundMapLoc_, &unit, RL_SHADER_UNIFORM_INT, 1);
        rlDisableShader();

        // The ground quad: x and z in 0..1, mapped in the shader to the mesh's bounds.
        const float unitQuad[18] = { 0, 0, 0, 1, 0, 0, 1, 0, 1, 0, 0, 0, 1, 0, 1, 0, 0, 1 };
        groundVao_ = rlLoadVertexArray();
        rlEnableVertexArray(groundVao_);
        groundVbo_ = rlLoadVertexBuffer(unitQuad, sizeof(unitQuad), false);
        rlSetVertexAttribute(0, 3, RL_FLOAT, false, 12, 0);
        rlEnableVertexAttribute(0);
        rlDisableVertexArray();

        if (!CreateDepthMap(chosenFbo_, chosenTex_) || !CreateDepthMap(tunedFbo_, tunedTex_) ||
            !CreateDepthMap(scalarFbo_, scalarTex_)) {
            return Fail(error, "the shadow maps could not be created");
        }

        // The tuned test runs with AVX2 when the processor has it (the winner's kernel); otherwise the reference scalar one.
        kernel_ = caster146::Avx2Usable() ? Kernel::Avx2 : Kernel::Scalar;
        std::size_t maxGroups = 0;
        for (const MeshRun& run : meshes_) maxGroups = std::max(maxGroups, static_cast<std::size_t>(run.mesh.groups));
        chosenFirst_.assign(maxGroups + 1, 0);
        chosenCount_.assign(maxGroups + 1, 0);
        tunedFirst_.assign(maxGroups + 1, 0);
        tunedCount_.assign(maxGroups + 1, 0);
        scalarFirst_.assign(maxGroups + 1, 0);
        scalarCount_.assign(maxGroups + 1, 0);
        caster146::ResizeScratch(scratch_, static_cast<int>(maxGroups));

        frame_ = 0;
        stats_ = FrameStats{};
        baselineStats_ = FrameStats{};
        scalarStats_ = FrameStats{};
        loaded_ = true;

        // The same-answers check, on request (NOSP_CHECK_146=1): every mesh's decisions against the winners' recorded rows.
        if (std::getenv("NOSP_CHECK_146") != nullptr && !dataroot::ActiveFor("146")) RunSameAnswers();
        std::printf("[NOSP] 146 extra memory: %.1f MB\n", static_cast<double>(ExtraMemoryBytes()) / (1024.0 * 1024.0));
        return true;
    }

    void Unload() override {
        inset_.Unload();
        if (ghostProgram_ != 0) rlUnloadShaderProgram(ghostProgram_);
        ghostProgram_ = 0;
        for (MeshRun& run : meshes_) {
            if (run.vbo != 0) rlUnloadVertexBuffer(run.vbo);
            if (run.vao != 0) rlUnloadVertexArray(run.vao);
        }
        meshes_.clear();
        if (groundVbo_ != 0) rlUnloadVertexBuffer(groundVbo_);
        if (groundVao_ != 0) rlUnloadVertexArray(groundVao_);
        if (chosenFbo_ != 0) rlUnloadFramebuffer(chosenFbo_);
        if (tunedFbo_ != 0) rlUnloadFramebuffer(tunedFbo_);
        if (chosenTex_ != 0) rlUnloadTexture(chosenTex_);
        if (tunedTex_ != 0) rlUnloadTexture(tunedTex_);
        if (scalarFbo_ != 0) rlUnloadFramebuffer(scalarFbo_);
        if (scalarTex_ != 0) rlUnloadTexture(scalarTex_);
        scalarFbo_ = scalarTex_ = 0;
        if (depthProgram_ != 0) rlUnloadShaderProgram(depthProgram_);
        if (program_ != 0) rlUnloadShaderProgram(program_);
        if (groundProgram_ != 0) rlUnloadShaderProgram(groundProgram_);
        groundVbo_ = groundVao_ = chosenFbo_ = tunedFbo_ = chosenTex_ = tunedTex_ = 0;
        depthProgram_ = program_ = groundProgram_ = 0;
        scratch_ = TunedScratch{};
        chosenFirst_.clear();
        chosenCount_.clear();
        tunedFirst_.clear();
        tunedCount_.clear();
        scalarFirst_.clear();
        scalarCount_.clear();
        loaded_ = false;
    }

    void Decide(const Camera3D& camera, float aspect) override {
        if (!loaded_) return;
        const std::size_t frame = frame_;
        frame_ = (frame_ + 1) % (meshes_.size() * kPoses);
        current_ = frame / kPoses;
        const MeshRun& run = meshes_[current_];
        const float* eye = run.eyes.data() + 3 * (frame % kPoses);
        const Scene scene = SceneOf(run);

        viewProj_ = PlainPipeline::ViewProjection(camera, aspect);
        lightVp_ = LightViewProjection(eye, run.rig, run.nearD, run.farD);
        const Vector3 lightDir = Vector3Normalize(Vector3{ eye[0] - run.rig[0], eye[1] - run.rig[1], eye[2] - run.rig[2] });
        lightDir_ = lightDir;

        using Clock = std::chrono::steady_clock;
        int cell = -1;
        bool hit = false;
        auto t0 = Clock::now();
        chosenRanges_ = caster146::PickTable(scene, run.table, eye, chosenFirst_.data(), chosenCount_.data(), cell, hit);
        cell_ = cell;
        auto t1 = Clock::now();
        tunedRanges_ = caster146::PickFrustumTuned(scene, run.soa, scratch_, kernel_, eye, tunedFirst_.data(), tunedCount_.data());
        auto t2 = Clock::now();
        scalarRanges_ = caster146::PickFrustum(scene, eye, scalarFirst_.data(), scalarCount_.data());
        auto t3 = Clock::now();

        const double chosenUs = std::chrono::duration<double, std::micro>(t1 - t0).count();
        const double tunedUs = std::chrono::duration<double, std::micro>(t2 - t1).count();
        const double scalarUs = std::chrono::duration<double, std::micro>(t3 - t2).count();
        hit_ = hit;

        stats_.objectsTotal = 1;
        stats_.objectsKept = 1;
        stats_.groupsDrawn = static_cast<std::size_t>(GroupsInRanges(run.mesh, chosenFirst_.data(), chosenCount_.data(), chosenRanges_));
        stats_.trianglesDrawn = static_cast<std::uint64_t>(TrianglesInRanges(chosenCount_.data(), chosenRanges_));
        stats_.decideUs = chosenUs;
        baselineStats_.objectsTotal = 1;
        baselineStats_.objectsKept = 1;
        baselineStats_.groupsDrawn = static_cast<std::size_t>(GroupsInRanges(run.mesh, tunedFirst_.data(), tunedCount_.data(), tunedRanges_));
        baselineStats_.trianglesDrawn = static_cast<std::uint64_t>(TrianglesInRanges(tunedCount_.data(), tunedRanges_));
        baselineStats_.decideUs = tunedUs;
        scalarStats_.objectsTotal = 1;
        scalarStats_.objectsKept = 1;
        scalarStats_.groupsDrawn = static_cast<std::size_t>(GroupsInRanges(run.mesh, scalarFirst_.data(), scalarCount_.data(), scalarRanges_));
        scalarStats_.trianglesDrawn = static_cast<std::uint64_t>(TrianglesInRanges(scalarCount_.data(), scalarRanges_));
        scalarStats_.decideUs = scalarUs;
    }

    void Submit() override {
        if (!loaded_) return;
        using namespace render::gl;
        const sun169::debug::CallerState caller = sun169::debug::SaveCaller();
        const MeshRun& run = meshes_[current_];
        rlDrawRenderBatchActive(); // raylib's own batch first, so the order of draws stays as written

        // The chosen map (the table's ranges) and the tuned map (the baseline's ranges): depth only.
        DrawDepth(chosenFbo_, run, chosenFirst_.data(), chosenCount_.data(), chosenRanges_, chosenTimer_);
        DrawDepth(tunedFbo_, run, tunedFirst_.data(), tunedCount_.data(), tunedRanges_, tunedTimer_);
        DrawDepth(scalarFbo_, run, scalarFirst_.data(), scalarCount_.data(), scalarRanges_, scalarTimer_);
        stats_.gpuUs = chosenTimer_.LastMicroseconds();
        baselineStats_.gpuUs = tunedTimer_.LastMicroseconds();
        scalarStats_.gpuUs = scalarTimer_.LastMicroseconds();
        LiveAverages();

        // The camera pass, shaded with the chosen map.
        const float bias = kBias;
        const float lightDir[3] = { lightDir_.x, lightDir_.y, lightDir_.z };
        rlEnableDepthTest();
        rlEnableBackfaceCulling();
        rlActiveTextureSlot(1);
        rlEnableTexture(chosenTex_);

        // The ground: the mesh's footprint plus a margin of 0.8 radii, at the mesh's lowest floor, so the shadow lies on it.
        const float margin = 0.8f * run.radius;
        const float lo[3] = { run.lo[0] - margin, run.lo[1], run.lo[2] - margin };
        const float hi[3] = { run.hi[0] + margin, run.lo[1], run.hi[2] + margin };
        rlEnableShader(groundProgram_);
        rlSetUniformMatrix(groundVpLoc_, viewProj_);
        rlSetUniformMatrix(groundLightVpLoc_, lightVp_);
        rlSetUniform(groundLoLoc_, lo, RL_SHADER_UNIFORM_VEC3, 1);
        rlSetUniform(groundHiLoc_, hi, RL_SHADER_UNIFORM_VEC3, 1);
        rlSetUniform(groundLightDirLoc_, lightDir, RL_SHADER_UNIFORM_VEC3, 1);
        rlSetUniform(groundBiasLoc_, &bias, RL_SHADER_UNIFORM_FLOAT, 1);
        rlDisableBackfaceCulling(); // the quad's winding is not chosen for the camera
        rlEnableVertexArray(groundVao_);
        rlDrawVertexArray(0, 6);
        rlDisableVertexArray();
        rlDisableShader();
        rlEnableBackfaceCulling();

        rlEnableShader(program_);
        rlSetUniformMatrix(vpLoc_, viewProj_);
        rlSetUniformMatrix(lightVpLoc_, lightVp_);
        rlSetUniform(lightDirLoc_, lightDir, RL_SHADER_UNIFORM_VEC3, 1);
        rlSetUniform(biasLoc_, &bias, RL_SHADER_UNIFORM_FLOAT, 1);
        rlEnableVertexArray(run.vao);
        rlDrawVertexArray(0, run.vertexCount);
        rlDisableVertexArray();
        rlDisableShader();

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
        return "yellow-orange shows the groups the light's table keeps (drawn into its shadow map), magenta ghosts are the "
               "groups it skips, and the inset is that shadow map.";
    }
    /// 162's tuned flat test: the same groups as the table's test would keep without the table, decided and drawn live.
    const FrameStats* OwnBaselineStats() const noexcept override { return &baselineStats_; }
    const char* OwnBaselineName() const noexcept override { return "tuned AVX2 flat test (162)"; }
    /// 146's scalar flat test (the baseline its recorded result is measured against): its decide time, live. It draws the same
    /// groups as the tuned test (the same answers), so its GPU time is the tuned pass's.
    const FrameStats& ScalarBaselineStats() const noexcept { return scalarStats_; }

    std::size_t ExtraMemoryBytes() const noexcept override {
        std::size_t bytes = 3u * static_cast<std::size_t>(kShadowRes) * kShadowRes * 4u; // the three depth maps
        for (const MeshRun& run : meshes_) {
            bytes += run.table.edges.size() * 4 + run.table.poses.size() * 4 + run.table.offsets.size() * 4 +
                     run.table.indices.size() * 4;
            bytes += run.mesh.boxes.size() * 4 + run.mesh.groupFirst.size() * 4 + run.mesh.groupCount.size() * 4;
            bytes += (run.soa.cx.size() + run.soa.cy.size() + run.soa.cz.size() + run.soa.hx.size() + run.soa.hy.size() +
                      run.soa.hz.size()) * 4;
            bytes += run.eyes.size() * 4;
        }
        return bytes;
    }

private:
    struct MeshRun {
        std::string name;
        CasterMesh mesh;
        Table table;
        BoxSoA soa;
        std::vector<float> eyes; // 3 per held-out pose
        unsigned vao = 0, vbo = 0;
        int vertexCount = 0;
        float lo[3]{}, hi[3]{};
        float rig[3]{};
        float radius = 1.0f;
        float nearD = 0.1f, farD = 100.0f;
    };

    static Scene SceneOf(const MeshRun& run) {
        Scene s;
        s.groups = run.mesh.groups;
        s.boxes = run.mesh.boxes.data();
        s.groupFirst = run.mesh.groupFirst.data();
        s.groupCount = run.mesh.groupCount.data();
        for (int k = 0; k < 3; ++k) s.rig[k] = run.rig[k];
        s.fovyDeg = kFovyDeg;
        s.nearD = run.nearD;
        s.farD = run.farD;
        return s;
    }

    static bool Fail(std::string& error, const std::string& what) {
        error = what;
        return false;
    }

    static bool ReadEyes(const std::string& path, std::vector<float>& eyes, std::string& error) {
        return caster146::ReadHeldoutEyes(path, eyes, error);
    }

    static bool LoadMultiDraw(std::string& error) {
        if (gMultiDrawArrays != nullptr) return true;
        gMultiDrawArrays = reinterpret_cast<MultiDrawArraysFn>(rlGetProcAddress("glMultiDrawArrays"));
        if (gMultiDrawArrays == nullptr) {
            error = "GL entry point unavailable: glMultiDrawArrays";
            return false;
        }
        return true;
    }

    /// DEBUG VIEW: the chosen ranges warm, the rest of the mesh as magenta ghosts (the same vertex ranges, the complement),
    /// the light's arrow from the rig, the pose's cell as a label at the rig, and the shadow map inset.
    void DrawDebug(const sun169::debug::CallerState& caller) {
        const MeshRun& run = meshes_[current_];
        if (ghostProgram_ == 0) {
            ghostProgram_ = rlLoadShaderProgram(kDebugVs, kGhostFragment168);
            if (ghostProgram_ == 0 || ghostProgram_ == rlGetShaderIdDefault()) {
                ghostProgram_ = 0;
                return;
            }
            ghostVpLoc_ = rlGetLocationUniform(ghostProgram_, "uVp");
            ghostColourLoc_ = rlGetLocationUniform(ghostProgram_, "uColor");
        }
        // The complement of the chosen ranges within the mesh's vertices (sorted by their first vertex).
        std::vector<std::pair<int, int>> chosen;
        chosen.reserve(static_cast<std::size_t>(chosenRanges_));
        for (int r = 0; r < chosenRanges_; ++r) chosen.emplace_back(chosenFirst_[r], chosenCount_[r]);
        std::sort(chosen.begin(), chosen.end());
        skipFirst_.clear();
        skipCount_.clear();
        int cursor = 0;
        for (const auto& [first, count] : chosen) {
            if (first > cursor) {
                skipFirst_.push_back(cursor);
                skipCount_.push_back(first - cursor);
            }
            cursor = std::max(cursor, first + count);
        }
        if (run.vertexCount > cursor) {
            skipFirst_.push_back(cursor);
            skipCount_.push_back(run.vertexCount - cursor);
        }

        const auto issue = [&](const int* first, const int* count, int n) {
            rlSetUniformMatrix(ghostVpLoc_, viewProj_);
            rlEnableVertexArray(run.vao);
            if (n > 0) gMultiDrawArrays(kTriangles, first, count, n);
            rlDisableVertexArray();
        };
        sun169::debug::DrawTinted(ghostProgram_, ghostColourLoc_, sun169::debug::kKeptTint,
                                  [&] { issue(chosenFirst_.data(), chosenCount_.data(), chosenRanges_); });
        sun169::debug::DrawTinted(ghostProgram_, ghostColourLoc_, sun169::debug::kSkippedTint,
                                  [&] { issue(skipFirst_.data(), skipCount_.data(), static_cast<int>(skipFirst_.size())); });

        const Vector3 rig{ run.rig[0], run.rig[1], run.rig[2] };
        sun169::debug::DrawDirectionArrow(rig, lightDir_, 0.6f * run.radius, viewProj_, "light");

        // The pose's cell: the shell and the octahedral cell (iu, iv) of the light's position, or a miss.
        const int n = static_cast<int>(run.table.dirBins);
        std::string where;
        if (cell_ < 0 || n <= 0) {
            where = "light pose: outside the table (the scalar test ran)";
        } else {
            const int perShell = n * n;
            const int shell = cell_ / perShell, octa = cell_ % perShell;
            where = "light pose: shell " + std::to_string(shell + 1) + " of " + std::to_string(run.table.shellBins) +
                    ", octahedral cell (" + std::to_string(octa % n) + ", " + std::to_string(octa / n) + ") of " +
                    std::to_string(n) + " x " + std::to_string(n);
        }
        // The inset first, so the label at the rig is not covered by it. The light's depth sits near 1 (perspective).
        const std::string label = "light's shadow map: " + std::to_string(stats_.groupsDrawn) + " casters kept of " +
                                  std::to_string(run.mesh.groups);
        inset_.Draw(chosenTex_, caller, label, 0.90f, 1.0f);

        Vector2 at{};
        if (ScreenOfWorld168(viewProj_, rig, at)) DrawDebugLabel168(at, where);
    }

    // Depth only: the ranges of the mesh into the map, one multi-draw. Timed with the GPU timer.
    void DrawDepth(unsigned fbo, const MeshRun& run, const int* first, const int* count, int n, render::gl::GpuTimer& timer) {
        timer.Begin();
        const unsigned callerFbo = rlGetActiveFramebuffer(); // the camera pass draws into what the caller bound
        rlEnableFramebuffer(fbo);
        rlViewport(0, 0, kShadowRes, kShadowRes);
        rlEnableDepthTest();
        rlEnableDepthMask();
        rlEnableBackfaceCulling();
        rlClearScreenBuffers();
        rlEnableShader(depthProgram_);
        rlSetUniformMatrix(depthVpLoc_, lightVp_);
        rlEnableVertexArray(run.vao);
        if (n > 0) gMultiDrawArrays(kTriangles, first, count, n);
        rlDisableVertexArray();
        rlDisableShader();
        rlEnableFramebuffer(callerFbo);
        rlViewport(0, 0, rlGetFramebufferWidth(), rlGetFramebufferHeight());
        timer.End();
    }

    // DEBUG VIEW (key G): off by default; its shader and lists are used only while it is on.
    bool debugOn_ = false;
    unsigned ghostProgram_ = 0;
    int ghostVpLoc_ = -1, ghostColourLoc_ = -1;
    int cell_ = -1; ///< the light pose's table cell in the last Decide (-1: a miss)
    std::vector<int> skipFirst_, skipCount_;
    sun169::debug::Inset inset_;

    std::vector<MeshRun> meshes_;
    TunedScratch scratch_;
    Kernel kernel_ = Kernel::Scalar;
    std::vector<int> chosenFirst_, chosenCount_, tunedFirst_, tunedCount_, scalarFirst_, scalarCount_;
    int chosenRanges_ = 0, tunedRanges_ = 0, scalarRanges_ = 0;
    bool hit_ = false;
    std::size_t frame_ = 0;
    std::size_t current_ = 0;
    Matrix viewProj_{};
    Matrix lightVp_{};
    Vector3 lightDir_{};
    FrameStats stats_{};
    FrameStats baselineStats_{};
    FrameStats scalarStats_{};
    unsigned depthProgram_ = 0, program_ = 0, groundProgram_ = 0;
    unsigned groundVao_ = 0, groundVbo_ = 0;
    unsigned chosenFbo_ = 0, chosenTex_ = 0, tunedFbo_ = 0, tunedTex_ = 0, scalarFbo_ = 0, scalarTex_ = 0;
    int depthVpLoc_ = -1, vpLoc_ = -1, lightVpLoc_ = -1, lightDirLoc_ = -1, biasLoc_ = -1, mapLoc_ = -1;
    int groundVpLoc_ = -1, groundLightVpLoc_ = -1, groundLoLoc_ = -1, groundHiLoc_ = -1, groundLightDirLoc_ = -1,
        groundBiasLoc_ = -1, groundMapLoc_ = -1;
    render::gl::GpuTimer chosenTimer_, tunedTimer_, scalarTimer_;
    std::size_t submits_ = 0;
    double avgGpu_[3] = { -1.0, -1.0, -1.0 };
    double avgDec_[3] = { -1.0, -1.0, -1.0 };
    bool loaded_ = false;

    // The live comparison, printed to the console every 120 frames after a 120-frame warm-up: exponential averages with a
    // time constant of 120 frames (the app's panel uses the same), of the GPU time of each pass and the CPU decide time.
    void LiveAverages() {
        ++submits_;
        if (submits_ <= 120) return;
        constexpr double kAlpha = 1.0 / 120.0;
        const double gpu[3] = { stats_.gpuUs, baselineStats_.gpuUs, scalarStats_.gpuUs };
        const double dec[3] = { stats_.decideUs, baselineStats_.decideUs, scalarStats_.decideUs };
        for (int k = 0; k < 3; ++k) {
            if (gpu[k] > 0.0) avgGpu_[k] = avgGpu_[k] < 0.0 ? gpu[k] : avgGpu_[k] + kAlpha * (gpu[k] - avgGpu_[k]);
            avgDec_[k] = avgDec_[k] < 0.0 ? dec[k] : avgDec_[k] + kAlpha * (dec[k] - avgDec_[k]);
        }
        if (submits_ % 120 == 0) {
            std::printf("[NOSP] 146 live frame %zu: GPU chosen %.1f us | tuned 162 %.1f us | scalar 146 %.1f us; "
                        "decide chosen %.2f us | tuned %.2f us | scalar %.2f us\n",
                        submits_, avgGpu_[0], avgGpu_[1], avgGpu_[2], avgDec_[0], avgDec_[1], avgDec_[2]);
        }
    }

    void RunSameAnswers() {
        std::vector<caster146::CheckMesh> checks;
        for (std::size_t m = 0; m < kMeshCount; ++m) {
            const MeshRun& run = meshes_[m];
            caster146::CheckMesh c;
            c.name = run.name;
            c.mesh = &run.mesh;
            c.table = &run.table;
            c.soa = &run.soa;
            c.eyes = &run.eyes;
            // ResolveAssetPath returns files only: resolve the recorded flat rows, then keep their folder.
            const std::string flatFile = render::ResolveAssetPath(std::string(kKeepDir) + "/" + run.name + "/run_keep_frustum.bin");
            const std::size_t slash = flatFile.find_last_of("/\\");
            c.keepDir = slash == std::string::npos ? std::string() : flatFile.substr(0, slash);
            checks.push_back(c);
        }
        const long long bad = caster146::SameAnswersCheck146(checks, kernel_);
        std::printf("[NOSP] 146 same answers: %lld differing entries (0 = the same answers), kernel %s\n", bad,
                    kernel_ == Kernel::Avx2 ? "AVX2" : "scalar");
    }
};

} // namespace

std::unique_ptr<SceneFeature> MakeCasterTable146() { return std::make_unique<CasterTableFeature>(); }

} // namespace nosp::features
