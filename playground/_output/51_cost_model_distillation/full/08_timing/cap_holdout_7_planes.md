# nosp_pred_eval (root) -- cap_holdout_7_planes

Every predicted cost below is MEASURED (rebuild + ray trace of the model's own plane).

| metric | value |
|---|---|
| views | 32 |
| etaPooled (GATE) | -0.088840 |
| costRatio (GATE, < 1) | 1.001296 |
| oracleCostRatio | 0.985417 |
| meanEta | -1.071379 |
| medianEta | -0.095486 |
| p10Eta | -0.932164 |
| regressionCount (pred > SAH) | 18 |
| degenerateCount | 0 |
| sahParityMaxRelErr | 0.000000 |
| population b views (headroom >= 1 %) | 20 |
| population b meanEta | -0.006736 |
| requiredEta | 0.850000 |
| verdict | FAIL (etaPooled >= requiredEta && costRatio < 1) |
