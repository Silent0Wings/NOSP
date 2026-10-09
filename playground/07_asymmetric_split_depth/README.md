# 07_asymmetric_split_depth

**Status: REBUILT 2026-10-09 on real measurements.** Previous flow's verdicts are
**VOID (fake data, `PLAYGROUND_RULES.md` rule 9)**: its audit used a hard-coded
`near_advantage` (2.8/1.1) and its eval scored simulated model costs. Voided per
`playground-fake-data-purge` → `void-fake-verdicts`.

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
