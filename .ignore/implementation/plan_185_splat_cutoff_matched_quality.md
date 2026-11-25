# Plan: idea 185, splat cutoff retry at matched quality (retry of loser 33)

Status: PLAN, 2026-11-25. **OWNER'S CHOICE (multiple choice, 2026-11-25): gate A: one network arm keeps 33's quality bar, removes at least 15 % of keys, and uses at least 5 % fewer keys than the constant, the matched-quality teleport and the pose table; test set = the new direction-grouped split.** (The line that follows was written before that choice.) Folder `playground/185_splat_cutoff_matched_quality/`. Gate NOT decided: the options in section
8 wait for the owner's multiple choice. Nothing built, nothing trained. Figures marked "est." come from a read-only pass
over 33's station table, not from renders.

## 1. What 33 did

- `nosp_splat_datagen` rendered 1536 bunny views (512 directions x 3 distance shells, 256^2) and found an oracle depth
  cutoff per view at 40 dB.
- A pose-only network (14 features, a scalar head and an 8x8 grid head) learned the cutoff with an asymmetric loss and a
  0.99 conformal margin.
- The deployed ONNX was scored on 363 held-out views by the C++ evaluator, counting tile keys.

## 2. Why it failed (full run 2026-11-06, 0/2 heads)

| Criterion | Need | scalar head | grid head |
|---|---|---|---|
| views at 40 dB or more | at least 0.99 | 0.9862 (5 bad of 363) | 0.9614 (14 bad) |
| min PSNR | at least 35 | 37.71 | 34.97 |
| mean eta | at least 0.70 | 0.5245 | 0.5689 |
| key reduction vs no cutoff | at least 0.15 | 0.1718 | 0.1538 |
| fewer keys than teleport | yes | no | no |

- **The teleport test is unwinnable.** `run_flow.py:393-395` compares key sums only. Teleport has 23,661,057 keys with only
  51 % of views at 40 dB; the oracle has 23,814,561. The oracle fails this test.
- **Selection and calibration share one split** (`train_splat_cutoff.py:340-346`, `:354-358`).
- **The grid margin is per cell** (`train_splat_cutoff.py:267-269,358`): it covers 99.0 % of cells but only 84.0 % of views.
- **The polar cap is outside calibration** (`train_splat_cutoff.py:178-182`): all 69 north-cap views are test only. 3 of 5
  scalar failures and 10 of 14 grid failures are cap views.
- **Pole-singular inputs** (`feature_encoder.py:87-94`): sin/cos of an azimuth that is undefined at the pole.
- **Eta is the largest miss.** The scalar margin was 0.0709; a perfect predictor plus 0.07 reaches only eta 0.46 (est.).

## 3. Where the code contradicts the backlog brief

- **"CPU up to 1 h" conflicts with the no-CPU-training rule.** 33 itself trained on the CPU. Plan: GPU training through
  `_shared/gpu_train.py`.
- **The time is about 15 minutes, not 1 hour.** The dataset stage is reused; training was 15 s and eval 65 s.
- **Pole-safe features are only a partial fix.** The raw direction was already an input; the `up` vector is constant, so
  3 of the 14 inputs carry nothing.
- **A leak the brief misses.** The three shells share the same 512 directions, and 33's split separates them, so a
  held-out view's twin at another distance is in train.
- **The strongest baseline the brief misses.** A pose table (max oracle cutoff of the 3 nearest train directions, plus a
  margin) reaches eta about 0.57 and key reduction about 0.18 at 98.1 % coverage (est.). That matches 33's network.
- **Teleport at matched quality is nearly worthless:** it removes about 1 % of keys (est.). Beating it alone proves little.
- **Eta 0.70 at 99 % needs a margin of about 0.03 or less** (est.).
- `fc.run` has no timeout (`flow_common.py:145`): 185 needs its own wrapper in its folder.

## 4. What 185 changes

- **Features (pole-safe):** unit direction; real spherical harmonics up to degree 4; log(distance / train median); camera
  right and up vectors for the grid head. No azimuth angle, no constant `up`.
- **Loss:** pinball loss at quantile tau, per head.
- **Splits by direction index**, so twins stay together: train (about 612 views), selection, calibration, test (309 views).
- **Selection split** picks tau, epoch and seed. **Calibration split** sets only the margin. Test is read once.
- **Grid calibration per view:** residual = max over a view's cells; margin = conformal quantile over views.
- **Baselines get the same margin procedure and target** as the model.
- **Every arm is scored by real renders:** each arm is written as a predictions CSV for `nosp_splat_datagen --eval`
  (`SplatDatagenMain.cpp:1052-1055`). No engine edit.

## 5. Data, model, device

- **Data:** `playground/_output/33_gaussian_splat_view_culling/full/01_dataset/splat_dataset.csv`, read-only, hash checked.
- **Model:** small MLP (2 hidden layers of 64), 1 + 64 outputs. A non-network pose table is also an arm, since it fits
  612 rows well.
