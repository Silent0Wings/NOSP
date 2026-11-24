// Winner 145 (table vs whole mesh) and winner 147 (the same table plus normal bins) as one runnable own-scene feature
// (batch 2, unit U6). Copied from the stored-table feature 168 (its table arm t145) and the winner's bins (147).
//   Decide (CPU): the table's key of the camera's eye (the eye relative to the mesh's rig, in units of R), its row, and the
//     row's runs (145), or 147's bins: every group classed for the eye (SSE2 cone tests), then the kept groups' ranges.
//   Submit (GPU): the baseline first (the whole mesh, one draw, back faces culled, timed on its own), then the chosen
//     method (one indirect multi-draw over the row's runs, hardware back-face culling), each into the bound target.
// One mesh at a time is resident on the GPU; the nine meshes and their tables are loaded once (MeshTable145Data.hpp).
// Keys: M = next mesh, T = switch 145 <-> 147. The camera path is the winner's 108 views of the current mesh.
#include "nosp/features/SceneFeature.hpp"

#include "nosp/features/DataRoot.hpp"
#include "nosp/features/MeshBins147.hpp"
#include "nosp/features/MeshTable145Data.hpp"
#include "nosp/features/PlainPipeline.hpp"
#include "nosp/features/StoredTable168Io.hpp"
#include "nosp/render/gl/GlApi.hpp"
#include "raymath.h"
#include "rlgl.h"

#include <algorithm>
#include <chrono>
#include <cstdint>
#include <cstdio>
#include <cstdlib>
#include <cstring>
#include <string>

namespace nosp::features {

namespace {

constexpr double kMiB = 1024.0 * 1024.0;
constexpr Color kBackground{ 18, 20, 24, 255 }; ///< the GUI's background colour (GuiRunning.cpp)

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
uniform vec3 uTint;
out vec4 fragColor;
void main() {
    vec3 n = normalize(cross(dFdx(vWorld), dFdy(vWorld)));
    if (dot(n, uEye - vWorld) < 0.0) n = -n;
    const vec3 light = normalize(vec3(0.45, 0.8, 0.35));
    float d = max(dot(n, light), 0.0);
    fragColor = vec4(uTint * (0.22 + 0.78 * d), 1.0);
}
)";

// One tint per mesh (nine meshes), as the stored-table feature.
constexpr float kTints[9][3] = {
    { 0.90f, 0.62f, 0.40f }, { 0.55f, 0.75f, 0.95f }, { 0.65f, 0.88f, 0.55f },
    { 0.95f, 0.85f, 0.45f }, { 0.80f, 0.55f, 0.85f }, { 0.50f, 0.85f, 0.82f },
    { 0.92f, 0.50f, 0.55f }, { 0.75f, 0.75f, 0.72f }, { 0.60f, 0.62f, 0.95f },
};

class MeshTableFeature145 final : public SceneFeature {
public:
    const char* Id() const noexcept override { return "145"; }
    const char* Title() const noexcept override { return title_.c_str(); }
    const char* Summary() const noexcept override {
        if (dataroot::ActiveFor("145")) {
            return variant147_ ? "As 145, and inside each kept group the triangles whose normal bins face away from the camera are "
                                 "skipped, tested on the CPU each frame. Press T to switch back to 145. Your mesh, your table."
                               : "A 288-bucket table gives the groups to draw for the camera's direction and distance, and they go "
                                 "to the GPU as one multi-draw. Press T to switch to 147. Your mesh, your table.";
        }
        return variant147_
                   ? "As 145, and inside each kept group the triangles whose normal bins face away from the camera are skipped, "
                     "tested on the CPU each frame. Press M for the next mesh, T to switch back to 145."
                   : "One mesh: a 288-bucket table gives the groups to draw for the camera's direction and distance, and they go "
                     "to the GPU as one multi-draw. Press M for the next mesh, T to switch to 147.";
    }
    const char* Limit() const noexcept override {
        return variant147_
                   ? "Recorded 18.2 to 33.4 % faster than the whole mesh when the frame is the longer of GPU and CPU time, but "
                     "with GPU and CPU time added it is 29 to 52 % slower."
                   : "Recorded 15.5 to 28.6 % faster than drawing the whole mesh, and it hides a few visible groups (holes) "
                     "that the table removes.";
    }

