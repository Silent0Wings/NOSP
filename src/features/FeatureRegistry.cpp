// The registry of runnable scene features and the "not built yet" placeholder. See SceneFeature.hpp.
#include "nosp/features/SceneFeature.hpp"

namespace nosp::features {

namespace {

class NotBuiltFeature final : public SceneFeature {
public:
    NotBuiltFeature(const char* id, const char* title, const char* step) : id_(id), title_(title), step_(step) {}
    const char* Id() const noexcept override { return id_; }
    const char* Title() const noexcept override { return title_; }
    const char* Summary() const noexcept override { return "Not built yet."; }
    const char* Limit() const noexcept override { return ""; }
    bool Load(const scene::WinnerScene&, std::string& error, const ProgressFn&) override {
        error = std::string(title_) + ": not built yet (" + step_ + " of plan_app_runnable_winners.md)";
        return false;
    }
    void Unload() override {}
    void Decide(const Camera3D&, float) override {}
    void Submit() override {}
    const FrameStats& Stats() const noexcept override { return stats_; }

private:
    const char* id_;
    const char* title_;
    const char* step_;
    FrameStats stats_{};
};

using Factory = std::unique_ptr<SceneFeature> (*)();
struct Entry {
    const char* id;
    Factory make;
};
constexpr Entry kEntries[] = {
    { "plain", &MakePlainFeature },
    { "168", &MakeStoredTable168 },
    { "171", &MakeVisibilityCache171 },
    { "169", &MakeSunShadowTable169 },
    { "175", &MakeCombined175 },
    { "174", &MakeGpuBins174 },
};

} // namespace

std::unique_ptr<SceneFeature> MakeNotBuiltFeature(const char* id, const char* title, const char* step) {
    return std::make_unique<NotBuiltFeature>(id, title, step);
}

std::unique_ptr<SceneFeature> MakeFeature(std::string_view id) {
    for (const Entry& e : kEntries) {
        if (id == e.id) return e.make();
    }
    return nullptr;
}

std::vector<FeatureInfo> FeatureList() {
    std::vector<FeatureInfo> out;
    for (const Entry& e : kEntries) {
        const auto f = e.make();
        // A placeholder says so in its summary; a built feature has its own.
        const bool built = std::string_view(f->Summary()) != "Not built yet.";
        out.push_back(FeatureInfo{ f->Id(), f->Title(), f->Summary(), built });
    }
    return out;
}

} // namespace nosp::features
