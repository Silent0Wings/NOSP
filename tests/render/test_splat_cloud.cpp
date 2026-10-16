// Tests for nosp::render::SplatCloud and the deterministic mesh -> splat
// builder (plan .ignore/implementation/plan_gaussian_splat_view_culling.md,
// Stage 1 Item 1, Stage 2 Item 1, Stage 3 row test_splat_cloud).
// Self-contained harness. The bunny-dependent checks SKIP when the canonical
// asset is absent; the synthetic checks always run.

#include "nosp/render/MeshAsset.hpp"
#include "nosp/render/SplatCloud.hpp"

#include <algorithm>
#include <array>
#include <cmath>
#include <cstddef>
#include <cstdint>
#include <cstdio>
#include <random>
#include <vector>

using namespace nosp::render;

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

/// Absolute tolerance for float-stored covariance entries (scales 1e-3..1e-1).
constexpr double kCovTol = 1e-6;

Vector3 V(float x, float y, float z) {
    return Vector3{ x, y, z };
}

nosp::spatial::Triangle MakeTri(const Vector3& a, const Vector3& b, const Vector3& c) {
    nosp::spatial::Triangle t{};
    t.v0 = a;
    t.v1 = b;
    t.v2 = c;
    return t;
}

void ExpandBounds(BoundingBox& box, bool& seen, const Vector3& v) {
    if (!seen) {
        box.min = v;
        box.max = v;
        seen = true;
        return;
    }
    box.min.x = std::min(box.min.x, v.x);
    box.min.y = std::min(box.min.y, v.y);
    box.min.z = std::min(box.min.z, v.z);
    box.max.x = std::max(box.max.x, v.x);
    box.max.y = std::max(box.max.y, v.y);
    box.max.z = std::max(box.max.z, v.z);
}

/// Hand-built mesh with the bounds the real loader would fill.
MeshData MakeMesh(const std::vector<nosp::spatial::Triangle>& tris) {
    MeshData mesh;
    mesh.triangles = tris;
    bool seen = false;
    for (const nosp::spatial::Triangle& t : tris) {
        ExpandBounds(mesh.bounds, seen, t.v0);
        ExpandBounds(mesh.bounds, seen, t.v1);
        ExpandBounds(mesh.bounds, seen, t.v2);
    }
    return mesh;
}

/// Two-triangle unit square in the XZ plane (areas 0.5 each).
MeshData MakeSquareMesh() {
    return MakeMesh({
        MakeTri(V(0.0f, 0.0f, 0.0f), V(1.0f, 0.0f, 0.0f), V(0.0f, 0.0f, 1.0f)),
        MakeTri(V(1.0f, 0.0f, 0.0f), V(1.0f, 0.0f, 1.0f), V(0.0f, 0.0f, 1.0f)),
    });
}

bool IsZeroBox(const BoundingBox& b) {
    return b.min.x == 0.0f && b.min.y == 0.0f && b.min.z == 0.0f &&
           b.max.x == 0.0f && b.max.y == 0.0f && b.max.z == 0.0f;
}

/// Independent triangle area, same formula as the builder (0.5 |e1 x e2|).
double RefArea(const nosp::spatial::Triangle& t) {
    const double e1x = static_cast<double>(t.v1.x) - static_cast<double>(t.v0.x);
    const double e1y = static_cast<double>(t.v1.y) - static_cast<double>(t.v0.y);
    const double e1z = static_cast<double>(t.v1.z) - static_cast<double>(t.v0.z);
    const double e2x = static_cast<double>(t.v2.x) - static_cast<double>(t.v0.x);
    const double e2y = static_cast<double>(t.v2.y) - static_cast<double>(t.v0.y);
    const double e2z = static_cast<double>(t.v2.z) - static_cast<double>(t.v0.z);
    const double cx = e1y * e2z - e1z * e2y;
    const double cy = e1z * e2x - e1x * e2z;
    const double cz = e1x * e2y - e1y * e2x;
    return 0.5 * std::sqrt(cx * cx + cy * cy + cz * cz);
}

/// Expected splat count: sum over non-degenerate triangles of max(1, lround(area * density)).
std::size_t RefCount(const MeshData& mesh, float density) {
    std::size_t total = 0;
    for (const nosp::spatial::Triangle& t : mesh.triangles) {
        const double a = RefArea(t);
        if (!(a > 0.0)) continue;
        const long long k = std::llround(a * static_cast<double>(density));
        total += (k > 1) ? static_cast<std::size_t>(k) : std::size_t{ 1 };
    }
    return total;
}

