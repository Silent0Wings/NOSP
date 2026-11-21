// Tests for nosp::spatial::BatchDataCollector — plan_batch_data_collector.md
// section 5 (matrix T1-T7). Self-contained CHECK harness (house pattern),
// own main(). Target: nosp_collector_tests (CMakeLists.txt already wired).
//
// BLIND-DESIGN NOTE: this suite was authored WITHOUT reading
// src/spatial/BatchDataCollector.cpp or DatagenMain.cpp (both are being
// written by a parallel agent under the same batch), strictly against the
// frozen headers (BatchDataCollector.hpp / DatasetSchema.hpp) and plan
// sections 3/4/5. Assertions whose exact semantics are implementation-defined
// — especially T4 (sidecar layout) and T5 (how refusal surfaces from a
// [[nodiscard]] CollectStats with no exceptions by repo style) — carry
// inline comments stating the assumed contract; adjust them to the
// implementation's actual refusal/sidecar signal if they trip.

#include "nosp/spatial/FamilyDatasetSchema.hpp"
#include "nosp/spatial/BatchDataCollector.hpp"
#include "nosp/render/MeshAsset.hpp"
#include "nosp/spatial/DatasetProvenance.hpp"
#include "nosp/spatial/DatasetSchema.hpp"
#include "nosp/spatial/HierarchicalDatasetExporter.hpp"
#include "nosp/spatial/TraversalKernel.hpp"
#include "nosp/spatial/ViewAlignedSplitter.hpp" // kMinViewDepthT / kMaxViewDepthT

#include <chrono>
#include <cmath>
#include <limits>
#include <cstdint>
#include <cstdio>
#include <cstdlib>
#include <cstring>
#include <filesystem>
#include <fstream>
#include <iterator>
#include <random>
#include <string>
#include <system_error>
#include <thread>
#include <vector>

namespace fs = std::filesystem;

// argv[0] of this test binary, set by main(); used to find nosp_datagen next to it.
std::string g_selfPath;

// Repository root, found from this source file's location (tests/spatial/<file>),
// so data files (external/3d/bunny.obj.txt, src/...) do not depend on the current
// directory. Empty if that guess is wrong (e.g. __FILE__ is not absolute and the
// sources moved): callers then fall back to the old walk-up from the current directory.
const std::string& RepoRootDir() {
    static const std::string root = [] {
        std::error_code ec;
        const fs::path src = fs::absolute(fs::path(__FILE__), ec);
        if (ec) return std::string();
        const fs::path cand = src.parent_path().parent_path().parent_path();
        if (nosp::render::ResolveBunnyAssetPath(cand.string()).empty()) return std::string();
        return cand.string();
    }();
    return root;
}

using nosp::spatial::BatchDataCollector;
using nosp::spatial::CollectStats;
using nosp::spatial::DatasetFile;
using nosp::spatial::DatasetGenConfig;
using nosp::spatial::DatasetHeader;
using nosp::spatial::DatasetProvenance;
using nosp::spatial::DatasetRecord;
using nosp::spatial::Triangle;
using nosp::spatial::kDatasetSchemaVersion;
using nosp::spatial::kMaxViewDepthT;
using nosp::spatial::kMinViewDepthT;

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

// ---------------------------------------------------------------------------
// Temp-artifact helpers. Every run writes under std::filesystem::
// temp_directory_path() with a "nosp_bdc_" prefix and is removed at the end
// of its test unless NOSP_KEEP_TEST_FILES=1 (Cleanup mirrors the pattern in
// tests/camera/test_pose_serializer.cpp).
// ---------------------------------------------------------------------------

/// Remove a dataset plus BOTH plausible sidecar spellings (plan 4.3 writes
/// "PATH.ckpt" — append ".ckpt" to the full path — but the exact filename is
/// not frozen, so we clear "x.nospds.ckpt" and the extension-replaced
/// "x.ckpt" alike).
void RemoveQuiet(const fs::path& p) {
    std::error_code ec;
    fs::remove(p, ec);
    fs::remove(fs::path(p.string() + ".ckpt"), ec);
    fs::remove(fs::path(p).replace_extension(".ckpt"), ec);
    fs::remove(nosp::spatial::ProvenancePathFor(p), ec);
    fs::remove(fs::path(nosp::spatial::ProvenancePathFor(p).string() + ".tmp"), ec);
}

/// Delete test artifacts unless NOSP_KEEP_TEST_FILES=1 (prints kept paths).
void Cleanup(const fs::path& p) {
    const char* keep = std::getenv("NOSP_KEEP_TEST_FILES");
    if (keep && keep[0] == '1') {
        std::printf("kept: %s\n", p.string().c_str());
        const fs::path sideA(p.string() + ".ckpt");
        const fs::path sideB = fs::path(p).replace_extension(".ckpt");
        if (fs::exists(sideA)) std::printf("kept: %s\n", sideA.string().c_str());
        if (fs::exists(sideB) && sideB != sideA)
            std::printf("kept: %s\n", sideB.string().c_str());
        return;
    }
    RemoveQuiet(p);
}

fs::path TempPath(const char* name) {
    return fs::temp_directory_path() / name;
}

/// Slurp a file as raw bytes (empty vector == missing/unreadable).
std::vector<char> ReadBytes(const fs::path& p) {
    std::ifstream in(p, std::ios::binary);
    if (!in.is_open()) return {};
    return std::vector<char>(std::istreambuf_iterator<char>(in),
                             std::istreambuf_iterator<char>());
}

bool FilesIdentical(const fs::path& a, const fs::path& b) {
    const std::vector<char> ba = ReadBytes(a);
    const std::vector<char> bb = ReadBytes(b);
    if (ba.empty() || ba.size() != bb.size()) return false;
    return std::memcmp(ba.data(), bb.data(), ba.size()) == 0;
}

/// True iff DatasetFile::Read accepts the file (magic/version/size/CRC all
/// pass) — the schema-level "healthy" oracle used by T5.
bool HealthyDataset(const fs::path& p) {
    DatasetHeader hdr{};
    std::vector<DatasetRecord> recs;
    return DatasetFile::Read(p, hdr, recs, nullptr);
}

/// Flip one byte in place (xor 0xFF). Returns false if the file could not be
/// opened/seeked.
bool CorruptByte(const fs::path& p, std::size_t offset) {
    std::fstream f(p, std::ios::in | std::ios::out | std::ios::binary);
    if (!f.is_open()) return false;
    f.seekg(static_cast<std::streamoff>(offset));
    char c = 0;
    f.read(&c, 1);
    if (f.gcount() != 1) return false;
    c = static_cast<char>(c ^ 0xFF);
    f.seekp(static_cast<std::streamoff>(offset));
    f.write(&c, 1);
    f.flush();
    return f.good();
}

// ---------------------------------------------------------------------------
// T6 — progress callback capture. Collect takes a PLAIN FUNCTION POINTER
// (no captures possible), so state lives in file-static storage.
// ---------------------------------------------------------------------------
static std::vector<std::uint32_t> g_progDone;
static std::vector<std::uint32_t> g_progTotal;
static std::vector<std::thread::id> g_progThread;

static void CaptureProgress(std::uint32_t done, std::uint32_t total) {
    g_progDone.push_back(done);
    g_progTotal.push_back(total);
    g_progThread.push_back(std::this_thread::get_id());
}

static void ResetProgress() {
    g_progDone.clear();
    g_progTotal.clear();
    g_progThread.clear();
}

// ---------------------------------------------------------------------------
// Shared fixtures.
// ---------------------------------------------------------------------------

/// Deterministic synthetic scene (same generator style as the other spatial
/// test fixtures — std::mt19937, seed-driven). Small on purpose: T2's 5,000
/// views must finish inside the suite budget, and per-view cost scales with
/// scene size.
std::vector<Triangle> MakeSyntheticScene(unsigned seed) {
    std::mt19937 rng(seed);
    std::uniform_real_distribution<float> px(-2.0f, 2.0f);
    std::uniform_real_distribution<float> py(-1.0f, 1.0f);
    std::uniform_real_distribution<float> pz(-2.0f, 2.0f);
    std::uniform_real_distribution<float> off(-0.12f, 0.12f);

    std::vector<Triangle> tris;
    tris.reserve(60);
    for (int i = 0; i < 60; ++i) {
        const float cx = px(rng), cy = py(rng), cz = pz(rng);
        Triangle t;
        t.v0 = { cx + off(rng), cy + off(rng), cz + off(rng) };
        t.v1 = { cx + off(rng), cy + off(rng), cz + off(rng) };
        t.v2 = { cx + off(rng), cy + off(rng), cz + off(rng) };
        tris.push_back(t);
    }
    return tris;
}

/// Base config for the fast tests: rayGrid = 16 is the profiler's floor
/// (clamped [16,128], plan 4.1) and keeps every small run sub-second.
DatasetGenConfig MakeConfig(const fs::path& out, std::uint32_t views) {
    DatasetGenConfig cfg;
    cfg.outputPath = out;
    cfg.viewCount = views;
    cfg.rayGrid = 16;
    cfg.gridSteps = 50; // default -> 3*(50+1) = 153 candidates == kCandidateCount
    cfg.seed = 1337;
    return cfg;
}

