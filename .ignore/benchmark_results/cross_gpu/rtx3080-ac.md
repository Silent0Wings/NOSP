# Cross-GPU transfer benchmark: rtx3080-ac

Compare machines by ranking and qualitative conclusions only; no cross-machine ratios.

## Metadata
| Item | Value |
|---|---|
| Date | 2026-11-07 03:08:53 |
| GL renderer (from the demo) | NVIDIA GeForce RTX 3080 Laptop GPU/PCIe/SSE2 |
| GPU (WMI) | Meta Virtual Monitor, driver 11.1.45.729, x @  Hz |
| GPU (WMI) | NVIDIA GeForce RTX 3080 Laptop GPU, driver 32.0.16.1088, x @  Hz |
| GPU (WMI) | AMD Radeon(TM) Graphics, driver 31.0.21924.61, 2560x1440 @ 165 Hz |
| CPU | AMD Ryzen 9 5900HS with Radeon Graphics (8 cores / 16 threads) |
| OS | Microsoft Windows 11 Pro build 26200 |
| Power plan | Power Scheme GUID: 27fa6203-3987-4dcc-918d-748559d549ec  (Performance) |
| AC / battery | AC (battery status 2, charge 58 %) |
| Git | 847e0ecd (dirty tree) |
| Demo exe | C:\Users\Gica\Github_Clones\NOSP-\build-variants\dgpu\examples\spatial_indexing\nosp_neural_index_demo.exe, sha256[0..16] 0A016639B99284D8, built 2026-11-07 02:59 |
| Procedure | 30 s warm-up, 5 passes, 1200 recorded frames per run, --bench-gpu timer, matrix: 10k_cap500, 10k_cap1000, 10k_cap2000, 1k_default |
| Not captured | GPU clocks / temperature / utilisation and GetRenderWidth/Height (the demo report does not print them): record by hand and check equal render size across machines |

