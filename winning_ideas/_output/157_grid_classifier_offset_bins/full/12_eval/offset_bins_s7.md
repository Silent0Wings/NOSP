# nosp_pred_eval (root) -- offset_bins_s7

Every predicted cost below is MEASURED (rebuild + ray trace of the model's own plane).

| metric | value |
|---|---|
| views | 600 |
| etaPooled (GATE) | 0.790001 |
| costRatio (GATE, < 1) | 0.990979 |
| oracleCostRatio | 0.988581 |
| meanEta | -0.860540 |
| medianEta | 0.104798 |
| p10Eta | -1.257271 |
| regressionCount (pred > SAH) | 287 |
| degenerateCount | 0 |
| sahParityMaxRelErr | 0.000000 |
| population b views (headroom >= 1 %) | 237 |
| population b meanEta | 0.532999 |
| requiredEta | 0.850000 |
| verdict | FAIL (etaPooled >= requiredEta && costRatio < 1) |