    bool Load(const scene::WinnerScene& /*scene*/, std::string& error, const ProgressFn& progress) override {
        Unload();
        if (!render::gl::api.loaded) {
            error = "the OpenGL 4.3 helpers are not loaded (gl::Load)";
            return false;
        }
        if (!LoadMeshTableSet145(set_, error, progress)) return false;

        if (progress) progress("one mesh: GPU shader", 0.9f);
        program_ = rlLoadShaderProgram(kVertexShader, kFragmentShader);
        if (program_ == 0 || program_ == rlGetShaderIdDefault()) {
            program_ = 0;
            error = "the one-mesh shader failed to build (see the log above)";
            Unload();
            return false;
        }
        vpLoc_ = rlGetLocationUniform(program_, "uVp");
        eyeLoc_ = rlGetLocationUniform(program_, "uEye");
        tintLoc_ = rlGetLocationUniform(program_, "uTint");

        // Worst case of one frame's commands: the row with the most runs, or 147's ranges, over the nine meshes.
        std::size_t capacity = 1;
        for (const MeshCase145& m : set_.meshes) {
            capacity = std::max<std::size_t>(capacity, std::max<std::size_t>(m.maxRuns, m.bins.MaxRanges()));
        }
        commandBytes_ = capacity * sizeof(StoredDraw168);
        commandBuffer_ = rlLoadShaderBuffer(static_cast<unsigned int>(commandBytes_), nullptr, RL_DYNAMIC_DRAW);
        debugCapacity_ = capacity + 2; // DEBUG VIEW: a ghost is a gap of the drawn ranges, at most one more than they are
        const StoredDraw168 whole{};
        baseCommand_ = rlLoadShaderBuffer(sizeof(StoredDraw168), &whole, RL_STATIC_DRAW);
        if (commandBuffer_ == 0 || baseCommand_ == 0) {
            error = "GPU buffer creation failed";
            Unload();
            return false;
        }
        commands_.reserve(capacity);
        runs_.reserve(capacity);
        std::size_t padded = 4;
        for (const MeshCase145& m : set_.meshes) padded = std::max(padded, m.bins.groupCone.Padded());
        side_.assign(padded, 0);
        stats_ = FrameStats{};
        loaded_ = true;
        if (!SelectMesh(0)) {
            error = "GPU buffer creation failed for mesh 1";
            Unload();
            return false;
        }
        // DIAG: NOSP_MESH145_VARIANT=147 starts on 147 (the T key switches as before). A 147 session starts on 147.
        const bool session = dataroot::ActiveFor("145");
        const char* startVariant = std::getenv("NOSP_MESH145_VARIANT");
        if ((startVariant != nullptr && std::strcmp(startVariant, "147") == 0) ||
            (session && dataroot::ActiveSession().idea == "147")) {
            variant147_ = true;
            title_ = TitleText();
        }
        // DIAG: NOSP_MESH145_MESH=k starts on mesh k (0..8) for the 600-frame runs (the key M cycles as before).
        if (const char* startMesh = std::getenv("NOSP_MESH145_MESH"); startMesh != nullptr) {
            const std::size_t k = static_cast<std::size_t>(std::strtoul(startMesh, nullptr, 10));
            if (k < set_.meshes.size() && k != 0) SelectMesh(k);
        }
        std::printf("[NOSP] 145/147 extra memory: %.1f MB\n", static_cast<double>(ExtraMemoryBytes()) / kMiB);

        // The same-answers check, run on request (CPU only): NOSP_MESH145_SELFCHECK=1.
        // (The recorded winners' answers exist for the nine tier meshes only, so a session has no such check.)
        if (const char* flag = std::getenv("NOSP_MESH145_SELFCHECK"); flag != nullptr && flag[0] == '1' && !session) {
            std::string report;
            const bool same = CheckMeshTable145Answers(set_, report);
            std::printf("%s[NOSP] 145/147 same answers: %s\n", report.c_str(), same ? "PASS" : "DIFFER");
        }
        if (progress) progress("one mesh: ready", 1.0f);
        return true;
    }

