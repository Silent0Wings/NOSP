# 14_per_view_structure_selection

**Status: OPEN — not implemented.** `run_all.bat` exits 3.

**Idea:** For every pose, trace the same ray grid through **every partitioning structure** (BVH-SAH ×3, octree, uniform grid, k-d, R-tree, PCA-oriented, NOSP-oracle root, BruteForce oracle) via one shared counted kernel over exported trees, and record which structure is cheapest per view, with a view-dependence index

- todo.md entry: `per-view-structure-selection`
- Plan: `.ignore/implementation/plan_per_view_structure_selection.md`

## Layout to use when implementing

```
run_all.bat          A-to-Z entry point (already wired; calls scripts/run_flow.py once it exists)
scripts/run_flow.py  the flow: dataset -> audit -> train -> eval -> reports
configs/             idea-specific configs
data/  runs/         generated (git-ignored)
reports/             results (tracked)
```

Reference implementation: `../01_axis_split_model1/`. Shared helpers: `../_shared/`.
