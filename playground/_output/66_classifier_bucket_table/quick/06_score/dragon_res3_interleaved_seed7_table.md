# nosp_pred_eval (root) -- dragon_res3_interleaved_seed7_table

Every predicted cost below is MEASURED (rebuild + ray trace of the model's own plane).

| metric | value |
|---|---|
| views | 18 |
| etaPooled (GATE) | -0.006489 |
| costRatio (GATE, < 1) | 1.000256 |
| oracleCostRatio | 0.960582 |
| meanEta | 0.086683 |
| medianEta | 0.000000 |
| p10Eta | -0.146754 |
| regressionCount (pred > SAH) | 3 |
| degenerateCount | 12 |
| sahParityMaxRelErr | 0.000000 |
| population b views (headroom >= 1 %) | 15 |
| population b meanEta | -0.095981 |
| requiredEta | 0.850000 |
| verdict | FAIL (etaPooled >= requiredEta && costRatio < 1) |
