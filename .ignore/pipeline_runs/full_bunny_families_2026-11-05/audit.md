# Headroom Audit

**Tool:** `nosp_headroom_audit` (backlog `headroom-ceiling-precheck`)

| Input | Value |
|---|---|
| dataset | `C:\Users\Gica\Github_Clones\NOSP-\.ignore\pipeline_runs\full_bunny_families_2026-11-05\dataset.nospds` |
| dataset SHA-256 | `fbe884a277be4c1741f69482ddd7090918d90b1e807a111edc86acb80e2d995e` |
| records | 1000 (schema v2, CRC32 0xC25D7671) |
| scene source | file |
| mesh SHA-256 | `e4bfe098950c61c42190fefe8f23ad7b469da8d5d488c8f8e28a0e0b00c4c88c` |
| triangles | 4968 |
| command | `nosp_headroom_audit --dataset C:\Users\Gica\Github_Clones\NOSP-\.ignore\pipeline_runs\full_bunny_families_2026-11-05\dataset.nospds --out C:\Users\Gica\Github_Clones\NOSP-\.ignore\pipeline_runs\full_bunny_families_2026-11-05\audit --min-headroom-pct 1.000 --seed 1337` |

## Verdict: NOTHING TO LEARN

the per-view oracle beats SAH by only 0.679% (< 1.000% threshold).

| | Value |
|---|---:|
| views | 1000 |
| threshold (min headroom) | 1.000 % |
| oracle gain vs SAH | 0.6788 % |
| oracle gain vs best constant cell (view-dependence index) | 0.6890 % |

## Baseline rows (C / C_SAH per view; 1.00000 = SAH; lower is better)

| row | n | non-finite | mean | median | P10 | P90 | <= SAH | <= 0.99 SAH |
|---|---:|---:|---:|---:|---:|---:|---:|---:|
| oracle (per-view best cell) | 1000 | 0 | 0.99321 | 0.99443 | 0.98369 | 1.00066 | 87.30 % | 28.40 % |
| best constant cell (Y, t=0.44) | 1000 | 0 | 1.00010 | 0.99995 | 0.99581 | 1.00487 | 50.60 % | 0.20 % |
| spatial median (X, t=0.50) | 1000 | 0 | 1.02947 | 1.02799 | 1.01192 | 1.05173 | 0.70 % | 0.00 % |
| random finite cell (seed 1337) | 1000 | 0 | 1.03336 | 1.03057 | 1.00549 | 1.06387 | 4.70 % | 0.80 % |

## Label diagnostics

| | Value |
|---|---:|
| cells finite on every view | 121 / 153 |
| fixed cells with mean C/C_SAH < 1.000 | 0 of 121 scored |
| near-tie views (2nd best within 1 %) | 98.80 % |
| rejected (+inf) cells, X / Y / Z | 17.65 % / 15.69 % / 29.41 % |
