# Headroom Audit

**Tool:** `nosp_headroom_audit` (backlog `headroom-ceiling-precheck`)

| Input | Value |
|---|---|
| dataset | `C:\Users\Gica\Github_Clones\NOSP-\playground\_cache\datasets\curved_torus_v20_r16_seed1337.nospds` |
| dataset SHA-256 | `3ed45fc120c984a91d4f777bb3dea01fb0dbbb8f50ed6a0bd84951f7e7129023` |
| records | 20 (schema v2, CRC32 0x447B69AD) |
| scene source | file |
| mesh SHA-256 | `14ceb731fbf2b9db10bb3e23b727657b27b58c60dac7782d63cba7721534ab3c` |
| triangles | 768 |
| command | `nosp_headroom_audit --dataset C:\Users\Gica\Github_Clones\NOSP-\playground\_cache\datasets\curved_torus_v20_r16_seed1337.nospds --out C:\Users\Gica\Github_Clones\NOSP-\playground\_output\17_cross_mesh_generalization\quick\03_audit\audit_curved_torus --min-headroom-pct 1.000 --seed 1337` |

## Verdict: LEARNABLE

the per-view oracle beats SAH by 2.748% and the best constant cell by 2.748% (>= 1.000% threshold).

| | Value |
|---|---:|
| views | 20 |
| threshold (min headroom) | 1.000 % |
| oracle gain vs SAH | 2.7484 % |
| oracle gain vs best constant cell (view-dependence index) | 2.7484 % |

## Baseline rows (C / C_SAH per view; 1.00000 = SAH; lower is better)

| row | n | non-finite | mean | median | P10 | P90 | <= SAH | <= 0.99 SAH |
|---|---:|---:|---:|---:|---:|---:|---:|---:|
| oracle (per-view best cell) | 20 | 0 | 0.97252 | 0.97447 | 0.94871 | 0.99760 | 100.00 % | 85.00 % |
| best constant cell (X, t=0.48) | 20 | 0 | 1.00000 | 1.00000 | 1.00000 | 1.00000 | 100.00 % | 0.00 % |
| spatial median (X, t=0.50) | 20 | 0 | 1.00000 | 1.00000 | 1.00000 | 1.00000 | 100.00 % | 0.00 % |
| random finite cell (seed 1337) | 20 | 0 | 1.05352 | 1.04765 | 1.02275 | 1.09087 | 0.00 % | 0.00 % |

## Label diagnostics

| | Value |
|---|---:|
| cells finite on every view | 135 / 153 |
| near-tie views (2nd best within 1 %) | 75.00 % |
| rejected (+inf) cells, X / Y / Z | 15.69 % / 3.92 % / 15.69 % |
