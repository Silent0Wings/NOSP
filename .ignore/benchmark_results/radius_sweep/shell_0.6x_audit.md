# Headroom Audit

**Tool:** `nosp_headroom_audit` (backlog `headroom-ceiling-precheck`)

| Input | Value |
|---|---|
| dataset | `.ignore/benchmark_results/radius_sweep/shell_0.6x.nospds` |
| dataset SHA-256 | `425e03db7c08eb6b6d1d092409e3d5f0de5801f469db550951d267813b330b56` |
| records | 1000 (schema v2, CRC32 0xF51338C8) |
| scene source | file |
| mesh SHA-256 | `e4bfe098950c61c42190fefe8f23ad7b469da8d5d488c8f8e28a0e0b00c4c88c` |
| triangles | 4968 |
| command | `nosp_headroom_audit --dataset .ignore/benchmark_results/radius_sweep/shell_0.6x.nospds --out .ignore/benchmark_results/radius_sweep/shell_0.6x_audit --min-headroom-pct 1.000 --seed 1337` |

## Verdict: NOTHING TO LEARN

the per-view oracle beats SAH by only 0.829% (< 1.000% threshold).

| | Value |
|---|---:|
| views | 1000 |
| threshold (min headroom) | 1.000 % |
| oracle gain vs SAH | 0.8290 % |
| oracle gain vs best constant cell (view-dependence index) | 0.8472 % |

## Baseline rows (C / C_SAH per view; 1.00000 = SAH; lower is better)

| row | n | non-finite | mean | median | P10 | P90 | <= SAH | <= 0.99 SAH |
|---|---:|---:|---:|---:|---:|---:|---:|---:|
| oracle (per-view best cell) | 1000 | 0 | 0.99171 | 0.99591 | 0.97544 | 1.00128 | 81.90 % | 32.40 % |
| best constant cell (Y, t=0.44) | 1000 | 0 | 1.00018 | 1.00002 | 0.99616 | 1.00465 | 49.70 % | 0.60 % |
| spatial median (X, t=0.50) | 1000 | 0 | 1.02977 | 1.03196 | 1.00754 | 1.04937 | 3.20 % | 0.30 % |
| random finite cell (seed 1337) | 1000 | 0 | 1.03556 | 1.03353 | 1.00699 | 1.06845 | 5.40 % | 1.70 % |

## Label diagnostics

| | Value |
|---|---:|
| cells finite on every view | 121 / 153 |
| near-tie views (2nd best within 1 %) | 98.90 % |
| rejected (+inf) cells, X / Y / Z | 17.65 % / 15.69 % / 29.41 % |
