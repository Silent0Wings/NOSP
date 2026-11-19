# nosp_pred_eval (tree) -- bunny_seed7_merged

Every predicted cost below is MEASURED (rebuild + ray trace of the model's own plane).

| metric | value |
|---|---|
| views | 6 |
| etaPooled (GATE) | -0.062044 |
| costRatio (GATE, < 1) | 1.004538 |
| oracleCostRatio | 0.926855 |
| meanEta | -0.251206 |
| medianEta | -0.072011 |
| p10Eta | -0.852544 |
| regressionCount (pred > SAH) | 4 |
| degenerateCount | 0 |
| sahParityMaxRelErr | 0.000000 |
| population b views (headroom >= 1 %) | 6 |
| population b meanEta | -0.251206 |
| requiredEta | 0.850000 |
| verdict | FAIL (etaPooled >= requiredEta && costRatio < 1) |
