// Winner 174 as a runnable scene feature: the winning arm t147_gpu (plan_app_runnable_winners.md, step 7).
//   Decide (CPU): the frustum test per object (the plain pipeline's), then each kept object's key and row of winner 168's
//     stored tables (GpuBins174.hpp: one 32-byte record per kept object that has row entries);
//   Submit (GPU): upload the records, one compute dispatch of the winner's BINS_COMP (one invocation per row entry: the
//     bin test, the command's count 0 when the bin is back-facing for the eye), a memory barrier, then per kept object one
//     indirect multi-draw over its region of commands (the winner's per-object draws with the model matrix as a uniform).
// The compute shader text is the winner's misc.glsl lines 104-167 (BINS_COMP), unchanged; the rlgl split: the SSBOs are
// bound with rlBindShaderBuffer, the dispatch is rlComputeShaderDispatch, the barrier and the multi-draw are GlApi calls.
// Shading and the panel are the plain pipeline's look (lambert with screen-derivative normals, one tint per mesh).
// The panel's groups and triangles are the table's listed counts (before the bin test): the bins are decided on the GPU
// and their result is not read back in the timed path (the same-answers check reads them on the CPU).
#include "nosp/features/SceneFeature.hpp"

#include "nosp/features/DataRoot.hpp"
#include "nosp/features/GpuBins174.hpp"
#include "nosp/features/PlainPipeline.hpp"
#include "nosp/features/StoredTable168Io.hpp"
#include "nosp/render/FrustumExtractor.hpp"
#include "nosp/render/gl/GlApi.hpp"
#include "raymath.h"
#include "rlgl.h"

#include <algorithm>
#include <cfloat>
#include <chrono>
#include <cstring>
#include <string>

