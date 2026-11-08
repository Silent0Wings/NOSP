# nosp_pred_eval (root) -- dragon_res4_interleaved_seed42_classifier

Every predicted cost below is MEASURED (rebuild + ray trace of the model's own plane).

| metric | value |
|---|---|
| views | 18 |
| etaPooled (GATE) | -0.506774 |
| costRatio (GATE, < 1) | 1.030811 |
| oracleCostRatio | 0.939202 |
| meanEta | -0.452010 |
| medianEta | -0.223284 |
| p10Eta | -1.955266 |
| regressionCount (pred > SAH) | 13 |
| degenerateCount | 0 |
| sahParityMaxRelErr | 0.000000 |
| population b views (headroom >= 1 %) | 15 |
| population b meanEta | -0.675746 |
| requiredEta | 0.850000 |
| verdict | FAIL (etaPooled >= requiredEta && costRatio < 1) |
