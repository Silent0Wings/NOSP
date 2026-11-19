# Implementation Plan: Series x_1 to x_18 (ideas 38 to 55)

**Feature Name:** `x-series-ideas-38-55`
**Plan Status:** 🟡 Planned (2026-11-02). Folders, READMEs, stub launchers, per-idea plans, catalog entries and backlog entries exist. No flow or tool exists, nothing has run, and no idea here has a result.
**Backlog entry:** `.ignore/todo/todo.md` → section **S**
**Scope of this file:** numbering, shared findings and order. Each idea's plan holds its own stages and gate.

## 1. Numbering
The owner labelled these ideas x_1 to x_18 and asked to continue the numbering. On 2026-11-02, folders, tracked files, all branches, `catalog.json`, the docs index, `AGENTS.md` and the backlog all ended at idea 37, and nothing claimed 38 or higher. So **idea number = 37 + n**.

| Idea | Label | Folder name | Family | Plan |
|---:|---|---|---|---|
| 38 | x_1 | `recursive_node_wise_with_view_selection` | predictors | [plan](plan_recursive_node_wise_with_view_selection.md) |
| 39 | x_2 | `recursive_node_wise_adaptive_depth` | predictors | [plan](plan_recursive_node_wise_adaptive_depth.md) |
| 40 | x_3 | `per_view_selection_with_knn_fallback` | gradient | [plan](plan_per_view_selection_with_knn_fallback.md) |
| 41 | x_4 | `recursive_node_wise_with_memory` | predictors | [plan](plan_recursive_node_wise_with_memory.md) |
| 42 | x_5 | `recursive_node_wise_beam_search` | predictors | [plan](plan_recursive_node_wise_beam_search.md) |
| 43 | x_6 | `recursive_node_wise_rollback` | predictors | [plan](plan_recursive_node_wise_rollback.md) |
| 44 | x_7 | `per_view_selection_top_k_rerank` | gradient | [plan](plan_per_view_selection_top_k_rerank.md) |
| 45 | x_8 | `per_view_selection_temporal_coherence` | gradient | [plan](plan_per_view_selection_temporal_coherence.md) |
| 46 | x_9 | `per_view_selection_regret_loss` | gradient | [plan](plan_per_view_selection_regret_loss.md) |
| 47 | x_10 | `hybrid_global_local_split` | predictors | [plan](plan_hybrid_global_local_split.md) |
| 48 | x_11 | `failure_mining_curriculum` | predictors | [plan](plan_failure_mining_curriculum.md) |
| 49 | x_12 | `mesh_embedding_conditioning` | predictors | [plan](plan_mesh_embedding_conditioning.md) |
| 50 | x_13 | `leave_one_mesh_out_protocol` | predictors | [plan](plan_leave_one_mesh_out_protocol.md) |
| 51 | x_14 | `cost_model_distillation` | gradient | [plan](plan_cost_model_distillation.md) |
| 52 | x_15 | `frustum_cell_node_wise` | gradient | [plan](plan_frustum_cell_node_wise.md) |
| 53 | x_16 | `path_segment_swap_with_selector` | path | [plan](plan_path_segment_swap_with_selector.md) |
| 54 | x_17 | `uncertainty_ensemble_vote` | predictors | [plan](plan_uncertainty_ensemble_vote.md) |
| 55 | x_18 | `speed_quality_pareto_policy` | gradient | [plan](plan_speed_quality_pareto_policy.md) |

## 2. Findings that change the proposals
These are checks of the proposals against the repository, not results of the ideas.

