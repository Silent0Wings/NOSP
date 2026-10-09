# 08_depth_and_plane_predictor

**Status: implemented through the pre-training gate; G1 NOT YET DECIDED.** The earlier "G1 FAILED" result was measured on broken D ≥ 2 trees and is **withdrawn** (see below). No `full` run exists yet; `run_all.bat --quick` exits 4 on the smoke dataset, which is a wiring check, not a verdict (PLAYGROUND_RULES rule 5).

**Idea:** Alternative research approach ("Model 3"): per camera view, predict the **split depth budget** (symmetric D ∈ {0..3}) **and the split plane at every node of that budget**, instead of one root plane. New ONNX contract `nosp_model3_depth_plane.onnx` (`depth_logits`, `node_axis_logits [7×3]`, `node_offset [7]`, `node_present [7]`) on the same 7-D pose input; Model 1/2 contracts untouched.

- todo.md entry: `depth-and-plane-predictor`
- Plan: `.ignore/implementation/plan_depth_and_plane_predictor.md`
- Frozen contract: `.ignore/implementation/depthplane_frozen_contract.md`

## Gate (declared before the first full run; it does not move)

**G1 — pre-training, from the C++ audit** (`nosp_headroom_audit --depthplane`, exit 5 = NOTHING TO LEARN):
the per-view depth choice gains **≥ 1.0 %** mean C/C_SAH over the best **fixed** depth on **≥ 2 distance shells**, for some λ in the grid `{0, 0.0005, 0.001, 0.002, 0.005}`.

**G2 — after training, held-out views:** Model 3 beats (i) SAH, (ii) the best fixed (depth, planes) and (iii) Model 1 root-only, each by **≥ 0.5 %** mean C/C_SAH pooled, with replayed per-frame cost including inference + rebuild time below SAH's.

G1 runs *before* any training by design (plan §5): a depth head that cannot beat a constant depth is not worth training.

## Result — pending a `full` run

No `"mode": "full"` result exists, so per PLAYGROUND_RULES rule 5 nothing here is a verdict.

### Withdrawn: the first "G1 FAILS" result (2026-10-09)

The first write-up reported G1 failing (gain 0.240 % / 0.063 %), and claimed that budgets 2 and 3 were worse than budget 1 because "forcing greedy planes deeper costs more than it gains". **Both claims were artefacts of a bug** (audit `audits/audit_20261009-152922_Depth_And_Plane_Predictor_Idea_08.md`, B1):

- `DepthPlaneLabeler` mapped the labeler's `child[0]`, which is the h ≥ 0 = **upper** side, to slot `2s+1`.
- `BuildWithSplitTree` applies slot `2s+1` to the **lower** side.
- So every D ≥ 2 child plane was replayed on its sibling.

On a 48-view bunny probe, mean C/C_SAH as labelled was D1 0.97882, D2 1.01437, D3 1.03011. With correct slots it was D1 0.97882, D2 **0.96772**, D3 **0.95462**.

The 24-view and 384-view datasets behind those numbers were never kept, and neither run was `full` mode.

Two audit defects were fixed alongside:

- **λ > 0 baseline (B2).** The best fixed depth now pays the same λ·planes penalty as the oracle.
- **Shell grouping.** The tolerance was 1e-3, which split one 8-view shell into two groups that could each count toward "≥ 2 shells". It is now 5 %.

### Smoke run after the fixes (quick, NOT a verdict)

`run_all.bat --quick --force`: 48 views (8 directions × 6 shells `0.4…8`, 16² rays), exit 4.

| λ | best fixed D | fixed mean C/C_SAH | root-only (D = 1) | oracle D\* | gain % |
|---:|---:|---:|---:|---:|---:|
| 0 | 3 | 0.93602 | 0.96252 | 0.93560 | 0.042 |
| 0.002 | 3 | 0.93602 | 0.96252 | 0.94576 | 0.425 |
| 0.005 | 2 | 0.94757 | 0.96252 | 0.95599 | 0.658 |

Best single shell: 0.702 % (λ = 0.005); 0 of 6 shells reach 1.0 %. What this smoke run does show:

- With correct replay, a **fixed** deeper budget is clearly better than root-only.
- Whether a **per-view** depth choice clears the 1 % gate is open until the `full` run (1000 directions × 6 shells, 64² rays).

### Earlier bug, still fixed

`DepthPlaneLabeler` once derived the λ grid before setting `label.valid = true`, so every λ got budget 0. The ordering is fixed and commented, and `label_argmin_with_lambda` now checks every one of 64 real bunny labels.

### Known issue in the shared launcher pattern (not fixed here)

`run_all.bat` for ideas **07, 09 and 12–17** wraps the flow call in `if exist (...)` and ends the block with `exit /b %errorlevel%`. That value is expanded when the block is parsed, so these launchers return **0 on a FAIL**. This was reproduced with a minimal `.bat`. Ideas 10 and 11 do not use the pattern. This idea's launcher uses a `goto` label instead.

## Implemented

| piece | path |
|---|---|
| budget + per-node plane labeler | `src/spatial/DepthPlaneLabeler.cpp`, `include/nosp/spatial/DepthPlaneLabeler.hpp` |
| `.nospdp` v1 writer/reader (CRC32, packed records) | `src/spatial/DepthPlaneDatasetFile.cpp`, `include/nosp/spatial/DepthPlaneDatasetFile.hpp` |
| multi-level forced-split build | `SplitConstrainedBuilder::BuildWithSplitTree` (`src/spatial/SplitConstrainedBuilder.cpp`) |
| depth-budget audit + JSON sidecar | `src/spatial/DepthPlaneAudit.cpp`, `include/nosp/spatial/DepthPlaneAudit.hpp` |
| dataset generator CLI | `src/tools/DepthPlaneDatagenMain.cpp` → `build/bin/nosp_depthplane_datagen.exe` |
| audit entry point | `nosp_headroom_audit --depthplane` (`src/tools/HeadroomAuditMain.cpp`) |
| Python reader | `tools/training/nosp_depthplane_schema.py` |
| flow | `scripts/run_flow.py` |

**Not implemented** (declared as stages in the flow, which the gate stops before): `train_model3.py`, `export_model3_onnx.py`, `nosp_eval --depthplane`, and the runtime `DepthPlanePredictor`. Their ONNX and CSV contracts are frozen in `.ignore/implementation/depthplane_frozen_contract.md` §4/§5.

## Layout

```
run_all.bat          A-to-Z entry point
scripts/run_flow.py  the flow: datagen -> audit (G1) -> train -> export -> eval -> summary
configs/             idea-specific configs
data/  runs/         generated (git-ignored)
reports/             results (tracked)
```

Outputs live under `playground/_output/08_depth_and_plane_predictor/<mode>/`.
