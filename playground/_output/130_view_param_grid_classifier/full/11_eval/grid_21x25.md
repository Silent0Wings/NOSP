# nosp_pred_eval (root) -- grid_21x25

Every predicted cost below is MEASURED (rebuild + ray trace of the model's own plane).

| metric | value |
|---|---|
| views | 600 |
| etaPooled (GATE) | 0.838403 |
| costRatio (GATE, < 1) | 0.990426 |
| oracleCostRatio | 0.988581 |
| meanEta | -0.890664 |
| medianEta | 0.110370 |
| p10Eta | -1.199506 |
| regressionCount (pred > SAH) | 287 |
| degenerateCount | 0 |
| sahParityMaxRelErr | 0.000000 |
| population b views (headroom >= 1 %) | 237 |
| population b meanEta | 0.503458 |
| requiredEta | 0.850000 |
| verdict | FAIL (etaPooled >= requiredEta && costRatio < 1) |
