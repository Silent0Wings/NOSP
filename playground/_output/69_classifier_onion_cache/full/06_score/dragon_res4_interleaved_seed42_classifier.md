# nosp_pred_eval (root) -- dragon_res4_interleaved_seed42_classifier

Every predicted cost below is MEASURED (rebuild + ray trace of the model's own plane).

| metric | value |
|---|---|
| views | 600 |
| etaPooled (GATE) | 0.893243 |
| costRatio (GATE, < 1) | 0.967977 |
| oracleCostRatio | 0.964149 |
| meanEta | 0.610655 |
| medianEta | 0.823532 |
| p10Eta | -0.019862 |
| regressionCount (pred > SAH) | 66 |
| degenerateCount | 0 |
| sahParityMaxRelErr | 0.000000 |
| population b views (headroom >= 1 %) | 536 |
| population b meanEta | 0.720879 |
| requiredEta | 0.850000 |
| verdict | PASS (etaPooled >= requiredEta && costRatio < 1) |
