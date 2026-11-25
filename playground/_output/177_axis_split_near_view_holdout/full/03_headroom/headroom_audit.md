# Headroom Audit

**Tool:** `nosp_headroom_audit` (backlog `headroom-ceiling-precheck`)

| Input | Value |
|---|---|
| dataset | `C:\Users\Gica\Github_Clones\NOSP-\playground\_cache\datasets\hdc_v4000_r64_seed1337_shells0.4-0.6-1-2-4-8.nospds` |
| dataset SHA-256 | `a8bc2dd09ef731565c75b6a5654bff03448ef15fd47587c01e607296db6ee580` |
| records | 24000 (schema v2, CRC32 0x03ACD714) |
| scene source | file |
| mesh SHA-256 | `8c44b1312f28ba8cc5e298357888559a45ed50a995ab4ee473097ca28d2cf2d8` |
| triangles | 192 |
| command | `nosp_headroom_audit --dataset C:\Users\Gica\Github_Clones\NOSP-\playground\_cache\datasets\hdc_v4000_r64_seed1337_shells0.4-0.6-1-2-4-8.nospds --out C:\Users\Gica\Github_Clones\NOSP-\playground\_output\177_axis_split_near_view_holdout\full\03_headroom\headroom_audit --min-headroom-pct 1.000 --seed 1337 --group-by-radius` |

## Verdict: LEARNABLE

the per-view oracle beats SAH by 3.342% and the best constant cell by 3.342% (>= 1.000% threshold).

| | Value |
|---|---:|
| views | 24000 |
| threshold (min headroom) | 1.000 % |
| oracle gain vs SAH | 3.3424 % |
| oracle gain vs best constant cell (view-dependence index) | 3.3424 % |

## Baseline rows (C / C_SAH per view; 1.00000 = SAH; lower is better)

| row | n | non-finite | mean | median | P10 | P90 | <= SAH | <= 0.99 SAH |
|---|---:|---:|---:|---:|---:|---:|---:|---:|
| oracle (per-view best cell) | 24000 | 0 | 0.96658 | 0.99424 | 0.88699 | 1.00000 | 100.00 % | 40.26 % |
| best constant cell (Y, t=0.48) | 24000 | 0 | 1.00000 | 1.00000 | 1.00000 | 1.00000 | 100.00 % | 0.00 % |
| spatial median (Y, t=0.50) | 24000 | 0 | 1.00000 | 1.00000 | 1.00000 | 1.00000 | 100.00 % | 0.00 % |
| random finite cell (seed 1337) | 24000 | 0 | 1.20543 | 1.06828 | 1.00000 | 1.79276 | 11.14 % | 3.62 % |

## Label diagnostics

| | Value |
|---|---:|
| cells finite on every view | 149 / 153 |
| fixed cells with mean C/C_SAH < 1.000 | 0 of 149 scored |
| near-tie views (2nd best within 1 %) | 100.00 % |
| rejected (+inf) cells, X / Y / Z | 1.96 % / 3.92 % / 1.96 % |
## Per-distance breakdown (6 shells)

| shell radius | views | oracle x SAH | oracle gain vs SAH | oracle gain vs best constant | verdict |
|---:|---:|---:|---:|---:|---|
| 0.62390 | 4000 | 0.93790 | 6.210 % | 6.210 % | LEARNABLE |
| 0.93585 | 4000 | 0.94689 | 5.311 % | 5.311 % | LEARNABLE |
| 1.55976 | 4000 | 0.95492 | 4.508 % | 4.508 % | LEARNABLE |
| 3.11951 | 4000 | 0.97392 | 2.608 % | 2.608 % | LEARNABLE |
| 6.23903 | 4000 | 0.98979 | 1.021 % | 1.021 % | LEARNABLE |
| 12.47806 | 4000 | 0.99603 | 0.397 % | 0.381 % | nothing to learn |
| **pooled (all shells)** | 24000 | 0.96658 | 3.342 % | 3.342 % | LEARNABLE |

