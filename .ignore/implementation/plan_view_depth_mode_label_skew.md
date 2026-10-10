# Implementation Plan: View-Depth Mode-Label Semantics and Class Skew

**Feature Name:** `view-depth-mode-label-skew`
**Plan Status:** 🟡 Planned
**Written:** 2026-10-10
**Target Files:**
- `tools/training/nosp_train/model1.py` (`view_depth_mode_label`, mode-label documentation, class-support report)
- `src/spatial/OptimalSliceEvaluator.cpp` (comment-only: the two headroom definitions and their sign conventions)
- `tools/training/tests/test_mode_head.py` (class-support assertions, threshold table test)
- `.ignore/benchmark_results/mode_label_class_balance.md` (new evidence artifact)
**Architectural References:**
- `architectural_solution.md` §3.1 (cost objective; the headroom both labels are measured in), §3.3 (Model 1 heads; the mode head is an addition, the 3-wide `axis_logits` contract is frozen)
- `design_intent.md` §1.3 (the view-aligned root-plane hypothesis is measured NOT supported: −5.52 % on the bunny)
- Backlog: `view-depth-mode-label-skew` in `.ignore/todo/todo_models_ml.md` (master for the 2026-10-06 follow-ups block) and its mirror in `.ignore/todo/todo.md`
- Related: `mode-head-eval-split-unbalanced` (evaluation side), `view-depth-shift-predictor` / `plan_fake_data_idea_02.md` (the wide-band re-audit that could change the label), `view-depth-traversal-optimization` (closed: criterion unmet)

---

## 1. Problem Statement & Scope

### 1.1 Problem
`view_depth_mode_label` (`tools/training/nosp_train/model1.py:514`) returns `VIEW_DEPTH_MODE = 3` when `viewDepthHeadroomPct > headroomPct` (both finite), else `bestAxis`. The backlog entry quotes "<= 0 on ALL 5,000 records ... fires for ~5.6 % of rows". Those numbers were measured on the retired synthetic `m1_dataset_5000.nospds`. **Measured on the canonical bunny datasets on 2026-10-10** (read-only script over `nosp_schema.load_nosp_dataset`):

| dataset | n | `viewDepthHeadroomPct` mean / median / max | view > 0 (beats SAH) | view > axis (current rule) | class counts X / Y / Z / VIEW |
|---|---:|---|---:|---:|---|
| `bunny_dataset_5000.nospds` | 5000 | −4.433 / −4.679 / +2.394 | 2.84 % | **0.10 % (5 rows)** | 2238 / 2756 / **1** / **5** |
| `bunny_dataset_multidist.nospds` | 6000 | −2.728 / −2.527 / +9.126 | 16.42 % | **0.43 % (26 rows)** | 2540 / 2899 / 535 / **26** |

Threshold variations (share of rows labelled VIEW):

| rule | bunny_5000 | multidist |
|---|---:|---:|
| `vh − ah > 0.0` pp (current) | 0.10 % | 0.43 % |
| `vh − ah > 0.5` pp | 0.00 % | 0.02 % |
| `vh − ah > 1.0` pp | 0.00 % | 0.00 % |
| `vh > 0` (absolute: view beats SAH) | 2.84 % | 16.42 % |
| `vh > 1.0` | 0.40 % | 5.22 % |
| `vh > 2.0` | 0.06 % | 1.53 % |
| `vh >= ah` (ties to view) | 0.10 % | 0.43 % |

Contiguous last-20 % tail (the split `train()` and `evaluate_mode_on_dataset` use): bunny_5000 → X 560 / Y 439 / Z 1 / VIEW **0**; multidist → X 446 / Y 528 / Z 208 / VIEW 18.

