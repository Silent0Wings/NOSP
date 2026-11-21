// Winner 171 as a runnable scene feature (step 4 of plan_app_runnable_winners.md): the visibility caches of onion4,
// the cache and the network in VisibilityCache171 (shared with winner 175). This file times the two parts and reports.
#include "nosp/features/SceneFeature.hpp"
#include "nosp/features/VisibilityCache171.hpp"
#include "nosp/render/gl/GlApi.hpp"

#include "rlgl.h"

#include <chrono>

namespace nosp::features {

namespace {

class VisibilityCacheFeature final : public SceneFeature {
public:
    const char* Id() const noexcept override { return "171"; }
    const char* Title() const noexcept override { return "171 visibility caches"; }
    const char* Summary() const noexcept override {
        return "Each object keeps the parts it drew from a few recent camera positions and reuses them; a new position "
               "runs idea 149's network on the GPU to pick the parts.";
    }
    const char* Limit() const noexcept override {
        return "May hide parts that are seen: about 0.1 to 0.4 % of visible pixels in the recorded checks.";
    }

    bool Load(const scene::WinnerScene& scene, std::string& error, const ProgressFn& progress) override {
        stats_ = FrameStats{};
        stats_.objectsTotal = scene.file.objects.size();
        return cache_.Load(scene, error, progress);
    }
    void Unload() override { cache_.Unload(); }

    std::size_t ExtraMemoryBytes() const noexcept override { return cache_.ExtraBytes(); }

    void Decide(const Camera3D& camera, float aspect) override {
        const auto t0 = std::chrono::steady_clock::now();
        cache_.Decide(camera, aspect);
        stats_.decideUs = std::chrono::duration<double, std::micro>(std::chrono::steady_clock::now() - t0).count();
        stats_.objectsKept = cache_.Kept().size();
        stats_.objectsTotal = cache_.ObjectCount();
    }

    void Submit() override {
        timer_.Begin();
        cache_.Submit();
        timer_.End();
        stats_.gpuUs = timer_.LastMicroseconds();
        // The panel's counts: three frames back (the GPU has finished them, so this read does not stall the frame).
        const VisibilityFrameCounts counts = cache_.ReadBackLagged();
        stats_.groupsDrawn = static_cast<std::size_t>(counts.groupsDrawn);
        stats_.trianglesDrawn = counts.trianglesDrawn;
    }

    const FrameStats& Stats() const noexcept override { return stats_; }

private:
    VisibilityCache171 cache_;
    render::gl::GpuTimer timer_;
    FrameStats stats_{};
};

} // namespace

std::unique_ptr<SceneFeature> MakeVisibilityCache171() { return std::make_unique<VisibilityCacheFeature>(); }

} // namespace nosp::features
