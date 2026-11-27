// Same-answers check of winner 180's two-layer rule as the app runs it (feature 149's mode TwoLayer180; plan
// .ignore/implementation/plan_app_ports_180_183_205_212.md, section 180). Host only: no window, no GL.
//
// Input: the winner's recorded eyes that its rule check replays (winning_ideas/180_two_layer_prefetch_onion/tests/data/
// zone_edge_eyes.txt: held-out views of winner 160's path, with frames that sit on a zone edge). Each view is one
// rule run from empty state, as the app resets it on a new view.
//
// Checks (exit 0 when all hold):
//   1. layer 2 off (chain 0, no ahead-centred miss, no retired lists, no widening) gives winner 160's V2 decisions on
//      every frame: a network run exactly when V2's zone test misses, drawing its one list, no prefetch;
//   2. the two-layer setting keeps its own invariants on every frame: at most 1 + chain network runs and chain prefetches,
//      the runs fill distinct lists inside the physical lists, layer 1's run fills the list the frame draws;
//   3. the winner's per-frame decisions (the reference, below) equal the rule's, frame by frame, for every view.
// Reported only (never a criterion): the frames whose camera lies outside its serving anchor's zone, the counts per view.
//
// Reference: tests/features/data/ref_180_zone_edge.txt by default, or the file named by the environment variable
// NOSP_REF_180. It is required: a missing or empty file is FAILED (exit 1). '#' lines are comments. Every other line has
// six integers, one row per camera frame of every view, in the eyes file's order:
//   view frame layer1 prefetches promotion draw
//   view      the view id (the eyes file's first column)
//   frame     the frame index within the view, from 0
//   layer1    1 when layer 1 runs the network this frame (the run that fills the drawn list), else 0
//   prefetches the prefetch runs issued this frame (0 .. the chain length)
//   promotion 1 when a spare list served the frame (promoted into layer 1), else 0
//   draw      the physical list the frame draws
// Winner's tool, per-frame output (run from the repository root; the flags are winner 180's two160 arm, configs/two_layer.json,
// and the port's defaults in TwoLayer180.hpp):
//   build-variants\x180\bin\nosp_x180_rule_check.exe --eyes winning_ideas\180_two_layer_prefetch_onion\tests\data\zone_edge_eyes.txt
//     --mode arc2 --anchors 1 --zone-deg 2 --shells-per-octave 2 --store ring --lead 2 --split 1 --share 0.25 --margin 0.1
//     --accel 1 --keep-retired 1 --sleep-window 64 --sleep-min 8 --sleep-frames 64 --miss-ahead 1 --wide-steps 1
//     --zone-max-deg 4 --chain 2 --chain-frames 8 --same-frame 1 --retire-miss 1 --passes 1 > tool_frames.csv
// Its CSV columns map to the reference as: view, frame, run -> layer1, n -> prefetches, spare_hit -> promotion, list -> draw.
//
//   nosp_check_180 [eyes-file]        (CTest runs it from the repository root)
#include "nosp/features/TwoLayer180.hpp"

#include <cstdint>
#include <cstdio>
#include <cstdlib>
#include <fstream>
#include <string>
#include <vector>

