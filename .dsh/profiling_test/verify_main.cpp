// Independent compile+run verification for Task 15 (both Tracy modes).
// Not part of the repository.
#include "nosp/benchmark/ProfilingHooks.hpp"

#include <cstddef>
#include <cstdint>

std::uint64_t run_zones(std::size_t n) {
    NOSP_PROFILE_ZONE("run_zones");
    std::uint64_t acc = 0;
    for (std::size_t i = 0; i < n; ++i) {
        NOSP_PROFILE_ZONE("run_zones.inner");
        acc += static_cast<std::uint64_t>(i);
    }
    return acc;
}

int main() {
    nosp::benchmark::MarkFrame("verify");
    nosp::benchmark::SetThreadName("verify");

    void* p = nullptr;
    NOSP_TRACK_ALLOC(p, sizeof(int));
    NOSP_TRACK_FREE(p);

    const std::uint64_t r = run_zones(1000);
    return r == 499500u ? 0 : 1;
}
