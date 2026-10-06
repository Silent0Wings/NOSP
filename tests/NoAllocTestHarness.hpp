#pragma once

/**
 * @file NoAllocTestHarness.hpp
 * @brief Shared zero-allocation test harness for NOSP.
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

#include <atomic>
#include <cstddef>
#include <cstdio>
#include <cstdlib>
#include <new>

namespace nosp::test {

// Using std::atomic to ensure process-wide counters are thread-safe if tests run in parallel,
// although these tests are typically single-threaded.
inline std::atomic<std::size_t> g_allocCount{0};
inline std::atomic<int> g_failureCount{0};

/**
 * @brief Resets the process-wide allocation counter.
 */
inline void ResetAllocCounters() {
    g_allocCount.store(0, std::memory_order_relaxed);
}

/**
 * @brief Returns the current number of allocations.
 */
inline std::size_t CaptureAllocSnapshot() {
    return g_allocCount.load(std::memory_order_relaxed);
}

/**
 * @brief Returns the total number of NOSP_EXPECT_NO_ALLOC failures.
 */
inline int GetFailureCount() {
    return g_failureCount.load(std::memory_order_relaxed);
}

/**
 * @brief A no-op function that can be used to "warm up" lazy-initialized allocator structures
 * or thread-local caches if necessary. Currently just a placeholder to match the API requirements.
 */
inline void WarmUpAllocator() {
    void* p = ::operator new(1);
    ::operator delete(p);
}

} // namespace nosp::test

// Global replacement operators
// We must use 'noexcept' on delete and 'throw(std::bad_alloc)' or just let it throw for new.
// C++20 requires certain signatures.

void* operator new(std::size_t size) {
    nosp::test::g_allocCount.fetch_add(1, std::memory_order_relaxed);
    void* p = std::malloc(size ? size : 1);
    if (!p) throw std::bad_alloc();
    return p;
}

void* operator new[](std::size_t size) {
    nosp::test::g_allocCount.fetch_add(1, std::memory_order_relaxed);
    void* p = std::malloc(size ? size : 1);
    if (!p) throw std::bad_alloc();
    return p;
}

void operator delete(void* p) noexcept {
    std::free(p);
}

void operator delete[](void* p) noexcept {
    std::free(p);
}

// Sized delete (C++14/17)
void operator delete(void* p, std::size_t) noexcept {
    std::free(p);
}

void operator delete[](void* p, std::size_t) noexcept {
    std::free(p);
}

// Aligned new (C++17)
void* operator new(std::size_t size, std::align_val_t al) {
    nosp::test::g_allocCount.fetch_add(1, std::memory_order_relaxed);
#ifdef _WIN32
    void* p = _aligned_malloc(size ? size : 1, static_cast<std::size_t>(al));
#else
    void* p = nullptr;
    if (posix_memalign(&p, static_cast<std::size_t>(al), size ? size : 1) != 0) p = nullptr;
#endif
    if (!p) throw std::bad_alloc();
    return p;
}

void* operator new[](std::size_t size, std::align_val_t al) {
    nosp::test::g_allocCount.fetch_add(1, std::memory_order_relaxed);
#ifdef _WIN32
    void* p = _aligned_malloc(size ? size : 1, static_cast<std::size_t>(al));
#else
    void* p = nullptr;
    if (posix_memalign(&p, static_cast<std::size_t>(al), size ? size : 1) != 0) p = nullptr;
#endif
    if (!p) throw std::bad_alloc();
    return p;
}

void operator delete(void* p, std::align_val_t) noexcept {
#ifdef _WIN32
    _aligned_free(p);
#else
    std::free(p);
#endif
}

void operator delete[](void* p, std::align_val_t) noexcept {
#ifdef _WIN32
    _aligned_free(p);
#else
    std::free(p);
#endif
}

// Nothrow variants
void* operator new(std::size_t size, const std::nothrow_t&) noexcept {
    nosp::test::g_allocCount.fetch_add(1, std::memory_order_relaxed);
    return std::malloc(size ? size : 1);
}

void* operator new[](std::size_t size, const std::nothrow_t&) noexcept {
    nosp::test::g_allocCount.fetch_add(1, std::memory_order_relaxed);
    return std::malloc(size ? size : 1);
}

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
