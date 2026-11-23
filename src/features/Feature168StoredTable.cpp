// Winner 168 as a runnable scene feature: the table arm t145 (plan_app_runnable_winners.md, step 3).
//   Decide (CPU): the frustum test per object (the plain pipeline's), then each kept object's key from its eye in its own
//     frame and its mesh's stored table row (StoredTable168Io.hpp, DecideStored168);
//   Submit (GPU): one glMultiDrawElementsIndirect over the row runs of all kept objects (the plain pipeline's layout:
//     one vertex and one index buffer for the nine meshes, per-object model matrices as instances).
// Shading and the panel are the plain pipeline's, so the two pictures compare group for group.
#include "nosp/features/SceneFeature.hpp"

#include "nosp/features/DataRoot.hpp"
#include "nosp/features/PlainPipeline.hpp"
#include "nosp/features/StoredTable168Io.hpp"
#include "nosp/render/FrustumExtractor.hpp"
#include "raymath.h"
#include "rlgl.h"

#include <algorithm>
#include <chrono>
#include <cstdint>
#include <cstdio>
#include <cstring>
#include <cfloat>
#include <string>

namespace nosp::features {

namespace {

constexpr double kMiB = 1024.0 * 1024.0;

// Instanced per-object data: model matrix (column-major) and tint. 80 bytes.
constexpr int kInstanceFloats = 20;

constexpr const char* kVertexShader = R"(#version 430
layout(location = 0) in vec3 aPos;
layout(location = 1) in vec4 aM0;
layout(location = 2) in vec4 aM1;
layout(location = 3) in vec4 aM2;
layout(location = 4) in vec4 aM3;
layout(location = 5) in vec4 aTint;
uniform mat4 uVp;
out vec3 vWorld;
out vec3 vTint;
void main() {
    vec4 w = mat4(aM0, aM1, aM2, aM3) * vec4(aPos, 1.0);
    vWorld = w.xyz;
    vTint = aTint.rgb;
    gl_Position = uVp * w;
}
)";

constexpr const char* kFragmentShader = R"(#version 430
in vec3 vWorld;
in vec3 vTint;
uniform vec3 uEye;
out vec4 fragColor;
void main() {
    vec3 n = normalize(cross(dFdx(vWorld), dFdy(vWorld)));
    if (dot(n, uEye - vWorld) < 0.0) n = -n;
    const vec3 light = normalize(vec3(0.45, 0.8, 0.35));
    float d = max(dot(n, light), 0.0);
    fragColor = vec4(vTint * (0.22 + 0.78 * d), 1.0);
}
)";

// One tint per mesh (nine meshes; repeats past nine), as the plain pipeline.
constexpr float kTints[9][3] = {
    { 0.90f, 0.62f, 0.40f }, { 0.55f, 0.75f, 0.95f }, { 0.65f, 0.88f, 0.55f },
    { 0.95f, 0.85f, 0.45f }, { 0.80f, 0.55f, 0.85f }, { 0.50f, 0.85f, 0.82f },
    { 0.92f, 0.50f, 0.55f }, { 0.75f, 0.75f, 0.72f }, { 0.60f, 0.62f, 0.95f },
};

class StoredTableFeature168 final : public SceneFeature {
public:
    const char* Id() const noexcept override { return "168"; }
    const char* Title() const noexcept override { return "168 stored tables"; }
    const char* Summary() const noexcept override {
        return "Each object draws only the groups its stored table lists for the direction and distance the camera has from it.";
    }
    const char* Limit() const noexcept override {
        return "Hides about 5 %, 4 % and 2 % of the visible pixels at 10, 40 and 160 objects.";
    }

