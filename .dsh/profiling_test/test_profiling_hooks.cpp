// Compile-only exercise for nosp/benchmark/ProfilingHooks.hpp in both Tracy
// modes (NOSP_ENABLE_TRACY undefined/0 and =1). Not part of the repository.
#include "nosp/benchmark/ProfilingHooks.hpp"

#include <cstddef>
#include <cstdint>

// Zone macro in a function body, including a nested loop zone.
std::uint64_t exercise_zones(std::size_t n) {
    NOSP_PROFILE_ZONE("exercise_zones");
    std::uint64_t acc = 0;
    for (std::size_t i = 0; i < n; ++i) {
        NOSP_PROFILE_ZONE("exercise_zones.inner");
        acc += static_cast<std::uint64_t>(i);
    }
    return acc;
}

// Allocation / free tracking macro pair.
void exercise_alloc(void* p, std::size_t sz) {
    NOSP_TRACK_ALLOC(p, sz);
    NOSP_TRACK_FREE(p);
}

// Frame / thread primitives and the ScopedZone::EmitValue surface.
void exercise_frame_and_thread() {
    nosp::benchmark::MarkFrame();
    nosp::benchmark::MarkFrame("exercise_frame");
    nosp::benchmark::SetThreadName("worker");
}

int main() {
    exercise_frame_and_thread();
    void* p = nullptr;
    exercise_alloc(p, sizeof(int));
    return static_cast<int>(exercise_zones(1000));
}
