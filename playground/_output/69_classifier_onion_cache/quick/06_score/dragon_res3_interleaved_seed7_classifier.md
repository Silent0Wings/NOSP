# nosp_pred_eval (root) -- dragon_res3_interleaved_seed7_classifier

Every predicted cost below is MEASURED (rebuild + ray trace of the model's own plane).

| metric | value |
|---|---|
| views | 18 |
| etaPooled (GATE) | -0.138313 |
| costRatio (GATE, < 1) | 1.005452 |
| oracleCostRatio | 0.960582 |
| meanEta | -0.074640 |
| medianEta | 0.000000 |
| p10Eta | -1.405135 |
| regressionCount (pred > SAH) | 3 |
| degenerateCount | 11 |
| sahParityMaxRelErr | 0.000000 |
| population b views (headroom >= 1 %) | 15 |
| population b meanEta | -0.289568 |
| requiredEta | 0.850000 |
| verdict | FAIL (etaPooled >= requiredEta && costRatio < 1) |
