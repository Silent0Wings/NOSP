#include "nosp/neural/SpeculativeInferenceQueue.hpp"

#include <chrono>

namespace nosp::neural {

SpeculativeInferenceQueue::SpeculativeInferenceQueue(IInferencePredictor* predictor) : predictor_(predictor) {
    worker_ = std::thread([this] { WorkerLoop(); });
}

SpeculativeInferenceQueue::~SpeculativeInferenceQueue() { Shutdown(); }

void SpeculativeInferenceQueue::Shutdown() noexcept {
    stop_.store(true, std::memory_order_release);
    if (worker_.joinable()) worker_.join();
}

std::uint64_t SpeculativeInferenceQueue::Submit(const float* in, std::size_t inCount) noexcept {
    Request& r = req_[reqBack_];
    if (inCount > kSpecMaxIn) inCount = kSpecMaxIn;
    r.generation = ++latest_;
    r.inCount = inCount;
    for (std::size_t i = 0; i < inCount; ++i) r.in[i] = in ? in[i] : 0.0f;
    const std::uint32_t prev = reqMail_.exchange(reqBack_ | kDirty, std::memory_order_acq_rel);
    reqBack_ = prev & 3u; // take over whatever buffer was in the mailbox
    return r.generation;
}

const SpecResult* SpeculativeInferenceQueue::Poll() noexcept {
    if (!(resMail_.load(std::memory_order_acquire) & kDirty)) return nullptr;
    const std::uint32_t prev = resMail_.exchange(resFront_, std::memory_order_acq_rel);
    resFront_ = prev & 3u;
    const SpecResult& r = res_[resFront_];
    if (r.generation != latest_) {
        ++staleDropped_;
        return nullptr;
    }
    return &r;
}

void SpeculativeInferenceQueue::WorkerLoop() noexcept {
    unsigned idle = 0;
    while (!stop_.load(std::memory_order_acquire)) {
        if (!(reqMail_.load(std::memory_order_acquire) & kDirty)) {
            if (++idle < 256) std::this_thread::yield();
            else std::this_thread::sleep_for(std::chrono::microseconds(100));
            continue;
        }
        idle = 0;
        const std::uint32_t prev = reqMail_.exchange(reqFront_, std::memory_order_acq_rel);
        reqFront_ = prev & 3u;
        const Request& rq = req_[reqFront_];
        SpecResult& out = res_[resBack_];
        out.generation = rq.generation;
        out.outCount = predictor_ ? predictor_->Predict(rq.in.data(), rq.inCount, out.out.data()) : 0;
        if (out.outCount > kSpecMaxOut) out.outCount = kSpecMaxOut;
        const std::uint32_t p = resMail_.exchange(resBack_ | kDirty, std::memory_order_acq_rel);
        resBack_ = p & 3u;
        jobsRun_.fetch_add(1, std::memory_order_release);
    }
}

} // namespace nosp::neural
