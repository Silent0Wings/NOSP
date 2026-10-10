# Implementation Plan: Conditioning of the Per-View Mean-η Gate

**Feature Name:** `eta-gate-conditioning`
**Plan Status:** 🟡 Planned
**Written:** 2026-10-10
**Target Files:**
- `src/spatial/HeadroomEvaluator.cpp`, `include/nosp/spatial/HeadroomEvaluator.hpp` (`ComputeEta`, population reporting, conditioning diagnostics)
- `src/tools/HeadroomEvaluator.cpp` (`nosp_eval` report: conditioning table)
- `playground/_shared/stages.py` (`m2_gate_spec`, `nosp_eval` stage: report the diagnostics beside the gate)
- `tests/spatial/test_headroom_evaluator.cpp` (conditioning fixtures)
- `.ignore/benchmark_results/eta_gate_conditioning_bunny.md` (new evidence artifact)
**Architectural References:**
- `architectural_solution.md` §5 milestone M2 (η definition), §3.1 (cost objective)
- `playground/PLAYGROUND_RULES.md` rule 4 (a gate may be re-declared only with a recorded reason), rule 9
- `plan_playground_fake_data_purge.md` §2 principle 1 (one scorer), `plan_fake_data_idea_03.md` §2 ("mean η ... population (a) semantics")
- Backlog: `eta-gate-conditioning` in `.ignore/todo/todo_models_ml.md`; consumers: `fake-data-idea-02..06`, `playground-issue-idea-08/09`, `m2-rerun-on-bunny` successors, `cross-mesh-generalization` (idea 17 gate "mean LOMO eta >= 0.2")

---

## 1. Problem Statement & Scope

### 1.1 Problem
Every model gate in the playground and in M2 reads *mean per-view η ≥ 0.85* with
`η = (C_SAH − C_pred) / (C_SAH − C_opt)` (`HeadroomEvaluator::ComputeEta`, `src/spatial/HeadroomEvaluator.cpp:20-26`). The denominator is the per-view oracle headroom. **Measured on the canonical bunny datasets (2026-10-10, read-only script over the stored cost vectors):**

| dataset | views with headroom ≤ 0.1 % | ≤ 0.5 % | ≤ 1 % | ≤ 2 % | mean headroom |
|---|---:|---:|---:|---:|---:|
| `bunny_dataset_5000` | 21.7 % | 46.7 % | 70.2 % | 95.0 % | 0.686 % |
| `bunny_dataset_multidist` | 13.8 % | 31.8 % | 51.6 % | 81.5 % | 1.231 % |

With a near-zero denominator, a prediction one grid step off the oracle yields η of −10 to −300. The **best constant cell** (Y, t = 0.44; the baseline every model must beat) scores, per view:

| dataset | mean η (population a) | median η | min η | pooled η (Σ/Σ) | mean η on headroom ≥ 1 % (population b) |
|---|---:|---:|---:|---:|---:|
| `bunny_dataset_5000` | **−0.430** | 0.000 | −232.3 | −0.018 | 0.054 |
| `bunny_dataset_multidist` | **−0.281** | 0.005 | −327.1 | −0.023 | 0.042 |

The same effect is visible in the recorded M2 result (`m2_gate_bunny_summary.md`): mean η −3.88 ± 1.78 on population (a) versus −0.19 ± 0.06 on population (b), for the same predictions. Consequences:
1. Mean η over all views is dominated by the flat views (division by a near-zero headroom), so the statistic is ill-conditioned: its value is set by a handful of views, its seed-to-seed spread is large (±1.78), and it cannot distinguish "the model is slightly off on flat views" from "the model regresses on views that matter".
2. A gate of 0.85 on that statistic is unreachable by any predictor that is not the oracle itself on the flat views; even the oracle's η is exactly 1 only because the flat guard returns 1.0 when `headroom ≤ 1e-6` and `C_pred ≤ C_SAH + 1e-5` (`:22-24`), a tolerance that is absolute, not relative, and therefore mesh-scale dependent.
3. The gate is declared the same way in ideas 02–06, 08, 09 and 17, so a model that captures the measured 1.25 % headroom perfectly on half the views and is one step off on the other half would FAIL every one of them. This is a validity defect of the validation, not of the models.

### 1.2 Scope
- Quantify the conditioning on both canonical datasets and on every `nosp_eval` report: share of views by headroom band, the per-view η distribution (mean, median, p10, min), the pooled η, the cost ratio and the best-constant row under the same statistic.
- Add the diagnostics to `nosp_eval` and to the playground gate summary so every mean-η number is printed beside its conditioning.
- Record a recommendation for the gate statistic (with evidence) for the user to re-declare under rule 4. Scoped recommendation: decide on **pooled η** (`Σ(C_SAH − C_pred) / Σ(C_SAH − C_opt)`, already computed as `etaPooled`) **or** mean C/C_SAH versus the best-constant cell; keep per-view mean η as a reported diagnostic restricted to population (b). Both candidates are bounded above by 1 and are not divided per view.
- Do NOT change any declared gate string inside this entry; the gates are re-declared by their owners with the recorded reason (rule 4), as `playground-issue-idea-09` already does.

