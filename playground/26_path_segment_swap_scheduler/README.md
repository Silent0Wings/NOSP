# 26_path_segment_swap_scheduler

**Status: NOT RUN YET — implementation only (2026-10-16); run is tracked by the todo entry `path-segment-swap-scheduler-run`.**

No data has been collected, no tool has been run and no model has been trained in this folder. Nothing in this README is a result.

## Idea

The user supplies a camera path. Along it, **K = 5 spatial partitions of one mesh** are built and cached in a **bucket** (`.nospswb`). Only one tree is resident at a time; a swap costs a measured load time. A small network (Model 5), trained on data collected along the path, predicts **when to swap** (`Δ = n_y − n_x` segments ahead, or "no swap within the horizon") and **which tree to swap to** (`k_to`).

- **Backlog entry:** `path-segment-swap-scheduler`, section N of `.ignore/todo/todo.md` (sub-task `playground-flow-26`)
- **Plan:** `.ignore/implementation/plan_path_segment_swap_scheduler.md` (Stage 2 Items 8 and 10; §5 acceptance)
- **Depends on (not all built):** `path-specialized-partition` §M (`PathRaySet`, `PathWeightedBuilder`, `--write-path`), `runtime-inference-replay-runner`, `dataset-fingerprint-chain` (done), `onnxruntime-runtime-bridge` (done)
- **Related, not the same:** `cached-partition-buckets` (no model, all trees resident), `partitioner-gradient` §J (ideas 10–12, FAIL / NOTHING TO LEARN), `path-specialized-partition` §M (one tree, no swaps)

The flow only drives the C++ tool `build/bin/nosp_swap_scheduler.exe` and the training scripts in `tools/training/`. Every number that reaches a gate, a report or `verdict.json` is read from a tool's JSON/CSV output (rule 9). The only computation in Python is pooling the eval CSVs for Gate 2.

## Decisions

### Owner decisions (plan §1.2, 2026-10-18)

| # | Question | Decision | Where it is in the flow |
|---|---|---|---|
| Q1 | What is one cached partition, and who picks the 5? | Path-weighted trees (section M builder). The path is clustered offline into K = 5 groups; one tree per group. | `build` (K-medoids over the cross-cost matrix) |
| Q2 | What does a swap cost? | Load cost, 1 resident. Only the active tree is resident; a swap costs a measured load time and a load must start early enough to finish before `n_y`. | `label` (`load_times.csv`), `--store disk` |
| Q3 | What does the network output? | The next swap event: at segment `n_x` with active tree `k`, `Δ = n_y − n_x` or "none" and `k_to`. | `train_model5.py` |
| Q4 | What must the network generalize to? | Both regimes, reported separately: **R1** the same path (half-frame poses, never seen) and **R2** perturbed runs of the path (held-out seeds). | `label`, `eval_r1`, `eval_r2` |

### Plan defaults used until the owner decides (plan §1.3)

| # | Question | Default | Flow setting |
|---|---|---|---|
| D1 | Segment count N and cutting | Equal arc length (position path length plus `R_mesh`-weighted angular change). N swept over {32, 64, 128}, 64 headline. | `segments` = 64 (full), 16 (quick). **The N sweep is not in this flow.** |
| D2 | Exchange rate λ between load time and traversal cost | `C_swap = λ · t_load`, λ swept over {0, 0.25, 1, 4, 16}. λ = 0 is the free-swap control. | `label --lambda-sweep` gives all five. Training and Gate 2 use **λ = 1** (`HEADLINE_LAMBDA`). See "Deviations" below. |
| D3 | Where the bucket lives | One `.nospswb` file on disk; a load = read + deserialize into the staging slot. | `label --store disk` |
| D4 | Frame rate for load time | 60 fps, `L_load = ceil(t_load / frame_ms)` | inside the tools |
| D5 | Perturbation ranges for R2 | speed ×[0.5, 2], lateral ≤ 0.25·`R_mesh`, look jitter ≤ 8°, all seeded | inside `label` |
| D6 | Network horizon H | 8 segments; `Δ ∈ {0..7} ∪ {none}` | inside the tools and `train_model5.py` |
| D7 | Workload | Primary-ray composite traversal cost (`C = ct·box + ci·tri`). Frustum culling is a reported second column, not gated. | inside the tools |
| D8 | Gate 1 threshold | ≥ 1 % pooled J reduction of the oracle DP vs **both** static baselines, in at least one regime (same pooled rule as idea 10, 2026-10-17) | `nosp_swap_scheduler gate1` |

