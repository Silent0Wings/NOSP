# Operational layer benchmark (mock predictor, synthetic rho proxy)

| path | frames | skip rate | tier0 | tier1 | tier2 | spec dispatch | stalls | p50 ns | p99 ns |
|---|---|---|---|---|---|---|---|---|---|
| slow_orbit | 300 | 0.00% | 0 | 0 | 300 | 0 | 300 | 600 | 1100 |
| fast_flick | 300 | 0.00% | 0 | 0 | 300 | 0 | 300 | 500 | 800 |
| fly_through | 300 | 0.00% | 0 | 0 | 300 | 0 | 300 | 400 | 500 |
| subpixel_jitter | 300 | 99.67% | 299 | 0 | 1 | 0 | 1 | 500 | 900 |

frames=300 hz=0.5 infer_ms=10.00 stall_budget_ms=8.0
