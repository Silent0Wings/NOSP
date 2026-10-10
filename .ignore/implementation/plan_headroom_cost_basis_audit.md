# Implementation Plan: Headroom Cost-Basis Audit (proxy cost vs wall clock)

**Feature Name:** `headroom-cost-basis-audit`
**Plan Status:** 🟡 Planned
**Written:** 2026-10-10
**Target Files:**
- `src/spatial/HeadroomEvaluator.cpp`, `src/spatial/OptimalSliceEvaluator.cpp`, `src/spatial/HeadroomAudit.cpp` (read-only trace of where every number comes from; comments only)
- `src/benchmark/` (timing harness reuse: seeded, warmed, repeated ray-set traversal timing per candidate tree)
- `src/tools/CostBasisAuditMain.cpp` (new CLI `nosp_cost_basis_audit`)
- `tests/spatial/test_cost_basis_audit.cpp` (new)
- `.ignore/benchmark_results/headroom_cost_basis_bunny.md` (new evidence artifact)
**Architectural References:**
- `architectural_solution.md` §3.1 "Cost Objective Function" (the labeler's composite `C = Ct·boxTests + Ci·triTests` is a PROXY of the stated objective; `w3`, `w4` terms are not implemented), §3.4 (fair comparison: same frustum/ray harness for every backend)
- `.agents/AGENTS.md` "Fairness & Oracle Validation" (profiling phases segregated; headless timing)
- Backlog: `headroom-cost-basis-audit` in `.ignore/todo/todo.md` section A (master), mirrored in `.ignore/todo/todo_models_ml.md`; feeds `oracle-integrity-and-headroom-verification` → `cost-weight-sensitivity-and-calibration` (Ci/Ct sweep) and every consumer of `headroom-ceiling-precheck`

---

## 1. Problem Statement & Scope

### 1.1 Problem
The oracle, the SAH baseline, the best-constant baseline and every model's score come from the same C++ proxy: `cost = Ct·boxTests + Ci·triTests` with `Ct = 1`, `Ci = 1.2` (`OptimalSliceEvaluator.cpp` scorer comment; `bunny_view_depth_headroom.md` "Methodology"). The gates are decided on differences of 0.5–1.25 % of that proxy (`headroom_audit_bunny_multidist.md`: oracle gain 1.231 %, view-dependence index 1.246 %). If the proxy's weights are off by a factor the ranking of candidates can change, and because every row shares the proxy no gate can detect it. No measurement in the repository relates proxy cost to wall-clock traversal time on the bunny.

### 1.2 Scope
1. **Cost-source trace:** one table listing every number in `nosp_headroom_audit` and `nosp_eval` reports → the function that computes it → counters used (`boxTests`, `triTests`) → weights. Written into the plan and as comments at the sites.
2. **Wall-clock correlation:** for a sample of (view, candidate) pairs (≥ 200 pairs spanning the headroom bands of §`plan_eta_gate_conditioning.md`), time `TraceRaySet` on the prebuilt tree (seeded ray set, 20 warm-up + 50 timed repeats, median), and report Pearson/Spearman correlation of proxy vs median time per split family, plus the fitted `Ci/Ct` ratio that best explains time.
3. **Verdict sensitivity:** re-state the `headroom_audit_bunny*` verdicts and the M2 model-vs-best-constant rows under (a) the fitted weights and (b) median wall time directly; record whether LEARNABLE / NOTHING TO LEARN and the M2 FAIL stand.

### 1.3 Non-Goals
- No change to the labeler's weights or to any dataset (a weight change is `cost-weight-sensitivity-and-calibration`'s decision, informed by this audit).
- No GPU timing; CPU traversal only, headless.

## 2. Golden Rules
- **Timing is quarantined:** counted labels are deterministic and stay the gate basis; timing columns live in a separate table with variance (HTP `D`).
- **Same rays, same trees:** the timed traversal uses the identical ray set and `FlatBVH` the proxy was computed on; the only variable is the clock.
- **State the basis on every gate number** (HTP `G`): reports say "proxy (Ct=1, Ci=1.2)" or "wall-clock median" explicitly.

## 3. Baseline State (verified 2026-10-10)
- Proxy definition and weights: `OptimalSliceEvaluator.cpp` scorer lambda (comment "cost = Ct * boxTests + Ci * triTests"), `EvaluatorConfig::{ct, ci}`; `ViewpointMetricProfiler::ProfileViewpoint` returns `primaryCost`, `boxTests`, `triTests`.
- `HeadroomAudit` / `nosp_eval` consume stored `costVector`/`sahCost` only (pure functions of the file; `plan_headroom_ceiling_precheck.md` §3).
- Google Benchmark harness exists under `src/benchmark/` (AGENTS.md); no per-candidate-tree timing path exists.
- `oracle-integrity-and-headroom-verification` → `cost-weight-sensitivity-and-calibration` plans a Ci/Ct sweep from 0.5 to 3.0 and nanosecond calibration; this audit supplies its measured input instead of duplicating it.

## 4. Implementation Stages
1. **Trace table** (doc + comments): every report column → source function → counters → weights.
2. **`nosp_cost_basis_audit --dataset X --mesh bunny --pairs 200 --repeats 50 --seed 1337 --out PREFIX`:** rebuild SAH and the sampled candidate trees (`SplitConstrainedBuilder`), trace the stored ray grid with timing, write `PREFIX.csv` (view, candidate, boxTests, triTests, proxy, median_ns, p10_ns, p90_ns) and `PREFIX.md` (correlations per family, fitted Ci/Ct, proxy-rank vs time-rank agreement of the per-view argmin).
3. **Verdict re-statement:** recompute the audit's oracle / best-constant / M2 model rows with (a) fitted weights from the stored counters (exact, no timing needed) and (b) the timed subset; append to `headroom_cost_basis_bunny.md`.
4. Hand the fitted ratio to `cost-weight-sensitivity-and-calibration`.

## 5. Heightened Test Protocol
| HTP | Test | Exact assertion |
|---|---|---|
| U | `test_cost_basis_audit.cpp :: proxy_recomputed_equals_stored` | for 32 bunny views, the rebuilt SAH tree's `Ct·box + Ci·tri` equals the stored `sahCost` bit-for-bit (ties this tool to the labeler) |
| D | `... :: counters_thread_invariant` | counters identical across thread counts; timing columns excluded |
| G | `... :: basis_stated_in_report` | every gate number in `PREFIX.md` carries a basis tag ("proxy" / "wall-clock") |
| N | `... :: refuses_untimed_claim` | `--repeats 0` → exit 2 (no correlation without timing) |
| E | `.ignore/benchmark_results/headroom_cost_basis_bunny.md` | commands, correlation table per family, fitted Ci/Ct, verdict re-statement |

## 6. Done When
- Every M2 gate metric is traceable to a stated cost basis (trace table), the proxy-to-wall-clock correlation is published for the bunny, and the audit / M2 verdicts are re-stated under the fitted weights and under wall time (or the reason wall time is inapplicable is recorded).
