# Headroom Audit

**Tool:** `nosp_headroom_audit` (backlog `headroom-ceiling-precheck`)

| Input | Value |
|---|---|
| dataset | `C:\Users\Gica\Github_Clones\NOSP-\playground\_cache\datasets\high_depth_complexity_v20_r16_seed1337.nospds` |
| dataset SHA-256 | `65b110bd004918fa629172b2cee5c48393cb4521b8caedeb696efe7176c4a28d` |
| records | 20 (schema v2, CRC32 0x9BEB4BB9) |
| scene source | file |
| mesh SHA-256 | `8c44b1312f28ba8cc5e298357888559a45ed50a995ab4ee473097ca28d2cf2d8` |
| triangles | 192 |
| command | `nosp_headroom_audit --dataset C:\Users\Gica\Github_Clones\NOSP-\playground\_cache\datasets\high_depth_complexity_v20_r16_seed1337.nospds --out C:\Users\Gica\Github_Clones\NOSP-\playground\_output\17_cross_mesh_generalization\quick\03_audit\audit_high_depth_complexity --min-headroom-pct 1.000 --seed 1337` |

## Verdict: LEARNABLE

the per-view oracle beats SAH by 5.504% and the best constant cell by 4.817% (>= 1.000% threshold).

| | Value |
|---|---:|
| views | 20 |
| threshold (min headroom) | 1.000 % |
| oracle gain vs SAH | 5.5041 % |
| oracle gain vs best constant cell (view-dependence index) | 4.8173 % |

## Baseline rows (C / C_SAH per view; 1.00000 = SAH; lower is better)

| row | n | non-finite | mean | median | P10 | P90 | <= SAH | <= 0.99 SAH |
|---|---:|---:|---:|---:|---:|---:|---:|---:|
| oracle (per-view best cell) | 20 | 0 | 0.94496 | 0.95754 | 0.88782 | 0.98269 | 100.00 % | 95.00 % |
| best constant cell (Y, t=0.74) | 20 | 0 | 0.99313 | 0.99148 | 0.95065 | 1.02392 | 60.00 % | 45.00 % |
| spatial median (Y, t=0.50) | 20 | 0 | 1.00000 | 1.00000 | 1.00000 | 1.00000 | 100.00 % | 0.00 % |
| random finite cell (seed 1337) | 20 | 0 | 1.54858 | 1.74223 | 1.00083 | 2.08147 | 10.00 % | 5.00 % |

## Label diagnostics

| | Value |
|---|---:|
| cells finite on every view | 149 / 153 |
| near-tie views (2nd best within 1 %) | 90.00 % |
| rejected (+inf) cells, X / Y / Z | 1.96 % / 3.92 % / 1.96 % |
