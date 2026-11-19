# Frame plateau diagnosis (2026-11-03)

**Result: the ~18 ms plateau does not reproduce on this machine, so its original cause stays open.**

The plateau was recorded at 17.8-19.3 ms for caps 500 / 1,000 / 2,000 on a 60 Hz display. This run used the Radeon iGPU of a Ryzen 9 5900HS on a 165 Hz display, where Total Frame scales with the cap. The hypotheses below are judged for this machine only.

**Setup:** `nosp_neural_index_demo`, 10k instances, 300 frames, `--bench-gpu timer` except test 2, 3 repeats each, values are means over repeats. AC power, Performance plan. Raw reports: `frame_plateau_diagnosis/`.

| Test | Total mean (ms) | Total p50 (ms) | GPU Period (ms) | Present (ms) |
|---|---:|---:|---:|---:|
| Cap 500 | 8.865 | 8.605 | 8.846 | 7.151 |
| Cap 1000 | 16.750 | 16.568 | 16.720 | 14.403 |
| Cap 2000 | 32.278 | 32.232 | 32.217 | 29.036 |
| Cap 500, no timer (control for `--phase-finish`) | 8.748 | 8.605 | n/a | 7.100 |
| Cap 500, `--phase-finish on` | 12.207 | 12.124 | n/a | 0.080 |
| Cap 500, `--swap-interval 1` | 11.316 | 11.200 | 11.294 | 9.593 |
| Cap 500, `--fullscreen on` | 16.665 | 16.672 | 16.637 | 14.912 |
| 1k, `--gpu-load 0` | 16.703 | 16.534 | 16.672 | 15.207 |
| 1k, `--gpu-load 2` | 16.745 | 16.659 | 16.705 | 15.263 |
| 1k, `--gpu-load 4` | 16.825 | 16.760 | 16.787 | 15.345 |

| Hypothesis | Test | Number | Verdict on this machine |
|---|---|---|---|
| 1. GPU work in untimed passes | GPU Period against Total, caps 500-2000 | GPU Period is within 0.06 ms of Total at every cap | **Confirmed:** frame time here is GPU time, and most of the period is outside the timed bunny pass (cap 500: bunnies 3.90 ms of 8.85 ms) |
| 2. DWM or vsync pacing | Histogram at cap 500 and `--swap-interval 1` | 0 of 300 frames near 16.7 or 33.3 ms in windowed mode | **Rejected for windowed default runs.** Pacing does appear on request: see the fullscreen row below |
| 3. Driver queue moves the wait into another call | `--phase-finish on` | Present falls from 7.100 to 0.080 ms | **Confirmed:** the Present time is a wait for queued GPU work. The total rises 3.46 ms, the added cost of the `glFinish` calls |
| Compositor | `--fullscreen on` | Total locks to 16.67 ms from 8.75 ms | **Worth a follow-up:** fullscreen paces to exactly 60 Hz on a 165 Hz panel. The cause was not measured |
| A3: GPU frequency scaling at 1k | `--gpu-load` 0 / 2 / 4 | 16.70, 16.75, 16.83 ms | **Rejected here:** frames do not get faster or steadier with load. GPU clocks were not logged |

**Histogram (cap 500, first repeat):** 300 frames, most between 8.0 and 9.0 ms (232), a tail to 11 ms, one at 13 ms. That rules out pacing clusters only; a smooth spread does not by itself prove GPU cost (plan section 7), so the GPU cost verdict rests on GPU Period.

**To separate the original plateau:** repeat this set on the machine and 60 Hz display that recorded it, with GPU clocks logged.
