#include "nosp/neural/SwapScheduler.hpp"

#include "nosp/neural/OnnxMetadata.hpp"
#if defined(NOSP_ENABLE_ONNXRUNTIME)
#include "nosp/neural/OnnxRuntimeBridge.hpp"
#endif
#include "nosp/spatial/SwapDataset.hpp"
#include "nosp/spatial/SwapProvenance.hpp"

#include <algorithm>
#include <array>
#include <atomic>
#include <chrono>
#include <cmath>
#include <condition_variable>
#include <cstddef>
#include <cstdint>
#include <exception>
#include <fstream>
#include <iterator>
#include <mutex>
#include <string>
#include <system_error>
#include <thread>
#include <utility>
#include <vector>
#if defined(NOSP_ENABLE_ONNXRUNTIME)
#include <charconv>
#endif

// Runtime swap scheduler (plan_path_segment_swap_scheduler.md Stage 1 Item 7,
// Stage 2 Item 7; golden rule 7 and 8). Implementation rules:
//
//  R1  Two FlatBVH slots, both reserved to the bucket's largest tree at Load.
//      `resident` names the slot the frame thread traverses; the staging slot
//      is always `resident ^ 1`. A swap flips `resident` (an index exchange, no
//      copy). Loads only ever write the staging slot, and only while the load
//      channel is free (no pending load and no unfinished worker load), so the
//      traversed slot is never written.
//  R2  Decisions happen only at SEGMENT boundaries (the first frame of a segment,
//      and frame 0). Per frame f with segment s = SegmentOfArc(arc01):
//        (0) a wrap (arc01 < previous arc01 - 0.5) cancels the pending load and
//            ignores an outstanding inference (R11);
//        (a) at a boundary: activate the pending load if it is ready and its
//            target segment <= s;
//        (b) Fixed: with the slot free, take the next event if its issueSegment
//            <= s (one event per boundary); issue it when from == active and
//            to != active (target = max(activateSegment, s)), otherwise drop it.
//            Network: a finished inference is applied (its decision is taken at
//            the segment it was computed for);
//        (c) Network: with the slot free and no inference in flight, encode and
//            infer (Simulated inline, Async posted);
//        (d) at the boundary again: activate a zero-latency load issued in (b) or
//            (c) at the same boundary (the oracle's "ready at s, activate at s");
//        (e) every frame: a frame with a pending load, s >= target and the load not
//            yet activated is one stall frame; the first such frame of a load also
//            counts one late load;
//        (f) frames++ and return the resident slot.
//  R3  Ready: Simulated when f >= readyFrame = issueFrame + LoadFrames(loadMs[to],
//      frameMs); Async when the worker has finished (loadState != pending).
//  R4  Activation sets active = pending tree, swaps++, segmentsSinceSwap = 0.
//  R5  Recorded events: issueSegment = the segment of the actual issue boundary;
//      activateSegment = the PLANNED target segment (max(planned, issue segment)).
//      Replaying these with spatial::RealizedCost reproduces the realized
//      activation boundary and the stall frames exactly.
//  R6  Late loads keep the old tree; the frames from the target to the activation
//      are stall frames on the old tree (never a zero-cost swap).
//  R7  Network decisions: delta = argmax delta_logits over H + 1 entries (ties keep
//      the lowest index), to = argmax target_logits over K. Issue only when
//      delta < H, to != active and to < K. The target segment is
//      max(issuedAtSeg + delta, s); a target >= N is never issued.
//  R8  Simulated timing runs inference inline on the frame thread (offline
//      replay only). Async timing runs inference and loads on the worker; the
//      frame thread never waits for it and only reads atomics.
//  R9  Mailbox: one inference slot and one load slot, each a single atomic
//      flag. The frame thread writes the request fields, then stores the flag
//      with release and calls notify_one (no mutex, no allocation). The worker
//      waits on a condition variable with a bounded 2 ms slice, so a lost
//      wakeup costs latency, never a hang. A load is never posted while an
//      inference is in flight, and vice versa.
//  R10 Events are recorded into a vector reserved at Load (capacity
//      max(N, fixed events)). Beyond that capacity, new events are still
//      scheduled but not recorded (no allocation on the frame thread).
//  R11 Path wrap: when arc01 drops by more than 0.5 (the path restarts), a pending
//      load is cancelled: it no longer activates, its recorded event is removed
//      from IssuedEvents(), and no stall is counted for it afterwards. An Async
//      worker load already running keeps the load channel busy until it finishes
//      (its staging slot is written only by the worker, never by the frame
//      thread), so a later load waits for it. An outstanding inference is
//      discarded when it finishes; the mailbox stays busy until then. Fixed
//      events already consumed are not replayed on the next lap.
//  R12 Telemetry counters and the two 1024-sample rings are atomics; Telemetry()
//      copies and sorts them (not a frame-path call). The rings are written by
//      one thread per timing mode. StallFrames() and DroppedEvents() are plain
//      atomic reads.
//  R13 Load refuses (returns null with err): a bucket that does not open or
//      does not match `expected`, a segmentation whose fingerprint or count
//      differs from the bucket, an initialTree >= K, a fixed schedule that is
//      out of range or overlaps (issue before the previous activation), and
//      for Network: no ONNX Runtime build, an unreadable or unstamped ONNX file,
//      any stamp that differs from the bucket or config (k, horizon, feature
//      layout, mesh and pose sha256, segments, grid, alpha, segmentation
//      fingerprint, lambda), or a session whose signature is not the Model 5 one.
//  R14 Destructor (via Impl) stops the worker and joins it; the bucket file,
//      the ONNX session and the scratch buffer are RAII members.
//  R15 Network features use the boundary frame's own arc01 argument (the value
//      the training rows were encoded with), not the nominal segment's arcStart.

