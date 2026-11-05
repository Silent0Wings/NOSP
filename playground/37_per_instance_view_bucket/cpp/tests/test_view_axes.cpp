// Per-Instance View Bucket (idea 37), Stage 3 Item 1: the geometry of the 12 normals.
#include "PivbTestMesh.hpp"
#include "nosp/pivb/ViewAxes.hpp"
#include "nosp/pivb/ViewTable.hpp"

#include <cmath>
#include <cstdio>
#include <random>

using namespace nosp;
using namespace nosp::pivb;

PIVB_TEST_PREAMBLE

namespace {
constexpr double kRadToDeg = 57.29577951308232;

double AngleDeg(Vector3 a, Vector3 b) {
    const double d = double(a.x) * b.x + double(a.y) * b.y + double(a.z) * b.z;
    return std::acos(std::fmax(-1.0, std::fmin(1.0, d))) * kRadToDeg;
}
} // namespace

int main() {
    const ViewAxes axes = MakeDodecahedronAxes();
    const auto full = math::IcosphereFullSphere(0);
    CHECK(full.size() == kVariantCount);
    for (std::uint32_t k = 0; k < kVariantCount; ++k) {
        CHECK(std::fabs(Vector3Length(axes.normals[k]) - 1.0f) < 1e-5f);
        CHECK(axes.normals[k].x == full[k].x && axes.normals[k].y == full[k].y && axes.normals[k].z == full[k].z);
        // The up vector of a view workload never degenerates.
        CHECK(std::fabs(axes.normals[k].y) < 0.86f);
    }

    int adjacent = 0, far = 0, antipodal = 0, other = 0;
    for (std::uint32_t a = 0; a < kVariantCount; ++a) {
        for (std::uint32_t b = a + 1; b < kVariantCount; ++b) {
            const double angle = AngleDeg(axes.normals[a], axes.normals[b]);
            if (std::fabs(angle - 63.435) < 0.01) ++adjacent;
            else if (std::fabs(angle - 116.565) < 0.01) ++far;
            else if (std::fabs(angle - 180.0) < 0.05) ++antipodal;
            else ++other;
        }
    }
    CHECK(adjacent == 30);
    CHECK(far == 30);
    CHECK(antipodal == 6);
    CHECK(other == 0);
    CHECK(std::fabs(kAdjacentNormalDeg - 63.435) < 0.001);

    for (std::uint32_t k = 0; k < kVariantCount; ++k) {
        const std::uint8_t a = AntipodeOf(axes, k);
        CHECK(AntipodeOf(axes, a) == k);
        CHECK(AngleDeg(axes.normals[k], axes.normals[a]) > 179.9);
    }

    // No sampled direction is farther from a normal than the cell edge.
    std::mt19937_64 rng(37);
    const auto u = [&] { return float(double(rng() >> 11) * (1.0 / 9007199254740992.0)); };
    double farthest = 0.0;
    for (int i = 0; i < 20000; ++i) {
        const Vector3 v = Vector3Normalize({u() * 2.0f - 1.0f, u() * 2.0f - 1.0f, u() * 2.0f - 1.0f});
        double nearest = 360.0;
        for (const Vector3& n : axes.normals) nearest = std::fmin(nearest, AngleDeg(v, n));
        farthest = std::fmax(farthest, nearest);
    }
    CHECK(farthest <= kCellEdgeDeg + 0.01);
    CHECK(farthest > 34.0);   // the sampling did reach the corners

    // The 20 cell vertices sit exactly at the edge distance from their three normals, and no normal is closer.
    const std::vector<CellVertex> corners = MakeCellVertices(axes);
    CHECK(corners.size() == 20);
    for (const CellVertex& c : corners) {
        for (const std::uint8_t k : c.normals) CHECK(std::fabs(AngleDeg(c.direction, axes.normals[k]) - kCellEdgeDeg) < 0.01);
        for (const Vector3& n : axes.normals) CHECK(AngleDeg(c.direction, n) > kCellEdgeDeg - 0.01);
    }

    std::printf("pivb_view_axes: %d checks, %d failures\n", g_checks, g_fail);
    return g_fail ? 1 : 0;
}
