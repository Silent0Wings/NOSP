/**
 * @file NoAllocTestHarness.cpp
 * @brief Single definition TU for the shared zero-allocation test harness.
 *
 * This file owns every definition behind tests/NoAllocTestHarness.hpp: the two
 * process-wide counters, the four helpers, and the twelve global replacement
 * operator new/delete overloads. It must be compiled into every test
 * executable that includes the header, exactly once (see the ownership
 * contract comment in NoAllocTestHarness.hpp). The replacement operators are
 * a link-level property, which is why they live here and never in the header.
 */

#include "NoAllocTestHarness.hpp"

#include <atomic>
#include <cstddef>
#include <cstdlib>
#include <new>

#ifdef _WIN32
#include <malloc.h>
#endif

namespace nosp::test {

std::atomic<std::size_t> g_allocCount{0};
std::atomic<int> g_failureCount{0};

void ResetAllocCounters() {
    g_allocCount.store(0, std::memory_order_relaxed);
}

std::size_t CaptureAllocSnapshot() {
    return g_allocCount.load(std::memory_order_relaxed);
}

int GetFailureCount() {
    return g_failureCount.load(std::memory_order_relaxed);
}

void WarmUpAllocator() {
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

// Sized aligned delete (C++17)
void operator delete(void* p, std::size_t, std::align_val_t al) noexcept {
    ::operator delete(p, al);
}

void operator delete[](void* p, std::size_t, std::align_val_t al) noexcept {
    ::operator delete[](p, al);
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
