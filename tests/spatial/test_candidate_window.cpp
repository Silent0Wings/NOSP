// Tests for nosp::spatial candidate windows, stride baseline, global-top
// ranking and argmin (plan plan_knn_warm_start_split_search.md, sections 4.3
// and 4.4). Self-contained harness.

#include "nosp/spatial/CandidateWindow.hpp"

#include "../NoAllocTestHarness.hpp"

#include <array>
#include <cstdint>
#include <cstdio>
#include <limits>
#include <span>
#include <vector>

using namespace nosp;
using namespace nosp::spatial;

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

using Mask = std::array<std::uint8_t, kWindowCandidateCount>;

std::uint32_t CountSet(const Mask& mask) {
    std::uint32_t n = 0;
    for (const std::uint8_t v : mask) {
        n += (v != 0) ? 1u : 0u;
    }
    return n;
}

/// True when exactly the indices in `expected` are set (and nothing else).
bool SetExactly(const Mask& mask, const std::vector<std::uint32_t>& expected) {
    std::vector<std::uint8_t> want(kWindowCandidateCount, 0);
    for (const std::uint32_t c : expected) {
        want[c] = 1;
    }
    for (std::uint32_t c = 0; c < kWindowCandidateCount; ++c) {
        if ((mask[c] != 0) != (want[c] != 0)) {
            return false;
        }
    }
    return true;
}

std::vector<std::uint32_t> Range(std::uint32_t lo, std::uint32_t hi) {
    std::vector<std::uint32_t> out;
    for (std::uint32_t c = lo; c <= hi; ++c) {
        out.push_back(c);
    }
    return out;
}

// -----------------------------------------------------------------------------
// Window clipping at offsets 0 and 50.
// -----------------------------------------------------------------------------
void TestWindowClipping() {
    Mask mask{};
    const std::array<std::uint16_t, 1> w0{ 0 };
    const WindowConfig cfg0{ .k = 1, .halfWidth = 5 };
    const std::uint32_t n0 = BuildCandidateWindow(w0, cfg0, mask);
    CHECK(n0 == 6);
    CHECK(SetExactly(mask, Range(0, 5)));

    const std::array<std::uint16_t, 1> w50{ 50 };
    const std::uint32_t n50 = BuildCandidateWindow(w50, cfg0, mask);
    CHECK(n50 == 6);
    CHECK(SetExactly(mask, Range(45, 50)));

    // Clipping on the high side of the last axis: winner 152 = axis 2, offset 50.
    const std::array<std::uint16_t, 1> w152{ 152 };
    const std::uint32_t n152 = BuildCandidateWindow(w152, cfg0, mask);
    CHECK(n152 == 6);
    CHECK(SetExactly(mask, Range(147, 152)));
}

// -----------------------------------------------------------------------------
// Same-axis only: a window never crosses into a neighbouring axis.
// -----------------------------------------------------------------------------
void TestSameAxisOnly() {
    Mask mask{};
    const std::array<std::uint16_t, 1> w51{ 51 };  // axis 1, offset 0
    const WindowConfig cfg{ .k = 1, .halfWidth = 5 };
    const std::uint32_t n = BuildCandidateWindow(w51, cfg, mask);
    CHECK(n == 6);
    CHECK(SetExactly(mask, Range(51, 56)));
    for (std::uint32_t c = 0; c < 51; ++c) {
        CHECK(mask[c] == 0);
    }

    // Winner 101 = axis 1, offset 50: must not spill into axis 2 (index 102+).
    const std::array<std::uint16_t, 1> w101{ 101 };
    const std::uint32_t n2 = BuildCandidateWindow(w101, cfg, mask);
    CHECK(n2 == 6);
    CHECK(SetExactly(mask, Range(96, 101)));
}

