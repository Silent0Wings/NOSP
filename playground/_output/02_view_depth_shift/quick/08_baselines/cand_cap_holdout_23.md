# nosp_pred_eval (root)

Every predicted cost below is MEASURED (rebuild + ray trace of the model's own plane).

| metric | value |
|---|---|
| views | 168 |
| etaPooled (GATE) | 3.331739 |
| costRatio (GATE, < 1) | 1.068222 |
| oracleCostRatio | 1.020476 |
| meanEta | -1.028719 |
| medianEta | 0.000000 |
| p10Eta | -1.131728 |
| regressionCount (pred > SAH) | 134 |
| degenerateCount | 7 |
| sahParityMaxRelErr | 0.000000 |
| population b views (headroom >= 1 %) | 41 |
| population b meanEta | -0.542837 |
| requiredEta | 0.850000 |
| verdict | FAIL (etaPooled >= requiredEta && costRatio < 1) |