// ---------------------------------------------------------------------------
// T1 — thread-count-invariance (plan matrix row T1; todo L383). THE core
// property: the state-array ordered writer (plan 4.2) must emit records in
// strict ascending viewId order regardless of how workers claim them, so the
// full file bytes are identical for threadCount = 1, 2, 7.
// ---------------------------------------------------------------------------
void TestThreadCountInvariance() {
    const std::vector<Triangle> scene = MakeSyntheticScene(1337);
    const std::uint32_t kViews = 48;

    const fs::path p1 = TempPath("nosp_bdc_t1_t1.nospds");
    const fs::path p2 = TempPath("nosp_bdc_t1_t2.nospds");
    const fs::path p7 = TempPath("nosp_bdc_t1_t7.nospds");
    RemoveQuiet(p1); RemoveQuiet(p2); RemoveQuiet(p7);

    const std::uint32_t threads[3] = { 1, 2, 7 };
    const fs::path paths[3] = { p1, p2, p7 };
    CollectStats stats[3];

    for (int i = 0; i < 3; ++i) {
        DatasetGenConfig cfg = MakeConfig(paths[i], kViews);
        cfg.threadCount = threads[i];
        stats[i] = BatchDataCollector::Collect(cfg, scene);
        CHECK(stats[i].viewsCompleted == kViews);
        CHECK(stats[i].recordsWritten == kViews);
    }

    // Full-file byte identity, pairwise across all three thread counts.
    const std::vector<char> b1 = ReadBytes(p1);
    const std::vector<char> b2 = ReadBytes(p2);
    const std::vector<char> b7 = ReadBytes(p7);
    CHECK(!b1.empty() && !b2.empty() && !b7.empty());
    CHECK(b1.size() == b2.size() && b2.size() == b7.size());
    CHECK(FilesIdentical(p1, p2));
    CHECK(FilesIdentical(p1, p7));

    // CRC over the file bytes AND the CollectStats-reported stream CRC both
    // equal across thread counts.
    const std::uint32_t c1 = nosp::spatial::ComputeCRC32(b1.data(), b1.size());
    const std::uint32_t c2 = nosp::spatial::ComputeCRC32(b2.data(), b2.size());
    const std::uint32_t c7 = nosp::spatial::ComputeCRC32(b7.data(), b7.size());
    CHECK(c1 == c2 && c2 == c7);
    CHECK(stats[0].crc32 == stats[1].crc32 && stats[1].crc32 == stats[2].crc32);

    std::printf("thread-count-invariance: t=1/2/7 byte-identical, %u bytes, "
                "crc=0x%08X (PASS)\n", static_cast<unsigned>(b1.size()), c1);

    Cleanup(p1); Cleanup(p2); Cleanup(p7);
}

// ---------------------------------------------------------------------------
// T2 — record-count-and-validity (M1: >= 5,000 records, plan matrix row T2).
// One record per VIEW (plan 4.1), so 5,000 records needs viewCount = 5,000.
// rayGrid is already at its 16 floor and the scene is tiny to keep this run
// inside the ~20 s sub-budget; elapsed time is printed for the record.
// ---------------------------------------------------------------------------
void TestRecordCountAndValidity() {
    const std::vector<Triangle> scene = MakeSyntheticScene(1337);
    const std::uint32_t kViews = 5000;

    const fs::path p = TempPath("nosp_bdc_t2.nospds");
    RemoveQuiet(p);

    DatasetGenConfig cfg = MakeConfig(p, kViews);
    cfg.threadCount = 0; // hardware_concurrency: parallelise the big run

    const auto t0 = std::chrono::steady_clock::now();
    const CollectStats stats = BatchDataCollector::Collect(cfg, scene);
    const double elapsedMs = std::chrono::duration<double, std::milli>(
        std::chrono::steady_clock::now() - t0).count();

    // M1 acceptance: >= 5,000 records (plan section 7).
    CHECK(stats.recordsWritten >= 5000);
    CHECK(stats.viewsCompleted == kViews);
    CHECK(stats.recordsWritten == kViews); // one record per view

    DatasetHeader hdr{};
    std::vector<DatasetRecord> recs;
    std::string err;
    const bool ok = DatasetFile::Read(p, hdr, recs, &err);
    if (!ok) std::fprintf(stderr, "DatasetFile::Read failed: %s\n", err.c_str());
    CHECK(ok);
    CHECK(hdr.recordCount == recs.size());
    CHECK(recs.size() >= 5000);
    CHECK(hdr.recordCount == stats.recordsWritten);

    // viewId (= pose.viewpointId): strictly ascending (implies unique) and
    // every id in [0, totalViews). With count == 5000 strictly-ascending ids
    // in range, the id set is exactly {0..4999}.
    bool ascending = true;
    bool inRange = true;
    for (std::size_t i = 0; i < recs.size(); ++i) {
        const std::uint32_t id = recs[i].pose.viewpointId;
        if (i > 0 && !(id > recs[i - 1].pose.viewpointId)) ascending = false;
        if (id >= kViews) inRange = false;
    }
    CHECK(ascending);
    CHECK(inRange);

    if (elapsedMs > 20000.0) {
        std::printf("record-count: NOTE — big run took %.1f s (>20 s budget); "
                    "consider lowering gridSteps if this recurs\n",
                    elapsedMs / 1000.0);
    }
    std::printf("record-count: %zu records / %u views, viewIds 0..%u ascending, "
                "%.1f s (PASS)\n", recs.size(), kViews,
                recs.empty() ? 0u : recs.back().pose.viewpointId,
                elapsedMs / 1000.0);

    Cleanup(p);
}

// ---------------------------------------------------------------------------
// T3 — determinism-across-runs (plan matrix row T3): identical config,
// identical seed, two separate runs -> byte-identical files.
// ---------------------------------------------------------------------------
void TestDeterminismAcrossRuns() {
    const std::vector<Triangle> scene = MakeSyntheticScene(1337);
    const std::uint32_t kViews = 48;

    const fs::path pa = TempPath("nosp_bdc_t3_a.nospds");
    const fs::path pb = TempPath("nosp_bdc_t3_b.nospds");
    RemoveQuiet(pa); RemoveQuiet(pb);

    const CollectStats sa = BatchDataCollector::Collect(MakeConfig(pa, kViews), scene);
    const CollectStats sb = BatchDataCollector::Collect(MakeConfig(pb, kViews), scene);
    CHECK(sa.viewsCompleted == kViews && sb.viewsCompleted == kViews);

    const std::vector<char> ba = ReadBytes(pa);
    const std::vector<char> bb = ReadBytes(pb);
    CHECK(!ba.empty() && ba.size() == bb.size());
    CHECK(FilesIdentical(pa, pb));
    CHECK(sa.crc32 == sb.crc32);

    std::printf("determinism-across-runs: run A == run B, %u bytes, crc=0x%08X "
                "(PASS)\n", static_cast<unsigned>(ba.size()), sa.crc32);

    Cleanup(pa); Cleanup(pb);
}

// ---------------------------------------------------------------------------
// T4 — checkpoint-resume (plan matrix row T4 / plan 4.3).
//
// DESIGN (documented deviation, sanctioned by the orchestrator): plan row T4
// trims the .ckpt sidecar to a mid-run state and expects viewsSkipped == K+1.
// The sidecar's BINARY/TEXT LAYOUT is described only as fields
// { lastContiguousViewId, recordsWritten, crc32 } (plan 4.3) with no frozen
// encoding, and we may not read the implementation, so trimming is not
// testable blind. Instead we exercise the SAME resume/skip path end-to-end
// via the re-run-resume-over-itself form: a full run leaves a FINAL sidecar
// (plan 4.3: "Final close: rewrite sidecar with total + final CRC"), and a
// second Collect with resume=true on the SAME output path must skip ALL
// views, report viewsSkipped == total, and leave the file byte-identical.
// This proves (a) resume skips checkpointed views, (b) an already-complete
// dataset is reproduced, not rewritten or appended to.
// ---------------------------------------------------------------------------
void TestCheckpointResume() {
    const std::vector<Triangle> scene = MakeSyntheticScene(1337);
    const std::uint32_t kViews = 48;

    const fs::path p = TempPath("nosp_bdc_t4.nospds");
    RemoveQuiet(p);

    DatasetGenConfig cfg = MakeConfig(p, kViews);
    cfg.checkpointEvery = 4; // frequent flushes -> sidecar exercised during run
    cfg.resume = false;

    const CollectStats full = BatchDataCollector::Collect(cfg, scene);
    CHECK(full.viewsCompleted == kViews);
    CHECK(full.recordsWritten == kViews);
    const std::vector<char> bytesFull = ReadBytes(p);
    CHECK(!bytesFull.empty());

    // Sidecar must exist after a completed run (plan 4.3 "Final close"), but
    // the exact filename is not frozen ("PATH.ckpt" read literally =
    // append ".ckpt"; extension-replace spelling accepted too).
    const fs::path sideA(p.string() + ".ckpt");
    const fs::path sideB = fs::path(p).replace_extension(".ckpt");
    CHECK(fs::exists(sideA) || fs::exists(sideB));

    cfg.resume = true;
    const CollectStats resumed = BatchDataCollector::Collect(cfg, scene);

    // The complete dataset must be skipped view-for-view...
    CHECK(resumed.viewsSkipped == kViews);
    // ...and nothing re-collected (if the implementation instead reports
    // skipped views inside viewsCompleted, relax this to
    // resumed.viewsCompleted == 0 || resumed.viewsSkipped == kViews and say
    // so in the failure output).
    CHECK(resumed.viewsCompleted == 0);
    // Final CRC re-reported for the unchanged stream.
    CHECK(resumed.crc32 == full.crc32);
    // File byte-identical to the uninterrupted run: no append, no rewrite.
    const std::vector<char> bytesResume = ReadBytes(p);
    CHECK(bytesResume.size() == bytesFull.size());
    CHECK(bytesResume.size() == bytesFull.size() &&
          std::memcmp(bytesResume.data(), bytesFull.data(),
                      bytesResume.size()) == 0);

    std::printf("checkpoint-resume: skipped %u/%u views, file unchanged, "
                "crc=0x%08X (PASS)\n", resumed.viewsSkipped, kViews,
                resumed.crc32);

    Cleanup(p);
}

