// Tests for nosp::spatial::HeadroomAudit + the nosp_headroom_audit CLI
// (backlog headroom-ceiling-precheck, plan_headroom_ceiling_precheck.md §5).
// Self-contained CHECK harness (house pattern).

#include "nosp/render/MeshAsset.hpp"
#include "nosp/spatial/DatasetSchema.hpp"
#include "nosp/spatial/HeadroomAudit.hpp"

#include <algorithm>
#include <cmath>
#include <cstdio>
#include <cstdlib>
#include <filesystem>
#include <fstream>
#include <limits>
#include <string>
#include <vector>

using namespace nosp::spatial;
namespace fs = std::filesystem;

namespace {

int g_failures = 0;
int g_checks = 0;

#define CHECK(cond)                                                                  \
    do {                                                                             \
        ++g_checks;                                                                  \
        if (!(cond)) {                                                               \
            ++g_failures;                                                            \
            std::fprintf(stderr, "FAIL %s:%d: %s\n", __FILE__, __LINE__, #cond);     \
        }                                                                            \
    } while (0)

#define CHECK_NEAR(a, b, tol) CHECK(std::fabs(double(a) - double(b)) <= double(tol))

constexpr float kInf = std::numeric_limits<float>::infinity();

/// Record with every cell at `fill` x SAH (SAH = 100).
DatasetRecord Rec(std::uint32_t id, float fill) {
    DatasetRecord r{};
    r.pose.viewpointId = id;
    r.sahCost = 100.0f;
    for (auto& c : r.costVector) c = fill * 100.0f;
    return r;
}

void TestConstantCellArgmin() {
    // 4 views; cell 10 averages 0.95, cell 20 averages 0.97, everything else 1.10.
    std::vector<DatasetRecord> recs;
    const float c10[4] = { 0.90f, 1.00f, 0.95f, 0.95f };
    const float c20[4] = { 0.97f, 0.97f, 0.97f, 0.97f };
    for (std::uint32_t i = 0; i < 4; ++i) {
        DatasetRecord r = Rec(i, 1.10f);
        r.costVector[10] = c10[i] * 100.0f;
        r.costVector[20] = c20[i] * 100.0f;
        recs.push_back(r);
    }
    const AuditReport rep = AuditHeadroom(recs, AuditConfig{});
    CHECK(rep.bestConstant.valid);
    CHECK(rep.bestConstant.index == 10u);
    CHECK_NEAR(rep.bestConstant.stats.mean, 0.95, 1e-6);
    CHECK(rep.bestConstant.axis == 0);
    CHECK_NEAR(rep.bestConstant.t, 10.0 / 50.0, 1e-6);
    // Oracle per view = min(c10, c20) -> {0.90, 0.97, 0.95, 0.95} -> mean 0.9425.
    CHECK_NEAR(rep.oracle.mean, 0.9425, 1e-6);
}

void TestInfCellsExcluded() {
    // Cell 5 is the cheapest everywhere except one view where it is rejected:
    // it must NOT be chosen as the pose-independent constant.
    std::vector<DatasetRecord> recs;
    for (std::uint32_t i = 0; i < 4; ++i) {
        DatasetRecord r = Rec(i, 1.10f);
        r.costVector[5] = (i == 2) ? kInf : 50.0f;
        r.costVector[7] = 99.0f;
        recs.push_back(r);
    }
    const AuditReport rep = AuditHeadroom(recs, AuditConfig{});
    CHECK(rep.bestConstant.valid);
    CHECK(rep.bestConstant.index == 7u);
    CHECK(rep.cellsFiniteEverywhere == 152u);
    const RatioStats s5 = CellRatioStats(recs, 5);
    CHECK(s5.n == 3 && s5.nonFinite == 1);
}

void TestOracleIsLowerBound() {
    std::vector<DatasetRecord> recs;
    for (std::uint32_t i = 0; i < 16; ++i) {
        DatasetRecord r = Rec(i, 1.0f);
        for (std::uint32_t k = 0; k < kCandidateCount; ++k) {
            r.costVector[k] = 90.0f + float((k * 7 + i * 13) % 31);
        }
        if (i % 3 == 0) r.costVector[i] = kInf;
        recs.push_back(r);
    }
    const AuditReport rep = AuditHeadroom(recs, AuditConfig{});
    CHECK(rep.oracle.mean <= rep.bestConstant.stats.mean + 1e-12);
    CHECK(rep.oracle.mean <= rep.random.mean + 1e-12);
    for (std::uint32_t k = 0; k < kCandidateCount; ++k) {
        const RatioStats s = CellRatioStats(recs, k);
        if (s.n == recs.size()) CHECK(rep.oracle.mean <= s.mean + 1e-12);
    }
}

void TestFlatSurfaceSaysNothingToLearn() {
    // Identical cost vectors on every view: oracle == best constant.
    std::vector<DatasetRecord> recs;
    for (std::uint32_t i = 0; i < 8; ++i) {
        DatasetRecord r = Rec(i, 1.0f);
        for (std::uint32_t k = 0; k < kCandidateCount; ++k) r.costVector[k] = 80.0f + float(k % 9);
        recs.push_back(r);
    }
    const AuditReport rep = AuditHeadroom(recs, AuditConfig{});
    CHECK(!rep.learnable);
    CHECK_NEAR(rep.oracleGainVsConstPct, 0.0, 1e-9);
    CHECK(rep.verdictReason.find("best constant") != std::string::npos);
}

void TestSahAlreadyOptimalSaysNothingToLearn() {
    // Per-view best rotates (view-dependent) but never beats SAH by 1 %.
    std::vector<DatasetRecord> recs;
    for (std::uint32_t i = 0; i < 9; ++i) {
        DatasetRecord r = Rec(i, 1.20f);
        r.costVector[i] = 99.95f; // 0.05 % under SAH
        recs.push_back(r);
    }
    const AuditReport rep = AuditHeadroom(recs, AuditConfig{});
    CHECK(!rep.learnable);
    CHECK(rep.verdictReason.find("beats SAH by only") != std::string::npos);
}

void TestLearnableFixturePasses() {
    // Best cell rotates per view with 10 % headroom; every cell is 1.05 elsewhere.
    std::vector<DatasetRecord> recs;
    for (std::uint32_t i = 0; i < 12; ++i) {
        DatasetRecord r = Rec(i, 1.05f);
        r.costVector[(i * 11) % kCandidateCount] = 90.0f;
        recs.push_back(r);
    }
    const AuditReport rep = AuditHeadroom(recs, AuditConfig{});
    CHECK(rep.learnable);
    CHECK_NEAR(rep.oracle.mean, 0.90, 1e-6);
    CHECK(rep.oracleGainVsConstPct > 10.0);
}

void TestRandomBaselineSeeded() {
    std::vector<DatasetRecord> recs;
    for (std::uint32_t i = 0; i < 20; ++i) {
        DatasetRecord r = Rec(i, 1.0f);
        for (std::uint32_t k = 0; k < kCandidateCount; ++k) r.costVector[k] = 80.0f + float((k * 31 + i) % 40);
        recs.push_back(r);
    }
    const AuditReport a = AuditHeadroom(recs, AuditConfig{});
    const AuditReport b = AuditHeadroom(recs, AuditConfig{});
    CHECK(a.random.mean == b.random.mean);
    AuditConfig other;
    other.randomSeed = 99;
    const AuditReport c = AuditHeadroom(recs, other);
    CHECK(c.random.mean != a.random.mean);
}

void TestSpatialMedianUsesLargestExtent() {
    std::vector<DatasetRecord> recs{ Rec(0, 1.0f), Rec(1, 1.0f) };
    const BoundingBox box{ { 0, 0, 0 }, { 1.0f, 3.0f, 2.0f } }; // Y largest
    const AuditReport rep = AuditHeadroom(recs, AuditConfig{}, &box);
    CHECK(rep.spatialMedian.valid);
    CHECK(rep.spatialMedian.axis == 1);
    CHECK(rep.spatialMedian.index == 51u + 25u);
}

std::vector<DatasetRecord> ReadIfPresent(const char* rel, bool& present) {
    present = false;
    const std::string path = nosp::render::ResolveAssetPath(rel);
    if (path.empty()) return {};
    DatasetHeader h{};
    std::vector<DatasetRecord> recs;
    if (!DatasetFile::Read(path, h, recs, nullptr)) return {};
    present = true;
    return recs;
}

/// Checks one held-out split against the published M2 re-scope row: fixed-cell means
/// (const X t=0.50 = cell 25, const X t=0.22 = cell 11), the per-view oracle, the
/// beats-SAH rates, and "0 of 153 fixed cells beat SAH on average".
void CheckSplitAgainstPublished(const char* name, const std::vector<DatasetRecord>& v, std::size_t wantN,
                                double constX050, double constX022, double oracleMean,
                                double constBeatsPct, double oracleBeatsPct) {
    CHECK(v.size() == wantN);
    const RatioStats c = CellRatioStats(v, 25);   // X, t = 0.50
    const RatioStats c22 = CellRatioStats(v, 11); // X, t = 0.22
    const RatioStats o = OracleRatioStats(v);
    const AuditReport rep = AuditHeadroom(v, AuditConfig{});
    std::printf("m2-rescope %s (n=%zu): const(X,0.50) %.5f (published %.5f), const(X,0.22) %.5f, "
                "oracle %.5f (published %.5f), cells below SAH %u/%u\n",
                name, v.size(), c.mean, constX050, c22.mean, o.mean, oracleMean,
                rep.cellsBelowSahOnMean, rep.cellsScoredOnMean);
    CHECK_NEAR(c.mean, constX050, 1e-5);
    CHECK_NEAR(c22.mean, constX022, 1e-5);
    CHECK_NEAR(o.mean, oracleMean, 1e-5);
    CHECK_NEAR(c.beatsSahPct, constBeatsPct, 0.01);
    CHECK_NEAR(o.beatsSahPct, oracleBeatsPct, 0.01);
    CHECK(rep.cellsBelowSahOnMean == 0u);
    CHECK(rep.cellsScoredOnMean > 0u && rep.cellsScoredOnMean <= kCandidateCount);
}

void TestCellsBelowSahAndProfile() {
    // 4 views, every cell 1.10 x SAH except:
    //   cell 3: 0.98 everywhere            -> mean < 1, counted
    //   cell 4: 1.02 everywhere            -> mean > 1, not counted
    //   cell 5: 0.97 on 3 views, +inf on 1 -> mean over finite views 0.97, counted
    //   cell 7: +inf on every view         -> no finite view, not scored
    std::vector<DatasetRecord> recs;
    for (std::uint32_t i = 0; i < 4; ++i) {
        DatasetRecord r = Rec(i, 1.10f);
        r.costVector[3] = 98.0f;
        r.costVector[4] = 102.0f;
        r.costVector[5] = (i == 2) ? kInf : 97.0f;
        r.costVector[7] = kInf;
        recs.push_back(r);
    }
    const AuditReport rep = AuditHeadroom(recs, AuditConfig{});
    CHECK(rep.cellsScoredOnMean == kCandidateCount - 1);
    CHECK(rep.cellsBelowSahOnMean == 2u);

    const std::vector<CellRow> profile = FixedCellProfile(recs);
    CHECK(profile.size() == kCandidateCount);
    if (profile.size() == kCandidateCount) {
        for (std::uint32_t k = 0; k < kCandidateCount; ++k) CHECK(profile[k].index == k);
        CHECK_NEAR(profile[3].stats.mean, 0.98, 1e-6);
        CHECK_NEAR(profile[5].stats.mean, 0.97, 1e-6);
        CHECK(profile[5].stats.nonFinite == 1u);
        CHECK(profile[7].stats.n == 0u);
        CHECK(profile[51 + 25].axis == 1 && std::fabs(profile[51 + 25].t - 0.5f) < 1e-6f);
    }
}

void TestReproducesPublishedM2RescopeNumbers() {
    // The 2026-10-06 M2 re-scope (build/m2_rescope_metrics.py) published, for
    // the interleaved held-out views (viewId % 10 == 5) of the synthetic
    // m1_dataset_5000.nospds: const (X, t=0.50) mean C/C_SAH = 1.00179 and
    // oracle = 0.99720. Reproducing them proves this port is faithful.
    bool present = false;
    const std::vector<DatasetRecord> all = ReadIfPresent(".ignore/benchmark_results/m1_dataset_5000.nospds", present);
    if (!present) {
        std::printf("m2-rescope reproduction: INCOMPLETE (m1_dataset_5000.nospds absent or unreadable); "
                    "published rows not compared\n");
        return;
    }
    // Published rows: todo.md "Re-scope analysis (2026-10-06)" tables. Expected values were
    // also reproduced by tools/training/scratch/headroom_port_crosscheck.py on this file.
    std::vector<DatasetRecord> held;
    for (const auto& r : all) if (r.pose.viewpointId % 10 == 5) held.push_back(r);
    CheckSplitAgainstPublished("interleaved", held, 500, 1.00179, 1.00179, 0.99720, 74.20, 88.60);

    // cap_holdout: unit direction (p - c) / |p - c| has y > 0.7, c = mean camera position
    // over all records (CAP_DEFAULT in dataset_preprocessor.py). Published n = 750.
    double cx = 0, cy = 0, cz = 0;
    for (const auto& r : all) { cx += r.pose.posX; cy += r.pose.posY; cz += r.pose.posZ; }
    const double n = double(all.size());
    cx /= n; cy /= n; cz /= n;
    std::vector<DatasetRecord> cap;
    for (const auto& r : all) {
        const double dx = r.pose.posX - cx, dy = r.pose.posY - cy, dz = r.pose.posZ - cz;
        const double len = std::sqrt(dx * dx + dy * dy + dz * dz);
        if (len > 1e-12 && dy / len > 0.7) cap.push_back(r);
    }
    CheckSplitAgainstPublished("cap_holdout", cap, 750, 1.00000, 1.00000, 0.99995, 100.00, 100.00);
    // The published random rows (1.06503 / 1.08061) use the Python generator's RNG and are
    // not reproducible by the splitmix64 baseline; only seeded determinism is checked.
}

// --- GroupByRadius (multi-distance-orbit-sampling §1.2 per-distance audit) ----

/// One record per (direction, shell): the six axis directions on spheres of the
/// given radii about the origin, interleaved shell-fastest so the grouping has to
/// sort. Shell s carries a cheap cell (10 + s) at 0.90 x SAH; every other cell is
/// 1.05 x SAH. Per shell: best constant = cell 10 + s, oracle = 0.90, so the shell
/// is "nothing to learn". Pooled: the oracle is still 0.90 but no single cell is
/// below 1.00, so the verdict flips to LEARNABLE.
std::vector<DatasetRecord> MakeShellRecords(const std::vector<float>& radii) {
    static const float kDirs[6][3] = { { 1, 0, 0 }, { -1, 0, 0 }, { 0, 1, 0 },
                                        { 0, -1, 0 }, { 0, 0, 1 }, { 0, 0, -1 } };
    std::vector<DatasetRecord> recs;
    std::uint32_t id = 0;
    for (const auto& dir : kDirs) {
        for (std::size_t s = 0; s < radii.size(); ++s) {
            DatasetRecord r = Rec(id, 1.05f);
            r.costVector[10 + s] = 90.0f;
            r.pose.posX = dir[0] * radii[s];
            r.pose.posY = dir[1] * radii[s];
            r.pose.posZ = dir[2] * radii[s];
            recs.push_back(r);
            ++id;
        }
    }
    return recs;
}

void TestGroupByRadiusReproducesSweep() {
    const AuditConfig cfg{};
    const Vector3 origin = { 0.0f, 0.0f, 0.0f };
    const std::vector<float> radii = { 1.0f, 2.0f, 4.0f };
    const std::vector<DatasetRecord> recs = MakeShellRecords(radii);

    const std::vector<RadiusGroup> groups = GroupByRadius(recs, origin, cfg);
    CHECK(groups.size() == radii.size());
    std::size_t covered = 0;
    if (groups.size() == radii.size()) {
        for (std::size_t s = 0; s < radii.size(); ++s) {
            // The per-shell sweep: this shell's records audited directly.
            std::vector<DatasetRecord> shell;
            for (const auto& r : recs) {
                if (r.pose.viewpointId % radii.size() == s) shell.push_back(r);
            }
            const AuditReport sweep = AuditHeadroom(shell, cfg);
            const RadiusGroup& g = groups[s];
            CHECK_NEAR(g.radius, radii[s], 1e-9);
            CHECK(g.report.views == 6 && sweep.views == 6);
            CHECK(g.report.bestConstant.valid);
            CHECK(g.report.bestConstant.index == static_cast<std::uint32_t>(10 + s));
            CHECK(g.report.bestConstant.index == sweep.bestConstant.index);
            CHECK(g.report.oracle.mean == sweep.oracle.mean);
            CHECK(g.report.bestConstant.stats.mean == sweep.bestConstant.stats.mean);
            CHECK(g.report.learnable == sweep.learnable);
            CHECK_NEAR(g.report.oracle.mean, 0.90, 1e-6);
            CHECK(!g.report.learnable); // within a shell the constant cell already reaches the oracle
            covered += g.report.views;
        }
    }
    CHECK(covered == recs.size()); // every record in exactly one group

    // Pooled over all shells the verdict flips: no single cell serves every shell.
    const AuditReport pooled = AuditHeadroom(recs, cfg);
    CHECK(pooled.learnable);
    CHECK_NEAR(pooled.oracle.mean, 0.90, 1e-6);
    CHECK_NEAR(pooled.bestConstant.stats.mean, 1.00, 1e-6);

    // Radii within relTol (1e-3, relative) chain into one group.
    CHECK(GroupByRadius(MakeShellRecords({ 2.0f, 2.0002f }), origin, cfg).size() == 1);

    // Bunny artefact: per-shell oracle x SAH and pooled rows from the published
    // multidist audit. INCOMPLETE (never PASS) when the dataset is absent.
    const char* kRel = ".ignore/benchmark_results/bunny_dataset_multidist.nospds";
    const std::string path = nosp::render::ResolveAssetPath(kRel);
    DatasetHeader bh{};
    std::vector<DatasetRecord> bunny;
    if (path.empty() || !DatasetFile::Read(path, bh, bunny, nullptr)) {
        std::printf("group_by_radius bunny: INCOMPLETE (%s absent or unreadable); "
                    "per-shell rows not compared\n", kRel);
        return;
    }
    // Scene bounds as the CLI derives them (ComputeSceneBounds over the bunny's
    // triangle vertices); the provenance sidecar is not linked into this target.
    const nosp::render::MeshLoadResult mesh = nosp::render::LoadBunnyMesh();
    if (!mesh.ok) {
        std::printf("group_by_radius bunny: INCOMPLETE (canonical bunny mesh not loadable)\n");
        return;
    }
    BoundingBox sceneBounds{};
    sceneBounds.min = { 1e30f, 1e30f, 1e30f };
    sceneBounds.max = { -1e30f, -1e30f, -1e30f };
    for (const auto& tri : mesh.mesh.triangles) {
        const Vector3 pts[3] = { tri.v0, tri.v1, tri.v2 };
        for (const auto& p : pts) {
            sceneBounds.min = { std::min(sceneBounds.min.x, p.x), std::min(sceneBounds.min.y, p.y),
                                std::min(sceneBounds.min.z, p.z) };
            sceneBounds.max = { std::max(sceneBounds.max.x, p.x), std::max(sceneBounds.max.y, p.y),
                                std::max(sceneBounds.max.z, p.z) };
        }
    }
    const Vector3 centre = { (sceneBounds.min.x + sceneBounds.max.x) * 0.5f,
                             (sceneBounds.min.y + sceneBounds.max.y) * 0.5f,
                             (sceneBounds.min.z + sceneBounds.max.z) * 0.5f };
    const std::vector<RadiusGroup> bgroups = GroupByRadius(bunny, centre, cfg, &sceneBounds);
    // headroom_audit_bunny_multidist.md, per-distance table (5 d.p.).
    static const double kShellRadius[6] = { 0.14988, 0.22482, 0.37470, 0.74940, 1.49880, 2.99760 };
    static const double kShellOracle[6] = { 0.97803, 0.99171, 0.99321, 0.98968, 0.98431, 0.98920 };
    CHECK(bgroups.size() == 6);
    if (bgroups.size() == 6) {
        for (std::size_t s = 0; s < 6; ++s) {
            CHECK(bgroups[s].report.views == 1000);
            CHECK_NEAR(bgroups[s].radius, kShellRadius[s], 1e-5);
            CHECK_NEAR(bgroups[s].report.oracle.mean, kShellOracle[s], 1e-5);
        }
    }
    // headroom_audit_bunny_multidist.csv, pooled rows (6 d.p.).
    const AuditReport bunnyPooled = AuditHeadroom(bunny, cfg, &sceneBounds);
    CHECK_NEAR(bunnyPooled.oracle.mean, 0.987690, 1e-5);
    CHECK_NEAR(bunnyPooled.bestConstant.stats.mean, 1.000151, 1e-5);
    CHECK(bunnyPooled.bestConstant.axis == 1);
    CHECK_NEAR(bunnyPooled.bestConstant.t, 0.44, 1e-6);
    CHECK(bunnyPooled.learnable);
}

// --- CLI ---------------------------------------------------------------------

fs::path FindCli() {
    for (const char* c : { "bin/nosp_headroom_audit.exe", "bin/nosp_headroom_audit",
                           "nosp_headroom_audit.exe", "nosp_headroom_audit" }) {
        std::error_code ec;
        if (fs::exists(c, ec)) return fs::absolute(c);
    }
    return {};
}

int RunCli(const fs::path& exe, const fs::path& dataset, const fs::path& out) {
    const std::string cmd = "\"\"" + exe.string() + "\" --dataset \"" + dataset.string() +
                            "\" --out \"" + out.string() + "\" > NUL 2>&1\"";
    return std::system(cmd.c_str());
}

void TestCliExitCodes() {
    const fs::path exe = FindCli();
#ifdef NOSP_HEADROOM_AUDIT_EXPECTED
    CHECK(!exe.empty()); // configured target: missing binary is a failure, never a skip
#endif
    if (exe.empty()) return;

    const fs::path dir = fs::temp_directory_path() / "nosp_audit_cli";
    std::error_code ec;
    fs::create_directories(dir, ec);

    std::vector<DatasetRecord> flat, learn;
    for (std::uint32_t i = 0; i < 8; ++i) {
        DatasetRecord f = Rec(i, 1.0f);
        flat.push_back(f);
        DatasetRecord l = Rec(i, 1.05f);
        l.costVector[(i * 11) % kCandidateCount] = 90.0f;
        learn.push_back(l);
    }
    CHECK(DatasetFile::Write(dir / "flat.nospds", flat));
    CHECK(DatasetFile::Write(dir / "learn.nospds", learn));

    const int rcFlat = RunCli(exe, dir / "flat.nospds", dir / "flat_audit");
    const int rcLearn = RunCli(exe, dir / "learn.nospds", dir / "learn_audit");
    std::printf("audit CLI: flat exit=%d (expect 5), learnable exit=%d (expect 0)\n", rcFlat, rcLearn);
    CHECK(rcFlat == 5);
    CHECK(rcLearn == 0);
    CHECK(fs::exists(dir / "learn_audit.md"));
    CHECK(fs::exists(dir / "learn_audit.csv"));
    std::ifstream md(dir / "flat_audit.md");
    const std::string text((std::istreambuf_iterator<char>(md)), std::istreambuf_iterator<char>());
    CHECK(text.find("NOTHING TO LEARN") != std::string::npos);
    CHECK(text.find("provenance | **absent**") != std::string::npos);
    md.close();
    fs::remove_all(dir, ec);
}

} // namespace

int main() {
    TestConstantCellArgmin();
    TestInfCellsExcluded();
    TestOracleIsLowerBound();
    TestCellsBelowSahAndProfile();
    TestFlatSurfaceSaysNothingToLearn();
    TestSahAlreadyOptimalSaysNothingToLearn();
    TestLearnableFixturePasses();
    TestRandomBaselineSeeded();
    TestSpatialMedianUsesLargestExtent();
    TestReproducesPublishedM2RescopeNumbers();
    TestGroupByRadiusReproducesSweep();
    TestCliExitCodes();
    std::printf("Checks: %d, Failures: %d\n", g_checks, g_failures);
    return g_failures == 0 ? 0 : 1;
}
