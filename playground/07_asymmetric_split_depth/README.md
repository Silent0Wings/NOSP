# 07_asymmetric_split_depth

**Status: OPEN — not implemented.** `run_all.bat` exits 3.

**Idea:** Measure whether refining the near-camera side and the far side to different depths beats symmetric refinement at equal budget. Two meanings of depth are swept: (A) view-optimized plane levels per side, dNear × dFar ∈ {0..3}²; (B) SAH granularity per side, leafSize {1..32}² and maxDepth {4..48}². Swept over 6 distance shells × ≥ 256 directions × 3 meshes × every available root family, with a computed go/no-go verdict

- todo.md entry: `asymmetric-split-depth-experiment`
- Plan: `.ignore/implementation/plan_asymmetric_split_depth_experiment.md`

## Layout to use when implementing

```
run_all.bat          A-to-Z entry point (already wired; calls scripts/run_flow.py once it exists)
scripts/run_flow.py  the flow: dataset -> audit -> train -> eval -> reports
configs/             idea-specific configs
data/  runs/         generated (git-ignored)
reports/             results (tracked)
```

Build `scripts/run_flow.py` as a `Pipeline` declaration on the shared engine (`../_shared/pipeline.py`, stages in `../_shared/stages.py`); see `../01_axis_split_model1/scripts/run_flow.py` and rule 8 of `../PLAYGROUND_RULES.md`. Declare not-yet-built steps with `S.not_implemented(...)`.
