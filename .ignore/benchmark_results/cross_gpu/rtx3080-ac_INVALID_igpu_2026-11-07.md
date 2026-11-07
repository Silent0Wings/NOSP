# Cross-GPU transfer benchmark: rtx3080-ac

> **INVALID: a run rendered on a GPU that does not contain 'RTX 3080' (renderer: AMD Radeon(TM) Graphics).**

Compare machines by ranking and qualitative conclusions only; no cross-machine ratios.

## Metadata
| Item | Value |
|---|---|
| Date | 2026-11-07 02:56:50 |
| GL renderer (from the demo) | AMD Radeon(TM) Graphics |
| GPU (WMI) | Meta Virtual Monitor, driver 11.1.45.729, x @  Hz |
| GPU (WMI) | NVIDIA GeForce RTX 3080 Laptop GPU, driver 32.0.16.1088, x @  Hz |
| GPU (WMI) | AMD Radeon(TM) Graphics, driver 31.0.21924.61, 2560x1440 @ 165 Hz |
| CPU | AMD Ryzen 9 5900HS with Radeon Graphics (8 cores / 16 threads) |
| OS | Microsoft Windows 11 Pro build 26200 |
| Power plan | Power Scheme GUID: 27fa6203-3987-4dcc-918d-748559d549ec  (Performance) |
| AC / battery | AC (battery status 2, charge 58 %) |
| Git | 847e0ecd (dirty tree) |
| Demo exe | C:\Users\Gica\Github_Clones\NOSP-\build\examples\spatial_indexing\nosp_neural_index_demo.exe, sha256[0..16] 12C667FD8F441F7C, built 2026-11-05 07:41 |
| Procedure | 30 s warm-up, 5 passes, 1200 recorded frames per run, --bench-gpu timer, matrix: 10k_cap500, 10k_cap1000, 10k_cap2000, 1k_default |
| Not captured | GPU clocks / temperature / utilisation and GetRenderWidth/Height (the demo report does not print them): record by hand and check equal render size across machines |

