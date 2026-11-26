# nosp_pred_eval (root) -- early_seed11 part 2

Every predicted cost below is MEASURED (rebuild + ray trace of the model's own plane).

| metric | value |
|---|---|
| views | 600 |
| etaPooled (GATE) | 0.852880 |
| costRatio (GATE, < 1) | 0.960923 |
| oracleCostRatio | 0.954182 |
| meanEta | -0.270060 |
| medianEta | 1.000000 |
| p10Eta | 0.067015 |
| regressionCount (pred > SAH) | 53 |
| degenerateCount | 0 |
| sahParityMaxRelErr | 0.000000 |
| population b views (headroom >= 1 %) | 261 |
| population b meanEta | 0.615371 |
| requiredEta | 0.850000 |
| verdict | PASS (etaPooled >= requiredEta && costRatio < 1) |
