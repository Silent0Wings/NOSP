// Tests for nosp::spatial::MeshDescriptor: 8D geometry parity with
// scripts/geometry_descriptors.py, the 16-bin projected silhouette signature,
// and the invariances the descriptor is meant to have. Self-contained harness.

#include "nosp/render/MeshAsset.hpp"
#include "nosp/spatial/MeshDescriptor.hpp"

#include <algorithm>
#include <array>
#include <cmath>
#include <cstddef>
#include <cstdint>
#include <cstdio>
#include <cstring>
#include <span>
#include <string>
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
        const double _va = static_cast<double>(a);                                   \
        const double _vb = static_cast<double>(b);                                   \
        if (!(std::abs(_va - _vb) <= (tol))) {                                       \
            ++g_failures;                                                            \
            std::fprintf(stderr, "FAIL %s:%d: %s (=%g) !~ %s (=%g)\n",               \
                         __FILE__, __LINE__, #a, _va, #b, _vb);                      \
        }                                                                            \
    } while (0)

constexpr double kPi = 3.14159265358979323846;
constexpr int kSphereLat = 64;
constexpr int kSphereLon = 128;

struct TestMesh {
    std::vector<Vector3> positions;
    std::vector<Triangle> tris;
};

/// Axis-aligned box centred at \p c with half-extents \p half: 8 corners, 12 triangles.
TestMesh MakeBox(Vector3 c, Vector3 half) {
    TestMesh m;
    for (int idx = 0; idx < 8; ++idx) {
        m.positions.push_back({ c.x + ((idx & 1) ? half.x : -half.x),
                                c.y + ((idx & 2) ? half.y : -half.y),
                                c.z + ((idx & 4) ? half.z : -half.z) });
    }
    const std::vector<Vector3>& p = m.positions;
    for (int axis = 0; axis < 3; ++axis) {
        for (int side = 0; side < 2; ++side) {
            std::vector<int> quad;
            for (int idx = 0; idx < 8; ++idx) {
                if (((idx >> axis) & 1) == side) {
                    quad.push_back(idx);
                }
            }
            // Four corners of one face in index order q0..q3, where the two free bits
            // give q0=(0,0), q1=(1,0), q2=(0,1), q3=(1,1). The diagonal is q0-q3, so
            // (q0,q1,q3) covers y <= x and (q0,q3,q2) covers y >= x: together they tile the face.
            m.tris.push_back({ p[quad[0]], p[quad[1]], p[quad[3]] });
            m.tris.push_back({ p[quad[0]], p[quad[3]], p[quad[2]] });
        }
    }
    return m;
}

/// Procedural UV sphere of radius \p radius. Poles and the equator at the
/// coordinate axes are included, so its vertex AABB is exactly [-R, R]^3.
TestMesh MakeUvSphere(float radius, int latSegments, int lonSegments) {
    TestMesh m;
    for (int i = 0; i <= latSegments; ++i) {
        const double theta = kPi * static_cast<double>(i) / static_cast<double>(latSegments);
        for (int j = 0; j < lonSegments; ++j) {
            const double phi = 2.0 * kPi * static_cast<double>(j) / static_cast<double>(lonSegments);
            const double r = static_cast<double>(radius);
            m.positions.push_back({ static_cast<float>(r * std::sin(theta) * std::cos(phi)),
                                    static_cast<float>(r * std::cos(theta)),
                                    static_cast<float>(r * std::sin(theta) * std::sin(phi)) });
        }
    }
    const auto idx = [lonSegments](int i, int j) {
        return static_cast<std::size_t>(i * lonSegments + (j % lonSegments));
    };
    for (int i = 0; i < latSegments; ++i) {
        for (int j = 0; j < lonSegments; ++j) {
            const std::size_t a = idx(i, j);
            const std::size_t b = idx(i, j + 1);
            const std::size_t c = idx(i + 1, j);
            const std::size_t d = idx(i + 1, j + 1);
            const std::vector<Vector3>& p = m.positions;
            m.tris.push_back({ p[a], p[c], p[b] });
            m.tris.push_back({ p[b], p[c], p[d] });
        }
    }
    return m;
}

/// Uniform scale followed by a translation, applied identically to positions and triangles.
TestMesh Transformed(const TestMesh& src, float scale, Vector3 offset) {
    const auto xf = [scale, offset](const Vector3& v) {
        return Vector3{ v.x * scale + offset.x, v.y * scale + offset.y, v.z * scale + offset.z };
    };
    TestMesh m;
    m.positions.reserve(src.positions.size());
    for (const Vector3& p : src.positions) {
        m.positions.push_back(xf(p));
    }
    m.tris.reserve(src.tris.size());
    for (const Triangle& t : src.tris) {
        m.tris.push_back({ xf(t.v0), xf(t.v1), xf(t.v2) });
    }
    return m;
}

