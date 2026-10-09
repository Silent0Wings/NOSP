# 16_view_conditioned_parameter_predictor

**Status: OPEN — not implemented.** `run_all.bat` exits 3.

**Idea:** Implement neural parameter proposal network predicting oriented split parameters wrapped around deterministic C++ partition builder

- todo.md entry: `view-conditioned-parameter-predictor`
- Plan: `.ignore/implementation/plan_view_conditioned_parameter_predictor.md`

## Layout to use when implementing

```
run_all.bat          A-to-Z entry point (already wired; calls scripts/run_flow.py once it exists)
scripts/run_flow.py  the flow: dataset -> audit -> train -> eval -> reports
configs/             idea-specific configs
data/  runs/         generated (git-ignored)
reports/             results (tracked)
```

Reference implementation: `../01_axis_split_model1/`. Shared helpers: `../_shared/`.
