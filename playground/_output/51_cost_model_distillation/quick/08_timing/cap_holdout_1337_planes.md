# nosp_pred_eval (root) -- cap_holdout_1337_planes

Every predicted cost below is MEASURED (rebuild + ray trace of the model's own plane).

| metric | value |
|---|---|
| views | 4 |
| etaPooled (GATE) | -1.268851 |
| costRatio (GATE, < 1) | 1.037528 |
| oracleCostRatio | 0.970424 |
| meanEta | -0.931984 |
| medianEta | -0.474186 |
| p10Eta | -2.258792 |
| regressionCount (pred > SAH) | 3 |
| degenerateCount | 0 |
| sahParityMaxRelErr | 0.000000 |
| population b views (headroom >= 1 %) | 4 |
| population b meanEta | -0.931984 |
| requiredEta | 0.850000 |
| verdict | FAIL (etaPooled >= requiredEta && costRatio < 1) |
