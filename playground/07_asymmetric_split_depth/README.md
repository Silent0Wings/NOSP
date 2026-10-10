# 07_asymmetric_split_depth

**Status: REBUILT 2026-10-09 on real measurements.** Previous flow's verdicts are
**VOID (fake data, `PLAYGROUND_RULES.md` rule 9)**: its audit used a hard-coded
`near_advantage` (2.8/1.1) and its eval scored simulated model costs. Voided per
`playground-fake-data-purge` → `void-fake-verdicts`.

**Current state (2026-10-10):** the 2026-10-09 rebuild has not produced a verdict yet;
`nosp_depth_budget_sweep` is not built (no source or CMake target). The flow therefore
returns **INCOMPLETE** (exit 3). The stale fake verdicts are archived as
`reports/verdict.voided-20261010.json` under `playground/_output/07_asymmetric_split_depth/`.
A verdict comes only from the sweep's JSON (`gatePassed`, `bestGainPct`, `passingShells`,
`buildTimeIncreasePct`); a missing JSON is ERROR, never a decision from prose.

**Hand-off (model stage, not in this flow):** a budget model trained on this experiment's
measured best budgets belongs to `depth-and-plane-predictor` (idea 08). Its training split
must give `interleaved` and `cap_holdout` different index sets; this flow used one
permutation for both, so those splits were identical and cannot be trusted.

**Gate (fixed before the first rebuilt run; does not move):** computed by
`nosp_depth_budget_sweep` per `.ignore/implementation/plan_asymmetric_split_depth_experiment.md`
§5 — asymmetric budgets are **useful** only if, at equal plane/node budget, some
asymmetric setting beats the best symmetric setting by ≥ 1 % mean C/C_SAH on
≥ 2 of 6 shells, on the bunny **and** at least one contrasting mesh, with the
build-time increase reported alongside. PASS = condition met; FAIL = measured
negative result (idea closed either way; no model training is in scope, per the
plan's non-goals).

**Idea:** Measure whether refining the near-camera side and the far side to
different depths beats symmetric refinement at equal budget. Two meanings of
depth are swept: (A) view-optimized plane levels per side,
$d_{\text{near}} \times d_{\text{far}} \in \{0..3\}^2$; (B) SAH granularity per
side, leafSize $\{1..32\}^2$ and maxDepth $\{4..48\}^2$. Every tree is scored by
`ViewpointMetricProfiler` on the frozen metric; every row carries a symmetric
equal-budget reference. Swept over 6 distance shells × ≥ 256 directions × 3
meshes (quick mode: 2 shells × 16 directions × mode A — smoke only, never a
verdict).

- todo.md entry: `asymmetric-split-depth-experiment`
- Plan: `.ignore/implementation/plan_asymmetric_split_depth_experiment.md`

## Layout

```
run_all.bat          A-to-Z entry point (executes scripts/run_flow.py)
scripts/run_flow.py  the flow: sweep -> summary (verdict computed by the C++ sweep)
```
