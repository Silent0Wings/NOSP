// Idea 34 Stage 3 Item 1: dsb_scene_descriptor.
#include "nosp/dsb/SceneDescriptor.hpp"
#include "nosp/spatial/SplitConstrainedBuilder.hpp"

#include <cmath>
#include <cstdio>

using namespace nosp;
using namespace nosp::dsb;

static int g_fails = 0;
#define CHECK(c) do { if (!(c)) { std::printf("FAIL line %d: %s\n", __LINE__, #c); ++g_fails; } } while (0)
static bool Near(float a, float b, float tol = 1e-4f) { return std::fabs(a - b) <= tol; }

// Axis-aligned box [0,sx]x[0,sy]x[0,sz], 12 outward-wound (CCW from outside) triangles.
static void AddQuad(std::vector<spatial::Triangle>& t, Vector3 a, Vector3 b, Vector3 c, Vector3 d) {
    t.push_back({a, b, c});
    t.push_back({a, c, d});
}
static DsbScene BoxScene(float sx, float sy, float sz) {
    DsbScene s;
    const Vector3 p000{0, 0, 0}, p100{sx, 0, 0}, p110{sx, sy, 0}, p010{0, sy, 0};
    const Vector3 p001{0, 0, sz}, p101{sx, 0, sz}, p111{sx, sy, sz}, p011{0, sy, sz};
    AddQuad(s.tris, p100, p110, p111, p101);   // +X
    AddQuad(s.tris, p000, p001, p011, p010);   // -X
    AddQuad(s.tris, p010, p011, p111, p110);   // +Y
    AddQuad(s.tris, p000, p100, p101, p001);   // -Y
    AddQuad(s.tris, p001, p101, p111, p011);   // +Z
    AddQuad(s.tris, p000, p010, p110, p100);   // -Z
    s.instanceBounds.push_back(BoundingBox{{0, 0, 0}, {sx, sy, sz}});
    s.triInstance.assign(s.tris.size(), 0);
    s.bounds = s.instanceBounds[0];
    return s;
}
static spatial::FlatBVH Tree(const DsbScene& s) {
    spatial::BuildConfig cfg{};
    spatial::BuildArena arena;
    return spatial::SplitConstrainedBuilder::BuildDefaultSAH(s.tris, cfg, arena);
}
// Rotate by +90 deg about Y: (x,y,z) -> (z,y,-x). +X side moves to -Z, +Z side to +X.
static DsbScene RotY90(const DsbScene& s) {
    DsbScene r = s;
    auto rot = [](Vector3 v) { return Vector3{v.z, v.y, -v.x}; };
    for (auto& t : r.tris) { t.v0 = rot(t.v0); t.v1 = rot(t.v1); t.v2 = rot(t.v2); }
    return r;
}

