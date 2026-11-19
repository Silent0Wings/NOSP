// Tests for nosp::spatial::HeadroomAudit + the nosp_headroom_audit CLI
// (backlog headroom-ceiling-precheck, plan_headroom_ceiling_precheck.md §5).
// Self-contained CHECK harness (house pattern).

#include "nosp/render/MeshAsset.hpp"
#include "nosp/spatial/DatasetSchema.hpp"
#include "nosp/spatial/HeadroomAudit.hpp"
#include "nosp/spatial/HeadroomAuditStats.hpp"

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

// --- Opt-in statistics (HeadroomAuditStats.hpp) -------------------------------

/// Deterministic fixture for the default-output golden. The expected strings below
/// were produced by the PRE-CHANGE HeadroomAudit.cpp (git HEAD, compiled
/// standalone) on exactly this fixture, so they pin that the default code path
/// is byte-identical after the opt-in statistics were added.
std::vector<DatasetRecord> MakeGoldenFixture() {
    std::vector<DatasetRecord> recs;
    const float radii[3] = { 1.0f, 2.0f, 4.0f };
    for (std::uint32_t i = 0; i < 24; ++i) {
        DatasetRecord r = Rec(i, 1.0f + 0.01f * float(i % 5));
        r.pose.posX = radii[i % 3] * ((i % 2) ? 1.0f : -1.0f);
        r.pose.posY = radii[i % 3] * 0.5f * float(i % 4);
        r.pose.posZ = 0.25f * float(i);
        r.costVector[(i * 7) % kCandidateCount] = 80.0f + float(i % 9);
        if (i % 6 == 0) r.costVector[(i * 11 + 3) % kCandidateCount] = kInf;
        r.nearTie = (i % 3 == 0) ? 1 : 0;
        recs.push_back(r);
    }
    return recs;
}

const char* const kGoldenPooledNoBounds =
    "## Verdict: LEARNABLE\n"
    "\n"
    "the per-view oracle beats SAH by 16.375% and the best constant cell by 17.292% (>= 1.000% threshold).\n"
    "\n"
    "| | Value |\n"
    "|---|---:|\n"
    "| views | 24 |\n"
    "| threshold (min headroom) | 1.000 % |\n"
    "| oracle gain vs SAH | 16.3750 % |\n"
    "| oracle gain vs best constant cell (view-dependence index) | 17.2917 % |\n"
    "\n"
    "## Baseline rows (C / C_SAH per view; 1.00000 = SAH; lower is better)\n"
    "\n"
    "| row | n | non-finite | mean | median | P10 | P90 | <= SAH | <= 0.99 SAH |\n"
    "|---|---:|---:|---:|---:|---:|---:|---:|---:|\n"
    "| oracle (per-view best cell) | 24 | 0 | 0.83625 | 0.83500 | 0.80300 | 0.87000 | 100.00 % | 100.00 % |\n"
    "| best constant cell (Y, t=0.24) | 24 | 0 | 1.00917 | 1.02000 | 1.00000 | 1.03700 | 25.00 % | 4.17 % |\n"
    "| random finite cell (seed 1337) | 24 | 0 | 1.01917 | 1.02000 | 1.00000 | 1.04000 | 20.83 % | 0.00 % |\n"
    "\n"
    "## Label diagnostics\n"
    "\n"
    "| | Value |\n"
    "|---|---:|\n"
    "| cells finite on every view | 149 / 153 |\n"
    "| fixed cells with mean C/C_SAH < 1.000 | 0 of 153 scored |\n"
    "| near-tie views (2nd best within 1 %) | 33.33 % |\n"
    "| rejected (+inf) cells, X / Y / Z | 0.16 % / 0.08 % / 0.08 % |\n"
    "";

