// tiny_bvh.h - Single-header Binned-SAH BVH construction and traversal library
// Reference implementation based on Jacco Bikker (jbikker/tinybvh)
// Apache-2.0 License

#pragma once

#include <vector>
#include <cmath>
#include <cstdint>
#include <cstddef>
#include <algorithm>
#include <limits>

namespace tinybvh {

struct bvhvec3 {
    float x = 0.0f, y = 0.0f, z = 0.0f;
    constexpr bvhvec3() = default;
    constexpr bvhvec3(float _x, float _y, float _z) : x(_x), y(_y), z(_z) {}
};

inline bvhvec3 fminf(const bvhvec3& a, const bvhvec3& b) noexcept {
    return { std::min(a.x, b.x), std::min(a.y, b.y), std::min(a.z, b.z) };
}

inline bvhvec3 fmaxf(const bvhvec3& a, const bvhvec3& b) noexcept {
    return { std::max(a.x, b.x), std::max(a.y, b.y), std::max(a.z, b.z) };
}

struct bvhaabb {
    bvhvec3 bmin{ 1e30f, 1e30f, 1e30f };
    bvhvec3 bmax{ -1e30f, -1e30f, -1e30f };

    void Grow(const bvhvec3& p) noexcept {
        bmin = fminf(bmin, p);
        bmax = fmaxf(bmax, p);
    }
    void Grow(const bvhaabb& b) noexcept {
        bmin = fminf(bmin, b.bmin);
        bmax = fmaxf(bmax, b.bmax);
    }
    [[nodiscard]] float HalfArea() const noexcept {
        const float eX = std::max(0.0f, bmax.x - bmin.x);
        const float eY = std::max(0.0f, bmax.y - bmin.y);
        const float eZ = std::max(0.0f, bmax.z - bmin.z);
        return eX * (eY + eZ) + eY * eZ;
    }
};

struct BVHNode {
    bvhvec3 aabbMin{ 1e30f, 1e30f, 1e30f };
    uint32_t leftFirst = 0; // If leaf: first prim index in primIndices; If inner: left child node index
    bvhvec3 aabbMax{ -1e30f, -1e30f, -1e30f };
    uint32_t count = 0;     // Number of primitives in leaf (0 for inner nodes)

    [[nodiscard]] bool is_leaf() const noexcept { return count > 0; }
};

class BVH {
public:
    std::vector<BVHNode> nodes;
    std::vector<uint32_t> primIndices;
    std::vector<bvhaabb> primAabbs;
    std::vector<bvhvec3> primCenters;

    void Build(const bvhaabb* aabbs, uint32_t primCount, uint32_t bins = 16, uint32_t maxLeafSize = 8) {
        nodes.clear();
        primIndices.clear();
        primAabbs.clear();
        primCenters.clear();

        if (primCount == 0) {
            return;
        }

        primIndices.resize(primCount);
        primAabbs.resize(primCount);
        primCenters.resize(primCount);

        for (uint32_t i = 0; i < primCount; ++i) {
            primIndices[i] = i;
            primAabbs[i] = aabbs[i];
            primCenters[i] = {
                (aabbs[i].bmin.x + aabbs[i].bmax.x) * 0.5f,
                (aabbs[i].bmin.y + aabbs[i].bmax.y) * 0.5f,
                (aabbs[i].bmin.z + aabbs[i].bmax.z) * 0.5f
            };
        }

        nodes.reserve(primCount * 2);
        nodes.emplace_back(); // Root node at index 0

        BVHNode& root = nodes[0];
        root.leftFirst = 0;
        root.count = primCount;
        UpdateNodeBounds(0);

        Subdivide(0, bins, maxLeafSize);
    }

private:
    void UpdateNodeBounds(uint32_t nodeIdx) {
        BVHNode& node = nodes[nodeIdx];
        node.aabbMin = { 1e30f, 1e30f, 1e30f };
        node.aabbMax = { -1e30f, -1e30f, -1e30f };
        const uint32_t first = node.leftFirst;
        const uint32_t last = first + node.count;
        for (uint32_t i = first; i < last; ++i) {
            const auto& aabb = primAabbs[primIndices[i]];
            node.aabbMin = fminf(node.aabbMin, aabb.bmin);
            node.aabbMax = fmaxf(node.aabbMax, aabb.bmax);
        }
    }

    struct Bin {
        bvhaabb bounds;
        uint32_t count = 0;
    };