Consequences:
1. The 4-way mode head is, on real data, a 3-way problem with a near-empty fourth class (and on the single-radius bunny a near-empty third class too: Z = 1 row). A classifier that never predicts VIEW loses at most 0.43 % accuracy. Any reported mode accuracy is therefore dominated by the axis classes and says nothing about the view-aligned decision.
2. This is not a labelling bug. It is the measured physics already on record (`design_intent.md` §1.3, `bunny_view_depth_headroom.md`: the view-aligned family loses to world-axis roots on average). The skew is the correct consequence of a currently refuted hypothesis, so the threshold must NOT be retuned to manufacture class balance (backlog note).
3. The two headrooms are defined identically in the labeler (`OptimalSliceEvaluator.cpp:299-300` and `:331`: `(sahCost − best)/sahCost·100`, each family's own best vs the same SAH tree), so `vh > ah` is a legitimate "which family won this view" comparison. What the record does NOT carry is the margin's reliability: with the near-tie fraction at 96.6 % the axis best is itself arbitrary to within 1 %, so a `vh − ah` margin below ~1 pp is noise. 26 of the 26 multidist VIEW rows have margin ≤ 0.5 pp (only 1 row exceeds 0.5 pp).

### 1.2 Scope
- Document the headroom definitions, the sign conventions and the derivation rule in one place (`model1.py` docstring + labeler comment), including the measured class-balance table above.
- Decide the threshold rule against measured data: (a) keep `vh > ah` (margin 0) and treat VIEW as a rare class with reported support, or (b) a margin rule `vh − ah > m` with `m` tied to the labeler's near-tie tolerance (1 %), which on current data yields an EMPTY class and therefore a 3-way head. Scoped recommendation: **(a) with a documented noise floor** — the label stays a faithful "family winner" and the rarity is reported, not hidden; (b) is recorded as the rule to switch to only if the wide-band re-audit (`view-depth-shift-predictor` → `re-audit-wide-band`) makes the view family win by a margin above the near-tie floor on a non-trivial share of views.
- Make class support visible wherever mode accuracy is printed (feeds `mode-head-eval-split-unbalanced`).
- Add a regression test that the label rule is exactly the documented one and that the class-balance table is reproducible from the dataset.

### 1.3 Non-Goals
- No change to the labeler's cost math, the sweep band or the dataset schema (the wide-band sweep is `view-depth-camera-to-object-slide`).
- No change to the 3-wide `axis_logits` ONNX contract; the 4-way `mode_logits` output stays (the exporter test pins it).
- No class re-weighting or oversampling in training without a measured reason (a 0.4 % class re-weighted to parity would teach a head to predict a family that loses on average).

## 2. Architectural Principles & Golden Rules
- **The label describes the measurement, not the wish.** A rare class is reported as rare; it is never balanced by moving a threshold.
- **One definition, two sites.** The Python derivation and the C++ headroom fields cite the same formula and the same noise floor (the labeler's 1 % near-tie tolerance).
- **Support travels with accuracy.** No mode accuracy without the per-class support of the evaluated split and the trivial majority-class baseline beside it.
- **Measured, reproducible.** The class-balance table is produced by a script in the repository and re-runnable on any `.nospds`, never pasted by hand.
- **Reference hygiene:** cite only paths that exist.

## 3. Already-Implemented / Baseline State (verified 2026-10-10)
- `view_depth_mode_label` (`model1.py:514-533`): `wins = finite(vh) & finite(ah) & (vh > ah)`; non-finite headrooms never win. Docstring says "derived rather than stored" and names the ONNX-contract reason.
- `Model1ResMLP` emits `mode_logits [B, 4]`; `composite_model1_loss` applies plain cross-entropy on it (`losses.py:629-633`), no class weights.
- `train_model1.py`: `format_mode_report` prints accuracy + 4×4 confusion only; `evaluate_mode_on_dataset` holds out the contiguous last 20 % (see `plan_mode_head_eval_split_unbalanced.md`).
- Labeler: `viewDepthHeadroomPct` written only when `viewDepthValid && sahCost > 0` (`OptimalSliceEvaluator.cpp:298-301`), otherwise left at its default; `headroomPct` at `:329-335`. Both are percent of SAH. `nearTie` uses a 1 % second-best tolerance (`:338-346`).
- Measured status of the view family: `bunny_view_depth_headroom.md` (−1.48 % box tests on high-depth-complexity poses; VERDICT UNMET), `design_intent.md` §1.3.
- The schema reader exposes both fields (`nosp_schema.py:62,72`); the read-only script used for §1.1 lives outside the repo (scratchpad) and is re-created as Stage 1, Item 1.

## 4. Staged Implementation Breakdown

### Stage 1: Measure and Record
- **Stage 1, Item 1:** Add `tools/training/mode_label_balance.py` (read-only CLI: `--dataset PATH [--margins 0,0.5,1,2]`): prints the §1.1 tables (headroom stats, class counts under the current rule, counts under margin rules, counts under absolute `vh > m` rules, the contiguous-tail counts) and writes `.ignore/benchmark_results/mode_label_class_balance.md` with the command line. Pure NumPy over `nosp_schema`.
- **Stage 1, Item 2:** Run it on both canonical datasets and commit the artifact; the numbers in §1.1 are the expected output (regression reference, ±0 rows since the computation is exact).
- **Stage 1, Item 3:** Record the per-row margin distribution for the VIEW class (`vh − ah` for the 5 and 26 rows) next to the labeler's 1 % near-tie tolerance, so the "below noise floor" statement is a printed number, not prose.

### Stage 2: Decide and Document
- **Stage 2, Item 1:** Write the decision (scoped default (a), see §1.2) into `view_depth_mode_label`'s docstring: formula of both headrooms, sign convention (positive = beats SAH), the rule, the noise floor, the measured class shares with the dataset names and date, and the condition under which rule (b) replaces it.
- **Stage 2, Item 2:** Add a comment block in `OptimalSliceEvaluator.cpp` at the two headroom sites stating that both are percent-of-SAH and are compared directly by the Python mode label, and that `viewDepthHeadroomPct` stays at its default when `viewDepthValid` is false (the Python side masks non-finite only; confirm the default is non-finite or document that a 0.0 default is excluded by `viewDepthValid`-equivalent logic — Stage 3, Item 1 tests this).
- **Stage 2, Item 3:** Expose `mode_class_support(records)` beside the label (counts per class) and print it in `train()`'s per-epoch line and in `format_mode_report` together with the majority-class baseline accuracy. This is the hand-off to `mode-head-eval-split-unbalanced` (which owns the split and the per-class metrics).

### Stage 3: Verification
- **Stage 3, Item 1:** `test_mode_head.py`: a fixture record array with known `vh`/`ah` combinations (view wins, axis wins, tie, non-finite view, non-finite axis, `viewDepthValid`-false default) → the documented label for each; the tie goes to the axis (strict `>`).
- **Stage 3, Item 2:** `test_mode_label_balance.py`: on a 64-record fixture the script reproduces hand-computed counts for every rule in the table; on the canonical datasets (skip if absent) the VIEW count equals 5 and 26 respectively.
- **Stage 3, Item 3:** Assert that the report printed by `format_mode_report` contains the support line and the majority-class baseline; `python -m pytest tools/training/tests` green.

## 5. Definite Acceptance Criteria
1. `mode_label_class_balance.md` exists with the command line and the tables for both canonical datasets (`Done when`, "class-balance table under threshold variations").
2. The headroom definition, sign convention, derivation rule, noise floor and the decision are documented in `model1.py` and referenced from the labeler (`Done when`, "headroom definition and its class-balance consequences are documented").
3. The threshold rule is chosen against the measured table, recorded with the rejected alternative and the switch condition; no retuning for balance.
4. Every printed mode accuracy is accompanied by per-class support and the majority-class baseline.
5. Tests from Stage 3 pass; no change to the labeler's cost math, the schema or the ONNX contract.

## 6. Risks & Open Questions
- **The wide-band sweep may change the label.** If `view-depth-camera-to-object-slide` lands and the re-audit turns positive, the label must be re-derived from the new field (not the narrow-band one) and this table re-generated; the decision text names that trigger.
- **A 4-way head with a 0.1 % class** can still be exported (contract unchanged), but its VIEW logit is untrained in practice. The report must say so rather than quoting 4-way accuracy as evidence for the view decision.