const char* const kGoldenPooledBounds =
    "## Verdict: LEARNABLE\n"
    "\n"
    "the per-view oracle beats SAH by 16.375% and the best constant cell by 17.292% (>= 1.000% threshold).\n"
    "\n"
    "| | Value |\n"
    "|---|---:|\n"
    "| views | 24 |\n"
    "| threshold (min headroom) | 1.000 % |\n"
    "| oracle gain vs SAH | 16.3750 % |\n"
    "| oracle gain vs best constant cell (view-dependence index) | 17.2917 % |\n"
    "\n"
    "## Baseline rows (C / C_SAH per view; 1.00000 = SAH; lower is better)\n"
    "\n"
    "| row | n | non-finite | mean | median | P10 | P90 | <= SAH | <= 0.99 SAH |\n"
    "|---|---:|---:|---:|---:|---:|---:|---:|---:|\n"
    "| oracle (per-view best cell) | 24 | 0 | 0.83625 | 0.83500 | 0.80300 | 0.87000 | 100.00 % | 100.00 % |\n"
    "| best constant cell (Y, t=0.24) | 24 | 0 | 1.00917 | 1.02000 | 1.00000 | 1.03700 | 25.00 % | 4.17 % |\n"
    "| spatial median (X, t=0.50) | 24 | 0 | 1.01917 | 1.02000 | 1.00000 | 1.04000 | 20.83 % | 0.00 % |\n"
    "| random finite cell (seed 1337) | 24 | 0 | 1.01917 | 1.02000 | 1.00000 | 1.04000 | 20.83 % | 0.00 % |\n"
    "\n"
    "## Label diagnostics\n"
    "\n"
    "| | Value |\n"
    "|---|---:|\n"
    "| cells finite on every view | 149 / 153 |\n"
    "| fixed cells with mean C/C_SAH < 1.000 | 0 of 153 scored |\n"
    "| near-tie views (2nd best within 1 %) | 33.33 % |\n"
    "| rejected (+inf) cells, X / Y / Z | 0.16 % / 0.08 % / 0.08 % |\n"
    "";

const char* const kGoldenRadiusTable =
    "## Per-distance breakdown (23 shells)\n"
    "\n"
    "| shell radius | views | oracle x SAH | oracle gain vs SAH | oracle gain vs best constant | verdict |\n"
    "|---:|---:|---:|---:|---:|---|\n"
    "| 1.00000 | 1 | 0.80000 | 20.000 % | 0.000 % | nothing to learn |\n"
    "| 1.95256 | 1 | 0.83000 | 17.000 % | 0.000 % | nothing to learn |\n"
    "| 2.06155 | 1 | 0.86000 | 14.000 % | 0.000 % | nothing to learn |\n"
    "| 2.23607 | 1 | 0.84000 | 16.000 % | 0.000 % | nothing to learn |\n"
    "| 2.25000 | 1 | 0.81000 | 19.000 % | 0.000 % | nothing to learn |\n"
    "| 2.51247 | 1 | 0.80000 | 20.000 % | 0.000 % | nothing to learn |\n"
    "| 3.16228 | 1 | 0.83000 | 17.000 % | 0.000 % | nothing to learn |\n"
    "| 3.77492 | 1 | 0.81000 | 19.000 % | 0.000 % | nothing to learn |\n"
    "| 3.94493 | 1 | 0.84000 | 16.000 % | 0.000 % | nothing to learn |\n"
    "| 4.00780 | 1 | 0.87000 | 13.000 % | 0.000 % | nothing to learn |\n"
    "| 4.16083 | 1 | 0.86000 | 14.000 % | 0.000 % | nothing to learn |\n"
    "| 4.47214 | 2 | 0.87500 | 12.500 % | 7.000 % | LEARNABLE |\n"
    "| 4.64354 | 1 | 0.85000 | 15.000 % | 0.000 % | nothing to learn |\n"
    "| 4.71699 | 1 | 0.80000 | 20.000 % | 0.000 % | nothing to learn |\n"
    "| 5.36773 | 1 | 0.83000 | 17.000 % | 0.000 % | nothing to learn |\n"
    "| 5.67891 | 1 | 0.82000 | 18.000 % | 0.000 % | nothing to learn |\n"
    "| 5.96343 | 1 | 0.81000 | 19.000 % | 0.000 % | nothing to learn |\n"
    "| 6.16948 | 1 | 0.88000 | 12.000 % | 0.000 % | nothing to learn |\n"
    "| 6.18466 | 1 | 0.84000 | 16.000 % | 0.000 % | nothing to learn |\n"
    "| 6.40312 | 1 | 0.82000 | 18.000 % | 0.000 % | nothing to learn |\n"
    "| 6.65207 | 1 | 0.85000 | 15.000 % | 0.000 % | nothing to learn |\n"
    "| 7.71767 | 1 | 0.82000 | 18.000 % | 0.000 % | nothing to learn |\n"
    "| 9.22293 | 1 | 0.85000 | 15.000 % | 0.000 % | nothing to learn |\n"
    "| **pooled (all shells)** | 24 | 0.83625 | 16.375 % | 17.292 % | LEARNABLE |\n"
    "\n"
    "";


