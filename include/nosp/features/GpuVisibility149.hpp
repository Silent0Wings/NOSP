// Winner 149 (GPU-resident visibility: the network on the GPU, V1 to V4) with its two twins as modes of one
// feature (batch 2, owner 2026-11-21): 160 is V2 at one 2-degree zone, 165 is the onion cache with 4 anchors, a
// 4-degree zone and a ring store. One mesh at a time (the nine tier meshes; the key N cycles them), its own recorded
// camera path (the held-out views of the winner, each walked as a 4-degree sway over 64 frames).
//
// Per frame, on the CPU: the host decision (zone test, cell or anchor lookup, cost choice). On the GPU: the network
// (cull.comp's NET_ALL or V4 program, FP32, weights in a storage buffer) on a miss, then one indirect multi-draw of the
// stored list. Baseline: the whole mesh in one draw, timed in the same frame (OwnBaselineStats).
// Inputs (read only; sha256 checked at Load; a missing or different file is an error, never a stand-in):
//   winning_ideas/149_gpu_resident_visibility/configs/gpu_resident_visibility.json   the OBJ and poses pins
//   winning_ideas/149_gpu_resident_visibility/MANIFEST.sha256                       the network pins (seed 1337)
//   winning_ideas/_output/149_gpu_resident_visibility/full/05_export/<mesh>/seed1337_all.x149net   the networks
//   playground/_output/95_occlusion_mesh_size_tiers/full/04_merge/<mesh>.obj        the meshes
//   playground/_output/95_occlusion_mesh_size_tiers/full/05_costs/<mesh>/poses.csv  the poses of the held-out views
//   playground/_output/149_gpu_resident_visibility/full/03_labels/<mesh>/held_rows.txt  the held-out rows
//   playground/_output/166_real_scene_harness/scene_build/scene_manifest.json      rig centre and unit radius
//   playground/_output/149_gpu_resident_visibility/full/06_guard/<mesh>/seed1337_all_logits.bin  the same-answers check
#pragma once

#include "nosp/Core.hpp"
#include "nosp/features/SceneFeature.hpp" // ProgressFn

#include <array>
#include <cstddef>
#include <cstdint>
#include <memory>
#include <string>

namespace nosp::features {

/// The modes: V1 to V4 as winner 149 ran them; 160 is the V2 mode (its own verdict arm); 165 is the onion cache; 180 is
/// the two-layer onion (TwoLayer180.hpp: V2's layer 1 plus a prefetch for the zone ahead, one lean network pass).
enum class GpuVisMode : int { V1 = 0, V2 = 1, V3 = 2, V4 = 3, Onion165 = 4, TwoLayer180 = 5 };
inline constexpr int kGpuVisModeCount = 6;

/// The two-layer mode's counts since the view started (reset with the caches), for the panel.
struct TwoLayerStats180 {
    std::uint64_t layer1Runs = 0;      ///< layer-1 misses: network runs into the frame's own list
    std::uint64_t v2Misses = 0;        ///< the misses winner 160's V2 would have had on the same path (a shadow count)
    std::uint64_t prefetchRuns = 0;    ///< layer-2 prefetches started (each one a network run, in the same pass)
    std::uint64_t promotions = 0;      ///< frames served by a spare list
    std::uint64_t prefetchUsed = 0;    ///< prefetches that went on to serve a frame
    std::uint64_t prefetchWasted = 0;  ///< prefetches overwritten before they served a frame
    std::uint64_t sleeps = 0;          ///< times the switch-off put layer 2 to sleep
    bool asleep = false;               ///< layer 2 sleeps now: the misses are V2's
};
/// A short name for the panel, e.g. "V3 table (149, winner)".
[[nodiscard]] const char* GpuVisModeName(GpuVisMode m) noexcept;

class GpuVisibility149 {
public:
    static constexpr int kMeshCount = 9;          ///< the nine tier meshes: T100k_1..3, T250k_1..3, T500k_1..3
    static constexpr std::uint32_t kPathFrames = 64; ///< frames per held-out view (the winner's 64-frame path)
    static constexpr float kPathAmpDeg = 4.0f;    ///< the sway: 4 degrees out and back about the view's up axis

    GpuVisibility149();
    ~GpuVisibility149();
    GpuVisibility149(const GpuVisibility149&) = delete;
    GpuVisibility149& operator=(const GpuVisibility149&) = delete;

    /// Loads mesh \p mesh (0..8) with its network, poses and GPU buffers, replacing the loaded one. Needs GL 4.3 helpers
    /// and a window. False with \p error naming the first bad input.
    [[nodiscard]] bool Load(int mesh, std::string& error, const ProgressFn& progress);
    void Unload();
    [[nodiscard]] bool Loaded() const noexcept;
    [[nodiscard]] int Mesh() const noexcept;
    [[nodiscard]] static const char* MeshName(int mesh) noexcept;
    [[nodiscard]] std::uint32_t Parts() const noexcept;      ///< groups (parts) of the loaded mesh
    [[nodiscard]] std::uint32_t Triangles() const noexcept;

