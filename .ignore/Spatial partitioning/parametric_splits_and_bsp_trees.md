# Parametric Spatial Partitioning & Split Orientation Control
## Quadtrees, KD-Trees, SAH-BVH, PCA-KD, and General BSP Trees

> **Core Objective**: Analyze spatial partitioning algorithms capable of exposing explicit parameters to control how 2D/3D objects and space are split, specifically addressing **split position**, **split orientation (angle)**, and **traversal efficiency**.

---

## 1. Executive Summary & Taxonomy

Spatial partitioning algorithms divide space to accelerate spatial queries (ray tracing, view frustum culling, collision detection, point location). The choice of algorithm and its exposed parameters depends on whether the system optimizes for:
1. **Object Count & Balance (Broad-phase, Culling)**: Balancing object counts per leaf (e.g., Quadtrees, Median KD-trees).
2. **Ray Traversal Cost (Rendering & Physics Acceleration)**: Minimizing expected ray-box intersection steps via Surface Area Heuristic (SAH-BVH, SAH-KD).
3. **Arbitrary Orientation & Geometry Alignment**: Partitioning along non-axis-aligned boundaries to align with geometry or view directions (PCA-KD, General BSP trees).

```mermaid
flowchart TD
    subgraph AxisAligned["Axis-Aligned Partitioning (Orientation Locked)"]
        Quad["Quadtree\n- 4 Quadrants\n- Tunable: Bucket, Depth, Loose Factor"]
        KD["KD-Tree\n- 1 Axis at a time\n- Tunable: Axis Rule, Median / SAH"]
        BVH["SAH-BVH / SBVH\n- Bounding Box Hierarchy\n- Tunable: Ct/Ci, Bin Count, Alpha"]
    end

    subgraph ArbitraryOriented["Oriented Partitioning (Orientation Controllable)"]
        PCA["PCA-Oriented KD-Tree\n- Splits along dominant eigenvector\n- O(N) cost per node"]
        BSP["General BSP Tree\n- Arbitrary hyperplane (Angle + Offset)\n- Full geometric freedom"]
    end

    AxisAligned --> |"Rotate split to fit data"| PCA
    AxisAligned --> |"Full continuous angle freedom"| BSP
```

---

## 2. Parametric 2D Structures (Axis-Aligned)

### 2.1. Quadtree (Simplest to Parameterize & Tune)
A quadtree recursively partitions a 2D bounding rectangle into 4 child quadrants (NW, NE, SW, SE).

#### Key Exposed Parameters:
- `bucketSize` / `maxObjectsPerNode`: Maximum primitive count before triggering subdivision (typically 4–16).
- `maxDepth`: Recursion depth ceiling preventing degenerate subdivision on clustered points (typically 6–12).
- `splitPoint`:
  - **Classic Region Quadtree**: Fixed midpoint $(x_{\text{mid}}, y_{\text{mid}}) = \frac{1}{2}(\mathbf{b}_{\min} + \mathbf{b}_{\max})$.
  - **Dynamic / Content-Driven Quadtree**: Tunable cut coordinates $(\hat{x}, \hat{y})$ placed at median or centroid of contained objects.
- `looseFactor`: Expands node bounding boxes by a multiplier $\kappa \in [1.0, 2.0]$ (e.g., 1.5×) so primitives straddling the split line do not require dual insertion or fragmentation.

```cpp
struct QuadtreeConfig {
    std::size_t maxObjectsPerNode = 8;
    std::size_t maxDepth = 8;
    float looseFactor = 1.25f;
    bool contentDrivenSplit = true;
};
```

---

### 2.2. KD-Tree (Continuous 1D Split Position)
A KD-tree splits space along one orthogonal axis at a time, cycling through axes or picking the axis with largest spatial extent.

#### Key Exposed Parameters:
- `axisSelectionRule`: Round-robin cycling ($X \to Y \to X$), or maximum spatial spread $\arg\max_k (\mathbf{b}_{\max, k} - \mathbf{b}_{\min, k})$.
- `splitPosition`:
  - **Spatial Median**: $t = \frac{1}{2}(b_{\min} + b_{\max})$ (uniform spatial subdivision).
  - **Object Median**: Median centroid (guarantees balanced tree, ideal for $k$-NN search).
  - **Surface Area Heuristic (SAH)**: Minimizes expected traversal cost:
    $$C_{\text{SAH}}(t) = C_t + C_i \left( \frac{\text{SA}(L)}{\text{SA}(P)} N_L + \frac{\text{SA}(R)}{\text{SA}(P)} N_R \right)$$