namespace nosp::neural {
namespace {

using Clock = std::chrono::steady_clock;

/// Telemetry ring length: inference and load samples; p99 over the last 1024.
constexpr std::size_t kTelemetryRing = 1024;

/// Worker wait slice (see R9).
constexpr std::chrono::milliseconds kWorkerWaitSlice{2};

/// An arc01 drop larger than this is a path wrap (R11).
constexpr float kWrapDrop = 0.5f;

/// Load channel states (loadState).
constexpr std::uint32_t kLoadPending = 0;
constexpr std::uint32_t kLoadReady = 1;
constexpr std::uint32_t kLoadFailed = 2;

/// Records one sample. Single writer per ring; relaxed atomics are enough.
void RecordSample(std::array<std::atomic<float>, kTelemetryRing>& ring, std::atomic<std::uint32_t>& count,
                  float value) noexcept {
    const std::uint32_t index = count.fetch_add(1, std::memory_order_relaxed);
    ring[static_cast<std::size_t>(index) % kTelemetryRing].store(value, std::memory_order_relaxed);
}

/// p99 by the nearest-rank rule over the valid samples (0 when empty).
double P99OfRing(const std::array<std::atomic<float>, kTelemetryRing>& ring, std::uint32_t count) {
    const std::size_t n = std::min<std::size_t>(static_cast<std::size_t>(count), kTelemetryRing);
    if (n == 0) return 0.0;
    std::vector<float> samples(n);
    for (std::size_t i = 0; i < n; ++i) samples[i] = ring[i].load(std::memory_order_relaxed);
    std::sort(samples.begin(), samples.end());
    const std::size_t rank = (n * 99 + 99) / 100;  // ceil(0.99 n), 1-based
    return static_cast<double>(samples[std::min(rank, n) - 1]);
}

#if defined(NOSP_ENABLE_ONNXRUNTIME)
/// Model 5 ONNX contract (SwapScheduler.hpp) and the metadata keys.
constexpr const char* kInputName = "swap_features";
constexpr const char* kDeltaOutput = "delta_logits";
constexpr const char* kTargetOutput = "target_logits";
constexpr const char* kKeyK = "nosp.swap.k";
constexpr const char* kKeyHorizon = "nosp.swap.horizon";
constexpr const char* kKeyLayout = "nosp.swap.feature_layout";
constexpr const char* kKeyMesh = "nosp.swap.mesh_sha256";
constexpr const char* kKeyPose = "nosp.swap.pose_sha256";
constexpr const char* kKeySegments = "nosp.swap.segments";
constexpr const char* kKeyGrid = "nosp.swap.grid";
constexpr const char* kKeyAlpha = "nosp.swap.alpha";
constexpr const char* kKeySegmentationFp = "nosp.swap.segmentation_fp";
constexpr const char* kKeyLambda = "nosp.swap.lambda";

/// Strict decimal u32 parse; false on empty, junk or overflow.
bool ParseU32(const std::string& text, std::uint32_t& value) noexcept {
    if (text.empty()) return false;
    std::uint32_t parsed = 0;
    const char* last = text.data() + text.size();
    const auto result = std::from_chars(text.data(), last, parsed);
    if (result.ec != std::errc() || result.ptr != last) return false;
    value = parsed;
    return true;
}

/// Strict float parse; false on empty or junk.
bool ParseFloat(const std::string& text, float& value) noexcept {
    if (text.empty()) return false;
    float parsed = 0.0f;
    const char* last = text.data() + text.size();
    const auto result = std::from_chars(text.data(), last, parsed);
    if (result.ec != std::errc() || result.ptr != last) return false;
    value = parsed;
    return true;
}

/// Strict double parse; false on empty or junk.
bool ParseDouble(const std::string& text, double& value) noexcept {
    if (text.empty()) return false;
    double parsed = 0.0;
    const char* last = text.data() + text.size();
    const auto result = std::from_chars(text.data(), last, parsed);
    if (result.ec != std::errc() || result.ptr != last) return false;
    value = parsed;
    return true;
}

/// |got - want| <= rel * |want| (exact equality is required when want == 0).
bool RelativeClose(double got, double want, double rel) noexcept {
    return std::fabs(got - want) <= rel * std::fabs(want);
}

/// Index of the largest entry; ties keep the lowest index (R7).
std::uint32_t ArgMax(const std::vector<float>& values) noexcept {
    std::uint32_t best = 0;
    for (std::uint32_t i = 1; i < values.size(); ++i) {
        if (values[i] > values[best]) best = i;
    }
    return best;
}
#endif

} // namespace

struct SwapScheduler::Impl {
    /// A load issued and not yet activated (or cancelled).
    struct Pending {
        bool active = false;
        bool late = false;      ///< A stall frame was already counted for this load
        bool recorded = false;  ///< An event entry was pushed for this load
        std::uint32_t tree = 0;
        std::uint32_t targetSegment = 0;
        std::uint32_t readyFrame = 0;  ///< Simulated timing only
    };

