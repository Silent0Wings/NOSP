// Idea 171's visibility cache, winning arm onion4, as a reusable part of the scene features (winner 175 reuses it).
// plan_app_runnable_winners.md, step 4. The winner: winning_ideas/171_scene_visibility_caches_fixed/ (read only).
//
// Per frame, on the CPU: the per-object frustum test (the plain pipeline's test). For each kept object the camera is
// moved into the object's own frame, and the object's cache decides which parts are visible:
//   - each object's cache holds 4 anchor eyes (object frame); the first anchor in slot order whose zone holds the eye
//     answers (zone: 4 degrees about the mesh's rig centre, distance shells of 2 per octave: the winner's InsideBall);
//   - a hit reuses that slot's part list;
//   - a miss stores the eye in the ring's next slot and runs idea 149's network (seed 1337, the mesh's own file) in
//     the cull compute shader: one dispatch for this object, which writes the slot's indirect commands.
// On the GPU: one indirect multi-draw per kept object of its slot's list (the count comes from the counter buffer).
// The panel's counts (parts and triangles of the lists drawn): the cull also adds each kept part's triangles to a second
// counter word (a port addition, not in the winner; the decisions do not depend on it). Each frame's counter words are
// copied to a ring of buffers on the GPU, and ReadBackLagged reads one of them a few frames later, so no read waits for
// the frame in progress (a per-list read-back drained the GPU about 90 times a frame and cost 4 ms at 160 objects).
//
// The cache starts empty at Load and fills while the camera moves, as the winner does.
// Inputs (read only; checked by sha256 at Load; a missing or different file is an error, never a stand-in):
//   playground/_output/166_real_scene_harness/scene_build/scene_manifest.json   rig centre and unit radius per mesh
//   playground/_output/149_gpu_resident_visibility/full/05_export/<mesh>/seed1337_all.x149net   the nine networks
#pragma once

#include "nosp/Core.hpp"
#include "nosp/features/SceneFeature.hpp" // ProgressFn
#include "nosp/scene/WinnerScene.hpp"

#include <array>
#include <cstddef>
#include <cstdint>
#include <functional>
#include <map>
#include <memory>
#include <string>
#include <vector>

namespace nosp::features {

/// Counts of one submitted frame, read back after its draws (untimed: reading back waits for the GPU).
struct VisibilityFrameCounts {
    std::uint64_t groupsDrawn = 0;    ///< parts (groups) in the lists the kept objects drew
    std::uint64_t trianglesDrawn = 0; ///< triangles of those lists
    std::uint64_t objectsDrawn = 0;   ///< kept objects whose list is not empty
};

class VisibilityCache171 {
public:
    static constexpr std::uint32_t kAnchors = 4;     ///< anchor eyes per object (onion4)
    static constexpr float kZoneDeg = 4.0f;          ///< zone size in degrees (onion4)
    static constexpr float kShellsPerOctave = 2.0f;  ///< distance shells per doubling of the distance (the winner's default)
    static constexpr std::uint32_t kSeed = 1337;     ///< the network seed the winner pins first (its quick run and pixel check)

    /// One object's cache decision for the frame (valid for the kept objects after Decide).
    struct Decision {
        bool miss = false;      ///< true: the network ran for this object in Submit
        std::uint32_t slot = 0; ///< the anchor slot whose list is drawn
    };

    VisibilityCache171();
    ~VisibilityCache171();
    VisibilityCache171(const VisibilityCache171&) = delete;
    VisibilityCache171& operator=(const VisibilityCache171&) = delete;

    /// Reads the nine meshes' rig and unit (manifest), checks and loads their networks, uploads the meshes and creates
    /// the object caches (empty). Needs a window and render::gl::Load. False with \p error naming the first bad input.
    [[nodiscard]] bool Load(const scene::WinnerScene& scene, std::string& error, const ProgressFn& progress);
    void Unload();

    /// Empties every object's cache (the winner's start of a sample). The GPU lists are rewritten by the next misses.
    void ResetCaches();

    /// CPU part: the frustum test of every object (\p aspect as the plain pipeline), then each kept object's decision.
    void Decide(const Camera3D& camera, float aspect);
    /// The caller's program for the kept lists (SubmitWith): the caller's shader and its two matrix uniforms. The lists'
    /// vertex input is the position at attribute 0, as the cache's own draw.
    struct DrawProgram {
        unsigned int program = 0;
        int viewProj = -1; ///< mat4 uniform: the view-projection, set once per frame
        int model = -1;    ///< mat4 uniform: the object's model matrix, set before its draw
    };
    using DrawHook = std::function<void()>;
    using ObjectHook = std::function<void(std::uint32_t object)>;

    /// GPU part: for every kept object, its network dispatch on a miss, then its indirect multi-draw (the cache's own
    /// program: flat tint, light from the eye).
    void Submit();
    /// The same frame with the caller's program. \p bind runs once after the program is bound and the view-projection is
    /// set: the caller's own uniforms (the caller binds and unbinds its textures around the call). \p perObject, if set,
    /// runs before each kept object's draw, after its model matrix is set. The misses, the lists and the counts are as
    /// Submit's.
    void SubmitWith(const DrawProgram& program, const DrawHook& bind, const ObjectHook& perObject = {});
    /// Read-back of the last submitted frame's counts (the lists the kept objects drew). It waits for that frame on the
    /// GPU, so it is for checks, never the timed loop.
    [[nodiscard]] VisibilityFrameCounts ReadBack();
    /// The same counts kFrameLag frames back, for the panel: the GPU has finished that frame, so the read does not
    /// stall the frame in progress (the app's live panel shows GPU numbers a few frames late, as its timers do).
    [[nodiscard]] VisibilityFrameCounts ReadBackLagged();

