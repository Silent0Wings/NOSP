# Headroom Audit

**Tool:** `nosp_headroom_audit` (backlog `headroom-ceiling-precheck`)

| Input | Value |
|---|---|
| dataset | `.ignore/benchmark_results/radius_sweep/shell_4.0x.nospds` |
| dataset SHA-256 | `c68a5a6666fa9c078576eaa5998e52f4117df87dc60b7495d622f3c8e73411ed` |
| records | 1000 (schema v2, CRC32 0xF5DFA8AE) |
| scene source | file |
| mesh SHA-256 | `e4bfe098950c61c42190fefe8f23ad7b469da8d5d488c8f8e28a0e0b00c4c88c` |
| triangles | 4968 |
| command | `nosp_headroom_audit --dataset .ignore/benchmark_results/radius_sweep/shell_4.0x.nospds --out .ignore/benchmark_results/radius_sweep/shell_4.0x_audit --min-headroom-pct 1.000 --seed 1337` |

## Verdict: LEARNABLE

the per-view oracle beats SAH by 1.569% and the best constant cell by 1.579% (>= 1.000% threshold).

| | Value |
|---|---:|
| views | 1000 |
| threshold (min headroom) | 1.000 % |
| oracle gain vs SAH | 1.5686 % |
| oracle gain vs best constant cell (view-dependence index) | 1.5792 % |

## Baseline rows (C / C_SAH per view; 1.00000 = SAH; lower is better)

| row | n | non-finite | mean | median | P10 | P90 | <= SAH | <= 0.99 SAH |
|---|---:|---:|---:|---:|---:|---:|---:|---:|
| oracle (per-view best cell) | 1000 | 0 | 0.98431 | 0.98624 | 0.96932 | 0.99792 | 95.40 % | 65.40 % |
| best constant cell (Y, t=0.44) | 1000 | 0 | 1.00011 | 0.99984 | 0.99381 | 1.00695 | 51.50 % | 1.90 % |
| spatial median (X, t=0.50) | 1000 | 0 | 1.01046 | 1.00988 | 0.99135 | 1.03092 | 25.10 % | 8.00 % |
| random finite cell (seed 1337) | 1000 | 0 | 1.01263 | 1.01268 | 0.99209 | 1.03480 | 22.40 % | 7.10 % |

## Label diagnostics

| | Value |
|---|---:|
| cells finite on every view | 121 / 153 |
| near-tie views (2nd best within 1 %) | 96.60 % |
| rejected (+inf) cells, X / Y / Z | 17.65 % / 15.69 % / 29.41 % |
