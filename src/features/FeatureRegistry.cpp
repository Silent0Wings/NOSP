// The registry of runnable scene features and the "not built yet" entry. See SceneFeature.hpp.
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
    const char* category; ///< the GUI tab
};
// Menu order inside each tab follows this list. Batch 2 (owner, 2026-11-21): one unit per missing winner,
// a confirmation shown by its parent's unit (59 by 09, 61 by 47, 62 by 56, 81 by 75, 160 and 165 by 149,
// 147 by 145, 162 by 146).
constexpr Entry kEntries[] = {
    { "plain", &MakePlainFeature, "Hidden parts" },
    { "168", &MakeStoredTable168, "Hidden parts" },
    { "171", &MakeVisibilityCache171, "Hidden parts" },
    { "174", &MakeGpuBins174, "Hidden parts" },
    { "145", &MakeMeshTable145, "Hidden parts" },
    { "149", &MakeGpuVisibility149, "Hidden parts" },
    { "125", &MakeLiveCache125, "Hidden parts" },
    { "169", &MakeSunShadowTable169, "Shadows" },
    { "146", &MakeCasterTable146, "Shadows" },
    { "175", &MakeCombined175, "Whole frame" },
    { "164", &MakeTiledLights164, "Lights" },
    { "09", &MakeNodeWisePredictor09, "Ray tracing" },
    { "47", &MakeHybridSplit47, "Ray tracing" },
    { "56", &MakeSplitClassifier56, "Ray tracing" },
    { "75", &MakeRootSplitBvh75, "Ray tracing" },
    { "157", &MakeGridClassifier157, "Ray tracing" },
    { "14", &MakeStructureChoice14, "Structure choice" },
};

} // namespace

RecordedResult RecordedFor(std::string_view id) noexcept {
    // From .ignore/owner_decisions.md (the item is named in each sentence); never measured here.
    if (id == "plain") return { "the baseline", "Every winner below is compared to it." };
    if (id == "168")
        return { "speed",
                 "Recorded: 18 % faster than per-object frustum culling (16 % at the careful end), 47 % faster than "
                 "drawing everything (item 185)." };
    if (id == "171")
        return { "speed",
                 "Recorded: 35 % faster than per-object frustum culling at the worst size (12 % at the careful "
                 "end), 54 to 58 % faster than drawing everything (item 182)." };
    if (id == "169")
        return { "speed (shadow pass)",
                 "Recorded: the shadow pass 27 to 29 % faster than drawing all casters (item 198)." };
    if (id == "175")
        return { "speed (whole shaded frame)",
                 "Recorded: the whole frame 30 % faster than the plain pipeline (27 % at the careful end), 12 to 15 % "
                 "faster than 169 alone (items 219, 221)." };
    if (id == "174")
        return { "speed, large scenes only",
                 "Recorded: 10 / 22 / 24 % faster than per-object frustum culling at 10 / 40 / 160 objects; against "
                 "168 alone 12 % slower at 10, level at 40, 5 % faster at 160 (items 203, 204)." };
    return {};
}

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
        // A not-built entry says so in its summary; a built feature has its own.
        const bool built = std::string_view(f->Summary()) != "Not built yet.";
        out.push_back(FeatureInfo{ f->Id(), f->Title(), f->Summary(), built, e.category, f->OwnScene() });
    }
    return out;
}

} // namespace nosp::features
