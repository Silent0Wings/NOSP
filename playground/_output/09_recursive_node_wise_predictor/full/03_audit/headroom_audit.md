# Headroom Audit

**Tool:** `nosp_headroom_audit` (backlog `headroom-ceiling-precheck`)

| Input | Value |
|---|---|
| dataset | `C:\Users\silent\Github\NOSP-\playground\_cache\datasets\bunny_v48_r64_seed1337_shells0.4-0.6-1-2-4-8.nospds` |
| dataset SHA-256 | `33b56ca004bd2dd737c268d56d89ed913a19c86064502f5e82f593ce43ae2b4e` |
| records | 288 (schema v2, CRC32 0x7C04149F) |
| scene source | file |
| mesh SHA-256 | `e4bfe098950c61c42190fefe8f23ad7b469da8d5d488c8f8e28a0e0b00c4c88c` |
| triangles | 4968 |
| command | `nosp_headroom_audit --dataset C:\Users\silent\Github\NOSP-\playground\_cache\datasets\bunny_v48_r64_seed1337_shells0.4-0.6-1-2-4-8.nospds --out C:\Users\silent\Github\NOSP-\playground\_output\09_recursive_node_wise_predictor\full\03_audit\headroom_audit --min-headroom-pct 1.000 --seed 1337 --group-by-radius` |

## Verdict: LEARNABLE

the per-view oracle beats SAH by 1.175% and the best constant cell by 1.224% (>= 1.000% threshold).

| | Value |
|---|---:|
| views | 288 |
| threshold (min headroom) | 1.000 % |
| oracle gain vs SAH | 1.1752 % |
| oracle gain vs best constant cell (view-dependence index) | 1.2236 % |

## Baseline rows (C / C_SAH per view; 1.00000 = SAH; lower is better)

| row | n | non-finite | mean | median | P10 | P90 | <= SAH | <= 0.99 SAH |
|---|---:|---:|---:|---:|---:|---:|---:|---:|
| oracle (per-view best cell) | 288 | 0 | 0.98825 | 0.99021 | 0.97511 | 0.99938 | 91.32 % | 49.65 % |
| best constant cell (Y, t=0.44) | 288 | 0 | 1.00048 | 1.00012 | 0.99564 | 1.00598 | 48.61 % | 1.39 % |
| spatial median (X, t=0.50) | 288 | 0 | 1.01984 | 1.01848 | 0.99658 | 1.04507 | 14.24 % | 3.82 % |
| random finite cell (seed 1337) | 288 | 0 | 1.02340 | 1.01869 | 0.99630 | 1.05771 | 13.89 % | 3.12 % |

## Label diagnostics

| | Value |
|---|---:|
| cells finite on every view | 121 / 153 |
| near-tie views (2nd best within 1 %) | 97.57 % |
| rejected (+inf) cells, X / Y / Z | 17.65 % / 15.69 % / 29.41 % |
## Per-distance breakdown (6 shells)

| shell radius | views | oracle x SAH | oracle gain vs SAH | oracle gain vs best constant | verdict |
|---:|---:|---:|---:|---:|---|
| 0.14988 | 48 | 0.98053 | 1.947 % | 2.023 % | LEARNABLE |
| 0.22482 | 48 | 0.99165 | 0.835 % | 0.845 % | nothing to learn |
| 0.37470 | 48 | 0.99300 | 0.700 % | 0.761 % | nothing to learn |
| 0.74940 | 48 | 0.99058 | 0.942 % | 1.095 % | nothing to learn |
| 1.49880 | 48 | 0.98471 | 1.529 % | 1.494 % | LEARNABLE |
| 2.99760 | 48 | 0.98901 | 1.099 % | 1.059 % | LEARNABLE |
| **pooled (all shells)** | 288 | 0.98825 | 1.175 % | 1.224 % | LEARNABLE |

