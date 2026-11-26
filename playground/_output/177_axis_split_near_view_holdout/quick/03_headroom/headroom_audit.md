# Headroom Audit

**Tool:** `nosp_headroom_audit` (backlog `headroom-ceiling-precheck`)

| Input | Value |
|---|---|
| dataset | `C:\Users\Gica\Github_Clones\NOSP-\playground\_cache\datasets\hdc_v240_r16_seed1337_shells0.4-0.6-1-2-4-8.nospds` |
| dataset SHA-256 | `0c0b08d9eff09b538f801d0581fdca8befafe8de4cd80deadaccd2c25be1ca96` |
| records | 1440 (schema v2, CRC32 0x0EC02142) |
| scene source | file |
| mesh SHA-256 | `8c44b1312f28ba8cc5e298357888559a45ed50a995ab4ee473097ca28d2cf2d8` |
| triangles | 192 |
| command | `nosp_headroom_audit --dataset C:\Users\Gica\Github_Clones\NOSP-\playground\_cache\datasets\hdc_v240_r16_seed1337_shells0.4-0.6-1-2-4-8.nospds --out C:\Users\Gica\Github_Clones\NOSP-\playground\_output\177_axis_split_near_view_holdout\quick\03_headroom\headroom_audit --min-headroom-pct 1.000 --seed 1337 --group-by-radius` |

## Verdict: LEARNABLE

the per-view oracle beats SAH by 3.710% and the best constant cell by 3.710% (>= 1.000% threshold).

| | Value |
|---|---:|
| views | 1440 |
| threshold (min headroom) | 1.000 % |
| oracle gain vs SAH | 3.7100 % |
| oracle gain vs best constant cell (view-dependence index) | 3.7100 % |

## Baseline rows (C / C_SAH per view; 1.00000 = SAH; lower is better)

| row | n | non-finite | mean | median | P10 | P90 | <= SAH | <= 0.99 SAH |
|---|---:|---:|---:|---:|---:|---:|---:|---:|
| oracle (per-view best cell) | 1440 | 0 | 0.96290 | 0.98757 | 0.88866 | 1.00000 | 100.00 % | 59.38 % |
| best constant cell (Y, t=0.48) | 1440 | 0 | 1.00000 | 1.00000 | 1.00000 | 1.00000 | 100.00 % | 0.00 % |
| spatial median (Y, t=0.50) | 1440 | 0 | 1.00000 | 1.00000 | 1.00000 | 1.00000 | 100.00 % | 0.00 % |
| random finite cell (seed 1337) | 1440 | 0 | 1.20489 | 1.06178 | 1.00000 | 1.81329 | 23.68 % | 4.86 % |

## Label diagnostics

| | Value |
|---|---:|
| cells finite on every view | 149 / 153 |
| fixed cells with mean C/C_SAH < 1.000 | 0 of 149 scored |
| near-tie views (2nd best within 1 %) | 99.93 % |
| rejected (+inf) cells, X / Y / Z | 1.96 % / 3.92 % / 1.96 % |
## Per-distance breakdown (6 shells)

| shell radius | views | oracle x SAH | oracle gain vs SAH | oracle gain vs best constant | verdict |
|---:|---:|---:|---:|---:|---|
| 0.62390 | 240 | 0.93642 | 6.358 % | 6.358 % | LEARNABLE |
| 0.93585 | 240 | 0.94696 | 5.304 % | 5.304 % | LEARNABLE |
| 1.55976 | 240 | 0.95316 | 4.684 % | 4.684 % | LEARNABLE |
| 3.11951 | 240 | 0.96711 | 3.289 % | 3.149 % | LEARNABLE |
| 6.23903 | 240 | 0.98069 | 1.931 % | 1.827 % | LEARNABLE |
| 12.47806 | 240 | 0.99305 | 0.695 % | 0.182 % | nothing to learn |
| **pooled (all shells)** | 1440 | 0.96290 | 3.710 % | 3.710 % | LEARNABLE |

