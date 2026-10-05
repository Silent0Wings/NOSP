#include "nosp/render/ViewpointRadar.hpp"

#include <cmath>
#include <cstdio>
#include <cstdlib>
#include <vector>

using nosp::render::ViewpointRadar;
using nosp::render::ViewpointRadarConfig;
using nosp::render::RadarSample;
using nosp::render::ProjectedPoint;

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

#define CHECK_NEAR(a, b, eps)                                                        \
    do {                                                                             \
        ++g_checks;                                                                  \
        if (std::fabs((a) - (b)) > (eps)) {                                          \
            ++g_failures;                                                            \
            std::fprintf(stderr, "FAIL %s:%d: |%f - %f| > %f\n",                      \
                         __FILE__, __LINE__, static_cast<double>(a),                 \
                         static_cast<double>(b), static_cast<double>(eps));          \
        }                                                                            \
    } while (0)

void TestLambertProjectionPoles() {
    // North pole (+Y) -> origin (0, 0)
    auto np = ViewpointRadar::ProjectDirection({ 0.0f, 1.0f, 0.0f });
    CHECK_NEAR(np.u, 0.0f, 1e-5f);
    CHECK_NEAR(np.v, 0.0f, 1e-5f);

    // Near north pole (0, 0.9999, 0)
    auto nearNp = ViewpointRadar::ProjectDirection({ 0.0f, 0.9999f, 0.0f });
    float nearNpRadius = std::sqrt(nearNp.u * nearNp.u + nearNp.v * nearNp.v);
    CHECK(nearNpRadius < 0.01f);

    // South pole (-Y) -> outer rim (radius 1.0)
    auto sp = ViewpointRadar::ProjectDirection({ 0.0f, -1.0f, 0.0f });
    float spRadius = std::sqrt(sp.u * sp.u + sp.v * sp.v);
    CHECK_NEAR(spRadius, 1.0f, 1e-5f);
}

void TestLambertProjectionEquator() {
    const float kExpectedEquatorRadius = std::sqrt(0.5f); // ~0.70710678

    // +X equator
    auto posX = ViewpointRadar::ProjectDirection({ 1.0f, 0.0f, 0.0f });
    CHECK_NEAR(posX.u, kExpectedEquatorRadius, 1e-5f);
    CHECK_NEAR(posX.v, 0.0f, 1e-5f);

    // -X equator
    auto negX = ViewpointRadar::ProjectDirection({ -1.0f, 0.0f, 0.0f });
    CHECK_NEAR(negX.u, -kExpectedEquatorRadius, 1e-5f);
    CHECK_NEAR(negX.v, 0.0f, 1e-5f);

    // +Z equator
    auto posZ = ViewpointRadar::ProjectDirection({ 0.0f, 0.0f, 1.0f });
    CHECK_NEAR(posZ.u, 0.0f, 1e-5f);
    CHECK_NEAR(posZ.v, kExpectedEquatorRadius, 1e-5f);

    // -Z equator
    auto negZ = ViewpointRadar::ProjectDirection({ 0.0f, 0.0f, -1.0f });
    CHECK_NEAR(negZ.u, 0.0f, 1e-5f);
    CHECK_NEAR(negZ.v, -kExpectedEquatorRadius, 1e-5f);

    // Diagonal on equator
    auto diag = ViewpointRadar::ProjectDirection({ 1.0f, 0.0f, 1.0f });
    float diagRadius = std::sqrt(diag.u * diag.u + diag.v * diag.v);
    CHECK_NEAR(diagRadius, kExpectedEquatorRadius, 1e-5f);
}

