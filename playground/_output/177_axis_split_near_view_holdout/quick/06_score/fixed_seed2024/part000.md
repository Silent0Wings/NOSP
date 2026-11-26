# nosp_pred_eval (root) -- fixed_seed2024 part 0

Every predicted cost below is MEASURED (rebuild + ray trace of the model's own plane).

| metric | value |
|---|---|
| views | 600 |
| etaPooled (GATE) | -0.726676 |
| costRatio (GATE, < 1) | 1.041582 |
| oracleCostRatio | 0.942778 |
| meanEta | -4.660885 |
| medianEta | -0.375000 |
| p10Eta | -9.689978 |
| regressionCount (pred > SAH) | 456 |
| degenerateCount | 0 |
| sahParityMaxRelErr | 0.000000 |
| population b views (headroom >= 1 %) | 365 |
| population b meanEta | -1.156929 |
| requiredEta | 0.850000 |
| verdict | FAIL (etaPooled >= requiredEta && costRatio < 1) |
