// Idea 220 (the opacity stop on real captured scenes) as a runnable own-scene feature (the core is OpacityStop220.hpp).
// A pixel stops blending once its remaining light falls below the stop level. Each frame the CPU renders one 512 x 512 view
// with the current stop level, and Submit shows that picture, scaled to fit the window. One scene is in memory at a time:
// N loads the next scene (a short stall on the big scenes). The view path is a demo: the record's demo camera, then one slow
// turn about the scene's up axis (the record's judged views are not a path).
//   M: next stop level   N: next scene
// With a session active for 220 (interactive mode: the user's own .ksplat, copied into the session folder as mesh.obj), the
// feature loads that one scene only: N does nothing, and the camera turns about the scene's robust radius (the core's, computed
// about the look-at point kOwnLookAt).
// Numbers are live and illustrative; the recorded result is in the feature's limit and in idea 220's GRADUATION.md.
#include "nosp/features/SceneFeature.hpp"
#include "nosp/features/DataRoot.hpp"
#include "nosp/features/OpacityStop220.hpp"
#include "nosp/render/MeshAsset.hpp"

#include "raylib.h"
#include "raymath.h"

#include <algorithm>
#include <array>
#include <cmath>
#include <cstddef>
#include <cstdint>
#include <cstdio>
#include <cstring>
#include <fstream>
#include <memory>
#include <span>
#include <string>
#include <vector>

