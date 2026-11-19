# nosp_pred_eval (root) -- dragon_res3_interleaved_seed42_classifier

Every predicted cost below is MEASURED (rebuild + ray trace of the model's own plane).

| metric | value |
|---|---|
| views | 18 |
| etaPooled (GATE) | -1.451812 |
| costRatio (GATE, < 1) | 1.057227 |
| oracleCostRatio | 0.960582 |
| meanEta | -1.658270 |
| medianEta | -0.734075 |
| p10Eta | -6.137241 |
| regressionCount (pred > SAH) | 13 |
| degenerateCount | 0 |
| sahParityMaxRelErr | 0.000000 |
| population b views (headroom >= 1 %) | 15 |
| population b meanEta | -2.189924 |
| requiredEta | 0.850000 |
| verdict | FAIL (etaPooled >= requiredEta && costRatio < 1) |
