# Headroom Audit

**Tool:** `nosp_headroom_audit` (backlog `headroom-ceiling-precheck`)

| Input | Value |
|---|---|
| dataset | `C:\Users\Gica\Github_Clones\NOSP-\playground\_cache\datasets\bunny_v1024_r64_seed1337_shells0.4-0.6-1-2-4-8.nospds` |
| dataset SHA-256 | `019dac4e76ae9a4e9f3a82209e25b065a137b4a37afd535a33bb84f0a0aa4f0a` |
| records | 6144 (schema v2, CRC32 0x88C25953) |
| scene source | file |
| mesh SHA-256 | `e4bfe098950c61c42190fefe8f23ad7b469da8d5d488c8f8e28a0e0b00c4c88c` |
| triangles | 4968 |
| command | `nosp_headroom_audit --dataset C:\Users\Gica\Github_Clones\NOSP-\playground\_cache\datasets\bunny_v1024_r64_seed1337_shells0.4-0.6-1-2-4-8.nospds --out C:\Users\Gica\Github_Clones\NOSP-\playground\_output\59_recursive_node_wise_confirm\full\03_audit\headroom_audit --min-headroom-pct 1.000 --seed 1337 --group-by-radius` |

## Verdict: LEARNABLE

the per-view oracle beats SAH by 1.229% and the best constant cell by 1.242% (>= 1.000% threshold).

| | Value |
|---|---:|
| views | 6144 |
| threshold (min headroom) | 1.000 % |
| oracle gain vs SAH | 1.2293 % |
| oracle gain vs best constant cell (view-dependence index) | 1.2420 % |

## Baseline rows (C / C_SAH per view; 1.00000 = SAH; lower is better)

| row | n | non-finite | mean | median | P10 | P90 | <= SAH | <= 0.99 SAH |
|---|---:|---:|---:|---:|---:|---:|---:|---:|
| oracle (per-view best cell) | 6144 | 0 | 0.98771 | 0.99057 | 0.97371 | 0.99996 | 90.10 % | 47.90 % |
| best constant cell (Y, t=0.44) | 6144 | 0 | 1.00013 | 0.99994 | 0.99510 | 1.00546 | 50.99 % | 1.37 % |
| spatial median (X, t=0.50) | 6144 | 0 | 1.01964 | 1.01848 | 0.99658 | 1.04449 | 14.86 % | 4.30 % |
| random finite cell (seed 1337) | 6144 | 0 | 1.02366 | 1.02024 | 0.99736 | 1.05642 | 13.57 % | 4.00 % |

## Label diagnostics

| | Value |
|---|---:|
| cells finite on every view | 121 / 153 |
| fixed cells with mean C/C_SAH < 1.000 | 0 of 121 scored |
| near-tie views (2nd best within 1 %) | 96.86 % |
| rejected (+inf) cells, X / Y / Z | 17.65 % / 15.69 % / 29.41 % |
## Per-distance breakdown (6 shells)

| shell radius | views | oracle x SAH | oracle gain vs SAH | oracle gain vs best constant | verdict |
|---:|---:|---:|---:|---:|---|
| 0.14988 | 1024 | 0.97798 | 2.202 % | 2.278 % | LEARNABLE |
| 0.22482 | 1024 | 0.99165 | 0.835 % | 0.852 % | nothing to learn |
| 0.37470 | 1024 | 0.99328 | 0.672 % | 0.685 % | nothing to learn |
| 0.74940 | 1024 | 0.98982 | 1.018 % | 0.992 % | nothing to learn |
| 1.49880 | 1024 | 0.98410 | 1.590 % | 1.591 % | LEARNABLE |
| 2.99760 | 1024 | 0.98941 | 1.059 % | 1.053 % | LEARNABLE |
| **pooled (all shells)** | 6144 | 0.98771 | 1.229 % | 1.242 % | LEARNABLE |

