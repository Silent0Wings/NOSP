# Idea 30 - kNN active labelling (variant D)

Plan: [`.ignore/implementation/plan_knn_active_labelling.md`](../../.ignore/implementation/plan_knn_active_labelling.md) ·
Family: kNN variant D (A lookup · B warm-start · C confidence gate · **D active labelling / data reduction** · E cross-mesh) ·
Rules: [`../PLAYGROUND_RULES.md`](../PLAYGROUND_RULES.md)

**Status: Implemented 2026-10-16; NOT RUN YET (owner rule: no collection or training in implementation sessions; see the todo run entry). No result exists.**

## Idea

Labelling one pose costs a full 153-candidate sweep (`OptimalSliceEvaluator`). Collection
campaigns and Model 1 / Model 2 training scale with the number of labelled poses, and the
pre-plan probe (plan §3, 2026-10-11, bunny v1000, not a verdict) found 44 distinct winners, and a
greedy set cover at rho >= 0.97 needs 38 planes. Uniform sampling therefore spends most labels where
the answer is already known.

Variant D spends labels only where neighbours disagree:

- **Acquisition (D1).** Given the labelled set L, an unlabelled pose q is scored from its k nearest
  labelled neighbours. `a_vote = 1 - n_top1/k` (vote disagreement); `a_outcome = 1 - min over kNN
  pairs of rho_i(b*_j)` (the neighbours' winners do not serve each other at rho >= 0.97). The
  top-scoring poses are labelled in batches of 1 % of the pool with a minimum-separation rule.
  Acquisition reads only labelled neighbours' cost vectors; an access-counting test enforces this
  (plan Stage 3 Item 2).
- **Reveal honesty.** A pool is a measured dataset, so "acquiring" a pose reveals its stored label.
  The relabel check re-labels the acquired `knn-outcome @ 30 %` set live with
  `nosp_knn_active_label --require-pool-match` and requires bit-equality with the stored records.
  A mismatch voids the verdict (plan §8: switch to true on-demand labelling).
- **Condensing (D2).** Hart CNN in outcome space (keep a pose only if its kNN vote over the kept set
  fails rho >= 0.97 there), then a reduced-NN pass that drops a kept pose when every training pose
  stays served. Reports the kept fraction, test rho and order sensitivity (5 shuffles in full mode,
  2 in quick). Lossless means every servable training pose stays served; the summary shows n_train
  and n_servable beside kept_frac.
- **Downstream.** Model 1 (`tools/training/train_model1.py`) is trained on the `knn-outcome @ 30 %`
  subset and on a `random @ 30 %` subset (3 seeds each), and measured on the test set with
  `nosp_pred_eval`. This arm is a report and never decides.

Non-goals: no new model architecture, no change to the datagen format.

## Gate (declared before any full result, plan Stage 0; PROPOSED until the owner confirms)

> for at least 4 of 5 pool subsets, knn-outcome at B = 30 % keeps rho >= 0.97 on non-flat test views within 2 pp of full-pool and >= 5 pp above fibonacci-uniform at the same budget

- `gap_to_full_pp = 100 * (full-pool.serve_nonflat - knn-outcome@30.serve_nonflat) <= 2`
- `lead_over_fib_pp = 100 * (knn-outcome@30.serve_nonflat - fibonacci-uniform@30.serve_nonflat) >= 5`
- A unit with no non-flat test views has NaN values and fails. Non-flat means headroom > 0.5 % (D4).
- **Units (D6, 2026-10-16).** The five units are DISJOINT SEEDED SUBSETS of one master multi-shell
  pool, not separately generated pools. `nosp_datagen --seed` never changes the poses; it is
  provenance only. Evidence: `src/spatial/BatchDataCollector.cpp:192-204` (`OrbitParamsFor` ignores
  `config.seed`), so per-seed pools would be byte-identical. The master is 6670 views per shell x 3
  shells = 20010 poses; the partition (`partition_seed` 20261016, `split_partition_order`) cuts it into
  five disjoint units of 4002 poses. The test set is a separate dataset (200 views per shell, 600
  poses), and the flow checks that no test camera position equals a master position.
- **Shells (D7, 2026-10-16).** All five units are multi-shell (`0.4,1,4`). The fixed-radius master
  serves quick runs only (D5).
- The gate's unit is the pool subset, so "4 of 5" counts pool subsets. Stage 0 is still PROPOSED:
  the freeze awaits owner confirmation.

The gate is encoded as `GATE_SPEC` in `scripts/run_flow.py` and decided only through
`GateSpec.evaluate` and `ctx.decide_gate`. Full-mode PASS is exit 0; FAIL is exit 4.

## Arms

| arm | selection |
|---|---|
| `random` | uniform random (seeded) |
| `fibonacci-uniform` | deterministic Fibonacci sphere sampling (the uniform reference) |
| `farthest-first` | coverage: largest `a_dist = ||x_q - x_(1)||` first |
| `knn-vote` | vote disagreement `a_vote` |
| `knn-outcome` | outcome disagreement `a_outcome` (the arm the gate is about) |
| `full-pool` | every pool pose (upper reference, budget 100 %) |

Budgets are 5, 10, 20, 30 and 50 % of the pool. The seed set is a 2 % Fibonacci-uniform subset.

## Flow stages

Declared in `scripts/run_flow.py`; the engine numbers the output folders.

| # | stage | what it does |
|---|---|---|
| 01 | `dataset` | master pool (`ensure_dataset`, shared cache) and test set (seed 4242); refuses test == master; exact camera-position overlap check, test vs master (must be 0) |
| 02 | `partition` | `split_partition_order(n, partition_seed)` cuts the master into disjoint unit subsets; writes `unit_<seed>_pool_ids.txt`; asserts pairwise disjointness |
| 03 | `acquire` | `scripts/acquire.py` per unit (`--pool` master, `--pool-ids` unit file): `ids_<arm>_<B>.txt` (master ids), `learning_curve.csv` |
| 04 | `relabel_check` | `nosp_knn_active_label --require-pool-match --pool <master>` on `knn-outcome @ 30`; mismatch -> INCOMPLETE |
| 05 | `condense` | `scripts/condense.py` per unit (`--pool` master, `--pool-ids` unit file), full subset and `knn-outcome @ 30` |
| 06 | `train_model1_arm` | `train_model1.py` on the knn-outcome and random subsets of the first unit, seeds 1337, 2024, 7 |
| 07 | `predict` | idea-local predict (`predict_stage`): the deployed ONNX runs on the test set through `predict_onnx.predict`, root mode, and the CSV's eval_dataset is the TEST set (the shared `S.onnx_predictions` would name the master) |
| 08 | `model1_eval` | `nosp_pred_eval --allow-unbound-forensics` on the test set (report, not gated). Exit 6 is the expected forensic code, because the model trains on a subset by design. Exit 3 is INCOMPLETE; any other exit fails the stage. The flow checks the binding itself: the CSV's eval sha equals the test set, and its train sha equals that model's subset |
| 09 | `gate` | the only deciding stage: `GATE_SPEC` over the learning curves; writes the summary, including a Units section |

The CLI contracts of the acquisition and condensing scripts are in those scripts' headers. The
labelling tool is `build/bin/nosp_knn_active_label.exe`, which the relabel and random-subset steps
require (INCOMPLETE if it is not built).

## How to run

```
playground\30_knn_active_labelling\run_all.bat            full (5 units of 4002 poses from a 20010-pose multi-shell master; test set 600 poses; 64 rays)
playground\30_knn_active_labelling\run_all.bat --quick    smoke run: wiring only, never a verdict
playground\30_knn_active_labelling\run_all.bat --list     stage list and resume status
```

Quick runs use one unit of 120 poses from a 240-pose fixed-radius master, a 60-view test set,
16 rays, budgets 10 and 30, 2 shuffles and 2 epochs. They write `verdict.json` with `"mode": "quick"`
and never decide the gate.

## Outputs

`playground/_output/30_knn_active_labelling/<mode>/` (`full/` or `quick/`):

- `verdict.json`, `state.json` at the mode root;
- `01_dataset/` ... `09_gate/`, one folder per stage (unit id files, acquisition CSVs and ids, relabel
  sidecars, condensing CSVs, Model 1 run folders, predictions and eval reports);
- `09_gate/active_labelling_summary.md`: verdict, Units section (master size, unit size,
  partition_seed, disjointness, test/master overlap), per-unit table, all learning curves, condensing
  table (n_train, n_servable, kept_frac), relabel table and Model 1 arm table.

A full run also copies the summary to `.ignore/benchmark_results/knn_active_labelling/`.

## Result

None. The flow has not been run. The status line above is the only statement of its state.
