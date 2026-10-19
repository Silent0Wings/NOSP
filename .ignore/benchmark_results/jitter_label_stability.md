# Jitter Label Stability on the Stanford Bunny

**Date:** 2026-10-14 (replaces the 2026-10-08 synthetic report, now in Appendix A)
**Backlog:** `jitter-label-stability` · **Plans:** `.ignore/implementation/plan_jitter_label_stability_bunny_remeasure.md` (thresholds frozen there before this run), `plan_jitter_label_stability.md`
**Producer:** `tests/spatial/test_optimal_slice_evaluator.cpp::TestJitterLabelStabilityBunny`, run with `NOSP_JITTER_FULL=1 build/tests/nosp_evaluator_tests.exe`. Two consecutive full runs gave **identical output** (timing lines excluded). The default ctest run executes an 8-pose × 2-seed smoke subset.

## 1. What was measured

| | |
|---|---|
| Mesh | `external/3d/bunny.obj.txt` via `LoadBunnyMesh`, 4,968 triangles |
| Evaluator | `EvaluatorConfig{}` = the collector's `evalCfg`: 50 steps (153 axis candidates), 19 view-depth steps, 64×64 rays, aspect 1, ct 1 / ci 1.2, min triangle ratio 0.05 |
| Pose set `fixed48` | `OrbitRig` Fixed mode, auto-fit radius, 48 poses (the `bunny_dataset_5000` policy: relax 50 / seed 1337, ±90°, fovy 45°) |
| Pose set `shells8x6` | `OrbitRig` Shells mode, 8 directions × scales {0.4, 0.6, 1, 2, 4, 8} = 48 poses (the `bunny_dataset_multidist` policy) |
| Seeds | baseline jitter seed 0 vs seeds 1-8 and 0xC0FFEE (K = 9 pairs per pose; 432 pairs per set and family) |
| Regret | regret_s = (C_s(π_0) − C_s(π_s*)) / C_s(π_s*), both from `ScoreFixedPlane` on the **same** seed-s rays; never clamped |
| ρ | ρ_s = (sah_s − C_s(π_0)) / (sah_s − C_s(π_s*)); undefined (and counted as "no headroom") when the denominator ≤ 0 |
| Flip | axis family: axis or offset step differs; depth family: `viewDepthBestIndex` differs. "≥ 2 steps" is reported separately |
| Non-tie pair | seed 0 **and** seed s both have no other candidate within 1 % of the best (axis: `nearTie`; depth: the same 1 % rule over `viewDepthCostVector`) |

**Hard checks (all passed on all 1,728 pairs):** re-scoring π_s* with `ScoreFixedPlane` reproduces `bestSplit.cost` / `viewDepthBestCost` **bit-exactly**; regret ≥ −1e-4 for every pair.

## 2. Results

| Set / family | pairs | non-tie | flips (all) | flips ≥ 2 steps | non-tie flips | regret mean / p95 / max (all) | no headroom | ρ mean / min (all) | ρ ≥ 0.85 (all) |
|---|---|---|---|---|---|---|---|---|---|
| fixed48 / axis | 432 | **0** | 62.7 % | 242 | — | 0.34 % / 1.10 % / 1.77 % | 72 | −0.18 / −110.97 | 44.2 % |
| fixed48 / depth | 432 | **0** | 51.9 % | 171 | — | 0.25 % / 1.05 % / 2.14 % | 417 | 0.26 / −8.28 | 80.0 % |
| shells8x6 / axis | 432 | 10 | 67.6 % | 280 | 10.0 % (1/10) | 0.80 % / 2.39 % / 4.33 % | 46 | −0.86 / −69.89 | 37.3 % |
| shells8x6 / depth | 432 | 5 | 60.2 % | 196 | 0.0 % (0/5) | 0.48 % / 1.85 % / 3.72 % | 374 | −12,534 / −554,540 | 22.4 % |

Non-tie rows (shells8x6 / axis only has a defined ρ): regret mean / p95 / max 0.17 % / 1.69 % / 1.69 %; ρ mean 0.954, min 0.541, 90 % of pairs ≥ 0.85.

## 3. Verdicts

