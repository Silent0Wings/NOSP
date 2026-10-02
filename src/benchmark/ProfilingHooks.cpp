#include "nosp/benchmark/ProfilingHooks.hpp"

namespace nosp::benchmark {

// ---------------------------------------------------------------------------
// Frame / thread primitives
// ---------------------------------------------------------------------------

void MarkFrame(const char* name) noexcept {
#if NOSP_TRACY_ACTIVE
    TracyCFrameMarkNamed(name);
#else
    (void)name;
#endif
}

void SetThreadName(const char* name) noexcept {
#if NOSP_TRACY_ACTIVE
    TracyCSetThreadName(name);
#else
    (void)name;
#endif
}

} // namespace nosp::benchmark
