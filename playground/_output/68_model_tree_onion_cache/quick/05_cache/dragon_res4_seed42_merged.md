# nosp_pred_eval (tree) -- dragon_res4_seed42_merged

Every predicted cost below is MEASURED (rebuild + ray trace of the model's own plane).

| metric | value |
|---|---|
| views | 6 |
| etaPooled (GATE) | 0.154170 |
| costRatio (GATE, < 1) | 0.990272 |
| oracleCostRatio | 0.936901 |
| meanEta | 0.158995 |
| medianEta | 0.245048 |
| p10Eta | -0.306274 |
| regressionCount (pred > SAH) | 2 |
| degenerateCount | 0 |
| sahParityMaxRelErr | 0.000000 |
| population b views (headroom >= 1 %) | 6 |
| population b meanEta | 0.158995 |
| requiredEta | 0.850000 |
| verdict | FAIL (etaPooled >= requiredEta && costRatio < 1) |
