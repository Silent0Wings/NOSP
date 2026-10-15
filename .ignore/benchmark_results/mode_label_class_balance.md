# Split-mode label class balance (2026-10-14)

Producer: `tools/training/mode_label_balance.py` (`view-depth-mode-label-skew`, sub-task `class-balance-script`). Headroom is percent of unconstrained SAH; positive means the family beats SAH.

```
## bunny_dataset_5000.nospds: 5000 records
headroomPct (axis): min -1.287  median 0.565  mean 0.686  max 3.504  (> 0 on 4245 = 84.90 %)
viewDepthHeadroomPct (view): min -12.200  median -4.679  mean -4.433  max 2.394  (> 0 on 142 = 2.84 %)
| rule | X | Y | Z | VIEW | VIEW % |
|---|---|---|---|---|---|
| current: vh > ah | 2238 | 2756 | 1 | 5 | 0.10 % |
| margin: vh > ah + 0.5 pp | 2242 | 2757 | 1 | 0 | 0.00 % |
| margin: vh > ah + 1.0 pp | 2242 | 2757 | 1 | 0 | 0.00 % |
| absolute: vh > 0 (beats SAH) | 2113 | 2744 | 1 | 142 | 2.84 % |
contiguous last-20 % tail (the old eval split): {'X': 560, 'Y': 439, 'Z': 1, 'VIEW': 0}

## bunny_dataset_multidist.nospds: 6000 records
headroomPct (axis): min -2.000  median 0.955  mean 1.231  max 10.090  (> 0 on 5432 = 90.53 %)
viewDepthHeadroomPct (view): min -12.543  median -2.527  mean -2.728  max 9.126  (> 0 on 985 = 16.42 %)
| rule | X | Y | Z | VIEW | VIEW % |
|---|---|---|---|---|---|
| current: vh > ah | 2540 | 2899 | 535 | 26 | 0.43 % |
| margin: vh > ah + 0.5 pp | 2545 | 2912 | 542 | 1 | 0.02 % |
| margin: vh > ah + 1.0 pp | 2545 | 2913 | 542 | 0 | 0.00 % |
| absolute: vh > 0 (beats SAH) | 2107 | 2512 | 396 | 985 | 16.42 % |
contiguous last-20 % tail (the old eval split): {'X': 446, 'Y': 528, 'Z': 208, 'VIEW': 18}

```

**Decision (2026-10-14, the plan's scoped default):** keep `vh > ah` as the faithful family-winner label and report VIEW as a rare class. A margin rule erases VIEW entirely (0 or 1 rows). The absolute rule `vh > 0` labels views where the view family beats SAH but still **loses to the axis family**, so it would teach the head a wrong winner. Trigger to revisit: the wide-band re-audit (`view-depth-shift-predictor` → `re-audit-wide-band`) shows the view family winning by more than the ~1 pp noise floor on a non-trivial share of views.