void TestDefaultOutputUnchangedVsGolden() {
    const std::vector<DatasetRecord> recs = MakeGoldenFixture();
    const AuditConfig cfg{};
    const BoundingBox bb{ { -4, -4, -4 }, { 4, 4, 4 } };
    const AuditReport rep = AuditHeadroom(recs, cfg);
    const AuditReport repB = AuditHeadroom(recs, cfg, &bb);
    CHECK(FormatAuditMarkdown(rep) == kGoldenPooledNoBounds);
    CHECK(FormatAuditMarkdown(repB) == kGoldenPooledBounds);
    const std::vector<RadiusGroup> groups = GroupByRadius(recs, { 0.0f, 0.0f, 0.0f }, cfg, &bb);
    CHECK(FormatRadiusGroupsMarkdown(groups, repB) == kGoldenRadiusTable);

    // Opt-in `radius` partition is the SAME grouping GroupByRadius audits, bit for bit.
    const std::vector<RecordGroup> part = PartitionByRadius(recs, { 0.0f, 0.0f, 0.0f });
    const std::vector<RadiusGroup> viaPart = AuditGroups(part, cfg, &bb);
    CHECK(viaPart.size() == groups.size());
    CHECK(FormatRadiusGroupsMarkdown(viaPart, repB) == kGoldenRadiusTable);
    if (viaPart.size() == groups.size()) {
        for (std::size_t i = 0; i < groups.size(); ++i) {
            CHECK(viaPart[i].radius == groups[i].radius);
            CHECK(viaPart[i].report.views == groups[i].report.views);
            CHECK(viaPart[i].report.oracle.mean == groups[i].report.oracle.mean);
        }
    }
    // Same on shell-structured data.
    const std::vector<DatasetRecord> shells = MakeShellRecords({ 1.0f, 2.0f, 4.0f });
    const auto a = GroupByRadius(shells, { 0.0f, 0.0f, 0.0f }, cfg);
    const auto b = AuditGroups(PartitionByRadius(shells, { 0.0f, 0.0f, 0.0f }), cfg);
    CHECK(a.size() == 3 && b.size() == 3);
    if (a.size() == b.size()) {
        const AuditReport pooled = AuditHeadroom(shells, cfg);
        CHECK(FormatRadiusGroupsMarkdown(a, pooled) == FormatRadiusGroupsMarkdown(b, pooled));
    }
}

