# NOSPNeuralIndexDemo on bunny instances: measured frame times

Evidence for `neural-index-demo-frame-time-evidence`, re-measured on 2026-10-07 after audit `audits/audit_20261007-222345_NeuralIndexDemo_Frame_Time_Evidence.md`. **This replaces the earlier version of this file**, whose "Query" phase included the oracle and whose conclusions went beyond its data.

## Setup
- **Machine:** Intel Core Ultra 7 155U; Intel Graphics, driver 32.0.101.6881; Windows 11 Home 10.0.26200 (queried with `Get-CimInstance`).
- **Binary:** `build/examples/spatial_indexing/nosp_neural_index_demo.exe` (Release, -O3), run from the repository root.
- **Bench mode:** 60 warm-up frames, then N timed frames with vsync off (`SetTargetFPS(0)`), on a fixed orbit pose path that advances one pose per frame.
- **Repeats:** 3 per configuration. Each table gives the **median of the 3 run means**, the **spread** (max − min of those means) and the median p95. All values are in ms.
- **Data:** 35 runs; the full reports are in `neural_index_demo_bunny_instances_raw.txt`. One run was discarded: the first repeat of "10k, view-depth off". A keystroke reached the demo window and changed the scene; it shows 8,425 visible instances, against 10,000 in every other 10k run. That configuration therefore rests on 2 repeats. The demo now ignores the keyboard in bench, smoke and shot runs.

**Phases:**
- **Set View:** `NOSPNeuralIndex::SetView`, the per-frame view-dependent re-partition.
- **Index Query:** `NOSPNeuralIndex::Query` only.
- **Oracle Query:** `BruteForceIndex::Query`, the parity reference, not part of the index's cost.
- **Compare:** sorting both sets and the set-exact parity check.
- **Draw Submit:** CPU time of the bunny `DrawMesh` loop.
- **GPU Draw:** only with `--bench-gpu on`; the bunny draws bracketed by `glFinish`.
- **Present:** `EndDrawing`.
- **Total Frame:** from the top of the loop to after `EndDrawing`.

**Commands:**
```
nosp_neural_index_demo.exe --bench-frames 120 --instances {1000|10000} --view-depth {off|on}
nosp_neural_index_demo.exe --bench-frames 120 --instances 10000 --draw-cap {500|1000|all}
nosp_neural_index_demo.exe --bench-frames 60  --instances 10000 --draw-cap {500|1000|2000|all} --bench-gpu on
nosp_neural_index_demo.exe --bench-frames 60  --instances 1000 --bench-gpu on
```

## 1. The four configurations (draw cap 2000, no GPU sync)

| Phase | 1k off | 1k on | 10k off (2 rep.) | 10k on |
|---|---|---|---|---|
| Set View | 0.025 | 0.071 | 0.132 | 0.635 |
| Index Query | 0.096 | 0.022 | 0.635 | 0.244 |
| Oracle Query | 0.029 | 0.029 | 0.345 | 0.342 |
| Compare | 0.034 | 0.061 | 0.279 | 0.331 |
| Draw Submit | 1.205 | 1.028 | 1.877 | 1.791 |
| Present | 1.847 | 2.647 | 0.340 | 0.409 |
| **Total Frame** | **36.6** (spread 22.2) | **46.0** (spread 42.5) | **17.3** (spread 1.6) | **17.9** (spread 32.0) |
| visible / drawn per frame | 1000 / 1000 | 1000 / 1000 | 10000 / 2000 | 10000 / 2000 |

## 2. Draw-cap sweep at 10k (no GPU sync)

| Draw cap | drawn / frame | Draw Submit | Total Frame (median of means) | Total spread |
|---|---|---|---|---|
| 500 | 500 | 0.894 | 17.8 | 3.8 |
| 1000 | 1000 | 1.231 | 19.3 | 12.8 |
| 2000 | 2000 | 1.791 | 17.9 | 32.0 |
| all | 10000 | 10.952 | 74.9 | 142.4 (one run at 214.4; the other two 72.1 and 74.9) |

## 3. GPU-synchronised runs (`--bench-gpu on`)

| Config | drawn / frame | GPU Draw | Total Frame |
|---|---|---|---|
| 10k, cap 500 | 500 | 25.9 | 36.2 |
| 10k, cap 1000 | 1000 | 62.1 | 79.0 |
| 10k, cap 2000 | 2000 | 196.1 | 215.7 |
| 10k, cap all | 10000 | 533.7 | 544.7 |
| 1k, cap 2000 | 1000 | 50.5 (spread 77.0) | 60.6 |