- `minLeafPrimitives` & `costTerminationThreshold`: Terminates recursion when $C_{\text{SAH}}(t) \ge C_i \cdot N_{\text{parent}}$.

---

### 2.3. Bounding Volume Hierarchy (BVH) with SAH (Most Expressive for Traversal)
A BVH partitions primitives rather than space, bounding each subgroup with a tight Axis-Aligned Bounding Box (AABB).

#### Key Exposed Parameters:
- $C_t / C_i$ Ratio: Cost of traversing a BVH node versus intersecting a primitive. Increasing $C_t / C_i$ discourages deep splits.
- `binCount`: Number of centroid buckets (typically 8, 16, or 32) tested across each axis. Reduces evaluation from $\mathcal{O}(N^2)$ to $\mathcal{O}(B \cdot N)$.
- `alpha` ($\alpha \in [0, 1]$ in Spatial-Split BVH / SBVH):
  - $\alpha = 1.0$: Pure object split (primitives partitioned without duplication).
  - $\alpha = 0.0$: Full spatial split (primitives straddling the boundary are clipped into child boxes).
  - Intermediate $\alpha$: Triggers spatial splitting only when child box overlap volume exceeds a threshold.
- `leafCostCutoff`: Direct threshold deciding when leaf generation outperforms further subdivision.

---

## 3. Controlling Split Orientation (Non-Axis-Aligned)

Standard Quadtrees and KD-trees are strictly locked to coordinate axes ($X, Y$). When scene geometry or view direction is diagonal, axis-aligned boxes exhibit significant "empty space waste" and overlapping bounding volumes.

```
       Axis-Aligned Split (KD-Tree)               Oriented Split (BSP Tree)
       Poor fit for diagonal cluster              Tight fit, zero empty void
       
       +-----------------------+                  +-----------------------+
       | *   *                 |                  | *   *      /          |
       |   *   *    [Void]     |                  |   *   *   /           |
       |-------+---------------+                  |          /   *   *    |
       |       |     *   *     |                  |         /      *   *  |
       | [Void]|       *   *   |                  |        /         *    |
       +-------+---------------+                  +-----------------------+
               |                                           / [Angle θ]
```

---

### 3.1. General Binary Space Partitioning (BSP) Tree

A BSP tree generalizes KD-trees by permitting the splitting hyperplane to point in **any arbitrary orientation**. In 2D, the partition is a line defined by a normal vector $\mathbf{n} = (\cos\theta, \sin\theta)$ and a scalar offset $d$:
$$\mathbf{n} \cdot \mathbf{x} - d = 0 \quad (\theta \in [0, \pi), \, d \in \mathbb{R})$$

#### Two Tunable Degrees of Freedom per Split:
1. **Orientation ($\theta$)**: The angle of the splitting line.
   - Can be aligned to existing polygon edges (Doom BSP style).
   - Can be derived from viewpoint trajectory (NOSP style).
   - Can be optimized via an angular sweep search.
2. **Position Offset ($d$)**: The displacement along the normal $\mathbf{n}$.

#### Traversal and Construction Trade-offs:

| Metric | Axis-Aligned (KD / BVH) | General BSP Tree |
|---|---|---|
| **Ray Node Intersection** | Single subtraction + multiplication (uses precomputed $1/d$) | Full vector dot product + division: $t = \frac{d - \mathbf{n} \cdot \mathbf{o}}{\mathbf{n} \cdot \mathbf{d}}$ |
| **SIMD Vectorization** | Trivially vectorized with AVX2/NEON ray-AABB tests | Branchy, requires general plane tests per node |
| **Build Search Space** | $\mathcal{O}(N)$ candidate positions along fixed axes | $\mathcal{O}(N^3)$ continuous angle + position search space |
| **Near/Far Ray Ordering** | Deterministic based on sign bit of ray direction | Requires testing sign of $\mathbf{n} \cdot \mathbf{d}_{\text{ray}}$ |

---

### 3.2. PCA-Oriented KD-Tree (The Practical Compromise)