    void Unload() override {
        if (debugCommands_ != 0) rlUnloadShaderBuffer(debugCommands_);
        if (ghostProgram_ != 0) rlUnloadShaderProgram(ghostProgram_);
        debugCommands_ = ghostProgram_ = 0;
        if (commandBuffer_ != 0) rlUnloadShaderBuffer(commandBuffer_);
        if (baseCommand_ != 0) rlUnloadShaderBuffer(baseCommand_);
        FreeMeshBuffers();
        if (program_ != 0) rlUnloadShaderProgram(program_);
        commandBuffer_ = baseCommand_ = program_ = 0;
        set_ = MeshTableSet145{};
        commands_.clear();
        runs_.clear();
        side_.clear();
        commandBytes_ = 0;
        loaded_ = false;
    }

    /// The bytes this feature keeps beyond the scene: the tables, runs and bin layouts of all nine meshes (CPU), the
    /// per-frame lists (CPU, as allocated), the command buffers and the resident mesh's binned index buffer (GPU).
    std::size_t ExtraMemoryBytes() const noexcept override {
        std::size_t bytes = set_.bytes + commandBytes_ + sizeof(StoredDraw168);
        bytes += commands_.capacity() * sizeof(StoredDraw168) + runs_.capacity() * sizeof(StoredRun168) + side_.capacity();
        bytes += binnedIndexCount_ * sizeof(std::uint32_t); // the resident binned index buffer (GPU)
        return bytes;
    }

    void Decide(const Camera3D& camera, float aspect) override {
        if (!loaded_) return;
        if (set_.meshes.size() > 1 && IsKeyPressed(KEY_M) && !SelectMesh((mesh_ + 1) % set_.meshes.size())) return;
        if (IsKeyPressed(KEY_T)) {
            variant147_ = !variant147_;
            title_ = TitleText();
        }
        const auto t0 = std::chrono::steady_clock::now();
        viewProj_ = PlainPipeline::ViewProjection(camera, aspect);
        eye_ = camera.position;
        const MeshCase145& mc = set_.meshes[mesh_];
        const StoredMesh168& sm = set_.tables.meshes[mesh_];
        bool beyond = false;
        const std::uint32_t key = KeyOfEye145(sm, eye_, beyond); // the table's answer for the eye (winner 145's lookup)
        lastKey_ = key;
        const std::uint8_t* keep = sm.table.Row(key);
        if (!variant147_) {
            runs_.assign(sm.runs.begin() + sm.rowRunBegin[key], sm.runs.begin() + sm.rowRunBegin[key + 1]);
        } else {
            BuildBinRanges147(mc.bins, keep, eye_, side_.data(), runs_);
        }
        commands_.clear();
        std::uint64_t triangles = 0;
        for (const StoredRun168& r : runs_) {
            commands_.push_back(StoredDraw168{ r.count, 1u, r.firstIndex, 0, 0u });
            triangles += r.count / 3;
        }
        stats_.decideUs = std::chrono::duration<double, std::micro>(std::chrono::steady_clock::now() - t0).count();
        stats_.objectsKept = 1;
        stats_.objectsTotal = 1;
        stats_.groupsDrawn = sm.rowGroups[key]; // the groups the table keeps for the eye (147 may skip some of their bins)
        stats_.trianglesDrawn = triangles;      // the triangles sent to the GPU
    }