## What the data supports
1. **The index's own query cost** is 0.096 ms at 1k and 0.635 ms at 10k with view-depth off, and 0.022 / 0.244 ms with view-depth on. The oracle costs about 0.03 ms (1k) and 0.34 ms (10k), the same in both modes. **The old "Query" figures included this oracle cost.**
2. **View-depth moves cost from the query into `SetView`.** Index Query + Set View:
   - 1k: 0.121 ms (off) vs 0.093 ms (on), a small gain;
   - 10k: 0.767 ms (off) vs 0.879 ms (on), **a net loss**.

   The spreads are large relative to these differences, so the 10k result is not established beyond these runs.
3. **The draw cap matters only against no cap at all.** At 10k, caps of 500, 1,000 and 2,000 all give a Total Frame of about 17.8–19.3 ms. Drawing all 10,000 bunnies gives 72–75 ms in 2 of 3 runs. Within the 500–2,000 range, Total Frame does not follow the number of draws.
4. **GPU-sync numbers are not the per-frame GPU cost.** With `glFinish` around the draws, 2,000 bunnies measure 196 ms, yet unsynchronised frames drawing the same 2,000 bunnies complete in 17.9 ms. Forcing a full GPU drain twice per frame changes the cost being measured, so section 3 is an upper bound for a serialised GPU only. The per-frame GPU cost of normal, pipelined rendering is **not measured** here; that would need GL timer queries.
5. **This demo does not exercise culling.** In every 10k run, all 10,000 instances are visible on every frame (and all 1,000 at 1k): the auto-fitted orbit keeps the whole scene inside the frustum. The query timings are therefore the cost of returning everything.
6. **Total Frame at 1k is noisy and higher than at 10k:** 25–68 ms per-run means at 1k, against 16.5–18.1 ms at 10k (cap 2000). The measured phases sum to under 5 ms at 1k. The rest of the frame is not attributed by this instrumentation and is **unexplained**; it is not a statement about 1k vs 10k scene cost.

## What the data does not support
- "The draw cap effectively limits rendering cost": only the cap-vs-no-cap difference is measured (finding 3).
- "10k remains interactive (~20 ms)" as a general claim: on this machine the 10k cap-2000 frames ran at 16.5–18.1 ms means in 4 of 5 clean runs (one run at 49.6 ms). Nothing here predicts other machines or loads.

