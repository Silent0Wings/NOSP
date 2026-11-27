// Same-answers check of idea 212's batched shared cache (plan_app_ports_180_183_205_212.md, section 212).
//
// (1) Toy checks of the rule, no GL: the zone per distance shell, the validity ball, the key of two eyes in one zone, and the
//     answer order (screen size largest first, ties by the smaller copy; the first 16 answered).
// (2) The scene: S160_single, the mix_1 walk-through at test seed offset 5090 (idea 209's RUN 2: the path file
//     full/02_scenes/S160_single/S160_single.mix_1_o5090.path.txt that the parity stage drove, first path of the scene), run
//     from empty caches for the first 60 frames (as idea 209's parity pass, prime 0). Each frame's decisions are compared with
//     the winner's recorded `shared` arm (the same rule; 209's parity plans, read only): kept copies (ids), hits, misses, copies
//     served by an answer, copies drawn whole, and answers issued. Any difference is printed and fails with exit 1. The
//     reference file is playground/_output/209_many_copies_shared_cache_timed/full/06_parity/S160_single/S160_single_plans.csv
//     (RUN 1's full_run1 record used offset 2090, a different path, and is not comparable to this scene's path)
//     (columns: arm,frame,kept,hits,misses,answered,whole,calls,entries,mask_hash,kept_ids,...; answered = served, calls = answers).
//     The frames 0, 100, 200 and 300 are also printed (no winner's reference beyond frame 59 exists).
//
//   SameAnswers212 [S160|S640]        (default S160)
#include "nosp/features/PlainPipeline.hpp"
#include "nosp/features/SharedBatchCache212.hpp"
#include "nosp/render/MeshAsset.hpp"
#include "nosp/render/gl/GlApi.hpp"

#include "raylib.h"

#include <algorithm>
#include <cmath>
#include <cstdint>
#include <cstdio>
#include <fstream>
#include <set>
#include <sstream>
#include <string>
#include <vector>

namespace {

using nosp::features::Point212;
using nosp::features::SharedBatchCache212;
using nosp::features::SharedZone212;

constexpr const char* kReference212 = "playground/_output/209_many_copies_shared_cache_timed/full/06_parity/S160_single/S160_single_plans.csv";
constexpr std::size_t kParityFrames = 60;

int g_failures = 0;

void Expect(bool ok, const char* name) {
    std::printf("SAME_212 %s %s\n", name, ok ? "PASS" : "FAIL");
    if (!ok) ++g_failures;
}

/// The toy checks (no GL).
void ToyChecks() {
    const SharedZone212 z;
    const std::int64_t shells[8] = { -2, 0, 2, 4, 6, 8, 10, 12 };
    const double want[8] = { 2, 2, 2, 4, 8, 16, 32, 32 };
    bool zones = true;
    for (int i = 0; i < 8; ++i) zones = zones && std::fabs(nosp::features::SharedZoneOfShell212(shells[i], z) - want[i]) < 1e-9;
    Expect(zones, "zone_per_distance_shell");

    const Point212 rig{ 0, 0, 0 };
    Expect(nosp::features::SharedInside212(Point212{ 4, 0, 0 }, Point212{ 4, 0, 0 }, rig, 2.0f, z) &&
               !nosp::features::SharedInside212(Point212{ 8, 0, 0 }, Point212{ 4, 0, 0 }, rig, 2.0f, z),
           "validity_ball_distance_half_shell");

    const auto k1 = nosp::features::SharedKeyOf212(Point212{ 4.0f, 0.1f, 0.0f }, rig, 1.0f, z);
    const auto k2 = nosp::features::SharedKeyOf212(Point212{ 4.0f, 0.1f, 0.0f }, rig, 1.0f, z);
    Expect(k1.key == k2.key && k1.zone == k2.zone, "same_eye_same_key");

    std::vector<double> screen{ 0.1, 0.9, 0.5 };
    std::vector<std::uint32_t> copy{ 0, 1, 2 };
    std::vector<std::size_t> ranked;
    nosp::features::RankAnswers212(screen, copy, 2, ranked);
    Expect(ranked.size() == 2 && ranked[0] == 1 && ranked[1] == 2, "budget_answers_largest_screen_first");
    nosp::features::RankAnswers212(screen, copy, 16, ranked);
    Expect(ranked.size() == 3 && ranked[2] == 0, "every_candidate_ranked_when_under_budget");
    screen = { 0.5, 0.5 };
    copy = { 7, 3 };
    nosp::features::RankAnswers212(screen, copy, 1, ranked);
    Expect(ranked.size() == 1 && ranked[0] == 1, "tie_goes_to_the_smaller_copy");
}

/// One frame's decisions, as the reference file and the check print them.
struct FrameRow {
    std::uint64_t kept = 0, hits = 0, misses = 0, served = 0, whole = 0, answers = 0;
    std::set<std::uint32_t> keptIds;
};

/// The reference's shared-arm rows: frame -> row (only the first kParityFrames frames).
bool ReadReference(const std::string& rel, std::vector<FrameRow>& rows, std::string& error) {
    const std::string path = nosp::render::ResolveAssetPath(rel);
    std::ifstream in(path);
    if (path.empty() || !in) {
        error = "cannot read the winner's plans " + rel;
        return false;
    }
    rows.assign(kParityFrames, FrameRow{});
    std::vector<bool> seen(kParityFrames, false);
    std::string line;
    std::getline(in, line); // header
    while (std::getline(in, line)) {
        std::vector<std::string> f;
        std::string item;
        std::istringstream ss(line);
        while (std::getline(ss, item, ',')) f.push_back(item);
        if (f.size() < 11 || f[0] != "shared") continue;
        const std::size_t frame = std::stoul(f[1]);
        if (frame >= kParityFrames) continue;
        FrameRow& r = rows[frame];
        r.kept = std::stoull(f[2]);
        r.hits = std::stoull(f[3]);
        r.misses = std::stoull(f[4]);
        r.served = std::stoull(f[5]);
        r.whole = std::stoull(f[6]);
        r.answers = std::stoull(f[7]);
        std::istringstream ids(f[10]);
        while (std::getline(ids, item, ';')) {
            if (!item.empty()) r.keptIds.insert(static_cast<std::uint32_t>(std::stoul(item)));
        }
        seen[frame] = true;
    }
    for (const bool s : seen) {
        if (!s) {
            error = "the reference has no shared row for every parity frame";
            return false;
        }
    }
    return true;
}

} // namespace

