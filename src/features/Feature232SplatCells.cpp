// Winners 232 and 231 (the splat line on real captured scenes) as runnable own-scene features, on the CPU splat renderer of
// feature 220 (OpacityStop220.hpp) and the winners' own decision code (X231Cells, X231Policy, X231Onion: copies of winner
// 231's library files, which hold winner 232's rule as well).
//
// What a frame does. The splats were grouped at load into cells (4096 on the recorded scenes), so a cell is one range of
// splats. Each frame takes one decision, then the CPU renders one 512 x 512 view:
//   232  cells outside the view are skipped (exact box test) and the view gets its own stop level from a zone cache, with
//        the level trees answering on a miss (winner 232's arm frustum_level);
//   231  one cache lookup, keyed by where the camera is, gives the cells to draw and the stop level; two tree models answer
//        for the zone on a miss and the answer is stored (winner 231's arm onion).
// The decision is timed inside the frame. Recorded files: assets/splat_winners/<id>/<scene>/ (copies of the winners' run
// outputs, see its README). A scene with no recorded file (the trimmed bonsai) is still drawn: cells outside the view are
// skipped and the stop level stays at winner 220's 0.03; the title says so.
//   M: next mode   N: next scene
// With a session active for 232 or 231 (interactive mode: the user's own .ksplat), the feature loads that scene and the
// session's files (01_policy/<name>/frame.txt, policy.bin, and for 231 onion.bin and model.bin).
// Numbers are live and illustrative; the recorded result is in the feature's limit and in the winners' GRADUATION.md.
#include "nosp/features/SceneFeature.hpp"
#include "nosp/features/DataRoot.hpp"
#include "nosp/features/OpacityStop220.hpp"
#include "nosp/features/X231Cells.hpp"
#include "nosp/features/X231Onion.hpp"
#include "nosp/features/X231Policy.hpp"
#include "nosp/render/MeshAsset.hpp"

#include "raylib.h"
#include "raymath.h"

#include <algorithm>
#include <array>
#include <chrono>
#include <cmath>
#include <cstddef>
#include <cstdint>
#include <cstdio>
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
constexpr float kFullBlendLevel = 1.0e-4f;     ///< the engine's own stop level (the record's "full" arm)
constexpr float kBaseStop = 0.03f;             ///< winner 220's stop level (the record's base_t03 arm)
constexpr int kRecordedDepth = 12;             ///< cell depth of the recorded scenes: 2^12 = 4096 cells
constexpr std::size_t kMinTileKeys = 1000000;  ///< sort key floor of every scene (as feature 220)
constexpr std::size_t kKeysPerSplat = 2;       ///< sort key bound per splat (as feature 220)
constexpr std::size_t kKeyBytes = 24;          ///< bytes per sort key held by the core
constexpr std::size_t kScratchBytesPerSplat = 40; ///< bytes per splat in the core's per-splat scratch arrays
constexpr std::size_t kMaxTileKeysOwn = 40000000; ///< sort key bound of a session scene: the core's default
constexpr Color kBackground{ 18, 20, 24, 255 }; ///< the GUI's background colour (GuiRunning.cpp)

/// Which winner a feature instance runs.
/// 238 is winner 232's rule with the files of its 28 dB run: the same code path, other recorded files and texts.
enum class Winner : std::uint8_t { FrustumLevel232, Onion231, FrustumLevel238 };

/// One scene: its file and the record's camera (the winners' configs; the same values as feature 220).
struct SceneSpec {
    const char* name;    ///< short name, also the folder under assets/splat_winners/<id>/
    const char* file;    ///< repo-relative .ksplat path
    std::size_t splats;  ///< the record's splat count, used for the sort key bound
    ::Vector3 lookAt;    ///< the record's look_at
    ::Vector3 demoPos;   ///< the record's position
    ::Vector3 up;        ///< the record's up
    bool recorded;       ///< true when the winners ran on this scene (recorded files exist)
};

