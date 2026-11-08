# nosp_pred_eval (tree) -- dragon_res4_seed42_merged

Every predicted cost below is MEASURED (rebuild + ray trace of the model's own plane).

| metric | value |
|---|---|
| views | 256 |
| etaPooled (GATE) | 0.075630 |
| costRatio (GATE, < 1) | 0.996866 |
| oracleCostRatio | 0.958555 |
| meanEta | 0.056668 |
| medianEta | 0.077555 |
| p10Eta | -0.491560 |
| regressionCount (pred > SAH) | 96 |
| degenerateCount | 0 |
| sahParityMaxRelErr | 0.000000 |
| population b views (headroom >= 1 %) | 256 |
| population b meanEta | 0.056668 |
| requiredEta | 0.850000 |
| verdict | FAIL (etaPooled >= requiredEta && costRatio < 1) |
