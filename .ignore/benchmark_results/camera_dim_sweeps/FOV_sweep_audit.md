# Headroom Audit

**Tool:** `nosp_headroom_audit` (backlog `headroom-ceiling-precheck`)

| Input | Value |
|---|---|
| dataset | `.ignore\benchmark_results\camera_dim_sweeps\fov_45_p1.nospds` |
| dataset SHA-256 | `486a5b77c4f52d938487aa8f43a0b52ed059754219ec5c6936174c9491dbf973` |
| records | 250 (schema v2, CRC32 0xB50BF51C) |
| scene source | file |
| mesh SHA-256 | `e4bfe098950c61c42190fefe8f23ad7b469da8d5d488c8f8e28a0e0b00c4c88c` |
| triangles | 4968 |
| command | `nosp_headroom_audit --dataset .ignore\benchmark_results\camera_dim_sweeps\fov_45_p1.nospds --out .ignore\benchmark_results\camera_dim_sweeps\FOV_sweep_audit --min-headroom-pct 1.000 --seed 1337 --group-by file --datasets .ignore\benchmark_results\camera_dim_sweeps\fov_45_p1.nospds,.ignore\benchmark_results\camera_dim_sweeps\fov_20_p1.nospds,.ignore\benchmark_results\camera_dim_sweeps\fov_30_p1.nospds,.ignore\benchmark_results\camera_dim_sweeps\fov_60_p1.nospds,.ignore\benchmark_results\camera_dim_sweeps\fov_75_p1.nospds,.ignore\benchmark_results\camera_dim_sweeps\fov_90_p1.nospds,.ignore\benchmark_results\camera_dim_sweeps\fov_20_p2.nospds,.ignore\benchmark_results\camera_dim_sweeps\fov_30_p2.nospds,.ignore\benchmark_results\camera_dim_sweeps\fov_45_p2.nospds,.ignore\benchmark_results\camera_dim_sweeps\fov_60_p2.nospds,.ignore\benchmark_results\camera_dim_sweeps\fov_75_p2.nospds,.ignore\benchmark_results\camera_dim_sweeps\fov_90_p2.nospds --ci --ci-samples 2000 --ci-seed 1337 --transfer-regret --framing` |

## Verdict: NOTHING TO LEARN

the per-view oracle beats SAH by only 0.708% (< 1.000% threshold).

| | Value |
|---|---:|
| views | 250 |
| threshold (min headroom) | 1.000 % |
| oracle gain vs SAH | 0.7083 % |
| oracle gain vs best constant cell (view-dependence index) | 0.7286 % |

## Baseline rows (C / C_SAH per view; 1.00000 = SAH; lower is better)

| row | n | non-finite | mean | median | P10 | P90 | <= SAH | <= 0.99 SAH |
|---|---:|---:|---:|---:|---:|---:|---:|---:|
| oracle (per-view best cell) | 250 | 0 | 0.99292 | 0.99477 | 0.98196 | 1.00079 | 85.20 % | 31.20 % |
| best constant cell (Y, t=0.44) | 250 | 0 | 1.00020 | 1.00013 | 0.99580 | 1.00442 | 48.80 % | 0.00 % |
| spatial median (X, t=0.50) | 250 | 0 | 1.02936 | 1.02751 | 1.01078 | 1.05157 | 0.40 % | 0.00 % |
| random finite cell (seed 1337) | 250 | 0 | 1.03304 | 1.03222 | 1.00433 | 1.06287 | 4.40 % | 1.20 % |

## Label diagnostics

| | Value |
|---|---:|
| cells finite on every view | 121 / 153 |
| fixed cells with mean C/C_SAH < 1.000 | 0 of 121 scored |
| near-tie views (2nd best within 1 %) | 97.20 % |
| rejected (+inf) cells, X / Y / Z | 17.65 % / 15.69 % / 29.41 % |

## Opt-in statistics

