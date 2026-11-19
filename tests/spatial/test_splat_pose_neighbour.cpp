// Tests for nosp::spatial::NearestPoseNeighbour (sub-task `splat-smooth-path-b1`).
// Header-only; no assets needed.

#include "nosp/spatial/SplatPoseNeighbour.hpp"

#include <array>
#include <cmath>
#include <cstddef>
#include <cstdio>
#include <vector>

using namespace nosp::spatial;

namespace {
int g_failures = 0;
int g_checks = 0;
#define CHECK(cond)                                                              \
    do {                                                                         \
        ++g_checks;                                                              \
        if (!(cond)) {                                                           \
            ++g_failures;                                                        \
            std::fprintf(stderr, "FAIL %s:%d: %s\n", __FILE__, __LINE__, #cond); \
        }                                                                        \
    } while (0)

// Fibonacci sphere, radius 2, looking at the origin.
std::vector<SplatPoseKey> Fib(int n) {
    std::vector<SplatPoseKey> v(static_cast<std::size_t>(n));
    const double ga = 3.14159265358979323846 * (3.0 - std::sqrt(5.0));
    for (int i = 0; i < n; ++i) {
        const double y = 1.0 - 2.0 * (i + 0.5) / n;
        const double r = std::sqrt(1.0 - y * y);
        const double th = ga * i;
        v[static_cast<std::size_t>(i)].pos = { static_cast<float>(2.0 * r * std::cos(th)),
                                                static_cast<float>(2.0 * y),
                                                static_cast<float>(2.0 * r * std::sin(th)) };
    }
    return v;
}
} // namespace

int main() {
    // Degenerate sets.
    std::vector<SplatPoseKey> one(1);
    CHECK(NearestPoseNeighbour(one, 0) == kNoPoseNeighbour);
    CHECK(NearestPoseNeighbour(std::vector<SplatPoseKey>{}, 0) == kNoPoseNeighbour);
    // volatile: GCC 16 inlines the call and flags poses[9] behind the bounds guard (-Warray-bounds).
    volatile std::size_t outOfRange = 9;
    CHECK(NearestPoseNeighbour(Fib(4), outOfRange) == kNoPoseNeighbour);

    // Hand-built line: nearest of 0 is 2 even though 1 is the "previous row" of 2.
    std::vector<SplatPoseKey> line(4);
    line[0].pos = { 0, 0, 0 };
    line[1].pos = { 10, 0, 0 };
    line[2].pos = { 1, 0, 0 };
    line[3].pos = { -5, 0, 0 };
    CHECK(NearestPoseNeighbour(line, 0) == 2);
    CHECK(NearestPoseNeighbour(line, 2) == 0);
    CHECK(NearestPoseNeighbour(line, 1) == 2);
    CHECK(NearestPoseNeighbour(line, 3) == 0);

    // Tie -> lowest index.
    std::vector<SplatPoseKey> tie(3);
    tie[0].pos = { -1, 0, 0 };
    tie[1].pos = { 0, 0, 0 };
    tie[2].pos = { 1, 0, 0 };
    CHECK(NearestPoseNeighbour(tie, 1) == 0);

    // Fibonacci set: never self, exact brute-force minimum, and strictly closer
    // than the previous row for a clear majority of ids (adjacent ids are not
    // spatial neighbours).
    const std::vector<SplatPoseKey> fib = Fib(256);
    std::size_t closerThanPrev = 0;
    for (std::size_t i = 1; i < fib.size(); ++i) {
        const std::size_t nn = NearestPoseNeighbour(fib, i);
        CHECK(nn != i && nn < fib.size());
        const double dn = SplatPoseDistanceSq(fib[i], fib[nn]);
        for (std::size_t j = 0; j < fib.size(); ++j) {
            if (j != i) {
                CHECK(dn <= SplatPoseDistanceSq(fib[i], fib[j]));
            }
        }
        if (dn < SplatPoseDistanceSq(fib[i], fib[i - 1])) {
            ++closerThanPrev;
        }
    }
    CHECK(closerThanPrev * 2 > fib.size());

    std::printf("splat_pose_neighbour: %d/%d checks passed\n", g_checks - g_failures, g_checks);
    return g_failures == 0 ? 0 : 1;
}