// ---------------------------------------------------------------------------
// T5 — crc-detection (plan matrix row T5 / plan 4.3 "validate crc by
// re-reading the file records").
//
// BLIND-DESIGN NOTE (orchestrator): Collect is [[nodiscard]] CollectStats,
// the repo forbids exceptions, and plan 4.3 says corrupt input must be
// REFUSED "with error" — but refusal has no frozen surface. We assume
// refusal looks like zero work (recordsWritten == 0 && crc32 == 0) and pin
// the invariant that IS documented: NO SILENT SUCCESS. If the implementation
// surfaces refusal differently (e.g. viewsSkipped == total + crc32 == 0) or
// detects-and-regenerates (viewsCompleted == total but file repaired), the
// disjunctions below still hold where correct; adjust the printed stats
// assertions if a failure here is tripped by a legitimate refusal shape.
// ---------------------------------------------------------------------------
void TestCrcDetection() {
    const std::vector<Triangle> scene = MakeSyntheticScene(1337);
    const std::uint32_t kViews = 48;

    const fs::path p = TempPath("nosp_bdc_t5.nospds");
    RemoveQuiet(p);

    DatasetGenConfig cfg = MakeConfig(p, kViews);
    cfg.checkpointEvery = 4;
    const CollectStats full = BatchDataCollector::Collect(cfg, scene);
    CHECK(full.viewsCompleted == kViews);
    CHECK(full.recordsWritten == kViews);

    // Corrupt ONE byte inside the first record payload (past the 64-byte
    // header) so only CRC validation — not magic/size checks — can catch it.
    CHECK(HealthyDataset(p)); // precondition: pristine file reads clean
    const bool flipped = CorruptByte(p, sizeof(DatasetHeader) + 8);
    CHECK(flipped);
    CHECK(!HealthyDataset(p)); // the flip really landed (T5 is not vacuous)

    cfg.resume = true;
    const CollectStats stats = BatchDataCollector::Collect(cfg, scene);
    const bool repaired = HealthyDataset(p);

    // PRIMARY (plan T5 "never silently proceeds"): a full-looking collection
    // of a corrupt file without repairing it is a failure.
    CHECK(!(stats.viewsCompleted == kViews) || repaired);
    // Refusal-or-repair: either the run wrote nothing into the corrupt file
    // (refused before touching it) or it left a schema-valid file behind.
    CHECK(stats.recordsWritten == 0 || repaired);
    // Assumed refusal shape (see BLIND-DESIGN NOTE above — ADJUST this one to
    // the implementation's actual refusal signal if it trips): zero work AND
    // zero reported CRC, OR the file is schema-valid again. A run that reports
    // a nonzero final CRC while the file on disk is still corrupt CLAIMED
    // SUCCESS without ever validating it — that is the silent-success bug T5
    // exists to catch.
    CHECK(stats.crc32 == 0 || repaired);

    std::printf("crc-detection: resume-after-corrupt -> completed=%u skipped=%u "
                "written=%llu crc=0x%08X fileHealthy=%d\n",
                stats.viewsCompleted, stats.viewsSkipped,
                static_cast<unsigned long long>(stats.recordsWritten),
                stats.crc32, repaired ? 1 : 0);

    Cleanup(p);
}

// ---------------------------------------------------------------------------
// T6 — progress-callback (plan matrix row T6 / plan 4.3): invoked with
// done = 1..total exactly once each, strictly monotone, and from ONE thread
// (the writer) only.
// ---------------------------------------------------------------------------
void TestProgressCallback() {
    const std::vector<Triangle> scene = MakeSyntheticScene(1337);
    const std::uint32_t kViews = 48;

    const fs::path p = TempPath("nosp_bdc_t6.nospds");
    RemoveQuiet(p);

    ResetProgress();
    DatasetGenConfig cfg = MakeConfig(p, kViews);
    cfg.threadCount = 3; // concurrency below, single-threaded callback above
    const CollectStats stats =
        BatchDataCollector::Collect(cfg, scene, &CaptureProgress);

    CHECK(stats.viewsCompleted == kViews);
    CHECK(g_progDone.size() == kViews); // exactly one callback per view
    CHECK(g_progTotal.size() == kViews);

    bool exactSequence = true; // done == 1,2,3,...,total in order (=> no dups,
                               // no gaps, monotone — all three at once)
    bool totalsOk = true;
    for (std::size_t i = 0; i < g_progDone.size(); ++i) {
        if (g_progDone[i] != static_cast<std::uint32_t>(i + 1)) exactSequence = false;
        if (g_progTotal[i] != kViews) totalsOk = false;
    }
    CHECK(exactSequence);
    CHECK(totalsOk);

    // Single-thread assertion: every callback from the same (writer) thread.
    bool singleThread = !g_progThread.empty();
    for (std::size_t i = 1; i < g_progThread.size(); ++i) {
        if (g_progThread[i] != g_progThread[0]) singleThread = false;
    }
    CHECK(singleThread);

    std::printf("progress-callback: %zu callbacks, 1..%u exact, single writer "
                "thread (PASS)\n", g_progDone.size(), kViews);

    Cleanup(p);
}

// ---------------------------------------------------------------------------
// T8 — view-depth label population (schema v2). The view-aligned depth sweep is
// only worth running if its result reaches the FILE, so this asserts on records
// read back from disk rather than on the in-memory evaluation: every record
// must carry a slider inside the frozen band, a finite non-negative camera
// distance and a finite headroom, and at least one record must hold a real
// measurement instead of the "no label" defaults (distance 0).
// ---------------------------------------------------------------------------
void TestViewDepthLabelPopulation() {
    const std::vector<Triangle> scene = MakeSyntheticScene(1337);
    const std::uint32_t kViews = 12;

    const fs::path p = TempPath("nosp_bdc_t8.nospds");
    RemoveQuiet(p);

    DatasetGenConfig cfg = MakeConfig(p, kViews);
    cfg.threadCount = 2;
    const CollectStats stats = BatchDataCollector::Collect(cfg, scene);
    CHECK(stats.viewsCompleted == kViews);

    DatasetHeader hdr{};
    std::vector<DatasetRecord> recs;
    std::string err;
    const bool ok = DatasetFile::Read(p, hdr, recs, &err);
    if (!ok) std::fprintf(stderr, "DatasetFile::Read failed: %s\n", err.c_str());
    CHECK(ok);
    CHECK(recs.size() == kViews);
    CHECK(hdr.version == kDatasetSchemaVersion);
    CHECK(hdr.recordSize == sizeof(DatasetRecord));

    std::size_t labelled = 0;
    double headroomSum = 0.0;
    for (const DatasetRecord& rec : recs) {
        CHECK(rec.viewDepthBestT >= kMinViewDepthT);
        CHECK(rec.viewDepthBestT <= kMaxViewDepthT);
        CHECK(std::isfinite(rec.viewDepthBestDistance) && rec.viewDepthBestDistance >= 0.0f);
        CHECK(std::isfinite(rec.viewDepthHeadroomPct));
        if (rec.viewDepthBestDistance > 0.0f) ++labelled;
        headroomSum += double(rec.viewDepthHeadroomPct);
    }
    // The orbit rig never views this scene exactly edge-on, so every pose has a
    // usable depth interval; requiring at least one is the anti-vacuity floor.
    CHECK(labelled >= 1);

    std::printf("view-depth-label: %zu/%zu records carry a depth label, mean headroom "
                "%.2f%% (PASS)\n", labelled, recs.size(),
                recs.empty() ? 0.0 : headroomSum / double(recs.size()));

    Cleanup(p);
}

