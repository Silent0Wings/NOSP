# Cross-GPU transfer benchmark: amd5900hs-radeon-ac

Compare machines by ranking and qualitative conclusions only; no cross-machine ratios.

## Metadata
| Item | Value |
|---|---|
| Date | 2026-11-03 23:18:52 |
| GL renderer (from the demo) | AMD Radeon(TM) Graphics |
| GPU (WMI) | Meta Virtual Monitor, driver 11.1.45.729, x @  Hz |
| GPU (WMI) | NVIDIA GeForce RTX 3080 Laptop GPU, driver 32.0.16.1088, x @  Hz |
| GPU (WMI) | AMD Radeon(TM) Graphics, driver 31.0.21924.61, 2560x1440 @ 165 Hz |
| CPU | AMD Ryzen 9 5900HS with Radeon Graphics (8 cores / 16 threads) |
| OS | Microsoft Windows 11 Pro build 26200 |
| Power plan | Power Scheme GUID: 27fa6203-3987-4dcc-918d-748559d549ec  (Performance) |
| AC / battery | AC (battery status 2, charge 58 %) |
| Git | 8b1213a (dirty tree) |
| Demo exe | C:\Users\Gica\Github_Clones\NOSP-\build\examples\spatial_indexing\nosp_neural_index_demo.exe, sha256[0..16] 155718A7B814C2EC, built 2026-10-30 01:00 |
| Procedure | 30 s warm-up, 5 passes, 1200 recorded frames per run, --bench-gpu timer, matrix: 10k_cap500, 10k_cap1000, 10k_cap2000, 1k_default |
| Not captured | GPU clocks / temperature / utilisation and GetRenderWidth/Height (the demo report does not print them): record by hand and check equal render size across machines |

