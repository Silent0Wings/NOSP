// Regression suite for backlog `nesting-guard-self-trips-on-split-tree-fallback`.
//
// SplitConstrainedBuilder's same-thread nesting guard is debug-only (it is
// compiled out under NDEBUG), so the Release CTest run cannot see it. This
// target is built with NDEBUG explicitly undefined (see CMakeLists.txt) so the
// guard's assert is live: a false positive aborts the process and CTest
// reports the failure.
//
// Bug: BuildWithSplitTree took the guard and then delegated its all-inactive
// fast path to BuildDefaultSAH, which took the guard a second time and
// asserted -- on a documented, legitimate (non-nested) call.

#ifdef NDEBUG
#error "test_build_nesting_guard must be compiled with NDEBUG undefined; the guard under test is debug-only"
#endif

#include "nosp/spatial/SplitConstrainedBuilder.hpp"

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

std::vector<Triangle> MakeRow(int count) {
    std::vector<Triangle> tris(static_cast<std::size_t>(count));
    for (int i = 0; i < count; ++i) {
        const float x = static_cast<float>(i);
        tris[i].v0 = { x, 0.0f, 0.0f };
        tris[i].v1 = { x + 0.5f, 1.0f, 0.0f };
        tris[i].v2 = { x, 0.0f, 1.0f };
    }
    return tris;
}

/// The all-inactive and empty tables delegate to BuildDefaultSAH. Before the
/// fix both calls aborted with "must not be called re-entrantly".
void TestInactiveTableDelegationDoesNotTripGuard() {
    const std::vector<Triangle> tris = MakeRow(16);
    const BuildConfig cfg{};
    BuildArena arena;

    SplitConstrainedBuilder::PlaneNode inactive[3]{};
    const FlatBVH viaInactive = SplitConstrainedBuilder::BuildWithSplitTree(tris, inactive, cfg, arena);
    CHECK(HasUsableRoot(viaInactive));

    const FlatBVH viaEmpty = SplitConstrainedBuilder::BuildWithSplitTree(
        tris, std::span<const SplitConstrainedBuilder::PlaneNode>{}, cfg, arena);
    CHECK(HasUsableRoot(viaEmpty));

    // The delegation must stay exactly BuildDefaultSAH.
    const FlatBVH sah = SplitConstrainedBuilder::BuildDefaultSAH(tris, cfg, arena);
    CHECK(viaInactive.nodes.size() == sah.nodes.size());
    CHECK(viaEmpty.nodes.size() == sah.nodes.size());
}

/// The guard is released on every exit: sequential (non-nested) builds of
/// every entry point on one thread must all succeed.
void TestSequentialBuildsReleaseGuard() {
    const std::vector<Triangle> tris = MakeRow(16);
    const BuildConfig cfg{};
    BuildArena arena;

    SplitConstrainedBuilder::PlaneNode active[1]{};
    active[0].axis = 0;
    active[0].t = 0.5f;
    active[0].present = true;

    for (int rep = 0; rep < 2; ++rep) {
        CHECK(HasUsableRoot(SplitConstrainedBuilder::BuildDefaultSAH(tris, cfg, arena)));
        CHECK(HasUsableRoot(SplitConstrainedBuilder::BuildWithSplitTree(tris, active, cfg, arena)));
        BoundingBox box{ { 0.0f, 0.0f, 0.0f }, { 16.0f, 1.0f, 1.0f } };
        CHECK(HasUsableRoot(SplitConstrainedBuilder::BuildWithSplit(
            tris, SplitPlane::AxisAligned(0, box, 0.5f), cfg, arena)));
    }
}

} // namespace

int main() {
    TestInactiveTableDelegationDoesNotTripGuard();
    TestSequentialBuildsReleaseGuard();
    std::printf("build_nesting_guard: %d checks, %d failures\n", g_checks, g_failures);
    return g_failures == 0 ? 0 : 1;
}
