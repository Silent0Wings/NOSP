// GizmoOverlays: frustum corners from the inverse view-projection against the analytic
// FrustumCorners and the six planes, nearest-sample choice, plane corners, samples CSV
// parsing and refusal, and the radar's held-out cap.

#include "nosp/render/FrustumExtractor.hpp"
#include "nosp/render/GizmoOverlays.hpp"
#include "nosp/render/ViewpointRadar.hpp"

#include <cmath>
#include <cstdio>
#include <set>
#include <string>
#include <utility>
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

Camera3D MakeCamera(Vector3 position, Vector3 target, float fovy) {
    Camera3D cam{};
    cam.position = position;
    cam.target = target;
    cam.up = { 0.0f, 1.0f, 0.0f };
    cam.fovy = fovy;
    cam.projection = CAMERA_PERSPECTIVE;
    return cam;
}

void TestFrustumCorners() {
    const float aspect = 16.0f / 9.0f;
    const struct { Camera3D cam; float nearD; float farD; } cases[] = {
        { MakeCamera({ 5, 4, 5 }, { 0, 0, 0 }, 45.0f), 0.1f, 100.0f },
        { MakeCamera({ -3, 1, 2 }, { 1, 0.5f, -1 }, 30.0f), 0.5f, 6.0f },
        { MakeCamera({ 0.2f, 8, -0.1f }, { 0, 0, 0 }, 60.0f), 1.0f, 20.0f },
    };
    for (const auto& c : cases) {
        const Matrix inv = MatrixInvert(CameraViewProjection(c.cam, aspect, c.nearD, c.farD));
        const auto corners = FrustumCornersFromInverseViewProjection(inv);

        // Same corners, in the same order, as the analytic extractor.
        FrustumExtractionParams params;
        params.aspect = aspect;
        params.nearDist = c.nearD;
        params.farDist = c.farD;
        Vector3 analytic[kFrustumCornerCount];
        CHECK(FrustumCorners(c.cam, params, analytic) == kFrustumCornerCount);
        for (std::size_t i = 0; i < kFrustumWireCorners; ++i) {
            const float tol = 1e-3f * c.farD;
            CHECK(Vector3Distance(corners[i], analytic[i]) < tol);
        }

        // Every corner lies on the frustum, not outside it.
        const auto frustum = MakeFrustumFromCamera(c.cam, aspect, c.nearD, c.farD);
        CHECK(FrustumCornerResidual(frustum, std::span<const Vector3>(corners.data(), corners.size())) < 1e-2f * c.farD);
    }

    // 12 edges, all distinct, each joining two of the 8 corners.
    std::set<std::pair<int, int>> edges;
    for (const auto& e : kFrustumWireEdgeTable) {
        CHECK(e[0] >= 0 && e[0] < 8 && e[1] >= 0 && e[1] < 8 && e[0] != e[1]);
        edges.insert({ std::min(e[0], e[1]), std::max(e[0], e[1]) });
    }
    CHECK(edges.size() == 12);
}

void TestNearestSample() {
    std::vector<GizmoSample> samples(3);
    samples[0].position = { 1, 0, 0 };
    samples[1].position = { 0, 1, 0 };
    samples[2].position = { 0, 0, 1 };
    samples[2].predAxis = 1;
    CHECK(NearestSampleIndex(samples, { 2, 0, 0 }, 2.0f, false) == 0);
    CHECK(NearestSampleIndex(samples, { 0, 2, 0 }, 2.0f, false) == 1);
    CHECK(NearestSampleIndex(samples, { 2, 0, 0 }, 2.0f, true) == 2); // the only predicted one
    samples[2].predAxis = -1;
    CHECK(NearestSampleIndex(samples, { 2, 0, 0 }, 2.0f, true) == -1);
    CHECK(NearestSampleIndex({}, { 0, 0, 0 }, 1.0f, false) == -1);
}

