// Winner 169's sun table and sun shadow pass as engine code (plan_app_runnable_winners.md, step 5). Shared by the
// feature 169 (Feature169SunShadowTable.cpp) and by feature 175, which reuses this sun pass (its camera pass is 171's).
//
// Only the winner's t_sun arm is ported, for a FIXED sun:
//   per object: the sun direction in the object's frame (R^T d) -> its octahedral cell (16 x 16 = 256 cells) -> the
//   object's mesh's stored row for that cell (one byte per group: 1 = the group casts into the sun map) -> the row's
//   kept groups as indirect draw commands (one command per run of consecutive kept groups, as the winner's
//   BuildSunCommands) -> drawn into a 4096 x 4096 depth-only orthographic sun map (the winner's DecideSunFrame and
//   SubmitSunFrame). Every object casts, whatever the camera sees: the caster list does not depend on the camera.
//
// Winner (read only): winning_ideas/169_scene_shadow_tables/cpp/src/nosp_x169_scene_shadow_tables.cpp
//   OctaCell ~1440, FrameOf ~1228, SunDirAt ~1708, BuildSunCommands ~1899, DecideSunFrame ~2015, SubmitSunFrame ~2052.
// The sun tables: playground/_output/169_scene_shadow_tables/tables/*.sun.bin (nine files, X169SUN1, read only,
// sha256-pinned in the .cpp). The meshes are the scene's own (scene::LoadWinnerScene, max group 64).
#pragma once

#include "nosp/Core.hpp"
#include "nosp/features/SceneFeature.hpp" // ProgressFn
#include "nosp/render/gl/GlApi.hpp"
#include "nosp/scene/WinnerScene.hpp"

#include <array>
#include <cstddef>
#include <cstdint>
#include <functional>
#include <string>
#include <vector>

