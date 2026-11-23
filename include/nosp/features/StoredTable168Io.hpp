// Winner 168's stored tables, read only (plan_app_runnable_winners.md, step 3). Shared by winner 174, which
// reads the same tables, so the tables part draws nothing and needs no GL context (the debug view's helpers at the
// end draw with rlgl, and only when the owner turns the debug view on).
//
// The table arm t145 of winner 168 (winning_ideas/168_scene_stored_tables/cpp/src/nosp_x168_scene_stored_tables.cpp,
// lines ~1035-1120 and ~1749-1789): each mesh has one stored table per seed, idea 132's answers for 288 keys
// (96 cube cells of the view direction in the object's own frame x 3 distance bands). The table file:
//   int32 magic 'T168' (0x38363154), int32 K = 288, int32 G = the mesh's group count,
//   uint8 rows[K * G] (1 = draw the group), uint8 constant[G] (not used by a key; read and checked).
// A kept object looks up its key's row; the row's kept groups are drawn as merged runs of the mesh's index buffer.
//
// The inputs (repo-relative, read only; winner 168's outputs for seed 1337):
//   playground/_output/168_scene_stored_tables/full/01_source/meshes_seed1337.txt  the mesh table (rig, unit, table)
//   playground/_output/168_scene_stored_tables/full/01_source/tables/T*_seed1337.tbl  the tables
//   playground/_output/168_scene_stored_tables/full/02_tool/table_checks/  the winner's own table check outputs
// A missing or wrong input is an error (no stand-in).
#pragma once

#include "nosp/Core.hpp"
#include "nosp/math/Frustum.hpp"
#include "nosp/scene/WinnerScene.hpp"

#include <cstddef>
#include <cstdint>
#include <functional>
#include <span>
#include <string>
#include <vector>

