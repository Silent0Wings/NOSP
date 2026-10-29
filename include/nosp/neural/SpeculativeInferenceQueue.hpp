#pragma once

// Asynchronous speculative inference queue for the Onion operational layer (backlog
// onion-operational-inference-layer, sub-task speculative-inference-queue; plan 3.2).
//
// One worker thread, one producer (the main/render thread). Both directions use a
// lock-free TRIPLE-BUFFER mailbox (producer buffer / mailbox / consumer buffer, handed
// over with a single atomic exchange), so:
//   - Submit() and Poll() are O(1), wait-free, mutex-free and allocation free;
//   - a newer request silently supersedes an unread older one (latest-wins);
//   - the worker never reads a half-written request, the main thread never a
//     half-written result.
// Every request gets a monotonically increasing generation. Poll() only returns a
// result whose generation equals the LATEST submitted one, so a stale result (a
// request that was overtaken) is never applied; it is counted in staleDropped().
//
// The job is a fixed-size POD payload plus a virtual IPredictor* (no std::function).
// The predictor must be thread-safe w.r.t. the worker only (it is called from the
// worker thread exclusively) and must outlive the queue.
//
// The worker idles with a bounded spin followed by short sleeps (no condition
// variable, so the main-thread path never touches a mutex or a futex).
// Shutdown: the destructor / Shutdown() sets a stop flag and joins; a job already
// running finishes, an unread pending request is dropped.

#include <array>
#include <atomic>
#include <cstddef>
#include <cstdint>
#include <thread>

namespace nosp::neural {

inline constexpr std::size_t kSpecMaxIn = 16;
inline constexpr std::size_t kSpecMaxOut = 16;

class IInferencePredictor {
public:
    virtual ~IInferencePredictor() = default;
    /// Called on the worker thread. `inCount` valid floats in `in`; fill `out`
    /// (kSpecMaxOut floats) and return the number written. Must not throw.
    virtual std::size_t Predict(const float* in, std::size_t inCount, float* out) noexcept = 0;
};

struct SpecResult {
    std::uint64_t generation = 0;
    std::size_t outCount = 0;
    std::array<float, kSpecMaxOut> out{};
};

class SpeculativeInferenceQueue {
public:
    explicit SpeculativeInferenceQueue(IInferencePredictor* predictor);
    ~SpeculativeInferenceQueue();
    SpeculativeInferenceQueue(const SpeculativeInferenceQueue&) = delete;
    SpeculativeInferenceQueue& operator=(const SpeculativeInferenceQueue&) = delete;

    /// Main thread. Publishes a request (inCount clamped to kSpecMaxIn) and returns its
    /// generation (starts at 1). Supersedes any unread older request.
    std::uint64_t Submit(const float* in, std::size_t inCount) noexcept;

    /// Main thread. If a result for the latest generation is ready, returns a pointer
    /// to it (valid until the next Poll()); otherwise nullptr. Older results are dropped.
    [[nodiscard]] const SpecResult* Poll() noexcept;

    /// Idempotent. Stops and joins the worker.
    void Shutdown() noexcept;

    [[nodiscard]] std::uint64_t latestGeneration() const noexcept { return latest_; }
    [[nodiscard]] std::uint64_t staleDropped() const noexcept { return staleDropped_; }
    [[nodiscard]] std::uint64_t jobsRun() const noexcept { return jobsRun_.load(std::memory_order_acquire); }

private:
    struct Request {
        std::uint64_t generation = 0;
        std::size_t inCount = 0;
        std::array<float, kSpecMaxIn> in{};
    };
    static constexpr std::uint32_t kDirty = 4u; ///< Mailbox flag; low 2 bits = buffer index.

    void WorkerLoop() noexcept;

    IInferencePredictor* predictor_;

    // Request triple buffer: producer owns reqBack_, worker owns reqFront_.
    std::array<Request, 3> req_{};
    std::atomic<std::uint32_t> reqMail_{2};
    std::uint32_t reqBack_ = 0;  // main-thread only
    std::uint32_t reqFront_ = 1; // worker only

    // Result triple buffer: worker owns resBack_, main owns resFront_.
    std::array<SpecResult, 3> res_{};
    std::atomic<std::uint32_t> resMail_{2};
    std::uint32_t resBack_ = 0;  // worker only
    std::uint32_t resFront_ = 1; // main-thread only

    std::uint64_t latest_ = 0;       // main-thread only
    std::uint64_t staleDropped_ = 0; // main-thread only
    std::atomic<std::uint64_t> jobsRun_{0};
    std::atomic<bool> stop_{false};
    std::thread worker_;
};

} // namespace nosp::neural