namespace nosp::features {

namespace {

constexpr int kViewSize = 512;                 ///< the view is square, 512 x 512 (the record's size)
constexpr float kPi = 3.14159265f;
constexpr float kFovyDeg = 45.0f;              ///< the record's field of view
constexpr std::size_t kOrbitFrames = 240;      ///< frames of one slow turn about the scene's up axis (the demo path)
constexpr float kFullBlendLevel = 1.0e-4f;     ///< the engine's own stop level: the "full blend" entry (record's baseline)
constexpr std::size_t kMinTileKeys = 1000000;  ///< sort key floor of every scene
/// Sort key bound per splat. Record (timed views, 512 x 512): the most keys per splat is 1.47 (truck, 1,780,339 keys for
/// 1,214,167 splats); bonsai 1.38, garden 1.08, stump 0.52. Two keys per splat leaves headroom over that.
constexpr std::size_t kKeysPerSplat = 2;
constexpr std::size_t kKeyBytes = 24;          ///< bytes per sort key held by the core (keys, slots, and their scratch)
constexpr std::size_t kScratchBytesPerSplat = 40; ///< bytes per splat in the core's per-splat scratch arrays
constexpr Color kBackground{ 18, 20, 24, 255 }; ///< the GUI's background colour (GuiRunning.cpp)
constexpr std::size_t kMaxTileKeysOwn = 40000000; ///< sort key bound of a session scene: the core's default; a larger view fails at render
constexpr float kOwnDistanceOfRadius = 2.0f;      ///< a session scene's camera distance from its look-at point, in robust radii
constexpr ::Vector3 kOwnLookAt{ 0.0f, 0.0f, 0.0f }; ///< a session scene's look-at point (the core computes its radius about it)
constexpr ::Vector3 kOwnDemoPos{ 0.0f, 0.0f, 1.0f }; ///< a session scene's demo position, one unit from the look-at point (sets the near distance)
constexpr ::Vector3 kOwnUp{ 0.0f, -1.0f, 0.0f };     ///< a session scene's up axis (the usual splat-capture up, y down)

/// One scene: its file and the record's camera (configs/opacity_stop.json; the quick scene is bonsai's camera).
struct SceneSpec {
    const char* name;    ///< short name for the title
    const char* file;    ///< repo-relative .ksplat path
    std::size_t splats;  ///< the record's splat count, used for the sort key bound
    ::Vector3 lookAt;    ///< the record's look_at
    ::Vector3 demoPos;   ///< the record's position
    ::Vector3 up;        ///< the record's up
};

/// Scenes in key order: the quick scene first (the default when present), then the four real scenes.
constexpr std::array<SceneSpec, 5> kScenes{ {
    { "bonsai_trimmed", "external/splat_scenes/markkellogg/bonsai/bonsai_trimmed.ksplat", 175745,
      { 0.45622f, 1.95338f, 1.51278f }, { 1.54163f, 2.68515f, -6.37228f }, { 0.01933f, -0.7583f, -0.65161f } },
    { "bonsai", "external/splat_scenes/markkellogg/bonsai/bonsai.ksplat", 866002,
      { 0.45622f, 1.95338f, 1.51278f }, { 1.54163f, 2.68515f, -6.37228f }, { 0.01933f, -0.7583f, -0.65161f } },
    { "truck", "external/splat_scenes/markkellogg/truck/truck.ksplat", 1214167,
      { -1.72477f, 0.05395f, -0.00147f }, { -5.0f, -1.0f, -1.0f }, { 0.0f, -1.0f, -0.17f } },
    { "garden", "external/splat_scenes/markkellogg/garden/garden.ksplat", 3135539,
      { 1.52976f, 2.27776f, 1.65898f }, { -3.15634f, -0.16946f, -0.51552f }, { 0.0f, -1.0f, -0.54f } },
    { "stump", "external/splat_scenes/markkellogg/stump/stump.ksplat", 3060987,
      { -0.04979f, 1.37519f, 1.13443f }, { -3.3816f, 1.96931f, -1.7189f }, { 0.0f, -1.0f, -1.0f } },
} };

/// One stop level of the key cycle. The first entry is the engine's own level (no stop in practice).
struct StopLevel {
    float level;       ///< the stop level passed to the core
    const char* label; ///< what it means, in plain words
};

constexpr std::array<StopLevel, 6> kStopLevels{ {
    { kFullBlendLevel, "full blend (engine's own level)" },
    { 0.01f, "stop at 99 % opaque" },
    { 0.02f, "stop at 98 % opaque" },
    { 0.03f, "stop at 97 % opaque (gated level)" },
    { 0.05f, "stop at 95 % opaque" },
    { 0.10f, "stop at 90 % opaque" },
} };

/// The sort key bound of a scene with \p splats splats: two keys per splat, at least the floor.
[[nodiscard]] std::size_t MaxTileKeysFor(std::size_t splats) noexcept {
    return std::max(kMinTileKeys, kKeysPerSplat * splats);
}

/// The camera of frame \p frame of one slow turn: \p offset (camera minus look-at point) turned about \p up, one turn per path.
[[nodiscard]] Camera3D TurnCamera(::Vector3 lookAt, ::Vector3 offset, ::Vector3 up, std::size_t frame) noexcept {
    const Vector3 axis = Vector3Normalize(up);
    const float a = 2.0f * kPi * static_cast<float>(frame) / static_cast<float>(kOrbitFrames);
    const float c = std::cos(a);
    const float sn = std::sin(a);
    // Rodrigues' rotation of the offset about the axis: the height along the axis stays the same.
    const Vector3 turned = Vector3Add(Vector3Add(Vector3Scale(offset, c), Vector3Scale(Vector3CrossProduct(axis, offset), sn)),
                                      Vector3Scale(axis, Vector3DotProduct(axis, offset) * (1.0f - c)));
    Camera3D cam{};
    cam.position = Vector3Add(lookAt, turned);
    cam.target = lookAt;
    cam.up = up;
    cam.fovy = kFovyDeg;
    cam.projection = CAMERA_PERSPECTIVE;
    return cam;
}

/// The record's demo camera of scene \p s at orbit frame \p frame: the demo offset turned about the up axis, one turn per path.
[[nodiscard]] Camera3D OrbitCamera(const SceneSpec& s, std::size_t frame) noexcept {
    return TurnCamera(s.lookAt, Vector3Subtract(s.demoPos, s.lookAt), s.up, frame);
}

class OpacityStopFeature220 final : public SceneFeature {
public:
    OpacityStopFeature220() = default;
    /// Frees the scene, the buffers and the texture.
    ~OpacityStopFeature220() override { Unload(); }

