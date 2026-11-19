# nosp_pred_eval (tree) -- seed42_b2_k3

Every predicted cost below is MEASURED (rebuild + ray trace of the model's own plane).

| metric | value |
|---|---|
| views | 60 |
| etaPooled (GATE) | -1.122027 |
| costRatio (GATE, < 1) | 1.020991 |
| oracleCostRatio | 0.981292 |
| meanEta | -2.418263 |
| medianEta | -1.032501 |
| p10Eta | -3.405946 |
| regressionCount (pred > SAH) | 54 |
| degenerateCount | 0 |
| sahParityMaxRelErr | 0.000000 |
| population b views (headroom >= 1 %) | 51 |
| population b meanEta | -1.224029 |
| requiredEta | 0.850000 |
| verdict | FAIL (etaPooled >= requiredEta && costRatio < 1) |
