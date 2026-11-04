# Cross-GPU comparison note (2026-11-03)

Written for ranking and qualitative conclusions only, with no cross-machine ratios (plan rule).

**Measured:** two GPUs in one laptop, Ryzen 9 5900HS, AC, Performance plan, 30 s warm-up, 5 passes, 1200 frames per run. Reports: `amd5900hs-radeon-ac.md`, `amd5900hs-rtx3080-ac.md`.

| Config | Radeon iGPU: Total / GPU Bunnies (ms) | RTX 3080 Laptop: Total / GPU Bunnies (ms) |
|---|---:|---:|
| 10k, cap 500 | 8.62 / 3.90 | 3.74 / 0.55 |
| 10k, cap 1000 | 16.51 / 7.80 | 5.86 / 1.10 |
| 10k, cap 2000 | 32.24 / 15.61 | 11.33 / 3.56 |
| 1k, default cap | 16.52 / 7.80 | 5.86 / 1.14 |

**Holds on both:**
- Ranking by cap: more draws always cost more, on Total and on GPU Bunnies.
- The 1k default run costs about the same as 10k at cap 1000. Both draw 1,000 instances, so draw count sets the cost, not the instance total.
- Total Frame stays above GPU Bunnies, so the timed bunny pass alone does not explain the frame.

**Differs:**
- Per-draw GPU cost is flat on the Radeon across caps 500-2000. On the RTX 3080 it rises above cap 1000 (1.10 to 1.78 us per draw).
- At cap 500 the RTX 3080 is GPU-STARVED, so its bunny time there measures CPU submission, not GPU work (`gpu_timer_a6_v2_rtx3080/`).
- The RTX 3080 drifted slower across passes in some configurations (cap 2000: 10.54 to 11.34 ms), which may be thermal. Clocks and temperature were not captured.

**Limits:**
- The two reports use different executables: the RTX build (`build-variants/dgpu`, 2026-10-28) is older than the Radeon build (2026-10-30) and prints no 1 % / 0.1 % low lines, so lows cannot be compared.
- Both GPUs share one CPU, so this does not test CPU differences. The Intel 155U run is still missing.
