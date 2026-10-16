# nosp_pred_eval (root) -- interleaved seed=2024

Every predicted cost below is MEASURED (rebuild + ray trace of the model's own plane).

| metric | value |
|---|---|
| views | 24 |
| etaPooled (GATE) | 0.027864 |
| costRatio (GATE, < 1) | 1.000180 |
| oracleCostRatio | 1.006471 |
| meanEta | 0.521456 |
| medianEta | 1.000000 |
| p10Eta | 0.000000 |
| regressionCount (pred > SAH) | 2 |
| degenerateCount | 21 |
| sahParityMaxRelErr | 0.000000 |
| population b views (headroom >= 1 %) | 9 |
| population b meanEta | -0.053896 |
| requiredEta | 0.850000 |
| verdict | FAIL (etaPooled >= requiredEta && costRatio < 1) |
