# 141_selection_calibrated_fallback

**Status: CODED, NOT RUN.** Written 2026-11-16 (owner request: rework of idea 40). Nothing is built, trained or run. The C++ tool is unbuilt, so a run ends INCOMPLETE (exit 3) at the `timing` stage until the main session builds it.

**Gate: owner proposal accepted, item 64** (owner_decisions item 64, 2026-11-16). The proposal decides; idea 40's gate is printed beside it as a reported "original gate reading".

- **Plan:** [`.ignore/implementation/plan_selection_calibrated_fallback.md`](../../.ignore/implementation/plan_selection_calibrated_fallback.md)
- **Lineage:** a variant of idea 40 (`40_per_view_selection_with_knn_fallback`). It reuses idea 40's flow stages and folds, idea 46's selector, idea 65's direction cells and idea 55's recorded times, all by path. Idea 40's folder is not edited.
- **Rules:** [`../PLAYGROUND_RULES.md`](../PLAYGROUND_RULES.md)

## Why

Idea 40 (FAIL 0/6, 2026-11-07): the network alone was 5.6 % cheaper than the global best on interleaved views (ratio 0.944, the per-view oracle is 0.943). But its confidence thresholds were tuned to a precision target (97 % at 95 % confidence) and no setting reached it on 5 of 6 units. The tiers never fired, so the policy was one structure everywhere: 1.000 on interleaved and 1.164 on cap_holdout.

The owner's finding (2026-11-16): the idea is good, the implementation is not. There was no calibrated confidence, no feasible fallback, a Python loop of one view per call, and no inference time beside the gate.

## What changed

| Idea 40 | Idea 141 |
|---|---|
| Thresholds fitted to a precision target; often no setting exists | Each tier's threshold is the grid value with the lowest measured cost on the calibration fold. "Never" is always a candidate, so a threshold always exists and a tier that does not help stays off |
| Raw network pick, judged by its neighbours' signals | Confidence calibrated with one temperature per unit (fitted on the calibration fold). Trust rule is cost-aware: trust the pick when its expected cost gain over the answer below it beats a margin |
| network -> kNN -> global best | network -> kNN -> table -> best single, with the share of every path reported |
| One view per network call, in a Python loop | One batched call over all views. A baked table (the chain at every key centre) serves a view with one lookup |
| Inference not timed | `nosp_x141_decision_timing` (C++, ONNX Runtime) times the network at 1, 4 and 8 threads (per view and batched), the kNN scan, the table and the baked table. The counted ratio is printed beside the gate |

## The chain

For every view, from the bottom up:

1. **best single:** the structure with the lowest pooled cost on the training and calibration views (idea 40's default entrant).
2. **table:** idea 65's direction cells x 3 distance bands (288 keys), fitted on the training views. It answers when its key holds enough training views.
3. **kNN:** the vote of the 5 nearest training views. It answers when the vote margin is high enough and the neighbours are near enough.
4. **network:** idea 46's selector. With `p = softmax(logits / T)` and `M[w, e]` the mean measured cost of structure `e` relative to the winner `w` on the training views, the expected relative cost is `R(e) = sum_w p(w) M[w, e]`. The pick is trusted when `R(answer below) - R(pick) >= margin`.

The three thresholds are fitted one tier at a time, bottom first. A tie keeps the more cautious setting. No decision reads a held-out cost.

## Gate

gate: owner proposal accepted, item 64 (owner_decisions item 64, 2026-11-16).

### Deciding gate (in code: `GATE`, `GATE_SPEC`; limits in the config under `gate_rule`)

> for every seed x split: a unit with headroom (per-view oracle cost / global-best cost on its held-out views <= 0.985) needs pooled policy cost / pooled global-best cost <= 0.985 and pooled policy cost / pooled selector-only cost <= 1.002; a unit without headroom needs pooled policy cost / pooled global-best cost <= 1.005 and pooled policy cost / pooled selector-only cost <= 1.0 (do no harm)

- Every seed x split, 6 units (seeds 1337, 7, 42; splits interleaved, cap_holdout). The policy is the exact chain.
- A unit has headroom when per-view oracle / global best on its held-out views is at most 0.985.
- The limits differ per unit, so `GateSpec` tests each ratio minus its own limit: `excess_vs_global_best_limit <= 0` and `excess_vs_selector_limit <= 0`. A NaN ratio stays NaN and fails.
- The headroom mark reads held-out costs. It only picks which limits a unit gets, never a choice of the policy.

### Original gate reading (idea 40's, reported, not the verdict)

> for every seed x split: pooled policy cost / pooled global-best cost on the held-out views <= 0.985, and pooled policy cost / pooled selector-only cost <= 1.0

Kept in the config under `original_gate`. The summary prints how many units would pass it. Idea 40 recorded a per-view oracle of 0.99997 of the global best on cap_holdout, so no policy can reach 0.985 there: the three cap_holdout units cannot pass the original gate.

## Stages (`scripts/run_flow.py`, on the pipeline engine)

| Stage | What | State |
|---|---|---|
| `pins` | config pins: each empty or a sha256 that matches its file | built |
| `poses` | idea 40's stage: `nosp_datagen --dump-poses`, 1000 directions x 6 shells | idea 40's, unchanged |
| `select` | idea 40's stage: `nosp_structsel` -> `.nospstruct` sidecar | idea 40's, unchanged |
| `train` | idea 40's stage: idea 46's CE selector per seed x split, training fold only -> ONNX | idea 40's, unchanged |
| `calibrate` | temperature, regret matrix, kNN index, table tier, the three thresholds, all on the calibration fold | built, unrun |
| `score` | the chain on held-out views (one batched network call), path shares, the baked table arm, the tool's input files | built, unrun |
| `timing` | the tool on each unit's held-out views; its answers checked against Python; the counted ratio | built, unrun; INCOMPLETE until the tool is built |
| `summary` | `gate_summary.md`, the GateSpec decision, the original gate reading | built, unrun |

## Inference counted

The gate counts traversal work, not time. Beside it the summary prints, per unit:

`counted ratio = (walk time + decision time) / (best single's walk time + the constant's decision time)`

- **Walk time:** each view's counted cost x its structure's recorded time per unit (idea 55, bunny).
- **Decision time:** measured by the tool on the held-out views. `chain` is the sum of the network, kNN and table medians, because the exact chain evaluates every tier per view. `baked` is one table lookup.
- **Threads:** 1, 4 and 8 are all timed; the fastest by median is used and logged.
- **Phases:** the tool writes features, lookup, inference and decide times per arm to `<prefix>_phases.csv`.

Not applicable here, and why: INT8 or FP16 weights (the model is 20 KB with 4 outputs; no output layer dominates), upload and draw phases (no GPU on this path).

## The tool: `cpp/` -> `build-variants/x141/bin/nosp_x141_decision_timing.exe`

Built by `cpp/build_tool.bat` (standalone CMake project, links onnxruntime only). **Unbuilt and unrun.** Ideas 142, 143 and 144 call it by path.

- Arms: `net:<threads>` (one view per run), `netbatch:<threads>` (one run over all views), `knn:<k>`, `table`, `single`.
- Sessions built once before timing; graph optimisation ENABLE_ALL; the batch dimension fixed; input and output buffers allocated once; the first run is in the warm-up.
- Outputs: `<prefix>_summary.csv` (median, 10th and 90th percentile ns per view), `<prefix>_phases.csv`, `<prefix>_frames.csv`, and `<prefix>_answers_<arm>.i32` with `--dump-answers`.
- `--self-check` covers the cell and band keys, the table lookup and fallback, the kNN scan and vote, the decode, the arm parser and the percentiles. It does not cover the network arms (they need a model file); the flow checks those against Python on a real run.

File formats and the Python side of the contract: `scripts/decision_timing.py`.

## What it does not say

- The memory and the one-time build of the four structures are not counted.
- The counted ratio uses times recorded on the bunny by idea 55. It is not a new timed walk.
- The chain's accept tests (a few comparisons per view) are not timed.
- Thresholds are picked on the calibration fold from small grids. They can still overfit a small fold; the held-out result is the test.
- The gate's baseline (the global best over the whole sidecar) is one of the policy's own choices, as in idea 40.

## Before a run (main session)

1. Gate: decided (owner proposal accepted, item 64). Nothing to ask.
2. Build the tool: `playground\141_selection_calibrated_fallback\cpp\build_tool.bat`, then run it with `--self-check`.
3. Fill the five pins in `configs/calibrated_fallback.json`.
4. Add the catalog entry (first words: "Idea 40's ..."), rebuild the lineage graph, run the static integrity check.
5. `run_all.bat --quick`, then the full run. The full run trains 6 selectors and measures one sidecar, like idea 40.

## Run

```bat
playground\141_selection_calibrated_fallback\run_all.bat --quick    rem smoke run: wiring only, never a verdict
playground\141_selection_calibrated_fallback\run_all.bat --list     rem stages and resume status
playground\141_selection_calibrated_fallback\run_all.bat            rem full run
```

Tests (pure, 57 pass): `PYTHONDONTWRITEBYTECODE=1 tools/training/.venv/Scripts/python.exe -m pytest -q -p no:cacheprovider playground/141_selection_calibrated_fallback/tests`

## Log

- 2026-11-16, owner request: folder created as a rework of idea 40. Core, flow, tool source, config and tests written. Not built, not run.
- 2026-11-16, owner decision (owner_decisions item 64): the proposal is now the deciding gate; idea 40's gate became the reported original gate reading. Config, core, flow and tests updated. Not built here, not run.