namespace {

namespace tl = nosp::features::twolayer180;

constexpr const char* kDefaultEyes = "winning_ideas/180_two_layer_prefetch_onion/tests/data/zone_edge_eyes.txt";
constexpr const char* kDefaultReference180 = "tests/features/data/ref_180_zone_edge.txt";

struct View {
    long id = -1;
    std::vector<tl::Vec3f> eyes;
};

/// One reference row: the winner's decisions for one frame of one view (see the header).
struct RefRow {
    long view = -1, frame = -1, draw = -1;
    int layer1 = 0, prefetches = 0, promotion = 0;
};

/// Reads the eyes file: "# rig X Y Z unit U", a header, then "view,frame,x,y,z". Frame 0 starts a view (the flow lists
/// its first view twice, as the winner's reader does), and so does a change of view number.
bool ReadEyes(const std::string& path, tl::Vec3f& rig, std::vector<View>& views, std::string& error) {
    std::ifstream in(path);
    if (!in) {
        error = "cannot open " + path;
        return false;
    }
    bool haveRig = false;
    std::string line;
    while (std::getline(in, line)) {
        if (line.rfind("# rig", 0) == 0) {
            float x = 0.0f, y = 0.0f, z = 0.0f;
            if (std::sscanf(line.c_str(), "# rig %f %f %f", &x, &y, &z) != 3) {
                error = "bad rig line in " + path;
                return false;
            }
            rig = tl::Vec3f{ x, y, z };
            haveRig = true;
            continue;
        }
        if (line.empty() || line[0] == '#' || line[0] == 'v') continue;
        long view = 0, frame = 0;
        float x = 0.0f, y = 0.0f, z = 0.0f;
        if (std::sscanf(line.c_str(), "%ld,%ld,%f,%f,%f", &view, &frame, &x, &y, &z) != 5) {
            error = "bad eyes line: " + line;
            return false;
        }
        if (views.empty() || views.back().id != view || frame == 0) views.push_back(View{ view, {} });
        views.back().eyes.push_back(tl::Vec3f{ x, y, z });
    }
    if (!haveRig) {
        error = "no rig line in " + path;
        return false;
    }
    if (views.empty()) {
        error = "no eyes in " + path;
        return false;
    }
    return true;
}

/// Reads the per-frame reference (see the header): "view frame layer1 prefetches promotion draw" per frame.
bool ReadReference(const std::string& path, std::vector<RefRow>& rows, std::string& error) {
    std::ifstream in(path);
    if (!in) {
        error = "reference file missing: " + path;
        return false;
    }
    std::string line;
    while (std::getline(in, line)) {
        if (line.empty() || line[0] == '#') continue;
        RefRow r;
        if (std::sscanf(line.c_str(), "%ld %ld %d %d %d %ld", &r.view, &r.frame, &r.layer1, &r.prefetches, &r.promotion,
                        &r.draw) != 6) {
            error = "malformed reference row: " + line;
            return false;
        }
        rows.push_back(r);
    }
    if (rows.empty()) {
        error = "reference has no rows: " + path;
        return false;
    }
    return true;
}

} // namespace

