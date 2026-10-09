# 04_free_oriented_split_family

**Status: OPEN — not implemented.** `run_all.bat` exits 3.

**Idea:** Score icosphere normals (L1: 21 hemisphere normals + the 3 world axes = 24) × 25 offsets, with angle diagnostics from the best normal to the world axes / camera forward / camera right-up / PCA axes

- todo.md entry: `free-oriented-split-family`
- Plan: `.ignore/implementation/plan_free_oriented_split_family.md`

## Layout to use when implementing

```
run_all.bat          A-to-Z entry point (already wired; calls scripts/run_flow.py once it exists)
scripts/run_flow.py  the flow: dataset -> audit -> train -> eval -> reports
configs/             idea-specific configs
data/  runs/         generated (git-ignored)
reports/             results (tracked)
```

Build `scripts/run_flow.py` as a `Pipeline` declaration on the shared engine (`../_shared/pipeline.py`, stages in `../_shared/stages.py`); see `../01_axis_split_model1/scripts/run_flow.py` and rule 8 of `../PLAYGROUND_RULES.md`. Declare not-yet-built steps with `S.not_implemented(...)`.
