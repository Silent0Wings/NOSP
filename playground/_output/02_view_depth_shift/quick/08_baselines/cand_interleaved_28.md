# nosp_pred_eval (root)

Every predicted cost below is MEASURED (rebuild + ray trace of the model's own plane).

| metric | value |
|---|---|
| views | 192 |
| etaPooled (GATE) | 3.180247 |
| costRatio (GATE, < 1) | 1.060889 |
| oracleCostRatio | 1.019146 |
| meanEta | -0.691507 |
| medianEta | 0.000000 |
| p10Eta | -1.492335 |
| regressionCount (pred > SAH) | 106 |
| degenerateCount | 77 |
| sahParityMaxRelErr | 0.000000 |
| population b views (headroom >= 1 %) | 47 |
| population b meanEta | -0.784225 |
| requiredEta | 0.850000 |
| verdict | FAIL (etaPooled >= requiredEta && costRatio < 1) |