/// Reference covariance R S S^T R^T, built in double from the quaternion with
/// the standard formula. Written as M = R S and Sigma = M M^T, so it does not
/// share the builder's arithmetic order. Output order: xx, xy, xz, yy, yz, zz.
std::array<double, 6> RefCovariance(const Quaternion& q, const Vector3& s) {
    double x = q.x;
    double y = q.y;
    double z = q.z;
    double w = q.w;
    const double n = std::sqrt(x * x + y * y + z * z + w * w);
    x /= n;
    y /= n;
    z /= n;
    w /= n;

    const double R[3][3] = {
        { 1.0 - 2.0 * (y * y + z * z), 2.0 * (x * y - z * w), 2.0 * (x * z + y * w) },
        { 2.0 * (x * y + z * w), 1.0 - 2.0 * (x * x + z * z), 2.0 * (y * z - x * w) },
        { 2.0 * (x * z - y * w), 2.0 * (y * z + x * w), 1.0 - 2.0 * (x * x + y * y) }
    };
    const double S[3] = { static_cast<double>(s.x), static_cast<double>(s.y), static_cast<double>(s.z) };

    double M[3][3];
    for (int i = 0; i < 3; ++i) {
        for (int k = 0; k < 3; ++k) {
            M[i][k] = R[i][k] * S[k];
        }
    }

    std::array<double, 6> out{};
    const int pairs[6][2] = { { 0, 0 }, { 0, 1 }, { 0, 2 }, { 1, 1 }, { 1, 2 }, { 2, 2 } };
    for (int p = 0; p < 6; ++p) {
        const int i = pairs[p][0];
        const int j = pairs[p][1];
        double acc = 0.0;
        for (int k = 0; k < 3; ++k) {
            acc += M[i][k] * M[j][k];
        }
        out[static_cast<std::size_t>(p)] = acc;
    }
    return out;
}

/// Random cloud with unit quaternions and per-axis scales in [0.001, 0.1].
SplatCloud MakeRandomCloud(std::size_t n, std::uint32_t seed) {
    std::mt19937 rng(seed);
    std::normal_distribution<double> gauss(0.0, 1.0);
    std::uniform_real_distribution<double> scaleDist(0.001, 0.1);

    SplatCloud cloud;
    cloud.Resize(n);
    for (std::size_t i = 0; i < n; ++i) {
        double q[4];
        double norm = 0.0;
        for (double& c : q) {
            c = gauss(rng);
            norm += c * c;
        }
        norm = std::sqrt(norm);
        cloud.rotation[i] = Quaternion{ static_cast<float>(q[0] / norm), static_cast<float>(q[1] / norm),
                                        static_cast<float>(q[2] / norm), static_cast<float>(q[3] / norm) };
        cloud.scale[i] = V(static_cast<float>(scaleDist(rng)), static_cast<float>(scaleDist(rng)),
                           static_cast<float>(scaleDist(rng)));
        cloud.mean[i] = V(0.0f, 0.0f, 0.0f);
        cloud.opacity[i] = 0.5f;
        cloud.rgb[i] = V(0.5f, 0.5f, 0.5f);
    }
    ComputeCovariances(cloud);
    return cloud;
}

/// True when \p inner lies inside \p outer, allowing \p eps slack.
bool ContainsBox(const BoundingBox& outer, const BoundingBox& inner, float eps) {
    return inner.min.x >= outer.min.x - eps && inner.min.y >= outer.min.y - eps &&
           inner.min.z >= outer.min.z - eps && inner.max.x <= outer.max.x + eps &&
           inner.max.y <= outer.max.y + eps && inner.max.z <= outer.max.z + eps;
}

bool ContainsPoint(const BoundingBox& box, const Vector3& p, float eps) {
    return p.x >= box.min.x - eps && p.y >= box.min.y - eps && p.z >= box.min.z - eps &&
           p.x <= box.max.x + eps && p.y <= box.max.y + eps && p.z <= box.max.z + eps;
}