int main() {
    static_assert(kDescriptorGlobalDims + kDescriptorFaceDims + kFaceCount == 35);
    static_assert(std::tuple_size_v<SceneDescriptor> == 35);

    const DsbScene box = BoxScene(1, 2, 3);
    const spatial::FlatBVH tree = Tree(box);
    std::array<SceneDescriptor, 6> d{};
    std::string err;
    for (std::uint8_t f = 0; f < 6; ++f) {
        CHECK(ComputeSceneDescriptor(box, tree, f, d[f], err));
        for (float v : d[f]) CHECK(std::isfinite(v));
        for (std::uint32_t k = 0; k < 6; ++k) CHECK(d[f][29 + k] == (k == f ? 1.0f : 0.0f));
        for (int k = 24; k < 29; ++k) CHECK(d[f][k] == 0.0f);
        float hs = 0; for (int k = 7; k < 15; ++k) hs += d[f][k];
        CHECK(Near(hs, 1.0f));
        float ds = 0; for (int k = 18; k < 22; ++k) ds += d[f][k];
        CHECK(Near(ds, 1.0f));
    }
    // Known answer: box 1x2x3, face +X.
    {
        const SceneDescriptor& x = d[0];
        CHECK(Near(x[0], std::log10(12.0f)));
        CHECK(Near(x[1], 0.0f));
        CHECK(Near(x[2], 1.0f / 3)); CHECK(Near(x[3], 2.0f / 3)); CHECK(Near(x[4], 1.0f));
        CHECK(x[5] >= 0 && x[5] <= 1 && x[6] >= 0 && x[6] <= x[5] + 1e-6f);
        CHECK(Near(x[7 + 0], 2.0f / 12)); CHECK(Near(x[7 + 7], 2.0f / 12));        // front/back face centroids
        CHECK(Near(x[7 + 2], 4.0f / 12)); CHECK(Near(x[7 + 5], 4.0f / 12));        // side halves at 1/3, 2/3
        CHECK(x[15] >= 0.99f);                                                       // every probe ray hits
        CHECK(Near(x[16], 0.0f, 1e-3f));                                             // first hit = the near face
        CHECK(Near(x[17], 0.0f, 1e-3f));
        CHECK(Near(x[18], 0.0f) && Near(x[19], 1.0f));                               // 2 crossings per ray -> bin 1-2
        CHECK(Near(x[22], 1.0f));                                                    // +X projected area 2*3 is the largest
        CHECK(Near(x[23], 2.0f / 12));                                               // only the +X quad faces +X
        CHECK(Near(d[2][22], 3.0f / 6.0f));                                          // +Y projected area 1*3
        CHECK(Near(d[4][22], 2.0f / 6.0f));                                          // +Z projected area 1*2
        CHECK(Near(d[1][23], 2.0f / 12));                                            // -X: only the -X quad faces -X
    }
    // Determinism.
    {
        SceneDescriptor again{};
        CHECK(ComputeSceneDescriptor(box, tree, 3, again, err));
        CHECK(again == d[3]);
    }
    // Mirrored faces of a symmetric box agree (histogram is camera-side relative).
    for (int a = 0; a < 3; ++a)
        for (int k = 7; k < 29; ++k) CHECK(Near(d[2 * a][k], d[2 * a + 1][k], 1e-3f));

    // Rotation by 90 deg about Y on an asymmetric scene: face slice of face f in the original equals
    // face map[f] in the rotated scene (+X->-Z, -X->+Z, +Z->+X, -Z->-X, Y faces unchanged).
    {
        DsbScene a = BoxScene(1, 2, 3);
        DsbScene b = BoxScene(0.5f, 0.5f, 0.5f);
        for (auto& t : b.tris) { t.v0.x += 0.2f; t.v1.x += 0.2f; t.v2.x += 0.2f; t.v0.z += 4; t.v1.z += 4; t.v2.z += 4; }
        a.tris.insert(a.tris.end(), b.tris.begin(), b.tris.end());
        a.instanceBounds.push_back(b.instanceBounds[0]);
        a.triInstance.assign(a.tris.size(), 0);
        const DsbScene rot = RotY90(a);
        const spatial::FlatBVH ta = Tree(a), tr = Tree(rot);
        const std::uint8_t map[6] = {5, 4, 2, 3, 0, 1};
        bool anyChange = false;
        for (std::uint8_t f = 0; f < 6; ++f) {
            SceneDescriptor o{}, r{}, same{};
            CHECK(ComputeSceneDescriptor(a, ta, f, o, err));
            CHECK(ComputeSceneDescriptor(rot, tr, map[f], r, err));
            CHECK(ComputeSceneDescriptor(rot, tr, f, same, err));
            for (int k = 7; k < 24; ++k) CHECK(Near(o[k], r[k], 2e-3f));
            CHECK(Near(o[0], r[0])); CHECK(Near(o[5], r[5], 1e-3f)); CHECK(Near(o[6], r[6], 1e-3f));
            if (f / 2 != 1) { for (int k = 7; k < 24; ++k) anyChange = anyChange || !Near(o[k], same[k], 1e-3f); }
        }
        CHECK(anyChange);
    }
    // Refusals.
    {
        SceneDescriptor o{};
        CHECK(!ComputeSceneDescriptor(box, tree, 6, o, err));
        DsbScene empty;
        CHECK(!ComputeSceneDescriptor(empty, tree, 0, o, err));
        CHECK(!ComputeSceneDescriptor(box, spatial::FlatBVH{}, 0, o, err));
    }

    std::printf(g_fails ? "test_scene_descriptor: %d FAILED\n" : "test_scene_descriptor: all passed\n", g_fails);
    return g_fails ? 1 : 0;
}