    void SetMode(GpuVisMode m) noexcept;
    /// The cache of mode 165: K stored answers (1 to 64) and the zone of one (degrees). Clears the caches. The defaults are the
    /// app's 4 anchors and 4 degrees; an interactive session (idea 165) sets its own, idea 160 is V2 (one answer, 2 degrees).
    void SetOnion(int anchors, float zoneDeg) noexcept;
    [[nodiscard]] int OnionAnchors() const noexcept;
    [[nodiscard]] float OnionZoneDeg() const noexcept;
    [[nodiscard]] GpuVisMode Mode() const noexcept;

    /// Host side of one frame: the zone test and the decision of the mode (timed by the caller).
    void Decide(const Camera3D& camera, float aspect);
    /// GPU side of the decided frame: the baseline (whole mesh) and the mode, both timed; then the picture is copied to
    /// the framebuffer that is bound (the copy is not timed; every mode pays it alike).
    void Submit();

    /// DEBUG VIEW facts of the decided frame (CPU only, no read-back): whether the network ran, and the mode's stored eyes
    /// in the world: the one stored eye of V2 (the zone's eye), V3 and V4 (the cell's centre), or the four anchors of 165.
    struct DebugFrame149 {
        bool netRan = false;             ///< the network ran this frame (a miss; V1 runs it every frame)
        bool hasCache = false;           ///< the mode keeps stored answers (V2, V3, V4, 165)
        int focus = -1;                  ///< the eye that answered (hit) or was stored now (miss); -1 when none
        int count = 0;                   ///< stored eyes in eyes[0..count)
        std::array<Vector3, 64> eyes{};  ///< world (up to 64 anchors)
        std::array<bool, 64> full{};     ///< the stored eye is set
        float zoneDeg = 0.0f;            ///< the zone of the test (a cone of half this angle); 0 for the cell modes
        float shellsPerOctave = 2.0f;
        Vector3 rig{};                   ///< the mesh's rig centre, world
        float unit = 1.0f;
        Matrix viewProj{};               ///< the view-projection of the frame (the rlgl matrix the list was drawn with)
    };
    [[nodiscard]] DebugFrame149 DebugFrame() const;
    /// Mode TwoLayer180: the counts since the view started (zeros in the other modes).
    [[nodiscard]] TwoLayerStats180 TwoLayerStats() const;
    /// Mode TwoLayer180: the lean network pass is built (false: the mode runs as V2, and the panel says so).
    [[nodiscard]] bool TwoLayerReady() const noexcept;
    /// DEBUG VIEW (untimed, after Submit, into the bound framebuffer; no read-back): the list the frame drew, drawn again as a
    /// translucent fill (\p fill, rgba 0..1), then as wire edges (\p edge). Depth test off (the picture is a copy). False when
    /// the GPU refuses the debug program.
    [[nodiscard]] bool DrawDebug(const float fill[4], const float edge[4]);

    [[nodiscard]] bool NetworkRanThisFrame() const noexcept;
    [[nodiscard]] std::uint64_t NetworkRuns() const noexcept; ///< since the last cache reset (a new view)
    [[nodiscard]] double GpuUs() const noexcept;              ///< the mode's GPU time, a few frames old; -1 until known
    [[nodiscard]] double BaselineGpuUs() const noexcept;      ///< the whole mesh, the same frame; -1 until known
    [[nodiscard]] std::uint64_t GroupsDrawn() const noexcept;     ///< of the list drawn, a few frames old
    [[nodiscard]] std::uint64_t TrianglesDrawn() const noexcept;  ///< of the list drawn, a few frames old
    [[nodiscard]] double DecideUs() const noexcept;

    /// The recorded path: the held-out views of the loaded mesh, 64 frames each; one frame per camera.
    [[nodiscard]] std::size_t PathLength() const noexcept;
    [[nodiscard]] bool CameraAt(std::size_t frame, Camera3D& out) const noexcept;

    /// Bytes kept beyond the scene: networks, part table, lists, caches, the two framebuffers and the pyramid (GPU and CPU).
    [[nodiscard]] std::size_t ExtraBytes() const noexcept;

    /// Same answers: this mesh's GPU network (OUT_LOGIT, the same shader) against the winner's recorded logits of seed 1337
    /// on the held-out views (frame 0 of each view's path is the view itself). Counts parts whose keep decision differs.
    [[nodiscard]] bool SameAnswers(std::string& report, std::string& error);

private:
    struct Impl;
    std::unique_ptr<Impl> impl_;
};

} // namespace nosp::features
