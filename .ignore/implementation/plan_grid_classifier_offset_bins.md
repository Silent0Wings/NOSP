# Plan: idea 157, grid classifier with offset bins

Folder: `playground/157_grid_classifier_offset_bins/`. Tool: `build-variants/x157/bin/nosp_x157_infer.exe`.
Parent: idea 130 (`playground/130_view_param_grid_classifier/`, read only). Not a root: a variant of idea 130.
Source: todo `grid-classifier-offset-bins`; owner_decisions item 84 (agent audit of idea 130: REITERATE, the offset head).
Status: built 2026-11-18; full run on ONE seed PASSED 2026-11-18 (kept as `full_1seed_2026-11-18`). Gate ACCEPTED as
proposed and DECLARED by the owner 2026-11-18 (multiple choice, owner_decisions item 138); confirmation on 3 seeds
(`full` = seeds 1337, 2024, 7; the worst seed decides). The 3-seed run is not done yet.

## 1. What it is

Idea 130 picks one of the 21 family-3 normals per view (softmax) and reads the offset t from a per-normal sigmoid
head trained with SmoothL1. That t is never snapped to the 25 measured offsets. In 130's full run the normal choice
was fine and the offset was the loss.

Idea 157 changes one thing: the offset head becomes 21 x 25 offset-bin logits, one row of 25 per normal.