    void Submit() override {
        if (!loaded_) return;
        const auto submitT0 = std::chrono::steady_clock::now();
        using namespace render::gl;
        rlDrawRenderBatchActive(); // raylib's own batch first, so the order of draws stays as written

        // The baseline: the whole mesh, one draw with the hardware back-face culling, timed on its own.
        if (vao_ == 0) return;
        const MeshCase145& mc = set_.meshes[mesh_];
        const float* tint = kTints[mesh_ % 9];
        baseTimer_.Begin();
        DrawIndirect(baseCommand_, ebo_[0], 1, tint);
        baseTimer_.End();
        baseStats_ = FrameStats{};
        baseStats_.objectsKept = 1;
        baseStats_.objectsTotal = 1;
        baseStats_.groupsDrawn = mc.groups;
        baseStats_.trianglesDrawn = mc.triangles;
        baseStats_.gpuUs = baseTimer_.LastMicroseconds();

        // The chosen method draws into a cleared target, so only its groups show.
        ClearBackground(kBackground);
        timer_.Begin();
        if (!commands_.empty()) {
            rlUpdateShaderBuffer(commandBuffer_, commands_.data(),
                                 static_cast<unsigned int>(commands_.size() * sizeof(StoredDraw168)), 0);
            DrawIndirect(commandBuffer_, variant147_ ? ebo_[1] : ebo_[0], static_cast<int>(commands_.size()), tint);
        }
        timer_.End();
        stats_.gpuUs = timer_.LastMicroseconds();
        // DIAG (600-frame summary): CPU time of this Submit and the commands sent, averaged over 600 frames.
        submitCpuUs_ += std::chrono::duration<double, std::micro>(std::chrono::steady_clock::now() - submitT0).count();
        submitCommands_ += commands_.size();
        if (++submitFrames_ % 600 == 0) {
            std::printf("[NOSP] 145 diag over 600 frames, mesh %s, %s: CPU submit %.1f us, commands %.1f, triangles %.0f, GPU chosen (last) %.0f us\n",
                        set_.meshes[mesh_].name.c_str(), variant147_ ? "147" : "145", submitCpuUs_ / 600.0,
                        static_cast<double>(submitCommands_) / 600.0, static_cast<double>(stats_.trianglesDrawn),
                        stats_.gpuUs);
            submitCpuUs_ = 0.0;
            submitCommands_ = 0;
        }
        if (debugOn_) DrawDebug(); // after the timed spans and the DIAG: the debug view is never timed
    }

    const FrameStats& Stats() const noexcept override { return stats_; }

    void SetDebugView(bool on) override { debugOn_ = on; }
    const char* KeysHelp() const noexcept override {
        return set_.meshes.size() > 1 ? "M: next mesh   T: 145 / 147 (normal bins)" : "T: 145 / 147 (normal bins)";
    }
    const char* DebugLegend() const noexcept override {
        return "magenta ghosts are the groups the table skips for this mesh; the yellow glyph shows the camera's cell and "
               "distance band (row R of the table).";
    }

    bool OwnScene() const noexcept override { return true; }
    std::size_t OwnPathLength() const noexcept override { return loaded_ ? set_.meshes[mesh_].views.size() : 0; }
    bool CameraAt(std::size_t frame, Camera3D& out) const noexcept override {
        if (!loaded_ || frame >= set_.meshes[mesh_].views.size()) return false;
        out = set_.meshes[mesh_].views[frame];
        return true;
    }
    /// The baseline (not plain): the whole mesh, one draw, in the same frame.
    const FrameStats* OwnBaselineStats() const noexcept override { return loaded_ ? &baseStats_ : nullptr; }
    const char* OwnBaselineName() const noexcept override { return "the whole mesh (one draw, back faces culled)"; }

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
        debugCommands_ = rlLoadShaderBuffer(static_cast<unsigned int>(debugCapacity_ * sizeof(StoredDraw168)), nullptr, RL_DYNAMIC_DRAW);
        return debugCommands_ != 0;
    }

