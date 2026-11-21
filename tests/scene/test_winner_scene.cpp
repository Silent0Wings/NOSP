// test_winner_scene.cpp -- the scene winners' scene in the engine (plan_app_runnable_winners.md, step 2).
//
//   (a) The engine's group builder (src/scene/MeshGroups.cpp) equals idea 79's original
//       (playground/79_view_culled_imposter_buckets/cpp/src/x79_topology.cpp + x79_groups.cpp,
//       compiled into THIS test only, read only): topology counters, the group of every triangle and
//       every group's description, bit for bit, at max group 64 (the winners' setting) and 7. Meshes:
//       the bunny (tracked), and idea 95's T100k_3.obj when present (untracked; skipped when missing).
//   (b) BuildGroupedMesh: the group index ranges tile the index buffer, every triangle once.
//   (c) The tracked scene files read: S10 / S40 / S160 with 10 / 40 / 160 objects on 9 meshes, the
//       mix_1 paths with 600 frames.
//   (d) The plain pipeline's frustum test (engine matrices and planes) keeps the same objects as idea
//       171's obj_frustum (its ViewMatrix / ProjMatrix / FrustumPlanes / BoxMeetsFrustum reproduced below,
//       45 degrees, near 0.1, far 4000, its 1024 x 1024 target) on every frame of S160 mix_1; frame 0's
//       counts are printed.
//
// Headless: no window, no GL context.

#include "nosp/features/PlainPipeline.hpp"
#include "nosp/render/FrustumExtractor.hpp"
#include "nosp/render/MeshAsset.hpp"
#include "nosp/scene/MeshGroups.hpp"
#include "nosp/scene/WinnerScene.hpp"

#include "x79_contract.hpp"

#include <algorithm>
#include <array>
#include <cmath>
#include <cstdio>
#include <cstring>
#include <string>
#include <vector>

