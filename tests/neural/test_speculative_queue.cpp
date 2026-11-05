// Tests for SpeculativeInferenceQueue (onion-operational-inference-layer).
#include "nosp/neural/SpeculativeInferenceQueue.hpp"

#include "../NoAllocTestHarness.hpp"

#include <atomic>
#include <chrono>
#include <cstdio>
#include <thread>

using namespace nosp::neural;

namespace {
int g_failures = 0, g_checks = 0;
#define CHECK(cond)                                                                                    \
    do {                                                                                               \
        ++g_checks;                                                                                    \
        if (!(cond)) {                                                                                 \
            ++g_failures;                                                                              \
            std::fprintf(stderr, "FAIL %s:%d: %s\n", __FILE__, __LINE__, #cond);                       \
        }                                                                                              \
    } while (0)

// out[0] = in[0]*2 ; out[1] = in[1]
struct Doubler : IInferencePredictor {
    std::size_t Predict(const float* in, std::size_t n, float* out) noexcept override {
        out[0] = n > 0 ? in[0] * 2.0f : 0.0f;
        out[1] = n > 1 ? in[1] : 0.0f;
        return 2;
    }
};
// Blocks until released, so requests pile up behind it.
struct Gated : IInferencePredictor {
    std::atomic<bool> release{false};
    std::atomic<bool> entered{false};
    std::size_t Predict(const float* in, std::size_t, float* out) noexcept override {
        entered.store(true);
        while (!release.load()) std::this_thread::yield();
        out[0] = in[0];
        return 1;
    }
};

const SpecResult* WaitPoll(SpeculativeInferenceQueue& q, int ms = 5000) {
    const auto t0 = std::chrono::steady_clock::now();
    while (std::chrono::steady_clock::now() - t0 < std::chrono::milliseconds(ms)) {
        if (const SpecResult* r = q.Poll()) return r;
        std::this_thread::yield();
    }
    return nullptr;
}

void TestBasic() {
    Doubler d;
    SpeculativeInferenceQueue q(&d);
    CHECK(q.Poll() == nullptr);
    const float in[2] = {3.0f, 7.0f};
    const std::uint64_t g = q.Submit(in, 2);
    CHECK(g == 1);
    const SpecResult* r = WaitPoll(q);
    CHECK(r != nullptr);
    if (r) {
        CHECK(r->generation == 1);
        CHECK(r->out[0] == 6.0f && r->out[1] == 7.0f);
    }
    CHECK(q.Poll() == nullptr); // consumed
}

void TestStale() {
    Gated g;
    SpeculativeInferenceQueue q(&g);
    float a = 1.0f, b = 2.0f, c = 3.0f;
    q.Submit(&a, 1);
    while (!g.entered.load()) std::this_thread::yield(); // worker holds gen 1
    q.Submit(&b, 1);                                      // gen 2 overtaken by gen 3
    q.Submit(&c, 1);
    g.release.store(true);
    // The gen 1 result is stale (latest is 3) and must never be returned.
    const SpecResult* r = nullptr;
    const auto t0 = std::chrono::steady_clock::now();
    while (std::chrono::steady_clock::now() - t0 < std::chrono::seconds(5)) {
        r = q.Poll();
        if (r) break;
        std::this_thread::yield();
    }
    CHECK(r != nullptr);
    if (r) {
        CHECK(r->generation == 3);
        CHECK(r->out[0] == 3.0f);
    }
    // Deterministic stale drop: result of gen 3 is ready, then a newer request overtakes it.
    float d4 = 4.0f;
    q.Submit(&d4, 1); // gen 4
    const auto t1 = std::chrono::steady_clock::now();
    while (q.jobsRun() < 3 && std::chrono::steady_clock::now() - t1 < std::chrono::seconds(5)) std::this_thread::yield();
    const std::uint64_t before = q.staleDropped();
    q.Submit(&d4, 1); // gen 5 submitted before gen 4's result is polled
    const SpecResult* st = q.Poll();
    CHECK(st == nullptr || st->generation == 5);
    CHECK(st != nullptr || q.staleDropped() == before + 1);
    // The worker may already have published gen 5 before that Poll: then `st` IS
    // the answer and a second wait would time out on a correct queue.
    r = st != nullptr ? st : WaitPoll(q);
    CHECK(r != nullptr && r->generation == 5);
}

void TestNoAlloc() {
    Doubler d;
    SpeculativeInferenceQueue q(&d);
    const float in[2] = {1.0f, 2.0f};
    nosp::test::WarmUpAllocator();
    // The counter is process-wide, so the worker thread is covered too.
    NOSP_EXPECT_NO_ALLOC({
        for (int i = 0; i < 1000; ++i) {
            q.Submit(in, 2);
            (void)q.Poll();
        }
    });
    const auto t0 = std::chrono::steady_clock::now();
    for (int i = 0; i < 100000; ++i) {
        q.Submit(in, 2);
        (void)q.Poll();
    }
    const double us =
        std::chrono::duration<double, std::micro>(std::chrono::steady_clock::now() - t0).count() / 100000.0;
    // Reported, not asserted: wall-clock budgets belong to --perf runs only
    // (no_wallclock_budget_lint).
    std::printf("  submit+poll: %.3f us per call pair\n", us);
    ++g_checks;
    if (nosp::test::GetFailureCount() > 0) ++g_failures;
}

void TestShutdownPending() {
    Gated g;
    SpeculativeInferenceQueue q(&g);
    float a = 1.0f;
    q.Submit(&a, 1);
    while (!g.entered.load()) std::this_thread::yield();
    q.Submit(&a, 1); // pending, never run
    std::thread rel([&] {
        // Long enough for Shutdown to set its stop flag first, even on a saturated machine:
        // released earlier, the worker would run the pending job.
        std::this_thread::sleep_for(std::chrono::milliseconds(500));
        g.release.store(true);
    });
    q.Shutdown(); // joins after the running job finishes
    rel.join();
    q.Shutdown(); // idempotent
    CHECK(q.jobsRun() == 1);
}

void TestStress() {
    Doubler d;
    SpeculativeInferenceQueue q(&d);
    std::uint64_t applied = 0, lastGen = 0;
    bool ok = true;
    for (int i = 1; i <= 10000; ++i) {
        const float in[2] = {static_cast<float>(i), static_cast<float>(i + 1)};
        q.Submit(in, 2);
        if ((i & 15) == 0) std::this_thread::yield();
        if (const SpecResult* r = q.Poll()) {
            ++applied;
            if (r->generation < lastGen) ok = false;
            lastGen = r->generation;
            if (r->out[0] != static_cast<float>(r->generation) * 2.0f) ok = false; // matches own request
        }
    }
    CHECK(q.latestGeneration() == 10000);
    if (lastGen != 10000) {
        const SpecResult* r = WaitPoll(q);
        CHECK(r != nullptr);
        if (r) {
            CHECK(r->generation == 10000);
            CHECK(r->out[0] == 20000.0f && r->out[1] == 10001.0f);
            lastGen = r->generation;
        }
    }
    CHECK(lastGen == 10000);
    CHECK(ok);
    CHECK(applied <= 10000);
    std::printf("  stress: applied=%llu stale=%llu jobs=%llu\n", static_cast<unsigned long long>(applied),
                static_cast<unsigned long long>(q.staleDropped()), static_cast<unsigned long long>(q.jobsRun()));
}
} // namespace

int main() {
    TestBasic();
    TestStale();
    TestNoAlloc();
    TestShutdownPending();
    TestStress();
    std::printf("test_speculative_queue: %d checks, %d failures\n", g_checks, g_failures);
    return g_failures == 0 ? 0 : 1;
}