A **Principal Component Analysis (PCA) KD-tree** provides orientation adaptability without paying the $\mathcal{O}(N^3)$ search cost of a general BSP tree:
1. At each node, compute the centroid mean $\bar{\mathbf{p}}$ and $2 \times 2$ covariance matrix $\mathbf{C}$ of contained primitives:
   $$\bar{\mathbf{p}} = \frac{1}{N} \sum_{i=1}^N \mathbf{p}_i, \quad \mathbf{C} = \frac{1}{N} \sum_{i=1}^N (\mathbf{p}_i - \bar{\mathbf{p}})(\mathbf{p}_i - \bar{\mathbf{p}})^T$$
2. Compute the dominant eigenvector $\mathbf{v}_1$ corresponding to maximum eigenvalue $\lambda_{\max}$.
3. Set the splitting line normal perpendicular or parallel to $\mathbf{v}_1$:
   $$\mathbf{n} = \mathbf{v}_1, \quad d = \mathbf{n} \cdot \bar{\mathbf{p}}$$
4. **Computational Complexity**: $\mathcal{O}(N)$ per node (one eigen-decomposition of a tiny $2 \times 2$ or $3 \times 3$ matrix).
5. **Advantage**: Automatically rotates the cut to align with elongated or diagonal primitive distributions.

---

## 4. C++20 Implementation Example: 2D BSP Tree with Arbitrary Orientation

```cpp
#include <vector>
#include <cmath>
#include <memory>
#include <algorithm>

struct Vector2D {
    float x, y;
    float dot(const Vector2D& o) const { return x * o.x + y * o.y; }
};

struct OrientedSplitLine {
    Vector2D normal; // (cos θ, sin θ)
    float offset;    // d in n · x - d = 0

    // Signed distance of point p to splitting line
    float signedDistance(const Vector2D& p) const {
        return normal.dot(p) - offset;
    }
};

struct BSPNode2D {
    OrientedSplitLine splitLine;
    std::vector<Vector2D> points; // Non-empty only for leaves
    std::unique_ptr<BSPNode2D> frontChild;
    std::unique_ptr<BSPNode2D> backChild;

    bool isLeaf() const { return frontChild == nullptr && backChild == nullptr; }
};

class ParametricBSPTree2D {
public:
    std::unique_ptr<BSPNode2D> build(
        std::vector<Vector2D> pts, 
        std::size_t maxDepth, 
        std::size_t maxLeafSize,
        float forcedAngleRadians = -1.0f) // -1 triggers PCA orientation
    {
        if (pts.size() <= maxLeafSize || maxDepth == 0) {
            auto leaf = std::make_unique<BSPNode2D>();
            leaf->points = std::move(pts);
            return leaf;
        }

        // 1. Determine split orientation and offset
        OrientedSplitLine line;
        if (forcedAngleRadians >= 0.0f) {
            line.normal = { std::cos(forcedAngleRadians), std::sin(forcedAngleRadians) };
            // Choose median offset along this normal
            line.offset = computeMedianOffset(pts, line.normal);
        } else {
            // PCA-derived orientation
            line = computePCASplitLine(pts);
        }

        // 2. Partition primitives into front (+half-space) and back (-half-space)
        std::vector<Vector2D> frontPts, backPts;
        for (const auto& p : pts) {
            if (line.signedDistance(p) >= 0.0f) {
                frontPts.push_back(p);
            } else {
                backPts.push_back(p);
            }
        }

        // Handle edge-case where all points fall into one side
        if (frontPts.empty() || backPts.empty()) {
            auto leaf = std::make_unique<BSPNode2D>();
            leaf->points = std::move(pts);
            return leaf;
        }

        auto node = std::make_unique<BSPNode2D>();
        node->splitLine = line;
        node->frontChild = build(std::move(frontPts), maxDepth - 1, maxLeafSize, forcedAngleRadians);
        node->backChild  = build(std::move(backPts),  maxDepth - 1, maxLeafSize, forcedAngleRadians);
        return node;
    }

private:
    float computeMedianOffset(const std::vector<Vector2D>& pts, const Vector2D& normal) {
        std::vector<float> projections;
        projections.reserve(pts.size());
        for (const auto& p : pts) {
            projections.push_back(normal.dot(p));
        }
        std::size_t mid = projections.size() / 2;
        std::nth_element(projections.begin(), projections.begin() + mid, projections.end());
        return projections[mid];
    }

    OrientedSplitLine computePCASplitLine(const std::vector<Vector2D>& pts) {
        // Compute centroid
        Vector2D mean{ 0.0f, 0.0f };
        for (const auto& p : pts) { mean.x += p.x; mean.y += p.y; }
        mean.x /= pts.size(); mean.y /= pts.size();

        // 2x2 Covariance matrix
        float cxx = 0.0f, cxy = 0.0f, cyy = 0.0f;
        for (const auto& p : pts) {
            float dx = p.x - mean.x;
            float dy = p.y - mean.y;
            cxx += dx * dx;
            cxy += dx * dy;
            cyy += dy * dy;
        }

        // Dominant eigenvector of 2x2 symmetric matrix
        float trace = cxx + cyy;
        float diff  = cxx - cyy;
        float disc  = std::sqrt(diff * diff + 4.0f * cxy * cxy);
        float lambda1 = 0.5f * (trace + disc);

        Vector2D dominantAxis{ 1.0f, 0.0f };
        if (std::abs(cxy) > 1e-6f) {
            dominantAxis = { lambda1 - cyy, cxy };
        } else if (cxx < cyy) {
            dominantAxis = { 0.0f, 1.0f };
        }
        float len = std::sqrt(dominantAxis.dot(dominantAxis));
        if (len > 1e-6f) {
            dominantAxis.x /= len;
            dominantAxis.y /= len;
        }

        // Normal perpendicular to dominant variance
        Vector2D normal = { -dominantAxis.y, dominantAxis.x };
        return { normal, normal.dot(mean) };
    }
};
```

