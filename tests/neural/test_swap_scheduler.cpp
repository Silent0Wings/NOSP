// Unit tests for nosp::neural::SwapScheduler (plan_path_segment_swap_scheduler.md
// Stage 3 rows for test_swap_scheduler.cpp). Fixed policy: no ONNX Runtime is needed.
//
//   update_no_alloc          NOSP_EXPECT_NO_ALLOC around 10k Update calls with >= 5 swaps
//   swap_at_frame_boundary   ActiveTree changes only with the returned slot address
//   replay_matches_offline   Simulated: realized cost, stall frames and dropped events
//                            == spatial::RealizedCost on the same candidate events
//                            (a late event; a stale `from` that is dropped)
//   async_fixed              Async: the worker loads; every event's `to` becomes active in
//                            order, swaps only at segment boundaries, no allocation in Update
//   arc_wrap_cancels_pending a path wrap cancels a load that never became ready
//   fingerprint_mismatch     a wrong expected provenance and a missing ONNX are refused

#include "../NoAllocTestHarness.hpp"
#include "../spatial/SvmSurfaceTestUtil.hpp"  // svmtest::Bunny (defines CHECK; replaced below)

#undef CHECK

#include "nosp/camera/OrbitTrajectory.hpp"
#include "nosp/neural/SwapScheduler.hpp"
#include "nosp/spatial/PathRaySet.hpp"
#include "nosp/spatial/PathSegmentation.hpp"
#include "nosp/spatial/SegmentCostMatrix.hpp"
#include "nosp/spatial/SwapBucket.hpp"
#include "nosp/spatial/SwapProvenance.hpp"
#include "nosp/spatial/SwapScheduleOracle.hpp"
#include "nosp/spatial/TraversalKernel.hpp"

#include <algorithm>
#include <array>
#include <cmath>
#include <cstdint>
#include <chrono>
#include <cstdio>
#include <thread>
#include <filesystem>
#include <memory>
#include <span>
#include <string>
#include <system_error>
#include <vector>