Alpha (the path-weighted builder's parameter) is **0.75** in the flow until section M's α sweep exists (plan Stage 1 Item 2).

## Realization model

- **Swaps are realized at segment boundaries only**, on the same grid of N = 64 segments that the oracle schedules over. No policy's realized J can therefore be below the oracle's on that grid.
- **R1 training uses an interleaved validation split**: every 5th segment is held out for validation, so the whole path is trained on rather than a tail of it.
- **ONNX stamps**: each exported model carries `segments`, `grid`, `alpha`, `segmentation_fp`, `lambda` and `dataset_sha256`. `eval` refuses a model whose stamps do not match the bucket and schedule dataset it is run with.

## Gates

Declared here, before any run (PLAYGROUND_RULES rule 4).

**Gate 1 (before any training), decided by the tool.** For the headline path, the oracle schedule must beat the best single bucket tree and the section M whole-path tree by ≥ 1 % pooled J (D8), in at least one regime, per λ. `nosp_swap_scheduler gate1` exits **0** (at least one λ passes in some cell) or **4** (NOTHING TO LEARN: nothing passes). Exit 0 alone does not authorize training. The flow also requires a pass at the **headline λ = 1**: `passing_lambdas` in `gate1.json` must contain it. Otherwise the flow ends `FAIL` (exit 4) with the detail "Gate 1 does not pass at the headline lambda x1; passing lambdas: [...]", even when the tool exited 0. The **λ = 0 free-swap control is a diagnostic and cannot authorize training**: a pass at λ = 0 alone is a FAIL. On 4 the flow ends `FAIL` (exit 4) and **no model is trained**. In both cases the tool's numbers reach `verdict.json` as key metrics: `gate1_<kind>_<r1|r2>_lam<x>_gain_vs_best_single_pct` and `gate1_<kind>_<r1|r2>_lam<x>_gain_vs_whole_path_pct` for every cell (percent, rounded to 4 places), `gate1_<kind>_skipped_runs_<r1|r2>` for the skipped runs, and `gate1_<kind>_passing_lambdas`. Extra paths (full mode) report their Gate 1 but do not stop the flow.

**Gate 2 (the deciding stage `summary`), R2 is the gate.** Over 3 training seeds × the held-out perturbed runs, the R2 network's **pooled realized J** must beat the nominal-path lookup replay (DP schedule replayed by arc position) by **≥ 0.5 %**, with **stall frames ≤ 1 %** of frames and **inference p99 ≤ 0.1 ms** (plan §5.3). R1 (same path, half-frame poses) is **reported either way**; if it does not beat the lookup, the report states that on a fixed path the network adds nothing over the oracle lookup table. Pooling: `Σ` over seeds and runs of the network's `realized_J`, divided by `Σ` over the same seeds and runs of the lookup's `realized_J`. The lookup entrant (`policy` = `lookup`) is the nominal-path DP schedule replayed by arc position; its eval rows carry `lookup_dropped`, which the tool reports and this gate does not read.

The gate is one aggregate row decided with `GateSpec` (`quantifier="every"`, unit `run`) through `ctx.decide_gate`. The spec's quantifier phrase is quoted verbatim from the gate text above.

## Paths

| Path | Kind | Frames | Mode |
|---|---|---:|---|
| Headline: bunny great circle | `great_circle` | 720 | full and quick |
| Bunny front arc | `front_arc` | 720 | full only (reported, Gate 1 only) |
| Fly-through with a revisit | `revisit` | 720 | full only (reported, Gate 1 only; tests non-contiguous groups) |

Pose files are written by `nosp_swap_scheduler write-path --kind … --mesh bunny --frames 720`.

## Flow

```
write_paths              nosp_swap_scheduler write-path            pose CSVs
build_great_circle       nosp_swap_scheduler build                 bucket.nospswb, cost_matrix.nospscm
label_great_circle       nosp_swap_scheduler label --lambda-sweep  schedule_lambda{0,0.25,1,4,16}.nospsws, load_times.csv
gate1_great_circle       nosp_swap_scheduler gate1                 gate1.json        (exit 4, or no pass at x1 -> FAIL, stop)
train_r1 / train_r2      train_model5.py --regime r1|r2 x 3 seeds  model5.pt per seed
export_r1 / export_r2    export_model5_onnx.py                     model5_<regime>_seed<S>.onnx
eval_r1 / eval_r2        nosp_swap_scheduler eval                  lookup/ and network_seed<S>/ eval_<regime>.csv
build_/label_/gate1_    front_arc, revisit (full mode only)
summary                  Gate 2 (pooled R2, R1 reported) -> verdict.json
```

Parameters (`scripts/run_flow.py`, `PARAMS`):

| | full | quick |
|---|---|---|
| paths | great_circle, front_arc, revisit | great_circle |
| segments N | 64 | 16 |
| ray grid | 64×64 | 16×16 |
| R2 training runs (`--runs`) | 64 | 8 |
| validation runs (`--val`) | 8 | 2 |
| held-out runs (`--heldout`) | 32 | 4 |
| training seeds | 1337, 7, 42 | 1337, 7, 42 |
| epochs | 60 | 2 |

Quick is a smoke test and never a result (rule 5). `verdict.json` goes to `_output/26_path_segment_swap_scheduler/<mode>/verdict.json`.

## How to run

Prerequisites: a Release build with `build/bin/nosp_swap_scheduler.exe`, `tools/training/train_model5.py` and `tools/training/export_model5_onnx.py`, and the training venv. Missing tools end the flow `INCOMPLETE` (exit 3) at the first stage that needs them, naming the backlog entry; nothing is computed in their place.

```
playground\26_path_segment_swap_scheduler\run_all.bat --list
playground\26_path_segment_swap_scheduler\run_all.bat --quick
playground\26_path_segment_swap_scheduler\run_all.bat
```

Exit codes follow PLAYGROUND_RULES.md: 0 PASS, 4 FAIL (including Gate 1 NOTHING TO LEARN), 3 INCOMPLETE, 1 ERROR, 2 environment missing. The launcher runs `check_integrity.bat --static --write-verdict` first.

**Do not run the full flow without the owner's OK** (plan §2 principle 12; the N² cross-cost trace and 64-run labelling are long). The quick run is the smoke test to run first.

## Interface assumptions to reconcile when the tools land

The tools are written in parallel, so the flow was authored against the CLI spec and these names. Each one is a single constant or a single line in `scripts/run_flow.py`. A mismatch must end in a loud `StepFailed` or `Incomplete`, never a guessed value.

| What | Assumed | Where |
|---|---|---|
| eval CSV columns (per run row) | `run`, `realized_J`, `stall_frames`, `frames`, `infer_p99_ms` (network only); the lookup rows also carry `lookup_dropped` (not read) | `EVAL_*` constants |
| `gate1` takes all five datasets after one `--dataset` | `--dataset d0 d0.25 d1 d4 d16` | `gate1_stage` |
| `train_model5.py` writes `model5.pt` into `--out` | `model5.pt` | `train_stage` |
| `eval` writes `eval_r1.csv` and `eval_r2.csv` into `--out` for the regimes it scores | `eval_<regime>.csv` | `eval_stage`, `pool_regime` |
| `eval --policy lookup` needs no `--onnx` | omitted | `eval_stage` |
| R1 half-frame poses are derived by `eval`/`label` from the nominal pose file | not passed | `eval_stage` |
| `build` writes `bucket.nospswb` and `cost_matrix.nospscm` into `--out` | those names | `build_stage` |
| `label` writes `schedule_lambda<λ>.nospsws` and `load_times.csv` into `--out` | those names | `label_stage` |
| `gate1` writes `gate1.json` into `--out` (top-level `verdict`, `threshold`, `N`, `K`, `H`, `frame_ms`, `cells`, `passing_lambdas`, `skipped_runs`); exit 0 PASS in some cell, 4 NOTHING TO LEARN, 2 refused (e.g. > 10 % R2Test runs skipped, which ends the flow ERROR) | as stated | `gate1_stage` |

The export and training commands use the flow's interpreter (`fc.PY`, which the launcher sets to the training venv) rather than a bare `python`.

## Deviations and open points (for the owner)

- **Headline λ = 1.** The plan sweeps λ but does not name the λ that trains and gates. The flow uses 1 (the unit exchange rate) for training and Gate 2 and reports the other four λ at Gate 1. To be confirmed.
- **N = 64 only.** The plan's N sweep over {32, 64, 128} (D1) is not in this flow.
- **Ablations not in this flow.** Plan Stage 2 Item 6 asks for no-arc / no-active-tree / no-velocity ablations and an R2 model tested on R1. They are not part of this first flow.
- **No forced training after a Gate 1 NOTHING TO LEARN.** The plan allows it "unless forced and recorded"; this flow does not implement that option.
- **Inference p99 is in the gate** (plan §5.3) although the brief's Gate 2 sentence lists only the J gain and stall frames. The gate text and `GATE_SPEC` both include it. To be confirmed.
- **Baseline nesting.** The lookup schedule is declared `baseline_nested=False`. Since the network's output space contains the lookup's choices, `check_integrity` may flag this for review (REVIEW, not BROKEN).
- **Epochs and quick sizes** (60 / 2, 2 validation runs, 4 held-out runs in quick) are flow choices, not plan values.

## Latest result

None. **NOT RUN YET.** Implementation only (2026-10-16). When a run exists, its numbers go here with the mode, the power state and the verdict, and only full-mode results count.
