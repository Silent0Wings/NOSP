#pragma once

#include "nosp/spatial/PartitionConfigSchema.hpp"
#include "nosp/spatial/SpatialIndex.hpp"

#include <cstddef>
#include <memory>
#include <span>
#include <vector>

namespace nosp::spatial {

namespace detail {
struct IndexiconKDTreeState;
struct IndexiconQuadtreeState;
struct IndexiconRTreeState;
} // namespace detail

/// Adapter wrapping Indexicon's KDTree template.
class IndexiconKDTreeIndex final : public SpatialIndex {
public:
    IndexiconKDTreeIndex();
    explicit IndexiconKDTreeIndex(const PartitionConfig& cfg);
    ~IndexiconKDTreeIndex() override;

    IndexiconKDTreeIndex(const IndexiconKDTreeIndex& other);
    IndexiconKDTreeIndex& operator=(const IndexiconKDTreeIndex& other);
    IndexiconKDTreeIndex(IndexiconKDTreeIndex&&) noexcept = default;
    IndexiconKDTreeIndex& operator=(IndexiconKDTreeIndex&&) noexcept = default;

    void Build(std::span<const BoundingBox> objects) override;
    void Update(std::size_t id, const BoundingBox& bounds) override;
    void Query(const Frustum& frustum, std::vector<std::size_t>& visibleOutput) const override;
    [[nodiscard]] std::size_t MemoryUsage() const override;
    [[nodiscard]] const char* Name() const noexcept override;

private:
    std::shared_ptr<detail::IndexiconKDTreeState> state_;
};

/// Adapter wrapping Indexicon's Quadtree template (in XZ plane).
class IndexiconQuadtreeIndex final : public SpatialIndex {
public:
    IndexiconQuadtreeIndex();
    explicit IndexiconQuadtreeIndex(const PartitionConfig& cfg);
    ~IndexiconQuadtreeIndex() override;

    IndexiconQuadtreeIndex(const IndexiconQuadtreeIndex& other);
    IndexiconQuadtreeIndex& operator=(const IndexiconQuadtreeIndex& other);
    IndexiconQuadtreeIndex(IndexiconQuadtreeIndex&&) noexcept = default;
    IndexiconQuadtreeIndex& operator=(IndexiconQuadtreeIndex&&) noexcept = default;

    void Build(std::span<const BoundingBox> objects) override;
    void Update(std::size_t id, const BoundingBox& bounds) override;
    void Query(const Frustum& frustum, std::vector<std::size_t>& visibleOutput) const override;
    [[nodiscard]] std::size_t MemoryUsage() const override;
    [[nodiscard]] const char* Name() const noexcept override;

private:
    std::shared_ptr<detail::IndexiconQuadtreeState> state_;
};

/// Adapter wrapping Indexicon's RTree MBR template.
class IndexiconRTreeMBRIndex final : public SpatialIndex {
public:
    IndexiconRTreeMBRIndex();
    explicit IndexiconRTreeMBRIndex(const PartitionConfig& cfg);
    ~IndexiconRTreeMBRIndex() override;

    IndexiconRTreeMBRIndex(const IndexiconRTreeMBRIndex& other);
    IndexiconRTreeMBRIndex& operator=(const IndexiconRTreeMBRIndex& other);
    IndexiconRTreeMBRIndex(IndexiconRTreeMBRIndex&&) noexcept = default;
    IndexiconRTreeMBRIndex& operator=(IndexiconRTreeMBRIndex&&) noexcept = default;

    void Build(std::span<const BoundingBox> objects) override;
    void Update(std::size_t id, const BoundingBox& bounds) override;
    void Query(const Frustum& frustum, std::vector<std::size_t>& visibleOutput) const override;
    [[nodiscard]] std::size_t MemoryUsage() const override;
    [[nodiscard]] const char* Name() const noexcept override;

private:
    std::shared_ptr<detail::IndexiconRTreeState> state_;

    /// Read-only node export (VendoredExporters.hpp, defined in IndexiconAdapters.cpp).
    friend ExportResult ExportRTree(const IndexiconRTreeMBRIndex& index, CountedTree& out);
};

} // namespace nosp::spatial
