# nosp_pred_eval (root) -- lookup part 5

Every predicted cost below is MEASURED (rebuild + ray trace of the model's own plane).

| metric | value |
|---|---|
| views | 600 |
| etaPooled (GATE) | 0.905900 |
| costRatio (GATE, < 1) | 0.994386 |
| oracleCostRatio | 0.993803 |
| meanEta | 0.811331 |
| medianEta | 1.000000 |
| p10Eta | 0.000000 |
| regressionCount (pred > SAH) | 39 |
| degenerateCount | 0 |
| sahParityMaxRelErr | 0.000000 |
| population b views (headroom >= 1 %) | 139 |
| population b meanEta | 0.985612 |
| requiredEta | 0.850000 |
| verdict | PASS (etaPooled >= requiredEta && costRatio < 1) |
