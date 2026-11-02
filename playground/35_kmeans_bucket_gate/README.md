# 35_kmeans_bucket_gate

**Status: BUILT, NOT RUN. Implementation only (2026-11-02). No run exists; nothing below is a result. Nothing has been compiled.**

The flow has never been executed in this folder. No gate was fitted, no benchmark was run, and no verdict exists.

## Idea

Idea 34 (`directional-scene-buckets`) runs Model D for all six face buckets at scene start, then builds six trees. This idea asks whether k-means on each bucket's own 35-dim (scene, face) descriptor can decide, before the model is consulted, whether Model D runs for that bucket at all.

- **Features:** the 24 gate features (global 0..6 plus active face 7..23). Reserved and one-hot dimensions are excluded on purpose.
- **Clusters:** Lloyd with k-means++ seeding, fitted offline on idea 34's training rows only (never held-out scenes). Scenes S08, S09 and S10 are refused by the fit tool.
- **Tiers per bucket, at scene start:**
  - **T0:** reuse the static SAH tree. No inference, no build.
  - **T1:** build from the cluster's stored Stage A candidate. No inference.
  - **T2:** run Model D (one batched call per scene at most).
- **Plan:** `.ignore/implementation/plan_kmeans_bucket_gate.md` (Stage 3 Items 2-3, section 7). Backlog entry: `.ignore/todo/todo.md` section P.
- **Library and tools:** `cpp/` (namespace `nosp::kbg`, target `kbg_core`; tools `kbg_fit`, `kbg_bench`), gate configuration in `configs/gate.json`.
- **Rules:** `playground/PLAYGROUND_RULES.md`. Every number that reaches the gate is read from `kbg_fit` or `kbg_bench` (the latter runs the deployed ONNX files). Python only pools those numbers.

## Entrants (`kbg_bench`, all scored on the same P_E rays and frusta)

