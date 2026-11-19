# Plan: idea 142, selection regret vs the single structure

Folder: `playground/142_selection_regret_vs_single/`. Status: CODED, NOT RUN. Gate: owner proposal accepted, item 64 (owner_decisions item 64, 2026-11-16).

## 1. Goal

Idea 46 failed its gate (0/6) because the regret loss did not beat cross-entropy (it lost by 0.15-0.24 %). The same run showed both losses about 5.5 % cheaper than the single structure on interleaved views and no gain on unseen directions (cap_holdout, 1.0). The owner's finding of 2026-11-16 asks for a rework that:

- reports, and gates against, the best single structure (proposed here, accepted by the owner as item 64);
- keeps regret vs CE as a reported line;
- addresses the unseen-region failure;
- runs inference natively and batched, and counts it.

## 2. Lineage

A variant of idea 46 (`46_per_view_selection_regret_loss`). Not a root. It loads by path, and never copies or edits:

- idea 46: `selector_core.py`, `train_selector.py`, `run_flow.py` (its `poses`, `select` and `train` stages, `fold_baselines`, its config with the folds, arms and training settings);
- idea 141: `scripts/decision_timing.py` (table format, tool command, summary reader, counted ratio) and the tool `nosp_x141_decision_timing`;
- idea 55: its recorded time per composite unit per structure (bunny), for the walk time.

## 3. Gate

**gate: owner proposal accepted, item 64** (owner_decisions item 64, 2026-11-16). The proposal of this plan is the deciding gate, in code as `GATE` and `GATE_SPEC`:

> for every seed x split: pooled shipped-policy cost / pooled cost of the best single structure of the training views, on the held-out views, <= 0.985 on interleaved and <= 1.0 on cap_holdout

GateSpec: every seed x split, min 6 units, one criterion `excess_vs_best_single_limit <= 0`. The limit differs per split, so each row carries its ratio minus its limit (0.985 interleaved, 1.0 cap_holdout; config key `gate`). A NaN ratio gives a NaN excess, which fails. Baseline: the best single structure of the training views. The row is the regret network under the shipped policy. Seeds (1337, 7, 42) and folds are idea 46's. Regret vs CE is reported only.

Why this gate:

- `regret / CE <= 1.0` tests the loss, not the method. Idea 46 measured it as a loss.
- On cap_holdout the per-view ceiling is 0.99997 of the global best (idea 40's recorded folds), so `<= 0.985` cannot be met by any policy there. "Do no harm" (`<= 1.0`) is the honest bar where there is no room.
- The global best reads the held-out views. The best single of the training views is what a deployed system could know.

**Original gate reading (idea 46's, not the verdict; config `original_gate`):**

> for every seed x split: pooled regret-arm cost / pooled global-best cost on the held-out views <= 0.985, and pooled regret-arm cost / pooled CE-arm cost <= 1.0

The summary prints it with its would-be pass count (`Q.original_reading`). It decides nothing.

Known weakness of the accepted gate, kept visible: on cap_holdout the best single of the training views was the uniform grid in idea 40's folds, at 1.164 x the global best on the held-out cap. The `<= 1.0` bar against it is easy. Both baselines are in every table, and the original reading shows the global-best view.

## 4. Design

**Baseline.** `best_single`: the entrant measured on every training view with the lowest pooled cost there. Both baselines (global best, best single) are in every table.

**Abstain rule (unseen region).** A view abstains when its angle to the nearest training direction is above `angle_factor` (3.0) x the median nearest-neighbour angle between the distinct training directions. Inputs: training directions only.

**Abstain targets, three policies scored:**

- `network_only`: no abstain (idea 46 as it was).
- `abstain_best_single`: the best single of all training views.
- `abstain_local_single` (shipped): the best single of the 32 nearest training views of the same shell.

The local target is shipped because idea 40's recorded folds show the pooled best single (uniform grid) at 1.164 x the global best on the unseen cap, against 1.000-1.007 for the plain network. This is a design choice the owner can overturn through `shipped_policy`.

**Shares.** Per unit: the share of views served by `network`, `local_single`, `best_single`.

**Batched inference.** Scoring makes one ORT call per graph over all held-out views (`batched_choices`). The bake makes one call over all key centres.

**Baked table.** Idea 141's grid format: cube-map cells (idea 65's keying), 8 per side, x 6 log-radius bands (one per shell) = 2304 keys. Entry = the shipped policy at the key centre; a key that fell to the best single stores no answer. Scored on the held-out views as the reported arm `baked_table`.

**Timing (native).** Idea 141's tool on the held-out views of each unit, arms `net:1`, `net:4`, `net:8`, `netbatch:1`, `netbatch:4`, `netbatch:8`, `table`, `single`. The thread count is the fastest measured. The table arm's answers must equal the Python lookup on the same float32 poses, or the stage fails. Network answers are compared with the Python ORT picks and mismatches reported.

**Counted ratio.** `(sum of walk time + views x decision time) / (sum of best-single walk time)`, walk time = counted cost x idea 55's time per unit of the picked structure. Shown for the network per view, the network batched and the baked table. The network lines count inference only (the angle test is not timed): a lower bound. The baked table is the shipped runtime path and its line is complete. If idea 55's prices are missing, only the decision time is shown and the report says so.

**Not built.** A direction-coverage input feature (it would change idea 46's model). More directions: a run option (`run_options.views_full`), default 1000 so the result compares with idea 46.

## 5. Stages

`poses`, `select` (idea 46's), `precheck` (pins, weights, view-dependence >= 0.05), `train` (idea 46's), `score`, `bake`, `timing`, `summary`. A missing tool or ONNX Runtime is INCOMPLETE. Quick mode: 30 directions, 2 seeds, 2 epochs, 3 timing repeats; wiring only.

## 6. Expected effect (reasoning, not a result)

- Interleaved: almost no view abstains (a held-out direction has training neighbours within the threshold), so the cost ratio should stay near idea 46's 0.945 of the global best.
- cap_holdout: views deep in the cap abstain to the local single. Expected near 1.0 of the global best, which fails idea 46's 0.985 (the original reading) and should meet the gate's do-no-harm limit.
- Counted: a view's walk is about 0.6 ms at idea 55's prices. Idea 46 measured 19 us per pick from Python (about 3 %). A table lookup should be far below 1 us, so the counted ratio of the baked table should sit within about 0.1 % of its walk ratio. The uniform grid's higher time per unit can move the walk ratio away from the counted-cost ratio; the summary shows both.

## 7. What the main session must do

1. Gate: decided (item 64). Still open for the owner: the shipped policy.
2. Build idea 141's tool and run its `--self-check`.
3. Pins in `configs/selector.json` (five files and the tool): filled by the main session; the gate change touched none of the pinned files.
4. Catalog entry and lineage (parent: idea 46), backlog line, then quick run, then full run.

## 8. Execution log

- 2026-11-16, owner request: rework of idea 46 as idea 142. Folder, config, core, flow, tests, README and this plan written. Code only: no build, no run, no training. Pure tests pass. Pins empty.
- 2026-11-16, owner decision (owner_decisions item 64): gate: owner proposal accepted, item 64. `GATE` and `GATE_SPEC` now decide on shipped policy / best single of the training views (0.985 interleaved, 1.0 cap_holdout); idea 46's gate is printed as the original gate reading; config keys `gate` and `original_gate`; tests updated and passing. Code only: no build, no run. Pins untouched.