    bool Load(const scene::WinnerScene& scene, std::string& error, const ProgressFn& progress) override {
        Unload();
        if (!render::gl::api.loaded) {
            error = "the OpenGL 4.3 helpers are not loaded (gl::Load)";
            return false;
        }
        if (scene.meshes.empty() || scene.file.objects.empty()) {
            error = "the scene has no meshes or no objects";
            return false;
        }
        if (progress) progress("stored tables: reading the seed 1337 tables", 0.0f);
        if (!LoadStoredTableSet168(scene, dataroot::ResolveIdeaPath("168", "scene/meshes_168.txt", kStoredMeshTable168), set_, error)) return false;

        // The shared buffers, laid out as the plain pipeline lays them (the offsets match the set's).
        if (progress) progress("stored tables: GPU buffers", 0.7f);
        std::vector<float> positions;
        std::vector<std::uint32_t> indices;
        positions.reserve(set_.vertexCount * 3);
        indices.reserve(set_.indexCount);
        for (const auto& m : scene.meshes) {
            positions.insert(positions.end(), m.grouped.positions.begin(), m.grouped.positions.end());
            indices.insert(indices.end(), m.grouped.indices.begin(), m.grouped.indices.end());
        }
        if (positions.size() * sizeof(float) > 0x7FFFFFFFu || indices.size() * sizeof(std::uint32_t) > 0x7FFFFFFFu) {
            error = "the scene's buffers exceed 2 GB";
            return false;
        }

        objects_ = scene.file.objects;
        std::vector<float> instances(objects_.size() * kInstanceFloats);
        for (std::size_t i = 0; i < objects_.size(); ++i) {
            const float16 m = MatrixToFloatV(objects_[i].model); // column-major
            std::memcpy(&instances[i * kInstanceFloats], m.v, 16 * sizeof(float));
            const float* tint = kTints[objects_[i].mesh % 9];
            instances[i * kInstanceFloats + 16] = tint[0];
            instances[i * kInstanceFloats + 17] = tint[1];
            instances[i * kInstanceFloats + 18] = tint[2];
            instances[i * kInstanceFloats + 19] = 1.0f;
        }

        // Worst case of one frame's commands: every object at the row with the most runs of its mesh.
        std::size_t commandCapacity = 0;
        for (const scene::SceneObject& o : objects_) {
            const StoredMesh168& m = set_.meshes[o.mesh];
            std::size_t most = 0;
            for (std::uint32_t key = 0; key < m.table.keys; ++key) {
                most = std::max<std::size_t>(most, m.rowRunBegin[key + 1] - m.rowRunBegin[key]);
            }
            commandCapacity += most;
        }

        program_ = rlLoadShaderProgram(kVertexShader, kFragmentShader);
        if (program_ == 0 || program_ == rlGetShaderIdDefault()) {
            program_ = 0;
            error = "the stored-table shader failed to build (see the log above)";
            return false;
        }
        vpLoc_ = rlGetLocationUniform(program_, "uVp");
        eyeLoc_ = rlGetLocationUniform(program_, "uEye");

        vao_ = rlLoadVertexArray();
        rlEnableVertexArray(vao_);
        positionVbo_ = rlLoadVertexBuffer(positions.data(), static_cast<int>(positions.size() * sizeof(float)), false);
        rlSetVertexAttribute(0, 3, RL_FLOAT, false, 12, 0);
        rlEnableVertexAttribute(0);
        instanceVbo_ = rlLoadVertexBuffer(instances.data(), static_cast<int>(instances.size() * sizeof(float)), false);
        for (unsigned int a = 0; a < 5; ++a) {
            rlSetVertexAttribute(1 + a, 4, RL_FLOAT, false, kInstanceFloats * 4, static_cast<int>(a * 16));
            rlEnableVertexAttribute(1 + a);
            rlSetVertexAttributeDivisor(1 + a, 1);
        }
        ebo_ = rlLoadVertexBufferElement(indices.data(), static_cast<int>(indices.size() * sizeof(std::uint32_t)), false);
        rlDisableVertexArray();
        render::gl::api.BindBuffer(render::gl::kElementBuffer, 0);

        commandBytes_ = std::max<std::size_t>(commandCapacity, 1) * sizeof(StoredDraw168);
        commandBuffer_ = rlLoadShaderBuffer(static_cast<unsigned int>(commandBytes_), nullptr, RL_DYNAMIC_DRAW);
        // DEBUG VIEW: a ghost is a gap of a row's runs, at most one more than the runs, so this bounds the ghost commands.
        debugCapacity_ = commandCapacity + objects_.size();
        meshIndexCount_.clear();
        for (const auto& m : scene.meshes) meshIndexCount_.push_back(static_cast<std::uint32_t>(m.grouped.indices.size()));
        if (vao_ == 0 || positionVbo_ == 0 || instanceVbo_ == 0 || ebo_ == 0 || commandBuffer_ == 0) {
            error = "GPU buffer creation failed";
            Unload();
            return false;
        }
        decision_.draws.reserve(commandCapacity);
        decision_.kept.reserve(objects_.size());
        decision_.keys.assign(objects_.size(), 0u);
        stats_ = FrameStats{};
        stats_.objectsTotal = objects_.size();
        if (progress) progress("stored tables: ready", 1.0f);
        loaded_ = true;
        std::printf("[NOSP] 168 extra memory: %.1f MB\n", static_cast<double>(ExtraMemoryBytes()) / kMiB);
        return true;
    }

