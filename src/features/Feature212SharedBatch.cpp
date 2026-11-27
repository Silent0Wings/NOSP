// Idea 212 as a runnable scene feature (step 212 of plan_app_ports_180_183_205_212.md): the batched shared hide-mask cache
// of 160 or 640 copies of one mesh, beside the per-object frustum baseline. The logic is in SharedBatchCache212
// (src/features/SharedBatchCache212.cpp). This file times the two arms, keeps the panel's running windows and reports the
// frame's counts. Numbers are illustrative: the recorded result is in the registry.
//
// Timing: the baseline (the kept copies drawn whole) is drawn and timed every frame in cache mode, then the screen is
// cleared and the cache's picture is drawn and timed. The two GPU timers are never nested. The network dispatch is not
// timed on its own: it is inside the cache's GPU figure.
//
// Keys: M switches the picture between the batched cache and the frustum arm; N reloads the scene at 160 or 640 copies.
#include "nosp/features/SceneFeature.hpp"
#include "nosp/features/PlainPipeline.hpp"
#include "nosp/features/SharedBatchCache212.hpp"
#include "nosp/render/gl/GlApi.hpp"

#include "raylib.h"

#include <array>
#include <chrono>
#include <cstddef>
#include <cstdint>
#include <cstdio>
#include <memory>
#include <string>
#include <vector>

namespace nosp::features {

namespace {

constexpr Color kBackground{ 18, 20, 24, 255 }; ///< the GUI's background colour (GuiRunning.cpp)
constexpr std::size_t kWindow = 120;            ///< frames in the panel's means

/// The last kWindow values of a series, and their mean.
struct Window212 {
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

std::string TitleOf(std::size_t copies) {
    return "212 batched shared cache, " + std::to_string(copies) + " copies";
}

class SharedBatchFeature212 final : public SceneFeature {
public:
    SharedBatchFeature212() : title_(TitleOf(160)) {}

    const char* Id() const noexcept override { return "212"; }
    const char* Title() const noexcept override { return title_.c_str(); }
    const char* Summary() const noexcept override {
        return "The copies of one mesh share their hide masks: a frame's misses (at most 16) are worked out by one batched "
               "network call on the GPU, and each answer serves every copy whose eye lies in its zone.";
    }
    const char* Limit() const noexcept override {
        return "Single-mesh scenes with uniform scale only; a miss not answered in its frame is drawn whole.";
    }

    bool Load(const scene::WinnerScene& scene, std::string& error, const ProgressFn& progress) override {
        big_ = scene.name.find("640") != std::string::npos;
        return Reload(error, progress);
    }

    void Unload() override {
        cache_.Unload();
        cache_.SetMode(SharedBatchCache212::Mode::Cache);
        ResetPanel();
        loadError_.clear();
    }

    std::size_t ExtraMemoryBytes() const noexcept override { return cache_.ExtraBytes(); }

    // Its own scene: the copies of one mesh (not the nine-mesh scene), and its recorded walk-through.
    bool OwnScene() const noexcept override { return true; }
    std::size_t OwnPathLength() const noexcept override { return cache_.Path().size(); }
    bool CameraAt(std::size_t frame, Camera3D& out) const noexcept override {
        if (frame >= cache_.Path().size()) return false;
        out = PlainPipeline::PathCamera(cache_.Path()[frame]);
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
        if (!cache_.Loaded()) return;
        if (IsKeyPressed(KEY_M)) {
            cache_.SetMode(cache_.GetMode() == SharedBatchCache212::Mode::Cache ? SharedBatchCache212::Mode::Frustum
                                                                               : SharedBatchCache212::Mode::Cache);
        }
        const auto t0 = std::chrono::steady_clock::now();
        cache_.Decide(camera, aspect);
        stats_.decideUs = std::chrono::duration<double, std::micro>(std::chrono::steady_clock::now() - t0).count();
        stats_.objectsKept = cache_.Kept().size();
        stats_.objectsTotal = cache_.ObjectCount();
    }

