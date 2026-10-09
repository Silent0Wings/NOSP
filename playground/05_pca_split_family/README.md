# 05_pca_split_family

**Status: RUNNABLE — pipeline stages 1-6 fully implemented.**

**Idea:** Score planes along the mesh's principal axes (3 × 25 offsets) under the shared metric, with a frame-stability flag.

- todo.md entry: `pca-split-family`
- Plan: [`.ignore/implementation/plan_pca_split_family.md`](../../.ignore/implementation/plan_pca_split_family.md)

## Run

```
run_all.bat [--quick] [--dataset P]
```

| Step | Status |
|---|---|
| 1. dataset (multi-distance bunny) | implemented |
| 2. PCA principal axis headroom audit | implemented → `02_audit/pca_audit.md` |
| 3. re-audit, go/no-go | implemented → `03_reaudit/reaudit_report.md` |
| 4. train PCA orientation predictor (3 seeds x 2 splits) | implemented → `04_train/` |
| 5. M2-style eval gate | implemented → `05_eval/` |
| 6. summary & verdict | implemented → `06_summary/m2_gate_summary.md` |
