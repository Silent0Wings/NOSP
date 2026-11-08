# nosp_pred_eval (tree) -- dragon_res4_seed1337_cand6

Every predicted cost below is MEASURED (rebuild + ray trace of the model's own plane).

| metric | value |
|---|---|
| views | 609 |
| etaPooled (GATE) | -0.052028 |
| costRatio (GATE, < 1) | 1.002291 |
| oracleCostRatio | 0.955975 |
| meanEta | -0.126215 |
| medianEta | -0.077414 |
| p10Eta | -0.796479 |
| regressionCount (pred > SAH) | 343 |
| degenerateCount | 0 |
| sahParityMaxRelErr | 0.000000 |
| population b views (headroom >= 1 %) | 609 |
| population b meanEta | -0.126215 |
| requiredEta | 0.850000 |
| verdict | FAIL (etaPooled >= requiredEta && costRatio < 1) |
