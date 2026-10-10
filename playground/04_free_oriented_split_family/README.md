# 04_free_oriented_split_family

**Status: VOID (fake data, PLAYGROUND_RULES.md rule 9) — verdict withdrawn 2026-10-10; rebuild: plan_fake_data_idea_04.md**

**Idea:** Score icosphere normals (L1: 21 hemisphere normals + 3 world axes = 24 total directions) × 25 offsets, with angle diagnostics.

- todo.md entry: `free-oriented-split-family`
- Plan: [`.ignore/implementation/plan_free_oriented_split_family.md`](../../.ignore/implementation/plan_free_oriented_split_family.md)

## Run

```
run_all.bat [--quick] [--dataset P]
```

| Step | Status |
|---|---|
| 1. dataset (multi-distance bunny) | implemented |
| 2. free-oriented 24-normal headroom audit | implemented → `02_audit/free_oriented_audit.md` |
| 3. re-audit, go/no-go | implemented → `03_reaudit/reaudit_report.md` |
| 4. train free-oriented predictor (3 seeds x 2 splits) | implemented → `04_train/` |
| 5. M2-style eval gate | implemented → `05_eval/` |
| 6. summary & verdict | implemented → `06_summary/m2_gate_summary.md` |