    ~Impl() { StopWorker(); }

    // ---- Frame-thread state (written by Load and Update only) ----
    SwapSchedulerConfig cfg;
    spatial::PathSegmentation seg;
    spatial::SwapBucketFile bucket;
    std::vector<std::byte> scratch;  ///< MaxTreeBytes(); the LoadTree decode buffer
    std::array<spatial::FlatBVH, 2> slots{};
    std::uint8_t resident = 0;       ///< Slot index of the traversed tree
    std::uint32_t k = 0;             ///< Schedulable trees
    std::uint32_t n = 0;             ///< Segments
    std::uint32_t horizon = 8;       ///< H
    std::uint32_t featureCount = 0;  ///< F_in
    bool first = true;
    float prevArc = 0.0f;            ///< arc01 of the previous frame (wrap detection, R11)
    std::uint32_t prevSeg = 0;
    std::uint32_t segmentsSinceSwap = 0;
    bool haveSegStart = false;
    Vector3 segStart{};              ///< Camera position at the previous boundary
    std::size_t nextFixed = 0;
    Pending pending{};
    bool loadBusy = false;           ///< Async: a posted load not yet seen finished (R1, R11)
    std::vector<spatial::SwapEvent> events;  ///< Reserved at Load (R10)
    bool inferInFlight = false;
    bool inferCancelled = false;     ///< The in-flight inference is discarded when it finishes (R11)
    std::uint32_t inferSeg = 0;      ///< Segment the in-flight inference was taken at

    // ---- Network buffers (preallocated at Load) ----
    std::string inputName{"swap_features"};
    std::vector<float> features;     ///< F_in
    std::vector<float> deltaOut;     ///< H + 1
    std::vector<float> targetOut;    ///< K
    std::vector<float*> outPtrs;
    std::vector<std::size_t> outSizes;
    std::vector<std::int64_t> inShape;
#if defined(NOSP_ENABLE_ONNXRUNTIME)
    std::unique_ptr<OnnxRuntimeBridge> bridge;
#endif

    // ---- Shared with the worker and with Telemetry() (atomics) ----
    std::atomic<std::uint32_t> activeTree{ 0 };
    std::atomic<std::uint32_t> frames{ 0 };
    std::atomic<std::uint32_t> swaps{ 0 };
    std::atomic<std::uint32_t> lateLoads{ 0 };
    std::atomic<std::uint32_t> stallFrames{ 0 };
    std::atomic<std::uint32_t> droppedEvents{ 0 };
    std::array<std::atomic<float>, kTelemetryRing> inferUsRing{};
    std::array<std::atomic<float>, kTelemetryRing> loadMsRing{};
    std::atomic<std::uint32_t> inferCount{ 0 };
    std::atomic<std::uint32_t> loadCount{ 0 };