**Frozen rule** (non-tie pairs: p95 regret ≤ 3 % AND min ρ ≥ 0.85 → keep `jitterSeed = 0`; non-tie flip rate > 5 % → keep the soft-target recommendation):

| Set / family | Seed-0 policy | Soft-target recommendation |
|---|---|---|
| fixed48 / axis | **UNDECIDABLE** (0 non-tie pairs) | UNDECIDABLE |
| fixed48 / depth | **UNDECIDABLE** (0 non-tie pairs) | UNDECIDABLE |
| shells8x6 / axis | **NOT SUPPORTED** (p95 1.69 % passes; min ρ 0.541 fails), n = 10 | SUPPORTED (10.0 %), but n = 10 is a very small sample |
| shells8x6 / depth | **UNDECIDABLE** (5 non-tie pairs, none with headroom) | WITHDRAWN (0/5), n = 5 |

**Post-hoc rule** (the same thresholds on ALL pairs, chosen by the user on 2026-10-14 **after** the smoke run showed 0 non-tie pairs; reported, never substituted for the frozen rule): **FAIL in all four rows**. p95 regret passes everywhere (1.05-2.39 % ≤ 3 %), and every failure comes from min ρ.

## 4. Interpretation (bounded to this scope)

1. **The argmin label is noise-sensitive, the cost is not.** More than half of all labels move under sub-pixel jitter, yet the seed-0 winner costs at most 4.33 % more than the per-seed optimum on the seed's own rays (p95 ≤ 2.39 %). On the bunny almost every view is a near-tie (0-10 of 432 pairs are non-tie), so the hard argmin is not a well-defined target. That is the non-unique optimum `design_intent.md` §1.2 anticipates, now measured.
2. **ρ is not a usable statistic on these poses.** Its denominator is the per-seed headroom over SAH, which is ≤ 0 on 17-97 % of pairs and tiny on many others, so ρ ranges down to −554,540. The post-hoc FAIL and the frozen-rule failure on shells/axis are driven by this conditioning, not by a large cost loss. This is the same defect as `eta-gate-conditioning` (η divides by per-view headroom).
3. **View-depth rarely beats SAH:** "no headroom" covers 417/432 (fixed48) and 374/432 (shells) pairs, consistent with `view-depth-mode-label-skew`.
4. **Policy status:** the label policy `jitterSeed = 0` is **not supported by the frozen thresholds** (undecidable in 3 rows, failed in 1). It stays the collector's behaviour because it gives bit-identical datasets, but the claim "negligible cost regret" is replaced by the regret numbers above. Changing the policy (K-seed cost averaging, soft targets) is the plan's `mitigation-evaluation` step and needs its own run.

## Appendix A: synthetic run (2026-10-08, not reportable)

`TestArgminFlipRate` on `MakeVolumetricScene` with a hand-built 16-pose orbit at radius 6. Its "regret" was a clamped difference of two minima over two ray sets. It now prints with the prefix `[synthetic, not reportable]`. Original figures: 128 pairs, axis flips 41.4 %, depth flips (Δt > 0.06) 14.1 %, mean regret 1.63 %, max 8.96 %.

## 5. Mitigation: K-seed cost averaging (2026-10-14)

**Producer:** `TestJitterMitigationBunny`, run with `NOSP_JITTER_MITIGATION=1 build/tests/nosp_evaluator_tests.exe` (fixed48 135.3 s, shells8x6 143.9 s). Same poses, mesh and evaluator as §1; seeds {0, 1-8, 0xC0FFEE}.

