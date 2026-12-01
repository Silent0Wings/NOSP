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
    { "183", &MakeCurvedField183, "Hidden parts" },
    { "212", &MakeSharedBatch212, "Hidden parts" },
    { "213", &MakeMixedScenes213, "Hidden parts" },
    { "222", &MakeSineField222, "Hidden parts" },
    { "169", &MakeSunShadowTable169, "Shadows" },
    { "146", &MakeCasterTable146, "Shadows" },
    { "223", &MakeShadowRays223, "Shadows" },
    { "175", &MakeCombined175, "Whole frame" },
    { "220", &MakeOpacityStop220, "Whole frame" },
    { "232", &MakeSplatCells232, "Whole frame" },
    { "231", &MakeSplatOnion231, "Whole frame" },
    { "238", &MakeSplatCells238, "Whole frame" },
    { "164", &MakeTiledLights164, "Lights" },
    { "09", &MakeNodeWisePredictor09, "Ray tracing" },
    { "47", &MakeHybridSplit47, "Ray tracing" },
    { "56", &MakeSplitClassifier56, "Ray tracing" },
    { "75", &MakeRootSplitBvh75, "Ray tracing" },
    { "157", &MakeGridClassifier157, "Ray tracing" },
    { "205", &MakeGrowthRule205, "Ray tracing" },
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
                 "Recorded: the shadow pass 27 to 29 % faster than drawing all casters (item 198); 43 to 44 % faster than a "
                 "per-group test drawn as one multi-draw per object (idea 229, item 385)." };
    if (id == "175")
        return { "speed (whole shaded frame)",
                 "Recorded: the whole frame 30 % faster than the plain pipeline (27 % at the careful end), 12 to 15 % "
                 "faster than 169 alone (items 219, 221)." };
    if (id == "174")
        return { "speed, large scenes only",
                 "Recorded: 10 / 22 / 24 % faster than per-object frustum culling at 10 / 40 / 160 objects; against "
                 "168 alone 12 % slower at 10, level at 40, 5 % faster at 160 (items 203, 204)." };
    // Batch 2 (2026-11-21): sentences from each unit's checked report and its winner's records.
    if (id == "145")
        return { "speed",
                 "Recorded: 145 is 15.5 to 28.6 % faster than drawing the whole mesh (holes accepted by the owner); 147 "
                 "is 18.2 to 33.4 % faster with frame = max(GPU, CPU), but 29 to 52 % slower with GPU and CPU time added." };
    if (id == "149")
        return { "speed",
                 "Recorded: V3 (149) is 36.5 / 37.2 / 51.8 % faster than the whole mesh at T100k / T250k / T500k; V2 (160) "
                 "15.4 / 28.9 / 44.5 %; 165 40 to 52 % (its recorded run had a performance hiccup)." };
    if (id == "125")
        return { "speed (unearned)",
                 "Recorded: 13 to 25 % faster than the whole mesh, counting the CPU work; unearned, because a constant mask "
                 "is faster still." };
    if (id == "146")
        return { "speed (shadow pass)",
                 "Recorded: 48.7 to 54.7 % faster than a scalar flat frustum test (a weak baseline); 162: 32.7 / 38.7 / "
                 "46.3 % faster than the tuned AVX2 test." };
    if (id == "164")
        return { "speed (CPU list build, unearned)",
                 "Recorded: 42 to 44 % faster than the binned build and 87 % faster than no tiling; its lists hold 3.6 to "
                 "3.8 times the exact pairs, so the pass is unearned." };
    if (id == "09")
        return { "counted cost, not time",
                 "Recorded: about 6.5 % cheaper than the longest-axis tree (ratio 0.932 to 0.939, confirmed by idea 59); "
                 "its inference missed the 200 us budget." };
    if (id == "47")
        return { "counted cost, not time (loses to SAH)",
                 "Recorded: about 1 % MORE than the binned SAH tree (ratio 1.010 to 1.011, confirmed by idea 61): better "
                 "than the plain heuristic, not better than SAH." };
    if (id == "56")
        return { "counted cost, not time",
                 "Recorded: 0.2 to 0.5 % cheaper than SAH on 972 unseen directions (0.9946 to 0.9977); idea 62 confirms it "
                 "on re-jittered rays; not faster when timed (idea 58)." };
    if (id == "75")
        return { "counted cost; timed walk (81)",
                 "Recorded: 1.5 to 15.5 % less counted cost than the default SAH tree on 9 meshes (bunny 0.974); 81 timed "
                 "the walk 1.4 to 87 % faster than SAH on 26 meshes, leaving out the kNN lookup and the 153 prebuilt trees." };
    if (id == "157")
        return { "counted cost, not time",
                 "Recorded: split cost 0.9 % below axis-aligned SAH and 3.9 % below PCA on every seed; decision 1.5 us "
                 "mean, 2.0 us at p99 on the CPU." };
    if (id == "14")
        return { "counted cost, not time (in-sample)",
                 "Recorded: per view, the cheapest structure costs 5.69 % less counted work than tinybvh alone (in-sample: "
                 "chosen and scored on the same grid); timed, the choice gains nothing." };
    // Batch 3 (2026-11-27): sentences from the decisions file (items 265, 261, 323, 305); 180 is a mode of feature 149.
    if (id == "180")
        return { "speed (small meshes lose)",
                 "Recorded: the two-layer onion passes at all three size tiers against winner 160's setting, with the whole-mesh "
                 "draw as a second check (item 265); on the small tier it loses to the whole-mesh draw on fast motion. The "
                 "slowest 1 % of frames are about 2.4 to 4.7 times the median frame (item 327)." };
    if (id == "183")
        return { "speed (large self-hiding meshes)",
                 "Recorded: the curved field is 17 to 24 % faster than drawing the whole mesh on all five large meshes, scoring "
                 "cost counted (item 261)." };
    if (id == "212")
        return { "speed (many copies, mean frame)",
                 "Recorded: the batched shared cache's mean frame time is 67 to 69 % below idea 209's cache and 60 to 67 % below "
                 "live culling, at 160 and 640 copies (items 323, 327)." };
    if (id == "205")
        return { "speed (update time, 5 % quality limit)",
                 "Recorded: the growth rule's update time is 60 % lower than the engine rule's on fresh small meshes, with its "
                 "tree 2.6 % worse at the median (item 305); the limit is 5 %." };
    // Batch 4 (2026-11-29): sentences from the decisions file (items 330, 364, 368, 371).
    if (id == "213")
        return { "speed (mixed scenes, mean frame)",
                 "Recorded: the batched shared cache passes on mixed scenes of nine meshes at 160 and 640 copies, against live "
                 "culling, winner 168's tables and the fixed shared arm (item 330)." };
    if (id == "220")
        return { "speed (CPU splat renderer, stop at 97 % opaque)",
                 "Recorded: 25.5 to 32.3 % faster than the full blend on four real scenes, every judged view at 35 dB or more; "
                 "one CPU thread (item 364)." };
    // Batch 5 (2026-11-30): the splat line (items 400, 403; checks 236 and 237, item 404).
    if (id == "232")
        return { "speed (CPU splat renderer, cells and stop level per view)",
                 "Recorded: 4.1 to 6.9 % faster than the best fixed stop level of each of four real scenes, 11.4 to 19.1 % faster "
                 "than winner 220, every judged view at 30 dB or more; one CPU thread (item 403)." };
    if (id == "238")
        return { "speed (CPU splat renderer, cells and stop level per view, 28 dB floor)",
                 "Recorded: 3.8 to 7.1 % faster than the best fixed stop level at the same 28 dB floor on four real scenes, every "
                 "judged view at 28 dB or more; one CPU thread (decision 411)." };
    if (id == "231")
        return { "speed (CPU splat renderer, one cache for cells and stop level)",
                 "Recorded: 3.3, 2.0 and 2.4 % faster than the best fixed stop level on three real scenes, 0.3 % slower on the "
                 "garden (inside the 1.5 % tolerance), every judged view at 30 dB or more; one CPU thread (item 403)." };
    if (id == "222")
        return { "file size at equal speed",
                 "Recorded: a 5448-byte sine network in place of winner 183's 1879140-byte atlas, faster or equal on 4 of 5 "
                 "statues; it skips fewer triangles on four of them (item 368)." };
    if (id == "223")
        return { "speed (shadow rays, statues up to 1.1 million triangles)",
                 "Recorded: 3.1 to 13.0 % faster than plain any-hit shadow rays on 5 of 5 statues, scored and walked on the GPU; "
                 "it fails at 2.5 million triangles (items 362, 371)." };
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
