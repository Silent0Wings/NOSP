# nosp_pred_eval (root) -- early_seed99 part 1

Every predicted cost below is MEASURED (rebuild + ray trace of the model's own plane).

| metric | value |
|---|---|
| views | 600 |
| etaPooled (GATE) | 0.719304 |
| costRatio (GATE, < 1) | 0.969380 |
| oracleCostRatio | 0.957432 |
| meanEta | -3.757355 |
| medianEta | 0.445589 |
| p10Eta | -1.205795 |
| regressionCount (pred > SAH) | 103 |
| degenerateCount | 0 |
| sahParityMaxRelErr | 0.000000 |
| population b views (headroom >= 1 %) | 183 |
| population b meanEta | 0.632946 |
| requiredEta | 0.850000 |
| verdict | FAIL (etaPooled >= requiredEta && costRatio < 1) |
