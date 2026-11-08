# nosp_pred_eval (root) -- dragon_res4_interleaved_seed7_classifier

Every predicted cost below is MEASURED (rebuild + ray trace of the model's own plane).

| metric | value |
|---|---|
| views | 18 |
| etaPooled (GATE) | -0.089352 |
| costRatio (GATE, < 1) | 1.005432 |
| oracleCostRatio | 0.939202 |
| meanEta | 0.091926 |
| medianEta | 0.000000 |
| p10Eta | -0.319670 |
| regressionCount (pred > SAH) | 3 |
| degenerateCount | 12 |
| sahParityMaxRelErr | 0.000000 |
| population b views (headroom >= 1 %) | 15 |
| population b meanEta | -0.089689 |
| requiredEta | 0.850000 |
| verdict | FAIL (etaPooled >= requiredEta && costRatio < 1) |