void TestPlaneCorners() {
    for (int axis = 0; axis < 3; ++axis) {
        const auto c = AxisPlaneCorners(axis, 0.25f, 2.0f);
        for (const Vector3& v : c) {
            const float comp[3] = { v.x, v.y, v.z };
            CHECK(comp[axis] == 0.25f);
            CHECK(std::fabs(comp[(axis + 1) % 3]) == 2.0f);
            CHECK(std::fabs(comp[(axis + 2) % 3]) == 2.0f);
        }
    }
    CHECK(BestAxisColor(0).r > BestAxisColor(0).g);
    CHECK(BestAxisColor(1).g > BestAxisColor(1).r);
    CHECK(BestAxisColor(2).b > BestAxisColor(2).g);
}

void TestCsv() {
    const std::string header = std::string(kGizmoSamplesHeader) + "\n";
    std::vector<GizmoSample> out;
    std::string err;

    const std::string good = "# comment\r\n" + header +
                             "7,1.5,-2,0.25,2,0.125,1,-0.5\r\n"
                             "8,1,2,3,0,0,,\n";
    CHECK(ParseGizmoSamplesCsv(good, out, err));
    CHECK(out.size() == 2);
    CHECK(out[0].viewId == 7 && out[0].position.x == 1.5f && out[0].position.y == -2.0f);
    CHECK(out[0].bestAxis == 2 && out[0].bestOffset == 0.125f);
    CHECK(out[0].predAxis == 1 && out[0].predOffset == -0.5f);
    CHECK(out[1].predAxis == -1);

    const char* bad[] = {
        "",                                          // no header
        "x,y\n1,2\n",                                // wrong header
        "HEADER_ONLY",
        "1,2,3\n",                                   // too few fields
        "1,1,1,1,3,0,,\n",                           // best axis out of range
        "1,1,1,1,0,0,3,0\n",                         // predicted axis out of range
        "1,1,1,1,0,0,1,\n",                          // half a prediction
        "1,1,1,1,0,0,,,9\n",                         // extra field
        "1,1abc,1,1,0,0,,\n",                        // trailing junk
        "-1,1,1,1,0,0,,\n",                          // negative view id
    };
    for (const char* row : bad) {
        std::string text = row;
        if (text == "HEADER_ONLY") {
            text = header;
        } else if (!text.empty() && text.rfind("x,y", 0) != 0) {
            text = header + text;
        }
        err.clear();
        CHECK(!ParseGizmoSamplesCsv(text, out, err));
        CHECK(!err.empty());
    }
    err.clear();
    CHECK(!LoadGizmoSamplesCsv("this/file/does/not/exist.csv", out, err));
    CHECK(!err.empty());
}

void TestHeldOutCap() {
    // The boundary radius equals the radar's own projection of a point on that latitude.
    const float y = kHeldOutCapY;
    const float ring = std::sqrt(1.0f - y * y);
    const ProjectedPoint p = ViewpointRadar::ProjectDirection({ ring, y, 0.0f });
    CHECK(std::fabs(LambertRadiusOfLatitude(y) - std::sqrt(p.u * p.u + p.v * p.v)) < 1e-5f);
    CHECK(std::fabs(LambertRadiusOfLatitude(1.0f)) < 1e-6f);
    CHECK(std::fabs(LambertRadiusOfLatitude(-1.0f) - 1.0f) < 1e-6f);

    const Vector3 target{ 1.0f, 2.0f, 3.0f };
    CHECK(IsInHeldOutCap({ 1.0f, 12.0f, 3.0f }, target, y));                     // straight above
    CHECK(!IsInHeldOutCap({ 11.0f, 2.0f, 3.0f }, target, y));                    // on the equator
    CHECK(!IsInHeldOutCap({ 1.0f, -8.0f, 3.0f }, target, y));                    // straight below
    CHECK(!IsInHeldOutCap(target, target, y));                                   // no direction
    CHECK(IsInHeldOutCap({ 1.0f + ring * 0.99f, 2.0f + y * 1.01f, 3.0f }, target, y));
    CHECK(!IsInHeldOutCap({ 1.0f + ring * 1.01f, 2.0f + y * 0.99f, 3.0f }, target, y));
}

} // namespace

int main() {
    TestFrustumCorners();
    TestNearestSample();
    TestPlaneCorners();
    TestCsv();
    TestHeldOutCap();
    if (g_failures == 0) {
        std::printf("PASS: %d checks\n", g_checks);
        return 0;
    }
    std::printf("FAIL: %d of %d checks\n", g_failures, g_checks);
    return 1;
}
