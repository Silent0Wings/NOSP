# 12_partitioner_gradient_frustum_cells

**Status: OPEN — not implemented.** `run_all.bat` exits 3.

**Idea:** Variant C: cell = screen tile × view-depth slice (T ∈ {2,4}, S ∈ {2,3,4}, uniform/log spacing); one global bucket; per-slice restarts and duplicate object tests charged as overhead; the union-vs-full-frustum difference is measured

- todo.md entry: `partitioner-gradient-frustum-cells`
- Plan: `.ignore/implementation/plan_partitioner_gradient_frustum_cells.md`

## Layout to use when implementing

```
run_all.bat          A-to-Z entry point (already wired; calls scripts/run_flow.py once it exists)
scripts/run_flow.py  the flow: dataset -> audit -> train -> eval -> reports
configs/             idea-specific configs
data/  runs/         generated (git-ignored)
reports/             results (tracked)
```

Reference implementation: `../01_axis_split_model1/`. Shared helpers: `../_shared/`.