void TestRadiusDecadeFixesLogUniformDegeneracy() {
    // 3000 radii geometric over [1, 7.99] along +x (consecutive ratio 1.000693 <
    // 1 + 1e-3): the legacy chaining rule merges ALL of them into one group.
    const std::size_t n = 3000;
    std::vector<DatasetRecord> recs;
    std::size_t expect[3] = { 0, 0, 0 };
    for (std::size_t i = 0; i < n; ++i) {
        const float r = float(std::pow(7.99, double(i) / double(n - 1)));
        DatasetRecord d = Rec(std::uint32_t(i), 1.05f);
        d.pose.posX = r;
        recs.push_back(d);
        // Independent hand count of the octave bins [1,2) [2,4) [4,8).
        if (r < 2.0f) ++expect[0]; else if (r < 4.0f) ++expect[1]; else ++expect[2];
    }
    const AuditConfig cfg{};
    const Vector3 origin = { 0.0f, 0.0f, 0.0f };
    CHECK(GroupByRadius(recs, origin, cfg).size() == 1); // the documented degeneracy
    CHECK(PartitionByRadius(recs, origin).size() == 1);

    const std::vector<RecordGroup> dec = PartitionByRadiusDecade(recs, origin, 1.0, 2.0);
    CHECK(dec.size() == 3);
    if (dec.size() == 3) {
        std::size_t total = 0;
        for (std::size_t g = 0; g < 3; ++g) {
            CHECK(dec[g].records.size() == expect[g]);
            total += dec[g].records.size();
            for (const auto& r : dec[g].records) {
                const double lg = std::floor(std::log2(double(r.pose.posX)));
                CHECK(lg == double(g));
            }
        }
        CHECK(total == n);
        CHECK(dec[0].key < dec[1].key && dec[1].key < dec[2].key);
        const auto audited = AuditGroups(dec, cfg);
        CHECK(audited.size() == 3 && audited[1].report.views == expect[1]);
    }
    // Base 10 ("true decades") over the same data: [1,10) only -> one group.
    CHECK(PartitionByRadiusDecade(recs, origin, 1.0, 10.0).size() == 1);
    // rRef shifts the bin edges: edges at 0.5*2^k -> [0.5,1) [1,2) [2,4) [4,8): 3 + ... all >= 1 => 3 bins still.
    CHECK(PartitionByRadiusDecade(recs, origin, 0.5, 2.0).size() == 3);
    // Exact powers of two land in their own bin (r = 2 -> bin 1, not bin 0).
    std::vector<DatasetRecord> pw;
    for (float r : { 1.0f, 2.0f, 4.0f }) { DatasetRecord d = Rec(0, 1.05f); d.pose.posX = r; pw.push_back(d); }
    CHECK(PartitionByRadiusDecade(pw, origin, 1.0, 2.0).size() == 3);
    // Invalid reference radius: no groups, no crash.
    CHECK(PartitionByRadiusDecade(recs, origin, 0.0, 2.0).empty());
}

/// n=100 views. Cell 10 costs 0.98 x SAH everywhere (the unambiguous best constant);
/// the 30 views i < 30 also carry a cheaper cell (20 + i % 7) at 0.90 + 0.01*(i % 5),
/// mean 0.92 over those 30. Hand values: const mean 0.98, oracle mean
/// 0.70*0.98 + 0.30*0.92 = 0.962, gain vs const = 1.8 % exactly.
std::vector<DatasetRecord> MakeCiFixture() {
    std::vector<DatasetRecord> recs;
    for (std::uint32_t i = 0; i < 100; ++i) {
        DatasetRecord r = Rec(i, 1.05f);
        r.costVector[10] = 98.0f;
        if (i < 30) r.costVector[20 + i % 7] = 90.0f + float(i % 5);
        recs.push_back(r);
    }
    return recs;
}

void TestBootstrapCi() {
    const std::vector<DatasetRecord> recs = MakeCiFixture();
    const AuditConfig cfg{};
    const AuditReport rep = AuditHeadroom(recs, cfg);
    CHECK(rep.bestConstant.index == 10u);
    CHECK_NEAR(rep.oracleGainVsConstPct, 1.8, 1e-4);

    const GainCI ci = BootstrapGainCI(recs, cfg); // defaults: B = 2000, seed 1337
    CHECK(ci.valid);
    CHECK(ci.samples == 2000 && ci.seed == 1337);
    CHECK(ci.gainPct == rep.oracleGainVsConstPct);
    CHECK(ci.ciLowPct <= ci.gainPct && ci.gainPct <= ci.ciHighPct);
    CHECK(ci.ciLowPct < ci.ciHighPct);
    // Sanity: per-view gain sd ~ 0.29 % -> sd of the mean over 100 views ~ 0.29 %, so the
    // 95 % interval is roughly +/- 0.56; loose bounds keep this robust to the exact draw.
    CHECK(ci.ciHighPct - ci.ciLowPct > 0.7 && ci.ciHighPct - ci.ciLowPct < 2.0);
    // Deterministic: same seed -> identical bytes; different seed -> different draw.
    const GainCI again = BootstrapGainCI(recs, cfg);
    CHECK(again.ciLowPct == ci.ciLowPct && again.ciHighPct == ci.ciHighPct);
    BootstrapConfig other;
    other.seed = 42;
    const GainCI diff = BootstrapGainCI(recs, cfg, other);
    CHECK(diff.ciLowPct != ci.ciLowPct || diff.ciHighPct != ci.ciHighPct);
    // A threshold between the lower bound (~1.24) and the point estimate (1.8): the point
    // rule says LEARNABLE, the CI rule does not.
    AuditConfig strict;
    strict.minHeadroomPct = 1.7f;
    CHECK(AuditHeadroom(recs, strict).learnable);
    CHECK(!BootstrapGainCI(recs, strict).learnableByCi);
    CHECK(BootstrapGainCI(recs, cfg).learnableByCi); // lower bound ~1.24 >= 1.0
    // No admissible constant -> invalid, not a crash.
    CHECK(!BootstrapGainCI(std::vector<DatasetRecord>{}, cfg).valid);
}

