// Winner 174's bin test tables and the CPU part of its frame (plan_app_runnable_winners.md, step 7): winner 147's normal
// bins inside the kept groups of winner 168's stored rows, decided for every kept object in ONE GPU compute pass.
//
// The winning arm t147_gpu of winning_ideas/174_scene_table_gpu_bins_pass/cpp/src/nosp_x174_scene_table_gpu_bins_pass.cpp:
//   - the table: winner 168's stored rows (StoredTable168Io.hpp, read only, not changed);
//   - the bins of each mesh (BuildBinLayout, k = 6 normal bins by the dominant axis; a group's triangles in its bins in
//     bin order, then its always-drawn tail; open components and degenerate triangles go to the tail): built once at load
//     from the scene's grouped mesh (the same groups and welding as the winners' BuildMesh);
//   - per frame: the frustum test, each kept object's key and row (168's rule), one 32-byte record per kept object with a
//     row entry; the GPU pass (misc.glsl BINS_COMP, in Feature174GpuBins.cpp) writes one indirect command per row entry,
//     count 0 when the bin is back-facing for the eye; then the draws.
// Nothing here draws or needs a GL context. The check (CheckGpuBinAnswers174) is CPU only.
#pragma once

#include "nosp/Core.hpp"
#include "nosp/features/StoredTable168Io.hpp"
#include "nosp/math/Frustum.hpp"
#include "nosp/scene/WinnerScene.hpp"

#include <cstddef>
#include <cstdint>
#include <span>
#include <string>
#include <vector>

