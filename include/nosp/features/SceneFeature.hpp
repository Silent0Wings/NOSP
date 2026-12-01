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

    /// OWN SCENE (batch 2): a feature that is not shown on the scene winners' nine-mesh scene (one mesh, a ray
    /// set, a light grid) returns true, loads its own scene inside Load (the WinnerScene passed in is then
    /// empty and ignored), and gives the camera of each frame of its own recorded path through CameraAt. The
    /// app then skips the 10 / 40 / 160 scene options. Its baseline, when not plain, comes through
    /// OwnBaselineStats as above (the plain pipeline needs the nine-mesh scene).
    [[nodiscard]] virtual bool OwnScene() const noexcept { return false; }
    /// Frames of its own camera path (0: free camera only).
    [[nodiscard]] virtual std::size_t OwnPathLength() const noexcept { return 0; }
    /// The camera of frame \p frame of its own path; false when it has none.
    [[nodiscard]] virtual bool CameraAt(std::size_t /*frame*/, Camera3D& /*out*/) const noexcept { return false; }

    /// DEBUG VIEW (owner, 2026-11-21; key G, off by default): draw the decision being made on the fly, in the
    /// style of the .dsh/artifacts pages: skipped parts as grey ghosts, cache answers coloured fresh (computed this
    /// frame) / cached (reused) / skipped, the table cell the camera falls in lit, shadow casters kept vs skipped.
    /// Only what helps a viewer see the decision; drawn inside Submit, after the normal picture, never timed.
    virtual void SetDebugView(bool /*on*/) {}
    /// One plain sentence explaining the debug colours (shown on the panel when the view is on); nullptr when
    /// the feature has no debug view.
    [[nodiscard]] virtual const char* DebugLegend() const noexcept { return nullptr; }
    /// The feature's own keys for the running screen's shortcut panel, "M: next mode   N: next mesh"; nullptr when it has
    /// none. Written next to the feature's key handling (Decide) so the two stay together; never W, A, S, D, Q, E (the camera).
    [[nodiscard]] virtual const char* KeysHelp() const noexcept { return nullptr; }

    /// Which idea's recorded sentence the panel shows (a multi-mode feature returns the mode's idea).
    [[nodiscard]] virtual const char* RecordedId() const { return Id(); }
    /// True: the counted figure is a quality limit, not a cost; the time verdict still runs.
    [[nodiscard]] virtual bool CountedCostIsQualityLimit() const { return false; }
    /// Extra live panel rows (each under 110 characters), shown and labelled as not recorded by the panel.
    virtual void LiveRows(std::vector<std::string>& rows) const { (void)rows; }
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
    std::string category; ///< the GUI tab: "Hidden parts", "Shadows", "Whole frame", "Lights", "Ray tracing", "Structure choice"
    bool ownScene = false; ///< SceneFeature::OwnScene()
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
// Batch 2 (owner, 2026-11-21): each unit fills only its own file.
[[nodiscard]] std::unique_ptr<SceneFeature> MakeMeshTable145();        // Feature145MeshTable.cpp (145 + 147)
[[nodiscard]] std::unique_ptr<SceneFeature> MakeGpuVisibility149();    // Feature149GpuVisibility.cpp (149 + 160 + 165)
[[nodiscard]] std::unique_ptr<SceneFeature> MakeLiveCache125();        // Feature125LiveCache.cpp
[[nodiscard]] std::unique_ptr<SceneFeature> MakeCasterTable146();      // Feature146CasterTable.cpp (146 + 162)
[[nodiscard]] std::unique_ptr<SceneFeature> MakeTiledLights164();      // Feature164TiledLights.cpp
[[nodiscard]] std::unique_ptr<SceneFeature> MakeNodeWisePredictor09(); // Feature09NodeWise.cpp (09 + 59)
[[nodiscard]] std::unique_ptr<SceneFeature> MakeHybridSplit47();       // Feature47HybridSplit.cpp (47 + 61)
[[nodiscard]] std::unique_ptr<SceneFeature> MakeSplitClassifier56();   // Feature56SplitClassifier.cpp (56 + 62)
[[nodiscard]] std::unique_ptr<SceneFeature> MakeRootSplitBvh75();      // Feature75RootSplitBvh.cpp (75 + 81)
[[nodiscard]] std::unique_ptr<SceneFeature> MakeGridClassifier157();   // Feature157GridClassifier.cpp
[[nodiscard]] std::unique_ptr<SceneFeature> MakeStructureChoice14();   // Feature14StructureChoice.cpp
// Batch 3 (plan_app_ports_180_183_205_212.md; 180 is a mode of feature 149, so it has no factory here).
[[nodiscard]] std::unique_ptr<SceneFeature> MakeCurvedField183();      // Feature183CurvedField.cpp
[[nodiscard]] std::unique_ptr<SceneFeature> MakeSharedBatch212();      // Feature212SharedBatch.cpp
[[nodiscard]] std::unique_ptr<SceneFeature> MakeGrowthRule205();       // Feature205GrowthRule.cpp
[[nodiscard]] std::unique_ptr<SceneFeature> MakeMixedScenes213();      // Feature213MixedScenes.cpp
[[nodiscard]] std::unique_ptr<SceneFeature> MakeOpacityStop220();      // Feature220OpacityStop.cpp
[[nodiscard]] std::unique_ptr<SceneFeature> MakeSplatCells232();       // Feature232SplatCells.cpp (winner 232)
[[nodiscard]] std::unique_ptr<SceneFeature> MakeSplatOnion231();       // Feature232SplatCells.cpp (winner 231)
[[nodiscard]] std::unique_ptr<SceneFeature> MakeSplatCells238();       // Feature232SplatCells.cpp (winner 238)
[[nodiscard]] std::unique_ptr<SceneFeature> MakeSineField222();        // Feature222SineField.cpp
[[nodiscard]] std::unique_ptr<SceneFeature> MakeShadowRays223();       // Feature223ShadowRays.cpp

/// A "not built yet" entry for a winner whose step is not built yet: Load fails with "not built yet (step N)".
[[nodiscard]] std::unique_ptr<SceneFeature> MakeNotBuiltFeature(const char* id, const char* title, const char* step);

} // namespace nosp::features
