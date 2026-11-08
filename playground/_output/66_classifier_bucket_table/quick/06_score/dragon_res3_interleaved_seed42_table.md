# nosp_pred_eval (root) -- dragon_res3_interleaved_seed42_table

Every predicted cost below is MEASURED (rebuild + ray trace of the model's own plane).

| metric | value |
|---|---|
| views | 18 |
| etaPooled (GATE) | -0.815002 |
| costRatio (GATE, < 1) | 1.032126 |
| oracleCostRatio | 0.960582 |
| meanEta | -0.841093 |
| medianEta | -0.734075 |
| p10Eta | -2.380078 |
| regressionCount (pred > SAH) | 14 |
| degenerateCount | 0 |
| sahParityMaxRelErr | 0.000000 |
| population b views (headroom >= 1 %) | 15 |
| population b meanEta | -1.209312 |
| requiredEta | 0.850000 |
| verdict | FAIL (etaPooled >= requiredEta && costRatio < 1) |