    // ---- Async mailbox (R9) ----
    std::thread worker;
    std::mutex workerMutex;
    std::condition_variable workerCv;
    std::atomic<bool> stop{ false };
    std::atomic<bool> loadPosted{ false };
    std::atomic<std::uint32_t> loadState{ kLoadPending };
    std::uint32_t loadSlot = 0;      ///< Written by the frame thread before loadPosted
    std::uint32_t loadTreeId = 0;    ///< Written by the frame thread before loadPosted
    std::atomic<bool> inferPosted{ false };
    std::atomic<bool> inferDone{ false };
    std::atomic<std::uint32_t> inferDelta{ 0 };
    std::atomic<std::uint32_t> inferTo{ 0 };

    void StartWorker() { worker = std::thread(&Impl::WorkerLoop, this); }

    void StopWorker() noexcept {
        stop.store(true, std::memory_order_release);
        workerCv.notify_all();
        if (worker.joinable()) worker.join();
    }

    /// Worker thread body (R8, R9). Never touches the frame-thread state.
    void WorkerLoop() noexcept {
        for (;;) {
            {
                std::unique_lock<std::mutex> lock(workerMutex);
                workerCv.wait_for(lock, kWorkerWaitSlice, [this] {
                    return stop.load(std::memory_order_acquire) || loadPosted.load(std::memory_order_acquire) ||
                           inferPosted.load(std::memory_order_acquire);
                });
            }
            if (stop.load(std::memory_order_acquire)) return;
            if (inferPosted.exchange(false, std::memory_order_acq_rel)) DoInfer();
            if (loadPosted.exchange(false, std::memory_order_acq_rel)) DoLoad();
        }
    }

    void DoLoad() noexcept {
        const auto t0 = Clock::now();
        const bool ok = bucket.LoadTree(loadTreeId, scratch, slots[loadSlot]);
        RecordSample(loadMsRing, loadCount, std::chrono::duration<float, std::milli>(Clock::now() - t0).count());
        loadState.store(ok ? kLoadReady : kLoadFailed, std::memory_order_release);
    }

    void DoInfer() noexcept {
        std::uint32_t delta = 0;
        std::uint32_t to = 0;
        ComputeDecision(delta, to);
        inferDelta.store(delta, std::memory_order_relaxed);
        inferTo.store(to, std::memory_order_relaxed);
        inferDone.store(true, std::memory_order_release);
    }

    /// Inference + argmax. Failure or no ONNX build yields "no swap".
    void ComputeDecision(std::uint32_t& delta, std::uint32_t& to) noexcept {
        delta = horizon;
        to = activeTree.load(std::memory_order_relaxed);
#if defined(NOSP_ENABLE_ONNXRUNTIME)
        if (!bridge) return;
        const auto t0 = Clock::now();
        const bool ok = bridge->RunInferenceZeroAllocation(inputName, features.data(), inShape, outPtrs, outSizes);
        RecordSample(inferUsRing, inferCount, std::chrono::duration<float, std::micro>(Clock::now() - t0).count());
        if (!ok) return;
        delta = ArgMax(deltaOut);
        to = ArgMax(targetOut);
#endif
    }

    /// The whole frame step (R2). Frame thread only.
    const spatial::FlatBVH& Step(const Camera3D& camera, float arc01) noexcept {
        const std::uint32_t frame = frames.load(std::memory_order_relaxed);
        if (!first && arc01 < prevArc - kWrapDrop) OnWrap();        // (0)
        prevArc = arc01;
        const std::uint32_t segNow = seg.SegmentOfArc(arc01);
        if (first || segNow != prevSeg) OnBoundary(camera, arc01, frame, segNow);  // (a)-(d)
        CountStall(segNow);                                          // (e)
        frames.store(frame + 1, std::memory_order_relaxed);          // (f)
        return slots[resident];
    }

    /// R11: the path restarted. Cancel the pending load; discard an outstanding inference.
    void OnWrap() noexcept {
        if (pending.active) CancelPending();
        if (inferInFlight) inferCancelled = true;
    }

    /// Drops the pending load from the frame-thread view. Its recorded event (the
    /// last one pushed) is removed, because the load was never realized. The
    /// load channel stays busy until a running worker load has finished (R11).
    void CancelPending() noexcept {
        if (pending.recorded && !events.empty()) events.pop_back();
        pending = Pending{};
    }

    /// Async only: true when the worker is done with the last posted load (R1).
    bool LoadChannelFree() noexcept {
        if (!loadBusy) return true;
        if (loadState.load(std::memory_order_acquire) == kLoadPending) return false;
        loadBusy = false;
        return true;
    }

