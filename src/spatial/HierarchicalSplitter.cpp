#include "nosp/spatial/HierarchicalSplitter.hpp"

#include <algorithm>
#include <cmath>
#include <limits>
#include <memory>
#include <vector>

namespace nosp::spatial {

// --- Constructors --------------------------------------------------------------

HierarchicalSplitter::HierarchicalSplitter() = default;

HierarchicalSplitter::HierarchicalSplitter(const HierarchicalSplitConfig& config)
    : config_(config) {}

// --- Configuration ------------------------------------------------------------

void HierarchicalSplitter::SetConfig(const HierarchicalSplitConfig& config) {
    config_ = config;
}

const HierarchicalSplitConfig& HierarchicalSplitter::GetConfig() const {
    return config_;
}

// --- Public Build Methods ------------------------------------------------------

std::shared_ptr<HierarchicalNode> HierarchicalSplitter::Build(
    std::span<const Triangle> triangles) {
    
    if (triangles.empty()) {
        return nullptr;
    }
    
    // Calculate root bounds from all triangles
    BoundingBox rootBounds;
    bool first = true;
    for (const auto& tri : triangles) {
        if (first) {
            rootBounds.min = tri.v0;
            rootBounds.max = tri.v0;
            first = false;
        }
        rootBounds.min.x = std::min(rootBounds.min.x, std::min(tri.v0.x, std::min(tri.v1.x, tri.v2.x)));
        rootBounds.min.y = std::min(rootBounds.min.y, std::min(tri.v0.y, std::min(tri.v1.y, tri.v2.y)));
        rootBounds.min.z = std::min(rootBounds.min.z, std::min(tri.v0.z, std::min(tri.v1.z, tri.v2.z)));
        rootBounds.max.x = std::max(rootBounds.max.x, std::max(tri.v0.x, std::max(tri.v1.x, tri.v2.x)));
        rootBounds.max.y = std::max(rootBounds.max.y, std::max(tri.v0.y, std::max(tri.v1.y, tri.v2.y)));
        rootBounds.max.z = std::max(rootBounds.max.z, std::max(tri.v0.z, std::max(tri.v1.z, tri.v2.z)));
    }
    
    return BuildWithBounds(triangles, rootBounds);
}

std::shared_ptr<HierarchicalNode> HierarchicalSplitter::BuildWithBounds(
    std::span<const Triangle> triangles,
    const BoundingBox& rootBounds) {
    
    if (triangles.empty()) {
        return nullptr;
    }
    
    // Create initial indices
    std::vector<std::uint32_t> indices(triangles.size());
    for (std::uint32_t i = 0; i < static_cast<std::uint32_t>(triangles.size()); ++i) {
        indices[i] = i;
    }
    
    // Build recursively
    auto root = std::make_shared<HierarchicalNode>();
    root->bounds = rootBounds;
    root->triangleIndices = std::vector<std::uint32_t>(indices.begin(), indices.end());
    root->depth = 0;
    
    // Recursively split the root
    BuildRecursive(triangles, indices, rootBounds, 0);
    
    return root;
}

// --- Recursive Build -----------------------------------------------------------

std::shared_ptr<HierarchicalNode> HierarchicalSplitter::BuildRecursive(
    std::span<const Triangle> triangles,
    std::span<const std::uint32_t> triangleIndices,
    const BoundingBox& bounds,
    std::size_t depth) {
    
    auto node = std::make_shared<HierarchicalNode>();
    node->bounds = bounds;
    node->triangleIndices.assign(triangleIndices.begin(), triangleIndices.end());
    node->depth = depth;
    
    // Calculate node cost (surface area * triangle count)
    node->cost = MeshSplitter::SurfaceArea(bounds) * static_cast<float>(triangleIndices.size());
    
    // Check if we should stop splitting
    if (ShouldStopSplitting(*node)) {
        node->isLeaf = true;
        return node;
    }
    
    // Try to split this node
    if (!SplitNode(node, triangles)) {
        node->isLeaf = true;
        return node;
    }
    
    // Recursively build children
    for (auto& child : node->children) {
        std::span<const std::uint32_t> childIndices(child->triangleIndices);
        child = BuildRecursive(triangles, childIndices, child->bounds, depth + 1);
    }
    
    return node;
}

// --- Node Splitting -------------------------------------------------------------

bool HierarchicalSplitter::SplitNode(
    std::shared_ptr<HierarchicalNode> node,
    std::span<const Triangle> triangles) {
    
    // Find the best split plane
    SplitCandidate candidate = FindBestSplit(*node, triangles);
    
    // If no valid split found, mark as leaf
    if (candidate.cost >= std::numeric_limits<float>::max()) {
        node->isLeaf = true;
        return false;
    }
    
    // Store the split plane
    node->splitPlane = candidate.plane;
    
    // Classify triangles based on the split plane
    std::vector<std::uint32_t> leftIndices;
    std::vector<std::uint32_t> rightIndices;
    
    for (std::uint32_t idx : node->triangleIndices) {
        if (static_cast<std::size_t>(idx) >= triangles.size()) {
            continue; // Safety check
        }
        
        const Triangle& tri = triangles[idx];
        Vector3 centroid = {
            (tri.v0.x + tri.v1.x + tri.v2.x) / 3.0f,
            (tri.v0.y + tri.v1.y + tri.v2.y) / 3.0f,
            (tri.v0.z + tri.v1.z + tri.v2.z) / 3.0f
        };
        
        if (candidate.plane.SignedDistance(centroid) >= 0.0f) {
            leftIndices.push_back(idx);
        } else {
            rightIndices.push_back(idx);
        }
    }
    
    // Validate the split
    if (leftIndices.empty() || rightIndices.empty()) {
        node->isLeaf = true;
        return false;
    }
    
    // Calculate child bounds
    BoundingBox leftBounds = MeshSplitter::ComputeStats(
        triangles, node->triangleIndices, static_cast<std::uint32_t>(leftIndices.size())).leftBox;
    BoundingBox rightBounds = MeshSplitter::ComputeStats(
        triangles, node->triangleIndices, static_cast<std::uint32_t>(leftIndices.size())).rightBox;
    
    // Create child nodes
    auto leftChild = std::make_shared<HierarchicalNode>();
    leftChild->bounds = leftBounds;
    leftChild->triangleIndices = leftIndices;
    leftChild->depth = node->depth + 1;
    
    auto rightChild = std::make_shared<HierarchicalNode>();
    rightChild->bounds = rightBounds;
    rightChild->triangleIndices = rightIndices;
    rightChild->depth = node->depth + 1;
    
    node->children.push_back(leftChild);
    node->children.push_back(rightChild);
    
    return true;
}

// --- Split Finding --------------------------------------------------------------

HierarchicalSplitter::SplitCandidate HierarchicalSplitter::FindBestSplit(
    const HierarchicalNode& node,
    std::span<const Triangle> triangles) const {
    
    SplitCandidate best;
    best.cost = std::numeric_limits<float>::max();
    
    if (config_.useOptimalOrientation && config_.useSpatialSplits) {
        // Try both oriented and axis-aligned splits
        SplitCandidate oriented = FindOptimalOrientedSplit(node, triangles);
        SplitCandidate axisAligned = FindBestAxisAlignedSplit(node, triangles);
        
        if (oriented.cost < axisAligned.cost) {
            best = oriented;
        } else {
            best = axisAligned;
        }
    } else if (config_.useOptimalOrientation) {
        best = FindOptimalOrientedSplit(node, triangles);
    } else {
        best = FindBestAxisAlignedSplit(node, triangles);
    }
    
    return best;
}

HierarchicalSplitter::SplitCandidate HierarchicalSplitter::FindOptimalOrientedSplit(
    const HierarchicalNode& node,
    std::span<const Triangle> triangles) const {
    
    SplitCandidate best;
    best.cost = std::numeric_limits<float>::max();
    
    // For now, fall back to axis-aligned splits
    // This is a placeholder for PCA-based orientation
    return FindBestAxisAlignedSplit(node, triangles);
}

HierarchicalSplitter::SplitCandidate HierarchicalSplitter::FindBestAxisAlignedSplit(
    const HierarchicalNode& node,
    std::span<const Triangle> triangles) const {
    
    SplitCandidate best;
    best.cost = std::numeric_limits<float>::max();
    
    const float parentArea = MeshSplitter::SurfaceArea(node.bounds);
    
    // Try all three axes
    for (int axis = 0; axis < 3; ++axis) {
        // Try multiple split positions
        const std::size_t numSplits = std::min<std::size_t>(10, node.triangleIndices.size());
        
        for (std::size_t i = 1; i < numSplits; ++i) {
            float t = static_cast<float>(i) / static_cast<float>(numSplits);
            
            SplitPlane plane = SplitPlane::AxisAligned(axis, node.bounds, t);
            
            // Classify triangles
            std::vector<std::uint32_t> tempIndices = node.triangleIndices;
            std::uint32_t leftCount = 0;
            
            MeshSplitter::ClassifyTriangles(plane, triangles, tempIndices, leftCount);
            
            // Compute stats
            SplitStats stats = MeshSplitter::ComputeStats(
                triangles, tempIndices, leftCount);
            
            // Validate split
            SplitReject reject = MeshSplitter::ValidateSplit(
                leftCount, stats.rightCount, MeshSplitter::kDefaultMinTriangleRatio);
            
            if (reject != SplitReject::None) {
                continue;
            }
            
            // Calculate SAH cost
            float cost = CalculateSAHCost(
                stats.leftBox, stats.rightBox,
                stats.leftCount, stats.rightCount,
                parentArea);
            
            if (cost < best.cost) {
                best.plane = plane;
                best.cost = cost;
                best.leftCount = stats.leftCount;
                best.rightCount = stats.rightCount;
            }
        }
    }
    
    return best;
}

// --- Cost Calculation -----------------------------------------------------------

float HierarchicalSplitter::CalculateSAHCost(
    const BoundingBox& leftBox,
    const BoundingBox& rightBox,
    std::uint32_t leftCount,
    std::uint32_t rightCount,
    float parentArea) const {
    
    // SAH cost = traversalCost + (leftArea / parentArea) * leftCount * intersectionCost
    //           + (rightArea / parentArea) * rightCount * intersectionCost
    
    const float leftArea = MeshSplitter::SurfaceArea(leftBox);
    const float rightArea = MeshSplitter::SurfaceArea(rightBox);
    
    if (parentArea <= 0.0f) {
        return std::numeric_limits<float>::max();
    }
    
    // Normalized areas
    const float normLeftArea = leftArea / parentArea;
    const float normRightArea = rightArea / parentArea;
    
    // Cost calculation using standard SAH formula
    // Ct = traversal cost, Ci = intersection cost
    const float traversalCost = 1.0f;  // Relative cost of traversing a node
    const float intersectionCost = 1.2f; // Relative cost of intersecting a primitive
    
    float cost = traversalCost;
    cost += normLeftArea * static_cast<float>(leftCount) * intersectionCost;
    cost += normRightArea * static_cast<float>(rightCount) * intersectionCost;
    
    return cost;
}

// --- Stopping Conditions ---------------------------------------------------------

bool HierarchicalSplitter::ShouldStopSplitting(const HierarchicalNode& node) const {
    switch (config_.stopCondition) {
        case SplitStopCondition::MIN_TRIANGLES:
            return node.TriangleCount() <= config_.minTriangles;
        
        case SplitStopCondition::MAX_DEPTH:
            return node.depth >= config_.maxDepth;
        
        case SplitStopCondition::COST_REDUCTION:
            // For cost reduction, we need parent cost comparison
            // This is simplified - in practice we'd track parent cost
            return node.depth >= config_.maxDepth; // Fallback to depth
        
        case SplitStopCondition::COMBINED:
            // All conditions must be met to continue splitting
            // So we stop if ANY condition is met
            return node.TriangleCount() <= config_.minTriangles ||
                   node.depth >= config_.maxDepth;
        
        default:
            return node.depth >= config_.maxDepth;
    }
}

// --- Tree Statistics -----------------------------------------------------------

std::size_t HierarchicalSplitter::GetTotalNodeCount(
    const std::shared_ptr<HierarchicalNode>& root) const {
    
    if (!root) {
        return 0;
    }
    
    std::size_t count = 1; // Count this node
    for (const auto& child : root->children) {
        count += GetTotalNodeCount(child);
    }
    return count;
}

std::size_t HierarchicalSplitter::GetLeafNodeCount(
    const std::shared_ptr<HierarchicalNode>& root) const {
    
    if (!root) {
        return 0;
    }
    
    if (root->IsLeaf()) {
        return 1;
    }
    
    std::size_t count = 0;
    for (const auto& child : root->children) {
        count += GetLeafNodeCount(child);
    }
    return count;
}

std::size_t HierarchicalSplitter::GetMaxDepth(
    const std::shared_ptr<HierarchicalNode>& root) const {
    
    if (!root) {
        return 0;
    }
    
    if (root->IsLeaf()) {
        return root->depth;
    }
    
    std::size_t maxChildDepth = 0;
    for (const auto& child : root->children) {
        maxChildDepth = std::max(maxChildDepth, GetMaxDepth(child));
    }
    return maxChildDepth;
}

// --- Query Methods --------------------------------------------------------------

void HierarchicalSplitter::QueryVisible(
    const std::shared_ptr<HierarchicalNode>& root,
    const Frustum& frustum,
    std::vector<std::uint32_t>& visibleOutput) const {
    
    if (!root) {
        return;
    }
    
    // Check if node bounds intersect frustum
    if (!frustum.Intersects(root->bounds)) {
        return; // Node is outside frustum
    }
    
    // If leaf, add all triangles
    if (root->IsLeaf()) {
        visibleOutput.insert(visibleOutput.end(), 
                            root->triangleIndices.begin(), 
                            root->triangleIndices.end());
        return;
    }
    
    // Recursively query children
    for (const auto& child : root->children) {
        QueryVisible(child, frustum, visibleOutput);
    }
}

// --- Validation ----------------------------------------------------------------

bool HierarchicalSplitter::ValidateTree(
    const std::shared_ptr<HierarchicalNode>& root) const {
    
    if (!root) {
        return false;
    }
    
    // Check root properties
    if (root->depth != 0) {
        return false;
    }
    
    // Recursively validate
    return ValidateTreeRecursive(root);
}

// --- Private Validation Helper --------------------------------------------------

bool HierarchicalSplitter::ValidateTreeRecursive(
    const std::shared_ptr<HierarchicalNode>& node) const {
    
    // Check children depth
    for (const auto& child : node->children) {
        if (child->depth != node->depth + 1) {
            return false;
        }
    }
    
    // Check leaf nodes have no children
    if (node->IsLeaf() && !node->children.empty()) {
        return false;
    }
    
    // Check non-leaf nodes have exactly 2 children
    if (!node->IsLeaf() && node->children.size() != 2) {
        return false;
    }
    
    // Recursively validate children
    for (const auto& child : node->children) {
        if (!ValidateTreeRecursive(child)) {
            return false;
        }
    }
    
    return true;
}

} // namespace nosp::spatial