    /// Registry id.
    const char* Id() const noexcept override { return "220"; }
    /// Menu title: the scene and the stop level.
    const char* Title() const noexcept override { return title_.c_str(); }
    /// One plain sentence: what it does.
    const char* Summary() const noexcept override {
        return "Each pixel stops blending once it is nearly opaque; this draws one view of a real captured scene on the CPU "
               "with that stop, so the blend does less work.";
    }
    /// The recorded limit, and the app's note.
    const char* Limit() const noexcept override {
        return "Recorded: 25.5 to 32.3 % faster than the engine's own stop on four real scenes at stop 0.03, with every judged "
               "view at 35 dB or more (CPU, one thread); the app is a demo, so its own numbers are illustrative.";
    }

    /// Finds the scenes on disk (missing ones are skipped with a reason) and loads the first that loads; with a session for 220,
    /// loads the session's own scene only.
    bool Load(const scene::WinnerScene& /*scene*/, std::string& error, const ProgressFn& progress) override {
        Unload();
        if (dataroot::ActiveFor("220")) return LoadSession(error, progress);
        for (std::size_t k = 0; k < kScenes.size(); ++k) {
            if (nosp::render::ResolveAssetPath(std::string(kScenes[k].file)).empty()) {
                AddSkipped(kScenes[k].name, "file not found");
                continue;
            }
            available_.push_back(k);
        }
        if (available_.empty()) {
            error = "no 220 scene found: " + skipped_;
            return false;
        }
        if (!MakePicture(error)) return false;
        for (std::size_t slot = 0; slot < available_.size(); ++slot) {
            if (progress) progress(std::string("220 ") + kScenes[available_[slot]].name, static_cast<float>(slot) / static_cast<float>(available_.size()));
            std::string err;
            if (LoadScene(available_[slot], err)) {
                slot_ = slot;
                loadError_.clear();
                UpdateTitle();
                if (progress) progress("220 ready", 1.0f);
                return true;
            }
            AddSkipped(kScenes[available_[slot]].name, err);
        }
        error = "no 220 scene loads: " + skipped_;
        Unload();
        return false;
    }

    /// Frees the scene, the picture buffer and the texture.
    void Unload() override {
        core_.Unload();
        if (texture_.id != 0) UnloadTexture(texture_);
        texture_ = Texture2D{};
        rgba_ = {};
        available_ = {};
        skipped_.clear();
        loadError_.clear();
        sceneName_.clear();
        maxTileKeys_ = 0;
        slot_ = 0;
        ownScene_ = false;
        stats_ = FrameStats{};
    }

    /// Bytes beyond the scene file's contents: the picture buffer and texture, the sort keys and the per-splat scratch.
    std::size_t ExtraMemoryBytes() const noexcept override {
        if (!core_.Loaded()) return 0;
        return rgba_.size() * 2 + maxTileKeys_ * kKeyBytes + core_.Splats() * kScratchBytesPerSplat;
    }

    /// Keys M and N, then renders this frame's view with the current stop level (CPU, into the picture buffer).
    void Decide(const Camera3D& camera, float /*aspect*/) override {
        if (IsKeyPressed(KEY_M)) {
            level_ = (level_ + 1) % kStopLevels.size();
            UpdateTitle();
        }
        if (IsKeyPressed(KEY_N) && !ownScene_ && available_.size() > 1) NextScene();
        if (!core_.Loaded()) return;
        std::string err;
        if (!core_.RenderView(camera, kViewSize, kViewSize, kStopLevels[level_].level,
                              std::span<std::uint8_t>(rgba_.data(), rgba_.size()), counters_, ms_, err)) {
            viewError_ = err;
            return;
        }
        viewError_.clear();
        stats_.objectsTotal = counters_.splatsInput;
        stats_.objectsKept = counters_.splatsAfterProjection;
        stats_.groupsDrawn = 0;
        stats_.trianglesDrawn = 0;
        stats_.decideUs = ms_.totalMs * 1000.0; // the CPU render is the decision and the picture both
        stats_.gpuUs = -1.0;                    // no GPU timer: the render is on the CPU
        if (panelAge_++ % kPanelEvery == 0) RebuildPanel(); // text is built here a few times a second, never every frame
    }