namespace {

int g_checks = 0;
int g_failures = 0;

#define CHECK(cond)                                                                  \
    do {                                                                             \
        ++g_checks;                                                                  \
        if (!(cond)) {                                                               \
            ++g_failures;                                                            \
            std::fprintf(stderr, "FAIL %s:%d: %s\n", __FILE__, __LINE__, #cond);     \
        }                                                                            \
    } while (0)

namespace fs = std::filesystem;
namespace neural = nosp::neural;
namespace spatial = nosp::spatial;

constexpr std::uint32_t kSegments = 10;
constexpr std::uint32_t kGridResolution = 16;
constexpr std::uint32_t kPoseCount = 40;
constexpr std::uint32_t kTrees = spatial::kSwapBucketK;
/// Wall-clock budget per stalled boundary before giving up. A deadline, not a loop
/// count: sleep_for(100 us) returns immediately under MinGW GCC (winpthreads rounds it
/// down to 0), so a count of re-crossings can burn out in milliseconds, before the
/// worker thread has even been scheduled.
constexpr std::chrono::seconds kAsyncMaxWait{ 5 };
constexpr std::chrono::microseconds kAsyncWait{ 100 };  ///< Pause between re-crossings (worker progress)

/// Everything the tests share: a bunny great-circle path, its segmentation,
/// the nominal Train rays, the K + 1 trees and the bucket file on disk.
struct Fixture {
    svmtest::Mesh mesh;
    std::vector<Camera3D> cams;
    std::vector<float> arcs;
    spatial::PathSegmentation seg;
    spatial::PathRaySet rays;
    spatial::SegmentCostConfig costCfg;
    spatial::SwapProvenance prov;
    std::vector<spatial::FlatBVH> trees;  ///< K + 1 (index K = whole path)
    fs::path bucketFile;
    spatial::SwapCostModel model;
};

/// Fixed schedule: four on-time swaps, then one late load (issued and targeted at
/// segment 8; 30 ms = 2 frames, so it is not ready at its target boundary's start).
std::vector<spatial::SwapEvent> FixedSchedule() {
    return {
        { 0, 1, 0, 1 },
        { 2, 3, 1, 2 },
        { 4, 5, 2, 3 },
        { 6, 7, 3, 0 },
        { 8, 8, 0, 4 },
    };
}

bool BuildFixture(Fixture& fx, const fs::path& dir, std::string& err) {
    fx.mesh = svmtest::Bunny();
    if (fx.mesh.tris.empty()) {
        err = "bunny mesh not found (run from the repository root)";
        return false;
    }
    nosp::camera::GreatCircleParams gp;
    gp.count = static_cast<int>(kPoseCount);
    const auto poses = nosp::camera::OrbitTrajectory::GreatCircle(fx.mesh.bounds, gp);

    spatial::SegmentationConfig segCfg;
    segCfg.segments = kSegments;
    if (!spatial::PathSegmentation::Build(poses, fx.mesh.radius, segCfg, fx.seg, err)) return false;

    spatial::PathRayConfig rayCfg;
    rayCfg.gridResolution = kGridResolution;
    rayCfg.mode = spatial::PathRayMode::Train;
    if (!spatial::PathRaySet::Build(poses, rayCfg, std::string(), fx.rays, err)) return false;

    fx.prov.segments = kSegments;
    fx.prov.gridResolution = kGridResolution;
    fx.prov.alpha = fx.costCfg.build.alpha;
    fx.prov.kMin = static_cast<std::uint16_t>(fx.costCfg.build.kMin);
    fx.prov.builderKind = 0;
    fx.prov.segmentationFp = fx.seg.Fingerprint();
    fx.prov.rayFp = fx.rays.Fingerprint();

    spatial::SegmentCostMatrix matrix;
    if (!spatial::SegmentCostMatrix::Compute(fx.mesh.tris, fx.rays, fx.seg, fx.costCfg, fx.prov, 1, matrix, err)) {
        return false;
    }
    spatial::SwapBucket bucket;
    if (!spatial::BuildSwapBucket(fx.mesh.tris, fx.rays, fx.seg, matrix, fx.costCfg, kTrees, bucket, fx.trees,
                                  err)) {
        return false;
    }
    bucket.prov = fx.prov;
    fx.bucketFile = dir / "bucket.nospswb";
    if (!spatial::SaveSwapBucket(fx.bucketFile, bucket, fx.trees, err)) return false;

    for (const auto& pose : poses) {
        Camera3D cam{};
        cam.position = pose.position;
        cam.target = pose.target;
        cam.up = pose.up;
        cam.fovy = 45.0f;
        cam.projection = CAMERA_PERSPECTIVE;
        fx.cams.push_back(cam);
    }
    const auto frameArc = fx.seg.FrameArc();
    fx.arcs.assign(frameArc.begin(), frameArc.end());

    fx.model.loadMs = { 8.0, 8.0, 8.0, 8.0, 30.0 };  // 1 frame for trees 0..3, 2 frames for tree 4
    fx.model.lambda = 0.5;
    return true;
}

neural::SwapSchedulerConfig MakeConfig(const Fixture& fx) {
    neural::SwapSchedulerConfig cfg;
    cfg.policy = neural::SwapPolicy::Fixed;
    cfg.timing = neural::SwapTiming::Simulated;
    cfg.store = spatial::BucketStore::Disk;
    cfg.fixedEvents = FixedSchedule();
    cfg.initialTree = 0;
    cfg.cost = fx.model;
    cfg.meshCenter = fx.mesh.center;
    cfg.meshRadius = fx.mesh.radius;
    return cfg;
}

std::unique_ptr<neural::SwapScheduler> LoadFixed(const Fixture& fx, const spatial::SwapProvenance* expected,
                                                 std::string& err) {
    return neural::SwapScheduler::Load(fx.bucketFile, {}, fx.seg, expected, MakeConfig(fx), err);
}

/// Runs `count` frames over the path, cycling it. Kept out of the macro
/// argument so the macro sees no top-level commas.
void RunFrames(neural::SwapScheduler& sched, const Fixture& fx, std::uint32_t count, std::size_t& sink) {
    const auto pathFrames = static_cast<std::uint32_t>(fx.cams.size());
    for (std::uint32_t i = 0; i < count; ++i) {
        const std::uint32_t f = i % pathFrames;
        const spatial::FlatBVH& tree = sched.Update(fx.cams[f], fx.arcs[f]);
        sink += tree.nodes.size();
    }
}

void TestUpdateNoAlloc(const Fixture& fx) {
    std::string err;
    auto sched = LoadFixed(fx, &fx.prov, err);
    CHECK(sched != nullptr);
    if (!sched) {
        std::fprintf(stderr, "load failed: %s\n", err.c_str());
        return;
    }
    std::size_t sink = 0;
    nosp::test::WarmUpAllocator();
    nosp::test::ResetAllocCounters();
    NOSP_EXPECT_NO_ALLOC(RunFrames(*sched, fx, 10000, sink));

    const neural::SwapTelemetry tel = sched->Telemetry();
    CHECK(tel.swaps >= 5);
    CHECK(tel.frames == 10000);
    CHECK(sink > 0);
}

void TestSwapAtFrameBoundary(const Fixture& fx) {
    std::string err;
    auto sched = LoadFixed(fx, &fx.prov, err);
    CHECK(sched != nullptr);
    if (!sched) return;

    const auto pathFrames = static_cast<std::uint32_t>(fx.cams.size());
    std::vector<const spatial::FlatBVH*> distinct;
    const spatial::FlatBVH* prevPtr = nullptr;
    std::uint8_t prevTree = sched->ActiveTree();
    std::uint32_t ptrChanges = 0;
    std::uint32_t treeChanges = 0;
    std::uint32_t mismatches = 0;
    for (std::uint32_t i = 0; i < 2 * pathFrames; ++i) {
        const std::uint32_t f = i % pathFrames;
        const spatial::FlatBVH* ptr = &sched->Update(fx.cams[f], fx.arcs[f]);
        const std::uint8_t tree = sched->ActiveTree();
        if (std::find(distinct.begin(), distinct.end(), ptr) == distinct.end()) distinct.push_back(ptr);
        if (prevPtr != nullptr) {
            const bool ptrChanged = ptr != prevPtr;
            const bool treeChanged = tree != prevTree;
            if (ptrChanged) ++ptrChanges;
            if (treeChanged) ++treeChanges;
            if (ptrChanged != treeChanged) ++mismatches;
        }
        prevPtr = ptr;
        prevTree = tree;
    }
    CHECK(distinct.size() <= 2);
    CHECK(mismatches == 0);
    CHECK(ptrChanges == treeChanges);
    CHECK(treeChanges == sched->Telemetry().swaps);
    CHECK(treeChanges >= 5);
}

/// Result of one replay comparison (offline values from RealizedCost).
struct ReplayResult {
    std::uint32_t stall = 0;
    std::uint32_t late = 0;
    std::uint32_t dropped = 0;
};

/// Per-frame cost table of the bucket trees: K x F row-major (offline reference).
std::vector<double> BuildCostTable(const Fixture& fx) {
    const auto pathFrames = static_cast<std::uint32_t>(fx.cams.size());
    const double ct = fx.costCfg.ct;
    const double ci = fx.costCfg.ci;
    std::vector<double> table(static_cast<std::size_t>(kTrees) * pathFrames, 0.0);
    std::vector<spatial::RayHit> hits(fx.rays.RaysPerFrame());
    for (std::uint32_t k = 0; k < kTrees; ++k) {
        spatial::PerFrameCost(fx.trees[k], fx.mesh.tris, fx.rays, ct, ci, hits,
                              std::span<double>(table.data() + static_cast<std::size_t>(k) * pathFrames,
                                                pathFrames));
    }
    return table;
}

/// Runs one lap online with `cfg` and checks it against spatial::RealizedCost on the
/// same candidate events (cfg.fixedEvents). Events never reached by the end of the
/// path are dropped in RealizedCost, so the expected dropped count is the number of
/// candidates that were not issued.
ReplayResult CheckReplay(const Fixture& fx, const std::vector<double>& table, const neural::SwapSchedulerConfig& cfg,
                         const char* label, std::uint32_t expectDropped) {
    ReplayResult result;
    const auto pathFrames = static_cast<std::uint32_t>(fx.cams.size());
    const double ct = fx.costCfg.ct;
    const double ci = fx.costCfg.ci;

    std::string err;
    auto sched = neural::SwapScheduler::Load(fx.bucketFile, {}, fx.seg, &fx.prov, cfg, err);
    CHECK(sched != nullptr);
    if (!sched) {
        std::fprintf(stderr, "%s: load failed: %s\n", label, err.c_str());
        return result;
    }

    // Online: the cost of the tree each frame actually traverses.
    double online = 0.0;
    std::vector<spatial::RayHit> frameHits(fx.rays.RaysPerFrame());
    for (std::uint32_t f = 0; f < pathFrames; ++f) {
        const spatial::FlatBVH& tree = sched->Update(fx.cams[f], fx.arcs[f]);
        const std::uint32_t id = sched->ActiveTree();
        const spatial::TraversalStats stats =
            spatial::TraceRaySet(tree, fx.mesh.tris, fx.rays.FrameRange(f, 1), frameHits);
        const double cost = spatial::CompositeTraversalCost(stats, ct, ci);
        CHECK(id < kTrees);
        if (id < kTrees) {
            CHECK(std::fabs(cost - table[static_cast<std::size_t>(id) * pathFrames + f]) <= 1e-9);
        }
        online += cost;
    }

    const auto issuedSpan = sched->IssuedEvents();
    const std::vector<spatial::SwapEvent> issued(issuedSpan.begin(), issuedSpan.end());
    double loadSum = 0.0;
    for (const spatial::SwapEvent& ev : issued) loadSum += cfg.cost.lambda * cfg.cost.loadMs[ev.to];

    std::uint32_t stallOffline = 0;
    std::uint32_t droppedOffline = 0;
    const double offline = spatial::RealizedCost(table, cfg.fixedEvents, fx.seg, cfg.cost, cfg.initialTree,
                                                 &stallOffline, &droppedOffline);
    CHECK(std::isfinite(offline));
    CHECK(std::fabs(online + loadSum - offline) <= 1e-9 * std::max(1.0, std::fabs(offline)));

    // Stall frames: the telemetry, the accessor and RealizedCost count the same frames.
    const neural::SwapTelemetry tel = sched->Telemetry();
    CHECK(sched->StallFrames() == stallOffline);
    CHECK(tel.stallFrames == stallOffline);

    // Dropped events: RealizedCost also drops the candidates never reached by the
    // end of the path (the runtime cannot know the path ended), so the offline count
    // is the runtime's drops plus the unprocessed candidates, i.e. every candidate
    // that was not issued.
    CHECK(droppedOffline == cfg.fixedEvents.size() - issued.size());
    CHECK(sched->DroppedEvents() <= droppedOffline);
    CHECK(droppedOffline == expectDropped);

    result.stall = stallOffline;
    result.late = tel.lateLoads;
    result.dropped = droppedOffline;
    return result;
}

void TestReplayMatchesOffline(const Fixture& fx) {
    const std::vector<double> table = BuildCostTable(fx);

    // (a) A late event: tree 4 needs 2 frames, so its activation is after its target
    // boundary (8). Every candidate is issued; the stalled frames must agree.
    const neural::SwapSchedulerConfig lateCfg = MakeConfig(fx);
    const ReplayResult late = CheckReplay(fx, table, lateCfg, "late_event", 0);
    CHECK(late.stall >= 1);
    CHECK(late.late >= 1);

    // (b) A stale `from`: event 0 (0 -> 1) is late (12 frames to ready), so it
    // activates at a boundary after frame 12. Event 1 was planned from tree 0 but the
    // active tree is then 1, so it is dropped at that boundary.
    neural::SwapSchedulerConfig staleCfg = MakeConfig(fx);
    staleCfg.fixedEvents = { { 0, 1, 0, 1 }, { 1, 3, 0, 2 } };
    staleCfg.cost.loadMs[1] = 200.0;  // 12 frames at 60 fps
    const ReplayResult stale = CheckReplay(fx, table, staleCfg, "stale_from", 1);
    CHECK(stale.stall >= 1);
}

void TestAsyncFixed(const Fixture& fx) {
    neural::SwapSchedulerConfig cfg = MakeConfig(fx);
    cfg.timing = neural::SwapTiming::Async;

    std::string err;
    auto sched = neural::SwapScheduler::Load(fx.bucketFile, {}, fx.seg, &fx.prov, cfg, err);
    CHECK(sched != nullptr);
    if (!sched) {
        std::fprintf(stderr, "async_fixed: load failed: %s\n", err.c_str());
        return;
    }

    // Async probe: fixed-size members only, so the driver allocates nothing.
    struct Probe {
        std::uint32_t prevTree = 0;
        std::uint32_t prevSeg = 0;
        bool havePrev = false;
        std::uint32_t offBoundarySwaps = 0;
        std::uint32_t enteredCount = 0;
        std::array<std::uint8_t, 16> entered{};  ///< Trees in the order ActiveTree() entered them
        std::size_t sink = 0;
    };
    Probe probe;

    const auto frameOf = [&fx](std::uint32_t f, Probe& p, neural::SwapScheduler& s) {
        const float arc = fx.arcs[f];
        const spatial::FlatBVH& tree = s.Update(fx.cams[f], arc);
        const std::uint32_t seg = fx.seg.SegmentOfArc(arc);
        const std::uint32_t tid = s.ActiveTree();
        p.sink += tree.nodes.size();
        if (p.havePrev && tid != p.prevTree) {
            if (seg == p.prevSeg) ++p.offBoundarySwaps;  // a swap must be at a boundary
            if (p.enteredCount < p.entered.size()) p.entered[p.enteredCount] = static_cast<std::uint8_t>(tid);
            ++p.enteredCount;
        }
        p.prevTree = tid;
        p.prevSeg = seg;
        p.havePrev = true;
    };

    // One forward pass, never wrapping (a wrap cancels a pending load by design).
    // The frame loop is far faster than the worker, so at a segment boundary that
    // stalls (a pending load whose target is reached but which is not ready yet)
    // the driver waits a little and re-crosses that boundary (previous frame, then
    // the boundary frame) until the boundary stops stalling. Only wall time is
    // added; the scheduler's rules are unchanged and still decide every swap.
    const auto driveAsync = [&fx, &frameOf](neural::SwapScheduler& s, Probe& p, std::uint32_t& gaveUp) {
        const auto pathFrames = static_cast<std::uint32_t>(fx.cams.size());
        for (std::uint32_t f = 0; f < pathFrames; ++f) {
            std::uint32_t before = s.StallFrames();
            frameOf(f, p, s);
            const bool boundary = f > 0 && fx.seg.SegmentOfFrame(f) != fx.seg.SegmentOfFrame(f - 1);
            if (!boundary) continue;
            const auto deadline = std::chrono::steady_clock::now() + kAsyncMaxWait;
            bool timedOut = false;
            while (s.StallFrames() > before && !timedOut) {
                std::this_thread::sleep_for(kAsyncWait);
                std::this_thread::yield();  // sleep_for may not yield on every toolchain
                frameOf(f - 1, p, s);
                before = s.StallFrames();
                frameOf(f, p, s);
                timedOut = std::chrono::steady_clock::now() >= deadline;
            }
            if (timedOut && s.StallFrames() > before) ++gaveUp;
        }
    };

    const auto wanted = static_cast<std::uint32_t>(cfg.fixedEvents.size());
    nosp::test::WarmUpAllocator();
    std::uint32_t gaveUp = 0;
    NOSP_EXPECT_NO_ALLOC(driveAsync(*sched, probe, gaveUp));
    CHECK(gaveUp == 0);

    CHECK(probe.enteredCount == wanted);
    const std::uint32_t checked = std::min<std::uint32_t>(probe.enteredCount, 16);
    for (std::uint32_t i = 0; i < checked && i < wanted; ++i) {
        CHECK(probe.entered[i] == cfg.fixedEvents[i].to);
    }
    CHECK(probe.offBoundarySwaps == 0);
    CHECK(sched->ActiveTree() == cfg.fixedEvents.back().to);
    CHECK(sched->Telemetry().swaps == wanted);
    CHECK(sched->IssuedEvents().size() == wanted);
    CHECK(sched->DroppedEvents() == 0);
    CHECK(probe.sink > 0);

    // The destructor stops and joins the worker; a hang here would stall the test.
    sched.reset();
}

void TestArcWrapCancelsPending(const Fixture& fx) {
    neural::SwapSchedulerConfig cfg = MakeConfig(fx);
    // Event 0 loads tree 1 in ~1e6 ms: never ready within one lap. Event 1 (issued at
    // segment 3, from tree 0 to tree 2) can only run after the wrap cancels event 0.
    cfg.fixedEvents = { { 0, 1, 0, 1 }, { 3, 4, 0, 2 } };
    cfg.cost.loadMs[1] = 1.0e6;

    std::string err;
    auto sched = neural::SwapScheduler::Load(fx.bucketFile, {}, fx.seg, &fx.prov, cfg, err);
    CHECK(sched != nullptr);
    if (!sched) {
        std::fprintf(stderr, "arc_wrap: load failed: %s\n", err.c_str());
        return;
    }

    const auto pathFrames = static_cast<std::uint32_t>(fx.cams.size());
    std::size_t sink = 0;
    RunFrames(*sched, fx, pathFrames, sink);  // lap 1: tree 1 is pending and never ready
    CHECK(sched->ActiveTree() == 0);
    CHECK(sched->StallFrames() > 0);
    CHECK(sched->IssuedEvents().size() == 1);
    CHECK(sched->DroppedEvents() == 0);

    RunFrames(*sched, fx, pathFrames, sink);  // lap 2: the wrap cancels the pending load
    const auto issued = sched->IssuedEvents();
    CHECK(sched->ActiveTree() == 2);
    CHECK(sched->Telemetry().swaps == 1);
    CHECK(sched->DroppedEvents() == 0);
    CHECK(issued.size() == 1);
    if (issued.size() == 1) {
        CHECK(issued[0].issueSegment == 3);
        CHECK(issued[0].activateSegment == 4);
        CHECK(issued[0].from == 0);
        CHECK(issued[0].to == 2);
    }
    CHECK(sink > 0);
}

void TestFingerprintMismatch(const Fixture& fx, const fs::path& dir) {
    std::string err;

    spatial::SwapProvenance wrong = fx.prov;
    wrong.segments = kSegments + 1;
    auto refused = LoadFixed(fx, &wrong, err);
    CHECK(refused == nullptr);
    CHECK(!err.empty());

    neural::SwapSchedulerConfig netCfg = MakeConfig(fx);
    netCfg.policy = neural::SwapPolicy::Network;
    std::string netErr;
    auto noOnnx = neural::SwapScheduler::Load(fx.bucketFile, dir / "missing_model5.onnx", fx.seg, &fx.prov, netCfg,
                                              netErr);
    CHECK(noOnnx == nullptr);
    CHECK(!netErr.empty());

    // Positive control: the same bucket with its own provenance loads.
    std::string okErr;
    auto ok = LoadFixed(fx, &fx.prov, okErr);
    CHECK(ok != nullptr);
}

} // namespace

int main() {
    nosp::test::WarmUpAllocator();
    const fs::path dir = fs::temp_directory_path() / "nosp_swap_scheduler_test";
    std::error_code ec;
    fs::remove_all(dir, ec);
    fs::create_directories(dir, ec);

    Fixture fx;
    std::string err;
    if (!BuildFixture(fx, dir, err)) {
        std::fprintf(stderr, "FAIL fixture: %s\n", err.c_str());
        fs::remove_all(dir, ec);
        return 1;
    }

    TestUpdateNoAlloc(fx);
    TestSwapAtFrameBoundary(fx);
    TestReplayMatchesOffline(fx);
    TestAsyncFixed(fx);
    TestArcWrapCancelsPending(fx);
    TestFingerprintMismatch(fx, dir);

    fs::remove_all(dir, ec);
    std::printf("test_swap_scheduler: %d checks, %d failures, %d allocation violations\n", g_checks, g_failures,
                nosp::test::GetFailureCount());
    return (g_failures == 0 && nosp::test::GetFailureCount() == 0) ? 0 : 1;
}
