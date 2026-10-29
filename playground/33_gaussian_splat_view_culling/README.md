# Idea 33: Gaussian splat view-conditioned depth culling (NOSP-GS)

Plan: [`.ignore/implementation/plan_gaussian_splat_view_culling.md`](../../.ignore/implementation/plan_gaussian_splat_view_culling.md)
(§1.2-1.3 questions and thresholds, Stage 2 Item 7 predictor, Stage 3 "Playground flow", §5 acceptance).
Rules: [`../PLAYGROUND_RULES.md`](../PLAYGROUND_RULES.md). Folder renumbered from 18 (18 is taken).
Backlog entry: `todo.md` → `gaussian-splat-view-culling` (its `**Playground:**` pointer is set by the orchestrator).

## Idea

A static splat scene is rendered front to back with early termination. Behind solid content, many
splats are projected, duplicated into screen tiles and sorted, then skipped because the pixels in front
of them are already saturated. For a camera pose, a depth cutoff exists beyond which splats do not change
the image (within PSNR 40 dB against the unculled render). If a cheap pose-to-cutoff predictor is accurate,
the culled splats never enter projection, tile duplication or the sort.

The C++ side (`nosp_splat_datagen`, not in this folder) measures, per view:

- the **oracle** cutoff (scalar, one per view, and grid, 8x8 cells), found by sweeping 64 quantile stations
  and keeping the nearest one that and every farther one pass PSNR >= 40 dB;
- counted work for the unculled frame, frustum-only (**b0_frustum**), the oracle, the model's predictions
  (**pred_scalar**, **pred_grid**), the nearest other held-out pose (**b1_ring**) and a random previous view
  (**b1_teleport**): splats after frustum, tile keys, blend operations, and PSNR against the unculled image.

The model is `tools/training/train_splat_cutoff.py`: a nosp_train pose lift and ResMLP trunk with a scalar
head and a 64-cell grid head, trained on the oracle cutoffs with an asymmetric loss and calibrated by a
conformal margin. The flow scores the **deployed ONNX** (the file that is exported, with the margin inside
the graph), never a stand-in.

## Gates (declared before the first full run; thresholds in `configs/gate.json`, PROPOSED)

| Gate | Stage that decides | PASS when | FAIL |
|---|---|---|---|
| **G1 headroom** | `02_headroom` (pre-check) | at least one family (scalar or grid) removes >= 25% of frustum-surviving splats **and** >= 25% of tile keys, averaged over the dataset's views | exit 4 at once; stages 03-06 are not run (rule 4) |
| **G2 predictability** | `06_summary` | at least one head (pred_scalar or pred_grid): >= 99% of held-out views at >= 40 dB, none below 35 dB, mean eta >= 0.70 | part of the deciding gate |
| **G3 net benefit** | `06_summary` | same head: tile keys reduced >= 15% against b0_frustum (aggregate over held-out views) **and** fewer tile keys than b1_teleport | part of the deciding gate |

- eta per view = removed keys by the prediction / removed keys by the oracle, both against b0_frustum.
  Views where the oracle removes nothing are skipped (their count is in the summary).
- G2 and G3 are one `GateSpec` decision (`06_summary`): the verdict is PASS when one head meets all of them.
  The flow reports both heads, so the user can read them separately.
- G1 on the bunny does not decide anything about real 3DGS captures (see Scope).

## Stages

| Folder | Stage | What it does |
|---|---|---|
| `01_dataset` | `dataset` | `nosp_splat_datagen` generate: bunny surface splats, 256^2, fov 45 deg, oracle sweep |
| `02_headroom` | `headroom` | G1 from the dataset, per family x distance shell x density (splat count) |
| `03_train` | `train` | `train_splat_cutoff.py` (exit 3 when torch is missing: INCOMPLETE) |
| `04_export` | `export` | ONNX checker, dataset binding in the metadata, shapes, range, parity with the trainer (1e-5) |
| `05_eval` | `eval` | held-out views (ring order) through the deployed ONNX -> `predictions.csv` -> `nosp_splat_datagen --eval`; teleport check (every held-out view has a b1_teleport row) |
| `06_summary` | `summary` | G2/G3 decision (`ctx.decide_gate`) and `reports/summary.md` |

Held-out views (trainer, `split.json`): `view_id % 5 == 0` or the polar cap (camera direction y > cos 25 deg
from the target). Validation (calibration of the margins) is `view_id % 5 == 1` outside the held-out set.
The polar-cap views are never trained on, which makes them an extrapolation test.

## How to run

