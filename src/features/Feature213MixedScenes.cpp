// Idea 213's mixed scenes as a runnable scene feature (the record: winning_ideas/213_batched_cache_mixed_scenes/, PASS 2 of 2).
// The scene holds copies of nine different meshes of idea 166's pool, and each mesh keeps its own batched shared cache
// (SharedBatchCache212, through MixedScenes213; the logic is in src/features/MixedScenes213.cpp). This file times the two
// arms, keeps the panel's running windows and reports the frame's counts. Numbers are illustrative: the recorded result is
// in the registry.
//
// Timing: as in feature 212 (Feature212SharedBatch.cpp), the baseline (the kept copies drawn whole, mesh by mesh) is drawn and
// timed every frame in cache mode, then the screen is cleared and the cache's picture is drawn and timed. The two GPU timers
// are never nested.
//
// Keys: M switches the picture between the batched cache and the frustum arm; N switches between 160 and 640 copies.
#include "nosp/features/SceneFeature.hpp"
#include "nosp/features/DataRoot.hpp"
#include "nosp/features/MixedScenes213.hpp"
#include "nosp/features/PlainPipeline.hpp"
#include "nosp/features/SharedBatchCache212.hpp"
#include "nosp/render/MeshAsset.hpp"
#include "nosp/render/gl/GlApi.hpp"
#include "nosp/scene/WinnerScene.hpp"

#include "raylib.h"

#include <array>
#include <chrono>
#include <cstddef>
#include <cstdint>
#include <cstdio>
#include <filesystem>
#include <memory>
#include <string>
#include <vector>

namespace nosp::features {

namespace {

constexpr Color kBackground{ 18, 20, 24, 255 }; ///< the GUI's background colour (GuiRunning.cpp)
constexpr std::size_t kWindow = 120;            ///< frames in the panel's means
constexpr const char* kMeshNames[MixedScenes213::kMeshes] = { "T100k_1", "T100k_2", "T100k_3", "T250k_1", "T250k_2",
                                                              "T250k_3", "T500k_1", "T500k_2", "T500k_3" }; ///< the scene's mesh order
constexpr const char* kPath160 = "playground/_output/213_batched_cache_mixed_scenes/full/02_scenes/S160_mixed/S160_mixed.mix_1_o11090.path.txt";
constexpr const char* kPath640 = "playground/_output/213_batched_cache_mixed_scenes/full/02_scenes/S640_mixed/S640_mixed.mix_1_o11090.path.txt";

/// The last kWindow values of a series, and their mean.
struct Window213 {
    std::array<double, kWindow> values{};
    std::size_t count = 0, next = 0;
    void Push(double v) {
        values[next] = v;
        next = (next + 1) % kWindow;
        if (count < kWindow) ++count;
    }
    [[nodiscard]] double Mean() const {
        if (count == 0) return 0.0;
        double sum = 0.0;
        for (std::size_t i = 0; i < count; ++i) sum += values[i];
        return sum / static_cast<double>(count);
    }
};

/// The nine mesh names of the scene, as MixedScenes213::Load takes them.
std::vector<std::string> MeshNames() {
    std::vector<std::string> names;
    for (const char* n : kMeshNames) names.emplace_back(n);
    return names;
}

std::string TitleOf(std::size_t copies) {
    return "213 batched cache, mixed scenes, " + std::to_string(copies) + " copies";
}

class MixedScenesFeature213 final : public SceneFeature {
public:
    MixedScenesFeature213() : title_(TitleOf(160)) {}

    const char* Id() const noexcept override { return "213"; }
    const char* Title() const noexcept override { return title_.c_str(); }
    const char* Summary() const noexcept override {
        return "Copies of several different meshes share one scene (nine in the record, two to nine in a session), and each mesh has its own batched hide-mask cache; the record "
               "measured 0.41 to 0.50 of live culling's mean frame time at 160 and 640 copies (the app's own numbers are illustrative).";
    }
    const char* Limit() const noexcept override {
        return "Medians over camera paths, 95 % upper ends 0.47 to 0.52; a miss not answered in its frame is drawn whole, and the "
               "record reports its wrongly hidden pixels (0.80 % and 0.81 %) without judging them.";
    }

    bool Load(const scene::WinnerScene&, std::string& error, const ProgressFn& progress) override {
        big_ = false;
        return Reload(error, progress);
    }

    void Unload() override {
        mixed_.Unload();
        mixed_.SetMode(SharedBatchCache212::Mode::Cache);
        path_.clear();
        ResetPanel();
        loadError_.clear();
    }