## 4. Pipelined GPU timer queries (`--bench-gpu timer`, 2026-10-11)
Entry `gpu-timer-queries-demo`; plan `plan_gpu_timer_queries_demo.md`. **Different machine from sections 1-3:** AMD Ryzen 9 5900HS, rendering on the integrated **AMD Radeon(TM) Graphics** (GL `3.3.0 Core Profile Context 26.1.1.251211`, vendor `ATI Technologies Inc.`; the laptop's RTX 3080 was not used), Windows 11 Pro 10.0.26200, on AC power (`Win32_Battery.BatteryStatus` 2). The numbers below do not compare with sections 1-3 (Intel Core Ultra 7 155U).

Commands (raw reports next to this file):
```
# A6 matrix, ABAB order, 3 repeats, 120 frames + 60 warm-up each
python tools/bench/gpu_timer_a6.py --exe build/examples/spatial_indexing/nosp_neural_index_demo.exe --out .ignore/benchmark_results/gpu_timer_a6 --approved
# G gate: off vs timer, alternating, 3 repeats  -> gpu_timer_g_gate/{off,timer}_r{1,2,3}.txt
nosp_neural_index_demo.exe --bench-frames 120 --instances 10000 --draw-cap 2000 --bench-gpu off|timer
# forced-sync contrast for A6  -> gpu_timer_a6_finish/10k_cap{500,1000,2000}_finish.txt
nosp_neural_index_demo.exe --bench-frames 60 --instances 10000 --draw-cap 500|1000|2000 --bench-gpu finish
```

### 4.1 Per-pass GPU time (one run, 10k, cap 2000, ms)
| Pass | Mean | P50 | P95 |
|---|---|---|---|
| Clear | 0.1206 | 0.1197 | 0.1522 |
| Grid | 0.0392 | 0.0391 | 0.0452 |
| Bunnies (culled set, 2,000 draws) | 15.6327 | 15.6218 | 15.6791 |
| No-Cull (bench-only loop, 2,000 draws) | 15.6448 | 15.6258 | 15.8037 |
| Sub-volumes | 0.0545 | 0.0537 | 0.0705 |
| HUD | 0.0204 | 0.0196 | 0.0251 |
| Baseline (empty interval) | 0.0008 | 0.0007 | 0.0013 |
| In-frame sum | 31.5122 | 31.4875 | 31.7204 |
| GPU frame period | 32.0629 | 32.0439 | 32.3760 |

180 frames read, 0 stalled reads, 0 non-monotonic intervals, 64 timestamp bits; CPU cost of the poll 0.0082 ms p50. Total Frame (CPU) 32.12 ms p50, so the frame is **GPU-bound** here: the GPU period equals Total Frame within 0.1 ms.

### 4.2 Draw-count sweep (`GPU Bunnies`, median of 3 runs)
| Config | draws / frame | GPU Bunnies ms | per draw (us) | GPU Period p50 | Total Frame p50 | stalled |
|---|---|---|---|---|---|---|
| 10k, cap 500 | 500 | 3.8984 | 7.7968 | 8.5164 | 8.5363 | 0 |
| 10k, cap 1000 | 1000 | 7.8061 | 7.8061 | 16.2466 | 16.2851 | 0 |
| 10k, cap 2000 | 2000 | 15.6252 | 7.8126 | 32.0397 | 32.1063 | 0 |
| 10k, cap all | 10000 | 78.8101 | 7.8810 | 158.4344 | 158.7722 | 0 |
| 1k, cap 2000 | 1000 | 7.8054 | 7.8054 | 16.3528 | 16.3921 | 0 |

Least-squares fit over the 12 runs at 10k: GPU Bunnies = -0.1024 ms + 7.8992 us x draws, R^2 1.0000. A6 rule (proposed in `gpu_timer_a6.py`, applied with the owner's go "complete it", 2026-10-11): per-draw cost at cap 2000 / cap 500 = **1.002** <= 1.25, so the pipelined cost is **LINEAR**. 1k and 10k cost the same per draw (7.81 us), so on this GPU the instance count does not change the per-bunny cost.

### 4.3 Forced-sync contrast (`--bench-gpu finish`, 10k, one run each, ms)
| Cap | Forced Sync mean | Total Frame mean |
|---|---|---|
| 500 | 9.3445 | 10.9566 |
| 1000 | 19.0008 | 20.7594 |
| 2000 | 36.9788 | 38.7385 |

Growth x2.03 then x1.95: on this machine **forced-sync time is linear too**. The Intel superlinearity (x2.4 then x3.2, section 3) does not reproduce here. Forced Sync covers both draw loops (culled + no-cull), so it is about 2 x draws x 7.8 us plus sync overhead.

### 4.4 Timer mode does not stall (HTP G)
| Run | off Total p50 | timer Total p50 | timer stalled reads |
|---|---|---|---|
| r1 | 32.2116 | 32.1669 | 0 |
| r2 | 32.1410 | 32.3603 | 0 |
| r3 | 32.0047 | 31.9933 | 0 |

Median off 32.14 ms vs timer 32.17 ms (+0.1 %, gate 10 %), 0 stalled reads, poll 0.008 ms (< 0.05 ms). Timer-mode frame 40 is byte-identical to the smoke frame (`neural_index_demo_bench_shot_parity`, 2026-10-11).

### 4.5 What this supports, and what it does not
- **Supported (A1, this machine):** a bunny draw costs 7.8 us of pipelined GPU time on the Radeon iGPU, linear from 500 to 10,000 draws; bunny draws are over 99 % of the in-frame GPU time.
- **Supported:** bench-mode Total Frame (this section) includes the bench-only no-cull loop, so the GPU draws twice the bunnies of an interactive frame (15.6 + 15.6 ms at cap 2000) and Total Frame / GPU Period here overstate an interactive frame. Scope (corrected 2026-10-11): the no-cull loop arrived in commit `a9cb701` (2026-10-08), after the 2026-10-07 runs, so sections 1-3 are NOT affected (their 35 raw reports have no `Draw All` row); no other recorded evidence cites a bench Total Frame from after that commit (`culling_camera_paths.md` compares the two CPU draw phases only, by design).
- **Not supported:** any statement about the Intel 155U. Whether the Intel `glFinish` superlinearity was synchronisation overhead (A6's received explanation) is not demonstrated: the phenomenon is absent on this machine, so there is nothing here to explain. That needs this same `--bench-gpu timer` run on the Intel machine (`cross-gpu-transfer-benchmark`).
- **Not supported:** the ~18 ms plateau of section 2 (A2) does not appear on this machine (8.5 / 16.3 / 32.1 ms at caps 500 / 1,000 / 2,000); `frame-plateau-diagnosis` is about the Intel machine.

## 5. Same laptop, RTX 3080 (`--bench-gpu timer`, 2026-10-11)
Read `.ignore/HARDWARE_ENVIRONMENT_WARNING.md` first. Same AMD Ryzen 9 5900HS laptop as section 4, but rendering on the **NVIDIA GeForce RTX 3080 Laptop GPU** (GL `3.3.0 NVIDIA 610.88`, Windows driver 32.0.16.1088), forced with the variant build `cmake --preset release -B build-variants/dgpu -DNOSP_DEMO_PREFER_DISCRETE_GPU=ON` (exports `NvOptimusEnablement` / `AmdPowerXpressRequestHighPerformance`; the default build stays on the driver's choice). AC power, plan "Performance". Raw reports: `gpu_timer_a6_rtx3080/`, `gpu_timer_g_gate_rtx3080/`, `gpu_timer_a6_finish_rtx3080/`.

### 5.1 Draw-count sweep (median of 3 runs, ABAB)
| Config | draws / frame | GPU Bunnies ms | CPU Draw Submit ms | per draw (us) | GPU Period p50 | Total Frame p50 | bound |
|---|---|---|---|---|---|---|---|
| 10k, cap 500 | 500 | 0.5555 | 1.3061 | 1.1110 | 5.2060 | 5.2633 | GPU-STARVED |
| 10k, cap 1000 | 1000 | 1.3006 | 3.3510 | 1.3006 | 8.3128 | 7.9573 | GPU-STARVED |
| 10k, cap 2000 | 2000 | 4.4179 | 6.7246 | 2.2090 | 13.8107 | 13.7990 | GPU-STARVED |
| 10k, cap all | 10000 | 30.0554 | 31.8375 | 3.0055 | 63.5924 | 63.6097 | GPU-STARVED |
| 1k, cap 2000 | 1000 | 1.1485 | 3.3393 | 1.1485 | 7.6739 | 7.6313 | GPU-STARVED |

0 stalled reads in every run. **A6 verdict: INVALID.** In every configuration the CPU takes longer to submit the bunny draws than the GPU interval that covers them, so the GPU waits for the CPU and the `GL_TIMESTAMP` interval measures submission, not GPU work. The naive rule would have said SUPERLINEAR (ratio 1.988); that number is an artifact of starvation (the interval absorbs less idle time when the GPU queue is shallow), not GPU cost. `tools/bench/gpu_timer_a6.py` now flags this and gives no verdict.

### 5.2 Timer mode does not stall (HTP G)
Total Frame p50: off 15.04 / 16.59 / 17.50 ms, timer 16.96 / 17.43 / 16.30 ms; median off 16.59 vs timer 16.96 ms (+2.2 %, gate 10 %), 0 stalled reads. The run-to-run spread (about 2.5 ms) is larger than on the Radeon.

### 5.3 Forced-sync contrast (`--bench-gpu finish`, one run each)
| Cap | Forced Sync mean | Total Frame mean |
|---|---|---|
| 500 | 5.8326 | 8.4814 |
| 1000 | 8.9712 | 11.6545 |
| 2000 | 18.4449 | 21.3714 |

Growth x1.54 then x2.06. Forced Sync spans both draw loops and their CPU submission, so on a CPU-starved GPU it is mostly CPU time too.

### 5.4 What this supports, and what it does not
- **Supported:** on this laptop the NVIDIA OpenGL driver costs much more CPU per `DrawMesh` than the AMD driver: CPU Draw Submit for 2,000 draws is 6.72 ms on the RTX 3080 vs 1.17 ms on the Radeon (section 4 raw reports). With the 3080 the demo is **CPU-submission-bound**; with the Radeon it is **GPU-bound**.
- **Supported:** the 3080 frame is faster (13.8 vs 32.0 ms at cap 2000), but for a CPU reason: the GPU work is hidden behind submission.
- **Not supported:** any per-draw GPU cost for the 3080 (A1) or any A6 verdict on it; this demo's per-mesh `DrawMesh` loop cannot load the 3080 enough. That would need instanced drawing (`DrawMeshInstanced`) or a much heavier mesh.

### Environment gap in sections 4-5 (found 2026-10-11)
CPU load was not recorded during these runs (the preflight did not exist yet). All of them finished by 07:16:47 local; a `model1_tune.py screen --round 2` job (about 8 cores) started at 07:23, so it did not overlap, but other load cannot be ruled out. Future runs record it: `tools/bench/preflight.py` (see `.ignore/HARDWARE_ENVIRONMENT_WARNING.md`).

### Re-run under the preflight (2026-11-03)

Sections 4-5 were re-measured with `tools/bench/gpu_timer_a6.py` under the preflight, so the environment gap above is closed for these runs. Both on AC, Performance plan, preflight P1-P6 PASS or WARN (P2 hybrid GPU on the Radeon run).

| GPU | Record | Foreign load | Per-draw (cap 500 / 2000) | A6 |
|---|---|---:|---:|---|
| Radeon iGPU | `gpu_timer_a6_v2/preflight.md` | 2.4 % | 7.79 / 7.81 us | ratio 1.002, LINEAR (same as section 4) |
| RTX 3080 Laptop | `gpu_timer_a6_v2_rtx3080/preflight.md` | 1.5 % | 1.10 / 1.69 us | INVALID, GPU-STARVED at cap 500 (same as section 5) |