## Per-pass results (ms)
| Config | Pass | Total mean | Total p50 | Total p95 | GPU Bunnies mean | GPU Period mean | Lows line |
|---|---|---|---|---|---|---|---|
| 10k_cap1000 | 1 | 6.5634 | 6.2386 | 8.3809 | 1.0997 | 6.5633 | Total Frame lows (n=1200): 1% low 13.7305 ms = 72.8 FPS (mean of worst 12) | 0.1% low 15.5141 ms = 64.5 FPS (worst 2) | SD 1.1765 ms CV 0.1793 |
| 10k_cap1000 | 2 | 6.3757 | 6.1903 | 7.5076 | 1.0994 | 6.3763 | Total Frame lows (n=1200): 1% low 12.2084 ms = 81.9 FPS (mean of worst 12) | 0.1% low 15.0101 ms = 66.6 FPS (worst 2) | SD 0.8363 ms CV 0.1312 |
| 10k_cap1000 | 3 | 6.1845 | 5.7491 | 8.6176 | 1.0996 | 6.1843 | Total Frame lows (n=1200): 1% low 16.7176 ms = 59.8 FPS (mean of worst 12) | 0.1% low 35.5569 ms = 28.1 FPS (worst 2) | SD 1.7709 ms CV 0.2863 |
| 10k_cap1000 | 4 | 6.1686 | 5.9861 | 7.2619 | 1.0998 | 6.1688 | Total Frame lows (n=1200): 1% low 10.4206 ms = 96.0 FPS (mean of worst 12) | 0.1% low 12.3845 ms = 80.7 FPS (worst 2) | SD 0.6627 ms CV 0.1074 |
| 10k_cap1000 | 5 | 7.0498 | 6.7620 | 8.6585 | 1.1003 | 7.0504 | Total Frame lows (n=1200): 1% low 14.8958 ms = 67.1 FPS (mean of worst 12) | 0.1% low 24.7008 ms = 40.5 FPS (worst 2) | SD 1.1955 ms CV 0.1696 |
| 10k_cap2000 | 1 | 12.3951 | 12.0407 | 14.9222 | 3.7259 | 12.3962 | Total Frame lows (n=1200): 1% low 19.9916 ms = 50.0 FPS (mean of worst 12) | 0.1% low 23.1450 ms = 43.2 FPS (worst 2) | SD 1.4088 ms CV 0.1137 |
| 10k_cap2000 | 2 | 10.9205 | 10.6372 | 12.4027 | 3.4444 | 10.9214 | Total Frame lows (n=1200): 1% low 17.9432 ms = 55.7 FPS (mean of worst 12) | 0.1% low 22.5943 ms = 44.3 FPS (worst 2) | SD 1.0618 ms CV 0.0972 |
| 10k_cap2000 | 3 | 11.0598 | 10.7548 | 12.5581 | 3.4803 | 11.0601 | Total Frame lows (n=1200): 1% low 21.2672 ms = 47.0 FPS (mean of worst 12) | 0.1% low 33.3195 ms = 30.0 FPS (worst 2) | SD 1.4936 ms CV 0.1350 |
| 10k_cap2000 | 4 | 11.5999 | 11.1597 | 14.1629 | 3.6013 | 11.6001 | Total Frame lows (n=1200): 1% low 20.1482 ms = 49.6 FPS (mean of worst 12) | 0.1% low 24.6635 ms = 40.5 FPS (worst 2) | SD 1.4436 ms CV 0.1244 |
| 10k_cap2000 | 5 | 12.2513 | 11.5678 | 16.5333 | 3.7509 | 12.2540 | Total Frame lows (n=1200): 1% low 22.8446 ms = 43.8 FPS (mean of worst 12) | 0.1% low 26.2740 ms = 38.1 FPS (worst 2) | SD 1.9892 ms CV 0.1624 |
| 10k_cap500 | 1 | 3.4813 | 3.3933 | 3.9340 | 0.5512 | 3.4816 | Total Frame lows (n=1200): 1% low 7.1448 ms = 140.0 FPS (mean of worst 12) | 0.1% low 8.6093 ms = 116.2 FPS (worst 2) | SD 0.4815 ms CV 0.1383 |
| 10k_cap500 | 2 | 3.8915 | 3.7668 | 4.7518 | 0.5515 | 3.8922 | Total Frame lows (n=1200): 1% low 6.9795 ms = 143.3 FPS (mean of worst 12) | 0.1% low 8.8479 ms = 113.0 FPS (worst 2) | SD 0.5123 ms CV 0.1317 |
| 10k_cap500 | 3 | 4.0734 | 3.7842 | 5.6153 | 0.5515 | 4.0742 | Total Frame lows (n=1200): 1% low 12.4247 ms = 80.5 FPS (mean of worst 12) | 0.1% low 25.9530 ms = 38.5 FPS (worst 2) | SD 1.2648 ms CV 0.3105 |
| 10k_cap500 | 4 | 4.1524 | 3.9153 | 5.3942 | 0.5508 | 4.1544 | Total Frame lows (n=1200): 1% low 11.4813 ms = 87.1 FPS (mean of worst 12) | 0.1% low 18.4123 ms = 54.3 FPS (worst 2) | SD 1.0312 ms CV 0.2483 |
| 10k_cap500 | 5 | 4.5142 | 4.1113 | 7.1068 | 0.5512 | 4.5150 | Total Frame lows (n=1200): 1% low 11.7480 ms = 85.1 FPS (mean of worst 12) | 0.1% low 21.1035 ms = 47.4 FPS (worst 2) | SD 1.3304 ms CV 0.2947 |
| 1k_default | 1 | 6.1177 | 5.8146 | 8.0942 | 1.1392 | 6.1183 | Total Frame lows (n=1200): 1% low 11.7223 ms = 85.3 FPS (mean of worst 12) | 0.1% low 13.7340 ms = 72.8 FPS (worst 2) | SD 0.9927 ms CV 0.1623 |
| 1k_default | 2 | 6.1018 | 5.9625 | 6.9945 | 1.1395 | 6.1020 | Total Frame lows (n=1200): 1% low 11.8684 ms = 84.3 FPS (mean of worst 12) | 0.1% low 16.7202 ms = 59.8 FPS (worst 2) | SD 0.7914 ms CV 0.1297 |
| 1k_default | 3 | 6.3070 | 6.0745 | 7.8669 | 1.1392 | 6.3072 | Total Frame lows (n=1200): 1% low 12.6468 ms = 79.1 FPS (mean of worst 12) | 0.1% low 15.0717 ms = 66.3 FPS (worst 2) | SD 0.9770 ms CV 0.1549 |
| 1k_default | 4 | 6.0255 | 5.8437 | 6.9109 | 1.1391 | 6.0272 | Total Frame lows (n=1200): 1% low 11.9492 ms = 83.7 FPS (mean of worst 12) | 0.1% low 14.5274 ms = 68.8 FPS (worst 2) | SD 0.8733 ms CV 0.1449 |
| 1k_default | 5 | 6.4208 | 6.1759 | 8.0700 | 1.1391 | 6.4219 | Total Frame lows (n=1200): 1% low 12.6115 ms = 79.3 FPS (mean of worst 12) | 0.1% low 18.8392 ms = 53.1 FPS (worst 2) | SD 1.0412 ms CV 0.1622 |

## Per-config summary over passes (median of per-pass means, ms)
| Config | Total mean (median of passes) | GPU Bunnies (median of passes) | Passes |
|---|---|---|---|
| 10k_cap500 | 4.0734 | 0.5512 | 5 |
| 10k_cap1000 | 6.3757 | 1.0997 | 5 |
| 10k_cap2000 | 11.5999 | 3.6013 | 5 |
| 1k_default | 6.1177 | 1.1392 | 5 |

