# nosp_pred_eval (root) -- bunny_interleaved_seed1337_table

Every predicted cost below is MEASURED (rebuild + ray trace of the model's own plane).

| metric | value |
|---|---|
| views | 18 |
| etaPooled (GATE) | -0.067253 |
| costRatio (GATE, < 1) | 1.002357 |
| oracleCostRatio | 0.964947 |
| meanEta | 0.148949 |
| medianEta | 0.000000 |
| p10Eta | -0.149558 |
| regressionCount (pred > SAH) | 3 |
| degenerateCount | 12 |
| sahParityMaxRelErr | 0.000000 |
| population b views (headroom >= 1 %) | 14 |
| population b meanEta | -0.022780 |
| requiredEta | 0.850000 |
| verdict | FAIL (etaPooled >= requiredEta && costRatio < 1) |
