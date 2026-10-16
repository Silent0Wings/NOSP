# nosp_pred_eval (tree) -- cap_holdout label root only

Every predicted cost below is MEASURED (rebuild + ray trace of the model's own plane).

| metric | value |
|---|---|
| views | 150 |
| etaPooled (GATE) | 0.465001 |
| costRatio (GATE, < 1) | 0.989233 |
| oracleCostRatio | 0.976845 |
| meanEta | 0.494401 |
| medianEta | 0.488745 |
| p10Eta | 0.101852 |
| regressionCount (pred > SAH) | 5 |
| degenerateCount | 0 |
| sahParityMaxRelErr | 0.000000 |
| population b views (headroom >= 1 %) | 138 |
| population b meanEta | 0.453562 |
| requiredEta | 0.850000 |
| verdict | FAIL (etaPooled >= requiredEta && costRatio < 1) |
