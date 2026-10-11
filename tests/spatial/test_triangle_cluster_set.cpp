// triangle_cluster_set (plan_svm_curved_occlusion_split.md Stage 3 Item 1).
//
//   partition     every triangle is in exactly one cluster; the permutation is a
//                 bijection; ClusterOfTriangle agrees with the cluster ranges
//   tight_boxes   each cluster box is exactly the union of its triangle vertices;
//                 radius bounds every member vertex
//   bvh_layout    the cluster BVH passes CheckFlatBVHLayout (prims = clusters),
//                 one cluster per leaf, node boxes contain their children
//   determinism   two builds are identical
//   edge_cases    empty input; fewer triangles than one cluster

#include "SvmSurfaceTestUtil.hpp"

#include "nosp/spatial/FlatBvhValidate.hpp"
#include "nosp/spatial/TriangleClusterSet.hpp"

#include <algorithm>

using namespace nosp::spatial;

namespace {

bool Contains(const BoundingBox& outer, const BoundingBox& inner) {
    return outer.min.x <= inner.min.x && outer.min.y <= inner.min.y && outer.min.z <= inner.min.z &&
           outer.max.x >= inner.max.x && outer.max.y >= inner.max.y && outer.max.z >= inner.max.z;
}

void CheckSet(std::span<const Triangle> tris, std::uint32_t per) {
    const TriangleClusterSet s = TriangleClusterSet::Build(tris, { per });
    const auto clusters = s.Clusters();
    const auto perm = s.TrianglePermutation();
    const auto of = s.ClusterOfTriangle();
    CHECK(perm.size() == tris.size());
    std::vector<int> seen(tris.size(), 0);
    for (const std::uint32_t t : perm) {
        CHECK(t < tris.size());
        if (t < tris.size()) ++seen[t];
    }
    CHECK(std::all_of(seen.begin(), seen.end(), [](int c) { return c == 1; }));
    std::size_t covered = 0;
    for (std::size_t c = 0; c < clusters.size(); ++c) {
        const Cluster& cl = clusters[c];
        CHECK(cl.firstTri == covered);
        CHECK(cl.triCount >= 1 && cl.triCount <= per);
        covered += cl.triCount;
        BoundingBox b{ { 1e30f, 1e30f, 1e30f }, { -1e30f, -1e30f, -1e30f } };
        bool radiusOk = true;
        for (std::uint32_t k = 0; k < cl.triCount; ++k) {
            const std::uint32_t t = perm[cl.firstTri + k];
            CHECK(of[t] == c);
            for (const Vector3& v : { tris[t].v0, tris[t].v1, tris[t].v2 }) {
                b.min = Vector3Min(b.min, v);
                b.max = Vector3Max(b.max, v);
                radiusOk = radiusOk && Vector3Distance(v, cl.centroid) <= cl.radius * (1.0f + 1e-5f) + 1e-7f;
            }
        }
        CHECK(radiusOk);
        CHECK(b.min.x == cl.box.min.x && b.min.y == cl.box.min.y && b.min.z == cl.box.min.z &&
              b.max.x == cl.box.max.x && b.max.y == cl.box.max.y && b.max.z == cl.box.max.z);
    }
    CHECK(covered == tris.size());
    const FlatBVH& bvh = s.ClusterBvh();
    CHECK(CheckFlatBVHLayout(bvh, static_cast<std::uint32_t>(clusters.size())) == FlatBvhLayoutError::None);
    for (const BvhNode& n : bvh.nodes) {
        if (n.count > 0) {
            CHECK(n.count == 1);
            CHECK(Contains(n.box, clusters[bvh.primIndices[n.leftOrFirst]].box));
        } else {
            CHECK(Contains(n.box, bvh.nodes[n.leftOrFirst].box) && Contains(n.box, bvh.nodes[n.leftOrFirst + 1].box));
        }
    }
    const TriangleClusterSet again = TriangleClusterSet::Build(tris, { per });
    CHECK(std::equal(perm.begin(), perm.end(), again.TrianglePermutation().begin(), again.TrianglePermutation().end()));
    CHECK(again.ClusterBvh().nodes.size() == bvh.nodes.size());
    std::printf("  %zu triangles / %u per cluster: %zu clusters, %zu BVH nodes\n", tris.size(), per, clusters.size(),
                bvh.nodes.size());
}

} // namespace

int main() {
    const svmtest::Mesh bunny = svmtest::Bunny();
    CHECK(!bunny.tris.empty());
    CheckSet(bunny.tris, 64);
    CheckSet(bunny.tris, 16);
    CheckSet(std::span<const Triangle>(bunny.tris).first(10), 64);
    const svmtest::Mesh dragon = svmtest::LoadMesh("external/3d/dragon_res4.obj.txt", "dragon_res4");
    if (!dragon.tris.empty()) CheckSet(dragon.tris, 64);
    const TriangleClusterSet empty = TriangleClusterSet::Build({}, {});
    CHECK(empty.Clusters().empty() && empty.ClusterBvh().nodes.empty());
    CHECK(CheckFlatBVHLayout(empty.ClusterBvh(), 0) == FlatBvhLayoutError::None);
    return svmtest::Finish("triangle_cluster_set");
}