- **Training device:** CUDA only; a CPU fallback ends the flow BLOCKED.
- **Inference device:** CPU, ONNX Runtime, batch 1: the cutoff feeds the CPU culling of the reference rasteriser.
- **Inference cost:** microseconds per pose measured and reported for the network and the table. They cannot be
  converted to tile keys. Stated limit: counted sort keys only, no wall-clock claim.

## 6. Stages

| # | Stage | Device | Estimate | Timeout |
|---|---|---|---|---|
| 1 | dataset_check: hash, 1536 rows, binary present | CPU | 5 s | 60 s |
| 2 | features_split: features, four splits | CPU | 5 s | 60 s |
| 3 | baselines: constant, teleport, pose table, margins on calibration | CPU | 10 s | 120 s |
| 4 | train: 5 tau x 3 seeds = 15 fits, pick on selection | GPU | 3 min | 10 min |
| 5 | calibrate_export: margins, ONNX, parity | CPU | 20 s | 2 min |
| 6 | infer_cost: single-pose latency, p50 and p99 | CPU | 20 s | 2 min |
| 7 | eval: 4 evaluator runs of 309 views | CPU | 5 min | 15 min |
| 8 | summary: gate decision, report | CPU | 5 s | 60 s |

Total about 10 minutes (queue estimate 20). Quick mode uses 33's quick dataset and 3 epochs, wiring only.

## 7. Arms

- `b0_frustum` (no cutoff) and `oracle_scalar` (ceiling), both from the evaluator.
- `base_const`: one cutoff per shell, plus margin.
- `base_teleport`: the oracle cutoff of a fixed other test view, plus margin: teleport at matched quality.
- `base_table`: 3 nearest train directions in the same shell, max cutoff, plus margin. No training.
- `model_scalar` and `model_grid`: the deployed ONNX.
- Room to win: the oracle removes 27.6 % of keys on the new test (est.); the table about 18 %; teleport about 1 %.

## 8. Gate options (PROPOSED, the owner decides)

Shared: quality stays as in 33 (at least 99 % of test views at 40 dB or more, none below 35 dB), with rendered PSNR.

- **A (recommended): beat every matched-quality baseline.** At least one model arm meets quality, removes at least 15 % of
  keys against no cutoff, and uses at least 5 % fewer keys than each of `base_const`, `base_teleport` and `base_table`.
  Eta reported, not gated.
- **B: 33's gate with only the teleport test repaired.** Quality, 15 %, eta at least 0.70, fewer keys than
  `base_teleport`. No table comparison. Strict on eta; likely FAIL.
- **C: view-conditioned culling, any method.** The pose table also counts as a method. Easiest; a PASS would not show
  that learning helps.

Side choice: the test set is the new direction-grouped split with the cap reported as a stratum (recommended), or 33's
363 views.

## 9. Risks and what would make a result unearned

- **Seen test data.** 33's held-out results are known and the dataset is reused. The new split and a gate frozen before
  the run reduce this; they do not remove it.
- **Small-sample quality noise.** 99 % of 309 views allows 3 failures; a model with true 99 % coverage still fails this
  about 37 % of the time. The calibration level must be stricter than 0.99, chosen on selection, fixed before the run.
- **Dependent calibration rows:** 103 directions x 3 shells, so the conformal guarantee is weaker than its count suggests.
- **Unearned if:** tau, epoch or margin is chosen on calibration or test; baselines get a weaker margin than the model;
  the table uses test or calibration rows; any arm is scored from the station table instead of renders; the split
  separates twins; the gate moves after the run.
- **Scope:** one mesh, opaque bunny splats, 256^2. No claim about real captures. No time claim.

## 10. Files for the new folder

- `README.md`, `run_all.bat`
- `configs/gate.json` (status proposed), `configs/flow.json`
- `scripts/run_flow.py`, `features.py`, `splits.py`, `train_pinball.py`, `calibrate.py`, `baselines.py`, `gate_math.py`,
  `timeouts.py`, `report.py`
- `tests/`
- Called, not edited: `_shared/pipeline.py`, `gate_spec.py`, `flow_common.py`, `gpu_train.py`, `predict_onnx.py`,
  `tools/training/onnx_provenance.py`, `build/bin/nosp_splat_datagen.exe`.

## 11. Tests

- Features: no NaN at the exact pole; smooth around the pole; no constant column.
- Splits: four splits disjoint; all three twins of a direction in one split.
- Pinball: loss and gradient sign against hand-computed values.
- Calibration: per-view max rule; finite-sample quantile index; margin from calibration rows only.
- Baselines: the teleport partner is never the view itself and is deterministic; the table reads train rows only.
- Gate math: on 33's recorded numbers, the oracle passes the repaired teleport test and 33's two heads fail options A and B.
- Flow: every stage has an estimate and a timeout; the training device must be cuda; no write path outside 185's output.
