# M2 Gate — Bunny, Multi-Distance Dataset, 3 Seeds (2026-10-09)

**Verdict: 🔴 FAIL — 0/6 runs pass (0/3 seeds × 2 splits).** Model 1, as currently
specified (`configs/model1_generalizer.yaml` / `configs/model1_cost_aware.yaml`,
7D pose+quaternion features, single global position normalization), is **worse
than a pose-independent constant split** on every single run. This is a clean,
unconfounded negative result — not a measurement artifact.

## What this run fixes vs the withdrawn 2026-10-06 report

The prior M2 FAIL (`m2_gate_interleaved.md`, mean η −3.3088) was **unattributable**:
measured on synthetic geometry, with a checkpoint trained on a different dataset
than it was graded on, and no baseline rows. This run removes all three
confounders:

1. **Real geometry.** `bunny_dataset_multidist.nospds` — the canonical,
   SHA-256-verified Stanford Bunny (4,968 triangles), not a synthetic scene.
2. **Bound checkpoints.** Every run below shows `fingerprint: MATCH` in its
   `nosp_eval` report (training dataset SHA-256 == evaluation dataset SHA-256).
3. **Baseline rows on every report.** oracle, best-constant-cell, random, and
   SAH are all reported alongside the model (see tables below).
4. **Multi-distance camera sampling**, not a single fixed radius: 6 shells
   (0.4×, 0.6×, 1×, 2×, 4×, 8× the auto-fit radius) × 1,000 Fibonacci+relaxed
   directions each = 6,000 views, generated via the new
   `--radius-scales` CLI (`multi-distance-orbit-sampling` plan). This is the
   dataset the 2026-10-08 radius sweep said was necessary: a single radius
   (the old `bunny_dataset_5000`) measured only 0.69 % oracle headroom over the
   best constant split; this multi-distance dataset measures **1.25 %**,
   confirmed below.
5. **Three seeds per split** (1337, 2024, 7), not one.

The 2026-10-06 report's "drift diagnosis" step (retrain-on-v2-synthetic-first)
is superseded: both M1 and this M2 run were measured on the canonical bunny
from the start, so there is no synthetic-scene drift to diagnose.

## Step 0 — Headroom audit (before training)

```
build\bin\nosp_headroom_audit.exe --dataset .ignore\benchmark_results\bunny_dataset_multidist.nospds \
    --out .ignore\benchmark_results\headroom_audit_bunny_multidist --group-by-radius
```

**VERDICT: LEARNABLE** — oracle beats SAH by 1.231 %, beats the best constant
cell by 1.246 % (>= 1.000 % threshold). Pooled numbers match the 2026-10-08
ad-hoc radius-sweep script exactly (oracle 0.98769, best-constant 1.00015),
confirming the productized `--group-by-radius` tool reproduces that evidence.
Full per-shell breakdown: `headroom_audit_bunny_multidist.md`.

**So the headroom genuinely exists. Model 1 is simply not capturing it.**

## Step 1 — Training (3 seeds × 2 splits)

```
python model1_generalizer.py --config configs/model1_generalizer.yaml \
    --dataset .ignore/benchmark_results/bunny_dataset_multidist.nospds \
    --seeds 1337,2024,7 --strategy interleaved
python model1_generalizer.py --config configs/model1_cost_aware.yaml \
    --dataset .ignore/benchmark_results/bunny_dataset_multidist.nospds \
    --seeds 1337,2024,7 --strategy cap_holdout
```

| split | seed | axis accuracy (gate > 0.90) | offset MAE (gate < 0.05) | E[C]/C_best | gate |
|---|---:|---:|---:|---:|---|
| interleaved | 1337 | 0.6917 | 0.1150 | 1.0161 | FAIL |
| interleaved | 2024 | 0.6800 | 0.1183 | 1.0166 | FAIL |
| interleaved | 7    | 0.6650 | 0.1166 | 1.0192 | FAIL |
| cap_holdout | 1337 | 0.4067 | 0.1353 | 1.0216 | FAIL |
| cap_holdout | 2024 | 0.4011 | 0.1365 | 1.1254 | FAIL |
| cap_holdout | 7    | 0.3456 | 0.1522 | 1.0242 | FAIL |

**mean ± std (interleaved):** axis acc 0.6789 ± 0.0109, offset MAE 0.1166 ± 0.0014
**mean ± std (cap_holdout):** axis acc 0.3845 ± 0.0277, offset MAE 0.1413 ± 0.0077