/// Every rotation has unit length, and every covariance is symmetric positive
/// definite (leading principal minors > 0 on the double-converted 3x3).
void CheckRotationsAndCovariances(const SplatCloud& cloud) {
    double maxLenDev = 0.0;
    std::size_t notSpd = 0;
    std::size_t asymmetric = 0;
    for (std::size_t i = 0; i < cloud.Size(); ++i) {
        const Quaternion& q = cloud.rotation[i];
        const double len = std::sqrt(static_cast<double>(q.x) * q.x + static_cast<double>(q.y) * q.y +
                                     static_cast<double>(q.z) * q.z + static_cast<double>(q.w) * q.w);
        maxLenDev = std::max(maxLenDev, std::abs(len - 1.0));

        const std::array<float, 9> sf = SplatCovariance(cloud, i);
        std::array<double, 9> a{};
        for (std::size_t k = 0; k < 9; ++k) a[k] = static_cast<double>(sf[k]);
        if (a[1] != a[3] || a[2] != a[6] || a[5] != a[7]) ++asymmetric;

        const double m1 = a[0];
        const double m2 = a[0] * a[4] - a[1] * a[3];
        const double m3 = a[0] * (a[4] * a[8] - a[5] * a[7]) -
                          a[1] * (a[3] * a[8] - a[5] * a[6]) +
                          a[2] * (a[3] * a[7] - a[4] * a[6]);
        if (!(m1 > 0.0 && m2 > 0.0 && m3 > 0.0)) ++notSpd;
    }
    CHECK_NEAR(maxLenDev, 0.0, 1e-5);
    CHECK(asymmetric == 0);
    CHECK(notSpd == 0);
}

/// Bounds contain every splat's 3-sigma AABB and its mean, and are the exact union.
void CheckBoundsContainAabbs(const SplatCloud& cloud) {
    constexpr float kEps = 1e-6f;
    std::size_t outside = 0;
    std::size_t misplacedMean = 0;
    BoundingBox unionBox = cloud.bounds;
    bool exactUnion = cloud.Size() > 0;
    for (std::size_t i = 0; i < cloud.Size(); ++i) {
        const BoundingBox box = SplatAabb(cloud, i);
        if (!ContainsBox(cloud.bounds, box, kEps)) ++outside;
        if (!ContainsPoint(box, cloud.mean[i], kEps)) ++misplacedMean;
        if (i == 0) {
            unionBox = box;
        } else {
            unionBox.min.x = std::min(unionBox.min.x, box.min.x);
            unionBox.min.y = std::min(unionBox.min.y, box.min.y);
            unionBox.min.z = std::min(unionBox.min.z, box.min.z);
            unionBox.max.x = std::max(unionBox.max.x, box.max.x);
            unionBox.max.y = std::max(unionBox.max.y, box.max.y);
            unionBox.max.z = std::max(unionBox.max.z, box.max.z);
        }
    }
    CHECK(outside == 0);
    CHECK(misplacedMean == 0);
    if (exactUnion) {
        CHECK(unionBox.min.x == cloud.bounds.min.x && unionBox.min.y == cloud.bounds.min.y &&
              unionBox.min.z == cloud.bounds.min.z && unionBox.max.x == cloud.bounds.max.x &&
              unionBox.max.y == cloud.bounds.max.y && unionBox.max.z == cloud.bounds.max.z);
    }
}

// ---------------------------------------------------------------------------
// Synthetic tests (always run)
// ---------------------------------------------------------------------------

void TestEmptyInputs() {
    std::printf("Testing empty inputs...\n");
    MeshSplatParams p;
    p.splatsPerUnitArea = 10.0f;
    const SplatCloud fromEmptyMesh = BuildSplatsFromMesh(MeshData{}, p);
    CHECK(fromEmptyMesh.Size() == 0);
    CHECK(fromEmptyMesh.cov3.empty());
    CHECK(IsZeroBox(fromEmptyMesh.bounds));

    MeshSplatParams zero;
    zero.splatsPerUnitArea = 0.0f;
    const SplatCloud zeroDensity = BuildSplatsFromMesh(MakeSquareMesh(), zero);
    CHECK(zeroDensity.Size() == 0);
    CHECK(IsZeroBox(zeroDensity.bounds));

    CHECK(DensityForSplatCount(MeshData{}, 1000) == 0.0f);
    CHECK(MeshSurfaceArea(MeshData{}) == 0.0);
}

