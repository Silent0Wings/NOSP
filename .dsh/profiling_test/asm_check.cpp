// Assembly-check TU: verify zero-cost (OFF) and Tracy wiring (ON).
#include "nosp/benchmark/ProfilingHooks.hpp"

#include <cstddef>
#include <cstdint>

std::uint64_t hot_path(std::size_t n) {
    NOSP_PROFILE_ZONE("hot_path");
    void* p = nullptr;
    NOSP_TRACK_ALLOC(p, n);
    NOSP_TRACK_FREE(p);
    return n;
}
