# nosp_pred_eval (root) -- fixed_seed7 part 0

Every predicted cost below is MEASURED (rebuild + ray trace of the model's own plane).

| metric | value |
|---|---|
| views | 600 |
| etaPooled (GATE) | 0.799019 |
| costRatio (GATE, < 1) | 0.952094 |
| oracleCostRatio | 0.940043 |
| meanEta | -8.224597 |
| medianEta | 0.989102 |
| p10Eta | -0.711652 |
| regressionCount (pred > SAH) | 90 |
| degenerateCount | 0 |
| sahParityMaxRelErr | 0.000000 |
| population b views (headroom >= 1 %) | 312 |
| population b meanEta | 0.545461 |
| requiredEta | 0.850000 |
| verdict | FAIL (etaPooled >= requiredEta && costRatio < 1) |