    void Unload() override {
        if (debugCommands_ != 0) rlUnloadShaderBuffer(debugCommands_);
        if (ghostProgram_ != 0) rlUnloadShaderProgram(ghostProgram_);
        debugCommands_ = ghostProgram_ = 0;
        meshIndexCount_.clear();
        if (commandBuffer_ != 0) rlUnloadShaderBuffer(commandBuffer_);
        if (ebo_ != 0) rlUnloadVertexBuffer(ebo_);
        if (instanceVbo_ != 0) rlUnloadVertexBuffer(instanceVbo_);
        if (positionVbo_ != 0) rlUnloadVertexBuffer(positionVbo_);
        if (vao_ != 0) rlUnloadVertexArray(vao_);
        if (program_ != 0) rlUnloadShaderProgram(program_);
        commandBuffer_ = ebo_ = instanceVbo_ = positionVbo_ = vao_ = program_ = 0;
        objects_.clear();
        set_ = StoredTableSet168{};
        decision_ = StoredDecision168{};
        commandBytes_ = 0;
        loaded_ = false;
    }

    /// The bytes this feature keeps beyond the scene: the stored tables and their row runs (CPU), the per-frame draw
    /// and key lists (CPU, as allocated), and the command buffer (GPU, as allocated). The shared geometry and the
    /// per-object matrices are not counted: the plain pipeline uploads the same buffers.
    std::size_t ExtraMemoryBytes() const noexcept override {
        std::size_t bytes = commandBytes_;
        for (const StoredMesh168& m : set_.meshes) {
            bytes += m.table.rows.capacity() + m.table.constant.capacity();
            bytes += m.rowRunBegin.capacity() * sizeof(std::uint32_t);
            bytes += m.runs.capacity() * sizeof(StoredRun168);
            bytes += m.rowGroups.capacity() * sizeof(std::uint32_t);
            bytes += m.rowTriangles.capacity() * sizeof(std::uint64_t);
        }
        bytes += decision_.draws.capacity() * sizeof(StoredDraw168);
        bytes += decision_.kept.capacity() * sizeof(std::uint32_t);
        bytes += decision_.keys.capacity() * sizeof(std::uint32_t);
        return bytes;
    }

    void Decide(const Camera3D& camera, float aspect) override {
        const auto t0 = std::chrono::steady_clock::now();
        viewProj_ = PlainPipeline::ViewProjection(camera, aspect);
        eye_ = camera.position;
        DecideStored168(set_, objects_, render::FrustumFromViewProjection(viewProj_), eye_, decision_);
        stats_.decideUs = std::chrono::duration<double, std::micro>(std::chrono::steady_clock::now() - t0).count();
        stats_.objectsKept = decision_.kept.size();
        stats_.objectsTotal = objects_.size();
        stats_.groupsDrawn = decision_.groups;
        stats_.trianglesDrawn = decision_.triangles;
    }