## Per-pass results (ms)
| Config | Pass | Total mean | Total p50 | Total p95 | GPU Bunnies mean | GPU Period mean | Lows line |
|---|---|---|---|---|---|---|---|
| 10k_cap1000 | 1 | 16.4031 | 16.3266 | 16.8677 | 7.8024 | 16.3731 | Total Frame lows (n=1200): 1% low 18.6729 ms = 53.6 FPS (mean of worst 12) | 0.1% low 20.1743 ms = 49.6 FPS (worst 2) | SD 0.3416 ms CV 0.0208 |
| 10k_cap1000 | 2 | 16.4755 | 16.3842 | 16.9766 | 7.8037 | 16.4452 | Total Frame lows (n=1200): 1% low 19.8500 ms = 50.4 FPS (mean of worst 12) | 0.1% low 24.9137 ms = 40.1 FPS (worst 2) | SD 0.6181 ms CV 0.0375 |
| 10k_cap1000 | 3 | 16.4206 | 16.3096 | 17.0803 | 7.8055 | 16.3899 | Total Frame lows (n=1200): 1% low 18.8457 ms = 53.1 FPS (mean of worst 12) | 0.1% low 20.0555 ms = 49.9 FPS (worst 2) | SD 0.4160 ms CV 0.0253 |
| 10k_cap1000 | 4 | 16.5353 | 16.3336 | 17.7278 | 7.8051 | 16.5044 | Total Frame lows (n=1200): 1% low 20.5501 ms = 48.7 FPS (mean of worst 12) | 0.1% low 25.9686 ms = 38.5 FPS (worst 2) | SD 0.7785 ms CV 0.0471 |
| 10k_cap1000 | 5 | 16.9059 | 16.4515 | 19.1229 | 7.8073 | 16.8765 | Total Frame lows (n=1200): 1% low 24.6942 ms = 40.5 FPS (mean of worst 12) | 0.1% low 38.2298 ms = 26.2 FPS (worst 2) | SD 1.4932 ms CV 0.0883 |
| 10k_cap2000 | 1 | 32.2502 | 32.1425 | 33.0552 | 15.6280 | 32.1892 | Total Frame lows (n=1200): 1% low 36.1591 ms = 27.7 FPS (mean of worst 12) | 0.1% low 43.0609 ms = 23.2 FPS (worst 2) | SD 0.8439 ms CV 0.0262 |
| 10k_cap2000 | 2 | 32.6962 | 32.2479 | 34.5683 | 15.6590 | 32.6266 | Total Frame lows (n=1200): 1% low 57.7200 ms = 17.3 FPS (mean of worst 12) | 0.1% low 89.3413 ms = 11.2 FPS (worst 2) | SD 3.4822 ms CV 0.1065 |
| 10k_cap2000 | 3 | 32.4673 | 32.1683 | 34.3996 | 15.6266 | 32.4063 | Total Frame lows (n=1200): 1% low 37.8238 ms = 26.4 FPS (mean of worst 12) | 0.1% low 40.3334 ms = 24.8 FPS (worst 2) | SD 0.9694 ms CV 0.0299 |
| 10k_cap2000 | 4 | 32.2325 | 31.9909 | 33.6912 | 15.6315 | 32.1749 | Total Frame lows (n=1200): 1% low 39.5462 ms = 25.3 FPS (mean of worst 12) | 0.1% low 51.5429 ms = 19.4 FPS (worst 2) | SD 1.3519 ms CV 0.0419 |
| 10k_cap2000 | 5 | 35.6414 | 32.7676 | 45.5482 | 17.0315 | 35.5784 | Total Frame lows (n=1200): 1% low 79.9087 ms = 12.5 FPS (mean of worst 12) | 0.1% low 140.9964 ms = 7.1 FPS (worst 2) | SD 7.5818 ms CV 0.2127 |
| 10k_cap500 | 1 | 8.6194 | 8.5433 | 9.0365 | 3.8990 | 8.6037 | Total Frame lows (n=1200): 1% low 13.3627 ms = 74.8 FPS (mean of worst 12) | 0.1% low 18.6653 ms = 53.6 FPS (worst 2) | SD 0.7021 ms CV 0.0815 |
| 10k_cap500 | 2 | 8.6593 | 8.4966 | 9.7384 | 3.9033 | 8.6429 | Total Frame lows (n=1200): 1% low 13.6949 ms = 73.0 FPS (mean of worst 12) | 0.1% low 22.1592 ms = 45.1 FPS (worst 2) | SD 0.8375 ms CV 0.0967 |
| 10k_cap500 | 3 | 8.5943 | 8.5099 | 9.2217 | 3.9010 | 8.5782 | Total Frame lows (n=1200): 1% low 10.4527 ms = 95.7 FPS (mean of worst 12) | 0.1% low 10.7429 ms = 93.1 FPS (worst 2) | SD 0.3483 ms CV 0.0405 |
| 10k_cap500 | 4 | 9.1480 | 8.6463 | 11.4860 | 3.8961 | 9.1319 | Total Frame lows (n=1200): 1% low 13.9816 ms = 71.5 FPS (mean of worst 12) | 0.1% low 16.0771 ms = 62.2 FPS (worst 2) | SD 1.1143 ms CV 0.1218 |
| 10k_cap500 | 5 | 9.0514 | 8.5939 | 11.0712 | 3.8967 | 9.0349 | Total Frame lows (n=1200): 1% low 12.7946 ms = 78.2 FPS (mean of worst 12) | 0.1% low 14.2378 ms = 70.2 FPS (worst 2) | SD 0.9568 ms CV 0.1057 |
| 1k_default | 1 | 16.4445 | 16.3301 | 17.0558 | 7.8027 | 16.4153 | Total Frame lows (n=1200): 1% low 20.7583 ms = 48.2 FPS (mean of worst 12) | 0.1% low 26.6770 ms = 37.5 FPS (worst 2) | SD 0.7737 ms CV 0.0470 |
| 1k_default | 2 | 16.3845 | 16.3195 | 16.7572 | 7.8035 | 16.3547 | Total Frame lows (n=1200): 1% low 20.0069 ms = 50.0 FPS (mean of worst 12) | 0.1% low 30.2280 ms = 33.1 FPS (worst 2) | SD 0.8081 ms CV 0.0493 |
| 1k_default | 3 | 16.6388 | 16.3944 | 17.8686 | 7.8211 | 16.6105 | Total Frame lows (n=1200): 1% low 26.8298 ms = 37.3 FPS (mean of worst 12) | 0.1% low 48.0925 ms = 20.8 FPS (worst 2) | SD 1.6932 ms CV 0.1018 |
| 1k_default | 4 | 19.0522 | 17.4342 | 25.4924 | 8.9668 | 19.0165 | Total Frame lows (n=1200): 1% low 58.1159 ms = 17.2 FPS (mean of worst 12) | 0.1% low 93.9194 ms = 10.6 FPS (worst 2) | SD 5.7169 ms CV 0.3001 |
| 1k_default | 5 | 21.4505 | 21.1832 | 28.7485 | 10.1100 | 21.4137 | Total Frame lows (n=1200): 1% low 47.6909 ms = 21.0 FPS (mean of worst 12) | 0.1% low 63.0434 ms = 15.9 FPS (worst 2) | SD 5.0256 ms CV 0.2343 |

## Per-config summary over passes (median of per-pass means, ms)
| Config | Total mean (median of passes) | GPU Bunnies (median of passes) | Passes |
|---|---|---|---|
| 10k_cap500 | 8.6593 | 3.8990 | 5 |
| 10k_cap1000 | 16.4755 | 7.8051 | 5 |
| 10k_cap2000 | 32.4673 | 15.6315 | 5 |
| 1k_default | 16.6388 | 7.8211 | 5 |