// -----------------------------------------------------------------------------
// Overlapping windows: the union counts each entry once.
// -----------------------------------------------------------------------------
void TestUnionCountsOnce() {
    Mask mask{};
    const std::array<std::uint16_t, 2> winners{ 10, 12 };  // windows 8..12 and 10..14
    const WindowConfig cfg{ .k = 2, .halfWidth = 2 };
    const std::uint32_t n = BuildCandidateWindow(winners, cfg, mask);
    CHECK(n == 7);
    CHECK(n == CountSet(mask));
    CHECK(SetExactly(mask, Range(8, 14)));

    // Duplicate winners do not inflate the count.
    const std::array<std::uint16_t, 3> dup{ 20, 20, 20 };
    const WindowConfig cfg0{ .k = 3, .halfWidth = 0 };
    const std::uint32_t nd = BuildCandidateWindow(dup, cfg0, mask);
    CHECK(nd == 1);
    CHECK(nd == CountSet(mask));
}

// -----------------------------------------------------------------------------
// k limits the number of neighbour winners used.
// -----------------------------------------------------------------------------
void TestKLimitsWinners() {
    Mask mask{};
    const std::array<std::uint16_t, 3> winners{ 0, 100, 40 };
    const WindowConfig cfg1{ .k = 1, .halfWidth = 0 };
    CHECK(BuildCandidateWindow(winners, cfg1, mask) == 1);
    CHECK(SetExactly(mask, { 0 }));

    const WindowConfig cfg2{ .k = 2, .halfWidth = 0 };
    CHECK(BuildCandidateWindow(winners, cfg2, mask) == 2);
    CHECK(SetExactly(mask, { 0, 100 }));

    // k larger than the list is clamped to its size.
    const WindowConfig cfg9{ .k = 9, .halfWidth = 0 };
    CHECK(BuildCandidateWindow(winners, cfg9, mask) == 3);
    CHECK(SetExactly(mask, { 0, 40, 100 }));
}

// -----------------------------------------------------------------------------
// kNoWinner and winners >= 153 are skipped.
// -----------------------------------------------------------------------------
void TestInvalidWinnersSkipped() {
    Mask mask{};
    const std::array<std::uint16_t, 4> winners{ kNoWinner, 153, 200, 5 };
    const WindowConfig cfg{ .k = 4, .halfWidth = 0 };
    CHECK(BuildCandidateWindow(winners, cfg, mask) == 1);
    CHECK(SetExactly(mask, { 5 }));

    // An all-invalid list sets nothing and clears any previous contents.
    const std::array<std::uint16_t, 2> none{ kNoWinner, 153 };
    CHECK(BuildCandidateWindow(none, cfg, mask) == 0);
    CHECK(CountSet(mask) == 0);

    // Empty neighbour list.
    const std::span<const std::uint16_t> empty{};
    CHECK(BuildCandidateWindow(empty, cfg, mask) == 0);
    CHECK(CountSet(mask) == 0);
}

// -----------------------------------------------------------------------------
// Global-top merge: only when includeGlobalTop, only the first globalTopCount.
// -----------------------------------------------------------------------------
void TestGlobalTopMerge() {
    Mask mask{};
    const std::array<std::uint16_t, 1> winners{ 0 };
    const std::array<std::uint16_t, 3> globalTop{ 40, 41, 42 };
    const WindowConfig off{ .k = 1, .halfWidth = 0, .includeGlobalTop = false,
                            .globalTopCount = 3 };
    CHECK(BuildCandidateWindow(winners, off, mask, globalTop) == 1);
    CHECK(SetExactly(mask, { 0 }));

    const WindowConfig on{ .k = 1, .halfWidth = 0, .includeGlobalTop = true,
                           .globalTopCount = 2 };
    CHECK(BuildCandidateWindow(winners, on, mask, globalTop) == 3);
    CHECK(SetExactly(mask, { 0, 40, 41 }));

    // globalTopCount larger than the list is clamped to its size.
    const WindowConfig big{ .k = 0, .halfWidth = 0, .includeGlobalTop = true,
                            .globalTopCount = 99 };
    CHECK(BuildCandidateWindow(winners, big, mask, globalTop) == 3);
    CHECK(SetExactly(mask, { 40, 41, 42 }));

    // Union: a global-top entry already set by a window is counted once.
    // Winner 41 (window of width 1) overlaps global-top {41, 42}: 2 entries.
    const std::array<std::uint16_t, 1> inWindow{ 41 };
    const std::array<std::uint16_t, 2> overlap{ 41, 42 };
    const WindowConfig uni{ .k = 1, .halfWidth = 0, .includeGlobalTop = true,
                            .globalTopCount = 2 };
    CHECK(BuildCandidateWindow(inWindow, uni, mask, overlap) == 2);
    CHECK(CountSet(mask) == 2);
    CHECK(SetExactly(mask, { 41, 42 }));
}

