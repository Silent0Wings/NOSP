# Implementation Plan: Re-run M2 on the Bunny with a Bound Checkpoint

**Feature Name:** `m2-rerun-on-bunny`
**Plan Status:** 🟢 Completed (2026-10-09) — measured, unconfounded result: **M2 FAIL**. See `.ignore/benchmark_results/m2_gate_bunny_summary.md`.
**Note, 2026-11-09 (the plan below is the record as written):** `tools/training/tests/test_m2_bunny_artifacts.py`, listed under Target Files as new, is not in the repo. Idea 01's flow (`playground/01_axis_split_model1/scripts/run_flow.py`) was later re-run in full on 2026-11-05 and its verdict is still FAIL, 0/6 units. Current status: `playground/_output/01_axis_split_model1/full/verdict.json`.
**Backlog entry:** `.ignore/todo/todo.md` → *Real-Data Pipeline Runners & Architectural Remediation*, entry A4
**Depends on:** `bunny-ground-truth-dataset`, `dataset-fingerprint-chain`, `headroom-ceiling-precheck`
**Interacts with:** `model1-offset-head-systematic-low-bias` (this plan decides whether that bias was dataset drift)
**Target Files:**
- `tools/training/configs/model1_generalizer.yaml`, `model1_cost_aware.yaml` (dataset path → bunny dataset)
- `tools/training/export_predictions.py` (default run dirs → the new bound runs)
- `.ignore/benchmark_results/m2_gate_bunny_{interleaved,cap_holdout}.md` (outputs)
- `tools/training/tests/test_m2_bunny_artifacts.py` (new)

---

## 1. Problem Statement & Scope

### 1.1 Problem
The only M2 result in the repository (`m2_gate_interleaved.md`: mean η −3.3088, FAIL) has three confounders:
1. it was measured on synthetic geometry (`bunny-ground-truth-dataset`);
2. the checkpoint was trained on a different dataset from the one it was graded on (`dataset-fingerprint-chain`);
3. no baseline rows were on the report (`headroom-ceiling-precheck`).

The verdict cannot be interpreted until each of these is removed. In particular, the "−0.019 offset bias" is unexplained: training-time test MAE was 0.0169 (`acceptance.json`), so the bias may come from the v1→v2 scene change (64→600 triangles moves the cluster gap in normalized t) rather than from the model.

### 1.2 Scope
1. **Drift diagnosis (cheap, first).** Retrain the **same config** on the **current synthetic v2** file, export, and re-run `nosp_eval`. If the bias disappears, record in `model1-offset-head-systematic-low-bias` that the cause was train/eval drift and close it as such.
2. **Bunny M2.**
   - Run `nosp_headroom_audit` on the bunny dataset. On `NOTHING TO LEARN`, record the verdict and stop; M2 is then "not testable on the bunny's axis family". Hand off to `family-comparison-report`.
   - Otherwise train Model 1 with three seeds (1337, 2024, 7) on both splits, export bound predictions, and run `nosp_eval` with baseline rows.
3. Record the results in `ablation_study.md`, as a new dated section with the old withdrawn table left untouched, and in `goal_execution_tracker.md` M2.

### 1.3 Non-Goals
- No architecture or loss changes. This is a measurement re-run. Fixes belong to `model1-offset-head-systematic-low-bias`.
- No post-hoc correction of predictions (the withdrawn `+23.09%` pattern).

## 2. Golden Rules
1. **One variable at a time.** Step 1 changes only the dataset version; step 2 changes only the mesh.
2. **Multi-seed or it did not happen.** Report mean ± std over 3 seeds. A single seed is never a verdict (`model1_generalizer.yaml` already notes a seed-fragile offset gate).
3. **Report against the best constant cell**, not only against SAH.