/// Scenes in key order: the four recorded scenes first, then the trimmed bonsai (no recorded files; the fallback of a
/// copy that ships without the full scenes).
constexpr std::array<SceneSpec, 5> kScenes{ {
    { "bonsai", "external/splat_scenes/markkellogg/bonsai/bonsai.ksplat", 866002,
      { 0.45622f, 1.95338f, 1.51278f }, { 1.54163f, 2.68515f, -6.37228f }, { 0.01933f, -0.7583f, -0.65161f }, true },
    { "truck", "external/splat_scenes/markkellogg/truck/truck.ksplat", 1214167,
      { -1.72477f, 0.05395f, -0.00147f }, { -5.0f, -1.0f, -1.0f }, { 0.0f, -1.0f, -0.17f }, true },
    { "garden", "external/splat_scenes/markkellogg/garden/garden.ksplat", 3135539,
      { 1.52976f, 2.27776f, 1.65898f }, { -3.15634f, -0.16946f, -0.51552f }, { 0.0f, -1.0f, -0.54f }, true },
    { "stump", "external/splat_scenes/markkellogg/stump/stump.ksplat", 3060987,
      { -0.04979f, 1.37519f, 1.13443f }, { -3.3816f, 1.96931f, -1.7189f }, { 0.0f, -1.0f, -1.0f }, true },
    { "bonsai_trimmed", "external/splat_scenes/markkellogg/bonsai/bonsai_trimmed.ksplat", 175745,
      { 0.45622f, 1.95338f, 1.51278f }, { 1.54163f, 2.68515f, -6.37228f }, { 0.01933f, -0.7583f, -0.65161f }, false },
} };

/// The modes of the key cycle.
enum class Mode : std::uint8_t { WinnerRule, CellsInView, Stop220, FullBlend };
constexpr std::array<Mode, 4> kModes{ Mode::WinnerRule, Mode::CellsInView, Mode::Stop220, Mode::FullBlend };

/// The sort key bound of a scene with \p splats splats: two keys per splat, at least the floor.
[[nodiscard]] std::size_t MaxTileKeysFor(std::size_t splats) noexcept {
    return std::max(kMinTileKeys, kKeysPerSplat * splats);
}

