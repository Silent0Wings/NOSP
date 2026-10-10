# Audit: playground ideas 09–17 against rule 9 (no fake data)

- **Date:** 2026-10-10
- **Backlog:** `playground-fake-data-purge` → `audit-09-10-11-12` (scope widened to 15, 16 and 17, which now have flows and on-disk verdicts; 13 and 14 have no flow)
- **Plan:** `.ignore/implementation/plan_playground_fake_data_purge.md` Stage 2 Item 5; task file `agent_fake_data_program.md` 2C.1
- **Method:** for every number that decides a gate: the code line that computes it → the binary or model output it comes from → class:
  - **MEASURED**: produced by building the real structure and tracing real rays (a C++ tool in `build/bin`), or by running the trained model's own outputs;
  - **DERIVED**: arithmetic in Python over MEASURED numbers only;
  - **INVENTED**: a constant, formula or stand-in in place of a measurement (rule 9).
  Any INVENTED gate number voids the idea.
- **Code state audited:** the tree as of this date, after the `GateSpec` migration (`plan_playground_integrity_check.md` §6). Decision logic is quoted from the migrated code; where the migration changed a decision, the pre-migration behaviour is noted.

## Summary

| Idea | Verdict on disk (full) | Gate numbers | Rule-9 status | Action |
|---|---|---|---|---|
| 09 recursive node-wise | PASS 1/1 | MEASURED | clean; gate is trivial-prone (REVIEW) | keep; re-run under provenance (integrity check BROKEN until then) |
| 10 gradient whole-view | PASS 1/2 | MEASURED (+ DERIVED fallback) | clean | keep; re-run under provenance |
| 11 gradient mesh chunks | PASS 3/6 | MEASURED | clean; **decision contradicted its gate** (fixed 2026-10-10) | keep; the old PASS would now be FAIL; re-run |
| 12 gradient frustum cells | FAIL 0/24 | MEASURED | clean | keep; re-run under provenance |
| 15 Model 2 learned LUT | PASS 5/5 | 4 MEASURED, **1 INVENTED** (probe) | **violation** | **VOID** |
| 16 view-conditioned predictor | PASS 2/2 | **INVENTED** (formula costs, generated points) | **violation** | **VOID** |
| 17 cross-mesh generalization | FAIL 0/5 | MEASURED (grid lookup) + DERIVED | clean | keep; re-run under provenance |

The rule-9 lint (`playground_rule9_lint`) passed on 15 and 16 because both fakes live in **`tools/training/` modules** that the flows import (`model2_learned_lut.py`, `view_parameter_predictor.py`). The lint only scans `playground/*/scripts` and `_shared`. That is a lint gap and is recorded as an open item.

## 09 — recursive node-wise predictor

| Gate number | Computed at | Source | Class |
|---|---|---|---|
| `meanRatio` (depth-2 cost / depth-1 cost) | `stages_recursive.py` `gate_summary` parses `meanRatio` from the eval report | `nosp_recursive_eval.exe` (C++), which loads the trained `--onnx`, expands the tree autoregressively from the **model's own predictions**, and measures both trees with `RecursiveTreeCost` over the view's rays | MEASURED |

- **Decision:** `GateSpec(every, run, meanRatio < 1.0)`. The pre-migration code (`passed = mean_ratio < required_ratio`) had the same semantics.
- **Weaknesses (not rule-9 violations):**
  - The depth-1 baseline is the depth-2 tree's own root, so depth-2 contains it (`baseline_nested=True` → integrity C6 REVIEW).
  - Full mode uses 48 views and 1 seed (`views_holdout=12`).
  - The cross-line regex hazard is already fixed (same-line patterns, comment at `stages_recursive.py` ~190).
- **Open:** `playground-issue-idea-09` (launcher bug: fixed by the canonical launcher 2026-10-10; small sample remains).

## 10 — partitioner gradient, whole view

