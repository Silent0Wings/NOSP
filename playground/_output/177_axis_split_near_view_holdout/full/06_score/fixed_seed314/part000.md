# nosp_pred_eval (root) -- fixed_seed314 part 0

Every predicted cost below is MEASURED (rebuild + ray trace of the model's own plane).

| metric | value |
|---|---|
| views | 600 |
| etaPooled (GATE) | 0.856021 |
| costRatio (GATE, < 1) | 0.948676 |
| oracleCostRatio | 0.940043 |
| meanEta | -1.604824 |
| medianEta | 0.981381 |
| p10Eta | -0.003747 |
| regressionCount (pred > SAH) | 66 |
| degenerateCount | 0 |
| sahParityMaxRelErr | 0.000000 |
| population b views (headroom >= 1 %) | 312 |
| population b meanEta | 0.591529 |
| requiredEta | 0.850000 |
| verdict | PASS (etaPooled >= requiredEta && costRatio < 1) |
