# 06_multi_level_mixed_family_labels

**Status: VOID (fake data, PLAYGROUND_RULES.md rule 9) — verdict withdrawn 2026-10-10; rebuild: plan_fake_data_idea_06.md**

**Idea:** Depth 1–3 greedy label trees in which **each node picks the best candidate across all enabled families** (axis, view_depth, camera_frame, free_oriented, pca).

- todo.md entry: `multi-level-mixed-family-labels`
- Plan: [`.ignore/implementation/plan_multi_level_mixed_family_labels.md`](../../.ignore/implementation/plan_multi_level_mixed_family_labels.md)

## Run

```
run_all.bat [--quick] [--dataset P]
```

| Step | Status |
|---|---|
| 1. dataset (multi-distance bunny) | implemented |
| 2. multi-level mixed family headroom audit | implemented → `02_audit/hierarchical_mixed_family_audit.md` |
| 3. re-audit, go/no-go | implemented → `03_reaudit/reaudit_report.md` |
| 4. train multi-level node-wise predictor (3 seeds x 2 splits) | implemented → `04_train/` |
| 5. M2-style eval gate | implemented → `05_eval/` |
| 6. summary & verdict | implemented → `06_summary/m2_gate_summary.md` |
