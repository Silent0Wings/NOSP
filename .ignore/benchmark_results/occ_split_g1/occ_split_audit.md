# nosp_occ_split audit (G1 headroom, Stage A depth-cut oracle)

Verdict: **FAIL** (primary: R=512, B=0.0025; every mesh must pass)

Seed 1337, 2048 views per mesh, fovy 45 deg. Gate: median P <= B, p95 P <= 0.02, p99 P <= 0.05, median S_ff >= 0.15.

## Meshes (winding check)

| mesh | tris | consistent | flipped | boundary edges | non-manifold | outward |
|---|---|---|---|---|---|---|
| bunny | 4968 | yes | 0 | 42 | 0 | yes |
| dragon_res4 | 11102 | yes | 332 | 0 | 803 | yes |

## Combinations

| mesh | R | B | n | feasible | med S_ff | med S_all | med P | p95 P | p99 P | max P | med S_ceil | med S_lossless | med t* | pass |
|---|---|---|---|---|---|---|---|---|---|---|---|---|---|---|
| bunny | 512 | 0.0025 | 2048 | 2042 | 0.039633 | 0.193237 | 0.0023888 | 0.00248948 | 0.00249696 | 0.00249987 | 0.19585 | 0.162401 | 0.76513 | NO |
| dragon_res4 | 512 | 0.0025 | 2048 | 2048 | 0.0339825 | 0.0905693 | 0.00242838 | 0.00249413 | 0.00249883 | 0.00249993 | 0.366862 | 0.351491 | 0.832154 | NO |

Failing combinations:

- bunny R=512 B=0.0025: median S_ff < floor; 
- dragon_res4 R=512 B=0.0025: median S_ff < floor; 

Notes: S_lossless here is the per-triangle P=0 reference (front-facing visible-pixel-free fraction, CeilingSkip at B=0), not the cluster Hi-Z reference of the plan. S_ceil is the best any per-triangle rule reaches at B. The tilted-oracle audit is not implemented (the library has no ExactTiltedCut); on a FAIL it is the next step.