int main(int argc, char** argv) {
    const std::string path = argc > 1 ? argv[1] : kDefaultEyes;
    tl::Vec3f rig;
    std::vector<View> views;
    std::string error;
    if (!ReadEyes(path, rig, views, error)) {
        std::fprintf(stderr, "same answers 180: %s\n", error.c_str());
        return 2;
    }
    const char* refEnv = std::getenv("NOSP_REF_180");
    const std::string refPath = refEnv != nullptr ? refEnv : kDefaultReference180;
    std::vector<RefRow> reference;
    if (!ReadReference(refPath, reference, error)) {
        std::printf("same answers 180: FAILED. %s\n", error.c_str());
        return 1;
    }

    const tl::Config gated = tl::GatedConfig();
    tl::Config layer1Only = gated; // layer 2 off: winner 160's V2 setting, no ahead-centred miss, no retired lists
    layer1Only.chain = 0;
    layer1Only.missAhead = false;
    layer1Only.retireMiss = false;
    layer1Only.wideSteps = 0;

    tl::Rule rule;
    std::uint64_t frames = 0, v2Runs = 0, mismatches = 0, invariant = 0, outside = 0, refMismatch = 0;
    std::uint64_t tot1 = 0, totPf = 0, totPromo = 0, totSleeps = 0, totUsed = 0, totWasted = 0;
    std::size_t refIdx = 0;
    int refShown = 0;

    for (std::size_t vi = 0; vi < views.size(); ++vi) {
        const View& view = views[vi];
        frames += view.eyes.size();

        // 1. layer 2 off against winner 160's V2 decisions
        rule.Reset(layer1Only);
        bool haveLast = false;
        tl::Vec3f lastEye;
        std::uint32_t idx = 0;
        for (const tl::Vec3f& e : view.eyes) {
            const bool v2Run = !haveLast || !tl::InsideBallF(e, lastEye, rig, gated.zoneDeg, gated.shellsPerOctave);
            if (v2Run) {
                haveLast = true;
                lastEye = e;
                ++v2Runs;
            }
            const tl::Frame f = rule.Step(e, rig, idx++);
            const std::uint32_t wantRuns = v2Run ? 1u : 0u;
            if (f.layer1 != v2Run || f.runCount != wantRuns || f.Prefetches() != 0 || f.drawList != 0) ++mismatches;
        }

        // 2. the two-layer setting, frame by frame
        rule.Reset(gated);
        idx = 0;
        for (const tl::Vec3f& e : view.eyes) {
            const tl::Frame f = rule.Step(e, rig, idx++);

            // 3. the winner's decisions of this frame, field by field (a missing or extra row is a mismatch too)
            if (refIdx >= reference.size()) {
                ++refMismatch;
            } else {
                const RefRow& r = reference[refIdx++];
                const int layer1 = f.layer1 ? 1 : 0, promotion = f.spareHit ? 1 : 0;
                const int prefetches = static_cast<int>(f.Prefetches());
                if (r.view != view.id || r.frame != static_cast<long>(idx - 1) || r.layer1 != layer1 ||
                    r.prefetches != prefetches || r.promotion != promotion || r.draw != static_cast<long>(f.drawList)) {
                    ++refMismatch;
                    if (refShown < 10) {
                        ++refShown;
                        std::printf("reference differs at view %ld frame %ld: rule layer1 %d prefetches %d promotion %d draw %u; "
                                    "reference view %ld frame %ld layer1 %d prefetches %d promotion %d draw %ld\n",
                                    view.id, static_cast<long>(idx - 1), layer1, prefetches, promotion,
                                    static_cast<unsigned>(f.drawList), r.view, r.frame, r.layer1, r.prefetches, r.promotion, r.draw);
                    }
                }
            }

            if (f.runCount > 1 + gated.chain || f.Prefetches() > gated.chain) ++invariant;
            if (f.drawList >= gated.anchors + gated.chain) ++invariant;
            for (std::uint32_t i = 0; i < f.runCount; ++i) {
                if (f.runs[i].list >= gated.anchors + gated.chain) ++invariant;
                for (std::uint32_t j = 0; j < i; ++j) {
                    if (f.runs[i].list == f.runs[j].list) ++invariant;
                }
            }
            if (f.layer1 && (f.runCount == 0 || f.runs[0].list != f.drawList)) ++invariant;
            if (!tl::InsideBallF(e, f.servingEye, rig, f.servingZoneDeg, gated.shellsPerOctave)) ++outside;
        }
        const tl::Counts& c = rule.Totals();
        tot1 += c.layer1Runs;
        totPf += c.prefetchRuns;
        totPromo += c.promotions;
        totSleeps += c.sleeps;
        totUsed += c.prefetchUsed;
        totWasted += c.prefetchWasted;
        std::printf("view %ld frames %zu layer1 %llu prefetch %llu promotions %llu wasted %llu sleeps %llu\n", view.id,
                    view.eyes.size(), static_cast<unsigned long long>(c.layer1Runs),
                    static_cast<unsigned long long>(c.prefetchRuns), static_cast<unsigned long long>(c.promotions),
                    static_cast<unsigned long long>(c.prefetchWasted), static_cast<unsigned long long>(c.sleeps));
    }
    refMismatch += reference.size() - refIdx; // rows the rule did not produce

    const bool ok = mismatches == 0 && invariant == 0 && refMismatch == 0;
    std::printf("same answers 180: %s. views %zu, frames %llu. Layer 2 off against V2: %llu frames differ (V2 network runs %llu). "
                "Two-layer setting: layer-1 runs %llu, prefetch runs %llu (used %llu, wasted %llu), promotions %llu, sleeps %llu, "
                "invariant violations %llu. Reference rows differing: %llu. Frames with the camera outside its serving zone: %llu "
                "(reported only).\n",
                ok ? "ok" : "FAILED", views.size(), static_cast<unsigned long long>(frames),
                static_cast<unsigned long long>(mismatches), static_cast<unsigned long long>(v2Runs),
                static_cast<unsigned long long>(tot1), static_cast<unsigned long long>(totPf),
                static_cast<unsigned long long>(totUsed), static_cast<unsigned long long>(totWasted),
                static_cast<unsigned long long>(totPromo), static_cast<unsigned long long>(totSleeps),
                static_cast<unsigned long long>(invariant), static_cast<unsigned long long>(refMismatch),
                static_cast<unsigned long long>(outside));
    return ok ? 0 : 1;
}