For comparison, the single-radius `bunny_dataset_5000` (see
`configs/model1_generalizer.yaml`'s header comment) measured axis accuracy
0.9507 ± 0.0025 (interleaved) / 0.9458 ± 0.0067 (cap_holdout) — both passing or
near-passing. **Axis accuracy collapsed by ~30-60 points purely from adding
camera-distance variation to the dataset**, while offset MAE roughly tripled.
This points at the feature/normalization pipeline (single global `radius` in
`compute_norm_stats`, scaled over the full 0.4×-8× range), not at the labels:
the headroom audit above proves the labels are learnable.

## Step 2 — Export + `nosp_eval` (M2 exit gate, required η >= 0.85)

```
python export_predictions.py --dataset .ignore/benchmark_results/bunny_dataset_multidist.nospds \
    --run-interleaved <run dir> --run-cap <run dir> --config configs/model1_generalizer.yaml --outdir <dir>
build\bin\nosp_eval.exe --dataset .ignore\benchmark_results\bunny_dataset_multidist.nospds \
    --predictions <csv> --out <report.md> --split-name "<split> seed=<seed>"
```

Every report below shows `fingerprint: MATCH` (checkpoint trained on, and
graded against, the identical dataset SHA-256).

| split | seed | meanEta (a, n=all) | meanEta (b, headroom>=1%) | model C/C_SAH | best-constant C/C_SAH | oracle C/C_SAH | model vs best-constant |
|---|---:|---:|---:|---:|---:|---:|---:|
| interleaved | 1337 | −6.3855 | −0.2179 | 1.00633 | 1.00019 | 0.98791 | WORSE by 0.614 % |
| interleaved | 2024 | −2.8736 | −0.1085 | 1.00544 | 1.00019 | 0.98791 | WORSE by 0.525 % |
| interleaved | 7    | −2.3896 | −0.2466 | 1.00614 | 1.00019 | 0.98791 | WORSE by 0.595 % |
| cap_holdout | 1337 | −2.3119 | −0.3386 | 1.00761 | 0.99525 | 0.98704 | WORSE by 1.236 % |
| cap_holdout | 2024 | −2.5930 | −0.3964 | 1.00786 | 0.99525 | 0.98704 | WORSE by 1.261 % |
| cap_holdout | 7    | −3.6176 | −0.6029 | 1.01106 | 0.99525 | 0.98704 | WORSE by 1.581 % |

**mean ± std meanEta, population (a) — ALL held-out views:**
- interleaved: **−3.883 ± 1.780** (required >= 0.85) — **FAIL**, 3/3 seeds
- cap_holdout: **−2.841 ± 0.561** (required >= 0.85) — **FAIL**, 3/3 seeds

**mean ± std meanEta, population (b) — headroom >= 1 % only:**
- interleaved: **−0.191 ± 0.060** (required >= 0.85) — **FAIL**, 3/3 seeds
- cap_holdout: **−0.446 ± 0.113** (required >= 0.85) — **FAIL**, 3/3 seeds

**The model beats the best constant cell on 0 of 6 runs.** A pose-independent
policy (pick one fixed axis+offset and never look at the camera) outperforms
every trained checkpoint, on both splits, for every seed.

## Interpretation

1. **The headroom is real** (confirmed independently by `nosp_headroom_audit`,
   matching the earlier ad-hoc sweep exactly): 1.25 % mean, pooled across all
   six shells.
2. **Model 1's current architecture/feature pipeline cannot capture it** once
   camera distance varies by 20× (0.4× to 8× auto-fit radius) across the
   dataset. Axis classification — previously the robust gate even on the
   hardest single-radius splits — collapsed to 35-69 % (vs. >90 % required,
   ~95 % historically).
3. **Root-cause hypothesis (not yet tested):** `dataset_preprocessor.compute_norm_stats`
   fits ONE global `radius` (max‖p−center‖) over the whole multi-distance pose
   set, so `p_hat` for the innermost shell (0.4×) is squashed to roughly 1/20th
   the scale of the outermost shell (8×) in the SAME 3 input dimensions the
   axis head reads. This is exactly the risk flagged in
   `plan_multi_distance_orbit_sampling.md` §6 ("Normalization squashes near
   shells to small ‖p̂‖... test a log-radius feature, an explicit sweep, not
   an assumption") — now confirmed by measurement, not assumption.
4. **This is a valid, publishable negative result**, not a bug in the
   measurement pipeline: provenance is bound (`fingerprint: MATCH`
   everywhere), baselines are present, three seeds agree within a tight
   spread (std << the gap to the gate), and the headroom audit independently
   confirms the labels are learnable.

## Follow-up (not in this plan's scope; opened as new work, not assumed)

- Add a per-shell or log-distance feature to the model input (the hypothesis
  in point 3), re-measure with the SAME dataset and same 3 seeds before
  concluding anything about architecture.
- `PoseTensorEncoder` runtime/training parity (multi-distance-orbit-sampling §6)
  was reviewed but found **out of scope for M2**: the live `nosp::neural::
  PoseTensorEncoder` (12D/28D Fourier, consumed by `DynamicPartitionController`)
  is a different, M3-era feature convention from `dataset_preprocessor.
  normalize_poses`'s 7D pose+quaternion convention that this M2 training run
  actually uses — there is no runtime consumer of the 7D convention to check
  parity against yet. Revisit under M3 (real-time engine integration).

## Artifacts

- Dataset: `.ignore/benchmark_results/bunny_dataset_multidist.nospds` (+ `.provenance.json`, format v2)
- Headroom audit: `.ignore/benchmark_results/headroom_audit_bunny_multidist.{md,csv}`
- Per-seed `nosp_eval` reports: `.ignore/benchmark_results/m2_bunny_multidist/seed{1337,2024,7}_{interleaved,cap_holdout}.md`
- Training runs: `.ignore/training_runs/model1_generalizer_20261009-0{12632,13345,13620}` (interleaved),
  `tools/training/runs/model1_cost_aware_20261009-0{14154,15127,15439}` (cap_holdout)
- Seed sweep JSONs: `.ignore/training_runs/model1_seed_sweep_1337-3seeds.json`,
  `tools/training/runs/model1_seed_sweep_1337-3seeds.json`