void TestTransferRegret() {
    // Cells 1 and 2 are the only cheap ones; every other cell is 2.0 x SAH (200).
    auto make = [](const float (&c1)[4], const float (&c2)[4]) {
        std::vector<DatasetRecord> v;
        for (std::uint32_t i = 0; i < 4; ++i) {
            DatasetRecord r = Rec(i, 2.0f);
            r.costVector[1] = c1[i];
            r.costVector[2] = c2[i];
            v.push_back(r);
        }
        return v;
    };
    const float a1[4] = { 50, 50, 60, 60 }, a2[4] = { 60, 60, 50, 50 }; // A picks cells 1,1,2,2
    const float b1[4] = { 80, 40, 50, 100 }, b2[4] = { 40, 80, 100, 50 }; // B picks cells 2,1,1,2
    std::vector<RecordGroup> groups(2);
    groups[0].records = make(a1, a2);
    groups[1].records = make(b1, b2);

    const TransferRegret tr = ComputeTransferRegret(groups);
    CHECK(tr.groups == 2 && tr.matrix.size() == 4);
    // Diagonal is exactly 0.
    CHECK(tr.matrix[0] == 0.0 && tr.matrix[3] == 0.0);
    // rho_AB: A's cells on B: v0 80/40=2, v1 40/40=1, v2 100/50=2, v3 50/50=1 -> 1.5 -> 0.5.
    CHECK_NEAR(tr.matrix[0 * 2 + 1], 0.5, 1e-12);
    // rho_BA: B's cells on A: v0 60/50=1.2, v1 50/50=1, v2 60/50=1.2, v3 50/50=1 -> 1.1 -> 0.1.
    CHECK_NEAR(tr.matrix[1 * 2 + 0], 0.1, 1e-12);
    CHECK(tr.n[1] == 4 && tr.dropped[1] == 0);

    // Pairing is by viewpointId rank, not storage order: reversing B's record order is a no-op.
    std::vector<RecordGroup> shuffled = groups;
    std::reverse(shuffled[1].records.begin(), shuffled[1].records.end());
    const TransferRegret tr2 = ComputeTransferRegret(shuffled);
    CHECK_NEAR(tr2.matrix[1], 0.5, 1e-12);
    CHECK_NEAR(tr2.matrix[2], 0.1, 1e-12);

    // A's chosen cell rejected (+inf) in B: that view is dropped and counted.
    std::vector<RecordGroup> rej = groups;
    rej[1].records[0].costVector[1] = kInf; // v0: A chose cell 1
    const TransferRegret tr3 = ComputeTransferRegret(rej);
    CHECK(tr3.n[1] == 3 && tr3.dropped[1] == 1);
    CHECK_NEAR(tr3.matrix[1], (1.0 + 2.0 + 1.0) / 3.0 - 1.0, 1e-12);

    // Unequal sizes cannot be paired.
    std::vector<RecordGroup> uneven = groups;
    uneven[1].records.pop_back();
    const TransferRegret tr4 = ComputeTransferRegret(uneven);
    CHECK(std::isnan(tr4.matrix[1]) && tr4.n[1] == 0);
    CHECK(tr4.matrix[0] == 0.0); // diagonal still defined
}

