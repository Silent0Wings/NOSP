// conditional_surface_field (plan_svm_curved_occlusion_split.md Stage 3 Item 3).
//
//   factorisation   EvaluateUnits (GEMV on [Cos | Sin]) and EvaluatePoint equal
//                   the direct double evaluation within 1e-4 * (1 + sum|w|) on
//                   bunny triangles and clusters x 16 poses
//   planar_nesting  w = 0 gives f = a * eta + b0, so {f >= tau} equals the planar
//                   depth cut's set at the matching depth (same units)
//   quat_invariance theta depends only on the position (the API takes no
//                   rotation; checked through two eyes on one ray: same omega,
//                   different rho, so different theta, while the same eye
//                   gives a bit-identical theta)
//   lipschitz       |f(x) - f(y)| <= L |x~ - y~| on 10k random pairs (finite differences)
//   file_round_trip Save -> Load is identical, K weight sets preserved; CRC detects corruption
//   no_alloc        Coefficients / CoefficientsFor / EvaluateUnits / EvaluatePoint

#include "SvmSurfaceTestUtil.hpp"
#include "../NoAllocTestHarness.hpp"

#include "nosp/spatial/TriangleClusterSet.hpp"

#include <filesystem>
#include <fstream>
#include <iterator>
#include <random>

using namespace nosp::spatial;