namespace nosp::features::sun169 {

inline constexpr int kOctaSide = 16; ///< cells per side; a row has kOctaSide^2 = 256 cells
inline constexpr int kOctaCells = kOctaSide * kOctaSide;
inline constexpr int kShadowRes = 4096;       ///< the sun map, texels per side
inline constexpr float kShadowBias = 0.0010f; ///< constant depth bias, in depth-buffer units (untuned)
/// Seed 1337's sun (the winner's default sun; configs/scene_shadow_tables.json, sun_seed_dirs): azimuth from +z
/// towards +x and elevation above the x-z plane, degrees.
inline constexpr double kDefaultSunAzDeg = 222.3910;
inline constexpr double kDefaultSunElDeg = 51.3306;

/// Column-major 4 x 4 matrix, as GL reads it (the winner's M4): element (row r, column c) is m[4 * c + r].
using Mat4 = std::array<float, 16>;

/// The unit direction towards the sun of azimuth and elevation in degrees (the winner's SunDirAt).
[[nodiscard]] Vector3 SunDirAt(double azDeg, double elDeg) noexcept;
/// The octahedral cell (0 .. 255, row-major: iv * 16 + iu) of a direction (the winner's OctaCell).
[[nodiscard]] int OctaCell(Vector3 dir) noexcept;
/// A world direction in an object's frame: R^T d for the rotation part of the model (no translation).
[[nodiscard]] Vector3 ObjectDirOf(const Mat4& model, Vector3 dir) noexcept;
/// raylib's Matrix (named fields, column-major: m_i is element i of the GL array) to and from Mat4.
[[nodiscard]] Mat4 ToMat4(const Matrix& m) noexcept;
[[nodiscard]] Matrix ToMatrix(const Mat4& a) noexcept;
[[nodiscard]] Mat4 Multiply(const Mat4& a, const Mat4& b) noexcept;

/// The orthographic sun frame of the scene's box seen along \p towardsSun (the winner's FrameOf).
struct SunFrame {
    Mat4 vp{};      ///< sun view-projection: world to the sun's clip space, x, y, z in [-1, 1]
    float side = 0; ///< side of the square the box covers, world units
};
[[nodiscard]] SunFrame SunFrameOf(Vector3 towardsSun, Vector3 lo, Vector3 hi) noexcept;

/// One indirect draw command (GL's DrawElementsIndirectCommand, 20 bytes).
struct DrawCommand {
    std::uint32_t count = 0, instanceCount = 1, firstIndex = 0;
    std::int32_t baseVertex = 0;
    std::uint32_t baseInstance = 0;
};

/// One mesh's place in the shared vertex and index buffers.
struct MeshRange {
    std::uint32_t firstIndex = 0, indexCount = 0;
    std::int32_t baseVertex = 0;
};

/// The CPU part of the sun pass: the stored rows of every scene mesh, and the layout of the meshes in the shared buffers.
/// Built by BuildSunRows (no GL, so the checks can run it without a window).
struct SunRowSet {
    std::vector<MeshRange> meshes;            ///< per scene mesh
    std::vector<std::uint32_t> groupBegin;    ///< per mesh (+1 end): its first entry in the group lists below
    std::vector<std::uint32_t> groupFirst;    ///< per group of every mesh: first index, relative to its mesh
    std::vector<std::uint32_t> groupCount;    ///< per group of every mesh: index count
    std::vector<std::uint32_t> rowBase;       ///< per (mesh, cell) = mesh * 256 + cell: first command of the row
    std::vector<std::uint32_t> rowCount;      ///< per (mesh, cell): commands in the row (0 when the row keeps nothing)
    std::vector<std::uint32_t> rowGroups;     ///< per (mesh, cell): groups the row draws
    std::vector<std::uint64_t> rowTris;       ///< per (mesh, cell): triangles the row draws
    std::vector<DrawCommand> commands;        ///< every row's commands, rows in (mesh, cell) order
};

/// Reads the nine sun tables of the scene's meshes (progress per table), checks each against its mesh's groups and its
/// sha256 pin, and builds the rows and the layout. False with \p error on any missing or mismatched input.
[[nodiscard]] bool BuildSunRows(const scene::WinnerScene& scene, SunRowSet& out, std::string& error,
                                const ProgressFn& progress);

/// For each object: the groups its row (at the cell \p cells[k]) draws, decoded from the commands (sorted, ascending).
/// False with \p error when a command does not cover whole groups of its mesh. CPU only.
[[nodiscard]] bool DecodeCasterGroups(const SunRowSet& rows, const scene::WinnerScene& scene,
                                      const std::vector<std::uint32_t>& cells,
                                      std::vector<std::vector<std::uint32_t>>& perObject, std::string& error);

/// The class of the sun pass: the GPU geometry (one vertex buffer and one index buffer for every mesh, groups in order,
/// with each object's model matrix and tint in an instanced buffer, as the plain pipeline), the rows as indirect
/// commands, the sun map (depth only) and its GPU timer.
class SunShadowPass {
public:
    /// Default sun: seed 1337's.
    SunShadowPass();
    ~SunShadowPass();
    SunShadowPass(const SunShadowPass&) = delete;
    SunShadowPass& operator=(const SunShadowPass&) = delete;

    /// BuildSunRows, then the GPU buffers and the sun map. Needs the GL 4.3 helpers and a window.
    [[nodiscard]] bool Load(const scene::WinnerScene& scene, std::string& error, const ProgressFn& progress);
    void Unload();

    /// The direction towards the sun (normalised here). Default: seed 1337's sun.
    void SetTowardsSun(Vector3 towardsSun) noexcept;
    [[nodiscard]] Vector3 TowardsSun() const noexcept { return towardsSun_; }

    /// CPU part: the sun frame, and for every object its cell, its matrix and its row's caster numbers.
    void Decide();
    /// GPU part: clears the sun map and draws every object's row commands, timed with a GPU timer query. Restores the
    /// framebuffer that was bound before (the window, or the GUI's render texture) with its viewport, so the caller can
    /// draw the camera view next.
    void RenderShadowMap();
    /// shadow_all, the winner's baseline: every object drawn whole into a second sun map, timed on its own. The map is
    /// not used for shading. Same sun, same frame as RenderShadowMap; Decide must have run first.
    void RenderBaselineShadowMap();