/// The camera of frame \p frame of one slow turn: \p offset (camera minus look-at point) turned about \p up.
[[nodiscard]] Camera3D TurnCamera(::Vector3 lookAt, ::Vector3 offset, ::Vector3 up, std::size_t frame) noexcept {
    const Vector3 axis = Vector3Normalize(up);
    const float a = 2.0f * kPi * static_cast<float>(frame) / static_cast<float>(kOrbitFrames);
    const float c = std::cos(a);
    const float sn = std::sin(a);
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

/// The orbit frame the winners' decision code reads, built as the winners' tool builds it: the unit up vector, the ground
/// axis e1 under the demo camera, e2 = up x e1, and the demo distance. False when up or the demo offset is degenerate.
[[nodiscard]] bool MakeOrbitFrame(::Vector3 lookAt, ::Vector3 demoPos, ::Vector3 up, x231::OrbitFrame& out) noexcept {
    const double u[3] = { up.x, up.y, up.z };
    const double d[3] = { static_cast<double>(demoPos.x) - lookAt.x, static_cast<double>(demoPos.y) - lookAt.y,
                          static_cast<double>(demoPos.z) - lookAt.z };
    const double upLen = std::sqrt(u[0] * u[0] + u[1] * u[1] + u[2] * u[2]);
    const double demoDist = std::sqrt(d[0] * d[0] + d[1] * d[1] + d[2] * d[2]);
    if (!(upLen > 1e-9) || !(demoDist > 1e-9)) return false;
    double un[3] = { u[0] / upLen, u[1] / upLen, u[2] / upLen };
    const double along = d[0] * un[0] + d[1] * un[1] + d[2] * un[2];
    double flat[3] = { d[0] - un[0] * along, d[1] - un[1] * along, d[2] - un[2] * along };
    double flatLen = std::sqrt(flat[0] * flat[0] + flat[1] * flat[1] + flat[2] * flat[2]);
    if (!(flatLen > 1e-9 * demoDist)) {
        // The demo camera sits straight above the look-at point: any ground direction serves as azimuth 0.
        const double axis[3] = { std::fabs(un[0]) < 0.9 ? 1.0 : 0.0, std::fabs(un[0]) < 0.9 ? 0.0 : 1.0, 0.0 };
        const double a = axis[0] * un[0] + axis[1] * un[1] + axis[2] * un[2];
        for (int k = 0; k < 3; ++k) flat[k] = axis[k] - un[k] * a;
        flatLen = std::sqrt(flat[0] * flat[0] + flat[1] * flat[1] + flat[2] * flat[2]);
    }
    for (int k = 0; k < 3; ++k) {
        out.up[k] = un[k];
        out.e1[k] = flat[k] / flatLen;
    }
    out.lookAt[0] = lookAt.x;
    out.lookAt[1] = lookAt.y;
    out.lookAt[2] = lookAt.z;
    out.e2[0] = un[1] * out.e1[2] - un[2] * out.e1[1];
    out.e2[1] = un[2] * out.e1[0] - un[0] * out.e1[2];
    out.e2[2] = un[0] * out.e1[1] - un[1] * out.e1[0];
    out.demoDist = demoDist;
    return true;
}

class SplatCellsFeature final : public SceneFeature {
public:
    /// A feature for winner \p winner.
    explicit SplatCellsFeature(Winner winner) : winner_(winner) { UpdateTitle(); }
    /// Frees the scene, the buffers and the texture.
    ~SplatCellsFeature() override { Unload(); }

    /// Registry id.
    const char* Id() const noexcept override { return Is238() ? "238" : Is232() ? "232" : "231"; }
    /// Menu title: the scene and the mode.
    const char* Title() const noexcept override { return title_.c_str(); }
    /// One plain sentence: what it does.
    const char* Summary() const noexcept override {
        if (Is238())
            return "Winner 232's rule with a looser picture floor (28 dB in place of 30 dB): cells outside the view are skipped "
                   "and each view gets its own stop level from a small cache, with tree models on a miss (CPU renderer, one "
                   "thread).";
        return Is232() ? "The splats are grouped into cells; cells outside the view are skipped and each view gets its own stop "
                         "level from a small cache, with tree models on a miss (CPU renderer, one thread)."
                       : "One cache lookup per frame, keyed by where the camera is, gives the cells to draw and the stop level; "
                         "two small tree models answer on a miss and the answer is stored (CPU renderer, one thread).";
    }
    /// The recorded limit, and the app's note.
    const char* Limit() const noexcept override {
        if (Is238())
            return "Recorded: 3.8 to 7.1 % faster than the best fixed stop level at the same 28 dB floor on four real scenes, "
                   "every judged view at 28 dB or more; the app is a demo, so its own numbers are illustrative.";
        return Is232() ? "Recorded: 4.1 to 6.9 % faster than the best fixed stop level of each of four real scenes, 11.4 to 19.1 % "
                         "faster than winner 220's stop, every judged view at 30 dB or more; the app is a demo, so its own numbers "
                         "are illustrative."
                       : "Recorded: 3.3, 2.0 and 2.4 % faster than the best fixed stop level on three real scenes and 0.3 % slower "
                         "on the garden (inside the 1.5 % tolerance), every judged view at 30 dB or more; the app is a demo, so its "
                         "own numbers are illustrative.";
    }

    /// Finds the scenes on disk and loads the first that loads; with a session for this winner, loads the session's scene.
    bool Load(const scene::WinnerScene& /*scene*/, std::string& error, const ProgressFn& progress) override {
        Unload();
        if (dataroot::ActiveFor(Id())) return LoadSession(error, progress);
        for (std::size_t k = 0; k < kScenes.size(); ++k) {
            if (nosp::render::ResolveAssetPath(std::string(kScenes[k].file)).empty()) {
                AddSkipped(kScenes[k].name, "file not found");
                continue;
            }
            available_.push_back(k);
        }
        if (available_.empty()) {
            error = std::string("no ") + Id() + " scene found: " + skipped_;
            return false;
        }
        if (!MakePicture(error)) return false;
        for (std::size_t slot = 0; slot < available_.size(); ++slot) {
            if (progress) progress(std::string(Id()) + " " + kScenes[available_[slot]].name, static_cast<float>(slot) / static_cast<float>(available_.size()));
            std::string err;
            if (LoadScene(available_[slot], err)) {
                slot_ = slot;
                loadError_.clear();
                UpdateTitle();
                if (progress) progress(std::string(Id()) + " ready", 1.0f);
                return true;
            }
            AddSkipped(kScenes[available_[slot]].name, err);
        }
        error = std::string("no ") + Id() + " scene loads: " + skipped_;
        Unload();
        return false;
    }

    /// Frees the scene, the cells, the recorded files, the picture buffer and the texture.
    void Unload() override {
        core_.Unload();
        if (texture_.id != 0) UnloadTexture(texture_);
        texture_ = Texture2D{};
        rgba_ = {};
        available_ = {};
        skipped_.clear();
        loadError_.clear();
        sceneName_.clear();
        cells_ = x231::Cells{};
        policy_ = std::make_unique<x231::Policy>();
        onion_ = std::make_unique<x231::OnionRuntime>();
        haveRule_ = false;
        maxTileKeys_ = 0;
        slot_ = 0;
        ownScene_ = false;
        stats_ = FrameStats{};
    }

    /// Bytes beyond the scene file's contents: the picture, the sort keys, the per-splat scratch, the cells and the cache.
    std::size_t ExtraMemoryBytes() const noexcept override {
        if (!core_.Loaded()) return 0;
        const std::size_t cellBytes = cells_.start.size() * 4 + (cells_.box.size() + cells_.centre.size() + cells_.radius.size() +
                                                                 cells_.region.size()) * 4 + (cells_.nbr.size() + cells_.nbrStart.size() + cells_.origIndex.size()) * 4;
        return rgba_.size() * 2 + maxTileKeys_ * kKeyBytes + core_.Splats() * kScratchBytesPerSplat + cellBytes +
               (onion_ ? onion_->table.Bytes() : 0);
    }

    /// Keys M and N, then this frame's decision (timed) and the CPU render of the view with it.
    void Decide(const Camera3D& camera, float /*aspect*/) override {
        if (IsKeyPressed(KEY_M)) NextMode();
        if (IsKeyPressed(KEY_N) && !ownScene_ && available_.size() > 1) NextScene();
        if (!core_.Loaded()) return;
        std::string err;
        if (!RenderDecided(camera, err)) {
            viewError_ = err;
            return;
        }
        viewError_.clear();
        stats_.objectsTotal = counters_.splatsInput;
        stats_.objectsKept = counters_.splatsAfterProjection;
        stats_.groupsDrawn = 0;
        stats_.trianglesDrawn = 0;
        stats_.decideUs = decideUs_ + ms_.totalMs * 1000.0; // the decision and the CPU render (the render is the picture too)
        stats_.gpuUs = -1.0;                                 // no GPU timer: the render is on the CPU
        if (panelAge_++ % kPanelEvery == 0) RebuildPanel();  // text is built here a few times a second, never every frame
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
    const char* KeysHelp() const noexcept override { return "M: next mode   N: next scene"; }

    /// This feature has its own scene and a demo path.
    bool OwnScene() const noexcept override { return true; }
    /// Frames of the demo path (one turn), 0 when no scene is loaded.
    std::size_t OwnPathLength() const noexcept override { return core_.Loaded() ? kOrbitFrames : 0; }
    /// The demo camera of frame \p frame of the path: the scene's demo camera turned about its up axis.
    bool CameraAt(std::size_t frame, Camera3D& out) const noexcept override {
        if (!core_.Loaded() || frame >= kOrbitFrames) return false;
        out = TurnCamera(lookAt_, Vector3Subtract(demoPos_, lookAt_), up_, frame);
        return true;
    }

    /// Shown, not recorded: the decision and the time by part of the last view.
    void LiveRows(std::vector<std::string>& rows) const override {
        if (!core_.Loaded()) {
            if (!loadError_.empty()) rows.push_back(loadError_);
            return;
        }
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

private:
    /// True for the winners that read a policy file (winner 232 and its 28 dB variant, winner 238).
    [[nodiscard]] bool Is232() const noexcept { return winner_ != Winner::Onion231; }
    /// True for winner 238.
    [[nodiscard]] bool Is238() const noexcept { return winner_ == Winner::FrustumLevel238; }

    /// The decision of this frame for the current mode, then the render with it. The decision time goes to decideUs_.
    bool RenderDecided(const Camera3D& camera, std::string& error) {
        const auto t0 = std::chrono::steady_clock::now();
        const Mode mode = kModes[mode_];
        decision_.useCells = false;
        decision_.stopT = mode == Mode::FullBlend ? kFullBlendLevel : kBaseStop;
        decision_.rung = -1;
        decision_.hit = -1;
        decision_.cellsKept = 0;
        info_ = x231::OnionInfo{};
        if (mode == Mode::WinnerRule && haveRule_) {
            if (Is232()) {
                const nosp::math::Frustum fr = core_.ViewFrustum(camera, kViewSize, kViewSize);
                x231::Decide(x231::ArmKind::Both, kBaseStop, policy_.get(), nullptr, &cells_, &orbit_, fr, camera, -1, decision_);
            } else {
                x231::OnionDecide(x231::ArmKind::Onion, *onion_, cells_, orbit_, camera, -1, decision_, info_);
            }
        } else if (mode == Mode::WinnerRule || mode == Mode::CellsInView) {
            const nosp::math::Frustum fr = core_.ViewFrustum(camera, kViewSize, kViewSize);
            x231::Decide(x231::ArmKind::Frustum, kBaseStop, nullptr, nullptr, &cells_, &orbit_, fr, camera, -1, decision_);
        }
        const auto t1 = std::chrono::steady_clock::now();
        decideUs_ = std::chrono::duration<double, std::micro>(t1 - t0).count();
        core_.SetCellFilter(decision_.useCells ? cells_.start.data() : nullptr, cells_.count, decision_.keep);
        const bool ok = core_.RenderView(camera, kViewSize, kViewSize, decision_.stopT,
                                         std::span<std::uint8_t>(rgba_.data(), rgba_.size()), counters_, ms_, error);
        core_.SetCellFilter(nullptr, 0, nullptr);
        return ok;
    }

    /// Formats the live rows into panelRows_ (their storage is reused).
    void RebuildPanel() {
        std::array<char, 150> line{};
        if (panelRows_.size() != 3) panelRows_.assign(3, std::string());
        if (decision_.useCells) {
            std::snprintf(line.data(), line.size(), "cells drawn %u of %u; splats in view %u of %u; stop level %.3f%s",
                          static_cast<unsigned>(decision_.cellsKept), static_cast<unsigned>(cells_.count),
                          static_cast<unsigned>(counters_.splatsAfterFrustum), static_cast<unsigned>(counters_.splatsInput),
                          static_cast<double>(decision_.stopT), SourceText());
        } else {
            std::snprintf(line.data(), line.size(), "no cells skipped; splats in view %u of %u; stop level %.4f%s",
                          static_cast<unsigned>(counters_.splatsAfterFrustum), static_cast<unsigned>(counters_.splatsInput),
                          static_cast<double>(decision_.stopT), SourceText());
        }
        panelRows_[0].assign(line.data());
        std::snprintf(line.data(), line.size(), "pixel blends this view: %llu; splats the stop skipped: %llu; decision %.1f us (inside the frame)",
                      static_cast<unsigned long long>(counters_.pixelBlends),
                      static_cast<unsigned long long>(counters_.skippedByStop), decideUs_);
        panelRows_[1].assign(line.data());
        std::snprintf(line.data(), line.size(), "ms by part (CPU, one thread): setup %.1f, project %.1f, sort %.1f, blend %.1f",
                      ms_.setupMs, ms_.projectEmitMs, ms_.sortMs, ms_.blendMs);
        panelRows_[2].assign(line.data());
    }

    /// Where the last decision came from, as a short text for the panel.
    [[nodiscard]] const char* SourceText() const noexcept {
        if (kModes[mode_] != Mode::WinnerRule || !haveRule_) return "";
        if (Is232()) return decision_.hit == 1 ? " (cache hit)" : " (cache miss: level trees)";
        switch (info_.route) {
            case x231::Route::L0: return " (cache: own zone)";
            case x231::Route::L1: return " (cache: neighbour zone)";
            case x231::Route::Written: return " (cache: entry written earlier)";
            case x231::Route::Model: return " (miss: tree models, answer stored)";
            case x231::Route::L2: return " (whole-scene entry)";
            case x231::Route::Outside: return " (outside the cache's views: plain frame)";
            default: return "";
        }
    }

    /// Reserves the picture buffer and creates its texture; false with \p error when the texture cannot be made.
    bool MakePicture(std::string& error) {
        rgba_.assign(static_cast<std::size_t>(kViewSize) * kViewSize * 4, 0);
        const Image image{ rgba_.data(), kViewSize, kViewSize, 1, PIXELFORMAT_UNCOMPRESSED_R8G8B8A8 };
        texture_ = LoadTextureFromImage(image);
        if (texture_.id == 0) {
            error = std::string(Id()) + ": could not create the picture texture";
            Unload();
            return false;
        }
        return true;
    }

    /// Loads the core, groups the splats into 2^depth cells and sets the orbit frame. \p policyPath, \p onionPath and
    /// \p modelPath are the winner's files ("" = none): with them the winner's rule is used, without them only the cells.
    bool LoadCommon(const OpacityStopLoadOptions& options, ::Vector3 up, int depth, const std::string& policyPath,
                    const std::string& onionPath, const std::string& modelPath, std::string& error) {
        if (!core_.Load(options, error)) return false;
        lookAt_ = options.lookAt;
        demoPos_ = options.demoPos;
        up_ = up;
        if (!MakeOrbitFrame(lookAt_, demoPos_, up_, orbit_)) {
            error = "the scene's up vector or demo camera is degenerate";
            core_.Unload();
            return false;
        }
        if (!x231::BuildCells(core_.MutableCloud(), depth, cells_, error)) {
            core_.Unload();
            return false;
        }
        haveRule_ = false;
        policy_ = std::make_unique<x231::Policy>();
        onion_ = std::make_unique<x231::OnionRuntime>();
        std::string ruleError;
        if (Is232() && !policyPath.empty()) {
            haveRule_ = policy_->Load(policyPath, cells_.count, ruleError);
        } else if (!Is232() && !onionPath.empty() && !modelPath.empty()) {
            haveRule_ = policy_->Load(modelPath, cells_.count, ruleError) &&
                        onion_->table.Load(onionPath, cells_.count, false, ruleError);
            onion_->model = policy_.get();
        }
        if (!ruleError.empty()) {
            error = "the winner's recorded file does not load: " + ruleError;
            core_.Unload();
            return false;
        }
        mode_ = haveRule_ ? 0 : 1; // without the winner's files the first mode is "cells in view, stop 0.03"
        std::string probe;
        Camera3D first{};
        first = TurnCamera(lookAt_, Vector3Subtract(demoPos_, lookAt_), up_, 0);
        if (!RenderDecided(first, probe)) {
            core_.Unload();
            error = "the first demo view failed (" + probe + ")";
            return false;
        }
        maxTileKeys_ = options.maxTileKeys;
        return true;
    }

    /// Loads recorded scene \p k with the winner's recorded files when they are on disk.
    bool LoadScene(std::size_t k, std::string& error) {
        const SceneSpec& s = kScenes[k];
        OpacityStopLoadOptions options;
        options.scenePath = s.file;
        options.lookAt = s.lookAt;
        options.demoPos = s.demoPos;
        options.maxTileKeys = MaxTileKeysFor(s.splats);
        std::string policy;
        std::string onion;
        std::string model;
        if (s.recorded) {
            const std::string dir = std::string("assets/splat_winners/") + Id() + "/" + s.name + "/";
            if (Is232()) {
                policy = nosp::render::ResolveAssetPath(dir + "policy.bin");
            } else {
                onion = nosp::render::ResolveAssetPath(dir + "onion.bin");
                model = nosp::render::ResolveAssetPath(dir + "model.bin");
            }
        }
        // 16 splats per cell at least: the trimmed scene (175745 splats) gets 4096 cells too.
        if (!LoadCommon(options, s.up, kRecordedDepth, policy, onion, model, error)) {
            error = std::string(s.name) + ": " + error;
            return false;
        }
        sceneName_ = s.name;
        return true;
    }

    /// Loads the active session's own scene with the session's frame and files; a missing or malformed file fails here.
    bool LoadSession(std::string& error, const ProgressFn& progress) {
        const std::string path = dataroot::ResolveMeshPath(Id(), std::string());
        if (path.empty() || nosp::render::ResolveAssetPath(path).empty()) {
            error = std::string("the ") + Id() + " session has no scene file";
            return false;
        }
        const std::string base = "01_policy/" + dataroot::ActiveSession().meshName + "/";
        const std::string framePath = dataroot::ResolveIdeaPath(Id(), base + "frame.txt");
        float v[9] = {};
        int depth = 0;
        std::size_t splats = 0;
        {
            std::ifstream in(framePath);
            for (float& x : v) in >> x;
            in >> depth >> splats;
            if (!in || depth < 1 || depth > x231::kMaxCellDepth) {
                error = std::string("the ") + Id() + " session's frame file is missing or malformed: " + framePath;
                return false;
            }
        }
        if (!MakePicture(error)) return false;
        if (progress) progress(std::string(Id()) + " own scene", 0.0f);
        OpacityStopLoadOptions options;
        options.scenePath = path;
        options.lookAt = ::Vector3{ v[0], v[1], v[2] };
        options.demoPos = ::Vector3{ v[6], v[7], v[8] };
        options.maxTileKeys = std::min(MaxTileKeysFor(splats), kMaxTileKeysOwn);
        const std::string policy = Is232() ? dataroot::ResolveIdeaPath(Id(), base + "policy.bin") : std::string();
        const std::string onion = Is232() ? std::string() : dataroot::ResolveIdeaPath(Id(), base + "onion.bin");
        const std::string model = Is232() ? std::string() : dataroot::ResolveIdeaPath(Id(), base + "model.bin");
        std::string err;
        if (!LoadCommon(options, ::Vector3{ v[3], v[4], v[5] }, depth, policy, onion, model, err)) {
            error = "your scene: " + err;
            std::printf("[NOSP] %s session scene not loaded: %s\n", Id(), err.c_str());
            Unload();
            return false;
        }
        ownScene_ = true;
        sceneName_ = "your own scene";
        loadError_.clear();
        UpdateTitle();
        if (progress) progress(std::string(Id()) + " ready", 1.0f);
        return true;
    }

    /// Moves to the next mode; the winner's rule is skipped when the scene has no recorded file.
    void NextMode() {
        mode_ = (mode_ + 1) % kModes.size();
        if (kModes[mode_] == Mode::WinnerRule && !haveRule_) mode_ = (mode_ + 1) % kModes.size();
        UpdateTitle();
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

    /// The title: the scene and the mode, or why no scene is loaded.
    void UpdateTitle() {
        std::string text = Is238() ? "238 splat cells and stop level per view, 28 dB floor: "
                                   : Is232() ? "232 splat cells and stop level per view: " : "231 one cache for cells and stop level: ";
        if (!core_.Loaded()) {
            text += "no scene loaded";
            if (!loadError_.empty()) text += " (" + loadError_ + ")";
            title_ = text;
            return;
        }
        text += sceneName_ + ", ";
        switch (kModes[mode_]) {
            case Mode::WinnerRule: text += Is238() ? "winner 238's rule" : Is232() ? "winner 232's rule" : "winner 231's rule"; break;
            case Mode::CellsInView: text += "cells outside the view skipped, stop 0.03"; break;
            case Mode::Stop220: text += "winner 220: stop 0.03, every splat tested"; break;
            case Mode::FullBlend: text += "full blend (engine's own level)"; break;
        }
        if (!haveRule_) text += " (no recorded level file for this scene)";
        title_ = text;
    }

    Winner winner_;                             ///< which winner this instance runs
    OpacityStop220 core_;                       ///< the scene and the renderer (one at a time)
    x231::Cells cells_;                         ///< the cells of the loaded scene (the splats are in cell order)
    x231::OrbitFrame orbit_{};                  ///< the scene's orbit frame, as the winners' decision code reads it
    std::unique_ptr<x231::Policy> policy_ = std::make_unique<x231::Policy>();             ///< 232: zone cache and level trees; 231: the tree models
    std::unique_ptr<x231::OnionRuntime> onion_ = std::make_unique<x231::OnionRuntime>();  ///< 231: the single cache and its state
    x231::Decision decision_{};                 ///< the last frame's decision
    x231::OnionInfo info_{};                    ///< 231: where the last decision came from
    bool haveRule_ = false;                     ///< true when the winner's files are loaded for this scene
    double decideUs_ = 0.0;                     ///< microseconds of the last decision
    ::Vector3 lookAt_{ 0.0f, 0.0f, 0.0f };      ///< the loaded scene's look-at point
    ::Vector3 demoPos_{ 0.0f, 0.0f, 1.0f };     ///< the loaded scene's demo camera position
    ::Vector3 up_{ 0.0f, -1.0f, 0.0f };         ///< the loaded scene's up axis
    std::vector<std::size_t> available_;        ///< indices into kScenes of the files found on disk
    std::string skipped_;                       ///< the scenes that were skipped, with their reasons
    std::string loadError_;                     ///< why the last scene switch failed (empty when none)
    std::string viewError_;                     ///< why the last view failed (empty when none)
    static constexpr unsigned kPanelEvery = 15; ///< frames between two rebuilds of the panel text
    unsigned panelAge_ = 0;                     ///< frames since Load, for the panel rebuild
    std::vector<std::string> panelRows_;        ///< the live rows as last formatted
    std::string sceneName_;                     ///< the loaded scene's name
    std::string title_;                         ///< the title Title() returns (rebuilt only on a key press)
    std::vector<std::uint8_t> rgba_;            ///< the picture: 512 x 512 RGBA8, reserved in Load
    Texture2D texture_{};                       ///< the picture's texture, created in Load
    std::size_t maxTileKeys_ = 0;               ///< the sort key bound of the loaded scene
    std::size_t slot_ = 0;                      ///< position in available_ of the loaded scene
    std::size_t mode_ = 0;                      ///< index into kModes
    bool ownScene_ = false;                     ///< true when the loaded scene is the active session's own file
    OpacityStopCounters counters_{};            ///< counts of the last view
    OpacityStopFrameMs ms_{};                   ///< milliseconds by part of the last view
    FrameStats stats_{};                        ///< what Stats() returns
};

} // namespace

std::unique_ptr<SceneFeature> MakeSplatCells232() { return std::make_unique<SplatCellsFeature>(Winner::FrustumLevel232); }
std::unique_ptr<SceneFeature> MakeSplatOnion231() { return std::make_unique<SplatCellsFeature>(Winner::Onion231); }
std::unique_ptr<SceneFeature> MakeSplatCells238() { return std::make_unique<SplatCellsFeature>(Winner::FrustumLevel238); }

} // namespace nosp::features
