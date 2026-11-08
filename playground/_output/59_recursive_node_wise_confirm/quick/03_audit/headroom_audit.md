# Headroom Audit

**Tool:** `nosp_headroom_audit` (backlog `headroom-ceiling-precheck`)

| Input | Value |
|---|---|
| dataset | `C:\Users\Gica\Github_Clones\NOSP-\playground\_cache\datasets\bunny_v6_r8_seed1337_shells0.4-0.6-1-2-4-8.nospds` |
| dataset SHA-256 | `dd1e110fe41ba484c9356ec89eefdbe2a507b3323fc66119618abd4d784c6523` |
| records | 36 (schema v2, CRC32 0x22342C7C) |
| scene source | file |
| mesh SHA-256 | `e4bfe098950c61c42190fefe8f23ad7b469da8d5d488c8f8e28a0e0b00c4c88c` |
| triangles | 4968 |
| command | `nosp_headroom_audit --dataset C:\Users\Gica\Github_Clones\NOSP-\playground\_cache\datasets\bunny_v6_r8_seed1337_shells0.4-0.6-1-2-4-8.nospds --out C:\Users\Gica\Github_Clones\NOSP-\playground\_output\59_recursive_node_wise_confirm\quick\03_audit\headroom_audit --min-headroom-pct 1.000 --seed 1337 --group-by-radius` |

## Verdict: LEARNABLE

the per-view oracle beats SAH by 4.313% and the best constant cell by 3.938% (>= 1.000% threshold).

| | Value |
|---|---:|
| views | 36 |
| threshold (min headroom) | 1.000 % |
| oracle gain vs SAH | 4.3133 % |
| oracle gain vs best constant cell (view-dependence index) | 3.9376 % |

## Baseline rows (C / C_SAH per view; 1.00000 = SAH; lower is better)

| row | n | non-finite | mean | median | P10 | P90 | <= SAH | <= 0.99 SAH |
|---|---:|---:|---:|---:|---:|---:|---:|---:|
| oracle (per-view best cell) | 36 | 0 | 0.95687 | 0.96540 | 0.89427 | 0.99770 | 94.44 % | 75.00 % |
| best constant cell (X, t=0.32) | 36 | 0 | 0.99624 | 1.00011 | 0.96131 | 1.02667 | 50.00 % | 33.33 % |
| spatial median (X, t=0.50) | 36 | 0 | 1.01787 | 1.02062 | 0.97241 | 1.05339 | 30.56 % | 13.89 % |
| random finite cell (seed 1337) | 36 | 0 | 1.01254 | 1.00853 | 0.94183 | 1.06301 | 38.89 % | 27.78 % |

## Label diagnostics

| | Value |
|---|---:|
| cells finite on every view | 121 / 153 |
| fixed cells with mean C/C_SAH < 1.000 | 4 of 121 scored |
| near-tie views (2nd best within 1 %) | 77.78 % |
| rejected (+inf) cells, X / Y / Z | 17.65 % / 15.69 % / 29.41 % |
## Per-distance breakdown (6 shells)

| shell radius | views | oracle x SAH | oracle gain vs SAH | oracle gain vs best constant | verdict |
|---:|---:|---:|---:|---:|---|
| 0.14988 | 6 | 0.97071 | 2.929 % | 2.156 % | LEARNABLE |
| 0.22482 | 6 | 0.98091 | 1.909 % | 2.144 % | LEARNABLE |
| 0.37470 | 6 | 0.95276 | 4.724 % | 3.206 % | LEARNABLE |
| 0.74940 | 6 | 0.92689 | 7.311 % | 4.087 % | LEARNABLE |
| 1.49880 | 6 | 0.91975 | 8.025 % | 3.327 % | LEARNABLE |
| 2.99760 | 6 | 0.99018 | 0.982 % | 0.243 % | nothing to learn |
| **pooled (all shells)** | 36 | 0.95687 | 4.313 % | 3.938 % | LEARNABLE |

