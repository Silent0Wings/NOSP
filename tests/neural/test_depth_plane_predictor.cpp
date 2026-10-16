// test_depth_plane_predictor.cpp -- Model 3 runtime decoder (DepthPlanePredictor,
// backlog `depth-and-plane-predictor`, frozen contract section 4).
//
// Fixture (CTest `model3_fixture`, tools/training/make_model3_fixture.py): a real
// 8-view .nospdp, a 1-epoch Model 3, its exported ONNX, an unbound copy (metadata
// stripped) and expected.txt = ONNX Runtime (Python) decodes of 16 seeded poses.
//
//  U  load + contract: ready; metadata (dataset sha, budget mode symmetric).
//  G  decode parity: the C++ decode of the 16 poses equals the Python decode
//     exactly (depth, 7 axes, 7 clamped offsets) and present == i < 2^depth - 1.
//  N  refusals: the unbound copy -> MissingMetadata naming nosp.dataset_sha256;
//     a wrong expected dataset sha -> Unbound; a missing file -> Uninitialized.
//  Z  zero allocation: Predict into a stack prediction allocates nothing after
//     warm-up.
//  O  oracle parity: BuildPredictedTree on the bunny returns the same closest hit
//     (t, bit for bit) as the SAH tree for every ray of a 32x32 grid: predictions
//     change cost, never correctness.
//  S  DepthPlaneSplitPredictor publishes the root plane (axis[0], offset[0]) when
//     the budget is >= 1 and returns false at budget 0.

#include "nosp/camera/OrbitRig.hpp"
#include "nosp/camera/ViewpointMetricProfiler.hpp"
#include "nosp/neural/DepthPlanePredictor.hpp"
#include "nosp/render/MeshAsset.hpp"
#include "nosp/spatial/OptimalSliceEvaluator.hpp"
#include "nosp/spatial/SplitConstrainedBuilder.hpp"
#include "nosp/spatial/TraversalKernel.hpp"
#include "../NoAllocTestHarness.hpp"

#include <cmath>
#include <cstdio>
#include <cstring>
#include <filesystem>
#include <fstream>
#include <sstream>
#include <string>
#include <vector>

using namespace nosp;
using namespace nosp::neural;
namespace fs = std::filesystem;

