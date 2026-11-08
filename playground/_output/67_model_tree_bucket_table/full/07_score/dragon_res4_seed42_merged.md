# nosp_pred_eval (tree) -- dragon_res4_seed42_merged

Every predicted cost below is MEASURED (rebuild + ray trace of the model's own plane).

| metric | value |
|---|---|
| views | 256 |
| etaPooled (GATE) | 0.310851 |
| costRatio (GATE, < 1) | 0.987117 |
| oracleCostRatio | 0.958555 |
| meanEta | 0.304390 |
| medianEta | 0.336089 |
| p10Eta | -0.183651 |
| regressionCount (pred > SAH) | 43 |
| degenerateCount | 0 |
| sahParityMaxRelErr | 0.000000 |
| population b views (headroom >= 1 %) | 256 |
| population b meanEta | 0.304390 |
| requiredEta | 0.850000 |
| verdict | FAIL (etaPooled >= requiredEta && costRatio < 1) |