int main(int argc, char** argv) {
    ToyChecks();

    const std::string sceneName = argc > 1 ? argv[1] : "S160";
    SetConfigFlags(FLAG_WINDOW_HIDDEN);
    InitWindow(64, 64, "212 same answers");
    std::string error;
    if (!nosp::render::gl::Load(error)) {
        std::printf("SAME_212 gl: %s\n", error.c_str());
        CloseWindow();
        return 1;
    }

    SharedBatchCache212 cache;
    const auto noProgress = nosp::features::ProgressFn{};
    if (!cache.Load(sceneName, error, noProgress)) {
        std::printf("SAME_212 load: %s\n", error.c_str());
        CloseWindow();
        return 1;
    }

    std::vector<FrameRow> reference;
    std::string refError;
    const bool haveReference = sceneName == "S160" && ReadReference(kReference212, reference, refError);
    if (!haveReference) std::printf("SAME_212 reference: %s (comparison skipped)\n", refError.c_str());

    const std::size_t frames = std::min<std::size_t>(cache.Path().size(), 300);
    std::size_t mismatches = 0;
    std::printf("frame kept hits misses served whole answers\n");
    for (std::size_t f = 0; f < frames; ++f) {
        const Camera3D camera = nosp::features::PlainPipeline::PathCamera(cache.Path()[f]);
        cache.Decide(camera, 1.0f); // the winner's 1024 x 1024 target
        const SharedBatchCache212::Counts& c = cache.LastCounts();
        FrameRow mine;
        mine.kept = c.kept;
        mine.hits = c.hits;
        mine.misses = c.misses;
        mine.served = c.served;
        mine.whole = c.whole;
        mine.answers = c.answers;
        for (const std::uint32_t k : cache.Kept()) mine.keptIds.insert(k);
        if (f == 0 || f == 100 || f == 200 || f == 300) {
            std::printf("%5zu %4llu %4llu %6llu %6llu %5llu %7llu\n", f, static_cast<unsigned long long>(mine.kept),
                        static_cast<unsigned long long>(mine.hits), static_cast<unsigned long long>(mine.misses),
                        static_cast<unsigned long long>(mine.served), static_cast<unsigned long long>(mine.whole),
                        static_cast<unsigned long long>(mine.answers));
        }
        if (haveReference && f < kParityFrames) {
            const FrameRow& r = reference[f];
            const bool same = mine.kept == r.kept && mine.hits == r.hits && mine.misses == r.misses && mine.served == r.served &&
                              mine.whole == r.whole && mine.answers == r.answers && mine.keptIds == r.keptIds;
            if (!same) {
                ++mismatches;
                if (mismatches <= 10) {
                    std::printf("MISMATCH frame %zu: mine kept %llu hits %llu misses %llu served %llu whole %llu answers %llu | "
                                "winner kept %llu hits %llu misses %llu served %llu whole %llu answers %llu\n",
                                f, static_cast<unsigned long long>(mine.kept), static_cast<unsigned long long>(mine.hits),
                                static_cast<unsigned long long>(mine.misses), static_cast<unsigned long long>(mine.served),
                                static_cast<unsigned long long>(mine.whole), static_cast<unsigned long long>(mine.answers),
                                static_cast<unsigned long long>(r.kept), static_cast<unsigned long long>(r.hits),
                                static_cast<unsigned long long>(r.misses), static_cast<unsigned long long>(r.served),
                                static_cast<unsigned long long>(r.whole), static_cast<unsigned long long>(r.answers));
                }
            }
        }
        cache.Submit(); // the cache's update, as the frame would make it
    }
    if (haveReference) {
        std::printf("SAME_212 parity frames=%zu mismatches=%zu\n", kParityFrames, mismatches);
        Expect(mismatches == 0, "shared_batch_equals_winner_shared_arm_first_60_frames");
    }
    std::printf("SAME_212 failures=%d\n", g_failures);
    cache.Unload();
    CloseWindow();
    return g_failures == 0 ? 0 : 1;
}