    /// DEBUG VIEW: the groups the frame does not draw (the gaps of its ranges: the table's skipped groups, and for 147 also
    /// the back-facing bins) as translucent ghosts over the picture, then the cell glyph and the label. Leaves Submit's state.
    void DrawDebug() {
        if (!loaded_ || vao_ == 0 || !EnsureDebugGpu()) return;
        using namespace render::gl;
        rlDrawRenderBatchActive();

        const std::uint32_t total = variant147_ ? static_cast<std::uint32_t>(binnedIndexCount_)
                                                : static_cast<std::uint32_t>(set_.scene.meshes[mesh_].grouped.indices.size());
        drawnRuns_.assign(runs_.begin(), runs_.end());
        std::sort(drawnRuns_.begin(), drawnRuns_.end(),
                  [](const StoredRun168& a, const StoredRun168& b) { return a.firstIndex < b.firstIndex; });
        ComplementRanges168(total, drawnRuns_, gaps_);
        ghostDraws_.clear();
        for (const StoredRun168& g : gaps_) ghostDraws_.push_back(StoredDraw168{ g.count, 1u, g.firstIndex, 0, 0u });
        if (ghostDraws_.size() > debugCapacity_) ghostDraws_.resize(debugCapacity_);
        if (!ghostDraws_.empty()) {
            rlUpdateShaderBuffer(debugCommands_, ghostDraws_.data(),
                                 static_cast<unsigned int>(ghostDraws_.size() * sizeof(StoredDraw168)), 0);
            DrawGhostPasses168(ghostProgram_, ghostColorLoc_, [&] {
                rlSetUniformMatrix(ghostVpLoc_, viewProj_);
                rlEnableVertexArray(vao_);
                api.BindBuffer(kElementBuffer, variant147_ ? ebo_[1] : ebo_[0]);
                api.BindBuffer(kIndirectBuffer, debugCommands_);
                api.MultiDrawElementsIndirect(kTriangles, kUnsignedInt, nullptr, static_cast<GLsizei>(ghostDraws_.size()),
                                              static_cast<GLsizei>(sizeof(StoredDraw168)));
                api.BindBuffer(kIndirectBuffer, 0);
                rlDisableVertexArray();
            });
        }

        // The glyph and the label: the mesh is at the identity transform, so its rig is in world space.
        const StoredMesh168& sm = set_.tables.meshes[mesh_];
        lines_.clear();
        AppendCellGlyph168(lines_, MatrixIdentity(), sm.spec.rig, sm.spec.unit, lastKey_);
        DrawDebugLines168(lines_, viewProj_);
        Vector2 at{};
        if (ScreenOfWorld168(viewProj_, sm.spec.rig, at)) {
            const std::string text = "cell " + std::to_string(lastKey_ / kStoredBands168) + ", band " +
                                     std::to_string(lastKey_ % kStoredBands168) + ", row " + std::to_string(lastKey_) + ": keeps " +
                                     std::to_string(sm.rowGroups[lastKey_]) + " of " + std::to_string(sm.table.groups) + " groups";
            DrawDebugLabel168(at, text);
        }
        rlEnableDepthTest();
        rlEnableDepthMask();
        rlEnableBackfaceCulling();
        rlEnableColorBlend();
        rlSetBlendMode(RL_BLEND_ALPHA);
    }

    std::string TitleText() const {
        const char* name = loaded_ ? set_.meshes[mesh_].name.c_str() : "";
        return std::string(variant147_ ? "147 table + normal bins" : "145 table vs whole mesh") + (loaded_ ? ": " : "") + name;
    }

    /// Frees the resident mesh's GPU buffers (not the shared shader or the command buffers).
    void FreeMeshBuffers() {
        if (vao_ != 0) rlUnloadVertexArray(vao_);
        if (positionVbo_ != 0) rlUnloadVertexBuffer(positionVbo_);
        for (unsigned int& e : ebo_) {
            if (e != 0) rlUnloadVertexBuffer(e);
            e = 0;
        }
        vao_ = positionVbo_ = 0;
        binnedIndexCount_ = 0;
    }

    /// Makes mesh \p k the resident one: its positions, its group-order indices (the whole mesh and 145's runs) and its
    /// binned indices (147's ranges), then its title. False when the GPU refuses a buffer.
    bool SelectMesh(std::size_t k) {
        FreeMeshBuffers();
        mesh_ = k;
        const MeshCase145& mc = set_.meshes[k];
        const scene::GroupedMesh& g = set_.scene.meshes[k].grouped;
        std::vector<std::uint32_t> binned(mc.bins.order.size() * 3);
        for (std::size_t q = 0; q < mc.bins.order.size(); ++q) {
            const std::size_t p = mc.bins.order[q];
            for (std::size_t j = 0; j < 3; ++j) binned[3 * q + j] = g.indices[3 * p + j];
        }
        binnedIndexCount_ = binned.size();

        vao_ = rlLoadVertexArray();
        rlEnableVertexArray(vao_);
        positionVbo_ = rlLoadVertexBuffer(g.positions.data(), static_cast<int>(g.positions.size() * sizeof(float)), false);
        rlSetVertexAttribute(0, 3, RL_FLOAT, false, 12, 0);
        rlEnableVertexAttribute(0);
        ebo_[0] = rlLoadVertexBufferElement(g.indices.data(), static_cast<int>(g.indices.size() * sizeof(std::uint32_t)), false);
        ebo_[1] = rlLoadVertexBufferElement(binned.data(), static_cast<int>(binned.size() * sizeof(std::uint32_t)), false);
        rlDisableVertexArray();
        render::gl::api.BindBuffer(render::gl::kElementBuffer, 0);

        // The whole mesh as one command (every index of the group-order buffer).
        StoredDraw168 whole{};
        whole.count = static_cast<std::uint32_t>(g.indices.size());
        rlUpdateShaderBuffer(baseCommand_, &whole, sizeof whole, 0);
        title_ = TitleText();
        return vao_ != 0 && positionVbo_ != 0 && ebo_[0] != 0 && ebo_[1] != 0;
    }

