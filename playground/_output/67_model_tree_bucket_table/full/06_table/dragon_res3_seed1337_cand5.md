# nosp_pred_eval (tree) -- dragon_res3_seed1337_cand5

Every predicted cost below is MEASURED (rebuild + ray trace of the model's own plane).

| metric | value |
|---|---|
| views | 675 |
| etaPooled (GATE) | -0.233509 |
| costRatio (GATE, < 1) | 1.007439 |
| oracleCostRatio | 0.968143 |
| meanEta | -0.357384 |
| medianEta | -0.269077 |
| p10Eta | -1.163141 |
| regressionCount (pred > SAH) | 464 |
| degenerateCount | 0 |
| sahParityMaxRelErr | 0.000000 |
| population b views (headroom >= 1 %) | 667 |
| population b meanEta | -0.333515 |
| requiredEta | 0.850000 |
| verdict | FAIL (etaPooled >= requiredEta && costRatio < 1) |