namespace nosp::features {

/// Items (row entries) one dispatch holds: the shader's x size is 64 per group and at most 65535 groups.
inline constexpr std::uint32_t kGpuBinsDispatchLimit174 = 64u * 65535u;

/// One row entry: a bin, or the tail, of one kept group. Five uints, the shader's struct Entry (20 bytes).
struct GpuBinEntry174 {
    std::uint32_t first = 0; ///< first index in the shared binned index buffer
    std::uint32_t count = 0; ///< index count (3 per triangle)
    std::uint32_t bin = 0;   ///< cone of the bin, relative to the mesh's cone block (groups first, then bins)
    std::uint32_t group = 0; ///< cone of the group, relative to the mesh's cone block (= the group's index)
    std::uint32_t flags = 0; ///< 1 = tail (always drawn), 2 = the only bin of its group (no bin test)
};
static_assert(sizeof(GpuBinEntry174) == 20, "the pass reads five uints per entry");

/// One mesh of the scene for the bin test: its cones, its rows' entries and its rig (the key rule of winner 168).
struct GpuBinMesh174 {
    std::uint32_t coneBase = 0;          ///< first cone of the mesh in GpuBinTables174::cones
    std::uint32_t groups = 0;            ///< groups of the mesh
    Vector3 rig{};                       ///< the rig centre in the mesh's frame
    float unit = 1.0f;                   ///< the unit R of the distance scale
    std::vector<std::uint32_t> rowBase;  ///< per key: its first entry in GpuBinTables174::entries
    std::vector<std::uint32_t> rowCount; ///< per key: its entries (0: the row draws no group)
    std::vector<std::uint32_t> rowGroups;   ///< per key: the groups the row lists (before the bin test)
    std::vector<std::uint64_t> rowTriangles; ///< per key: the triangles the row lists (before the bin test)
    std::uint32_t maxRowCount = 0;       ///< the largest rowCount over the keys
    std::uint32_t binFirst = 0;          ///< the mesh's first index in GpuBinTables174::binIndices (all its triangles)
    std::uint32_t binCount = 0;          ///< the mesh's indices there (3 per triangle)
};

/// The bin test's tables for a scene: built once at load, read only afterwards.
struct GpuBinTables174 {
    std::vector<float> cones;                ///< 12 floats per cone: centre, radius; axis, cos; sin, 0, 0, 0
    std::vector<GpuBinEntry174> entries;     ///< the rows' entries, mesh by mesh, key by key
    std::vector<std::uint32_t> binIndices;   ///< the binned index buffer: 3 absolute vertex ids per triangle, mesh by mesh
    std::vector<GpuBinMesh174> meshes;       ///< per mesh of the scene (mesh k uses table k of the mesh table)
    std::size_t bins = 0;                    ///< non-empty bins over the meshes
    /// Worst case of one frame's commands: every object at its mesh's largest row.
    [[nodiscard]] std::size_t WorstCommands(std::span<const scene::SceneObject> objects) const noexcept;
};

/// Builds the tables from the scene, its grouped meshes and winner 168's stored rows (\p set, from LoadStoredTableSet168).
/// Topology and the normal bins are computed here (about the load time of the meshes). False with \p error on a failure.
[[nodiscard]] bool BuildGpuBinTables174(const scene::WinnerScene& scene, const StoredTableSet168& set,
                                        GpuBinTables174& out, std::string& error);

/// One kept object's record for the pass (32 bytes, the shader's struct Rec).
struct GpuBinRecord174 {
    float eye[4] = { 0.0f, 0.0f, 0.0f, 0.0f }; ///< the eye in the object's frame (w unused)
    std::uint32_t tBase = 0;                    ///< its row's first entry
    std::uint32_t count = 0;                    ///< its row's entries
    std::uint32_t outBase = 0;                  ///< its region's first command
    std::uint32_t coneBase = 0;                 ///< the cones of its mesh
};
static_assert(sizeof(GpuBinRecord174) == 32, "the pass reads 32-byte records");

/// DEBUG VIEW (CPU, never timed): the ranges of the binned indices the pass draws for object \p o, seen from \p eye
/// (the same bin test as the pass), sorted by first index; \p visible is cleared first. Empty for an object with no row entries.
void DebugVisibleRanges174(const GpuBinTables174& t, const scene::SceneObject& o, Vector3 eye, std::vector<StoredRun168>& visible);

/// The decision of one frame (vectors keep their capacity between frames).
struct GpuBinDecision174 {
    std::vector<std::uint32_t> kept;        ///< frustum-kept objects, ascending
    std::vector<std::uint32_t> keys;        ///< per object of the scene (valid for the kept ones)
    std::vector<GpuBinRecord174> records;   ///< per kept object with entries, in object order
    std::vector<std::uint32_t> outBase;     ///< per object: its region's first command (valid when count > 0)
    std::vector<std::uint32_t> count;       ///< per object: its entries (0: none)
    std::uint32_t items = 0;                ///< commands the pass writes this frame
    std::size_t groupsListed = 0;           ///< groups the kept objects' rows list (before the bin test)
    std::uint64_t trianglesListed = 0;      ///< triangles the rows list (before the bin test)
    std::uint64_t beyondLastBand = 0;       ///< kept objects whose eye is beyond 8 R
};

/// CPU part of one frame: the frustum test, then per kept object its eye in its own frame, its key and its row's entries.
/// The pass decides the bins (the GPU side); nothing here reads a bin.
void DecideGpuBins174(const GpuBinTables174& t, std::span<const scene::SceneObject> objects,
                      const math::Frustum& frustum, Vector3 eye, GpuBinDecision174& out);

/// The same-answers check (CPU only) for camera frames of a path: per frame, the kept set and keys against an independent
/// reference, and per kept object and group the index counts the pass draws against winner 174's host bin test (its
/// BuildBinRanges: a back group its tail, a front group all of it, a mixed group each bin not back-facing plus its tail),
/// with the pass's rule (the same float32 operations as the shader). False with \p report when any count differs.
[[nodiscard]] bool CheckGpuBinAnswers174(const scene::WinnerScene& scene, const StoredTableSet168& set,
                                         const GpuBinTables174& t, const std::vector<scene::PathFrame>& path,
                                         std::span<const std::size_t> frames, std::string& report);

} // namespace nosp::features
