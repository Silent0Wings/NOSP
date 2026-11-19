# nosp_pred_eval (tree) -- seed7_b1_k3

Every predicted cost below is MEASURED (rebuild + ray trace of the model's own plane).

| metric | value |
|---|---|
| views | 60 |
| etaPooled (GATE) | -0.415819 |
| costRatio (GATE, < 1) | 1.007779 |
| oracleCostRatio | 0.981292 |
| meanEta | -1.059235 |
| medianEta | -0.475763 |
| p10Eta | -1.826663 |
| regressionCount (pred > SAH) | 47 |
| degenerateCount | 0 |
| sahParityMaxRelErr | 0.000000 |
| population b views (headroom >= 1 %) | 51 |
| population b meanEta | -0.476162 |
| requiredEta | 0.850000 |
| verdict | FAIL (etaPooled >= requiredEta && costRatio < 1) |