    /// True when a new load may be issued: no pending load and the channel is free.
    bool SlotFree() noexcept {
        if (pending.active) return false;
        return cfg.timing == SwapTiming::Simulated || LoadChannelFree();
    }

    /// R3, R4: activates the pending load once it is ready and its target is reached.
    /// Called at boundaries only (R2 (a), (d)).
    void TryActivate(std::uint32_t frame, std::uint32_t segNow) noexcept {
        if (!pending.active || segNow < pending.targetSegment) return;
        if (cfg.timing == SwapTiming::Simulated) {
            if (frame < pending.readyFrame) return;
        } else {
            const std::uint32_t state = loadState.load(std::memory_order_acquire);
            if (state == kLoadPending) return;
            if (state == kLoadFailed) {
                CancelPending();
                return;
            }
        }
        resident = static_cast<std::uint8_t>(resident ^ 1u);
        activeTree.store(pending.tree, std::memory_order_relaxed);
        pending.active = false;
        swaps.fetch_add(1, std::memory_order_relaxed);
        segmentsSinceSwap = 0;
    }

    /// R6, step (e): one stall frame per frame with the load late; one late load per load.
    void CountStall(std::uint32_t segNow) noexcept {
        if (!pending.active || segNow < pending.targetSegment) return;
        stallFrames.fetch_add(1, std::memory_order_relaxed);
        if (!pending.late) {
            pending.late = true;
            lateLoads.fetch_add(1, std::memory_order_relaxed);
        }
    }

    /// R2 (a)-(d): one segment boundary.
    void OnBoundary(const Camera3D& camera, float arc01, std::uint32_t frame, std::uint32_t segNow) noexcept {
        if (!first) ++segmentsSinceSwap;
        const bool hasPrevious = haveSegStart;
        const Vector3 previousStart = segStart;
        first = false;
        prevSeg = segNow;
        segStart = camera.position;
        haveSegStart = true;

        TryActivate(frame, segNow);                                  // (a)
        if (cfg.policy == SwapPolicy::Fixed) {
            if (SlotFree()) IssueFixed(frame, segNow);               // (b)
        } else {
            ConsumeInference(frame, segNow);                         // (b)
            if (SlotFree() && !inferInFlight) {                      // (c)
                EncodeFeatures(camera, arc01, previousStart, hasPrevious);
                if (cfg.timing == SwapTiming::Simulated) {
                    std::uint32_t delta = horizon;
                    std::uint32_t to = 0;
                    ComputeDecision(delta, to);
                    ApplyDecision(frame, segNow, segNow, delta, to);
                } else {
                    inferDone.store(false, std::memory_order_relaxed);
                    inferSeg = segNow;
                    inferInFlight = true;
                    inferPosted.store(true, std::memory_order_release);
                    workerCv.notify_one();
                }
            }
        }
        TryActivate(frame, segNow);                                  // (d)
    }

    /// Fixed policy (R2 (b)): takes the next event when its issueSegment <= this
    /// boundary. It is issued when its planned `from` is the active tree and it
    /// changes the tree; otherwise it is dropped (RealizedCost's drop rule).
    void IssueFixed(std::uint32_t frame, std::uint32_t segNow) noexcept {
        const auto& fixed = cfg.fixedEvents;
        if (nextFixed >= fixed.size()) return;
        const spatial::SwapEvent ev = fixed[nextFixed];
        if (ev.issueSegment > segNow) return;
        ++nextFixed;
        const std::uint32_t active = activeTree.load(std::memory_order_relaxed);
        const auto from = static_cast<std::uint32_t>(ev.from);
        const auto to = static_cast<std::uint32_t>(ev.to);
        if (from == active && to != active) {
            IssueLoad(frame, segNow, to, std::max(ev.activateSegment, segNow));
        } else {
            droppedEvents.fetch_add(1, std::memory_order_relaxed);
        }
    }

    /// R7: applies one decision taken at `issuedAtSeg`.
    void ApplyDecision(std::uint32_t frame, std::uint32_t segNow, std::uint32_t issuedAtSeg, std::uint32_t delta,
                       std::uint32_t to) noexcept {
        if (pending.active || delta >= horizon || to >= k || to == activeTree.load(std::memory_order_relaxed)) return;
        const std::uint32_t target = std::max(issuedAtSeg + delta, segNow);
        IssueLoad(frame, segNow, to, target);
    }