## 3. Baseline State (verified 2026-10-06)
- `model1_generalizer.py` + `configs/*.yaml` drive training; `export_predictions.py` writes `viewId,axis,offset` CSVs; `nosp_eval` scores them.
- The defaults in `export_predictions.py:75-76` point at the 2026-10-02 runs, which will be unbound after `dataset-fingerprint-chain`.

## 4. Implementation Stages
1. Drift diagnosis: `model1_generalizer.py --config configs/model1_generalizer.yaml` on v2 synthetic → `export_predictions` → `nosp_eval`. Record the predicted-t bias against the true t.
2. Point the configs at `bunny_dataset_5000.nospds`; run the audit; branch on its verdict.
3. Three-seed training on both splits; export; evaluate; aggregate into `m2_gate_bunny_summary.md` (mean ± std of η, C/C_SAH, beats-SAH %, beats-const %).
4. Update the records (tracker, ablation study, `model1-offset-head-systematic-low-bias`).

## 5. Heightened Test Protocol
| HTP | Test (file :: name) | Exact assertion |
|---|---|---|
| I | `test_m2_bunny_artifacts.py :: reports_exist_and_bound` | each `m2_gate_bunny_*.md` exists, its Provenance table says `MATCH`, and the dataset sha equals the bunny dataset's sha |
| G | `... :: reports_have_baselines` | each report contains const, random and oracle rows |
| G | `... :: three_seeds_present` | the summary lists 3 distinct seeds per split, each with its own bound run dir |
| G | `... :: no_bias_injection` | grep `nosp_eval` sources and `export_predictions.py` for additive offset corrections (`offset +`, `+ 0.01`): none |
| D | `... :: rerun_reproduces` | rerunning `nosp_eval` on the stored predictions → identical metrics table |
| N | `... :: unbound_checkpoint_rejected` | exporting with a 2026-10-02 run dir → exit 4 (proves the chain is active during this run) |
| E | `m2_gate_bunny_summary.md` + drift-diagnosis note in `model1-offset-head-systematic-low-bias` | both cite their exact commands |

## 6. Risks & Mitigations
- **Training time on 5,000 records is small (CPU minutes).** No risk.
- **The audit says nothing to learn.** That is a valid, publishable negative result. Record it and do not force-train for the sake of a number.

## 7. Verification Commands
```
tools\training\.venv\Scripts\python tools\training\model1_generalizer.py --config tools\training\configs\model1_generalizer.yaml --dataset .ignore\benchmark_results\bunny_dataset_5000.nospds --seed 1337
tools\training\.venv\Scripts\python tools\training\export_predictions.py --dataset .ignore\benchmark_results\bunny_dataset_5000.nospds
build\bin\nosp_eval.exe --dataset .ignore\benchmark_results\bunny_dataset_5000.nospds --predictions <csv> --out .ignore\benchmark_results\m2_gate_bunny_interleaved.md
tools\training\.venv\Scripts\python -m pytest tools/training/tests/test_m2_bunny_artifacts.py -q
```

## 8. Done When
- The drift question is answered with evidence. **Superseded, not skipped:** M1 and this M2 run both measure the canonical bunny from the start (the multi-distance dataset), so there is no synthetic-scene drift path to diagnose; the only "drift" question left is single-radius vs multi-radius, answered by the headroom audit (0.69 % -> 1.25 %).
- A bound, baseline-annotated, three-seed M2 result on the bunny exists (or a recorded `NOTHING TO LEARN` audit verdict does), and the tracker reflects it. **Done:** `NOTHING TO LEARN` on the single-radius dataset is superseded by `LEARNABLE` on the multi-distance dataset; the 3-seed x 2-split M2 result is **FAIL** (0/6 runs), fully bound and baseline-annotated — see `.ignore/benchmark_results/m2_gate_bunny_summary.md` and `goal_execution_tracker.md`'s 2026-10-09 entry.
- **Not done (opened as new follow-up work, not assumed away):** a root-cause fix for the axis-accuracy collapse under multi-distance sampling (leading hypothesis: single global position-normalization radius in `compute_norm_stats`).
