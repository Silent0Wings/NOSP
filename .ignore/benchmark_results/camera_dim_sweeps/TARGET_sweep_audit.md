# Headroom Audit

**Tool:** `nosp_headroom_audit` (backlog `headroom-ceiling-precheck`)

| Input | Value |
|---|---|
| dataset | `.ignore\benchmark_results\camera_dim_sweeps\target_ref.nospds` |
| dataset SHA-256 | `486a5b77c4f52d938487aa8f43a0b52ed059754219ec5c6936174c9491dbf973` |
| records | 250 (schema v2, CRC32 0xB50BF51C) |
| scene source | file |
| mesh SHA-256 | `e4bfe098950c61c42190fefe8f23ad7b469da8d5d488c8f8e28a0e0b00c4c88c` |
| triangles | 4968 |
| command | `nosp_headroom_audit --dataset .ignore\benchmark_results\camera_dim_sweeps\target_ref.nospds --out .ignore\benchmark_results\camera_dim_sweeps\TARGET_sweep_audit --min-headroom-pct 1.000 --seed 1337 --group-by file --datasets .ignore\benchmark_results\camera_dim_sweeps\target_ref.nospds,.ignore\benchmark_results\camera_dim_sweeps\target_d0.25_b0.nospds,.ignore\benchmark_results\camera_dim_sweeps\target_d0.25_b45.nospds,.ignore\benchmark_results\camera_dim_sweeps\target_d0.25_b90.nospds,.ignore\benchmark_results\camera_dim_sweeps\target_d0.25_b135.nospds,.ignore\benchmark_results\camera_dim_sweeps\target_d0.25_b180.nospds,.ignore\benchmark_results\camera_dim_sweeps\target_d0.25_b225.nospds,.ignore\benchmark_results\camera_dim_sweeps\target_d0.25_b270.nospds,.ignore\benchmark_results\camera_dim_sweeps\target_d0.25_b315.nospds,.ignore\benchmark_results\camera_dim_sweeps\target_d0.5_b0.nospds,.ignore\benchmark_results\camera_dim_sweeps\target_d0.5_b45.nospds,.ignore\benchmark_results\camera_dim_sweeps\target_d0.5_b90.nospds,.ignore\benchmark_results\camera_dim_sweeps\target_d0.5_b135.nospds,.ignore\benchmark_results\camera_dim_sweeps\target_d0.5_b180.nospds,.ignore\benchmark_results\camera_dim_sweeps\target_d0.5_b225.nospds,.ignore\benchmark_results\camera_dim_sweeps\target_d0.5_b270.nospds,.ignore\benchmark_results\camera_dim_sweeps\target_d0.5_b315.nospds,.ignore\benchmark_results\camera_dim_sweeps\target_d1_b0.nospds,.ignore\benchmark_results\camera_dim_sweeps\target_d1_b45.nospds,.ignore\benchmark_results\camera_dim_sweeps\target_d1_b90.nospds,.ignore\benchmark_results\camera_dim_sweeps\target_d1_b135.nospds,.ignore\benchmark_results\camera_dim_sweeps\target_d1_b180.nospds,.ignore\benchmark_results\camera_dim_sweeps\target_d1_b225.nospds,.ignore\benchmark_results\camera_dim_sweeps\target_d1_b270.nospds,.ignore\benchmark_results\camera_dim_sweeps\target_d1_b315.nospds --ci --ci-samples 2000 --ci-seed 1337 --transfer-regret --framing` |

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
| .ignore\benchmark_results\camera_dim_sweeps\target_ref.nospds | 250 | 0.99292 | 0.729 % | [0.646, 0.816] % | nothing | not shown | 1.0000 | 1.0000 | 1.0000 |
| .ignore\benchmark_results\camera_dim_sweeps\target_d0.25_b0.nospds | 250 | 0.99344 | 0.680 % | [0.603, 0.757] % | nothing | not shown | - | - | - |
| .ignore\benchmark_results\camera_dim_sweeps\target_d0.25_b45.nospds | 250 | 0.99364 | 0.660 % | [0.579, 0.738] % | nothing | not shown | - | - | - |
| .ignore\benchmark_results\camera_dim_sweeps\target_d0.25_b90.nospds | 250 | 0.99329 | 0.716 % | [0.638, 0.795] % | nothing | not shown | - | - | - |
| .ignore\benchmark_results\camera_dim_sweeps\target_d0.25_b135.nospds | 250 | 0.99357 | 0.665 % | [0.589, 0.746] % | nothing | not shown | - | - | - |
| .ignore\benchmark_results\camera_dim_sweeps\target_d0.25_b180.nospds | 250 | 0.99373 | 0.644 % | [0.568, 0.725] % | nothing | not shown | - | - | - |
| .ignore\benchmark_results\camera_dim_sweeps\target_d0.25_b225.nospds | 250 | 0.99319 | 0.674 % | [0.599, 0.757] % | nothing | not shown | - | - | - |
| .ignore\benchmark_results\camera_dim_sweeps\target_d0.25_b270.nospds | 250 | 0.99310 | 0.721 % | [0.639, 0.808] % | nothing | not shown | - | - | - |
| .ignore\benchmark_results\camera_dim_sweeps\target_d0.25_b315.nospds | 250 | 0.99311 | 0.692 % | [0.610, 0.780] % | nothing | not shown | - | - | - |
| .ignore\benchmark_results\camera_dim_sweeps\target_d0.5_b0.nospds | 250 | 0.99353 | 0.653 % | [0.573, 0.732] % | nothing | not shown | - | - | - |
| .ignore\benchmark_results\camera_dim_sweeps\target_d0.5_b45.nospds | 250 | 0.99305 | 0.679 % | [0.595, 0.765] % | nothing | not shown | - | - | - |
| .ignore\benchmark_results\camera_dim_sweeps\target_d0.5_b90.nospds | 250 | 0.99288 | 0.744 % | [0.658, 0.838] % | nothing | not shown | - | - | - |
| .ignore\benchmark_results\camera_dim_sweeps\target_d0.5_b135.nospds | 250 | 0.99372 | 0.629 % | [0.558, 0.709] % | nothing | not shown | - | - | - |
| .ignore\benchmark_results\camera_dim_sweeps\target_d0.5_b180.nospds | 250 | 0.99323 | 0.678 % | [0.603, 0.759] % | nothing | not shown | - | - | - |
| .ignore\benchmark_results\camera_dim_sweeps\target_d0.5_b225.nospds | 250 | 0.99326 | 0.719 % | [0.639, 0.801] % | nothing | not shown | - | - | - |
| .ignore\benchmark_results\camera_dim_sweeps\target_d0.5_b270.nospds | 250 | 0.99341 | 0.675 % | [0.591, 0.763] % | nothing | not shown | - | - | - |
| .ignore\benchmark_results\camera_dim_sweeps\target_d0.5_b315.nospds | 250 | 0.99301 | 0.702 % | [0.622, 0.786] % | nothing | not shown | - | - | - |
| .ignore\benchmark_results\camera_dim_sweeps\target_d1_b0.nospds | 250 | 0.98856 | 1.206 % | [1.073, 1.343] % | LEARNABLE | LEARNABLE | - | - | - |
| .ignore\benchmark_results\camera_dim_sweeps\target_d1_b45.nospds | 250 | 0.99095 | 0.979 % | [0.863, 1.101] % | nothing | not shown | - | - | - |
| .ignore\benchmark_results\camera_dim_sweeps\target_d1_b90.nospds | 250 | 0.98491 | 1.455 % | [1.278, 1.614] % | LEARNABLE | LEARNABLE | - | - | - |
| .ignore\benchmark_results\camera_dim_sweeps\target_d1_b135.nospds | 250 | 0.99053 | 0.993 % | [0.879, 1.113] % | nothing | not shown | - | - | - |
| .ignore\benchmark_results\camera_dim_sweeps\target_d1_b180.nospds | 250 | 0.98682 | 1.351 % | [1.220, 1.487] % | LEARNABLE | LEARNABLE | - | - | - |
| .ignore\benchmark_results\camera_dim_sweeps\target_d1_b225.nospds | 250 | 0.99161 | 0.863 % | [0.760, 0.968] % | nothing | not shown | - | - | - |
| .ignore\benchmark_results\camera_dim_sweeps\target_d1_b270.nospds | 250 | 0.98643 | 1.400 % | [1.252, 1.550] % | LEARNABLE | LEARNABLE | - | - | - |
| .ignore\benchmark_results\camera_dim_sweeps\target_d1_b315.nospds | 250 | 0.99211 | 0.786 % | [0.693, 0.885] % | nothing | not shown | - | - | - |