```
playground\33_gaussian_splat_view_culling\run_all.bat --quick   smoke: 16 views, 5k splats, 3 epochs (wiring only; quick/verdict.json, never a result)
playground\33_gaussian_splat_view_culling\run_all.bat --full    full: 512 views x 3 distances (long; --full is required on purpose)
playground\33_gaussian_splat_view_culling\run_all.bat --list    stage list
```

Needs `build/bin/nosp_splat_datagen.exe` (Release build) and the venv `tools/training/.venv` with torch,
onnx and onnxruntime. Outputs: `playground/_output/33_gaussian_splat_view_culling/<quick|full>/`.
A stage that finished with the same parameters and the same code is skipped on the next run (`--force` re-runs).

## Exit codes

| Exit | Verdict | When here |
|---:|---|---|
| 0 | PASS | G2 and G3 met by at least one head (full run only counts as a result) |
| 4 | FAIL | G1 headroom fails (early), or G2/G3 fail |
| 3 | INCOMPLETE | torch, onnx or onnxruntime missing in the venv (`train_splat_cutoff.py` exit 3); an input asset missing (datagen exit 2) |
| 1 | ERROR | a tool crashed or wrote an unexpected file; ONNX parity failed; tile-key buffer overflow (datagen exit 5); a degenerate or unscored view (datagen exit 6); bad usage without `--quick` or `--full` |
| 2 | (no verdict) | `build/bin/nosp_splat_datagen.exe` missing (checked before the flow starts) or the venv missing (`_shared/env.bat`) |

## Scope and caveats

- **Measured on bunny-derived splats at 256^2 and fov 45 deg.** Bunny surface splats are opaque thin discs.
  Real 3DGS captures carry semi-transparent fuzz and floaters, so saturation and headroom will differ.
  A G1 PASS here does not support a claim about real 3DGS scenes (plan Stage 4 is the gated follow-up).
- The model sees the camera pose only (14 features: the normalised direction, the distance divided by the
  training views' median distance, and the up vector). It does not see the scene. The cutoffs are per scene,
  so the model is valid only for the mesh it was trained on; the ONNX is bound to the dataset's sha256.
- The margins are conformal on validation views. They are added to the prediction: the safe side is a
  farther cutoff (less culling). The plan's wording "t - delta" describes the same margin with the sign
  flipped; the flow measures the deployed sign, so this only affects how the number reads.
- Teleport views (random previous view) are scored through the C++ `b1_teleport` baseline. The model is
  evaluated on each held-out view directly, so a teleport does not change its input.
- **Grid don't-care fill.** Grid targets for screen cells with no visible content are set to the scalar
  oracle's t by the C++ tool. The loss is NOT masked on those cells: they are trained like any other cell,
  on that fill value.
- **b1_ring is a nearest-pose baseline, not a rendered ring path.** Since 2026-10-28 it reuses the oracle
  cutoff of the nearest other held-out view by (position, target) distance; before, it was the previous
  prediction row, which is teleport-like (Fibonacci-adjacent ids are not spatial neighbours). It is reported
  in the summary and not gated: G3 uses b1_teleport only. A rendered ring pose set (previous pose on a
  continuous camera path) is a recorded follow-up.
- Quick mode uses the C++ smoke settings only (`--smoke`, with no explicit res, stations or splat count).
  Full mode passes them explicitly. The bunny is not passed by path: the tool verifies its canonical SHA-256.
- Performance is counted, not timed (plan §2 rule 4). Wall clock is not gated and not reported here.

## Assumptions about the C++ contract (`nosp_splat_datagen`)

- Generation is the default mode of the executable (no subcommand). Flags as in the contract:
  `--out --splats --views --distances --res --stations --psnr-floor --seed --smoke`. No `--mesh`: the tool
  verifies the canonical bunny SHA-256 itself.
- Eval is `--eval --dataset --predictions --out` plus `--smoke` (quick) or `--splats --res` (full). Its predictions CSV has a header row
  `view_id,t_scalar_pred,t_grid_pred_00..63` and no comment lines (the `predict_onnx` CSV v1 format is not
  used here). It holds the held-out views only, in ring (row) order.
- `view_id` is unique per dataset row (the trainer refuses duplicates). Targets `t_*` lie in [0, 1].
- Exit codes: 0 ok, 1 args, 2 asset missing, 5 overflow.

## Donor attribution

This flow runs no donor code. The donors named in plan §2.3 (the MIT Maya viewport plugin and splatview)
inform the C++ side only: the PLY semantics, the projection convention and the sort layout, which are
reimplemented and tested there, not copied here.

## Status

Not run. Authored only: the wiring has not been executed, and no number in this folder is a result yet.
A full run is needed before any result is recorded in `todo.md`.