    std::size_t ExtraMemoryBytes() const noexcept override { return mixed_.ExtraBytes(); }

    // Its own scene: the copies of nine meshes (not the nine-mesh scene of the plain pipeline), and its recorded walk-through.
    bool OwnScene() const noexcept override { return true; }
    std::size_t OwnPathLength() const noexcept override { return path_.size(); }
    bool CameraAt(std::size_t frame, Camera3D& out) const noexcept override {
        if (frame >= path_.size()) return false;
        out = PlainPipeline::PathCamera(path_[frame]);
        return true;
    }

    void Decide(const Camera3D& camera, float aspect) override {
        if (IsKeyPressed(KEY_N)) {
            big_ = !big_;
            std::string error;
            if (Reload(error, ProgressFn{})) {
                loadError_.clear();
            } else {
                loadError_ = error;
            }
        }
        if (!mixed_.Loaded()) return;
        if (IsKeyPressed(KEY_M)) {
            mixed_.SetMode(mixed_.GetMode() == SharedBatchCache212::Mode::Cache ? SharedBatchCache212::Mode::Frustum
                                                                               : SharedBatchCache212::Mode::Cache);
        }
        const auto t0 = std::chrono::steady_clock::now();
        mixed_.Decide(camera, aspect);
        stats_.decideUs = std::chrono::duration<double, std::micro>(std::chrono::steady_clock::now() - t0).count();
        stats_.objectsKept = static_cast<std::size_t>(mixed_.LastCounts().kept);
        stats_.objectsTotal = mixed_.CopyCount();
    }

    void Submit() override {
        if (!mixed_.Loaded()) return;
        const bool cacheMode = mixed_.GetMode() == SharedBatchCache212::Mode::Cache;

        if (cacheMode) {
            // The per-object frustum arm, timed every frame: the kept copies drawn whole. Cleared afterwards, so the
            // picture shown is the cache's.
            baseTimer_.Begin();
            const MixedScenes213::Live whole = mixed_.SubmitWhole();
            baseTimer_.End();
            baseline_ = FrameStats{};
            baseline_.decideUs = KeepUsSum();
            baseline_.gpuUs = baseTimer_.LastMicroseconds();
            baseline_.objectsKept = static_cast<std::size_t>(mixed_.LastCounts().kept);
            baseline_.objectsTotal = mixed_.CopyCount();
            baseline_.groupsDrawn = static_cast<std::size_t>(whole.groups);
            baseline_.trianglesDrawn = whole.triangles;
            baselineFrames_++;
            ClearBackground(kBackground);
        }

        timer_.Begin();
        mixed_.Submit();
        timer_.End();
        stats_.gpuUs = timer_.LastMicroseconds();

        // The counts of the frame read a few frames late (no wait on the frame in progress).
        const MixedScenes213::Live live = mixed_.ReadBackLagged();
        stats_.groupsDrawn = static_cast<std::size_t>(live.groups);
        stats_.trianglesDrawn = live.triangles;

        if (cacheMode) {
            answers_.Push(static_cast<double>(mixed_.LastCounts().answers));
            if (stats_.gpuUs >= 0.0) frameUs_.Push(stats_.decideUs + stats_.gpuUs);
        }
    }

    const FrameStats& Stats() const noexcept override { return stats_; }

    // The per-object frustum baseline's numbers: the last frame's, measured every frame in cache mode (from the first frame).
    // Not shown in the frustum mode (key M), where the picture is the baseline itself.
    const FrameStats* OwnBaselineStats() const noexcept override {
        return mixed_.GetMode() == SharedBatchCache212::Mode::Cache && baselineFrames_ > 0 ? &baseline_ : nullptr;
    }
    const char* OwnBaselineName() const noexcept override {
        return "per-object frustum culling (every copy drawn whole, mesh by mesh; measured every frame)";
    }

    const char* KeysHelp() const noexcept override {
        return "M: batched cache or per-object frustum culling   N: 160 or 640 copies";
    }

