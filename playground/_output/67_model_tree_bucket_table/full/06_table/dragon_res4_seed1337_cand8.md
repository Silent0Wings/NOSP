# nosp_pred_eval (tree) -- dragon_res4_seed1337_cand8

Every predicted cost below is MEASURED (rebuild + ray trace of the model's own plane).

| metric | value |
|---|---|
| views | 371 |
| etaPooled (GATE) | -0.024173 |
| costRatio (GATE, < 1) | 1.001089 |
| oracleCostRatio | 0.954961 |
| meanEta | -0.090420 |
| medianEta | -0.031793 |
| p10Eta | -0.642122 |
| regressionCount (pred > SAH) | 203 |
| degenerateCount | 0 |
| sahParityMaxRelErr | 0.000000 |
| population b views (headroom >= 1 %) | 371 |
| population b meanEta | -0.090420 |
| requiredEta | 0.850000 |
| verdict | FAIL (etaPooled >= requiredEta && costRatio < 1) |
