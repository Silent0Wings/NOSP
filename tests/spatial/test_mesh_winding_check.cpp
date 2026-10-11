// mesh_winding_check (plan_occlusion_aware_near_far_split.md Stage 3 Item 11,
// built under plan_svm_curved_occlusion_split.md U0).
//
//   cube_repair    a closed cube with 3 flipped faces (6 triangles) is reported
//                  inconsistent, repaired to consistent and outward (positive volume)
//   inward_cube    a fully inverted cube is consistent but gets flipped outward
//   open_quad      an open quad reports 4 boundary edges
//   non_manifold   three triangles on one edge are counted as non-manifold
//   real_meshes    bunny / dragon_res4 reports are printed (recorded for the G1 report)

#include "SvmSurfaceTestUtil.hpp"
#include "../NoAllocTestHarness.hpp"

#include <array>

using namespace nosp::spatial;

namespace {

std::vector<Triangle> Cube() {
    const std::array<Vector3, 8> v{ { { 0, 0, 0 }, { 1, 0, 0 }, { 1, 1, 0 }, { 0, 1, 0 },
                                      { 0, 0, 1 }, { 1, 0, 1 }, { 1, 1, 1 }, { 0, 1, 1 } } };
    // Outward CCW quads.
    const int q[6][4] = { { 0, 3, 2, 1 }, { 4, 5, 6, 7 }, { 0, 1, 5, 4 }, { 2, 3, 7, 6 }, { 1, 2, 6, 5 }, { 0, 4, 7, 3 } };
    std::vector<Triangle> t;
    for (const auto& f : q) {
        t.push_back({ v[f[0]], v[f[1]], v[f[2]] });
        t.push_back({ v[f[0]], v[f[2]], v[f[3]] });
    }
    return t;
}

double Volume(const std::vector<Triangle>& t) {
    double vol = 0.0;
    for (const Triangle& x : t) {
        vol += (double(x.v0.x) * (double(x.v1.y) * x.v2.z - double(x.v1.z) * x.v2.y) -
                double(x.v0.y) * (double(x.v1.x) * x.v2.z - double(x.v1.z) * x.v2.x) +
                double(x.v0.z) * (double(x.v1.x) * x.v2.y - double(x.v1.y) * x.v2.x)) / 6.0;
    }
    return vol;
}

} // namespace

int main() {
    {
        auto cube = Cube();
        CHECK(std::abs(Volume(cube) - 1.0) < 1e-9);
        for (int i : { 1, 4, 9 }) std::swap(cube[std::size_t(i)].v1, cube[std::size_t(i)].v2);
        std::vector<Triangle> rep;
        const WindingReport r = MeshWindingCheck::CheckAndRepair(cube, rep);
        CHECK(!r.consistent);
        CHECK(r.outward);
        CHECK(r.flippedCount == 3);
        CHECK(r.boundaryEdges == 0);
        CHECK(r.nonManifoldEdges == 0);
        CHECK(r.components == 1);
        CHECK(std::abs(Volume(rep) - 1.0) < 1e-9);
        std::vector<Triangle> rep2;
        CHECK(MeshWindingCheck::CheckAndRepair(rep, rep2).consistent);
    }
    {
        auto cube = Cube();
        for (Triangle& t : cube) std::swap(t.v1, t.v2);
        std::vector<Triangle> rep;
        const WindingReport r = MeshWindingCheck::CheckAndRepair(cube, rep);
        CHECK(r.consistent);
        CHECK(r.flippedCount == 12);
        CHECK(std::abs(Volume(rep) - 1.0) < 1e-9);
    }
    {
        const std::vector<Triangle> quad{ { { 0, 0, 0 }, { 1, 0, 0 }, { 1, 1, 0 } }, { { 0, 0, 0 }, { 1, 1, 0 }, { 0, 1, 0 } } };
        std::vector<Triangle> rep;
        const WindingReport r = MeshWindingCheck::CheckAndRepair(quad, rep);
        CHECK(r.consistent);
        CHECK(r.boundaryEdges == 4);
    }
    {
        const std::vector<Triangle> fan{ { { 0, 0, 0 }, { 1, 0, 0 }, { 0, 1, 0 } },
                                         { { 1, 0, 0 }, { 0, 0, 0 }, { 0, -1, 0 } },
                                         { { 0, 0, 0 }, { 1, 0, 0 }, { 0, 0, 1 } } };
        std::vector<Triangle> rep;
        CHECK(MeshWindingCheck::CheckAndRepair(fan, rep).nonManifoldEdges == 1);
    }
    for (const auto& [rel, name] : { std::pair{ "external/3d/bunny.obj.txt", "bunny" },
                                      std::pair{ "external/3d/dragon_res4.obj.txt", "dragon_res4" } }) {
        const std::string path = nosp::render::ResolveAssetPath(rel);
        if (path.empty()) {
            std::printf("  %s: missing, skipped\n", name);
            continue;
        }
        const auto load = nosp::render::LoadObjMesh(path);
        std::vector<Triangle> rep;
        const WindingReport r = MeshWindingCheck::CheckAndRepair(load.mesh.triangles, rep);
        std::printf("  %s: consistent=%d outward=%d flipped=%u boundary=%u nonManifold=%u components=%u degenerate=%u volume=%.6g\n",
                    name, int(r.consistent), int(r.outward), r.flippedCount, r.boundaryEdges, r.nonManifoldEdges,
                    r.components, r.degenerateFaces, r.signedVolume);
        CHECK(rep.size() == load.mesh.triangles.size());
        CHECK(r.outward);
    }
    return svmtest::Finish("mesh_winding_check");
}
