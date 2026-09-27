# Spatial Partitioning Specifications

This directory contains research, architectural designs, and implementation guidelines for tunable spatial partitioning algorithms, split-orientation control, candidate libraries, and learned parameter proposal mechanisms in NOSP.

---

### Core Specifications

1. [parametric_splits_and_bsp_trees.md](file:///c:/Users/silent/Github/NOSP-/.ignore/Spatial%20partitioning/parametric_splits_and_bsp_trees.md)
   - Taxonomy of tunable 2D/3D partitioners (Quadtrees, KD-trees, SAH-BVH).
   - Exposed knobs: capacity, depth, loose factors, $C_t/C_i$ ratios, SBVH $\alpha$ blending.
   - Split orientation control: Axis-aligned limitations vs. General BSP trees.
   - PCA-oriented KD-trees as the practical $\mathcal{O}(N)$ compromise.
   - Full C++20 implementation of a 2D parametric BSP tree with PCA and arbitrary angle overrides.

2. [view_conditioned_parameter_predictor.md](file:///c:/Users/silent/Github/NOSP-/.ignore/Spatial%20partitioning/view_conditioned_parameter_predictor.md)
   - Paradigm: Parameter proposal mechanism wrapped around a deterministic C++ BSP/BVH builder.
   - Mathematical formulation: Predicting unnormalized normal vectors $(\hat{n}_x, \hat{n}_y, \hat{n}_z)$, offsets $\hat{d}$, and stop probabilities $\hat{p}_{\text{split}}$.
   - Global tree predictor vs. recursive node-wise predictor using local covariance features.
   - Frustum-specific ray cost function $\mathcal{L}_{\text{view}}$ and view-smoothness regularization $\mathcal{L}_{\text{smooth}}$.
   - Two-stage training: supervised imitation followed by differentiable soft partition relaxation.
   - 5-stage progressive benchmarking protocol (Axis KD $\to$ Median $\to$ PCA $\to$ SAH Grid $\to$ Neural).

3. [candidate_libraries_and_parameter_experiments.md](file:///c:/Users/silent/Github/NOSP-/.ignore/Spatial%20partitioning/candidate_libraries_and_parameter_experiments.md)
   - Comparative evaluation of candidate libraries: `Indexicon`, `attcs/Octree` (OrthoTree), `tinybvh`, `bvh`, and `sparse_spatial_hash`.
   - Unified `PartitionConfig` (bucket size, max depth, bin count, looseness, leaf cost, split angle).
   - **Local Coordinate Transform Technique**: Transforming geometry by $\mathbf{R}(-\theta)$ to evaluate oriented partitioning using existing axis-aligned KD-tree/Quadtree libraries.
   - `ISpatialPartition` adapter pattern and `PartitionResult` telemetry struct.

4. [supervised_brute_force_search_pipeline.md](file:///c:/Users/silent/Github/NOSP-/.ignore/Spatial%20partitioning/supervised_brute_force_search_pipeline.md)
   - 5-step supervised learning pipeline: search space discretization, ray caching, multi-view dataset generation, supervised ResMLP training, and held-out validation.
   - Ray caching per view to avoid redundant generation across candidate splits.
   - Ground-truth label extraction via empirical traversal cost minimization ($\text{Cost} = C_t \cdot \text{boxTests} + C_i \cdot \text{triTests}$).
   - Default SAH baseline logging for headroom quantification ($\Delta_{\text{headroom}} = \text{Cost}_{\text{SAH}} - \text{Cost}_{\text{Best}}$).
