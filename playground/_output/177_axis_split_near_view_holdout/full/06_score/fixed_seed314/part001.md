# nosp_pred_eval (root) -- fixed_seed314 part 1

Every predicted cost below is MEASURED (rebuild + ray trace of the model's own plane).

| metric | value |
|---|---|
| views | 600 |
| etaPooled (GATE) | 0.887110 |
| costRatio (GATE, < 1) | 0.965104 |
| oracleCostRatio | 0.960663 |
| meanEta | -1.081813 |
| medianEta | 1.000000 |
| p10Eta | 0.000000 |
| regressionCount (pred > SAH) | 76 |
| degenerateCount | 0 |
| sahParityMaxRelErr | 0.000000 |
| population b views (headroom >= 1 %) | 275 |
| population b meanEta | 0.875194 |
| requiredEta | 0.850000 |
| verdict | PASS (etaPooled >= requiredEta && costRatio < 1) |