    [[nodiscard]] bool Loaded() const noexcept { return loaded_; }
    [[nodiscard]] const scene::WinnerScene* Scene() const noexcept { return scene_; }
    [[nodiscard]] const std::vector<scene::SceneObject>& Objects() const noexcept { return objects_; }
    [[nodiscard]] const std::vector<MeshRange>& Meshes() const noexcept { return rows_.meshes; }
    [[nodiscard]] unsigned Vao() const noexcept { return vao_; }
    [[nodiscard]] unsigned DepthTexture() const noexcept { return depthTex_; }
    [[nodiscard]] const Mat4& SunVp() const noexcept { return frame_.vp; }
    [[nodiscard]] const SunRowSet& Rows() const noexcept { return rows_; }
    /// The cell each object looked up in the last Decide.
    [[nodiscard]] const std::vector<std::uint32_t>& CellOfObject() const noexcept { return cell_; }

    struct Stats {
        std::size_t casterGroups = 0;      ///< groups drawn into the sun map (last Decide)
        std::uint64_t casterTriangles = 0; ///< triangles drawn into the sun map (last Decide)
        std::size_t objectsCasting = 0;    ///< objects with at least one caster group (last Decide)
        double decideUs = 0.0;             ///< CPU, steady_clock, the last Decide
        double gpuUs = -1.0;               ///< GPU timer query of the sun pass, a few frames old; negative until ready
    };
    [[nodiscard]] const Stats& CasterStats() const noexcept { return stats_; }
    /// shadow_all's numbers: every group of every object (decided in Decide), and its GPU time after RenderBaselineShadowMap.
    [[nodiscard]] const Stats& BaselineStats() const noexcept { return baseline_; }
    /// The bytes this pass keeps beyond the scene, as allocated: the sun rows and their commands (CPU), the per-object
    /// cells, matrices and whole-mesh commands (CPU), the command buffers and the two sun maps (GPU). The shared geometry
    /// and the object list are not counted (the plain pipeline keeps the same ones).
    [[nodiscard]] std::size_t ExtraBytes() const noexcept;
    /// The scene's box (world units), for the ground plane.
    [[nodiscard]] Vector3 SceneLo() const noexcept { return lo_; }
    [[nodiscard]] Vector3 SceneHi() const noexcept { return hi_; }

private:
    const scene::WinnerScene* scene_ = nullptr;
    std::vector<scene::SceneObject> objects_;
    SunRowSet rows_;
    std::vector<std::uint32_t> cell_; ///< per object, last Decide
    std::vector<Mat4> mvp_;           ///< per object, last Decide: sun view-projection times its model
    SunFrame frame_{};
    Vector3 towardsSun_{};
    Vector3 lo_{}, hi_{};
    Stats stats_{};
    Stats baseline_{};
    render::gl::GpuTimer timer_, baselineTimer_;

