# Plan: Rebuild idea 06 (multi-level mixed-family labels) on measured data

- **Feature:** `fake-data-idea-06`
- **Plan Status:** 🟡 Planned
- **Written:** 2026-10-10
- **Parent:** `plan_playground_fake_data_purge.md` (shared evaluator `nosp_pred_eval` **tree mode**, CSV contract v1, shared stages, void protocol)
- **Playground:** `playground/06_multi_level_mixed_family_labels/`
- **Depends on:** `multi-level-mixed-family-labels` (depth 1–3 greedy mixed-family label trees; must also deliver **oriented node-local planes in `BuildWithSplitTree`**, which today accepts axis-aligned `PlaneNode{axis, t}` only), `split-family-registry`, the families it enables (`camera-frame-split-family`, `pca-split-family`; `free-oriented-split-family` at the root only, per that plan's canonical config), parent Stage 2 Items 2–3
- **Cross-check source:** idea 08's measured depth ladder (`DepthPlaneLabeler` + `BuildWithSplitTree`, slot-side fix 2026-10-09; bunny quick D1 0.963, D3 0.936 × SAH)
- **Target files:** `playground/06_multi_level_mixed_family_labels/scripts/run_flow.py`, `.../scripts/model.py` (new), `.../README.md`
- **Architectural references:** `architectural_solution.md` §3.1, §3.2; `plan_multi_level_mixed_family_labels.md`; `SplitConstrainedBuilder.hpp` `PlaneNode` preorder contract

## 1. Problem & scope

Current flow (verdict on disk: full PASS, VOID):
- `run_flow.py:51-53` depth 1/2/3 headroom = measured root headroom `+` constants (4.2/1.2, 7.8/2.5, 11.5/4.1). No multi-level tree is built.
- `run_flow.py:160` random family picks when torch is missing.
- `run_flow.py:200` "model cost" = `opt + (sah - opt) * (0.08 + 0.05 * randn)` → PASS by construction.

**Non-goals:** no new labeler (owned by `multi-level-mixed-family-labels`); no autoregressive runtime predictor (that is `recursive-node-wise-predictor`, idea 09); no gate change.

## 2. Gate (declared, unchanged)

*"hierarchical headroom >= 1 % over SAH (audit), then a trained multi-level predictor clearing mean eta >= 0.85 on 3 seeds x 2 splits"*.
- G1: pooled mean headroom of the measured depth-≤3 mixed-family label tree over SAH ≥ 1 %.
- G2: on every seed × split, mean η ≥ 0.85, with C_opt = the label tree's measured cost and C_pred = the measured cost of the **predicted** tree.

## 3. Stages of the rebuilt flow

| # | Stage | Source |
|---|---|---|
| 1 | `hier_datagen` | `nosp_hier_datagen` with the families enabled by the labeler plan's canonical config; cached like `S.datagen()` |
| 2 | `audit` | measured per-depth label-tree costs (D = 1, 2, 3) vs SAH, per shell; per-node family-win counts |
| 3 | `crosscheck_08` | axis-only depth ladder from this dataset vs idea 08's measured ladder on the same views/shells; a gap > 0.5 % of C/C_SAH at any depth is written as a caveat (it would mean the two labelers disagree on the same physics) |
| 4 | `reaudit` | G1 |
| 5 | `train` | one-shot (non-autoregressive) predictor of the full depth-3 preorder tree: per node `present`, `familyId`, family params. Missing torch → `Incomplete` |
| 6 | `export` | ONNX + stats |
| 7 | `S.onnx_predictions("tree", SPLITS)` | rows `viewId,node,familyId,p0..p3` |
| 8 | `S.measured_eval(0.85, SPLITS, ...)` | `nosp_pred_eval --mode tree`: node-local planes resolved by each node's family inside the node's own AABB → `BuildWithSplitTree` → trace. Exit 3 "mode unavailable" until oriented tree nodes exist → stage raises `Incomplete` |
| 9 | `baselines` | best fixed tree shape (same node families/params for all views, chosen on train views) and root-only (node 0 only), both through `nosp_pred_eval` |
| 10 | `summary` | `ctx.decide` from stage 8–9 JSON |

## 4. Verification

- V1: quick run exits 3 at stage 8 (tree mode unavailable) or earlier with the owner id; never a verdict without a built tree.
- V2: lint green for this folder.
- V3: the label tree fed back as a prediction reproduces its measured cost exactly (16-view spot check).
- V4: a prediction with only node 0 present equals root mode on the same plane exactly (`BuildWithSplitTree` contract: node 0 only ≡ `BuildWithSplit`).
- V5: full run only after asking the user.

## 5. Acceptance

1. Every depth's headroom comes from built-and-traced trees; the idea-08 cross-check is printed.
2. Lint green; no clip; regressions counted.
3. README VOID until a fresh full run.

## 6. Validity review (2026-10-10, shared across the 02–06 rebuilds)

1. **The declared G2 statistic is ill-conditioned on this data.** Per-view `η = (C_SAH − C_pred)/(C_SAH − C_opt)` divides by the oracle headroom, which is ≤ 0.5 % on 47 % (`bunny_dataset_5000`) / 32 % (`bunny_dataset_multidist`) of views; the best constant cell scores mean η −0.43 / −0.28 with a minimum of −232 / −327 while its pooled η is −0.02 (measured 2026-10-10, `plan_eta_gate_conditioning.md` §1.1). The declared text still wins (rule 4), so this plan does not move the gate; but the `summary` stage MUST print pooled η, cost ratio, the best-constant row and the population-(b) mean beside the gated number, and the owner may re-declare the gate citing `eta_gate_conditioning_bunny.md` with the reason recorded in the README before the full run.
2. **Split indices.** `interleaved` and `cap_holdout` must be built from distinct, seeded index sets persisted in the run dir and re-read by `onnx_predictions` and `baselines`; a constant baseline "chosen on train views" is only valid if those train indices are exactly the model's.
3. **Expected-cost term on the family's cost vector.** If the model trains with an expected-cost term over the family's candidate grid, it inherits the masked-zero defect of `expected_cost_at_offset` (degenerate `+inf` candidates scored as 0 and therefore preferred; `plan_cost_vector_degenerate_candidates_policy.md` §7). The rebuild must use the renormalized term (M1) or plain supervised losses; `train` records which.
4. **No synthetic anything.** Datagen is the bunny with provenance; quick mode reduces views/rays only. A missing binary or family is `Incomplete`, never a stand-in (rule 9).
5. **Idea-06 specifics.** The one-shot predictor's `present` head and the label tree's node set must agree before any cost is read: a predicted node marked present under an absent parent is undefined in the preorder contract and must be refused by `nosp_pred_eval --mode tree` (exit 2 with the node index), not silently dropped. V4 (node-0-only ≡ root mode) is the regression test for that contract.

## Execution log 2026-10-15 (rebuild)
- `nosp_pred_eval` tree mode implemented (resolver, `ScoreTree`, `--hier`, orphan refusal exit 2). V3 (label trees reproduce C_opt) and V4 (node 0 only == root mode) are pinned in `prediction_evaluator`.
- The flow is implemented (stages in README); quick run OK end to end (FAIL, smoke). The gate text gained "all" (owner to confirm).
- Deviations: the dataset is fixed radius (hier datagen supports only that orbit); `crosscheck_08` is not run yet (printed as open).
- Open: crosscheck_08, the one-shot vs recursive comparison (idea 09), V5 full run (labeling cost extrapolates to many hours; ask first).

## Execution log 2026-10-16 (crosscheck_08, full scale)

- New stage `crosscheck_08` (after the audit): an axis-only `.hier` (v1) from this labeler vs `nosp_depthplane_datagen` budget ladder (one shell at scale 1, max budget 3) on the same 1000 views. Poses bit-identical; SAH max rel diff 0.
- Axis-only 0.99321 / 0.98686 / 0.98076 x SAH equals idea 08's ladder at depths 1 / 2 / 3 (gap 0.000 points; threshold 0.5). Mixed-family 0.99282 / 0.98527 / 0.97810.
- Full re-run reproduces the verdict: FAIL 0/6, G1 mean +2.1899 %, model costRatio 1.021 / 1.049 vs best fixed tree 0.998 / 1.009. `check_integrity 06` OK on all 6 checks.
