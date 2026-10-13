#pragma once

// ---------------------------------------------------------------------------
// NOSP profiling hooks — Tracy integration
// ---------------------------------------------------------------------------
// Low-overhead wrappers that measure execution micro-latencies and track
// per-frame heap allocations across the spatial backends. Every hook is a
// compile-time no-op unless NOSP_ENABLE_TRACY (a CMake option, default OFF) is
// enabled and the Tracy client is wired into the build (see the
// `tracy-option-wiring` sub-task in .ignore/todo/todo.md).
//
//   NOSP_PROFILE_ZONE(name)     — times the enclosing lexical scope.
//   NOSP_TRACK_ALLOC(ptr, size) — records a heap allocation in Tracy's memory
//                                 profiler (grouped per frame by MarkFrame()).
//   NOSP_TRACK_FREE(ptr)        — records a heap free (pairs with ALLOC).
//
// With NOSP_ENABLE_TRACY=OFF the macros expand to ((void)0), so call sites
// emit no instructions and pay zero runtime cost.
// ---------------------------------------------------------------------------

#include <cstddef>
#include <cstdint>

#if defined(NOSP_ENABLE_TRACY) && NOSP_ENABLE_TRACY
    #include <tracy/TracyC.h>
    #ifndef TRACY_ENABLE
        #error "NOSP_ENABLE_TRACY=1 requires TRACY_ENABLE to be defined (wire the Tracy client in CMakeLists.txt first)."
    #endif
    #define NOSP_TRACY_ACTIVE 1
#else
    #define NOSP_TRACY_ACTIVE 0
#endif

namespace nosp::benchmark {

// ---------------------------------------------------------------------------
// Scope zone guard (RAII)
// ---------------------------------------------------------------------------

// Note: ScopedZone is declared in two mutually exclusive preprocessor branches below
// (active Tracy vs no-op fallback). Exactly one declaration is visible to the compiler.
#if NOSP_TRACY_ACTIVE

/// RAII guard that closes a Tracy zone on scope exit. Prefer NOSP_PROFILE_ZONE
/// over constructing this type directly: the macro also registers the source
/// location (function/file/line) so the zone is labelled correctly in the UI.
class ScopedZone {
public:
    explicit ScopedZone(const TracyCZoneCtx& ctx) noexcept : ctx_(ctx) {}
    ~ScopedZone() { TracyCZoneEnd(ctx_); }

    ScopedZone(const ScopedZone&) = delete;
    ScopedZone& operator=(const ScopedZone&) = delete;
    ScopedZone(ScopedZone&&) = delete;
    ScopedZone& operator=(ScopedZone&&) = delete;

    /// Attach a numeric value (e.g. microseconds) to the running zone.
    void EmitValue(std::uint64_t value) const noexcept { TracyCZoneValue(ctx_, value); }

private:
    TracyCZoneCtx ctx_;
};

#else  // !NOSP_TRACY_ACTIVE

/// No-op zone guard compiled when Tracy is disabled.
class ScopedZone {
public:
    constexpr ScopedZone() noexcept = default;
    constexpr void EmitValue(std::uint64_t /*value*/) const noexcept {}
};

#endif  // NOSP_TRACY_ACTIVE

// ---------------------------------------------------------------------------
// Frame / thread primitives (implemented in ProfilingHooks.cpp)
// ---------------------------------------------------------------------------

/// Emit a Tracy frame mark, delimiting the per-frame view of the profiler so
/// zones and heap allocations group under the current frame. No-op when Tracy
/// is disabled.
void MarkFrame(const char* name = nullptr) noexcept;

/// Set the human-readable name of the calling thread in the Tracy UI.
/// `name` must reference a string with static storage duration. No-op when
/// Tracy is disabled.
void SetThreadName(const char* name) noexcept;

} // namespace nosp::benchmark

// ---------------------------------------------------------------------------
// Public macros
// ---------------------------------------------------------------------------

#define NOSP_CONCAT_IMPL(a, b) a##b
#define NOSP_CONCAT(a, b) NOSP_CONCAT_IMPL(a, b)

#if NOSP_TRACY_ACTIVE

/// Begin a Tracy zone named `name` that ends automatically when the enclosing
/// scope exits. `name` must be a string literal (or a string with static
/// storage duration). Usage: place at the top of a function or block.
#define NOSP_PROFILE_ZONE(name)                                             \
    TracyCZoneN(NOSP_CONCAT(nosp_zone_ctx_, __LINE__), name, 1);            \
    ::nosp::benchmark::ScopedZone NOSP_CONCAT(nosp_zone_guard_, __LINE__)(  \
        NOSP_CONCAT(nosp_zone_ctx_, __LINE__))

/// Record a heap allocation in Tracy's memory profiler.
#define NOSP_TRACK_ALLOC(ptr, size) TracyCAlloc((ptr), (size))

/// Record a heap free in Tracy's memory profiler.
#define NOSP_TRACK_FREE(ptr) TracyCFree((ptr))

#else  // !NOSP_TRACY_ACTIVE

#define NOSP_PROFILE_ZONE(name) ((void)0)
#define NOSP_TRACK_ALLOC(ptr, size) ((void)0)
#define NOSP_TRACK_FREE(ptr) ((void)0)

#endif  // NOSP_TRACY_ACTIVE
