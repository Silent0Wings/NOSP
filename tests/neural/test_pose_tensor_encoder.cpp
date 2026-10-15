#include "nosp/neural/PoseTensorEncoder.hpp"

#include <chrono>
#include <cmath>
#include <cstdio>
#include <vector>

using namespace nosp;
using namespace nosp::neural;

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

void TestFeatureDimensionsAndStackArrays() {
    Camera3D cam{};
    cam.position = { 1.0f, 2.0f, 3.0f };
    cam.target   = { 0.0f, 0.0f, 0.0f };
    cam.fovy     = 45.0f;

    BoundingSphere sphere{ { 0.0f, 0.0f, 0.0f }, 2.0f };

    auto baseFeat = PoseTensorEncoder::EncodeBase(cam, sphere);
    CHECK(baseFeat.size() == 12);

    auto fourierFeat = PoseTensorEncoder::EncodeFourier(cam, sphere);
    CHECK(fourierFeat.size() == 28);

    // Verify span overload
    float buffer[28];
    PoseTensorEncoder::Encode(cam, sphere, buffer, true);
    for (std::size_t i = 0; i < 28; ++i) {
        CHECK(buffer[i] == fourierFeat[i]);
    }

    std::printf("test_feature_dimensions: base=12, fourier=28 (PASS)\n");
}

void TestCardinalDirections() {
    const float R = 5.0f;
    BoundingSphere sphere{ { 0.0f, 0.0f, 0.0f }, R };

    // 1. +X axis: eye = (5, 0, 0)
    {
        Camera3D cam{};
        cam.position = { R, 0.0f, 0.0f };
        cam.target = { 0.0f, 0.0f, 0.0f };
        cam.fovy = 90.0f;

        auto feat = PoseTensorEncoder::EncodeBase(cam, sphere);
        CHECK(std::abs(feat[0] - 1.0f) < 1e-5f); // pHatX
        CHECK(std::abs(feat[3] - 1.0f) < 1e-5f); // ux
        CHECK(std::abs(feat[4] - 0.0f) < 1e-5f); // uy
        CHECK(std::abs(feat[5] - 0.0f) < 1e-5f); // uz
        CHECK(std::abs(feat[7] - 0.0f) < 1e-5f); // sin(theta) = sin(0) = 0
        CHECK(std::abs(feat[8] - 1.0f) < 1e-5f); // cos(theta) = cos(0) = 1
        CHECK(std::abs(feat[9] - 0.0f) < 1e-5f); // sin(phi) = 0
        CHECK(std::abs(feat[10] - 1.0f) < 1e-5f); // cos(phi) = 1
        CHECK(std::abs(feat[11] - 1.5707963f) < 1e-4f); // 90 deg in rad
    }

    // 2. +Z axis: eye = (0, 0, 5)
    {
        Camera3D cam{};
        cam.position = { 0.0f, 0.0f, R };
        cam.target = { 0.0f, 0.0f, 0.0f };
        cam.fovy = 45.0f;

        auto feat = PoseTensorEncoder::EncodeBase(cam, sphere);
        CHECK(std::abs(feat[3] - 0.0f) < 1e-5f); // ux
        CHECK(std::abs(feat[5] - 1.0f) < 1e-5f); // uz
        CHECK(std::abs(feat[7] - 1.0f) < 1e-5f); // sin(theta) = sin(pi/2) = 1
        CHECK(std::abs(feat[8] - 0.0f) < 1e-5f); // cos(theta) = 0
        CHECK(std::abs(feat[9] - 0.0f) < 1e-5f); // sin(phi) = 0
        CHECK(std::abs(feat[10] - 1.0f) < 1e-5f); // cos(phi) = 1
    }

    // 3. +Y axis (North pole): eye = (0, 5, 0)
    {
        Camera3D cam{};
        cam.position = { 0.0f, R, 0.0f };
        cam.target = { 0.0f, 0.0f, 0.0f };
        cam.fovy = 45.0f;

        auto feat = PoseTensorEncoder::EncodeBase(cam, sphere);
        CHECK(std::abs(feat[4] - 1.0f) < 1e-5f); // uy = 1
        CHECK(std::abs(feat[9] - 1.0f) < 1e-5f); // sin(phi) = sin(pi/2) = 1
        CHECK(std::abs(feat[10] - 0.0f) < 1e-5f); // cos(phi) = 0
    }

    std::printf("test_cardinal_directions: cardinal alignments verified (PASS)\n");
}