int main() {
    nosp::test::WarmUpAllocator();
    const svmtest::Mesh bunny = svmtest::Bunny();
    CHECK(!bunny.tris.empty());
    std::vector<Vector3> cents;
    for (const auto& t : bunny.tris) cents.push_back(svmtest::Centroid(t));
    const TriangleClusterSet clusters = TriangleClusterSet::Build(bunny.tris);
    const auto views = svmtest::OrbitViews(bunny, 16);

    for (const std::uint32_t D : { 64u, 256u }) {
        const FieldParams fp = svmtest::RandomField(bunny, D, 1, 11 + D);
        double sumW = 0.0;
        for (std::uint32_t k = 0; k < D; ++k) sumW += std::abs(fp.weights[2 + k]);
        const double tol = 1e-4 * (1.0 + sumW);
        for (const auto* pts : { &cents }) {
            const ConditionalSurfaceField field(fp, *pts);
            std::vector<float> theta(field.CoeffCount()), f(pts->size());
            double worst = 0.0;
            for (const auto& v : views) {
                field.Coefficients(v.eye, theta);
                field.EvaluateUnits(theta, v.eye, f);
                for (std::size_t j = 0; j < pts->size(); ++j) {
                    const double ref = field.EvaluateDirect(fp.WeightSet(0), v.eye, (*pts)[j]);
                    worst = std::max(worst, std::abs(double(f[j]) - ref));
                    worst = std::max(worst, std::abs(double(field.EvaluatePoint(theta, v.eye, (*pts)[j])) - ref));
                }
            }
            std::printf("  D=%u: max |factorised - direct| = %.3g (tol %.3g)\n", D, worst, tol);
            CHECK(worst <= tol);
        }
        // Cluster centroids (the deployable units) through the same path.
        const auto cc = clusters.Centroids();
        const ConditionalSurfaceField cf(fp, cc);
        std::vector<float> theta(cf.CoeffCount()), f(cc.size());
        cf.Coefficients(views[0].eye, theta);
        cf.EvaluateUnits(theta, views[0].eye, f);
        double worst = 0.0;
        for (std::size_t j = 0; j < cc.size(); ++j)
            worst = std::max(worst, std::abs(double(f[j]) - cf.EvaluateDirect(fp.WeightSet(0), views[0].eye, cc[j])));
        CHECK(worst <= tol);
    }

    // planar nesting
    {
        FieldParams fp = svmtest::RandomField(bunny, 32, 1, 5);
        for (std::size_t k = 0; k < 32; ++k) fp.weights[2 + k] = 0.0f;
        fp.weights[0] = 2.0f;
        fp.weights[1] = 0.1f;
        const ConditionalSurfaceField field(fp, cents);
        std::vector<float> theta(field.CoeffCount()), f(cents.size());
        std::size_t disagreements = 0;
        for (const auto& v : views) {
            field.Coefficients(v.eye, theta);
            field.EvaluateUnits(theta, v.eye, f);
            const Vector3 omega = Vector3Normalize(Vector3Subtract(v.eye, bunny.center));
            for (const float tau : { -0.5f, 0.0f, 0.5f }) {
                // f >= tau  <=>  eta >= (tau - b0) / a  <=>  (x - c).omega >= R (tau - b0) / a
                const float cut = bunny.radius * (tau - 0.1f) / 2.0f;
                for (std::size_t j = 0; j < cents.size(); ++j) {
                    const float proj = Vector3DotProduct(Vector3Subtract(cents[j], bunny.center), omega);
                    if (std::abs(proj - cut) < 1e-5f * bunny.radius) continue; // float boundary
                    if ((f[j] >= tau) != (proj >= cut)) ++disagreements;
                }
            }
        }
        CHECK(disagreements == 0);
    }

    // quaternion / orientation invariance and position dependence
    {
        const FieldParams fp = svmtest::RandomField(bunny, 64, 1, 9);
        const ConditionalSurfaceField field(fp, cents);
        std::vector<float> t1(field.CoeffCount()), t2(field.CoeffCount()), t3(field.CoeffCount());
        const Vector3 eye = views[3].eye;
        field.Coefficients(eye, t1);
        field.Coefficients(eye, t2);
        CHECK(t1 == t2);
        const Vector3 farther = Vector3Add(bunny.center, Vector3Scale(Vector3Subtract(eye, bunny.center), 2.0f));
        field.Coefficients(farther, t3);
        CHECK(t1 != t3);
    }

    // Lipschitz bound
    {
        const FieldParams fp = svmtest::RandomField(bunny, 128, 1, 13);
        const ConditionalSurfaceField field(fp, cents);
        const float L = field.LipschitzX();
        std::mt19937 rng(1);
        std::uniform_int_distribution<std::size_t> pick(0, cents.size() - 1);
        std::size_t violations = 0;
        for (int i = 0; i < 10000; ++i) {
            const auto& v = views[std::size_t(i) % views.size()];
            const Vector3 a = cents[pick(rng)], b = cents[pick(rng)];
            const double df = std::abs(field.EvaluateDirect(fp.WeightSet(0), v.eye, a) -
                                       field.EvaluateDirect(fp.WeightSet(0), v.eye, b));
            const double dx = Vector3Distance(field.Normalize(a), field.Normalize(b));
            if (df > double(L) * dx * (1.0 + 1e-6) + 1e-6) ++violations;
        }
        CHECK(violations == 0);
        CHECK(L > 0.0f);
    }

    // file round trip with K = 3 weight sets
    {
        const FieldParams fp = svmtest::RandomField(bunny, 16, 3, 21);
        const auto dir = std::filesystem::temp_directory_path() / "nosp_field_test";
        std::filesystem::create_directories(dir);
        std::string err;
        CHECK(SaveFieldFile(dir / "f.nospfield", fp, &err));
        FieldParams back;
        CHECK(LoadFieldFile(dir / "f.nospfield", back, &err));
        CHECK(back.D == 16 && back.WeightSetCount() == 3 && back.weights == fp.weights && back.G == fp.G &&
              back.H == fp.H && back.S == fp.S && back.Phi == fp.Phi && back.frame.radius == fp.frame.radius);
        std::vector<char> bytes;
        {
            std::ifstream in(dir / "f.nospfield", std::ios::binary);
            bytes.assign(std::istreambuf_iterator<char>(in), std::istreambuf_iterator<char>());
        }
        bytes[100] ^= 1;
        std::ofstream(dir / "g.nospfield", std::ios::binary).write(bytes.data(), std::streamsize(bytes.size()));
        CHECK(!LoadFieldFile(dir / "g.nospfield", back, &err));
        std::filesystem::remove_all(dir);
    }

    // zero allocation
    {
        const FieldParams fp = svmtest::RandomField(bunny, 64, 2, 17);
        const ConditionalSurfaceField field(fp, cents);
        std::vector<float> theta(field.CoeffCount()), f(cents.size());
        float one = 0.0f;
        nosp::test::ResetAllocCounters();
        NOSP_EXPECT_NO_ALLOC(field.Coefficients(views[0].eye, theta));
        NOSP_EXPECT_NO_ALLOC(field.CoefficientsFor(fp.WeightSet(1), views[1].eye, theta));
        NOSP_EXPECT_NO_ALLOC(field.EvaluateUnits(theta, views[1].eye, f));
        NOSP_EXPECT_NO_ALLOC(one = field.EvaluatePoint(theta, views[1].eye, cents[0]));
        CHECK(std::isfinite(one));
    }
    svmtest::g_failures += nosp::test::GetFailureCount();
    return svmtest::Finish("conditional_surface_field");
}