| Gate number | Computed at | Source | Class |
|---|---|---|---|
| `survives` per workload | `gate1_decision_stage` | the C++ tournament (`tournament.json`: `nothingToLearn`, `dropped`) when available | MEASURED |
| same, fallback | `rules_report` recomputation (`source = "recomputed"`) | Python rules over the C++ collection's per-level rows | DERIVED |
| `rowsComplete` | `measured["rowsComplete"]` | presence of the C++ rows | MEASURED |

- **Decision:** `GateSpec(at_least 1, workload, survives ∧ rowsComplete)`, matching the declared "in at least one workload". The full PASS comes from **one** workload (`W_cull`), whose pooled net gain is 0.836 % (best level 5.02 %). `W_ray` shows 0.0 everywhere.
- **Open:** `playground-issue-idea-10` (PASS from one depth level of one workload; pooled < 1 %). This is a gate-design question, not rule 9.

## 11 — partitioner gradient, mesh chunks

| Gate number | Computed at | Source | Class |
|---|---|---|---|
| `survives` per (K, workload) | `gate1_decision_stage` | C++ tournament outcomes (`nothingToLearn`, `dropped`) | MEASURED |
| `rowsComplete` | variants/workloads present in the C++ rows | C++ | MEASURED |

- **Decision before 2026-10-10:** PASS if **any** pair survived (`elif passed_pairs > 0`), while the declared gate says "for every K in {2,3,4} and both workloads". The full PASS 3/6 therefore contradicted its own gate.
- **Decision now:** `GateSpec(every, K x workload)`. Under it, the on-disk 3/6 would be a **FAIL**. No re-run yet.
- **Open:** `playground-issue-idea-11` records this.

## 12 — partitioner gradient, frustum cells

| Gate number | Computed at | Source | Class |
|---|---|---|---|
| `bestLevelNetGainPct` per ranked (configuration, workload) | `decision_stage` (`run_flow.py` ~207) | rows of the C++ tournament JSON (`nosp_partitioner_gradient`, restart and duplicate overhead charged in C++) | MEASURED |
| flagged rows (conservative-test mismatch) | `unionMissing` from the C++ collection | C++ | MEASURED |

- **Decision:** `GateSpec(at_least 1, configuration x workload)` over the ranked rows. The full FAIL 0/24 is a measured negative result (best W_ray pooled −14.0 %, W_cull −77.2 %).
- **Note:** quick and full are both FAIL with complete rows (24/24).

## 15 — Model 2 learned LUT → **VOID**

| Gate criterion | Computed at | Source | Class |
|---|---|---|---|
| `axis_accuracy > 0.995` | `stage_verify_lut` → `m2.verify_lut_memorization` | the trained model's own outputs vs the bunny dataset's labels (memorization = training set, by design) | MEASURED |
| `offset_mae < 0.005` | same | same | MEASURED |
| `file_size_mb < 2` | `stage_budget` | size of the exported ONNX file | MEASURED |
| `mean_latency_ms < 0.02` | `model2_learned_lut.py:650` | ORT wall clock, but **`mean_latency_ms = min(timing_passes)`**: a minimum labelled as a mean | MEASURED, mislabelled |
| **`probe_passed`** (off-trajectory fallback triggers) | `stage_probe` → `m2.probe_off_trajectory` (`model2_learned_lut.py:437`) | see below | **INVENTED** |

Why the probe is invented:
1. **Stand-in costs.** Perturbed poses (`base_pos * (1 + factor)`) are priced with `interpolated_offset_cost_numpy(candidate_costs, ...)`, where `candidate_costs` are the tables measured at the **unperturbed** poses. No tree is built and no ray is traced at the perturbed pose. That is a formula standing in for a measurement (rule 9).
2. **Unfailable.** The radial sweep runs `factor` from 0 to 0.50, and `spatial_gate_triggered = d_ratio > 0.25`. The fallback therefore triggers at large perturbations by construction, whatever the model does.

Further rule-9 and rule problems in the flow:
- `stage_trajectory`: `else: traj = m2.generate_synthetic_trajectory(...)`, a synthetic fallback when no dataset is present (forbidden "random fallback"; it must be INCOMPLETE).
- `stage_dataset`: when the cached dataset for the flow's parameters is missing, it silently substitutes `.ignore/benchmark_results/bunny_dataset_singleshell_1x.nospds`, a different dataset from the one the parameters name.