// ---------------------------------------------------------------------------
// T7 — cli-smoke (plan matrix row T7 / plan section 3 CLI). Runs the built
// nosp_datagen. The binary is located without using the current directory:
// CTest passes $<TARGET_FILE:nosp_datagen> in NOSP_DATAGEN_EXE (CMakeLists.txt,
// batch_data_collector), and otherwise the test looks next to its own binary
// (argv[0]). TOLERANT: if the binary is absent (target not configured —
// DatagenMain.cpp is conditional in CMake), the step is SKIPPED, not failed.
// ---------------------------------------------------------------------------
void TestCliSmoke() {
    fs::path exe;
    std::error_code exeEc;
    if (const char* fromCtest = std::getenv("NOSP_DATAGEN_EXE"); fromCtest != nullptr && *fromCtest) {
        exe = fromCtest;
        if (!fs::exists(exe, exeEc)) {
            std::fprintf(stderr, "cli-smoke: NOSP_DATAGEN_EXE=%s does not exist\n", fromCtest);
            CHECK(false);
            return;
        }
    } else if (!g_selfPath.empty()) {
        const fs::path self = fs::absolute(fs::path(g_selfPath), exeEc);
        if (!exeEc) {
            for (const char* name : { "nosp_datagen.exe", "nosp_datagen" }) {
                const fs::path c = self.parent_path() / name;
                if (fs::exists(c, exeEc)) { exe = c; break; }
            }
        }
    }
    if (exe.empty()) {
#ifdef NOSP_DATAGEN_EXPECTED
        // CMake configured nosp_datagen for this build: a missing binary is a
        // failure, never a silent skip (HTP: no green-by-skip).
        std::fprintf(stderr, "cli-smoke: nosp_datagen expected but not found "
                     "(NOSP_DATAGEN_EXE unset and not next to %s)\n", g_selfPath.c_str());
        CHECK(false);
#else
        std::printf("cli-smoke: skipped (nosp_datagen target not configured)\n");
#endif
        return;
    }

    auto quote = [](const std::string& s) { return "\"" + s + "\""; };
    // Windows cmd.exe /c quote-stripping pitfall: a command that BOTH starts
    // and ends with a quote while containing inner quotes gets the first and
    // last quote stripped, breaking the exe path. Canonical fix: wrap the
    // ENTIRE command in one more pair so cmd strips only the outer pair.
    // (This is why the suite passed from the repo root — where the bare name
    // was skipped — but failed under ctest's build-dir cwd.)
    // The CLI finds its default mesh by walking up from its working directory, so
    // start it in the repository root (when known): independent of where this
    // test was started. Commands that do their own `cd` simply override it.
    auto shellCmd = [&](const std::string& inner) {
        const std::string cd = RepoRootDir().empty() ? std::string()
                                                     : "cd /d " + quote(RepoRootDir()) + " && ";
        return "\"" + cd + inner + "\"";
    };

    // Happy path: --views 4 --threads 2 --out <temp> -> exit 0, schema-valid.
    const fs::path out = TempPath("nosp_bdc_t7.nospds");
    RemoveQuiet(out);
    std::string cmd = shellCmd(quote(exe.string()) +
                               " --views 4 --threads 2 --rays 16 --out " +
                               quote(out.string()));
    const int rcOk = std::system(cmd.c_str());
    CHECK(rcOk == 0);
    CHECK(fs::exists(out));

    DatasetHeader hdr{};
    std::vector<DatasetRecord> recs;
    std::string err;
    const bool ok = DatasetFile::Read(out, hdr, recs, &err);
    if (!ok) std::fprintf(stderr, "cli output failed DatasetFile::Read: %s\n",
                          err.c_str());
    CHECK(ok);
    CHECK(recs.size() == 4);
    CHECK(hdr.recordCount == 4);

    // Unknown flag -> nonzero exit (plan section 3: "exit 0 on success,
    // nonzero + message on validation failure").
    const fs::path outBad = TempPath("nosp_bdc_t7_bad.nospds");
    RemoveQuiet(outBad);
    std::string cmdBad = shellCmd(quote(exe.string()) +
                                  " --views 4 --definitely-not-a-real-flag --out " +
                                  quote(outBad.string()));
    const int rcBad = std::system(cmdBad.c_str());
    CHECK(rcBad != 0);

    std::printf("cli-smoke: exit=%d (valid run), exit=%d (unknown flag), "
                "%zu records (PASS)\n", rcOk, rcBad, recs.size());

    // bunny-ground-truth-dataset: the CLI collected on the canonical bunny and
    // says so in its provenance sidecar.
    DatasetProvenance prov;
    std::string perr;
    CHECK(nosp::spatial::ReadProvenance(nosp::spatial::ProvenancePathFor(out), prov, &perr));
    CHECK(prov.complete);
    CHECK(prov.tool == "nosp_datagen");
    CHECK(prov.sceneSource == "file");
    CHECK(prov.meshSha256 == nosp::render::kBunnyAssetSha256);
    CHECK(prov.triangleCount == nosp::render::kBunnyTriangleCount);
    CHECK(prov.recordCount == 4);
    CHECK(prov.payloadCrc32 == hdr.payloadCrc32);

    Cleanup(out); Cleanup(outBad);

    // datagen-check-mesh-regression-gate (mesh-asset-pipeline Done-when):
    // `--check-mesh` loads the bunny and reports its counts and bounds with no
    // window and no --out. Canonical values recorded from
    // `build/bin/nosp_datagen.exe --check-mesh` on 2026-10-16 (external/3d/bunny.obj.txt).
    const fs::path meshLog = TempPath("nosp_bdc_t7_check_mesh.txt");
    RemoveQuiet(meshLog);
    const int rcMesh = std::system(shellCmd(quote(exe.string()) + " --check-mesh > " +
                                            quote(meshLog.string())).c_str());
    std::string meshOut;
    {
        std::ifstream in(meshLog, std::ios::binary);
        meshOut.assign(std::istreambuf_iterator<char>(in), std::istreambuf_iterator<char>());
    }
    auto hasLine = [&](const char* line) {
        const bool found = meshOut.find(line) != std::string::npos;
        if (!found) std::fprintf(stderr, "check-mesh: missing line \"%s\" in:\n%s\n", line, meshOut.c_str());
        return found;
    };
    CHECK(rcMesh == 0);
    CHECK(hasLine("vertices      2503"));
    CHECK(hasLine("triangles     4968"));
    CHECK(hasLine("rejectedFaces 0"));
    CHECK(hasLine("aabb min      (-0.094380, 0.033310, -0.061679)"));
    CHECK(hasLine("aabb max      (0.060779, 0.186996, 0.058715)"));
    CHECK(hasLine("aabb center   (-0.016801, 0.110153, -0.001482)"));
    CHECK(hasLine("radius        0.124688"));
    CHECK(hasLine("window        none (headless)"));
    std::printf("check-mesh: exit=%d, bunny counts / bounds / headless asserted (PASS)\n", rcMesh);
    RemoveQuiet(meshLog);

    // --- datagen_missing_mesh_exits_2 (HTP N) --------------------------------
    {
        const fs::path outMissing = TempPath("nosp_bdc_t7_missing.nospds");
        RemoveQuiet(outMissing);
        const std::string c = shellCmd(quote(fs::absolute(exe).string()) +
                                       " --mesh does_not_exist_nosp.obj --views 2 --rays 16 --out " +
                                       quote(outMissing.string()));
        const int rc = std::system(c.c_str());
        CHECK(rc == 2);
        CHECK(!fs::exists(outMissing)); // no dataset created on failure
        CHECK(!fs::exists(nosp::spatial::ProvenancePathFor(outMissing)));
        Cleanup(outMissing);
    }

    // --- datagen_tampered_bunny_rejected (HTP N) -----------------------------
    // The default mesh is resolved by walking up from the working directory,
    // so a temp tree holding a one-byte-flipped external/3d/bunny.obj.txt is
    // what the CLI finds first. It must refuse (exit 2) and write nothing.
    {
        const std::string realBunny = nosp::render::ResolveBunnyAssetPath(RepoRootDir());
        CHECK(!realBunny.empty());
        if (!realBunny.empty()) {
            const fs::path root = TempPath("nosp_bdc_tampered_root");
            std::error_code ec;
            fs::remove_all(root, ec);
            fs::create_directories(root / "external" / "3d", ec);
            const fs::path fake = root / "external" / "3d" / "bunny.obj.txt";
            fs::copy_file(realBunny, fake, fs::copy_options::overwrite_existing, ec);
            CHECK(!ec);
            CHECK(CorruptByte(fake, 100));
            const fs::path outTampered = root / "tampered.nospds";
            const std::string c = shellCmd("cd /d " + quote(root.string()) + " && " +
                                           quote(fs::absolute(exe).string()) +
                                           " --views 2 --rays 16 --out " + quote(outTampered.string()));
            const int rc = std::system(c.c_str());
            CHECK(rc == 2);
            CHECK(!fs::exists(outTampered));
            fs::remove_all(root, ec);
        }
    }

    // --- cli_has_no_synthetic_path (HTP G) ------------------------------------
    {
        const std::string src = nosp::render::ResolveAssetPath("src/spatial/DatagenMain.cpp", RepoRootDir());
        CHECK(!src.empty());
        const std::vector<char> bytes = ReadBytes(src);
        const std::string text(bytes.begin(), bytes.end());
        CHECK(!text.empty());
        CHECK(text.find("GenerateSyntheticScene") == std::string::npos);
    }
}

// ---------------------------------------------------------------------------
// bunny-ground-truth-dataset (plan_bunny_ground_truth_dataset.md §5).
// ---------------------------------------------------------------------------

/// The canonical bunny's triangles, loaded the way nosp_datagen loads them.
/// Empty if the asset is missing -- callers CHECK that, so a missing asset
/// FAILS these tests rather than skipping them.
std::vector<Triangle> LoadBunnyTriangles() {
    const nosp::render::MeshLoadResult r = nosp::render::LoadBunnyMesh(RepoRootDir());
    if (!r.ok) return {};
    return r.mesh.triangles;
}

DatasetGenConfig MakeBunnyConfig(const fs::path& out, std::uint32_t views) {
    DatasetGenConfig cfg = MakeConfig(out, views);
    cfg.meshPath = nosp::render::ResolveBunnyAssetPath(RepoRootDir());
    std::string sha;
    if (!cfg.meshPath.empty()) (void)nosp::spatial::ComputeFileSha256Hex(cfg.meshPath, sha);
    cfg.meshSha256 = sha;
    return cfg;
}

