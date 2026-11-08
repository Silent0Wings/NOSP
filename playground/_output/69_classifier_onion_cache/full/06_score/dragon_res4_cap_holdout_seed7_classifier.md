# nosp_pred_eval (root) -- dragon_res4_cap_holdout_seed7_classifier

Every predicted cost below is MEASURED (rebuild + ray trace of the model's own plane).

| metric | value |
|---|---|
| views | 900 |
| etaPooled (GATE) | 0.886325 |
| costRatio (GATE, < 1) | 0.972152 |
| oracleCostRatio | 0.968580 |
| meanEta | 0.507686 |
| medianEta | 0.826124 |
| p10Eta | -0.007297 |
| regressionCount (pred > SAH) | 108 |
| degenerateCount | 0 |
| sahParityMaxRelErr | 0.000000 |
| population b views (headroom >= 1 %) | 715 |
| population b meanEta | 0.734421 |
| requiredEta | 0.850000 |
| verdict | PASS (etaPooled >= requiredEta && costRatio < 1) |
