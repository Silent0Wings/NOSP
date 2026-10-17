// test_headroom_audit_model.cpp -- E08 model unit test (no window).
//
// Covers the plan's HTP row `e08_matches_audit_csv`: the final per-row means must
// equal the real `nosp_headroom_audit` output for the same dataset to 1e-9. The
// reference is `.ignore/benchmark_results/headroom_audit_bunny.csv`, read from
// disk -- never a number copied into the test. The test also walks every step of
// the accumulation level through the same invariant registry the panel draws, and
// prints the side-by-side table the report quotes.

#include "nosp/render/MeshAsset.hpp"
#include "nosp/render/example/StepPlayer.hpp"
#include "nosp/render/example/models/HeadroomAuditModel.hpp"
#include "nosp/render/example/ExampleShell.hpp"

#include <cmath>
#include <cstdio>
#include <sstream>
#include <string>
#include <utility>
#include <vector>
using nosp::render::example::AuditReferenceRow;
using nosp::render::example::HeadroomAuditModel;
using nosp::render::example::InvariantRegistry;
using nosp::render::example::StepPlayer;

class NullView final : public nosp::render::example::IStepView { public: void Draw(const nosp::render::example::IStepModel&, const nosp::render::example::StepPlayer&, const nosp::render::example::NarrationSink&, const nosp::render::example::InvariantRegistry&) override {} };

