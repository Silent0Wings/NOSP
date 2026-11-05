# nosp_pred_eval (root) -- cap_holdout_42_planes

Every predicted cost below is MEASURED (rebuild + ray trace of the model's own plane).

| metric | value |
|---|---|
| views | 32 |
| etaPooled (GATE) | 0.174800 |
| costRatio (GATE, < 1) | 0.997451 |
| oracleCostRatio | 0.985417 |
| meanEta | -0.414766 |
| medianEta | -0.033098 |
| p10Eta | -1.230550 |
| regressionCount (pred > SAH) | 17 |
| degenerateCount | 0 |
| sahParityMaxRelErr | 0.000000 |
| population b views (headroom >= 1 %) | 20 |
| population b meanEta | 0.186415 |
| requiredEta | 0.850000 |
| verdict | FAIL (etaPooled >= requiredEta && costRatio < 1) |