    void Subdivide(uint32_t nodeIdx, uint32_t binCount, uint32_t maxLeafSize) {
        BVHNode& node = nodes[nodeIdx];
        if (node.count <= maxLeafSize) {
            return;
        }

        // Find optimal split using Binned SAH
        int bestAxis = -1;
        float bestPos = 0.0f;
        float bestCost = 1e30f;

        const float parentHalfArea = bvhaabb{ node.aabbMin, node.aabbMax }.HalfArea();
        const float noSplitCost = static_cast<float>(node.count);

        for (int axis = 0; axis < 3; ++axis) {
            float minC = 1e30f, maxC = -1e30f;
            const uint32_t first = node.leftFirst;
            const uint32_t last = first + node.count;
            for (uint32_t i = first; i < last; ++i) {
                const float c = (axis == 0) ? primCenters[primIndices[i]].x
                              : (axis == 1) ? primCenters[primIndices[i]].y
                                            : primCenters[primIndices[i]].z;
                minC = std::min(minC, c);
                maxC = std::max(maxC, c);
            }

            if (maxC - minC < 1e-5f) {
                continue;
            }

            std::vector<Bin> bins(binCount);
            const float scale = static_cast<float>(binCount) / (maxC - minC);

            for (uint32_t i = first; i < last; ++i) {
                const uint32_t pIdx = primIndices[i];
                const float c = (axis == 0) ? primCenters[pIdx].x
                              : (axis == 1) ? primCenters[pIdx].y
                                            : primCenters[pIdx].z;
                int bIdx = std::clamp(static_cast<int>((c - minC) * scale), 0, static_cast<int>(binCount - 1));
                bins[bIdx].count++;
                bins[bIdx].bounds.Grow(primAabbs[pIdx]);
            }

            // Gather prefix and postfix bounds
            std::vector<bvhaabb> leftAabbs(binCount);
            std::vector<uint32_t> leftCounts(binCount);
            bvhaabb curLeft;
            uint32_t curLeftCount = 0;
            for (uint32_t b = 0; b < binCount; ++b) {
                curLeft.Grow(bins[b].bounds);
                curLeftCount += bins[b].count;
                leftAabbs[b] = curLeft;
                leftCounts[b] = curLeftCount;
            }

            bvhaabb curRight;
            uint32_t curRightCount = 0;
            for (int b = static_cast<int>(binCount) - 1; b >= 1; --b) {
                curRight.Grow(bins[b].bounds);
                curRightCount += bins[b].count;
                const float leftArea = leftAabbs[b - 1].HalfArea();
                const float rightArea = curRight.HalfArea();
                const float cost = 1.0f + (leftCounts[b - 1] * leftArea + curRightCount * rightArea) / parentHalfArea;

                if (cost < bestCost) {
                    bestCost = cost;
                    bestAxis = axis;
                    bestPos = minC + (static_cast<float>(b) / scale);
                }
            }
        }

        // If split does not improve cost, terminate as leaf
        if (bestCost >= noSplitCost || bestAxis == -1) {
            return;
        }

        // Partition in-place
        int i = static_cast<int>(node.leftFirst);
        int j = i + static_cast<int>(node.count) - 1;

        while (i <= j) {
            const float c = (bestAxis == 0) ? primCenters[primIndices[i]].x
                          : (bestAxis == 1) ? primCenters[primIndices[i]].y
                                            : primCenters[primIndices[i]].z;
            if (c < bestPos) {
                ++i;
            } else {
                std::swap(primIndices[i], primIndices[j]);
                --j;
            }
        }

        const uint32_t leftCount = static_cast<uint32_t>(i - static_cast<int>(node.leftFirst));
        if (leftCount == 0 || leftCount == node.count) {
            return; // Degenerate partition fallback
        }

        // Create child nodes
        const uint32_t leftChildIdx = static_cast<uint32_t>(nodes.size());
        nodes.emplace_back(); // Left child
        nodes.emplace_back(); // Right child

        // Reference can be invalidated after vector reallocation
        BVHNode& parent = nodes[nodeIdx];
        const uint32_t leftFirst = parent.leftFirst;
        const uint32_t totalCount = parent.count;
        parent.leftFirst = leftChildIdx;
        parent.count = 0; // Mark parent as inner node

        nodes[leftChildIdx].leftFirst = leftFirst;
        nodes[leftChildIdx].count = leftCount;
        UpdateNodeBounds(leftChildIdx);

        nodes[leftChildIdx + 1].leftFirst = leftFirst + leftCount;
        nodes[leftChildIdx + 1].count = totalCount - leftCount;
        UpdateNodeBounds(leftChildIdx + 1);

        Subdivide(leftChildIdx, binCount, maxLeafSize);
        Subdivide(leftChildIdx + 1, binCount, maxLeafSize);
    }
};

} // namespace tinybvh
