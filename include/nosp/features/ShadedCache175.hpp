// Idea 171's visibility cache (winning arm onion4) for feature 175 (plan_app_runnable_winners.md, step 6).
// A COPY of src/features/VisibilityCache171.{hpp,cpp} as of step 6, with one change: the kept objects are drawn with
// the shaded program of 175 (the sun map lookup) instead of 171's flat program. Why a copy: the cache keeps its
// command and counter buffers private, so a camera pass that shades with the sun map cannot reach them from outside.
// The cache logic (anchors, network dispatch, lists, read-back) is the same code; see 171's files for its notes.
// Winner: winning_ideas/171_scene_visibility_caches_fixed/ (read only). Inputs as 171 (read only, sha256-checked).
#pragma once

#include "nosp/Core.hpp"
#include "nosp/features/SceneFeature.hpp" // ProgressFn
#include "nosp/scene/WinnerScene.hpp"

#include <cstddef>
#include <cstdint>
#include <map>
#include <memory>
#include <string>
#include <vector>

namespace nosp::features {

/// The sun map a shaded draw samples: the depth texture of the sun pass (compare mode set), the sun's view-projection
/// (raylib layout), the direction towards the sun (unit) and the constant depth bias.
struct ShadowInput {
    unsigned int sunDepthTexture = 0;
    Matrix sunVp{};
    Vector3 towardsSun{};
    float bias = 0.0f;
};

/// Counts of one submitted frame, read back after its draws (untimed: reading back waits for the GPU).
struct ShadedFrameCounts {
    std::uint64_t groupsDrawn = 0;    ///< parts (groups) in the lists the kept objects drew
    std::uint64_t trianglesDrawn = 0; ///< triangles of those lists
    std::uint64_t objectsDrawn = 0;   ///< kept objects whose list is not empty
};

class ShadedCache175 {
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

    ShadedCache175();
    ~ShadedCache175();
    ShadedCache175(const ShadedCache175&) = delete;
    ShadedCache175& operator=(const ShadedCache175&) = delete;

    /// Reads the nine meshes' rig and unit (manifest), checks and loads their networks, uploads the meshes and creates
    /// the object caches (empty). Needs a window and render::gl::Load. False with \p error naming the first bad input.
    [[nodiscard]] bool Load(const scene::WinnerScene& scene, std::string& error, const ProgressFn& progress);
    void Unload();

    /// Empties every object's cache (the winner's start of a sample). The GPU lists are rewritten by the next misses.
    void ResetCaches();

    /// CPU part: the frustum test of every object (\p aspect as the plain pipeline), then each kept object's decision.
    void Decide(const Camera3D& camera, float aspect);
    /// GPU part: for every kept object, its network dispatch on a miss, then its indirect multi-draw.
    void Submit(const ShadowInput& sun);
    /// Untimed read-back of the last submitted frame: the lists the kept objects drew.
    [[nodiscard]] ShadedFrameCounts ReadBack();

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
    void Clear();

    std::vector<std::unique_ptr<Mesh>> meshes_;
    std::vector<std::unique_ptr<Object>> objects_;
    std::vector<scene::SceneObject> placed_;  ///< the scene's objects (model and world box), for the frustum test
    std::vector<std::uint32_t> kept_;
    std::vector<Decision> decisions_;
    std::map<std::string, std::unique_ptr<CullProgram>> cullPrograms_;
    std::vector<std::uint32_t> counters_;     ///< read-back scratch

    unsigned int counterBuffer_ = 0; ///< one counter word per (object, slot): the kept parts of that list
    unsigned int commandBuffer_ = 0; ///< every object's lists: 5 words per command, slot after slot
    std::size_t counterBytes_ = 0;   ///< the two buffers' sizes as allocated
    std::size_t commandBytes_ = 0;
    unsigned int drawProgram_ = 0;
    int drawVp_ = -1, drawModel_ = -1, drawSunVp_ = -1, drawSunDir_ = -1, drawBias_ = -1, drawSunMap_ = -1;
    Matrix viewProj_{};
    Vector3 eye_{};
    bool loaded_ = false;
};

} // namespace nosp::features
