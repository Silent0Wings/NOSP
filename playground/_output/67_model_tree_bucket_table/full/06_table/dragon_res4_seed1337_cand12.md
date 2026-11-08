# nosp_pred_eval (tree) -- dragon_res4_seed1337_cand12

Every predicted cost below is MEASURED (rebuild + ray trace of the model's own plane).

| metric | value |
|---|---|
| views | 182 |
| etaPooled (GATE) | -0.058791 |
| costRatio (GATE, < 1) | 1.002757 |
| oracleCostRatio | 0.953106 |
| meanEta | -0.115215 |
| medianEta | -0.070449 |
| p10Eta | -0.662968 |
| regressionCount (pred > SAH) | 103 |
| degenerateCount | 0 |
| sahParityMaxRelErr | 0.000000 |
| population b views (headroom >= 1 %) | 182 |
| population b meanEta | -0.115215 |
| requiredEta | 0.850000 |
| verdict | FAIL (etaPooled >= requiredEta && costRatio < 1) |
