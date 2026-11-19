# nosp_pred_eval (root) -- dragon_res4_cap_holdout_constant

Every predicted cost below is MEASURED (rebuild + ray trace of the model's own plane).

| metric | value |
|---|---|
| views | 900 |
| etaPooled (GATE) | 0.758142 |
| costRatio (GATE, < 1) | 0.976179 |
| oracleCostRatio | 0.968580 |
| meanEta | 0.249665 |
| medianEta | 0.706886 |
| p10Eta | -0.133637 |
| regressionCount (pred > SAH) | 126 |
| degenerateCount | 0 |
| sahParityMaxRelErr | 0.000000 |
| population b views (headroom >= 1 %) | 715 |
| population b meanEta | 0.673780 |
| requiredEta | 0.850000 |
| verdict | FAIL (etaPooled >= requiredEta && costRatio < 1) |