void ExpectDimsNear(const MeshDescriptor& a, const MeshDescriptor& b, std::size_t from, std::size_t to,
                    double tol, const char* what) {
    for (std::size_t k = from; k < to; ++k) {
        ++g_checks;
        const double diff = std::abs(static_cast<double>(a.g[k]) - static_cast<double>(b.g[k]));
        if (!(diff <= tol)) {
            ++g_failures;
            std::fprintf(stderr, "FAIL %s dim %zu: %.9g vs %.9g\n", what, k,
                         static_cast<double>(a.g[k]), static_cast<double>(b.g[k]));
        }
    }
}

// -----------------------------------------------------------------------------
// Analytic box: every geometry dimension has a closed form.
// -----------------------------------------------------------------------------
void TestAnalyticBox() {
    const TestMesh box = MakeBox({ 3.0f, -2.0f, 5.0f }, { 1.0f, 0.5f, 0.25f }); // extents (2, 1, 0.5)
    CHECK(box.tris.size() == 12);
    const auto g = ComputeGeometryDescriptor(box.positions, box.tris.size());

    const double r = 0.5 * std::sqrt(5.25);
    const double sphereVol = (4.0 / 3.0) * kPi * r * r * r;
    constexpr double kTol = 1e-5;

    CHECK_NEAR(g[0], 0.5, kTol);                    // aspect_y
    CHECK_NEAR(g[1], 0.25, kTol);                   // aspect_z
    CHECK_NEAR(g[2], 1.0 / sphereVol, kTol);        // compactness
    CHECK_NEAR(g[3], 1.0 / 1.3125, kTol);           // pca_l1
    CHECK_NEAR(g[4], 0.25 / 1.3125, kTol);          // pca_l2
    CHECK_NEAR(g[5], 0.0625 / 1.3125, kTol);        // pca_l3
    CHECK_NEAR(g[6], std::log10(13.0) / 5.0, kTol); // log_triangles
    CHECK_NEAR(g[7], std::log10(12.0 / 7.0 + 1.0) / 4.0, kTol); // density_factor
}

// -----------------------------------------------------------------------------
// Invariances
// -----------------------------------------------------------------------------
void TestTranslationInvariance() {
    const TestMesh sphere = MakeUvSphere(1.0f, kSphereLat, kSphereLon);
    const TestMesh moved = Transformed(sphere, 1.0f, { 3.25f, -1.5f, 0.75f });

    const MeshDescriptor a = ComputeMeshDescriptor(sphere.positions, sphere.tris);
    const MeshDescriptor b = ComputeMeshDescriptor(moved.positions, moved.tris);
    // Silhouette bins are quantised to 1/4096 (one raster cell); a float rounding flip on a
    // boundary cell moves a bin by exactly one cell, so allow 2 cells there.
    constexpr double kSilhouetteTol = 2.0 / 4096.0;
    ExpectDimsNear(a, b, 0, kGeometryDescriptorDim, 1e-5, "translation geometry");
    ExpectDimsNear(a, b, kGeometryDescriptorDim, kMeshDescriptorDim, kSilhouetteTol, "translation silhouette");
}

void TestUniformScaleInvariance() {
    const TestMesh sphere = MakeUvSphere(1.0f, kSphereLat, kSphereLon);
    const float scale = 3.7f;
    const TestMesh bigger = Transformed(sphere, scale, { 0.0f, 0.0f, 0.0f });

    const MeshDescriptor a = ComputeMeshDescriptor(sphere.positions, sphere.tris);
    const MeshDescriptor b = ComputeMeshDescriptor(bigger.positions, bigger.tris);

    // Everything except density_factor (dim 7) is scale invariant.
    ExpectDimsNear(a, b, 0, kGeometryDescriptorDim - 1, 1e-5, "scale geometry");
    // Silhouette bins are quantised to 1/4096 (one raster cell); allow 2 cells for float rounding.
    ExpectDimsNear(a, b, kGeometryDescriptorDim, kMeshDescriptorDim, 2.0 / 4096.0, "scale silhouette");

    // density_factor = log10(|F| / AABB area + 1) / 4 is NOT scale invariant: area grows as s^2.
    const double tri = static_cast<double>(sphere.tris.size());
    const double areaUnit = 24.0; // AABB of the unit sphere is [-1, 1]^3
    const double expectedA = std::log10(tri / areaUnit + 1.0) / 4.0;
    const double expectedB = std::log10(tri / (areaUnit * scale * scale) + 1.0) / 4.0;
    CHECK_NEAR(a.g[7], expectedA, 1e-4);
    CHECK_NEAR(b.g[7], expectedB, 1e-4);
    CHECK(std::abs(static_cast<double>(a.g[7]) - static_cast<double>(b.g[7])) > 0.1);
}