### 1.3 Non-Goals
- No change to η's definition for population (b) reporting, no change to `ComputeEta` arithmetic (fixtures pin it).
- No retroactive edit of recorded FAIL verdicts. The M2 FAIL stands on the model-vs-best-constant row too (model WORSE by 0.5–1.6 %), which this plan does not contest.

## 2. Architectural Principles & Golden Rules
- **A gate statistic must be bounded and well-conditioned on the data it is applied to.** Per-view ratios with a data-dependent near-zero denominator are reported, never gated, unless the population is restricted by a declared headroom floor.
- **The constant baseline is the bar** (`headroom-ceiling-precheck` rule 2): any gate statistic is printed for the best constant cell on the same views, so a FAIL/PASS is interpretable.
- **Declared text wins** (rule 4): this plan supplies evidence and a recommendation; the owner re-declares and records why.
- **Scale-relative tolerances:** the flat guard compares `C_pred ≤ C_SAH + 1e-5`; costs are counts (tens of thousands), so the absolute tolerance is effectively zero. A relative tolerance (e.g. 1e-6·C_SAH) must be chosen deliberately and tested on the bunny scale.

## 3. Already-Implemented / Baseline State (verified 2026-10-10)
- `HeadroomMetrics` carries `meanEta`, `etaPooled`, `costRatio`, `oracleCostRatio`, `regressionPct`, `fractionNegativeEta` and sorted η percentiles (`HeadroomEvaluator.cpp:110-121`); population (b) exists via `--min-headroom-pct` (default 1.0; `src/tools/HeadroomEvaluator.cpp:10-18,77-83`). The gate is decided on population (a) only (`:12,17-18`).
- `nosp_eval` already prints baseline rows (const / random / oracle / SAH) and "Model vs best constant" (`headroom-ceiling-precheck`).
- `playground/_shared/stages.py` `m2_gate_spec` builds a `GateSpec` on `meanEta` per seed × split; `parse_eval_report` reads `meanEta` from the markdown.
- Idea 17's gate (`mean LOMO eta >= 0.2`, full verdict −13.76 mean vs −4.08 pooled) is another instance of the same conditioning.

## 4. Staged Implementation Breakdown

### Stage 1: Measure
- **Stage 1, Item 1:** `nosp_eval`: add a "Conditioning" table to every report: views by headroom band (≤ 0.1 / 0.5 / 1 / 2 %), per-view η mean / median / p10 / min, pooled η, cost ratio, each for the model AND the best constant cell AND the oracle; `ComputeEta` unchanged.
- **Stage 1, Item 2:** Add a `--eta-flat-rel-tol` option (default = current absolute behaviour, so existing reports are bit-identical) and print which views hit the flat guard.
- **Stage 1, Item 3:** Run on the six bound M2 predictions (re-export from the bound run dirs; `m2_bunny_multidist` kept reports only) and write `eta_gate_conditioning_bunny.md`: the table above plus the model rows. This is the evidence the re-declaration cites.

### Stage 2: Surface in the playground
- **Stage 2, Item 1:** `stages.nosp_eval` parses the conditioning numbers into the stage JSON; `m2_summary` prints pooled η and model-vs-best-constant beside mean η for every seed × split, with the population sizes.
- **Stage 2, Item 2:** `GateSpec` gains an optional `conditioning` field so the integrity checker's `verdict-is-not-trivial` can mark REVIEW when the gated statistic is per-view mean η on a population whose median headroom is below the labeler's 1 % near-tie tolerance.
- **Stage 2, Item 3:** Write the recommendation section into this plan's Execution Status (statistic, threshold derivation from the measured best-constant and oracle rows, and the exact rule-4 sentence for owners to copy).

### Stage 3: Verification
- **Stage 3, Item 1:** `test_headroom_evaluator.cpp`: a 4-view fixture with headrooms {0, 1e-4, 1 %, 5 %} and a prediction one step off on each → per-view mean η is dominated by the 1e-4 view (assert its magnitude), pooled η and cost ratio are not; the flat guard's absolute tolerance is pinned and the relative option produces the documented alternative.
- **Stage 3, Item 2:** Report bit-identity: with default options every existing `nosp_eval` fixture report is unchanged except for the appended table.
- **Stage 3, Item 3:** Playground: `01_axis_split_model1 --quick` summary shows pooled η and the constant row; the integrity check reports OK (or REVIEW with the conditioning reason, never BROKEN).

## 5. Definite Acceptance Criteria
1. Every `nosp_eval` report and every playground gate summary prints the conditioning table beside mean η (`Done when`, clause 1).
2. `eta_gate_conditioning_bunny.md` exists with the measured tables for both datasets and the six bound M2 runs, and a written recommendation for the gate statistic (`Done when`, clause 2).
3. No declared gate string is changed by this entry; owners that re-declare cite this artifact (rule 4).
4. `ComputeEta` arithmetic and existing report numbers are unchanged under default options (fixture bit-identity).
5. `ctest -R headroom` and the playground integrity check pass.

## 6. Risks
- **Owners may keep mean η.** Then the conditioning table still makes every such verdict interpretable, which is the minimum this entry guarantees.
- **Pooled η hides per-view regressions.** Mitigation: `regressionPct` and the p10 of per-view η stay in the report; a recommended gate can pair pooled η with a regression-share cap.