---

## 5. Comparative Evaluation Matrix

| Structure | Orientation Control | Build Cost | Traversal Cost per Node | Primary Use Case |
|---|---|---|---|---|
| **Quadtree** | None (Axis-aligned 4-way) | $\mathcal{O}(N \log N)$ | $\mathcal{O}(1)$ (Fast bounding box checks) | 2D collision broad-phase, UI / canvas indexing, sparse grids |
| **KD-Tree** | None (Axis-aligned 1D) | $\mathcal{O}(N \log N)$ | $\mathcal{O}(1)$ (Single float comparison) | Point / range search, photon mapping |
| **SAH-BVH / SBVH** | None (Axis-aligned boxes) | $\mathcal{O}(B \cdot N \log N)$ | $\mathcal{O}(1)$ (SIMD Ray-AABB test) | High-performance production ray tracing, GPU rendering |
| **PCA KD-Tree** | Derived from local data variance | $\mathcal{O}(N \log N)$ | Slightly higher (Vector dot product) | Clustered non-axis-aligned geometry, rotated game worlds |
| **General BSP Tree** | **Full continuous angle ($\theta$) & position ($d$)** | Up to $\mathcal{O}(N^3)$ (or heuristic) | Highest (Plane ray equation $t = \frac{d - \mathbf{n}\cdot\mathbf{o}}{\mathbf{n}\cdot\mathbf{d}}$) | CSG geometry modeling, portal rendering, exact line slicing |

---

## 6. Relevance & Integration with NOSP Engine

In the **NOSP Neural Spatial Partitioning** pipeline:
1. **Current 3D Baseline (`MeshSplitter.cpp` & `OptimalSliceEvaluator.cpp`)**:
   - Sweeps candidate orthogonal axes $\{X, Y, Z\}$ and offsets $t \in [0.1, 0.9]$.
   - This corresponds to a 1-level parameterized KD-tree slice evaluated against camera viewpoint metrics.
   - *Note (2026-11-09):* both files exist (`src/spatial/MeshSplitter.cpp`, `src/spatial/OptimalSliceEvaluator.cpp`). The oriented structures now in the code are `PCAOrientedIndex` and `OrientedTreeWrapper` (`include/nosp/spatial/`), and `BinnedSAHSplitter` is the binned SAH builder.
2. **Next-Gen Oriented Slicing (BSP Extension)**:
   - For complex camera trajectories, the optimal split is frequently oblique to coordinate axes.
   - By predicting plane normal $\mathbf{n} \in \mathbb{S}^2$ (represented via spherical angles $\theta, \phi$) alongside offset $d$, `Model 1` functions as a **Learned BSP Split Predictor**.
   - The neural network bypasses the $\mathcal{O}(N^3)$ exhaustive search cost of classical BSP compilation, outputting the optimal oriented plane $(\theta, \phi, d)$ in $< 0.1\text{ ms}$ forward inference.