void TestFramingFractionKnownAnswers() {
    // Camera at (0,0,10) looking at the origin, +Y up, fovy 90 deg (tan = 1), aspect 1:
    // inside iff depth > 0 and |x|, |y| <= depth (depth = 10 - z).
    const std::vector<Vector3> cloud = {
        { 0, 0, 0 }, { 9, 0, 0 }, { 0, 9.9f, 0 },          // inside
        { 11, 0, 0 }, { 0, 0, 20 }, { 0, -10.5f, 0 } };    // wide, behind the camera, tall
    const Vector3 eye = { 0, 0, 10 }, target = { 0, 0, 0 }, up = { 0, 1, 0 };
    CHECK_NEAR(FramingFraction(cloud, eye, target, up, 90.0, 1.0), 3.0 / 6.0, 1e-12);
    // aspect 2 widens x to |x| <= 2*depth: (11,0,0) is now inside; y unchanged.
    CHECK_NEAR(FramingFraction(cloud, eye, target, up, 90.0, 2.0), 4.0 / 6.0, 1e-12);
    // Narrow fovy 45: tan(22.5) = 0.4142 -> |x| <= 4.14 at depth 10: only the origin survives.
    CHECK_NEAR(FramingFraction(cloud, eye, target, up, 45.0, 1.0), 1.0 / 6.0, 1e-12);
    // Camera far away looking at the cloud: everything framed -> 1.0.
    CHECK_NEAR(FramingFraction(cloud, { 0, 0, 1000 }, target, up, 45.0, 1.0), 1.0, 1e-12);
    const std::vector<Vector3> tight = { { 0, 0, 0 }, { 1, 1, 0 }, { -1, 0.5f, 0.5f } };
    CHECK_NEAR(FramingFraction(tight, { 0, 0, 1000 }, target, up, 45.0, 1.0), 1.0, 1e-12);
    // Looking away from the cloud: 0.0.
    CHECK_NEAR(FramingFraction(tight, eye, { 0, 0, 20 }, up, 90.0, 1.0), 0.0, 1e-12);
    // Degenerate input returns 0, never NaN.
    CHECK(FramingFraction(tight, eye, eye, up, 90.0, 1.0) == 0.0);
    CHECK(FramingFraction({}, eye, target, up, 90.0, 1.0) == 0.0);
    CHECK(FramingFraction(tight, eye, target, up, 0.0, 1.0) == 0.0);
    // View direction parallel to up: undefined screen axes -> 0.
    CHECK(FramingFraction(tight, eye, target, { 0, 0, 1 }, 90.0, 1.0) == 0.0);

    // Per-record: shell distance matters (the 0.4x-shell question). Unit-ish cloud, fovy 45.
    const std::vector<Vector3> ball = { { 0, 0, 0 }, { 1, 0, 0 }, { -1, 0, 0 }, { 0, 1, 0 },
                                        { 0, -1, 0 }, { 0, 0, 1 }, { 0, 0, -1 }, { 1, 1, 1 } };
    std::vector<DatasetRecord> recs;
    for (float d : { 1.5f, 3.0f, 30.0f }) {
        DatasetRecord r = Rec(0, 1.0f);
        r.pose.posZ = d;
        r.pose.fov = 45.0f;
        recs.push_back(r);
    }
    const std::vector<double> phi = FramingPerView(recs, ball, { 0, 0, 0 }, 45.0, 1.0);
    CHECK(phi.size() == 3);
    if (phi.size() == 3) {
        CHECK(phi[0] > 0.0 && phi[0] < 1.0); // close: partially framed
        CHECK(phi[0] < phi[1] && phi[1] <= phi[2]);
        CHECK_NEAR(phi[2], 1.0, 1e-12);
        // hand count at d = 1.5: tan(22.5) = 0.41421; depth = 1.5 - z; keep iff |x|,|y| <= depth*0.41421.
        //  (0,0,0) in; (+-1,0,0): 1 > 0.62 out; (0,+-1,0) out; (0,0,1): depth 0.5 in; (0,0,-1): depth 2.5 in;
        //  (1,1,1): depth 0.5, 1 > 0.207 out  -> 3 of 8.
        CHECK_NEAR(phi[0], 3.0 / 8.0, 1e-12);
    }
    // Pole camera (view direction ~ +Y): the Z-up fallback keeps the basis valid.
    DatasetRecord pole = Rec(0, 1.0f);
    pole.pose.posY = 30.0f;
    pole.pose.fov = 45.0f;
    const std::vector<double> polePhi = FramingPerView(std::vector<DatasetRecord>{ pole }, ball, { 0, 0, 0 }, 45.0, 1.0);
    CHECK(polePhi.size() == 1 && polePhi[0] > 0.99);
    // fov fallback is used when the record carries none.
    DatasetRecord nofov = recs[0];
    nofov.pose.fov = 0.0f;
    CHECK(FramingPerView(std::vector<DatasetRecord>{ nofov }, ball, { 0, 0, 0 }, 45.0, 1.0)[0] == phi[0]);

    const FramingStats s = SummarizeFraming({ 0.0, 0.5, 1.0 });
    CHECK(s.n == 3);
    CHECK_NEAR(s.mean, 0.5, 1e-12);
    CHECK_NEAR(s.p10, 0.1, 1e-12);
    CHECK(s.min == 0.0);
    CHECK(SummarizeFraming({}).n == 0);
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

int RunCli(const fs::path& exe, const fs::path& dataset, const fs::path& out,
           const std::string& extraArgs = {}) {
    const std::string cmd = "\"\"" + exe.string() + "\" --dataset \"" + dataset.string() +
                            "\" --out \"" + out.string() + "\"" + extraArgs + " > NUL 2>&1\"";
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

    // Opt-in statistics: the default part of the report is untouched, the extras
    // are appended, and a default run writes none of the extra files.
    auto slurp = [](const fs::path& f) {
        std::ifstream in(f, std::ios::binary);
        std::string t((std::istreambuf_iterator<char>(in)), std::istreambuf_iterator<char>());
        t.erase(std::remove(t.begin(), t.end(), '\r'), t.end()); // text-mode CRLF on Windows
        return t;
    };
    auto dropCommandRow = [](std::string t) {
        const std::size_t a = t.find("| command |");
        if (a != std::string::npos) t.erase(a, t.find('\n', a) - a + 1);
        return t;
    };
    CHECK(!fs::exists(dir / "learn_audit_groups.csv"));
    CHECK(!fs::exists(dir / "learn_audit_regret.csv"));
    CHECK(slurp(dir / "learn_audit.md").find("Opt-in statistics") == std::string::npos);
    CHECK(DatasetFile::Write(dir / "learn2.nospds", flat));
    const int rcStats = RunCli(exe, dir / "learn.nospds", dir / "learn_stats",
                               " --ci --ci-samples 200 --group-by file --datasets \"" +
                                   (dir / "learn.nospds").string() + "," + (dir / "learn2.nospds").string() +
                                   "\" --transfer-regret");
    CHECK(rcStats == 0); // same verdict/exit code as the default run
    const std::string base = dropCommandRow(slurp(dir / "learn_audit.md"));
    const std::string ext = dropCommandRow(slurp(dir / "learn_stats.md"));
    const std::size_t cut = ext.find("\n## Opt-in statistics");
    CHECK(cut != std::string::npos);
    CHECK(cut != std::string::npos && ext.substr(0, cut) == base.substr(0, cut) && base.size() == cut);
    CHECK(ext.find("Transfer regret") != std::string::npos);
    CHECK(fs::exists(dir / "learn_stats_groups.csv"));
    CHECK(fs::exists(dir / "learn_stats_regret.csv"));
    // The default CSV is byte-identical with and without the opt-in flags.
    CHECK(slurp(dir / "learn_audit.csv") == slurp(dir / "learn_stats.csv"));
    // Deterministic CI: a second identical run is byte-identical.
    const int rcStats2 = RunCli(exe, dir / "learn.nospds", dir / "learn_stats2", " --ci --ci-samples 200");
    const int rcStats3 = RunCli(exe, dir / "learn.nospds", dir / "learn_stats3", " --ci --ci-samples 200");
    CHECK(rcStats2 == 0 && rcStats3 == 0);
    CHECK(slurp(dir / "learn_stats2_groups.csv") == slurp(dir / "learn_stats3_groups.csv"));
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
    TestDefaultOutputUnchangedVsGolden();
    TestRadiusDecadeFixesLogUniformDegeneracy();
    TestBootstrapCi();
    TestTransferRegret();
    TestFramingFractionKnownAnswers();
    TestCliExitCodes();
    std::printf("Checks: %d, Failures: %d\n", g_checks, g_failures);
    return g_failures == 0 ? 0 : 1;
}
