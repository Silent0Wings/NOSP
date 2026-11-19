# Headroom Audit

**Tool:** `nosp_headroom_audit` (backlog `headroom-ceiling-precheck`)

| Input | Value |
|---|---|
| dataset | `C:\Users\Gica\Github_Clones\NOSP-\playground\_cache\datasets\ellipsoid_cluster_v80_r32_seed1337.nospds` |
| dataset SHA-256 | `ba5ead389e012ebab3fe2eb723a326bafa0ae82265e7c6d9e27bd9fcd3c44ec0` |
| records | 80 (schema v2, CRC32 0x8579788D) |
| scene source | file |
| mesh SHA-256 | `df22af448905169039904b8efa040e5126faee18e33a6227766d1302d47b239d` |
| triangles | 720 |
| command | `nosp_headroom_audit --dataset C:\Users\Gica\Github_Clones\NOSP-\playground\_cache\datasets\ellipsoid_cluster_v80_r32_seed1337.nospds --out C:\Users\Gica\Github_Clones\NOSP-\playground\_output\17_cross_mesh_generalization\full\03_audit\audit_ellipsoid_cluster --min-headroom-pct 1.000 --seed 1337` |

## Verdict: LEARNABLE

the per-view oracle beats SAH by 3.754% and the best constant cell by 1.706% (>= 1.000% threshold).

| | Value |
|---|---:|
| views | 80 |
| threshold (min headroom) | 1.000 % |
| oracle gain vs SAH | 3.7541 % |
| oracle gain vs best constant cell (view-dependence index) | 1.7056 % |

## Baseline rows (C / C_SAH per view; 1.00000 = SAH; lower is better)

| row | n | non-finite | mean | median | P10 | P90 | <= SAH | <= 0.99 SAH |
|---|---:|---:|---:|---:|---:|---:|---:|---:|
| oracle (per-view best cell) | 80 | 0 | 0.96246 | 0.96400 | 0.94969 | 0.97222 | 100.00 % | 100.00 % |
| best constant cell (Y, t=0.28) | 80 | 0 | 0.97951 | 0.98092 | 0.96023 | 0.99821 | 93.75 % | 73.75 % |
| spatial median (X, t=0.50) | 80 | 0 | 1.00000 | 1.00000 | 1.00000 | 1.00000 | 100.00 % | 0.00 % |
| random finite cell (seed 1337) | 80 | 0 | 1.02782 | 1.03253 | 0.97912 | 1.07092 | 21.25 % | 16.25 % |

## Label diagnostics

| | Value |
|---|---:|
| cells finite on every view | 135 / 153 |
| fixed cells with mean C/C_SAH < 1.000 | 18 of 135 scored |
| near-tie views (2nd best within 1 %) | 90.00 % |
| rejected (+inf) cells, X / Y / Z | 15.69 % / 3.92 % / 15.69 % |
