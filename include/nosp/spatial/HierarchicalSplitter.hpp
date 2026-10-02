#pragma once

#include "nosp/Core.hpp"
#include "nosp/spatial/MeshSplitter.hpp"
#include "nosp/spatial/SpatialIndex.hpp"
#include "nosp/spatial/PartitionConfigSchema.hpp"

#include <cstdint>
#include <memory>
#include <span>
#include <vector>

namespace nosp::spatial {

/// Stopping condition for hierarchical splitting
enum class SplitStopCondition {
    MIN_TRIANGLES,      ///< Stop when node has fewer than minTriangles
    MAX_DEPTH,          ///< Stop when reaching max depth
    COST_REDUCTION,     ///< Stop when cost reduction falls below threshold
    COMBINED            ///< All conditions must be met to continue
};

/// Configuration for hierarchical splitting
struct HierarchicalSplitConfig {
    std::size_t minTriangles = 10;       ///< Minimum triangles per node to continue splitting
    std::size_t maxDepth = 8;            ///< Maximum recursion depth (depth >= 2)
    float costReductionFloor = 0.01f;   ///< Minimum cost reduction percentage to continue (0.0-1.0)
    SplitStopCondition stopCondition = SplitStopCondition::COMBINED;
    
    // Orientation options
    bool useOptimalOrientation = true;  ///< Use PCA-based optimal orientation
    bool useSpatialSplits = false;       ///< Use spatial splits (vs object median)
};

/// Node in the hierarchical split tree
struct HierarchicalNode {
    BoundingBox bounds;                 ///< Bounding box of this node
    std::vector<std::uint32_t> triangleIndices;  ///< Indices of triangles in this node
    std::vector<std::shared_ptr<HierarchicalNode>> children;  ///< Child nodes (0, 1, or 2)
    SplitPlane splitPlane;              ///< Split plane used to create children
    std::size_t depth = 0;               ///< Depth in the tree (root = 0)
    float cost = 0.0f;                   ///< SAH cost of this node
    bool isLeaf = false;                ///< Whether this is a leaf node
    
    /// Check if this node is a leaf
    [[nodiscard]] bool IsLeaf() const noexcept { return children.empty(); }
    
    /// Get the number of triangles in this node
    [[nodiscard]] std::size_t TriangleCount() const noexcept { return triangleIndices.size(); }
};

/// Hierarchical multi-level splitter for recursive oriented tree partitioning
/// 
/// Extends 2-way mesh slicing into multi-level recursive oriented tree partitioning
/// with depth >= 2 and customizable stopping conditions (min triangles, max depth,
/// cost reduction floor).
class HierarchicalSplitter {
public:
    /// Constructor with default configuration
    HierarchicalSplitter();
    
    /// Constructor with custom configuration
    explicit HierarchicalSplitter(const HierarchicalSplitConfig& config);
    
    /// Set the configuration
    void SetConfig(const HierarchicalSplitConfig& config);
    
    /// Get the current configuration
    const HierarchicalSplitConfig& GetConfig() const;
    
    /// Build hierarchical tree from input triangles
    /// @param triangles Input triangles
    /// @return Root node of the hierarchical tree
    std::shared_ptr<HierarchicalNode> Build(
        std::span<const Triangle> triangles);
    
    /// Build hierarchical tree with explicit bounds
    /// @param triangles Input triangles
    /// @param rootBounds Bounding box for the root node
    /// @return Root node of the hierarchical tree
    std::shared_ptr<HierarchicalNode> BuildWithBounds(
        std::span<const Triangle> triangles,
        const BoundingBox& rootBounds);
    
    /// Split a single node into children
    /// @param node Node to split
    /// @param triangles All triangles (for reference)
    /// @return true if split was successful
    bool SplitNode(
        std::shared_ptr<HierarchicalNode> node,
        std::span<const Triangle> triangles);
    
    /// Find the best split plane for a node using SAH
    /// @param node Node to find split for
    /// @param triangles All triangles
    /// @return Best split plane and its cost
    struct SplitCandidate {
        SplitPlane plane;
        float cost = std::numeric_limits<float>::max();
        std::uint32_t leftCount = 0;
        std::uint32_t rightCount = 0;
    };
    
    SplitCandidate FindBestSplit(
        const HierarchicalNode& node,
        std::span<const Triangle> triangles) const;
    
    /// Calculate SAH cost for a potential split
    /// @param leftBox Left child bounding box
    /// @param rightBox Right child bounding box
    /// @param leftCount Number of triangles in left child
    /// @param rightCount Number of triangles in right child
    /// @param parentArea Parent node surface area
    /// @return SAH cost of the split
    float CalculateSAHCost(
        const BoundingBox& leftBox,
        const BoundingBox& rightBox,
        std::uint32_t leftCount,
        std::uint32_t rightCount,
        float parentArea) const;
    
    /// Check if splitting should stop for a node
    /// @param node Node to check
    /// @return true if splitting should stop
    bool ShouldStopSplitting(const HierarchicalNode& node) const;
    
    /// Get the total number of nodes in the tree
    std::size_t GetTotalNodeCount(const std::shared_ptr<HierarchicalNode>& root) const;
    
    /// Get the total number of leaf nodes
    std::size_t GetLeafNodeCount(const std::shared_ptr<HierarchicalNode>& root) const;
    
    /// Get the maximum depth of the tree
    std::size_t GetMaxDepth(const std::shared_ptr<HierarchicalNode>& root) const;
    
    /// Query visible triangles in the hierarchy (for testing)
    /// @param root Root node
    /// @param frustum Query frustum
    /// @param visibleOutput Output vector for visible triangle indices
    void QueryVisible(
        const std::shared_ptr<HierarchicalNode>& root,
        const Frustum& frustum,
        std::vector<std::uint32_t>& visibleOutput) const;
    
    /// Validate the tree structure
    /// @param root Root node
    /// @return true if tree is valid
    bool ValidateTree(const std::shared_ptr<HierarchicalNode>& root) const;

private:
    HierarchicalSplitConfig config_;
    
    /// Recursive tree validation helper
    bool ValidateTreeRecursive(const std::shared_ptr<HierarchicalNode>& node) const;
    
    /// Recursively build the tree
    std::shared_ptr<HierarchicalNode> BuildRecursive(
        std::span<const Triangle> triangles,
        std::span<const std::uint32_t> triangleIndices,
        const BoundingBox& bounds,
        std::size_t depth);
    
    /// Try to find optimal oriented split using PCA
    SplitCandidate FindOptimalOrientedSplit(
        const HierarchicalNode& node,
        std::span<const Triangle> triangles) const;
    
    /// Try axis-aligned splits
    SplitCandidate FindBestAxisAlignedSplit(
        const HierarchicalNode& node,
        std::span<const Triangle> triangles) const;
};

} // namespace nosp::spatial
