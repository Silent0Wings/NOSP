# Design Decision: Oriented Coordinate Transforms & Tree Building Mode

> **Status:** ✅ RESOLVED  
> **Topic:** `OrientedTreeWrapper` & `PCAOrientedIndex` execution mode (OBVH vs. BSP) and AABB inflation tolerance.

---

## 1. Problem Statement
`OrientedTreeWrapper` and `PCAOrientedIndex` support non-axis-aligned split planes by transforming the camera frustum into local centroid coordinates ($n' = R \cdot n$).

Key design decisions addressed:
1. **OBVH vs BSP Execution Mode:** Should the default oriented builder operate in **OBVH mode** (primitive splitting, zero geometry duplication) or **BSP mode** (space splitting with triangle clipping across oriented planes)?
2. **AABB Inflation Tolerance:** Transforming oriented bounding boxes back into conservative axis-aligned bounding boxes introduces AABB inflation. What is the maximum acceptable candidate over-estimation percentage before triggering an orientation refit?

---

## 2. Resolved Decisions

### 1. Execution Mode: OBVH (Oriented BVH — Primitive Splitting)
- **Decision:** Default strictly to **OBVH mode** with **zero geometry duplication**.
- **Comparison & Trade-Offs:**
  | Metric | OBVH (Primitive Splitting) | BSP (Space Splitting + Clipping) |
  |---|---|---|
  | **Geometry Duplication** | ✅ **None** (primitives assigned to exactly one child) | ❌ 2–5× triangle explosion |
  | **Memory Footprint** | ✅ **Strictly Bounded** ($O(N)$ primitives) | ❌ Unbounded dynamically growing buffers |
  | **Build Time** | ✅ **Fast** (zero clipping overhead) | ❌ Slow (clipping + polygon triangulation) |
  | **Runtime Safety** | ✅ Zero-allocation render loop compatible | ❌ Triggers dynamic heap allocation on splits |
- **Conclusion:** BSP clipping violates the core C++20 zero-allocation render loop constraint and is rejected for real-time engine execution.

### 2. AABB Inflation Tolerance: $\le 20\%$ Volume Overestimation
- **Decision:** Set inflation trigger threshold to $V_{\text{inflated}} / V_{\text{tight}} \le 1.20$.
- **Refit Strategy:**
  1. Measure conservative AABB volume $V_{\text{inflated}}$ against local tight oriented box volume $V_{\text{tight}}$.
  2. If inflation exceeds $20\%$ (which corresponds to $\approx 30^\circ$ orientation drift between camera and PCA axes):
     - Recompute PCA covariance eigenvectors on the active visible instance set.
     - If orientation change exceeds $> 15^\circ$, trigger full rebuild; otherwise apply incremental rotation.
     - If per-frame refit budget is exceeded, lazily fall back to the standard axis-aligned BVH.