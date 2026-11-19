# Candidate Spatial Libraries & View-Conditioned Parameter Experiments
## Integrating Indexicon, OrthoTree (attcs/Octree), and TinyBVH for NOSP

> **Core Objective**: Evaluate and integrate candidate C++ spatial partitioning libraries (`Indexicon`, `attcs/Octree`, `tinybvh`) into a unified parametric benchmarking and neural prediction harness.

---

## 1. Candidate Library Evaluation Matrix

| Library | Included Structures | Fit for NOSP Engine | Integration Location | Primary Limitation |
|---|---|---|---|---|
| **[Indexicon Spatial Library](https://github.com/psimatis/Indexicon-Spatial-Library)** | R-tree (MBR & Point), Quadtree (standard & MX-CIF), KD-tree, Octree | **Best for clean, modifiable parameter experiments** | `external/Indexicon-Spatial-Library-main/indexes/` | Not a hardware ray-tracing BVH; designed as a spatial index |
| **[attcs/Octree](https://github.com/attcs/Octree)** (OrthoTree) | Octree, Quadtree, $N$-dim Orthotree, Loose BVH, KD-tree, R*-tree | **Best broad collection of spatial structures in one library** | `external/Octree/` | Generic $N$-dimensional templates require adapter wrapping |
| **[tinybvh](https://github.com/jbikker/tinybvh)** | Standard BVH, Binned SAH, Spatial Splits (SBVH), Wide BVH (CWBVH) | **Best for ray-tracing traversal and GPU rendering optimization** | `external/bvh/` or vendored | BVH-specialized; does not provide Quadtrees or R-trees |
| **[madmann91/bvh](https://github.com/madmann91/bvh)** | Modern C++20 header-only SAH BVH builder & traverser | **Current default Raylib BVH backend** | `external/bvh/` | Focuses strictly on binary bounding volume hierarchies |
| **[queelius/sparse_spatial_hash](https://github.com/queelius/sparse_spatial_hash)** | $\mathcal{O}(1)$ sparse hash grid | **Uniform grid baseline** | `external/sparse_spatial_hash/` | Unbounded spatial domain; no hierarchical pruning |

---

## 2. Parameterized Configuration Architecture

The goal of NOSP is to predict the optimal construction parameters for a given camera viewpoint $v$:

```mermaid
flowchart LR
    Cam["Camera View v\n+ Geometry Stats"] --> Model["Neural Predictor\n(MLP / LUT)"]
    Model --> Config["PartitionConfig\n- bucketSize\n- maxDepth\n- binCount\n- splitAngle (θ)\n- looseness"]
    Config --> Adapter["ISpatialPartition Adapter\n(Indexicon / OrthoTree / BVH)"]
    Adapter --> Traversal["Ray Frustum Query\n& Traversal Benchmarking"]
```

### 2.1. Unified `PartitionConfig` Struct

```cpp
#pragma once
#include <cstddef>
#include <cstdint>

namespace nosp::spatial {

struct PartitionConfig {
    // Structural constraints
    std::size_t bucketSize = 8;        // Max primitives per leaf before subdivision
    std::size_t maxDepth = 12;         // Recursion depth ceiling
    std::size_t binCount = 16;         // SAH candidate bin evaluation count
    
    // Heuristic & cost weights
    float traversalCost = 1.0f;       // Ct: Relative cost of node traversal
    float intersectionCost = 1.2f;    // Ci: Relative cost of primitive intersection
    float loosenessFactor = 1.0f;     // Node boundary expansion multiplier (1.0 = tight, 1.5 = loose)
    float spatialSplitAlpha = 0.5f;   // SBVH blend (0.0 = full spatial splits, 1.0 = pure object splits)

    // Orientation control
    float splitAngleRadians = 0.0f;   // Continuous orientation angle for rotated partitioning
};

struct PartitionResult {
    double buildTimeMs = 0.0;
    double queryTimeMs = 0.0;
    std::uint64_t nodeTests = 0;
    std::uint64_t primitiveTests = 0;
    std::uint64_t memoryBytes = 0;
    std::uint64_t duplicateReferences = 0;
    std::size_t visibleCount = 0;
};

} // namespace nosp::spatial
```

---

## 3. The Local Coordinate Transform Technique (Rotated Axis-Aligned Partitioning)

### The Challenge:
Most production spatial partitioning libraries (including `Indexicon`, `attcs/Octree`, and standard BVHs) only support **axis-aligned splits**. They do not natively accept arbitrary plane angles $\theta$.

### The Solution:
Rather than re-implementing complex spatial trees from scratch to support arbitrary angled planes, **transform the coordinate system before building the tree**:

```cpp
#include "raymath.h"
#include <span>
#include <vector>

namespace nosp::spatial {

struct OrientedTreeWrapper {
    Matrix rotationMatrix;
    Matrix invRotationMatrix;

    // 1. Transform geometry into predicted split coordinates
    std::vector<Vector3> transformPrimitives(std::span<const Vector3> points, float splitAngleYaw) {
        rotationMatrix = MatrixRotateY(-splitAngleYaw);
        invRotationMatrix = MatrixInvert(rotationMatrix);

        std::vector<Vector3> localPoints;
        localPoints.reserve(points.size());
        for (const auto& p : points) {
            localPoints.push_back(Vector3Transform(p, rotationMatrix));
        }
        return localPoints;
    }

    // 2. Transform camera frustum or query ray into the same local coordinate system
    Ray transformRay(Ray worldRay) const {
        return Ray{
            Vector3Transform(worldRay.position, rotationMatrix),
            Vector3Transform(worldRay.direction, rotationMatrix)
        };
    }
};

} // namespace nosp::spatial
```

#### Why This Technique is Powerful:
1. **Zero Library Modification**: Allows immediate reuse of highly optimized, single-file C++ templates from `Indexicon` (`kdtree.hpp`, `quadtree.hpp`, `rtree_mbr.hpp`) and `attcs/Octree` (`orthotree.h`).
2. **True Orientation Experiments**: Effectively tests whether rotating the partition grid to align with the camera trajectory reduces ray-box traversal costs and overdraw.
3. **Identical SIMD Acceleration**: Hardware-accelerated axis-aligned ray-box tests remain 100% vectorizable because the rotation happens outside the query loop.

---

## 4. Indexicon Integration & Unified Adapter Interface

`Indexicon-Spatial-Library-main.zip` is extracted into [`external/Indexicon-Spatial-Library-main/indexes/`](../../external/Indexicon-Spatial-Library-main/indexes) and included in `CMakeLists.txt`.

> **Implementation note (2026-11-09):** the code differs from the sketches in this document. There is no `ISpatialPartition` type; the adapters implement `SpatialIndex` directly. They are `IndexiconKDTreeIndex`, `IndexiconQuadtreeIndex` and `IndexiconRTreeMBRIndex` in `include/nosp/spatial/IndexiconAdapters.hpp`. `PartitionConfig` and `PartitionResult` are defined in `include/nosp/spatial/PartitionConfigSchema.hpp`, so check the fields there before relying on the structs below. The Indexicon pin (with a local patch) is recorded in `external/dependency.md`.

### Adapter Example for Indexicon KD-Tree:

```cpp
#include "kdtree.hpp"
#include "nosp/spatial/SpatialIndex.hpp"

namespace nosp::spatial {

class IndexiconKDTreeAdapter : public SpatialIndex {
public:
    void Build(std::span<const BoundingBox> bounds) override {
        // Build Indexicon KD-Tree using configured bucket size and max depth
    }

    void Query(const Frustum& frustum, std::vector<std::size_t>& visibleOut) const override {
        // Query frustum bounding volume against Indexicon hierarchy
    }

    std::size_t MemoryUsage() const override {
        return sizeof(*this);
    }
};

} // namespace nosp::spatial
```

---

## 5. Staged Experimental Progression

1. **Step 1 — Baseline Comparison**:
   - Compare `attcs/Octree` vs. `Indexicon KD-Tree` vs. `Indexicon R-Tree` vs. `madmann91/bvh` under identical camera orbit trajectories.
2. **Step 2 — Parametric Tuning Sweep**:
   - Sweep `bucketSize` $\in [2, 32]$ and `maxDepth` $\in [4, 16]$ to observe latency curves.
3. **Step 3 — Neural Parameter Prediction**:
   - Train `Model 1` to predict optimal `(bucketSize, maxDepth, splitAngle)` for each camera angle $\theta$ and evaluate traversal speedups.
