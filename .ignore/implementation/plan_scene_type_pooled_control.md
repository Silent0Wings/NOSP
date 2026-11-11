# Plan: scene types against single objects, with a pooled control per type (idea 88)

**Plan Status:** DONE 2026-11-10: FAIL 0/3.

**Source:** owner rounds 32, 34 and 35. Backlog: `scene-type-pooled-control`. Folder: `playground/88_scene_type_pooled_control/`.

## 1. Why

Idea 85 asks whether architecture, clutter and interior scenes gain more from idea 75's pick than single objects, on 48 new meshes. Its costs and picks are recorded, but four timings ended INCOMPLETE: idea 85 requires an A/A control on every one of 48 meshes, and in each timing 2 to 11 of them failed, on different meshes every time, while the median control read 0.047 % from 1. With 48 separate controls at those limits, some fail by chance. This idea asks the same question with one control per type, shaped like the gate statistic, on a fresh timing.

This idea changes no verdict of another idea. Idea 85 stays INCOMPLETE.

## 2. Gate (declared before any code or run)

Chosen by the owner by multiple choice on 2026-11-10 (rounds 34 and 35).

for every category (architecture, clutter, interior), on idea 85's 8 new meshes of that category and its 24 new single-object meshes (8 each of organic, thin and lowpoly), on the held-out unseen directions (cap_holdout): the median over the category's meshes of pooled median traversal time of idea 75's per-view pick / pooled median traversal time of the default SAH tree, divided by the same median over the single-object meshes, < 1, and the upper end of its 95 % bootstrap CI over meshes < 1. For each of the six types, the median over its 8 meshes of the A/A ratio of two separate copies of the default SAH tree must be within 0.25 % of 1, with a 95 % bootstrap CI over meshes of half-width at most 0.5 %; if any type fails this, the verdict is INCOMPLETE, recorded BLOCKED.

GateSpec: every `category`, 3 units, `model_scored=False`. Row criteria: `median_ratio_vs_singles < 1`, `ci_upper_vs_singles < 1`.

## 3. Recipe (fixed before any run)

- **Meshes, costs and picks:** idea 85's, read from `playground/_output/85_root_bvh_scene_type/full/` (its `state.json`, `03_measure/<mesh>/poses.csv` and `04_picks/<mesh>/picks.npz`) and copied into this idea's own output after a sha256 check against a pin list in `configs/pooled.json`. Nothing is re-measured or re-picked. A missing or changed file ends the flow INCOMPLETE or StepFailed. The mesh files are checked by sha256 as in idea 85.
- **Timing:** idea 80's built tool, unchanged and pinned, through idea 81's `build_stage` and `time_stage`: four arms on 216 cap views per mesh, 20 warm-up and 50 timed rounds, every arm on a fresh copy, **order seed 20261119**, 64 rays per side, counted parity on every arm. Fresh: idea 85's timings are not read.
- **Per-mesh scoring:** idea 80's `score_mesh`, as in idea 81's score stage, but no per-mesh A/A stop. Every per-mesh A/A figure is kept and reported.
- **Control per type:** for each of the six types, the median of its 8 meshes' A/A ratios (`aa_ratio`), and a 95 % percentile CI that resamples the type's meshes with idea 56's `split_bootstrap_draws` (10000 resamples, seed 20261109 + 10 + the type's index in architecture, clutter, interior, organic, thin, lowpoly). Half-width is (upper - lower) / 2. A type fails when |median - 1| > 0.0025 or the half-width > 0.005. The control is read before the gate.
- **Statistic:** idea 85's, unchanged: per category, the median of pick / SAH over its 8 meshes divided by the median over the 24 single-object meshes, with idea 85's CI over meshes (10000 resamples, seed 20261109 for the single-object group and that seed plus 1, 2, 3 for the categories, level 0.95). Idea 85's `category_rows`, `row_count_problem` and `type_medians` are called by path, pinned, never edited.

Quick mode: the cheapest mesh of each of the six types, 5 timed rounds, never a verdict. In quick mode a type's control rests on one mesh and is reported, never a stop.

## 4. Reported, not gated

- The same statistic with its CI against plain bvh-index.
- Per type: the control's median, CI and half-width, and how many of its meshes would have failed idea 85's per-mesh rule.
- Per mesh: pick / SAH and pick / plain with CIs, A/A ratio and half-width, counted against time, memory, distinct picked trees, rejected picks.
- Median pick / SAH and pick / plain per type.

## 5. Code

A new folder that calls existing code by path, pinned by sha256, and edits no other idea, the engine or `playground/_shared`. No new C++.

- `scripts/pooled_core.py`: the control per type, as a pure function with unit tests.
- `scripts/run_flow.py`: a `Pipeline` with stages `prepare` (copy and check idea 85's picks), idea 81's `build` and `time`, its own `score` (no per-mesh stop) and `summary` (control per type, then the gate).
- An independent read-only audit before the full run.

## 6. Limits

As idea 85: category labels come from Objaverse tags, exterior views only, traversal only, one thread, one laptop, and the three categories share one single-object group. A pooled control can hide one biased mesh: a mesh whose two SAH copies differ is reported, and its own pick / SAH ratio carries that bias into the median. A bootstrap of a median over 8 meshes is coarse.

## 7. Execution log

2026-11-10, full run: FAIL 0/3 (foreign load 4.8 %, run through `run_measured.bat`, 48 meshes timed in about 30 minutes). The A/A control passed on all six types: medians 0.9997-1.0000, half-widths 0.052-0.209 %; 3 meshes would have failed idea 85's per-mesh rule (2 organic, 1 thin). Statistic (category median pick/SAH over the single-object median 0.9730), with CI upper: architecture 0.9520 (1.0021), clutter 1.0119 (1.0340), interior 0.9811 (1.0080). No category's CI is below 1, and clutter's point value is above 1. Reported against plain bvh-index: architecture 0.9694 (CI 0.9043-0.9892), clutter 0.9791 (0.8730-1.0045), interior 0.9812 (0.9409-1.0001). Median pick/SAH per type: architecture 0.926, clutter 0.985, interior 0.955, organic 0.970, thin 0.977, lowpoly 0.977. Reading: idea 75's pick beats the default SAH on every type of new mesh, by 2-7 % at the median, but the claim that scene types gain more than single objects is not shown on new meshes; architecture comes closest. Quick run before it: every stage ran, never a verdict.

2026-11-10: written by a worker, then an independent read-only audit found no S0 and no S1. Fixed before any run: the manifest is checked against idea 85's pin, an empty mesh list ends INCOMPLETE, the control figures go into the verdict's metrics, the control requires 8 meshes of every type, and the tests check every pin's length. 17 unit tests pass, static integrity OK.

2026-11-10: gate chosen by the owner by multiple choice, recorded as rounds 34 and 35.