    /// One indirect multi-draw of \p count commands from \p commands over the element buffer \p ebo, with the mesh's shader.
    void DrawIndirect(unsigned int commands, unsigned int ebo, int count, const float* tint) {
        using namespace render::gl;
        rlEnableDepthTest();
        rlEnableBackfaceCulling();
        rlEnableShader(program_);
        rlSetUniformMatrix(vpLoc_, viewProj_);
        const float eye[3] = { eye_.x, eye_.y, eye_.z };
        rlSetUniform(eyeLoc_, eye, RL_SHADER_UNIFORM_VEC3, 1);
        rlSetUniform(tintLoc_, tint, RL_SHADER_UNIFORM_VEC3, 1);
        rlEnableVertexArray(vao_);
        api.BindBuffer(kElementBuffer, ebo);
        api.BindBuffer(kIndirectBuffer, commands);
        api.MultiDrawElementsIndirect(kTriangles, kUnsignedInt, nullptr, static_cast<GLsizei>(count),
                                      static_cast<GLsizei>(sizeof(StoredDraw168)));
        api.BindBuffer(kIndirectBuffer, 0);
        rlDisableVertexArray();
        rlDisableShader();
    }

    MeshTableSet145 set_;
    std::size_t mesh_ = 0;
    bool variant147_ = false;
    std::string title_ = "145 table vs whole mesh";
    FrameStats stats_{};
    FrameStats baseStats_{};
    double submitCpuUs_ = 0.0;        // DIAG
    std::size_t submitCommands_ = 0;  // DIAG
    std::size_t submitFrames_ = 0;    // DIAG
    render::gl::GpuTimer timer_;
    render::gl::GpuTimer baseTimer_;

    std::vector<StoredRun168> runs_;     ///< the frame's runs (rows of 145, or 147's ranges), in index units
    std::vector<StoredDraw168> commands_; ///< the same as indirect commands
    std::vector<std::uint8_t> side_;     ///< 147's per-group classes
    Matrix viewProj_{};
    Vector3 eye_{};

    unsigned int program_ = 0, vao_ = 0, positionVbo_ = 0;
    unsigned int ebo_[2] = { 0, 0 }; ///< 0: the group-order indices (whole mesh, 145); 1: the binned indices (147)
    unsigned int commandBuffer_ = 0, baseCommand_ = 0;
    std::size_t commandBytes_ = 0;
    std::size_t binnedIndexCount_ = 0;
    int vpLoc_ = -1, eyeLoc_ = -1, tintLoc_ = -1;
    bool loaded_ = false;

    // DEBUG VIEW (key G): the GPU parts are made on the first frame it is on; never timed.
    bool debugOn_ = false;
    std::uint32_t lastKey_ = 0; ///< the table key of the eye in the last Decide
    unsigned int ghostProgram_ = 0, debugCommands_ = 0;
    int ghostVpLoc_ = -1, ghostColorLoc_ = -1;
    std::size_t debugCapacity_ = 0; ///< ghost commands the buffer holds
    std::vector<StoredRun168> drawnRuns_, gaps_;
    std::vector<StoredDraw168> ghostDraws_;
    std::vector<DebugLine168> lines_;
};

} // namespace

std::unique_ptr<SceneFeature> MakeMeshTable145() { return std::make_unique<MeshTableFeature145>(); }

} // namespace nosp::features
