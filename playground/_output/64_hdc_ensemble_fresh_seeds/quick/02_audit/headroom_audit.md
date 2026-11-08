# Headroom Audit

**Tool:** `nosp_headroom_audit` (backlog `headroom-ceiling-precheck`)

| Input | Value |
|---|---|
| dataset | `C:\Users\Gica\Github_Clones\NOSP-\playground\_cache\datasets\bunny_v40_r16_seed1337_shells0.4-0.6-1-2-4-8.nospds` |
| dataset SHA-256 | `5b7960966ec3c3136bec78d04c87f326ad88cbfc8b07f9f05950770d8cd4ce1d` |
| records | 240 (schema v2, CRC32 0x8903D491) |
| scene source | file |
| mesh SHA-256 | `e4bfe098950c61c42190fefe8f23ad7b469da8d5d488c8f8e28a0e0b00c4c88c` |
| triangles | 4968 |
| command | `nosp_headroom_audit --dataset C:\Users\Gica\Github_Clones\NOSP-\playground\_cache\datasets\bunny_v40_r16_seed1337_shells0.4-0.6-1-2-4-8.nospds --out C:\Users\Gica\Github_Clones\NOSP-\playground\_output\64_hdc_ensemble_fresh_seeds\quick\02_audit\headroom_audit --min-headroom-pct 1.000 --seed 1337 --group-by-radius` |

## Verdict: LEARNABLE

the per-view oracle beats SAH by 3.722% and the best constant cell by 3.687% (>= 1.000% threshold).

| | Value |
|---|---:|
| views | 240 |
| threshold (min headroom) | 1.000 % |
| oracle gain vs SAH | 3.7220 % |
| oracle gain vs best constant cell (view-dependence index) | 3.6866 % |

## Baseline rows (C / C_SAH per view; 1.00000 = SAH; lower is better)

| row | n | non-finite | mean | median | P10 | P90 | <= SAH | <= 0.99 SAH |
|---|---:|---:|---:|---:|---:|---:|---:|---:|
| oracle (per-view best cell) | 240 | 0 | 0.96278 | 0.96867 | 0.91598 | 1.00000 | 96.67 % | 75.42 % |
| best constant cell (Y, t=0.44) | 240 | 0 | 0.99965 | 1.00000 | 0.98678 | 1.01389 | 61.67 % | 16.25 % |
| spatial median (X, t=0.50) | 240 | 0 | 1.01989 | 1.01823 | 0.97488 | 1.06203 | 31.25 % | 16.67 % |
| random finite cell (seed 1337) | 240 | 0 | 1.02460 | 1.01951 | 0.98188 | 1.07565 | 33.33 % | 15.83 % |

## Label diagnostics

| | Value |
|---|---:|
| cells finite on every view | 121 / 153 |
| fixed cells with mean C/C_SAH < 1.000 | 1 of 121 scored |
| near-tie views (2nd best within 1 %) | 77.50 % |
| rejected (+inf) cells, X / Y / Z | 17.65 % / 15.69 % / 29.41 % |
## Per-distance breakdown (6 shells)

| shell radius | views | oracle x SAH | oracle gain vs SAH | oracle gain vs best constant | verdict |
|---:|---:|---:|---:|---:|---|
| 0.14988 | 40 | 0.96987 | 3.013 % | 2.938 % | LEARNABLE |
| 0.22482 | 40 | 0.97974 | 2.026 % | 2.084 % | LEARNABLE |
| 0.37470 | 40 | 0.95732 | 4.268 % | 4.234 % | LEARNABLE |
| 0.74940 | 40 | 0.94166 | 5.834 % | 5.894 % | LEARNABLE |
| 1.49880 | 40 | 0.93642 | 6.358 % | 5.676 % | LEARNABLE |
| 2.99760 | 40 | 0.99167 | 0.833 % | 0.669 % | nothing to learn |
| **pooled (all shells)** | 240 | 0.96278 | 3.722 % | 3.687 % | LEARNABLE |

