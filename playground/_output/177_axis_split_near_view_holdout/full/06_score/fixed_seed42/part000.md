# nosp_pred_eval (root) -- fixed_seed42 part 0

Every predicted cost below is MEASURED (rebuild + ray trace of the model's own plane).

| metric | value |
|---|---|
| views | 600 |
| etaPooled (GATE) | 0.795346 |
| costRatio (GATE, < 1) | 0.952314 |
| oracleCostRatio | 0.940043 |
| meanEta | -4.306833 |
| medianEta | 1.000000 |
| p10Eta | -0.597348 |
| regressionCount (pred > SAH) | 88 |
| degenerateCount | 0 |
| sahParityMaxRelErr | 0.000000 |
| population b views (headroom >= 1 %) | 312 |
| population b meanEta | 0.446435 |
| requiredEta | 0.850000 |
| verdict | FAIL (etaPooled >= requiredEta && costRatio < 1) |
