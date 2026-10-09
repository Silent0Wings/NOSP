# 09_recursive_node_wise_predictor

**Status: ✅ COMPLETE — full run PASSES the gate.**

`run_all.bat` exits 0 on the measured full run (and 3/INCOMPLETE while a stage is
unbuilt), never exits 0 because the flow merely ran to the end.

**Idea:** Version 2 shared node model applied recursively down the partition
tree — one lightweight step function

    h_child = f_psi(h_parent, g_local, v_cam)

evaluated **once per tree level on the whole level's node batch** (never once per
node), with the recursion **unrolled to a fixed depth** so the exported ONNX
graph is shape-static and deterministic.

- todo.md entry: `recursive-node-wise-predictor`
- Spec: [`.ignore/Spatial partitioning/view_conditioned_parameter_predictor.md`](../../.ignore/Spatial%20partitioning/view_conditioned_parameter_predictor.md) §4.2
- Plan: [`.ignore/implementation/plan_recursive_node_wise_predictor.md`](../../.ignore/implementation/plan_recursive_node_wise_predictor.md)
- Frozen interfaces: [`CONTRACT.md`](CONTRACT.md)

## Gate (fixed before the first full run)

**Depth-2 recursive cost < single-split root model cost on held-out views**
(mean ratio < 1.0), where cost is the repository's frozen traversal measure

    C = ct * boxTests + ci * triTests          (ct = 1.0, ci = 1.2)

measured by `nosp_recursive_eval` over each held-out view's cached ray grid —
never re-implemented in Python, and never replaced by summing per-node costs.

## Layout

```
run_all.bat                 A-to-Z entry point (exit 0 PASS / 4 FAIL / 3 INCOMPLETE / 1 ERROR / 2 env)
README.md                   this file
CONTRACT.md                 frozen interfaces: feature order, ONNX step graph, CLIs, gate metric
scripts/run_flow.py         the flow (a Pipeline declaration, PLAYGROUND_RULES.md rule 8)
scripts/stages_recursive.py idea-local stages for that Pipeline
configs/flow.yaml           the parameters and the gate, recorded
```

Generated data, runs and reports live outside this folder, under
`playground/_output/09_recursive_node_wise_predictor/<full|quick>/`.

## How to run

```bat
run_all.bat --quick          smoke run  (6 views, 8 rays, 2 epochs; never a verdict)
run_all.bat                  full run   (48 views, 64 rays, 60 epochs)
run_all.bat --list           stages and their resume state
run_all.bat --only eval      one stage, developer mode (verdict.json untouched)
```

Prerequisites: the canonical release build (`build/bin`, `_shared/env.bat` checks
it) and the training venv (`tools/training/.venv`).

## Stages

| # | Stage | What it does |
|---|---|---|
| 1 | `dataset` | flat v2 ground truth for the orbit (`nosp_datagen`, shared cache) |
| 2 | `hier-datagen` | `NOSPHIE` v1 multi-level label trees for the same orbit (`nosp_hier_datagen`) |
| 3 | `audit` | `nosp_headroom_audit`: is there anything to learn at the root at all? |
| 4 | `train` | supervised imitation of the labeler's per-node `(axis, t)`, one run per seed |
| 5 | `eval` | measured depth-2 vs depth-1 cost per held-out view (`nosp_recursive_eval`) |
| 6 | `summary` | the one deciding stage: `verdict.json` and the exit code |

## Latest result

**Full run 2026-10-09 (re-run after the audit fixes)** — `verdict.json` (mode
`full`), canonical Stanford Bunny (SHA-256 verified, 4968 triangles), 48 views /
64 rays, one seed (1337), 12 held-out views, trees predicted **autoregressively**
(one ORT Run per level on the predicted tree's own children, CONTRACT §4.1):

| field | value |
|---|---|
| verdict | **PASS** (exit 0) |
| `meanCostRatio_d2_d1` (gate) | **0.6138** (< 1.0 required) |
| `viewsImproved` / `viewsTotal` | **12 / 12** |
| `axisAccuracy_holdout` | 0.5714 |
| `latencyP99_us_D4` | 988.9 µs (mean 616.7 µs, 200 samples, ONNX Runtime) — budget NOT met |
| reference: model / heuristic d2 (longest axis, t = 0.5) | 0.9717 (mean per-view ratio) |
| reference: model / label tree d2 (the labeler's own splits) | 0.9954 |
| hierarchy | 48 views / 720 nodes / depth 3, 495 040 bytes |
| audit headroom | +1.2236 % (learnable) |

Read the gate together with the references: depth 2 beats depth 1 for almost any
non-degenerate split, so the 0.6138 gate ratio mostly measures *having* a second
level. The learned model's own contribution shows up in the reference rows: its
depth-2 trees cost 2.8 % less than a model-free longest-axis rule, and 0.5 % less
than the labeler's greedy trees, on held-out views.

The earlier figure (0.6462) is superseded and invalid. It was measured with
preorder rows read as level-major (the right child got the left-left
grandchild's prediction), training camera features decoded about 64° off,
and child features taken from the label tree instead of the predicted one.
See `audits/audit_20261009-152913_Recursive_Node_Wise_Predictor.md`.

### Sub-task status: `depth-latency-budget` is NOT met

A depth-4 prediction is four Runs (one per level, autoregressive), each running
the 4-level unrolled graph over 15 rows. Measured by `nosp_recursive_eval`
(`MeasureLatency(4, 200)`, inference only) in the full run above: **mean 616.7 µs
/ p99 988.9 µs** against the 200 µs budget. CTest `recursive_predictor` with the
probe graph measured mean 295.4 µs / p99 744.2 µs on another run, and the quick
flow measured mean 240.3 µs / p99 259.2 µs. The spread comes from machine load
(other jobs were running), and every figure is over budget. The mock step
(~0.1 µs) is a harness check only and is not asserted as the budget.

