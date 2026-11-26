# nosp_pred_eval (root) -- fixed_seed11 part 0

Every predicted cost below is MEASURED (rebuild + ray trace of the model's own plane).

| metric | value |
|---|---|
| views | 600 |
| etaPooled (GATE) | 0.814531 |
| costRatio (GATE, < 1) | 0.951163 |
| oracleCostRatio | 0.940043 |
| meanEta | -3.699806 |
| medianEta | 0.969402 |
| p10Eta | 0.000000 |
| regressionCount (pred > SAH) | 65 |
| degenerateCount | 0 |
| sahParityMaxRelErr | 0.000000 |
| population b views (headroom >= 1 %) | 312 |
| population b meanEta | 0.423542 |
| requiredEta | 0.850000 |
| verdict | FAIL (etaPooled >= requiredEta && costRatio < 1) |