void TestTriangleOrderInvariance() {
    const TestMesh sphere = MakeUvSphere(1.0f, kSphereLat, kSphereLon);

    std::vector<Triangle> reversedTris = sphere.tris;
    std::reverse(reversedTris.begin(), reversedTris.end());
    const auto binsA = ComputeSilhouetteSignature(sphere.tris);
    const auto binsB = ComputeSilhouetteSignature(reversedTris);
    CHECK(std::memcmp(binsA.data(), binsB.data(), sizeof(binsA)) == 0);

    std::vector<Vector3> reversedPositions = sphere.positions;
    std::reverse(reversedPositions.begin(), reversedPositions.end());
    const auto geoA = ComputeGeometryDescriptor(sphere.positions, sphere.tris.size());
    const auto geoB = ComputeGeometryDescriptor(reversedPositions, sphere.tris.size());
    for (std::size_t k = 0; k < kGeometryDescriptorDim; ++k) {
        CHECK_NEAR(geoA[k], geoB[k], 1e-6);
    }
}

void TestDeterminism() {
    const TestMesh sphere = MakeUvSphere(1.0f, kSphereLat, kSphereLon);
    const MeshDescriptor a = ComputeMeshDescriptor(sphere.positions, sphere.tris);
    const MeshDescriptor b = ComputeMeshDescriptor(sphere.positions, sphere.tris);
    CHECK(std::memcmp(a.g.data(), b.g.data(), sizeof(a.g)) == 0);
}

void TestEmptyInput() {
    const auto geo = ComputeGeometryDescriptor(std::span<const Vector3>{}, 0);
    for (float v : geo) {
        CHECK(v == 0.0f);
    }
    const auto sil = ComputeSilhouetteSignature(std::span<const Triangle>{});
    for (float v : sil) {
        CHECK(v == 0.0f);
    }
}

// -----------------------------------------------------------------------------
// Silhouette
// -----------------------------------------------------------------------------
void TestSilhouetteRangeAndOrder() {
    const TestMesh box = MakeBox({ 0.0f, 0.0f, 0.0f }, { 2.0f, 1.0f, 0.5f });
    const auto bins = ComputeSilhouetteSignature(box.tris);
    for (std::size_t k = 0; k < kSilhouetteBins; ++k) {
        CHECK(bins[k] >= 0.0f && bins[k] <= 1.0f);
        if (k > 0) {
            CHECK(bins[k - 1] >= bins[k]);
        }
    }
}

void TestSilhouetteSphere() {
    const TestMesh sphere = MakeUvSphere(1.0f, kSphereLat, kSphereLon);
    const auto bins = ComputeSilhouetteSignature(sphere.tris);

    // Half-diagonal of the AABB is sqrt(3) R, so the normalised radius is 1/sqrt(3) and every
    // projection is a disk of radius 1/sqrt(3) inside [-1, 1]^2: area fraction pi/12 ~ 0.2618.
    const double expected = kPi / 12.0;
    for (std::size_t k = 0; k < kSilhouetteBins; ++k) {
        CHECK_NEAR(bins[k], expected, 0.02);
    }
    CHECK(static_cast<double>(bins.front()) - static_cast<double>(bins.back()) <= 0.02);
}

void TestSilhouetteDirectionsUnit() {
    const auto dirs = SilhouetteDirections();
    for (const Vector3& d : dirs) {
        const double len = std::sqrt(static_cast<double>(d.x) * d.x + static_cast<double>(d.y) * d.y +
                                     static_cast<double>(d.z) * d.z);
        CHECK_NEAR(len, 1.0, 1e-6);
    }
}

// -----------------------------------------------------------------------------
// Optional reference: the canonical bunny against the Python descriptor values.
// -----------------------------------------------------------------------------
void TestBunnyReference() {
    const std::string path = render::ResolveBunnyAssetPath();
    if (path.empty()) {
        std::printf("SKIP bunny reference: external/3d/bunny.obj.txt not found\n");
        return;
    }
    const render::MeshLoadResult loaded = render::LoadObjMesh(path);
    CHECK(loaded.ok);
    if (!loaded.ok) {
        return;
    }
    const auto g = ComputeGeometryDescriptor(loaded.mesh.positions, loaded.mesh.triangles.size());
    const std::array<double, kGeometryDescriptorDim> reference = {
        0.9905, 0.7759, 0.3536, 0.5589, 0.2700, 0.1711, 0.7393, 1.1524
    };
    for (std::size_t k = 0; k < kGeometryDescriptorDim; ++k) {
        CHECK_NEAR(g[k], reference[k], 1e-4);
    }
}

} // namespace

int main() {
    TestAnalyticBox();
    TestTranslationInvariance();
    TestUniformScaleInvariance();
    TestTriangleOrderInvariance();
    TestDeterminism();
    TestEmptyInput();
    TestSilhouetteRangeAndOrder();
    TestSilhouetteSphere();
    TestSilhouetteDirectionsUnit();
    TestBunnyReference();

    std::printf("%d/%d checks passed\n", g_checks - g_failures, g_checks);
    return g_failures == 0 ? 0 : 1;
}
