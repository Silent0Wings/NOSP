// online-retraining-trigger `drift-metric`: LiveViewRescorer on the canonical
// bunny. (1) Predicting the oracle's own split scores exactly the oracle cost;
// (2) a different axis is never cheaper than the oracle; (3) the background
// worker returns the same numbers as the synchronous RescoreView, bit for bit,
// echoing each tag; (4) a full ring drops and counts instead of blocking.

#include "nosp/camera/OrbitRig.hpp"
#include "nosp/render/MeshAsset.hpp"
#include "nosp/spatial/LiveViewRescorer.hpp"

#include <algorithm>
#include <chrono>
#include <cmath>
#include <cstdio>
#include <thread>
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

} // namespace

int main() {
    const nosp::render::MeshLoadResult mesh = nosp::render::LoadBunnyMesh();
    CHECK(mesh.ok);
    if (!mesh.ok) return 1;
    const auto& tris = mesh.mesh.triangles;
    const BoundingBox bounds = OptimalSliceEvaluator::ComputeSceneBounds(tris);
    nosp::camera::OrbitParams op;
    op.count = 6;
    const std::vector<nosp::camera::OrbitPose> poses = nosp::camera::OrbitRig::Generate(bounds, op);
    CHECK(poses.size() == 6);
    EvaluatorConfig cfg;
    cfg.rayGridResolution = 32;

    // (1) + (2), synchronous.
    RescoreScratch scratch;
    std::vector<RescoreResult> sync;
    int oracleExact = 0, otherNotCheaper = 0;
    double maxRel = 0.0;
    for (std::size_t i = 0; i < poses.size(); ++i) {
        RescoreRequest probe{ poses[i].camera, 0, 0.5f, i };
        const RescoreResult first = RescoreView(tris, bounds, probe, cfg, scratch);
        CHECK(first.valid);
        if (!first.valid) continue;
        RescoreRequest atOracle{ poses[i].camera, first.optAxis, first.optT, i };
        const RescoreResult r = RescoreView(tris, bounds, atOracle, cfg, scratch);
        // The oracle records its cost as float; the fixed-plane score is double:
        // equal at the oracle's precision (measured rel. gaps 6e-9 .. 4e-8).
        if (r.valid && static_cast<float>(r.predCost) == static_cast<float>(r.optCost)) ++oracleExact;
        if (r.valid) maxRel = std::max(maxRel, std::fabs(r.predCost - r.optCost) / r.optCost);
        RescoreRequest other{ poses[i].camera, (first.optAxis + 1) % 3, first.optT, i };
        const RescoreResult o = RescoreView(tris, bounds, other, cfg, scratch);
        if (o.valid && o.predCost >= o.optCost) ++otherNotCheaper;
        sync.push_back(o);
    }
    CHECK(oracleExact == 6);
    CHECK(otherNotCheaper == 6);
    std::printf("sync: oracle split re-scores to the oracle cost (float precision) on %d/6 poses, max rel gap "
                "%.2g; another axis is never cheaper (%d/6) (PASS)\n", oracleExact, maxRel, otherNotCheaper);

    // (3) background worker == synchronous, bit for bit.
    {
        LiveViewRescorer worker(tris, bounds, cfg, 8);
        for (std::size_t i = 0; i < poses.size(); ++i) {
            RescoreRequest other{ poses[i].camera, (sync[i].optAxis + 1) % 3, sync[i].optT, 100 + i };
            CHECK(worker.Submit(other));
        }
        std::vector<RescoreResult> got;
        for (int w = 0; w < 6000 && got.size() < poses.size(); ++w) {
            worker.Drain(got);
            std::this_thread::sleep_for(std::chrono::milliseconds(5));
        }
        CHECK(got.size() == poses.size());
        int same = 0;
        for (std::size_t i = 0; i < got.size() && i < sync.size(); ++i) {
            if (got[i].tag == 100 + i && got[i].predCost == sync[i].predCost && got[i].optCost == sync[i].optCost &&
                got[i].sahCost == sync[i].sahCost) {
                ++same;
            }
        }
        CHECK(same == 6);
        std::printf("worker: %d/6 results bit-identical to RescoreView, tags echoed in order (PASS)\n", same);
    }

    // (4) a full ring drops instead of blocking.
    {
        LiveViewRescorer worker(tris, bounds, cfg, 2);
        int accepted = 0;
        for (int i = 0; i < 40; ++i) {
            if (worker.Submit(RescoreRequest{ poses[0].camera, 0, 0.5f, std::uint64_t(i) })) ++accepted;
        }
        CHECK(worker.Dropped() > 0);
        CHECK(accepted < 40);
        std::printf("backpressure: 40 submits into a 2-slot ring -> %d accepted, %llu dropped, no blocking (PASS)\n",
                    accepted, static_cast<unsigned long long>(worker.Dropped()));
    }

    std::printf("Summary: %d checks, %d failures\n", g_checks, g_failures);
    return g_failures == 0 ? 0 : 1;
}
