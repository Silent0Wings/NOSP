// Tests for nosp::spatial::DirectionalVisibilityEnvelope (plan
// plan_svm_curved_occlusion_split.md, idea U4, Stage 3 Items 13-14).
// Self-contained harness: the field is ANALYTIC (same form as plan §4.3, fixed
// seed, D = 8), so every number printed under "SMOKE" is a property of the
// envelope machinery, never a G-U4 gate value (gate needs the trained field).

#include "nosp/spatial/DirectionalVisibilityEnvelope.hpp"
#include "nosp/spatial/FlatBvhValidate.hpp"

#include "../NoAllocTestHarness.hpp"

#include <algorithm>
#include <cmath>
#include <cstdint>
#include <cstdio>
#include <cstring>
#include <filesystem>
#include <limits>
#include <numeric>
#include <set>
#include <vector>

using namespace nosp;
using namespace nosp::spatial;

namespace {

int g_failures = 0;
int g_checks = 0;

#define CHECK(cond)                                                                  \
    do {                                                                             \
        ++g_checks;                                                                  \
        if (!(cond)) {                                                               \
            ++g_failures;                                                            \
            std::fprintf(stderr, "FAIL %s:%d: %s\n", __FILE__, __LINE__, #cond);     \
        }                                                                            \
    } while (0)

#define CHECK_NEAR(a, b, tol)                                                        \
    do {                                                                             \
        ++g_checks;                                                                  \
        const double _va = (a), _vb = (b);                                           \
        if (std::abs(_va - _vb) > (tol)) {                                           \
            ++g_failures;                                                            \
            std::fprintf(stderr, "FAIL %s:%d: %s (=%g) !~ %s (=%g)\n",               \
                         __FILE__, __LINE__, #a, _va, #b, _vb);                      \
        }                                                                            \
    } while (0)

constexpr double kPi = 3.14159265358979323846;

// --- deterministic randomness ------------------------------------------------------

struct Lcg {
    std::uint32_t state;
    float Uniform() {
        state = state * 1664525u + 1013904223u;
        return (static_cast<float>(state >> 8) + 0.5f) / static_cast<float>(1u << 24); // (0, 1)
    }
    float Gauss() {
        const float u1 = Uniform(), u2 = Uniform();
        return std::sqrt(-2.0f * std::log(u1)) * std::cos(2.0f * static_cast<float>(kPi) * u2);
    }
};

// --- torus mesh in 32-triangle patches (units) ----------------------------------------

struct Scene {
    std::vector<Triangle> tris;
    std::vector<std::vector<Triangle>> unitTris;
    std::vector<BoundingBox> unitBoxes;
    std::vector<Vector3> unitCentroids;
    EnvelopeFrame frame;
};

Vector3 TorusPoint(double u, double v) {
    const double R = 1.0, r = 0.4;
    return { static_cast<float>((R + r * std::cos(v)) * std::cos(u)), static_cast<float>(r * std::sin(v)),
             static_cast<float>((R + r * std::cos(v)) * std::sin(u)) };
}

Scene MakeTorusScene() {
    constexpr int U = 64, V = 32, PU = 4, PV = 4; // 16 x 8 = 128 patches of 32 triangles
    Scene s;
    for (int pu = 0; pu < U / PU; ++pu) {
        for (int pv = 0; pv < V / PV; ++pv) {
            std::vector<Triangle> patch;
            for (int iu = pu * PU; iu < (pu + 1) * PU; ++iu) {
                for (int iv = pv * PV; iv < (pv + 1) * PV; ++iv) {
                    const double u0 = 2 * kPi * iu / U, u1 = 2 * kPi * (iu + 1) / U;
                    const double v0 = 2 * kPi * iv / V, v1 = 2 * kPi * (iv + 1) / V;
                    const Vector3 a = TorusPoint(u0, v0), b = TorusPoint(u1, v0);
                    const Vector3 c = TorusPoint(u1, v1), d = TorusPoint(u0, v1);
                    // Winding chosen so cross(v1 - v0, v2 - v0) points out of the tube.
                    patch.push_back({ a, d, c });
                    patch.push_back({ a, c, b });
                }
            }
            BoundingBox box{ { 1e9f, 1e9f, 1e9f }, { -1e9f, -1e9f, -1e9f } };
            Vector3 cen{ 0, 0, 0 };
            for (const Triangle& t : patch) {
                for (const Vector3& p : { t.v0, t.v1, t.v2 }) {
                    box.min = { std::min(box.min.x, p.x), std::min(box.min.y, p.y), std::min(box.min.z, p.z) };
                    box.max = { std::max(box.max.x, p.x), std::max(box.max.y, p.y), std::max(box.max.z, p.z) };
                    cen = { cen.x + p.x, cen.y + p.y, cen.z + p.z };
                }
                s.tris.push_back(t);
            }
            const float k = 1.0f / static_cast<float>(3 * patch.size());
            s.unitCentroids.push_back({ cen.x * k, cen.y * k, cen.z * k });
            s.unitBoxes.push_back(box);
            s.unitTris.push_back(std::move(patch));
        }
    }
    s.frame.center = { 0, 0, 0 };
    s.frame.radius = 1.4f;
    return s;
}

/// Median-split BVH over unit boxes; children of a node are a consecutive pair.
FlatBVH BuildUnitBvh(const std::vector<BoundingBox>& boxes, const std::vector<Vector3>& cents, std::uint16_t leaf) {
    FlatBVH bvh;
    bvh.primIndices.resize(boxes.size());
    std::iota(bvh.primIndices.begin(), bvh.primIndices.end(), 0u);
    bvh.nodes.reserve(boxes.size() * 2);
    bvh.nodes.push_back({});
    struct Item { std::uint32_t node, first, count; };
    std::vector<Item> work{ { 0u, 0u, static_cast<std::uint32_t>(boxes.size()) } };
    while (!work.empty()) {
        const Item it = work.back();
        work.pop_back();
        BoundingBox b{ { 1e9f, 1e9f, 1e9f }, { -1e9f, -1e9f, -1e9f } };
        for (std::uint32_t p = it.first; p < it.first + it.count; ++p) {
            const BoundingBox& u = boxes[bvh.primIndices[p]];
            b.min = { std::min(b.min.x, u.min.x), std::min(b.min.y, u.min.y), std::min(b.min.z, u.min.z) };
            b.max = { std::max(b.max.x, u.max.x), std::max(b.max.y, u.max.y), std::max(b.max.z, u.max.z) };
        }
        BvhNode& node = bvh.nodes[it.node];
        node.box = b;
        if (it.count <= leaf) {
            node.leftOrFirst = it.first;
            node.count = static_cast<std::uint16_t>(it.count);
            continue;
        }
        const Vector3 ext{ b.max.x - b.min.x, b.max.y - b.min.y, b.max.z - b.min.z };
        const int axis = (ext.x >= ext.y && ext.x >= ext.z) ? 0 : (ext.y >= ext.z ? 1 : 2);
        const auto key = [&](std::uint32_t u) {
            return axis == 0 ? cents[u].x : (axis == 1 ? cents[u].y : cents[u].z);
        };
        auto* first = bvh.primIndices.data() + it.first;
        std::nth_element(first, first + it.count / 2, first + it.count,
                         [&](std::uint32_t a, std::uint32_t c) { return key(a) < key(c) || (key(a) == key(c) && a < c); });
        const auto left = static_cast<std::uint32_t>(bvh.nodes.size());
        bvh.nodes[it.node].leftOrFirst = left;
        bvh.nodes[it.node].count = 0;
        bvh.nodes[it.node].axis = static_cast<std::uint8_t>(axis);
        bvh.nodes.push_back({});
        bvh.nodes.push_back({});
        work.push_back({ left, it.first, it.count / 2 });
        work.push_back({ left + 1u, it.first + it.count / 2, it.count - it.count / 2 });
    }
    return bvh;
}

/// Analytic field of the plan §4.3 form: a*eta + sum_k w_k cos(g_k.x + h_k.omega + phi_k).
struct AnalyticField {
    static constexpr int K = 8;
    std::array<Vector3, K> g{}, h{};
    std::array<float, K> phi{}, w{};
    float a = 1.0f;
    std::vector<Vector3> unitPoints; // normalised x~

    AnalyticField(const Scene& s, std::uint32_t seed) {
        Lcg rng{ seed };
        for (int k = 0; k < K; ++k) {
            g[k] = { rng.Gauss() / 0.6f, rng.Gauss() / 0.6f, rng.Gauss() / 0.6f };
            h[k] = { rng.Gauss() / 0.35f, rng.Gauss() / 0.35f, rng.Gauss() / 0.35f };
            phi[k] = 2.0f * static_cast<float>(kPi) * rng.Uniform();
            w[k] = 0.15f;
        }
        for (const Vector3& c : s.unitCentroids) {
            unitPoints.push_back({ (c.x - s.frame.center.x) / s.frame.radius, (c.y - s.frame.center.y) / s.frame.radius,
                                   (c.z - s.frame.center.z) / s.frame.radius });
        }
    }
    float Eval(std::size_t unit, Vector3 om) const {
        const Vector3 x = unitPoints[unit];
        float f = a * (x.x * om.x + x.y * om.y + x.z * om.z);
        for (int k = 0; k < K; ++k) {
            f += w[k] * std::cos(g[k].x * x.x + g[k].y * x.y + g[k].z * x.z + h[k].x * om.x + h[k].y * om.y +
                                 h[k].z * om.z + phi[k]);
        }
        return f;
    }
    UnitFieldFn Fn() const {
        return [this](Vector3 om, float, std::span<float> out) {
            for (std::size_t u = 0; u < out.size(); ++u) out[u] = Eval(u, om);
        };
    }
};

Frustum AllPassFrustum() {
    Frustum f{};
    for (auto& p : f.planes) p = { { 0.0f, 0.0f, 1.0f }, 1e6f };
    return f;
}

/// All-pass except one real plane x >= 0 (exercises the frustum path).
Frustum HalfSpaceFrustum() {
    Frustum f = AllPassFrustum();
    f.planes[0] = { { 1.0f, 0.0f, 0.0f }, 0.0f };
    return f;
}

Vector3 Eye(const EnvelopeFrame& fr, Vector3 om, float rho) {
    const float d = fr.radius * std::exp(rho);
    return { fr.center.x + d * om.x, fr.center.y + d * om.y, fr.center.z + d * om.z };
}

// --- reference SH via associated Legendre polynomials (double) -----------------------

double Factorial(int n) { double f = 1; for (int i = 2; i <= n; ++i) f *= i; return f; }

double LegendreP(int l, int m, double x) { // no Condon-Shortley phase
    double pmm = 1.0;
    if (m > 0) {
        const double s = std::sqrt((1.0 - x) * (1.0 + x));
        double fact = 1.0;
        for (int i = 1; i <= m; ++i) { pmm *= fact * s; fact += 2.0; }
    }
    if (l == m) return pmm;
    double pmmp1 = x * (2 * m + 1) * pmm;
    if (l == m + 1) return pmmp1;
    double pll = 0;
    for (int ll = m + 2; ll <= l; ++ll) {
        pll = ((2 * ll - 1) * x * pmmp1 - (ll + m - 1) * pmm) / (ll - m);
        pmm = pmmp1;
        pmmp1 = pll;
    }
    return pll;
}

double RefSh(int l, int m, Vector3 d) {
    const double n = std::sqrt(double(d.x) * d.x + double(d.y) * d.y + double(d.z) * d.z);
    const double theta = std::acos(std::clamp(static_cast<double>(d.z) / n, -1.0, 1.0));
    const double phi = std::atan2(static_cast<double>(d.y), static_cast<double>(d.x));
    const int am = std::abs(m);
    const double K = std::sqrt((2 * l + 1) / (4 * kPi) * Factorial(l - am) / Factorial(l + am));
    const double P = LegendreP(l, am, std::cos(theta));
    if (m == 0) return K * P;
    if (m > 0) return std::sqrt(2.0) * K * std::cos(m * phi) * P;
    return std::sqrt(2.0) * K * std::sin(am * phi) * P;
}

// --- tests -----------------------------------------------------------------------------

void TestCrcKnownVector() {
    const char* s = "123456789";
    const auto* p = reinterpret_cast<const std::uint8_t*>(s);
    CHECK(EnvelopeCrc32(std::span<const std::uint8_t>(p, 9)) == 0xCBF43926u);
}

void TestIcosphereCounts() {
    const std::uint32_t expected[] = { 12, 42, 162, 642, 2562, 10242 };
    for (std::uint32_t l = 0; l <= 5; ++l) {
        const auto dirs = IcosphereDirections(l);
        CHECK(dirs.size() == expected[l]);
        double worst = 0;
        for (const Vector3& d : dirs) worst = std::max(worst, std::abs(std::sqrt(d.x * d.x + d.y * d.y + d.z * d.z) - 1.0));
        CHECK(worst < 1e-6);
    }
    const auto d2 = IcosphereDirections(2);
    float minDist = 1e9f;
    for (std::size_t i = 0; i < d2.size(); ++i) {
        for (std::size_t j = i + 1; j < d2.size(); ++j) {
            const float dx = d2[i].x - d2[j].x, dy = d2[i].y - d2[j].y, dz = d2[i].z - d2[j].z;
            minDist = std::min(minDist, std::sqrt(dx * dx + dy * dy + dz * dz));
        }
    }
    CHECK(minDist > 0.1f); // no duplicated vertices
    // Full sphere, not a hemisphere: antipodes are present.
    CHECK(std::any_of(d2.begin(), d2.end(), [](Vector3 v) { return v.y > 0.99f; }));
    CHECK(std::any_of(d2.begin(), d2.end(), [](Vector3 v) { return v.y < -0.99f; }));
}

void TestShBasisMatchesLegendreReference() {
    std::vector<Vector3> dirs = IcosphereDirections(2);
    Lcg rng{ 7u };
    for (int i = 0; i < 1000; ++i) {
        Vector3 v{ rng.Gauss(), rng.Gauss(), rng.Gauss() };
        const float n = std::sqrt(v.x * v.x + v.y * v.y + v.z * v.z);
        dirs.push_back({ v.x / n, v.y / n, v.z / n });
    }
    // (a) The formulas: double instantiation vs the independent Legendre reference.
    // (b) The runtime float path vs the double path on the same inputs = float32 rounding only.
    double worstFormula = 0, worstFloat = 0;
    ShBasis16 b{};
    std::array<double, kEnvelopeShCount> bd{};
    for (const Vector3& d : dirs) {
        const double n = std::sqrt(double(d.x) * d.x + double(d.y) * d.y + double(d.z) * d.z);
        ShBasisT<double>(d.x / n, d.y / n, d.z / n, bd);
        ShBasis(d, b);
        std::array<double, kEnvelopeShCount> braw{};
        ShBasisT<double>(d.x, d.y, d.z, braw);
        for (int l = 0; l <= 3; ++l) {
            for (int m = -l; m <= l; ++m) {
                const auto k = static_cast<std::size_t>(l * l + l + m);
                worstFormula = std::max(worstFormula, std::abs(bd[k] - RefSh(l, m, d)));
                worstFloat = std::max(worstFloat, std::abs(double(b[k]) - braw[k]));
            }
        }
    }
    std::printf("  SH basis: double formulas vs Legendre reference max |diff| = %.3g; float runtime vs double "
                "max |diff| = %.3g (%zu directions)\n", worstFormula, worstFloat, dirs.size());
    CHECK(worstFormula <= 1e-12);
    CHECK(worstFloat <= 1e-6);
}

void TestShOrthonormalByQuadrature() {
    // Gauss-Legendre (4 nodes, exact to degree 7) in z x uniform phi (16 points,
    // exact to trig degree 15): exact for every product of two order-3 SH.
    const double zs[4] = { -0.8611363115940526, -0.3399810435848563, 0.3399810435848563, 0.8611363115940526 };
    const double ws[4] = { 0.3478548451374538, 0.6521451548625461, 0.6521451548625461, 0.3478548451374538 };
    constexpr int nPhi = 16;
    std::array<double, 256> gram{};
    std::array<double, kEnvelopeShCount> bd{};
    ShBasis16 bf{};
    std::array<double, 256> gramF{};
    for (int i = 0; i < 4; ++i) {
        const double s = std::sqrt(1.0 - zs[i] * zs[i]);
        for (int j = 0; j < nPhi; ++j) {
            const double phi = 2.0 * kPi * j / nPhi;
            const double x = s * std::cos(phi), y = s * std::sin(phi);
            ShBasisT<double>(x, y, zs[i], bd);
            ShBasis({ static_cast<float>(x), static_cast<float>(y), static_cast<float>(zs[i]) }, bf);
            const double w = ws[i] * 2.0 * kPi / nPhi;
            for (std::size_t a = 0; a < 16; ++a) {
                for (std::size_t c = 0; c < 16; ++c) {
                    gram[a * 16 + c] += w * bd[a] * bd[c];
                    gramF[a * 16 + c] += w * double(bf[a]) * bf[c];
                }
            }
        }
    }
    double worst = 0, worstF = 0;
    for (std::size_t a = 0; a < 16; ++a) {
        for (std::size_t c = 0; c < 16; ++c) {
            worst = std::max(worst, std::abs(gram[a * 16 + c] - (a == c ? 1.0 : 0.0)));
            worstF = std::max(worstF, std::abs(gramF[a * 16 + c] - (a == c ? 1.0 : 0.0)));
        }
    }
    std::printf("  SH orthonormality (exact quadrature): double max |G - I| = %.3g, float %.3g\n", worst, worstF);
    CHECK(worst <= 1e-12);
    CHECK(worstF <= 1e-6);
}

void TestUnitEnvelopeRecoversShField() {
    // A unit field that IS an order-3 SH function: the LS fit recovers it and eps ~ 0.
    const Scene s = MakeTorusScene();
    const FlatBVH bvh = BuildUnitBvh(s.unitBoxes, s.unitCentroids, 2);
    std::vector<ShBasis16> coeffs(s.unitBoxes.size());
    Lcg rng{ 11u };
    for (auto& c : coeffs) for (float& v : c) v = rng.Gauss();
    const UnitFieldFn fn = [&](Vector3 om, float, std::span<float> out) {
        ShBasis16 b{};
        ShBasis(om, b);
        for (std::size_t u = 0; u < out.size(); ++u) {
            float f = 0;
            for (std::size_t k = 0; k < 16; ++k) f += coeffs[u][k] * b[k];
            out[u] = f;
        }
    };
    EnvelopeBakeConfig cfg;
    cfg.bakeLevel = 3;
    cfg.heldOutLevel = 4;
    const EnvelopeSet set = BakeEnvelopes(bvh, static_cast<std::uint32_t>(coeffs.size()), fn, cfg);
    double worstCoeff = 0, worstEps = 0;
    for (std::uint32_t u = 0; u < set.unitCount; ++u) {
        for (std::size_t k = 0; k < 16; ++k) worstCoeff = std::max(worstCoeff, std::abs(double(set.Unit(0, u).sh[k]) - coeffs[u][k]));
        worstEps = std::max(worstEps, double(set.Unit(0, u).eps));
    }
    CHECK(worstCoeff < 1e-4);
    CHECK(worstEps < 1e-4);
}

struct BakedScene {
    Scene scene;
    FlatBVH bvh;
    AnalyticField field;
    EnvelopeSet set;
    std::vector<EnvelopeBandReport> reports;
};

BakedScene MakeBaked(float rho) {
    Scene s = MakeTorusScene();
    FlatBVH bvh = BuildUnitBvh(s.unitBoxes, s.unitCentroids, 2);
    AnalyticField field(s, 2026u);
    EnvelopeBakeConfig cfg; // level 4 bake, level 5 held out (plan §4.8)
    cfg.bandRho = { rho };
    std::vector<EnvelopeBandReport> reps;
    EnvelopeSet set = BakeEnvelopes(bvh, static_cast<std::uint32_t>(s.unitBoxes.size()), field.Fn(), cfg, &reps);
    return { std::move(s), std::move(bvh), std::move(field), std::move(set), std::move(reps) };
}

/// Recomputes slot maxima independently of the module (recursive, straightforward).
float SubtreeMax(const FlatBVH& bvh, std::uint32_t node, const std::vector<float>& unitF) {
    const BvhNode& n = bvh.nodes[node];
    if (n.count != 0) {
        float m = -std::numeric_limits<float>::infinity();
        for (std::uint32_t p = n.leftOrFirst; p < n.leftOrFirst + n.count; ++p) m = std::max(m, unitF[bvh.primIndices[p]]);
        return m;
    }
    return std::max(SubtreeMax(bvh, n.leftOrFirst, unitF), SubtreeMax(bvh, n.leftOrFirst + 1u, unitF));
}

void TestUpperBoundExactOnBakeDirectionsAndParents(const BakedScene& b) {
    CHECK(ValidateFlatBVH(b.bvh, static_cast<std::uint32_t>(b.scene.unitBoxes.size())));
    CHECK(b.reports.size() == 1);
    CHECK(b.reports[0].bakeViolations == 0);
    const auto dirs = IcosphereDirections(4);
    std::vector<float> unitF(b.set.unitCount);
    std::uint64_t viol = 0, parentViol = 0, pairs = 0;
    ShBasis16 basis{};
    for (const Vector3& d : dirs) {
        for (std::uint32_t u = 0; u < b.set.unitCount; ++u) unitF[u] = b.field.Eval(u, d);
        ShBasis(d, basis);
        for (std::uint32_t u = 0; u < b.set.unitCount; ++u) {
            ++pairs;
            if (EnvelopeUpper(b.set.Unit(0, u), basis) < unitF[u]) ++viol;
        }
        for (std::uint32_t n = 0; n < b.set.nodeCount; ++n) {
            const float upper = EnvelopeUpper(b.set.Node(0, n), basis);
            ++pairs;
            if (upper < SubtreeMax(b.bvh, n, unitF)) ++viol;
            const BvhNode& node = b.bvh.nodes[n];
            if (node.count == 0) {
                // A parent's envelope bounds both children's maxima (and so every unit below).
                if (upper < SubtreeMax(b.bvh, node.leftOrFirst, unitF)) ++parentViol;
                if (upper < SubtreeMax(b.bvh, node.leftOrFirst + 1u, unitF)) ++parentViol;
            } else {
                for (std::uint32_t p = node.leftOrFirst; p < node.leftOrFirst + node.count; ++p) {
                    if (upper < unitF[b.bvh.primIndices[p]]) ++parentViol;
                }
            }
        }
    }
    std::printf("  bake-direction bound: %llu pairs, %llu violations, %llu parent violations\n",
                static_cast<unsigned long long>(pairs), static_cast<unsigned long long>(viol),
                static_cast<unsigned long long>(parentViol));
    CHECK(viol == 0);
    CHECK(parentViol == 0);
}

void TestQueryConservativeAndFrustumParity(const BakedScene& b) {
    const DirectionalVisibilityEnvelope env(b.bvh, b.scene.unitBoxes, b.set, b.scene.frame);
    const auto dirs = IcosphereDirections(4);
    std::vector<std::uint32_t> out(b.set.unitCount);
    std::uint32_t count = 0;
    CullQueryStats st;
    int missing = 0, extraBeyondUnitRule = 0, parityFail = 0;
    for (const Frustum& fr : { AllPassFrustum(), HalfSpaceFrustum() }) {
        for (std::size_t i = 0; i < dirs.size(); i += 7) {
            const Vector3 eye = Eye(b.scene.frame, dirs[i], b.set.bandRho[0]);
            for (const float tau : { -0.2f, 0.0f, 0.3f }) {
                env.Query(fr, eye, tau, out, count, st);
                const std::set<std::uint32_t> got(out.begin(), out.begin() + count);
                ShBasis16 basis{};
                ShBasis(dirs[i], basis);
                for (std::uint32_t u = 0; u < b.set.unitCount; ++u) {
                    const bool inF = fr.Intersects(b.scene.unitBoxes[u]);
                    const bool trueFront = b.field.Eval(u, dirs[i]) >= tau;
                    if (inF && trueFront && !got.count(u)) ++missing;            // conservative at bake dirs
                    if (got.count(u) && !(inF && env.UnitUpper(u, 0, basis) >= tau)) ++extraBeyondUnitRule;
                }
            }
            // tau = -inf: the result is exactly the BruteForce-style frustum set over unit boxes.
            env.Query(fr, eye, -std::numeric_limits<float>::infinity(), out, count, st);
            std::set<std::uint32_t> got(out.begin(), out.begin() + count);
            for (std::uint32_t u = 0; u < b.set.unitCount; ++u) {
                if (fr.Intersects(b.scene.unitBoxes[u]) != (got.count(u) != 0)) ++parityFail;
            }
            CHECK(!st.truncated);
        }
    }
    CHECK(missing == 0);
    CHECK(extraBeyondUnitRule == 0);
    CHECK(parityFail == 0);
}

void TestQueryNoAlloc(const BakedScene& b) {
    const DirectionalVisibilityEnvelope env(b.bvh, b.scene.unitBoxes, b.set, b.scene.frame);
    std::vector<std::uint32_t> out(b.set.unitCount);
    std::uint32_t count = 0;
    CullQueryStats st;
    const Frustum fr = HalfSpaceFrustum();
    const Vector3 eye = Eye(b.scene.frame, { 0.0f, 0.6f, 0.8f }, b.set.bandRho[0]);
    env.Query(fr, eye, 0.0f, out, count, st); // warm
    NOSP_EXPECT_NO_ALLOC(env.Query(fr, eye, 0.0f, out, count, st));
    ShBasis16 basis{};
    NOSP_EXPECT_NO_ALLOC(ShBasis({ 0.0f, 1.0f, 0.0f }, basis));
    float sink = 0.0f;
    NOSP_EXPECT_NO_ALLOC(sink += env.UnitUpper(0, 0, basis));
    CHECK(std::isfinite(sink));
    // A too-small output span truncates and says so, without writing past it.
    std::vector<std::uint32_t> tiny(2);
    env.Query(AllPassFrustum(), eye, -1e30f, tiny, count, st);
    CHECK(count == 2);
    CHECK(st.truncated);
    CHECK(st.unitsOut == count);
    CHECK(st.subtreesAccepted == 0 && st.unitsAcceptedInternal == 0); // U4 has no accept rule
}

void TestFileRoundTripAndRefusals(const BakedScene& b) {
    EnvelopeSet set = b.set;
    set.provenance.fieldOnnxCrc32 = 0xA1B2C3D4u;
    set.provenance.meshSha256 = "deadbeef";
    const std::vector<std::uint8_t> bytes = SerializeEnvelopeSet(set);
    EnvelopeSet back;
    CHECK(DeserializeEnvelopeSet(bytes, 0xA1B2C3D4u, back) == EnvelopeFileError::None);
    CHECK(back.unitCount == set.unitCount && back.nodeCount == set.nodeCount);
    CHECK(back.bandRho == set.bandRho);
    CHECK(back.provenance.meshSha256 == "deadbeef");
    CHECK(back.provenance.bakeLevel == 4 && back.provenance.heldOutLevel == 5);
    CHECK(back.envelopes.size() == set.envelopes.size() &&
          std::memcmp(back.envelopes.data(), set.envelopes.data(), set.envelopes.size() * sizeof(NodeEnvelope)) == 0);
    CHECK(SerializeEnvelopeSet(back) == bytes); // byte-identical re-serialisation

    EnvelopeSet dummy;
    CHECK(DeserializeEnvelopeSet(bytes, 0x12345678u, dummy) == EnvelopeFileError::FieldCrcMismatch);
    std::vector<std::uint8_t> corrupt = bytes;
    corrupt[corrupt.size() / 2] ^= 0x01u;
    CHECK(DeserializeEnvelopeSet(corrupt, 0xA1B2C3D4u, dummy) == EnvelopeFileError::CrcMismatch);
    std::vector<std::uint8_t> badMagic = bytes;
    badMagic[0] = 'X';
    CHECK(DeserializeEnvelopeSet(badMagic, 0xA1B2C3D4u, dummy) == EnvelopeFileError::BadMagic);
    CHECK(DeserializeEnvelopeSet(std::span<const std::uint8_t>(bytes.data(), 10), 0xA1B2C3D4u, dummy) ==
          EnvelopeFileError::Truncated);

    const auto path = std::filesystem::temp_directory_path() / "nosp_test_envelope.nospenv";
    CHECK(WriteEnvelopeFile(path, set) == EnvelopeFileError::None);
    EnvelopeSet fromFile;
    CHECK(ReadEnvelopeFile(path, 0xA1B2C3D4u, fromFile) == EnvelopeFileError::None);
    CHECK(SerializeEnvelopeSet(fromFile) == bytes);
    std::error_code ec;
    std::filesystem::remove(path, ec);
}

void TestNormalConeIsConservative(const Scene& s) {
    std::vector<NormalCone> cones;
    for (const auto& patch : s.unitTris) cones.push_back(ComputeNormalCone(patch));
    std::uint64_t culled = 0, tested = 0, unsafe = 0, validCones = 0;
    for (const NormalCone& c : cones) validCones += c.valid ? 1u : 0u;
    for (const float dist : { 1.15f, 1.6f, 4.2f }) {
        for (const Vector3& d : IcosphereDirections(3)) {
            const Vector3 eye{ dist * s.frame.radius * d.x, dist * s.frame.radius * d.y, dist * s.frame.radius * d.z };
            for (std::size_t u = 0; u < cones.size(); ++u) {
                ++tested;
                if (!NormalConeBackfacing(cones[u], eye)) continue;
                ++culled;
                for (const Triangle& t : s.unitTris[u]) {
                    const Vector3 e1{ t.v1.x - t.v0.x, t.v1.y - t.v0.y, t.v1.z - t.v0.z };
                    const Vector3 e2{ t.v2.x - t.v0.x, t.v2.y - t.v0.y, t.v2.z - t.v0.z };
                    const Vector3 n{ e1.y * e2.z - e1.z * e2.y, e1.z * e2.x - e1.x * e2.z, e1.x * e2.y - e1.y * e2.x };
                    const double facing = double(n.x) * (eye.x - t.v0.x) + double(n.y) * (eye.y - t.v0.y) +
                                          double(n.z) * (eye.z - t.v0.z);
                    if (facing > 0.0) ++unsafe;
                }
            }
        }
    }
    std::printf("  normal cone: %llu/%zu valid cones, culled %llu of %llu (unit, eye) pairs, unsafe triangles %llu\n",
                static_cast<unsigned long long>(validCones), cones.size(), static_cast<unsigned long long>(culled),
                static_cast<unsigned long long>(tested), static_cast<unsigned long long>(unsafe));
    CHECK(validCones > 0);
    CHECK(culled > 0);
    CHECK(unsafe == 0);
}

void SmokeReport(const BakedScene& b) {
    const EnvelopeBandReport& r = b.reports[0];
    std::printf("SMOKE analytic field (plan §4.3 form, D=8, seed 2026), torus 128 units / %u nodes, rho=%.3f\n",
                b.set.nodeCount, r.rho);
    std::printf("SMOKE bake level 4: %llu pairs, %llu violations; held-out level 5: %llu pairs, %llu violations "
                "(rate %.4f %%), max violation %.4g\n",
                static_cast<unsigned long long>(r.bakePairs), static_cast<unsigned long long>(r.bakeViolations),
                static_cast<unsigned long long>(r.heldOutPairs), static_cast<unsigned long long>(r.heldOutViolations),
                100.0 * double(r.heldOutViolations) / double(r.heldOutPairs), double(r.heldOutMaxViolation));
    std::printf("SMOKE eps mean %.4f max %.4f, fit RMS mean %.4f\n", r.meanEps, r.maxEps, r.meanFitRms);

    const DirectionalVisibilityEnvelope env(b.bvh, b.scene.unitBoxes, b.set, b.scene.frame);
    std::vector<std::uint32_t> out(b.set.unitCount);
    std::uint32_t count = 0;
    CullQueryStats st;
    std::uint64_t prunedInternal = 0, prunedTotal = 0, outTotal = 0, trueFront = 0, missedHeld = 0, evals = 0;
    std::uint64_t coneCulled = 0, coneAndEnvelope = 0, envelopeCulled = 0;
    std::vector<NormalCone> cones;
    for (const auto& patch : b.scene.unitTris) cones.push_back(ComputeNormalCone(patch));
    const auto dirs = IcosphereDirections(5);
    std::uint64_t queries = 0;
    for (std::size_t i = 0; i < dirs.size(); i += 4) {
        const Vector3 eye = Eye(b.scene.frame, dirs[i], b.set.bandRho[0]);
        env.Query(AllPassFrustum(), eye, 0.0f, out, count, st);
        ++queries;
        prunedInternal += st.unitsPrunedInternal;
        prunedTotal += st.unitsPrunedInternal + st.unitsPrunedLeaf + st.unitsPrunedAtUnit;
        outTotal += count;
        evals += std::uint64_t(st.nodeEvals) + st.unitEvals;
        std::vector<char> kept(b.set.unitCount, 0);
        for (std::uint32_t k = 0; k < count; ++k) kept[out[k]] = 1;
        for (std::uint32_t u = 0; u < b.set.unitCount; ++u) {
            const bool front = b.field.Eval(u, dirs[i]) >= 0.0f;
            trueFront += front ? 1u : 0u;
            if (front && !kept[u]) ++missedHeld;
            const bool cone = NormalConeBackfacing(cones[u], eye);
            coneCulled += cone ? 1u : 0u;
            envelopeCulled += kept[u] ? 0u : 1u;
            coneAndEnvelope += (cone && !kept[u]) ? 1u : 0u;
        }
    }
    std::printf("SMOKE query at tau=0 over %llu level-5 eyes: pruned at internal nodes %.1f %% of pruned units; "
                "kept/true-front %.4f; true-front units dropped (held-out dirs) %.4f %%; envelope evals/query %.1f\n",
                static_cast<unsigned long long>(queries), 100.0 * double(prunedInternal) / double(std::max<std::uint64_t>(prunedTotal, 1)),
                double(outTotal) / double(std::max<std::uint64_t>(trueFront, 1)),
                100.0 * double(missedHeld) / double(std::max<std::uint64_t>(trueFront, 1)), double(evals) / double(queries));
    std::printf("SMOKE culled units: envelope %llu, normal cone %llu, both %llu (analytic field; not a visibility comparison)\n",
                static_cast<unsigned long long>(envelopeCulled), static_cast<unsigned long long>(coneCulled),
                static_cast<unsigned long long>(coneAndEnvelope));
    CHECK(prunedTotal > 0);
}

} // namespace

int main() {
    nosp::test::WarmUpAllocator();
    nosp::test::ResetAllocCounters();

    TestCrcKnownVector();
    TestIcosphereCounts();
    TestShBasisMatchesLegendreReference();
    TestShOrthonormalByQuadrature();
    TestUnitEnvelopeRecoversShField();
    const BakedScene baked = MakeBaked(std::log(3.0f));
    TestUpperBoundExactOnBakeDirectionsAndParents(baked);
    TestQueryConservativeAndFrustumParity(baked);
    TestQueryNoAlloc(baked);
    TestFileRoundTripAndRefusals(baked);
    TestNormalConeIsConservative(baked.scene);
    SmokeReport(baked);

    std::printf("%d/%d checks passed\n", g_checks - g_failures, g_checks);
    const int allocFailures = nosp::test::GetFailureCount();
    return (g_failures == 0 && allocFailures == 0) ? 0 : 1;
}