namespace {

int g_failures = 0;
int g_checks = 0;

#define CHECK(cond)                                                                \
    do {                                                                           \
        ++g_checks;                                                                \
        if (!(cond)) {                                                             \
            ++g_failures;                                                          \
            std::fprintf(stderr, "FAIL %s:%d: %s\n", __FILE__, __LINE__, #cond);   \
        }                                                                          \
    } while (0)

bool SameBits(float a, float b) { return std::memcmp(&a, &b, sizeof(float)) == 0; }
bool SameBits(Vector3 a, Vector3 b) { return SameBits(a.x, b.x) && SameBits(a.y, b.y) && SameBits(a.z, b.z); }

void CompareGroups(const std::string& label, const std::vector<nosp::spatial::Triangle>& tris, std::uint32_t maxGroup) {
    const nosp::scene::Topology pt = nosp::scene::AnalyseTopology(tris);
    const nosp::x79::Topology ot = nosp::x79::AnalyseTopology(tris);
    CHECK(pt.componentOf == ot.componentOf);
    CHECK(pt.closedTriangle == ot.closedTriangle);
    CHECK(pt.closedComponent == ot.closedComponent);
    CHECK(pt.closedTriangles == ot.closedTriangles);
    CHECK(pt.boundaryEdges == ot.boundaryEdges);
    CHECK(pt.nonManifoldEdges == ot.nonManifoldEdges);
    CHECK(pt.misorientedEdges == ot.misorientedEdges);
    CHECK(pt.degenerateTriangles == ot.degenerateTriangles);
    CHECK(pt.negativeVolumeComponents == ot.negativeVolumeComponents);

    const nosp::scene::Groups pg = nosp::scene::BuildGroups(tris, pt, maxGroup);
    const nosp::x79::Groups og = nosp::x79::BuildGroups(tris, ot, maxGroup);
    std::size_t differentTris = 0;
    for (std::size_t t = 0; t < tris.size() && t < pg.groupOf.size() && t < og.groupOf.size(); ++t) {
        if (pg.groupOf[t] != og.groupOf[t]) ++differentTris;
    }
    CHECK(pg.groupOf.size() == tris.size());
    CHECK(og.groupOf.size() == tris.size());
    CHECK(differentTris == 0);
    CHECK(pg.desc.size() == og.desc.size());
    std::size_t differentDesc = 0;
    for (std::size_t g = 0; g < pg.desc.size() && g < og.desc.size(); ++g) {
        const auto& a = pg.desc[g];
        const auto& b = og.desc[g];
        if (!SameBits(a.centroid, b.centroid) || !SameBits(a.meanNormal, b.meanNormal) ||
            !SameBits(a.coneHalfAngle, b.coneHalfAngle) || !SameBits(a.area, b.area) || a.triangles != b.triangles ||
            a.removable != b.removable) {
            ++differentDesc;
        }
    }
    CHECK(differentDesc == 0);
    std::printf("  %s, max group %u: %zu triangles, %zu groups (idea 79: %zu), %zu closed; triangles in a different "
                "group: %zu, groups described differently: %zu\n", label.c_str(), maxGroup, tris.size(),
                pg.desc.size(), og.desc.size(), static_cast<std::size_t>(pt.closedTriangles), differentTris,
                differentDesc);

    // (b) the draw layout tiles the index buffer.
    const nosp::scene::GroupedMesh gm = nosp::scene::BuildGroupedMesh(tris, pg.groupOf, pg.desc.size());
    CHECK(gm.indices.size() == 3 * tris.size());
    std::uint32_t next = 0;
    bool tiled = true;
    for (std::size_t g = 0; g < gm.groupFirst.size(); ++g) {
        tiled = tiled && gm.groupFirst[g] == next && gm.groupCount[g] == 3 * pg.desc[g].triangles;
        next += gm.groupCount[g];
    }
    CHECK(tiled && next == gm.indices.size());
    bool inRange = true;
    for (const std::uint32_t i : gm.indices) inRange = inRange && i < gm.VertexCount();
    CHECK(inRange);
}

void TestGroupsPort() {
    std::printf("(a, b) group builder port vs idea 79's original\n");
    const std::string bunny = nosp::render::ResolveBunnyAssetPath();
    CHECK(!bunny.empty());
    if (!bunny.empty()) {
        const auto loaded = nosp::render::LoadObjMesh(bunny);
        CHECK(loaded.ok && !loaded.mesh.Empty());
        CompareGroups("bunny", loaded.mesh.triangles, nosp::scene::kWinnerMaxGroup);
        CompareGroups("bunny", loaded.mesh.triangles, 7);
    }
    const std::string t100k =
        nosp::render::ResolveAssetPath("playground/_output/95_occlusion_mesh_size_tiers/full/04_merge/T100k_3.obj");
    if (t100k.empty()) {
        std::printf("  T100k_3.obj not present (idea 95's untracked meshes): skipped\n");
        return;
    }
    const auto loaded = nosp::render::LoadObjMesh(t100k);
    CHECK(loaded.ok && !loaded.mesh.Empty());
    CompareGroups("T100k_3 (a scene mesh)", loaded.mesh.triangles, nosp::scene::kWinnerMaxGroup);
}

void TestSceneFiles() {
    std::printf("(c) scene and path files\n");
    const char* names[3] = { "S10", "S40", "S160" };
    const std::size_t counts[3] = { 10, 40, 160 };
    for (int i = 0; i < 3; ++i) {
        nosp::scene::SceneFile f;
        std::string err;
        const bool ok = nosp::scene::ReadSceneFile(nosp::scene::SceneFilePath(names[i]), f, err);
        if (!ok) std::fprintf(stderr, "  %s\n", err.c_str());
        CHECK(ok);
        CHECK(f.objects.size() == counts[i]);
        CHECK(f.meshPaths.size() == 9);
        CHECK(f.meshSha256.size() == 9);
        std::vector<nosp::scene::PathFrame> path;
        const bool pok = nosp::scene::ReadCameraPath(nosp::scene::CameraPathFilePath(names[i], "mix_1"), path, err);
        CHECK(pok);
        CHECK(path.size() == 600);
        std::printf("  %s: %zu objects, %zu meshes, mix_1 %zu frames\n", names[i], f.objects.size(), f.meshPaths.size(),
                    path.size());
    }
}

// ---- idea 171's obj_frustum, reproduced (x149_math.hpp ViewMatrix / ProjMatrix / FrustumPlanes, and
// nosp_x171_*.cpp SceneRig::ViewProj, BoxMeetsFrustum, DecideKept) ----------------------------------------
namespace x171 {
struct V3 { float x, y, z; };
V3 operator+(V3 a, V3 b) { return { a.x + b.x, a.y + b.y, a.z + b.z }; }
V3 operator-(V3 a, V3 b) { return { a.x - b.x, a.y - b.y, a.z - b.z }; }
float Dot(V3 a, V3 b) { return a.x * b.x + a.y * b.y + a.z * b.z; }
V3 Cross(V3 a, V3 b) { return { a.y * b.z - a.z * b.y, a.z * b.x - a.x * b.z, a.x * b.y - a.y * b.x }; }
float Len(V3 a) { return std::sqrt(Dot(a, a)); }
V3 Norm(V3 a) { const float l = Len(a); return l > 0 ? V3{ a.x / l, a.y / l, a.z / l } : V3{ 0, 0, 0 }; }
using M4 = std::array<float, 16>;
M4 Mul(const M4& a, const M4& b) {
    M4 r{};
    for (int c = 0; c < 4; ++c)
        for (int row = 0; row < 4; ++row) {
            float s = 0;
            for (int k = 0; k < 4; ++k) s += a[k * 4 + row] * b[c * 4 + k];
            r[c * 4 + row] = s;
        }
    return r;
}
struct Cam { V3 eye, target, up; float fovy = 45.0f; float nearZ = 0.1f, farZ = 100.0f; };
void Axes(const Cam& c, V3& right, V3& up, V3& fwd) {
    fwd = Norm(c.target - c.eye);
    V3 r = Cross(fwd, c.up);
    if (Len(r) < 1.0e-6f) r = Cross(fwd, V3{ 1, 0, 0 });
    right = Norm(r);
    up = Cross(right, fwd);
}
M4 ViewMatrix(const Cam& c) {
    V3 r, u, f;
    Axes(c, r, u, f);
    return { r.x, u.x, -f.x, 0, r.y, u.y, -f.y, 0, r.z, u.z, -f.z, 0, -Dot(r, c.eye), -Dot(u, c.eye), Dot(f, c.eye), 1 };
}
M4 ProjMatrix(const Cam& c, float aspect) {
    const float t = 1.0f / std::tan(c.fovy * 3.14159265358979f / 360.0f);
    const float n = c.nearZ, f = c.farZ;
    return { t / aspect, 0, 0, 0, 0, t, 0, 0, 0, 0, -(f + n) / (f - n), -1, 0, 0, -2.0f * f * n / (f - n), 0 };
}
using Planes = std::array<std::array<float, 4>, 6>;
Planes FrustumPlanes(const M4& vp) {
    Planes out{};
    const auto row = [&vp](int r, int k) { return vp[k * 4 + r]; };
    for (int i = 0; i < 6; ++i) {
        const int r = i / 2;
        const float sign = (i % 2 == 0) ? 1.0f : -1.0f;
        float p[4];
        for (int k = 0; k < 4; ++k) p[k] = row(3, k) + sign * row(r, k);
        const float l = std::sqrt(p[0] * p[0] + p[1] * p[1] + p[2] * p[2]);
        for (int k = 0; k < 4; ++k) out[i][k] = p[k] / l;
    }
    return out;
}
bool BoxMeetsFrustum(const Planes& pl, const std::array<float, 3>& lo, const std::array<float, 3>& hi) {
    for (const auto& p : pl) {
        const float x = p[0] >= 0 ? hi[0] : lo[0];
        const float y = p[1] >= 0 ? hi[1] : lo[1];
        const float z = p[2] >= 0 ? hi[2] : lo[2];
        if (p[0] * x + p[1] * y + p[2] * z + p[3] < 0.0f) return false;
    }
    return true;
}
std::vector<std::uint32_t> Kept(const std::vector<nosp::scene::SceneObject>& objs, const nosp::scene::PathFrame& f) {
    Cam cam;
    cam.eye = { f.eye.x, f.eye.y, f.eye.z };
    cam.target = cam.eye + V3{ f.view.x, f.view.y, f.view.z };
    cam.up = { 0, 1, 0 };
    cam.nearZ = 0.1f;
    cam.farZ = 4000.0f;
    const Planes pl = FrustumPlanes(Mul(ProjMatrix(cam, 1024.0f / 1024.0f), ViewMatrix(cam)));
    std::vector<std::uint32_t> kept;
    for (std::uint32_t i = 0; i < objs.size(); ++i) {
        const auto& b = objs[i].world;
        if (BoxMeetsFrustum(pl, { b.min.x, b.min.y, b.min.z }, { b.max.x, b.max.y, b.max.z })) kept.push_back(i);
    }
    return kept;
}
} // namespace x171

void TestKeptMatches171() {
    std::printf("(d) plain pipeline frustum vs idea 171's obj_frustum, S160 mix_1, aspect 1\n");
    nosp::scene::SceneFile f;
    std::vector<nosp::scene::PathFrame> path;
    std::string err;
    CHECK(nosp::scene::ReadSceneFile(nosp::scene::SceneFilePath("S160"), f, err));
    CHECK(nosp::scene::ReadCameraPath(nosp::scene::CameraPathFilePath("S160", "mix_1"), path, err));
    if (f.objects.empty() || path.empty()) return;
    std::size_t differentFrames = 0, minKept = f.objects.size(), maxKept = 0;
    std::vector<std::uint32_t> ours;
    for (std::size_t k = 0; k < path.size(); ++k) {
        const Camera3D cam = nosp::features::PlainPipeline::PathCamera(path[k]);
        const auto frustum =
            nosp::render::FrustumFromViewProjection(nosp::features::PlainPipeline::ViewProjection(cam, 1.0f));
        nosp::features::PlainPipeline::KeepObjects(f.objects, frustum, ours);
        const std::vector<std::uint32_t> theirs = x171::Kept(f.objects, path[k]);
        if (ours != theirs) ++differentFrames;
        minKept = std::min(minKept, ours.size());
        maxKept = std::max(maxKept, ours.size());
        if (k == 0) {
            std::printf("  frame 0: plain pipeline keeps %zu of %zu objects, idea 171's obj_frustum keeps %zu\n",
                        ours.size(), f.objects.size(), theirs.size());
            CHECK(ours == theirs);
        }
    }
    std::printf("  all %zu frames: kept %zu..%zu objects; frames with a different kept set: %zu\n", path.size(),
                minKept, maxKept, differentFrames);
    CHECK(differentFrames == 0);
}

} // namespace

int main() {
    std::printf("Running nosp winner scene tests...\n");
    TestGroupsPort();
    TestSceneFiles();
    TestKeptMatches171();
    std::printf("Checks: %d, Failures: %d\n", g_checks, g_failures);
    return g_failures == 0 ? 0 : 1;
}