    unsigned vao_ = 0, positionVbo_ = 0, instanceVbo_ = 0, ebo_ = 0, commandBuffer_ = 0;
    unsigned depthFbo_ = 0, depthTex_ = 0, depthProgram_ = 0;
    unsigned baselineFbo_ = 0, baselineTex_ = 0, baselineCommands_ = 0;
    std::vector<DrawCommand> objectCommands_; ///< one whole-mesh command per object (shadow_all)
    int mvpLoc_ = -1;
    bool loaded_ = false;
};

// ---- debug view (owner, 2026-11-21; key G): shared by 169, 146 and 175 ------------------------------------------------
// Drawn in Submit after the picture and outside the GPU timer spans. Its lists come from the CPU (the rows and the cells of
// the last Decide), never from a read-back. Warm yellow-orange = the groups the sun table keeps (drawn into the map),
// magenta ghosts = the groups it skips (the look of winner 168's ghosts).
namespace debug {

/// The caller's framebuffer, viewport, the three states the debug draws change, and the matrices. Saved at the start of a
/// Submit, restored at its end.
struct CallerState {
    unsigned fbo = 0;
    int viewport[4] = { 0, 0, 0, 0 };
    bool depthTest = false, cullFace = false, blend = false;
    Matrix projection{}, modelview{};
};
[[nodiscard]] CallerState SaveCaller() noexcept;
void RestoreCaller(const CallerState& saved) noexcept;

/// The colours of a tinted pass: a translucent fill and the wire edges (rgba, 0..1).
struct Tint {
    float fill[4] = { 0, 0, 0, 0 };
    float edge[4] = { 0, 0, 0, 0 };
};
inline constexpr Tint kKeptTint{ { 1.00f, 0.72f, 0.18f, 0.40f }, { 1.00f, 0.86f, 0.30f, 0.95f } }; ///< warm: kept
inline constexpr Tint kSkippedTint{ { 1.00f, 0.35f, 0.85f, 0.45f }, { 0.45f, 0.92f, 1.00f, 0.95f } }; ///< magenta ghost

/// Two passes of one ghost shader (its colour is the uniform \p colorLoc): the translucent fill, then the wire edges. \p draw
/// issues the draws and sets their uniforms. Depth test on, depth writes off; leaves culling and depth writes on.
void DrawTinted(unsigned program, int colorLoc, const Tint& tint, const std::function<void()>& draw);

/// An arrow from \p centre along \p direction (unit or not), \p length long, with \p label at its tip (the 168 label style).
void DrawDirectionArrow(Vector3 centre, Vector3 direction, float length, const Matrix& viewProj, const char* label);

/// The shadow map as an inset of 256 x 256 pixels in the bottom-right corner of the caller's target, with \p label above it.
/// The depth is read with the map's compare mode at 16 levels between \p depthLo and \p depthHi (the depth-buffer range the
/// map's objects occupy: 0 .. 1 for the sun's orthographic map, about 0.9 .. 1 for a perspective light). White = nothing there.
class Inset {
public:
    void Unload();
    void Draw(unsigned depthTexture, const CallerState& caller, const std::string& label, float depthLo, float depthHi);

private:
    unsigned program_ = 0, vao_ = 0, vbo_ = 0;
    int rectLoc_ = -1, rangeLoc_ = -1;
    bool failed_ = false;
};

/// The sun table's casters for the debug view: for each object, the groups its row keeps (warm, as whole-mesh index ranges
/// with its own model matrix) and the gaps the row leaves out (magenta ghosts). Built from the pass's rows on the CPU.
class CasterDebug {
public:
    /// The ghost shader and the two command buffers, sized for every object at its largest row. False when the GPU refuses.
    [[nodiscard]] bool Load(const SunShadowPass& pass);
    void Unload();
    [[nodiscard]] bool Loaded() const noexcept { return program_ != 0; }
    /// Draws the casters of \p objects (ids of the pass's objects) in the view-projection \p viewProj, after the picture.
    void Draw(const SunShadowPass& pass, const std::vector<std::uint32_t>& objects, const Matrix& viewProj);

private:
    unsigned program_ = 0, warmBuffer_ = 0, skipBuffer_ = 0;
    int vpLoc_ = -1, colorLoc_ = -1;
    std::size_t warmCapacity_ = 0, skipCapacity_ = 0;
    std::vector<DrawCommand> warm_, skipped_;
};

} // namespace debug

} // namespace nosp::features::sun169

namespace nosp::features {

/// The baseline numbers (shadow_all) of the 169 feature, when \p feature is it; nullptr for any other feature.
[[nodiscard]] const FrameStats* SunShadowBaselineStats(const SceneFeature& feature);

} // namespace nosp::features
