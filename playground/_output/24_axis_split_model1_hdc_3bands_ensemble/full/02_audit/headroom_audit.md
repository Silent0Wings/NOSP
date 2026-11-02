# Headroom Audit

**Tool:** `nosp_headroom_audit` (backlog `headroom-ceiling-precheck`)

| Input | Value |
|---|---|
| dataset | `C:\Users\Gica\Github_Clones\NOSP-\playground\_cache\datasets\hdc_v1000_r64_seed1337_shells0.4-0.6-1-2-4-8.nospds` |
| dataset SHA-256 | `656ca362145a5e1bfef417d978562d8cf785deeb54349b1e1145811dcf8cab68` |
| records | 6000 (schema v2, CRC32 0xACE83DCC) |
| scene source | file |
| mesh SHA-256 | `8c44b1312f28ba8cc5e298357888559a45ed50a995ab4ee473097ca28d2cf2d8` |
| triangles | 192 |
| command | `nosp_headroom_audit --dataset C:\Users\Gica\Github_Clones\NOSP-\playground\_cache\datasets\hdc_v1000_r64_seed1337_shells0.4-0.6-1-2-4-8.nospds --out C:\Users\Gica\Github_Clones\NOSP-\playground\_output\24_axis_split_model1_hdc_3bands_ensemble\full\02_audit\headroom_audit --min-headroom-pct 1.000 --seed 1337 --group-by-radius` |

## Verdict: LEARNABLE

the per-view oracle beats SAH by 3.349% and the best constant cell by 3.349% (>= 1.000% threshold).

| | Value |
|---|---:|
| views | 6000 |
| threshold (min headroom) | 1.000 % |
| oracle gain vs SAH | 3.3488 % |
| oracle gain vs best constant cell (view-dependence index) | 3.3488 % |

## Baseline rows (C / C_SAH per view; 1.00000 = SAH; lower is better)

| row | n | non-finite | mean | median | P10 | P90 | <= SAH | <= 0.99 SAH |
|---|---:|---:|---:|---:|---:|---:|---:|---:|
| oracle (per-view best cell) | 6000 | 0 | 0.96651 | 0.99423 | 0.88694 | 1.00000 | 100.00 % | 40.37 % |
| best constant cell (Y, t=0.48) | 6000 | 0 | 1.00000 | 1.00000 | 1.00000 | 1.00000 | 100.00 % | 0.00 % |
| spatial median (Y, t=0.50) | 6000 | 0 | 1.00000 | 1.00000 | 1.00000 | 1.00000 | 100.00 % | 0.00 % |
| random finite cell (seed 1337) | 6000 | 0 | 1.20093 | 1.06360 | 1.00000 | 1.78689 | 11.40 % | 3.63 % |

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
| 0.62390 | 1000 | 0.93774 | 6.226 % | 6.226 % | LEARNABLE |
| 0.93585 | 1000 | 0.94678 | 5.322 % | 5.322 % | LEARNABLE |
| 1.55976 | 1000 | 0.95487 | 4.513 % | 4.513 % | LEARNABLE |
| 3.11951 | 1000 | 0.97387 | 2.613 % | 2.613 % | LEARNABLE |
| 6.23903 | 1000 | 0.98978 | 1.022 % | 1.022 % | LEARNABLE |
| 12.47806 | 1000 | 0.99603 | 0.397 % | 0.381 % | nothing to learn |
| **pooled (all shells)** | 6000 | 0.96651 | 3.349 % | 3.349 % | LEARNABLE |