void TestBunnySmallCollection() {
    const std::vector<Triangle> bunny = LoadBunnyTriangles();
    CHECK(bunny.size() == nosp::render::kBunnyTriangleCount);
    if (bunny.empty()) return;

    const fs::path out = TempPath("nosp_bdc_bunny_small.nospds");
    RemoveQuiet(out);
    const DatasetGenConfig cfg = MakeBunnyConfig(out, 16);
    const CollectStats st = BatchDataCollector::Collect(cfg, bunny);
    if (!st.ok) std::fprintf(stderr, "bunny collect failed: %s\n", st.errorMessage.c_str());
    CHECK(st.ok);
    CHECK(st.recordsWritten == 16);

    DatasetHeader hdr{};
    std::vector<DatasetRecord> recs;
    CHECK(DatasetFile::Read(out, hdr, recs, nullptr));
    CHECK(recs.size() == 16);

    DatasetProvenance prov;
    std::string err;
    CHECK(nosp::spatial::ReadProvenance(nosp::spatial::ProvenancePathFor(out), prov, &err));
    CHECK(prov.complete);
    CHECK(prov.sceneSource == "file");
    CHECK(prov.meshSha256 == nosp::render::kBunnyAssetSha256);
    CHECK(prov.triangleCount == nosp::render::kBunnyTriangleCount);
    CHECK(prov.sceneGeometrySha256.size() == 64);
    CHECK(prov.recordCount == 16);
    CHECK(prov.payloadCrc32 == st.crc32);
    CHECK(prov.payloadCrc32 == hdr.payloadCrc32);
    CHECK(prov.orbitRelaxSteps > 0); // design_intent §2 sampler is in use
    CHECK(prov.orbitRadiusEffective > 0.0f);

    // Every record is a real measurement on the bunny: finite SAH cost and a
    // finite best split.
    int finite = 0;
    for (const auto& r : recs) {
        if (std::isfinite(r.sahCost) && r.sahCost > 0.0f && std::isfinite(r.bestCost)) ++finite;
    }
    CHECK(finite == 16);
    std::printf("bunny-small: 16 views, crc32=0x%08X, geometry sha %s...\n", st.crc32,
                prov.sceneGeometrySha256.substr(0, 16).c_str());
    Cleanup(out);
}

void TestBunnyThreadInvarianceAndRerun() {
    const std::vector<Triangle> bunny = LoadBunnyTriangles();
    CHECK(!bunny.empty());
    if (bunny.empty()) return;

    const fs::path a = TempPath("nosp_bdc_bunny_t1.nospds");
    const fs::path b = TempPath("nosp_bdc_bunny_tn.nospds");
    const fs::path c = TempPath("nosp_bdc_bunny_tn_again.nospds");
    RemoveQuiet(a); RemoveQuiet(b); RemoveQuiet(c);

    DatasetGenConfig ca = MakeBunnyConfig(a, 8);
    ca.threadCount = 1;
    DatasetGenConfig cb = MakeBunnyConfig(b, 8);
    cb.threadCount = 4;
    DatasetGenConfig cc = MakeBunnyConfig(c, 8);
    cc.threadCount = 4;
    const CollectStats sa = BatchDataCollector::Collect(ca, bunny);
    const CollectStats sb = BatchDataCollector::Collect(cb, bunny);
    const CollectStats sc = BatchDataCollector::Collect(cc, bunny);
    CHECK(sa.ok && sb.ok && sc.ok);
    CHECK(sa.crc32 == sb.crc32);
    CHECK(FilesIdentical(a, b));       // bunny_thread_invariance
    CHECK(FilesIdentical(b, c));       // bunny_rerun_identical

    // Sidecars identical too, apart from the output-path-dependent fields
    // (none: the sidecar records the MESH path, not the output path).
    CHECK(FilesIdentical(nosp::spatial::ProvenancePathFor(a), nosp::spatial::ProvenancePathFor(b)));
    CHECK(FilesIdentical(nosp::spatial::ProvenancePathFor(b), nosp::spatial::ProvenancePathFor(c)));
    Cleanup(a); Cleanup(b); Cleanup(c);
}

void TestResumeRefusesForeignRun() {
    const std::vector<Triangle> bunny = LoadBunnyTriangles();
    CHECK(!bunny.empty());
    if (bunny.empty()) return;
    const std::vector<Triangle> other = MakeSyntheticScene(4242);

    // resume_rejects_different_mesh (HTP N): records written for scene A
    // must not be continued with scene B.
    const fs::path out = TempPath("nosp_bdc_resume_foreign.nospds");
    RemoveQuiet(out);
    DatasetGenConfig cfg = MakeBunnyConfig(out, 4);
    cfg.checkpointEvery = 1;
    CHECK(BatchDataCollector::Collect(cfg, bunny).ok);

    DatasetGenConfig resumeCfg = cfg;
    resumeCfg.resume = true;
    resumeCfg.meshPath.clear();
    resumeCfg.meshSha256.clear();
    const CollectStats bad = BatchDataCollector::Collect(resumeCfg, other);
    CHECK(!bad.ok);
    CHECK(bad.errorMessage.find("mesh or config differs") != std::string::npos);

    // Same scene but a different ray grid: also a different run.
    DatasetGenConfig resumeRays = cfg;
    resumeRays.resume = true;
    resumeRays.rayGrid = 32;
    const CollectStats badRays = BatchDataCollector::Collect(resumeRays, bunny);
    CHECK(!badRays.ok);
    CHECK(badRays.errorMessage.find("ray_grid") != std::string::npos);

    // The genuine resume (same scene, same config) still works.
    DatasetGenConfig resumeOk = cfg;
    resumeOk.resume = true;
    const CollectStats good = BatchDataCollector::Collect(resumeOk, bunny);
    if (!good.ok) std::fprintf(stderr, "genuine resume failed: %s\n", good.errorMessage.c_str());
    CHECK(good.ok);

    // A checkpointed dataset WITHOUT its provenance sidecar cannot be resumed:
    // nothing proves which scene its records came from.
    std::error_code ec;
    fs::remove(nosp::spatial::ProvenancePathFor(out), ec);
    const CollectStats orphan = BatchDataCollector::Collect(resumeOk, bunny);
    CHECK(!orphan.ok);
    CHECK(orphan.errorMessage.find("provenance") != std::string::npos);
    Cleanup(out);
}

void TestInMemorySceneIsMarked() {
    // Library callers may still collect on an in-memory scene (unit-test
    // fixtures), but the sidecar must say so -- downstream tooling rejects it
    // as non-canonical. The geometry hash is always present.
    const std::vector<Triangle> scene = MakeSyntheticScene(77);
    const fs::path out = TempPath("nosp_bdc_inmemory.nospds");
    RemoveQuiet(out);
    CHECK(BatchDataCollector::Collect(MakeConfig(out, 2), scene).ok);
    DatasetProvenance prov;
    CHECK(nosp::spatial::ReadProvenance(nosp::spatial::ProvenancePathFor(out), prov, nullptr));
    CHECK(prov.sceneSource == "in-memory");
    CHECK(prov.meshSha256.empty());
    CHECK(prov.sceneGeometrySha256.size() == 64);
    CHECK(prov.triangleCount == scene.size());
    Cleanup(out);
}

} // namespace

// ---------------------------------------------------------------------------
// Ordered path collection (orbit-generator-reconciliation
// `stage3-trajectory-mode`): records follow the path, the provenance names it,
// and a path combined with a multi-radius mode is refused.
// ---------------------------------------------------------------------------
void TestOrderedPathCollection() {
    const std::vector<Triangle> scene = MakeSyntheticScene(1337);
    const fs::path p = TempPath("nosp_bdc_path.nospds");
    RemoveQuiet(p);
    DatasetGenConfig cfg = MakeConfig(p, 12);
    cfg.orbitPath = "great_circle";
    cfg.pathInclinationDeg = 30.0f;
    const CollectStats st = BatchDataCollector::Collect(cfg, scene);
    CHECK(st.ok);
    CHECK(st.recordsWritten == 12);

    DatasetHeader hdr{};
    std::vector<DatasetRecord> recs;
    CHECK(DatasetFile::Read(p, hdr, recs, nullptr));
    double minStep = 1e9;
    double maxStep = -1e9;
    if (recs.size() == 12) {
        double cx = 0, cy = 0, cz = 0;
        for (const auto& r : recs) { cx += r.pose.posX; cy += r.pose.posY; cz += r.pose.posZ; }
        cx /= 12.0; cy /= 12.0; cz /= 12.0;
        for (std::size_t i = 0; i < 12; ++i) {
            CHECK(recs[i].pose.viewpointId == i); // record order = path order
            const auto& a = recs[i].pose;
            const auto& b = recs[(i + 1) % 12].pose;
            const double ax = a.posX - cx, ay = a.posY - cy, az = a.posZ - cz;
            const double bx = b.posX - cx, by = b.posY - cy, bz = b.posZ - cz;
            const double cosv = (ax * bx + ay * by + az * bz) /
                                (std::sqrt(ax * ax + ay * ay + az * az) * std::sqrt(bx * bx + by * by + bz * bz));
            const double step = std::acos(std::max(-1.0, std::min(1.0, cosv))) * 180.0 / 3.14159265358979323846;
            minStep = std::min(minStep, step);
            maxStep = std::max(maxStep, step);
        }
        CHECK(std::fabs(minStep - 30.0) < 1e-3 && std::fabs(maxStep - 30.0) < 1e-3);
    }
    DatasetProvenance prov;
    CHECK(nosp::spatial::ReadProvenance(nosp::spatial::ProvenancePathFor(p), prov, nullptr));
    CHECK(prov.orbitPathKind == "great_circle");
    CHECK(prov.orbitPathParams == "inclination_deg=30;phase_deg=0");
    CHECK(prov.poseQuatConvention == "direction_yaw_pitch");
    CHECK(prov.orbitMinNnDegRaw == 0.0f && prov.orbitMinNnDegRelaxed == 0.0f); // n/a for a path
    RemoveQuiet(p);

    // A scatter run records its measured spacing telemetry (relaxed >= raw > 0).
    DatasetGenConfig sc = MakeConfig(p, 64);
    CHECK(BatchDataCollector::Collect(sc, scene).ok);
    DatasetProvenance sprov;
    CHECK(nosp::spatial::ReadProvenance(nosp::spatial::ProvenancePathFor(p), sprov, nullptr));
    CHECK(sprov.orbitPathKind == "scatter");
    CHECK(sprov.orbitMinNnDegRaw > 0.0f);
    CHECK(sprov.orbitMinNnDegRelaxed >= sprov.orbitMinNnDegRaw);
    RemoveQuiet(p);

    DatasetGenConfig bad = MakeConfig(p, 4);
    bad.orbitPath = "helix";
    bad.radiusMode = nosp::camera::RadiusMode::Shells;
    bad.radiusScales = { 1.0f, 2.0f };
    const CollectStats refused = BatchDataCollector::Collect(bad, scene);
    CHECK(!refused.ok);
    RemoveQuiet(p);
    std::printf("ordered path: 12 great-circle records in path order, consecutive step %.4f..%.4f deg "
                "(expect 30), provenance names the path; path + shells refused\n",
                minStep, maxStep);
}

