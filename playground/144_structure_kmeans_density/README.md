# 144_structure_kmeans_density

**Status: CODED, NOT RUN.** Flow and tests written on 2026-11-16 (owner request). Nothing was built, run or measured.
A run ends INCOMPLETE (exit 3) until idea 141's timing tool is built.

**gate: owner proposal accepted, item 64** (owner_decisions item 64, 2026-11-16). Idea 71's original gate is printed beside it as a reported reading and decides nothing.

- **Plan:** [`.ignore/implementation/plan_structure_kmeans_density.md`](../../.ignore/implementation/plan_structure_kmeans_density.md)
- **Lineage:** a variant of idea 71 (`71_structure_kmeans_swap`). It reuses idea 71's `swap_core.py`, idea 141's
  `decision_timing.py` and timing tool, idea 65's recorded outputs and cell keying, and idea 56's bootstrap, all by
  path. No other idea's folder is edited.
- **Rules:** [`../PLAYGROUND_RULES.md`](../PLAYGROUND_RULES.md)

2026-11-16, owner request: idea 71 reworked after the owner's finding 4 (density, k, abstain, headroom, lookup).

## Idea

Idea 71 gave each k-means cluster of camera positions one prebuilt structure. It failed 1 of 3 meshes: the bunny was
11 % cheaper, the dragons lost. Three things were wrong with how it was built, not with the idea:

- k was 64 on every mesh, whatever the data.
- A view far from every training view was still sent to its nearest cluster. The gated region (cap_holdout) has no
  training view at all, so every gated pick was a guess.
- The dragons have almost nothing to win there (per-view ceiling 0.1 % and 0 % under the best single), and the flow
  did not say so before scoring.

This rework keeps idea 71's inputs, columns, splits, seeds and gate, and changes the rest:

| Owner requirement | What the flow does |
|---|---|
| Data density confirmed and reported | `density` stage, before any pick is scored: training views per cluster (idea 71's k = 64 and the chosen k) and per direction cell (96 cells), and the held-out views in cells with no training view |
| Headroom measured and reported first | `headroom` stage: per-view ceiling / best single on training and held-out views; a unit under 0.5 % is marked `no headroom` and shown in its own table |
| k from the training density | the largest of 4, 8, 16, 32, 64, 128 whose fit leaves at least 48 training views in every cluster and no empty cluster; reads keys only |
| Fast fitting (skill, k-means section) | exact Hamerly k-means in numpy: the same centres and labels as idea 71's Lloyd (tested), with the share of skipped distances reported |
| Runtime lookup | a precomputed direction-to-cluster table: 6 x 16 x 16 direction cells x 6 distance bands, each entry the structure of the cluster that serves it; one lookup per view |
| Distance-aware abstain | a key farther from its nearest centre than 1.0 x that cluster's largest training-member distance takes the best single; the share of each path is reported |
| Lookup timed and counted | `timing` stage: idea 141's C++ tool times the table lookup, the nearest-centre loop it replaces and a constant; on the bunny the counted ratio (walk + decision) is reported beside the gate |

## The density, as far as arithmetic goes

Each mesh has 6000 views (1000 directions x 6 shells).

- cap_holdout holds out 900 views (150 directions with y > 0.7), so 5100 train: about **80 training views per
  cluster** at k = 64.
- interleaved holds out 1200 views, so 4800 train: **75 per cluster** at k = 64.

The owner's "about 19 training views per cluster" is not confirmed by this arithmetic. It may come from a quick run
(1/5 of the directions and k = 8 gives about 120) or from another count; the `density` stage writes the real
distribution per mesh, split and seed (min, median, mean, max, empty clusters), and that table is the answer.

What is certain by design: the held-out cap of cap_holdout has **zero** training views. Any pick there is made
from clusters fitted somewhere else.

## Gate (owner proposal accepted, item 64)

gate: owner proposal accepted, item 64 (owner_decisions item 64, 2026-11-16). In code as `GATE` and `GATE_SPEC`:

> for every mesh (bunny, dragon_res4, dragon_res3), taking the worst of 3 k-means seeds: a mesh with headroom (per-view ceiling at least 0.5 % under the best single on its interleaved training views) must have, on the seen directions (interleaved), pooled table-pick cost / pooled best-single-structure cost < 1 with the upper bound of its 95 % bootstrap CI < 1, and on the unseen directions (cap_holdout) a ratio <= 1.0 (do no harm); a mesh without headroom must have both ratios <= 1.0 and is reported as 'no headroom'

- `GateSpec`: every mesh, 3 units. Each row is the worst of the 3 seeds per split, for the table pick (the policy
  that would ship). The limits differ per mesh, so the row carries three 0/1 metrics and the spec asks
  `seen_ok >= 1`, `seen_ci_ok >= 1` and `unseen_ok >= 1`:
  - mesh with headroom: interleaved ratio `< 1`, interleaved CI upper `< 1`, cap_holdout ratio `<= 1.0`;
  - mesh without headroom: both ratios `<= 1.0`, no CI asked (`seen_ci_ok` is 1); the row is marked `no headroom`.
- The headroom mark is the `headroom` stage's: per-view ceiling / best single on the interleaved **training** views,
  under 0.5 % is `no headroom`. No held-out cost picks a mesh's rule.
- A NaN (an unmeasured seed) is never ok, so its mesh fails.

### Original gate reading (idea 71's, not the verdict)

> for every mesh (bunny, dragon_res4, dragon_res3), taking the worst of 3 k-means seeds: on the held-out unseen directions (cap_holdout), pooled table-pick cost / pooled best-single-structure cost < 1, and the upper bound of its 95 % bootstrap CI, resampling whole directions, < 1

Idea 71's gate with "k-means-pick" reworded to "table-pick". It is kept in `configs/kmeans_density.json`
(`original_gate`) and printed in the summary with its would-be pass count. It never changes the verdict. Where the
abstain rule sends every cap view to the best single, its ratio is exactly 1.0 and its strict `< 1` fails by
construction; idea 71 recorded a ceiling of 0.999 and 1.000 on the dragons' cap.

## How it works

| Stage | What it does |
|---|---|
| `inputs` | idea 65's pose lists and sidecars, the cached datasets (`sahCost`), the dragons' mesh sha256, the pins, the eye-position pairing check (idea 71's checks) |
| `headroom` | per mesh and split: best single on the training views; per-view ceiling / best single on training and on held-out views |
| `density` | per mesh, split, seed: views per cluster for k = 64 and for the chosen k; views per direction cell; held-out views in unseen cells |
| `score` | per mesh, split, seed: choose k, fit (Hamerly), give each cluster its cheapest structure, build the table, score three arms on the held-out views, bootstrap CI over whole directions |
| `timing` | per mesh and split (seed 1): idea 141's tool on the held-out poses; parity of the tool's answers with the Python lookup; ns per view; counted ratio on the bunny |
| `summary` | the gate (decides), idea 71's original gate reading, headroom, density, per-seed arms and path shares, timing |

The three arms, all on the same held-out views and measured costs:

- **table** (gated): the lookup table; the best single where the table holds no answer.
- **exact** (reported): the nearest centre per view with the same abstain rule. The gap to `table` is the table's
  quantisation cost.
- **kmeans71** (reported): idea 71's arm, k = 64, no abstain.

Fallback chain: cluster structure -> best single. If no candidate k meets the density, the table is empty and
every view takes the best single. The share of views on each path is reported per unit, split into seen and unseen
direction cells.

## Inference counted

There is no network here. The per-view decision is the table lookup, and it is timed natively by idea 141's tool
(`nosp_x141_decision_timing`, arms `table`, `single` and `knn:1` over the centres). Beside the gate the summary
reports:

- ns per view of the table lookup, of the nearest-centre loop and of a constant answer;
- on the bunny, the counted ratio: (walk time + decision time) / (best single's walk time + the constant's time),
  each view's counted cost priced at its structure's recorded time per unit (idea 55; the default SAH priced as
  flatbvh-sah, as idea 71 does);
- on the dragons: "not timed: no recorded time per unit". Their lookup ns is still measured.

Expected effect, by reasoning only (nothing measured): a table lookup is a few ns against a walk of several hundred
microseconds per view on the bunny, so the counted ratio should equal the walk ratio to four digits. Note that the
time-priced walk ratio can differ a lot from the counted-cost ratio, because idea 55 prices uniform-grid at about
1.5 x the other structures per unit.

## What it does not say

- The memory of the eight structures and their one-time builds are not counted. The table is 9216 int32 entries.
- Costs are counted composites from idea 65's recorded per-view costs, not timed.
- The per-view ceiling is found by trying every column on the same views. No pick can beat it.
- The baseline is the best single column, chosen on the training views; it is one of the table's own answers.
- k, the abstain factor (1.0), the minimum cluster size (48) and the table size (16 per side) are fixed in the
  config before any run and are never tuned on held-out views.
- The `knn:1` timing arm has no abstain test, so it is a lower bound of the exact arm's decision time.

## Before a run (main session)

1. Gate: done (owner proposal accepted, item 64). Open for the owner: the abstain factor (1.0 as coded).
2. Build idea 141's tool (`playground/141_selection_calibrated_fallback/cpp/build_tool.bat`) and check its
   `--self-check`.
3. Pins in `configs/kmeans_density.json`: filled by the main session on 2026-11-16. The gate change touched no pinned file, but it changed this idea's own scripts and config (the flow hash), so a run made before it is stale.
4. Idea 65's full outputs and the three cached datasets must exist (they do for idea 71's run).
5. `run_all.bat --quick` first (wiring only), then `run_all.bat`.

## Run

```bat
playground\144_structure_kmeans_density\run_all.bat --quick    rem smoke run: wiring only, never a verdict
playground\144_structure_kmeans_density\run_all.bat --list     rem stages and resume status
playground\144_structure_kmeans_density\run_all.bat            rem full run
```

Tests (pure, no tool, no run):
`PYTHONDONTWRITEBYTECODE=1 tools/training/.venv/Scripts/python.exe -m pytest -q -p no:cacheprovider playground/144_structure_kmeans_density/tests`
(38 tests, pass, 2026-11-16).

## Log

- 2026-11-16, owner request: folder created as a rework of idea 71 (flow, core, config, tests). Not built, not run.
- 2026-11-16, owner_decisions item 64: gate: owner proposal accepted, item 64. The former proposal is now `GATE` and
  `GATE_SPEC`; idea 71's gate became the reported "original gate reading". Config key `gate_proposal` became
  `gate_rule`, and `original_gate` was added. Tests updated.

## Results

None. Not run.
