# nosp_pred_eval (tree) -- dragon_res3_seed1337_model

Every predicted cost below is MEASURED (rebuild + ray trace of the model's own plane).

| metric | value |
|---|---|
| views | 256 |
| etaPooled (GATE) | -0.288726 |
| costRatio (GATE, < 1) | 1.008676 |
| oracleCostRatio | 0.969950 |
| meanEta | -0.439835 |
| medianEta | -0.330076 |
| p10Eta | -1.227422 |
| regressionCount (pred > SAH) | 182 |
| degenerateCount | 0 |
| sahParityMaxRelErr | 0.000000 |
| population b views (headroom >= 1 %) | 252 |
| population b meanEta | -0.382458 |
| requiredEta | 0.850000 |
| verdict | FAIL (etaPooled >= requiredEta && costRatio < 1) |
