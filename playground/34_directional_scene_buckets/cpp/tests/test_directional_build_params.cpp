#include "nosp/dsb/DirectionalBuildParams.hpp"

#include <cmath>
#include <cstdio>
#include <limits>

using namespace nosp;
using namespace nosp::dsb;

static int g_fails = 0;
#define CHECK(c) do { if (!(c)) { std::printf("FAIL %s:%d %s\n", __FILE__, __LINE__, #c); ++g_fails; } } while (0)

int main() {
    // round trip over the whole id space
    for (std::uint32_t id = 0; id < kCandidateSpace; ++id) {
        const DirectionalBuildParams p = FromCandidateIndex(id);
        CHECK(CandidateIndex(p) == id);
        CHECK(p.alphaIdx < kAlphaSteps.size() && p.leafIdx < kLeafSteps.size());
        if (p.rootMode != RootMode::Sah) CHECK(p.rootT >= 0.1f - 1e-6f && p.rootT <= 0.9f + 1e-6f);
    }
    // baseline
    const DirectionalBuildParams base{RootMode::Sah, 0.5f, 0, 1};
    CHECK(CandidateIndex(base) == 1);
    CHECK(CandidateIndex(DirectionalBuildParams{}) == CandidateIndex(base));
    // Sah ignores t
    DirectionalBuildParams a = base, b = base;
    a.rootT = 0.2f;
    b.rootT = 0.8f;
    CHECK(CandidateIndex(a) == CandidateIndex(b));
    // forced t endpoints
    DirectionalBuildParams f{RootMode::ForceY, 0.1f, 2, 0};
    CHECK(std::fabs(FromCandidateIndex(CandidateIndex(f)).rootT - 0.1f) < 1e-6f);
    f.rootT = 0.9f;
    CHECK(std::fabs(FromCandidateIndex(CandidateIndex(f)).rootT - 0.9f) < 1e-6f);
    CHECK(FromCandidateIndex(kCandidateSpace).rootMode == RootMode::Sah);   // out of range -> baseline

    // out-of-range / non-finite t must not reach lround's domain error: clamp to the end steps
    {
        const float inf = std::numeric_limits<float>::infinity();
        const float nan = std::numeric_limits<float>::quiet_NaN();
        const DirectionalBuildParams lo{RootMode::ForceX, 0.1f, 0, 1}, hi{RootMode::ForceX, 0.9f, 0, 1};
        for (const float t : {1e30f, inf, 5.0f}) {
            DirectionalBuildParams q = hi;
            q.rootT = t;
            CHECK(CandidateIndex(q) == CandidateIndex(hi));
        }
        for (const float t : {-1e30f, -inf, nan, -3.0f}) {
            DirectionalBuildParams q = lo;
            q.rootT = t;
            CHECK(CandidateIndex(q) == CandidateIndex(lo));
        }
    }

    // RootPlane axis / offset mapping
    const BoundingBox box{{-1.0f, 0.0f, 10.0f}, {1.0f, 4.0f, 20.0f}};
    const RootMode modes[3] = {RootMode::ForceX, RootMode::ForceY, RootMode::ForceZ};
    const float lo[3] = {-1.0f, 0.0f, 10.0f};
    const float span[3] = {2.0f, 4.0f, 10.0f};
    for (int ax = 0; ax < 3; ++ax) {
        for (const float t : {0.1f, 0.5f, 0.9f}) {
            const auto pl = RootPlane(DirectionalBuildParams{modes[ax], t, 0, 1}, box);
            const float n[3] = {pl.normal.x, pl.normal.y, pl.normal.z};
            for (int k = 0; k < 3; ++k) CHECK(n[k] == (k == ax ? 1.0f : 0.0f));
            CHECK(std::fabs(pl.d - (lo[ax] + t * span[ax])) < 1e-5f);
        }
    }
    std::puts(g_fails == 0 ? "dsb directional_build_params OK" : "dsb directional_build_params FAILED");
    return g_fails == 0 ? 0 : 1;
}
