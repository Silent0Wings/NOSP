# nosp_pred_eval (tree) -- dragon_res4_seed1337_cand3

Every predicted cost below is MEASURED (rebuild + ray trace of the model's own plane).

| metric | value |
|---|---|
| views | 754 |
| etaPooled (GATE) | -0.033258 |
| costRatio (GATE, < 1) | 1.001427 |
| oracleCostRatio | 0.957101 |
| meanEta | -0.113889 |
| medianEta | -0.046205 |
| p10Eta | -0.834467 |
| regressionCount (pred > SAH) | 398 |
| degenerateCount | 0 |
| sahParityMaxRelErr | 0.000000 |
| population b views (headroom >= 1 %) | 753 |
| population b meanEta | -0.112856 |
| requiredEta | 0.850000 |
| verdict | FAIL (etaPooled >= requiredEta && costRatio < 1) |
