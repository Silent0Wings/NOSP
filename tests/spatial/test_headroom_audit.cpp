// Tests for nosp::spatial::HeadroomAudit + the nosp_headroom_audit CLI
// (backlog headroom-ceiling-precheck, plan_headroom_ceiling_precheck.md §5).
// Self-contained CHECK harness (house pattern).

#include "nosp/render/MeshAsset.hpp"
#include "nosp/spatial/DatasetSchema.hpp"
#include "nosp/spatial/HeadroomAudit.hpp"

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

void TestReproducesPublishedM2RescopeNumbers() {
    // The 2026-10-06 M2 re-scope (build/m2_rescope_metrics.py) published, for
    // the interleaved held-out views (viewId % 10 == 5) of the synthetic
    // m1_dataset_5000.nospds: const (X, t=0.50) mean C/C_SAH = 1.00179 and
    // oracle = 0.99720. Reproducing them proves this port is faithful.
    bool present = false;
    const std::vector<DatasetRecord> all = ReadIfPresent(".ignore/benchmark_results/m1_dataset_5000.nospds", present);
    if (!present) {
        std::printf("m2-rescope reproduction: skipped (synthetic forensic dataset absent)\n");
        return;
    }
    std::vector<DatasetRecord> held;
    for (const auto& r : all) if (r.pose.viewpointId % 10 == 5) held.push_back(r);
    CHECK(held.size() == 500);
    const RatioStats c = CellRatioStats(held, 25); // X, t = 0.50
    const RatioStats o = OracleRatioStats(held);
    std::printf("m2-rescope reproduction: const(X,0.50) %.5f (published 1.00179), oracle %.5f (published 0.99720)\n",
                c.mean, o.mean);
    CHECK_NEAR(c.mean, 1.00179, 1e-5);
    CHECK_NEAR(o.mean, 0.99720, 1e-5);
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
    TestFlatSurfaceSaysNothingToLearn();
    TestSahAlreadyOptimalSaysNothingToLearn();
    TestLearnableFixturePasses();
    TestRandomBaselineSeeded();
    TestSpatialMedianUsesLargestExtent();
    TestReproducesPublishedM2RescopeNumbers();
    TestCliExitCodes();
    std::printf("Checks: %d, Failures: %d\n", g_checks, g_failures);
    return g_failures == 0 ? 0 : 1;
}
