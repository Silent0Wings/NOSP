# nosp_pred_eval (root) -- bunny_interleaved_seed42_table

Every predicted cost below is MEASURED (rebuild + ray trace of the model's own plane).

| metric | value |
|---|---|
| views | 18 |
| etaPooled (GATE) | -1.779902 |
| costRatio (GATE, < 1) | 1.062390 |
| oracleCostRatio | 0.964947 |
| meanEta | -2.079592 |
| medianEta | -0.656463 |
| p10Eta | -3.444217 |
| regressionCount (pred > SAH) | 12 |
| degenerateCount | 0 |
| sahParityMaxRelErr | 0.000000 |
| population b views (headroom >= 1 %) | 14 |
| population b meanEta | -1.168891 |
| requiredEta | 0.850000 |
| verdict | FAIL (etaPooled >= requiredEta && costRatio < 1) |