namespace {

int g_failures = 0;
int g_checks = 0;

#define CHECK(cond)                                                              \
    do {                                                                         \
        ++g_checks;                                                              \
        if (!(cond)) {                                                           \
            ++g_failures;                                                        \
            std::fprintf(stderr, "FAIL %s:%d: %s\n", __FILE__, __LINE__, #cond); \
        }                                                                        \
    } while (0)

double RowMean(const nosp::spatial::AuditReport& report, const std::string& name) {
    if (name == "oracle") return report.oracle.mean;
    if (name == "random") return report.random.mean;
    if (name == "best_constant") return report.bestConstant.stats.mean;
    if (name == "spatial_median") return report.spatialMedian.stats.mean;
    return 0.0;
}

} // namespace

int main() {
    nosp::render::MeshLoadResult mesh = nosp::render::LoadBunnyMesh();
    CHECK(mesh.ok);
    CHECK(!mesh.mesh.Empty());
    if (!mesh.ok || mesh.mesh.Empty()) {
        std::printf("headroom_audit_model: %d checks, %d failures (mesh unavailable)\n", g_checks,
                    g_failures);
        return 1;
    }

    HeadroomAuditModel model;
    CHECK(model.SetMesh(std::move(mesh.mesh), mesh.path));

    CHECK(model.DataLoaded());
    CHECK(model.DatasetStatus() == "loaded");
    CHECK(model.ViewCount() == 5000);
    CHECK(model.ShellCount() == 6);

    // 100 views per step (it was one step per view: 5000 steps, ~42 min).
    CHECK(model.StepCount(0) == 50);
    CHECK(model.StepCount(1) == 6);
    CHECK(model.LevelCount() == 2);

    // --- the HTP assertion: report means == the reference CSV ---------------
    // `nosp_headroom_audit` prints its CSVs with `%.6f` (verified: this model's
    // own tool writes the checked-in file byte-for-byte), so a correct
    // recomputation can only be bound to the CSV's 5e-7 printing quantum on the
    // RAW value. The check therefore asserts both: the raw difference is inside
    // that quantum, and the values rounded to the printed precision are EQUAL to
    // 1e-9. The raw figure is printed next to the CSV rather than hidden.
    CHECK(model.CanonicalReference().status == "loaded");
    CHECK(model.CanonicalMaxAbsDiff() >= 0.0);
    CHECK(model.CanonicalMaxAbsDiff() <= 5.0e-7); // half a printed 1e-6 step
    CHECK(model.CanonicalRoundedExact());
    CHECK(model.CanonicalCsvByteIdentical());

    std::printf("e08_matches_audit_csv: reference %s\n", model.CanonicalReference().path.c_str());
    std::printf("  %-16s %18s %18s %12s %18s\n", "row", "example (AuditHeadroom)",
                "reference CSV", "raw diff", "rounded to 6dp");
    for (const AuditReferenceRow& row : model.CanonicalReference().rows) {
        const double mine = RowMean(model.FullReport(), row.name);
        std::printf("  %-16s %18.9f %18.9f %12.3e %18.6f\n", row.name.c_str(), mine, row.mean,
                    std::fabs(mine - row.mean), std::round(mine * 1e6) / 1e6);
    }
    std::printf("  max raw difference: %.3e (the CSV prints 6 decimals, so its own quantum is "
                "5e-7); all 4 rows equal the CSV exactly at that printed precision: %s\n",
                model.CanonicalMaxAbsDiff(), model.CanonicalRoundedExact() ? "yes" : "no");

    CHECK(model.ShellWorstAbsDiff() >= 0.0);
    CHECK(model.ShellWorstAbsDiff() <= 5.0e-7);
    CHECK(model.AllShellsRoundedExact());
    std::printf("e08 shells: %zu distance shells, worst raw |report - csv| = %.3e, all equal at "
                "the printed precision: %s\n",
                model.ShellCount(), model.ShellWorstAbsDiff(),
                model.AllShellsRoundedExact() ? "yes" : "no");

    // --- invariants over every accumulated view ------------------------------
    InvariantRegistry invariants;
    model.RegisterInvariants(invariants);
    CHECK(!invariants.Overflowed());
    CHECK(invariants.Count() >= 6);

    StepPlayer player(model);
    player.BindInvariants(invariants);
    player.Restart();

    const std::size_t steps = model.StepCount(0);
    std::size_t redSteps = 0;
    for (std::size_t k = 0; k < steps; ++k) {
        player.SeekTo(k);
        if (!invariants.AllPass()) {
            if (redSteps == 0) {
                const auto* failure = invariants.FirstFailure();
                std::fprintf(stderr, "first red at step %zu: %s -- %s\n", k,
                             failure ? std::string(failure->name).c_str() : "?",
                             failure ? std::string(failure->detail).c_str() : "?");
            }
            ++redSteps;
        }
    }
    CHECK(redSteps == 0);
    CHECK(model.AccumulationComplete());
    CHECK(model.RunningN() == 5000);

    // The accumulated means equal the production report exactly at the last view.
    CHECK(model.RunningOracleMean() == model.FullReport().oracle.mean);
    CHECK(model.RunningBestConstantMean() == model.FullReport().bestConstant.stats.mean);
    CHECK(model.RunningSpatialMedianMean() == model.FullReport().spatialMedian.stats.mean);
    CHECK(model.RunningLearnable() == model.FullReport().learnable);
    std::printf("running means at view 5000: oracle %.9f  constant %.9f  median %.9f\n",
                model.RunningOracleMean(), model.RunningBestConstantMean(),
                model.RunningSpatialMedianMean());

    // Every views step accumulates exactly (k + 1) * 100 views.
    for (const std::size_t k : { std::size_t{ 0 }, std::size_t{ 9 }, std::size_t{ 49 } }) {
        player.SeekTo(k);
        CHECK(model.RunningN() == (k + 1) * HeadroomAuditModel::kViewsPerStep);
        CHECK(model.CanonicalIndexOf(0, k) == static_cast<std::int64_t>((k + 1) * 100 - 1));
    }

    // --- level 1: the distance shells ---------------------------------------
    // The shells level is a function of its step alone: its snapshot is the
    // same whether the views level was walked first or not (it used to inherit
    // the per-view sums, and started at 0 views / "gain 100 %" on its own).
    std::vector<std::string> shellsAfterViews;
    player.SetLevel(1);
    for (std::size_t s = 0; s < model.StepCount(1); ++s) {
        player.SeekTo(s);
        std::ostringstream os;
        model.WriteSnapshotJson(os);
        shellsAfterViews.push_back(os.str());
    }
    {
        HeadroomAuditModel fresh;
        nosp::render::MeshLoadResult freshMesh = nosp::render::LoadBunnyMesh();
        CHECK(fresh.SetMesh(std::move(freshMesh.mesh), freshMesh.path));
        InvariantRegistry freshInvariants;
        fresh.RegisterInvariants(freshInvariants);
        StepPlayer freshPlayer(fresh);
        freshPlayer.BindInvariants(freshInvariants);
        freshPlayer.Restart();
        freshPlayer.SetLevel(1);
        std::size_t differ = 0;
        for (std::size_t s = 0; s < fresh.StepCount(1); ++s) {
            freshPlayer.SeekTo(s);
            std::ostringstream os;
            fresh.WriteSnapshotJson(os);
            if (s >= shellsAfterViews.size() || os.str() != shellsAfterViews[s]) ++differ;
            CHECK(freshInvariants.AllPass());
        }
        CHECK(differ == 0);
    }
    player.SetLevel(1);
    CHECK(player.Level() == 1);
    CHECK(player.StepCount() == 6);
    for (std::size_t s = 0; s < model.StepCount(1); ++s) {
        player.SeekTo(s);
        CHECK(invariants.AllPass());
        CHECK(model.ShellMaxAbsDiff(s) >= 0.0);
        CHECK(model.ShellMaxAbsDiff(s) <= 5.0e-7);
        CHECK(model.ShellRoundedExact(s));
    }

    // --- snapshot determinism (framework contract) --------------------------
    player.SetLevel(0);
    player.SeekTo(17);
    std::ostringstream a;
    std::ostringstream b;
    model.WriteSnapshotJson(a);
    player.SeekTo(41);
    player.SeekTo(17);
    model.WriteSnapshotJson(b);
    CHECK(a.str() == b.str());

    // --- pinned P/F/A (plan §3.3) ------------------------------------------
    // 56 steps x 6 invariants = 336. Views level (50 steps): 3 always green
    // (150); the prefix check passes at 1000..4000 views (4) and is n/a on the
    // other 46; the full-audit and verdict checks pass at the last step (1 + 1)
    // and are n/a on 49 + 49. Shells level (6 steps): 3 green (18), the 3
    // per-view checks n/a (18). Pass 174, n/a 162.
    std::size_t pass = 0;
    std::size_t na = 0;
    for (std::uint32_t level = 0; level < model.LevelCount(); ++level) {
        player.SetLevel(level);
        for (std::size_t k = 0; k < model.StepCount(level); ++k) {
            player.SeekTo(k);
            for (std::size_t r = 0; r < invariants.ResultCount(); ++r) {
                const nosp::render::example::InvariantResult& res = invariants.Result(r);
                if (res.status == nosp::render::example::CheckStatus::Pass) ++pass;
                else if (res.status == nosp::render::example::CheckStatus::NotApplicable) ++na;
            }
        }
    }
    CHECK(pass == 174);
    CHECK(na == 162);

    std::printf("headroom_audit_model: %d checks, %d failures, %zu view steps walked\n",
                g_checks, g_failures, steps);
    {
        using nosp::render::example::ExampleShell;
        using nosp::render::example::ExampleShellConfig;
        NullView view;
        ExampleShellConfig config{};
        config.title = "E08 Headroom Audit";
        config.exampleId = "e08_headroom_audit";
        char arg0[] = "nosp_ex_headroom_audit";
        char arg1[] = "--verify-all-levels";
        char* argv[] = { arg0, arg1 };
        std::ostringstream out;
        std::ostringstream err;
        const int rc = ExampleShell::RunWithStreams(2, argv, model, view, config, &model, out, err);
        CHECK(rc == ExampleShell::kExitOk);
        CHECK(out.str().find("VERIFY OK (56 steps, 336 checks: 174 pass, 0 red, 162 n/a, 2 level(s))") != std::string::npos);
    }
    return (g_failures == 0) ? 0 : 1;
}
