// Winner 145 / 147 inputs for the one-mesh feature (batch 2, unit U6), read only:
//   the nine tier meshes: idea 95's merged OBJs (the same nine as the stored tables of winner 168), grouped at max 64;
//   the tables: idea 132's bucket answers for 288 keys, seed 1337 (the stored tables of winner 168, LoadStoredTableSet168);
//   the path: the 108 held-out far cap views (idea 132's view rows, the same rows on all nine meshes), each mesh's
//     poses from idea 95's costs stage (eye, target, up, fovy);
//   the bins of 147: built here from each mesh's groups (6 normal bins, open triangles always drawn).
// Nothing here draws. A missing input is an error with its path.
#pragma once

#include "nosp/Core.hpp"
#include "nosp/features/MeshBins147.hpp"
#include "nosp/features/SceneFeature.hpp" // ProgressFn
#include "nosp/features/StoredTable168Io.hpp"
#include "nosp/scene/WinnerScene.hpp"

#include <cstddef>
#include <cstdint>
#include <string>
#include <vector>

namespace nosp::features {

inline constexpr std::size_t kMeshCount145 = 9;   ///< idea 96's nine merged meshes (three per tier)
inline constexpr std::size_t kViewCount145 = 108; ///< the held-out far cap views of the winner's full run
inline constexpr const char* kMeshDir145 = "playground/_output/95_occlusion_mesh_size_tiers/full/04_merge";
inline constexpr const char* kPoseDir145 = "playground/_output/95_occlusion_mesh_size_tiers/full/05_costs";
inline constexpr const char* kViewRows145 =
    "playground/_output/132_bucket_answer_table/full/08_measure/idea100__T100k_1__seed1337/host_tool/timed/view_rows.txt";
/// Winner 145's and 147's own per-view answers (the same table arm, seed 1337), used by the same-answers check.
inline constexpr const char* kWinnerMasks145 = "playground/_output/145_table_vs_live_occlusion/full/03_masks";

/// One mesh of the set: its name, tier, views (camera path), bins (147) and totals.
struct MeshCase145 {
    std::string name;  ///< "T100k_1"
    std::string tier;  ///< "T100k"
    std::vector<Camera3D> views; ///< kViewCount145 cameras of the path
    BinLayout147 bins; ///< 147's layout (built once)
    std::size_t groups = 0;
    std::uint64_t triangles = 0;
    std::uint32_t maxRuns = 0; ///< the most runs any table row has (145's command capacity)
};

/// The whole set: the nine meshes (grouped), their stored tables, and the cases.
struct MeshTableSet145 {
    scene::WinnerScene scene;  ///< the nine grouped meshes; file.meshPaths in table order
    StoredTableSet168 tables;  ///< per mesh: rows as runs (the 168 table arm, seed 1337)
    std::vector<MeshCase145> meshes;
    std::size_t bytes = 0;     ///< CPU bytes of the tables, runs, bins and paths (as allocated)
};

/// Loads the set (sequentially; \p progress may be empty). False with \p error naming the failing input.
[[nodiscard]] bool LoadMeshTableSet145(MeshTableSet145& out, std::string& error, const ProgressFn& progress);

/// The table key of an eye for a mesh at the identity transform (the eye relative to the rig, in units of R): the
/// key rule of winner 168's table arm. \p beyond is set when the eye is beyond the last distance band.
[[nodiscard]] std::uint32_t KeyOfEye145(const StoredMesh168& m, Vector3 eye, bool& beyond);

/// The same-answers check (CPU only): for each of the nine meshes and all 108 views, the table's row for the view's eye
/// against winner 145's recorded answer for the same view (its table arm, seed 1337), and for 147's bins on four views per
/// mesh: every triangle of a kept group that faces the eye is among the ranges sent. False with \p report on any difference.
[[nodiscard]] bool CheckMeshTable145Answers(const MeshTableSet145& set, std::string& report);

} // namespace nosp::features
