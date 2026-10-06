# Headroom Audit

**Tool:** `nosp_headroom_audit` (backlog `headroom-ceiling-precheck`)

| Input | Value |
|---|---|
| dataset | `.ignore/benchmark_results/radius_sweep/shell_0.4x.nospds` |
| dataset SHA-256 | `b75e9c99bea6254142d0ff410402d36b792452c613ad8be562f32ae26dabece8` |
| records | 1000 (schema v2, CRC32 0xECC1B2AE) |
| scene source | file |
| mesh SHA-256 | `e4bfe098950c61c42190fefe8f23ad7b469da8d5d488c8f8e28a0e0b00c4c88c` |
| triangles | 4968 |
| command | `nosp_headroom_audit --dataset .ignore/benchmark_results/radius_sweep/shell_0.4x.nospds --out .ignore/benchmark_results/radius_sweep/shell_0.4x_audit --min-headroom-pct 1.000 --seed 1337` |

## Verdict: LEARNABLE

the per-view oracle beats SAH by 2.197% and the best constant cell by 2.270% (>= 1.000% threshold).

| | Value |
|---|---:|
| views | 1000 |
| threshold (min headroom) | 1.000 % |
| oracle gain vs SAH | 2.1971 % |
| oracle gain vs best constant cell (view-dependence index) | 2.2697 % |

## Baseline rows (C / C_SAH per view; 1.00000 = SAH; lower is better)

| row | n | non-finite | mean | median | P10 | P90 | <= SAH | <= 0.99 SAH |
|---|---:|---:|---:|---:|---:|---:|---:|---:|
| oracle (per-view best cell) | 1000 | 0 | 0.97803 | 0.98431 | 0.94424 | 0.99932 | 90.60 % | 65.50 % |
| best constant cell (Y, t=0.44) | 1000 | 0 | 1.00073 | 1.00000 | 0.99500 | 1.00852 | 50.00 % | 3.20 % |
| spatial median (X, t=0.50) | 1000 | 0 | 1.02287 | 1.02255 | 0.99430 | 1.05115 | 15.90 % | 7.20 % |
| random finite cell (seed 1337) | 1000 | 0 | 1.03170 | 1.03424 | 0.99929 | 1.06302 | 10.50 % | 4.90 % |

## Label diagnostics

| | Value |
|---|---:|
| cells finite on every view | 121 / 153 |
| near-tie views (2nd best within 1 %) | 92.10 % |
| rejected (+inf) cells, X / Y / Z | 17.65 % / 15.69 % / 29.41 % |