namespace nosp::features {

inline constexpr std::uint32_t kStoredKeys168 = 288;          ///< 96 cube cells x 3 distance bands
inline constexpr int kStoredCellsPerSide168 = 4;               ///< 4 x 4 cells per cube face
inline constexpr int kStoredShells168 = 6;                     ///< the distance scales 0.4 .. 8 R
inline constexpr int kStoredBands168 = 3;                      ///< bands 0, 1, 2
inline constexpr std::uint32_t kStoredSeed168 = 1337;          ///< the seed the feature runs (winner 168's check seed)
inline constexpr const char* kStoredMeshTable168 =
    "playground/_output/168_scene_stored_tables/full/01_source/meshes_seed1337.txt";
inline constexpr const char* kStoredTableDir168 = "playground/_output/168_scene_stored_tables/full/01_source/tables";
inline constexpr const char* kStoredCheckDir168 = "playground/_output/168_scene_stored_tables/full/02_tool/table_checks";

/// One stored table: keys x groups answers (1 = draw the group).
struct StoredTable168 {
    std::uint32_t keys = 0;
    std::uint32_t groups = 0;
    std::vector<std::uint8_t> rows;     ///< keys x groups, row-major
    std::vector<std::uint8_t> constant; ///< groups
    [[nodiscard]] const std::uint8_t* Row(std::uint32_t key) const noexcept {
        return rows.data() + static_cast<std::size_t>(key) * groups;
    }
};

/// Reads one table file (resolved with render::ResolveAssetPath). False with \p error on a missing or bad file.
[[nodiscard]] bool ReadStoredTable168(const std::string& relativePath, StoredTable168& out, std::string& error);

/// One line of the mesh table: index, mesh file, max group, rig centre, unit radius, table file.
struct StoredMeshSpec168 {
    std::string meshName;  ///< the mesh file's name without folder, e.g. "T100k_1.obj"
    std::uint32_t maxGroup = 64;
    Vector3 rig{};         ///< the rig centre in the mesh's own frame
    float unit = 1.0f;     ///< the unit R of the distance scale
    std::string tableFile; ///< repo-relative table file (kStoredTableDir168 + the file's name)
};

/// Reads the mesh table of a seed (indices 0, 1, 2 ... in order). False with \p error when missing or malformed.
[[nodiscard]] bool ReadStoredMeshTable168(const std::string& relativePath, std::vector<StoredMeshSpec168>& out,
                                          std::string& error);

// ---- the key of an eye (winner 168's TableCell / TableShellOfRatio / TableKey / EyeKey) -----------------------------

/// Idea 65's cell (0..23) of a direction, 4 x 4 per face, the dominant axis first (ties go to x, then y).
[[nodiscard]] int StoredCell168(double x, double y, double z) noexcept;
/// The shell (0..5) of a distance in units of R: the nearest of the scales 0.4, 0.6, 1, 2, 4, 8 (linear, ties low).
[[nodiscard]] int StoredShellOfRatio168(double ratio); ///< throws on a non-finite or negative ratio
/// The key of a direction with its shell: cell x 3 + band of the shell (bands 0, 1, 2, 2, 2, 2).
[[nodiscard]] std::uint32_t StoredKeyOfShell168(double x, double y, double z, int shell) noexcept;
/// The key of the eye relative to the rig centre (in the mesh's frame), with the unit R. \p beyondLastBand is set
/// when the distance is beyond the last scale (8 R): such a lookup is served by the outermost band (counted).
[[nodiscard]] std::uint32_t StoredKeyOfEye168(const double rel[3], double unit, bool& beyondLastBand);

// ---- the tables of a scene, with each row as draw runs --------------------------------------------------------------

/// A run of consecutive kept groups of one mesh: first index (in the mesh's own index buffer) and index count.
struct StoredRun168 {
    std::uint32_t firstIndex = 0;
    std::uint32_t count = 0;
};

/// One mesh of the scene: its table, its rig, and every row as runs (built once at load).
struct StoredMesh168 {
    StoredMeshSpec168 spec;
    StoredTable168 table;
    std::uint32_t indexFirst = 0;   ///< the mesh's first index in the scene's shared index buffer
    std::int32_t baseVertex = 0;    ///< the mesh's first vertex in the scene's shared vertex buffer
    std::vector<std::uint32_t> rowRunBegin; ///< per key (+1 end): its runs in \c runs
    std::vector<StoredRun168> runs;         ///< all rows' runs; the index is in the mesh's own index units
    std::vector<std::uint32_t> rowGroups;   ///< per key: the groups it draws
    std::vector<std::uint64_t> rowTriangles; ///< per key: the triangles it draws
};

/// The tables of every mesh of a scene (mesh k of the scene file uses table k of the mesh table).
struct StoredTableSet168 {
    std::vector<StoredMesh168> meshes;
    std::size_t indexCount = 0;  ///< the scene's shared index buffer, as the plain pipeline lays it out
    std::size_t vertexCount = 0; ///< the scene's shared vertex buffer (vertices)
};

/// Reads the mesh table \p meshTableFile and every table it names, checks each against the scene (mesh name, group
/// count, 288 keys, rows of 0 and 1), and builds the runs of every row. False with \p error naming the failing input.
[[nodiscard]] bool LoadStoredTableSet168(const scene::WinnerScene& scene, const std::string& meshTableFile,
                                         StoredTableSet168& out, std::string& error);

/// The same from mesh specs already in hand (interactive mode, item 260: a session's one mesh and its own table file; the
/// spec's tableFile is read as it is, an absolute path included).
[[nodiscard]] bool LoadStoredTableSetOf168(const scene::WinnerScene& scene, const std::vector<StoredMeshSpec168>& specs,
                                           StoredTableSet168& out, std::string& error);

/// One draw of a decided frame: a run of an object's row. The layout is GL's DrawElementsIndirectCommand (20 bytes), so
/// a frame's draws go to the GPU as they are; baseInstance is the object's id (its model matrix is the instance).
struct StoredDraw168 {
    std::uint32_t count = 0;
    std::uint32_t instanceCount = 1;
    std::uint32_t firstIndex = 0; ///< in the scene's shared index buffer
    std::int32_t baseVertex = 0;
    std::uint32_t object = 0;     ///< baseInstance
};
static_assert(sizeof(StoredDraw168) == 20, "StoredDraw168 is GL's indirect command");

/// The decision of one frame (kept vectors keep their capacity between frames).
struct StoredDecision168 {
    std::vector<std::uint32_t> kept;  ///< frustum-kept objects, ascending
    std::vector<std::uint32_t> keys;  ///< per object of the scene (valid for the kept ones)
    std::vector<StoredDraw168> draws; ///< per kept object: its row's runs, in object order
    std::size_t groups = 0;           ///< groups drawn
    std::uint64_t triangles = 0;      ///< triangles drawn
    std::uint64_t beyondLastBand = 0; ///< kept objects whose eye is beyond 8 R
};

/// CPU part of winner 168's table arm for one frame: the frustum test (per object, the plain pipeline's test), then for
/// each kept object its eye in its own frame (R^T (eye - t)), its key relative to its mesh's rig, and its row's runs.
void DecideStored168(const StoredTableSet168& set, std::span<const scene::SceneObject> objects,
                     const math::Frustum& frustum, Vector3 eye, StoredDecision168& out);

// ---- debug view (owner, 2026-11-21; key G): what the features draw on top of the picture, never timed ---------------
// The features draw their ghosts (the parts the table skips) with their own shaders; the helpers below are the shared
// parts: the cell glyph, the complement of a draw list, the lines and the label (rlgl, after the normal picture).

/// Ghost fragment: one colour from the uniform uColor (the vertex shaders of the features are unchanged).
inline constexpr const char* kGhostFragment168 = R"(#version 430
uniform vec4 uColor;
out vec4 fragColor;
void main() {
    fragColor = uColor;
}
)";

