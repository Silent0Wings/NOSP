// The plain baseline as a SceneFeature: PlainPipeline (step 2) behind the shared interface.
#include "nosp/features/SceneFeature.hpp"

namespace nosp::features {

namespace {

class PlainFeature final : public SceneFeature {
public:
    const char* Id() const noexcept override { return "plain"; }
    const char* Title() const noexcept override { return "Plain pipeline (baseline)"; }
    const char* Summary() const noexcept override {
        return "Per-object frustum culling: every object in view draws all its parts. Every winner is compared to it.";
    }
    const char* Limit() const noexcept override { return "The baseline: no stored lists, no caches."; }
    bool Load(const scene::WinnerScene& scene, std::string& error, const ProgressFn& progress) override {
        if (progress) progress("plain pipeline: GPU buffers", 0.0f);
        const bool ok = plain_.Load(scene, error);
        if (progress) progress("plain pipeline: ready", 1.0f);
        return ok;
    }
    void Unload() override { plain_.Unload(); }
    void Decide(const Camera3D& camera, float aspect) override { plain_.Decide(camera, aspect); }
    void Submit() override { plain_.Submit(); }
    const FrameStats& Stats() const noexcept override { return plain_.Stats(); }

private:
    PlainPipeline plain_;
};

} // namespace

std::unique_ptr<SceneFeature> MakePlainFeature() { return std::make_unique<PlainFeature>(); }

} // namespace nosp::features