    void Submit() override {
        if (!loaded_) return;
        using namespace render::gl;
        rlDrawRenderBatchActive(); // raylib's own batch first, so the order of draws stays as written
        timer_.Begin();
        if (!decision_.draws.empty()) {
            rlUpdateShaderBuffer(commandBuffer_, decision_.draws.data(),
                                 static_cast<unsigned int>(decision_.draws.size() * sizeof(StoredDraw168)), 0);
            rlEnableDepthTest();
            rlEnableBackfaceCulling();
            rlEnableShader(program_);
            rlSetUniformMatrix(vpLoc_, viewProj_);
            const float eye[3] = { eye_.x, eye_.y, eye_.z };
            rlSetUniform(eyeLoc_, eye, RL_SHADER_UNIFORM_VEC3, 1);
            rlEnableVertexArray(vao_);
            api.BindBuffer(kIndirectBuffer, commandBuffer_);
            api.MultiDrawElementsIndirect(kTriangles, kUnsignedInt, nullptr, static_cast<GLsizei>(decision_.draws.size()),
                                          static_cast<GLsizei>(sizeof(StoredDraw168)));
            api.BindBuffer(kIndirectBuffer, 0);
            rlDisableVertexArray();
            rlDisableShader();
        }
        timer_.End();
        stats_.gpuUs = timer_.LastMicroseconds();
        if (debugOn_) DrawDebug(); // after the timed span: the debug view is never timed
    }

    const FrameStats& Stats() const noexcept override { return stats_; }

    void SetDebugView(bool on) override { debugOn_ = on; }
    const char* DebugLegend() const noexcept override {
        return "magenta ghosts are the groups the table skips for each object; the yellow glyph shows the camera's cell and "
               "distance band (row R of the table).";
    }

private:
    /// Makes the ghosts' shader and command buffer (on the first frame of the debug view). False when the GPU refuses.
    bool EnsureDebugGpu() {
        if (ghostProgram_ != 0 && debugCommands_ != 0) return true;
        ghostProgram_ = rlLoadShaderProgram(kVertexShader, kGhostFragment168);
        if (ghostProgram_ == 0 || ghostProgram_ == rlGetShaderIdDefault()) {
            ghostProgram_ = 0;
            return false;
        }
        ghostVpLoc_ = rlGetLocationUniform(ghostProgram_, "uVp");
        ghostColorLoc_ = rlGetLocationUniform(ghostProgram_, "uColor");
        debugCommands_ = rlLoadShaderBuffer(static_cast<unsigned int>(std::max<std::size_t>(debugCapacity_, 1) * sizeof(StoredDraw168)),
                                            nullptr, RL_DYNAMIC_DRAW);
        return debugCommands_ != 0;
    }