// ---------------------------------------------------------------------------
// Extra split families -> PATH.nospfam (families-register-and-cli).
// ---------------------------------------------------------------------------
void TestExtraFamiliesSidecar() {
    const std::vector<Triangle> scene = MakeSyntheticScene(1337);
    const fs::path p = TempPath("nosp_bdc_fam.nospds");
    const fs::path fam = fs::path(p.string() + ".nospfam");
    RemoveQuiet(p);
    RemoveQuiet(fam);
    DatasetGenConfig cfg = MakeConfig(p, 8);
    cfg.extraFamilies = { "camera_frame", "free_oriented", "pca" };
    const CollectStats st = BatchDataCollector::Collect(cfg, scene);
    CHECK(st.ok);

    std::vector<nosp::spatial::FamilyDescriptorRecord> desc;
    std::vector<nosp::spatial::ViewFamilyRecord> views;
    std::string err;
    CHECK(nosp::spatial::FamilyDatasetFile::Read(fam, desc, views, err));
    if (!err.empty()) std::fprintf(stderr, "nospfam read: %s\n", err.c_str());
    CHECK(desc.size() == 3);
    if (desc.size() == 3) {
        CHECK(desc[0].familyId == 2 && desc[0].candidateCount == 75);
        CHECK(desc[1].familyId == 3 && desc[1].candidateCount == 525);
        CHECK(desc[2].familyId == 4 && desc[2].candidateCount == 75);
    }
    CHECK(views.size() == 8);
    int bestMismatch = 0;
    for (std::size_t v = 0; v < views.size(); ++v) {
        CHECK(views[v].viewId == v);
        CHECK(views[v].entries.size() == 3);
        for (std::size_t f = 0; f < views[v].entries.size() && f < desc.size(); ++f) {
            const auto& e = views[v].entries[f];
            CHECK(e.costs.size() == desc[f].candidateCount);
            float mn = std::numeric_limits<float>::infinity();
            for (const float c : e.costs) if (std::isfinite(c)) mn = std::min(mn, c);
            if (e.summary.valid && !(e.summary.bestCost == mn)) ++bestMismatch;
        }
    }
    CHECK(bestMismatch == 0);
    DatasetProvenance prov;
    CHECK(nosp::spatial::ReadProvenance(nosp::spatial::ProvenancePathFor(p), prov, nullptr));
    CHECK(prov.splitFamilies == "axis,view_depth,camera_frame,free_oriented,pca");
    RemoveQuiet(p);
    RemoveQuiet(fam);

    DatasetGenConfig unknown = MakeConfig(p, 4);
    unknown.extraFamilies = { "octree" };
    CHECK(!BatchDataCollector::Collect(unknown, scene).ok);
    DatasetGenConfig resume = MakeConfig(p, 4);
    resume.extraFamilies = { "pca" };
    resume.resume = true;
    CHECK(!BatchDataCollector::Collect(resume, scene).ok);
    RemoveQuiet(p);
    std::printf("extra families: 8 views x {camera_frame 75, free_oriented 525, pca 75} in .nospfam, "
                "view order kept, stored best == min finite cost (%d mismatches); unknown family "
                "and --resume refused\n", bestMismatch);
}

// ---------------------------------------------------------------------------
// hierarchical-collector-integration (--hier, in-process). An interruption is a
// progress callback that throws: the writer calls it after each flat record, so
// the throw leaves the on-disk state a crash would leave, past the last checkpoint.
// ---------------------------------------------------------------------------

namespace {

struct HierTestInterrupt {};
std::uint32_t g_hierInterruptAt = 0;

void InterruptAtProgress(std::uint32_t done, std::uint32_t) {
    if (done == g_hierInterruptAt) throw HierTestInterrupt{};
}

fs::path HierPathOf(const fs::path& p) { return fs::path(p.string() + ".hier"); }

void RemoveHier(const fs::path& p) {
    std::error_code ec;
    fs::remove(HierPathOf(p), ec);
    fs::remove(fs::path(p.string() + ".hier.ckpt"), ec);
    fs::remove(fs::path(p.string() + ".hier.journal"), ec);
}

void RemoveAllFor(const fs::path& p) {
    RemoveQuiet(p);
    RemoveHier(p);
}

/// Collect that is expected to be interrupted at view `at`; true when it was.
bool CollectInterrupted(const DatasetGenConfig& cfg, const std::vector<Triangle>& scene, std::uint32_t at) {
    g_hierInterruptAt = at;
    try {
        (void)BatchDataCollector::Collect(cfg, scene, &InterruptAtProgress);
    } catch (const HierTestInterrupt&) {
        return true;
    }
    return false;
}


// ---------------------------------------------------------------------------
// orbit-target-fov-roll-sweeps (plan_orbit_target_fov_roll_sweeps.md section 5).
// The known-answer rows run on the real bunny through the collector's own
// per-pose path (EvaluatePoseForDataset), so they gate the whole pipeline.
// ---------------------------------------------------------------------------

/// The collector's per-pose record for `pose` on the bunny (rayGrid^2 rays).
bool EvalBunnyPose(const std::vector<Triangle>& bunny, const BoundingBox& bounds,
                   const nosp::camera::OrbitPose& pose, std::uint32_t idx, std::uint32_t rayGrid,
                   float aspect, DatasetRecord& rec) {
    nosp::spatial::EvaluatorConfig ec{};
    ec.rayGridResolution = rayGrid;
    ec.aspectRatio = aspect;
    nosp::spatial::PoseEvalScratch scratch;
    std::string err;
    float sah = 0.0f;
    const bool ok = nosp::spatial::EvaluatePoseForDataset(bunny, pose, idx, bounds, rayGrid, aspect, ec,
                                                          scratch, rec, sah, err);
    if (!ok) std::fprintf(stderr, "EvaluatePoseForDataset failed: %s\n", err.c_str());
    return ok;
}

bool SameCosts(const DatasetRecord& a, const DatasetRecord& b) {
    return std::memcmp(a.costVector, b.costVector, sizeof(a.costVector)) == 0;
}

/// 8 unpanned, unrolled directions around the bunny at the 1x auto-fit radius.
std::vector<nosp::camera::OrbitPose> BunnySweepPoses(const BoundingBox& bounds, float rollDeg) {
    nosp::camera::OrbitParams p;
    p.count = 8;
    p.rollDeg = rollDeg;
    return nosp::camera::OrbitRig::Generate(bounds, p);
}

// HTP G: target = p + k (c - p) is the same forward axis, so labels must not move.
// Float arithmetic makes p + k (c - p) inexact in general (one rounding of the target flips a grazing
// ray: measured 22 / 24 identical, max relative cost difference 4.6e-5, with unquantised poses), so
// the camera is snapped to a 2^-20 grid first: then p, d = c - p and p + k d (k = 0.5, 1, 2, 4) are
// all exactly representable, t - p = k d exactly, and normalisation by a power of two is bit-exact.
void TestForwardTargetScalingIsNoop() {
    const std::vector<Triangle> bunny = LoadBunnyTriangles();
    CHECK(!bunny.empty());
    if (bunny.empty()) return;
    const BoundingBox bounds = nosp::spatial::OptimalSliceEvaluator::ComputeSceneBounds(bunny);
    const auto poses = BunnySweepPoses(bounds, 0.0f);
    CHECK(poses.size() == 8);
    const auto snap = [](float v) { return std::nearbyint(v * 1048576.0f) / 1048576.0f; };
    int identical = 0, total = 0;
    for (std::size_t i = 0; i < poses.size(); ++i) {
        const Vector3 p{ snap(poses[i].position.x), snap(poses[i].position.y), snap(poses[i].position.z) };
        const Vector3 c = poses[i].target;
        const Vector3 d{ snap(c.x - p.x), snap(c.y - p.y), snap(c.z - p.z) };
        DatasetRecord ref{};
        bool haveRef = false;
        for (float k : { 1.0f, 0.5f, 2.0f, 4.0f }) { // k = 1 is the reference
            nosp::camera::OrbitPose q = poses[i];
            q.position = p;
            q.camera.position = p;
            q.target = { p.x + k * d.x, p.y + k * d.y, p.z + k * d.z };
            q.camera.target = q.target;
            DatasetRecord rec{};
            if (!EvalBunnyPose(bunny, bounds, q, std::uint32_t(i), 64, 1.0f, rec)) { CHECK(false); continue; }
            if (!haveRef) { ref = rec; haveRef = true; continue; }
            ++total;
            const bool same = SameCosts(ref, rec);
            if (same) ++identical;
            else {
                double maxRel = 0.0;
                for (int ci = 0; ci < int(nosp::spatial::kCandidateCount); ++ci) {
                    const double a = ref.costVector[ci], b = rec.costVector[ci];
                    maxRel = std::max(maxRel, std::abs(a - b) / std::max(1e-30, std::abs(a)));
                }
                std::fprintf(stderr, "  view %zu k=%g: cost vectors differ, max relative difference %.3g\n", i,
                             double(k), maxRel);
            }
            CHECK(same);
        }
    }
    std::printf("forward_target_scaling_is_noop: %d / %d cost vectors byte-identical across k\n", identical, total);
}

// HTP G: at aspect 1.0 the pixel-centre grid is symmetric under 90 degree rotations, so the
// ray SET is unchanged and the integer-count cost vectors must be identical. At 16:9 it is not.
void TestRoll90PermutesSquareGrid() {
    const std::vector<Triangle> bunny = LoadBunnyTriangles();
    CHECK(!bunny.empty());
    if (bunny.empty()) return;
    const BoundingBox bounds = nosp::spatial::OptimalSliceEvaluator::ComputeSceneBounds(bunny);
    const auto base = BunnySweepPoses(bounds, 0.0f);
    const float rolls[] = { 90.0f, 180.0f, 270.0f };
    int identical = 0, total = 0;
    int wideDiffers = 0;
    for (const float rho : rolls) {
        const auto rolled = BunnySweepPoses(bounds, rho);
        CHECK(rolled.size() == base.size());
        for (std::size_t i = 0; i < base.size() && i < rolled.size(); ++i) {
            DatasetRecord r0{}, rr{};
            if (!EvalBunnyPose(bunny, bounds, base[i], std::uint32_t(i), 64, 1.0f, r0) ||
                !EvalBunnyPose(bunny, bounds, rolled[i], std::uint32_t(i), 64, 1.0f, rr)) { CHECK(false); continue; }
            ++total;
            const bool same = SameCosts(r0, rr);
            if (same) ++identical;
            CHECK(same);
            if (rho == 90.0f) {
                DatasetRecord w0{}, wr{};
                const float wide = 16.0f / 9.0f;
                if (!EvalBunnyPose(bunny, bounds, base[i], std::uint32_t(i), 64, wide, w0) ||
                    !EvalBunnyPose(bunny, bounds, rolled[i], std::uint32_t(i), 64, wide, wr)) { CHECK(false); continue; }
                if (!SameCosts(w0, wr)) ++wideDiffers;
            }
        }
    }
    CHECK(wideDiffers >= 1); // otherwise the aspect ratio does not reach the ray grid
    std::printf("roll_90_permutes_square_grid: %d / %d identical at aspect 1.0; %d / %zu views differ at 16:9 (rho=90)\n",
                identical, total, wideDiffers, base.size());
}

// HTP G (the aliasing detector): rho = 45 must change the record's quaternion and NOT its
// position. With the direction yaw/pitch quaternion every roll aliases onto one 7D feature;
// the collector writes the basis quaternion for rolled poses (provenance pose_quat_convention
// "basis"), which is what makes this pass. If the basis wiring is removed this test FAILS by design.
void TestRollChangesQuaternionNotPosition() {
    const std::vector<Triangle> bunny = LoadBunnyTriangles();
    CHECK(!bunny.empty());
    if (bunny.empty()) return;
    const BoundingBox bounds = nosp::spatial::OptimalSliceEvaluator::ComputeSceneBounds(bunny);
    const auto base = BunnySweepPoses(bounds, 0.0f);
    const auto rolled = BunnySweepPoses(bounds, 45.0f);
    int quatDiffers = 0;
    for (std::size_t i = 0; i < base.size() && i < rolled.size(); ++i) {
        DatasetRecord r0{}, rr{};
        if (!EvalBunnyPose(bunny, bounds, base[i], std::uint32_t(i), 16, 1.0f, r0) ||
            !EvalBunnyPose(bunny, bounds, rolled[i], std::uint32_t(i), 16, 1.0f, rr)) { CHECK(false); continue; }
        CHECK(r0.pose.posX == rr.pose.posX && r0.pose.posY == rr.pose.posY && r0.pose.posZ == rr.pose.posZ);
        const bool qSame = r0.pose.rotW == rr.pose.rotW && r0.pose.rotX == rr.pose.rotX &&
                           r0.pose.rotY == rr.pose.rotY && r0.pose.rotZ == rr.pose.rotZ;
        if (!qSame) ++quatDiffers;
    }
    CHECK(quatDiffers == int(base.size()));
    std::printf("roll_changes_quaternion_not_position: %d / %zu quaternions differ, positions identical\n",
                quatDiffers, base.size());
}

} // namespace