    void Submit() override {
        if (!cache_.Loaded()) return;
        const bool cacheMode = cache_.GetMode() == SharedBatchCache212::Mode::Cache;

        if (cacheMode) {
            // The per-object frustum arm, timed every frame: the kept copies drawn whole. Cleared afterwards, so the
            // picture shown is the cache's.
            baseTimer_.Begin();
            const SharedBatchCache212::Live whole = cache_.SubmitWhole();
            baseTimer_.End();
            baseline_ = FrameStats{};
            baseline_.decideUs = cache_.KeepUs();
            baseline_.gpuUs = baseTimer_.LastMicroseconds();
            baseline_.objectsKept = cache_.Kept().size();
            baseline_.objectsTotal = cache_.ObjectCount();
            baseline_.groupsDrawn = static_cast<std::size_t>(whole.groups);
            baseline_.trianglesDrawn = whole.triangles;
            baselineFrames_++;
            ClearBackground(kBackground);
        }

        timer_.Begin();
        cache_.Submit();
        timer_.End();
        stats_.gpuUs = timer_.LastMicroseconds();

        // The counts of the frame read a few frames late (no wait on the frame in progress).
        const SharedBatchCache212::Live live = cache_.ReadBackLagged();
        stats_.groupsDrawn = static_cast<std::size_t>(live.groups);
        stats_.trianglesDrawn = live.triangles;

        if (cacheMode) {
            answers_.Push(static_cast<double>(cache_.LastCounts().answers));
            if (stats_.gpuUs >= 0.0) frameUs_.Push(stats_.decideUs + stats_.gpuUs);
        }
    }

    const FrameStats& Stats() const noexcept override { return stats_; }

    // The per-object frustum baseline's numbers: the last frame's, measured every frame in cache mode (from the first frame).
    // Not shown in the frustum mode (key M), where the picture is the baseline itself.
    const FrameStats* OwnBaselineStats() const noexcept override {
        return cache_.GetMode() == SharedBatchCache212::Mode::Cache && baselineFrames_ > 0 ? &baseline_ : nullptr;
    }
    const char* OwnBaselineName() const noexcept override {
        return "per-object frustum culling (every copy drawn whole; measured every frame)";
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
        if (!cache_.Loaded()) return;
        if (cache_.GetMode() == SharedBatchCache212::Mode::Frustum) {
            std::snprintf(buf, sizeof buf, "per-object frustum culling: %zu of %zu copies kept, all drawn whole",
                          cache_.Kept().size(), cache_.ObjectCount());
            rows.emplace_back(buf);
            return;
        }
        const SharedBatchCache212::Counts& c = cache_.LastCounts();
        std::snprintf(buf, sizeof buf, "hits: %llu of %llu kept copies (%llu from the held answer)",
                      static_cast<unsigned long long>(c.hits), static_cast<unsigned long long>(c.kept),
                      static_cast<unsigned long long>(c.heldHits));
        rows.emplace_back(buf);
        std::snprintf(buf, sizeof buf, "answers: %llu this frame (at most 16); mean over %zu frames: %.1f",
                      static_cast<unsigned long long>(c.answers), answers_.count, answers_.Mean());
        rows.emplace_back(buf);
        std::snprintf(buf, sizeof buf, "copies drawn whole: %llu this frame; served by an answer: %llu",
                      static_cast<unsigned long long>(c.whole), static_cast<unsigned long long>(c.served));
        rows.emplace_back(buf);
        std::snprintf(buf, sizeof buf, "store: %zu of %zu answers in use; emptied %llu times (no free answer)",
                      cache_.SlotsUsed(), cache_.SlotCount(), static_cast<unsigned long long>(cache_.Resets()));
        rows.emplace_back(buf);
        std::snprintf(buf, sizeof buf, "mean frame time over %zu frames: %.2f ms (decide + GPU)", frameUs_.count,
                      frameUs_.Mean() / 1000.0);
        rows.emplace_back(buf);
    }

private:
    /// Loads the copies named by big_ (160 or 640); resets the panel's windows. False with the error.
    bool Reload(std::string& error, const ProgressFn& progress) {
        ResetPanel();
        if (!cache_.Load(big_ ? "640" : "160", error, progress)) return false;
        title_ = TitleOf(cache_.ObjectCount());
        stats_.objectsTotal = cache_.ObjectCount();
        return true;
    }

    void ResetPanel() {
        stats_ = FrameStats{};
        baseline_ = FrameStats{};
        baselineFrames_ = 0;
        answers_ = Window212{};
        frameUs_ = Window212{};
    }

    SharedBatchCache212 cache_;
    render::gl::GpuTimer timer_;     ///< the cache's Submit
    render::gl::GpuTimer baseTimer_; ///< the frustum arm (cache mode, every frame); never nested with timer_
    FrameStats stats_{};
    FrameStats baseline_{};
    std::uint64_t baselineFrames_ = 0;
    Window212 answers_;  ///< answers per frame, cache mode
    Window212 frameUs_;  ///< decide + GPU per frame, cache mode, frames whose GPU timer has finished
    bool big_ = false;  ///< 640 copies (N switches)
    std::string loadError_;
    std::string title_;
};

} // namespace

std::unique_ptr<SceneFeature> MakeSharedBatch212() { return std::make_unique<SharedBatchFeature212>(); }

} // namespace nosp::features
