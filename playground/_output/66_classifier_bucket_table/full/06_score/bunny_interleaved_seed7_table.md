# nosp_pred_eval (root) -- bunny_interleaved_seed7_table

Every predicted cost below is MEASURED (rebuild + ray trace of the model's own plane).

| metric | value |
|---|---|
| views | 648 |
| etaPooled (GATE) | 0.427594 |
| costRatio (GATE, < 1) | 0.993692 |
| oracleCostRatio | 0.985248 |
| meanEta | -1.087244 |
| medianEta | 0.155726 |
| p10Eta | -1.662337 |
| regressionCount (pred > SAH) | 285 |
| degenerateCount | 0 |
| sahParityMaxRelErr | 0.000000 |
| population b views (headroom >= 1 %) | 330 |
| population b meanEta | 0.331811 |
| requiredEta | 0.850000 |
| verdict | FAIL (etaPooled >= requiredEta && costRatio < 1) |
