// Same-answers check of winner 14 (per-view structure choice), CPU only: the feature's counted core (StructureChoice14)
// against winner 14's own recorded per-view outputs (winning_ideas/_output/14_.../02_select/structures.nospstruct). Per view:
// the winner id, the tie mask, the margin, and for every counted structure its node tests, triangle tests and composite.
// Exact equality is expected (the same kernel, the same ray grid, the same builders).
// Not in CMake yet (a target needs CMakeLists.txt, which this step does not edit). Build by hand against nosp_core.lib
// (see the batch 2 report); run from the repository root:
//   check_structure_choice_14        8 views (every 750th of the 6000)
//   check_structure_choice_14 all    all 6000 views
// Prints the in-sample numbers too: the per-view pick against tinybvh alone (the best single structure).
#include "nosp/features/StructureChoice14.hpp"
#include "nosp/render/MeshAsset.hpp"
#include "nosp/spatial/StructureDatasetSchema.hpp"

#include <cstdio>
#include <cstring>
#include <string>
#include <vector>

using namespace nosp;
using namespace nosp::features;

int main(int argc, char** argv) {
    const bool all = argc > 1 && std::strcmp(argv[1], "all") == 0;
    const bool path = argc > 1 && std::strcmp(argv[1], "path") == 0; // the app's path: every kPathStride14-th view
    std::string error;

    std::vector<spatial::Triangle> tris;
    if (!LoadBunnyTriangles14(tris, error)) {
        std::printf("LOAD FAILED: %s\n", error.c_str());
        return 2;
    }
    const std::string sidecarPath = render::ResolveAssetPath(kSidecarPath14);
    spatial::StructureDataset ds;
    std::string why;
    if (sidecarPath.empty() || !spatial::StructureDatasetFile::Read(sidecarPath, ds, &why)) {
        std::printf("SIDECAR FAILED: %s\n", why.c_str());
        return 3;
    }
    const std::uint32_t fingerprint = spatial::StructCrc32(std::span<const std::uint8_t>(
        reinterpret_cast<const std::uint8_t*>(tris.data()), tris.size() * sizeof(spatial::Triangle)));
    std::printf("mesh: %zu triangles, fingerprint %s the sidecar's (%08x)\n", tris.size(),
                fingerprint == ds.header.meshFingerprint ? "matches" : "DIFFERS from", ds.header.meshFingerprint);

    std::vector<camera::OrbitPose> poses;
    if (!LoadRecordedPoses14(poses, error) || poses.size() != ds.views.size()) {
        std::printf("POSES FAILED: %s (poses %zu, sidecar views %zu)\n", error.c_str(), poses.size(), ds.views.size());
        return 4;
    }

    StructureChoice14 core;
    if (!core.Build(tris, error)) {
        std::printf("BUILD FAILED: %s\n", error.c_str());
        return 5;
    }

    // Sidecar-wide numbers (no tracing): mean counted cost per structure and the best single structure.
    std::vector<double> sum(spatial::kEntrantCount, 0.0);
    std::vector<std::size_t> count(spatial::kEntrantCount, 0);
    for (const spatial::StructViewEntry& v : ds.views) {
        for (std::size_t id = 0; id < spatial::kEntrantCount; ++id) {
            if (v.result.costs[id].status != spatial::ExportStatus::Ok) continue;
            sum[id] += v.result.costs[id].composite;
            ++count[id];
        }
    }
    std::uint16_t best = 0;
    for (std::uint16_t id = 1; id < spatial::kEntrantCount; ++id) {
        if (count[id] == 0 || id == 9) continue; // 9 = nosp-oracle, a per-view reference, never a single structure
        if (count[best] == 0 || sum[id] / count[id] < sum[best] / count[best]) best = id;
    }
    std::printf("best single structure over the sidecar: %s (mean composite %.0f); baseline in the feature: %s\n",
                std::string(spatial::EntrantName(best)).c_str(), sum[best] / count[best],
                std::string(spatial::EntrantName(kBaselineId14)).c_str());

    std::vector<std::size_t> frames;
    if (all) {
        for (std::size_t v = 0; v < ds.views.size(); ++v) frames.push_back(v);
    } else if (path) {
        for (std::size_t v = 0; v < ds.views.size(); v += kPathStride14) frames.push_back(v);
    } else {
        for (std::size_t v = 0; v < ds.views.size(); v += 750) frames.push_back(v);
    }

    std::size_t winnerMatches = 0, tieMatches = 0, marginMatches = 0, costMatches = 0, costChecked = 0;
    double sumPick = 0.0, sumBase = 0.0;
    std::size_t notBest = 0;
    for (std::size_t v : frames) {
        core.Evaluate(poses[v].camera);
        const spatial::StructureViewResult& mine = core.Result();
        const spatial::StructureViewResult& theirs = ds.views[v].result;
        const bool winnerOk = mine.winner == theirs.winner;
        const bool tieOk = mine.tieMask == theirs.tieMask;
        const bool marginOk = mine.marginPct == theirs.marginPct;
        bool costsOk = true;
        for (std::size_t id = 0; id < spatial::kEntrantCount; ++id) {
            if (id == 9) continue; // nosp-oracle: a per-view reference the sidecar measures; the feature does not build it
            const spatial::EntrantCost& a = mine.costs[id];
            const spatial::EntrantCost& b = theirs.costs[id];
            if (a.status != b.status) { costsOk = false; continue; }
            if (a.status != spatial::ExportStatus::Ok) continue;
            ++costChecked;
            if (a.nodeTests != b.nodeTests || a.triTests != b.triTests || a.composite != b.composite) costsOk = false;
        }
        winnerMatches += winnerOk;
        tieMatches += tieOk;
        marginMatches += marginOk;
        costMatches += costsOk;
        const double pick = theirs.costs[theirs.winner].composite;
        const double base = theirs.costs[kBaselineId14].composite;
        sumPick += pick;
        sumBase += base;
        notBest += theirs.winner != kBaselineId14;
        std::printf("view %4zu: winner %-12s (mine %-12s) tie %s margin %s | pick %.0f vs tinybvh %.0f (%.2f %% less) | costs %s\n",
                    v, std::string(spatial::EntrantName(theirs.winner)).c_str(),
                    std::string(spatial::EntrantName(mine.winner)).c_str(), tieOk ? "same" : "DIFFERS",
                    marginOk ? "same" : "DIFFER", pick, base, 100.0 * (1.0 - pick / base),
                    costsOk ? "same" : "DIFFER");
    }

    const std::size_t n = frames.size();
    std::printf("checked %zu views: winner same %zu, tie mask same %zu, margin same %zu, every counted cost same %zu "
                "(%zu structure costs compared exactly)\n",
                n, winnerMatches, tieMatches, marginMatches, costMatches, costChecked);
    if (all || path) {
        // The full sidecar's in-sample numbers, as the panel reports them (from the recorded per-view results).
        std::printf("checked views: view-dependence index %.4f, per-view pick %.3f %% below tinybvh alone (mean counted cost)\n",
                    static_cast<double>(notBest) / static_cast<double>(n), 100.0 * (1.0 - sumPick / sumBase));
    }
    const bool ok = winnerMatches == n && tieMatches == n && marginMatches == n && costMatches == n;
    std::printf("SAME ANSWERS 14: %s\n", ok ? "OK" : "DIFFERENT");
    return ok ? 0 : 1;
}
