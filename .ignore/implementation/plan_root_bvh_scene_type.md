# Plan: where does idea 75's gain come from, by scene type (idea 85)

**Plan Status:** GATE DECLARED 2026-11-10, before any code or run. Built only: no mesh fetched, no cost recorded, nothing timed.

**Source:** the owner's goal of 2026-11-10, scope B, and owner round 24. Backlog: `root-bvh-practical`. Folder: `playground/85_root_bvh_scene_type/`.

## 1. Why

Idea 81 suggests architecture, clutter and interior scenes gain most from idea 75's pick: median time / default SAH of 0.840, 0.858 and 0.932, against about 0.97 for single objects. Each type had only 3 or 4 meshes, chosen because counted cost predicted a gain. This idea tests the claim on new meshes that were not selected on any result.

This idea changes no verdict of another idea.

## 2. Gate (declared before any code or run)

Chosen by the owner by multiple choice on 2026-11-10 (round 24): against the default SAH, plain bvh-index reported, 8 new meshes per type.

for every category (architecture, clutter, interior), on 8 new meshes of that category and 24 new single-object meshes (8 each of organic, thin and lowpoly), none used in ideas 75, 78 or 81, on the held-out unseen directions (cap_holdout): the median over the category's meshes of pooled median traversal time of idea 75's per-view pick / pooled median traversal time of the default SAH tree, divided by the same median over the single-object meshes, < 1, and the upper end of its 95 % bootstrap CI over meshes < 1. An A/A control of two separate copies of the default SAH tree must have a CI half-width of at most 0.5 % and a ratio within 0.25 % of 1 on every mesh; if it does not, the verdict is INCOMPLETE, recorded BLOCKED.

GateSpec: every `category`, 3 units, `model_scored=False`. Row criteria: `median_ratio_vs_singles < 1`, `ci_upper_vs_singles < 1`.

## 3. Recipe (fixed before any run)

**Meshes.** `tools/meshes/fetch_objaverse.py --per-category 12` extends the existing 4 per category, keeping the same seed, so it adds 8 new ones per type. A mesh is new when its name is not in idea 78's `configs/meshes.json`. Within each type the new meshes are taken in `uid` order, 8 of them; fewer ends the flow INCOMPLETE. The manifest's sha256 is pinned in `configs/scene.json` after the fetch and before any measurement. An empty pin ends the flow INCOMPLETE. Fetching happens outside the flow, and only when the owner allows it. No mesh is ever left out on projected time (round 25).

**Costs.** Idea 78's recipe per mesh: `nosp_datagen`, 240 directions x 6 shells, seed 1337, 64 rays; then idea 75's tool for the 153 joined planes and plain bvh-index. The panel is not measured.

**Pick.** Idea 76's kNN lookup, tuned and fitted on training rows only, with idea 78's `knn_grid`. A rejected plane costs plain bvh-index, the deployed fallback, and is timed as its own copy of plain, as in idea 80.

**Timing.** Idea 80's built tool, unchanged and pinned, through idea 81's `time_stage` and `score_stage`: four arms on 216 cap views, 20 warm-up and 50 timed rounds, every arm on a fresh copy, order seed 20261116, 64 rays per side, counted parity on every arm.

**Statistic.** Per mesh, idea 80's pooled ratio pick / SAH. Per category, the median of those ratios over its 8 meshes, divided by their median over the 24 single-object meshes. The CI resamples meshes, independently inside the category and inside the single-object group, with idea 56's `split_bootstrap_draws` (10000 resamples, seed 20261109 for the single-object group and that seed plus 1, 2, 3 for the categories, level 0.95).

Quick mode: the cheapest mesh of each of the six types, 5 timed rounds, never a verdict.

## 4. Reported, not gated

- The same statistic with its CI against plain bvh-index, which isolates the pick from `bvh-index` itself.
- Per mesh: pick / SAH and pick / plain with CIs, A/A ratio and half-width, counted against time, memory, distinct picked trees and rejected picks.
- Median pick / SAH and pick / plain per type.

## 5. Code

A new folder that calls existing code by path, pinned by sha256, and edits no other idea, the engine or `playground/_shared`. No new C++.

- `scripts/scene_core.py`: mesh selection and the statistic, as pure functions with unit tests in `tests/`.
- `scripts/run_flow.py`: a `Pipeline` with its own `prepare`, `measure`, `picks` and `summary` stages, and idea 81's `build_stage`, `time_stage` and `score_stage`.
- An independent read-only audit before the full run.

## 6. Limits

Category labels come from Objaverse tags and are approximate. Exterior orbit views only. Traversal only, single thread, one laptop, 153 prebuilt trees per mesh. A PASS shows that the whole method helps these scene types more; the plain bvh-index column says how much of that is the pick. The three categories share one single-object group, so their comparisons are not independent.

## 7. Execution log

2026-11-10, full runs, no verdict yet. Run 1: costs and picks for all 48 meshes recorded (about 3.5 hours on every core), then INCOMPLETE because other projects' compiler jobs ran during timing (up to 100 % foreign load); 11 of 48 controls failed. Re-timing with `--from time` on a quiet machine (foreign load 0.1-3.5 % at every sample): INCOMPLETE again, with 2 of 48 controls just over the limit: lowpoly_9668b200 (892 triangles, half-width 0.510 %) and clutter_efda3efc (66920 triangles, half-width 0.624 %, ratio 1.0062). Both also failed in run 1, so the cause may be the meshes rather than the machine. Nothing is changed in the gate. Third timing (`--from time`, foreign load 0.2-1.4 % at every sample): INCOMPLETE, with 4 of 48 controls over the ratio limit (lowpoly_da4100e5 1.0027, architecture_e593681f 1.0029, organic_b76b73a6 1.0033, organic_1cbaa543 0.9973), while the two meshes that failed before now pass (lowpoly_9668b200 1.0000, clutter_efda3efc 1.0018). The median control over the 48 meshes reads 0.047 % from 1 with a half-width of 0.105 %, so the failures move between meshes: with 48 per-mesh controls at these limits, some fail by chance in every run. Retrying until all 48 pass would select on luck, so no further retry is made without the owner. Fourth timing, by the owner's choice (round 29), foreign load 0.5-2.0 %: INCOMPLETE again, with 2 of 48 controls over the half-width limit on two other meshes (lowpoly_9275fe90 0.912 %, interior_0e8bae18 1.333 %). Across four attempts the failing meshes were different each time. Idea 85 stays INCOMPLETE; a new idea with a control rule that fits 48 meshes is the way to an answer. 

2026-11-10: gate chosen by the owner, recorded as round 24. Built with no mesh fetched and no run. An independent read-only audit found no S0 and no S1, and its minor findings were fixed before any run: the training modules that define the cap split are pinned, a mesh is old by uid as well as by file name, a full run's rows must rest on all their meshes, and the summary gained a table per type and the Pearson and memory columns. Limit: a bootstrap of a median over 8 meshes is coarse.