Grouping: file; verdict columns: `point` = AuditHeadroom's rule, `CI verdict` = bootstrap lower bound >= threshold (B=2000, seed 1337; best constant re-selected per resample; gain = oracle vs best constant, % of C_SAH).

| group | views | oracle x SAH | gain vs best const | CI 95 % | point | CI verdict | phi mean | phi P10 | phi min |
|---|---:|---:|---:|---|---|---|---:|---:|---:|
| .ignore\benchmark_results\camera_dim_sweeps\fov_45_p1.nospds | 250 | 0.99292 | 0.729 % | [0.646, 0.816] % | nothing | not shown | 1.0000 | 1.0000 | 1.0000 |
| .ignore\benchmark_results\camera_dim_sweeps\fov_20_p1.nospds | 250 | 0.99318 | 0.752 % | [0.646, 0.866] % | nothing | not shown | 0.8119 | 0.7181 | 0.6783 |
| .ignore\benchmark_results\camera_dim_sweeps\fov_30_p1.nospds | 250 | 0.99440 | 0.578 % | [0.498, 0.662] % | nothing | not shown | 0.9997 | 1.0000 | 0.9909 |
| .ignore\benchmark_results\camera_dim_sweeps\fov_60_p1.nospds | 250 | 0.99195 | 0.837 % | [0.750, 0.932] % | nothing | not shown | 1.0000 | 1.0000 | 1.0000 |
| .ignore\benchmark_results\camera_dim_sweeps\fov_75_p1.nospds | 250 | 0.98919 | 1.108 % | [1.003, 1.219] % | LEARNABLE | LEARNABLE | 1.0000 | 1.0000 | 1.0000 |
| .ignore\benchmark_results\camera_dim_sweeps\fov_90_p1.nospds | 250 | 0.98767 | 1.257 % | [1.135, 1.382] % | LEARNABLE | LEARNABLE | 1.0000 | 1.0000 | 1.0000 |
| .ignore\benchmark_results\camera_dim_sweeps\fov_20_p2.nospds | 250 | 0.99476 | 0.542 % | [0.464, 0.619] % | nothing | not shown | 1.0000 | 1.0000 | 1.0000 |
| .ignore\benchmark_results\camera_dim_sweeps\fov_30_p2.nospds | 250 | 0.99437 | 0.578 % | [0.501, 0.650] % | nothing | not shown | 1.0000 | 1.0000 | 1.0000 |
| .ignore\benchmark_results\camera_dim_sweeps\fov_45_p2.nospds | 250 | 0.99292 | 0.729 % | [0.646, 0.816] % | nothing | not shown | 1.0000 | 1.0000 | 1.0000 |
| .ignore\benchmark_results\camera_dim_sweeps\fov_60_p2.nospds | 250 | 0.99077 | 0.909 % | [0.808, 1.013] % | nothing | not shown | 1.0000 | 1.0000 | 1.0000 |
| .ignore\benchmark_results\camera_dim_sweeps\fov_75_p2.nospds | 250 | 0.98836 | 1.158 % | [1.029, 1.281] % | LEARNABLE | LEARNABLE | 1.0000 | 1.0000 | 1.0000 |
| .ignore\benchmark_results\camera_dim_sweeps\fov_90_p2.nospds | 250 | 0.98520 | 1.477 % | [1.320, 1.643] % | LEARNABLE | LEARNABLE | 1.0000 | 1.0000 | 1.0000 |

