# nosp_pred_eval (tree) -- dragon_res3_seed1337_cand14

Every predicted cost below is MEASURED (rebuild + ray trace of the model's own plane).

| metric | value |
|---|---|
| views | 32 |
| etaPooled (GATE) | 0.050888 |
| costRatio (GATE, < 1) | 0.998005 |
| oracleCostRatio | 0.960791 |
| meanEta | -0.062480 |
| medianEta | 0.148219 |
| p10Eta | -0.951062 |
| regressionCount (pred > SAH) | 15 |
| degenerateCount | 0 |
| sahParityMaxRelErr | 0.000000 |
| population b views (headroom >= 1 %) | 32 |
| population b meanEta | -0.062480 |
| requiredEta | 0.850000 |
| verdict | FAIL (etaPooled >= requiredEta && costRatio < 1) |
