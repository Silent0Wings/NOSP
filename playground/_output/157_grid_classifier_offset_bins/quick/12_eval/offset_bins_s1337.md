# nosp_pred_eval (root) -- offset_bins_s1337

Every predicted cost below is MEASURED (rebuild + ray trace of the model's own plane).

| metric | value |
|---|---|
| views | 24 |
| etaPooled (GATE) | -0.145195 |
| costRatio (GATE, < 1) | 1.004177 |
| oracleCostRatio | 0.971229 |
| meanEta | -0.155011 |
| medianEta | -0.097436 |
| p10Eta | -1.605686 |
| regressionCount (pred > SAH) | 15 |
| degenerateCount | 0 |
| sahParityMaxRelErr | 0.000000 |
| population b views (headroom >= 1 %) | 19 |
| population b meanEta | -0.275382 |
| requiredEta | 0.850000 |
| verdict | FAIL (etaPooled >= requiredEta && costRatio < 1) |
