# Headroom Audit

**Tool:** `nosp_headroom_audit` (backlog `headroom-ceiling-precheck`)

| Input | Value |
|---|---|
| dataset | `C:\Users\Gica\Github_Clones\NOSP-\playground\_cache\datasets\ellipsoid_cluster_v20_r16_seed1337.nospds` |
| dataset SHA-256 | `9960d26891738919d3850675375efae1cfd4f9224dfd0cd921f6df30683a30fb` |
| records | 20 (schema v2, CRC32 0x70D1C8DE) |
| scene source | file |
| mesh SHA-256 | `df22af448905169039904b8efa040e5126faee18e33a6227766d1302d47b239d` |
| triangles | 720 |
| command | `nosp_headroom_audit --dataset C:\Users\Gica\Github_Clones\NOSP-\playground\_cache\datasets\ellipsoid_cluster_v20_r16_seed1337.nospds --out C:\Users\Gica\Github_Clones\NOSP-\playground\_output\17_cross_mesh_generalization\quick\03_audit\audit_ellipsoid_cluster --min-headroom-pct 1.000 --seed 1337` |

## Verdict: LEARNABLE

the per-view oracle beats SAH by 4.960% and the best constant cell by 1.922% (>= 1.000% threshold).

| | Value |
|---|---:|
| views | 20 |
| threshold (min headroom) | 1.000 % |
| oracle gain vs SAH | 4.9604 % |
| oracle gain vs best constant cell (view-dependence index) | 1.9217 % |

## Baseline rows (C / C_SAH per view; 1.00000 = SAH; lower is better)

| row | n | non-finite | mean | median | P10 | P90 | <= SAH | <= 0.99 SAH |
|---|---:|---:|---:|---:|---:|---:|---:|---:|
| oracle (per-view best cell) | 20 | 0 | 0.95040 | 0.94791 | 0.92984 | 0.97683 | 100.00 % | 100.00 % |
| best constant cell (Y, t=0.38) | 20 | 0 | 0.96961 | 0.96830 | 0.93689 | 0.99479 | 90.00 % | 75.00 % |
| spatial median (X, t=0.50) | 20 | 0 | 1.00000 | 1.00000 | 1.00000 | 1.00000 | 100.00 % | 0.00 % |
| random finite cell (seed 1337) | 20 | 0 | 1.02438 | 1.03353 | 0.97369 | 1.06984 | 35.00 % | 25.00 % |

## Label diagnostics

| | Value |
|---|---:|
| cells finite on every view | 135 / 153 |
| near-tie views (2nd best within 1 %) | 85.00 % |
| rejected (+inf) cells, X / Y / Z | 15.69 % / 3.92 % / 15.69 % |