    /// Applies a finished Async inference (R2 (b)). Discarded when cancelled by a wrap (R11).
    void ConsumeInference(std::uint32_t frame, std::uint32_t segNow) noexcept {
        if (!inferInFlight || !inferDone.load(std::memory_order_acquire)) return;
        inferInFlight = false;
        if (inferCancelled) {
            inferCancelled = false;
            return;
        }
        const std::uint32_t delta = inferDelta.load(std::memory_order_relaxed);
        const std::uint32_t to = inferTo.load(std::memory_order_relaxed);
        ApplyDecision(frame, segNow, inferSeg, delta, to);
    }

    /// Issue (R1, R3, R5): Simulated loads now into the staging slot; Async posts to the worker.
    /// The caller checks SlotFree(); the planned `target` is recorded as activateSegment.
    void IssueLoad(std::uint32_t frame, std::uint32_t segNow, std::uint32_t to, std::uint32_t target) noexcept {
        if (!SlotFree() || to >= k || to == activeTree.load(std::memory_order_relaxed) || target >= n ||
            target < segNow) {
            return;
        }
        const auto staging = static_cast<std::uint8_t>(resident ^ 1u);
        const auto from = activeTree.load(std::memory_order_relaxed);
        Pending next;
        next.active = true;
        next.tree = to;
        next.targetSegment = target;
        if (cfg.timing == SwapTiming::Simulated) {
            const auto t0 = Clock::now();
            const bool ok = bucket.LoadTree(to, scratch, slots[staging]);
            RecordSample(loadMsRing, loadCount, std::chrono::duration<float, std::milli>(Clock::now() - t0).count());
            if (!ok) return;
            next.readyFrame = frame + spatial::LoadFrames(cfg.cost.loadMs[to], cfg.cost.frameMs);
        } else {
            loadState.store(kLoadPending, std::memory_order_relaxed);
            loadSlot = staging;
            loadTreeId = to;
            loadBusy = true;
            loadPosted.store(true, std::memory_order_release);
            workerCv.notify_one();
        }
        if (events.size() < events.capacity()) {
            events.push_back(spatial::SwapEvent{ segNow, target, static_cast<std::uint8_t>(from),
                                                 static_cast<std::uint8_t>(to) });
            next.recorded = true;
        }
        pending = next;
    }

