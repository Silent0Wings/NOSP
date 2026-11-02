# Headroom Audit

**Tool:** `nosp_headroom_audit` (backlog `headroom-ceiling-precheck`)

| Input | Value |
|---|---|
| dataset | `C:\Users\Gica\Github_Clones\NOSP-\playground\_cache\datasets\high_depth_complexity_v80_r32_seed1337.nospds` |
| dataset SHA-256 | `6fc96e7cfbf92b440729b89a6af7a6b8481f03594c42a8351a6b86fcad98184e` |
| records | 80 (schema v2, CRC32 0x737E2109) |
| scene source | file |
| mesh SHA-256 | `8c44b1312f28ba8cc5e298357888559a45ed50a995ab4ee473097ca28d2cf2d8` |
| triangles | 192 |
| command | `nosp_headroom_audit --dataset C:\Users\Gica\Github_Clones\NOSP-\playground\_cache\datasets\high_depth_complexity_v80_r32_seed1337.nospds --out C:\Users\Gica\Github_Clones\NOSP-\playground\_output\17_cross_mesh_generalization\full\03_audit\audit_high_depth_complexity --min-headroom-pct 1.000 --seed 1337` |

## Verdict: LEARNABLE

the per-view oracle beats SAH by 5.207% and the best constant cell by 4.753% (>= 1.000% threshold).

| | Value |
|---|---:|
| views | 80 |
| threshold (min headroom) | 1.000 % |
| oracle gain vs SAH | 5.2070 % |
| oracle gain vs best constant cell (view-dependence index) | 4.7529 % |

## Baseline rows (C / C_SAH per view; 1.00000 = SAH; lower is better)

| row | n | non-finite | mean | median | P10 | P90 | <= SAH | <= 0.99 SAH |
|---|---:|---:|---:|---:|---:|---:|---:|---:|
| oracle (per-view best cell) | 80 | 0 | 0.94793 | 0.96981 | 0.87545 | 0.99204 | 100.00 % | 86.25 % |
| best constant cell (Y, t=0.74) | 80 | 0 | 0.99546 | 1.00377 | 0.95810 | 1.02039 | 43.75 % | 35.00 % |
| spatial median (Y, t=0.50) | 80 | 0 | 1.00000 | 1.00000 | 1.00000 | 1.00000 | 100.00 % | 0.00 % |
| random finite cell (seed 1337) | 80 | 0 | 1.37250 | 1.06808 | 0.99925 | 2.03124 | 13.75 % | 7.50 % |

## Label diagnostics

| | Value |
|---|---:|
| cells finite on every view | 149 / 153 |
| fixed cells with mean C/C_SAH < 1.000 | 15 of 149 scored |
| near-tie views (2nd best within 1 %) | 92.50 % |
| rejected (+inf) cells, X / Y / Z | 1.96 % / 3.92 % / 1.96 % |
