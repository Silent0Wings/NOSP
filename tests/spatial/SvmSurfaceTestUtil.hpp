#pragma once

// Shared fixtures for the svm-curved-occlusion-split U1 suites
// (plan_svm_curved_occlusion_split.md Stage 3): mesh loading, orbit views with
// matching frame + shared-extractor frustum, a random field, and the plain
// CHECK counter style of tests/spatial/test_traversal_kernel.cpp.

#include "nosp/camera/OrbitRig.hpp"
#include "nosp/render/FrustumExtractor.hpp"
#include "nosp/render/MeshAsset.hpp"
#include "nosp/spatial/ConditionalSurfaceField.hpp"
#include "nosp/spatial/MeshWindingCheck.hpp"
#include "nosp/spatial/VisibilityIdBuffer.hpp"

#include <cmath>
#include <cstdio>
#include <random>
#include <string>
#include <vector>

namespace svmtest {

inline int g_checks = 0;
inline int g_failures = 0;

#define CHECK(cond)                                                                  \
    do {                                                                             \
        ++svmtest::g_checks;                                                         \
        if (!(cond)) {                                                               \
            ++svmtest::g_failures;                                                   \
            std::fprintf(stderr, "FAIL %s:%d: %s\n", __FILE__, __LINE__, #cond);     \
        }                                                                            \
    } while (0)

inline int Finish(const char* suite) {
    std::printf("%s: %d checks, %d failures\n", suite, g_checks, g_failures);
    return g_failures == 0 ? 0 : 1;
}

struct View {
    nosp::spatial::ViewFrame frame;
    nosp::spatial::Frustum frustum;
    Vector3 eye;
};

struct Mesh {
    std::vector<nosp::spatial::Triangle> tris; ///< winding-repaired
    Vector3 center{};
    float radius = 1.0f;
    BoundingBox bounds{};
    std::string name;
};

/// Loads a repo mesh (relative path) and winding-repairs it; empty on failure.
inline Mesh LoadMesh(const std::string& rel, const std::string& name) {
    Mesh m;
    m.name = name;
    const std::string path = nosp::render::ResolveAssetPath(rel);
    if (path.empty()) return m;
    auto load = nosp::render::LoadObjMesh(path);
    if (!load.ok || load.mesh.Empty()) return m;
    m.center = load.mesh.Center();
    m.radius = load.mesh.BoundingRadius();
    m.bounds = load.mesh.bounds;
    (void)nosp::spatial::MeshWindingCheck::CheckAndRepair(load.mesh.triangles, m.tris);
    return m;
}

inline Mesh Bunny() { return LoadMesh("external/3d/bunny.obj.txt", "bunny"); }

/// Orbit views exactly as `nosp_svm_surface labels` builds them.
inline std::vector<View> OrbitViews(const Mesh& m, int count, float fovy = 45.0f, std::uint64_t seed = 1337) {
    nosp::camera::OrbitParams op;
    op.count = count;
    op.fovyDeg = fovy;
    op.relaxSeed = seed;
    std::vector<View> out;
    for (const auto& p : nosp::camera::OrbitRig::Generate(m.bounds, op)) {
        const float dist = Vector3Distance(p.position, m.center);
        const float nearD = std::max(1e-3f * dist, 0.5f * (dist - m.radius));
        const float farD = dist + 2.0f * m.radius;
        View v;
        v.eye = p.position;
        v.frame = nosp::spatial::VisibilityIdBuffer::MakeFrame(p.position, p.target, p.up, fovy, nearD, farD);
        Camera3D cam = p.camera;
        cam.fovy = fovy;
        v.frustum = nosp::render::MakeFrustumFromCamera(cam, 1.0f, nearD, farD);
        out.push_back(v);
    }
    return out;
}

/// A random but well-formed field (weights set 0) over the mesh frame.
inline nosp::spatial::FieldParams RandomField(const Mesh& m, std::uint32_t D, std::uint32_t K,
                                              std::uint32_t seed, float wScale = 0.3f) {
    nosp::spatial::FieldParams p;
    p.D = D;
    p.frame = { m.center, m.radius };
    std::mt19937 rng(seed);
    std::normal_distribution<float> gx(0.0f, 1.0f / p.sigmaX), go(0.0f, 1.0f / p.sigmaOmega),
        gr(0.0f, 1.0f / p.sigmaRho), gw(0.0f, wScale);
    std::uniform_real_distribution<float> ph(0.0f, 6.2831853f);
    for (std::uint32_t k = 0; k < D; ++k) {
        for (int i = 0; i < 3; ++i) p.G.push_back(gx(rng));
        for (int i = 0; i < 3; ++i) p.H.push_back(go(rng));
        p.S.push_back(gr(rng));
        p.Phi.push_back(ph(rng));
    }
    for (std::uint32_t s = 0; s < K; ++s) {
        p.weights.push_back(1.0f + 0.1f * float(s));
        p.weights.push_back(0.05f);
        for (std::uint32_t k = 0; k < D; ++k) p.weights.push_back(gw(rng));
    }
    return p;
}

inline Vector3 Centroid(const nosp::spatial::Triangle& t) {
    return { (t.v0.x + t.v1.x + t.v2.x) / 3.0f, (t.v0.y + t.v1.y + t.v2.y) / 3.0f,
             (t.v0.z + t.v1.z + t.v2.z) / 3.0f };
}

} // namespace svmtest