phi = share of triangle centroids inside the view frustum (eye = pose, aim = scene centre, world-up; fovy and aspect from each group's own provenance); no occlusion, no near/far.

### Transfer regret rho_AB = mean_v[C(cell*_A(v)|B,v) / C(cell*_B(v)|B,v)] - 1

Row A = whose per-view best cell is applied, column B = whose view/costs it is applied to. 0 means the choice transfers. Views paired by viewpointId rank (equal group sizes required; NaN = not pairable). Best-cell agreement % is tie-sensitive and is not an information measure.

| A \ B | 0 | 1 | 2 | 3 | 4 | 5 | 6 | 7 | 8 | 9 | 10 | 11 |
|---|---:|---:|---:|---:|---:|---:|---:|---:|---:|---:|---:|---:|
| 0 (.ignore\benchmark_results\camera_dim_sweeps\fov_45_p1.nospds) | 0.00000 | 0.00629 | 0.00243 | 0.00563 | 0.00829 | 0.01081 | 0.00325 | 0.00243 | 0.00000 | 0.00281 | 0.00458 | 0.00690 |
| 1 (.ignore\benchmark_results\camera_dim_sweeps\fov_20_p1.nospds) | 0.00564 | 0.00000 | 0.00415 | 0.00779 | 0.00990 | 0.01264 | 0.00650 | 0.00588 | 0.00564 | 0.00598 | 0.00712 | 0.00940 |
| 2 (.ignore\benchmark_results\camera_dim_sweeps\fov_30_p1.nospds) | 0.00249 | 0.00461 | 0.00000 | 0.00457 | 0.00807 | 0.01011 | 0.00300 | 0.00264 | 0.00249 | 0.00310 | 0.00502 | 0.00698 |
| 3 (.ignore\benchmark_results\camera_dim_sweeps\fov_60_p1.nospds) | 0.00441 | 0.00804 | 0.00382 | 0.00000 | 0.00886 | 0.01164 | 0.00590 | 0.00531 | 0.00441 | 0.00519 | 0.00618 | 0.00807 |
| 4 (.ignore\benchmark_results\camera_dim_sweeps\fov_75_p1.nospds) | 0.00649 | 0.01043 | 0.00577 | 0.00797 | 0.00000 | 0.01381 | 0.00792 | 0.00745 | 0.00649 | 0.00727 | 0.00837 | 0.00932 |
| 5 (.ignore\benchmark_results\camera_dim_sweeps\fov_90_p1.nospds) | 0.00806 | 0.01228 | 0.00798 | 0.01062 | 0.01218 | 0.00000 | 0.00898 | 0.00869 | 0.00806 | 0.00857 | 0.00997 | 0.01205 |
| 6 (.ignore\benchmark_results\camera_dim_sweeps\fov_20_p2.nospds) | 0.00414 | 0.00738 | 0.00343 | 0.00717 | 0.00964 | 0.01262 | 0.00000 | 0.00206 | 0.00414 | 0.00637 | 0.00890 | 0.01218 |
| 7 (.ignore\benchmark_results\camera_dim_sweeps\fov_30_p2.nospds) | 0.00294 | 0.00643 | 0.00268 | 0.00577 | 0.00858 | 0.01167 | 0.00207 | 0.00000 | 0.00294 | 0.00402 | 0.00641 | 0.00840 |
| 8 (.ignore\benchmark_results\camera_dim_sweeps\fov_45_p2.nospds) | 0.00000 | 0.00629 | 0.00243 | 0.00563 | 0.00829 | 0.01081 | 0.00325 | 0.00243 | 0.00000 | 0.00281 | 0.00458 | 0.00690 |
| 9 (.ignore\benchmark_results\camera_dim_sweeps\fov_60_p2.nospds) | 0.00243 | 0.00665 | 0.00260 | 0.00580 | 0.00873 | 0.01076 | 0.00446 | 0.00334 | 0.00243 | 0.00000 | 0.00325 | 0.00568 |
| 10 (.ignore\benchmark_results\camera_dim_sweeps\fov_75_p2.nospds) | 0.00412 | 0.00860 | 0.00380 | 0.00695 | 0.00882 | 0.01135 | 0.00692 | 0.00556 | 0.00412 | 0.00340 | 0.00000 | 0.00437 |
| 11 (.ignore\benchmark_results\camera_dim_sweeps\fov_90_p2.nospds) | 0.00541 | 0.00993 | 0.00543 | 0.00779 | 0.01036 | 0.01376 | 0.00845 | 0.00703 | 0.00541 | 0.00462 | 0.00371 | 0.00000 |

