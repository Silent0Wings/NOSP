# nosp_pred_eval (tree) -- seed7_b1_k2

Every predicted cost below is MEASURED (rebuild + ray trace of the model's own plane).

| metric | value |
|---|---|
| views | 60 |
| etaPooled (GATE) | -0.492629 |
| costRatio (GATE, < 1) | 1.009216 |
| oracleCostRatio | 0.981292 |
| meanEta | -1.186262 |
| medianEta | -0.495863 |
| p10Eta | -2.148124 |
| regressionCount (pred > SAH) | 48 |
| degenerateCount | 0 |
| sahParityMaxRelErr | 0.000000 |
| population b views (headroom >= 1 %) | 51 |
| population b meanEta | -0.535549 |
| requiredEta | 0.850000 |
| verdict | FAIL (etaPooled >= requiredEta && costRatio < 1) |
