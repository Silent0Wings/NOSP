# nosp_pred_eval (tree) -- dragon_res3_seed7_merged

Every predicted cost below is MEASURED (rebuild + ray trace of the model's own plane).

| metric | value |
|---|---|
| views | 6 |
| etaPooled (GATE) | -0.179992 |
| costRatio (GATE, < 1) | 1.013279 |
| oracleCostRatio | 0.926224 |
| meanEta | -0.205167 |
| medianEta | -0.275858 |
| p10Eta | -0.557867 |
| regressionCount (pred > SAH) | 5 |
| degenerateCount | 0 |
| sahParityMaxRelErr | 0.000000 |
| population b views (headroom >= 1 %) | 6 |
| population b meanEta | -0.205167 |
| requiredEta | 0.850000 |
| verdict | FAIL (etaPooled >= requiredEta && costRatio < 1) |
