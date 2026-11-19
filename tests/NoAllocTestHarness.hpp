#pragma once

/**
 * @file NoAllocTestHarness.hpp
 * @brief Shared zero-allocation test harness for NOSP (declarations only).
 *
 * Usage example:
 * @code
 * #include "NoAllocTestHarness.hpp"
 *
 * int main() {
 *     nosp::test::WarmUpAllocator();
 *     nosp::test::ResetAllocCounters();
 *
 *     NOSP_EXPECT_NO_ALLOC({
 *         std::vector<int> v;
 *         v.reserve(100); // WarmUpAllocator should ideally handle this if pre-called,
 *                         // but here we check for *new* allocations.
 *     });
 *
 *     return nosp::test::GetFailureCount() > 0 ? 1 : 0;
 * }
 * @endcode
 *
 * Mentioned plans:
 * - tests/spatial/test_view_aligned_splitter.cpp (Group 4)
 * - tests/neural/test_dynamic_partition_controller.cpp
 */

// ============================================================================
// OWNERSHIP CONTRACT -- READ BEFORE WIRING A TEST TARGET
// ============================================================================
// This header is DECLARATIONS ONLY and is safe to include from any number of
// translation units (TUs) of one executable.
//
// The definitions -- the two counters, the four helpers, and the twelve global
// replacement operator new/delete overloads -- live in exactly one place:
// tests/NoAllocTestHarness.cpp.
//
// Every test executable that includes this header must compile and link
// tests/NoAllocTestHarness.cpp EXACTLY ONCE (the CMake test targets wire
// this). Forgetting it fails at link time with unresolved externals -- loud,
// not silent -- instead of silently disabling allocation counting. With the
// NOSP_EXPECT_NO_ALLOC helper set as it stands today, the linker names at least
// nosp::test::ResetAllocCounters(), nosp::test::CaptureAllocSnapshot() and
// nosp::test::g_failureCount; helpers added to the macro later would show up
// in that diagnostic too, as does any harness symbol the test calls itself
// (a main() returning nosp::test::GetFailureCount() adds that name).
//
// Each test executable owns exactly one main().
//
// Do NOT "fix" a link error by making the counters static or inline per TU:
// that silently splits the allocation count and voids the zero-allocation
// gate.
// ============================================================================

#include <atomic>
#include <cstddef>
#include <cstdio>

namespace nosp::test {

// Process-wide counters. Exactly one definition each lives in
// tests/NoAllocTestHarness.cpp. std::atomic keeps them thread-safe if tests
// run in parallel, although these tests are typically single-threaded.
extern std::atomic<std::size_t> g_allocCount;
extern std::atomic<int> g_failureCount;

/**
 * @brief Resets the process-wide allocation counter.
 */
void ResetAllocCounters();

/**
 * @brief Returns the current number of allocations.
 */
std::size_t CaptureAllocSnapshot();

/**
 * @brief Returns the total number of NOSP_EXPECT_NO_ALLOC failures.
 */
int GetFailureCount();

/**
 * @brief A no-op function that can be used to "warm up" lazy-initialized allocator structures
 * or thread-local caches if necessary. Currently just a placeholder to match the API requirements.
 */
void WarmUpAllocator();

} // namespace nosp::test

/**
 * @macro NOSP_EXPECT_NO_ALLOC
 * @brief Executes a statement and verifies that no heap allocations occurred.
 * Prints FILE:LINE on violation and increments the global failure counter.
 */
#define NOSP_EXPECT_NO_ALLOC(statement)                                                  \
    do {                                                                                 \
        std::size_t before = nosp::test::CaptureAllocSnapshot();                         \
        { statement; }                                                                   \
        std::size_t after = nosp::test::CaptureAllocSnapshot();                          \
        if (after > before) {                                                            \
            nosp::test::g_failureCount.fetch_add(1, std::memory_order_relaxed);          \
            std::fprintf(stderr, "ALLOCATION VIOLATION at %s:%d: %zu allocations\n",     \
                         __FILE__, __LINE__, after - before);                            \
        }                                                                                \
    } while (0)
