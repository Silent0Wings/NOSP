# Headroom Audit

**Tool:** `nosp_headroom_audit` (backlog `headroom-ceiling-precheck`)

| Input | Value |
|---|---|
| dataset | `C:\Users\Gica\Github_Clones\NOSP-\playground\_cache\datasets\bunny_v240_r64_seed1337_shells0.4-0.6-1-2-4-8.nospds` |
| dataset SHA-256 | `36432aff7007e687b059e283b2f28922678261f7c743387f1807095fd7ea705b` |
| records | 1440 (schema v2, CRC32 0x1626CFA3) |
| scene source | file |
| mesh SHA-256 | `e4bfe098950c61c42190fefe8f23ad7b469da8d5d488c8f8e28a0e0b00c4c88c` |
| triangles | 4968 |
| command | `nosp_headroom_audit --dataset C:\Users\Gica\Github_Clones\NOSP-\playground\_cache\datasets\bunny_v240_r64_seed1337_shells0.4-0.6-1-2-4-8.nospds --out C:\Users\Gica\Github_Clones\NOSP-\playground\_output\09_recursive_node_wise_predictor\full\03_audit\headroom_audit --min-headroom-pct 1.000 --seed 1337 --group-by-radius` |

## Verdict: LEARNABLE

the per-view oracle beats SAH by 1.239% and the best constant cell by 1.254% (>= 1.000% threshold).

| | Value |
|---|---:|
| views | 1440 |
| threshold (min headroom) | 1.000 % |
| oracle gain vs SAH | 1.2391 % |
| oracle gain vs best constant cell (view-dependence index) | 1.2537 % |

## Baseline rows (C / C_SAH per view; 1.00000 = SAH; lower is better)

| row | n | non-finite | mean | median | P10 | P90 | <= SAH | <= 0.99 SAH |
|---|---:|---:|---:|---:|---:|---:|---:|---:|
| oracle (per-view best cell) | 1440 | 0 | 0.98761 | 0.99065 | 0.97363 | 0.99979 | 90.62 % | 47.15 % |
| best constant cell (Y, t=0.44) | 1440 | 0 | 1.00015 | 0.99990 | 0.99518 | 1.00552 | 51.88 % | 1.04 % |
| spatial median (X, t=0.50) | 1440 | 0 | 1.01975 | 1.01835 | 0.99651 | 1.04401 | 14.31 % | 4.44 % |
| random finite cell (seed 1337) | 1440 | 0 | 1.02331 | 1.02030 | 0.99792 | 1.05590 | 12.71 % | 4.10 % |

## Label diagnostics

| | Value |
|---|---:|
| cells finite on every view | 121 / 153 |
| fixed cells with mean C/C_SAH < 1.000 | 0 of 121 scored |
| near-tie views (2nd best within 1 %) | 96.32 % |
| rejected (+inf) cells, X / Y / Z | 17.65 % / 15.69 % / 29.41 % |
## Per-distance breakdown (6 shells)

| shell radius | views | oracle x SAH | oracle gain vs SAH | oracle gain vs best constant | verdict |
|---:|---:|---:|---:|---:|---|
| 0.14988 | 240 | 0.97805 | 2.195 % | 2.264 % | LEARNABLE |
| 0.22482 | 240 | 0.99145 | 0.855 % | 0.872 % | nothing to learn |
| 0.37470 | 240 | 0.99273 | 0.727 % | 0.723 % | nothing to learn |
| 0.74940 | 240 | 0.99069 | 0.931 % | 0.926 % | nothing to learn |
| 1.49880 | 240 | 0.98376 | 1.624 % | 1.609 % | LEARNABLE |
| 2.99760 | 240 | 0.98898 | 1.102 % | 1.110 % | LEARNABLE |
| **pooled (all shells)** | 1440 | 0.98761 | 1.239 % | 1.254 % | LEARNABLE |

