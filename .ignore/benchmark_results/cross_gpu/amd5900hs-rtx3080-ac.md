# Cross-GPU transfer benchmark: amd5900hs-rtx3080-ac

Compare machines by ranking and qualitative conclusions only; no cross-machine ratios.

## Metadata
| Item | Value |
|---|---|
| Date | 2026-11-03 23:22:36 |
| GL renderer (from the demo) | NVIDIA GeForce RTX 3080 Laptop GPU/PCIe/SSE2 |
| GPU (WMI) | Meta Virtual Monitor, driver 11.1.45.729, x @  Hz |
| GPU (WMI) | NVIDIA GeForce RTX 3080 Laptop GPU, driver 32.0.16.1088, x @  Hz |
| GPU (WMI) | AMD Radeon(TM) Graphics, driver 31.0.21924.61, 2560x1440 @ 165 Hz |
| CPU | AMD Ryzen 9 5900HS with Radeon Graphics (8 cores / 16 threads) |
| OS | Microsoft Windows 11 Pro build 26200 |
| Power plan | Power Scheme GUID: 27fa6203-3987-4dcc-918d-748559d549ec  (Performance) |
| AC / battery | AC (battery status 2, charge 58 %) |
| Git | 8b1213a (dirty tree) |
| Demo exe | C:\Users\Gica\Github_Clones\NOSP-\build-variants\dgpu\examples\spatial_indexing\nosp_neural_index_demo.exe, sha256[0..16] 858957B5525B8162, built 2026-10-28 04:47 |
| Procedure | 30 s warm-up, 5 passes, 1200 recorded frames per run, --bench-gpu timer, matrix: 10k_cap500, 10k_cap1000, 10k_cap2000, 1k_default |
| Not captured | GPU clocks / temperature / utilisation and GetRenderWidth/Height (the demo report does not print them): record by hand and check equal render size across machines |

## Per-pass results (ms)
| Config | Pass | Total mean | Total p50 | Total p95 | GPU Bunnies mean | GPU Period mean | Lows line |
|---|---|---|---|---|---|---|---|
| 10k_cap1000 | 1 | 5.7477 | 5.6984 | 6.0541 | 1.0999 | 5.7482 | n/a |
| 10k_cap1000 | 2 | 5.8501 | 5.8062 | 6.2291 | 1.0992 | 5.8507 | n/a |
| 10k_cap1000 | 3 | 5.8648 | 5.8047 | 6.3158 | 1.0993 | 5.8650 | n/a |
| 10k_cap1000 | 4 | 6.1994 | 6.1714 | 6.6409 | 1.0992 | 6.1996 | n/a |
| 10k_cap1000 | 5 | 6.2167 | 6.1858 | 6.7069 | 1.0989 | 6.2169 | n/a |
| 10k_cap2000 | 1 | 10.5392 | 10.5446 | 10.9101 | 3.3747 | 10.5395 | n/a |
| 10k_cap2000 | 2 | 10.7561 | 10.6374 | 11.6415 | 3.4238 | 10.7569 | n/a |
| 10k_cap2000 | 3 | 11.3685 | 11.3387 | 12.1397 | 3.5754 | 11.3688 | n/a |
| 10k_cap2000 | 4 | 11.3257 | 11.3794 | 12.0188 | 3.5630 | 11.3277 | n/a |
| 10k_cap2000 | 5 | 11.3408 | 11.4188 | 12.0048 | 3.5701 | 11.3416 | n/a |
| 10k_cap500 | 1 | 3.6380 | 3.6492 | 3.8768 | 0.5503 | 3.6383 | n/a |
| 10k_cap500 | 2 | 3.8647 | 3.7744 | 4.4684 | 0.5515 | 3.8653 | n/a |
| 10k_cap500 | 3 | 3.7554 | 3.6619 | 4.2706 | 0.5513 | 3.7557 | n/a |
| 10k_cap500 | 4 | 3.6981 | 3.6647 | 4.1651 | 0.5513 | 3.6984 | n/a |
| 10k_cap500 | 5 | 3.7372 | 3.6819 | 4.1823 | 0.5513 | 3.7374 | n/a |
| 1k_default | 1 | 5.4878 | 5.3946 | 5.9181 | 1.1388 | 5.4883 | n/a |
| 1k_default | 2 | 5.5085 | 5.4479 | 5.8925 | 1.1394 | 5.5089 | n/a |
| 1k_default | 3 | 5.8803 | 5.9249 | 6.2738 | 1.1387 | 5.8807 | n/a |
| 1k_default | 4 | 5.8609 | 5.9182 | 6.2012 | 1.1357 | 5.8612 | n/a |
| 1k_default | 5 | 5.9690 | 5.9176 | 6.4446 | 1.1384 | 5.9720 | n/a |

## Per-config summary over passes (median of per-pass means, ms)
| Config | Total mean (median of passes) | GPU Bunnies (median of passes) | Passes |
|---|---|---|---|
| 10k_cap500 | 3.7372 | 0.5513 | 5 |
| 10k_cap1000 | 5.8648 | 1.0992 | 5 |
| 10k_cap2000 | 11.3257 | 3.5630 | 5 |
| 1k_default | 5.8609 | 1.1387 | 5 |

