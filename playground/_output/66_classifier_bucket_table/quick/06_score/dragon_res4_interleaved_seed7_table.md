# nosp_pred_eval (root) -- dragon_res4_interleaved_seed7_table

Every predicted cost below is MEASURED (rebuild + ray trace of the model's own plane).

| metric | value |
|---|---|
| views | 18 |
| etaPooled (GATE) | 0.088008 |
| costRatio (GATE, < 1) | 0.994649 |
| oracleCostRatio | 0.939202 |
| meanEta | 0.132356 |
| medianEta | 0.000000 |
| p10Eta | -0.082044 |
| regressionCount (pred > SAH) | 3 |
| degenerateCount | 12 |
| sahParityMaxRelErr | 0.000000 |
| population b views (headroom >= 1 %) | 15 |
| population b meanEta | -0.041173 |
| requiredEta | 0.850000 |
| verdict | FAIL (etaPooled >= requiredEta && costRatio < 1) |
