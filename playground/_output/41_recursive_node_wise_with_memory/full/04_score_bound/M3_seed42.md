# nosp_pred_eval (tree) -- M3_seed42

Every predicted cost below is MEASURED (rebuild + ray trace of the model's own plane).

| metric | value |
|---|---|
| views | 60 |
| etaPooled (GATE) | -1.353356 |
| costRatio (GATE, < 1) | 1.025319 |
| oracleCostRatio | 0.981292 |
| meanEta | -2.740416 |
| medianEta | -1.467464 |
| p10Eta | -4.069212 |
| regressionCount (pred > SAH) | 58 |
| degenerateCount | 0 |
| sahParityMaxRelErr | 0.000000 |
| population b views (headroom >= 1 %) | 51 |
| population b meanEta | -1.392990 |
| requiredEta | 0.850000 |
| verdict | FAIL (etaPooled >= requiredEta && costRatio < 1) |
