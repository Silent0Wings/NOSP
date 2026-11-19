# nosp_pred_eval (root) -- offset_bins_s2024

Every predicted cost below is MEASURED (rebuild + ray trace of the model's own plane).

| metric | value |
|---|---|
| views | 600 |
| etaPooled (GATE) | 0.801112 |
| costRatio (GATE, < 1) | 0.990852 |
| oracleCostRatio | 0.988581 |
| meanEta | -0.797818 |
| medianEta | 0.123572 |
| p10Eta | -1.278161 |
| regressionCount (pred > SAH) | 284 |
| degenerateCount | 0 |
| sahParityMaxRelErr | 0.000000 |
| population b views (headroom >= 1 %) | 237 |
| population b meanEta | 0.525825 |
| requiredEta | 0.850000 |
| verdict | FAIL (etaPooled >= requiredEta && costRatio < 1) |