namespace nosp::features {

namespace {

// The winner's BINS_COMP (misc.glsl lines 104-167, the #ifdef lines removed), unchanged.
constexpr const char* kBinsComputeShader = R"GLSL(#version 430
// Idea 174: the bin test of idea 147 for every row entry of every kept object, in one dispatch. A row entry is one bin or one
// tail of one kept group; the record of an object gives its eye (object frame), its first entry and its region of commands.
// Operation order of ConeSide as the host (float32): a result at a boundary may differ by one bin (reported by the check).
layout(local_size_x = 64) in;
struct Cone { vec4 c; vec4 a; vec4 b; };          // c: centre, radius; a: axis, cos(half angle); b: sin(half angle)
struct Entry { uint first; uint count; uint bin; uint grp; uint flags; };  // bin, grp: cone indices inside the mesh's block; flags: 1 tail, 2 single-bin group
struct Rec { vec4 eye; uint tBase; uint count; uint outBase; uint coneBase; };  // eye.xyz; first entry; entries; region start; cones of the mesh
layout(std430, binding = 0) readonly buffer Cones { Cone cones[]; };
layout(std430, binding = 1) readonly buffer Entries { Entry ent[]; };
layout(std430, binding = 2) readonly buffer Recs { Rec rec[]; };
layout(std430, binding = 3) writeonly buffer Cmds { uint cmd[]; };  // 5 uint per command (DrawElementsIndirect)
uniform uint recCount;
uniform uint itemCount;
const uint SIDE_BACK = 0u;
const uint SIDE_FRONT = 1u;
const uint SIDE_MIXED = 2u;
const float SIDE_MARGIN = 1.0e-5;

uint coneSide(uint ci, vec3 e) {
    Cone k = cones[min(ci, uint(cones.length()) - 1u)];  // clamped: a fault must not read outside the buffer
    float dx = e.x - k.c.x;
    float dy = e.y - k.c.y;
    float dz = e.z - k.c.z;
    float x = (k.a.x * dx + k.a.y * dy) + k.a.z * dz;
    float px = dx - x * k.a.x;
    float py = dy - x * k.a.y;
    float pz = dz - x * k.a.z;
    float y = sqrt((px * px + py * py) + pz * pz);
    float xc = x * k.a.w;
    float ys = y * k.b.x;
    float m = SIDE_MARGIN * ((abs(x) + y) + k.c.w);
    if ((xc + ys) + k.c.w < -m) return SIDE_BACK;
    if ((xc - ys) - k.c.w > m) return SIDE_FRONT;
    return SIDE_MIXED;
}

void main() {
    uint i = gl_GlobalInvocationID.x;
    if (i >= itemCount || recCount == 0u) return;
    // The last record whose region starts at or before i (zero-count records share a start with the next one).
    uint lo = 0u;
    uint hi = recCount;
    while (lo < hi) {
        uint mid = (lo + hi) >> 1;
        if (rec[mid].outBase <= i) lo = mid + 1u; else hi = mid;
    }
    Rec r = rec[lo - 1u];
    uint c = i - r.outBase;
    Entry e = ent[r.tBase + c];
    uint vis = 1u;
    if ((e.flags & 1u) == 0u) {
        uint gcls = coneSide(r.coneBase + e.grp, r.eye.xyz);
        if (gcls == SIDE_BACK) vis = 0u;
        else if (gcls == SIDE_MIXED) {
            if ((e.flags & 2u) == 0u && coneSide(r.coneBase + e.bin, r.eye.xyz) == SIDE_BACK) vis = 0u;
        }
    }
    uint o = 5u * i;
    cmd[o] = vis != 0u ? e.count : 0u;
    cmd[o + 1u] = 1u;
    cmd[o + 2u] = e.first;
    cmd[o + 3u] = 0u;
    cmd[o + 4u] = 0u;
}
)GLSL";

constexpr const char* kVertexShader = R"(#version 430
layout(location = 0) in vec3 aPos;
uniform mat4 uVp;
uniform mat4 uModel;
out vec3 vWorld;
void main() {
    vec4 w = uModel * vec4(aPos, 1.0);
    vWorld = w.xyz;
    gl_Position = uVp * w;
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

// One tint per mesh (nine meshes; repeats past nine), as the 168 feature.
constexpr float kTints[9][3] = {
    { 0.90f, 0.62f, 0.40f }, { 0.55f, 0.75f, 0.95f }, { 0.65f, 0.88f, 0.55f },
    { 0.95f, 0.85f, 0.45f }, { 0.80f, 0.55f, 0.85f }, { 0.50f, 0.85f, 0.82f },
    { 0.92f, 0.50f, 0.55f }, { 0.75f, 0.75f, 0.72f }, { 0.60f, 0.62f, 0.95f },
};

constexpr std::size_t kCommandBytes = 20; ///< GL's DrawElementsIndirectCommand (the shader writes five uints)

/// Bytes winner 168's tables take in memory (what this feature loads from them).
std::size_t StoredSetBytes(const StoredTableSet168& set) {
    std::size_t bytes = 0;
    for (const StoredMesh168& m : set.meshes) {
        bytes += m.table.rows.size() + m.table.constant.size();
        bytes += m.runs.size() * sizeof(StoredRun168);
        bytes += (m.rowRunBegin.size() + m.rowGroups.size()) * sizeof(std::uint32_t);
        bytes += m.rowTriangles.size() * sizeof(std::uint64_t);
    }
    return bytes;
}

class GpuBinsFeature174 final : public SceneFeature {
public:
    const char* Id() const noexcept override { return "174"; }
    const char* Title() const noexcept override { return "174 stored table + GPU bins"; }
    const char* Summary() const noexcept override {
        return "Winner 168's stored table, then the normal bins inside the kept groups, with the bin test of every kept object decided in one GPU compute pass per frame.";
    }
    const char* Limit() const noexcept override {
        return "Pays only in large scenes: 12 % slower than 168 alone at 10 objects, about level at 40, 5 % faster at 160.";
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
        if (!LoadStoredTableSet168(scene, dataroot::ResolveIdeaPath("174", "scene/meshes_168.txt", kStoredMeshTable168), set_, error)) return false;
        if (progress) progress("bin tables: normal bins of each mesh", 0.5f);
        if (!BuildGpuBinTables174(scene, set_, tables_, error)) return false;

        objects_ = scene.file.objects;
        worstCommands_ = tables_.WorstCommands(objects_);
        if (worstCommands_ > kGpuBinsDispatchLimit174) {
            error = "the bin pass could need " + std::to_string(worstCommands_) + " commands in one frame; one dispatch holds " +
                    std::to_string(kGpuBinsDispatchLimit174);
            Unload();
            return false;
        }

        // The shared vertex buffer (as the 168 feature) and the binned index buffer (absolute vertex ids).
        if (progress) progress("bin tables: GPU buffers", 0.8f);
        std::vector<float> positions;
        positions.reserve(set_.vertexCount * 3);
        for (const auto& m : scene.meshes) positions.insert(positions.end(), m.grouped.positions.begin(), m.grouped.positions.end());
        if (positions.size() * sizeof(float) > 0x7FFFFFFFu || tables_.binIndices.size() * 4 > 0x7FFFFFFFu) {
            error = "the scene's buffers exceed 2 GB";
            return false;
        }

        const std::size_t consBytes = tables_.cones.size() * sizeof(float);
        const std::size_t entryBytes = tables_.entries.size() * sizeof(GpuBinEntry174);
        const std::size_t indexBytes = tables_.binIndices.size() * sizeof(std::uint32_t);
        const std::size_t recordBytes = objects_.size() * sizeof(GpuBinRecord174);
        const std::size_t cmdBytes = std::max<std::size_t>(worstCommands_, 1) * kCommandBytes;

        computeShader_ = rlLoadShader(kBinsComputeShader, RL_COMPUTE_SHADER);
        computeProgram_ = computeShader_ != 0 ? rlLoadShaderProgramCompute(computeShader_) : 0;
        if (computeProgram_ == 0) {
            error = "the bin pass shader failed to build (see the log above)";
            Unload();
            return false;
        }
        recCountLoc_ = rlGetLocationUniform(computeProgram_, "recCount");
        itemCountLoc_ = rlGetLocationUniform(computeProgram_, "itemCount");

        drawProgram_ = rlLoadShaderProgram(kVertexShader, kFragmentShader);
        if (drawProgram_ == 0 || drawProgram_ == rlGetShaderIdDefault()) {
            drawProgram_ = 0;
            error = "the draw shader failed to build (see the log above)";
            Unload();
            return false;
        }
        vpLoc_ = rlGetLocationUniform(drawProgram_, "uVp");
        modelLoc_ = rlGetLocationUniform(drawProgram_, "uModel");
        tintLoc_ = rlGetLocationUniform(drawProgram_, "uTint");
        eyeLoc_ = rlGetLocationUniform(drawProgram_, "uEye");

        vao_ = rlLoadVertexArray();
        rlEnableVertexArray(vao_);
        positionVbo_ = rlLoadVertexBuffer(positions.data(), static_cast<int>(positions.size() * sizeof(float)), false);
        rlSetVertexAttribute(0, 3, RL_FLOAT, false, 12, 0);
        rlEnableVertexAttribute(0);
        ebo_ = rlLoadVertexBufferElement(tables_.binIndices.data(), static_cast<int>(indexBytes), false);
        rlDisableVertexArray();
        render::gl::api.BindBuffer(render::gl::kElementBuffer, 0);

        cones_ = rlLoadShaderBuffer(static_cast<unsigned int>(consBytes), tables_.cones.data(), RL_STATIC_DRAW);
        entries_ = rlLoadShaderBuffer(static_cast<unsigned int>(entryBytes), tables_.entries.data(), RL_STATIC_DRAW);
        records_ = rlLoadShaderBuffer(static_cast<unsigned int>(recordBytes), nullptr, RL_DYNAMIC_DRAW);
        commands_ = rlLoadShaderBuffer(static_cast<unsigned int>(cmdBytes), nullptr, RL_DYNAMIC_DRAW);
        if (vao_ == 0 || positionVbo_ == 0 || ebo_ == 0 || cones_ == 0 || entries_ == 0 || records_ == 0 || commands_ == 0) {
            error = "GPU buffer creation failed";
            Unload();
            return false;
        }
        // Bytes this feature keeps: the 168 tables it loads, the bin tables (CPU copies and GPU copies), the records
        // and the command buffer (GPU, as allocated).
        std::size_t cpuTables = 0;
        for (const GpuBinMesh174& m : tables_.meshes) {
            cpuTables += (m.rowBase.size() + m.rowCount.size() + m.rowGroups.size()) * sizeof(std::uint32_t);
            cpuTables += m.rowTriangles.size() * sizeof(std::uint64_t);
        }
        extraBytes_ = StoredSetBytes(set_) + consBytes + entryBytes + indexBytes + cpuTables // the bin tables, CPU
                      + consBytes + entryBytes + indexBytes                                  // their GPU copies
                      + recordBytes + cmdBytes;                                              // per-frame GPU buffers

        // DEBUG VIEW: a ghost is a gap of an object's visible entries in its mesh's binned indices: at most one more than the
        // entries, so the worst frame's commands plus one per object bound the ghost commands.
        debugCapacity_ = worstCommands_ + objects_.size();
        decision_.kept.reserve(objects_.size());
        decision_.records.reserve(objects_.size());
        decision_.keys.assign(objects_.size(), 0u);
        decision_.outBase.assign(objects_.size(), 0u);
        decision_.count.assign(objects_.size(), 0u);
        stats_ = FrameStats{};
        stats_.objectsTotal = objects_.size();
        if (progress) progress("bin tables: ready", 1.0f);
        loaded_ = true;
        return true;
    }

    void Unload() override {
        if (debugCommands_ != 0) rlUnloadShaderBuffer(debugCommands_);
        if (ghostProgram_ != 0) rlUnloadShaderProgram(ghostProgram_);
        debugCommands_ = ghostProgram_ = 0;
        if (commands_ != 0) rlUnloadShaderBuffer(commands_);
        if (records_ != 0) rlUnloadShaderBuffer(records_);
        if (entries_ != 0) rlUnloadShaderBuffer(entries_);
        if (cones_ != 0) rlUnloadShaderBuffer(cones_);
        if (ebo_ != 0) rlUnloadVertexBuffer(ebo_);
        if (positionVbo_ != 0) rlUnloadVertexBuffer(positionVbo_);
        if (vao_ != 0) rlUnloadVertexArray(vao_);
        if (drawProgram_ != 0) rlUnloadShaderProgram(drawProgram_);
        if (computeProgram_ != 0) rlUnloadShaderProgram(computeProgram_);
        commands_ = records_ = entries_ = cones_ = ebo_ = positionVbo_ = vao_ = 0;
        drawProgram_ = computeProgram_ = computeShader_ = 0;
        objects_.clear();
        set_ = StoredTableSet168{};
        tables_ = GpuBinTables174{};
        decision_ = GpuBinDecision174{};
        extraBytes_ = 0;
        loaded_ = false;
    }

    void Decide(const Camera3D& camera, float aspect) override {
        const auto t0 = std::chrono::steady_clock::now();
        viewProj_ = PlainPipeline::ViewProjection(camera, aspect);
        eye_ = camera.position;
        DecideGpuBins174(tables_, objects_, render::FrustumFromViewProjection(viewProj_), eye_, decision_);
        stats_.decideUs = std::chrono::duration<double, std::micro>(std::chrono::steady_clock::now() - t0).count();
        stats_.objectsKept = decision_.kept.size();
        stats_.objectsTotal = objects_.size();
        stats_.groupsDrawn = decision_.groupsListed;
        stats_.trianglesDrawn = decision_.trianglesListed;
    }

    void Submit() override {
        if (!loaded_) return;
        using namespace render::gl;
        rlDrawRenderBatchActive(); // raylib's own batch first, so the order of draws stays as written
        timer_.Begin();
        if (decision_.items != 0) {
            // One upload of the records, then the pass: one invocation per row entry of every kept object.
            rlUpdateShaderBuffer(records_, decision_.records.data(),
                                 static_cast<unsigned int>(decision_.records.size() * sizeof(GpuBinRecord174)), 0);
            rlEnableShader(computeProgram_);
            rlBindShaderBuffer(cones_, 0);
            rlBindShaderBuffer(entries_, 1);
            rlBindShaderBuffer(records_, 2);
            rlBindShaderBuffer(commands_, 3);
            const unsigned int recCount = static_cast<unsigned int>(decision_.records.size());
            const unsigned int itemCount = decision_.items;
            rlSetUniform(recCountLoc_, &recCount, RL_SHADER_UNIFORM_UINT, 1);
            rlSetUniform(itemCountLoc_, &itemCount, RL_SHADER_UNIFORM_UINT, 1);
            rlComputeShaderDispatch((itemCount + 63u) / 64u, 1, 1);
            api.MemoryBarrier(kStorageBarrier | kCommandBarrier);
            rlDisableShader();

            // The draws: per kept object one indirect multi-draw over its region (zero counts draw nothing).
            rlEnableDepthTest();
            rlEnableBackfaceCulling();
            rlEnableShader(drawProgram_);
            rlSetUniformMatrix(vpLoc_, viewProj_);
            const float eye[3] = { eye_.x, eye_.y, eye_.z };
            rlSetUniform(eyeLoc_, eye, RL_SHADER_UNIFORM_VEC3, 1);
            rlEnableVertexArray(vao_);
            for (const std::uint32_t id : decision_.kept) {
                if (decision_.count[id] == 0) continue;
                const scene::SceneObject& o = objects_[id];
                rlSetUniformMatrix(modelLoc_, o.model);
                const float* tint = kTints[o.mesh % 9];
                rlSetUniform(tintLoc_, tint, RL_SHADER_UNIFORM_VEC3, 1);
                api.BindBuffer(kIndirectBuffer, commands_);
                api.MultiDrawElementsIndirect(kTriangles, kUnsignedInt,
                                              reinterpret_cast<const void*>(kCommandBytes * decision_.outBase[id]),
                                              static_cast<GLsizei>(decision_.count[id]), 0);
            }
            api.BindBuffer(kIndirectBuffer, 0);
            rlDisableVertexArray();
            rlDisableShader();
        }
        timer_.End();
        stats_.gpuUs = timer_.LastMicroseconds();
        if (debugOn_) DrawDebug(); // after the timed span: the debug view is never timed
    }

    const FrameStats& Stats() const noexcept override { return stats_; }

    std::size_t ExtraMemoryBytes() const noexcept override { return extraBytes_; }

    void SetDebugView(bool on) override { debugOn_ = on; }
    const char* DebugLegend() const noexcept override {
        return "magenta ghosts are the groups the table skips and the bins facing away; the yellow glyph is the camera's cell and band.";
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
        ghostModelLoc_ = rlGetLocationUniform(ghostProgram_, "uModel");
        ghostColorLoc_ = rlGetLocationUniform(ghostProgram_, "uColor");
        debugCommands_ = rlLoadShaderBuffer(static_cast<unsigned int>(std::max<std::size_t>(debugCapacity_, 1) * kCommandBytes),
                                            nullptr, RL_DYNAMIC_DRAW);
        return debugCommands_ != 0;
    }

    /// DEBUG VIEW: per kept object, the binned indices the pass does not draw (the skipped groups and the back-facing bins)
    /// as translucent ghosts over the picture; then the cell glyph and the label of the nearest kept object. Never timed.
    void DrawDebug() {
        if (!loaded_ || decision_.kept.empty() || !EnsureDebugGpu()) return;
        using namespace render::gl;
        rlDrawRenderBatchActive();

        ghostDraws_.clear();
        debugOut_.assign(objects_.size(), 0u);
        debugCount_.assign(objects_.size(), 0u);
        for (const std::uint32_t id : decision_.kept) {
            const scene::SceneObject& o = objects_[id];
            const GpuBinMesh174& m = tables_.meshes[o.mesh];
            DebugVisibleRanges174(tables_, o, eye_, visibleRuns_);
            drawnRuns_.clear();
            for (const StoredRun168& r : visibleRuns_) drawnRuns_.push_back(StoredRun168{ r.firstIndex - m.binFirst, r.count });
            ComplementRanges168(m.binCount, drawnRuns_, gaps_);
            debugOut_[id] = static_cast<std::uint32_t>(ghostDraws_.size());
            for (const StoredRun168& g : gaps_) {
                if (ghostDraws_.size() < debugCapacity_) ghostDraws_.push_back(StoredDraw168{ g.count, 1u, m.binFirst + g.firstIndex, 0, id });
            }
            debugCount_[id] = static_cast<std::uint32_t>(ghostDraws_.size()) - debugOut_[id];
        }
        if (!ghostDraws_.empty()) {
            rlUpdateShaderBuffer(debugCommands_, ghostDraws_.data(),
                                 static_cast<unsigned int>(ghostDraws_.size() * sizeof(StoredDraw168)), 0);
            DrawGhostPasses168(ghostProgram_, ghostColorLoc_, [&] {
                rlSetUniformMatrix(ghostVpLoc_, viewProj_);
                rlEnableVertexArray(vao_);
                api.BindBuffer(kIndirectBuffer, debugCommands_);
                for (const std::uint32_t id : decision_.kept) {
                    if (debugCount_[id] == 0) continue;
                    rlSetUniformMatrix(ghostModelLoc_, objects_[id].model);
                    api.MultiDrawElementsIndirect(kTriangles, kUnsignedInt,
                                                  reinterpret_cast<const void*>(kCommandBytes * debugOut_[id]),
                                                  static_cast<GLsizei>(debugCount_[id]), 0);
                }
                api.BindBuffer(kIndirectBuffer, 0);
                rlDisableVertexArray();
            });
        }

        // The kept object nearest the screen centre (in front of the eye): its glyph and its label.
        worldRigs_.clear();
        for (const std::uint32_t id : decision_.kept) {
            const scene::SceneObject& o = objects_[id];
            worldRigs_.push_back(Vector3Transform(tables_.meshes[o.mesh].rig, o.model));
        }
        std::size_t pick = 0;
        if (!NearestToCentre168(viewProj_, worldRigs_, pick)) return;
        const std::uint32_t nearest = decision_.kept[pick];
        const scene::SceneObject& o = objects_[nearest];
        const GpuBinMesh174& m = tables_.meshes[o.mesh];
        const std::uint32_t key = decision_.keys[nearest];
        lines_.clear();
        AppendCellGlyph168(lines_, o.model, m.rig, m.unit, key);
        DrawDebugLines168(lines_, viewProj_);
        Vector2 at{};
        if (ScreenOfWorld168(viewProj_, Vector3Transform(m.rig, o.model), at)) {
            const std::string text = "cell " + std::to_string(key / kStoredBands168) + ", band " +
                                     std::to_string(key % kStoredBands168) + ", row " + std::to_string(key) + ": keeps " +
                                     std::to_string(m.rowGroups[key]) + " of " + std::to_string(m.groups) + " groups";
            DrawDebugLabel168(at, text);
        }
        rlEnableDepthTest();
        rlEnableDepthMask();
        rlEnableBackfaceCulling();
        rlEnableColorBlend();
        rlSetBlendMode(RL_BLEND_ALPHA);
    }


    StoredTableSet168 set_;
    GpuBinTables174 tables_;
    std::vector<scene::SceneObject> objects_;
    GpuBinDecision174 decision_;
    std::size_t worstCommands_ = 0;
    std::size_t extraBytes_ = 0;
    Matrix viewProj_{};
    Vector3 eye_{};
    FrameStats stats_{};
    render::gl::GpuTimer timer_;

    unsigned int computeShader_ = 0, computeProgram_ = 0, drawProgram_ = 0;
    unsigned int vao_ = 0, positionVbo_ = 0, ebo_ = 0;
    unsigned int cones_ = 0, entries_ = 0, records_ = 0, commands_ = 0;
    int recCountLoc_ = -1, itemCountLoc_ = -1, vpLoc_ = -1, modelLoc_ = -1, tintLoc_ = -1, eyeLoc_ = -1;
    bool loaded_ = false;

    // DEBUG VIEW (key G): the GPU parts are made on the first frame it is on; never timed.
    bool debugOn_ = false;
    unsigned int ghostProgram_ = 0, debugCommands_ = 0;
    int ghostVpLoc_ = -1, ghostModelLoc_ = -1, ghostColorLoc_ = -1;
    std::vector<Vector3> worldRigs_;
    std::size_t debugCapacity_ = 0;            ///< ghost commands the buffer holds
    std::vector<std::uint32_t> debugOut_;      ///< per object: its first ghost command
    std::vector<std::uint32_t> debugCount_;    ///< per object: its ghost commands
    std::vector<StoredDraw168> ghostDraws_;
    std::vector<StoredRun168> visibleRuns_, drawnRuns_, gaps_;
    std::vector<DebugLine168> lines_;
};

} // namespace

std::unique_ptr<SceneFeature> MakeGpuBins174() { return std::make_unique<GpuBinsFeature174>(); }

} // namespace nosp::features