| Id | Entrant | Built from |
|---|---|---|
| E0 | static SAH | `BuildDefaultSAH`, one tree for every face |
| E2_s0..2 | always run Model D (idea 34's model, same seed) | `dsb::RunSceneStart` with each exported ONNX |
| G_s0..2 | k-means gate (the tested arm) | `RunGatedSceneStart` with `gate.nospkbg` |
| C1_s0..2 | control: single global decision (k = 1) | `RunGatedSceneStart` with `gate_k1.nospkbg` |
| C2_s0..2 | control: shuffled tiers (G's tier counts per scene, assigned to faces by a fixed seed) | `RunGatedSceneStart` |

## Gate (declared before any run, rule 4; also in `scripts/run_flow.py`)

> PASS when, on the held-out scenes S08, S09 and S10, the k-means gate (G, the mean over the three Model D seeds) avoids running Model D on at least 30 % of the 18 held-out buckets, its mean composite ray cost pooled over the three scenes is no more than 1 % worse than always running Model D (E2, same seeds), and on every held-out scene G's mean composite ray cost and mean culling cost are each no more than 1 % worse than static SAH (E0).

- **Units:** one row per held-out scene. Every row repeats the pooled figures:
  - `pooled_skip_rate >= 0.30`, where the skip rate is the sum of T0 and T1 buckets (seed mean, over the held-out scenes) divided by `6 * scenes`.
  - `pooled_ray_worse_vs_e2 <= 0.01`, a ratio of sums.
  - `ray_worse_vs_e0 <= 0.01` and `cull_worse_vs_e0 <= 0.01`, per scene.
- `GateSpec`: quantifier `every`, unit `held-out scene`, `min_units = 3`, `model_scored = True`, `baseline_nested = True` (an all-T2 gate is exactly E2).
- Quick mode uses the same formula on its single scene. A quick run never states a verdict (rule 5).

## Reported, not gated

- tier counts per scene and face, and the `outside_radius` count (especially S08)
- ONNX calls and trees built vs 1 and 6, and memory vs 7 trees
- scene-start breakdown vs E2 (does the gate save real time?)
- G vs E2 and G vs E0 on train scenes S01-S07
- per-tier cost: on T0 and T1 buckets, what E2 achieved (per-face rows)
- the k sweep from calibration (`calibration.csv`)
- the C1 and C2 controls
- `BucketGate::Decide` p99 against 0.1 ms (reported, not gated)

## REVIEW notes (on the verdict, always printed in the report)

- **Trivial pass:** if E2's pooled held-out ray reduction vs E0 is below 1 %: "PASS is trivial: Model D has almost no gain to lose, so skipping it costs nothing."
- **k-means adds nothing:** if C1 meets the same gate and its pooled ray cost is within 0.25 % of G: "a single global decision does as well; clustering adds nothing."
- **Placement adds nothing:** if C2 meets the gate: "shuffled tiers do as well."
- **Small sample (always):** "18 buckets from 3 scenes; one bucket moves the skip rate by 5.6 percentage points."

## Run

```
playground\35_kmeans_bucket_gate\run_all.bat --quick    smoke: S01 S03 S08 (held S08), 1 seed, idea 34's quick outputs (wiring only)
playground\35_kmeans_bucket_gate\run_all.bat            full: S01-S10, 3 seeds, idea 34's full outputs (LONG)
playground\35_kmeans_bucket_gate\run_all.bat --list
```

Build first:

```
cmake --build build --config Release --target kbg_fit kbg_bench
```

Without `build\bin\kbg_fit.exe` and `kbg_bench.exe` the flow exits 2 with a build hint (`--list` and `--describe-gate` still work).

## Dependency on idea 34

This idea reads idea 34's outputs and never edits idea 34. It needs these files under `playground/_output/34_directional_scene_buckets/<mode>/`:

- `02_collect_train_variants/train.nospdsb`
- `03_collect_benchmark/benchmark.nospdsb` and `heldout.nospdsb`
- `06_export/model_d_seed<s>.onnx`
- `07_bench/bench/bench.csv`

If any file is missing, the flow ends **INCOMPLETE** (exit 3) and names `directional-scene-buckets-run`. If idea 34's `verdict.json` says Gate 0 ended the flow (no ONNX exists), the flow ends INCOMPLETE "no model to gate". That is not a FAIL. The sha256 of each input is recorded in the flow's parameters at import, so re-running idea 34 invalidates this flow's resume state.

Idea 34 has not been run either (`playground/_output/34_directional_scene_buckets/` does not exist yet), so this flow cannot produce a result until idea 34's full run exists.

## Stages

| # | Stage | What it does |
|---|---|---|
| 01 | `build_check` | `kbg_fit.exe` and `kbg_bench.exe` exist; `scenes.json` and `configs/gate.json` exist |
| 02 | `inputs_check` | idea 34's inputs for this mode exist (read only); Gate 0 end -> INCOMPLETE "no model to gate" |
| 03 | `fit` | `kbg_fit --train train.nospdsb --config configs/gate.json --grid full\|quick --out-dir <stage>`: writes `gate.nospkbg`, `gate_k1.nospkbg`, `calibration.csv`, `calibration_k1.csv`, `clusters.csv`, `calibration.json`. Never receives `heldout.nospdsb` |
| 04 | `bench` | `kbg_bench` over E0, E2, G, C1, C2 with the deployed ONNX files. Exit 2 and 5 are StepFailed. Writes `bench.csv`, `bench.json`, `bench.md`, `bench_timing.json` |
| 05 | `summary` | the one deciding stage: parity, ONNX calls after scene start (must be 0), cross-check of E0 and E2 against idea 34's `bench.csv` (1e-9 relative), `ctx.decide_gate(GATE_SPEC.evaluate(rows, expected=...))`, and `reports/summary.md` |

Outputs: `playground/_output/35_kmeans_bucket_gate/<mode>/`. The full run also copies `summary.md`, `bench.csv`, `bench.md`, `calibration.csv` and `clusters.csv` to `.ignore/benchmark_results/kmeans_bucket_gate/`.

## Decisions made while building (flagged for the owner)

1. **Quick mode** reads idea 34's quick outputs and the same gate formula on one scene. It never states a verdict in its report.
2. **Tier counts** come from the `tier` column of the per-face rows of `bench.csv` and are reconciled with the per-scene `t0`, `t1`, `t2` counts. A mismatch fails the stage.
3. **Stale-input guard:** the digests are computed at import for both modes, so every `run_flow.py` import hashes idea 34's full-mode files (including the `--describe-gate` call from the integrity check).
