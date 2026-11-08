# nosp_pred_eval (root) -- bunny_interleaved_seed42_table

Every predicted cost below is MEASURED (rebuild + ray trace of the model's own plane).

| metric | value |
|---|---|
| views | 648 |
| etaPooled (GATE) | 0.465253 |
| costRatio (GATE, < 1) | 0.993137 |
| oracleCostRatio | 0.985248 |
| meanEta | -0.901639 |
| medianEta | 0.161467 |
| p10Eta | -1.662337 |
| regressionCount (pred > SAH) | 282 |
| degenerateCount | 0 |
| sahParityMaxRelErr | 0.000000 |
| population b views (headroom >= 1 %) | 330 |
| population b meanEta | 0.368612 |
| requiredEta | 0.850000 |
| verdict | FAIL (etaPooled >= requiredEta && costRatio < 1) |
