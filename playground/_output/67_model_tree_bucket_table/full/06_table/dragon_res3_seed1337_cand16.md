# nosp_pred_eval (tree) -- dragon_res3_seed1337_cand16

Every predicted cost below is MEASURED (rebuild + ray trace of the model's own plane).

| metric | value |
|---|---|
| views | 17 |
| etaPooled (GATE) | -0.942217 |
| costRatio (GATE, < 1) | 1.028485 |
| oracleCostRatio | 0.969768 |
| meanEta | -1.103032 |
| medianEta | -1.093388 |
| p10Eta | -1.901989 |
| regressionCount (pred > SAH) | 17 |
| degenerateCount | 0 |
| sahParityMaxRelErr | 0.000000 |
| population b views (headroom >= 1 %) | 17 |
| population b meanEta | -1.103032 |
| requiredEta | 0.850000 |
| verdict | FAIL (etaPooled >= requiredEta && costRatio < 1) |