- Decode: normal = argmax of the 21 normal logits; bin = argmax of that normal's 25 bin logits; t = the bin's grid
  offset (the collector's float32 grid), always a measured candidate.
- Loss: idea 130's class terms unchanged (SAH-weighted cross-entropy, expected regret over the per-normal costs,
  view smoothness 0.2), plus
  - cross-entropy of every normal's 25 bin logits against that normal's cheapest measured bin, label smoothing 0.05
    (all 21 rows are taught, so the row of whichever normal is picked has been trained; 130 trained only the best
    normal's offset);
  - expected regret over the 21 x 25 measured costs under p(normal) x q(bin | normal), in SAH units.
- Kept epoch: lowest measured regret of the decoded cell on the validation views.
- Everything else is idea 130's: views, split, features, body (two SiLU layers of 128), batch, learning rate, seed.

Reading note: the todo entry says "trained with expected regret over the 525 measured costs"; the build brief says
cross-entropy with label smoothing. Both terms are in, each with a weight in the config (both 1.0).

## 2. Gate (DECLARED 2026-11-18; owner_decisions item 138)

> NOSP-oriented beats AA-SAH and PCA (pooled cost ratio <= 1.00) on the bunny, with the predicted normal snapped to
> the 21 family-3 icosphere normals; inference latency < 0.1 ms; and view-smoothness regularized. Declared tighter
> before any run: feature building + network + decode, p99 per decision < 20 us on the native path.

ACCEPTED as proposed and DECLARED by the owner 2026-11-18 (multiple choice, owner_decisions item 138); confirmation
on 3 seeds. `GateSpec`, model-scored, on arm `offset_bins`: one row per seed (1337, 2024, 7), reduced by
`worst_seed_row` to the largest value of each metric, so every seed must pass; `min_seeds_full` 3.

| Criterion | Must be | Origin |
|---|---|---|
| `nosp_vs_aa_ratio` | <= 1 | idea 16's gate (as 130) |
| `nosp_vs_pca_ratio` | <= 1 | idea 16's gate (as 130) |
| `nosp_vs_aa_ci_upper` | < 1 | added for the 3-seed confirmation: upper end of the 95 % delta-method range of the ratio over the 600 held-out views |
| `nosp_vs_pca_ci_upper` | < 1 | the same, against PCA |
| `inference_latency_us` (mean of one decision) | < 100 | idea 16's gate (as 130) |
| `inference_latency_p99_us` | < 20 | the todo's "tighter latency limit declared in the config before any run" |

The two confidence criteria come from the task that set the 3-seed confirmation ("the CI upper end below 1"). The
range is the delta method (deterministic, no random draws), so the integrity check's rule-9 scan stays clean.

A PASS that the always-most-common-class ablation matches on the same views is recorded unearned (as 130).

## 3. Baselines and reported arms

- Gated against: AA-SAH (the tool's SAH cost) and the PCA family with the best offset per view, on the same 600
  held-out views. Both are idea 16's baselines; PCA with the best offset per view is an oracle-offset baseline.
- Reported: `grid_21x25` (one joint softmax over 525 cells, trained as in 130), the always-most-common-class
  ablation, the exhaustive family-3 oracle, idea 130's finished run on the same views (read, not re-run).
- Every cost is `nosp_pred_eval`'s rebuild + ray trace (pinned).

## 4. What is counted

- One decision = feature building (30 features from the camera pose, native port of idea 16's encoder) + network +
  argmax normal + that normal's 25 bin logits + argmax bin + grid offset. All of it is inside the timed region.
- Feature time and network time are stamped separately in every call (invariant TSC); mean, p50, p95, p99 of each
  and of their sum. The gated numbers are the mean and the p99 of the sum.
- A/A: the gated backend twice in the confirm pass.
- Not in the latency: the BVH rebuild with the predicted plane. It is the measured cost itself (the ratio), as in
  ideas 16 and 130.
- Holes: none in this task (a split plane, not a visibility decision).

## 5. Where a network runs

| Work | Device | Why |
|---|---|---|
| Training, both arms | GPU (`gpu_train.resolve_device`; CUDA or a loud error) | owner rule, PLAYGROUND_RULES section 14 |
| Decision per view | CPU, native (`nosp_x157_infer`: AVX2 + FMA, scalar fallback) | see below |
| export / guard / predict (600 + 1200 + 1200 rows) | CPU, ONNX Runtime, one batched call each | under 0.3 s in 130; shared `predict_onnx` writes the provenance integrity reads |

The owner's run-time rule: GPU when the result is used by GPU work, when the inference is live, or when it is
expensive. Checked for this idea:

- Used by: the CPU BVH builder (the root split plane). Not a draw input. A GPU evaluation would need a read-back to
  the CPU, which the rule forbids in a timed path.
- Live: one decision per view rebuild, not per frame and not per object.
- Expensive: no. About 26 k weights are read per decision; 130 measured 2.4 us for the same body.

So the CPU path stays, declared in `configs/offset_bins.json` (`cpu_network_work`) and in the README. The todo entry
also says "keep the native AVX2 inference". If the owner counts a per-view rebuild as live, this is the decision to
revisit before a run.

## 6. Pre-check of the four failure sources

1. **Does the model fit the data?** Likely. 130's normal head reached 0.687 top-1 on validation and loses only
   0.09 % of cost to the direction. 130's joint 525-way arm has a low top-1 (0.353) but a good cost (0.9904): the
   cost surface is flat near the best cell, so a near-miss bin is cheap. Risk: 21 separate rows of 25 bins from 128
   hidden units is more head than 130 had; the dense per-row targets are there to cover it.
2. **Is the data dense and good enough?** 4800 training views, 600 validation, 600 held-out; every view carries all
   525 measured costs (2.5 million measured labels in training). Thin points: one mesh (bunny), one seed, and bins of
   rarely-best normals are taught only by the dense per-row targets.
3. **Is the inference format fast?** Native float32, AVX2 + FMA, no ONNX Runtime at run time, weights transposed and
   padded once, only the picked normal's 25 bin rows are computed (26 k of the 91 k weights). Features are built
   natively. Not measured yet for this network.
4. **CPU inference for GPU work, hand-off included?** No GPU work consumes the answer; no hand-off exists. See
   section 5.

Owner's review items of 130's inference path: feature time apart from network time (section 4); sha256 of the
weights file recorded at export and checked by the tool at load, with a config field to freeze it; a scalar fallback
that is timed in every run and forced in a test; the tighter limit in the config; `breakdown.json` per run.

## 7. Room to win, from idea 130's recorded full run

Recomputed from `playground/_output/130_view_param_grid_classifier/full/` (600 held-out views, the same views this
idea scores) and the dataset's measured candidate costs. Cost over AA-SAH:

| What | cost / AA-SAH |
|---|---:|
| Idea 130, gated arm (FAIL) | 1.0019 |
| Idea 130's normal, its t snapped to the nearest grid bin | 1.0013 |
| Idea 130's reported joint arm `grid_21x25` (learned) | 0.9904 |
| Idea 130's normal + the best measured bin of that normal (ceiling with 130's normals) | 0.9895 |
| Exhaustive oracle | 0.9886 |
| Always most common class | 1.0091 |

- 130 is 1.33 % of the SAH cost above the oracle: 0.09 % from the direction, 1.24 % from the offset.
- Its offset is at or below its normal's best measured bin in 14.7 % of views; its normal is the oracle's in 66.8 %.
- To pass, the bin head must recover at least 0.19 of those 1.24 points (15 %). At the ceiling it would be 1.05 %
  under AA-SAH.
- Snapping alone is not enough (1.0013): the gain has to come from learning the bin.
- Evidence that it can be learned: 130's joint arm already reached 0.9904 on these views.
- Against PCA 130 was at 0.9718; that criterion has room.

Honest limits:

- The win, at best, is about 1 % of traversal cost. It is small.
- Three seeds now (confirmation): the verdict is the worst seed, and each ratio's 95 % range upper end must be below 1.
  The 600 views are the same for every seed; the seeds vary the training only.
- If the reported joint arm again beats or equals the gated arm, a PASS is not a clean PASS (PLAYGROUND_RULES
  section 11) and goes to the owner first.
- The expected value in item 84 (about 0.992) is an estimate, not a measurement. Nothing here was run.

## 8. Estimate (rule 14)

Stage `estimate` runs before training and writes `estimate.json`: network rows and seconds per network stage, from a
measured rate (this idea's quick run when present, else idea 130's recorded full run, labelled).

| Stage | Network rows (full) | Device | Estimate |
|---|---:|---|---|
| `train_bins` | 2 160 000 (2 arms x 100 epochs x (2 x 4800 + 2 x 600)) | GPU | about 67 s + start-up, from 130's rate (31.9 s per 1.02 million rows) |
| `export_onnx` | 600 | CPU | under 1 s |
| `guard` | 1 200 | CPU | under 1 s |
| `predict` | 1 200 | CPU | under 1 s |
| `latency` | 8 000 timed native decisions | CPU | under 5 s |

A stage estimated above 30 min stops the run (per seed: one training run of both arms). Full mode also prints the
FULL-RUN MINUTES for its seeds and stops the run above 180 min. The one-seed full run of 2026-11-18 took 76.8 s of
stage time (`train_bins` 61.9 s, `eval` 11.8 s, `latency` 0.4 s; command 91.3 s). Estimate for 3 seeds from the measured rate of the kept one-seed run: about 4.2 min (training about 190 s). The 2026-11-19 queue run stopped at the estimate: the quick-run rate was start-up dominated, and the cap compared the 3-seed total with the per-seed cap.
Full mode stops, saying so, when the kept one-seed record or a measured rate is missing.

## 9. Files

- `configs/offset_bins.json`: parameters, the gate text, pins (filled), `cpu_network_work`.
- `scripts/offset_bins_core.py`, `scripts/native_infer.py`, `scripts/run_flow.py`, `run_all.bat`.
- `cpp/` (`nosp_x157_infer.cpp`, `x157_avx2.cpp`, `x157_mlp.h`, `CMakeLists.txt`, `build_tool.bat`).
- `tests/test_offset_bins.py`, `tests/test_native_infer.py` (51 tests).
- `README.md`.

## 10. Not done

- The 3-seed confirmation run: not run (quick first, then full; the main session starts them). The new code has not
  executed end to end; its pieces are unit-tested (59 tests), and the estimate stage was dry-run on scratch inputs.
- Before the full run: copy `full/` to `full_1seed_2026-11-18/` (the estimate reads it; see README "Run").
- Catalog entry (README card text is updated here; `doc/ideas/catalog.json` is for the main session), lineage graph,
  todo and queue lines: for the main session.

## Execution log

- 2026-11-18 (tools/runq/record_verdict.py): full run PASS 1/1: pca_lambda_max 0.0024, estimate_rows_train_bins 2.16e+06, estimate_rows_export_onnx 600, estimate_rows_guard 1200, estimate_rows_predict 1200, estimate_seconds_train_bins 602.4. Hardware record VALID. owner_decisions item 126.
- 2026-11-18 (confirm_157, worker): gate DECLARED (owner item 138, multiple choice "Confirm on 3 seeds first"); full mode
  set to seeds 1337, 2024, 7 with per-seed training, export, latency, scoring; the verdict is the worst seed; the
  delta-method range upper end below 1 added for both ratios; estimate prints the full-run minutes. Unit tests 59 pass.
- 2026-11-19 (tools/runq/record_verdict.py): full run PASS 3/3: pca_lambda_max 0.0024, estimate_rows_train_bins 6.48e+06, estimate_rows_export_onnx 1800, estimate_rows_guard 3600, estimate_rows_predict 3600, estimate_seconds_train_bins 190.3. Hardware record VALID. owner_decisions item 150.