// -----------------------------------------------------------------------------
// halfWidth 50 on one winner covers the whole axis.
// -----------------------------------------------------------------------------
void TestFullAxisWindow() {
    Mask mask{};
    const std::array<std::uint16_t, 1> w{ 25 };  // axis 0, middle offset
    const WindowConfig cfg{ .k = 1, .halfWidth = 50 };
    const std::uint32_t n = BuildCandidateWindow(w, cfg, mask);
    CHECK(n == 51);
    CHECK(SetExactly(mask, Range(0, 50)));

    // A very large halfWidth must not overflow and still clips to the axis.
    const WindowConfig huge{ .k = 1, .halfWidth = 0xFFFFFFFFu };
    const std::array<std::uint16_t, 1> w2{ 60 };  // axis 1, offset 9
    CHECK(BuildCandidateWindow(w2, huge, mask) == 51);
    CHECK(SetExactly(mask, Range(51, 101)));
}

// -----------------------------------------------------------------------------
// Uniform-stride baseline counts.
// -----------------------------------------------------------------------------
void TestStrideMask() {
    Mask mask{};

    CHECK(BuildStrideMask(0, mask) == 0);
    CHECK(CountSet(mask) == 0);

    const std::uint32_t ms[] = { 1, 10, 17, 152, 153, 200 };
    for (const std::uint32_t m : ms) {
        const std::uint32_t n = BuildStrideMask(m, mask);
        CHECK(n == CountSet(mask));
        if (m > 0) {
            CHECK(mask[0] == 1);
        }
    }

    // m == 1: stride 153, only index 0.
    CHECK(BuildStrideMask(1, mask) == 1);
    CHECK(SetExactly(mask, { 0 }));

    // m == 17: stride 9, indices 0, 9, ..., 144 -> 17 entries.
    CHECK(BuildStrideMask(17, mask) == 17);
    CHECK(mask[9] == 1 && mask[8] == 0 && mask[144] == 1);

    // m == 10: stride 16, indices 0, 16, ..., 144 -> 10 entries.
    CHECK(BuildStrideMask(10, mask) == 10);
    CHECK(mask[16] == 1 && mask[15] == 0);

    // m >= 153 sets everything.
    CHECK(BuildStrideMask(153, mask) == kWindowCandidateCount);
    CHECK(CountSet(mask) == kWindowCandidateCount);
    CHECK(BuildStrideMask(200, mask) == kWindowCandidateCount);
    CHECK(CountSet(mask) == kWindowCandidateCount);
}

// -----------------------------------------------------------------------------
// Global-top ranking: count descending, ties by lower index.
// -----------------------------------------------------------------------------
void TestRankGlobalTop() {
    const std::vector<std::uint16_t> empty = RankGlobalTopWinners({});
    CHECK(empty.empty());

    // Counts: 3 -> 3, 5 -> 2, 7 -> 1; kNoWinner, 200, 153 ignored.
    const std::array<std::uint16_t, 9> a{ 5, 3, 3, 7, 5, 3, kNoWinner, 200, 153 };
    const std::vector<std::uint16_t> ra = RankGlobalTopWinners(a);
    CHECK((ra == std::vector<std::uint16_t>{ 3, 5, 7 }));

    // Tie on count (2 each for 9 and 2): lower index first.
    const std::array<std::uint16_t, 5> b{ 9, 2, 9, 2, 4 };
    const std::vector<std::uint16_t> rb = RankGlobalTopWinners(b);
    CHECK((rb == std::vector<std::uint16_t>{ 2, 9, 4 }));

    // Only invalid entries -> empty result.
    const std::array<std::uint16_t, 2> bad{ kNoWinner, 153 };
    CHECK(RankGlobalTopWinners(bad).empty());

    // Budget M above the distinct-winner count: the ranking is not padded with
    // never-winning candidates, so global-top-M evaluates only the 3 winners
    // (offline_window.py truncates its ranking the same way).
    Mask mask{};
    const WindowConfig wide{ .k = 0, .halfWidth = 0, .includeGlobalTop = true,
                             .globalTopCount = 60 };
    CHECK(BuildCandidateWindow({}, wide, mask, ra) == 3);
    CHECK(SetExactly(mask, { 3, 5, 7 }));
}

