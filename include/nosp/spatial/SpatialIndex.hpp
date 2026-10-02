#pragma once

#include "nosp/Core.hpp"
#include <memory>
#include <span>
#include <vector>

namespace nosp::spatial {

struct PartitionConfig; // defined in PartitionConfigSchema.hpp (ctors take it by const&)

struct FrustumPlane {
    Vector3 normal;
    float distance;

    [[nodiscard]] constexpr float SignedDistance(Vector3 point) const noexcept {
        return (normal.x * point.x + normal.y * point.y + normal.z * point.z) + distance;
    }
};

struct Frustum {
    FrustumPlane planes[6]; // Left, Right, Bottom, Top, Near, Far

    [[nodiscard]] bool Intersects(const BoundingBox& box) const noexcept {
        for (const auto& plane : planes) {
            // Compute positive vertex (p-vertex) in direction of plane normal
            Vector3 p = {
                (plane.normal.x >= 0.0f) ? box.max.x : box.min.x,
                (plane.normal.y >= 0.0f) ? box.max.y : box.min.y,
                (plane.normal.z >= 0.0f) ? box.max.z : box.min.z
            };

            if (plane.SignedDistance(p) < 0.0f) {
                return false; // Entirely outside this plane
            }
        }
        return true;
    }
};

class SpatialIndex {
public:
    virtual ~SpatialIndex() = default;

    /// Build spatial acceleration structure over input bounding boxes
    virtual void Build(std::span<const BoundingBox> objects) = 0;

    /// Update bounding box of dynamic object
    virtual void Update(std::size_t id, const BoundingBox& bounds) = 0;

    /// Query visible object indices intersecting camera viewing frustum
    virtual void Query(const Frustum& frustum, std::vector<std::size_t>& visibleOutput) const = 0;

    /// Return estimated memory usage in bytes
    [[nodiscard]] virtual std::size_t MemoryUsage() const = 0;

    /// Human-readable backend name
    [[nodiscard]] virtual const char* Name() const noexcept = 0;
};

// ---------------------------------------------------------------------------
// Baseline static partition suite (plan_baseline_static_partitioner.md §3).
// Four backends, ONE interface: every Query returns EXACTLY the oracle's
// visible set in ascending id order — only performance differs (todo L413).
// Contract: zero heap allocations in Query() after one warm-up call;
// MemoryUsage() reports reserved capacity; update semantics documented in
// each Name() (todo L420-L421). Degenerate inputs never throw.
// ---------------------------------------------------------------------------

/// Linear Frustum::Intersects over every box — ground-truth oracle.
/// Output is sorted ascending for direct set comparison (todo L415).
class BruteForceIndex final : public SpatialIndex {
public:
    BruteForceIndex() = default;
    explicit BruteForceIndex(const PartitionConfig& cfg);
    void Build(std::span<const BoundingBox> objects) override;
    void Update(std::size_t id, const BoundingBox& bounds) override;
    void Query(const Frustum& frustum, std::vector<std::size_t>& visibleOutput) const override;
    [[nodiscard]] std::size_t MemoryUsage() const override;
    [[nodiscard]] const char* Name() const noexcept override;

private:
    /// Object boxes in id order. Capacity is sized in Build() and never grows
    /// afterwards, which is what makes Query() allocation-free.
    std::vector<BoundingBox> boxes_;
};

// Implementation states of the three library-backed adapters, defined in the
// matching src/spatial/*.cpp. They are held through std::shared_ptr so this
// header never pulls the vendored headers (sparse_spatial_hash, OrthoTree,
// madmann91/bvh) into every translation unit that includes SpatialIndex.hpp —
// their include dirs are wired target-scoped — and so the implicit special
// members stay valid for an incomplete type (a copy would share one index;
// no caller copies these adapters).
namespace detail {
struct UniformGridState;
struct OctreeState;
struct BvhState;
} // namespace detail

/// Uniform grid over queelius/sparse_spatial_hash. Cell size derives from
/// the mean object extent at Build. Query gathers cells overlapping the
/// frustum AABB, dedupes with a generation-stamp vector (no std::set —
/// todo L416), exact-tests candidates, sorts ascending.
class UniformGridIndex final : public SpatialIndex {
public:
    UniformGridIndex();
    explicit UniformGridIndex(const PartitionConfig& cfg);
    void Build(std::span<const BoundingBox> objects) override;
    void Update(std::size_t id, const BoundingBox& bounds) override;
    void Query(const Frustum& frustum, std::vector<std::size_t>& visibleOutput) const override;
    [[nodiscard]] std::size_t MemoryUsage() const override;
    [[nodiscard]] const char* Name() const noexcept override;

private:
    /// Grid + every buffer sized in Build() (box copy, generation stamps) —
    /// see detail::UniformGridState. Keeping all scratch behind Build() is
    /// what makes Query() allocation-free (todo `zero-alloc-query-test`).
    std::shared_ptr<detail::UniformGridState> state_;
};

/// Box octree over attcs/OrthoTree. Query traverses with the shared plane
/// test at node level and the exact test at leaves (todo L417).
/// cfg.maxDepth -> tree depth, cfg.bucketSize -> leaf capacity.
class OctreeIndex final : public SpatialIndex {
public:
    OctreeIndex();
    explicit OctreeIndex(const PartitionConfig& cfg);
    void Build(std::span<const BoundingBox> objects) override;
    void Update(std::size_t id, const BoundingBox& bounds) override;
    void Query(const Frustum& frustum, std::vector<std::size_t>& visibleOutput) const override;
    [[nodiscard]] std::size_t MemoryUsage() const override;
    [[nodiscard]] const char* Name() const noexcept override;

private:
    /// Tree + scratch (box copy, stamps, traversal stack) — see
    /// detail::OctreeState. PartitionConfig is stored as scalars (not the
    /// struct) to keep the forward declaration contract of this header.
    std::shared_ptr<detail::OctreeState> state_;
    std::size_t maxDepth_ = 12;   ///< PartitionConfig::maxDepth default
    std::size_t bucketSize_ = 8;  ///< PartitionConfig::bucketSize default
};

/// madmann91/bvh v2 binned-SAH BVH over box centers plus an iterative
/// (explicit-stack) frustum-vs-node visitor using the shared plane test
/// (todo L418). cfg.binCount -> SAH bins, cfg.maxDepth -> build cap.
class BVHIndex final : public SpatialIndex {
public:
    BVHIndex();
    explicit BVHIndex(const PartitionConfig& cfg);
    void Build(std::span<const BoundingBox> objects) override;
    void Update(std::size_t id, const BoundingBox& bounds) override;
    void Query(const Frustum& frustum, std::vector<std::size_t>& visibleOutput) const override;
    [[nodiscard]] std::size_t MemoryUsage() const override;
    [[nodiscard]] const char* Name() const noexcept override;

private:
    /// BVH + scratch (box copy, stamps, traversal stack) — see
    /// detail::BvhState. cfg.maxDepth is deliberately not stored: bvh v2's
    /// BinnedSahBuilder::Config exposes no depth cap (see BVHIndex.cpp).
    std::shared_ptr<detail::BvhState> state_;
    std::size_t bucketSize_ = 8;        ///< PartitionConfig::bucketSize default
    std::size_t binCount_ = 16;         ///< PartitionConfig::binCount default
    float traversalCost_ = 1.0f;        ///< PartitionConfig::traversalCost default
    float intersectionCost_ = 1.2f;     ///< PartitionConfig::intersectionCost default
};

} // namespace nosp::spatial