void TestCountSynthetic() {
    std::printf("Testing splat count on a hand-built mesh...\n");
    const MeshData square = MakeSquareMesh();
    CHECK_NEAR(MeshSurfaceArea(square), 1.0, 1e-12);

    // Areas 0.5 each, density 10 -> round(5) = 5 per triangle.
    MeshSplatParams p;
    p.splatsPerUnitArea = 10.0f;
    const SplatCloud cloud = BuildSplatsFromMesh(square, p);
    CHECK(cloud.Size() == RefCount(square, p.splatsPerUnitArea));
    CHECK(cloud.Size() == 10);
    CHECK(cloud.cov3.size() == cloud.Size() * kSplatCovFloats);
    CHECK(cloud.rgb.size() == cloud.Size());
    CHECK(cloud.opacity.size() == cloud.Size());

    // A target smaller than the triangle count still gives one splat per triangle.
    const float floorDensity = DensityForSplatCount(square, 1);
    CHECK(floorDensity > 0.0f);
    MeshSplatParams floorParams;
    floorParams.splatsPerUnitArea = floorDensity;
    CHECK(BuildSplatsFromMesh(square, floorParams).Size() == 2);
}

void TestFlatTriangleNormal() {
    std::printf("Testing flat-triangle normal direction and colour...\n");
    const MeshData mesh = MakeMesh({
        MakeTri(V(0.0f, 0.0f, 0.0f), V(1.0f, 0.0f, 0.0f), V(0.0f, 0.0f, 1.0f)),
    });
    MeshSplatParams p;
    p.splatsPerUnitArea = 10.0f; // area 0.5 -> 5 splats
    const SplatCloud cloud = BuildSplatsFromMesh(mesh, p);
    CHECK(cloud.Size() == 5);

    const double R = static_cast<double>(mesh.BoundingRadius());
    const double sigmaN = static_cast<double>(p.normalSigmaFrac) * R;
    const double sigmaN2 = sigmaN * sigmaN;

    // Lambert reference: normal is +-Y, light is kSplatLightDir normalised.
    const double lightLen = std::sqrt(static_cast<double>(kSplatLightDir.x) * kSplatLightDir.x +
                                      static_cast<double>(kSplatLightDir.y) * kSplatLightDir.y +
                                      static_cast<double>(kSplatLightDir.z) * kSplatLightDir.z);
    const double lambert = std::abs(static_cast<double>(kSplatLightDir.y)) / lightLen;
    const double expectedR = 0.8 * (0.15 + 0.85 * lambert);

    for (std::size_t i = 0; i < cloud.Size(); ++i) {
        const std::array<float, 9> S = SplatCovariance(cloud, i);
        // Smallest-variance axis is the normal (+-Y): v^T Sigma v for v = Y is sigma_n^2.
        CHECK_NEAR(static_cast<double>(S[4]), sigmaN2, 1e-6 * sigmaN2);
        // Y decouples from the tangent plane.
        CHECK(std::abs(static_cast<double>(S[1])) < 1e-9 * sigmaN2 + 1e-12);
        CHECK(std::abs(static_cast<double>(S[5])) < 1e-9 * sigmaN2 + 1e-12);

        // The mean lies on the triangle (y = 0, x, z >= 0, x + z <= 1).
        const Vector3& m = cloud.mean[i];
        CHECK_NEAR(m.y, 0.0, 1e-6);
        CHECK(m.x >= -1e-6f && m.z >= -1e-6f && m.x + m.z <= 1.0f + 1e-6f);

        CHECK_NEAR(cloud.rgb[i].x, expectedR, 1e-5);
    }

    // Bounds of the splat: half-extent along Y is 3 sigma_n.
    const BoundingBox box = SplatAabb(cloud, 0);
    CHECK_NEAR(static_cast<double>(box.max.y) - static_cast<double>(cloud.mean[0].y), 3.0 * sigmaN, 1e-6);
    CHECK(ContainsPoint(box, cloud.mean[0], 0.0f));
}

