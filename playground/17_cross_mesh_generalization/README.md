# 17_cross_mesh_generalization

**Status: OPEN — not implemented.** `run_all.bat` exits 3.

**Idea:** Condition the predictor on geometry descriptors so that one model serves multiple meshes

- todo.md entry: `cross-mesh-generalization`
- Plan: none yet (`plan: _pending_` in todo.md)

## Layout to use when implementing

```
run_all.bat          A-to-Z entry point (already wired; calls scripts/run_flow.py once it exists)
scripts/run_flow.py  the flow: dataset -> audit -> train -> eval -> reports
configs/             idea-specific configs
data/  runs/         generated (git-ignored)
reports/             results (tracked)
```

Reference implementation: `../01_axis_split_model1/`. Shared helpers: `../_shared/`.
