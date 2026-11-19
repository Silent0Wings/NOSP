# Nearest-cell versus blended cache lookup

Written by `nosp_cache_blend_compare`.

- Model: .ignore/benchmark_results/model2_great_circle/helix_256_e2000/model2_path.onnx
- Mesh: C:\Users\Gica\Github_Clones\NOSP-\external/3d/bunny.obj.txt (4968 triangles)
- Cell: position 0.050 R, angle 2.50 deg; held-out 500 poses; replay 2000 frames

## Held-out poses against live inference

| Bake | Cells | Mode | Coverage | Axis match on hits | Mean abs dt | P90 abs dt | Mean C_cached / C_live | P90 | Axis-split fallbacks |
|---|---|---|---|---|---|---|---|---|---|
| 512 | 512 | A nearest | 0.00 % | 0 of 0 | n/a | n/a | n/a | n/a | 0 |
| 512 | 512 | B blend | 0.00 % | 0 of 0 | n/a | n/a | n/a | n/a | 0 |
| 4096 | 4096 | A nearest | 6.40 % | 30 of 32 | 0.01353 | 0.03248 | 0.99994 | 1.00802 | 0 |
| 4096 | 4096 | B blend | 37.40 % | 183 of 187 | 0.01844 | 0.04261 | 0.99945 | 1.01199 | 0 |
| 32768 | 32345 | A nearest | 49.60 % | 240 of 248 | 0.01041 | 0.02440 | 1.00135 | 1.01031 | 0 |
| 32768 | 32345 | B blend | 97.00 % | 477 of 485 | 0.00867 | 0.01954 | 0.99966 | 1.00808 | 19 |
| 131072 | 77534 | A nearest | 91.40 % | 449 of 457 | 0.01056 | 0.02356 | 1.00004 | 1.01030 | 0 |
| 131072 | 77534 | B blend | 99.40 % | 489 of 497 | 0.00602 | 0.01270 | 0.99972 | 1.00740 | 39 |

## Great-circle replay

| Bake | Mode | Rule | Lookups | Hits | Live fallbacks | Answer changes per 100 frames | Axis flips per 100 frames |
|---|---|---|---|---|---|---|---|
| 512 | A nearest | none | 2000 | 19 | 1981 | 99.25 | 0.50 |
| 512 | A nearest | pose-delta | 334 | 3 | 331 | 16.65 | 0.50 |
| 512 | B blend | none | 2000 | 100 | 1900 | 95.40 | 0.50 |
| 512 | B blend | pose-delta | 334 | 16 | 318 | 16.30 | 0.50 |
| 4096 | A nearest | none | 2000 | 131 | 1869 | 95.10 | 0.60 |
| 4096 | A nearest | pose-delta | 334 | 24 | 310 | 16.65 | 0.50 |
| 4096 | B blend | none | 2000 | 771 | 1229 | 64.80 | 0.50 |
| 4096 | B blend | pose-delta | 334 | 131 | 203 | 13.50 | 0.40 |
| 32768 | A nearest | none | 2000 | 1158 | 842 | 55.40 | 0.60 |
| 32768 | A nearest | pose-delta | 334 | 196 | 138 | 16.60 | 0.50 |
| 32768 | B blend | none | 2000 | 1961 | 39 | 98.40 | 0.60 |
| 32768 | B blend | pose-delta | 334 | 329 | 5 | 16.65 | 0.50 |
| 131072 | A nearest | none | 2000 | 1922 | 78 | 29.15 | 0.50 |
| 131072 | A nearest | pose-delta | 334 | 324 | 10 | 16.60 | 0.50 |
| 131072 | B blend | none | 2000 | 1998 | 2 | 96.60 | 0.50 |
| 131072 | B blend | pose-delta | 334 | 334 | 0 | 16.65 | 0.50 |

## Lookup time, ns per lookup

| Bake | A nearest | B blend | Hit count (keeps the loops alive) |
|---|---|---|---|
| 512 | 47 | 646 | 0 |
| 4096 | 47 | 657 | 87600 |
| 32768 | 51 | 992 | 293200 |
| 131072 | 53 | 1198 | 381600 |
