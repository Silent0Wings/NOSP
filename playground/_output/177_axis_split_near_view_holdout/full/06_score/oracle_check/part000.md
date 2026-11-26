# nosp_pred_eval (root) -- oracle_check part 0

Every predicted cost below is MEASURED (rebuild + ray trace of the model's own plane).

| metric | value |
|---|---|
| views | 123 |
| etaPooled (GATE) | 1.000000 |
| costRatio (GATE, < 1) | 0.965023 |
| oracleCostRatio | 0.965023 |
| meanEta | 1.000000 |
| medianEta | 1.000000 |
| p10Eta | 1.000000 |
| regressionCount (pred > SAH) | 0 |
| degenerateCount | 0 |
| sahParityMaxRelErr | 0.000000 |
| population b views (headroom >= 1 %) | 40 |
| population b meanEta | 1.000000 |
| requiredEta | 0.850000 |
| verdict | PASS (etaPooled >= requiredEta && costRatio < 1) |