**Method.** For held-out seed s, the averaged label is the argmin (lowest index on ties, the evaluator's rule) of the **mean cost vector over the other 9 seeds** (leave-one-out). It is scored with seed s's own costs, so it is never graded on data it was built from. The seed-0 label is scored on the same pairs (s ≠ 0). Costs are read from the per-seed cost vectors; a `ScoreFixedPlane` self-check per pose and family confirmed bit-exact equality, and the index-to-(axis, offset) mapping was asserted against `bestSplit`. **Cross-check:** the seed-0 rows below reproduce §2's numbers exactly, although they were computed by a different path.

| Set / family | label | regret mean | p95 | max | label flips vs its seed-0 fold |
|---|---|---|---|---|---|
| fixed48 / axis | seed 0 | 0.338 % | 1.097 % | 1.766 % | 62.7 % |
| | **avg (LOO, K = 9)** | **0.192 %** | **0.803 %** | **1.509 %** | 7.2 %* |
| fixed48 / depth | seed 0 | 0.249 % | 1.052 % | 2.145 % | 51.9 % |
| | **avg** | **0.120 %** | **0.648 %** | **1.260 %** | 6.5 %* |
| shells8x6 / axis | seed 0 | 0.802 % | 2.391 % | 4.329 % | 67.6 % |
| | **avg** | **0.529 %** | **1.922 %** | **2.696 %** | 20.4 %* |
| shells8x6 / depth | seed 0 | 0.484 % | 1.851 % | 3.722 % | 60.2 % |
| | **avg** | **0.329 %** | **1.633 %** | **2.877 %** | 13.7 %* |

\* **Not like-for-like:** two leave-one-out averages share 8 of their 9 seeds, so part of their agreement exists by construction. Compare the regret columns, which are fair (neither label uses seed s), not the flip columns.

**Reading (bounded to this scope).** Averaging lowers out-of-sample regret in every row: mean by 34-52 %, max by 15-41 %, and p95 below 2 % everywhere. It does not change the near-tie nature of the optimum. **Cost of adoption:** K = 9 evaluations per view, i.e. about 9× dataset generation time, and the dataset is no longer the single-grid labelling the schema assumes. Adoption (regeneration plus training impact) is a separate decision with its own playground gate (`k-seed-label-averaging-adoption`), not taken here.

> **Measurement-conditions caveat (2026-10-14):** every absolute timing measured on 2026-10-14 in this session (perf budgets, `nosp_benchmark` figures, the jitter-study runtimes, load runs) was taken **on battery power (8 % and discharging at the time it was noticed), with ~3× throttling** relative to the 2026-10-06/08 measurements. Ratios inside one run (cache hit vs miss, phase shares, seed-0 vs averaged regret) are unaffected; absolute ms / µs / views-per-second are battery-throttled figures. Re-measure on AC power before quoting absolutes. Tracked as `perf-remeasure-on-ac-power`.

## 6. Winner's curse: in-sample vs held-out gain (2026-10-18)

**Producer:** the same `TestJitterLabelStabilityBunny` run (`NOSP_JITTER_FULL=1 build/tests/nosp_evaluator_tests.exe`, 5 min 36 s, battery). Its regret and flip figures reproduce §2 exactly. Entry: oracle-integrity `winners-curse-heldout-rays`.

**Measure:** the seed-0 winner π_0 was SELECTED on the seed-0 rays. Its gain over SAH is pooled over all 432 (pose, seed) pairs of a set:
- **in-sample:** 1 − Σ C_0(π_0) / Σ SAH_0, on the selection rays;
- **held-out:** 1 − Σ C_s(π_0) / Σ SAH_s, on fresh seed-s rays.

Pooling keeps near-zero per-view headroom from dominating (the ρ failure mode of §4).

| Set / family | gain in-sample | gain held-out | optimism | share of the in-sample gain that is optimism |
|---|---:|---:|---:|---:|
| fixed48 / axis | 0.6669 % | 0.3170 % | 0.3499 pp | **52 %** |
| shells8x6 / axis | 1.5395 % | 1.3507 % | 0.1888 pp | 12 % |
| fixed48 / depth | −4.6363 % | −4.8631 % | 0.2268 pp | (the winner loses to SAH) |
| shells8x6 / depth | −3.9745 % | −4.1211 % | 0.1466 pp | (the winner loses to SAH) |

**Reading (bounded to this scope):**
- At the auto-fit radius (fixed48), about **half of the measured per-view axis-split gain over SAH on the bunny is selection optimism**: the winner keeps only 0.32 % on fresh rays.
- Across distance shells, 88 % of the gain survives.
- A headroom number quoted from the selection rays alone overstates what a deployed label would deliver by these amounts.
