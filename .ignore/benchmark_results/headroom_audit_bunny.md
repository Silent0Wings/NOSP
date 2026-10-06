# Headroom Audit

**Tool:** `nosp_headroom_audit` (backlog `headroom-ceiling-precheck`)

| Input | Value |
|---|---|
| dataset | `.ignore/benchmark_results/bunny_dataset_5000.nospds` |
| dataset SHA-256 | `52e912d596b1ce6987e60a6870a9ceadf10e0e8a476dbff3971495b091e7f0b8` |
| records | 5000 (schema v2, CRC32 0x07DC831A) |
| scene source | file |
| mesh SHA-256 | `e4bfe098950c61c42190fefe8f23ad7b469da8d5d488c8f8e28a0e0b00c4c88c` |
| triangles | 4968 |
| command | `nosp_headroom_audit --dataset .ignore/benchmark_results/bunny_dataset_5000.nospds --out .ignore/benchmark_results/headroom_audit_bunny --min-headroom-pct 1.000 --seed 1337` |

## Verdict: NOTHING TO LEARN

the per-view oracle beats SAH by only 0.686% (< 1.000% threshold).

| | Value |
|---|---:|
| views | 5000 |
| threshold (min headroom) | 1.000 % |
| oracle gain vs SAH | 0.6861 % |
| oracle gain vs best constant cell (view-dependence index) | 0.6989 % |

## Baseline rows (C / C_SAH per view; 1.00000 = SAH; lower is better)

| row | n | non-finite | mean | median | P10 | P90 | <= SAH | <= 0.99 SAH |
|---|---:|---:|---:|---:|---:|---:|---:|---:|
| oracle (per-view best cell) | 5000 | 0 | 0.99314 | 0.99435 | 0.98328 | 1.00090 | 84.94 % | 29.80 % |
| best constant cell (Y, t=0.44) | 5000 | 0 | 1.00013 | 1.00000 | 0.99574 | 1.00465 | 50.06 % | 0.08 % |
| spatial median (X, t=0.50) | 5000 | 0 | 1.02953 | 1.02798 | 1.01141 | 1.05077 | 0.98 % | 0.04 % |
| random finite cell (seed 1337) | 5000 | 0 | 1.03358 | 1.03184 | 1.00611 | 1.06361 | 4.58 % | 0.72 % |

## Label diagnostics

| | Value |
|---|---:|
| cells finite on every view | 121 / 153 |
| near-tie views (2nd best within 1 %) | 98.46 % |
| rejected (+inf) cells, X / Y / Z | 17.65 % / 15.69 % / 29.41 % |
