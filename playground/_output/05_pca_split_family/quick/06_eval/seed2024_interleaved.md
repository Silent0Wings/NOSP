# nosp_pred_eval (root) -- interleaved seed=2024

Every predicted cost below is MEASURED (rebuild + ray trace of the model's own plane).

| metric | value |
|---|---|
| views | 24 |
| etaPooled (GATE) | 2.797324 |
| costRatio (GATE, < 1) | 1.037607 |
| oracleCostRatio | 1.013444 |
| meanEta | -1.092289 |
| medianEta | 0.000000 |
| p10Eta | -1.531646 |
| regressionCount (pred > SAH) | 14 |
| degenerateCount | 0 |
| sahParityMaxRelErr | 0.000000 |
| population b views (headroom >= 1 %) | 10 |
| population b meanEta | -0.131512 |
| requiredEta | 0.850000 |
| verdict | FAIL (etaPooled >= requiredEta && costRatio < 1) |
