# Plan: Rebuild idea 04 (free-oriented split family) on measured data

- **Feature:** `fake-data-idea-04`
- **Plan Status:** 🟡 Planned
- **Written:** 2026-10-10
- **Parent:** `plan_playground_fake_data_purge.md` (shared evaluator `nosp_pred_eval`, CSV contract v1, shared stages, void protocol)
- **Playground:** `playground/04_free_oriented_split_family/`
- **Depends on:** `split-family-registry`, `free-oriented-split-family` (family 3: 21 hemisphere icosphere normals + 3 world axes = 24 × 25 offsets), `oriented-root-ordering-is-approximate` (measured first, §3 stage 2), parent Stage 2 Items 2–3
- **Target files:** `playground/04_free_oriented_split_family/scripts/run_flow.py`, `.../scripts/model.py` (new), `.../README.md`
- **Architectural references:** `architectural_solution.md` §3.1, §3.2; `plan_free_oriented_split_family.md`; `SplitConstrainedBuilder.hpp` child-slot contract (oriented roots ordered by the dominant normal axis)

## 1. Problem & scope

Current flow (verdict on disk: full PASS, VOID):
- `run_flow.py:50` audit = measured axis headroom `+ np.where(shells 1-4, 3.4, 0.8)`. No oriented plane is built.
- `run_flow.py:158` random unit normals when torch is missing.
- `run_flow.py:199` "model cost" = `opt + (sah - opt) * (0.12 + 0.08 * randn)` → PASS by construction.

Extra risk specific to this family: an oriented root orders its children by the dominant normal axis only, which is approximate for oblique planes (`oriented-root-ordering-is-approximate`). A measured gain could partly be an ordering artifact, so the residual is measured before any gate is read.

**Non-goals:** no fix of the ordering itself (owned by that entry); no gate change.

## 2. Gate (declared, unchanged)

*"free-oriented headroom >= 1 % over SAH (audit), then a trained free-oriented predictor clearing mean eta >= 0.85 on 3 seeds x 2 splits"*.
G1 and G2 read exactly as in idea 03 (mean η against the family-3 oracle; pooled η and costRatio reported only).

## 3. Stages of the rebuilt flow

| # | Stage | Source |
|---|---|---|
| 1 | `S.datagen()` with `--families axis,free_oriented` | `nosp_datagen` |
| 2 | `ordering_residual` | for the axis-aligned members of family 3 (the 3 world axes), measured cost must equal family 0's cost at the same offset (exact). For oblique normals, report the fraction of rays whose dominant-axis sign disagrees with `dot(dir, n)` (from the ordering entry's diagnostic). Recorded in the report; a residual > 5 % of rays on the winning normals is written as a caveat next to G1 |
| 3 | `audit` | `.nospfam` family-3 costs vs `sahCost`, per shell, plus angle diagnostics of the best normal (to world axes / camera forward / PCA) from the family's own output |
| 4 | `reaudit` | G1 |
| 5 | `train` | labels = family-3 best params (normal index 0..23, t); classifier over 24 normals + offset regressor. A continuous-normal head is out of scope for v1 (the oracle is the 24-normal grid; a continuous prediction could not be compared fairly). Missing torch → `Incomplete` |
| 6 | `export` | ONNX + stats |
| 7 | `S.onnx_predictions("root", SPLITS)` | rows `viewId,3,normalIndex,t,0,0` |
| 8 | `S.measured_eval(0.85, SPLITS, ...)` | `nosp_pred_eval`: family-3 `PlaneFromParams` → `SplitPlane::Oriented` → `BuildWithSplit` → trace |
| 9 | `baselines` | best constant (normal, t) from train views, scored on held-out views |
| 10 | `summary` | `ctx.decide` from stage 8–9 JSON |

## 4. Verification

- V1: quick run exits 3 with the owner id while family 3 or `nosp_pred_eval` is missing.
- V2: lint green for this folder.
- V3: world-axis members of family 3 reproduce family-0 costs exactly (stage 2 is itself the test).
- V4: label params reproduce `bestCost` exactly through `nosp_pred_eval` (16-view spot check).
- V5: full run only after asking the user.

## 5. Acceptance

1. Every reported gain is from oriented trees that were actually built and traced; the ordering residual is printed beside G1.
2. Lint green; no clip; regressions counted.
3. README VOID until a fresh full run.

## 6. Validity review (2026-10-10, shared across the 02–06 rebuilds)

1. **The declared G2 statistic is ill-conditioned on this data.** Per-view `η = (C_SAH − C_pred)/(C_SAH − C_opt)` divides by the oracle headroom, which is ≤ 0.5 % on 47 % (`bunny_dataset_5000`) / 32 % (`bunny_dataset_multidist`) of views; the best constant cell scores mean η −0.43 / −0.28 with a minimum of −232 / −327 while its pooled η is −0.02 (measured 2026-10-10, `plan_eta_gate_conditioning.md` §1.1). The declared text still wins (rule 4), so this plan does not move the gate; but the `summary` stage MUST print pooled η, cost ratio, the best-constant row and the population-(b) mean beside the gated number, and the owner may re-declare the gate citing `eta_gate_conditioning_bunny.md` with the reason recorded in the README before the full run.
2. **Split indices.** `interleaved` and `cap_holdout` must be built from distinct, seeded index sets persisted in the run dir and re-read by `onnx_predictions` and `baselines`; a constant baseline "chosen on train views" is only valid if those train indices are exactly the model's.
3. **Expected-cost term on the family's cost vector.** If the model trains with an expected-cost term over the family's candidate grid, it inherits the masked-zero defect of `expected_cost_at_offset` (degenerate `+inf` candidates scored as 0 and therefore preferred; `plan_cost_vector_degenerate_candidates_policy.md` §7). The rebuild must use the renormalized term (M1) or plain supervised losses; `train` records which.
4. **No synthetic anything.** Datagen is the bunny with provenance; quick mode reduces views/rays only. A missing binary or family is `Incomplete`, never a stand-in (rule 9).

## Execution log 2026-10-15 (rebuild)
- The flow is implemented on the shared `playground/_shared/family_root.py` (shared with ideas 03, 04 and 05); quick run OK end to end (FAIL, smoke only).
- Verified: V2; V3 measured FALSE (centroid vs AABB range, see todo); V4 240/240 exact; ordering residual measured.
- The gate text gained "all" for GateSpec C4 (owner to confirm). G1 reading (mean vs pooled) is open as todo `g1-mean-vs-pooled`.
- Open: V5 full run (needs approval).