1. **Neither "pass" counts today.** Ideas 09 and 14 are PASS with BROKEN integrity, so under rule 10 neither verdict counts until re-run.
2. **Idea 14's PASS does not show that selection wins.** Its gate only checks that entrants ran. What it measured is an oracle gain of 4.369 % over uniform-grid, with no switching, memory or inference cost charged.
3. **Idea 14 has no trained selector.** Six ideas assume one (x_1, x_3, x_7, x_8, x_9, x_16). Idea 46 builds it and takes over the open sub-task `structure-class-model`.
4. **Idea 09's margin is small.** 1.8 % to 5.5 % against the depth-2 heuristic, and level with its own label tree (0.964 to 1.002). Its p99 latency budget was not met.
5. **x_1:** idea 14 chooses whole structures, and idea 09 predicts only `(axis, t)`. The plan uses split families.
6. **x_4:** idea 09 already passes a hidden state from parent to child.
7. **x_6:** whole-tree results suggest rollback may rarely fire (depth-2 / depth-1 0.593, better on 180 of 180 views).
8. **x_7 is not cheap.** Three structures at the minimum 64 rays is about 4.7 % of a 4096-ray trace (assuming cost scales with rays, not measured), which exceeds the 4.369 % oracle gain.
9. **x_12 repeats idea 17's method**, which failed (eta_pooled -4.08, 0/5 folds). The plan changes the base model, and it must run after x_13.
10. **x_14 misreads idea 25**, which is a slice-fitting variant and not an expensive cost. The plan distills the build-and-trace measurement, and rule 9 limits the surrogate to ranking.
11. **x_18 cannot replace a verdict**, because rules 2-4 require one decision. The plan gates over a budget sweep.
12. **x_2:** idea 07 has no result. Its only verdict is a quick INCOMPLETE from a missing binary.

## 3. Rules shared by ideas 38-55
- **Costs across tools are not comparable.** Idea 09's `nosp_recursive_eval` measures truncated trees. Idea 06's `nosp_pred_eval` tree mode builds whole trees. Idea 14's `nosp_structsel` traces full structures. Every comparison uses one tool for all its arms.
- **Own controls.** Each flow re-measures its baseline.
- **Cross-idea imports are not hashed.** The flow hash covers an idea's `scripts/` and `_shared/*.py`, so ideas 40, 44, 45, 49 and 53 pin the sha256 of what they import in `Params`.
- **Sample size.** Flows using idea 09's 240 views should expect the same `verdict-is-not-trivial` REVIEW (fewer than 256 views) unless the owner raises it.
- **Isolation.** No edits to other ideas, `_shared/` or the engine. Ideas 47, 52, 54 and 55 add one guarded root `CMakeLists.txt` block each when implemented.
- **Gates are proposals.** Every threshold is the agent's, pending owner confirmation, and must be frozen before the first full run (rule 4).

## 4. Order

| Tier | Ideas | Why |
|---|---|---|
| Prerequisite | Re-run ideas 09 and 14 (`rerun-broken-verdicts`) | Both verdicts are BROKEN under rule 10. The flows below retrain their own controls, so this confirms direction and does not block building. |
| 1 | 46 (x_9) | Builds the selector five other ideas need. Owner priority. |
| 1 | 43 (x_6) | Cheap pre-check, and it may end quickly. Owner priority. |
| 1 | 39 (x_2) | Changes one component of a passing method. Owner's first choice. |
| 2 | 50 (x_13) | Tells every later idea which passes are real. Moved ahead of x_12, which needs it. |
| 2 | 44 (x_7) | Needs 46. Its overhead arithmetic must be settled first. |
| 2 | 38 (x_1) | Owner's second choice. |
| 2 | 49 (x_12) | Needs 50's result as its control. |
| 2 | 40 (x_3) | Needs 46 and a frozen idea 29 gate. |
| 3 | 42 (x_5), 41 (x_4), 47 (x_10), 48 (x_11), 45 (x_8) | One-component changes the owner did not rank; agent suggestion. |
| 4 | 51 (x_14), 54 (x_17), 55 (x_18) | Need extra infrastructure or quiet-machine timing. |
| 5 | 53 (x_16), 52 (x_15) | 53 depends on idea 26's owner-gated run. 52 starts from two 0/24 failures. |

**Dependencies:** 46 → 40, 44, 45, 53. 50 → 49. Idea 26's run → 53. Idea 29's gate freeze → 40.

## 5. Acceptance for the series
- Every idea has a folder, card, catalog entry, plan and backlog entry, and `ideas_docs_lint` passes.
- Each idea then meets its own plan's section 5.
