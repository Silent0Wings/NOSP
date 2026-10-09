# 08_depth_and_plane_predictor

**Status: OPEN — not implemented.** `run_all.bat` exits 3.

**Idea:** Alternative research approach ("Model 3"): per camera view, predict the **split depth budget** (symmetric D ∈ {0..3}, or per-side if the asymmetry experiment says so) **and the split plane at every node of that budget**, instead of one root plane. New ONNX contract `nosp_model3_depth_plane.onnx` (`depth_logits`, `node_axis_logits [7×3]`, `node_offset [7]`, `node_present [7]`) on the same 7-D pose input; Model 1/2 contracts untouched

- todo.md entry: `depth-and-plane-predictor`
- Plan: `.ignore/implementation/plan_depth_and_plane_predictor.md`

## Layout to use when implementing

```
run_all.bat          A-to-Z entry point (already wired; calls scripts/run_flow.py once it exists)
scripts/run_flow.py  the flow: dataset -> audit -> train -> eval -> reports
configs/             idea-specific configs
data/  runs/         generated (git-ignored)
reports/             results (tracked)
```

Build `scripts/run_flow.py` as a `Pipeline` declaration on the shared engine (`../_shared/pipeline.py`, stages in `../_shared/stages.py`); see `../01_axis_split_model1/scripts/run_flow.py` and rule 8 of `../PLAYGROUND_RULES.md`. Declare not-yet-built steps with `S.not_implemented(...)`.
