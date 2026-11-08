# nosp_pred_eval (root) -- bunny_interleaved_seed1337_table

Every predicted cost below is MEASURED (rebuild + ray trace of the model's own plane).

| metric | value |
|---|---|
| views | 648 |
| etaPooled (GATE) | 0.424546 |
| costRatio (GATE, < 1) | 0.993737 |
| oracleCostRatio | 0.985248 |
| meanEta | -1.140120 |
| medianEta | 0.142700 |
| p10Eta | -2.004108 |
| regressionCount (pred > SAH) | 291 |
| degenerateCount | 0 |
| sahParityMaxRelErr | 0.000000 |
| population b views (headroom >= 1 %) | 330 |
| population b meanEta | 0.342572 |
| requiredEta | 0.850000 |
| verdict | FAIL (etaPooled >= requiredEta && costRatio < 1) |
