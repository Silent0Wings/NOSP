// One interface for every runnable scene winner and for the plain baseline (plan_app_runnable_winners.md,
// steps 3-7). The app (and the GUI of step 2b) only talks to this interface; each winner lives in its own
// files, src/features/Feature<ID>*.cpp, and is created through the registry below.
//
// A feature draws one frame of the winners' scene in two parts, as the winners measured them:
//   Decide (CPU): what to draw this frame (objects, groups, casters), timed with steady_clock;
//   Submit (GPU): the draw calls, into the framebuffer that is bound when it is called, timed with a
//                 GPU timer query (render::gl::GpuTimer).
// Numbers are shown, never recorded (the recorded results stay in owner_decisions.md).
#pragma once

#include "nosp/Core.hpp"
#include "nosp/features/PlainPipeline.hpp" // FrameStats
#include "nosp/scene/WinnerScene.hpp"

#include <functional>
#include <memory>
#include <string>
#include <string_view>
#include <vector>

namespace nosp::features {

/// Loading progress: a short label ("sun tables 3 of 9") and a fraction 0..1, for the loading screen.
using ProgressFn = std::function<void(std::string_view label, float fraction)>;

class SceneFeature {
public:
    virtual ~SceneFeature() = default;

    /// Registry id: "plain", "168", "171", "169", "175", "174".
    [[nodiscard]] virtual const char* Id() const noexcept = 0;
    /// Menu title, e.g. "168 stored tables".
    [[nodiscard]] virtual const char* Title() const noexcept = 0;
    /// One plain sentence: what it does.
    [[nodiscard]] virtual const char* Summary() const noexcept = 0;
    /// One plain sentence: its recorded limit (shown on the panel), e.g. "pays only in large scenes".
    [[nodiscard]] virtual const char* Limit() const noexcept = 0;

    /// Load the inputs it needs (tables, networks, GPU buffers) for this scene. A missing or wrong input is
    /// an error with a clear message, never a stand-in. Needs a window and render::gl::Load.
    [[nodiscard]] virtual bool Load(const scene::WinnerScene& scene, std::string& error,
                                    const ProgressFn& progress) = 0;
    virtual void Unload() = 0;

    /// The sun direction (world, pointing from the sun to the scene). Only shadow features use it.
    virtual void SetSun(Vector3 /*direction*/) {}

    virtual void Decide(const Camera3D& camera, float aspect) = 0;
    virtual void Submit() = 0;

    [[nodiscard]] virtual const FrameStats& Stats() const noexcept = 0;

    /// A feature whose recorded baseline is not the plain pipeline (169: drawing every caster into the sun map)
    /// returns that baseline's live numbers, measured in the same frame, and its name; the GUI then compares
    /// with it. nullptr: compare with the plain pipeline.
    [[nodiscard]] virtual const FrameStats* OwnBaselineStats() const noexcept { return nullptr; }
    [[nodiscard]] virtual const char* OwnBaselineName() const noexcept { return nullptr; }

    /// Bytes this feature keeps beyond the scene itself (its tables, caches, networks, extra GPU buffers and
    /// maps), CPU and GPU together. 0 for the plain pipeline.
    [[nodiscard]] virtual std::size_t ExtraMemoryBytes() const noexcept { return 0; }
};

/// What a winner wins on, as recorded (the decisions file), for the panels. Empty strings for unknown ids.
struct RecordedResult {
    const char* winsOn = "";   ///< gain category: "speed", "speed, large scenes only", ...
    const char* recorded = ""; ///< the recorded result in one plain sentence, with its decisions item
};
[[nodiscard]] RecordedResult RecordedFor(std::string_view id) noexcept;

/// One menu entry. `built` is false for a winner whose step is not done yet (its factory returns a
/// feature whose Load fails with "not built yet").
struct FeatureInfo {
    std::string id;
    std::string title;
    std::string summary;
    bool built = false;
};

/// Every entry, in menu order: plain, 168, 171, 169, 175, 174.
[[nodiscard]] std::vector<FeatureInfo> FeatureList();
/// A new, unloaded feature; nullptr for an unknown id.
[[nodiscard]] std::unique_ptr<SceneFeature> MakeFeature(std::string_view id);

// Factories, one per file (each worker fills only its own file):
[[nodiscard]] std::unique_ptr<SceneFeature> MakePlainFeature();       // FeaturePlain.cpp
[[nodiscard]] std::unique_ptr<SceneFeature> MakeStoredTable168();     // Feature168StoredTable.cpp
[[nodiscard]] std::unique_ptr<SceneFeature> MakeVisibilityCache171(); // Feature171VisibilityCache.cpp
[[nodiscard]] std::unique_ptr<SceneFeature> MakeSunShadowTable169();  // Feature169SunShadowTable.cpp
[[nodiscard]] std::unique_ptr<SceneFeature> MakeCombined175();        // Feature175Combined.cpp
[[nodiscard]] std::unique_ptr<SceneFeature> MakeGpuBins174();         // Feature174GpuBins.cpp

/// A "not built yet" entry for a winner whose step is not built yet: Load fails with "not built yet (step N)".
[[nodiscard]] std::unique_ptr<SceneFeature> MakeNotBuiltFeature(const char* id, const char* title, const char* step);

} // namespace nosp::features