    /// Uploads the picture and draws it, square, centred in the window.
    void Submit() override {
        ClearBackground(kBackground);
        if (!core_.Loaded() || texture_.id == 0) return;
        UpdateTexture(texture_, rgba_.data());
        const float w = static_cast<float>(GetScreenWidth());
        const float h = static_cast<float>(GetScreenHeight());
        const float side = std::min(w, h);
        const Rectangle src{ 0.0f, 0.0f, static_cast<float>(kViewSize), static_cast<float>(kViewSize) };
        const Rectangle dst{ 0.5f * (w - side), 0.5f * (h - side), side, side };
        DrawTexturePro(texture_, src, dst, Vector2{ 0.0f, 0.0f }, 0.0f, WHITE);
    }

    /// The frame's numbers: the splats in the scene and those that reached the picture, and the CPU time.
    const FrameStats& Stats() const noexcept override { return stats_; }

    /// The keys of this feature.
    const char* KeysHelp() const noexcept override { return "M: next stop level   N: next scene"; }

    /// This feature has its own scene and a demo path.
    bool OwnScene() const noexcept override { return true; }
    /// Frames of the demo path (one turn), 0 when no scene is loaded.
    std::size_t OwnPathLength() const noexcept override { return core_.Loaded() ? kOrbitFrames : 0; }
    /// The demo camera of frame \p frame of the path.
    bool CameraAt(std::size_t frame, Camera3D& out) const noexcept override {
        if (!core_.Loaded() || frame >= kOrbitFrames) return false;
        out = ownScene_ ? OwnCamera(frame) : OrbitCamera(kScenes[available_[slot_]], frame);
        return true;
    }

    /// Shown, not recorded: the counts and the time by part of the last view.
    void LiveRows(std::vector<std::string>& rows) const override {
        if (!core_.Loaded()) {
            if (!loadError_.empty()) rows.push_back(loadError_);
            return;
        }
        // The rows were formatted by RebuildPanel (every kPanelEvery frames); nothing is formatted here.
        rows.insert(rows.end(), panelRows_.begin(), panelRows_.end());
        if (!viewError_.empty()) rows.push_back("view failed: " + viewError_);
        // The recorded scenes are third-party data (README section 7, doc/THIRD_PARTY_SCENES.md): the panel names the source.
        if (!ownScene_) {
            rows.push_back("Scene source: bonsai, garden, stump from the Mip-NeRF 360 dataset (jonbarron.info/mipnerf360); truck from Tanks "
                           "and Temples (tanksandtemples.org); splat files from the GaussianSplats3D demo data (github.com/mkkellogg/GaussianSplats3D).");
            rows.push_back("Disclaimer: these scenes are not part of NOSP and are not covered by its licence; all rights stay with their "
                           "authors. Shown for non-commercial research and demonstration only.");
        }
    }

    /// Formats the three live rows into panelRows_ (their storage is reused: assign keeps each string's capacity).
    void RebuildPanel() {
        std::array<char, 110> line{};
        if (panelRows_.size() != 3) panelRows_.assign(3, std::string());
        std::snprintf(line.data(), line.size(), "pixel blends this view: %llu; splats the stop skipped: %llu; pixels stopped: %u",
                      static_cast<unsigned long long>(counters_.pixelBlends),
                      static_cast<unsigned long long>(counters_.skippedByStop), static_cast<unsigned>(counters_.pixelsStopped));
        panelRows_[0].assign(line.data());
        std::snprintf(line.data(), line.size(), "sort keys %llu of %llu allowed; splats after the frustum test: %u",
                      static_cast<unsigned long long>(counters_.tileKeys), static_cast<unsigned long long>(maxTileKeys_),
                      static_cast<unsigned>(counters_.splatsAfterFrustum));
        panelRows_[1].assign(line.data());
        std::snprintf(line.data(), line.size(), "ms by part (CPU, one thread): setup %.1f, project %.1f, sort %.1f, blend %.1f",
                      ms_.setupMs, ms_.projectEmitMs, ms_.sortMs, ms_.blendMs);
        panelRows_[2].assign(line.data());
    }

private:
    /// Reserves the picture buffer and creates its texture; false with \p error when the texture cannot be made.
    bool MakePicture(std::string& error) {
        rgba_.assign(static_cast<std::size_t>(kViewSize) * kViewSize * 4, 0);
        const Image image{ rgba_.data(), kViewSize, kViewSize, 1, PIXELFORMAT_UNCOMPRESSED_R8G8B8A8 };
        texture_ = LoadTextureFromImage(image);
        if (texture_.id == 0) {
            error = "220: could not create the picture texture";
            Unload();
            return false;
        }
        return true;
    }

