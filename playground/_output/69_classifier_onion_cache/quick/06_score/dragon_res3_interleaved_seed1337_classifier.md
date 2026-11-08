# nosp_pred_eval (root) -- dragon_res3_interleaved_seed1337_classifier

Every predicted cost below is MEASURED (rebuild + ray trace of the model's own plane).

| metric | value |
|---|---|
| views | 18 |
| etaPooled (GATE) | -0.609432 |
| costRatio (GATE, < 1) | 1.024023 |
| oracleCostRatio | 0.960582 |
| meanEta | -0.714075 |
| medianEta | 0.000000 |
| p10Eta | -3.668957 |
| regressionCount (pred > SAH) | 9 |
| degenerateCount | 2 |
| sahParityMaxRelErr | 0.000000 |
| population b views (headroom >= 1 %) | 15 |
| population b meanEta | -0.990224 |
| requiredEta | 0.850000 |
| verdict | FAIL (etaPooled >= requiredEta && costRatio < 1) |
