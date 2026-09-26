# Spatial Partitioning Specifications

This directory contains research, architectural designs, and implementation guidelines for tunable spatial partitioning algorithms and split-orientation control in NOSP.

- **Primary Specification**: [parametric_splits_and_bsp_trees.md](file:///c:/Users/silent/Github/NOSP-/.ignore/Spatial%20partitioning/parametric_splits_and_bsp_trees.md)
  - Detailed taxonomy of parametric 2D and 3D partitioners (Quadtrees, KD-trees, SAH-BVH)
  - Exposed parameters: capacity, depth, loose factors, $C_t/C_i$ ratios, SBVH $\alpha$ blending
  - Split orientation control: Axis-aligned limitations vs. General BSP trees
  - PCA-oriented KD-trees as the practical $\mathcal{O}(N)$ compromise
  - Full C++20 implementation of a 2D parametric BSP tree with PCA and arbitrary angle overrides
  - Application to NOSP view-dependent slicing as a Learned BSP Split Predictor
