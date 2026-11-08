# nosp_pred_eval (root) -- dragon_res4_interleaved_seed42_table

Every predicted cost below is MEASURED (rebuild + ray trace of the model's own plane).

| metric | value |
|---|---|
| views | 18 |
| etaPooled (GATE) | -0.779868 |
| costRatio (GATE, < 1) | 1.047414 |
| oracleCostRatio | 0.939202 |
| meanEta | -0.848133 |
| medianEta | -0.607064 |
| p10Eta | -2.067631 |
| regressionCount (pred > SAH) | 15 |
| degenerateCount | 0 |
| sahParityMaxRelErr | 0.000000 |
| population b views (headroom >= 1 %) | 15 |
| population b meanEta | -1.151092 |
| requiredEta | 0.850000 |
| verdict | FAIL (etaPooled >= requiredEta && costRatio < 1) |
