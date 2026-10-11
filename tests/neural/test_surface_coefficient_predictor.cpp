// surface_coefficient_predictor (plan_svm_curved_occlusion_split.md Stage 3 Item 5).
// Driven by tests/neural/surface_coefficient_predictor.cmake:
//   nosp_surface_coefficient_predictor_tests <fixture.onnx> <fixture.nospfield>
//
//   onnx_vs_closed_form  ONNX theta == ConditionalSurfaceField::Coefficients within
//                        1e-5 * (1 + |theta|) on 1,000 poses
//   quat_ignored         the same position with a different quaternion gives a
//                        bit-identical theta (the graph reads pose[:, :3] only)
//   batch                PredictBatch(N = 256) == 256 single Predict calls within 1e-6
//                        relative (ORT's batched kernels round differently, so the
//                        plan's "bit for bit" is not achievable through ORT)
//   no_alloc             Predict at N = 1 makes no heap allocation (the bridge's bound
//                        path). Batches > 1 take the bridge's general path, which
//                        allocates; that is documented in SurfaceCoefficientPredictor.hpp.
//   signature            a wrong coeffCount is refused at Initialize
// Exit 77 when built without ONNX Runtime.

#include "nosp/neural/SurfaceCoefficientPredictor.hpp"
#include "nosp/spatial/ConditionalSurfaceField.hpp"
#include "../NoAllocTestHarness.hpp"

#include <cmath>
#include <cstdio>
#include <random>
#include <string>
#include <vector>

namespace {
int g_checks = 0, g_failures = 0;
#define CHECK(cond)                                                                  \
    do {                                                                             \
        ++g_checks;                                                                  \
        if (!(cond)) {                                                               \
            ++g_failures;                                                            \
            std::fprintf(stderr, "FAIL %s:%d: %s\n", __FILE__, __LINE__, #cond);     \
        }                                                                            \
    } while (0)
} // namespace

int main(int argc, char** argv) {
#ifndef NOSP_ENABLE_ONNXRUNTIME
    (void)argc;
    (void)argv;
    std::printf("surface_coefficient_predictor: built without ONNX Runtime, skipped\n");
    return 77;
#else
    if (argc < 3) {
        std::fprintf(stderr, "usage: %s <fixture.onnx> <fixture.nospfield>\n", argv[0]);
        return 2;
    }
    nosp::test::WarmUpAllocator();
    using namespace nosp;
    spatial::FieldParams fp;
    std::string err;
    if (!spatial::LoadFieldFile(argv[2], fp, &err)) {
        std::fprintf(stderr, "%s\n", err.c_str());
        return 2;
    }
    const std::vector<Vector3> none;
    const spatial::ConditionalSurfaceField field(fp, none);
    const std::size_t C = field.CoeffCount();
    neural::SurfaceCoefficientPredictor pred;
    CHECK(pred.Initialize(argv[1], C, 256, &err));
    if (!pred.IsReady()) {
        std::fprintf(stderr, "Initialize failed: %s\n", err.c_str());
        return 1;
    }
    {
        neural::SurfaceCoefficientPredictor wrong;
        CHECK(!wrong.Initialize(argv[1], C + 1, 1, &err));
    }
    std::mt19937 rng(5);
    std::normal_distribution<float> n01(0.0f, 1.0f);
    std::uniform_real_distribution<float> dist(2.0f, 6.0f);
    std::vector<CameraPoseRecord> poses;
    for (int i = 0; i < 1000; ++i) {
        Vector3 d{ n01(rng), n01(rng), n01(rng) };
        d = Vector3Normalize(d);
        const Vector3 p = Vector3Add(fp.frame.center, Vector3Scale(d, fp.frame.radius * dist(rng)));
        poses.push_back({ p.x, p.y, p.z, 1.0f, 0.0f, 0.0f, 0.0f, 45.0f, std::uint32_t(i) });
    }
    std::vector<float> theta(C), ref(C);
    double worst = 0.0;
    for (const auto& p : poses) {
        CHECK(pred.Predict(p, theta));
        field.Coefficients({ p.posX, p.posY, p.posZ }, ref);
        for (std::size_t i = 0; i < C; ++i)
            worst = std::max(worst, std::abs(double(theta[i]) - ref[i]) / (1.0 + std::abs(double(ref[i]))));
    }
    std::printf("  onnx vs closed form: max rel err %.3g over %zu poses\n", worst, poses.size());
    CHECK(worst <= 1e-5);

    {
        CameraPoseRecord q = poses[0];
        q.rotW = 0.5f;
        q.rotX = 0.5f;
        q.rotY = -0.5f;
        q.rotZ = 0.5f;
        std::vector<float> a(C), b(C);
        CHECK(pred.Predict(poses[0], a));
        CHECK(pred.Predict(q, b));
        CHECK(a == b);
    }
    {
        std::vector<float> batch(256 * C), single(C);
        CHECK(pred.PredictBatch(std::span<const CameraPoseRecord>(poses).first(256), batch));
        // Not bit for bit (plan wording): ORT runs N = 256 through a GEMM kernel and
        // N = 1 through a GEMV one, so rounding differs. Gate: 1e-6 relative.
        double batchWorst = 0.0;
        for (std::size_t i = 0; i < 256; ++i) {
            CHECK(pred.Predict(poses[i], single));
            for (std::size_t k = 0; k < C; ++k)
                batchWorst = std::max(batchWorst, std::abs(double(batch[i * C + k]) - single[k]) /
                                                      (1.0 + std::abs(double(single[k]))));
        }
        std::printf("  batch(256) vs single: max rel diff %.3g\n", batchWorst);
        CHECK(batchWorst <= 1e-6);
        std::vector<float> tooSmall(C);
        CHECK(!pred.PredictBatch(std::span<const CameraPoseRecord>(poses).first(2), tooSmall));
    }
    {
        bool ok = false;
        CHECK(pred.Predict(poses[1], theta)); // warm the bound path
        nosp::test::ResetAllocCounters();
        NOSP_EXPECT_NO_ALLOC(ok = pred.Predict(poses[2], theta));
        CHECK(ok);
    }
    g_failures += nosp::test::GetFailureCount();
    std::printf("surface_coefficient_predictor: %d checks, %d failures\n", g_checks, g_failures);
    return g_failures == 0 ? 0 : 1;
#endif
}
