# nosp_pred_eval (tree) -- seed1337_tree20

Every predicted cost below is MEASURED (rebuild + ray trace of the model's own plane).

| metric | value |
|---|---|
| views | 60 |
| etaPooled (GATE) | -3.547763 |
| costRatio (GATE, < 1) | 1.066373 |
| oracleCostRatio | 0.981292 |
| meanEta | -7.334719 |
| medianEta | -3.336790 |
| p10Eta | -11.265131 |
| regressionCount (pred > SAH) | 60 |
| degenerateCount | 0 |
| sahParityMaxRelErr | 0.000000 |
| population b views (headroom >= 1 %) | 51 |
| population b meanEta | -3.655891 |
| requiredEta | 0.850000 |
| verdict | FAIL (etaPooled >= requiredEta && costRatio < 1) |