void TestLambertMonotonicityAndBounds() {
    float prevRadius = -1.0f;
    for (int i = 0; i <= 20; ++i) {
        float y = 1.0f - (2.0f * static_cast<float>(i) / 20.0f); // 1.0 down to -1.0
        float xz = std::sqrt(std::max(0.0f, 1.0f - y * y));
        auto pt = ViewpointRadar::ProjectDirection({ xz, y, 0.0f });
        float r = std::sqrt(pt.u * pt.u + pt.v * pt.v);

        CHECK(r >= prevRadius - 1e-6f); // Strictly increasing or equal
        CHECK(r >= 0.0f);
        CHECK(r <= 1.00001f);
        prevRadius = r;
    }
}

void TestTrainingSampleIngestion() {
    ViewpointRadar radar;
    CHECK(radar.GetProjectedSamples().empty());

    std::vector<RadarSample> samples = {
        { { 0.0f, 5.0f, 0.0f }, 1, 0.95f },
        { { 5.0f, 0.0f, 0.0f }, 0, 0.88f },
        { { 0.0f, 0.0f, 5.0f }, 2, 0.92f }
    };

    radar.SetTrainingSamples(samples);
    auto projected = radar.GetProjectedSamples();
    CHECK(projected.size() == 3);

    // Sample 0: north pole direction
    CHECK_NEAR(projected[0].u, 0.0f, 1e-4f);
    CHECK_NEAR(projected[0].v, 0.0f, 1e-4f);
    CHECK(projected[0].bestAxis == 1);
    CHECK_NEAR(projected[0].score, 0.95f, 1e-4f);

    // Sample 1: +X equator
    CHECK_NEAR(projected[1].u, std::sqrt(0.5f), 1e-4f);
    CHECK_NEAR(projected[1].v, 0.0f, 1e-4f);
    CHECK(projected[1].bestAxis == 0);

    // Clear samples
    radar.ClearTrainingSamples();
    CHECK(radar.GetProjectedSamples().empty());
}

void TestCameraUpdateAndOutOfBounds() {
    ViewpointRadarConfig cfg;
    cfg.minTrainedRadius = 2.0f;
    cfg.maxTrainedRadius = 8.0f;
    ViewpointRadar radar(cfg);

    Camera3D cam{};
    cam.target = { 0.0f, 0.0f, 0.0f };
    cam.up = { 0.0f, 1.0f, 0.0f };
    cam.fovy = 60.0f;

    // Nominal distance within [2.0, 8.0]
    cam.position = { 0.0f, 0.0f, 5.0f };
    radar.UpdateCamera(cam);
    CHECK_NEAR(radar.GetCurrentDistance(), 5.0f, 1e-4f);
    CHECK(!radar.IsOutOfBounds());

    // Under-distance (< 2.0)
    cam.position = { 0.0f, 1.0f, 0.0f };
    radar.UpdateCamera(cam);
    CHECK_NEAR(radar.GetCurrentDistance(), 1.0f, 1e-4f);
    CHECK(radar.IsOutOfBounds());

    // Over-distance (> 8.0)
    cam.position = { 10.0f, 0.0f, 0.0f };
    radar.UpdateCamera(cam);
    CHECK_NEAR(radar.GetCurrentDistance(), 10.0f, 1e-4f);
    CHECK(radar.IsOutOfBounds());

    // Heading calculation: position (10, 0, 0), target (0, 0, 0)
    // Forward direction is (-10, 0, 0), angle atan2(0, -1) = pi
    CHECK_NEAR(std::fabs(radar.GetCameraHeadingAngle()), 3.14159265f, 1e-3f);
}

void TestHeadlessDrawSafety() {
    // Calling Draw() when window is not ready must not crash
    ViewpointRadar radar;
    radar.Draw();
    CHECK(true);
}

} // namespace

int main() {
    std::printf("Running nosp viewpoint radar unit tests...\n");

    TestLambertProjectionPoles();
    TestLambertProjectionEquator();
    TestLambertMonotonicityAndBounds();
    TestTrainingSampleIngestion();
    TestCameraUpdateAndOutOfBounds();
    TestHeadlessDrawSafety();

    std::printf("Checks: %d, Failures: %d\n", g_checks, g_failures);
    return g_failures == 0 ? 0 : 1;
}