void TestViewZNearHandCase() {
    std::printf("Testing view depth and AABB on a hand case...\n");
    SplatCloud cloud;
    cloud.Resize(1);
    cloud.mean[0] = V(0.0f, 0.0f, 5.0f);
    cloud.scale[0] = V(0.1f, 0.1f, 0.01f);
    cloud.rotation[0] = Quaternion{ 0.0f, 0.0f, 0.0f, 1.0f };
    cloud.opacity[0] = 1.0f;
    cloud.rgb[0] = V(1.0f, 1.0f, 1.0f);
    ComputeCovariances(cloud);

    // Identity rotation: Sigma = diag(0.01, 0.01, 1e-4).
    const std::array<float, 9> S = SplatCovariance(cloud, 0);
    CHECK_NEAR(S[0], 0.01, kCovTol);
    CHECK_NEAR(S[4], 0.01, kCovTol);
    CHECK_NEAR(S[8], 1e-4, kCovTol);

    // Along +Z from the origin: 5 - 3 * sqrt(1e-4) = 4.97.
    CHECK_NEAR(SplatViewZNear(cloud, 0, V(0.0f, 0.0f, 0.0f), V(0.0f, 0.0f, 1.0f)), 4.97, 1e-5);
    // Camera moved to z = 1: 4 - 0.03 = 3.97.
    CHECK_NEAR(SplatViewZNear(cloud, 0, V(0.0f, 0.0f, 1.0f), V(0.0f, 0.0f, 1.0f)), 3.97, 1e-5);

    // Half extents: x = 3 * sqrt(0.01) = 0.3, z = 3 * sqrt(1e-4) = 0.03.
    const BoundingBox box = SplatAabb(cloud, 0);
    CHECK_NEAR(box.max.x, 0.3, 1e-5);
    CHECK_NEAR(box.min.x, -0.3, 1e-5);
    CHECK_NEAR(box.max.z, 5.03, 1e-5);
    CHECK_NEAR(box.min.z, 4.97, 1e-5);
    CHECK(ContainsPoint(box, cloud.mean[0], 0.0f));

    // Single splat: its bounds are its own AABB.
    CHECK(ContainsBox(cloud.bounds, box, 1e-6f));
    CHECK_NEAR(cloud.bounds.max.z, 5.03, 1e-5);
}

void TestRandomCovariances() {
    std::printf("Testing covariance against an independent reference...\n");
    const SplatCloud cloud = MakeRandomCloud(1000, 0xC0FFEEu);
    CHECK(cloud.Size() == 1000);
    CHECK(cloud.cov3.size() == 1000 * kSplatCovFloats);

    double maxErr = 0.0;
    for (std::size_t i = 0; i < cloud.Size(); ++i) {
        const std::array<double, 6> ref = RefCovariance(cloud.rotation[i], cloud.scale[i]);
        for (std::size_t c = 0; c < kSplatCovFloats; ++c) {
            const double err = std::abs(static_cast<double>(cloud.cov3[i * kSplatCovFloats + c]) - ref[c]);
            maxErr = std::max(maxErr, err);
        }
    }
    CHECK_NEAR(maxErr, 0.0, kCovTol);

    CheckRotationsAndCovariances(cloud);
    CheckBoundsContainAabbs(cloud);
}

// ---------------------------------------------------------------------------
// Bunny-dependent tests (SKIP when the canonical asset is absent)
// ---------------------------------------------------------------------------

void TestBunnyDependent() {
    const MeshLoadResult loaded = LoadBunnyMesh();
    if (!loaded.ok) {
        std::printf("SKIP bunny-dependent splat tests: '%s' not found (run scripts/setup_dependencies.ps1)\n",
                    kBunnyAssetRelativePath);
        return;
    }
    std::printf("Testing splat builder on the Stanford Bunny...\n");
    const MeshData& bunny = loaded.mesh;
    CHECK(bunny.TriangleCount() == kBunnyTriangleCount);

    // Density that targets 50000 splats (test 3).
    const std::size_t target = 50000;
    const float density = DensityForSplatCount(bunny, target);
    CHECK(density > 0.0f);

    MeshSplatParams params;
    params.splatsPerUnitArea = density;
    const SplatCloud cloud = BuildSplatsFromMesh(bunny, params);

    const double count = static_cast<double>(cloud.Size());
    const double targetD = static_cast<double>(target);
    CHECK(std::abs(count - targetD) <= 0.1 * targetD);

    // Count = sum of max(1, round(area * density)) over non-degenerate triangles.
    CHECK(cloud.Size() == RefCount(bunny, density));

    // Determinism: same params -> same hash; different seed -> different hash.
    const SplatCloud again = BuildSplatsFromMesh(bunny, params);
    CHECK(HashSplatCloud(cloud) == HashSplatCloud(again));

    MeshSplatParams reseeded = params;
    reseeded.seed = params.seed + 1u;
    CHECK(HashSplatCloud(BuildSplatsFromMesh(bunny, reseeded)) != HashSplatCloud(cloud));

    CheckRotationsAndCovariances(cloud);
    CheckBoundsContainAabbs(cloud);
}

} // namespace

int main() {
    std::printf("Testing SplatCloud builder...\n");
    TestEmptyInputs();
    TestCountSynthetic();
    TestFlatTriangleNormal();
    TestViewZNearHandCase();
    TestRandomCovariances();
    TestBunnyDependent();

    std::printf("%d checks, %d failures\n", g_checks, g_failures);
    return g_failures == 0 ? 0 : 1;
}
