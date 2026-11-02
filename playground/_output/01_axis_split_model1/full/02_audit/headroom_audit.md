# Headroom Audit

**Tool:** `nosp_headroom_audit` (backlog `headroom-ceiling-precheck`)

| Input | Value |
|---|---|
| dataset | `C:\Users\Gica\Github_Clones\NOSP-\playground\_cache\datasets\bunny_v1000_r64_seed1337_shells0.4-0.6-1-2-4-8.nospds` |
| dataset SHA-256 | `6fd9d1512030a266fe5d1e2eefd7af24894250dce8f94d49803122d4729e702c` |
| records | 6000 (schema v2, CRC32 0xD3AD773E) |
| scene source | file |
| mesh SHA-256 | `e4bfe098950c61c42190fefe8f23ad7b469da8d5d488c8f8e28a0e0b00c4c88c` |
| triangles | 4968 |
| command | `nosp_headroom_audit --dataset C:\Users\Gica\Github_Clones\NOSP-\playground\_cache\datasets\bunny_v1000_r64_seed1337_shells0.4-0.6-1-2-4-8.nospds --out C:\Users\Gica\Github_Clones\NOSP-\playground\_output\01_axis_split_model1\full\02_audit\headroom_audit --min-headroom-pct 1.000 --seed 1337 --group-by-radius` |

## Verdict: LEARNABLE

the per-view oracle beats SAH by 1.231% and the best constant cell by 1.246% (>= 1.000% threshold).

| | Value |
|---|---:|
| views | 6000 |
| threshold (min headroom) | 1.000 % |
| oracle gain vs SAH | 1.2310 % |
| oracle gain vs best constant cell (view-dependence index) | 1.2461 % |

## Baseline rows (C / C_SAH per view; 1.00000 = SAH; lower is better)

| row | n | non-finite | mean | median | P10 | P90 | <= SAH | <= 0.99 SAH |
|---|---:|---:|---:|---:|---:|---:|---:|---:|
| oracle (per-view best cell) | 6000 | 0 | 0.98769 | 0.99045 | 0.97342 | 0.99981 | 90.53 % | 48.38 % |
| best constant cell (Y, t=0.44) | 6000 | 0 | 1.00015 | 0.99993 | 0.99516 | 1.00557 | 51.03 % | 1.45 % |
| spatial median (X, t=0.50) | 6000 | 0 | 1.01959 | 1.01836 | 0.99656 | 1.04469 | 15.02 % | 4.22 % |
| random finite cell (seed 1337) | 6000 | 0 | 1.02369 | 1.02012 | 0.99782 | 1.05680 | 13.55 % | 3.63 % |

## Label diagnostics

| | Value |
|---|---:|
| cells finite on every view | 121 / 153 |
| fixed cells with mean C/C_SAH < 1.000 | 0 of 121 scored |
| near-tie views (2nd best within 1 %) | 96.62 % |
| rejected (+inf) cells, X / Y / Z | 17.65 % / 15.69 % / 29.41 % |
## Per-distance breakdown (6 shells)

| shell radius | views | oracle x SAH | oracle gain vs SAH | oracle gain vs best constant | verdict |
|---:|---:|---:|---:|---:|---|
| 0.14988 | 1000 | 0.97803 | 2.197 % | 2.270 % | LEARNABLE |
| 0.22482 | 1000 | 0.99171 | 0.829 % | 0.847 % | nothing to learn |
| 0.37470 | 1000 | 0.99321 | 0.679 % | 0.689 % | nothing to learn |
| 0.74940 | 1000 | 0.98968 | 1.032 % | 1.023 % | LEARNABLE |
| 1.49880 | 1000 | 0.98431 | 1.569 % | 1.579 % | LEARNABLE |
| 2.99760 | 1000 | 0.98920 | 1.080 % | 1.068 % | LEARNABLE |
| **pooled (all shells)** | 6000 | 0.98769 | 1.231 % | 1.246 % | LEARNABLE |

