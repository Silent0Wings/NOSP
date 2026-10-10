# Headroom Audit

**Tool:** `nosp_headroom_audit` (backlog `headroom-ceiling-precheck`)

| Input | Value |
|---|---|
| dataset | `C:\Users\Gica\Github_Clones\NOSP-\playground\_cache\datasets\bunny_v20_r16_seed1337.nospds` |
| dataset SHA-256 | `3be2735092dba7acd07b4ddb2f64dc9f9103e44b26c9718657e692a1a6266365` |
| records | 20 (schema v2, CRC32 0xC88219EC) |
| scene source | file |
| mesh SHA-256 | `e4bfe098950c61c42190fefe8f23ad7b469da8d5d488c8f8e28a0e0b00c4c88c` |
| triangles | 4968 |
| command | `nosp_headroom_audit --dataset C:\Users\Gica\Github_Clones\NOSP-\playground\_cache\datasets\bunny_v20_r16_seed1337.nospds --out C:\Users\Gica\Github_Clones\NOSP-\playground\_output\17_cross_mesh_generalization\quick\03_audit\audit_bunny --min-headroom-pct 1.000 --seed 1337` |

## Verdict: LEARNABLE

the per-view oracle beats SAH by 3.455% and the best constant cell by 3.332% (>= 1.000% threshold).

| | Value |
|---|---:|
| views | 20 |
| threshold (min headroom) | 1.000 % |
| oracle gain vs SAH | 3.4548 % |
| oracle gain vs best constant cell (view-dependence index) | 3.3321 % |

## Baseline rows (C / C_SAH per view; 1.00000 = SAH; lower is better)

| row | n | non-finite | mean | median | P10 | P90 | <= SAH | <= 0.99 SAH |
|---|---:|---:|---:|---:|---:|---:|---:|---:|
| oracle (per-view best cell) | 20 | 0 | 0.96545 | 0.97112 | 0.93289 | 0.98970 | 100.00 % | 90.00 % |
| best constant cell (Y, t=0.44) | 20 | 0 | 0.99877 | 0.99545 | 0.98650 | 1.01169 | 65.00 % | 25.00 % |
| spatial median (X, t=0.50) | 20 | 0 | 1.05093 | 1.04888 | 1.01492 | 1.09286 | 5.00 % | 0.00 % |
| random finite cell (seed 1337) | 20 | 0 | 1.02746 | 1.02421 | 0.98142 | 1.08870 | 20.00 % | 15.00 % |

## Label diagnostics

| | Value |
|---|---:|
| cells finite on every view | 121 / 153 |
| near-tie views (2nd best within 1 %) | 60.00 % |
| rejected (+inf) cells, X / Y / Z | 17.65 % / 15.69 % / 29.41 % |
