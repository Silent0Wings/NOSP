// Idea 213's mixed scenes as a runnable scene core (the record is winning_ideas/213_batched_cache_mixed_scenes/).
// Idea 213 re-times idea 212's batched shared hide-mask cache on MIXED scenes: one scene holds copies of nine different meshes,
// each copy keeps its own mesh, and every mesh has its own cache. The recorded verdict is PASS (2 of 2 sizes; GRADUATION.md
// of the winner; the winner's generated card says "Not run", so the two disagree, and the report says so). This core has no
// window or drawing code; the feature file (written separately from this header) owns the window, the keys and the timers.
//
// Scene description (the same way idea 213's scene generator writes it, read only):
//   playground/_output/209_many_copies_shared_cache_timed/full/02_scenes/S160_mixed/S160_mixed.scene.txt   (160 copies, idea 166's stored
//       S160 layout; read here, pinned by its sha256)
//   playground/_output/213_batched_cache_mixed_scenes/full/02_scenes/S640_mixed/S640_mixed.scene.txt        (640 copies, idea 166's layout
//       with seed 20261127; its header line says so; pinned by its sha256 from the winner's SKIPPED.sha256)
// Each file is the scene format of scene::ReadSceneFile: "mesh K PATH  # sha256 H" lines, then "obj K m00..m33 wmin wmax" lines
// (which mesh a copy uses, its row-major transform and its world box). Idea 166's layout code is Python and is not re-run here.
//
// The copies are split by mesh: one SharedBatchCache212 per mesh (idea 212's cache, unchanged) holds that mesh's copies. Idea 213
// found two faults of ideas 209 to 212 on mixed scenes and the core keeps both fixed by design:
//   Fix A (a buffer of the wrong size, in the tool's shared arm): every mesh has its own cache and its own GL store, sized for its
//         own part count, so no GL buffer is ever reused across meshes (idea 213's tool reuses a freed pair only for the same part count).
//   Fix B (one table for all meshes, in the replay): every mesh has its own key table, so two meshes at the same relative view never
//         share an answer (idea 213's timed_core.py keeps one table per mesh; a toy test there gives two entries).
// Each mesh's cache issues its own batched network call per frame when it has misses, so a frame with misses on k meshes makes k
// batched calls (idea 213: "one dispatch per mesh among the misses").
//
// Load sets up the nine caches through SharedBatchCache212::LoadCopySet, one set of copies per mesh, with each mesh's network
// (winner 213's pins). The CPU side has no per-copy part count: the visible parts per copy are decided on the GPU (the cull's
// list of each answer), so this core reports kept copies per copy and the counters, not parts per copy.
#pragma once

#include "nosp/Core.hpp"
#include "nosp/features/SceneFeature.hpp" // ProgressFn
#include "nosp/features/SharedBatchCache212.hpp"
#include "nosp/scene/WinnerScene.hpp"

#include <array>
#include <cstddef>
#include <cstdint>
#include <string>
#include <vector>

namespace nosp::features {

class MixedScenes213 {
public:
    static constexpr std::size_t kMeshes = 9;           ///< meshes of a mixed scene (idea 213's nine meshes of idea 166's pool)
    static constexpr std::uint32_t kSeed160 = 0;        ///< 160 copies: idea 166's stored S160 layout (no seed; pass 0)
    static constexpr std::uint32_t kSeed640 = 20261127; ///< 640 copies: idea 166's layout with this seed (configs: layout_seed_640_mixed)

    /// The counters of one frame: the sums over the nine meshes' caches (the winner's BatchCounts) and the batched calls.
    struct Counts {
        std::uint64_t kept = 0;     ///< copies kept by the frustum test (all meshes)
        std::uint64_t hits = 0;     ///< kept copies whose eye used a held or stored answer
        std::uint64_t heldHits = 0; ///< hits from the copy's own held answer
        std::uint64_t misses = 0;   ///< kept copies that missed (a candidate for an answer)
        std::uint64_t answers = 0;  ///< answers issued this frame (at most SharedBatchCache212::kBudget per mesh)
        std::uint64_t served = 0;   ///< misses served by an answer issued this frame
        std::uint64_t whole = 0;    ///< copies drawn whole (no answer covers their eye)
        std::uint64_t batchedCalls = 0; ///< meshes that issued at least one answer this frame: one batched network call each
    };

    /// Draw counts: groups and triangles (as SharedBatchCache212::Live; summed over the meshes).
    using Live = SharedBatchCache212::Live;

    MixedScenes213();
    ~MixedScenes213() = default;
    MixedScenes213(const MixedScenes213&) = delete;
    MixedScenes213& operator=(const MixedScenes213&) = delete;