// -----------------------------------------------------------------------------
// ArgminCandidate: finite minimum, inf/NaN handling, lowest index on ties.
// -----------------------------------------------------------------------------
void TestArgmin() {
    const float inf = std::numeric_limits<float>::infinity();
    const float nan = std::numeric_limits<float>::quiet_NaN();

    const std::array<float, 5> a{ inf, 3.0f, inf, 2.0f, 2.5f };
    CHECK(ArgminCandidate(a) == 3);

    const std::array<float, 3> allInf{ inf, inf, inf };
    CHECK(ArgminCandidate(allInf) == kNoWinner);

    const std::array<float, 4> ties{ 5.0f, 1.0f, 1.0f, 2.0f };
    CHECK(ArgminCandidate(ties) == 1);

    const std::array<float, 4> withNan{ nan, 4.0f, nan, 7.0f };
    CHECK(ArgminCandidate(withNan) == 1);

    const std::array<float, 2> allNan{ nan, nan };
    CHECK(ArgminCandidate(allNan) == kNoWinner);

    // -inf is not finite and is never chosen.
    const std::array<float, 2> negInf{ -inf, 1.0f };
    CHECK(ArgminCandidate(negInf) == 1);

    const std::span<const float> empty{};
    CHECK(ArgminCandidate(empty) == kNoWinner);
}

// -----------------------------------------------------------------------------
// BuildCandidateWindow, BuildStrideMask and ArgminCandidate allocate nothing.
// -----------------------------------------------------------------------------
void TestNoAlloc() {
    Mask mask{};
    const std::array<std::uint16_t, 3> winners{ 10, 60, 120 };
    const std::array<std::uint16_t, 2> globalTop{ 30, 140 };
    const WindowConfig cfg{ .k = 3, .halfWidth = 5, .includeGlobalTop = true,
                            .globalTopCount = 2 };
    const std::array<float, 8> costs{ 4.0f, 3.0f, 9.0f, 1.0f, 1.0f, 2.0f, 8.0f, 7.0f };

    // Warm up once outside the gate.
    (void)BuildCandidateWindow(winners, cfg, mask, globalTop);
    (void)BuildStrideMask(10, mask);
    (void)ArgminCandidate(costs);

    NOSP_EXPECT_NO_ALLOC({
        for (int i = 0; i < 100; ++i) {
            (void)BuildCandidateWindow(winners, cfg, mask, globalTop);
            (void)BuildStrideMask(10, mask);
            (void)ArgminCandidate(costs);
        }
    });
}

} // namespace

int main() {
    nosp::test::WarmUpAllocator();
    nosp::test::ResetAllocCounters();

    TestWindowClipping();
    TestSameAxisOnly();
    TestUnionCountsOnce();
    TestKLimitsWinners();
    TestInvalidWinnersSkipped();
    TestGlobalTopMerge();
    TestFullAxisWindow();
    TestStrideMask();
    TestRankGlobalTop();
    TestArgmin();
    TestNoAlloc();

    std::printf("%d/%d checks passed\n", g_checks - g_failures, g_checks);
    const int allocFailures = nosp::test::GetFailureCount();
    return (g_failures == 0 && allocFailures == 0) ? 0 : 1;
}
