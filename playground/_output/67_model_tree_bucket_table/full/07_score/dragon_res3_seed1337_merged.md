# nosp_pred_eval (tree) -- dragon_res3_seed1337_merged

Every predicted cost below is MEASURED (rebuild + ray trace of the model's own plane).

| metric | value |
|---|---|
| views | 256 |
| etaPooled (GATE) | -0.055596 |
| costRatio (GATE, < 1) | 1.001671 |
| oracleCostRatio | 0.969950 |
| meanEta | -0.165741 |
| medianEta | -0.003093 |
| p10Eta | -0.883827 |
| regressionCount (pred > SAH) | 129 |
| degenerateCount | 0 |
| sahParityMaxRelErr | 0.000000 |
| population b views (headroom >= 1 %) | 252 |
| population b meanEta | -0.114874 |
| requiredEta | 0.850000 |
| verdict | FAIL (etaPooled >= requiredEta && costRatio < 1) |