    /// DEBUG VIEW (untimed, after Submit; no network, no counters, no read-back): the kept objects' lists drawn again, as a
    /// translucent fill and as wire edges, each object in \p colourOf(object, wire) (rgba, 0..1). Depth test on, depth
    /// writes off. False when the GPU refuses the debug program.
    using ColourFn = std::function<std::array<float, 4>(std::uint32_t object, bool wire)>;
    [[nodiscard]] bool DrawDebugLists(const ColourFn& colourOf);

    /// One object's facts for the debug view, as of its last Decide: its model, rig and unit (world, from the model), its
    /// anchor eyes (world; full = filled) and its decision.
    struct DebugObject171 {
        Matrix model{};
        Vector3 rigWorld{};
        float unit = 1.0f;
        std::array<Vector3, kAnchors> anchorWorld{};
        std::array<bool, kAnchors> anchorFull{};
        Decision decision{};
    };
    [[nodiscard]] DebugObject171 DebugOf(std::uint32_t object) const;
    /// The view-projection of the last Decide (the rlgl matrix the draws use).
    [[nodiscard]] const Matrix& ViewProjection() const noexcept { return viewProj_; }

    /// Kept object ids of the last Decide, ascending.
    [[nodiscard]] const std::vector<std::uint32_t>& Kept() const noexcept { return kept_; }
    /// The decision of object \p object (meaningful for the kept objects of the last Decide).
    [[nodiscard]] const Decision& DecisionOf(std::uint32_t object) const noexcept { return decisions_[object]; }
    [[nodiscard]] std::size_t ObjectCount() const noexcept { return objects_.size(); }
    [[nodiscard]] bool Loaded() const noexcept { return loaded_; }
    /// The bytes kept beyond the scene: the networks' weights and embeddings and the part tables (GPU, as allocated),
    /// the command and counter buffers (GPU, as allocated), and the object caches and lists (CPU, as allocated).
    /// The shared geometry is not counted (the plain pipeline uploads the same buffers).
    [[nodiscard]] std::size_t ExtraBytes() const noexcept;

private:
    struct CullProgram; // the network's cull compute program for one set of network sizes
    struct Mesh;        // per mesh: GPU buffers, part table, network, rig and unit
    struct Object;      // per scene object: mesh, transform, cache state, list location

    const CullProgram* CullFor(const std::string& defines, std::string& error);
    void DispatchNetwork(const Object& o, const Mesh& m, std::uint32_t slot);
    void CopyCountersToRing(std::uint32_t slot);
    VisibilityFrameCounts ReadFrame(std::uint64_t frame);
    void Clear();
    /// The kept objects' draw loop (their lists, indirect): \p perObject runs after each model matrix is set (the caller's
    /// program and VAO state are its own).
    void DrawLists(int modelLoc, const ObjectHook& perObject);
    [[nodiscard]] bool EnsureDebugProgram();

    /// One kept object's list of a frame: its counter word and its part count.
    struct ListRef {
        std::uint32_t counter = 0;
        std::uint32_t parts = 0;
    };
    static constexpr std::uint32_t kRing = 4;          ///< frames of counts kept in the ring (one copy buffer each)
    static constexpr std::uint64_t kFrameLag = 3;      ///< ReadBackLagged reads the frame this many submits back (< kRing)
    static_assert(kFrameLag < kRing, "the lagged frame must still be in the ring");

    std::vector<std::unique_ptr<Mesh>> meshes_;
    std::vector<std::unique_ptr<Object>> objects_;
    std::vector<scene::SceneObject> placed_;  ///< the scene's objects (model and world box), for the frustum test
    std::vector<std::uint32_t> kept_;
    std::vector<Decision> decisions_;
    std::map<std::string, std::unique_ptr<CullProgram>> cullPrograms_;
    std::vector<std::uint32_t> counters_;     ///< read-back scratch (the counter words, both halves)
    std::array<std::vector<ListRef>, kRing> ringLists_; ///< per ring slot: the lists that frame kept
    std::array<unsigned int, kRing> statBuffers_{};     ///< per ring slot: a copy of the counter buffer
    std::uint64_t submitted_ = 0;                       ///< frames submitted so far
    std::uint32_t triBase_ = 0;                         ///< first triangle word of the counter buffer
    unsigned int copyProgram_ = 0;
    int copyWords_ = -1;

    unsigned int counterBuffer_ = 0; ///< one counter word per (object, slot): the kept parts of that list
    unsigned int commandBuffer_ = 0; ///< every object's lists: 5 words per command, slot after slot
    std::size_t counterBytes_ = 0;   ///< the two buffers' sizes as allocated
    std::size_t commandBytes_ = 0;
    unsigned int drawProgram_ = 0;
    int drawVp_ = -1, drawModel_ = -1, drawTint_ = -1, drawEye_ = -1;
    unsigned int debugProgram_ = 0;                     ///< the debug view's shader (made on first use)
    int debugVp_ = -1, debugModel_ = -1, debugColour_ = -1;
    Matrix viewProj_{};
    Vector3 eye_{};
    bool loaded_ = false;
};

} // namespace nosp::features