## Per-pass results (ms)
| Config | Pass | Total mean | Total p50 | Total p95 | GPU Bunnies mean | GPU Period mean | Lows line |
|---|---|---|---|---|---|---|---|
| 10k_cap1000 | 1 | 16.5132 | 16.4715 | 16.9435 | 7.8013 | 16.4798 | Total Frame lows (n=1200): 1% low 18.0132 ms = 55.5 FPS (mean of worst 12) | 0.1% low 18.9057 ms = 52.9 FPS (worst 2) | SD 0.2936 ms CV 0.0178 |
| 10k_cap1000 | 2 | 16.5292 | 16.4919 | 16.9543 | 7.8017 | 16.4965 | Total Frame lows (n=1200): 1% low 18.0415 ms = 55.4 FPS (mean of worst 12) | 0.1% low 19.5119 ms = 51.3 FPS (worst 2) | SD 0.3047 ms CV 0.0184 |
| 10k_cap1000 | 3 | 16.5116 | 16.4791 | 16.9256 | 7.8005 | 16.4785 | Total Frame lows (n=1200): 1% low 18.1010 ms = 55.2 FPS (mean of worst 12) | 0.1% low 19.4510 ms = 51.4 FPS (worst 2) | SD 0.2986 ms CV 0.0181 |
| 10k_cap1000 | 4 | 16.5327 | 16.4809 | 16.9728 | 7.8012 | 16.4996 | Total Frame lows (n=1200): 1% low 18.3886 ms = 54.4 FPS (mean of worst 12) | 0.1% low 20.3438 ms = 49.2 FPS (worst 2) | SD 0.3282 ms CV 0.0199 |
| 10k_cap1000 | 5 | 16.5112 | 16.4793 | 16.9112 | 7.8010 | 16.4788 | Total Frame lows (n=1200): 1% low 18.0653 ms = 55.4 FPS (mean of worst 12) | 0.1% low 19.1283 ms = 52.3 FPS (worst 2) | SD 0.2888 ms CV 0.0175 |
| 10k_cap2000 | 1 | 32.2415 | 32.2193 | 32.6673 | 15.6122 | 32.1813 | Total Frame lows (n=1200): 1% low 32.9767 ms = 30.3 FPS (mean of worst 12) | 0.1% low 33.1774 ms = 30.1 FPS (worst 2) | SD 0.2597 ms CV 0.0081 |
| 10k_cap2000 | 2 | 32.2400 | 32.2099 | 32.6929 | 15.6121 | 32.1796 | Total Frame lows (n=1200): 1% low 33.1578 ms = 30.2 FPS (mean of worst 12) | 0.1% low 33.4682 ms = 29.9 FPS (worst 2) | SD 0.2811 ms CV 0.0087 |
| 10k_cap2000 | 3 | 32.2347 | 32.2056 | 32.6693 | 15.6119 | 32.1747 | Total Frame lows (n=1200): 1% low 32.9992 ms = 30.3 FPS (mean of worst 12) | 0.1% low 33.1514 ms = 30.2 FPS (worst 2) | SD 0.2593 ms CV 0.0080 |
| 10k_cap2000 | 4 | 32.2337 | 32.2160 | 32.6551 | 15.6115 | 32.1732 | Total Frame lows (n=1200): 1% low 33.0196 ms = 30.3 FPS (mean of worst 12) | 0.1% low 33.2584 ms = 30.1 FPS (worst 2) | SD 0.2610 ms CV 0.0081 |
| 10k_cap2000 | 5 | 32.2361 | 32.1933 | 32.7011 | 15.6113 | 32.1758 | Total Frame lows (n=1200): 1% low 33.0538 ms = 30.3 FPS (mean of worst 12) | 0.1% low 33.2439 ms = 30.1 FPS (worst 2) | SD 0.2646 ms CV 0.0082 |
| 10k_cap500 | 1 | 8.5450 | 8.5380 | 8.7350 | 3.8958 | 8.5297 | Total Frame lows (n=1200): 1% low 9.0578 ms = 110.4 FPS (mean of worst 12) | 0.1% low 9.1959 ms = 108.7 FPS (worst 2) | SD 0.1258 ms CV 0.0147 |
| 10k_cap500 | 2 | 8.6203 | 8.5469 | 9.4221 | 3.8952 | 8.6038 | Total Frame lows (n=1200): 1% low 10.6718 ms = 93.7 FPS (mean of worst 12) | 0.1% low 12.3783 ms = 80.8 FPS (worst 2) | SD 0.3488 ms CV 0.0405 |
| 10k_cap500 | 3 | 8.6219 | 8.5567 | 9.3497 | 3.8953 | 8.6055 | Total Frame lows (n=1200): 1% low 10.6057 ms = 94.3 FPS (mean of worst 12) | 0.1% low 11.4276 ms = 87.5 FPS (worst 2) | SD 0.3305 ms CV 0.0383 |
| 10k_cap500 | 4 | 8.6436 | 8.5751 | 9.3397 | 3.8951 | 8.6277 | Total Frame lows (n=1200): 1% low 10.7868 ms = 92.7 FPS (mean of worst 12) | 0.1% low 11.4696 ms = 87.2 FPS (worst 2) | SD 0.3525 ms CV 0.0408 |
| 10k_cap500 | 5 | 8.6209 | 8.5561 | 9.3781 | 3.8966 | 8.6048 | Total Frame lows (n=1200): 1% low 10.6727 ms = 93.7 FPS (mean of worst 12) | 0.1% low 11.4738 ms = 87.2 FPS (worst 2) | SD 0.3280 ms CV 0.0380 |
| 1k_default | 1 | 16.5226 | 16.4847 | 16.9413 | 7.8002 | 16.4904 | Total Frame lows (n=1200): 1% low 18.1759 ms = 55.0 FPS (mean of worst 12) | 0.1% low 20.7538 ms = 48.2 FPS (worst 2) | SD 0.3208 ms CV 0.0194 |
| 1k_default | 2 | 16.5235 | 16.4875 | 16.9438 | 7.8020 | 16.4890 | Total Frame lows (n=1200): 1% low 17.9261 ms = 55.8 FPS (mean of worst 12) | 0.1% low 19.5342 ms = 51.2 FPS (worst 2) | SD 0.2935 ms CV 0.0178 |
| 1k_default | 3 | 16.5356 | 16.4984 | 16.9550 | 7.8000 | 16.5027 | Total Frame lows (n=1200): 1% low 18.2749 ms = 54.7 FPS (mean of worst 12) | 0.1% low 21.1177 ms = 47.4 FPS (worst 2) | SD 0.3384 ms CV 0.0205 |
| 1k_default | 4 | 16.5132 | 16.4828 | 16.9512 | 7.8005 | 16.4801 | Total Frame lows (n=1200): 1% low 18.0689 ms = 55.3 FPS (mean of worst 12) | 0.1% low 20.5845 ms = 48.6 FPS (worst 2) | SD 0.3190 ms CV 0.0193 |
| 1k_default | 5 | 16.5335 | 16.4968 | 16.9269 | 7.8009 | 16.5007 | Total Frame lows (n=1200): 1% low 18.1893 ms = 55.0 FPS (mean of worst 12) | 0.1% low 19.4061 ms = 51.5 FPS (worst 2) | SD 0.2765 ms CV 0.0167 |

## Per-config summary over passes (median of per-pass means, ms)
| Config | Total mean (median of passes) | GPU Bunnies (median of passes) | Passes |
|---|---|---|---|
| 10k_cap500 | 8.6209 | 3.8953 | 5 |
| 10k_cap1000 | 16.5132 | 7.8012 | 5 |
| 10k_cap2000 | 32.2361 | 15.6119 | 5 |
| 1k_default | 16.5235 | 7.8005 | 5 |

