# Design Ambiguity: Hierarchical Split Recursion Depth & Labeling Strategy

## Problem Statement
The single-split ground truth collector (`batch-data-collector`) produces root node splits $(axis, t)$. The upcoming `hierarchical-split-recursion` milestone extends ground truth to deeper tree levels ($D > 1$).

Key design decisions needed:
1. **Target Tree Depth:** What is the maximum target depth $D$ for neural tree generation (e.g. $D = 2$ yielding 3 nodes, or $D = 3$ yielding 7 nodes)?
2. **Label Generation Strategy:** Should child node labels be computed via greedy recursive ray filtering (evaluating child splits against only the rays that penetrate that child's box) or via exhaustive joint optimization across all levels? Greedy recursive filtering is $O(\text{rays} \times \text{candidates})$ per level, whereas joint search grows exponentially.

=========================
