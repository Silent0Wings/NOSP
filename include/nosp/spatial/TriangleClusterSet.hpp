#pragma once

// TriangleClusterSet — 64-triangle clusters and a BVH over them.
// Contract owner: plan_svm_curved_occlusion_split.md Stage 1 Item 1 (shared with
// idea 19 Item 7b).
//
// BUILD (load time, allocates):
//   1. Morton code (10 bits per axis) of each triangle centroid, normalised to
//      the centroid bounds; a stable sort by (code, index) gives the
//      permutation, so the order is deterministic.
//   2. Contiguous runs of `trianglesPerCluster` sorted triangles form the
//      clusters (the last run may be shorter). Boxes are tight over the
//      triangle vertices. `centroid` is the mean of the member triangle
//      centroids, and `radius` the largest vertex distance from it.
//   3. A binned-SAH BVH over the cluster boxes, ONE cluster per leaf, in the
//      `FlatBVH` layout of TraversalKernel.hpp (children of an internal node at
//      leftOrFirst and leftOrFirst + 1; leaf primIndices index CLUSTERS).
//
// The source triangles are never modified or reordered: TrianglePermutation()
// maps sorted position -> original triangle index, and ClusterOfTriangle()
// maps an original index -> its cluster.

#include "nosp/Core.hpp"
#include "nosp/spatial/TraversalKernel.hpp" // Triangle, FlatBVH

#include <cstdint>
#include <span>
#include <vector>

namespace nosp::spatial {

struct ClusterConfig {
    std::uint32_t trianglesPerCluster = 64;
};

struct Cluster {
    std::uint32_t firstTri = 0;   ///< first sorted position (index into TrianglePermutation())
    std::uint32_t triCount = 0;
    BoundingBox box{};
    Vector3 centroid{ 0.0f, 0.0f, 0.0f };
    float radius = 0.0f;
};

class TriangleClusterSet {
public:
    [[nodiscard]] static TriangleClusterSet Build(std::span<const Triangle> tris,
                                                  const ClusterConfig& cfg = {});

    [[nodiscard]] std::span<const Cluster> Clusters() const noexcept { return clusters_; }
    [[nodiscard]] std::span<const std::uint32_t> TrianglePermutation() const noexcept { return perm_; }
    [[nodiscard]] std::span<const std::uint32_t> ClusterOfTriangle() const noexcept { return clusterOf_; }
    [[nodiscard]] const FlatBVH& ClusterBvh() const noexcept { return bvh_; }
    [[nodiscard]] std::uint32_t TrianglesPerCluster() const noexcept { return perCluster_; }

    /// Cluster centroids in cluster order (the "unit points" of the field).
    [[nodiscard]] std::vector<Vector3> Centroids() const;

private:
    std::vector<Cluster> clusters_;
    std::vector<std::uint32_t> perm_;
    std::vector<std::uint32_t> clusterOf_;
    FlatBVH bvh_;
    std::uint32_t perCluster_ = 64;
};

} // namespace nosp::spatial
