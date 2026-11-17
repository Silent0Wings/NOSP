# Plan: idea 71's k-means structure swap, sized by the training density (idea 144)

**Plan Status:** CODED, NOT RUN, 2026-11-16 (owner request: rework of idea 71 after the owner's finding 4). gate: owner proposal accepted, item 64 (owner_decisions item 64, 2026-11-16); idea 71's gate is a reported reading (section 2). Folder: `playground/144_structure_kmeans_density/`. Idea 71's folder and verdict (FAIL 1/3, 2026-11-08) are not touched.

## 1. Goal and lineage

A variant of idea 71 (`71_structure_kmeans_swap`), not a root. Idea 71: k-means over the training views (unit direction + log radius), one prebuilt structure per cluster, the view takes its nearest cluster's structure. Result: bunny 11 % cheaper on cap_holdout, dragon_res4 3 % worse, dragon_res3 exactly 1.0.

The owner's finding (2026-11-16): the idea is sound, the implementation is not. k = 64 was fixed whatever the data; the gated cap_holdout region has zero training views by design; the dragons' ceiling there is 0.1 % and 0 %; there was no "I do not know this view" path; the nearest-centre loop was never timed.

Goal: the same question on the same recorded data, with k chosen from the data, a fast exact fit, an abstain rule, an O(1) lookup, and the density, the headroom and the lookup time reported.

Builds on (by path, read-only): idea 71's `swap_core.py`; idea 141's `decision_timing.py` and its tool `nosp_x141_decision_timing`; idea 65's recorded pose lists and sidecars and its `cell_index`; idea 56's `classifier_core.py` (bootstrap); idea 46's `selector_core.py` (poses, cost table, folds); idea 55's recorded time per composite unit.

## 2. Gate

gate: owner proposal accepted, item 64 (owner_decisions item 64, 2026-11-16, multiple choice).

### Deciding (in code: `GATE`, `GATE_SPEC`)

> for every mesh (bunny, dragon_res4, dragon_res3), taking the worst of 3 k-means seeds: a mesh with headroom (per-view ceiling at least 0.5 % under the best single on its interleaved training views) must have, on the seen directions (interleaved), pooled table-pick cost / pooled best-single-structure cost < 1 with the upper bound of its 95 % bootstrap CI < 1, and on the unseen directions (cap_holdout) a ratio <= 1.0 (do no harm); a mesh without headroom must have both ratios <= 1.0 and is reported as 'no headroom'

Every mesh, 3 units, seeds 1, 2, 3, worst seed per split, bootstrap 10000 resamples with seed 20261108 over whole directions. The limits differ per mesh, so `kmeans_density_core.gate_reading` turns each mesh's worst-seed values into three 0/1 metrics and `GATE_SPEC` asks `seen_ok >= 1`, `seen_ci_ok >= 1`, `unseen_ok >= 1`:

| mesh | interleaved ratio | interleaved CI upper | cap_holdout ratio |
|---|---|---|---|
| with headroom | `< 1` | `< 1` | `<= 1.0` |
| without headroom (`no headroom`) | `<= 1.0` | not asked | `<= 1.0` |

The headroom mark comes from the `headroom` stage: per-view ceiling / best single on the interleaved training views, under 0.5 % (`min_headroom`) is `no headroom`. No held-out cost picks a mesh's rule. A NaN is never ok. Parameters: config `gate_rule` (seen split, unseen split, harm bound 1.0).

Why: the gate asks for a win where there are training views and room to win, and for no loss where there are none.

### Original gate reading (idea 71's; reported, not the verdict)

> for every mesh (bunny, dragon_res4, dragon_res3), taking the worst of 3 k-means seeds: on the held-out unseen directions (cap_holdout), pooled table-pick cost / pooled best-single-structure cost < 1, and the upper bound of its 95 % bootstrap CI, resampling whole directions, < 1

Idea 71's sentence with "k-means-pick" reworded to "table-pick" (criteria: ratio `< 1` and CI upper `< 1` on cap_holdout, worst of 3 seeds). Kept in the config as `original_gate` and printed in the summary with its would-be pass count. With a working abstain rule every cap view outside the clusters' footprint takes the best single, so the ratio is exactly 1.0 and the strict `< 1` fails by construction.

Still open for the owner: the abstain factor, (a) 1.0 x the cluster radius [recommended, as coded]; (b) 0.5 (stricter); (c) 1.5 (looser).

## 3. Design

**Data (unchanged from idea 71).** Idea 65's recorded pose lists and sidecars for bunny, dragon_res4 and dragon_res3; the cached datasets' `sahCost` as column 0; 8 columns; keys = unit direction + log radius; folds from `selector_core.split_views`; rows paired by index, with the count, shell and eye-position checks of idea 71. Nothing is measured again.

**Density, confirmed first.** 6000 views per mesh. cap_holdout holds out 900, so 5100 train: about 80 per cluster at k = 64. interleaved holds out 1200, so 4800 train: 75 per cluster. The owner's "about 19 per cluster" does not follow from this arithmetic; the `density` stage writes the real distribution (min, median, mean, max, empty clusters) for k = 64 and for the chosen k, per mesh, split and seed, and the training and held-out views per direction cell (96 cells), with the count of held-out views in cells that have no training view. In quick mode the numbers are smaller (1/5 of the directions, k from 4 or 8).

**Headroom, first.** Per mesh and split: per-view ceiling / best single on the training views (this sets the `no headroom` mark at under 0.5 %) and on the held-out views (reported; idea 71 recorded 0.999 and 1.000 on the dragons' cap). No-headroom units get their own table and are never hidden inside a FAIL.

**k from the training density.** Candidates 4, 8, 16, 32, 64, 128. For each seed: fit every candidate; keep the largest whose fit has no empty cluster and at least 48 training views in every cluster (8 directions x 6 shells). Only keys are read. If none qualifies, there is no fit and every view takes the best single.

**Fitting: exact Hamerly.** The skill's k-means table says: low dimension, small to moderate k -> Hamerly, Annulus or Shallot (exact). Here d = 4, n about 5000, k <= 128, so one upper and one lower bound per point is enough and the memory is negligible; Elkan's k bounds per point are not needed below about 50 dimensions. Mini-batch is not used: at this size the exact fit takes well under a second, and mini-batch gives a different clustering, which would break comparability with idea 71's arm. The implementation uses idea 71's starting centres and iteration count and computes each centre as the same mean, so the result is bit-identical to idea 71's Lloyd (a test checks centres and labels). The share of point-centre distances skipped is reported.

**Abstain rule (distance-aware, training data only).** Each cluster's radius is the largest distance from its centre to one of its training members. A key is served by its nearest centre only when it is within `abstain_factor` (1.0) x that radius; otherwise it takes the best single. The factor is fixed before any run.

**Runtime lookup: a direction-to-cluster table.** A grid table (idea 141's `GridTable`): 6 x 16 x 16 direction cells (idea 65's cube-map keying) x 6 distance bands (one per shell) = 9216 entries. Each entry is the structure column of the cluster that serves the key's centre, or "no answer" where the abstain rule fires. A view's decision is one key computation and one array read; no distance loop runs per view. The fallback for "no answer" is the best single.

**Arms scored on the same held-out views.** `table` (gated: the shipped policy), `exact` (nearest centre per view with the same abstain rule; shows what the table's quantisation costs), `kmeans71` (k = 64, no abstain: idea 71's arm). Path shares (cluster / best single) are reported per unit, split into seen and unseen direction cells.

**Timed and counted.** Idea 141's tool times three arms on the held-out poses: `table`, `single` (a constant: the timer's floor) and `knn:1` over the centres (the distance loop the table replaces). The stage checks that the tool's table answers equal the Python lookup on the same float32 poses, then reports ns per view. On the bunny it reports the counted ratio (walk + decision) / (baseline walk + constant), with idea 55's recorded time per unit; the dragons have no recorded time per unit and say so. A missing tool is INCOMPLETE.

Expected effect on the counted ratio (reasoning, not a measurement): the lookup is a few ns against several hundred microseconds of walk per view on the bunny, so the decision adds well under 0.01 %. The counted-cost result itself should be at or under idea 71's on interleaved (same clustering family, with k no larger than the data supports), and exactly or nearly 1.0 on the dragons' cap where idea 71 lost 3 % on dragon_res4. The bunny's cap win (0.886 in idea 71) will shrink toward 1.0 as far as the abstain rule fires there; how far is what the run measures.

## 4. Stages

| Stage | Output |
|---|---|
| `inputs` | input hashes; pins checked; pairing checks |
| `headroom` | `headroom.json` |
| `density` | `density.json` |
| `score` | `scores.json`, per unit `__rows.npz` (per-view costs and picks, centres) and `__table.bin` |
| `timing` | `timing.json`, the tool's CSVs and logs |
| `summary` | `gate_summary.md`, the verdict through `GATE_SPEC` |

Quick mode: every 5th direction, k candidates 4 and 8, reference k 8, minimum 12 views per cluster, 200 resamples, 3 timing repeats. Wiring only, never a verdict.

## 5. Files

- `playground/144_structure_kmeans_density/README.md`
- `playground/144_structure_kmeans_density/configs/kmeans_density.json` (pins empty)
- `playground/144_structure_kmeans_density/scripts/kmeans_density_core.py`
- `playground/144_structure_kmeans_density/scripts/run_flow.py`
- `playground/144_structure_kmeans_density/tests/test_kmeans_density.py`
- `playground/144_structure_kmeans_density/run_all.bat`

No C++ in this folder: the lookup is timed by idea 141's tool, called by path.

## 6. Main session, before a run

1. Gate: done (owner proposal accepted, item 64). Owner may still set the abstain factor (1.0 as coded).
2. Build idea 141's tool and run its `--self-check`.
3. Pins: filled by the main session on 2026-11-16; the gate change touched no pinned file. This idea's own scripts and config changed, so the flow hash changed.
4. Add the trackers: catalog entry (one-line description starting "Idea 71's k-means structure swap with ..."), lineage graph, todo, queue.
5. Check that the integrity checker accepts the folder (`check_integrity.bat` static).
6. `run_all.bat --quick`, then the full run (counted cost only: minutes; the timing stage is CPU-only and short, but it is a timing run, so no git or agents while it runs).

## 7. Risks

- The deciding gate passes a no-headroom mesh that only ties (1.0 on both splits): that is the accepted do-no-harm rule, so a PASS can rest on meshes that gain nothing; the summary marks them `no headroom`.
- The original gate reading fails by construction where the abstain rule works (section 2); it is reported only.
- The abstain radius is the cluster's largest member distance; one outlying member widens it. A quantile would be tighter; it was not chosen because it adds a parameter.
- Direction and log radius share one Euclidean key, as in idea 71. A shell step (log 1.5 to log 2, about 0.4 to 0.7) is comparable to a 25 to 40 degree turn, so clusters can span shells.
- The table quantises the pick to cell centres; `exact` is reported beside it so the cost is visible.
- The time-priced reading exists for the bunny only.

## 8. Execution log

- 2026-11-16, owner request: planned and coded (flow, core, config, 36 pure tests, launcher, README). Hamerly checked against idea 71's Lloyd in the tests (same centres and labels). Tests pass: `PYTHONDONTWRITEBYTECODE=1 tools/training/.venv/Scripts/python.exe -m pytest -q -p no:cacheprovider playground/144_structure_kmeans_density/tests` (36 passed). Not built, not run; pins empty; no tracker edited.
- 2026-11-16, owner_decisions item 64: gate: owner proposal accepted, item 64. `GATE` and `GATE_SPEC` now carry the former proposal (criteria `seen_ok`, `seen_ci_ok`, `unseen_ok`, computed by `gate_reading`); idea 71's gate is printed as the "original gate reading (idea 71's, not the verdict)". Config: `gate` is the new sentence, `gate_proposal` became `gate_rule`, `original_gate` added; pins unchanged. Tests updated: 38 passed. Not built, not run.
- 2026-11-17 (tools/runq/record_verdict.py): full run FAIL 1/3: eye_gap_bunny 4.994e-09, eye_gap_dragon_res4 4.998e-09, eye_gap_dragon_res3 4.999e-09, views_per_mesh 6000, ceiling_vs_single_train_bunny_interleaved 0.9418, ceiling_vs_single_heldout_bunny_interleaved 0.9416. Hardware record VALID. owner_decisions item 79.
