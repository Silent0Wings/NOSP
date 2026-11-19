# nosp_pred_eval (tree) -- dragon_res3_seed1337_cal1

Every predicted cost below is MEASURED (rebuild + ray trace of the model's own plane).

| metric | value |
|---|---|
| views | 115 |
| etaPooled (GATE) | -0.208321 |
| costRatio (GATE, < 1) | 1.006586 |
| oracleCostRatio | 0.968384 |
| meanEta | -0.296880 |
| medianEta | -0.185227 |
| p10Eta | -1.158646 |
| regressionCount (pred > SAH) | 76 |
| degenerateCount | 0 |
| sahParityMaxRelErr | 0.000000 |
| population b views (headroom >= 1 %) | 115 |
| population b meanEta | -0.296880 |
| requiredEta | 0.850000 |
| verdict | FAIL (etaPooled >= requiredEta && costRatio < 1) |