    /// Model 5 features (SwapDataset.hpp, layout v1) into the preallocated buffer.
    /// The arc01 is the boundary frame's own value (R15).
    void EncodeFeatures(const Camera3D& camera, float arc01, const Vector3& previousStart, bool hasPrevious) noexcept {
        spatial::SwapFeatureInput input;
        input.position = camera.position;
        input.target = camera.target;
        input.previousSegmentPosition = previousStart;
        input.hasPrevious = hasPrevious;
        input.meshCenter = cfg.meshCenter;
        input.meshRadius = cfg.meshRadius;
        input.arc01 = arc01;
        input.activeTree = activeTree.load(std::memory_order_relaxed);
        input.k = k;
        input.segmentsSinceSwap = segmentsSinceSwap;
        input.horizon = horizon;
        input.inFlight = false;
        spatial::EncodeSwapFeaturesV1(input, features);
    }
};

SwapScheduler::SwapScheduler(std::unique_ptr<Impl> impl) noexcept : impl_(std::move(impl)) {}

SwapScheduler::~SwapScheduler() = default;

std::unique_ptr<SwapScheduler> SwapScheduler::Load(const std::filesystem::path& bucket,
                                                   const std::filesystem::path& onnx,
                                                   const spatial::PathSegmentation& segmentation,
                                                   const spatial::SwapProvenance* expected,
                                                   const SwapSchedulerConfig& cfg, std::string& err) {
    err.clear();
    auto fail = [&err](std::string message) -> std::unique_ptr<SwapScheduler> {
        err = std::move(message);
        return nullptr;
    };

    auto impl = std::make_unique<Impl>();
    impl->cfg = cfg;
    impl->seg = segmentation;
    if (!impl->bucket.Open(bucket, cfg.store, expected, err)) {
        return fail(err.empty() ? std::string("cannot open swap bucket") : err);
    }

    const spatial::SwapBucket& header = impl->bucket.Header();
    impl->k = header.k;
    impl->n = header.n;
    impl->horizon = cfg.horizon;
    impl->featureCount = spatial::SwapFeatureCount(header.k);
    const std::uint32_t kTrees = header.k;
    const std::uint32_t kSegs = header.n;

    if (kTrees < 1 || kTrees > spatial::kMaxSwapTrees) return fail("bucket K out of range");
    if (kSegs != impl->seg.SegmentCount() || header.prov.segments != kSegs) {
        return fail("bucket segment count differs from the segmentation");
    }
    if (header.prov.segmentationFp != impl->seg.Fingerprint()) {
        return fail("bucket segmentation fingerprint differs from the segmentation");
    }
    if (cfg.initialTree >= kTrees) return fail("initialTree >= K");
    if (cfg.horizon < 1) return fail("horizon must be >= 1");
    if (!(cfg.cost.frameMs > 0.0)) return fail("cost.frameMs must be > 0");

    if (cfg.policy == SwapPolicy::Fixed) {
        std::uint32_t prevIssue = 0;
        std::uint32_t prevActivate = 0;
        bool havePrev = false;
        for (const spatial::SwapEvent& ev : cfg.fixedEvents) {
            // from >= K or from == to are not infeasible: RealizedCost drops such
            // events (they never match the active tree). Only to >= K is refused.
            if (ev.to >= kTrees) return fail("fixed event to >= K");
            if (ev.issueSegment >= kSegs || ev.activateSegment < ev.issueSegment || ev.activateSegment >= kSegs) {
                return fail("fixed event segment out of range");
            }
            if (havePrev && (ev.issueSegment < prevIssue || ev.issueSegment < prevActivate)) {
                return fail("fixed events must be in issue order with no overlapping loads");
            }
            prevIssue = ev.issueSegment;
            prevActivate = ev.activateSegment;
            havePrev = true;
        }
    }

    if (cfg.policy == SwapPolicy::Network) {
#if defined(NOSP_ENABLE_ONNXRUNTIME)
        std::ifstream in(onnx, std::ios::binary);
        if (!in) return fail("cannot read ONNX file " + onnx.string());
        const std::string bytes((std::istreambuf_iterator<char>(in)), std::istreambuf_iterator<char>());
        const auto stampU32 = [&bytes](const char* key, std::uint32_t want) {
            std::uint32_t got = 0;
            return ParseU32(ReadOnnxMetadataStamp(bytes, key), got) && got == want;
        };
        const auto stampFloat = [&bytes](const char* key, float want) {
            float got = 0.0f;
            return ParseFloat(ReadOnnxMetadataStamp(bytes, key), got) &&
                   RelativeClose(static_cast<double>(got), static_cast<double>(want), 1e-6);
        };
        const auto stampDouble = [&bytes](const char* key, double want, double rel) {
            double got = 0.0;
            return ParseDouble(ReadOnnxMetadataStamp(bytes, key), got) && RelativeClose(got, want, rel);
        };
        const auto stampHex = [&bytes](const char* key, const std::array<std::uint8_t, 32>& digest) {
            return ReadOnnxMetadataStamp(bytes, key) == spatial::DigestToHex(digest);
        };
        if (!stampU32(kKeyK, kTrees)) return fail(std::string("ONNX stamp mismatch: ") + kKeyK);
        if (!stampU32(kKeyHorizon, cfg.horizon)) return fail(std::string("ONNX stamp mismatch: ") + kKeyHorizon);
        if (!stampU32(kKeyLayout, spatial::kSwapFeatureLayout)) {
            return fail(std::string("ONNX stamp mismatch: ") + kKeyLayout);
        }
        if (!stampHex(kKeyMesh, header.prov.meshSha256)) return fail(std::string("ONNX stamp mismatch: ") + kKeyMesh);
        if (!stampHex(kKeyPose, header.prov.poseSha256)) return fail(std::string("ONNX stamp mismatch: ") + kKeyPose);
        if (!stampU32(kKeySegments, kSegs)) return fail(std::string("ONNX stamp mismatch: ") + kKeySegments);
        if (!stampU32(kKeyGrid, header.prov.gridResolution)) return fail(std::string("ONNX stamp mismatch: ") + kKeyGrid);
        if (!stampFloat(kKeyAlpha, header.prov.alpha)) return fail(std::string("ONNX stamp mismatch: ") + kKeyAlpha);
        if (!stampHex(kKeySegmentationFp, header.prov.segmentationFp)) {
            return fail(std::string("ONNX stamp mismatch: ") + kKeySegmentationFp);
        }
        if (!stampDouble(kKeyLambda, cfg.cost.lambda, 1e-9)) {
            return fail(std::string("ONNX stamp mismatch: ") + kKeyLambda);
        }

        nosp::neural::OnnxSessionConfig onnxCfg;
        onnxCfg.modelPath = onnx.string();
        onnxCfg.loggingLevel = 2;  // warnings only
        try {
            impl->bridge = std::make_unique<OnnxRuntimeBridge>(onnxCfg);
        } catch (const std::exception& e) {
            return fail(std::string("cannot load ONNX model: ") + e.what());
        }
        if (!impl->bridge->ValidateModelSignature({ kInputName }, { kDeltaOutput, kTargetOutput })) {
            return fail("ONNX signature mismatch: expected input swap_features and outputs delta_logits, target_logits");
        }
        const auto inputShape = impl->bridge->GetInputShape(kInputName);
        if (inputShape.size() != 2 || inputShape[1] != static_cast<std::int64_t>(impl->featureCount)) {
            return fail("ONNX swap_features last dimension differs from F_in");
        }
        const auto deltaShape = impl->bridge->GetOutputShape(kDeltaOutput);
        if (deltaShape.size() != 2 || deltaShape[1] != static_cast<std::int64_t>(cfg.horizon) + 1) {
            return fail("ONNX delta_logits last dimension differs from H + 1");
        }
        const auto targetShape = impl->bridge->GetOutputShape(kTargetOutput);
        if (targetShape.size() != 2 || targetShape[1] != static_cast<std::int64_t>(kTrees)) {
            return fail("ONNX target_logits last dimension differs from K");
        }
#else
        (void)onnx;
        return fail("Network policy requires a build with NOSP_ENABLE_ONNXRUNTIME");
#endif
    }

    // Reserve both slots to the largest tree, and the scratch to match (R1).
    impl->scratch.resize(static_cast<std::size_t>(header.MaxTreeBytes()));
    impl->bucket.ReserveSlot(impl->slots[0]);
    impl->bucket.ReserveSlot(impl->slots[1]);
    if (!impl->bucket.LoadTree(cfg.initialTree, impl->scratch, impl->slots[0])) {
        return fail("cannot load initialTree from the bucket");
    }
    impl->resident = 0;
    impl->activeTree.store(cfg.initialTree, std::memory_order_relaxed);
    impl->events.reserve(std::max<std::size_t>(static_cast<std::size_t>(kSegs), cfg.fixedEvents.size()));

    impl->features.assign(impl->featureCount, 0.0f);
    impl->deltaOut.assign(static_cast<std::size_t>(cfg.horizon) + 1, 0.0f);
    impl->targetOut.assign(kTrees, 0.0f);
    impl->outPtrs = { impl->deltaOut.data(), impl->targetOut.data() };
    impl->outSizes = { impl->deltaOut.size(), impl->targetOut.size() };
    impl->inShape = { 1, static_cast<std::int64_t>(impl->featureCount) };

    if (cfg.timing == SwapTiming::Async) {
        try {
            impl->StartWorker();
        } catch (const std::system_error& e) {
            return fail(std::string("cannot start the swap worker: ") + e.what());
        }
    }
    return std::unique_ptr<SwapScheduler>(new SwapScheduler(std::move(impl)));
}

const spatial::FlatBVH& SwapScheduler::Update(const Camera3D& camera, float arc01) noexcept {
    return impl_->Step(camera, arc01);
}

std::uint8_t SwapScheduler::ActiveTree() const noexcept {
    return static_cast<std::uint8_t>(impl_->activeTree.load(std::memory_order_relaxed));
}

std::uint32_t SwapScheduler::StallFrames() const noexcept {
    return impl_->stallFrames.load(std::memory_order_relaxed);
}

std::uint32_t SwapScheduler::DroppedEvents() const noexcept {
    return impl_->droppedEvents.load(std::memory_order_relaxed);
}

SwapTelemetry SwapScheduler::Telemetry() const noexcept {
    const Impl& m = *impl_;
    SwapTelemetry t;
    t.swaps = m.swaps.load(std::memory_order_relaxed);
    t.lateLoads = m.lateLoads.load(std::memory_order_relaxed);
    t.stallFrames = m.stallFrames.load(std::memory_order_relaxed);
    t.inferences = m.inferCount.load(std::memory_order_relaxed);
    t.frames = m.frames.load(std::memory_order_relaxed);
    t.inferP99Us = P99OfRing(m.inferUsRing, m.inferCount.load(std::memory_order_relaxed));
    t.loadP99Ms = P99OfRing(m.loadMsRing, m.loadCount.load(std::memory_order_relaxed));
    return t;
}

std::size_t SwapScheduler::ResidentBytes() const noexcept {
    const spatial::FlatBVH& slot = impl_->slots[0];
    return 2 * (slot.nodes.capacity() * sizeof(spatial::BvhNode) +
                slot.primIndices.capacity() * sizeof(std::uint32_t));
}

std::span<const spatial::SwapEvent> SwapScheduler::IssuedEvents() const noexcept {
    return impl_->events;
}

} // namespace nosp::neural
