// nesting-guard-positive-proof (death test): the red half of the nesting guard.
//
// test_build_nesting_guard proves the guard does NOT fire on legitimate calls.
// This program proves it DOES fire on a real same-thread nested build: it calls
// a test-only hook (SplitConstrainedBuilder.cpp, compiled in only with
// NOSP_NESTING_GUARD_DEATH_TEST) that holds the guard and starts a second build.
// The guard's assert must abort the process. CTest passes only when the assert's
// own message appears (PASS_REGULAR_EXPRESSION "re-entrantly"); if the guard were
// compiled out or broken, the program prints NOT ABORTED, returns 0, and fails.

#ifdef NDEBUG
#error "the nesting guard is debug-only: this death test must be compiled with NDEBUG undefined"
#endif

#include "nosp/spatial/SplitConstrainedBuilder.hpp"

#include <cstdio>
#include <vector>

namespace nosp::spatial {
void NestedBuildForDeathTest(std::span<const Triangle> tris, BuildArena& arena);
}

int main() {
    std::vector<nosp::spatial::Triangle> tris(16);
    for (int i = 0; i < 16; ++i) {
        const float x = static_cast<float>(i);
        tris[static_cast<std::size_t>(i)].v0 = { x, 0.0f, 0.0f };
        tris[static_cast<std::size_t>(i)].v1 = { x + 0.5f, 1.0f, 0.0f };
        tris[static_cast<std::size_t>(i)].v2 = { x, 0.0f, 1.0f };
    }
    nosp::spatial::BuildArena arena;
    arena.Reserve(static_cast<std::uint32_t>(tris.size()));
    std::fflush(stdout);
    nosp::spatial::NestedBuildForDeathTest(tris, arena);
    std::printf("build_nesting_guard_death: NOT ABORTED -- the nested build was not caught\n");
    return 0;
}
