/**
 * @file test_noalloc_harness_multitu.cpp
 * @brief Two-TU regression test for the no-allocation harness (backlog entry
 *        `no-alloc-harness-odr-guard`).
 *
 * Why two TUs: this target is the build-enforced guard for the harness's
 * ownership contract. tests/NoAllocTestHarness.hpp must be safe to include
 * from multiple translation units of one executable; before the ODR guard the
 * replacement operators were defined in the header, so this exact program
 * would not even link (duplicate symbols). Both this TU (A) and
 * test_noalloc_harness_multitu_helper.cpp (TU B) include the header, and this
 * TU holds the only main().
 *
 * Exit convention: exit code = (checks_failed > 0) ? 1 : 0. This differs from
 * the usual `GetFailureCount() > 0` convention on purpose -- check (c)
 * DELIBERATELY trips NOSP_EXPECT_NO_ALLOC, so GetFailureCount() is expected to
 * be nonzero on a fully passing run.
 *
 * EXPECTED STDERR OUTPUT: check (c) makes the NOSP_EXPECT_NO_ALLOC macro print
 * one "ALLOCATION VIOLATION at ..." line to stderr. That line is EXPECTED and
 * must NOT be "fixed" or suppressed -- it is the proof that allocations made
 * in another TU are detected by the gate in this TU.
 */

#include "NoAllocTestHarness.hpp"

#include <cstddef>
#include <cstdio>

// Defined in test_noalloc_harness_multitu_helper.cpp (TU B).
void NospMultituAllocateOnce();
void NospMultituTouchNoMemory();

int main() {
    int checks_failed = 0;

    // (a) Counter sharing across TUs -- anti-"silent zero" sentinel.
    // The snapshot is taken and required to be exactly 1 BEFORE any stdio, so
    // nothing can perturb the count. If the counters ever become per-TU again,
    // this reads 0 here and fails.
    nosp::test::ResetAllocCounters();
    NospMultituAllocateOnce();
    {
        const std::size_t counted = nosp::test::CaptureAllocSnapshot();
        if (counted == 1) {
            std::printf("[PASS] (a) cross-TU counter sharing: exactly 1 allocation counted\n");
        } else {
            std::printf("[FAIL] (a) cross-TU counter sharing: expected 1, counted %zu\n",
                        counted);
            ++checks_failed;
        }
    }

    // (b) Positive gate: a heap-free statement in the other TU must pass.
    nosp::test::ResetAllocCounters();
    NOSP_EXPECT_NO_ALLOC(NospMultituTouchNoMemory());
    if (nosp::test::GetFailureCount() == 0) {
        std::printf("[PASS] (b) positive gate: heap-free TU-B call trips no violation\n");
    } else {
        std::printf("[FAIL] (b) positive gate: unexpected violation count %d\n",
                    nosp::test::GetFailureCount());
        ++checks_failed;
    }

    // (c) Cross-TU detection: an allocation made in TU B must trip the gate
    // run in this TU. The macro's "ALLOCATION VIOLATION at ..." stderr line is
    // EXPECTED here (see the file header comment) and wrapped in a banner.
    const int fb = nosp::test::GetFailureCount();
    std::fflush(stdout);
    std::fprintf(stderr, "=== EXPECTED ALLOCATION VIOLATION BEGIN (check c) ===\n");
    std::fflush(stderr);
    NOSP_EXPECT_NO_ALLOC(NospMultituAllocateOnce());
    std::fflush(stdout);
    std::fprintf(stderr, "=== EXPECTED ALLOCATION VIOLATION END ===\n");
    std::fflush(stderr);
    if (nosp::test::GetFailureCount() == fb + 1) {
        std::printf("[PASS] (c) cross-TU detection: gate counted exactly one new violation\n");
    } else {
        std::printf("[FAIL] (c) cross-TU detection: expected %d violations, got %d\n",
                    fb + 1, nosp::test::GetFailureCount());
        ++checks_failed;
    }

    std::printf("%s: %d/3 checks failed\n",
                checks_failed > 0 ? "FAIL" : "PASS", checks_failed);
    return (checks_failed > 0) ? 1 : 0;
}
