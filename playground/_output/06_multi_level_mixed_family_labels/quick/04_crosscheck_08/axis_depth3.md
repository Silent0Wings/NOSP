# nosp_pred_eval (tree) -- axis-only label tree depth <= 3

Every predicted cost below is MEASURED (rebuild + ray trace of the model's own plane).

| metric | value |
|---|---|
| views | 40 |
| etaPooled (GATE) | 0.930599 |
| costRatio (GATE, < 1) | 0.924549 |
| oracleCostRatio | 0.918922 |
| meanEta | 0.889593 |
| medianEta | 0.961175 |
| p10Eta | 0.717320 |
| regressionCount (pred > SAH) | 1 |
| degenerateCount | 0 |
| sahParityMaxRelErr | 0.000000 |
| population b views (headroom >= 1 %) | 39 |
| population b meanEta | 0.938043 |
| requiredEta | 0.850000 |
| verdict | PASS (etaPooled >= requiredEta && costRatio < 1) |