void TestHierSidecar() {
    const std::vector<Triangle> scene = MakeSyntheticScene(1337);
    const std::uint32_t kViews = 24;

    auto hierConfig = [&](const fs::path& p, std::uint32_t threads) {
        DatasetGenConfig c = MakeConfig(p, kViews);
        c.rayGrid = 16;
        c.checkpointEvery = 8;
        c.hierarchical = true;
        c.threadCount = threads;
        return c;
    };

    const fs::path flat = TempPath("nosp_bdc_hier_flat.nospds");
    const fs::path t1 = TempPath("nosp_bdc_hier_t1.nospds");
    const fs::path t4 = TempPath("nosp_bdc_hier_t4.nospds");
    RemoveAllFor(flat);
    RemoveAllFor(t1);
    RemoveAllFor(t4);

    // 1. Opt-in isolation and the determinism contract (threads 1 vs 4).
    DatasetGenConfig flatCfg = hierConfig(flat, 1);
    flatCfg.hierarchical = false;
    const CollectStats sFlat = BatchDataCollector::Collect(flatCfg, scene);
    CHECK(sFlat.ok);
    CHECK(!fs::exists(HierPathOf(flat)));

    const CollectStats s1 = BatchDataCollector::Collect(hierConfig(t1, 1), scene);
    CHECK(s1.ok);
    CHECK(FilesIdentical(flat, t1));                 // .nospds bytes unchanged by --hier
    CHECK(s1.hierNodesWritten >= kViews);
    CHECK(!fs::exists(fs::path(t1.string() + ".hier.journal"))); // journal dropped at finalize

    const CollectStats s4 = BatchDataCollector::Collect(hierConfig(t4, 4), scene);
    CHECK(s4.ok);
    CHECK(FilesIdentical(t1, t4));
    CHECK(FilesIdentical(HierPathOf(t1), HierPathOf(t4)));
    CHECK(s4.hierCrc32 == s1.hierCrc32);

    // The sidecar reads back through the exporter's own strict reader.
    {
        nosp::spatial::HierarchicalDatasetHeader hdr{};
        std::vector<nosp::spatial::HierarchicalExportView> views;
        std::string err;
        CHECK(nosp::spatial::HierarchicalDatasetFile::Read(HierPathOf(t1), hdr, views, &err));
        CHECK(hdr.viewCount == kViews);
        CHECK(views.size() == kViews);
        CHECK(hdr.nodeCount == s1.hierNodesWritten);
    }

    // 2. Interrupt after view 12 (checkpoint at 8), then resume to completion.
    const fs::path r = TempPath("nosp_bdc_hier_resume.nospds");
    RemoveAllFor(r);
    CHECK(CollectInterrupted(hierConfig(r, 2), scene, 13));
    CHECK(fs::exists(fs::path(r.string() + ".hier.ckpt")));
    DatasetGenConfig resumeCfg = hierConfig(r, 2);
    resumeCfg.resume = true;
    const CollectStats sr = BatchDataCollector::Collect(resumeCfg, scene);
    CHECK(sr.ok);
    CHECK(sr.viewsSkipped == 8);                     // flat checkpoint at 8 views
    CHECK(FilesIdentical(flat, r));
    CHECK(FilesIdentical(HierPathOf(t1), HierPathOf(r)));
    CHECK(sr.hierCrc32 == s1.hierCrc32);

    // 3. Crash between the sidecars: flat checkpoint at 16, hier checkpoint at 8.
    //    Resume must re-label views 8..15 hier-only and still match byte for byte.
    const fs::path x = TempPath("nosp_bdc_hier_x.nospds");
    const fs::path y = TempPath("nosp_bdc_hier_y.nospds");
    RemoveAllFor(x);
    RemoveAllFor(y);
    CHECK(CollectInterrupted(hierConfig(x, 2), scene, 9));       // hier checkpoint 8
    const fs::path staleHierCkpt = TempPath("nosp_bdc_hier_stale.ckpt");
    std::error_code copyEc;
    // remove() first: MinGW libstdc++ copy_file(overwrite_existing) fails when the target exists.
    fs::remove(staleHierCkpt, copyEc);
    fs::copy_file(fs::path(x.string() + ".hier.ckpt"), staleHierCkpt, fs::copy_options::overwrite_existing, copyEc);
    CHECK(!copyEc);
    CHECK(CollectInterrupted(hierConfig(y, 3), scene, 17));      // flat and hier at 16
    fs::remove(fs::path(y.string() + ".hier.ckpt"), copyEc);
    fs::copy_file(staleHierCkpt, fs::path(y.string() + ".hier.ckpt"), fs::copy_options::overwrite_existing, copyEc);
    CHECK(!copyEc);
    DatasetGenConfig crashCfg = hierConfig(y, 2);
    crashCfg.resume = true;
    const CollectStats sy = BatchDataCollector::Collect(crashCfg, scene);
    CHECK(sy.ok);
    CHECK(sy.viewsSkipped == 16);
    CHECK(FilesIdentical(flat, y));
    CHECK(FilesIdentical(HierPathOf(t1), HierPathOf(y)));

    // 4. Refusals: a different depth, and a non-hier resume over PATH.hier.ckpt.
    DatasetGenConfig badDepth = hierConfig(y, 2);
    badDepth.hierMaxDepth = 2;
    badDepth.resume = true;
    CHECK(!BatchDataCollector::Collect(badDepth, scene).ok);
    DatasetGenConfig plainResume = hierConfig(y, 2);
    plainResume.hierarchical = false;
    plainResume.resume = true;
    CHECK(!BatchDataCollector::Collect(plainResume, scene).ok);
    CHECK(FilesIdentical(HierPathOf(t1), HierPathOf(y)));

    // 5. A flipped byte inside the checkpointed journal prefix is refused by CRC.
    const fs::path z = TempPath("nosp_bdc_hier_z.nospds");
    RemoveAllFor(z);
    CHECK(CollectInterrupted(hierConfig(z, 2), scene, 13));
    {
        const fs::path journal(z.string() + ".hier.journal");
        std::fstream f(journal, std::ios::binary | std::ios::in | std::ios::out);
        char c = 0;
        f.seekg(40);
        f.read(&c, 1);
        c = static_cast<char>(c ^ 0xFF);
        f.seekp(40);
        f.write(&c, 1);
    }
    DatasetGenConfig zResume = hierConfig(z, 2);
    zResume.resume = true;
    CHECK(!BatchDataCollector::Collect(zResume, scene).ok);

    std::printf("hier-sidecar: opt-in bytes identical, threads 1/4 identical, interrupt+resume and "
                "crash-between-sidecars identical, refusals OK (PASS)\n");

    RemoveAllFor(flat);
    RemoveAllFor(t1);
    RemoveAllFor(t4);
    RemoveAllFor(r);
    RemoveAllFor(x);
    RemoveAllFor(y);
    RemoveAllFor(z);
    std::error_code ec;
    fs::remove(staleHierCkpt, ec);
}