phi = share of triangle centroids inside the view frustum (eye = pose, aim = scene centre, world-up; fovy and aspect from each group's own provenance); no occlusion, no near/far.

phi not computed for:
- .ignore\benchmark_results\camera_dim_sweeps\target_d0.25_b0.nospds: roll / pan dataset (phi models a roll-0, pan-0 orbit only)
- .ignore\benchmark_results\camera_dim_sweeps\target_d0.25_b45.nospds: roll / pan dataset (phi models a roll-0, pan-0 orbit only)
- .ignore\benchmark_results\camera_dim_sweeps\target_d0.25_b90.nospds: roll / pan dataset (phi models a roll-0, pan-0 orbit only)
- .ignore\benchmark_results\camera_dim_sweeps\target_d0.25_b135.nospds: roll / pan dataset (phi models a roll-0, pan-0 orbit only)
- .ignore\benchmark_results\camera_dim_sweeps\target_d0.25_b180.nospds: roll / pan dataset (phi models a roll-0, pan-0 orbit only)
- .ignore\benchmark_results\camera_dim_sweeps\target_d0.25_b225.nospds: roll / pan dataset (phi models a roll-0, pan-0 orbit only)
- .ignore\benchmark_results\camera_dim_sweeps\target_d0.25_b270.nospds: roll / pan dataset (phi models a roll-0, pan-0 orbit only)
- .ignore\benchmark_results\camera_dim_sweeps\target_d0.25_b315.nospds: roll / pan dataset (phi models a roll-0, pan-0 orbit only)
- .ignore\benchmark_results\camera_dim_sweeps\target_d0.5_b0.nospds: roll / pan dataset (phi models a roll-0, pan-0 orbit only)
- .ignore\benchmark_results\camera_dim_sweeps\target_d0.5_b45.nospds: roll / pan dataset (phi models a roll-0, pan-0 orbit only)
- .ignore\benchmark_results\camera_dim_sweeps\target_d0.5_b90.nospds: roll / pan dataset (phi models a roll-0, pan-0 orbit only)
- .ignore\benchmark_results\camera_dim_sweeps\target_d0.5_b135.nospds: roll / pan dataset (phi models a roll-0, pan-0 orbit only)
- .ignore\benchmark_results\camera_dim_sweeps\target_d0.5_b180.nospds: roll / pan dataset (phi models a roll-0, pan-0 orbit only)
- .ignore\benchmark_results\camera_dim_sweeps\target_d0.5_b225.nospds: roll / pan dataset (phi models a roll-0, pan-0 orbit only)
- .ignore\benchmark_results\camera_dim_sweeps\target_d0.5_b270.nospds: roll / pan dataset (phi models a roll-0, pan-0 orbit only)
- .ignore\benchmark_results\camera_dim_sweeps\target_d0.5_b315.nospds: roll / pan dataset (phi models a roll-0, pan-0 orbit only)
- .ignore\benchmark_results\camera_dim_sweeps\target_d1_b0.nospds: roll / pan dataset (phi models a roll-0, pan-0 orbit only)
- .ignore\benchmark_results\camera_dim_sweeps\target_d1_b45.nospds: roll / pan dataset (phi models a roll-0, pan-0 orbit only)
- .ignore\benchmark_results\camera_dim_sweeps\target_d1_b90.nospds: roll / pan dataset (phi models a roll-0, pan-0 orbit only)
- .ignore\benchmark_results\camera_dim_sweeps\target_d1_b135.nospds: roll / pan dataset (phi models a roll-0, pan-0 orbit only)
- .ignore\benchmark_results\camera_dim_sweeps\target_d1_b180.nospds: roll / pan dataset (phi models a roll-0, pan-0 orbit only)
- .ignore\benchmark_results\camera_dim_sweeps\target_d1_b225.nospds: roll / pan dataset (phi models a roll-0, pan-0 orbit only)
- .ignore\benchmark_results\camera_dim_sweeps\target_d1_b270.nospds: roll / pan dataset (phi models a roll-0, pan-0 orbit only)
- .ignore\benchmark_results\camera_dim_sweeps\target_d1_b315.nospds: roll / pan dataset (phi models a roll-0, pan-0 orbit only)

### Transfer regret rho_AB = mean_v[C(cell*_A(v)|B,v) / C(cell*_B(v)|B,v)] - 1

Row A = whose per-view best cell is applied, column B = whose view/costs it is applied to. 0 means the choice transfers. Views paired by viewpointId rank (equal group sizes required; NaN = not pairable). Best-cell agreement % is tie-sensitive and is not an information measure.

| A \ B | 0 | 1 | 2 | 3 | 4 | 5 | 6 | 7 | 8 | 9 | 10 | 11 | 12 | 13 | 14 | 15 | 16 | 17 | 18 | 19 | 20 | 21 | 22 | 23 | 24 |
|---|---:|---:|---:|---:|---:|---:|---:|---:|---:|---:|---:|---:|---:|---:|---:|---:|---:|---:|---:|---:|---:|---:|---:|---:|---:|
| 0 (.ignore\benchmark_results\camera_dim_sweeps\target_ref.nospds) | 0.00000 | 0.00296 | 0.00395 | 0.00292 | 0.00392 | 0.00302 | 0.00416 | 0.00320 | 0.00418 | 0.00344 | 0.00307 | 0.00293 | 0.00302 | 0.00316 | 0.00316 | 0.00238 | 0.00286 | 0.00951 | 0.00777 | 0.01224 | 0.00612 | 0.00902 | 0.00668 | 0.00935 | 0.00692 |
| 1 (.ignore\benchmark_results\camera_dim_sweeps\target_d0.25_b0.nospds) | 0.00296 | 0.00000 | 0.00317 | 0.00342 | 0.00315 | 0.00284 | 0.00331 | 0.00383 | 0.00354 | 0.00308 | 0.00297 | 0.00359 | 0.00322 | 0.00342 | 0.00319 | 0.00317 | 0.00284 | 0.00860 | 0.00709 | 0.01170 | 0.00591 | 0.00882 | 0.00662 | 0.01089 | 0.00639 |
| 2 (.ignore\benchmark_results\camera_dim_sweeps\target_d0.25_b45.nospds) | 0.00364 | 0.00314 | 0.00000 | 0.00281 | 0.00313 | 0.00357 | 0.00344 | 0.00315 | 0.00328 | 0.00394 | 0.00360 | 0.00361 | 0.00327 | 0.00329 | 0.00358 | 0.00377 | 0.00337 | 0.00937 | 0.00729 | 0.01266 | 0.00611 | 0.00884 | 0.00653 | 0.01088 | 0.00712 |
| 3 (.ignore\benchmark_results\camera_dim_sweeps\target_d0.25_b90.nospds) | 0.00289 | 0.00347 | 0.00303 | 0.00000 | 0.00331 | 0.00368 | 0.00332 | 0.00183 | 0.00321 | 0.00317 | 0.00335 | 0.00321 | 0.00345 | 0.00321 | 0.00366 | 0.00324 | 0.00333 | 0.00905 | 0.00712 | 0.01198 | 0.00601 | 0.00868 | 0.00637 | 0.01058 | 0.00644 |
| 4 (.ignore\benchmark_results\camera_dim_sweeps\target_d0.25_b135.nospds) | 0.00417 | 0.00301 | 0.00261 | 0.00318 | 0.00000 | 0.00387 | 0.00295 | 0.00341 | 0.00339 | 0.00392 | 0.00383 | 0.00391 | 0.00388 | 0.00344 | 0.00406 | 0.00465 | 0.00343 | 0.00844 | 0.00728 | 0.01271 | 0.00644 | 0.00982 | 0.00693 | 0.01123 | 0.00764 |
| 5 (.ignore\benchmark_results\camera_dim_sweeps\target_d0.25_b180.nospds) | 0.00307 | 0.00262 | 0.00328 | 0.00388 | 0.00338 | 0.00000 | 0.00314 | 0.00399 | 0.00347 | 0.00332 | 0.00333 | 0.00379 | 0.00300 | 0.00360 | 0.00334 | 0.00403 | 0.00327 | 0.00908 | 0.00700 | 0.01207 | 0.00622 | 0.00973 | 0.00646 | 0.01075 | 0.00635 |
| 6 (.ignore\benchmark_results\camera_dim_sweeps\target_d0.25_b225.nospds) | 0.00415 | 0.00347 | 0.00317 | 0.00352 | 0.00279 | 0.00315 | 0.00000 | 0.00333 | 0.00266 | 0.00397 | 0.00356 | 0.00419 | 0.00337 | 0.00332 | 0.00396 | 0.00429 | 0.00382 | 0.00783 | 0.00600 | 0.01120 | 0.00676 | 0.01103 | 0.00746 | 0.01208 | 0.00672 |
| 7 (.ignore\benchmark_results\camera_dim_sweeps\target_d0.25_b270.nospds) | 0.00362 | 0.00448 | 0.00347 | 0.00213 | 0.00390 | 0.00393 | 0.00346 | 0.00000 | 0.00348 | 0.00402 | 0.00378 | 0.00375 | 0.00390 | 0.00406 | 0.00346 | 0.00381 | 0.00379 | 0.00956 | 0.00663 | 0.01045 | 0.00640 | 0.01024 | 0.00797 | 0.01265 | 0.00801 |
| 8 (.ignore\benchmark_results\camera_dim_sweeps\target_d0.25_b315.nospds) | 0.00418 | 0.00348 | 0.00301 | 0.00342 | 0.00354 | 0.00375 | 0.00298 | 0.00335 | 0.00000 | 0.00412 | 0.00359 | 0.00435 | 0.00354 | 0.00395 | 0.00361 | 0.00429 | 0.00401 | 0.00986 | 0.00643 | 0.01080 | 0.00620 | 0.01005 | 0.00729 | 0.01271 | 0.00737 |
| 9 (.ignore\benchmark_results\camera_dim_sweeps\target_d0.5_b0.nospds) | 0.00334 | 0.00342 | 0.00373 | 0.00350 | 0.00397 | 0.00334 | 0.00415 | 0.00354 | 0.00405 | 0.00000 | 0.00323 | 0.00374 | 0.00353 | 0.00356 | 0.00373 | 0.00406 | 0.00330 | 0.00993 | 0.00790 | 0.01184 | 0.00576 | 0.00871 | 0.00699 | 0.01163 | 0.00729 |
| 10 (.ignore\benchmark_results\camera_dim_sweeps\target_d0.5_b45.nospds) | 0.00278 | 0.00313 | 0.00353 | 0.00317 | 0.00351 | 0.00325 | 0.00352 | 0.00327 | 0.00340 | 0.00299 | 0.00000 | 0.00332 | 0.00282 | 0.00334 | 0.00373 | 0.00343 | 0.00300 | 0.01009 | 0.00776 | 0.01201 | 0.00538 | 0.00842 | 0.00597 | 0.01051 | 0.00707 |
| 11 (.ignore\benchmark_results\camera_dim_sweeps\target_d0.5_b90.nospds) | 0.00297 | 0.00324 | 0.00332 | 0.00304 | 0.00357 | 0.00392 | 0.00410 | 0.00350 | 0.00413 | 0.00335 | 0.00312 | 0.00000 | 0.00316 | 0.00341 | 0.00322 | 0.00314 | 0.00289 | 0.00967 | 0.00597 | 0.01035 | 0.00510 | 0.00966 | 0.00651 | 0.01134 | 0.00716 |
| 12 (.ignore\benchmark_results\camera_dim_sweeps\target_d0.5_b135.nospds) | 0.00300 | 0.00295 | 0.00304 | 0.00331 | 0.00344 | 0.00295 | 0.00331 | 0.00355 | 0.00333 | 0.00317 | 0.00276 | 0.00334 | 0.00000 | 0.00333 | 0.00315 | 0.00338 | 0.00314 | 0.00798 | 0.00589 | 0.01165 | 0.00605 | 0.00998 | 0.00599 | 0.01015 | 0.00568 |
| 13 (.ignore\benchmark_results\camera_dim_sweeps\target_d0.5_b180.nospds) | 0.00284 | 0.00291 | 0.00299 | 0.00289 | 0.00294 | 0.00341 | 0.00324 | 0.00328 | 0.00323 | 0.00341 | 0.00327 | 0.00349 | 0.00328 | 0.00000 | 0.00327 | 0.00318 | 0.00328 | 0.00901 | 0.00677 | 0.01096 | 0.00543 | 0.00882 | 0.00725 | 0.01175 | 0.00734 |
| 14 (.ignore\benchmark_results\camera_dim_sweeps\target_d0.5_b225.nospds) | 0.00300 | 0.00308 | 0.00344 | 0.00359 | 0.00380 | 0.00336 | 0.00427 | 0.00343 | 0.00396 | 0.00380 | 0.00384 | 0.00310 | 0.00335 | 0.00352 | 0.00000 | 0.00361 | 0.00323 | 0.00814 | 0.00615 | 0.01075 | 0.00620 | 0.01074 | 0.00808 | 0.01306 | 0.00713 |
| 15 (.ignore\benchmark_results\camera_dim_sweeps\target_d0.5_b270.nospds) | 0.00204 | 0.00297 | 0.00349 | 0.00298 | 0.00380 | 0.00333 | 0.00390 | 0.00317 | 0.00380 | 0.00361 | 0.00333 | 0.00324 | 0.00317 | 0.00327 | 0.00340 | 0.00000 | 0.00299 | 0.00938 | 0.00644 | 0.01161 | 0.00584 | 0.00882 | 0.00623 | 0.01034 | 0.00621 |
| 16 (.ignore\benchmark_results\camera_dim_sweeps\target_d0.5_b315.nospds) | 0.00272 | 0.00320 | 0.00327 | 0.00342 | 0.00350 | 0.00337 | 0.00389 | 0.00353 | 0.00395 | 0.00369 | 0.00329 | 0.00339 | 0.00331 | 0.00364 | 0.00331 | 0.00331 | 0.00000 | 0.00929 | 0.00698 | 0.01018 | 0.00522 | 0.00887 | 0.00742 | 0.01275 | 0.00810 |
| 17 (.ignore\benchmark_results\camera_dim_sweeps\target_d1_b0.nospds) | 0.00749 | 0.00710 | 0.00741 | 0.00744 | 0.00708 | 0.00674 | 0.00695 | 0.00764 | 0.00757 | 0.00722 | 0.00757 | 0.00756 | 0.00646 | 0.00685 | 0.00715 | 0.00803 | 0.00803 | 0.00000 | 0.00719 | 0.01682 | 0.01266 | 0.01701 | 0.01217 | 0.01384 | 0.00732 |
| 18 (.ignore\benchmark_results\camera_dim_sweeps\target_d1_b45.nospds) | 0.00683 | 0.00673 | 0.00623 | 0.00673 | 0.00625 | 0.00661 | 0.00609 | 0.00615 | 0.00618 | 0.00660 | 0.00660 | 0.00660 | 0.00594 | 0.00694 | 0.00602 | 0.00650 | 0.00658 | 0.00806 | 0.00000 | 0.01009 | 0.00816 | 0.01568 | 0.01201 | 0.01741 | 0.00968 |
| 19 (.ignore\benchmark_results\camera_dim_sweeps\target_d1_b90.nospds) | 0.00844 | 0.00828 | 0.00809 | 0.00837 | 0.00801 | 0.00798 | 0.00750 | 0.00750 | 0.00711 | 0.00774 | 0.00848 | 0.00830 | 0.00851 | 0.00839 | 0.00763 | 0.00800 | 0.00750 | 0.01392 | 0.00875 | 0.00000 | 0.00863 | 0.01520 | 0.01545 | 0.02609 | 0.01479 |
| 20 (.ignore\benchmark_results\camera_dim_sweeps\target_d1_b135.nospds) | 0.00491 | 0.00489 | 0.00487 | 0.00555 | 0.00563 | 0.00545 | 0.00577 | 0.00519 | 0.00557 | 0.00511 | 0.00490 | 0.00462 | 0.00548 | 0.00524 | 0.00526 | 0.00514 | 0.00453 | 0.01484 | 0.00743 | 0.00948 | 0.00000 | 0.00783 | 0.00844 | 0.01498 | 0.01074 |
| 21 (.ignore\benchmark_results\camera_dim_sweeps\target_d1_b180.nospds) | 0.00691 | 0.00633 | 0.00612 | 0.00699 | 0.00732 | 0.00747 | 0.00800 | 0.00744 | 0.00703 | 0.00640 | 0.00643 | 0.00679 | 0.00730 | 0.00735 | 0.00783 | 0.00745 | 0.00693 | 0.01777 | 0.01399 | 0.01749 | 0.00735 | 0.00000 | 0.00670 | 0.01233 | 0.01212 |
| 22 (.ignore\benchmark_results\camera_dim_sweeps\target_d1_b225.nospds) | 0.00620 | 0.00591 | 0.00541 | 0.00564 | 0.00620 | 0.00634 | 0.00671 | 0.00674 | 0.00631 | 0.00606 | 0.00558 | 0.00613 | 0.00594 | 0.00700 | 0.00737 | 0.00614 | 0.00628 | 0.01434 | 0.01284 | 0.01966 | 0.00962 | 0.00765 | 0.00000 | 0.00756 | 0.00748 |
| 23 (.ignore\benchmark_results\camera_dim_sweeps\target_d1_b270.nospds) | 0.00641 | 0.00739 | 0.00700 | 0.00659 | 0.00715 | 0.00726 | 0.00823 | 0.00820 | 0.00824 | 0.00743 | 0.00698 | 0.00740 | 0.00672 | 0.00803 | 0.00837 | 0.00732 | 0.00816 | 0.01344 | 0.01452 | 0.02519 | 0.01275 | 0.01234 | 0.00624 | 0.00000 | 0.00689 |
| 24 (.ignore\benchmark_results\camera_dim_sweeps\target_d1_b315.nospds) | 0.00583 | 0.00614 | 0.00612 | 0.00595 | 0.00594 | 0.00567 | 0.00630 | 0.00648 | 0.00640 | 0.00575 | 0.00614 | 0.00637 | 0.00513 | 0.00655 | 0.00632 | 0.00623 | 0.00698 | 0.00758 | 0.00969 | 0.01917 | 0.01127 | 0.01390 | 0.00741 | 0.00809 | 0.00000 |