namespace {

int g_failures = 0;
int g_checks = 0;

#define CHECK(cond)                                                                     \
    do {                                                                                \
        ++g_checks;                                                                     \
        if (!(cond)) {                                                                  \
            ++g_failures;                                                               \
            std::fprintf(stderr, "FAIL %s:%d: %s\n", __FILE__, __LINE__, #cond);        \
        }                                                                               \
    } while (0)

struct Expected {
    std::array<float, 7> pose{};
    std::uint32_t depth = 0;
    std::array<int, 7> axis{};
    std::array<float, 7> offset{};
};

bool ReadExpected(const fs::path& path, std::string& sha, std::vector<Expected>& out) {
    std::ifstream in(path);
    if (!(in >> sha)) return false;
    Expected e;
    while (true) {
        for (float& x : e.pose) if (!(in >> x)) return !out.empty();
        in >> e.depth;
        for (int& a : e.axis) in >> a;
        for (float& o : e.offset) in >> o;
        if (!in) return false;
        out.push_back(e);
    }
}

} // namespace

int main(int argc, char** argv) {
    const fs::path dir = argc > 1 ? fs::path(argv[1]) : fs::path("build/fixtures/m3");
#ifndef NOSP_ENABLE_ONNXRUNTIME
    {
        DepthPlanePredictor p((dir / "m3.onnx").string());
        CHECK(!p.IsReady());
        std::printf("depth_plane_predictor: built without ONNX Runtime -> not ready (%s); %d checks, %d failures\n",
                    p.LastError().c_str(), g_checks, g_failures);
        return g_failures == 0 ? 0 : 1;
    }
#endif
    std::string sha;
    std::vector<Expected> expected;
    CHECK(ReadExpected(dir / "expected.txt", sha, expected));
    CHECK(expected.size() == 16);
    if (expected.empty()) return 1;

    // U
    DepthPlanePredictor pred((dir / "m3.onnx").string());
    CHECK(pred.IsReady());
    if (!pred.IsReady()) {
        std::fprintf(stderr, "  not ready: %s\n", pred.LastError().c_str());
        return 1;
    }
    CHECK(pred.Metadata(DepthPlanePredictor::kMetaDatasetSha) == sha);
    CHECK(pred.Metadata(DepthPlanePredictor::kMetaBudgetMode) == "symmetric");

    // G
    int decodeBad = 0, presentBad = 0;
    for (const Expected& e : expected) {
        DepthPlanePrediction p{};
        CHECK(pred.Predict(e.pose, p));
        if (p.depth != e.depth) ++decodeBad;
        for (int i = 0; i < 7; ++i) {
            if (p.axis[i] != e.axis[i] || p.offset[i] != e.offset[i]) ++decodeBad;
            if (p.present[i] != (std::uint32_t(i) < spatial::PlaneCountForBudget(p.depth))) ++presentBad;
        }
    }
    CHECK(decodeBad == 0);
    CHECK(presentBad == 0);
    CHECK(pred.InferenceCount() == expected.size());
    std::printf("G: 16 poses decoded in C++ == the Python ORT decode (%d mismatches); present rule holds (%d bad)\n",
                decodeBad, presentBad);

    // N
    DepthPlanePredictor unbound((dir / "m3_unbound.onnx").string());
    CHECK(!unbound.IsReady() && unbound.Status() == DepthPlaneStatus::MissingMetadata);
    CHECK(unbound.LastError().find("nosp.dataset_sha256") != std::string::npos);
    DepthPlanePredictor wrong((dir / "m3.onnx").string(), std::string(64, '0'));
    CHECK(!wrong.IsReady() && wrong.Status() == DepthPlaneStatus::Unbound);
    DepthPlanePredictor missing((dir / "no_such.onnx").string());
    CHECK(!missing.IsReady());
    std::printf("N: unbound -> %s; wrong dataset -> Unbound; missing file -> not ready\n", unbound.LastError().c_str());

    // Z
    {
        DepthPlanePrediction p{};
        (void)pred.Predict(expected[0].pose, p); // warm-up
        nosp::test::WarmUpAllocator();
        nosp::test::ResetAllocCounters();
        NOSP_EXPECT_NO_ALLOC({ (void)pred.Predict(expected[1].pose, p); });
        CHECK(nosp::test::GetFailureCount() == 0);
    }

    // O + S
    const render::MeshLoadResult mesh = render::LoadBunnyMesh();
    CHECK(mesh.ok);
    if (mesh.ok) {
        const auto& tris = mesh.mesh.triangles;
        spatial::BuildArena arena;
        spatial::BuildConfig cfg{};
        const spatial::FlatBVH sah = spatial::SplitConstrainedBuilder::BuildDefaultSAH(tris, cfg, arena);
        const BoundingBox bounds = spatial::OptimalSliceEvaluator::ComputeSceneBounds(tris);
        camera::OrbitParams op;
        op.count = 4;
        const auto poses = camera::OrbitRig::Generate(bounds, op);
        int hitBad = 0, rays = 0, forcedTrees = 0;
        DepthPlaneSplitPredictor seam(pred);
        int seamBad = 0;
        for (const Expected& e : expected) {
            DepthPlanePrediction p{};
            (void)pred.Predict(e.pose, p);
            const spatial::FlatBVH tree = DepthPlanePredictor::BuildPredictedTree(tris, p, cfg, arena);
            forcedTrees += p.depth >= 1;
            std::vector<Ray> grid;
            camera::ViewpointMetricProfiler::GenerateRayGrid(poses[std::size_t(rays) % poses.size()].camera, 32, 1.0f,
                                                             grid, 0);
            for (const Ray& r : grid) {
                const spatial::RayHit a = spatial::TraverseRay<false>(tree, tris, r, nullptr);
                const spatial::RayHit b = spatial::TraverseRay<false>(sah, tris, r, nullptr);
                if (std::memcmp(&a.t, &b.t, sizeof(float)) != 0) ++hitBad;
                ++rays;
            }
            SplitPrediction sp{};
            const bool ok = seam.Predict(e.pose, sp);
            if (p.depth == 0) {
                if (ok || sp.valid) ++seamBad;
            } else if (!ok || !sp.valid || sp.axis != p.axis[0] || sp.offset != p.offset[0]) {
                ++seamBad;
            }
        }
        CHECK(hitBad == 0);
        CHECK(seamBad == 0);
        std::printf("O: %d rays through 16 predicted trees (%d with forced planes): closest hit == SAH tree on all "
                    "(%d mismatches); S: root-plane seam consistent (%d bad)\n",
                    rays, forcedTrees, hitBad, seamBad);
    }

    std::printf("depth_plane_predictor: %d checks, %d failures\n", g_checks, g_failures);
    return g_failures == 0 ? 0 : 1;
}