/// Draws the ghosts in two passes with the same shader and state: a translucent magenta fill, then light-blue wire edges.
/// \p program is the ghost shader (its uniform \p colorLoc is set per pass); \p draw issues the draws (its own uniforms,
/// vertex array and command buffer). Leaves the state Submit leaves (blending on, depth mask and culling on).
void DrawGhostPasses168(unsigned int program, int colorLoc, const std::function<void()>& draw);

/// The index of the point nearest the centre of the bound target among those in front of the eye, preferring points below
/// the top band where the debug panel sits (when there are any there). False when no point is in front of the eye.
[[nodiscard]] bool NearestToCentre168(const Matrix& viewProj, std::span<const Vector3> points, std::size_t& index) noexcept;

/// The unit direction of the centre of each of the 96 cells (index = StoredCell168), in the mesh's own frame.
[[nodiscard]] const std::vector<Vector3>& StoredCellCentres168();

/// The index ranges of [0, total) that the sorted, non-overlapping \p drawn ranges leave out (into \p gaps, cleared first).
void ComplementRanges168(std::uint32_t total, std::span<const StoredRun168> drawn, std::vector<StoredRun168>& gaps);

/// One debug line: two world points and a colour (rgba).
struct DebugLine168 {
    Vector3 a{};
    Vector3 b{};
    Color color{};
};

/// The cell glyph of an object: its 96 cells x 3 distance bands as small crosses on three shells around the rig (in the
/// mesh's frame, scale \p unit; band 0 innermost), the shells as faint circles, the cell and band of \p key lit in yellow
/// with a line from the rig to it. The points go through \p model into the world.
void AppendCellGlyph168(std::vector<DebugLine168>& lines, const Matrix& model, Vector3 rig, float unit, std::uint32_t key);

/// Screen pixels (top-left origin, of the bound viewport) of a world point under \p viewProj; false when it is behind the eye.
[[nodiscard]] bool ScreenOfWorld168(const Matrix& viewProj, Vector3 p, Vector2& out) noexcept;

/// Draws the lines over the bound target with \p viewProj: the depth test off, alpha blending on, and the projection and
/// modelview matrices restored afterwards (the caller restores its own state).
void DrawDebugLines168(std::span<const DebugLine168> lines, const Matrix& viewProj);

/// A one-line label at \p at (pixels, top-left origin) on a dark strip, yellow text (the depth test off).
void DrawDebugLabel168(Vector2 at, const std::string& text);

// ---- checks (CPU only; the app does not run them) ----------------------------------------------------------------

/// Winner 168's own table check outputs for seed 1337 (02_tool/table_checks: per view its key and its row, from the
/// winner's table self-check): the key rule and the reader are compared with them. False with \p report on a difference.
[[nodiscard]] bool CheckStoredTablesAgainstWinner168(const StoredTableSet168& set, std::string& report);

/// The same-answers check for camera frames of a path (S40 mix_1 frames 0, 100, 200, 300 in the report): per frame the
/// kept set, the keys, the row's runs and the drawn groups, against an independent reference (the object's eye through
/// the inverse of its model matrix, and winner 168's box test on the planes of the frame). False with \p report when
/// any count differs.
[[nodiscard]] bool CheckStoredAnswers168(const scene::WinnerScene& scene, const StoredTableSet168& set,
                                         const std::vector<scene::PathFrame>& path, std::span<const std::size_t> frames,
                                         std::string& report);

} // namespace nosp::features
