# nosp_pred_eval (tree) -- dragon_res3_seed1337_cand9

Every predicted cost below is MEASURED (rebuild + ray trace of the model's own plane).

| metric | value |
|---|---|
| views | 317 |
| etaPooled (GATE) | -0.270915 |
| costRatio (GATE, < 1) | 1.009092 |
| oracleCostRatio | 0.966440 |
| meanEta | -0.405861 |
| medianEta | -0.298300 |
| p10Eta | -1.103643 |
| regressionCount (pred > SAH) | 233 |
| degenerateCount | 0 |
| sahParityMaxRelErr | 0.000000 |
| population b views (headroom >= 1 %) | 312 |
| population b meanEta | -0.366150 |
| requiredEta | 0.850000 |
| verdict | FAIL (etaPooled >= requiredEta && costRatio < 1) |
