# nosp_pred_eval (tree) -- seed7_curriculum

Every predicted cost below is MEASURED (rebuild + ray trace of the model's own plane).

| metric | value |
|---|---|
| views | 60 |
| etaPooled (GATE) | -0.975595 |
| costRatio (GATE, < 1) | 1.018252 |
| oracleCostRatio | 0.981292 |
| meanEta | -1.797006 |
| medianEta | -1.168865 |
| p10Eta | -3.627480 |
| regressionCount (pred > SAH) | 58 |
| degenerateCount | 0 |
| sahParityMaxRelErr | 0.000000 |
| population b views (headroom >= 1 %) | 51 |
| population b meanEta | -1.014432 |
| requiredEta | 0.850000 |
| verdict | FAIL (etaPooled >= requiredEta && costRatio < 1) |