**Action (done 2026-10-10):** verdicts archived as `verdict.voided-20261010.json` (full and quick) and `state.json` archived. The probe stage is replaced by `not_implemented` (re-measure costs at the perturbed poses in C++). The synthetic fallback and the silent dataset substitution are removed (both now end INCOMPLETE / use only the parameter-named dataset). README stamped VOID.

## 16 — view-conditioned parameter predictor → **VOID**

| Gate criterion | Computed at | Source | Class |
|---|---|---|---|
| `nosp_vs_aa_ratio`, `nosp_vs_pca_ratio` | `stage_eval_baselines` → `vpp.run_five_baseline_benchmark` | `evaluate_split_traversal_cost` (`view_parameter_predictor.py:361`): counts points on each side of a plane, then applies `occlusion_benefit = 1.0 - 0.25 * cos_angle` and a degenerate-split penalty of `1.5`. **No tree is built and no ray is traced** | **INVENTED** |
| (data) | `stage_dataset` → `vpp.generate_diagonal_band_points(n_points=400)` | `np.random.default_rng` point cloud, **not the bunny** | **synthetic** |
| `inference_latency_us < 100` | `stage_eval_baselines` | PyTorch wall clock | MEASURED |

Every cost-based number in the full PASS (AA-SAH 235.7, PCA 272.9, oracle 230.0, NOSP 233.6; ratios 0.9909 / 0.856) is a formula over generated points.

Other issues:
- Before 2026-10-10 the decision ignored the declared "beats AA-SAH" condition and defaulted a missing latency to 0 µs (a pass). Both were fixed by the migration.
- The flow writes `five_baseline_report.md` into the **code** folder (`IDEA / "reports"`), against rule 1.

**Action (done 2026-10-10):** verdicts and state archived; the dataset, eval and verdict stages are replaced by `not_implemented` (bunny via the measured pipeline; oriented planes scored by `nosp_pred_eval`, family 3); README stamped VOID.

## 17 — cross-mesh generalization (measured; keep)

| Gate number | Computed at | Source | Class |
|---|---|---|---|
| per-view `pred_cost` | `cross_mesh_model.evaluate_lomo_fold` (~294) | `cost_vectors[i, cand_idx]`: the C++-measured `costVector` from `nosp_datagen` for the held-out mesh, indexed by the **model's own** predicted (axis, offset) | MEASURED (grid-snapped, same method as `nosp_eval`) |
| `mean_lomo_mean_eta` | mean of per-fold mean η | arithmetic over the above | DERIVED |
| folds | 5 meshes: bunny + 4 procedural meshes from `scripts/generate_test_meshes.py`, each collected by `nosp_datagen --mesh` | MEASURED geometry runs |

- **Decision now:** declared "mean LOMO η ≥ 0.20 across 5 held-out meshes". Before 2026-10-10 the code also passed on pooled η alone and added an undeclared `cost_ratio ≤ 1.05`. Both are now reported only, and the full FAIL is unchanged (mean η −13.76).
- **Notes:**
  - η = 1 / 0 when a view has zero headroom (`:302`) is a convention, not an invented cost.
  - Full mode is 80 views per mesh (small; C6 REVIEW once re-run).
  - The flow writes `lomo_summary.md` into the code folder (`IDEA / "reports"`), against rule 1.

## Open items raised by this audit

1. **Lint gap:** the rule-9 lint must also scan `tools/training/` modules imported by playground flows (15 and 16 escaped through them).
2. **15 latency label:** `mean_latency_ms = min(timing_passes)`. Rename it, or report both min and mean.
3. **16 and 17 write reports into the code folder** (`IDEA/reports`); rule 1 requires `_output/`.
4. **15 probe:** a real off-trajectory probe needs costs measured at the perturbed poses (C++ rebuild and trace), i.e. `nosp_pred_eval` on perturbed views.
5. **Re-runs:** every kept verdict (09, 10, 11, 12, 17) predates provenance and shows UNTRUSTED until re-run; full re-runs need the user's approval.
