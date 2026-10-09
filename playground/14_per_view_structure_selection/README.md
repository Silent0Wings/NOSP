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

Build `scripts/run_flow.py` as a `Pipeline` declaration on the shared engine (`../_shared/pipeline.py`, stages in `../_shared/stages.py`); see `../01_axis_split_model1/scripts/run_flow.py` and rule 8 of `../PLAYGROUND_RULES.md`. Declare not-yet-built steps with `S.not_implemented(...)`.
