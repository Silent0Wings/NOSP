# Design Decision: Hierarchical Split Recursion Depth & Labeling Strategy

> **Status:** ✅ RESOLVED  
> **Topic:** Multi-level tree subdivision depth limits and child node ground truth labeling.

---

## 1. Problem Statement
The single-split ground truth collector (`batch-data-collector`) produces root node splits $(axis, t)$. The upcoming `hierarchical-split-recursion` milestone extends ground truth to deeper tree levels ($D > 1$).

Key design decisions addressed:
1. **Target Tree Depth:** What is the maximum target depth $D$ for neural tree generation?
2. **Label Generation Strategy:** Should child node labels be computed via greedy recursive ray filtering or via exhaustive joint optimization across all levels?

---

## 2. Resolved Decisions

### 1. Target Tree Depth: Clamped Dynamic Range $[D_{\min}, D_{\max}]$
- **Decision:** Implement a dynamic clamped tree depth budget:
  - $D_{\min} = 1$: Single primary split (root node, 2 leaf bounding boxes).
  - $D_{\max} = 3$: Up to 7 internal decision nodes (8 leaf bounding boxes).
- **Runtime Clamping:**
  - Evaluated on a per-viewpoint basis conditioned on object screen-space footprint:
    - Small distant instances: clamp to $D = 1$ to avoid excessive traversal overhead.
    - Large near-camera instances: expand up to $D = 3$ to maximize culling granularity.
  - Termination condition: Subdivide until reaching $D_{\max}$ OR when leaf triangle count drops below minimum threshold ($N_{\Delta} \le 64$).

### 2. Label Generation Strategy: Greedy Recursive Ray Filtering
- **Decision:** Use **Greedy Recursive Ray Filtering** ($O(\text{rays} \times \text{candidates})$ per level) rather than exhaustive exponential search.
- **Workflow:**
  1. Compute optimal root split $(axis_0, t_0)$ using full camera ray frustum.
  2. Partition the mesh triangles and recompute tight bounding boxes for Child Left ($L$) and Child Right ($R$).
  3. Filter the ray set: partition camera rays into subsets that intersect $B_L$ and $B_R$.
  4. Recurse independently into child nodes, evaluating the best candidate slice $(axis_d, t_d)$ locally using only penetrating rays.
- **Rationale:** Simple, robust, strictly bounded computational complexity, and avoids combinatorial explosion while yielding locally optimal culling planes.