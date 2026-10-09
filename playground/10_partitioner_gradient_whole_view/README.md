# 10_partitioner_gradient_whole_view

**Status: OPEN — not implemented.** `run_all.bat` exits 3.

**Idea:** Variant A: cell = the whole view; one structure per (pose, orientation, depth level), the user's literal contract; no overhead, n structures in memory

- todo.md entry: `partitioner-gradient-whole-view`
- Plan: `.ignore/implementation/plan_partitioner_gradient_whole_view.md`

## Layout to use when implementing

```
run_all.bat          A-to-Z entry point (already wired; calls scripts/run_flow.py once it exists)
scripts/run_flow.py  the flow: dataset -> audit -> train -> eval -> reports
configs/             idea-specific configs
data/  runs/         generated (git-ignored)
reports/             results (tracked)
```

Build `scripts/run_flow.py` as a `Pipeline` declaration on the shared engine (`../_shared/pipeline.py`, stages in `../_shared/stages.py`); see `../01_axis_split_model1/scripts/run_flow.py` and rule 8 of `../PLAYGROUND_RULES.md`. Declare not-yet-built steps with `S.not_implemented(...)`.