    /// DEBUG VIEW: each kept object's skipped groups (the gaps of its row's runs) drawn as translucent ghosts over the picture,
    /// then the cell glyph and the label of the nearest kept object. Leaves the state Submit leaves.
    void DrawDebug() {
        if (!loaded_ || decision_.kept.empty() || !EnsureDebugGpu()) return;
        using namespace render::gl;
        rlDrawRenderBatchActive();

        ghostDraws_.clear();
        for (const std::uint32_t id : decision_.kept) {
            const scene::SceneObject& o = objects_[id];
            const StoredMesh168& m = set_.meshes[o.mesh];
            const std::uint32_t key = decision_.keys[id];
            drawnRuns_.assign(m.runs.begin() + m.rowRunBegin[key], m.runs.begin() + m.rowRunBegin[key + 1]);
            ComplementRanges168(meshIndexCount_[o.mesh], drawnRuns_, gaps_);
            for (const StoredRun168& g : gaps_) {
                ghostDraws_.push_back(StoredDraw168{ g.count, 1u, m.indexFirst + g.firstIndex, m.baseVertex, id });
            }
        }
        if (ghostDraws_.size() > debugCapacity_) ghostDraws_.resize(debugCapacity_);
        if (!ghostDraws_.empty()) {
            rlUpdateShaderBuffer(debugCommands_, ghostDraws_.data(),
                                 static_cast<unsigned int>(ghostDraws_.size() * sizeof(StoredDraw168)), 0);
            DrawGhostPasses168(ghostProgram_, ghostColorLoc_, [&] {
                rlSetUniformMatrix(ghostVpLoc_, viewProj_);
                rlEnableVertexArray(vao_);
                api.BindBuffer(kIndirectBuffer, debugCommands_);
                api.MultiDrawElementsIndirect(kTriangles, kUnsignedInt, nullptr, static_cast<GLsizei>(ghostDraws_.size()),
                                              static_cast<GLsizei>(sizeof(StoredDraw168)));
                api.BindBuffer(kIndirectBuffer, 0);
                rlDisableVertexArray();
            });
        }

        // The kept object nearest the screen centre (in front of the eye): its glyph and its label.
        worldRigs_.clear();
        for (const std::uint32_t id : decision_.kept) {
            const scene::SceneObject& o = objects_[id];
            worldRigs_.push_back(Vector3Transform(set_.meshes[o.mesh].spec.rig, o.model));
        }
        std::size_t pick = 0;
        if (!NearestToCentre168(viewProj_, worldRigs_, pick)) return;
        const std::uint32_t nearest = decision_.kept[pick];
        const scene::SceneObject& o = objects_[nearest];
        const StoredMesh168& m = set_.meshes[o.mesh];
        const std::uint32_t key = decision_.keys[nearest];
        lines_.clear();
        AppendCellGlyph168(lines_, o.model, m.spec.rig, m.spec.unit, key);
        DrawDebugLines168(lines_, viewProj_);
        Vector2 at{};
        if (ScreenOfWorld168(viewProj_, Vector3Transform(m.spec.rig, o.model), at)) {
            const std::string text = "cell " + std::to_string(key / kStoredBands168) + ", band " +
                                     std::to_string(key % kStoredBands168) + ", row " + std::to_string(key) + ": keeps " +
                                     std::to_string(m.rowGroups[key]) + " of " + std::to_string(m.table.groups) + " groups";
            DrawDebugLabel168(at, text);
        }
        rlEnableDepthTest();
        rlEnableDepthMask();
        rlEnableBackfaceCulling();
        rlEnableColorBlend();
        rlSetBlendMode(RL_BLEND_ALPHA);
    }

    StoredTableSet168 set_;
    std::vector<scene::SceneObject> objects_;
    StoredDecision168 decision_;
    Matrix viewProj_{};
    Vector3 eye_{};
    FrameStats stats_{};
    render::gl::GpuTimer timer_;

    unsigned int program_ = 0, vao_ = 0, positionVbo_ = 0, instanceVbo_ = 0, ebo_ = 0, commandBuffer_ = 0;
    std::size_t commandBytes_ = 0; ///< the command buffer's size as allocated
    int vpLoc_ = -1, eyeLoc_ = -1;
    bool loaded_ = false;

    // DEBUG VIEW (key G): the GPU parts are made on the first frame it is on; never timed.
    bool debugOn_ = false;
    unsigned int ghostProgram_ = 0, debugCommands_ = 0;
    int ghostVpLoc_ = -1, ghostColorLoc_ = -1;
    std::size_t debugCapacity_ = 0;             ///< ghost commands the buffer holds
    std::vector<std::uint32_t> meshIndexCount_; ///< per mesh: its indices (its own index units)
    std::vector<StoredDraw168> ghostDraws_;
    std::vector<StoredRun168> drawnRuns_, gaps_;
    std::vector<DebugLine168> lines_;
    std::vector<Vector3> worldRigs_;
};

} // namespace

std::unique_ptr<SceneFeature> MakeStoredTable168() { return std::make_unique<StoredTableFeature168>(); }

} // namespace nosp::features
