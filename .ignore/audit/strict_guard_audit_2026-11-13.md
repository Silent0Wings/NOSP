# Strict-guard audit (2026-11-13)

Read-only, 14 fable auditors over ideas 01-98 (owner's request: which ideas failed or blocked on a guard or threshold that a realistic, tuned value would change). Any change needs a fresh run with a newly declared gate; moving a threshold after seeing results is not allowed.

---

**01 — axis-split Model 1.** FAIL, 0/6; etaPooled −0.49 (interleaved) / −1.07 (cap_holdout), costRatio 1.007 / 1.014 (`playground/_output/01_axis_split_model1/full/verdict.json`, `07_summary/m2_gate_summary.md`). Gate itself: `REQUIRED_ETA = 0.85` plus costRatio < 1 (`playground/01_axis_split_model1/scripts/run_flow.py:17`; nosp_eval exit rule). Inherited safety: `--min-headroom-pct 1.000` audit (passed, 1.23 %). Closeness: model is costlier than SAH on all 6 units and costlier than the best constant cell (1.0003 / 0.9942); kNN with zero weights hits the same ~0.74 axis-accuracy ceiling (`08_knn_baseline/knn_baseline.md`); 96.6 % near-tie views. Verdict: NOT. Lowering 0.85 changes nothing while costRatio > 1. Untuned hyperparameters exist (`configs/model1_generalizer.yaml`: tau 0.5, lambda_offset 1.0, L 6, lr 1e-3) but the audit and kNN evidence point at the labels, not the gate.

**02 — view-depth shift.** FAIL, stopped at G1: mean wide-band headroom −2.244 % (pooled −2.595 %) vs `G1_MIN_HEADROOM_PCT = 1.0` (`playground/_shared/family_root.py:46,320`), an inherited precheck ("nothing to learn"). SAH-inclusive reaudit only 0.172 % (`04_reaudit/reaudit_report.md`). Verdict: NOT — the oracle itself loses to SAH; no threshold rescues it.

**03 — camera-frame family.** FAIL at the same G1: −0.812 % mean, −1.385 % pooled (`02_audit/camera_frame_audit.md`). Positive only on shells 4-5 (+0.33 / +0.64 %). Verdict: NOT — oracle below SAH on average.

**04 — free-oriented family.** FAIL at G1 by 0.031 points: mean +0.969 % vs 1.0 %; pooled reading +1.215 % would pass (`03_audit/free_oriented_audit.md`; owner fixed the mean reading 2026-10-15, README line 311). Inherited precheck, never tuned; G2 (0.85 eta, `family_root.py:45`) never ran. Verdict: MAYBE. Caveats against calling it a victim: the family's oracle is below the axis oracle on the same views (1.231 %), the 1 % ordering residual (225/6000 views > 5 %) may inflate the gain, and quick models all lost to the best constant. Tune: G1 threshold 0.5-1.0 % or declare the pooled reading; only informative if G2 then shows a learned gain. Needs a fresh run with the gate re-declared before training; held-out check: a second mesh or a new seed's view set.

**05 — PCA family.** FAIL at G1: −2.052 % mean, −3.061 % pooled (`02_audit/pca_audit.md`); only shell 5 positive (+0.33 %). Verdict: NOT.

**06 — multi-level mixed family.** FAIL 0/6; G1 passed (+2.19 %), G2 meanEta −1.52 / −2.97, costRatio 1.021 / 1.051, vs fixed tree 0.998 / 1.009 and label root alone 0.993 / 0.989 (`10_summary/gate_summary.md`). Gate: `REQUIRED_ETA = 0.85` (`playground/06_.../scripts/run_flow.py:39`), 200 epochs fixed (line 379), no tuning. Owner closed "hparam-tuning" for 06 (`.ignore/owner_decisions.md:223`). Verdict: NOT on the gate — the model is costlier than SAH on every unit, so any eta threshold ≥ 0 fails. The eta statistic is ill-conditioned (plan_fake_data_idea_06.md:59) but pooled eta is also negative. A MAYBE only for model hyperparameters (one-shot MLP vs idea 09's recursive predictor), not for the guard.

**07 — asymmetric split depth.** FAIL 0/3; best gains 0.685 % (bunny), 0.892 % (elongated), 0.146 % vs `GATE_GAIN_PCT = 1.0` on ≥ 2/6 shells (`playground/07_.../scripts/run_flow.py:51`; plan §5). No model. Passing shells 0/6 on every mesh, so even at 0.5 % the "≥ 2 shells" clause fails on bunny (only shell 0 reaches 0.69 %). Far-share pre-gate (median f ≤ 0.2) also failed. Verdict: NOT.

STRICT-GUARD VICTIMs: none; MAYBE: idea 04 (G1 1 % mean reading, missed by 0.031 points, pooled would pass).

---

**08_depth_and_plane_predictor** — FAIL (NOTHING TO LEARN), per-view depth oracle gains 0.318 % pooled over best fixed depth.
- Guard: G1 precheck `GATE_GAIN_PCT = 1.0`, `GATE_PASSING_SHELLS = 2` (`playground/08_depth_and_plane_predictor/scripts/run_flow.py:38-39`; plan `plan_depth_and_plane_predictor.md:70`). This is the declared gate itself, a pre-training stop.
- Closeness: best shell 0.434 % (lambda 0.005), 0 of 6 shells reach 1 %; all five lambdas, all shells under 0.44 % (`_output/.../full/02_audit/depthplane_audit.json`).
- Verdict: NOT. Even an oracle gets under half the threshold; a trained head cannot exceed its oracle. Model 3 was never trained (owner round, `owner_decisions.md:61`).

**09_recursive_node_wise_predictor** — PASS 3/3, model/heuristic 0.932-0.937.
- Gate: every seed ratio < 1.0 (`configs/flow.yaml` gate block; `GateSpec every seed`). Sub-task latency budget `p99_us_max: 200` (`flow.yaml` latency_budget) missed at 304 us, reported only.
- Verdict: NOT (passed; confirmed by idea 59).

**10_partitioner_gradient_whole_view** — FAIL 0/2, pooled net oracle gain W_cull 0.836 %, W_ray 0.0 %.
- Guard: `NET_GAIN_MIN = 0.01` pooled per workload (`10_.../scripts/run_flow.py:73`; `gate1_rules.json thresholds.netGainMin`), parent plan rule 1 (`plan_partitioner_gradient.md:297`). Owner fixed the pooled reading (`owner_decisions.md:604`).
- Closeness: W_cull pooled 0.84 % vs 1 %; level 0 alone 5.02 %, levels 1-5 exactly 0 (`gate1_summary.md`).
- Verdict: MAYBE. Gap is 0.16 points, but all gain sits in one near shell; a threshold of 0.5-0.75 % would pass it while the learned part (Model 4) was never trained, so no learned gain exists yet. Any retune needs a fresh declared gate and a held-out check on a second mesh (dragons, idea 14 notes) or a near-shell-only workload declared up front.

**11_partitioner_gradient_mesh_chunks** — FAIL 2/6, pooled W_cull k2 0.827 %, k4 0.810 %, k3 0.804 %; W_ray 0.007-0.015 %.
- Guard: `NET_GAIN_MIN = 0.01` plus the **every K x workload** quantifier (`11_.../scripts/run_flow.py:40, 217-219`). The parent plan's own tournament rule drops only NOTHING-TO-LEARN pairs and keeps the rest (`plan_partitioner_gradient.md:297-301`); the "every" wording is this idea's stricter inheritance.
- Closeness: k2/k4 W_cull clear 1 % on level 0 (4.96 %, 4.91 %) and survive; W_ray pairs are genuinely ~0.
- Verdict: MAYBE. The quantifier, not the data, decides: under the parent's any-pair rule it is a 2-pair survivor with W_cull recommended. Tune: quantifier (declare "at least one K on the recommended workload") rather than the 1 % value; fresh run required, held-out = new poses/mesh. Note still no learned model, only oracle headroom.

**12_partitioner_gradient_frustum_cells** — FAIL 0/24, best pooled net gain W_ray -14.0 %, W_cull -77.2 %; gross also negative.
- Guard: same 1 % (`gate1_summary.md`). Verdict: NOT; fails on merits.

**13_partitioner_gradient_algorithm_depth** — FAIL (Gate D precheck), W_cull 1 of 6 levels reaches 1 % (level 0: 6.35 %), pooled 1.058 %.
- Guard: `WORTH_LEARNING_PCT = 1.0`, `MIN_LEVELS = 2`, "pooled never counts" (`13_.../scripts/gate_d.py:23-24`; plan `plan_partitioner_gradient_algorithm_depth.md:174`). Thresholds were agent-proposed, never tuned (README owner note, round 25).
- Closeness: pooled clears 1 % (1.058 %) yet is excluded; upper bound shows only level 0 can ever reach 1 % on W_cull (`gate_d_summary.md`), levels 1-5 physically saturate at 0.
- Verdict: MAYBE. `MIN_LEVELS` 2 -> 1, or "pooled counts", would pass the precheck; but the audit's own bound says depth only matters at the nearest shell, so the learned Model 5 was never trained and its gain is unknown. Fresh run with re-declared Gate D; held-out = a different mesh or shell set.

**14_per_view_structure_selection** — PASS 9/11 (8 of 10 entrants Ok), view-dependence 0.3955, oracle gain 5.69 %.
- Gate: `MIN_OK_ENTRANTS = 7` coverage only (`14_.../scripts/stage_report.py:39`). Verdict: NOT (passed; coverage gate, no threshold on the finding).

STRICT-GUARD VICTIMs: none in 08-14; MAYBE: 10, 11, 13 (all stopped at oracle/precheck stage, no learned gain measured).

---

Note: the relayed request "Update cap to be 40" was already applied before this run (`C:\Users\Gica\.claude\projects\c--Users-Gica-Github-Clones-NOSP-\memory\subagent-cap-40.md`, MEMORY.md line 11), so nothing was edited; the audit below is the assigned step.

**15_model2_learned_lut** — FAIL (full, 2026-11-05); 4/5 criteria cleared, probe_passed=0.
- Gate: off-trajectory probe "efficiency <= 1.20 AND pooled eta > 0 on every in-trust-region shell" (README.md:15, verdict.json `gate`, `_output/15.../full/05_probe/probe.md:17`). Gate itself, declared after a prior verdict was voided as fake data (README:29).
- Closeness: efficiency 1.0045-1.026 on all 7 in-region shells (far under 1.20), but pooled eta drops from 0.666 (anchor) to -0.009 at radial_0.10 and -2.14 at angular_15; LUT C/SAH 1.00-1.03 vs best-const 1.003-1.009. Latency criterion keeps best of 5 runs (3/5 exceed 0.02 ms; owner round 25).
- Verdict: NOT. The LUT is worse than a constant plane once perturbed; no threshold rescues negative eta.

**16_view_conditioned_parameter_predictor** — FAIL; nosp_vs_aa 1.016 vs limit <= 1.00; nosp_vs_pca 0.9855 (passes), latency 28 us.
- Gate: pooled cost ratio <= 1.00 vs AA-SAH and PCA (README.md:48, verdict `detail`); gate itself. Owner closed "hparam-tuning" without tuning (owner_decisions.md:119-120).
- Closeness: 1.6 % over AA-SAH; oracle ceiling only 0.9886, so the whole available headroom is 1.1 % and the model sits 2.7 points above the oracle.
- Verdict: NOT. A ratio <= 1.00 is the minimal meaningful bar; learned part did not beat SAH.

**17_cross_mesh_generalization** — FAIL; mean LOMO eta -13.76, pooled -4.08, 0/5 folds.
- Gate: `required_eta: 0.20` (configs/cross_mesh.yaml:18, README:21); gate itself. Cost ratio 1.19 mean, SAH ratio 1.16.
- Verdict: NOT. Every fold negative; owner_decisions.md:62,155 confirm.

**18_axis_split_model1_hdc** — FAIL; 3/6 seed x split.
- Gate: nosp_eval etaPooled >= 0.85 and costRatio < 1.0 on every seed x split (README:15, inherited verbatim from idea 01; 07_summary/m2_gate_summary.md).
- Closeness: interleaved 0.880/0.879/0.887 all pass; cap_holdout 0.510/0.009/0.594, and model C/SAH 0.92-1.00 vs best-const 0.857 (worse than a constant on the extrapolation split).
- Verdict: NOT. The held-out-cone split fails on merit, not by a tight margin.

**19_axis_split_model1_hdc_lowfreq** — FAIL; 2/3 seeds.
- Gate: every seed: interleaved eta >= 0.85 AND cap_holdout pooled eta > 0.514 (README:42-44; 0.514 = idea 18's seed mean, declared 2026-10-17). Worst-of-seeds rule.
- Closeness: seed 1337 interleaved 0.846 vs 0.85 (0.4 points short) and cap 0.389; seeds 2024/7 pass with cap 0.785/0.637.
- Verdict: MAYBE. Cap_holdout mean 0.604 beats idea 18's 0.514; the interleaved miss is 0.004. Tunable: "every seed" -> median/mean-of-seeds with a declared CI, interleaved 0.80-0.85. Fresh run with new gate; held-out check = new seeds not in {1337,2024,7}.

**20_axis_split_model1_hdc_4bands** — FAIL; 1/3 seeds; cap eta 0.289/0.527/-0.028.
- Same gate as 19. Verdict: NOT (one seed negative, mean 0.26 below 0.514 baseline).

**21_axis_split_model1_hdc_3bands_8seeds** — FAIL; 7/8 seeds.
- Same gate (README:40), worst-of-8-seeds. Only seed 1337 fails (interleaved 0.846, cap 0.389); the 7 others have cap eta 0.637-0.848, mean of 8 = 0.655 vs 0.514 baseline; all interleaved 0.846-0.880.
- Verdict: STRICT-GUARD VICTIM. Tune: replace "every seed" with mean (or median) cap_holdout eta > 0.514 with bootstrap CI lower bound > 0.514, interleaved >= 0.85 on >= 7/8 or mean >= 0.85. Must be re-declared and re-run (p-hacking otherwise); held-out: 8 fresh seeds and a second mesh (e.g. bunny) with the same bands.

Closing: STRICT-GUARD VICTIMs: idea 21 (idea 19 MAYBE, same mechanism, 3 seeds only).

---

**Idea 22** (4 bands, 8 seeds) — FAIL 5/8. Headline: interleaved passes on all 8 seeds (eta 0.855-0.903); cap_holdout pooled eta on the 3 failing seeds is 0.289, -0.028, 0.296 vs gate > 0.514 (`scripts/run_flow.py:34`, `CAP_ETA_MIN = 0.514`, idea 18's 3-seed mean; "every seed" quantifier, `min_units=8`, line 40). Gate itself, inherited from idea 18/21. Not close: two seeds are 0.22 eta under, one is negative. Also the kNN diagnostic (`_output/.../08_knn_baseline/knn_baseline.md`) shows a constant majority axis reaches 1.0000 on the interleaved split, so the "learned" part is not demonstrated. Verdict: **NOT**.

**Idea 23** (3 bands, fresh seeds) — PASS 8/8, cap eta 0.672-0.789 vs > 0.514. Same gate as 22. README erratum: the identical run failed 7/8 on another machine (seed 303, 0.446) and confirmation idea 63 failed 6/8. Verdict: **NOT** (passed; the issue is reproducibility, not strictness).

**Idea 24** (ensembles) — PASS 4/4, cap eta 0.631-0.767. Same gate. Failed 3/4 on the other machine (E4 0.390); idea 64 failed 7/8. Verdict: **NOT**.

**Idea 25** (exact-depth frustum cells) — FAIL 0/24. Gate: at least one configuration x workload with `bestLevelNetGainPct >= 1` (idea 12's Gate 1, `verdict.json` gate_spec). Best level W_ray -7.74 %, pooled -13.63 %; W_cull -50.18 %. Every configuration negative at every level; gross gain also negative. No learned component. Verdict: **NOT**.

**Idea 26** (swap scheduler) — FAIL, stopped at Gate 1 (precheck). Rule: oracle must beat both the best single tree and the whole-path tree by >= 1 % pooled J at the headline lambda 1 (`scripts/run_flow.py:53` `HEADLINE_LAMBDA = "1"`, lines 241-250; threshold 0.01 from plan D8). At lambda 1 the oracle beats the best single tree by +10.9 % (R1) / +10.0 % (R2) but loses to the whole-path tree by -4.6 % / -5.0 % (`04_gate1_great_circle/gate1_great_circle.log`). Only lambda 0 (free swaps) passes (+1.7 % / +0.9 %, and R2 at 0.90 % misses the 1 % bar by 0.1 pp). The deciding parameter is lambda, an untuned exchange rate (plan default, never measured). Tuning lambda in [0, 0.25] might let the oracle clear the bar, but the ceiling over the whole-path tree is 1.7 % at lambda 0, below Gate 2's own 0.5 % margin after network error. Verdict: **MAYBE** (weak). A fresh run would need lambda declared from a measured load/traversal exchange rate, with Gate 1 re-declared and held-out paths (front_arc, revisit) as the check.

**Idea 27** (SVM curved split) — FAIL at G1c (early stop). Rule: every mesh must gain >= 10 pp median S_ff over the planar oracle and reach median S_ff >= 0.15 (`configs/gate.yaml` `g1c_delta_pp: 10`, `sff_floor: 0.15`, status PROPOSED, never tuned). Bunny: delta 6.93 pp, S_curve_view 0.1148; dragon_res4: 21.09 pp, 0.254 (`02_audit/g1c_summary.md`). Bunny fails both criteria; pixel caps are met. The 10 pp and 0.15 values are proposed round numbers, and the curved fit does beat the plane on both meshes (bunny 0.115 vs 0.040, a 2.9x gain). Verdict: **STRICT-GUARD VICTIM**. Tune `g1c_delta_pp` (5-8 pp) and `sff_floor` (0.10-0.12), or gate on the relative gain; requires a fresh run with a newly declared gate; held-out check = a third mesh not used to pick the values (owner round at `owner_decisions.md:159-161` currently closes this idea).

**Idea 28** (kNN warm start) — FAIL 0/6. Four thresholds (`configs/gate.yaml`, PROPOSED): evaluated <= 15 % (got 23-25 %), non-flat pass >= 95 % (90.8 % interleaved, 85.2 % cap), beats global-top-m >= 10 pp (8.21 interleaved, -2.82 cap), speed-up >= 4x (3.45/3.06). W freeze failed to reach 95 % on the training fold (`freeze_w.json` `reached_target: false`), so W=10 was forced. The 3 "seeds" give identical rows (datasets share poses), so 6 units are 2. Interleaved misses all four by small margins; cap loses to the baseline outright. Verdict: **MAYBE**. Tune `freeze_target`/`pass_nonflat_frac` (0.90), `beats_global_pp` (5-8), `speedup_p50` (3x), `mean_evaluated_frac` (0.25); fresh run with declared gate; held-out check = the cap split, which currently fails on its merits.

STRICT-GUARD VICTIMs: idea 27.

---

**29_knn_confidence_gate** — FAIL 0/6 (full 2026-11-05). Gate: `configs/gate.yaml:15-17` (precision_nonflat ≥0.97, coverage ≥0.35, gain ≥10 pp), the gate itself. Hidden hyperparameters: `retention: 0.97` (label definition) and `precision_target: 0.97` with a Clopper-Pearson 95 % lower bound (`gate.yaml:36,39`, README "Calibration"). Calibration was *infeasible* for every arm, every k (3/5/8), every unit: no grid point reaches CP-lower ≥0.97, so coverage = 0 everywhere (`07_gate/reports/knn_confidence_summary.md`). Base pass rate on the non-flat calib fold is 37 % (122/330 in `03_signals/seed1337_interleaved/signals_calib_k5.csv`). Verdict: **NOT** — no learned gain exists to release; the signals cannot isolate a 97 %-pure subset. Idea 32's curve shows the same signals infeasible even at target 0.90.

**30_knn_active_labelling** — FAIL 0/5. Gate `configs/gate.yaml:10-16` (≥4 of 5 units, gap_to_full ≤2 pp, lead_over_fib ≥5 pp), gate itself. Observed: gap 9.7–15.1 pp, lead −3.9 to −7.2 pp (`09_gate/active_labelling_summary.md`): knn-outcome is *below* the fibonacci-uniform baseline in every unit. **NOT**.

**31_knn_cross_mesh_transfer** — FAIL 0/5. Gate `configs/gate.yaml:20-22` (eta_pooled ≥0.20, cost_ratio ≤1.05 per held-out mesh; thresholds copied from idea 17, note at line 3). Observed eta_pooled −0.7 to −160.8, cost ratio 1.04–3.71, regressions 75–95 % of views (`06_gate/knn_lomo_summary.md:54-58`). Few-shot 8/16 also negative. **NOT**.

**32_onion_knn_prototype_solver** — FAIL 0/6. Gate `configs/gate.yaml:17-21`. Lossless invariant passed (reduction ratio ~0.55), but hit_rate_nonflat = 0 (calibration infeasible at every curve target 0.90–0.99, `06_gate/reports/knn_prototype_summary.md:66-78`) and path skip gain −80 pp vs radius map. **NOT** — fails on merits; same root cause as 29.

**33_gaussian_splat_view_culling** — FAIL 0/2 (G1 headroom PASS: 28–39 % reducible). Gate `configs/gate.json:4-9`. pred_scalar: views ≥40 dB 0.9862 vs 0.99 (5 of 363 views short), min PSNR 37.7 ≥35 ok, mean eta 0.52 vs 0.70, key reduction 0.172 ≥0.15 ok, "fewer keys than b1_teleport" no (27.9M vs 23.7M) — but b1_teleport only keeps 51 % of views ≥40 dB (`reports/summary.md:15-31`), so that baseline does not meet the quality bar it is compared against. **MAYBE**. Tunables: `g2_min_view_fraction` 0.98–0.99, `g2_min_mean_eta` 0.50–0.60, redefine the teleport comparison as quality-matched. Three criteria must move, so this is p-hacking unless re-declared and re-run on a new held-out scene/view set (different seed split, fresh ONNX export). Learned gain is real (17 % key cut at 98.6 % views ≥40 dB).

**34_directional_scene_buckets** — FAIL at Gate 0 "NOTHING TO LEARN". `scripts/run_flow.py:50` `GATE0_MIN_IMPROVEMENT = 0.05`, precheck not the gate. E1 (oracle/teacher) improved pooled ray cost by 1.05 % (per scene −3.5 % to +2.9 %); the final gate (`run_flow.py:51`) also requires 5 %, and a model cannot beat its teacher. **NOT** — headroom is absent, not hidden by the guard. Integrity note flags E0 nested in the model's choices.

**35_kmeans_bucket_gate** — INCOMPLETE (exit 3), not run: depends on idea 34's ONNX (`verdict.json` detail; owner_decisions.md:242). **NOT** (blocked by 34's merits, not a threshold).

STRICT-GUARD VICTIMs: none; one MAYBE (33).

---

**Idea 36** — FAIL 0/6; headline: knn_proto hit rate 0.000 on every unit, path skip gain -80.3 pp.
Guards: `precision_nonflat >= 0.97`, `hit_rate_nonflat >= 0.35`, `path_skip_gain_pp >= 10` (`configs/gate.yaml:16-18`, mirrored in `scripts/run_flow.py` GATE_SPEC). The gate itself, plus the calibration hit rule that must find a feasible threshold at 0.97 precision; it found none for any K (summary table "feasible: no, calib hit rate 0.0000").
Closeness: nearest_proto precision 0.14-0.37 vs 0.97; no K gets near.
Verdict: NOT. No tunable precision in a realistic range (0.9-0.97) reaches 0.19-0.37.

**Idea 37** — FAIL 0/6; E1 vs E0 pooled -2.60 % (needs +5 %), E1 vs C1 +1.95 % (passes 1 %).
Guards: `pooled_ray_reduction >= 0.05`, per-scene `ray_worse_frac <= 0.01`, `cull_worse_frac <= 0.01` (verdict.json gate_spec; README line 15). Gate itself.
Closeness: H03/H04 ray -1.6 % but cull +3.8 %; H01/H02 ray +6.1 %. Ceiling table: bunny -9 %, curved_torus +0.7 % view dependence.
Verdict: NOT. E1 loses to the static tree on 4 of 6 scenes; the 1 % cull limit is tight but ray cost fails on merits.

**Idea 38** — FAIL, stopped at pre-check "nothing to learn"; oracle per-view family gain 0.011 %.
Guard: `precheck_min_gain_pct: 2.0` (`configs/families.json:12`); gate `gate_max_ratio: 0.98` never measured. Safety rule.
Closeness: 0.011 % vs 2 %; axis best on 177/180 training views.
Verdict: NOT.

**Idea 39** — FAIL, stopped at pre-check; oracle stop-policy gain 0.566 % at cap 15 (0.382 % at cap 7).
Guard: `precheck_min_gain_pct: 2.0` (`configs/budgets.json:8`); gate `gate_max_ratio: 0.98` (line 7). README line 36: SAH completion caps the oracle at 1.94 %, so the pre-check could not pass as built.
Closeness: 0.57 % vs 2 %; the gate asks 2 % from a learner whose oracle has 0.57 %.
Verdict: NOT. The thresholds are mis-sized to the ceiling, but no learned gain above ~0.5 % is possible.

**Idea 40** — FAIL 0/6; policy/global-best 1.000 (interleaved), 1.164 (cap_holdout).
Guards: gate `gate_max_ratio_vs_global_best: 0.985`, `gate_max_ratio_vs_selector: 1.0` (`configs/fallback.json:16-17`); inherited calibration `calibration_fit: precision 0.97, confidence 0.95, retention 0.97` (line 15, idea 29's fit_gate.py defaults). The inherited fit made the selector tier infeasible on 5/6 units and kNN on 6/6, so the policy always fell to the default entrant (gate_summary.md lines 13, 32-49).
Closeness: selector-only/global-best 0.944 on all three interleaved seeds (would pass 0.985); 1.000-1.007 on cap_holdout (would not). cap_holdout's 1.164 is a default-entrant mismatch (uniform-grid picked on training, tinybvh best held-out).
Verdict: MAYBE. Tune `calibration_fit.precision` 0.85-0.93 and `retention` 0.90-0.95 so the selector tier fires; interleaved would plausibly pass, cap_holdout would still fail on merits. Needs a fresh run with a newly declared gate; hold-out check: fit on calibration views, confirm on idea 17's four other meshes (currently reported only).

**Idea 41** — FAIL, stopped at pre-check; M3/M0 upper bound 0.9958, 0.9996, 0.9951.
Guard: `precheck_max_ratio: 0.99` = `gate_max_ratio: 0.99` (`configs/arms.json:12-13`). Safety rule tied to the gate.
Closeness: best seed 0.4 % gain vs 1 % needed; seed 7 0.04 %.
Verdict: NOT. A 0.995 bar passes 2/3 seeds on a non-deployable upper bound only.

**Idea 42** — FAIL 0/3; B1(k=3)/greedy 0.9848, 0.9905, 0.9880 vs 0.98.
Guard: `gate_max_ratio: 0.98` (`configs/beam.json:7`); gate itself, set as a deliberate margin because B1 nests the greedy tree and cannot lose (gate_summary.md line 17).
Closeness: 0.5-1.0 % short; 0.99 would pass 2/3 seeds.
Verdict: NOT. B1 is offline (27 traced trees per view); the deployable model-chosen arm B2 is 1.0004-1.0015, so the learned part shows no gain.

STRICT-GUARD VICTIMs: none (idea 40 is a MAYBE via the inherited calibration precision 0.97).

---

The cap memory was already at 40 (`C:\Users\Gica\.claude\projects\c--Users-Gica-Github-Clones-NOSP-\memory\subagent-cap-40.md`, MEMORY.md line 11); nothing to change. Audit of ideas 43-49 follows.

**43 recursive_node_wise_rollback — PASS (full, 2026-11-07).** Headline: learned rollback / no-rollback 0.9756-0.9791 on all 3 seeds. Gate `gate_max_ratio: 0.99` (`playground/43_recursive_node_wise_rollback/configs/rollback.json:11`), per-seed worst-of-seeds; safety precheck `min_firing_rate 0.05, min_oracle_gain 0.01` (same file:10) passed (firing 0.60-0.63, oracle gain 0.025-0.027). Quick run FAILed 0/2 under the same 0.99 but the full run cleared it. Verdict: NOT (passed).

**44 per_view_selection_top_k_rerank — FAIL (precheck stop, exit 4).** Stopped at `06_precheck` (`scripts/run_flow.py:299-337`) because on split `cap_holdout` the charged *oracle* best arm is 1.0009-1.0067 of the global best vs the 0.985 limit reused from the gate (`configs/rerank.json:19`); interleaved split oracle is 0.944. The precheck is a safety rule that borrows the gate value. How close: even a perfect choice loses 0.1-0.7 % on cap_holdout, so neither 0.985 nor 1.0 would pass that split. Verdict: NOT for the threshold; MAYBE only on the split design (the "every seed x split" rule with a cap_holdout split where the oracle itself cannot win). Tunable: drop/redefine the cap_holdout split or make it reported-not-gated; needs a fresh run with a newly declared gate, held-out check = a third split never used for calibration. No learned gain was measured, so no evidence of gain exists.

**45 per_view_selection_temporal_coherence — FAIL (precheck "nothing to learn", exit 4).** `precheck_min_switch_rate: 0.05` (`configs/paths.json:14`, `scripts/run_flow.py:314`); measured raw switch rate 0.00245 (per-path 0.0016-0.0049), 20x below. Gate itself (`gate_max_switch_ratio 0.5`, `gate_max_cost_ratio 1.005`, paths.json:15-16) was never reached. Verdict: NOT; the selector barely switches, so hysteresis has nothing to fix at any plausible threshold (1-5 %).

**46 per_view_selection_regret_loss — FAIL 0/6.** Gate `gate_max_ratio_vs_global_best 0.985` and `gate_max_ratio_vs_ce 1.0` (`configs/selector.json:10-11`), every seed x split. Interleaved: vs global best 0.945 (passes), vs CE 1.0015-1.0024 (fails by 0.15-0.24 %). cap_holdout: both ratios exactly 1.0 (no gain). Owner closed it: `.ignore/owner_decisions.md:222` "FAIL confirmed with thresholds as written". Verdict: MAYBE. The regret loss never beats CE on any split, so loosening vs-CE to e.g. 1.0025 would admit a null result, not a gain; the only defensible tuning is the training hyperparameters (regret temperature/margin), with a fresh declared gate and the cap_holdout split as the held-out check.

**47 hybrid_global_local_split — PASS 3/3** (`configs/hybrid.json:9`: vs node-wise <= 1.0, vs heuristic < 1.0); ratios 0.989-0.992 and 0.982-0.984. Verdict: NOT (passed; GRADUATED.md present).

**48 failure_mining_curriculum — FAIL 0/3.** Gate `max_ratio_vs_control 0.99, max_worst_decile_ratio 0.97` (`configs/curriculum.json:12`). Measured vs control 0.99999-1.0032, worst decile 1.0018-1.0054. Verdict: NOT; curriculum equals the control, no gain to unlock.

**49 mesh_embedding_conditioning — FAIL 0/5.** Gate `max_ratio_vs_heuristic 1.0, max_ratio_vs_no_descriptor 0.99` (`configs/descriptors.json:9`). All-folds conditioned / no-descriptor 1.236 (23.6 % worse); 2 of 5 meshes improve (elongated_diagonal 0.44, high_depth_complexity 0.83) but 3 worsen (bunny 1.32, curved_torus 1.52). Verdict: NOT on its merits.

STRICT-GUARD VICTIMs: none among 43-49 (46 and 44 are MAYBE on design, not on a threshold value).

---

**50_leave_one_mesh_out_protocol** — FAIL, 3/15 held-out mesh x seed units; model/heuristic 0.895-5.65.
- Gate itself: `configs/meshes.json:14` `max_ratio_vs_heuristic: 1.0`, applied worst-of (every mesh x seed). No inherited rule.
- Closeness: 2 units at 1.008/1.00 (bunny s42, never-seen-direction column 0.99984), but elongated_diagonal 5.3-5.7x, curved_torus 1.41-1.59x, ellipsoid 1.13-1.22x; model/SAH > 1 on all 15 (`full/07_summary/gate_summary.md`).
- NOT. Cross-mesh transfer fails on its merits; no threshold in a realistic range rescues 12/15.

**51_cost_model_distillation** — FAIL, 2/6 seed x split; speed criterion passes everywhere (5300-6250x vs 100x).
- Gate itself: `configs/surrogate.json:7-8` `gate_min_eta_pooled: 0.5`, `gate_min_speedup: 100`, worst-of seeds x splits.
- Closeness: interleaved eta 0.560 / 0.524 / 0.498 (seed 42 misses by 0.002); cap_holdout eta 0.091 / -0.242 / 0.099. Surrogate/SAH 0.992-1.003; its own control (the classifier, eta 0.72-0.76, 0.989 x SAH) beats it on every cell.
- NOT (interleaved alone would be MAYBE at eta >= 0.45, but the cap_holdout collapse and the control winning are on the merits). Tuning eta is p-hacking here; the honest follow-up was idea 56, which was run.

**52_frustum_cell_node_wise** — FAIL (precheck "nothing to learn"), 0/48 rows.
- Stop rule: `configs/cell_depth.json:11` `precheck_min_net_gain_pct: 1.0` (gate `:10` same value).
- Closeness: best oracle net gain -11.3 % (gross -5.1 %, shell -4.9 %); oracle per-cell vs SAH -7.5 %. Even the oracle loses before any model.
- NOT. The 1 % threshold is not what stopped it; the sign is.

**53_path_segment_swap_with_selector** — FAIL (precheck stop on idea 26 Gate 1), no selector trained.
- Stop rule: idea 26's recorded Gate 1 at the fixed headline lambda = 1.0, threshold 1 % over both baselines (verdict `idea26_gate1_threshold 0.01`, `idea26_gate1_headline_lambda 1.0`; read from `_output/26_.../04_gate1_great_circle/great_circle/gate1.json`). Inherited rule, not idea 53's own gate.
- Closeness: lambda 1: oracle vs whole-path -4.6 % / -5.0 %. Lambda 0: +1.72 % (r1), +0.90 % (r2, misses 1 % by 0.1 %); lambda 0.25: -0.5 % / -1.5 %.
- MAYBE. Lambda (swap-cost weight) is an untuned hyperparameter; but only lambda = 0 (swaps free) passes, which is unrealistic. If reopened: declare lambda in {0.1, 0.25} and the 1 % margin before a fresh idea-26 run; held-out check = a different path family than great_circle. Owner already closed it (`owner_decisions.md:607`).

**54_uncertainty_ensemble_vote** — FAIL, 0/3 ensembles.
- Gate itself: `configs/ensembles.json:15` `max_ratio_vs_members: 0.99` (criteria `below_ratio_vs_heuristic 1.0`, `max_sweep_rate 0.2` both pass).
- Closeness: vote+sweep / mean member 0.9908 (E2), 0.9929 (E1), 0.9969 (E3); misses by 0.0008-0.007. But the gain (0.3-0.9 %) equals member spread (0.0023-0.0071) and vote+sweep / SAH is 1.014-1.020.
- NOT. Relaxing to 0.995 passes E1/E2 but the gain is inside training noise and loses to SAH.

**55_speed_quality_pareto_policy** — FAIL, 0/3 budgets.
- Gate itself: `configs/budgets.json:14` `gate_max_ratio_vs_best_single: 0.985`, worst scored cell per budget (implementer's reading).
- Closeness: worst cell 1.00045 (3600-frame residency), 1.0000 at residency 1 (one structure fits, policy picks it); best residency (200 frames) 0.99616 still fails; individual cells 0.94.
- NOT. Worst-cell reading is strict, but even the mean-friendly 200-frame row misses 0.985; policy ≈ best single structure.

**56_classifier_vs_sah** — PASS 3/3 (owner-confirmed gate, `classifier.json:7-9`, CI upper 0.9954-0.9989 vs 1.0). NOT.

STRICT-GUARD VICTIMs: none in 50-56 (53 is the only MAYBE).

---

**57_bucket_table_vs_sah** — FAIL 2/3; bucket/SAH 0.983-0.991 on all three gated meshes.
- Decider: `ratio_vs_single_ci_upper < 1` (`configs/bucket_table.json:26`, owner-declared gate, not inherited).
- Suzanne: bucket/single 1.00164, CI [0.99999, 1.00323] (`full/06_summary/gate_summary.md:14`). Point estimate is already above 1, so no CI width or threshold near 1 rescues it.
- NOT. Switching gave nothing over one good plane on that mesh; no learned part.

**58_classifier_wall_clock** — FAIL 0/3; wall clock classifier/SAH 0.9993, 0.9943, 1.0046.
- Deciders: `gate_max_ci_upper` and `gate_max_vs_constant_ci_upper` = 1.0 (`configs/wall_clock.json:9-11`), owner-declared.
- CI uppers 1.008/1.006/1.011; half-widths ~0.9 % against a 0.2-0.5 % effect; seed 42 point estimate >1 and classifier/constant 1.004-1.008 on two seeds.
- NOT. Underpowered timing (50 passes, plan line 90 forbids adding repeats), but no realistic threshold passes a point estimate above 1. A follow-up would need more passes/views declared up front, not a looser gate.

**59_recursive_node_wise_confirm** — PASS 3/3, 0.932-0.939 vs heuristic. NOT. (Reported latency P99 382 us vs `flow.yaml:42` budget 200 us is not gated.)

**60_rollback_vs_sah** — FAIL 0/3; learned/SAH 1.0000, 0.99969, 0.99986.
- Decider: `gate_max_ratio: 0.99` (`configs/rollback.json:11`), inherited from idea 43; `head_threshold 0.5` (`rollback.json:7`) never tuned.
- Learned/no-rollback equals SAH/no-rollback to 3 decimals; even the offline oracle beats SAH by only 0.1 % (`gate_summary.md:13-15`). Baseline is reachable by the arm (owner note, `owner_decisions.md:413`), so relaxing to ≤1.0 would pass trivially.
- NOT. The head learned "collapse to SAH"; no gain to protect.

**61_hybrid_root_confirm** — PASS 3/3 (H1/H0 0.990-0.992). NOT. Note H1/SAH 1.010-1.011, reported only.

**62_classifier_rejittered_rays** — PASS 3/3, CI uppers 0.9955-0.9989. NOT.

**63_hdc_3bands_fresh_seeds** — FAIL 6/8.
- Deciders: `REQUIRED_ETA = 0.85` (`scripts/run_flow.py:43`, nosp_eval's M2 gate inherited from idea 18) and `CAP_ETA_MIN = 0.514` (`run_flow.py:48`), quantifier "every seed" over 8 seeds (`owner_decisions.md:416`).
- Seed 1303: interleaved eta 0.8364 vs 0.85, its cap eta 0.5553 would pass. Seed 1606: cap eta −0.3652, a diverged seed no threshold fixes. Six seeds 0.545-0.776 vs 0.514. But 0.514 is idea 18's *mean* over seeds (0.6454/0.4404/0.4565, `run_flow.py:48`): idea 18 itself fails this per-seed gate 2/3, and the mean of 63's eight cap etas is 0.5137, just under 0.514.
- MAYBE. Tunable parts: quantifier (median or 7-of-8 instead of every) and REQUIRED_ETA (0.80-0.85), not the 0.514 line. Would need a fresh run with the new gate declared first and fresh seeds (e.g. 2101-2108); held-out check: the owner's other-machine run of the same seeds. The marginal pooled mean makes a real gain over idea 18 doubtful either way.

**Closing:** STRICT-GUARD VICTIMs among 57-63: none. 63 is MAYBE; 57, 58, 60 fail on their merits; 59, 61, 62 passed.

Note on the relayed user request ("Update cap to be 40"): already applied in `C:\Users\Gica\.claude\projects\c--Users-Gica-Github-Clones-NOSP-\memory\MEMORY.md` line 11 and `C:\Users\Gica\.claude\projects\c--Users-Gica-Github-Clones-NOSP-\memory\subagent-cap-40.md`; no edit was needed.

---

**64_hdc_ensemble_fresh_seeds** — FAIL 7/8; cap pooled eta 0.40-0.80 per ensemble.
- Gate: `cap_holdout_eta_pooled > 0.514` and interleaved eta >= 0.85, every ensemble (owner_decisions.md "Round 7 confirmation-idea gates" item 6; 0.514 is idea 18's single-seed baseline inherited via ideas 21/23/24). Gate itself, "every unit" quantifier.
- Closeness: E7 cap eta 0.3959, dragged by one member (seed 2026: -0.0929; `full/10_member_comparison/member_comparison.md:18`). Other 7 ensembles 0.56-0.80; 30/32 single members > 0.514.
- Verdict: MAYBE. The "every ensemble" quantifier turns one diverged member into a FAIL; the effect itself is real (median cap eta ~0.66). Tunable: quantifier (e.g. >= 7 of 8, or median ensemble) or a diverged-member drop rule declared beforehand. Needs a fresh run with fresh seeds; held-out check: the owner's other-machine run. Note the README also says ensembles score below their members' mean, so ensembling itself adds nothing.

**65_structure_bucket_table** — FAIL 2/6; table/best-single 0.948, 0.859 (bunny), 0.971, 0.997, 0.996, 0.995 (dragons).
- Gate: `gate_max_ratio: 0.97` (`configs/table.json:27`, owner round 10 item 1, "at least 3 % better"). Gate itself. No learned part.
- Closeness: dragon_res4 interleaved 0.9713 (CI high 0.978) misses by 0.13 %; the other three dragon units are 0.5 % gains at best, and the oracle ceiling there is 0.990-0.997, so no threshold short of ~0.999 passes them.
- Verdict: NOT (bunny-only effect; dragons have no headroom per `oracle_vs_best_single_*`).

**66_classifier_bucket_table** — FAIL 2/3; worst-seed table/SAH bunny 0.99894, dragon_res4 0.97217, dragon_res3 0.98995.
- Gate: `gate_max_ratio: 1.0`, `gate_max_ci_upper: 1.0`, worst of 3 seeds, cap split (`configs/table_classifier.json:28-29`). Gate itself; the worst-of-seeds and CI-upper rules were "conservative side" choices by the main session (round 11 item 7).
- Closeness: bunny CI upper 1.000072 vs < 1; point estimate and all 3 seeds < 1 (0.9957-0.9989).
- Verdict: STRICT-GUARD VICTIM. Tune: the CI-upper criterion (drop it or use 90 %), or pooled-over-seeds instead of worst seed. Evidence: 9/9 seed-split cells beat SAH; the classifier alone is 0.9977 there. Caveat: the bunny gain is 0.1-0.5 %, so "victim" of a strict rule, not a large win. Fresh run required with the new gate declared; held-out check: idea 62's 4 rejittered ray grids.

**67_model_tree_bucket_table** — FAIL 1/3; merged/SAH bunny 1.01287, dragon_res4 0.99007, dragon_res3 0.99876.
- Gate: `ratio_vs_sah < 1.0` and `ci_upper < 1.0` (`scripts/run_flow.py:82`). Gate itself.
- Closeness: dragon_res3 CI upper 1.00057; bunny 1.3 % worse than SAH on every seed.
- Verdict: NOT. The bunny fails on point estimate, by 1.3 %; relaxing the CI only rescues dragon_res3 (2/3).

**68_model_tree_onion_cache** — FAIL 0/3; merged/SAH 1.0200, 1.0007, 1.0069.
- Gate: `gate_max_ratio: 1.0` on point and CI upper (`configs/onion_tree.json:26`, `run_flow.py:78-79`).
- Closeness: dragon_res4 point 1.00069; the model-only arm is itself 1.0005-1.020, so the cache cannot pass.
- Verdict: NOT (fails on merits; idea 09's trees lose to SAH).

**69_classifier_onion_cache** — PASS 3/3; 0.99773, 0.97320, 0.98930.
- Gate as 66 (`configs/classifier_onion.json:22-23`). Passed; note `d_max` fit (`d_max_upper_limit: 1.0`) gave 0-14 % hits, merged/classifier = 1.000.
- Verdict: NOT (passed; the d_max calibration is the untuned parameter but it did not block).

**70_onion_kmeans_fallback** — FAIL 2/3; worst-seed combo/SAH bunny 1.00054, 0.97382, 0.98753.
- Gate: `gate_max_ratio: 0.99`, worst of 3 k-means seeds (`configs/combo.json:23`, owner round 11 item 5). Gate itself; fixed hyperparameters `k_clusters: 64`, `neighbours: 5`, `agreement_grid`, `calibration_fraction: 0.15` never tuned.
- Closeness: bunny seeds 0.9979, 1.0005, 0.9983; needs <= 0.99, so 1 % away on every seed; dragon_res3 0.9875 passes by 0.25 %.
- Verdict: MAYBE. A `< 1` gate would still fail bunny seed 2; a 2-of-3-seeds or pooled-seed rule would pass at < 1 but not at 0.99. Tunable: k_clusters (32-128), hit rule grid; evidence is weak (k-means alone worse than onion alone). Fresh run, new gate; held-out check: a fourth mesh or new directions.

STRICT-GUARD VICTIMs: 66. MAYBE: 64, 70.

---

**71_structure_kmeans_swap** — FAIL 1/3 (full, 2026-11-08). Worst-seed k-means / best single on cap_holdout: bunny 0.886, dragon_res4 1.033, dragon_res3 1.000.
- Gate: `configs/swap.json` `gate_bound: 1.0`, worst-of-3-seeds, ratio and CI upper < 1 per mesh (plan_merge_ideas_66_70.md, round 12). This is the gate itself.
- Closeness: dragon_res4 is 3.3 % worse, dragon_res3 exactly 1.000; the bunny "pass" is against uniform-grid and k-means / default SAH there is 1.004-1.020 (README line 80). Per-view ceiling on the dragons is 0.999-1.000 (README line 69).
- NOT. No learned gain over the default SAH on any mesh; no threshold rescues it.

**72_baseline_panel** — PASS 9/9. Measurement gate only (`min_meshes: 8`, errors 0.001 / 0.01 / 1e-6). NOT (passed; no performance claim).

**73_direction_distance_table** — FAIL 8/9. Cost / SAH 0.919-0.996 on eight meshes; curved_torus 1.0045, CI upper 1.0078.
- Gate: "every mesh" rule, `ratio_vs_sah < 1`, `ci_upper < 1`, `panel_beaten_fraction > 0.5` (plan_enhance_top_ideas.md section 2; `configs/table.json` `min_meshes` via bar_core). Gate itself; owner round 16 item 2 re-affirmed "one narrowly failing mesh still fails".
- Closeness: curved_torus oracle is only 0.9959, so even a perfect pick gains 0.4 %; the table reaches 0.9786 on the interleaved split (gate_summary.md line 34).
- MAYBE. The "every mesh" count, not a numeric threshold, decides it. Tunable parameter: `min_meshes`/share (e.g. 8 of 9 pass, or exclude meshes whose cap oracle > 0.995 by a rule declared beforehand). Evidence: plan line 19 predicted this exact failure before the run. Requires a fresh run with the new gate declared; held-out check: idea 78's wider mesh set.

**74_averaged_soft_classifier** — FAIL 8/9. Worst-seed 0.9105-0.9951 on eight; curved_torus 1.0037, CI upper 1.0072.
- Same gate as 73. Also fixed hyperparameters: `taus [0.003, 0.01, 0.03]`, `hidden 40`, `steps 8000`, `weight_decay 1e-4` (`configs/classifier.json`); tau on curved_torus always hit the grid edge 0.003 (verdict key_metrics), so the grid was not wide enough.
- Closeness: 0.37 % over on one mesh whose oracle is 0.9959; `hard_ce` arm on seed 7 is 1.0014 with CI lower 0.9988.
- MAYBE. Tune the tau grid downward (0.0003-0.003) and the mesh-share rule; fresh run with declared gate, held out on idea 78's meshes. Learned gain elsewhere is real (0.91 on high_depth_complexity vs oracle 0.85).

**75_root_split_bvh_index** — PASS 9/9, 0.845-0.985. NOT.

**76_fair_knn_lookup** — FAIL 8/9. 0.918-0.995 on eight; curved_torus 1.0020, CI upper 1.0052, CI lower 0.9990.
- Same gate as 73. Grid `k/beta/lam` fixed in `configs/knn.json`; curved_torus picked the grid edge k=1, beta=0.5 (gate_summary line 109).
- Closeness: 0.2 % over, the narrowest of the three; 0.9741 on interleaved.
- MAYBE, borderline VICTIM. Same tuning as 73/74 plus a wider k/beta grid; same fresh-run and held-out requirement.

**77_root_bvh_timing** — PASS 4/4 (0.811-0.994 vs SAH). Safety rule `aa_half_width_max: 0.005` (`configs/timing.json`) held at 0.05-0.11 %. NOT. Note the A/A ratio bias of about 1 % exceeds dragon_res3's margin (README line 41), so this gate was lenient, not strict.

Closing: no clear STRICT-GUARD VICTIM among 71-77; 73, 74 and 76 are MAYBE (all fail only curved_torus, whose oracle leaves 0.4 % room, under the "every mesh" count rule).

---

**78 root_bvh_wider_meshes** — FAIL 20/25 (full). Headline: pick/SAH < 1 with CI upper < 1 on 24 of 25 meshes (0.119–0.983).
- Deciding guards: `ratio_vs_best_fixed < 1` and `ratio_vs_bvh_index < 1`, every-mesh rule, `min_meshes: 20` (`configs/wider.json:30`; GateSpec in README / plan_root_bvh_wider_meshes.md §2; owner round 16). Gate itself, but round 16 added the "best fixed plane" arm on top of idea 75's bar.
- Closeness: 4 of 5 failures are within 0.3 % of a secondary arm: 08f98aac 1.0011, thin_de99909c 1.0013, interior_64566aa3 1.0029 vs best-fixed; uneven_detail_scene ties bvh-index at 1.0000 (every pick rejected). Only 100ca2e9 (1.0023 vs SAH, upper 1.011) fails on merit (gate_summary.md).
- Verdict: STRICT-GUARD VICTIM (partial). The learned pick beats SAH on 24/25; the losses are to a fixed-plane oracle by noise-level margins, with no CI on that comparison.
- Tune: replace every-mesh with round 40's 88 % share (22 of 25) and/or require `ratio_vs_best_fixed` upper CI < 1 rather than a point < 1. Needs a fresh run with the gate declared first; held-out check: idea 81 already timed 26 of these meshes 26/26 PASS, so the natural confirmation is a new mesh draw (e.g. 4 fresh per category) under the new gate.

**79 view_culled_imposter_buckets** — INCOMPLETE (full): "3 gated meshes of 9, fewer than min_meshes 5" (verdict.json `detail`).
- Guards: `min_closed_share: 0.5`, `min_meshes: 5` (`configs/buckets.json:55-56`; owner round 24 item 3). Pre-run eligibility rule, not a result gate. Bunny, dragons, suzane, ellipsoid have 0 closed triangles; sponza 0.11 (03_prepare/*/topology.json).
- Verdict: NOT. No learned arm was measured; the mesh set was wrong, and idea 89 re-ran the recipe on closed meshes. Lowering `min_meshes` to 3 would only have produced a 3-mesh result.

**80 root_bvh_retime** — PASS 4/4. A/A limits `aa_half_width_max 0.005`, `aa_ratio_max 0.0025` (`configs/timing.json:52-53`) all met (half-width 0.07–0.12 %). NOT.

**81 root_bvh_time_wider** — PASS 26/26; A/A half-width ≤ 0.32 %. NOT.

**82 root_bvh_time_robust** — FAIL 17/20. Headline: 12/12 order seeds and 4/4 at 128 rays pass; 3 of 4 at 32 rays fail.
- Deciding guard: every-configuration `ci_upper_vs_sah < 1` (GateSpec, README; plan_root_bvh_timing_sweep.md). Gate itself; A/A (`configs/sweep.json:11-12`) was clean everywhere.
- Closeness: bunny 0.9989 (upper 1.0022), dragon_res4 0.9968 (upper 1.0005), dragon_res3 1.0000 (upper 1.0035); counted pick/SAH 0.968–0.977 on the same units.
- Verdict: MAYBE. Idea 84 showed the failures are a measurement asymmetry (one-twin design reads 1.8–2.8 % high; symmetric design 0.972–0.981 at 32 rays, 3/3 PASS). The guard is not the problem; the rig was. Owner round 23 item 4 says the FAIL stands. No threshold change should be made; the held-out check is already done (idea 84). Tunable parameter if anything: none; a re-declared symmetric-twin rig, not a looser CI.

**83 root_bvh_tree_library** — PASS 4/4; A/A half-width ≤ 0.21 %. 3 reported (ungated) meshes have failed A/A controls and are discarded, which is correct. NOT.

**84 root_bvh_low_ray_twins** — PASS 3/3; 9 A/A controls clean (half-width ≤ 0.32 %). NOT.

STRICT-GUARD VICTIMs: idea 78 (every-mesh rule plus best-fixed point comparison; 4 of 5 failures within 0.3 %). MAYBE: idea 82 (measurement asymmetry, resolved by idea 84, no threshold change warranted).

---

**85** INCOMPLETE/BLOCKED (4 timings). Per-mesh A/A control (`configs/scene.json:30-31`, `aa_half_width_max 0.005`, `aa_ratio_max 0.0025`, safety rule, not the gate) failed on 2 of 48 meshes (half-widths 0.91 %, 1.33 %); 2-11 different meshes each timing. Headline (not read): per-mesh pick/SAH CI upper <1 on 42/48. Verdict: NOT. The control is a chance-failure guard, but idea 88 re-asked the same question with a pooled control and FAILED on merit, so loosening it would not rescue the hypothesis.

**86** PASS 9/9, BVH8_CPU 0.23-0.40 x SAH. NOT.

**87** INCOMPLETE/BLOCKED. A/A control (`configs/gpu.json:22-23`, safety rule) failed on 33/35 meshes, half-widths up to 5.6 % vs 0.5 % (`verdict.json` detail): one microsecond draw per timer query cannot meet a 0.5 % control. Headline (not read): net/back-face ratio <1 on 33/35, CI upper <1 on 28/35, mean 0.84. Verdict: MAYBE. The control value is unreachable for this measurement, not for this result; idea 93 (batched, pooled median control) PASSED 0.982 (CI 0.985) on the same masks. Tune: draws per query (N) and a pooled control, not the 0.5 % itself; fresh run needed (done as 92/93).

**88** FAIL 0/3. Gate itself: category statistic <1 and CI upper <1 (`05_summary/gate_summary.md`): architecture 0.952 (CI 1.002), interior 0.981 (1.008), clutter 1.012 (1.034). Pooled A/A passed all 6 types. Verdict: NOT. Architecture misses by 0.2 % of CI, but clutter's point estimate is >1; the scene-type advantage is not there. Pick vs SAH itself 0.926-0.985 on every type (already graduated via 75).

**89** FAIL 24/35; network/SAH 0.961 median, /back-face 0.983. Guards: (a) "every mesh" rule (plan §2, `run_flow.py:95` GateSpec every); (b) `worst_view_hole_share <= 0.10` (`run_flow.py:95`), inherited from 79; (c) back-face 0.1 % hole demotion (`run_flow.py:81`), inherited; (d) `min_closed_share 0.5`. Closeness: 11 fails = 5 best-fixed (merit), 4 back-face tie/loss (merit), 4 hole-only (0.141, 0.125, 0.115, 0.103). The 4 demoted meshes (back-face holes 0.24-0.47 %) all beat every ratio criterion; 3 of them are under 10 % holes. Precheck fired on no mesh. Verdict: MAYBE. With hole limit 15 % and no demotion, 30/38 (79 %) still misses round 40's 88 % share; the 1.7 % gain over back-face is real but was carried by pooled gates (93, 94 PASS), not by a per-mesh threshold. Tune: hole limit 10->15-20 % and drop the 0.1 % demotion, declared fresh; hold-out: idea 96's new merged meshes.

**90** INCOMPLETE/BLOCKED: A/A ratio 1.0025, 1.0026 on 2/9 meshes vs 0.25 % (`configs/split.json:15-16`). Headline: split slower on all 9 (1.06-1.66 x). NOT: fails on merit.

**91** INCOMPLETE/BLOCKED three runs. Per-mesh A/A (`configs/culled.json:25-26`, safety) failed on 2/35 each run, different meshes (run 3 quiet: half-width 0.80 %, ratio 1.0052). Headline not read: run 3 net8/full8 median 0.993, <1 on 32/35, CI upper <1 on 26/35, so the 31-of-35 gate (plan §2, round 40) would have FAILED anyway; `hole_limit 0.1` (`culled.json:30`) also fails 4 meshes. Verdict: MAYBE. A pooled control and pooled median (idea 94) PASSED at 0.9935 (CI 0.9948); gain is 0.7 %, so the tunable parameter is the per-mesh A/A ratio (0.25 % -> 0.5-1 %) or pooling, and the result only clears a pooled gate.

STRICT-GUARD VICTIMs: none clear-cut; MAYBE: 87, 89, 91.

---

**92 gpu_draw_batched** — INCOMPLETE x3, recorded BLOCKED. Headline (reported): net/back-face median 0.984, <1 on 33/35, CI upper <1 on 26/35 (`_output/92_gpu_draw_batched/full/verdict.json`).
- Stopped by the per-mesh A/A safety rule, not the gate: `configs/batched.json:24-25` `aa_half_width_max 0.005`, `aa_ratio_max 0.0025`, applied to every one of 35 meshes (`min_meshes 35`, line 27).
- Run 3: 3 tiny lowpoly meshes failed (half-width 0.528 %/0.606 %, ratio 1.0033/0.9965); run 2: 1 mesh at 0.513 %. Separately, the gate itself (31/35 with CI upper <1) would have failed at 26/35.
- Verdict: MAYBE. The A/A rule is a strict-guard victim (35 independent 0.5 % tests fail by chance), but the declared gate would also miss on its merits; the per-mesh CI-upper count is the real limit. Idea 93 already is the "fresh run with a newly declared pooled gate" and PASSED, so no retune needed.

**93 pooled_gpu_draw** — PASS, median 0.982, CI upper 0.985, pooled A/A 0.9999 (`07_summary/gate_summary.md:11-12`). NOT. Note: 7 of 35 meshes ≥1 (up to 1.004), all lowpoly; `hole_limit 0.1` (`configs/pooled.json:73`) is report-only.

**94 pooled_culled_wide_tree** — PASS, 0.9935 (CI upper 0.9948). NOT. Per mesh 29/35 below 1, max 1.008; `hole_limit 0.1` (`pooled_wide.json:30`) reported only.

**95 occlusion_mesh_size_tiers** — BLOCKED (INCOMPLETE at `inputs`). Headline (counted cost, reported): net/back-face 0.975-0.992 on all 9 meshes, precheck passed on all 9 (`full/14_mesh_summary/gate_summary.md`).
- Inherited rule: idea 89's back-face hole demotion, "larger of 0.1 % and one ray" (`playground/89_view_culled_closed_meshes/scripts/run_flow.py:81`), carried into the gate sentence by `plan_occlusion_mesh_size_tiers.md:15` plus the "fewer than 3 drawn meshes per tier" count (`verdict.json` detail).
- T250k_1 holes 0.378 %, T500k_3 0.399 % vs 0.1 %; both had net/back-face 0.987 / 0.989 on counted cost. Tiers left at 2/3.
- Verdict: STRICT-GUARD VICTIM. Parameter: back-face hole floor; realistic range 0.5-1 % (the network arm's own worst-view holes are 1.0-3.1 % and are accepted). Evidence: idea 96 drew the same meshes with the rule dropped and passed 0.48-0.69 per tier. Any retune must be declared in a new idea before the run (idea 96 did exactly this); held-out check: the same rule on an unseen tier/model (idea 98).

**96 occlusion_size_tiers_all_meshes** — PASS, 0.479 / 0.690 / 0.664 (CI upper 0.486 / 0.700 / 0.670), A/A half-width ≤0.06 %. NOT. Remaining gates: closed share ≥50 % (`size_tiers.json:21`), 3 meshes per tier, pooled A/A 0.5 %/0.25 %; none binding.

**97 occlusion_pick_cost** — PASS, 0.414 / 0.552 / 0.548 (CI upper 0.418 / 0.559 / 0.552). NOT. Same inherited A/A limits (`pick_cost.json:11-12`), far from binding.

**98 occlusion_real_model** — not run (quick state reaches `model`, `05_costs` empty; no verdict). Guards still in force worth watching: per-mesh A/A 0.5 %/0.25 % on one 290k-triangle model (large mesh, so idea 92's tiny-mesh noise should not recur; idea 93's ≥11k meshes had half-widths ≤0.42 %); idea 79's precheck "NOTHING TO LEARN" FAIL rule and idea 95's closure stop (`plan_occlusion_real_model.md:30`, round 49 item 4). Hole demotion already dropped. Verdict: not assessable; flag the precheck as the one untuned inherited stop.

STRICT-GUARD VICTIMs: idea 95 (back-face hole floor 0.1 %). MAYBE: idea 92 (per-mesh A/A on 35 meshes; superseded by idea 93).