    /// Loads the active session's own scene (the user's file, copied as the session's mesh.obj); a missing or malformed file fails here.
    bool LoadSession(std::string& error, const ProgressFn& progress) {
        const std::string path = dataroot::ResolveMeshPath("220", std::string());
        if (path.empty()) {
            error = "the 220 session has no scene file";
            return false;
        }
        if (nosp::render::ResolveAssetPath(path).empty()) {
            error = "the 220 session's scene file is missing: " + path;
            return false;
        }
        if (!MakePicture(error)) return false;
        if (progress) progress("220 own scene", 0.0f);
        std::string err;
        if (!LoadOwnScene(path, err)) {
            error = err;
            std::printf("[NOSP] 220 session scene not loaded: %s\n", err.c_str());
            Unload();
            return false;
        }
        ownScene_ = true;
        loadError_.clear();
        UpdateTitle();
        if (progress) progress("220 ready", 1.0f);
        return true;
    }

    /// Loads the session's scene into the core with the record's settings, and renders its first turn view once.
    bool LoadOwnScene(const std::string& path, std::string& error) {
        OpacityStopLoadOptions options;
        options.scenePath = path;
        options.lookAt = kOwnLookAt;
        options.demoPos = kOwnDemoPos;
        options.maxTileKeys = OwnTileKeysFor(path);
        if (!core_.Load(options, error)) return false;
        // The scene need not sit at the origin: load once to learn its bounds, then again about their centre, so the
        // radius and the view are taken about the scene itself (main session, 2026-11-29).
        ownLookAt_ = core_.BoundsCentre();
        options.lookAt = ownLookAt_;
        options.demoPos = Vector3Add(ownLookAt_, kOwnDemoPos);
        core_.Unload();
        if (!core_.Load(options, error)) return false;
        std::string probe;
        if (!core_.RenderView(OwnCamera(0), kViewSize, kViewSize, kStopLevels[level_].level,
                              std::span<std::uint8_t>(rgba_.data(), rgba_.size()), counters_, ms_, probe)) {
            core_.Unload();
            error = "your scene: the first view failed (" + probe + ")";
            return false;
        }
        maxTileKeys_ = options.maxTileKeys;
        sceneName_ = "your own scene";
        return true;
    }

    /// The camera of frame \p frame of the loaded session scene: its robust radius sets the distance from the look-at point.
    [[nodiscard]] Camera3D OwnCamera(std::size_t frame) const noexcept {
        const float distance = kOwnDistanceOfRadius * core_.RobustRadius();
        return TurnCamera(ownLookAt_, ::Vector3{ distance, 0.0f, 0.0f }, kOwnUp, frame);
    }

    /// The sort key bound of a session scene: two keys per splat (the count is read from the header, bytes 16 to 19), at least the
    /// floor and at most the core's default. A view that needs more fails at render time with the core's error.
    [[nodiscard]] static std::size_t OwnTileKeysFor(const std::string& path) {
        std::uint32_t splats = 0;
        std::array<char, 4> count{};
        std::ifstream in(path, std::ios::binary);
        if (in.seekg(16) && in.read(count.data(), 4)) std::memcpy(&splats, count.data(), 4);
        return std::min(MaxTileKeysFor(splats), kMaxTileKeysOwn);
    }

