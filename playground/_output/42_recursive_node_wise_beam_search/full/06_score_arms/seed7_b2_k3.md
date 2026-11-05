# nosp_pred_eval (tree) -- seed7_b2_k3

Every predicted cost below is MEASURED (rebuild + ray trace of the model's own plane).

| metric | value |
|---|---|
| views | 60 |
| etaPooled (GATE) | -0.991598 |
| costRatio (GATE, < 1) | 1.018551 |
| oracleCostRatio | 0.981292 |
| meanEta | -2.120645 |
| medianEta | -0.982587 |
| p10Eta | -3.373672 |
| regressionCount (pred > SAH) | 53 |
| degenerateCount | 0 |
| sahParityMaxRelErr | 0.000000 |
| population b views (headroom >= 1 %) | 51 |
| population b meanEta | -1.076941 |
| requiredEta | 0.850000 |
| verdict | FAIL (etaPooled >= requiredEta && costRatio < 1) |
