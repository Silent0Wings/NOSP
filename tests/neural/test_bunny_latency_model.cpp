// Pure arithmetic check of nosp/benchmark/BunnyLatencyModel.hpp (no timing).
#include "nosp/benchmark/BunnyLatencyModel.hpp"

#include <cmath>
#include <cstdint>
#include <cstdio>

using namespace nosp::benchmark;

static int g_failures = 0, g_checks = 0;
#define CHECK(c) do { ++g_checks; if (!(c)) { ++g_failures; std::fprintf(stderr, "FAIL %s:%d: %s\n", __FILE__, __LINE__, #c); } } while (0)

int main() {
    BunnyLatencyRows r;
    r.inferUs = 100.0; r.buildUs = 1800.0; r.copyOutUs = 100.0; // cost 2000 us
    r.queryPassUs = 160.0; r.queryFrusta = 16;                  // 10 us / query
    CHECK(RefitCostUs(r) == 2000.0);
    CHECK(PerQueryUs(r) == 10.0);
    CHECK(BreakEvenFromRows(r, 20.0) == 200u);   // gain 10 us -> 2000/10
    CHECK(BreakEvenFromRows(r, 12.0) == 1000u);  // gain 2 us
    CHECK(BreakEvenFromRows(r, 10.0) == UINT64_MAX); // no saving
    CHECK(BreakEvenFromRows(r, 5.0) == UINT64_MAX);  // refit is slower
    CHECK(BreakEvenFromRows(r, std::nan("")) == UINT64_MAX);
    r.queryFrusta = 0;
    CHECK(std::isnan(PerQueryUs(r)));
    CHECK(BreakEvenFromRows(r, 20.0) == UINT64_MAX);

    // The stale-tree baseline: per-query saving = (stale - fresh) / views.
    BunnyLatencyRows cost;
    cost.inferUs = 100.0; cost.buildUs = 1800.0; cost.copyOutUs = 100.0; // cost 2000 us
    const BunnyTreeQueryRow fresh{ 160.0, 16 };  // 10 us / query
    const BunnyTreeQueryRow stale{ 320.0, 16 };  // 20 us / query
    CHECK(BreakEvenFromTreeRows(cost, fresh, stale) == 200u);
    CHECK(BreakEvenFromTreeRows(cost, fresh, fresh) == UINT64_MAX); // no saving
    CHECK(BreakEvenFromTreeRows(cost, stale, fresh) == UINT64_MAX); // the refit is slower
    CHECK(BreakEvenFromTreeRows(cost, BunnyTreeQueryRow{ 160.0, 0 }, stale) == UINT64_MAX);
    CHECK(BreakEvenFromTreeRows(cost, fresh, BunnyTreeQueryRow{ 320.0, 0 }) == UINT64_MAX);
    std::printf("bunny_latency_model: %d checks, %d failures\n", g_checks, g_failures);
    return g_failures == 0 ? 0 : 1;
}
