# nosp_pred_eval (root) -- cap_holdout seed=2024

Every predicted cost below is MEASURED (rebuild + ray trace of the model's own plane).

| metric | value |
|---|---|
| views | 30 |
| etaPooled (GATE) | -1.330412 |
| costRatio (GATE, < 1) | 1.026199 |
| oracleCostRatio | 0.980308 |
| meanEta | -1.206327 |
| medianEta | -0.542930 |
| p10Eta | -3.973711 |
| regressionCount (pred > SAH) | 21 |
| degenerateCount | 0 |
| sahParityMaxRelErr | 0.000000 |
| population b views (headroom >= 1 %) | 20 |
| population b meanEta | -0.454739 |
| requiredEta | 0.850000 |
| verdict | FAIL (etaPooled >= requiredEta && costRatio < 1) |
