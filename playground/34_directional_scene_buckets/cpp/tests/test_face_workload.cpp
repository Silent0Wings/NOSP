#include "nosp/dsb/FaceWorkload.hpp"

#include "nosp/camera/ViewpointMetricProfiler.hpp"
#include "nosp/render/FrustumExtractor.hpp"

#include <cmath>
#include <cstdio>
#include <cstring>
#include <vector>

using namespace nosp;
using namespace nosp::dsb;

static int g_fails = 0;
#define CHECK(c) do { if (!(c)) { std::printf("FAIL %s:%d %s\n", __FILE__, __LINE__, #c); ++g_fails; } } while (0)

static DsbScene MakeScene() {
    DsbScene s;
    s.bounds = BoundingBox{{-1.0f, -0.5f, -2.0f}, {1.0f, 0.5f, 2.0f}};
    s.tris.push_back({{-1, -0.5f, -2}, {1, 0.5f, 2}, {1, -0.5f, 0}});
    s.triInstance.push_back(0);
    return s;
}

int main() {
    const Vector3 o{0, 0, 0};
    CHECK(FaceOf({5, 1, 1}, o) == 0);
    CHECK(FaceOf({-5, 1, 1}, o) == 1);
    CHECK(FaceOf({1, 5, 1}, o) == 2);
    CHECK(FaceOf({1, -5, 1}, o) == 3);
    CHECK(FaceOf({1, 1, 5}, o) == 4);
    CHECK(FaceOf({1, 1, -5}, o) == 5);
    CHECK(FaceOf({2, 2, 2}, o) == 0);        // full tie -> X
    CHECK(FaceOf({-2, -2, -2}, o) == 1);
    CHECK(FaceOf({1, 3, 3}, o) == 2);        // Y/Z tie -> Y
    CHECK(FaceOf({1, -3, -3}, o) == 3);
    CHECK(FaceOf({3, 1, 3}, o) == 0);        // X/Z tie -> X
    CHECK(FaceOf({1, 1, 1}, {1, 1, 1}) == 0);
    CHECK(FaceOf({4, 5, 6}, {4, 5, 0}) == 4);   // centre offset respected
    for (std::uint8_t f = 0; f < 6; ++f) {
        const Vector3 ax = FaceAxis(f);
        CHECK(FaceOf(Vector3Scale(ax, 3.0f), o) == f);
        CHECK(std::fabs(Vector3Length(ax) - 1.0f) < 1e-6f);
    }

    const DsbScene scene = MakeScene();
    PoseSetConfig cfg;           // default: 256 directions, 3 radii
    std::array<FaceWorkload, kFaceCount> w1, w2;
    std::string err;
    CHECK(BuildFaceWorkloads(scene, cfg, w1, err));
    CHECK(err.empty());
    std::size_t totalPoses = 0;
    for (std::uint8_t f = 0; f < kFaceCount; ++f) {
        const FaceWorkload& w = w1[f];
        CHECK(w.face == f);
        CHECK(!w.poses.empty());
        CHECK(w.raysPerPose == cfg.gridM * cfg.gridM);
        CHECK(w.rays.size() == w.poses.size() * w.raysPerPose);
        CHECK(w.frusta.size() == w.poses.size());
        CHECK(!w.poses.empty() && w.PoseRays(0).size() == w.raysPerPose);
        for (const auto& p : w.poses) CHECK(FaceOf(p.position, o) == f);
        totalPoses += w.poses.size();
    }
    CHECK(totalPoses == 256 * 3);

    // determinism
    CHECK(BuildFaceWorkloads(scene, cfg, w2, err));
    for (std::uint8_t f = 0; f < kFaceCount; ++f) {
        CHECK(w1[f].poses.size() == w2[f].poses.size());
        CHECK(w1[f].rays.size() == w2[f].rays.size());
        CHECK(w1[f].rays.empty() ||
              std::memcmp(w1[f].rays.data(), w2[f].rays.data(), w1[f].rays.size() * sizeof(Ray)) == 0);
        CHECK(w1[f].frusta.empty() ||
              std::memcmp(w1[f].frusta.data(), w2[f].frusta.data(), w1[f].frusta.size() * sizeof(math::Frustum)) == 0);
    }

    // The culling view must reject geometry that the full orbit camera keeps in frame at radius scale >= 1.
    {
        const float diag = Vector3Length(Vector3Subtract(scene.bounds.max, scene.bounds.min));
        const float autoR = camera::OrbitRig::AutoRadius(scene.bounds, 45.0f, 1.15f);
        std::vector<BoundingBox> probes;
        for (int ix = 0; ix <= 8; ++ix)
            for (int iy = 0; iy <= 8; ++iy)
                for (int iz = 0; iz <= 8; ++iz) {
                    const Vector3 p{-1.0f + 0.25f * float(ix), -0.5f + 0.125f * float(iy), -2.0f + 0.5f * float(iz)};
                    probes.push_back(BoundingBox{{p.x - 1e-3f, p.y - 1e-3f, p.z - 1e-3f},
                                                 {p.x + 1e-3f, p.y + 1e-3f, p.z + 1e-3f}});
                }
        std::size_t culledVisible = 0;
        for (const FaceWorkload& w : w1) {
            for (std::size_t i = 0; i < w.poses.size(); ++i) {
                const camera::OrbitPose& pose = w.poses[i];
                std::size_t cullHits = 0, fullHits = 0;
                const math::Frustum full = render::MakeFrustumFromCamera(
                    pose.camera, 1.0f, float(camera::ViewpointMetricProfiler::kRayGridNearPlane), pose.radius + diag);
                for (const BoundingBox& b : probes) {
                    if (w.frusta[i].Intersects(b)) ++cullHits;
                    if (full.Intersects(b)) ++fullHits;
                }
                CHECK(cullHits < probes.size());
                if (pose.radius >= 0.99f * autoR) CHECK(fullHits == probes.size());
                culledVisible += cullHits;
            }
        }
        CHECK(culledVisible > 0);
    }

    // M = 16 -> 256 rays per pose
    PoseSetConfig small;
    small.directions = 64;
    small.gridM = 16;
    std::array<FaceWorkload, kFaceCount> w3;
    CHECK(BuildFaceWorkloads(scene, small, w3, err));
    for (const auto& w : w3) CHECK(w.raysPerPose == 256 && w.rays.size() == w.poses.size() * 256);

    // empty face refused: one direction per radius cannot cover six faces
    PoseSetConfig tiny;
    tiny.directions = 1;
    std::array<FaceWorkload, kFaceCount> w4;
    CHECK(!BuildFaceWorkloads(scene, tiny, w4, err));
    CHECK(!err.empty());

    std::puts(g_fails == 0 ? "dsb face_workload OK" : "dsb face_workload FAILED");
    return g_fails == 0 ? 0 : 1;
}