    /// Reads the mixed scene of \p copies copies (160 or 640) laid out with \p seed (kSeed160 for 160, kSeed640 for 640), checks
    /// \p meshNames (the nine mesh names, the stems of the scene's mesh files, in the scene's mesh order), the copy count, the
    /// scene's sha256 pin, and the mesh index of every copy. Then it sets up one SharedBatchCache212 per mesh. False with \p error
    /// naming the first bad input (a missing mesh or network file is named by its path). Needs a window and render::gl::Load.
    /// With a session active for 213: the session's meshes (2 to 9, from 01_collect/meshes.json, each with its idea 212 session's
    /// files) and its scene (02_scenes/S160 or S640) are read instead; \p meshNames and \p seed are then not used.
    [[nodiscard]] bool Load(const std::vector<std::string>& meshNames, std::uint32_t copies, std::uint32_t seed, std::string& error,
                            const ProgressFn& progress);
    /// Releases every mesh's cache and the scene's tables. Safe to call twice.
    void Unload();
    [[nodiscard]] bool Loaded() const noexcept { return loaded_; }
    /// Meshes of the loaded scene: nine for the recorded scenes, 2 to 9 for a session (0 when not loaded).
    [[nodiscard]] std::size_t MeshCount() const noexcept { return meshes_; }

    /// Sets the mode of every mesh's cache (batched cache or per-object frustum baseline).
    void SetMode(SharedBatchCache212::Mode m) noexcept;
    [[nodiscard]] SharedBatchCache212::Mode GetMode() const noexcept { return mode_; }

    /// CPU part of the frame: each mesh's frustum test, lookups and ranked answers (SharedBatchCache212::Decide), then the counters
    /// and the per-copy kept flags. Does nothing when not loaded.
    void Decide(const Camera3D& camera, float aspect);
    /// GPU part of the frame: each mesh's batched dispatch (cache mode) and draws, in mesh order (SharedBatchCache212::Submit).
    void Submit();
    /// The baseline arm: every copy kept by the last Decide drawn whole, mesh by mesh (SharedBatchCache212::SubmitWhole). The caller
    /// times it. Returns the groups and triangles drawn.
    [[nodiscard]] Live SubmitWhole();
    /// The draw counts of the frame read back kFrameLag frames ago, summed over the meshes (SharedBatchCache212::ReadBackLagged).
    [[nodiscard]] Live ReadBackLagged();

    /// The counters of the last Decide.
    [[nodiscard]] const Counts& LastCounts() const noexcept { return counts_; }
    /// Copies of the scene (160 or 640; 0 when not loaded).
    [[nodiscard]] std::size_t CopyCount() const noexcept { return copyMesh_.size(); }
    /// The mesh index (0 to kMeshes - 1) of copy \p copy (scene file order); 0 for a copy out of range.
    [[nodiscard]] std::uint32_t CopyMesh(std::size_t copy) const noexcept;
    /// True when copy \p copy was kept by the last Decide (inside the frustum); false for a copy out of range.
    [[nodiscard]] bool CopyKept(std::size_t copy) const noexcept;
    /// Copies of mesh \p mesh in the scene (0 for a mesh out of range).
    [[nodiscard]] std::size_t MeshCopyCount(std::size_t mesh) const noexcept;
    /// The name of mesh \p mesh as given to Load ("" for a mesh out of range or before Load).
    [[nodiscard]] const std::string& MeshName(std::size_t mesh) const noexcept;
    /// Mesh \p mesh's cache (its counters, store and table; for the panel's per-mesh rows).
    [[nodiscard]] const SharedBatchCache212& Cache(std::size_t mesh) const noexcept { return caches_[mesh]; }
    /// Bytes kept beyond the scene: the sum of the nine caches' extra bytes.
    [[nodiscard]] std::size_t ExtraBytes() const noexcept;

private:
    /// The session branch of Load: throws std::runtime_error with the first bad input (named by its path).
    void LoadSession(bool big, const ProgressFn& progress);

    bool loaded_ = false;
    std::size_t meshes_ = 0;                             ///< meshes of the loaded scene (kMeshes, or the session's count)
    SharedBatchCache212::Mode mode_ = SharedBatchCache212::Mode::Cache;
    Counts counts_;
    std::array<SharedBatchCache212, kMeshes> caches_;
    std::array<std::string, kMeshes> names_;
    std::vector<std::uint32_t> copyMesh_;                  ///< per copy: its mesh index
    std::array<std::vector<std::uint32_t>, kMeshes> globalOf_; ///< per mesh: the scene copy of each of its local copies
    std::vector<std::uint8_t> keptFlag_;                   ///< per copy: kept by the last Decide
};

} // namespace nosp::features
