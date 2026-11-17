# 142_selection_regret_vs_single

**Status: CODED, NOT RUN.** Code and pure tests only. Nothing is built, trained, measured or timed. A run ends INCOMPLETE (exit 3) until idea 141's timing tool is built.

**Rework log:** 2026-11-16, owner request: idea 46 reworked as a new idea (idea 46's folder and verdict are untouched). Brief: counted inference, native and batched, a table, a fallback with shares, the gate not moved.

**Gate log:** 2026-11-16, gate: owner proposal accepted, item 64 (owner_decisions item 64). The gate against the best single structure of the training views decides; idea 46's gate is a reported reading.

- **Plan:** [`.ignore/implementation/plan_selection_regret_vs_single.md`](../../.ignore/implementation/plan_selection_regret_vs_single.md)
- **Lineage:** a variant of idea 46 (`46_per_view_selection_regret_loss`). It loads idea 46's selector, losses, trainer, stages and config by path, and idea 141's timing contract and tool by path. It copies none of them.
- **Rules:** [`../PLAYGROUND_RULES.md`](../PLAYGROUND_RULES.md)

## Idea

Idea 46 trained a per-view structure selector with two losses, cross-entropy (CE) and regret. Its gate asked whether regret beats CE. Regret lost by 0.15 % to 0.24 %, so the idea failed 0/6. The same run showed both losses about 5.5 % cheaper than the single structure on interleaved views, and no gain on unseen directions (cap_holdout, ratio 1.0).

This idea asks the question the result points at: **does the selector beat the best single structure**, with its inference counted, and without harm where it has no data.

What changes:

1. **Baseline (the gate's, item 64).** The best single structure chosen on the training views. Regret against CE stays as a reported line.
2. **Unseen directions.** An abstain rule: a view far from every training direction does not trust the network.
3. **Runtime.** The shipped policy is baked into a direction x shell table, so a frame does one lookup and no inference.
4. **Counted.** Idea 141's C++ tool times the network (per view and batched, 1, 4 and 8 threads) and the table lookup. The summary shows walk + decision against the best single beside the gate.

## Gate

**gate: owner proposal accepted, item 64** (owner_decisions item 64, 2026-11-16). This idea's proposal is now the deciding gate:

> for every seed x split: pooled shipped-policy cost / pooled cost of the best single structure of the training views, on the held-out views, <= 0.985 on interleaved and <= 1.0 on cap_holdout

- GateSpec: every seed x split, min 6 units, `excess_vs_best_single_limit <= 0`. The excess is the unit's ratio minus its split's limit (0.985 on interleaved, 1.0 on cap_holdout), because the limit differs per split.
- Baseline: the best single structure of the training views (lowest pooled cost on the training fold), scored on the same held-out views.
- It applies to the regret network under the shipped policy. Limits are in the config key `gate`.
- Regret against CE is reported only. It is not a criterion.

**Original gate reading (idea 46's, not the verdict):**

> for every seed x split: pooled regret-arm cost / pooled global-best cost on the held-out views <= 0.985, and pooled regret-arm cost / pooled CE-arm cost <= 1.0

- The summary prints it beside the verdict with its would-be pass count. Its limits are in the config key `original_gate`.
- It is expected to fail as written: idea 46 measured regret 0.15-0.24 % behind CE, and on cap_holdout the per-view ceiling is 0.99997 of the global best (idea 40's recorded folds), so 0.985 is out of reach there.

Caveat on cap_holdout: the best single of the training views was the uniform grid in idea 40's folds, and it costs 1.164 x the global best on the held-out cap. Against that baseline the plain network already reads about 0.86, so `<= 1.0` there is a do-no-harm test that is easy to meet. Both baselines are printed so this is visible.

## How it works

| Stage | What it does |
|---|---|
| `poses` | idea 46's stage: `nosp_datagen --dump-poses`, 1000 directions x 6 shells |
| `select` | idea 46's stage: `nosp_structsel`, every entrant per pose, to a sidecar |
| `precheck` | pins, cost weights, view-dependence index (idea 46's 0.05 rule) |
| `train` | idea 46's stage: CE and regret arms per seed x split, exported to ONNX |
| `score` | one batched ORT call per graph; three policies; both baselines; the share of each path |
| `bake` | the shipped policy at every table key centre, from one batched call; the table is scored on held-out views |
| `timing` | idea 141's tool: network per view and batched at 1, 4, 8 threads, table lookup, constant; parity check; counted ratio |
| `summary` | the gate against the best single (decides), idea 46's original gate reading, counted lines, shares, folds |

**Policies** (all three are scored; `shipped_policy` in the config names the one the gate reads):

- `network_only`: idea 46's selector as it was.
- `abstain_best_single`: a far view takes the best single structure of all training views.
- `abstain_local_single` (shipped): a far view takes the best single structure of its 32 nearest training views of the same shell.

**Abstain rule.** Far means: the angle to the nearest training direction is above 3 x the median spacing of the training directions. Only training directions enter it. No held-out cost is read.

**Why the local single is shipped.** In idea 40's recorded cap_holdout folds, the best single of all training views (uniform grid) costs 1.164 x the global best on the unseen cap, while the plain network is at 1.000 to 1.007. Abstaining to that structure would make the unseen region worse. The structure that wins near the edge of the seen region is the safer answer. Both abstain targets are reported, so the run shows which is right.

**Paths and shares.** The summary gives, per unit, the share of views served by `network`, `local_single` and `best_single`.

**Baked table.** 8 cells per cube-map side x 6 bands (one per shell) = 2304 keys, 4 bytes each. An entry is the shipped policy's pick at the key's centre. A key where the policy fell to the best single stores no answer, and the lookup serves the fallback.

**Counted lines.** For each of three paths (network per view, network batched, baked table) the summary shows the decision time per view and `(walk + decision) / best-single walk`. Walk time is the counted cost priced at idea 55's recorded time per unit for each structure (measured on the bunny). The thread count is picked by the tool's measurement. The network lines count inference only; the angle test is not timed, so they are a lower bound. The baked table line is complete.

## What is not done

- **More direction coverage** is a run option (`run_options.views_full`), not a default. The first full run keeps idea 46's 1000 directions so the two results compare.
- **A direction-coverage input feature** is not built. It would change idea 46's model, and the abstain rule covers the finding.
- The memory and one-time build of keeping every entrant resident are not counted.

## Before a run (main session)

1. Gate: decided (owner proposal accepted, item 64). Still open for the owner: the shipped policy (`abstain_local_single`).
2. Build idea 141's tool (`playground/141_selection_calibrated_fallback/cpp/build_tool.bat`) and run its `--self-check`.
3. Pins in `configs/selector.json`: filled by the main session; none of the pinned files changed with the gate.
4. Quick run first (wiring only), then the full run. It trains 12 selectors and measures one sidecar, like idea 46.

## Run

```bat
playground\142_selection_regret_vs_single\run_all.bat --quick    rem smoke run, never a verdict
playground\142_selection_regret_vs_single\run_all.bat --list
playground\142_selection_regret_vs_single\run_all.bat            rem full run
```

Tests (pure, no tool, no training):
`PYTHONDONTWRITEBYTECODE=1 tools/training/.venv/Scripts/python.exe -m pytest -q -p no:cacheprovider playground/142_selection_regret_vs_single/tests`

## Results

None. Not run.
