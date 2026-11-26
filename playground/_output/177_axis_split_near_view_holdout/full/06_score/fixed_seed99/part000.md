# nosp_pred_eval (root) -- fixed_seed99 part 0

Every predicted cost below is MEASURED (rebuild + ray trace of the model's own plane).

| metric | value |
|---|---|
| views | 600 |
| etaPooled (GATE) | 0.787196 |
| costRatio (GATE, < 1) | 0.952802 |
| oracleCostRatio | 0.940043 |
| meanEta | -8.417547 |
| medianEta | 1.000000 |
| p10Eta | -1.964128 |
| regressionCount (pred > SAH) | 93 |
| degenerateCount | 0 |
| sahParityMaxRelErr | 0.000000 |
| population b views (headroom >= 1 %) | 312 |
| population b meanEta | 0.642613 |
| requiredEta | 0.850000 |
| verdict | FAIL (etaPooled >= requiredEta && costRatio < 1) |
