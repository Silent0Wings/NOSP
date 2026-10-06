/**
 * @file test_noalloc_harness_multitu_helper.cpp
 * @brief TU B of the two-TU regression test for the no-allocation harness
 *        (backlog entry `no-alloc-harness-odr-guard`).
 *
 * This translation unit deliberately includes "NoAllocTestHarness.hpp" while
 * test_noalloc_harness_multitu.cpp (TU A) includes it too, so the pair proves
 * at build and run time that the header is declarations-only and that both
 * TUs observe ONE shared allocation counter. If the counters ever regress to
 * being defined per TU, TU A's count for the allocation made here would read
 * 0 (its own counter instance is untouched) and check (a) fails loudly.
 */

#include "NoAllocTestHarness.hpp"

void NospMultituAllocateOnce() {
    void* p = ::operator new(1);
    ::operator delete(p);
}

void NospMultituTouchNoMemory() {
    // Arithmetic only -- no heap use, so the positive gate in TU A must see
    // zero allocations. The volatile sink keeps the loop from being optimized
    // away and the final cast keeps /W4 and -Wall -Wextra quiet.
    volatile int sink = 0;
    for (int i = 0; i < 16; ++i) {
        sink = sink + i * i;
    }
    (void)sink;
}