// ---------------------------------------------------------------------------
// multidistance_bunny_collection (multi-distance-orbit-sampling §1.2, Shells mode
// on the bunny): 3 shells x 8 directions -> 24 records. Pose index (= viewpointId)
// is shell * N + direction; every shell replays the same direction set; each
// record sits on its shell's sphere (radius ratios follow the scales); provenance
// lists the shells; the file is byte-identical at 1 and 4 threads. Radii are
// measured about the scene-bounds midpoint, the centre OrbitRig uses.
// ---------------------------------------------------------------------------
double OffsetNorm(const double (&o)[3]) {
    return std::sqrt(o[0] * o[0] + o[1] * o[1] + o[2] * o[2]);
}

void TestMultiDistanceBunnyCollection() {
    const std::vector<Triangle> bunny = LoadBunnyTriangles();
    CHECK(!bunny.empty());
    if (bunny.empty()) return;

    constexpr std::uint32_t kDirs = 8;
    const std::vector<float> scales = { 1.0f, 1.5f, 2.0f };
    const std::size_t kShells = scales.size();
    const std::size_t kTotal = kShells * kDirs;

    const fs::path a = TempPath("nosp_bdc_multidist_t1.nospds");
    const fs::path b = TempPath("nosp_bdc_multidist_t4.nospds");
    RemoveQuiet(a);
    RemoveQuiet(b);

    DatasetGenConfig ca = MakeBunnyConfig(a, kDirs);
    ca.radiusMode = nosp::camera::RadiusMode::Shells;
    ca.radiusScales = scales;
    ca.threadCount = 1;
    DatasetGenConfig cb = MakeBunnyConfig(b, kDirs);
    cb.radiusMode = nosp::camera::RadiusMode::Shells;
    cb.radiusScales = scales;
    cb.threadCount = 4;

    const CollectStats sa = BatchDataCollector::Collect(ca, bunny);
    const CollectStats sb = BatchDataCollector::Collect(cb, bunny);
    if (!sa.ok) std::fprintf(stderr, "multidist collect (1 thread) failed: %s\n", sa.errorMessage.c_str());
    if (!sb.ok) std::fprintf(stderr, "multidist collect (4 threads) failed: %s\n", sb.errorMessage.c_str());
    CHECK(sa.ok && sb.ok);
    CHECK(sa.recordsWritten == kTotal);
    CHECK(sb.recordsWritten == kTotal);
    CHECK(FilesIdentical(a, b)); // bytes identical at 1 and 4 threads

    DatasetHeader hdr{};
    std::vector<DatasetRecord> recs;
    CHECK(DatasetFile::Read(a, hdr, recs, nullptr));
    CHECK(recs.size() == kTotal);
    if (recs.size() != kTotal) {
        Cleanup(a);
        Cleanup(b);
        return;
    }

    DatasetProvenance prov;
    std::string err;
    CHECK(nosp::spatial::ReadProvenance(nosp::spatial::ProvenancePathFor(a), prov, &err));
    CHECK(prov.complete);
    CHECK(prov.recordCount == kTotal);
    CHECK(prov.radiusMode == "shells");
    CHECK(prov.radiusScalesCsv == "1,1.5,2");
    CHECK(prov.orbitRadiusEffective == 0.0f); // no single radius in a multi-distance run

    // Shell-major layout: record i = shell * kDirs + direction.
    const double cx = 0.5 * (double(prov.sceneBounds.min.x) + double(prov.sceneBounds.max.x));
    const double cy = 0.5 * (double(prov.sceneBounds.min.y) + double(prov.sceneBounds.max.y));
    const double cz = 0.5 * (double(prov.sceneBounds.min.z) + double(prov.sceneBounds.max.z));
    auto offsetOf = [&](const DatasetRecord& r, double (&o)[3]) {
        o[0] = double(r.pose.posX) - cx;
        o[1] = double(r.pose.posY) - cy;
        o[2] = double(r.pose.posZ) - cz;
    };

    std::vector<double> shellRadius(kShells, 0.0);
    for (std::size_t s = 0; s < kShells; ++s) {
        double sum = 0.0;
        for (std::size_t d = 0; d < kDirs; ++d) {
            double o[3];
            offsetOf(recs[s * kDirs + d], o);
            sum += OffsetNorm(o);
        }
        shellRadius[s] = sum / double(kDirs);
    }

    int pidBad = 0, radiusBad = 0, scaleBad = 0, dirBad = 0;
    for (std::size_t s = 0; s < kShells; ++s) {
        // Shell radii are in the ratio of the scales (the auto-fit radius is the common factor).
        const double want = double(scales[s]) / double(scales[0]);
        const double got = shellRadius[s] / shellRadius[0];
        if (std::fabs(got - want) > 1e-5 * want) ++scaleBad;

        for (std::size_t d = 0; d < kDirs; ++d) {
            const std::size_t i = s * kDirs + d;
            if (recs[i].pose.viewpointId != i) ++pidBad;

            double o[3], o0[3];
            offsetOf(recs[i], o);
            offsetOf(recs[d], o0); // shell 0, same direction index
            const double r = OffsetNorm(o);
            const double r0 = OffsetNorm(o0);
            if (std::fabs(r - shellRadius[s]) > 1e-5 * shellRadius[s]) ++radiusBad;
            for (int k = 0; k < 3; ++k) {
                if (std::fabs(o[k] / r - o0[k] / r0) > 1e-5) {
                    ++dirBad;
                    break;
                }
            }
        }
    }
    CHECK(pidBad == 0);    // pose index = shell * N + direction
    CHECK(radiusBad == 0); // every record lies on its shell's sphere (1e-5 relative)
    CHECK(scaleBad == 0);  // shell radii follow the scale ratios (1e-5 relative)
    CHECK(dirBad == 0);    // every shell replays the same direction set
    std::printf("multidistance bunny: %zu shells x %u directions = %llu records; pose-index mismatches %d, "
                "radius outliers %d, scale-ratio outliers %d, direction mismatches %d; 1 vs 4 threads compared\n",
                kShells, kDirs, static_cast<unsigned long long>(sa.recordsWritten), pidBad, radiusBad,
                scaleBad, dirBad);

    Cleanup(a);
    Cleanup(b);
}

int main(int argc, char** argv) {
    g_selfPath = (argc > 0 && argv != nullptr && argv[0] != nullptr) ? std::string(argv[0]) : std::string();
    std::printf("Running batch-data-collector tests...\n");
    std::fflush(nullptr);

    TestThreadCountInvariance();
    TestRecordCountAndValidity();
    TestDeterminismAcrossRuns();
    TestCheckpointResume();
    TestCrcDetection();
    TestProgressCallback();
    TestViewDepthLabelPopulation();
    TestCliSmoke();
    TestBunnySmallCollection();
    TestBunnyThreadInvarianceAndRerun();
    TestResumeRefusesForeignRun();
    TestInMemorySceneIsMarked();
    TestOrderedPathCollection();
    TestExtraFamiliesSidecar();
    TestHierSidecar();
    TestMultiDistanceBunnyCollection();
    TestForwardTargetScalingIsNoop();
    TestRoll90PermutesSquareGrid();
    TestRollChangesQuaternionNotPosition();

    std::printf("Checks: %d, Failures: %d\n", g_checks, g_failures);
    return g_failures == 0 ? 0 : 1;
}
