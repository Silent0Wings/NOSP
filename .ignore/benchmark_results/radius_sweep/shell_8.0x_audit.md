# Headroom Audit

**Tool:** `nosp_headroom_audit` (backlog `headroom-ceiling-precheck`)

| Input | Value |
|---|---|
| dataset | `.ignore/benchmark_results/radius_sweep/shell_8.0x.nospds` |
| dataset SHA-256 | `ed0f9fc592c339cfa2c30929c39b252766ebabc45c47907a7cda7d22b1954c8d` |
| records | 1000 (schema v2, CRC32 0x16014665) |
| scene source | file |
| mesh SHA-256 | `e4bfe098950c61c42190fefe8f23ad7b469da8d5d488c8f8e28a0e0b00c4c88c` |
| triangles | 4968 |
| command | `nosp_headroom_audit --dataset .ignore/benchmark_results/radius_sweep/shell_8.0x.nospds --out .ignore/benchmark_results/radius_sweep/shell_8.0x_audit --min-headroom-pct 1.000 --seed 1337` |

## Verdict: LEARNABLE

the per-view oracle beats SAH by 1.080% and the best constant cell by 1.068% (>= 1.000% threshold).

| | Value |
|---|---:|
| views | 1000 |
| threshold (min headroom) | 1.000 % |
| oracle gain vs SAH | 1.0804 % |
| oracle gain vs best constant cell (view-dependence index) | 1.0684 % |

## Baseline rows (C / C_SAH per view; 1.00000 = SAH; lower is better)

| row | n | non-finite | mean | median | P10 | P90 | <= SAH | <= 0.99 SAH |
|---|---:|---:|---:|---:|---:|---:|---:|---:|
| oracle (per-view best cell) | 1000 | 0 | 0.98920 | 0.98982 | 0.98079 | 0.99674 | 98.60 % | 51.70 % |
| best constant cell (Y, t=0.44) | 1000 | 0 | 0.99988 | 0.99991 | 0.99625 | 1.00345 | 53.10 % | 0.30 % |
| spatial median (X, t=0.50) | 1000 | 0 | 1.00218 | 1.00254 | 0.99105 | 1.01312 | 39.80 % | 8.80 % |
| random finite cell (seed 1337) | 1000 | 0 | 1.00388 | 1.00384 | 0.99313 | 1.01482 | 32.90 % | 5.00 % |

## Label diagnostics

| | Value |
|---|---:|
| cells finite on every view | 121 / 153 |
| near-tie views (2nd best within 1 %) | 100.00 % |
| rejected (+inf) cells, X / Y / Z | 17.65 % / 15.69 % / 29.41 % |