void TestFourierHarmonicsIdentity() {
    Camera3D cam{};
    cam.position = { 3.0f, 4.0f, 5.0f };
    cam.target = { 0.0f, 0.0f, 0.0f };
    cam.fovy = 60.0f;

    BoundingSphere sphere{ { 0.0f, 0.0f, 0.0f }, 10.0f };
    auto feat = PoseTensorEncoder::EncodeFourier(cam, sphere);

    for (std::size_t k = 0; k < PoseTensorEncoder::kFourierBands; ++k) {
        const std::size_t offset = PoseTensorEncoder::kBaseFeatureDim + k * 4;
        const float sinT = feat[offset + 0];
        const float cosT = feat[offset + 1];
        const float sinP = feat[offset + 2];
        const float cosP = feat[offset + 3];

        CHECK(std::abs(sinT * sinT + cosT * cosT - 1.0f) < 1e-4f);
        CHECK(std::abs(sinP * sinP + cosP * cosP - 1.0f) < 1e-4f);
    }

    std::printf("test_fourier_harmonics: harmonic trigonometric identities hold (PASS)\n");
}

void TestCrossLanguageParity() {
    // Parity vector computed from tools/training/feature_encoder.py
    // eye = (2.5, 3.5, 4.5), target = (0, 0, 0), R = 5.0, fov = 45.0
    Camera3D cam{};
    cam.position = { 2.5f, 3.5f, 4.5f };
    cam.target   = { 0.0f, 0.0f, 0.0f };
    cam.fovy     = 45.0f;
    BoundingSphere sphere{ { 0.0f, 0.0f, 0.0f }, 5.0f };

    auto feat = PoseTensorEncoder::EncodeFourier(cam, sphere);

    constexpr float expected[12] = {
        0.500000f, 0.700000f, 0.900000f,
        0.401610f, 0.562254f, 0.722897f,
        1.244990f,
        0.874157f, 0.485643f,
        0.562254f, 0.826965f,
        0.785398f
    };

    for (std::size_t i = 0; i < 12; ++i) {
        CHECK(std::abs(feat[i] - expected[i]) < 1e-4f);
    }

    std::printf("test_cross_language_parity: C++ output matches Python feature_encoder.py (< 1e-4) (PASS)\n");
}

void TestPerformanceBudget() {
    Camera3D cam{};
    cam.position = { 2.5f, 3.5f, 4.5f };
    cam.target = { 0.0f, 0.0f, 0.0f };
    cam.fovy = 45.0f;
    BoundingSphere sphere{ { 0.0f, 0.0f, 0.0f }, 5.0f };

    constexpr int kIterations = 100000;
    std::array<float, 28> buffer{};

    const auto t0 = std::chrono::high_resolution_clock::now();
    for (int i = 0; i < kIterations; ++i) {
        cam.position.x = 2.5f + static_cast<float>(i % 10) * 0.01f;
        PoseTensorEncoder::Encode(cam, sphere, buffer, true);
    }
    const auto t1 = std::chrono::high_resolution_clock::now();

    const double totalMicros = std::chrono::duration<double, std::micro>(t1 - t0).count();
    const double usPerCall = totalMicros / kIterations;

    // Reported, never asserted (test-suite-load-flakiness): under an induced
    // all-core load on 2026-10-14 this measured 1.43 us/call and failed 3/3
    // runs while the line below still printed "(PASS)". A busy machine must not
    // fail a correctness suite; the 1 us target belongs to a perf-labelled
    // serial test or a benchmark (perf-budget-tests-serial).
    CHECK(std::isfinite(usPerCall) && usPerCall > 0.0);  // the loop really ran
    std::printf("test_performance_budget [informational]: 100,000 encodings, average %.4f us/call "
                "(target < 1.0 us, %s)\n", usPerCall, usPerCall < 1.0 ? "met" : "NOT met on this run");
}

} // namespace

int main() {
    std::printf("Running pose-tensor-encoder tests...\n");
    TestFeatureDimensionsAndStackArrays();
    TestCardinalDirections();
    TestFourierHarmonicsIdentity();
    TestCrossLanguageParity();
    TestPerformanceBudget();

    std::printf("Checks: %d, Failures: %d\n", g_checks, g_failures);
    return g_failures == 0 ? 0 : 1;
}