    /// Loads scene \p k into the core and renders its first demo view once: a view that does not fit the key bound fails here.
    bool LoadScene(std::size_t k, std::string& error) {
        const SceneSpec& s = kScenes[k];
        OpacityStopLoadOptions options;
        options.scenePath = s.file;
        options.lookAt = s.lookAt;
        options.demoPos = s.demoPos;
        options.maxTileKeys = MaxTileKeysFor(s.splats);
        if (!core_.Load(options, error)) return false;
        std::string probe;
        if (!core_.RenderView(OrbitCamera(s, 0), kViewSize, kViewSize, kStopLevels[level_].level,
                              std::span<std::uint8_t>(rgba_.data(), rgba_.size()), counters_, ms_, probe)) {
            core_.Unload();
            error = std::string(s.name) + ": the first demo view failed (" + probe + ")";
            return false;
        }
        maxTileKeys_ = options.maxTileKeys;
        sceneName_ = s.name;
        return true;
    }

    /// Moves to the next available scene; a scene that fails to load is reported on the title and the panel.
    void NextScene() {
        slot_ = (slot_ + 1) % available_.size();
        std::string err;
        if (LoadScene(available_[slot_], err)) {
            loadError_.clear();
        } else {
            loadError_ = err;
        }
        viewError_.clear();
        UpdateTitle();
    }

    /// Adds one skipped scene and its reason to the list.
    void AddSkipped(const char* name, const std::string& reason) {
        if (!skipped_.empty()) skipped_ += "; ";
        skipped_ += std::string(name) + " (" + reason + ")";
    }

    /// The title: the scene and the stop level, or why no scene is loaded.
    void UpdateTitle() {
        std::string text = "220 opacity stop: ";
        if (core_.Loaded()) {
            text += sceneName_ + ", " + kStopLevels[level_].label;
        } else {
            text += "no scene loaded";
            if (!loadError_.empty()) text += " (" + loadError_ + ")";
        }
        title_ = text;
    }

    OpacityStop220 core_;                       ///< the scene and the renderer (one at a time)
    std::vector<std::size_t> available_;        ///< indices into kScenes of the files found on disk
    std::string skipped_;                       ///< the scenes that were skipped, with their reasons
    std::string loadError_;                     ///< why the last scene switch failed (empty when none)
    ::Vector3 ownLookAt_{ 0.0f, 0.0f, 0.0f };   ///< a session scene's look-at point: the centre of its bounds
    std::string viewError_;                     ///< why the last view failed (empty when none)
    static constexpr unsigned kPanelEvery = 15; ///< frames between two rebuilds of the panel text
    unsigned panelAge_ = 0;                     ///< frames since Load, for the panel rebuild
    std::vector<std::string> panelRows_;        ///< the live rows as last formatted
    std::string sceneName_;                     ///< the loaded scene's name
    std::string title_ = "220 opacity stop (real scenes)"; ///< the title Title() returns (rebuilt only on a key press)
    std::vector<std::uint8_t> rgba_;            ///< the picture: 512 x 512 RGBA8, reserved in Load
    Texture2D texture_{};                       ///< the picture's texture, created in Load
    std::size_t maxTileKeys_ = 0;               ///< the sort key bound of the loaded scene
    std::size_t slot_ = 0;                      ///< position in available_ of the loaded scene
    std::size_t level_ = 0;                     ///< index into kStopLevels
    bool ownScene_ = false;                     ///< true when the loaded scene is the active session's own file
    OpacityStopCounters counters_{};            ///< counts of the last view
    OpacityStopFrameMs ms_{};                   ///< milliseconds by part of the last view
    FrameStats stats_{};                        ///< what Stats() returns
};

} // namespace

std::unique_ptr<SceneFeature> MakeOpacityStop220() { return std::make_unique<OpacityStopFeature220>(); }

} // namespace nosp::features
