# 06_multi_level_mixed_family_labels

**Status: OPEN — not implemented.** `run_all.bat` exits 3.

**Idea:** Depth 1–3 greedy label trees in which **each node picks the best candidate across all enabled families**, recording per-family bests per node

- todo.md entry: `multi-level-mixed-family-labels`
- Plan: `.ignore/implementation/plan_multi_level_mixed_family_labels.md`

## Layout to use when implementing

```
run_all.bat          A-to-Z entry point (already wired; calls scripts/run_flow.py once it exists)
scripts/run_flow.py  the flow: dataset -> audit -> train -> eval -> reports
configs/             idea-specific configs
data/  runs/         generated (git-ignored)
reports/             results (tracked)
```

Build `scripts/run_flow.py` as a `Pipeline` declaration on the shared engine (`../_shared/pipeline.py`, stages in `../_shared/stages.py`); see `../01_axis_split_model1/scripts/run_flow.py` and rule 8 of `../PLAYGROUND_RULES.md`. Declare not-yet-built steps with `S.not_implemented(...)`.
