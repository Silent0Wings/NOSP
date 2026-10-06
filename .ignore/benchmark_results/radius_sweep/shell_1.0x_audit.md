# Headroom Audit

**Tool:** `nosp_headroom_audit` (backlog `headroom-ceiling-precheck`)

| Input | Value |
|---|---|
| dataset | `.ignore/benchmark_results/radius_sweep/shell_1.0x.nospds` |
| dataset SHA-256 | `62cf424a341e0bfb2d1fc6f088726ea0de30dcc7fb054fb4ca62a1b92a48b2be` |
| records | 1000 (schema v2, CRC32 0x64C1D673) |
| scene source | file |
| mesh SHA-256 | `e4bfe098950c61c42190fefe8f23ad7b469da8d5d488c8f8e28a0e0b00c4c88c` |
| triangles | 4968 |
| command | `nosp_headroom_audit --dataset .ignore/benchmark_results/radius_sweep/shell_1.0x.nospds --out .ignore/benchmark_results/radius_sweep/shell_1.0x_audit --min-headroom-pct 1.000 --seed 1337` |

## Verdict: NOTHING TO LEARN

the per-view oracle beats SAH by only 0.679% (< 1.000% threshold).

| | Value |
|---|---:|
| views | 1000 |
| threshold (min headroom) | 1.000 % |
| oracle gain vs SAH | 0.6787 % |
| oracle gain vs best constant cell (view-dependence index) | 0.6890 % |

## Baseline rows (C / C_SAH per view; 1.00000 = SAH; lower is better)

| row | n | non-finite | mean | median | P10 | P90 | <= SAH | <= 0.99 SAH |
|---|---:|---:|---:|---:|---:|---:|---:|---:|
| oracle (per-view best cell) | 1000 | 0 | 0.99321 | 0.99442 | 0.98369 | 1.00068 | 87.30 % | 28.40 % |
| best constant cell (Y, t=0.44) | 1000 | 0 | 1.00010 | 0.99995 | 0.99583 | 1.00486 | 50.60 % | 0.20 % |
| spatial median (X, t=0.50) | 1000 | 0 | 1.02947 | 1.02799 | 1.01192 | 1.05161 | 0.70 % | 0.00 % |
| random finite cell (seed 1337) | 1000 | 0 | 1.03336 | 1.03057 | 1.00549 | 1.06361 | 4.70 % | 0.80 % |

## Label diagnostics

| | Value |
|---|---:|
| cells finite on every view | 121 / 153 |
| near-tie views (2nd best within 1 %) | 98.90 % |
| rejected (+inf) cells, X / Y / Z | 17.65 % / 15.69 % / 29.41 % |
