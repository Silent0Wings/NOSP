# Cost-vector degeneracy on the canonical bunny datasets (2026-10-14)

Producer: `tools/training/cost_vector_degeneracy_report.py --dataset <file>` (`cost-vector-degenerate-candidates-policy`, sub-task `degeneracy-report`). Exit 1 means a degenerate span lies inside the head band. It is informational, not an error.

```
# bunny_dataset_5000.nospds: 5000 rows, 3 x 51 candidates
non-finite per row: min 32, max 32
axis X: degenerate on EVERY row at k [(0, 2), (45, 50)] -> t [(0.0, 0.04), (0.9, 1.0)]; on SOME rows at k []; intersects head band (0.1, 0.9): no
axis Y: degenerate on EVERY row at k [(0, 0), (44, 50)] -> t [(0.0, 0.0), (0.88, 1.0)]; on SOME rows at k []; intersects head band (0.1, 0.9): YES [(0.88, 1.0)]
axis Z: degenerate on EVERY row at k [(0, 11), (48, 50)] -> t [(0.0, 0.22), (0.96, 1.0)]; on SOME rows at k []; intersects head band (0.1, 0.9): YES [(0.0, 0.22)]

# bunny_dataset_multidist.nospds: 6000 rows, 3 x 51 candidates
non-finite per row: min 32, max 32
axis X: degenerate on EVERY row at k [(0, 2), (45, 50)] -> t [(0.0, 0.04), (0.9, 1.0)]; on SOME rows at k []; intersects head band (0.1, 0.9): no
axis Y: degenerate on EVERY row at k [(0, 0), (44, 50)] -> t [(0.0, 0.0), (0.88, 1.0)]; on SOME rows at k []; intersects head band (0.1, 0.9): YES [(0.88, 1.0)]
axis Z: degenerate on EVERY row at k [(0, 11), (48, 50)] -> t [(0.0, 0.22), (0.96, 1.0)]; on SOME rows at k []; intersects head band (0.1, 0.9): YES [(0.0, 0.22)]

```

**Reading.** The degenerate cells are identical on every row of both datasets: 32 of 153, the same per-axis ranges as recorded in the plan. Two spans fall inside the offset head's (0.1, 0.9) band: **Z for t ≤ 0.22** and **Y for t ≥ 0.88**. Under the old MASK rule, axis mass there scored 0 cost. The renormalized term (2026-10-14) removes that reward.
