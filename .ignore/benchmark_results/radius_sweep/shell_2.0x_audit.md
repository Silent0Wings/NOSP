# Headroom Audit

**Tool:** `nosp_headroom_audit` (backlog `headroom-ceiling-precheck`)

| Input | Value |
|---|---|
| dataset | `.ignore/benchmark_results/radius_sweep/shell_2.0x.nospds` |
| dataset SHA-256 | `8680a1ec179f6a68970341cfe1da017438dd5edecac301b2ab923460e62683a3` |
| records | 1000 (schema v2, CRC32 0x380AEE32) |
| scene source | file |
| mesh SHA-256 | `e4bfe098950c61c42190fefe8f23ad7b469da8d5d488c8f8e28a0e0b00c4c88c` |
| triangles | 4968 |
| command | `nosp_headroom_audit --dataset .ignore/benchmark_results/radius_sweep/shell_2.0x.nospds --out .ignore/benchmark_results/radius_sweep/shell_2.0x_audit --min-headroom-pct 1.000 --seed 1337` |

## Verdict: LEARNABLE

the per-view oracle beats SAH by 1.032% and the best constant cell by 1.023% (>= 1.000% threshold).

| | Value |
|---|---:|
| views | 1000 |
| threshold (min headroom) | 1.000 % |
| oracle gain vs SAH | 1.0323 % |
| oracle gain vs best constant cell (view-dependence index) | 1.0232 % |

## Baseline rows (C / C_SAH per view; 1.00000 = SAH; lower is better)

| row | n | non-finite | mean | median | P10 | P90 | <= SAH | <= 0.99 SAH |
|---|---:|---:|---:|---:|---:|---:|---:|---:|
| oracle (per-view best cell) | 1000 | 0 | 0.98968 | 0.99088 | 0.97768 | 1.00040 | 89.40 % | 46.90 % |
| best constant cell (Y, t=0.44) | 1000 | 0 | 0.99991 | 0.99983 | 0.99421 | 1.00564 | 51.20 % | 2.50 % |
| spatial median (X, t=0.50) | 1000 | 0 | 1.02277 | 1.02125 | 1.00401 | 1.04306 | 5.40 % | 1.10 % |
| random finite cell (seed 1337) | 1000 | 0 | 1.02600 | 1.02481 | 1.00214 | 1.05180 | 7.90 % | 2.20 % |

## Label diagnostics

| | Value |
|---|---:|
| cells finite on every view | 121 / 153 |
| near-tie views (2nd best within 1 %) | 93.30 % |
| rejected (+inf) cells, X / Y / Z | 17.65 % / 15.69 % / 29.41 % |
