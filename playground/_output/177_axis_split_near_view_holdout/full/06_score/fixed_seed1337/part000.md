# nosp_pred_eval (root) -- fixed_seed1337 part 0

Every predicted cost below is MEASURED (rebuild + ray trace of the model's own plane).

| metric | value |
|---|---|
| views | 600 |
| etaPooled (GATE) | 0.814748 |
| costRatio (GATE, < 1) | 0.951150 |
| oracleCostRatio | 0.940043 |
| meanEta | -3.352350 |
| medianEta | 1.000000 |
| p10Eta | -0.197967 |
| regressionCount (pred > SAH) | 73 |
| degenerateCount | 0 |
| sahParityMaxRelErr | 0.000000 |
| population b views (headroom >= 1 %) | 312 |
| population b meanEta | 0.525380 |
| requiredEta | 0.850000 |
| verdict | FAIL (etaPooled >= requiredEta && costRatio < 1) |