    /// The panel's live rows (shown, never recorded): the cache mode's counts and the means over the last kWindow frames.
    void LiveRows(std::vector<std::string>& rows) const override {
        char buf[160];
        if (!loadError_.empty()) {
            std::snprintf(buf, sizeof buf, "the copies did not load: %.80s", loadError_.c_str());
            rows.emplace_back(buf);
            return;
        }
        if (!mixed_.Loaded()) return;
        const MixedScenes213::Counts& c = mixed_.LastCounts();
        if (mixed_.GetMode() == SharedBatchCache212::Mode::Frustum) {
            std::snprintf(buf, sizeof buf, "per-object frustum culling: %llu of %zu copies kept, all drawn whole",
                          static_cast<unsigned long long>(c.kept), mixed_.CopyCount());
            rows.emplace_back(buf);
            return;
        }
        std::snprintf(buf, sizeof buf, "hits: %llu of %llu kept copies (%llu from the held answer)",
                      static_cast<unsigned long long>(c.hits), static_cast<unsigned long long>(c.kept),
                      static_cast<unsigned long long>(c.heldHits));
        rows.emplace_back(buf);
        std::snprintf(buf, sizeof buf, "answers: %llu this frame over %zu meshes (at most 16 each); mean over %zu frames: %.1f",
                      static_cast<unsigned long long>(c.answers), mixed_.MeshCount(), answers_.count, answers_.Mean());
        rows.emplace_back(buf);
        std::snprintf(buf, sizeof buf, "copies drawn whole: %llu this frame; served by an answer: %llu",
                      static_cast<unsigned long long>(c.whole), static_cast<unsigned long long>(c.served));
        rows.emplace_back(buf);
        std::snprintf(buf, sizeof buf, "batched network calls this frame: %llu (one per mesh with an answer)",
                      static_cast<unsigned long long>(c.batchedCalls));
        rows.emplace_back(buf);
        std::snprintf(buf, sizeof buf, "mean frame time over %zu frames: %.2f ms (decide + GPU)", frameUs_.count,
                      frameUs_.Mean() / 1000.0);
        rows.emplace_back(buf);
    }

private:
    /// Loads the path and the copies named by big_ (160 or 640); resets the panel's windows. False with the error.
    bool Reload(std::string& error, const ProgressFn& progress) {
        ResetPanel();
        // A session for 213 (interactive mode): its own camera path (02_scenes); else the recorded walk-through.
        const bool session = dataroot::ActiveFor("213");
        const std::string pathRel = session ? std::string("02_scenes/") + (big_ ? "S640" : "S160") + ".mix_1.path.txt"
                                            : std::string(big_ ? kPath640 : kPath160);
        const std::string pathPath = session ? dataroot::ResolveIdeaPath("213", pathRel) : render::ResolveAssetPath(pathRel);
        if (pathPath.empty() || (session && !std::filesystem::is_regular_file(pathPath))) {
            error = "camera path file missing: " + (pathPath.empty() ? pathRel : pathPath);
            return false;
        }
        std::string why;
        if (!scene::ReadCameraPath(pathPath, path_, why)) {
            error = why;
            return false;
        }
        const std::uint32_t copies = big_ ? 640u : 160u;
        const std::uint32_t seed = big_ ? MixedScenes213::kSeed640 : MixedScenes213::kSeed160;
        if (!mixed_.Load(MeshNames(), copies, seed, error, progress)) return false;
        title_ = TitleOf(mixed_.CopyCount());
        stats_.objectsTotal = mixed_.CopyCount();
        return true;
    }

    /// The frustum test time of all the caches in the last Decide, in microseconds.
    double KeepUsSum() const noexcept {
        double total = 0.0;
        for (std::size_t m = 0; m < mixed_.MeshCount(); ++m) total += mixed_.Cache(m).KeepUs();
        return total;
    }

    void ResetPanel() {
        stats_ = FrameStats{};
        baseline_ = FrameStats{};
        baselineFrames_ = 0;
        answers_ = Window213{};
        frameUs_ = Window213{};
    }

    MixedScenes213 mixed_;
    std::vector<scene::PathFrame> path_; ///< the camera path of the scene (mix_1 of idea 213's run)
    render::gl::GpuTimer timer_;         ///< the caches' Submit
    render::gl::GpuTimer baseTimer_;     ///< the frustum arm (cache mode, every frame); never nested with timer_
    FrameStats stats_{};
    FrameStats baseline_{};
    std::uint64_t baselineFrames_ = 0;
    Window213 answers_; ///< answers per frame over the meshes, cache mode
    Window213 frameUs_; ///< decide + GPU per frame, cache mode, frames whose GPU timer has finished
    bool big_ = false; ///< 640 copies (N switches)
    std::string loadError_;
    std::string title_;
};

} // namespace

std::unique_ptr<SceneFeature> MakeMixedScenes213() { return std::make_unique<MixedScenesFeature213>(); }

} // namespace nosp::features
